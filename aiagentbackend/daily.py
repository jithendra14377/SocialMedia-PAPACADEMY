"""Limits and credits for a day, a week and a month.

Making and posting are counted apart. Each kind has its own numbers per user:
    draft    a new post the agent makes            image / video   pictures and videos the AI makes
    submit   a post sent to the admin              publish         a post that goes out to social media

How a credit moves (table usage_ledger):
    1. When the work starts, the images and the video of that post are RESERVED, so ten requests sent at the same
       moment cannot pass the limit together.
    2. When the agent finishes, only what was really made stays counted. What failed is given back.
    3. Deleting or cancelling a draft gives nothing back: the pictures were already made.
    4. Sending the same post again after the admin revoked it does not use a second "submit" on that day.
    5. A post that fails on every platform gives its "publish" back.

Who sets the numbers: the app itself, from the picture and video models that are switched on (costs.py). The Super Admin can write another number for
each of them on Super Admin > Limits & Credits. The order is
    automatic  <  the Super Admin's number for everybody  <  one admin's team  <  one user.          -1 means no limit.
One more brake protects the whole app: all images and videos together.
A day is one calendar day in India (00:00:00 to 23:59:59), the same day the reports use. A week starts on Monday, a month on the 1st.
"""
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb

import business
import costs
from accounts import admin_id_of, is_super
from settings_mail import get_system, save_system

KINDS = ("draft", "image", "video", "submit", "publish")
USER_KEYS = {"draft": "user_drafts", "image": "user_images", "video": "user_videos",
             "submit": "user_submits", "publish": "user_publishes"}
TEAM_KEYS = {"image": "team_images", "video": "team_videos"}
APP_KEYS = {"image": "app_images", "video": "app_videos"}
WORDS = {"draft": "new posts", "image": "AI images", "video": "AI videos", "submit": "posts sent for approval",
         "publish": "published posts"}
NAMES = {
    "user_drafts": "New posts per user", "user_images": "AI images per user", "user_videos": "AI videos per user",
    "user_submits": "Posts a user can send for approval", "user_publishes": "Posts published per user",
    "team_images": "AI images for one admin's whole team", "team_videos": "AI videos for one admin's whole team",
    "app_images": "AI images for the whole app", "app_videos": "AI videos for the whole app",
}
PERIODS = costs.PERIODS
KEY_LABELS = {costs.key(k, p): f"{label}, in one {p}" for k, label in NAMES.items() for p in PERIODS}
OLD = {"user_drafts": 8, "user_images": 15, "user_videos": 3, "user_submits": 5, "user_publishes": 5,
       "team_images": 100, "team_videos": 15, "app_images": 1000, "app_videos": 100}      # the fixed numbers of earlier versions
AGAIN = {"day": "It starts again at midnight (India time).", "week": "It starts again on Monday.", "month": "It starts again on the 1st of next month."}
THIS = {"day": "today's", "week": "this week's", "month": "this month's"}
LOCK = 7401120   # one short lock, so two requests can't both take the last credit


_auto: dict = {"at": 0.0, "for": None, "value": None}


def by_hand(system: dict) -> dict:
    """The numbers that the Super Admin wrote. A number from an earlier version counts when it is not the old fixed one."""
    old = {k: v for k, v in (system.get("daily") or {}).items() if k in OLD and v != OLD[k]}
    return {k: v for k, v in {**old, **(system.get("limits") or {})}.items() if k in KEY_LABELS and v is not None}


def budget(system: dict) -> float:
    try:
        return max(0.0, float(system.get("budget", costs.BUDGET)))
    except (TypeError, ValueError):
        return costs.BUDGET


def planned(system: dict) -> dict:
    """For how many people the Super Admin wants the numbers to be ready. 0 = only the people who are there now."""
    out = {}
    for who in ("users", "admins"):
        try:
            out[who] = max(0, int(system.get(f"plan_{who}") or 0))
        except (TypeError, ValueError):
            out[who] = 0
    return out


