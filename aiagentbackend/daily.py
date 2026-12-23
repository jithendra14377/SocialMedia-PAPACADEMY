"""Daily limits and credits (Part E).

Making and posting are counted apart. Each kind has its own daily number per user:
    draft    a new post the agent makes            image / video   pictures and videos the AI makes
    submit   a post sent to the admin              publish         a post that goes out to social media

How a credit moves (table usage_ledger):
    1. When the work starts, the images and the video of that post are RESERVED, so ten requests sent at the same
       moment cannot pass the limit together.
    2. When the agent finishes, only what was really made stays counted. What failed is given back.
    3. Deleting or cancelling a draft gives nothing back: the pictures were already made.
    4. Sending the same post again after the admin revoked it does not use a second "submit" on that day.
    5. A post that fails on every platform gives its "publish" back.

Who sets the numbers: the Super Admin, on Super Admin > Limits & Credits. The order is
    everybody's numbers  <  one admin's team  <  one user.          -1 means no limit.
One more brake protects the whole app: all images and videos per day.
A day is one calendar day in India (00:00:00 to 23:59:59), the same day the reports use.
"""
from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb

import business
from accounts import admin_id_of, is_super
from settings_mail import get_system, save_system

KINDS = ("draft", "image", "video", "submit", "publish")
USER_KEYS = {"draft": "user_drafts", "image": "user_images", "video": "user_videos",
             "submit": "user_submits", "publish": "user_publishes"}
TEAM_KEYS = {"image": "team_images", "video": "team_videos"}
APP_KEYS = {"image": "app_images", "video": "app_videos"}
WORDS = {"draft": "new posts", "image": "AI images", "video": "AI videos", "submit": "posts sent for approval",
         "publish": "published posts"}
KEY_LABELS = {
    "user_drafts": "New posts per user", "user_images": "AI images per user", "user_videos": "AI videos per user",
    "user_submits": "Posts a user can send for approval", "user_publishes": "Posts published per user",
    "team_images": "AI images for one admin's whole team", "team_videos": "AI videos for one admin's whole team",
    "app_images": "AI images for the whole app", "app_videos": "AI videos for the whole app",
}
LOCK = 7401120   # one short lock, so two requests can't both take the last credit


def policy(pool=None) -> dict:
    return {k: v for k, v in get_system(pool or business.POOL)["daily"].items() if k in KEY_LABELS}


def limits_for(conn, uid: int, aid: int | None) -> dict:
    out = policy()
    rows = conn.execute("SELECT scope, limits FROM limit_overrides WHERE (scope='admin' AND scope_id=%s) "
                        "OR (scope='user' AND scope_id=%s)", (aid, uid)).fetchall()
    for scope in ("admin", "user"):
        for r in rows:
            if r["scope"] == scope:
                out.update({k: v for k, v in (r["limits"] or {}).items() if k in out and v is not None})
    return out


def _sum(conn, where: str, params: tuple) -> dict:
    rows = conn.execute("SELECT kind, COALESCE(SUM(COALESCE(used, reserved)),0) AS n FROM usage_ledger "
                        f"WHERE day=%s AND {where} GROUP BY kind", (business.today_local(), *params)).fetchall()
    return {**{k: 0 for k in KINDS}, **{r["kind"]: int(r["n"]) for r in rows}}


def used_by(conn, uid: int) -> dict:
    return _sum(conn, "user_id=%s", (uid,))


def _stop(kind: str, limit: int, who: str = "you") -> HTTPException:
    text = {"you": f"You reached today's limit of {limit} {WORDS[kind]}.",
            "team": f"Your team reached today's limit of {limit} {WORDS[kind]}.",
            "app": f"The app reached today's limit of {limit} {WORDS[kind]}."}[who]
    return HTTPException(429, text + " It starts again at midnight (India time). Your admin can ask the Super Admin for more.")


def _check(conn, uid: int, aid: int | None, need: dict) -> None:
    lim, mine = limits_for(conn, uid, aid), used_by(conn, uid)
    team = _sum(conn, "admin_id=%s", (aid,)) if aid else None
    app = _sum(conn, "TRUE", ())
    for kind, n in need.items():
        if not n:
            continue
        cap = int(lim[USER_KEYS[kind]])
        if cap >= 0 and mine[kind] + n > cap:
            left = max(0, cap - mine[kind])
            if n > 1 and left:
                raise HTTPException(429, f"This post needs {n} {WORDS[kind]}, but you have {left} left today (limit {cap}). "
                                         "Ask for fewer, or continue tomorrow.")
            raise _stop(kind, cap)
        for keys, used, who in ((TEAM_KEYS, team, "team"), (APP_KEYS, app, "app")):
            if kind in keys and used is not None:
                cap = int(lim[keys[kind]])
                if cap >= 0 and used[kind] + n > cap:
                    raise _stop(kind, cap, who)


