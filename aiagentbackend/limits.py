"""Limits: plan quotas per user, and the AI model on/off switches.

Plan quotas: limits come from the plans table (plans.limits), -1 means unlimited. "Used this month" counts
content jobs, video files and API requests since the 1st of the month (UTC).

Model switches: a model switched off on AI Model Management disappears from the users' model lists AND is
skipped by the agent. install(pool) is called once from main.py; it wraps agent.brains() and media._ready().
"""
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

import agent
import media
from settings_mail import get_system
STORAGE_DIR = Path(__file__).resolve().parent / "storage"
LIMIT_KEYS = ["ai_content", "video", "social_accounts", "workflows", "storage_gb", "api_requests", "team_members"]
FREE_LIMITS = {"ai_content": 50, "video": 10, "social_accounts": 5, "workflows": 3, "storage_gb": 1,
               "api_requests": 50000, "team_members": 1}
_size_cache: dict = {"at": 0.0, "by_user": {}, "total": 0}


def month_start() -> datetime:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, 1, tzinfo=timezone.utc)


def plan_for(conn, plan_name: str) -> dict:
    row = conn.execute("SELECT id, name, price_month, price_year, limits FROM plans WHERE name = %s", (plan_name,)).fetchone()
    if not row:
        row = conn.execute("SELECT id, name, price_month, price_year, limits FROM plans WHERE price_month = 0 "
                           "ORDER BY sort_order LIMIT 1").fetchone()
    limits = {**FREE_LIMITS, **((row or {}).get("limits") or {})}
    return {"id": row["id"] if row else None, "name": row["name"] if row else plan_name, "limits": limits,
            "price_month": float(row["price_month"]) if row else 0.0}


def storage_by_user(pool, max_age: float = 60.0) -> tuple[dict, int]:
    """Bytes on disk per user (their generated media and uploads), and the whole storage folder."""
    if time.time() - _size_cache["at"] < max_age:
        return _size_cache["by_user"], _size_cache["total"]
    root = STORAGE_DIR.resolve()
    by_user: dict = {}
    with pool.connection() as conn:
        rows = conn.execute("SELECT j.owner_id, a.storage_path FROM assets a JOIN content_jobs j ON j.id = a.job_id").fetchall()
        owners = {r["id"]: r["owner_id"] for r in conn.execute("SELECT id, owner_id FROM content_jobs").fetchall()}
    for r in rows:
        f = (STORAGE_DIR / r["storage_path"]).resolve()
        if f.is_relative_to(root) and f.is_file():
            by_user[r["owner_id"]] = by_user.get(r["owner_id"], 0) + f.stat().st_size
    up = STORAGE_DIR / "uploads"
    if up.is_dir():
        for d in up.glob("job_*"):
            try:
                owner = owners.get(int(d.name[4:]))
            except ValueError:
                continue
            if owner:
                by_user[owner] = by_user.get(owner, 0) + sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
    total = sum(f.stat().st_size for f in STORAGE_DIR.rglob("*") if f.is_file()) if STORAGE_DIR.exists() else 0
    _size_cache.update(at=time.time(), by_user=by_user, total=total)
    return by_user, total


def usage_for(pool, conn, user_id: int) -> dict:
    ms = month_start()
    r = conn.execute(
        """SELECT
             (SELECT COUNT(*) FROM content_jobs WHERE owner_id=%(u)s AND created_at >= %(m)s) AS ai_content,
             (SELECT COUNT(*) FROM assets a JOIN content_jobs j ON j.id=a.job_id
               WHERE j.owner_id=%(u)s AND a.kind='video' AND a.created_at >= %(m)s) AS video,
             (SELECT COUNT(*) FROM platform_connections WHERE user_id=%(u)s) AS social_accounts,
             (SELECT COUNT(*) FROM content_jobs WHERE owner_id=%(u)s AND template_id IS NOT NULL AND created_at >= %(m)s) AS workflows,
             (SELECT COALESCE(SUM(requests),0) FROM api_usage WHERE user_id=%(u)s AND day >= %(m)s::date) AS api_requests
        """, {"u": user_id, "m": ms}).fetchone()
    by_user, _ = storage_by_user(pool)
    return {**{k: int(v) for k, v in r.items()}, "storage_bytes": by_user.get(user_id, 0)}


