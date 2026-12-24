"""Routes for the super admin screens from User Management to Support & Tickets.
Every number comes from the database or the storage folder. Approval Workflows keeps its own routes in main.py.
Added to the app at the bottom of main.py with build_router(...)."""
import csv
import io
import json
import os
import re
import secrets
import shutil
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import bcrypt
import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel

import media
import media_store
import limits
import business
import reports as excel
from accounts import admin_id_of, can_manage_user, clean_phone, is_super, users_scope
from settings_mail import APP_NAME, email_welcome, login_url, send_mail, smtp_ready
from settings_mail import SYSTEM_DEFAULTS, get_system, get_workspace, save_system

STORAGE_DIR = Path(__file__).resolve().parent / "storage"
BACKUP_DIR = STORAGE_DIR / "backups"
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PLATFORMS = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"]
USER_STATUSES = ("active", "pending", "suspended", "inactive")
ANN_TYPES = ("general", "feature", "promotion", "maintenance", "update", "event", "policy")
ACTOR_JOIN = ("LEFT JOIN users u ON u.userid=a.actor_id LEFT JOIN admins sa ON sa.adminid=a.actor_admin_id "
              "LEFT JOIN superadmins sp ON sp.superadminid=a.actor_superadmin_id")
ACTOR_NAME = "COALESCE(u.userfullname, sa.adminfullname, sp.superadminfullname)"
ACTOR_EMAIL = "COALESCE(u.useremail, sa.adminemail, sp.superadminemail)"
RISK_GROUPS = {
    "violence": {"kill", "murder", "terror", "bomb", "gun", "weapon", "attack", "blood"},
    "adult": {"nude", "porn", "sex", "xxx", "adult"},
    "hate": {"hate", "racist", "racism", "slur"},
    "drugs": {"drugs", "cocaine", "heroin", "weed"},
}


# ---------------- small helpers ----------------
def now() -> datetime:
    return datetime.now(timezone.utc)


def user_code(uid: int) -> str:
    return str(uid)          # the User ID itself (users start at 100001)


def ticket_code(tid: int) -> str:
    return f"T-{28000 + tid}"


def delta(a: float, b: float):
    return None if not b else round((a - b) * 100.0 / b, 1)


def num(v) -> float:
    return float(v) if isinstance(v, Decimal) else (v or 0)


def series(conn, sql: str, params: dict, days: int, value: str = "n") -> list:
    """sql returns columns d (date) and n for rows since %(since)s. Gives one number per day, oldest first."""
    start = (now() - timedelta(days=days - 1)).date()
    out = [0] * days
    for r in conn.execute(sql, {**params, "since": start}).fetchall():
        i = (r["d"] - start).days
        if 0 <= i < days:
            out[i] = num(r[value])
    return out


def labels(days: int) -> list:
    start = (now() - timedelta(days=days - 1)).date()
    return [(start + timedelta(days=i)).isoformat() for i in range(days)]


def page_args(page: int, per_page: int):
    per_page = max(1, min(per_page, 1000))
    page = max(1, page)
    return page, per_page, (page - 1) * per_page


def expire_subscriptions(conn):
    """Active subscriptions whose paid period ended become 'expired' and the user goes back to the free plan."""
    gone = conn.execute(
        "UPDATE subscriptions SET status='expired', ended_at=NOW() WHERE status='active' AND next_billing_at IS NOT NULL "
        "AND next_billing_at < NOW() RETURNING user_id").fetchall()
    for g in gone:
        still = conn.execute("SELECT 1 FROM subscriptions WHERE user_id=%s AND status='active'", (g["user_id"],)).fetchone()
        if not still:
            free = conn.execute("SELECT name FROM plans WHERE price_month=0 ORDER BY sort_order LIMIT 1").fetchone()
            conn.execute("UPDATE users SET plan=%s, updated_at=NOW() WHERE userid=%s", (free["name"] if free else "Free Plan", g["user_id"]))


def risk_of(texts: list, words: list) -> dict:
    blob = " ".join(t or "" for t in texts).lower()
    found = sorted({w for w in words if w and re.search(rf"\b{re.escape(w.lower())}\b", blob)})
    groups = {g: any(w in ws for w in found) for g, ws in RISK_GROUPS.items()}
    level = "low" if not found else ("medium" if len(found) == 1 else "high")
    score = min(95, 12 + 30 * len(found)) if found else 0
    return {"level": level, "score": score, "words": found, "groups": groups}


# ---------------- request bodies ----------------
class StartFreshIn(BaseModel):
    confirm: str = ""


class NewUserIn(BaseModel):
    name: str
    email: str
    phone: str = ""
    password: str
    plan: str = "Free Plan"
    status: str = "active"
    admin_id: int | None = None      # only used when the super admin creates a user
    business_id: int | None = None   # which of the admin's businesses the user works for (required when he has any)


