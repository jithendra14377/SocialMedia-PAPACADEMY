"""Posts APPROVED content to each user's connected social accounts, right after the admin approves.
- A connection made with the real "Connect" (sign-in on the platform's own page) is mode='live': it posts for real.
- A connection made the old way (typing a name) is mode='test': simulated while PUBLISH_MODE=dry_run,
  refused when PUBLISH_MODE=live (so test accounts can never pretend to be real)."""
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
from psycopg.types.json import Jsonb

import fit_media
import media_store
from agent import PLATFORMS
from brands import refresh_auto, targets
from social_adapters import ADAPTERS, Post, Skip
from social_oauth import access_token, public_base

STORAGE_DIR = Path(__file__).resolve().parent / "storage"
NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube",
         "linkedin": "LinkedIn", "x": "X (Twitter)", "tiktok": "TikTok"}


def publish_mode() -> str:
    return "live" if os.environ.get("PUBLISH_MODE", "dry_run").strip().lower() == "live" else "dry_run"


def post_code(job_id: int) -> str:
    return f"POST-{100000 + job_id}"


def notify(conn, recipient_kind, recipient_id, ntype, tab, job_id, text):
    conn.execute(
        "INSERT INTO notifications (recipient_kind, recipient_id, kind, tab, job_id, text) VALUES (%s,%s,%s,%s,%s,%s)",
        (recipient_kind, recipient_id, ntype, tab, job_id, text),
    )


def notify_admins(conn, ntype, tab, job_id, text, user_id=None):
    """Tells the admin who owns this user (found from the post, or from user_id).
    A user with no admin (signed up alone) goes to the super admins."""
    owner = None
    if job_id:
        owner = conn.execute("SELECT u.adminid FROM content_jobs j JOIN users u ON u.userid = j.owner_id "
                             "WHERE j.id=%s", (job_id,)).fetchone()
    elif user_id:
        owner = conn.execute("SELECT adminid FROM users WHERE userid=%s", (user_id,)).fetchone()
    aid = owner["adminid"] if owner else None
    if aid:
        notify(conn, "admin", aid, ntype, tab, job_id, text)
        return
    for r in conn.execute("SELECT superadminid FROM superadmins WHERE is_active").fetchall():
        notify(conn, "superadmin", r["superadminid"], ntype, tab, job_id, text)


MOVING = ("instagram", "youtube", "tiktok")   # when the user picked a picture AND the video: these get the video, the others the picture


def for_platform(platform, images, video):
    if images and video:
        return ([], video) if platform in MOVING else (images, None)
    return images, video


def _media(conn, job_id):
    """The files that go out. The user's own choice (selected_asset_ids) is followed exactly."""
    sel = set((conn.execute("SELECT selected_asset_ids AS s FROM content_jobs WHERE id=%s", (job_id,)).fetchone() or {}).get("s") or [])
    images, video = [], None
    for a in conn.execute("SELECT id, kind, storage_path FROM assets WHERE job_id=%s ORDER BY id", (job_id,)).fetchall():
        if sel and a["id"] not in sel:
            continue
        f = media_store.here(STORAGE_DIR / a["storage_path"])
        if not f:
            continue
        if a["kind"] == "video" and video is None:
            video = (a["id"], f)
        elif a["kind"] == "image":
            images.append((a["id"], f))
    return images, video


def _label(acct) -> str:
    return f"{NAMES[acct['platform']]} {acct['account_name']}"


def _too_many(conn, acct) -> str | None:
    """The platforms' own daily limits, checked before we send, so a post is not lost inside an error."""
    if acct["platform"] == "instagram":     # per Instagram account, moving 24 hours
        cap = int(os.environ.get("INSTAGRAM_DAILY_LIMIT", "50"))
        n = conn.execute("SELECT COUNT(*) AS n FROM platform_posts WHERE platform='instagram' AND status='posted' "
                         "AND connection_id=%s AND posted_at > NOW() - INTERVAL '24 hours'", (acct["id"],)).fetchone()["n"]
        if n >= cap:
            return f"Instagram allows {cap} posts in 24 hours for one account. Try again tomorrow."
    if acct["platform"] == "youtube":       # one number for our whole app, starts again at midnight in California
        cap = int(os.environ.get("YOUTUBE_DAILY_UPLOADS", "100"))
        n = conn.execute("SELECT COUNT(*) AS n FROM platform_posts WHERE platform='youtube' AND status='posted' AND posted_at >= "
                         "date_trunc('day', NOW() AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles'").fetchone()["n"]
        if n >= cap:
            return f"The app reached YouTube's limit of {cap} uploads a day. It starts again in the afternoon (India time)."
    return None


