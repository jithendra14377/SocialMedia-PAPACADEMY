"""Accounts and permissions: super admin > admin > user.

Tables (see database/01_accounts.sql):
    superadmins (superadminid ...)   admins (adminid, superadminid ...)   users (userid, adminid ...)

Inside the backend every signed-in person is one dict (see load_account). The "id" in that dict is:
    user        ->  userid                      (always positive)
    admin       -> -adminid                     (negative)
    super admin -> -(SUPER_BASE + superadminid) (very negative)
so one number tells who did something (audit log, notifications) without mixing the three tables.

This file also holds which Admin Portal tabs each admin may open (set by the super admin).
"""
import re
import time

SUPER_BASE = 1_000_000_000

TABS = [
    ("dashboard", "Admin Dashboard"),
    ("approvals", "Approval Workflows"),
    ("users", "User Management"),
    ("plans", "Plans & Subscriptions"),
    ("usage", "Usage & Quotas"),
    ("moderation", "Content Moderation"),
    ("ai-models", "AI Model Management"),
    ("integrations", "Integrations Management"),
    ("workflows", "Workflows (Templates)"),
    ("settings", "System Settings"),
    ("reports", "Reports & Analytics"),
    ("audit", "Audit Logs"),
    ("announcements", "Announcements"),
    ("support", "Support & Tickets"),
]
TAB_KEYS = [k for k, _ in TABS]
TAB_LABEL = dict(TABS)
DEFAULT_TABS = ["dashboard", "approvals", "users"]   # every new admin starts with these (he must be able to add users)


# ---------------- who is who ----------------
def internal_id(kind: str, account_id: int) -> int:
    if kind == "user":
        return account_id
    if kind == "admin":
        return -account_id
    return -(SUPER_BASE + account_id)


def split_actor(actor_id: int | None) -> tuple[int | None, int | None, int | None]:
    """(userid, adminid, superadminid) for an internal id."""
    if not actor_id:
        return None, None, None
    if actor_id > 0:
        return actor_id, None, None
    if actor_id <= -SUPER_BASE:
        return None, None, -actor_id - SUPER_BASE
    return None, -actor_id, None


def is_super(user: dict) -> bool:
    return user.get("kind") == "admin" and user.get("admin_role") == "superadmin"


def admin_id_of(user: dict) -> int | None:
    """The adminid of a client admin (None for the super admin and for users)."""
    return user.get("adminid") if user.get("kind") == "admin" and not is_super(user) else None


def super_id_of(user: dict) -> int | None:
    return user.get("superadminid") if is_super(user) else None


def load_account(conn, kind: str, account_id: int) -> dict | None:
    """kind is 'user', 'admin' or 'superadmin'. Only active accounts are returned."""
    if kind == "superadmin":
        row = conn.execute(
            "SELECT superadminid, superadminfullname, superadminemail, superadminphonenumber FROM superadmins "
            "WHERE superadminid=%s AND is_active", (account_id,)).fetchone()
        if not row:
            return None
        return {"id": internal_id("superadmin", row["superadminid"]), "superadminid": row["superadminid"],
                "name": row["superadminfullname"], "email": row["superadminemail"],
                "phone": row["superadminphonenumber"], "plan": "Super Admin", "role": "super_admin",
                "kind": "admin", "admin_role": "superadmin", "company": "PAPACADEMY"}
    if kind == "admin":
        row = conn.execute(
            "SELECT adminid, adminfullname, adminemail, adminphonenumber, businesstype, superadminid FROM admins "
            "WHERE adminid=%s AND is_active", (account_id,)).fetchone()
        if not row:
            return None
        return {"id": internal_id("admin", row["adminid"]), "adminid": row["adminid"],
                "superadminid": None, "owner_superadminid": row["superadminid"],
                "name": row["adminfullname"], "email": row["adminemail"], "phone": row["adminphonenumber"],
                "plan": "Admin", "role": "super_admin", "kind": "admin", "admin_role": "admin",
                "company": row["businesstype"], "business_type": row["businesstype"]}
    row = conn.execute(
        "SELECT u.userid, u.userfullname, u.useremail, u.userphonenumber, u.plan, u.adminid FROM users u "
        "LEFT JOIN admins a ON a.adminid = u.adminid "
        "WHERE u.userid=%s AND u.status='active' AND (u.adminid IS NULL OR a.is_active)", (account_id,)).fetchone()
    if not row:
        return None
    return {"id": row["userid"], "userid": row["userid"], "name": row["userfullname"], "email": row["useremail"],
            "phone": row["userphonenumber"], "plan": row["plan"], "role": "user", "kind": "user",
            "admin_id": row["adminid"]}


# ---------------- which users / admins a signed-in admin may see ----------------
def users_scope(user: dict, alias: str = "u") -> tuple[str, list]:
    """SQL condition on the users table: the super admin sees everybody, an admin only the users he created."""
    aid = admin_id_of(user)
    if aid is None:
        return "TRUE", []
    return f"{alias}.adminid = %s", [aid]