def pct(used: float, limit: float) -> float | None:
    if limit is None or limit < 0:
        return None
    if limit == 0:
        return 100.0 if used else 0.0
    return round(min(999.0, used * 100.0 / limit), 1)


def check_can_create(pool, user: dict, new_upload_bytes: int = 0, with_video_hint: bool = False) -> None:
    """Called before a new content job. Raises 403/429 when the plan's monthly limit is used up."""
    s = get_system(pool)
    q = s["quotas"]
    if not s["storage"].get("allow_uploads", True) and new_upload_bytes:
        raise HTTPException(403, "File uploads are switched off by the administrator.")
    if not q.get("enforce", True):
        return
    with pool.connection() as conn:
        plan = plan_for(conn, user.get("plan") or "Free Plan")
        used = usage_for(pool, conn, user["id"])
        lim = plan["limits"]
        problems = []
        if lim["ai_content"] >= 0 and used["ai_content"] >= lim["ai_content"]:
            problems.append(f"{lim['ai_content']} AI content generations")
        if lim["storage_gb"] >= 0 and used["storage_bytes"] + new_upload_bytes > lim["storage_gb"] * 1024 ** 3:
            problems.append(f"{lim['storage_gb']} GB storage")
        if with_video_hint and lim["video"] >= 0 and used["video"] >= lim["video"]:
            problems.append(f"{lim['video']} video generations")
        # In-app alerts at 80%, 90% and 100% of the monthly content limit, once per month each
        if q.get("alerts", True) and lim["ai_content"] > 0:
            p = (used["ai_content"] + 1) * 100 / lim["ai_content"]
            for level in (100, 90, 80):
                if p >= level:
                    kind = f"quota_{level}"
                    seen = conn.execute(
                        "SELECT 1 FROM notifications WHERE recipient_kind='user' AND recipient_id=%s AND kind=%s "
                        "AND created_at >= %s", (user["id"], kind, month_start())).fetchone()
                    if not seen:
                        conn.execute(
                            "INSERT INTO notifications (recipient_kind, recipient_id, kind, tab, text) VALUES ('user',%s,%s,'plan',%s)",
                            (user["id"], kind, f"You have used {min(level, 100)}% of your {plan['name']} AI content limit "
                                                f"({lim['ai_content']} per month)."))
                    break
        if problems and q.get("auto_suspend"):
            conn.execute("UPDATE users SET status='suspended', updated_at=NOW() WHERE userid=%s", (user["id"],))
    # raised after the block so the alert and the suspension above are saved (an error inside would roll them back)
    if problems:
        raise HTTPException(429, f"Your {plan['name']} limit is used up for this month ({', '.join(problems)}). "
                                 "Ask the administrator to upgrade your plan.")


# ---------------- AI model switches ----------------
_switch_cache = {"at": 0.0, "off": set()}
_pool = None
_orig_brains = agent.brains
_orig_ready = media._ready


def disabled_ids() -> set:
    if _pool is None:
        return set()
    if time.time() - _switch_cache["at"] > 10:
        try:
            with _pool.connection() as conn:
                rows = conn.execute("SELECT model_id FROM ai_model_settings WHERE NOT enabled").fetchall()
            _switch_cache.update(at=time.time(), off={r["model_id"] for r in rows})
        except Exception:
            _switch_cache["at"] = time.time()  # table missing (schema_012 not run yet): everything stays on
    return _switch_cache["off"]


def clear_switch_cache():
    _switch_cache["at"] = 0.0


def all_brains():
    """Every configured text model, switched off or not (for the admin screen)."""
    return _orig_brains()


def _brains():
    off = disabled_ids()
    out = []
    for b in _orig_brains():
        models = [m for m in b["models"] if f"{b['idx']}:{m}" not in off]
        if models:
            out.append({**b, "models": models})
    return out


def _ready(m):
    return m["id"] not in disabled_ids() and _orig_ready(m)


def media_ready_ignoring_switch(m) -> bool:
    return _orig_ready(m)


def install(pool):
    global _pool
    _pool = pool
    agent.brains = _brains
    media._ready = _ready
    media.ORDER["image"] = lambda: get_system(pool)["media"].get("image_order")
    media.ORDER["video"] = lambda: get_system(pool)["media"].get("video_order")
