"""The work that runs behind the web pages (started once by main.py):

1. Making posts      new posts wait in a queue. GENERATION_WORKERS (default 3) are made at the same time, one per user,
                     first come first served, so one busy user or 300 users at once can't stop the server.
2. Posting           approved posts wait in a second queue, PUBLISH_WORKERS (default 2) at the same time.
3. The calendar      every 30 seconds: approved posts whose planned time has come go into the posting queue.
4. The morning       at MORNING_MAIL_HOUR (default 8, India time): ONE email to every user with yesterday's posts, and
                     yesterday's Excel report to every Super Admin.

5. The media         every new picture and video is written into the database (media_store.py).

Everything waits in the database, so nothing is lost when the backend stops. When several copies of the backend run,
a database lock makes sure that only one of them does this work.
"""
import os
import re
import threading
import time
from datetime import date, datetime, timedelta

import psycopg

import business
import daily
import media_store
import run_control
import social_oauth
from agent import out_of_time, run_agent, settle
from publisher import NAMES, notify, post_code, publish_job
from settings_mail import email_day_summary, get_system, get_workspace, smtp_ready

LEADER_LOCK = 7401122
CLAIM_LOCK = 7401121
NEXT_DAY_HOUR = 9                 # a post over today's limit goes out tomorrow at 9:00
MAX_AUTO_TRIES = 3
TRY_AGAIN = re.compile(r"HTTP 429|rate.?limit|too many requests|ConnectError|ConnectTimeout|temporarily unavailable", re.I)

POOL = None
LEADER = threading.Event()        # set while this copy of the backend may do the work
WAKE_GEN, WAKE_PUB = threading.Event(), threading.Event()
ACTIVE: set[int] = set()          # posts being made or posted by this process right now
STOP = threading.Event()


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def mail_hour() -> int:
    return max(0, min(23, _int("MORNING_MAIL_HOUR", 8)))


def now_local() -> datetime:
    return datetime.now(business._offset())


# ---------------- putting work in the queues ----------------
def queue_generation(conn, job_id: int) -> None:
    conn.execute("UPDATE content_jobs SET gen_state='queued', gen_queued_at=NOW(), gen_finished_at=NULL, gen_attempts=0 WHERE id=%s", (job_id,))


def queue_publish(conn, job_id: int, after: datetime | None = None) -> None:
    conn.execute("UPDATE content_jobs SET pub_state='queued', pub_after=%s, pub_attempts=0 WHERE id=%s "
                 "AND pub_state IS DISTINCT FROM 'running'", (after, job_id))


def place_in_line(conn, job_id: int) -> int:
    """How many posts are waiting before this one (0 = it is next or already being made)."""
    return conn.execute("SELECT COUNT(*) AS n FROM content_jobs a JOIN content_jobs b ON b.id=%s "
                        "WHERE a.gen_state='queued' AND b.gen_state='queued' AND a.gen_queued_at < b.gen_queued_at",
                        (job_id,)).fetchone()["n"]


# ---------------- 1. making posts ----------------
def _claim_generation():
    with POOL.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (CLAIM_LOCK,))
        return conn.execute(
            "UPDATE content_jobs SET gen_state='running', gen_started_at=NOW(), gen_attempts=gen_attempts+1 WHERE id = ("
            " SELECT j.id FROM content_jobs j WHERE j.gen_state='queued' AND j.status='generating' AND NOT EXISTS ("
            "   SELECT 1 FROM content_jobs r WHERE r.owner_id=j.owner_id AND r.gen_state='running')"
            " ORDER BY j.gen_queued_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id", ()).fetchone()