def automatic(pool=None) -> tuple[dict, dict]:
    """The numbers that follow from the models that are switched on, their prices, the budget and the number of people (see costs.py)."""
    pool = pool or business.POOL
    system = get_system(pool)
    money, plan = budget(system), planned(system)
    if _auto["value"] is None or time.time() - _auto["at"] > 60 or _auto["for"] != (money, plan):
        with pool.connection() as conn:
            n = conn.execute("SELECT (SELECT COUNT(*) FROM users WHERE status='active') AS users, (SELECT COUNT(*) FROM admins WHERE is_active) AS admins").fetchone()
        many = {who: max(n[who], plan[who]) for who in plan}          # more people than planned: the real number counts
        limits, why = costs.automatic(money, many["users"], many["admins"])
        _auto.update(at=time.time(), value=(limits, {**why, **many, "now_users": n["users"], "now_admins": n["admins"], "budget": money}))
        _auto["for"] = (money, plan)
    return _auto["value"]


def put_over(base: dict, new: dict) -> dict:
    """New numbers over old ones. Who writes only a number for the day means it for the week and the month too, so those grow with it."""
    out = {**base, **new}
    for name in NAMES:
        for p, times in (("day", {"week": 5, "month": 20}), ("week", {"month": 4})):
            v = new.get(costs.key(name, p))
            for longer, n in times.items():
                k = costs.key(name, longer)
                if v is not None and k not in new and out[k] >= 0:
                    out[k] = -1 if v < 0 else max(out[k], v * n)
    return out


def policy(pool=None) -> dict:
    """Everybody's numbers: the automatic ones, and over them what the Super Admin wrote."""
    pool = pool or business.POOL
    return put_over(automatic(pool)[0], by_hand(get_system(pool)))


def limits_for(conn, uid: int, aid: int | None) -> dict:
    out = policy()
    rows = conn.execute("SELECT scope, limits FROM limit_overrides WHERE (scope='admin' AND scope_id=%s) "
                        "OR (scope='user' AND scope_id=%s)", (aid, uid)).fetchall()
    for scope in ("admin", "user"):
        for r in rows:
            if r["scope"] == scope:
                out = put_over(out, {k: v for k, v in (r["limits"] or {}).items() if k in out and v is not None})
    return out


def starts() -> dict:
    """The first day of the running day, week (from Monday) and month."""
    d = business.today_local()
    return {"day": d, "week": d - timedelta(days=d.weekday()), "month": d.replace(day=1)}


def _sum(conn, where: str, params: tuple) -> dict:
    """{period: {kind: number}}"""
    s = starts()
    n = "COALESCE(SUM(COALESCE(used, reserved)) FILTER (WHERE day >= %s),0)"
    rows = conn.execute(f"SELECT kind, {n} AS day, {n} AS week, {n} AS month FROM usage_ledger WHERE day >= %s AND {where} GROUP BY kind",
                        (s["day"], s["week"], s["month"], min(s.values()), *params)).fetchall()
    return {p: {**{k: 0 for k in KINDS}, **{r["kind"]: int(r[p]) for r in rows}} for p in PERIODS}


def used_by(conn, uid: int) -> dict:
    return _sum(conn, "user_id=%s", (uid,))


def _stop(kind: str, limit: int, period: str, who: str = "you") -> HTTPException:
    text = {"you": f"You reached {THIS[period]} limit of {limit} {WORDS[kind]}.",
            "team": f"Your team reached {THIS[period]} limit of {limit} {WORDS[kind]}.",
            "app": f"The app reached {THIS[period]} limit of {limit} {WORDS[kind]}."}[who]
    return HTTPException(429, f"{text} {AGAIN[period]} Your admin can ask the Super Admin for more.")