def reserve(conn, uid: int, aid: int | None, job_id: int, images: int, videos: int) -> None:
    """Holds the credits for one new post. Runs in the same transaction that saves the post, so when a limit is
    reached nothing is saved."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    need = {"draft": 1, "image": images, "video": videos}
    _check(conn, uid, aid, need)
    for kind, n in need.items():
        if n:
            conn.execute("INSERT INTO usage_ledger (day, user_id, admin_id, job_id, kind, reserved) VALUES (%s,%s,%s,%s,%s,%s)",
                         (business.today_local(), uid, aid, job_id, kind, n))


def settle(conn, job_id: int, images: int, videos: int, failed: bool = False) -> None:
    """The agent finished: count what was really made and give the rest back."""
    made = {"image": images, "video": videos, "draft": 0 if failed and not images and not videos else 1}
    for kind, n in made.items():
        conn.execute("UPDATE usage_ledger SET used=LEAST(reserved, %s), "
                     "note=CASE WHEN %s < reserved THEN 'part given back' END WHERE job_id=%s AND kind=%s", (n, n, job_id, kind))


def take_submit(conn, uid: int, aid: int | None, job_id: int) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    day = business.today_local()
    if conn.execute("SELECT 1 FROM usage_ledger WHERE day=%s AND job_id=%s AND kind='submit'", (day, job_id)).fetchone():
        return   # the same post sent again today
    _check(conn, uid, aid, {"submit": 1})
    conn.execute("INSERT INTO usage_ledger (day, user_id, admin_id, job_id, kind, reserved, used) VALUES (%s,%s,%s,%s,'submit',1,1)",
                 (day, uid, aid, job_id))


def take_publish(conn, uid: int, aid: int | None, job_id: int) -> bool:
    """False when the user's posts for today are used up (the post then waits for tomorrow, it is never lost)."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    day = business.today_local()
    if conn.execute("SELECT 1 FROM usage_ledger WHERE day=%s AND job_id=%s AND kind='publish' AND used > 0",
                    (day, job_id)).fetchone():
        return True
    try:
        _check(conn, uid, aid, {"publish": 1})
    except HTTPException:
        return False
    conn.execute("INSERT INTO usage_ledger (day, user_id, admin_id, job_id, kind, reserved, used) VALUES (%s,%s,%s,%s,'publish',1,1) "
                 "ON CONFLICT (day, job_id, kind) WHERE kind IN ('submit','publish') DO UPDATE SET used=1, note=NULL",
                 (day, uid, aid, job_id))
    return True


def refund_publish(conn, job_id: int) -> None:
    conn.execute("UPDATE usage_ledger SET used=0, note='given back: nothing was posted' WHERE day=%s AND job_id=%s AND kind='publish'",
                 (business.today_local(), job_id))


def mine(conn, uid: int, aid: int | None) -> list[dict]:
    """The credit lines on the Content page and the dashboard."""
    lim, used = limits_for(conn, uid, aid), used_by(conn, uid)
    return [{"kind": k, "label": WORDS[k][0].upper() + WORDS[k][1:], "used": used[k], "limit": int(lim[USER_KEYS[k]])} for k in KINDS]


# ======================================================================================
# Routes
# ======================================================================================
def _clean(body: dict, partial: bool) -> dict:
    out = {}
    for k, v in body.items():
        if k not in KEY_LABELS:
            raise HTTPException(400, f"Unknown limit: {k}")
        if v is None or v == "":
            if partial:
                continue
            raise HTTPException(400, f"{KEY_LABELS[k]}: enter a number, or -1 for no limit.")
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{KEY_LABELS[k]} must be a number.")
        if v < 0:
            v = -1
        if v > 1_000_000:
            raise HTTPException(400, f"{KEY_LABELS[k]} is too large.")
        out[k] = v
    return out


