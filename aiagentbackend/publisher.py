"""Posts APPROVED content to each user's connected social accounts, right after the admin approves.
- A connection made with the real "Connect" (sign-in on the platform's own page) is mode='live': it posts for real.
- A connection made the old way (typing a name) is mode='test': simulated while PUBLISH_MODE=dry_run,
  refused when PUBLISH_MODE=live (so test accounts can never pretend to be real)."""
import os
from datetime import datetime, timezone
from pathlib import Path

from psycopg.types.json import Jsonb

from agent import PLATFORMS
from brands import refresh_auto, targets
from social_adapters import ADAPTERS, Post, Skip
from social_oauth import access_token
from settings_mail import email_post_result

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


def _media(conn, job_id):
    images, video = [], None
    root = STORAGE_DIR.resolve()
    for a in conn.execute("SELECT id, kind, storage_path FROM assets WHERE job_id=%s ORDER BY id", (job_id,)).fetchall():
        f = (STORAGE_DIR / a["storage_path"]).resolve()
        if not (f.is_relative_to(root) and f.is_file()):
            continue
        if a["kind"] == "video" and video is None:
            video = (a["id"], f)
        elif a["kind"] == "image":
            images.append((a["id"], f))
    return images, video


def _label(acct) -> str:
    return f"{NAMES[acct['platform']]} {acct['account_name']}"


def _publish(pool, job_id):
    mode, code = publish_mode(), post_code(job_id)
    with pool.connection() as conn:
        job = conn.execute(
            "SELECT id, owner_id, status, seo_title, description, hashtags, copy_by_platform, brand_ids "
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
        biz = ", ".join(b["name"] for b in t["chosen"])
        rows = conn.execute("SELECT platform, target FROM platform_posts WHERE job_id=%s AND status='posted'",
                            (job_id,)).fetchall()
        done = {r["target"] for r in rows}
        done_old = {r["platform"] for r in rows if r["target"] == ""}  # posted before this update (one per platform)
        images, video = _media(conn, job_id)
        conn.execute("UPDATE content_jobs SET status='publishing', updated_at=NOW() WHERE id=%s", (job_id,))

    results = {}  # target -> (platform, account row or None, status, external id, note)
    for p in PLATFORMS:
        mine = [a for a in accounts if a["platform"] == p]
        if not mine and p not in done_old:
            results[f"none:{p}"] = (p, None, "skipped", None, "Not connected")
    for acct in accounts:
        p, key = acct["platform"], f"acc:{acct['id']}"
        if key in done or acct["platform"] in done_old:
            continue  # "Post now" after a partial failure never posts twice to the same account
        try:
            if acct["mode"] == "live":
                adapter = ADAPTERS.get(p)
                if not adapter:
                    raise RuntimeError(f"Real posting to {NAMES[p]} is not available.")
                post = Post(job=job, account_id=acct["external_id"], token=access_token(pool, acct),
                            images=images, video=video)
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
            results[key] = (p, acct, "failed", None, str(e)[:300])

    ok = [_label(r[1]) for r in results.values() if r[2] in ("posted", "simulated")]
    ok_n = len(ok) + len(done) + len(done_old)
    bad = [_label(r[1]) for r in results.values() if r[2] == "failed"]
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

    now = datetime.now(timezone.utc)
    with pool.connection() as conn:
        conn.execute("DELETE FROM platform_posts WHERE job_id=%s AND target LIKE 'none:%%'", (job_id,))
        for key, (p, acct, status, ext, err) in results.items():
            conn.execute(
                "INSERT INTO platform_posts (job_id, platform, target, connection_id, account_name, brand_name, status, "
                "external_id, error, posted_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (job_id, platform, target) DO UPDATE SET status=EXCLUDED.status, "
                "external_id=EXCLUDED.external_id, error=EXCLUDED.error, posted_at=EXCLUDED.posted_at, "
                "account_name=EXCLUDED.account_name, brand_name=EXCLUDED.brand_name",
                (job_id, p, key, acct["id"] if acct else None, acct["account_name"] if acct else None,
                 acct["brand_name"] if acct else None, status, ext, err,
                 now if status in ("posted", "simulated") else None),
            )
        conn.execute("UPDATE content_jobs SET status=%s, updated_at=NOW() WHERE id=%s", (final, job_id))
        conn.execute("INSERT INTO audit_log (action, job_id, detail, admin_id) "
                     "VALUES ('job_posted',%s,%s,(SELECT adminid FROM users WHERE userid=%s))",
                     (job_id, Jsonb({"mode": mode, "business": biz, "ok": ok, "failed": bad, "not_connected": not_conn}),
                      job["owner_id"]))
        notify(conn, "user", job["owner_id"], "posted", "pending", job_id, text)
        owner = conn.execute("SELECT userfullname, useremail FROM users WHERE userid=%s", (job["owner_id"],)).fetchone()
    # Email the user: "POST-100123 was posted successfully to all social media platforms" (or what failed)
    lines = [{"platform": NAMES.get(p, p), "account": acct["account_name"] if acct else "", "status": status,
              "external_id": ext, "error": err} for (p, acct, status, ext, err) in results.values() if acct]
    if owner and lines:
        email_post_result(pool, owner["userfullname"], owner["useremail"], code, job.get("seo_title") or "", lines)


def publish_job(pool, job_id):
    try:
        _publish(pool, job_id)
    except Exception as e:
        print(f"[publisher] job {job_id} crashed: {e!r}")
        with pool.connection() as conn:
            conn.execute("UPDATE content_jobs SET status='approved', updated_at=NOW() WHERE id=%s AND status='publishing'", (job_id,))