def _check(conn, uid: int, aid: int | None, need: dict) -> None:
    lim, mine = limits_for(conn, uid, aid), used_by(conn, uid)
    team = _sum(conn, "admin_id=%s", (aid,)) if aid else None
    app = _sum(conn, "TRUE", ())
    for kind, n in need.items():
        if not n:
            continue
        for period in PERIODS:
            cap = int(lim[costs.key(USER_KEYS[kind], period)])
            if cap >= 0 and mine[period][kind] + n > cap:
                left = max(0, cap - mine[period][kind])
                if n > 1 and left:
                    raise HTTPException(429, f"This post needs {n} {WORDS[kind]}, but you have {left} left {'today' if period == 'day' else 'this ' + period} (limit {cap}). "
                                             f"Ask for fewer, or wait. {AGAIN[period]}")
                raise _stop(kind, cap, period)
            for keys, used, who in ((TEAM_KEYS, team, "team"), (APP_KEYS, app, "app")):
                if kind in keys and used is not None:
                    cap = int(lim[costs.key(keys[kind], period)])
                    if cap >= 0 and used[period][kind] + n > cap:
                        raise _stop(kind, cap, period, who)


def next_publish_day(conn, uid: int, aid: int | None):
    """The first day on which this user may post again."""
    lim, used, s = limits_for(conn, uid, aid), used_by(conn, uid), starts()
    full = lambda p: 0 <= int(lim[costs.key("user_publishes", p)]) <= used[p]["publish"]
    if full("month"):
        return (s["month"] + timedelta(days=32)).replace(day=1)
    return s["week"] + timedelta(days=7) if full("week") else s["day"] + timedelta(days=1)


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


def settle(conn, job_id: int, images: int, videos: int, failed: bool = False, dollars: dict | None = None) -> None:
    """The agent finished: count what was really made and give the rest back."""
    made = {"image": images, "video": videos, "draft": 0 if failed and not images and not videos else 1}
    for kind, n in made.items():
        conn.execute("UPDATE usage_ledger SET used=LEAST(reserved, %s), "
                     "note=CASE WHEN %s < reserved THEN 'part given back' END, cost_usd=%s WHERE job_id=%s AND kind=%s",
                     (n, n, (dollars or {}).get(kind, 0), job_id, kind))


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
    """The credit lines on the Content page and the dashboard: today, and the same for this week and this month."""
    lim, used = limits_for(conn, uid, aid), used_by(conn, uid)
    cap = lambda k, p: int(lim[costs.key(USER_KEYS[k], p)])
    return [{"kind": k, "label": WORDS[k][0].upper() + WORDS[k][1:], "used": used["day"][k], "limit": cap(k, "day"),
             "week": {"used": used["week"][k], "limit": cap(k, "week")}, "month": {"used": used["month"][k], "limit": cap(k, "month")}} for k in KINDS]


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
        return {"day": business.today_local().isoformat(), "names": NAMES, "labels": KEY_LABELS, "limits": policy(pool),
                "automatic": automatic(pool)[0], "basis": automatic(pool)[1], "own": by_hand(get_system(pool)), "budget": budget(get_system(pool)), "plan": planned(get_system(pool)),
                "today": app["day"], "week": app["week"], "month": app["month"], "teams": teams, "users": users, "overrides": over, "queue": queue}

    @r.put("/api/super/limits")
    def save_limits(body: dict, user=Depends(need_super)):
        """limits: the numbers the Super Admin wrote (a number that is left out is automatic). budget: dollars a month for the paid services.
        plan_users, plan_admins: share the numbers for this many people (0 = the people who are there now)."""
        s = get_system(pool, fresh=True)
        new = {}
        if "limits" in body:
            s["limits"] = new = _clean(body["limits"] or {}, partial=True)
            s.pop("daily", None)
        if "budget" in body:
            try:
                s["budget"] = round(max(0.0, min(1_000_000.0, float(body["budget"]))), 2)
            except (TypeError, ValueError):
                raise HTTPException(400, "The budget must be a number.")
            new = {**new, "budget": s["budget"]}
        for k, word in (("plan_users", "users"), ("plan_admins", "admins")):
            if k in body:
                try:
                    s[k] = int(body[k] or 0)
                except (TypeError, ValueError):
                    raise HTTPException(400, f"The number of {word} must be a whole number.")
                if not 0 <= s[k] <= 1_000_000:
                    raise HTTPException(400, f"The number of {word} must be between 0 and 1,000,000.")
                new = {**new, k: s[k]}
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
