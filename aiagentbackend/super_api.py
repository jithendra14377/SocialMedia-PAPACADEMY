"""Super Admin portal (/api/super/*) and the admin's own tab access (/api/admin/my-access).

Roles:  super admin (the boss, sells the app)  >  admin (a paying client)  >  user (created by the admin).
The super admin creates, edits, switches off and deletes admins, decides which Admin Portal tabs each admin
may use (and for how much), and can see every user and which admin each user belongs to.
"""
from datetime import date, datetime, timedelta, timezone

import bcrypt
import psycopg
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

import accounts
import business
import media_store
import post_logo
from accounts import DEFAULT_TABS, TAB_KEYS, TAB_LABEL, TABS, clean_phone, email_taken, is_super
from settings_mail import email_welcome


class BusinessItem(BaseModel):
    name: str
    business_type: str = "other"
    type_name: str = ""              # the real business type, needed with "other"
    user_limit: int = 5


class AdminIn(BaseModel):
    name: str
    email: str
    password: str
    business_type: str = ""
    company: str = ""                # old name of business_type, still accepted
    phone: str = ""
    businesses: list[BusinessItem] = []   # each business of this admin: name, type and how many users it may have


class AdminEditIn(BaseModel):
    name: str | None = None
    email: str | None = None
    business_type: str | None = None
    company: str | None = None
    phone: str | None = None
    is_active: bool | None = None
    password: str | None = None


class UserMoveIn(BaseModel):
    admin_id: int | None = None      # give this user to that admin (0 or empty = no admin)


class GrantIn(BaseModel):
    tabs: list[str]
    amount: float = 0
    valid_until: str | None = None   # YYYY-MM-DD, empty = no end date
    note: str = ""
    request_id: int | None = None


class RevokeIn(BaseModel):
    tabs: list[str]
    note: str = ""


class DecisionIn(BaseModel):
    note: str = ""


class RequestIn(BaseModel):
    tabs: list[str]
    message: str = ""


def _clean_tabs(tabs: list[str]) -> list[str]:
    out = [t for t in dict.fromkeys(tabs) if t in TAB_KEYS]
    if not out:
        raise HTTPException(400, "Pick at least one tab.")
    return out


def _date_or_none(v: str | None):
    if not v:
        return None
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        raise HTTPException(400, "Dates must look like 2026-12-31.")


def _labels(tabs) -> str:
    return ", ".join(TAB_LABEL.get(t, t) for t in tabs)


def _iso(v):
    return v.isoformat() if v else None


OPEN_TABS = "(x.valid_until IS NULL OR x.valid_until >= CURRENT_DATE)"
STATE = "u.status"