def _make(job_id: int) -> None:
    """Makes one post. Ends at once when the user cancels it: a request that is still open is left alone and its answer thrown away."""
    work = run_control.start(job_id, run_agent, POOL, job_id)
    latest = time.monotonic() + run_control.minutes() * 60
    while work.is_alive():
        work.join(1)
        try:
            with POOL.connection() as conn:
                row = conn.execute("SELECT gen_state FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
        except Exception:
            continue                      # the database is away for a moment
        if not row or row["gen_state"] != "running":
            run_control.stop(job_id)
            return
        if time.monotonic() > latest:
            run_control.stop(job_id)
            out_of_time(POOL, job_id)
            return


def _generation_loop():
    while not STOP.is_set():
        job = None
        try:
            job = _claim_generation() if LEADER.is_set() else None
            if not job:
                WAKE_GEN.wait(3)
                WAKE_GEN.clear()
                continue
            ACTIVE.add(job["id"])
            _make(job["id"])
        except Exception as e:
            print(f"[worker] making a post failed: {type(e).__name__}: {e}")
            STOP.wait(3)
        finally:
            if job:
                ACTIVE.discard(job["id"])
                try:
                    with POOL.connection() as conn:
                        conn.execute("UPDATE content_jobs SET gen_state='done' WHERE id=%s AND gen_state='running'", (job["id"],))
                except Exception as e:
                    print(f"[worker] could not close post {job['id']}: {e}")
                WAKE_GEN.set()
                _keep_media()


def _keep_media() -> None:
    try:
        media_store.keep(POOL)
    except Exception as e:                 # the next round tries again; the files are still in the storage folder
        print(f"[storage] not saved in the database yet: {type(e).__name__}: {str(e)[:150]}")


def _renew() -> None:
    try:
        social_oauth.renew_sign_ins(POOL)
    except Exception as e:
        print(f"[sign-in] renewing stopped: {type(e).__name__}: {str(e)[:150]}")


def _tidy_media() -> None:
    try:
        n = media_store.tidy(POOL)
        if n:
            print(f"[storage] {n} old working copies removed, the originals are in the database")
    except Exception as e:
        print(f"[storage] tidy: {type(e).__name__}: {str(e)[:150]}")


# ---------------- 2. posting ----------------
def _claim_publish():
    with POOL.connection() as conn:
        return conn.execute(
            "UPDATE content_jobs SET pub_state='running', pub_attempts=pub_attempts+1 WHERE id = ("
            " SELECT id FROM content_jobs WHERE pub_state='queued' AND (pub_after IS NULL OR pub_after <= NOW())"
            " ORDER BY COALESCE(pub_after, updated_at) LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING id, owner_id, pub_attempts, status", ()).fetchone()


def _publish_one(job: dict) -> None:
    jid, uid = job["id"], job["owner_id"]
    if job["status"] not in ("approved", "partly_failed"):
        return
    with POOL.connection() as conn:
        aid = conn.execute("SELECT adminid FROM users WHERE userid=%s", (uid,)).fetchone()["adminid"]
        if not daily.take_publish(conn, uid, aid, jid):
            t = now_local() + timedelta(days=1)
            t = t.replace(hour=NEXT_DAY_HOUR, minute=0, second=0, microsecond=0)
            conn.execute("UPDATE content_jobs SET pub_state='queued', pub_after=%s, pub_attempts=0 WHERE id=%s", (t, jid))
            notify(conn, "user", uid, "posted", "pending", jid,
                   f"POST ID: {post_code(jid)} is approved, but today's posting limit is used up. "
                   f"It will be posted by itself on {t:%d-%m-%Y} at {t:%H:%M}.")
            return
    out = publish_job(POOL, jid)
    with POOL.connection() as conn:
        if not out["ok"]:
            daily.refund_publish(conn, jid)
        retry = get_system(POOL)["automation"].get("auto_retry", True) and \
            (get_workspace(POOL).get("automation") or {}).get("auto_reschedule", True)
        if out["bad"] and retry and job["pub_attempts"] < MAX_AUTO_TRIES and all(TRY_AGAIN.search(e) for e in out["errors"]):
            conn.execute("UPDATE content_jobs SET pub_state='queued', pub_after=NOW() + make_interval(mins => %s) WHERE id=%s",
                         (10 * job["pub_attempts"], jid))    # the platform was only busy: try the failed ones again


def _publish_loop():
    while not STOP.is_set():
        job = None
        try:
            job = _claim_publish() if LEADER.is_set() else None
            if not job:
                WAKE_PUB.wait(3)
                WAKE_PUB.clear()
                continue
            ACTIVE.add(job["id"])
            _publish_one(job)
        except Exception as e:
            print(f"[worker] posting failed: {type(e).__name__}: {e}")
            STOP.wait(3)
        finally:
            if job:
                ACTIVE.discard(job["id"])
                try:
                    with POOL.connection() as conn:
                        conn.execute("UPDATE content_jobs SET pub_state='done' WHERE id=%s AND pub_state='running'", (job["id"],))
                except Exception as e:
                    print(f"[worker] could not close posting of {job['id']}: {e}")


# ---------------- 3. the calendar ----------------
def queue_due_posts() -> int:
    if not get_system(POOL)["automation"].get("scheduled_publishing", True):
        return 0
    with POOL.connection() as conn:
        n = conn.execute("UPDATE content_jobs SET pub_state='queued', pub_after=NULL, pub_attempts=0 "
                         "WHERE status='approved' AND scheduled_at IS NOT NULL AND scheduled_at <= NOW() AND pub_state IS NULL").rowcount
    if n:
        WAKE_PUB.set()
    return n


# ---------------- 4. the morning emails ----------------
def day_posts(conn, uid: int, day: date) -> list[dict]:
    """Everything that was posted (or tried) for this user on that day."""
    a, b = business._bounds(day)
    rows = conn.execute(
        "SELECT p.job_id, p.platform, p.account_name, p.brand_name, p.status, p.error, p.attempted_at, "
        "COALESCE(j.seo_title, LEFT(j.instruction, 80)) AS title "
        "FROM platform_posts p JOIN content_jobs j ON j.id=p.job_id WHERE j.owner_id=%s AND p.status IN ('posted','simulated','failed') "
        "AND p.attempted_at >= %s AND p.attempted_at < %s ORDER BY p.attempted_at, p.id", (uid, a, b)).fetchall()
    out: dict[int, dict] = {}
    for r in rows:
        x = out.setdefault(r["job_id"], {"id": r["job_id"], "code": post_code(r["job_id"]), "title": r["title"], "business": r["brand_name"] or "",
                                         "time": business._loc(r["attempted_at"]).strftime("%H:%M"), "lines": []})
        name = f"{NAMES.get(r['platform'], r['platform'])} {r['account_name'] or ''}".strip()
        ok = r["status"] != "failed"
        text = f"{name}: posted" + (" (test mode, nothing went live)" if r["status"] == "simulated" else "") if ok else \
            f"{name}: failed. Reason: {r['error'] or 'unknown'}"
        x["lines"].append((text, ok))
    for x in out.values():
        good = sum(1 for _, ok in x["lines"] if ok)
        x["result"] = "posted" if good == len(x["lines"]) else ("failed" if not good else "partly")
    return list(out.values())


def _claim_digest(uid: int, day: date, n: int) -> bool:
    with POOL.connection() as conn:
        return bool(conn.execute(
            "INSERT INTO user_digests (user_id, day, posts, attempts) VALUES (%s,%s,%s,1) "
            "ON CONFLICT (user_id, day) DO UPDATE SET status='sending', attempts=user_digests.attempts+1, updated_at=NOW() "
            "WHERE user_digests.status='failed' AND user_digests.attempts < 4 AND user_digests.updated_at < NOW() - INTERVAL '15 minutes' "
            "RETURNING user_id", (uid, day, n)).fetchone())


def send_user_digests(day: date) -> int:
    """One email per user who had posts on that day. The line in user_digests is written first, so it is never sent twice."""
    a, b = business._bounds(day)
    with POOL.connection() as conn:
        users = conn.execute(
            "SELECT DISTINCT u.userid, u.userfullname, u.useremail, (s.settings->'notifications'->>'email') AS wants "
            "FROM platform_posts p JOIN content_jobs j ON j.id=p.job_id JOIN users u ON u.userid=j.owner_id "
            "LEFT JOIN account_settings s ON s.account_kind='user' AND s.account_id=u.userid "
            "LEFT JOIN user_digests d ON d.user_id=u.userid AND d.day=%s "
            "WHERE p.status IN ('posted','simulated','failed') AND p.attempted_at >= %s AND p.attempted_at < %s "
            "AND u.status='active' AND (d.status IS NULL OR d.status='failed')", (day, a, b)).fetchall()
    sent = 0
    for u in users:
        if u["wants"] == "false":      # Settings > Notifications > Email is switched off
            continue
        with POOL.connection() as conn:
            posts = day_posts(conn, u["userid"], day)
        if not posts or not _claim_digest(u["userid"], day, len(posts)):
            continue
        ok, err = email_day_summary(POOL, u["userfullname"], u["useremail"], day.strftime("%d-%m-%Y"), posts)
        with POOL.connection() as conn:
            conn.execute("UPDATE user_digests SET status=%s, error=%s, updated_at=NOW() WHERE user_id=%s AND day=%s",
                         ("sent" if ok else "failed", None if ok else err[:500], u["userid"], day))
        sent += int(ok)
    return sent


_mail_note = {"day": None}


def morning_mails() -> None:
    now = now_local()
    if now.hour < mail_hour():
        return
    day = now.date() - timedelta(days=1)
    if not smtp_ready(POOL):
        if _mail_note["day"] != day:
            print("[mail] the morning emails are waiting: SMTP is not set up (System Settings > Email)")
            _mail_note["day"] = day
        return
    send_user_digests(day)
    if _int("REPORT_EMAIL_HOUR", 0) >= 0:      # -1 = no report email (the Excel can always be downloaded)
        ok, err = business.email_report(day)
        if not ok:
            print(f"[mail] daily report not sent: {err}")


# ---------------- starting, and carrying on after a stop ----------------
def recover() -> None:
    """After a crash or a restart: unfinished posts are made again (once), unfinished posting is never repeated by itself."""
    mine = list(ACTIVE) or [0]
    with POOL.connection() as conn:
        conn.execute("UPDATE job_steps SET status='failed', output='{\"error\": \"The backend stopped here. Trying again.\"}'::jsonb "
                     "WHERE status='running' AND job_id IN (SELECT id FROM content_jobs WHERE gen_state='running' AND NOT (id = ANY(%s)))", (mine,))
        conn.execute("UPDATE content_jobs SET gen_state='queued' WHERE status='generating' AND gen_state='running' "
                     "AND gen_attempts < 2 AND NOT (id = ANY(%s))", (mine,))
        dead = conn.execute("UPDATE content_jobs SET gen_state='done', status='failed', gen_finished_at=NOW(), updated_at=NOW() WHERE status='generating' "
                            "AND NOT (id = ANY(%s)) AND (gen_state IS NULL OR gen_state IN ('running','done')) "
                            "AND updated_at < NOW() - INTERVAL '1 minute' RETURNING id", (mine,)).fetchall()
        for d in dead:
            conn.execute("INSERT INTO job_steps (job_id, step_no, tool_name, status, output) VALUES (%s, "
                         "(SELECT COALESCE(MAX(step_no),0)+1 FROM job_steps WHERE job_id=%s), 'agent_error', 'failed', "
                         "'{\"error\": \"The backend was stopped while this post was made. Please run it again.\"}'::jsonb)", (d["id"], d["id"]))
        for p in conn.execute("UPDATE content_jobs SET status='partly_failed', pub_state='done', first_publish_at=COALESCE(first_publish_at, NOW()), "
                              "updated_at=NOW() WHERE status='publishing' AND NOT (id = ANY(%s)) RETURNING id, owner_id", (mine,)).fetchall():
            notify(conn, "user", p["owner_id"], "posted", "pending", p["id"],
                   f"POST ID: {post_code(p['id'])}: the backend stopped while posting. Look at your accounts, then open Pending Actions.")
        conn.execute("UPDATE content_jobs SET pub_state='queued' WHERE pub_state='running' AND status IN ('approved','partly_failed') "
                     "AND first_publish_at IS NULL AND NOT (id = ANY(%s))", (mine,))
        conn.execute("UPDATE content_jobs SET pub_state='done' WHERE pub_state='running' AND NOT (id = ANY(%s))", (mine,))
    for d in dead:
        settle(POOL, d["id"], failed=True)


def _leader_loop(url: str):
    """Holds the database lock. When the connection breaks, the work pauses until the lock is held again."""
    conn = None
    last = {"due": 0.0, "mail": 0.0, "keep": 0.0, "tidy": time.time(), "renew": time.time() - 43200 + 120}
    while not STOP.is_set():
        try:
            if conn is None:
                conn = psycopg.connect(url, autocommit=True, connect_timeout=10)
            if not LEADER.is_set():
                if conn.execute("SELECT pg_try_advisory_lock(%s)", (LEADER_LOCK,)).fetchone()[0]:
                    recover()
                    LEADER.set()
                    print("[worker] ready: queue, calendar and morning emails are running in this process")
            else:
                conn.execute("SELECT 1")
            if LEADER.is_set():
                t = time.time()
                if t - last["due"] >= 30:
                    last["due"] = t
                    queue_due_posts()
                if t - last["keep"] >= 60:
                    last["keep"] = t
                    threading.Thread(target=_keep_media, daemon=True).start()
                if t - last["tidy"] >= 3600:
                    last["tidy"] = t
                    threading.Thread(target=_tidy_media, daemon=True).start()
                if t - last["renew"] >= 43200:
                    last["renew"] = t
                    threading.Thread(target=_renew, daemon=True).start()
                if t - last["mail"] >= 300:
                    last["mail"] = t
                    threading.Thread(target=_mail_once, daemon=True).start()
        except Exception as e:
            print(f"[worker] waiting for the database: {type(e).__name__}: {str(e)[:150]}")
            LEADER.clear()
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            conn = None
        STOP.wait(5)
    if conn is not None:
        conn.close()


_mail_busy = threading.Lock()


def _mail_once():
    if _mail_busy.acquire(blocking=False):
        try:
            morning_mails()
        except Exception as e:
            print(f"[mail] morning emails stopped: {type(e).__name__}: {e}")
        finally:
            _mail_busy.release()


def start(pool, url: str) -> None:
    global POOL
    POOL = pool
    STOP.clear()
    if os.environ.get("BACKGROUND_WORK", "1") == "0":
        print("[worker] switched off (BACKGROUND_WORK=0)")
        return
    for i in range(max(1, min(20, _int("GENERATION_WORKERS", 3)))):
        threading.Thread(target=_generation_loop, daemon=True, name=f"make-{i + 1}").start()
    for i in range(max(1, min(10, _int("PUBLISH_WORKERS", 2)))):
        threading.Thread(target=_publish_loop, daemon=True, name=f"post-{i + 1}").start()
    threading.Thread(target=_leader_loop, args=(url,), daemon=True, name="calendar").start()


def stop() -> None:
    STOP.set()
    LEADER.clear()
    WAKE_GEN.set()
    WAKE_PUB.set()