class UserEditIn(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: str | None = None
    business_id: int | None = None   # move the user to another business of the same admin


class ChangePlanIn(BaseModel):
    plan_id: int
    billing: str = "monthly"
    record_payment: bool = False
    amount: float | None = None


class PasswordSetIn(BaseModel):
    password: str | None = None
    send_email: bool = False


class ImportIn(BaseModel):
    csv: str


class PlanIn(BaseModel):
    name: str
    tagline: str = ""
    price_month: float = 0
    price_year: float = 0
    features: list[str] = []
    limits: dict[str, int] = {}
    is_popular: bool = False
    is_active: bool = True


class PaymentIn(BaseModel):
    user_id: int
    amount: float
    description: str = ""
    kind: str = "subscription"


class PoliciesIn(BaseModel):
    enforce: bool | None = None
    auto_suspend: bool | None = None
    alerts: bool | None = None
    global_limits: dict[str, int] | None = None


class FlagIn(BaseModel):
    reason: str = ""


class NoteIn(BaseModel):
    text: str


class ModSettingsIn(BaseModel):
    auto_scan: bool | None = None
    blocked_words: list[str] | None = None


class ModelSettingIn(BaseModel):
    enabled: bool | None = None
    monthly_quota: int | None = None
    cost_per_1k: float | None = None
    notes: str | None = None


class TestModelIn(BaseModel):
    model_id: str


class TemplateIn(BaseModel):
    name: str
    description: str = ""
    category: str = "content"
    platforms: list[str] = []
    steps: list[str] = ["Input", "AI Generate", "Schedule", "Publish"]
    content_type: str = "auto"
    post_format: str = "post"
    prompt_template: str = ""
    tags: list[str] = []
    status: str = "active"
    is_popular: bool = False


class BulkStatusIn(BaseModel):
    ids: list[int]
    status: str


class TestEmailIn(BaseModel):
    to: str


class RetentionIn(BaseModel):
    retention_days: int


class AnnouncementIn(BaseModel):
    title: str
    message: str
    type: str = "general"
    audience: list[str] = ["all"]
    publish_at: datetime | None = None
    expires_at: datetime | None = None
    send_in_app: bool = True
    send_email: bool = False
    action: str = "publish"   # draft | publish (publish_at in the future = scheduled)


class AdminReplyIn(BaseModel):
    body: str
    internal: bool = False


class TicketEditIn(BaseModel):
    status: str | None = None
    priority: str | None = None
    assigned_admin_id: int | None = None
    unassign: bool = False


def build_router(pool, require_super, audit, notify, notify_admins, check_password, server_integrations, health_items) -> APIRouter:
    r = APIRouter(prefix="/api/admin")

    def admin_id(user):
        """The admin's own adminid (None for the super admin, who works on everybody)."""
        return admin_id_of(user)

    def scope(alias="u"):
        """Users this admin may see: an admin only the users he created, the super admin all users."""
        def dep(user=Depends(require_super)):
            return users_scope(user, alias)
        return dep

    def U(user, alias="u"):
        """SQL test on a users row: TRUE for the super admin, else 'belongs to this admin'. Ids are ints from the database."""
        aid = admin_id(user)
        return "TRUE" if aid is None else f"{alias}.adminid = {int(aid)}"

    def O(user, column):
        """SQL test on a user id column (owner_id, user_id ...): TRUE for the super admin, else one of this admin's users."""
        aid = admin_id(user)
        return "TRUE" if aid is None else f"{column} IN (SELECT userid FROM users WHERE adminid = {int(aid)})"

    def AL(user, alias="a"):
        """SQL test on audit_log rows: an admin sees what happened in his own area (him and his users)."""
        aid = admin_id(user)
        return "TRUE" if aid is None else f"{alias}.admin_id = {int(aid)}"

    def only_super(user):
        if not is_super(user):
            raise HTTPException(403, "Only the super admin can change this.")

    def own_user(conn, user, uid):
        """404 unless this user belongs to the admin (the super admin may open every user)."""
        if not can_manage_user(conn, user, uid):
            raise HTTPException(404, "User not found.")

    @r.get("/users/summary")
    def users_summary(user=Depends(require_super)):
        ms = limits.month_start()
        prev = (ms - timedelta(days=1)).replace(day=1)
        cond, cp = users_scope(user, "u")
        aid = admin_id(user)
        with pool.connection() as conn:
            expire_subscriptions(conn)
            c = conn.execute(
                f"""SELECT COUNT(*) AS total,
                     COUNT(*) FILTER (WHERE status='active') AS active,
                     COUNT(*) FILTER (WHERE status<>'active') AS inactive,
                     COUNT(*) FILTER (WHERE plan NOT IN (SELECT name FROM plans WHERE price_month=0)) AS paid,
                     COUNT(*) FILTER (WHERE created_at >= %s) AS new_month,
                     COUNT(*) FILTER (WHERE created_at >= %s AND created_at < %s) AS new_prev,
                     COUNT(*) FILTER (WHERE created_at < %s) AS total_prev,
                     COUNT(*) FILTER (WHERE created_at < %s AND status='active') AS active_prev
                   FROM users u WHERE {cond}""", (ms, prev, ms, ms, ms, *cp)).fetchone()
            mine = "TRUE" if aid is None else "user_id IN (SELECT userid FROM users WHERE adminid = %(aid)s)"
            s_new = series(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM users u WHERE created_at >= %(since)s "
                                 + ("" if aid is None else "AND adminid = %(aid)s ") + "GROUP BY 1", {"aid": aid}, 30)
            s_act = series(conn, f"SELECT day AS d, COUNT(DISTINCT user_id) AS n FROM api_usage WHERE day >= %(since)s AND {mine} "
                                 "GROUP BY 1", {"aid": aid}, 30)
            by_plan = conn.execute(f"SELECT plan, COUNT(*) AS n FROM users u WHERE {cond} GROUP BY plan", cp).fetchall()
            plans = conn.execute("SELECT id, name FROM plans ORDER BY sort_order").fetchall()
            admins = conn.execute("SELECT adminid AS id, adminfullname AS name, businesstype AS company, "
                                  "COALESCE(cardinality(userids), 0) AS users FROM admins "
                                  "ORDER BY adminfullname").fetchall() if aid is None else []
        cum, run = [], int(c["total"]) - sum(s_new)
        for v in s_new:
            run += v
            cum.append(run)
        return {
            "kpi": {"total": c["total"], "total_delta": delta(c["total"], c["total_prev"]),
                    "active": c["active"], "active_delta": delta(c["active"], c["active_prev"]),
                    "inactive": c["inactive"], "paid": c["paid"],
                    "new_month": c["new_month"], "new_delta": delta(c["new_month"], c["new_prev"])},
            "series": {"total": cum, "new": s_new, "active": s_act},
            "by_plan": {p["plan"]: p["n"] for p in by_plan},
            "by_role": {"user": c["total"]},
            "plans": plans,
            "admins": admins,                 # only for the super admin: who a new user can belong to
            "is_super": aid is None,
        }

    @r.get("/users")
    def list_users(q: str = "", plan: str = "", role: str = "", status: str = "", joined: str = "",
                   page: int = 1, per_page: int = 8, admin: int | None = None, user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        cond, cp = users_scope(user, "u")
        where, p = [cond.replace("%s", "%(scope)s")], {"scope": cp[0] if cp else None}
        if q.strip():
            where.append("(u.userfullname ILIKE %(q)s OR u.useremail ILIKE %(q)s OR u.userphonenumber ILIKE %(q)s "
                         "OR u.userid::text = %(qq)s)")
            p["q"] = f"%{q.strip()}%"; p["qq"] = q.strip()
        if plan:
            where.append("u.plan = %(plan)s"); p["plan"] = plan
        if admin is not None and admin_id(user) is None:
            where.append("u.adminid = %(adm)s" if admin else "u.adminid IS NULL"); p["adm"] = admin
        if status == "inactive":
            where.append("u.status <> 'active'")
        elif status:
            where.append("u.status = %(status)s"); p["status"] = status
        if joined in ("7", "30", "90", "365"):
            where.append(f"u.created_at >= NOW() - INTERVAL '{int(joined)} days'")
        sql_where = " AND ".join(where)
        p.update(ms=limits.month_start(), lim=per_page, off=off)
        with pool.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n FROM users u WHERE {sql_where}", p).fetchone()["n"]
            rows = conn.execute(
                f"""SELECT u.userid AS id, u.userfullname AS name, u.useremail AS email, u.userphonenumber AS phone,
                       u.plan, 'user' AS team_role, u.status, u.created_at, u.last_active_at,
                       u.adminid, a.adminfullname AS admin_name, u.business_id, bz.name AS business_name,
                       bz.business_type, bz.type_name, u.business_strikes + u.content_strikes AS strikes,
                       (u.restrict_integrate OR u.restrict_generate OR u.restrict_publish) AS restricted,
                       (SELECT COUNT(*) FROM content_jobs j WHERE j.owner_id=u.userid AND j.created_at >= %(ms)s) AS used,
                       COALESCE((SELECT (pl.limits->>'ai_content')::int FROM plans pl WHERE pl.name=u.plan), 50) AS lim,
                       (SELECT MAX(l.created_at) FROM audit_log l WHERE l.actor_id=u.userid) AS last_action_at
                    FROM users u LEFT JOIN admins a ON a.adminid = u.adminid
                    LEFT JOIN admin_businesses bz ON bz.id = u.business_id
                    WHERE {sql_where} ORDER BY u.created_at DESC LIMIT %(lim)s OFFSET %(off)s""", p).fetchall()
        for x in rows:
            x["code"] = user_code(x["id"])
            x["usage_pct"] = limits.pct(x["used"], x["lim"])
            x["business_label"] = business.label(x["business_type"], x["type_name"]) if x["business_type"] else None
        return {"items": rows, "total": total, "page": page, "per_page": per_page}

    @r.get("/users/{uid}")
    def user_detail(uid: int, user=Depends(require_super)):
        with pool.connection() as conn:
            own_user(conn, user, uid)
            u = conn.execute(
                "SELECT u.userid AS id, u.userfullname AS name, u.useremail AS email, u.userphonenumber AS phone, u.plan, "
                "'user' AS team_role, u.status, u.created_at, u.last_active_at, u.adminid, a.adminfullname AS admin_name, "
                "u.business_id, bz.name AS business_name, bz.business_type, bz.type_name, u.business_strikes + u.content_strikes AS strikes, "
                "u.restrict_integrate, u.restrict_generate, u.restrict_publish "
                "FROM users u LEFT JOIN admins a ON a.adminid = u.adminid "
                "LEFT JOIN admin_businesses bz ON bz.id = u.business_id WHERE u.userid=%s", (uid,)).fetchone()
            plan = limits.plan_for(conn, u["plan"])
            used = limits.usage_for(pool, conn, uid)
            totals = conn.execute(
                "SELECT (SELECT COUNT(*) FROM content_jobs WHERE owner_id=%(u)s) AS content, "
                "(SELECT COUNT(*) FROM content_jobs WHERE owner_id=%(u)s AND template_id IS NOT NULL) AS workflows, "
                "(SELECT COUNT(*) FROM content_jobs WHERE owner_id=%(u)s AND status='published') AS published, "
                "(SELECT COUNT(*) FROM assets a JOIN content_jobs j ON j.id=a.job_id WHERE j.owner_id=%(u)s) AS media, "
                "(SELECT COUNT(*) FROM platform_connections WHERE user_id=%(u)s) AS accounts", {"u": uid}).fetchone()
            sub = conn.execute("SELECT s.id, s.billing, s.amount, s.status, s.started_at, s.next_billing_at, p.name AS plan "
                               "FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.user_id=%s ORDER BY s.id DESC LIMIT 1",
                               (uid,)).fetchone()
            payments = conn.execute("SELECT id, kind, description, amount, status, created_at FROM payments WHERE user_id=%s "
                                    "ORDER BY created_at DESC LIMIT 20", (uid,)).fetchall()
            activity = conn.execute("SELECT id, action, created_at, ip, status, job_id FROM audit_log WHERE actor_id=%s "
                                    "ORDER BY created_at DESC LIMIT 25", (uid,)).fetchall()
            api_days = series(conn, "SELECT day AS d, requests AS n FROM api_usage WHERE user_id=%(u)s AND day >= %(since)s",
                              {"u": uid}, 30)
            content_days = series(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE owner_id=%(u)s "
                                        "AND created_at >= %(since)s GROUP BY 1", {"u": uid}, 30)
        lim = plan["limits"]
        return {**u, "code": user_code(uid), "plan_info": plan, "used": used, "totals": totals, "subscription": sub,
                "payments": payments, "activity": activity, "series": {"api": api_days, "content": content_days},
                "storage_limit_bytes": None if lim["storage_gb"] < 0 else lim["storage_gb"] * 1024 ** 3,
                "usage_pct": limits.pct(used["ai_content"], lim["ai_content"])}

    @r.post("/users")
    def add_user(body: NewUserIn, user=Depends(require_super)):
        """The admin creates a user. The database gives the user his User ID, and the user gets every
        user-portal feature straight away. The new user receives a welcome email."""
        name, email = body.name.strip(), body.email.strip().lower()
        if not 2 <= len(name) <= 100:
            raise HTTPException(400, "Name must be 2 to 100 characters.")
        if not EMAIL_RE.match(email) or len(email) > 255:
            raise HTTPException(400, "Enter a valid email address.")
        phone = clean_phone(body.phone, required=True)
        if body.status not in USER_STATUSES:
            raise HTTPException(400, "Unknown status.")
        check_password(body.password)
        owner = admin_id(user)
        if owner is None:          # the super admin picks which admin the user belongs to
            owner = body.admin_id or None
        with pool.connection() as conn:
            if not conn.execute("SELECT 1 FROM plans WHERE name=%s", (body.plan,)).fetchone():
                raise HTTPException(400, "Unknown plan.")
            if owner and not conn.execute("SELECT 1 FROM admins WHERE adminid=%s", (owner,)).fetchone():
                raise HTTPException(400, "That admin does not exist.")
            if conn.execute("SELECT 1 FROM users WHERE useremail=%s", (email,)).fetchone():
                raise HTTPException(409, "A user with this email already exists.")
            # every user works for ONE business of the admin, within that business's user limit
            biz_id = business.check_seat(conn, owner, body.business_id, required=True)
        pw = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
        try:
            with pool.connection() as conn:
                new = conn.execute(
                    "INSERT INTO users (userfullname, useremail, userphonenumber, userpasswordhash, adminid, plan, status, business_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING userid",
                    (name, email, phone, pw, owner, body.plan, body.status, biz_id)).fetchone()
                audit(conn, user["id"], "user_created", None, {"user_id": new["userid"], "email": email, "plan": body.plan,
                                                               "business_id": biz_id})
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "A user with this email already exists.")
        email_welcome(pool, "user", name, email, new["userid"], created_by=user["name"])
        return {"id": new["userid"], "userid": new["userid"]}

    @r.patch("/users/{uid}")
    def edit_user(uid: int, body: UserEditIn, user=Depends(require_super)):
        sets, p = [], {"id": uid}
        if body.name is not None:
            if not 2 <= len(body.name.strip()) <= 100:
                raise HTTPException(400, "Name must be 2 to 100 characters.")
            sets.append("userfullname=%(name)s"); p["name"] = body.name.strip()
        if body.email is not None:
            e = body.email.strip().lower()
            if not EMAIL_RE.match(e):
                raise HTTPException(400, "Enter a valid email address.")
            sets.append("useremail=%(email)s"); p["email"] = e
        if body.phone is not None:
            sets.append("userphonenumber=%(phone)s"); p["phone"] = clean_phone(body.phone)
        if body.status is not None:
            if body.status not in USER_STATUSES:
                raise HTTPException(400, "Unknown status.")
            sets.append("status=%(status)s"); p["status"] = body.status
        if not sets and body.business_id is None:
            return {"ok": True}
        try:
            with pool.connection() as conn:
                own_user(conn, user, uid)
                if body.business_id is not None:   # an authorized move: recorded, and the Super Admin is told
                    old = conn.execute("SELECT u.adminid, u.business_id, u.userfullname, b.name FROM users u "
                                       "LEFT JOIN admin_businesses b ON b.id=u.business_id WHERE u.userid=%s", (uid,)).fetchone()
                    if old["business_id"] != body.business_id:
                        bid = business.check_seat(conn, old["adminid"], body.business_id, required=True, moving_user=uid)
                        sets.append("business_id=%(bid)s"); p["bid"] = bid
                        new_name = conn.execute("SELECT name FROM admin_businesses WHERE id=%s", (bid,)).fetchone()["name"]
                        business.notify_supers(conn, "business_moved",
                                               f"{user['name']} moved {old['userfullname']} (User ID {uid}) from "
                                               f"{old['name'] or 'no business'} to {new_name}.")
                        notify(conn, "user", uid, "business_changed", "business", None,
                               f"Your admin moved you to the business {new_name}.")
                if not sets:
                    return {"ok": True}
                conn.execute(f"UPDATE users SET {', '.join(sets)}, updated_at=NOW() WHERE userid=%(id)s", p)
                if "bid" in p:
                    business.sync_brands(conn, uid, business.user_state(conn, uid))
                audit(conn, user["id"], "user_updated", None,
                      {"user_id": uid, **{k: v for k, v in body.model_dump().items() if v is not None}})
                if body.status in ("suspended", "inactive"):
                    notify(conn, "user", uid, "account", "home", None, f"Your account was {body.status} by the administrator.")
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Another user already uses this email.")
        return {"ok": True}

    def change_plan(conn, uid: int, plan_id: int, billing: str, record_payment: bool, amount, admin):
        plan = conn.execute("SELECT id, name, price_month, price_year FROM plans WHERE id=%s", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(400, "Unknown plan.")
        if billing not in ("monthly", "yearly"):
            raise HTTPException(400, "Billing must be monthly or yearly.")
        conn.execute("UPDATE subscriptions SET status='cancelled', ended_at=NOW() WHERE user_id=%s AND status='active'", (uid,))
        sub_id = None
        price = num(plan["price_year"] if billing == "yearly" else plan["price_month"])
        if price > 0:
            nxt = now() + (timedelta(days=365) if billing == "yearly" else timedelta(days=30))
            sub_id = conn.execute(
                "INSERT INTO subscriptions (user_id, plan_id, billing, amount, next_billing_at, created_by_admin) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", (uid, plan_id, billing, price, nxt, admin)).fetchone()["id"]
            if record_payment:
                conn.execute("INSERT INTO payments (user_id, subscription_id, kind, description, amount, created_by_admin) "
                             "VALUES (%s,%s,'subscription',%s,%s,%s)",
                             (uid, sub_id, f"Subscription - {plan['name']} ({billing})", amount if amount is not None else price, admin))
        conn.execute("UPDATE users SET plan=%s, updated_at=NOW() WHERE userid=%s", (plan["name"], uid))
        notify(conn, "user", uid, "plan", "home", None, f"Your plan is now {plan['name']}.")
        return plan

    @r.post("/users/{uid}/plan")
    def set_user_plan(uid: int, body: ChangePlanIn, user=Depends(require_super)):
        with pool.connection() as conn:
            own_user(conn, user, uid)
            plan = change_plan(conn, uid, body.plan_id, body.billing, body.record_payment, body.amount, admin_id(user))
            audit(conn, user["id"], "plan_changed", None, {"user_id": uid, "plan": plan["name"], "billing": body.billing})
        return {"ok": True, "plan": plan["name"]}

    @r.post("/users/{uid}/password")
    def reset_user_password(uid: int, body: PasswordSetIn, user=Depends(require_super)):
        with pool.connection() as conn:
            own_user(conn, user, uid)
            u = conn.execute("SELECT userid AS id, userfullname AS name, useremail AS email FROM users WHERE userid=%s",
                             (uid,)).fetchone()
        if body.send_email:
            import hashlib
            token = secrets.token_urlsafe(32)
            with pool.connection() as conn:
                conn.execute("INSERT INTO password_resets (token_hash, account_kind, account_id, expires_at) "
                             "VALUES (%s,'user',%s,NOW() + INTERVAL '24 hours')", (hashlib.sha256(token.encode()).hexdigest(), uid))
            link = f"{login_url(pool)}/reset-password?token={token}"
            ok, err = send_mail(pool, u["email"], f"Set a new {APP_NAME} password",
                                f"Hi {u['name']},\n\nYour administrator asked you to set a new password. Open this link within "
                                f"24 hours:\n\n{link}\n")
            if not ok:
                raise HTTPException(400, f"The email could not be sent. {err}")
            with pool.connection() as conn:
                audit(conn, user["id"], "password_reset_sent", None, {"user_id": uid})
            return {"ok": True, "emailed": True}
        if not body.password:
            raise HTTPException(400, "Type a new password, or choose to email a reset link.")
        check_password(body.password)
        with pool.connection() as conn:
            conn.execute("UPDATE users SET userpasswordhash=%s, updated_at=NOW() WHERE userid=%s",
                         (bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode(), uid))
            audit(conn, user["id"], "password_reset_by_admin", None, {"user_id": uid})
        return {"ok": True, "emailed": False}

    @r.delete("/users/{uid}")
    def delete_user(uid: int, user=Depends(require_super)):
        """Deletes the user with all his posts, connected accounts, tickets and files."""
        with pool.connection() as conn:
            own_user(conn, user, uid)
            u = conn.execute("SELECT userid, useremail FROM users WHERE userid=%s", (uid,)).fetchone()
            jobs = [x["id"] for x in conn.execute("SELECT id FROM content_jobs WHERE owner_id=%s", (uid,)).fetchall()]
            busy = conn.execute("SELECT 1 FROM content_jobs WHERE owner_id=%s AND status IN ('generating','publishing')",
                                (uid,)).fetchone()
            if busy:
                raise HTTPException(409, "This user has content that is being made or posted right now. Try again in a minute.")
            conn.execute("DELETE FROM notifications WHERE recipient_kind='user' AND recipient_id=%s", (uid,))
            conn.execute("DELETE FROM account_settings WHERE account_kind='user' AND account_id=%s", (uid,))
            media_store.forget(conn, f"avatars/user_{uid}.")
            conn.execute("DELETE FROM users WHERE userid=%s", (uid,))   # posts, accounts, tickets ... go with it
            audit(conn, user["id"], "user_deleted", None, {"user_id": uid, "email": u["useremail"], "content_deleted": len(jobs)})
        for jid in jobs:
            shutil.rmtree(STORAGE_DIR / f"job_{jid}", ignore_errors=True)
            shutil.rmtree(STORAGE_DIR / "uploads" / f"job_{jid}", ignore_errors=True)
        for f in (STORAGE_DIR / "avatars").glob(f"user_{uid}.*"):
            f.unlink(missing_ok=True)
        return {"ok": True, "content_deleted": len(jobs)}

    @r.post("/users/import")
    def import_users(body: ImportIn, user=Depends(require_super)):
        """CSV columns: name,email,phone[,plan][,business]. Each new user gets a random password, returned once.
        The business column is needed when the admin has more than one business."""
        rows = list(csv.reader(io.StringIO(body.csv.strip())))
        if rows and rows[0] and rows[0][0].strip().lower() == "name":
            rows = rows[1:]
        if not rows:
            raise HTTPException(400, "The file has no rows. Use columns: name,email,phone,plan")
        if len(rows) > 500:
            raise HTTPException(400, "Import up to 500 users at a time.")
        owner = admin_id(user)
        with pool.connection() as conn:
            plan_names = {x["name"] for x in conn.execute("SELECT name FROM plans").fetchall()}
            bizs = conn.execute("SELECT id, name FROM admin_businesses WHERE admin_id=%s", (owner,)).fetchall() if owner else []
        created, skipped = [], []
        for i, row in enumerate(rows, 1):
            name = (row[0] if len(row) > 0 else "").strip()
            email = (row[1] if len(row) > 1 else "").strip().lower()
            phone_raw = (row[2] if len(row) > 2 else "").strip()
            plan = (row[3] if len(row) > 3 else "").strip() or "Free Plan"
            if plan and not plan.endswith(" Plan"):
                plan = f"{plan.title()} Plan"
            try:
                phone = clean_phone(phone_raw)
            except HTTPException:
                phone = None
            if not (2 <= len(name) <= 100 and EMAIL_RE.match(email)) or plan not in plan_names or phone is None:
                skipped.append({"row": i, "email": email, "reason": "invalid name, email, phone or plan"})
                continue
            bname = (row[4] if len(row) > 4 else "").strip().lower()
            pick = [b for b in bizs if b["name"].lower() == bname] if bname else (bizs if len(bizs) == 1 else [])
            if bizs and not pick:
                skipped.append({"row": i, "email": email, "reason": "5th column must be one of your business names"})
                continue
            try:
                with pool.connection() as conn:
                    biz_id = business.check_seat(conn, owner, pick[0]["id"], required=True) if pick else None
            except HTTPException as e:
                skipped.append({"row": i, "email": email, "reason": str(e.detail)})
                continue
            pw = secrets.token_urlsafe(9) + "7a"
            try:
                with pool.connection() as conn:
                    new = conn.execute(
                        "INSERT INTO users (userfullname, useremail, userphonenumber, userpasswordhash, adminid, plan, business_id) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING userid",
                        (name, email, phone, bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode(), owner, plan,
                         biz_id)).fetchone()
                created.append({"id": new["userid"], "name": name, "email": email, "plan": plan, "role": "user",
                                "temporary_password": pw})
                email_welcome(pool, "user", name, email, new["userid"], created_by=user["name"])
            except psycopg.errors.UniqueViolation:
                skipped.append({"row": i, "email": email, "reason": "email already exists"})
        with pool.connection() as conn:
            audit(conn, user["id"], "users_imported", None, {"created": len(created), "skipped": len(skipped)})
        return {"created": created, "skipped": skipped}

    @r.get("/plans")
    def list_plans(user=Depends(require_super)):
        with pool.connection() as conn:
            expire_subscriptions(conn)
            return conn.execute(
                f"SELECT p.*, (SELECT COUNT(*) FROM users u WHERE u.plan=p.name AND {U(user)}) AS users, "
                f"(SELECT COUNT(*) FROM subscriptions s WHERE s.plan_id=p.id AND s.status='active' AND {O(user, 's.user_id')}) AS active_subs "
                "FROM plans p ORDER BY p.sort_order, p.id").fetchall()

    def _plan_values(body: PlanIn):
        name = body.name.strip()
        if not name.lower().endswith(" plan"):
            name = f"{name} Plan"
        if not 3 <= len(name) <= 40:
            raise HTTPException(400, "Plan name must be 3 to 40 characters.")
        if body.price_month < 0 or body.price_year < 0:
            raise HTTPException(400, "Prices cannot be negative.")
        lims = {k: int(v) for k, v in body.limits.items() if k in limits.LIMIT_KEYS}
        feats = [f.strip()[:80] for f in body.features if f.strip()][:12]
        return name, lims, feats

    @r.post("/plans")
    def create_plan(body: PlanIn, user=Depends(require_super)):
        only_super(user)
        name, lims, feats = _plan_values(body)
        try:
            with pool.connection() as conn:
                order = conn.execute("SELECT COALESCE(MAX(sort_order),0)+1 AS n FROM plans").fetchone()["n"]
                row = conn.execute(
                    "INSERT INTO plans (name, tagline, price_month, price_year, features, limits, is_popular, is_active, sort_order) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    (name, body.tagline.strip()[:120], body.price_month, body.price_year, feats,
                     Jsonb({**limits.FREE_LIMITS, **lims}), body.is_popular, body.is_active, order)).fetchone()
                audit(conn, user["id"], "plan_created", None, {"plan": name})
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "A plan with this name already exists.")
        return {"id": row["id"]}

    @r.put("/plans/{pid}")
    def update_plan(pid: int, body: PlanIn, user=Depends(require_super)):
        only_super(user)
        name, lims, feats = _plan_values(body)
        try:
            with pool.connection() as conn:
                old = conn.execute("SELECT name, limits FROM plans WHERE id=%s", (pid,)).fetchone()
                if not old:
                    raise HTTPException(404, "Plan not found.")
                conn.execute(
                    "UPDATE plans SET name=%s, tagline=%s, price_month=%s, price_year=%s, features=%s, limits=%s, "
                    "is_popular=%s, is_active=%s, updated_at=NOW() WHERE id=%s",
                    (name, body.tagline.strip()[:120], body.price_month, body.price_year, feats,
                     Jsonb({**(old["limits"] or {}), **lims}), body.is_popular, body.is_active, pid))
                if name != old["name"]:
                    conn.execute("UPDATE users SET plan=%s WHERE plan=%s", (name, old["name"]))
                audit(conn, user["id"], "plan_updated", None, {"plan": name})
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "A plan with this name already exists.")
        return {"ok": True}

    @r.get("/billing/summary")
    def billing_summary(user=Depends(require_super)):
        ms = limits.month_start()
        prev = (ms - timedelta(days=1)).replace(day=1)
        with pool.connection() as conn:
            expire_subscriptions(conn)
            su, sp, uu = O(user, "user_id"), O(user, "user_id"), U(user, "users")
            s = conn.execute(
                f"""SELECT
                    (SELECT COUNT(*) FROM users WHERE {uu} AND plan NOT IN (SELECT name FROM plans WHERE price_month=0)) AS subscribers,
                    (SELECT COUNT(*) FROM subscriptions WHERE {su} AND status='active') AS active,
                    (SELECT COUNT(*) FROM subscriptions WHERE {su} AND status='active' AND started_at < %(ms)s) AS active_prev,
                    (SELECT COUNT(*) FROM subscriptions WHERE {su} AND status IN ('expired','cancelled')) AS ended,
                    (SELECT COUNT(*) FROM subscriptions WHERE {su} AND status IN ('expired','cancelled') AND ended_at >= %(ms)s) AS ended_month,
                    (SELECT COUNT(*) FROM subscriptions WHERE {su} AND status IN ('expired','cancelled') AND ended_at >= %(pv)s AND ended_at < %(ms)s) AS ended_prev,
                    (SELECT COALESCE(SUM(CASE WHEN billing='yearly' THEN amount/12 ELSE amount END),0) FROM subscriptions WHERE {su} AND status='active') AS mrr,
                    (SELECT COALESCE(SUM(amount),0) FROM payments WHERE {sp} AND status='paid') AS revenue,
                    (SELECT COALESCE(SUM(amount),0) FROM payments WHERE {sp} AND status='paid' AND created_at >= %(ms)s) AS rev_month,
                    (SELECT COALESCE(SUM(amount),0) FROM payments WHERE {sp} AND status='paid' AND created_at >= %(pv)s AND created_at < %(ms)s) AS rev_prev
                """, {"ms": ms, "pv": prev}).fetchone()
            rev = series(conn, f"SELECT created_at::date AS d, SUM(amount) AS n FROM payments WHERE {sp} AND status='paid' "
                               "AND created_at >= %(since)s GROUP BY 1", {}, 30)
            subs = series(conn, f"SELECT started_at::date AS d, COUNT(*) AS n FROM subscriptions WHERE {su} AND started_at >= %(since)s GROUP BY 1", {}, 30)
            recent = conn.execute(
                "SELECT p.id, p.kind, p.description, p.amount, p.status, p.created_at, u.userfullname AS user_name, u.useremail AS email "
                f"FROM payments p LEFT JOIN users u ON u.userid=p.user_id WHERE {O(user, 'p.user_id')} ORDER BY p.created_at DESC LIMIT 8").fetchall()
        return {"kpi": {"subscribers": s["subscribers"], "active": s["active"], "active_delta": delta(s["active"], s["active_prev"]),
                        "ended": s["ended"], "ended_delta": delta(s["ended_month"], s["ended_prev"]),
                        "mrr": num(s["mrr"]), "revenue": num(s["revenue"]), "revenue_delta": delta(num(s["rev_month"]), num(s["rev_prev"]))},
                "series": {"revenue": rev, "subscriptions": subs}, "recent": recent}

    @r.get("/subscriptions")
    def list_subscriptions(q: str = "", plan: str = "", status: str = "", page: int = 1, per_page: int = 5,
                           user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        where, p = ["(u.plan NOT IN (SELECT name FROM plans WHERE price_month=0) OR s.id IS NOT NULL)", U(user)], {}
        if q.strip():
            where.append("(u.userfullname ILIKE %(q)s OR u.useremail ILIKE %(q)s)"); p["q"] = f"%{q.strip()}%"
        if plan:
            where.append("u.plan = %(plan)s"); p["plan"] = plan
        if status:
            where.append("COALESCE(s.status,'active') = %(st)s"); p["st"] = status
        w = " AND ".join(where)
        base = ("FROM users u LEFT JOIN LATERAL (SELECT s.* FROM subscriptions s WHERE s.user_id=u.userid ORDER BY s.id DESC LIMIT 1) s "
                "ON TRUE LEFT JOIN plans pl ON pl.id = s.plan_id")
        with pool.connection() as conn:
            expire_subscriptions(conn)
            total = conn.execute(f"SELECT COUNT(*) AS n {base} WHERE {w}", p).fetchone()["n"]
            rows = conn.execute(
                f"SELECT u.userid AS user_id, u.userfullname AS name, u.useremail AS email, u.plan, s.id AS sub_id, s.billing, s.amount, s.status, "
                f"s.started_at, s.next_billing_at, pl.name AS sub_plan {base} WHERE {w} "
                f"ORDER BY s.started_at DESC NULLS LAST LIMIT %(l)s OFFSET %(o)s", {**p, "l": per_page, "o": off}).fetchall()
        return {"items": rows, "total": total, "page": page, "per_page": per_page}

    @r.post("/subscriptions/{sid}/cancel")
    def cancel_subscription(sid: int, user=Depends(require_super)):
        with pool.connection() as conn:
            row = conn.execute("UPDATE subscriptions SET status='cancelled', ended_at=NOW() WHERE id=%s AND status='active' "
                               f"AND {O(user, 'user_id')} RETURNING user_id", (sid,)).fetchone()
            if row:
                free = conn.execute("SELECT name FROM plans WHERE price_month=0 ORDER BY sort_order LIMIT 1").fetchone()
                conn.execute("UPDATE users SET plan=%s, updated_at=NOW() WHERE userid=%s", (free["name"] if free else "Free Plan", row["user_id"]))
                notify(conn, "user", row["user_id"], "plan", "home", None, "Your paid subscription was cancelled. You are on the free plan now.")
                audit(conn, user["id"], "subscription_cancelled", None, {"subscription": sid, "user_id": row["user_id"]})
        if not row:
            raise HTTPException(404, "No active subscription with that id.")
        return {"ok": True}

    @r.post("/payments")
    def record_payment(body: PaymentIn, user=Depends(require_super)):
        if body.kind not in ("subscription", "refund", "other") or body.amount == 0:
            raise HTTPException(400, "Enter an amount and a valid kind.")
        amount = -abs(body.amount) if body.kind == "refund" else abs(body.amount)
        with pool.connection() as conn:
            own_user(conn, user, body.user_id)
            sub = conn.execute("SELECT id FROM subscriptions WHERE user_id=%s ORDER BY id DESC LIMIT 1", (body.user_id,)).fetchone()
            conn.execute("INSERT INTO payments (user_id, subscription_id, kind, description, amount, created_by_admin) "
                         "VALUES (%s,%s,%s,%s,%s,%s)",
                         (body.user_id, sub["id"] if sub else None, body.kind, body.description.strip()[:200] or body.kind.title(),
                          amount, admin_id(user)))
            audit(conn, user["id"], "payment_recorded", None, {"user_id": body.user_id, "amount": amount, "kind": body.kind})
        return {"ok": True}

    @r.get("/usage")
    def usage(days: int = 30, user=Depends(require_super)):
        days = max(7, min(days, 365))
        t0 = now() - timedelta(days=days)
        t1 = t0 - timedelta(days=days)
        sysset = get_system(pool)
        by_user, total_bytes = limits.storage_by_user(pool)
        J = O(user, "owner_id")                                   # this admin's posts only (all for the super admin)
        JA = "TRUE" if is_super(user) else f"job_id IN (SELECT id FROM content_jobs WHERE {J})"
        AU = O(user, "user_id")
        with pool.connection() as conn:
            if not is_super(user):
                mine = {x["userid"] for x in conn.execute("SELECT userid FROM users WHERE adminid=%s", (admin_id(user),)).fetchall()}
                total_bytes = sum(v for k, v in by_user.items() if k in mine)
            def pair(sql):
                row = conn.execute(sql, {"t0": t0, "t1": t1}).fetchone()
                return num(row["a"]), num(row["b"])
            content = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM content_jobs WHERE {J}")
            video = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM assets WHERE {JA} AND kind='video'")
            image = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM assets WHERE {JA} AND kind='image'")
            api = pair(f"SELECT COALESCE(SUM(requests) FILTER (WHERE day >= %(t0)s::date),0) AS a, COALESCE(SUM(requests) FILTER (WHERE day >= %(t1)s::date AND day < %(t0)s::date),0) AS b FROM api_usage WHERE {AU}")
            flows = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM content_jobs WHERE {J} AND template_id IS NOT NULL")
            texts = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM job_steps WHERE {JA} AND tool_name='write_copy' AND status='done'")
            s_content = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE {J} AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_video = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM assets WHERE {JA} AND kind='video' AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_image = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM assets WHERE {JA} AND kind='image' AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_api = series(conn, f"SELECT day AS d, SUM(requests) AS n FROM api_usage WHERE {AU} AND day >= %(since)s GROUP BY 1", {}, days)
            s_flows = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE {J} AND template_id IS NOT NULL AND created_at >= %(since)s GROUP BY 1", {}, days)
            by_plan = conn.execute(f"SELECT u.plan, COUNT(*) AS n FROM content_jobs j JOIN users u ON u.userid=j.owner_id WHERE {U(user)} "
                                   "AND j.created_at >= %s GROUP BY 1 ORDER BY 2 DESC", (t0,)).fetchall()
            users_by_plan = {x["plan"]: x["n"] for x in conn.execute(f"SELECT plan, COUNT(*) AS n FROM users u WHERE {U(user)} GROUP BY 1").fetchall()}
            ms = limits.month_start()
            month = conn.execute(
                f"SELECT (SELECT COUNT(*) FROM content_jobs WHERE {J} AND created_at >= %(m)s) AS ai_content, "
                f"(SELECT COUNT(*) FROM assets WHERE {JA} AND kind='video' AND created_at >= %(m)s) AS video, "
                f"(SELECT COALESCE(SUM(requests),0) FROM api_usage WHERE {AU} AND day >= %(m)s::date) AS api_requests, "
                f"(SELECT COUNT(*) FROM content_jobs WHERE {J} AND template_id IS NOT NULL AND created_at >= %(m)s) AS workflows",
                {"m": ms}).fetchone()
            plans = conn.execute("SELECT id, name, limits, price_month FROM plans ORDER BY sort_order").fetchall()
            heavy = conn.execute(
                "SELECT u.userid AS id, u.userfullname AS name, u.useremail AS email, u.plan, COUNT(j.id) AS used, "
                "COALESCE((SELECT (pl.limits->>'ai_content')::int FROM plans pl WHERE pl.name=u.plan), 50) AS lim "
                f"FROM users u JOIN content_jobs j ON j.owner_id=u.userid AND j.created_at >= %s WHERE {U(user)} "
                "GROUP BY u.userid ORDER BY used DESC LIMIT 5", (ms,)).fetchall()
            near = conn.execute(
                "SELECT COUNT(*) AS n FROM (SELECT u.userid, COUNT(j.id) AS used, "
                "COALESCE((SELECT (pl.limits->>'ai_content')::int FROM plans pl WHERE pl.name=u.plan), 50) AS lim "
                f"FROM users u JOIN content_jobs j ON j.owner_id=u.userid AND j.created_at >= %s WHERE {U(user)} GROUP BY u.userid) t "
                "WHERE t.lim > 0 AND t.used >= 0.9 * t.lim", (ms,)).fetchone()["n"]
        g = sysset["quotas"]["global"]
        storage_total_gb = sysset["storage"]["total_quota_gb"]
        gb = total_bytes / 1024 ** 3
        feature = [
            {"key": "text", "label": "Text Generation", "value": texts[0]},
            {"key": "image", "label": "Image Generation", "value": image[0]},
            {"key": "video", "label": "Video Generation", "value": video[0]},
            {"key": "workflows", "label": "Workflow Runs", "value": flows[0]},
            {"key": "api", "label": "API Requests", "value": api[0]},
        ]
        alerts = []
        if near:
            alerts.append({"level": "warn", "text": f"{near} user{'s are' if near != 1 else ' is'} near their monthly content limit (90% or more)."})
        if storage_total_gb and gb / storage_total_gb >= 0.8:
            alerts.append({"level": "warn", "text": f"Storage is at {round(gb * 100 / storage_total_gb)}% of the {storage_total_gb} GB quota."})
        if not alerts:
            alerts.append({"level": "ok", "text": "All usage is within the configured limits."})
        alerts.append({"level": "info", "text": "Quota enforcement is " + ("ON" if sysset["quotas"]["enforce"] else "OFF") + "."})
        heavy_out = [{**h, "pct": limits.pct(h["used"], h["lim"])} for h in heavy]
        return {
            "days": days, "labels": labels(days),
            "kpi": {"content": content[0], "content_delta": delta(*content), "video": video[0], "video_delta": delta(*video),
                    "api": api[0], "api_delta": delta(*api), "storage_bytes": total_bytes, "storage_quota_gb": storage_total_gb,
                    "workflows": flows[0], "workflows_delta": delta(*flows)},
            "series": {"content": s_content, "video": s_video, "image": s_image, "api": s_api, "workflows": s_flows},
            "by_plan": by_plan, "users_by_plan": users_by_plan,
            "global": [
                {"key": "ai_content", "label": "AI Content Generation", "used": month["ai_content"], "limit": g.get("ai_content")},
                {"key": "video", "label": "Video Generation", "used": month["video"], "limit": g.get("video")},
                {"key": "storage_gb", "label": "Storage (GB)", "used": round(gb, 2), "limit": g.get("storage_gb")},
                {"key": "api_requests", "label": "API Requests", "used": month["api_requests"], "limit": g.get("api_requests")},
                {"key": "workflows", "label": "Workflows", "used": month["workflows"], "limit": g.get("workflows")},
            ],
            "plans": plans, "feature": feature, "heavy": heavy_out, "alerts": alerts,
            "policies": {k: sysset["quotas"][k] for k in ("enforce", "auto_suspend", "alerts")},
        }

    @r.put("/usage/policies")
    def usage_policies(body: PoliciesIn, user=Depends(require_super)):
        only_super(user)
        s = get_system(pool, fresh=True)
        for k in ("enforce", "auto_suspend", "alerts"):
            v = getattr(body, k)
            if v is not None:
                s["quotas"][k] = bool(v)
        if body.global_limits:
            for k, v in body.global_limits.items():
                if k in s["quotas"]["global"] and int(v) >= -1:
                    s["quotas"]["global"][k] = int(v)
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "quota_policies_updated", None, body.model_dump(exclude_none=True))
        return {"ok": True}

    TAB_STATUS = {"pending": ("pending_approval",), "approved": ("approved", "publishing", "published", "partly_failed"),
                  "rejected": ("rejected",)}

    def _mod_rows(conn, days, user):
        since = now() - timedelta(days=days) if days else datetime(2000, 1, 1, tzinfo=timezone.utc)
        return conn.execute(
            f"""SELECT j.id, 'POST-' || (100000 + j.id) AS post_code, COALESCE(j.seo_title, left(j.instruction, 80)) AS title,
                      j.instruction, j.description, j.hashtags, j.status, j.flagged, j.flag_reason, j.created_at, j.updated_at,
                      u.userid AS user_id, u.userfullname AS user_name, u.useremail AS user_email,
                      (SELECT a.id FROM assets a WHERE a.job_id=j.id AND a.kind='image' ORDER BY (a.id = ANY(j.selected_asset_ids)) DESC, a.id LIMIT 1) AS thumb,
                      (SELECT a.id FROM assets a WHERE a.job_id=j.id AND a.kind='video' ORDER BY (a.id = ANY(j.selected_asset_ids)) DESC, a.id LIMIT 1) AS video,
                      (SELECT COUNT(*) FROM assets a WHERE a.job_id=j.id AND a.kind='image') AS images,
                      COALESCE((SELECT array_agg(DISTINCT p.platform) FROM platform_posts p WHERE p.job_id=j.id
                                AND p.status IN ('posted','simulated')), '{{}}') AS platforms,
                      j.scheduled_platform, j.post_format,
                      COALESCE((SELECT MAX(a.created_at) FROM audit_log a WHERE a.job_id=j.id AND a.action IN ('job_submitted','job_resubmitted')), j.created_at) AS submitted_at
               FROM content_jobs j JOIN users u ON u.userid=j.owner_id
               WHERE {U(user)} AND j.status NOT IN ('generating','failed') AND j.created_at >= %s
               ORDER BY submitted_at DESC LIMIT 2000""", (since,)).fetchall()

    def _decorate(x, words, scan):
        x["type"] = "video" if x["video"] else ("carousel" if x["images"] >= 3 else ("image" if x["images"] else "text"))
        x["post_type"] = media.FORMATS.get(x.pop("post_format") or "", "")
        x["risk"] = risk_of([x["title"], x["instruction"], x["description"], " ".join(x["hashtags"] or [])], words) if scan \
            else {"level": "low", "score": 0, "words": [], "groups": {}}
        x["tab"] = "flagged" if x["flagged"] else next((k for k, v in TAB_STATUS.items() if x["status"] in v), "other")
        x.pop("instruction", None); x.pop("description", None)
        return x

    @r.get("/moderation")
    def moderation(tab: str = "all", q: str = "", type: str = "", platform: str = "", risk: str = "", days: int = 0,
                   page: int = 1, per_page: int = 8, user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        s = get_system(pool)["moderation"]
        with pool.connection() as conn:
            rows = [_decorate(x, s["blocked_words"], s["auto_scan"]) for x in _mod_rows(conn, days, user)]
            ms = limits.month_start()
            prev = (ms - timedelta(days=1)).replace(day=1)
            trend = conn.execute(
                "SELECT COUNT(*) FILTER (WHERE created_at >= %(ms)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(pv)s AND created_at < %(ms)s) AS b "
                f"FROM content_jobs WHERE {O(user, 'owner_id')}", {"ms": ms, "pv": prev}).fetchone()
        counts = {"all": len(rows), "pending": 0, "approved": 0, "rejected": 0, "flagged": 0}
        for x in rows:
            if x["flagged"]:
                counts["flagged"] += 1
            for k, v in TAB_STATUS.items():
                if x["status"] in v:
                    counts[k] += 1
        low = sum(1 for x in rows if x["risk"]["level"] == "low")
        sel = rows
        if tab == "flagged":
            sel = [x for x in sel if x["flagged"]]
        elif tab in TAB_STATUS:
            sel = [x for x in sel if x["status"] in TAB_STATUS[tab]]
        if q.strip():
            ql = q.strip().lower()
            sel = [x for x in sel if ql in (x["title"] or "").lower() or ql in x["user_name"].lower() or ql in x["post_code"].lower()]
        if type:
            sel = [x for x in sel if x["type"] == type]
        if platform:
            sel = [x for x in sel if platform in (x["platforms"] or []) or x["scheduled_platform"] == platform]
        if risk:
            sel = [x for x in sel if x["risk"]["level"] == risk]
        return {"items": sel[off:off + per_page], "total": len(sel), "page": page, "per_page": per_page, "counts": counts,
                "kpi": {"total": len(rows), "total_delta": delta(trend["a"], trend["b"]), "low_risk_pct": round(low * 100 / len(rows), 1) if rows else None},
                "settings": s}

    @r.get("/moderation/{job_id}")
    def moderation_detail(job_id: int, user=Depends(require_super)):
        s = get_system(pool)["moderation"]
        with pool.connection() as conn:
            j = conn.execute(
                "SELECT j.id, 'POST-' || (100000 + j.id) AS post_code, j.seo_title, j.instruction, j.description, j.hashtags, "
                "j.copy_by_platform, j.status, j.flagged, j.flag_reason, j.admin_note, j.rejection_reason, j.created_at, "
                "u.userid AS user_id, u.userfullname AS user_name, u.useremail AS user_email FROM content_jobs j "
                f"JOIN users u ON u.userid=j.owner_id WHERE {U(user)} AND j.id=%s", (job_id,)).fetchone()
            if not j:
                raise HTTPException(404, "Content not found.")
            assets = conn.execute("SELECT a.id, a.kind, a.storage_path FROM assets a JOIN content_jobs j ON j.id=a.job_id "
                                  "WHERE a.job_id=%s AND (j.status IN ('draft','rejected') OR j.selected_asset_ids='{}' OR a.id=ANY(j.selected_asset_ids)) "
                                  "ORDER BY a.id", (job_id,)).fetchall()
            notes = conn.execute(
                "SELECT a.id, a.detail, a.created_at, COALESCE(sa.adminfullname, sp.superadminfullname) AS admin FROM audit_log a "
                "LEFT JOIN admins sa ON sa.adminid=a.actor_admin_id LEFT JOIN superadmins sp ON sp.superadminid=a.actor_superadmin_id "
                "WHERE a.job_id=%s AND a.action='moderation_note' ORDER BY a.created_at DESC", (job_id,)).fetchall()
            posts = conn.execute("SELECT platform, status, account_name FROM platform_posts WHERE job_id=%s", (job_id,)).fetchall()
            sizes = media_store.sizes(conn, [a["storage_path"] for a in assets])
        out_assets = [{"id": a["id"], "kind": a["kind"], "bytes": sizes.get(a["storage_path"]), "name": Path(a["storage_path"]).name} for a in assets]
        risk = risk_of([j["seo_title"], j["instruction"], j["description"], " ".join(j["hashtags"] or [])], s["blocked_words"])
        j.pop("instruction", None)
        return {**j, "assets": out_assets, "risk": risk, "notes": notes, "posts": posts}

    @r.post("/moderation/{job_id}/flag")
    def flag(job_id: int, body: FlagIn, user=Depends(require_super)):
        reason = body.reason.strip()[:300] or "Flagged by admin"
        with pool.connection() as conn:
            row = conn.execute(f"UPDATE content_jobs SET flagged=TRUE, flag_reason=%s WHERE id=%s AND {O(user, 'owner_id')} RETURNING owner_id", (reason, job_id)).fetchone()
            if row:
                audit(conn, user["id"], "content_flagged", job_id, {"reason": reason})
        if not row:
            raise HTTPException(404, "Content not found.")
        return {"ok": True}

    @r.post("/moderation/{job_id}/unflag")
    def unflag(job_id: int, user=Depends(require_super)):
        with pool.connection() as conn:
            if not conn.execute(f"UPDATE content_jobs SET flagged=FALSE, flag_reason=NULL WHERE id=%s AND {O(user, 'owner_id')} "
                                "RETURNING id", (job_id,)).fetchone():
                raise HTTPException(404, "Content not found.")
            audit(conn, user["id"], "content_unflagged", job_id)
        return {"ok": True}

    @r.post("/moderation/{job_id}/note")
    def add_note(job_id: int, body: NoteIn, user=Depends(require_super)):
        text = body.text.strip()
        if not 1 <= len(text) <= 1000:
            raise HTTPException(400, "Write a note (up to 1000 characters).")
        with pool.connection() as conn:
            if not conn.execute(f"SELECT 1 FROM content_jobs WHERE id=%s AND {O(user, 'owner_id')}", (job_id,)).fetchone():
                raise HTTPException(404, "Content not found.")
            audit(conn, user["id"], "moderation_note", job_id, {"note": text})
        return {"ok": True}

    @r.put("/moderation-settings")
    def moderation_settings(body: ModSettingsIn, user=Depends(require_super)):
        only_super(user)
        s = get_system(pool, fresh=True)
        if body.auto_scan is not None:
            s["moderation"]["auto_scan"] = body.auto_scan
        if body.blocked_words is not None:
            s["moderation"]["blocked_words"] = sorted({w.strip().lower()[:40] for w in body.blocked_words if w.strip()})[:300]
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "moderation_rules_updated")
        return {"ok": True}

    def _models(conn):
        sets = {x["model_id"]: x for x in conn.execute("SELECT * FROM ai_model_settings").fetchall()}
        t0 = now() - timedelta(days=30)
        text_use = {x["model_choice"]: x for x in conn.execute(
            "SELECT model_choice, COUNT(*) AS n, MAX(created_at) AS last FROM content_jobs WHERE created_at >= %s GROUP BY 1", (t0,)).fetchall()}
        media_use = {x["provider"]: x for x in conn.execute(
            "SELECT provider, COUNT(*) AS n, MAX(created_at) AS last FROM assets WHERE created_at >= %s GROUP BY 1", (t0,)).fetchall()}
        from agent import provider_name
        out = []
        for b in limits.all_brains():
            pname = provider_name(b["url"])
            for m in b["models"]:
                mid = f"{b['idx']}:{m}"
                use = text_use.get(mid)
                out.append({"id": mid, "name": m, "model": m, "provider": pname, "type": "text", "ready": True,
                            "note": f"Text brain #{b['idx'] or 1} · writes titles, captions and scene prompts",
                            "usage_30d": use["n"] if use else 0, "last_used": use["last"] if use else None})
        for kind, lst in (("image", media.IMAGE_MODELS), ("video", media.VIDEO_MODELS)):
            for m in lst:
                use = media_use.get(m["id"][:50])
                out.append({"id": m["id"], "name": m["label"], "model": m["model"], "provider": media.SERVICE.get(m["provider"], "Your server"), "type": kind,
                            "ready": limits.media_ready_ignoring_switch(m), "note": m["note"],
                            "usage_30d": use["n"] if use else 0, "last_used": use["last"] if use else None})
        for x in out:
            s = sets.get(x["id"])
            x["enabled"] = s["enabled"] if s else True
            x["monthly_quota"] = s["monthly_quota"] if s else None
            x["cost_per_1k"] = num(s["cost_per_1k"]) if s and s["cost_per_1k"] is not None else None
            x["notes"] = s["notes"] if s else ""
            x["status"] = "disabled" if not x["enabled"] else ("active" if x["ready"] else "not_configured")
            if x["status"] == "active" and x["monthly_quota"] and x["usage_30d"] >= x["monthly_quota"]:
                x["status"] = "limited"
        auto_jobs = text_use.get("auto")
        return out, (auto_jobs["n"] if auto_jobs else 0)

    @r.get("/ai-models")
    def ai_models(user=Depends(require_super)):
        with pool.connection() as conn:
            items, auto_jobs = _models(conn)
            t0 = now() - timedelta(days=30)
            req = series(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM job_steps WHERE tool_name IN ('write_copy','create_media') "
                               "AND created_at >= %(since)s GROUP BY 1", {}, 30)
            prev = conn.execute("SELECT COUNT(*) FILTER (WHERE created_at >= %s) AS a, COUNT(*) FILTER (WHERE created_at >= %s AND created_at < %s) AS b "
                                "FROM job_steps WHERE tool_name IN ('write_copy','create_media')",
                                (t0, t0 - timedelta(days=30), t0)).fetchone()
            fail = conn.execute("SELECT COUNT(*) FILTER (WHERE status='failed') AS f, COUNT(*) AS t FROM job_steps WHERE created_at >= %s",
                                (t0,)).fetchone()
            durations = conn.execute(
                "SELECT AVG(EXTRACT(EPOCH FROM (s2.created_at - s1.created_at))) AS secs FROM job_steps s1 "
                "JOIN job_steps s2 ON s2.job_id=s1.job_id AND s2.step_no=s1.step_no+1 WHERE s1.created_at >= %s", (t0,)).fetchone()
        providers = {}
        for x in items:
            p = providers.setdefault(x["provider"], {"name": x["provider"], "models": 0, "ready": 0})
            p["models"] += 1
            p["ready"] += 1 if x["status"] == "active" else 0
        est_cost = sum((x["usage_30d"] or 0) * (x["cost_per_1k"] or 0) / 1000 for x in items)
        return {"items": items, "providers": list(providers.values()), "can_change": is_super(user),
                "kpi": {"total": len(items), "active": sum(1 for x in items if x["status"] == "active"),
                        "requests": prev["a"], "requests_delta": delta(prev["a"], prev["b"]),
                        "auto_jobs": auto_jobs, "failed_pct": round(fail["f"] * 100 / fail["t"], 1) if fail["t"] else None,
                        "avg_step_seconds": round(num(durations["secs"]), 1) if durations["secs"] else None,
                        "est_cost": round(est_cost, 2)},
                "series": {"requests": req}, "labels": labels(30)}

    @r.put("/ai-models/{model_id:path}")
    def set_model(model_id: str, body: ModelSettingIn, user=Depends(require_super)):
        only_super(user)
        with pool.connection() as conn:
            known = {x["id"] for x in _models(conn)[0]}
            if model_id not in known:
                raise HTTPException(404, "Unknown model.")
            cur = conn.execute("SELECT * FROM ai_model_settings WHERE model_id=%s", (model_id,)).fetchone() or {}
            vals = {"enabled": body.enabled if body.enabled is not None else cur.get("enabled", True),
                    "monthly_quota": body.monthly_quota if body.monthly_quota is not None else cur.get("monthly_quota"),
                    "cost_per_1k": body.cost_per_1k if body.cost_per_1k is not None else cur.get("cost_per_1k"),
                    "notes": (body.notes if body.notes is not None else cur.get("notes", ""))[:500]}
            if vals["monthly_quota"] is not None and vals["monthly_quota"] <= 0:
                vals["monthly_quota"] = None
            conn.execute(
                "INSERT INTO ai_model_settings (model_id, enabled, monthly_quota, cost_per_1k, notes) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT (model_id) DO UPDATE SET enabled=EXCLUDED.enabled, monthly_quota=EXCLUDED.monthly_quota, "
                "cost_per_1k=EXCLUDED.cost_per_1k, notes=EXCLUDED.notes, updated_at=NOW()",
                (model_id, vals["enabled"], vals["monthly_quota"], vals["cost_per_1k"], vals["notes"]))
            audit(conn, user["id"], "ai_model_updated", None, {"model": model_id, "enabled": vals["enabled"]})
        limits.clear_switch_cache()
        return {"ok": True}

    @r.post("/ai-models/test")
    def test_model(body: TestModelIn, user=Depends(require_super)):
        """Sends one tiny request to a text model and times it. A picture or video model makes one real test file in the background."""
        from openai import OpenAI
        import service_check
        if service_check.model(body.model_id)[0]:
            only_super(user)                     # some of these cost the owner money
            try:
                return service_check.start(body.model_id)
            except ValueError as e:
                raise HTTPException(400, str(e))
        idx, _, model = body.model_id.partition(":")
        brain = next((b for b in limits.all_brains() if str(b["idx"]) == idx and model in b["models"]), None)
        if not brain:
            raise HTTPException(400, "This model cannot be tested.")
        t = time.perf_counter()
        try:
            c = OpenAI(api_key=brain["key"], base_url=brain["url"], timeout=30, max_retries=0)
            out = c.chat.completions.create(model=model, messages=[{"role": "user", "content": "Reply with the single word OK."}],
                                            max_tokens=5)
            text = (out.choices[0].message.content or "").strip()[:40]
            return {"ok": True, "reply": text, "ms": round((time.perf_counter() - t) * 1000)}
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "ms": round((time.perf_counter() - t) * 1000)}

    @r.get("/ai-models/test")
    def test_state(model_id: str, user=Depends(require_super)):
        import service_check
        return service_check.state(model_id)

    @r.get("/ai-models/test-file")
    def test_file(model_id: str, user=Depends(require_super)):
        import service_check
        f = service_check.file(model_id)
        if not f:
            raise HTTPException(404, "There is no test file for this model.")
        return FileResponse(f, headers={"Cache-Control": "no-store"})

    @r.get("/ai-models/services")
    def services(user=Depends(require_super)):
        """Is every picture and video service reachable with its key? Costs nothing."""
        import service_check
        return {"services": service_check.keys(), "log": service_check.last_lines() if is_super(user) else []}

    @r.get("/integrations")
    def integrations(q: str = "", category: str = "", page: int = 1, per_page: int = 8, user=Depends(require_super)):
        from social_oauth import oauth_ready
        page, per_page, off = page_args(page, per_page)
        t0 = now() - timedelta(days=30)
        CU = O(user, "user_id")
        PJ = "TRUE" if is_super(user) else f"job_id IN (SELECT id FROM content_jobs WHERE {O(user, 'owner_id')})"
        with pool.connection() as conn:
            accts = conn.execute(
                "SELECT platform, COUNT(*) AS n, COUNT(*) FILTER (WHERE mode='live') AS live, COUNT(DISTINCT user_id) AS users, "
                f"MAX(connected_at) AS last FROM platform_connections WHERE {CU} GROUP BY 1").fetchall()
            posts = conn.execute(
                "SELECT platform, COUNT(*) FILTER (WHERE status IN ('posted','simulated')) AS ok, COUNT(*) FILTER (WHERE status='failed') AS failed, "
                f"MAX(posted_at) AS last FROM platform_posts WHERE {PJ} AND created_at >= %s GROUP BY 1", (t0,)).fetchall()
            syncs = conn.execute("SELECT COUNT(*) FILTER (WHERE created_at >= %s) AS a, COUNT(*) FILTER (WHERE created_at >= %s AND created_at < %s) AS b "
                                 f"FROM platform_posts WHERE {PJ}", (t0, t0 - timedelta(days=30), t0)).fetchone()
            media_n = conn.execute(f"SELECT COUNT(*) AS n FROM assets WHERE {PJ} AND created_at >= %s", (t0,)).fetchone()["n"]
            api_n = conn.execute(f"SELECT COALESCE(SUM(requests),0) AS n FROM api_usage WHERE {CU} AND day >= %s::date", (t0,)).fetchone()["n"]
            logs = conn.execute(
                f"SELECT a.id, a.action, a.created_at, a.status, a.detail, {ACTOR_NAME} AS actor FROM audit_log a {ACTOR_JOIN} "
                f"WHERE {AL(user)} AND a.action IN ('platform_connected','platform_disconnected','job_posted','connection_removed') "
                "ORDER BY a.created_at DESC LIMIT 8").fetchall()
            w, p = [U(user)], {}
            if q.strip():
                w.append("(u.userfullname ILIKE %(q)s OR c.account_name ILIKE %(q)s OR c.platform ILIKE %(q)s)"); p["q"] = f"%{q.strip()}%"
            conns_total = conn.execute(f"SELECT COUNT(*) AS n FROM platform_connections c JOIN users u ON u.userid=c.user_id WHERE {' AND '.join(w)}", p).fetchone()["n"]
            connections = conn.execute(
                f"SELECT c.id, c.platform, c.account_name, c.mode, c.connected_at, c.expires_at, u.userid AS user_id, u.userfullname AS user_name, "
                f"b.name AS business FROM platform_connections c JOIN users u ON u.userid=c.user_id LEFT JOIN brands b ON b.id=c.brand_id "
                f"WHERE {' AND '.join(w)} ORDER BY c.connected_at DESC LIMIT %(l)s OFFSET %(o)s", {**p, "l": per_page, "o": off}).fetchall()
            last_sync = conn.execute(f"SELECT MAX(created_at) AS t FROM platform_posts WHERE {PJ}").fetchone()["t"]
        ready = set(oauth_ready())
        a_by, p_by = {x["platform"]: x for x in accts}, {x["platform"]: x for x in posts}
        social = []
        for pf in PLATFORMS:
            a, pp = a_by.get(pf), p_by.get(pf)
            social.append({"key": pf, "category": "social", "accounts": a["n"] if a else 0, "live": a["live"] if a else 0,
                           "users": a["users"] if a else 0, "last_connected": a["last"] if a else None,
                           "posts_30d": pp["ok"] if pp else 0, "failed_30d": pp["failed"] if pp else 0,
                           "last_post": pp["last"] if pp else None, "oauth_ready": pf in ready,
                           "status": "connected" if (a and a["n"]) else ("ready" if pf in ready else "not_set_up")})
        server = server_integrations()
        cats = {"social": len(PLATFORMS), "ai": sum(1 for s in server if s["category"] == "ai"),
                "storage": sum(1 for s in server if s["category"] == "storage"),
                "automation": sum(1 for s in server if s["category"] == "automation")}
        connected = sum(1 for s in social if s["status"] == "connected") + sum(1 for s in server if s["status"] == "connected" and s["category"] != "social")
        pending = sum(1 for s in social if s["status"] == "ready")
        total = len(social) + sum(1 for s in server if s["category"] != "social")
        return {"social": social, "server": [s for s in server if s["category"] != "social"], "categories": cats,
                "kpi": {"total": total, "connected": connected, "pending": pending, "disconnected": total - connected - pending,
                        "syncs": syncs["a"], "syncs_delta": delta(syncs["a"], syncs["b"]), "last_sync": last_sync,
                        "media_30d": media_n, "api_30d": api_n},
                "logs": logs, "connections": {"items": connections, "total": conns_total, "page": page, "per_page": per_page},
                "env": {"public_base_url": bool(os.environ.get("PUBLIC_BASE_URL")), "token_key": bool(os.environ.get("TOKEN_KEY")),
                        "publish_mode": os.environ.get("PUBLISH_MODE", "dry_run")}}

    @r.delete("/integrations/connections/{cid}")
    def remove_connection(cid: int, user=Depends(require_super)):
        with pool.connection() as conn:
            row = conn.execute(f"DELETE FROM platform_connections WHERE id=%s AND {O(user, 'user_id')} "
                               "RETURNING user_id, platform, account_name", (cid,)).fetchone()
            if row:
                notify(conn, "user", row["user_id"], "integration", "integrations", None,
                       f"The administrator disconnected your {row['platform']} account {row['account_name']}.")
                audit(conn, user["id"], "connection_removed", None, {"platform": row["platform"], "user_id": row["user_id"]})
        if not row:
            raise HTTPException(404, "Connection not found.")
        return {"ok": True}

    @r.get("/templates")
    def templates(q: str = "", category: str = "", status: str = "", platform: str = "", user=Depends(require_super)):
        t0 = now() - timedelta(days=30)
        with pool.connection() as conn:
            rows = conn.execute(
                """SELECT t.*, sa.adminfullname AS created_by,
                     (SELECT COUNT(*) FROM content_jobs j WHERE j.template_id=t.id) AS runs,
                     (SELECT COUNT(*) FROM content_jobs j WHERE j.template_id=t.id AND j.created_at >= %(t0)s) AS runs_30d,
                     (SELECT COUNT(DISTINCT owner_id) FROM content_jobs j WHERE j.template_id=t.id) AS users,
                     (SELECT COUNT(*) FROM content_jobs j WHERE j.template_id=t.id AND j.status <> 'failed' AND j.status <> 'generating') AS ok,
                     (SELECT COUNT(*) FROM content_jobs j WHERE j.template_id=t.id AND j.status <> 'generating') AS done,
                     (SELECT MAX(created_at) FROM content_jobs j WHERE j.template_id=t.id) AS last_run
                   FROM workflow_templates t LEFT JOIN admins sa ON sa.adminid=t.created_by_admin ORDER BY t.is_popular DESC, t.id""",
                {"t0": t0}).fetchall()
            prev = conn.execute(
                "SELECT COUNT(*) FILTER (WHERE created_at >= %s) AS a, COUNT(*) FILTER (WHERE created_at >= %s AND created_at < %s) AS b, "
                "COUNT(DISTINCT owner_id) AS users FROM content_jobs WHERE template_id IS NOT NULL",
                (t0, t0 - timedelta(days=30), t0)).fetchone()
            s_runs = series(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE template_id IS NOT NULL "
                                  "AND created_at >= %(since)s GROUP BY 1", {}, 30)
            avg = conn.execute(
                "SELECT AVG(EXTRACT(EPOCH FROM (s.last - j.created_at))) AS secs FROM content_jobs j "
                "JOIN LATERAL (SELECT MAX(created_at) AS last FROM job_steps WHERE job_id=j.id) s ON TRUE "
                "WHERE j.template_id IS NOT NULL AND j.status NOT IN ('generating','failed') AND j.created_at >= %s", (t0,)).fetchone()
        for x in rows:
            x["success_rate"] = round(x["ok"] * 100 / x["done"], 1) if x["done"] else None
        cats = {}
        for x in rows:
            cats[x["category"]] = cats.get(x["category"], 0) + 1
        ok = sum(x["ok"] for x in rows); done = sum(x["done"] for x in rows)
        sel = rows
        if q.strip():
            sel = [x for x in sel if q.strip().lower() in (x["name"] + " " + x["description"]).lower()]
        if category:
            sel = [x for x in sel if x["category"] == category]
        if status:
            sel = [x for x in sel if x["status"] == status]
        if platform:
            sel = [x for x in sel if platform in (x["platforms"] or [])]
        return {"items": sel, "categories": cats,
                "kpi": {"total": len(rows), "active": sum(1 for x in rows if x["status"] == "active"),
                        "runs_30d": prev["a"], "runs_delta": delta(prev["a"], prev["b"]), "users": prev["users"],
                        "avg_seconds": round(num(avg["secs"]), 1) if avg["secs"] else None,
                        "success_rate": round(ok * 100 / done, 1) if done else None},
                "series": {"runs": s_runs}, "labels": labels(30)}

    def _tpl_values(body: TemplateIn):
        name = body.name.strip()
        if not 3 <= len(name) <= 100:
            raise HTTPException(400, "Template name must be 3 to 100 characters.")
        if body.status not in ("active", "paused"):
            raise HTTPException(400, "Status must be active or paused.")
        if body.post_format not in media.FORMATS:
            raise HTTPException(400, "Unknown post format.")
        plats = [p for p in body.platforms if p in PLATFORMS]
        steps = [s.strip()[:30] for s in body.steps if s.strip()][:8] or ["Input", "AI Generate", "Publish"]
        tags = [t.strip()[:24] for t in body.tags if t.strip()][:6]
        return (name, body.description.strip()[:300], body.category.strip()[:30] or "content", plats, steps,
                body.content_type.strip()[:30] or "auto", body.post_format, body.prompt_template.strip()[:1000], tags,
                body.status, body.is_popular)

    @r.post("/templates")
    def create_template(body: TemplateIn, user=Depends(require_super)):
        only_super(user)
        v = _tpl_values(body)
        with pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO workflow_templates (name, description, category, platforms, steps, content_type, post_format, "
                "prompt_template, tags, status, is_popular, created_by_admin) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (*v, admin_id(user))).fetchone()
            audit(conn, user["id"], "template_created", None, {"template": v[0]})
        return {"id": row["id"]}

    @r.put("/templates/{tid}")
    def update_template(tid: int, body: TemplateIn, user=Depends(require_super)):
        only_super(user)
        v = _tpl_values(body)
        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE workflow_templates SET name=%s, description=%s, category=%s, platforms=%s, steps=%s, content_type=%s, "
                "post_format=%s, prompt_template=%s, tags=%s, status=%s, is_popular=%s, updated_at=NOW() WHERE id=%s RETURNING id",
                (*v, tid)).fetchone()
            if row:
                audit(conn, user["id"], "template_updated", None, {"template": v[0]})
        if not row:
            raise HTTPException(404, "Template not found.")
        return {"ok": True}

    @r.post("/templates/{tid}/duplicate")
    def duplicate_template(tid: int, user=Depends(require_super)):
        only_super(user)
        with pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO workflow_templates (name, description, category, platforms, steps, content_type, post_format, "
                "prompt_template, tags, status, created_by_admin) SELECT left(name || ' (copy)', 100), description, category, "
                "platforms, steps, content_type, post_format, prompt_template, tags, 'paused', %s FROM workflow_templates "
                "WHERE id=%s RETURNING id", (admin_id(user), tid)).fetchone()
            if row:
                audit(conn, user["id"], "template_created", None, {"from": tid})
        if not row:
            raise HTTPException(404, "Template not found.")
        return {"id": row["id"]}

    @r.delete("/templates/{tid}")
    def delete_template(tid: int, user=Depends(require_super)):
        only_super(user)
        with pool.connection() as conn:
            row = conn.execute("DELETE FROM workflow_templates WHERE id=%s RETURNING name", (tid,)).fetchone()
            if row:
                audit(conn, user["id"], "template_deleted", None, {"template": row["name"]})
        if not row:
            raise HTTPException(404, "Template not found.")
        return {"ok": True}

    @r.post("/templates/bulk-status")
    def bulk_status(body: BulkStatusIn, user=Depends(require_super)):
        only_super(user)
        if body.status not in ("active", "paused"):
            raise HTTPException(400, "Status must be active or paused.")
        with pool.connection() as conn:
            n = conn.execute("UPDATE workflow_templates SET status=%s, updated_at=NOW() WHERE id = ANY(%s)",
                             (body.status, body.ids or [])).rowcount
            audit(conn, user["id"], "templates_bulk_status", None, {"status": body.status, "count": n})
        return {"ok": True, "updated": n}

    @r.get("/system-settings")
    def system_settings(user=Depends(require_super)):
        s = get_system(pool, fresh=True)
        ws = get_workspace(pool)
        smtp = dict(s["smtp"])
        smtp["has_password"] = bool(smtp.pop("password_enc", "") or os.environ.get("SMTP_PASSWORD"))
        if not is_super(user):           # admins may look at settings, only the super admin changes them
            smtp = {"has_password": smtp["has_password"], "host": "", "username": ""}
        with pool.connection() as conn:
            stored = media_store.totals(conn)
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        backups = sorted(({"name": f.name, "bytes": f.stat().st_size,
                           "created_at": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)}
                          for f in BACKUP_DIR.glob("backup_*.json")), key=lambda b: b["created_at"], reverse=True)[:10]
        return {"system": {**s, "smtp": smtp},
                "workspace": {"workspace_name": ws.get("workspace_name", APP_NAME), "language": ws.get("language", "English"),
                              "timezone": ws.get("timezone", "Asia/Kolkata"), "has_logo": bool(ws.get("logo"))},
                "env": {"token_key": bool(os.environ.get("TOKEN_KEY")), "smtp_env": bool(os.environ.get("SMTP_HOST")),
                        "email_ready": smtp_ready(pool), "publish_mode": os.environ.get("PUBLISH_MODE", "dry_run")},
                "health": health_items(), "backups": backups, "media": stored}

    @r.post("/system-settings/start-fresh")
    def start_fresh(body: StartFreshIn, user=Depends(require_super)):
        """Deletes every post, picture and video of everybody. The next post is POST-100001. This cannot be undone."""
        only_super(user)
        if body.confirm.strip() != "DELETE ALL":
            raise HTTPException(400, "Type DELETE ALL to confirm.")
        try:
            with pool.connection() as conn:
                gone = media_store.start_fresh(conn)
                audit(conn, user["id"], "started_fresh", None, gone)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"ok": True, **gone, "files": media_store.clear_files()}

    @r.put("/system-settings")
    def save_system_settings(body: dict, user=Depends(require_super)):
        only_super(user)
        s = get_system(pool, fresh=True)
        for section, values in body.items():
            if section not in SYSTEM_DEFAULTS or not isinstance(values, dict):
                raise HTTPException(400, f"Unknown settings section: {section}")
            for k, v in values.items():
                if k == "password":   # SMTP password: encrypted, never stored as plain text
                    if v:
                        if not os.environ.get("TOKEN_KEY"):
                            raise HTTPException(400, "To save an SMTP password here, add TOKEN_KEY to .env (or put SMTP_PASSWORD in .env).")
                        from social_oauth import encrypt
                        s["smtp"]["password_enc"] = encrypt(str(v))
                    continue
                if k not in SYSTEM_DEFAULTS[section] or k == "password_enc":
                    raise HTTPException(400, f"Unknown setting: {section}.{k}")
                default = SYSTEM_DEFAULTS[section][k]
                if isinstance(default, bool):
                    v = bool(v)
                elif isinstance(default, int):
                    try:
                        v = int(v)
                    except (TypeError, ValueError):
                        raise HTTPException(400, f"{section}.{k} must be a number.")
                    if v < 0:
                        raise HTTPException(400, f"{section}.{k} cannot be negative.")
                elif isinstance(default, str):
                    v = str(v).strip()[:300]
                s[section][k] = v
        if s["security"]["max_login_attempts"] < 3:
            raise HTTPException(400, "Allow at least 3 login attempts.")
        if s["security"]["session_hours"] < 1:
            raise HTTPException(400, "Session timeout must be at least 1 hour.")
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "system_settings_updated", None, {"sections": list(body.keys())})
        return {"ok": True}

    @r.post("/system-settings/test-email")
    def test_email(body: TestEmailIn, user=Depends(require_super)):
        only_super(user)
        to = body.to.strip().lower()
        if not EMAIL_RE.match(to):
            raise HTTPException(400, "Enter a valid email address.")
        ok, err = send_mail(pool, to, f"{APP_NAME} test email", f"Your {APP_NAME} email settings work.")
        if not ok:
            raise HTTPException(400, err)
        return {"ok": True}

    @r.post("/backups")
    def create_backup(user=Depends(require_super)):
        only_super(user)
        """A JSON copy of every table (passwords stay hashed) without the pictures and videos: those are saved with pg_dump. Saved in storage/backups/."""
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        out = {"created_at": now().isoformat(), "tables": {}}
        with pool.connection() as conn:
            tables = [x["tablename"] for x in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'media_files' ORDER BY 1").fetchall()]
            for t in tables:
                out["tables"][t] = conn.execute(f'SELECT * FROM "{t}"').fetchall()
        name = f"backup_{now().strftime('%Y%m%d_%H%M%S')}.json"

        def enc(o):
            if isinstance(o, (datetime, date)):
                return o.isoformat()
            if isinstance(o, Decimal):
                return float(o)
            return str(o)
        (BACKUP_DIR / name).write_text(json.dumps(out, default=enc), encoding="utf-8")
        with pool.connection() as conn:
            audit(conn, user["id"], "backup_created", None, {"file": name})
        return {"ok": True, "name": name}

    @r.get("/backups/{name}")
    def download_backup(name: str, user=Depends(require_super)):
        only_super(user)
        if not re.fullmatch(r"backup_\d{8}_\d{6}\.json", name):
            raise HTTPException(404, "Not found.")
        f = BACKUP_DIR / name
        if not f.is_file():
            raise HTTPException(404, "Not found.")
        return FileResponse(f, media_type="application/json", filename=name)

    @r.get("/reports")
    def reports(days: int = 30, user=Depends(require_super)):
        days = max(7, min(days, 365))
        t0 = now() - timedelta(days=days)
        t1 = t0 - timedelta(days=days)
        P = {"t0": t0, "t1": t1}
        UU, J, SU = U(user, "users"), O(user, "owner_id"), O(user, "user_id")
        JA = "TRUE" if is_super(user) else f"job_id IN (SELECT id FROM content_jobs WHERE {J})"
        with pool.connection() as conn:
            expire_subscriptions(conn)

            def pair(sql):
                row = conn.execute(sql, P).fetchone()
                return num(row["a"]), num(row["b"])

            users_total = conn.execute(f"SELECT COUNT(*) AS n FROM users WHERE {UU}").fetchone()["n"]
            users_new = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM users WHERE {UU}")
            subs = conn.execute(f"SELECT COUNT(*) AS n FROM subscriptions WHERE {SU} AND status='active'").fetchone()["n"]
            subs_new = pair(f"SELECT COUNT(*) FILTER (WHERE started_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE started_at >= %(t1)s AND started_at < %(t0)s) AS b FROM subscriptions WHERE {SU}")
            revenue = pair(f"SELECT COALESCE(SUM(amount) FILTER (WHERE created_at >= %(t0)s),0) AS a, COALESCE(SUM(amount) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s),0) AS b FROM payments WHERE {SU} AND status='paid'")
            content = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM content_jobs WHERE {J}")
            videos = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM assets WHERE {JA} AND kind='video'")
            images = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM assets WHERE {JA} AND kind='image'")
            execs = pair(f"SELECT COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS b FROM job_steps WHERE {JA}")
            okfail = conn.execute(
                "SELECT COUNT(*) FILTER (WHERE status='failed' AND created_at >= %(t0)s) AS f, "
                "COUNT(*) FILTER (WHERE status NOT IN ('generating') AND created_at >= %(t0)s) AS t, "
                "COUNT(*) FILTER (WHERE status='failed' AND created_at >= %(t1)s AND created_at < %(t0)s) AS fb, "
                f"COUNT(*) FILTER (WHERE status NOT IN ('generating') AND created_at >= %(t1)s AND created_at < %(t0)s) AS tb FROM content_jobs WHERE {J}", P).fetchone()
            gen = conn.execute(
                "SELECT AVG(EXTRACT(EPOCH FROM (s.last - j.created_at))) FILTER (WHERE j.created_at >= %(t0)s) AS a, "
                "AVG(EXTRACT(EPOCH FROM (s.last - j.created_at))) FILTER (WHERE j.created_at >= %(t1)s AND j.created_at < %(t0)s) AS b "
                "FROM content_jobs j JOIN LATERAL (SELECT MAX(created_at) AS last FROM job_steps WHERE job_id=j.id) s ON TRUE "
                f"WHERE {J} AND j.status NOT IN ('generating','failed')", P).fetchone()
            rev_plan = conn.execute(
                "SELECT p.created_at::date AS d, COALESCE(pl.name, 'Other') AS plan, SUM(p.amount) AS n FROM payments p "
                "LEFT JOIN subscriptions s ON s.id=p.subscription_id LEFT JOIN plans pl ON pl.id=s.plan_id "
                f"WHERE {O(user, 'p.user_id')} AND p.status='paid' AND p.created_at >= %s GROUP BY 1, 2", ((now() - timedelta(days=days - 1)).date(),)).fetchall()
            new_users = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM users WHERE {UU} AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_content = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE {J} AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_exec = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM job_steps WHERE {JA} AND created_at >= %(since)s GROUP BY 1", {}, days)
            s_active = series(conn, f"SELECT day AS d, COUNT(DISTINCT user_id) AS n FROM api_usage WHERE {SU} AND day >= %(since)s GROUP BY 1", {}, days)
            sub_split = conn.execute("SELECT pl.name AS plan, COUNT(*) AS n FROM subscriptions s JOIN plans pl ON pl.id=s.plan_id "
                                     f"WHERE {O(user, 's.user_id')} AND s.status='active' GROUP BY 1 ORDER BY 2 DESC").fetchall()
            top_plans = conn.execute(
                f"SELECT pl.name AS plan, (SELECT COUNT(*) FROM subscriptions s2 WHERE s2.plan_id=pl.id AND s2.status='active' AND {O(user, 's2.user_id')}) AS subscribers, "
                "COALESCE(SUM(p.amount) FILTER (WHERE p.created_at >= %s AND p.status='paid'),0) AS revenue FROM plans pl "
                f"LEFT JOIN subscriptions s ON s.plan_id=pl.id AND {O(user, 's.user_id')} LEFT JOIN payments p ON p.subscription_id=s.id GROUP BY pl.id ORDER BY revenue DESC, pl.sort_order",
                (t0,)).fetchall()
            top_users = conn.execute(
                "SELECT u.userid AS id, u.userfullname AS name, u.plan, COUNT(DISTINCT j.id) AS content, "
                "(SELECT COUNT(*) FROM job_steps s JOIN content_jobs j2 ON j2.id=s.job_id WHERE j2.owner_id=u.userid AND s.created_at >= %(t0)s) AS runs "
                f"FROM users u JOIN content_jobs j ON j.owner_id=u.userid AND j.created_at >= %(t0)s WHERE {U(user)} GROUP BY u.userid ORDER BY content DESC LIMIT 5", P).fetchall()
            features = conn.execute(
                f"SELECT (SELECT COUNT(*) FROM job_steps WHERE {JA} AND tool_name='write_copy' AND created_at >= %(t0)s) AS content, "
                f"(SELECT COUNT(*) FROM assets WHERE {JA} AND kind='video' AND created_at >= %(t0)s) AS video, "
                f"(SELECT COUNT(*) FROM content_jobs WHERE {J} AND template_id IS NOT NULL AND created_at >= %(t0)s) AS workflows, "
                f"(SELECT COUNT(DISTINCT job_id) FROM platform_posts WHERE {JA} AND status IN ('posted','simulated') AND created_at >= %(t0)s) AS publishing, "
                f"(SELECT COUNT(*) FROM content_jobs WHERE {J} AND scheduled_at IS NOT NULL AND created_at >= %(t0)s) AS scheduling", P).fetchone()
        start = (now() - timedelta(days=days - 1)).date()
        plan_names = sorted({x["plan"] for x in rev_plan})
        rev_series = {pn: [0.0] * days for pn in plan_names}
        for x in rev_plan:
            i = (x["d"] - start).days
            if 0 <= i < days:
                rev_series[x["plan"]][i] += num(x["n"])
        cum, run = [], users_total - sum(new_users)
        for v in new_users:
            run += v
            cum.append(run)
        sr = round((okfail["t"] - okfail["f"]) * 100 / okfail["t"], 1) if okfail["t"] else None
        srb = round((okfail["tb"] - okfail["fb"]) * 100 / okfail["tb"], 1) if okfail["tb"] else None
        return {
            "days": days, "labels": labels(days),
            "kpi": {"users": users_total, "users_delta": delta(*users_new), "subs": subs, "subs_delta": delta(*subs_new),
                    "revenue": revenue[0], "revenue_delta": delta(*revenue), "content": content[0], "content_delta": delta(*content),
                    "executions": execs[0], "executions_delta": delta(*execs), "success_rate": sr,
                    "success_delta": None if sr is None or srb is None else round(sr - srb, 1)},
            "revenue_by_plan": rev_series, "user_growth": cum, "new_users": new_users,
            "usage_table": [
                {"label": "Content Generated", "value": content[0], "delta": delta(*content)},
                {"label": "Videos Generated", "value": videos[0], "delta": delta(*videos)},
                {"label": "Images Generated", "value": images[0], "delta": delta(*images)},
                {"label": "AI Executions", "value": execs[0], "delta": delta(*execs)},
                {"label": "Avg. Generation Time", "value": round(num(gen["a"]), 1) if gen["a"] else None, "unit": "s",
                 "delta": delta(num(gen["a"]), num(gen["b"])) if gen["a"] and gen["b"] else None, "lower_is_better": True},
            ],
            "subscriptions": sub_split,
            "features": [{"label": "AI Content Generation", "value": features["content"]},
                         {"label": "Video Generation", "value": features["video"]},
                         {"label": "Workflow Automation", "value": features["workflows"]},
                         {"label": "Auto Publishing", "value": features["publishing"]},
                         {"label": "Scheduling", "value": features["scheduling"]}],
            "trends": {"content": s_content, "executions": s_exec, "active_users": s_active},
            "top_plans": top_plans, "top_users": top_users,
        }

    EVENT_SQL = """CASE
        WHEN a.action IN ('login_failed','password_changed','password_reset_requested','password_reset_done','password_reset_by_admin',
                          'password_reset_sent','user_login','admin_login','superadmin_login','signup','user_signup') THEN 'security'
        WHEN a.action IN ('platform_connected','platform_disconnected','job_posted','connection_removed') THEN 'integration'
        WHEN a.action LIKE 'template%%' OR a.action = 'draft_ready' THEN 'workflow'
        WHEN a.actor_admin_id IS NOT NULL OR a.actor_superadmin_id IS NOT NULL THEN 'admin'
        WHEN a.actor_id IS NOT NULL THEN 'user'
        ELSE 'system' END"""

    def _audit_where(user, type_, user_q, status, days, q, admin=None):
        w, p = [AL(user)], {}
        if admin and is_super(user):          # the super admin looks at one admin's area
            w.append("a.admin_id = %(adm)s"); p["adm"] = admin
        if type_:
            w.append(f"({EVENT_SQL}) = %(type)s"); p["type"] = type_
        if user_q.strip():
            w.append(f"(COALESCE({ACTOR_NAME}, '') ILIKE %(uq)s OR COALESCE({ACTOR_EMAIL}, '') ILIKE %(uq)s)"); p["uq"] = f"%{user_q.strip()}%"
        if status:
            w.append("a.status = %(st)s"); p["st"] = status
        if days:
            w.append("a.created_at >= %(since)s"); p["since"] = now() - timedelta(days=days)
        if q.strip():
            w.append("(a.action ILIKE %(q)s OR COALESCE(a.ip,'') ILIKE %(q)s OR COALESCE(a.detail::text,'') ILIKE %(q)s "
                     f"OR COALESCE({ACTOR_NAME}, '') ILIKE %(q)s)"); p["q"] = f"%{q.strip()}%"
        return " AND ".join(w), p

    AUDIT_FROM = f"FROM audit_log a {ACTOR_JOIN}"

    @r.get("/audit-logs")
    def audit_logs(type: str = "", user_q: str = "", status: str = "", days: int = 30, q: str = "", page: int = 1,
                   per_page: int = 10, admin: str = "", user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        w, p = _audit_where(user, type, user_q, status, days, q, int(admin) if admin.isdigit() else None)
        A, SU = AL(user), O(user, "user_id")
        t0 = now() - timedelta(days=days or 30)
        with pool.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n {AUDIT_FROM} WHERE {w}", p).fetchone()["n"]
            items = conn.execute(
                f"SELECT a.id, a.created_at, a.action, a.job_id, a.detail, a.ip, a.status, ({EVENT_SQL}) AS event_type, "
                f"a.actor_id, a.actor_admin_id, a.actor_superadmin_id, {ACTOR_NAME} AS actor, {ACTOR_EMAIL} AS actor_email "
                f"{AUDIT_FROM} WHERE {w} ORDER BY a.created_at DESC LIMIT %(l)s OFFSET %(o)s", {**p, "l": per_page, "o": off}).fetchall()
            dist = conn.execute(f"SELECT ({EVENT_SQL}) AS t, COUNT(*) AS n {AUDIT_FROM} WHERE {A} AND a.created_at >= %s GROUP BY 1",
                                (t0,)).fetchall()
            prev = conn.execute(
                f"SELECT ({EVENT_SQL}) AS t, COUNT(*) FILTER (WHERE a.created_at >= %(t0)s) AS a, "
                f"COUNT(*) FILTER (WHERE a.created_at >= %(t1)s AND a.created_at < %(t0)s) AS b {AUDIT_FROM} WHERE {A} GROUP BY 1",
                {"t0": t0, "t1": t0 - (now() - t0)}).fetchall()
            logins = conn.execute("SELECT COUNT(*) FILTER (WHERE created_at >= %s) AS a, COUNT(*) FILTER (WHERE created_at >= %s AND created_at < %s) AS b "
                                  f"FROM audit_log a WHERE {A} AND action IN ('user_login','admin_login','superadmin_login','login_failed')",
                                  (t0, t0 - (now() - t0), t0)).fetchone()
            api = conn.execute("SELECT COALESCE(SUM(requests) FILTER (WHERE day >= %s::date),0) AS a, "
                               f"COALESCE(SUM(requests) FILTER (WHERE day >= %s::date AND day < %s::date),0) AS b FROM api_usage WHERE {SU}",
                               (t0, t0 - (now() - t0), t0)).fetchone()
            trend = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM audit_log a WHERE {A} AND created_at >= %(since)s GROUP BY 1", {},
                           min(max(days or 30, 7), 90))
            alerts = conn.execute(
                "SELECT detail->>'email' AS email, ip, COUNT(*) AS n, MAX(created_at) AS last FROM audit_log a "
                f"WHERE {A} AND action='login_failed' AND created_at >= NOW() - INTERVAL '7 days' GROUP BY 1, 2 HAVING COUNT(*) >= 3 "
                "ORDER BY last DESC LIMIT 4").fetchall()
            new_ips = conn.execute(
                "SELECT a.actor_id, u.userfullname AS name, a.ip, a.created_at FROM audit_log a JOIN users u ON u.userid=a.actor_id "
                f"WHERE {A} AND a.action='user_login' AND a.ip IS NOT NULL AND a.created_at >= NOW() - INTERVAL '7 days' "
                "AND NOT EXISTS (SELECT 1 FROM audit_log b WHERE b.actor_id=a.actor_id AND b.action='user_login' AND b.ip=a.ip "
                "AND b.created_at < a.created_at) AND EXISTS (SELECT 1 FROM audit_log c WHERE c.actor_id=a.actor_id "
                "AND c.action='user_login' AND c.created_at < a.created_at) ORDER BY a.created_at DESC LIMIT 4").fetchall()
        by = {x["t"]: x for x in prev}
        k = lambda t: (int(by[t]["a"]) if t in by else 0, int(by[t]["b"]) if t in by else 0)
        tot_a = sum(int(x["a"]) for x in prev); tot_b = sum(int(x["b"]) for x in prev)
        sec_alerts = [{"level": "critical", "text": f"{x['n']} failed login attempts for {x['email'] or 'an unknown email'}",
                       "ip": x["ip"], "at": x["last"]} for x in alerts]
        sec_alerts += [{"level": "warn", "text": f"Login from a new IP address - {x['name']}", "ip": x["ip"], "at": x["created_at"]}
                       for x in new_ips]
        retention = get_system(pool)["audit"]["retention_days"]
        return {"items": items, "total": total, "page": page, "per_page": per_page,
                "kpi": {"total": tot_a, "total_delta": delta(tot_a, tot_b), "user": k("user")[0], "user_delta": delta(*k("user")),
                        "security": k("security")[0], "security_delta": delta(*k("security")), "admin": k("admin")[0],
                        "admin_delta": delta(*k("admin")), "api": int(api["a"]), "api_delta": delta(int(api["a"]), int(api["b"])),
                        "logins": logins["a"], "logins_delta": delta(logins["a"], logins["b"])},
                "distribution": {x["t"]: x["n"] for x in dist}, "trend": trend, "labels": labels(len(trend)),
                "alerts": sorted(sec_alerts, key=lambda a: a["at"], reverse=True)[:5], "retention_days": retention}

    @r.get("/audit-logs/export.xlsx")
    def audit_logs_xlsx(type: str = "", user_q: str = "", status: str = "", days: int = 30, q: str = "", admin: str = "",
                        user=Depends(require_super)):
        """The same list as the page, with the same filters, as a readable Excel file."""
        w, p = _audit_where(user, type, user_q, status, days, q, int(admin) if admin.isdigit() else None)
        with pool.connection() as conn:
            rows = conn.execute(
                f"SELECT a.created_at, a.action, a.job_id, a.detail, a.ip, a.status, ({EVENT_SQL}) AS event_type, {ACTOR_NAME} AS actor, "
                f"{ACTOR_EMAIL} AS email, (SELECT b.name FROM admin_businesses b WHERE b.id::text = a.detail->>'business_id') AS business "
                f"{AUDIT_FROM} WHERE {w} ORDER BY a.created_at DESC LIMIT 50000", p).fetchall()
        return excel._file([("Audit logs", ["Time", "User", "Email", "Event type", "Action", "Details", "IP address", "Status"],
                               [[business._loc(x["created_at"]), x["actor"] or "System", x["email"], x["event_type"].capitalize(),
                                 excel.action_label(x["action"], x["detail"]), excel.action_details(x["detail"], x["job_id"], x["business"]),
                                 x["ip"], x["status"].capitalize()] for x in rows])], f"{business.today_local():%d-%m-%Y} Audit Logs.xlsx")

    @r.put("/audit-logs/retention")
    def set_retention(body: RetentionIn, user=Depends(require_super)):
        only_super(user)
        if not 30 <= body.retention_days <= 3650:
            raise HTTPException(400, "Keep logs for 30 to 3650 days.")
        s = get_system(pool, fresh=True)
        s["audit"]["retention_days"] = body.retention_days
        save_system(pool, s)
        with pool.connection() as conn:
            audit(conn, user["id"], "audit_retention_updated", None, {"days": body.retention_days})
        return {"ok": True}

    @r.post("/audit-logs/cleanup")
    def cleanup_logs(user=Depends(require_super)):
        only_super(user)
        days = get_system(pool)["audit"]["retention_days"]
        with pool.connection() as conn:
            n = conn.execute("DELETE FROM audit_log WHERE created_at < NOW() - make_interval(days => %s)", (days,)).rowcount
            audit(conn, user["id"], "audit_cleanup", None, {"deleted": n, "older_than_days": days})
        return {"ok": True, "deleted": n}

    ANN_STATE = """CASE WHEN a.status='draft' THEN 'draft'
                        WHEN a.expires_at IS NOT NULL AND a.expires_at <= NOW() THEN 'expired'
                        WHEN COALESCE(a.publish_at, a.created_at) > NOW() THEN 'scheduled'
                        ELSE 'published' END"""

    def _audience_users(conn, audience: list, owner_admin: int | None) -> list:
        """Active users an announcement reaches: the admin's own users, or everybody for the super admin's announcements."""
        sql = ("SELECT userid AS id, useremail AS email, userfullname AS name FROM users "
               "WHERE status='active' AND (%(own)s::bigint IS NULL OR adminid = %(own)s::bigint)")
        if "all" in audience:
            return conn.execute(sql, {"own": owner_admin}).fetchall()
        return conn.execute(sql + " AND plan = ANY(%(aud)s)", {"own": owner_admin, "aud": audience}).fetchall()

    def ANN(user):
        aid = admin_id(user)
        return "TRUE" if aid is None else f"a.admin_id = {int(aid)}"

    def _deliver(aid: int):
        """In-app bell notification + optional email for an announcement that is live now. Runs once per announcement."""
        with pool.connection() as conn:
            a = conn.execute(f"SELECT a.*, ({ANN_STATE}) AS state FROM announcements a WHERE a.id=%s", (aid,)).fetchone()
            if not a or a["state"] != "published" or a["notified_at"]:
                return
            people = _audience_users(conn, a["audience"], a["admin_id"])
            if a["send_in_app"]:
                for u in people:
                    notify(conn, "user", u["id"], "announcement", "home", None, f"{a['title']}: {a['message'][:200]}")
            conn.execute("UPDATE announcements SET notified_at=NOW() WHERE id=%s", (aid,))
        if a["send_email"] and smtp_ready(pool):
            for u in people[:2000]:
                send_mail(pool, u["email"], a["title"], f"Hi {u['name']},\n\n{a['message']}\n\n- {APP_NAME}")

    def deliver_due():
        """Scheduled announcements whose time has come get their notifications now (called when the list is opened)."""
        with pool.connection() as conn:
            due = conn.execute(f"SELECT a.id FROM announcements a WHERE a.notified_at IS NULL AND ({ANN_STATE}) = 'published'").fetchall()
        for d in due:
            _deliver(d["id"])

    @r.get("/announcements")
    def announcements(background: BackgroundTasks, tab: str = "all", q: str = "", page: int = 1, per_page: int = 10,
                      user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        background.add_task(deliver_due)
        w, p = [ANN(user)], {}
        if tab in ("draft", "scheduled", "published", "expired"):
            w.append(f"({ANN_STATE}) = %(tab)s"); p["tab"] = tab
        if q.strip():
            w.append("(a.title ILIKE %(q)s OR a.message ILIKE %(q)s)"); p["q"] = f"%{q.strip()}%"
        ms = limits.month_start()
        with pool.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n FROM announcements a WHERE {' AND '.join(w)}", p).fetchone()["n"]
            items = conn.execute(
                f"""SELECT a.*, ({ANN_STATE}) AS state,
                      (SELECT COUNT(*) FROM announcement_views v WHERE v.announcement_id=a.id) AS views,
                      (SELECT COUNT(*) FROM users ru WHERE ru.status='active' AND (a.admin_id IS NULL OR ru.adminid = a.admin_id)
                         AND ('all' = ANY(a.audience) OR ru.plan = ANY(a.audience))) AS reach
                    FROM announcements a WHERE {' AND '.join(w)}
                    ORDER BY COALESCE(a.publish_at, a.created_at) DESC LIMIT %(l)s OFFSET %(o)s""", {**p, "l": per_page, "o": off}).fetchall()
            c = conn.execute(f"SELECT ({ANN_STATE}) AS s, COUNT(*) AS n, "
                             f"COUNT(*) FILTER (WHERE a.created_at >= %s) AS m FROM announcements a WHERE {ANN(user)} GROUP BY 1", (ms,)).fetchall()
            views = conn.execute("SELECT COUNT(*) AS n, COUNT(DISTINCT user_id) AS reach FROM announcement_views v "
                                 f"JOIN announcements a ON a.id=v.announcement_id WHERE {ANN(user)}").fetchone()
            plans = [x["name"] for x in conn.execute("SELECT name FROM plans ORDER BY sort_order").fetchall()]
        counts = {x["s"]: x["n"] for x in c}
        return {"items": items, "total": total, "page": page, "per_page": per_page,
                "counts": {"all": sum(counts.values()), **{k: counts.get(k, 0) for k in ("published", "scheduled", "draft", "expired")}},
                "kpi": {"views": views["n"], "reach": views["reach"], "this_month": sum(x["m"] for x in c)},
                "plans": plans, "email_ready": smtp_ready(pool)}

    def _ann_values(body: AnnouncementIn):
        title, msg = body.title.strip(), body.message.strip()
        if not 3 <= len(title) <= 120:
            raise HTTPException(400, "The title must be 3 to 120 characters.")
        if not 3 <= len(msg) <= 500:
            raise HTTPException(400, "The message must be 3 to 500 characters.")
        if body.type not in ANN_TYPES:
            raise HTTPException(400, "Unknown type.")
        aud = [a for a in body.audience if a] or ["all"]
        if body.action not in ("draft", "publish"):
            raise HTTPException(400, "Action must be draft or publish.")
        for t in (body.publish_at, body.expires_at):
            if t is not None and t.tzinfo is None:
                raise HTTPException(400, "Dates must include a time zone.")
        if body.publish_at and body.expires_at and body.expires_at <= body.publish_at:
            raise HTTPException(400, "The expiry must be after the publish time.")
        status = "draft" if body.action == "draft" else ("scheduled" if body.publish_at and body.publish_at > now() else "published")
        return title, msg, aud, status

    @r.post("/announcements")
    def create_announcement(body: AnnouncementIn, background: BackgroundTasks, user=Depends(require_super)):
        title, msg, aud, status = _ann_values(body)
        with pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO announcements (title, message, type, audience, status, publish_at, expires_at, send_in_app, send_email, "
                "created_by_admin, admin_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (title, msg, body.type, aud, status, body.publish_at or (now() if status == "published" else None),
                 body.expires_at, body.send_in_app, body.send_email, admin_id(user), admin_id(user))).fetchone()
            audit(conn, user["id"], "announcement_created", None, {"title": title, "status": status})
        if status == "published":
            background.add_task(_deliver, row["id"])
        return {"id": row["id"], "status": status}

    @r.put("/announcements/{aid}")
    def update_announcement(aid: int, body: AnnouncementIn, background: BackgroundTasks, user=Depends(require_super)):
        title, msg, aud, status = _ann_values(body)
        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE announcements SET title=%s, message=%s, type=%s, audience=%s, status=%s, publish_at=%s, expires_at=%s, "
                f"send_in_app=%s, send_email=%s, updated_at=NOW() WHERE id=%s AND {ANN(user)} RETURNING id",
                (title, msg, body.type, aud, status, body.publish_at or (now() if status == "published" else None),
                 body.expires_at, body.send_in_app, body.send_email, aid)).fetchone()
            if row:
                audit(conn, user["id"], "announcement_updated", None, {"title": title, "status": status})
        if not row:
            raise HTTPException(404, "Announcement not found.")
        if status == "published":
            background.add_task(_deliver, aid)
        return {"ok": True, "status": status}

    @r.delete("/announcements/{aid}")
    def delete_announcement(aid: int, user=Depends(require_super)):
        with pool.connection() as conn:
            row = conn.execute(f"DELETE FROM announcements a WHERE a.id=%s AND {ANN(user)} RETURNING title", (aid,)).fetchone()
            if row:
                audit(conn, user["id"], "announcement_deleted", None, {"title": row["title"]})
        if not row:
            raise HTTPException(404, "Announcement not found.")
        return {"ok": True}

    @r.get("/admins")
    def admins(user=Depends(require_super)):
        with pool.connection() as conn:
            if not is_super(user):      # an admin only sees himself in the "assigned to" lists
                return conn.execute("SELECT adminid AS id, adminfullname AS name, adminemail AS email FROM admins "
                                    "WHERE adminid=%s", (admin_id(user),)).fetchall()
            return conn.execute("SELECT adminid AS id, adminfullname AS name, adminemail AS email FROM admins "
                                "WHERE is_active ORDER BY adminfullname").fetchall()

    @r.get("/support/tickets")
    def tickets(tab: str = "all", status: str = "", priority: str = "", assigned: str = "", plan: str = "", days: int = 0,
                q: str = "", page: int = 1, per_page: int = 8, user=Depends(require_super)):
        page, per_page, off = page_args(page, per_page)
        w, p = [U(user)], {}
        if tab == "mine":
            w.append("t.assigned_admin_id = %(me)s"); p["me"] = admin_id(user)
        elif tab == "unassigned":
            w.append("t.assigned_admin_id IS NULL")
        elif tab == "priority":
            w.append("t.priority IN ('high','critical') AND t.status IN ('open','in_progress')")
        if status:
            w.append("t.status = %(st)s"); p["st"] = status
        if priority:
            w.append("t.priority = %(pr)s"); p["pr"] = priority
        if assigned == "none":
            w.append("t.assigned_admin_id IS NULL")
        elif assigned.isdigit():
            w.append("t.assigned_admin_id = %(as)s"); p["as"] = int(assigned)
        if plan:
            w.append("u.plan = %(plan)s"); p["plan"] = plan
        if days:
            w.append("t.created_at >= %(since)s"); p["since"] = now() - timedelta(days=days)
        if q.strip():
            w.append("(t.subject ILIKE %(q)s OR u.userfullname ILIKE %(q)s OR u.useremail ILIKE %(q)s OR ('T-' || (28000 + t.id)) ILIKE %(q)s)")
            p["q"] = f"%{q.strip()}%"
        base = "FROM support_tickets t JOIN users u ON u.userid=t.user_id LEFT JOIN admins sa ON sa.adminid=t.assigned_admin_id"
        TU = O(user, "user_id")
        t0 = now() - timedelta(days=30)
        with pool.connection() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n {base} WHERE {' AND '.join(w)}", p).fetchone()["n"]
            items = conn.execute(
                f"SELECT t.id, t.subject, t.category, t.priority, t.status, t.created_at, t.updated_at, t.rating, "
                f"u.userid AS user_id, u.userfullname AS user_name, u.useremail AS user_email, u.plan, sa.adminid AS assigned_id, sa.adminfullname AS assigned_name "
                f"{base} WHERE {' AND '.join(w)} ORDER BY t.created_at DESC LIMIT %(l)s OFFSET %(o)s",
                {**p, "l": per_page, "o": off}).fetchall()
            k = conn.execute(
                f"""SELECT COUNT(*) AS total,
                     COUNT(*) FILTER (WHERE created_at >= %(t0)s) AS new_a, COUNT(*) FILTER (WHERE created_at >= %(t1)s AND created_at < %(t0)s) AS new_b,
                     COUNT(*) FILTER (WHERE status='open') AS open, COUNT(*) FILTER (WHERE status='in_progress') AS in_progress,
                     COUNT(*) FILTER (WHERE status='resolved') AS resolved, COUNT(*) FILTER (WHERE status='closed') AS closed,
                     COUNT(*) FILTER (WHERE status IN ('resolved','closed') AND resolved_at >= %(t0)s) AS res_a,
                     COUNT(*) FILTER (WHERE status IN ('resolved','closed') AND resolved_at >= %(t1)s AND resolved_at < %(t0)s) AS res_b,
                     AVG(EXTRACT(EPOCH FROM (resolved_at - created_at))) FILTER (WHERE resolved_at >= %(t0)s) AS rt_a,
                     AVG(EXTRACT(EPOCH FROM (resolved_at - created_at))) FILTER (WHERE resolved_at >= %(t1)s AND resolved_at < %(t0)s) AS rt_b,
                     AVG(rating) AS csat, AVG(rating) FILTER (WHERE updated_at >= %(t0)s) AS csat_a,
                     AVG(rating) FILTER (WHERE updated_at >= %(t1)s AND updated_at < %(t0)s) AS csat_b, COUNT(rating) AS ratings
                   FROM support_tickets WHERE {TU}""", {"t0": t0, "t1": t0 - timedelta(days=30)}).fetchone()
            prio = conn.execute(f"SELECT priority, COUNT(*) AS n FROM support_tickets WHERE {TU} GROUP BY 1").fetchall()
            trend = series(conn, f"SELECT created_at::date AS d, COUNT(*) AS n FROM support_tickets WHERE {TU} AND created_at >= %(since)s GROUP BY 1", {}, 30)
        for x in items:
            x["code"] = ticket_code(x["id"])
        return {"items": items, "total": total, "page": page, "per_page": per_page,
                "kpi": {"total": k["total"], "total_delta": delta(k["new_a"], k["new_b"]), "open": k["open"],
                        "in_progress": k["in_progress"], "resolved": k["resolved"] + k["closed"], "resolved_delta": delta(k["res_a"], k["res_b"]),
                        "avg_resolution_seconds": round(num(k["rt_a"] or k["rt_b"] or 0)) or None,
                        "resolution_delta": delta(num(k["rt_a"]), num(k["rt_b"])) if k["rt_a"] and k["rt_b"] else None,
                        "csat": round(num(k["csat"]), 1) if k["csat"] else None, "ratings": k["ratings"],
                        "csat_delta": round(num(k["csat_a"]) - num(k["csat_b"]), 1) if k["csat_a"] and k["csat_b"] else None},
                "by_status": {"open": k["open"], "in_progress": k["in_progress"], "resolved": k["resolved"], "closed": k["closed"]},
                "by_priority": {x["priority"]: x["n"] for x in prio}, "trend": trend, "labels": labels(30)}

    @r.get("/support/tickets/{tid}")
    def ticket(tid: int, user=Depends(require_super)):
        with pool.connection() as conn:
            t = conn.execute(
                "SELECT t.*, u.userfullname AS user_name, u.useremail AS user_email, u.plan, sa.adminfullname AS assigned_name "
                "FROM support_tickets t JOIN users u ON u.userid=t.user_id LEFT JOIN admins sa ON sa.adminid=t.assigned_admin_id "
                f"WHERE t.id=%s AND {U(user)}", (tid,)).fetchone()
            if not t:
                raise HTTPException(404, "Ticket not found.")
            msgs = conn.execute(
                "SELECT m.id, m.author_kind, m.author_id, m.body, m.internal, m.created_at, "
                "CASE WHEN m.author_kind='admin' THEN (SELECT adminfullname FROM admins s WHERE s.adminid=m.author_id) "
                "WHEN m.author_kind='superadmin' THEN (SELECT superadminfullname FROM superadmins s WHERE s.superadminid=m.author_id) "
                "ELSE (SELECT userfullname FROM users u WHERE u.userid=m.author_id) END AS author "
                "FROM ticket_messages m WHERE m.ticket_id=%s ORDER BY m.created_at", (tid,)).fetchall()
            activity = conn.execute(
                f"SELECT a.action, a.detail, a.created_at, {ACTOR_NAME} AS actor FROM audit_log a {ACTOR_JOIN} "
                "WHERE a.detail->>'ticket' = %s ORDER BY a.created_at DESC LIMIT 30", (ticket_code(tid),)).fetchall()
        return {**t, "code": ticket_code(tid), "messages": msgs, "activity": activity}

    @r.post("/support/tickets/{tid}/messages")
    def admin_reply(tid: int, body: AdminReplyIn, user=Depends(require_super)):
        text = body.body.strip()
        if not 1 <= len(text) <= 5000:
            raise HTTPException(400, "Write a message (up to 5000 characters).")
        with pool.connection() as conn:
            t = conn.execute("SELECT id, user_id, status, first_response_at, assigned_admin_id FROM support_tickets "
                             f"WHERE id=%s AND {O(user, 'user_id')}", (tid,)).fetchone()
            if not t:
                raise HTTPException(404, "Ticket not found.")
            kind, author = ("superadmin", user["superadminid"]) if is_super(user) else ("admin", admin_id(user))
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_kind, author_id, body, internal) VALUES (%s,%s,%s,%s,%s)",
                         (tid, kind, author, text, body.internal))
            if not body.internal:
                conn.execute(
                    "UPDATE support_tickets SET updated_at=NOW(), first_response_at=COALESCE(first_response_at, NOW()), "
                    "status=CASE WHEN status='open' THEN 'in_progress' ELSE status END, "
                    "assigned_admin_id=COALESCE(assigned_admin_id, %s) WHERE id=%s", (admin_id(user), tid))
                notify(conn, "user", t["user_id"], "ticket", "support", None, f"Support replied on your ticket {ticket_code(tid)}.")
            audit(conn, user["id"], "ticket_note" if body.internal else "ticket_replied", None, {"ticket": ticket_code(tid)})
        return {"ok": True}

    @r.patch("/support/tickets/{tid}")
    def edit_ticket(tid: int, body: TicketEditIn, user=Depends(require_super)):
        sets, p = [], {"id": tid}
        if body.status is not None:
            if body.status not in ("open", "in_progress", "resolved", "closed"):
                raise HTTPException(400, "Unknown status.")
            sets.append("status=%(st)s"); p["st"] = body.status
            sets.append("resolved_at = COALESCE(resolved_at, NOW())" if body.status in ("resolved", "closed") else "resolved_at = NULL")
        if body.priority is not None:
            if body.priority not in ("low", "medium", "high", "critical"):
                raise HTTPException(400, "Unknown priority.")
            sets.append("priority=%(pr)s"); p["pr"] = body.priority
        if body.unassign:
            sets.append("assigned_admin_id=NULL")
        elif body.assigned_admin_id is not None:
            if not is_super(user) and body.assigned_admin_id != admin_id(user):
                raise HTTPException(403, "You can only assign tickets to yourself.")
            sets.append("assigned_admin_id=%(as)s"); p["as"] = body.assigned_admin_id
        if not sets:
            return {"ok": True}
        with pool.connection() as conn:
            row = conn.execute(f"UPDATE support_tickets SET {', '.join(sets)}, updated_at=NOW() WHERE id=%(id)s "
                               f"AND {O(user, 'user_id')} RETURNING user_id, status", p).fetchone()
            if row:
                audit(conn, user["id"], "ticket_updated", None, {"ticket": ticket_code(tid), **body.model_dump(exclude_none=True)})
                if body.status in ("resolved", "closed"):
                    notify(conn, "user", row["user_id"], "ticket", "support", None,
                           f"Your ticket {ticket_code(tid)} was marked {body.status}. You can rate the help you got.")
        if not row:
            raise HTTPException(404, "Ticket not found.")
        return {"ok": True}

    return r