def build_router(pool, current_user, audit, notify, check_password, email_re) -> APIRouter:
    r = APIRouter()

    def require_superadmin(user=Depends(current_user)):
        if not is_super(user):
            raise HTTPException(403, "Only the super admin can open this.")
        return user

    def require_any_admin(user=Depends(current_user)):
        if user.get("kind") != "admin":
            raise HTTPException(403, "Only admins can open this.")
        return user

    def notify_superadmins(conn, tab, text):
        for row in conn.execute("SELECT superadminid FROM superadmins WHERE is_active").fetchall():
            notify(conn, "superadmin", row["superadminid"], "access_request", tab, None, text)

    def open_tabs(conn, aid):
        return conn.execute(
            "SELECT tab, valid_until, granted_at FROM admin_tab_access x WHERE admin_id=%s AND " + OPEN_TABS, (aid,)).fetchall()

    def apply_grant(conn, aid, tabs, amount, valid_until, note, by):
        g = conn.execute(
            "INSERT INTO admin_access_grants (admin_id, action, tabs, amount, valid_until, note, approved_by) "
            "VALUES (%s,'grant',%s,%s,%s,%s,%s) RETURNING id", (aid, tabs, amount, valid_until, note, by)).fetchone()
        for t in tabs:
            conn.execute(
                "INSERT INTO admin_tab_access (admin_id, tab, grant_id, valid_until, granted_by) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT (admin_id, tab) DO UPDATE SET grant_id=EXCLUDED.grant_id, valid_until=EXCLUDED.valid_until, "
                "granted_by=EXCLUDED.granted_by, granted_at=NOW()", (aid, t, g["id"], valid_until, by))
        return g["id"]

    def get_admin(conn, aid):
        a = conn.execute("SELECT adminid, adminfullname, adminemail FROM admins WHERE adminid=%s", (aid,)).fetchone()
        if not a:
            raise HTTPException(404, "Admin not found.")
        return a

    # ---------------- Dashboard ----------------
    @r.get("/api/super/overview")
    def overview(user=Depends(require_superadmin)):
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        with pool.connection() as conn:
            k = conn.execute(
                "SELECT COUNT(*) AS admins, COUNT(*) FILTER (WHERE is_active) AS active, "
                "COUNT(*) FILTER (WHERE NOT is_active) AS inactive, "
                "COUNT(*) FILTER (WHERE created_at >= %s) AS new_month FROM admins", (month_start,)).fetchone()
            supers = conn.execute("SELECT COUNT(*) AS n FROM superadmins").fetchone()["n"]
            uk = conn.execute(
                "SELECT COUNT(*) AS n, COUNT(*) FILTER (WHERE status='active') AS active, "
                "COUNT(*) FILTER (WHERE adminid IS NOT NULL) AS with_admin, "
                "COUNT(*) FILTER (WHERE created_at >= %s) AS new_month FROM users", (month_start,)).fetchone()
            pending = conn.execute("SELECT COUNT(*) AS n FROM admin_access_requests WHERE status='pending'").fetchone()["n"]
            open_n = conn.execute(f"SELECT COUNT(*) AS n FROM admin_tab_access x WHERE {OPEN_TABS}").fetchone()["n"]
            rev = conn.execute(
                "SELECT COALESCE(SUM(amount) FILTER (WHERE created_at >= %s),0) AS month, COALESCE(SUM(amount),0) AS total "
                "FROM admin_access_grants WHERE action='grant'", (month_start,)).fetchone()
            months = conn.execute(
                "SELECT to_char(date_trunc('month', created_at),'YYYY-MM') AS m, COALESCE(SUM(amount),0) AS amount, COUNT(*) AS n "
                "FROM admin_access_grants WHERE action='grant' AND created_at >= %s GROUP BY 1",
                (month_start - timedelta(days=160),)).fetchall()
            by_tab = conn.execute(f"SELECT x.tab, COUNT(*) AS n FROM admin_tab_access x WHERE {OPEN_TABS} GROUP BY x.tab").fetchall()
            recent = conn.execute(
                "SELECT g.id, g.action, g.tabs, g.amount, g.valid_until, g.created_at, a.adminfullname AS name, "
                "a.businesstype AS company, s.superadminfullname AS by_name "
                "FROM admin_access_grants g JOIN admins a ON a.adminid=g.admin_id "
                "LEFT JOIN superadmins s ON s.superadminid=g.approved_by ORDER BY g.created_at DESC LIMIT 8").fetchall()
            requests = conn.execute(
                "SELECT q.id, q.tabs, q.message, q.created_at, a.adminid AS admin_id, a.adminfullname AS name, "
                "a.businesstype AS company FROM admin_access_requests q JOIN admins a ON a.adminid=q.admin_id "
                "WHERE q.status='pending' ORDER BY q.created_at DESC LIMIT 6").fetchall()
            top = conn.execute(
                "SELECT a.adminid AS id, a.adminfullname AS name, a.businesstype AS company, a.adminemail AS email, a.is_active, "
                "cardinality(a.userids) AS users, "
                f"(SELECT COUNT(*) FROM admin_tab_access x WHERE x.admin_id=a.adminid AND {OPEN_TABS}) AS tabs, "
                "(SELECT COALESCE(SUM(amount),0) FROM admin_access_grants g WHERE g.admin_id=a.adminid AND g.action='grant') AS paid "
                "FROM admins a ORDER BY paid DESC, a.created_at DESC LIMIT 6").fetchall()
        series = []
        y, m = month_start.year, month_start.month
        found = {row["m"]: row for row in months}
        for i in range(5, -1, -1):
            yy, mm = (y, m - i) if m - i > 0 else (y - 1, m - i + 12)
            key = f"{yy}-{mm:02d}"
            series.append({"month": key, "amount": float(found[key]["amount"]) if key in found else 0.0,
                           "grants": found[key]["n"] if key in found else 0})
        counts = {row["tab"]: row["n"] for row in by_tab}
        return {
            "kpi": {"admins": k["admins"], "active": k["active"], "inactive": k["inactive"], "superadmins": supers,
                    "new_month": k["new_month"], "users": uk["n"], "users_active": uk["active"],
                    "users_new_month": uk["new_month"], "users_with_admin": uk["with_admin"], "pending": pending,
                    "open_tabs": open_n, "revenue_month": float(rev["month"]), "revenue_total": float(rev["total"])},
            "revenue": series,
            "by_tab": [{"tab": t, "label": TAB_LABEL[t], "admins": counts.get(t, 0)} for t in TAB_KEYS],
            "recent": [{**dict(x), "amount": float(x["amount"]), "labels": _labels(x["tabs"]),
                        "valid_until": _iso(x["valid_until"]), "created_at": x["created_at"].isoformat()} for x in recent],
            "requests": [{**dict(x), "labels": _labels(x["tabs"]), "created_at": x["created_at"].isoformat()} for x in requests],
            "top": [{**dict(x), "paid": float(x["paid"])} for x in top],
        }

    # ---------------- Admins (clients) ----------------
    @r.get("/api/super/admins")
    def list_admins(q: str = "", status: str = "", user=Depends(require_superadmin)):
        where, p = ["TRUE"], []
        if q.strip():
            where.append("(a.adminfullname ILIKE %s OR a.adminemail ILIKE %s OR a.businesstype ILIKE %s "
                         "OR a.adminphonenumber ILIKE %s OR a.adminid::text = %s)")
            p += [f"%{q.strip()}%"] * 4 + [q.strip()]
        if status == "active":
            where.append("a.is_active")
        elif status == "inactive":
            where.append("NOT a.is_active")
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT a.adminid AS id, a.adminfullname AS name, a.adminemail AS email, a.businesstype AS business_type, "
                "a.adminphonenumber AS phone, a.logo_path, a.is_active, a.created_at, a.last_login_at, a.superadminid, "
                "s.superadminfullname AS created_by, cardinality(a.userids) AS users, "
                f"(SELECT COUNT(*) FROM admin_tab_access x WHERE x.admin_id=a.adminid AND {OPEN_TABS}) AS tabs, "
                "(SELECT COUNT(*) FROM users u WHERE u.adminid=a.adminid AND u.status='active') AS active_users, "
                "(SELECT MAX(l.created_at) FROM audit_log l WHERE l.admin_id=a.adminid) AS last_action_at, "
                "(SELECT COALESCE(json_agg(json_build_object('id', b.id, 'name', b.name, 'type', b.business_type, 'type_name', b.type_name, "
                " 'user_limit', b.user_limit, 'status', b.status, 'logo', b.logo_path, "
                " 'users', (SELECT COUNT(*) FROM users x WHERE x.business_id=b.id)) ORDER BY b.id), '[]'::json) "
                " FROM admin_businesses b WHERE b.admin_id=a.adminid) AS businesses "
                "FROM admins a LEFT JOIN superadmins s ON s.superadminid=a.superadminid "
                f"WHERE {' AND '.join(where)} ORDER BY a.created_at DESC", p).fetchall()
        for x in rows:
            x["businesses"] = [{**b, "label": business.label(b["type"], b["type_name"])} for b in (x["businesses"] or [])]
        return [{**dict(x), "role": "admin", "company": x["business_type"],
                 "created_at": x["created_at"].isoformat(), "last_login_at": _iso(x["last_login_at"]),
                 "last_action_at": _iso(x["last_action_at"])} for x in rows]

    @r.post("/api/super/admins")
    def create_admin(body: AdminIn, user=Depends(require_superadmin)):
        name, email = body.name.strip(), body.email.strip().lower()
        text = (body.business_type or body.company).strip()[:150]
        items = list(body.businesses)
        if not items and text:   # an older page sent one business type as text
            items = [BusinessItem(name=text, business_type=business.guess_type(text), type_name=text, user_limit=5)]
        if not (2 <= len(name) <= 100):
            raise HTTPException(400, "Name must be 2 to 100 characters.")
        if not email_re.match(email) or len(email) > 255:
            raise HTTPException(400, "Enter a valid email address.")
        if not items:
            raise HTTPException(400, "Add at least one business: its name, type (for example Real estate) and how many users it may have.")
        if len(items) > 20:
            raise HTTPException(400, "Up to 20 businesses per admin.")
        for it in items:
            business.clean_business(it)   # clear message before anything is saved
        phone = clean_phone(body.phone, required=True)
        check_password(body.password)
        pw_hash = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
        try:
            with pool.connection() as conn:
                taken = email_taken(conn, email)
                if taken in ("admin", "superadmin"):
                    raise HTTPException(409, "An admin (or the Super Admin) already uses this email. Pick another email.")
                row = conn.execute(
                    "INSERT INTO admins (adminfullname, businesstype, adminphonenumber, adminemail, adminpasswordhash, superadminid) "
                    "VALUES (%s,%s,%s,%s,%s,%s) RETURNING adminid",
                    (name, text, phone, email, pw_hash, user["superadminid"])).fetchone()
                business.create_businesses(conn, row["adminid"], items, user["superadminid"])
                apply_grant(conn, row["adminid"], DEFAULT_TABS, 0, None, "Included with every admin account", user["superadminid"])
                audit(conn, user["id"], "admin_created", detail={"admin_id": row["adminid"], "email": email})
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "An admin with this email already exists.")
        accounts.forget(row["adminid"])
        email_welcome(pool, "admin", name, email, row["adminid"], created_by=user["name"])
        return {"id": row["adminid"], "adminid": row["adminid"]}

    @r.patch("/api/super/admins/{aid}")
    def edit_admin(aid: int, body: AdminEditIn, user=Depends(require_superadmin)):
        sets, p, changed = [], [], []
        if body.name is not None:
            if not (2 <= len(body.name.strip()) <= 100):
                raise HTTPException(400, "Name must be 2 to 100 characters.")
            sets.append("adminfullname=%s"); p.append(body.name.strip()); changed.append("name")
        btext = body.business_type if body.business_type is not None else body.company
        if btext is not None:
            sets.append("businesstype=%s"); p.append(btext.strip()[:150]); changed.append("business_type")
        if body.phone is not None:
            sets.append("adminphonenumber=%s"); p.append(clean_phone(body.phone)); changed.append("phone")
        if body.is_active is not None:
            sets.append("is_active=%s"); p.append(body.is_active); changed.append("is_active")
        with pool.connection() as conn:
            get_admin(conn, aid)
            if body.email is not None:
                email = body.email.strip().lower()
                if not email_re.match(email) or len(email) > 255:
                    raise HTTPException(400, "Enter a valid email address.")
                if conn.execute("SELECT 1 FROM admins WHERE adminemail=%s AND adminid<>%s", (email, aid)).fetchone() \
                        or email_taken(conn, email) == "superadmin":
                    raise HTTPException(409, "Another admin already uses this email.")
                sets.append("adminemail=%s"); p.append(email); changed.append("email")
            if body.password:
                check_password(body.password)
                sets.append("adminpasswordhash=%s"); p.append(bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode())
                changed.append("password")
            if not sets:
                return {"ok": True}
            conn.execute(f"UPDATE admins SET {', '.join(sets)}, updated_at=NOW() WHERE adminid=%s", (*p, aid))
            audit(conn, user["id"], "admin_updated", detail={"admin_id": aid, "fields": changed})
        accounts.forget(aid)
        return {"ok": True}

    @r.delete("/api/super/admins/{aid}")
    def delete_admin(aid: int, user=Depends(require_superadmin)):
        """Deletes the admin AND every user he created (with their posts and connected accounts)."""
        with pool.connection() as conn:
            a = get_admin(conn, aid)
            n = conn.execute("SELECT COUNT(*) AS n FROM users WHERE adminid=%s", (aid,)).fetchone()["n"]
            for b in conn.execute("SELECT id FROM admin_businesses WHERE admin_id=%s", (aid,)).fetchall():
                media_store.forget(conn, f"brand/business_{b['id']}_")
            conn.execute("DELETE FROM admins WHERE adminid=%s", (aid,))
            audit(conn, user["id"], "admin_deleted",
                  detail={"admin_id": aid, "name": a["adminfullname"], "email": a["adminemail"], "users_deleted": n})
            media_store.forget(conn, f"brand/admin_{aid}_")
        accounts.forget(aid)
        return {"ok": True, "users_deleted": n}

    # ---------------- The client's logo: the admin's own, or another one for a single business ----------------
    LOGO_OF = {"admins": ("admin", "admins", "adminid"), "businesses": ("business", "admin_businesses", "id")}

    def _owner(conn, what, row_id):
        if what not in LOGO_OF:
            raise HTTPException(404, "Not found.")
        kind, table, col = LOGO_OF[what]
        row = conn.execute(f"SELECT logo_path FROM {table} WHERE {col}=%s", (row_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Not found.")
        return kind, row["logo_path"]

    @r.post("/api/super/{what}/{row_id}/logo")
    async def upload_logo(what: str, row_id: int, file: UploadFile = File(...), user=Depends(require_superadmin)):
        data = await file.read(post_logo.LARGEST + 1)
        with pool.connection() as conn:
            kind, _ = _owner(conn, what, row_id)
            try:
                rel = post_logo.store(conn, kind, row_id, data)
            except ValueError as e:
                raise HTTPException(400, str(e))
            audit(conn, user["id"], "logo_uploaded", detail={f"{kind}_id": row_id})
        return {"ok": True, "logo": rel}

    @r.delete("/api/super/{what}/{row_id}/logo")
    def delete_logo(what: str, row_id: int, user=Depends(require_superadmin)):
        with pool.connection() as conn:
            kind, _ = _owner(conn, what, row_id)
            post_logo.remove(conn, kind, row_id)
            audit(conn, user["id"], "logo_removed", detail={f"{kind}_id": row_id})
        return {"ok": True}

    @r.get("/api/super/{what}/{row_id}/logo")
    def read_logo(what: str, row_id: int, user=Depends(require_superadmin)):
        with pool.connection() as conn:
            _, rel = _owner(conn, what, row_id)
        f = media_store.here(post_logo.STORAGE / rel) if rel else None
        if not f:
            raise HTTPException(404, "No logo yet.")
        return FileResponse(f, headers={"Cache-Control": "private, max-age=3600"})

    # ---------------- Users: everybody, and which admin each one belongs to ----------------
    @r.get("/api/super/users")
    def list_users(q: str = "", status: str = "", admin_id: int | None = None, user=Depends(require_superadmin)):
        where, p = ["TRUE"], []
        if q.strip():
            where.append("(u.userfullname ILIKE %s OR u.useremail ILIKE %s OR u.userphonenumber ILIKE %s OR u.userid::text = %s)")
            p += [f"%{q.strip()}%"] * 3 + [q.strip()]
        if status in ("active", "pending", "suspended", "inactive"):
            where.append(f"{STATE} = %s"); p.append(status)
        if admin_id == 0:
            where.append("u.adminid IS NULL")
        elif admin_id:
            where.append("u.adminid = %s"); p.append(admin_id)
        with pool.connection() as conn:
            rows = conn.execute(f"""
                SELECT u.userid AS id, u.userfullname AS name, u.useremail AS email, u.userphonenumber AS phone, u.plan,
                       u.created_at, u.last_active_at, {STATE} AS state,
                       EXISTS (SELECT 1 FROM user_identities i WHERE i.user_id=u.userid AND i.provider='google') AS google,
                       a.adminid AS admin_id, a.adminfullname AS admin_name, a.adminemail AS admin_email,
                       a.businesstype AS admin_company, a.is_active AS admin_active,
                       (SELECT COUNT(*) FROM content_jobs j WHERE j.owner_id=u.userid) AS posts
                FROM users u LEFT JOIN admins a ON a.adminid = u.adminid
                WHERE {' AND '.join(where)} ORDER BY u.created_at DESC, u.userid DESC LIMIT 500""", p).fetchall()
            k = conn.execute(f"""
                SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE {STATE}='active') AS active,
                       COUNT(*) FILTER (WHERE {STATE}='pending') AS pending,
                       COUNT(*) FILTER (WHERE {STATE} IN ('suspended','inactive')) AS off,
                       COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM user_identities i WHERE i.user_id=u.userid
                                                      AND i.provider='google')) AS google,
                       COUNT(*) FILTER (WHERE u.adminid IS NOT NULL) AS with_admin
                FROM users u""").fetchone()
            ak = conn.execute("SELECT COUNT(*) AS admins, COUNT(*) FILTER (WHERE is_active) AS active_admins FROM admins").fetchone()
        items = []
        for x in rows:
            x = dict(x)
            adm = {"id": x.pop("admin_id"), "name": x.pop("admin_name"), "email": x.pop("admin_email"),
                   "company": x.pop("admin_company"), "is_active": x.pop("admin_active")}
            x["admin"] = adm if adm["id"] else None
            x["created_at"] = x["created_at"].isoformat()
            x["last_active_at"] = _iso(x["last_active_at"])
            items.append(x)
        return {"items": items, "kpi": {**dict(k), **dict(ak)}}

    @r.patch("/api/super/users/{uid}")
    def move_user(uid: int, body: UserMoveIn, user=Depends(require_superadmin)):
        """Gives a user to an admin (for example someone who signed up alone), or moves him to another admin."""
        target = body.admin_id or None
        with pool.connection() as conn:
            if not conn.execute("SELECT 1 FROM users WHERE userid=%s", (uid,)).fetchone():
                raise HTTPException(404, "User not found.")
            if target:
                get_admin(conn, target)
            # a business belongs to one admin: the moved user goes into the new admin's only business, or none yet
            only = conn.execute("SELECT MIN(id) AS id, COUNT(*) AS n FROM admin_businesses WHERE admin_id=%s",
                                (target,)).fetchone() if target else None
            conn.execute("UPDATE users SET adminid=%s, business_id=%s, updated_at=NOW() WHERE userid=%s",
                         (target, only["id"] if only and only["n"] == 1 else None, uid))
            conn.execute("DELETE FROM user_business_grants WHERE user_id=%s", (uid,))
            audit(conn, user["id"], "user_moved", detail={"user_id": uid, "admin_id": target})
            if target:
                notify(conn, "admin", target, "user_assigned", "users", None, "The super admin added a user to your account.")
        return {"ok": True}

    # ---------------- Permissions (which Admin Portal tabs each admin may open) ----------------
    @r.get("/api/super/tabs")
    def tab_catalog(user=Depends(require_superadmin)):
        return [{"key": k, "label": v, "default": k in DEFAULT_TABS} for k, v in TABS]

    @r.get("/api/super/permissions")
    def permissions(q: str = "", status: str = "all", date_from: str | None = None, date_to: str | None = None,
                    user=Depends(require_superadmin)):
        where, p = ["TRUE"], []
        if q.strip():
            where.append("(a.adminfullname ILIKE %s OR a.adminemail ILIKE %s OR a.businesstype ILIKE %s)")
            p += [f"%{q.strip()}%"] * 3
        if status == "pending":
            where.append("EXISTS (SELECT 1 FROM admin_access_requests r WHERE r.admin_id=a.adminid AND r.status='pending')")
        elif status == "active":
            where.append("a.is_active")
        elif status == "inactive":
            where.append("NOT a.is_active")
        d1, d2 = _date_or_none(date_from), _date_or_none(date_to)
        last = "COALESCE((SELECT MAX(created_at) FROM admin_access_grants g WHERE g.admin_id=a.adminid), a.created_at)"
        if d1:
            where.append(f"{last}::date >= %s"); p.append(d1)
        if d2:
            where.append(f"{last}::date <= %s"); p.append(d2)
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT a.adminid AS id, a.adminfullname AS name, a.adminemail AS email, a.businesstype AS company, "
                f"a.is_active, a.created_at, {last} AS last_change, "
                f"(SELECT array_agg(x.tab) FROM admin_tab_access x WHERE x.admin_id=a.adminid AND {OPEN_TABS}) AS tabs, "
                "(SELECT COUNT(*) FROM admin_access_requests r WHERE r.admin_id=a.adminid AND r.status='pending') AS pending, "
                "(SELECT amount FROM admin_access_grants g WHERE g.admin_id=a.adminid AND g.action='grant' "
                " ORDER BY created_at DESC LIMIT 1) AS last_amount "
                f"FROM admins a WHERE {' AND '.join(where)} ORDER BY pending DESC, last_change DESC", p).fetchall()
        return [{"id": x["id"], "name": x["name"], "email": x["email"], "company": x["company"], "is_active": x["is_active"],
                 "created_at": x["created_at"].isoformat(), "last_change": x["last_change"].isoformat(),
                 "tabs": [t for t in TAB_KEYS if t in (x["tabs"] or [])], "pending": x["pending"],
                 "last_amount": float(x["last_amount"]) if x["last_amount"] is not None else None} for x in rows]

    @r.get("/api/super/permissions/{aid}")
    def permission_detail(aid: int, user=Depends(require_superadmin)):
        with pool.connection() as conn:
            a = conn.execute(
                "SELECT adminid AS id, adminfullname AS name, adminemail AS email, businesstype AS company, "
                "adminphonenumber AS phone, 'admin' AS role, is_active, created_at, last_login_at, "
                "cardinality(userids) AS users FROM admins WHERE adminid=%s", (aid,)).fetchone()
            if not a:
                raise HTTPException(404, "Admin not found.")
            got = {x["tab"]: x for x in open_tabs(conn, aid)}
            history = conn.execute(
                "SELECT g.id, g.action, g.tabs, g.amount, g.valid_until, g.note, g.created_at, s.superadminfullname AS by_name "
                "FROM admin_access_grants g LEFT JOIN superadmins s ON s.superadminid=g.approved_by WHERE g.admin_id=%s "
                "ORDER BY g.created_at DESC LIMIT 50", (aid,)).fetchall()
            reqs = conn.execute(
                "SELECT q.id, q.tabs, q.message, q.status, q.created_at, q.decided_at, q.decision_note, "
                "s.superadminfullname AS by_name FROM admin_access_requests q "
                "LEFT JOIN superadmins s ON s.superadminid=q.decided_by WHERE q.admin_id=%s "
                "ORDER BY (q.status='pending') DESC, q.created_at DESC LIMIT 20", (aid,)).fetchall()
        return {
            "admin": {**dict(a), "created_at": a["created_at"].isoformat(), "last_login_at": _iso(a["last_login_at"])},
            "tabs": [{"key": k, "label": v, "granted": k in got,
                      "valid_until": _iso(got[k]["valid_until"]) if k in got else None,
                      "granted_at": got[k]["granted_at"].isoformat() if k in got else None} for k, v in TABS],
            "history": [{**dict(h), "amount": float(h["amount"]), "labels": _labels(h["tabs"]),
                         "valid_until": _iso(h["valid_until"]), "created_at": h["created_at"].isoformat()} for h in history],
            "requests": [{**dict(q), "labels": _labels(q["tabs"]), "created_at": q["created_at"].isoformat(),
                          "decided_at": _iso(q["decided_at"])} for q in reqs],
        }

    @r.post("/api/super/permissions/{aid}/grant")
    def grant(aid: int, body: GrantIn, user=Depends(require_superadmin)):
        tabs = _clean_tabs(body.tabs)
        if body.amount < 0 or body.amount > 10_000_000:
            raise HTTPException(400, "Amount must be between 0 and 1,00,00,000.")
        until = _date_or_none(body.valid_until)
        if until and until < date.today():
            raise HTTPException(400, "The end date is in the past.")
        sid = user["superadminid"]
        with pool.connection() as conn:
            get_admin(conn, aid)
            gid = apply_grant(conn, aid, tabs, round(body.amount, 2), until, body.note.strip()[:500], sid)
            if body.request_id:
                conn.execute("UPDATE admin_access_requests SET status='approved', decided_by=%s, decided_at=NOW() "
                             "WHERE id=%s AND admin_id=%s AND status='pending'", (sid, body.request_id, aid))
            else:  # approving tabs also answers any open request that asked for exactly those tabs
                conn.execute("UPDATE admin_access_requests SET status='approved', decided_by=%s, decided_at=NOW() "
                             "WHERE admin_id=%s AND status='pending' AND tabs <@ %s", (sid, aid, tabs))
            notify(conn, "admin", aid, "access_granted", "access", None,
                   f"The super admin turned on: {_labels(tabs)}" + (f" (until {until.isoformat()})" if until else ""))
            audit(conn, user["id"], "admin_tabs_granted", detail={"admin_id": aid, "tabs": tabs, "amount": body.amount, "grant_id": gid})
        accounts.forget(aid)
        return {"ok": True}

    @r.post("/api/super/permissions/{aid}/revoke")
    def revoke(aid: int, body: RevokeIn, user=Depends(require_superadmin)):
        tabs = _clean_tabs(body.tabs)
        with pool.connection() as conn:
            get_admin(conn, aid)
            conn.execute("DELETE FROM admin_tab_access WHERE admin_id=%s AND tab = ANY(%s)", (aid, tabs))
            conn.execute("INSERT INTO admin_access_grants (admin_id, action, tabs, note, approved_by) "
                         "VALUES (%s,'revoke',%s,%s,%s)", (aid, tabs, body.note.strip()[:500], user["superadminid"]))
            notify(conn, "admin", aid, "access_removed", "access", None, f"The super admin turned off: {_labels(tabs)}")
            audit(conn, user["id"], "admin_tabs_revoked", detail={"admin_id": aid, "tabs": tabs})
        accounts.forget(aid)
        return {"ok": True}

    @r.post("/api/super/requests/{rid}/reject")
    def reject_request(rid: int, body: DecisionIn, user=Depends(require_superadmin)):
        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE admin_access_requests SET status='rejected', decided_by=%s, decided_at=NOW(), decision_note=%s "
                "WHERE id=%s AND status='pending' RETURNING admin_id, tabs",
                (user["superadminid"], body.note.strip()[:500], rid)).fetchone()
            if row:
                notify(conn, "admin", row["admin_id"], "access_rejected", "access", None,
                       f"Your request for {_labels(row['tabs'])} was not approved"
                       + (f": {body.note.strip()}" if body.note.strip() else "."))
                audit(conn, user["id"], "admin_request_rejected", detail={"request_id": rid})
        if not row:
            raise HTTPException(404, "This request was already answered.")
        return {"ok": True}

    # ---------------- The admin's own view ----------------
    @r.get("/api/admin/my-access")
    def my_access(user=Depends(require_any_admin)):
        role, tabs = accounts.access_of(pool, user["id"])
        aid = user.get("adminid")
        with pool.connection() as conn:
            pend = conn.execute("SELECT tabs, created_at FROM admin_access_requests WHERE admin_id=%s AND status='pending'",
                                (aid,)).fetchall() if aid else []
            until = {x["tab"]: x["valid_until"] for x in open_tabs(conn, aid)} if aid else {}
        asked = {t: x["created_at"].isoformat() for x in pend for t in x["tabs"]}
        return {"role": role,
                "tabs": [{"key": k, "label": v, "open": k in tabs, "requested_at": asked.get(k),
                          "valid_until": until[k].isoformat() if until.get(k) else None} for k, v in TABS]}

    @r.post("/api/admin/request-access")
    def request_access(body: RequestIn, user=Depends(require_any_admin)):
        role, open_now = accounts.access_of(pool, user["id"])
        if role != "admin":
            raise HTTPException(400, "Your account already has every tab.")
        aid = user["adminid"]
        tabs = [t for t in _clean_tabs(body.tabs) if t not in open_now]
        if not tabs:
            raise HTTPException(400, "These tabs are already open for you.")
        with pool.connection() as conn:
            dup = conn.execute("SELECT 1 FROM admin_access_requests WHERE admin_id=%s AND status='pending' AND tabs @> %s",
                               (aid, tabs)).fetchone()
            if not dup:
                conn.execute("INSERT INTO admin_access_requests (admin_id, tabs, message) VALUES (%s,%s,%s)",
                             (aid, tabs, body.message.strip()[:1000]))
                notify_superadmins(conn, "permissions", f"{user['name']} asked to use: {_labels(tabs)}")
                audit(conn, user["id"], "admin_access_requested", detail={"tabs": tabs})
        return {"ok": True, "already": bool(dup)}

    return r