def owner_scope(user: dict, column: str) -> tuple[str, list]:
    """SQL condition for any table with a user id column (content_jobs.owner_id, payments.user_id ...)."""
    aid = admin_id_of(user)
    if aid is None:
        return "TRUE", []
    return f"{column} IN (SELECT userid FROM users WHERE adminid = %s)", [aid]


def can_manage_user(conn, user: dict, userid: int) -> bool:
    aid = admin_id_of(user)
    if is_super(user):
        return bool(conn.execute("SELECT 1 FROM users WHERE userid=%s", (userid,)).fetchone())
    return aid is not None and bool(conn.execute(
        "SELECT 1 FROM users WHERE userid=%s AND adminid=%s", (userid, aid)).fetchone())


# ---------------- Admin Portal tabs ----------------
_cache: dict[int, tuple[float, str, set]] = {}


def forget(admin_id: int | None = None) -> None:
    if admin_id is None:
        _cache.clear()
    else:
        _cache.pop(admin_id, None)


def access_of(pool, internal: int) -> tuple[str, set]:
    """internal = the negative id from the token. Returns (role, open tabs).
    The super admin opens every tab. An admin opens the tabs the super admin approved."""
    _, aid, sid = split_actor(internal)
    if sid:
        return "superadmin", set(TAB_KEYS)
    hit = _cache.get(aid)
    if hit and time.time() - hit[0] < 5:
        return hit[1], hit[2]
    with pool.connection() as conn:
        row = conn.execute("SELECT 1 FROM admins WHERE adminid=%s AND is_active", (aid,)).fetchone()
        if not row:
            role, tabs = "", set()
        else:
            role = "admin"
            tabs = {r["tab"] for r in conn.execute(
                "SELECT tab FROM admin_tab_access WHERE admin_id=%s AND (valid_until IS NULL OR valid_until >= CURRENT_DATE)",
                (aid,)).fetchall()}
    _cache[aid] = (time.time(), role, tabs)
    return role, tabs


_ADMIN_SEG = {
    "overview": ("dashboard",),
    "approvals": ("approvals",),
    "users": ("users",),
    "plans": ("plans",), "subscriptions": ("plans",), "payments": ("plans",), "billing": ("plans",),
    "usage": ("usage",),
    "moderation": ("moderation",), "moderation-settings": ("moderation",),
    "ai-models": ("ai-models",),
    "integrations": ("integrations",),
    "templates": ("workflows",),
    "system-settings": ("settings",), "backups": ("settings",),
    "reports": ("reports",),
    "audit-logs": ("audit",),
    "announcements": ("announcements",),
    "support": ("support",),
}
_JOB_DECISION = re.compile(r"^/api/jobs/\d+/(approve|reject)$")


def tabs_needed(method: str, path: str) -> tuple[str, ...] | None:
    """The tabs that open this API call (any one of them is enough), or None when it is always open."""
    if path.startswith("/api/admin/"):
        seg = path[len("/api/admin/"):].split("/", 1)[0]
        if method == "GET" and path.rstrip("/") in ("/api/admin/plans", "/api/admin/admins"):
            return None  # plan and admin names are shown in drop-downs on other tabs
        return _ADMIN_SEG.get(seg)      # "exports" (Daily Reports) is not in the list: every admin may see the reports of their own team
    if path.rstrip("/") == "/api/approvals":
        return ("dashboard", "approvals")
    if _JOB_DECISION.match(path):
        return ("approvals", "moderation")
    if path.rstrip("/") == "/api/settings/workspace" and method != "GET":
        return ("settings",)
    return None


def clean_phone(raw: str | None, required: bool = False) -> str:
    """Keeps + and digits. 7 to 15 digits, e.g. +91 98765 43210. Raises a clear 400 error otherwise."""
    from fastapi import HTTPException
    raw = (raw or "").strip()
    if not raw:
        if required:
            raise HTTPException(400, "Enter a phone number.")
        return ""
    digits = re.sub(r"\D", "", raw)
    if not (7 <= len(digits) <= 15) or re.search(r"[^\d+\-\s()]", raw):
        raise HTTPException(400, "Enter a valid phone number, for example +91 98765 43210.")
    return ("+" if raw.startswith("+") else "") + digits


def email_taken(conn, email: str) -> str | None:
    """Which table already uses this email: 'superadmin', 'admin', 'user' or None."""
    row = conn.execute(
        "SELECT CASE WHEN EXISTS (SELECT 1 FROM superadmins WHERE superadminemail=%(e)s) THEN 'superadmin' "
        "WHEN EXISTS (SELECT 1 FROM admins WHERE adminemail=%(e)s) THEN 'admin' "
        "WHEN EXISTS (SELECT 1 FROM users WHERE useremail=%(e)s) THEN 'user' END AS t", {"e": email}).fetchone()
    return row["t"] if row else None