def build_router(pool, current_user, audit) -> APIRouter:
    r = APIRouter()

    def need_super(user=Depends(current_user)):
        if not is_super(user):
            raise HTTPException(403, "Only the super admin can open this.")
        return user

    @r.get("/api/me/credits")
    def my_credits(user=Depends(current_user)):
        if user["kind"] != "user":
            raise HTTPException(403, "This is only for normal user accounts.")
        with pool.connection() as conn:
            return {"day": business.today_local().isoformat(), "items": mine(conn, user["id"], user.get("admin_id"))}

    @r.get("/api/super/limits")
    def read_limits(user=Depends(need_super)):
        with pool.connection() as conn:
            app = _sum(conn, "TRUE", ())
            over = conn.execute(
                "SELECT o.scope, o.scope_id AS id, o.limits, COALESCE(u.userfullname, a.adminfullname, 'Deleted') AS name "
                "FROM limit_overrides o LEFT JOIN users u ON o.scope='user' AND u.userid=o.scope_id "
                "LEFT JOIN admins a ON o.scope='admin' AND a.adminid=o.scope_id ORDER BY o.scope, name").fetchall()
            teams = conn.execute(
                "SELECT a.adminid AS id, a.adminfullname AS name, "
                "COALESCE(SUM(COALESCE(l.used,l.reserved)) FILTER (WHERE l.kind='image'),0)::int AS images, "
                "COALESCE(SUM(COALESCE(l.used,l.reserved)) FILTER (WHERE l.kind='video'),0)::int AS videos, "
                "COALESCE(SUM(COALESCE(l.used,l.reserved)) FILTER (WHERE l.kind='publish'),0)::int AS published "
                "FROM admins a "
                "LEFT JOIN usage_ledger l ON l.admin_id=a.adminid AND l.day=%s GROUP BY a.adminid ORDER BY a.adminfullname",
                (business.today_local(),)).fetchall()
            users = conn.execute("SELECT userid AS id, userfullname AS name, adminid AS admin_id FROM users ORDER BY userfullname").fetchall()
            queue = conn.execute(
                "SELECT COUNT(*) FILTER (WHERE gen_state='queued') AS waiting, COUNT(*) FILTER (WHERE gen_state='running') AS making, "
                "COUNT(*) FILTER (WHERE pub_state='queued') AS to_post, COUNT(*) FILTER (WHERE pub_state='running') AS posting, "
                "COUNT(*) FILTER (WHERE status='approved' AND scheduled_at > NOW()) AS scheduled FROM content_jobs").fetchone()
        return {"day": business.today_local().isoformat(), "labels": KEY_LABELS, "limits": policy(pool),
                "today": app, "teams": teams, "users": users, "overrides": over, "queue": queue}

    @r.put("/api/super/limits")
    def save_limits(body: dict, user=Depends(need_super)):
        s = get_system(pool, fresh=True)
        new = _clean(body, partial=False)
        s["daily"] = {**s["daily"], **new}
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "daily_limits_updated", None, new)
        return {"ok": True}

    @r.put("/api/super/limits/{scope}/{sid}")
    def save_override(scope: str, sid: int, body: dict, user=Depends(need_super)):
        if scope not in ("user", "admin"):
            raise HTTPException(404, "Not found.")
        new = _clean(body, partial=True)
        if any(k.startswith("app_") for k in new) or (scope == "user" and any(k.startswith("team_") for k in new)):
            raise HTTPException(400, "That limit cannot be changed for one account.")
        table, col = ("users", "userid") if scope == "user" else ("admins", "adminid")
        with pool.connection() as conn:
            if not conn.execute(f"SELECT 1 FROM {table} WHERE {col}=%s", (sid,)).fetchone():
                raise HTTPException(404, "Account not found.")
            if new:
                conn.execute("INSERT INTO limit_overrides (scope, scope_id, limits) VALUES (%s,%s,%s) "
                             "ON CONFLICT (scope, scope_id) DO UPDATE SET limits=EXCLUDED.limits, updated_at=NOW()",
                             (scope, sid, Jsonb(new)))
            else:
                conn.execute("DELETE FROM limit_overrides WHERE scope=%s AND scope_id=%s", (scope, sid))
            audit(conn, user["id"], "daily_limits_updated", None, {"scope": scope, "id": sid, **new})
        return {"ok": True}

    @r.get("/api/super/media-order")
    def media_order(user=Depends(need_super)):
        """Which image and video service 'Auto' tries first, second, third."""
        import media
        row = lambda m: {"id": m["id"], "label": m["label"], "note": m["note"], "ready": media._ready(m)}
        return {k: {"order": media.auto_order(k), "models": [row(m) for m in lst if m["id"] != "slideshow"]}
                for k, lst in (("image", media.IMAGE_MODELS), ("video", media.VIDEO_MODELS))}

    @r.put("/api/super/media-order")
    def save_media_order(body: dict, user=Depends(need_super)):
        import media
        s = get_system(pool, fresh=True)
        for kind, known in (("image", media.IMAGE_BY_ID), ("video", media.VIDEO_BY_ID)):
            if kind in body:
                ids = list(dict.fromkeys(body[kind] or []))
                if any(i not in known or i == "slideshow" for i in ids):
                    raise HTTPException(400, "Unknown model in the list.")
                s["media"] = {**s["media"], f"{kind}_order": ids}
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "media_order_updated", None, {k: body[k] for k in ("image", "video") if k in body})
        return {"ok": True}

    @r.get("/api/admin/team-credits")
    def team_credits(user=Depends(current_user)):
        """How much each of this admin's users made and posted today."""
        if user["kind"] != "admin":
            raise HTTPException(403, "Only admins can open this.")
        aid = admin_id_of(user)
        with pool.connection() as conn:
            rows = conn.execute("SELECT userid AS id, userfullname AS name FROM users WHERE %(a)s::bigint IS NULL OR adminid=%(a)s "
                                "ORDER BY userfullname LIMIT 500", {"a": aid}).fetchall()
            return [{**u, "items": mine(conn, u["id"], aid)} for u in rows]

    return r