def _save_result(conn, job_id, key, p, acct, status, ext, err):
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO platform_posts (job_id, platform, target, connection_id, account_name, brand_name, status, "
        "external_id, error, posted_at, attempted_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (job_id, platform, target) DO UPDATE SET status=EXCLUDED.status, "
        "external_id=EXCLUDED.external_id, error=EXCLUDED.error, posted_at=EXCLUDED.posted_at, "
        "account_name=EXCLUDED.account_name, brand_name=EXCLUDED.brand_name, attempted_at=EXCLUDED.attempted_at",
        (job_id, p, key, acct["id"] if acct else None, acct["account_name"] if acct else None,
         acct["brand_name"] if acct else None, status, ext, err,
         now if status in ("posted", "simulated") else None, now))


# Errors after which nothing went out and that pass by themselves: worker.py tries these accounts again after 10 and 20 minutes
TRY_AGAIN = re.compile(r"HTTP 429|rate.?limit|request limit|too many requests|too many calls|ConnectError|ConnectTimeout|name resolution|getaddrinfo|"
                       r"temporarily unavailable|is still processing", re.I)


def checks(conn, job_id: int) -> list[dict]:
    """What will happen on every account, looked at BEFORE the post goes out: [{platform, account, ok, text}].
    ok False = it would fail, the text says what to do. Shown to the user before sending and to the admin before approving."""
    job = conn.execute("SELECT id, owner_id, seo_title, description, hashtags, copy_by_platform, post_format, scheduled_platform FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
    t = targets(conn, job_id)
    if t["needs_choice"]:
        return [{"platform": "", "account": "", "ok": False, "text": "Choose the business this post is for."}]
    images, video = _media(conn, job_id)
    out, only = [], job["scheduled_platform"] if job["scheduled_platform"] in PLATFORMS else None
    now = datetime.now(timezone.utc)
    for a in t["accounts"]:
        p = a["platform"]
        if only and p != only:
            continue
        pics, clip = for_platform(p, images, video)
        bad, good = "", ""
        if a["mode"] != "live":
            bad = "" if publish_mode() == "dry_run" else "This account is connected in test mode only. Open Integrations, Disconnect, then Connect."
            good = "Test mode: nothing goes live."
        elif p not in ADAPTERS:
            bad = f"Real posting to {NAMES[p]} is not available."
        elif a["expires_at"] and a["expires_at"] <= now and not a["refresh_enc"]:
            bad = "The sign-in ended. Open Integrations, Disconnect, then Connect again."
        elif p == "instagram" and not public_base().startswith("https://"):
            bad = "PUBLIC_BASE_URL in .env must be your public https address, because Instagram downloads the picture from there. Tell the owner of the app."
        elif p in ("instagram", "youtube") and not pics and not clip:
            bad = f"{NAMES[p]} needs a picture or a video."
        elif clip and fit_media.video_problem(clip[1], p):
            bad = fit_media.video_problem(clip[1], p)
        else:
            bad = _too_many(conn, a) or ""
        if not bad and not good:
            what = "the video" if clip else f"a carousel of {min(len(pics), 10)} pictures" if len(pics) > 1 and p in ("instagram", "facebook", "linkedin") else \
                f"{min(len(pics), 4)} pictures" if len(pics) > 1 and p == "x" else "a slideshow Short from the pictures" if pics and p == "youtube" else "the picture" if pics else "the text"
            length = len(Post(job=job, account_id="", token="").caption(p))
            good = f"Ready: {what} and a caption of {length} characters."
        out.append({"platform": p, "account": a["account_name"], "ok": not bad, "text": bad or good})
    return out or [{"platform": "", "account": "", "ok": False, "text": "No social media account is connected for this business. Open Integrations and connect one."}]


STOPPED = "The backend stopped while posting here. Look at the account first, then press Post now if the post is not there."


def _publish(pool, job_id, only_busy=False):
    mode, code = publish_mode(), post_code(job_id)
    with pool.connection() as conn:
        job = conn.execute(
            "SELECT id, owner_id, status, seo_title, description, hashtags, copy_by_platform, post_format, brand_ids, scheduled_platform "
            "FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
        if not job or job["status"] not in ("approved", "partly_failed"):
            return  # only approved content is ever posted
    if not job["brand_ids"]:
        refresh_auto(pool, job_id)  # old posts from before businesses: decide now
    with pool.connection() as conn:
        import business
        stop = business.publish_block(conn, job["owner_id"])
        if stop:  # Super Admin restriction: nothing is posted, the post stays approved
            notify(conn, "user", job["owner_id"], "posted", "pending", job_id,
                   f"POST ID: {code} is approved but was not posted: {stop}.")
            return
        t = targets(conn, job_id)
        if t["needs_choice"]:
            notify(conn, "user", job["owner_id"], "posted", "pending", job_id,
                   f"POST ID: {code} is approved but was not posted: it is not clear which of your businesses it is for. "
                   "Ask the admin to choose the business.")
            return
        accounts = t["accounts"]  # only the accounts of the chosen business(es)
        only = job["scheduled_platform"] if job["scheduled_platform"] in PLATFORMS else None
        if only:   # planned in the calendar for one platform
            accounts = [a for a in accounts if a["platform"] == only]
        biz = ", ".join(b["name"] for b in t["chosen"])
        rows = conn.execute("SELECT platform, target FROM platform_posts WHERE job_id=%s AND status='posted'",
                            (job_id,)).fetchall()
        done = {r["target"] for r in rows}
        # An automatic second try is only for accounts where the platform was busy. The others keep their reason and wait for the user
        lost = {r["target"]: r for r in conn.execute("SELECT target, platform, account_name, error FROM platform_posts WHERE job_id=%s AND status='failed'", (job_id,)).fetchall()
                if only_busy and not TRY_AGAIN.search(r["error"] or "")}
        done_old = {r["platform"] for r in rows if r["target"] == ""}  # posted before this update (one per platform)
        images, video = _media(conn, job_id)
        conn.execute("UPDATE content_jobs SET status='publishing', updated_at=NOW() WHERE id=%s", (job_id,))

    results = {}  # target -> (platform, account row or None, status, external id, note)
    for p in PLATFORMS:
        mine = [a for a in accounts if a["platform"] == p]
        if not mine and p not in done_old and (not only or p == only):
            results[f"none:{p}"] = (p, None, "skipped", None, "Not connected")
    for acct in accounts:
        p, key = acct["platform"], f"acc:{acct['id']}"
        if key in done or key in lost or acct["platform"] in done_old:
            continue  # "Post now" after a partial failure never posts twice to the same account
        try:
            if acct["mode"] == "live":
                adapter = ADAPTERS.get(p)
                if not adapter:
                    raise RuntimeError(f"Real posting to {NAMES[p]} is not available.")
                pics, clip = for_platform(p, images, video)
                pics, clip = fit_media.pictures(pics, p), fit_media.video(clip) if clip else None
                wrong = fit_media.video_problem(clip[1], p) if clip else ""
                if wrong:
                    raise RuntimeError(wrong)
                post = Post(job=job, account_id=acct["external_id"], token=access_token(pool, acct),
                            images=pics, video=clip)
                with pool.connection() as conn:
                    full = _too_many(conn, acct)
                    if full:
                        raise RuntimeError(full)
                    _save_result(conn, job_id, key, p, acct, "failed", None, STOPPED)   # replaced by the real result below
                out = adapter(post)  # the post id, or (post id, note) e.g. YouTube slideshow Short
                ext, note = out if isinstance(out, tuple) else (out, None)
                results[key] = (p, acct, "posted", ext, note)
            elif mode == "dry_run":
                results[key] = (p, acct, "simulated", f"TEST-{p[:2].upper()}-{job_id}-{acct['id']}", None)
            else:
                raise RuntimeError("Connected in test mode only. Open Integrations, Disconnect, then Connect again to sign in for real.")
        except Skip as e:
            results[key] = (p, acct, "skipped", None, str(e)[:300])
        except Exception as e:
            print(f"[publisher] job {job_id} {p} {acct['account_name']}: {e!r}")
            text = str(e) or type(e).__name__
            results[key] = (p, acct, "failed", None, (text if len(text) > 12 and not isinstance(e, httpx.TransportError) else f"{NAMES[p]} could not be reached ({type(e).__name__}).")[:300])
        with pool.connection() as conn:   # saved at once: a crash later can never lead to posting twice
            _save_result(conn, job_id, key, *results[key])

    ok = [_label(r[1]) for r in results.values() if r[2] in ("posted", "simulated")]
    ok_n = len(ok) + len(done) + len(done_old)
    bad = [_label(r[1]) for r in results.values() if r[2] == "failed"] + [f"{NAMES[r['platform']]} {r['account_name'] or ''}".strip() for r in lost.values()]
    not_conn = [NAMES[r[0]] for r in results.values() if r[1] is None]
    other_skips = [r[4] for r in results.values() if r[2] == "skipped" and r[1] is not None]
    final = "partly_failed" if bad else ("published" if ok_n else "approved")
    note = " (test mode: simulated, nothing went live)" if any(r[2] == "simulated" for r in results.values()) else ""
    for_biz = f" for {biz}" if biz else ""

    if ok_n and not bad:
        text = f"POST ID: {code} was posted{for_biz} to {', '.join(ok) or 'all its accounts'}{note}."
    elif ok_n:
        text = f"POST ID: {code} was posted{for_biz} to {', '.join(ok)}{note}, but failed on {', '.join(bad)}. Open Pending Actions to see why."
    elif bad:
        text = f"POST ID: {code} could not be posted{for_biz}: {', '.join(bad)} failed. Open Pending Actions to see why."
    elif biz:
        text = f"POST ID: {code} is approved but was not posted: {biz} has no connected accounts. Open Integrations and link accounts to it."
    else:
        text = f"POST ID: {code} is approved but was not posted: no social media account is connected. Open Integrations and connect first."
    for r in results.values():
        if r[2] == "posted" and r[4]:
            text += f" {_label(r[1])}: {r[4]}"
    if ok_n:
        if not_conn:
            text += f" Not posted to {', '.join(not_conn)} (not connected{for_biz})."
        for extra in other_skips:
            text += f" {extra}"

    tried = bool(ok_n or bad)
    with pool.connection() as conn:
        conn.execute("DELETE FROM platform_posts WHERE job_id=%s AND target LIKE 'none:%%'", (job_id,))
        for key, r in results.items():
            if r[1] is None:
                _save_result(conn, job_id, key, *r)
        if tried:   # the day of the first try is the day of this post in every report
            conn.execute("UPDATE content_jobs SET first_publish_at=COALESCE(first_publish_at, NOW()) WHERE id=%s", (job_id,))
        conn.execute("UPDATE content_jobs SET status=%s, updated_at=NOW() WHERE id=%s", (final, job_id))
        conn.execute("INSERT INTO audit_log (action, job_id, detail, admin_id) "
                     "VALUES ('job_posted',%s,%s,(SELECT adminid FROM users WHERE userid=%s))",
                     (job_id, Jsonb({"mode": mode, "business": biz, "ok": ok, "failed": bad, "not_connected": not_conn}),
                      job["owner_id"]))
        notify(conn, "user", job["owner_id"], "posted", "pending", job_id, text)
    # No email here: the user gets one email the next morning with every post of the day (worker.py)
    return {"ok": ok_n, "bad": len(bad), "again": any(r[2] == "failed" and TRY_AGAIN.search(r[4] or "") for r in results.values())}


def publish_job(pool, job_id, only_busy=False) -> dict:
    """Called by the queue in worker.py. Returns how many accounts worked and failed."""
    try:
        return _publish(pool, job_id, only_busy) or {"ok": 0, "bad": 0, "again": False}
    except Exception as e:
        print(f"[publisher] job {job_id} crashed: {e!r}")
        with pool.connection() as conn:
            tried = conn.execute("SELECT 1 FROM platform_posts WHERE job_id=%s AND status IN ('posted','simulated','failed')", (job_id,)).fetchone()
            conn.execute("UPDATE content_jobs SET status=%s, first_publish_at=CASE WHEN %s THEN COALESCE(first_publish_at, NOW()) "
                         "ELSE first_publish_at END, updated_at=NOW() WHERE id=%s AND status='publishing'",
                         ("partly_failed" if tried else "approved", bool(tried), job_id))
    return {"ok": 0, "bad": 0, "again": False}
