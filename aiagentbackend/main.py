
# ORDER = ["ig", "fb", "yt", "li", "x", "hub", "content", "image", "video", "publisher"]


# EDITABLE_STATUSES = ("draft", "rejected", "pending_approval")


import asyncio, contextvars, json, os, re, shutil, time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import mimetypes
import bcrypt, jwt, psycopg

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field
from agent import IMAGE_MIME, PLATFORMS, USE_ATTACHED, brains, model_options, provider_name, settle
import agent
import brain
import craft
import media
import media_store
from media import IMAGE_BY_ID, VIDEO_BY_ID, media_model_options
from content_types import CONTENT_TYPES
from publisher import notify, notify_admins, post_code, publish_mode
from accounts import admin_id_of, internal_id, is_super, load_account, split_actor
from social_oauth import build_router, oauth_ready
import brands
import limits
import user_api
import admin_api
import accounts
import auth_extra
import super_api
import viral
import viral_style
import business
import topics
import daily
import planner
import publisher
import reports
import soundbank
import studio_tools
import huggingface
import run_control
import worker
from fastapi.responses import JSONResponse
from settings_mail import email_password_changed, email_welcome, get_system

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
load_dotenv()
huggingface.register()      # the Hugging Face models, with the ones named in .env
DATABASE_URL = os.environ["DATABASE_URL"]
SECRET = os.environ["JWT_SECRET"]
COOKIE = "sf_token"
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
START_TIME = time.time()

pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=int(os.environ.get("DB_POOL_SIZE", "20")), open=False,
                      kwargs={"row_factory": dict_row})
limits.install(pool)   # AI Model Management: switched-off models are hidden and skipped
business.init(pool)    # businesses under each admin and the Super Admin's control (business.py)
CLIENT_IP: contextvars.ContextVar[str] = contextvars.ContextVar("client_ip", default="")


@asynccontextmanager
async def lifespan(app: FastAPI):
    for sub in ("", "uploads", "brand", "avatars"):
        (STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)
    print(f"[storage] images, videos and uploads are saved in: {STORAGE_DIR}")
    pool.open(wait=True)
    try:  # tell the person clearly when the database still needs setup_db.py
        with pool.connection() as conn:
            missing = [t for t in ("superadmins", "admins", "users", "admin_tab_access", "password_otps", "user_identities")
                       if not conn.execute("SELECT to_regclass(%s) IS NOT NULL AS ok", (f"public.{t}",)).fetchone()["ok"]]
        if not missing:
            business.add_columns()
            media_store.install(pool)
        if missing:
            print("\n" + "=" * 70 + "\n[database] NOT UPDATED YET - missing: " + ", ".join(missing)
                  + "\n[database] Stop the backend and run:  python setup_db.py\n" + "=" * 70 + "\n")
    except Exception as e:  # never stop the backend because of this check
        print(f"[database] could not check tables: {e}")
    worker.start(pool, DATABASE_URL)   # the queues, the calendar and the morning emails (worker.py)
    yield
    worker.stop()
    pool.close()

app = FastAPI(title="PAPACADEMY Social Media API", lifespan=lifespan)
@app.exception_handler(psycopg.errors.UndefinedTable)
@app.exception_handler(psycopg.errors.UndefinedColumn)
async def _db_not_updated(request: Request, exc: Exception):
    print(f"[database] {exc}".splitlines()[0] + "  ->  run: python setup_db.py")
    return JSONResponse(status_code=503, content={
        "detail": "The database is not updated yet. Stop the backend, run  python setup_db.py  in the aiagentbackend folder, then start it again."})


app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in os.environ.get("FRONTEND_URL", "http://localhost:3000").split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- request middleware: IP for audit logs, API usage, last active, maintenance, rate limit ----------------
_USAGE: dict = {"counts": defaultdict(int), "seen": set(), "flushed": time.time()}
_RATE: dict[str, list] = defaultdict(list)
OPEN_PATHS = ("/api/auth/", "/api/health")


def _token_sub(request: Request) -> str:
    try:
        return str(jwt.decode(request.cookies.get(COOKIE, ""), SECRET, algorithms=["HS256"])["sub"])
    except Exception:
        return ""


def _flush_usage():
    counts, seen = dict(_USAGE["counts"]), set(_USAGE["seen"])
    _USAGE["counts"].clear(); _USAGE["seen"].clear(); _USAGE["flushed"] = time.time()
    if not counts:
        return
    try:
        with pool.connection() as conn:
            for (day, uid), n in counts.items():
                conn.execute("INSERT INTO api_usage (day, user_id, requests) VALUES (%s,%s,%s) "
                             "ON CONFLICT (day, user_id) DO UPDATE SET requests = api_usage.requests + EXCLUDED.requests",
                             (day, uid, n))
            if seen:
                conn.execute("UPDATE users SET last_active_at = NOW() WHERE userid = ANY(%s)", (list(seen),))
    except Exception as e:  # schema_012 not run yet, or a deleted user: usage is best effort
        print(f"[usage] not saved: {type(e).__name__}")


@app.middleware("http")
async def platform_guard(request: Request, call_next):
    ip = request.client.host if request.client else "unknown"
    CLIENT_IP.set(ip)
    path = request.url.path
    if path.startswith("/api/") and request.method != "OPTIONS":
        sub = _token_sub(request)
        is_admin = sub.startswith(("a:", "s:"))
        try:
            settings = await asyncio.to_thread(get_system, pool)
        except Exception:
            settings = None
        if settings and not is_admin and not path.startswith(OPEN_PATHS):
            if settings["advanced"].get("maintenance_mode"):
                return JSONResponse({"detail": "PAPACADEMY Social Media is under maintenance. Please try again soon."}, status_code=503)
            limit = int(settings["advanced"].get("rate_limit_per_minute") or 0)
            if limit > 0:
                t = time.time()
                _RATE[ip] = [x for x in _RATE[ip] if t - x < 60]
                if len(_RATE[ip]) >= limit:
                    return JSONResponse({"detail": "Too many requests. Please slow down."}, status_code=429)
                _RATE[ip].append(t)
        if sub.startswith("a:"):   # an admin: only the tabs the super admin switched on (the super admin opens all)
            need = accounts.tabs_needed(request.method, path)
            if need:
                try:
                    role, tabs = await asyncio.to_thread(accounts.access_of, pool, -int(sub.split(":")[1]))
                except Exception:
                    role, tabs = "admin", set(accounts.TAB_KEYS)   # the tables are not there yet: do not lock anyone out
                if role == "admin" and not any(t in tabs for t in need):
                    return JSONResponse({"detail": "This tab is locked. You have to pay to use it. Ask the Super Admin to turn it on.",
                                         "locked_tab": need[0]}, status_code=403)
        if sub.startswith("u:"):
            try:
                uid = int(sub.split(":")[-1])
                _USAGE["counts"][(datetime.now(timezone.utc).date(), uid)] += 1
                _USAGE["seen"].add(uid)
            except ValueError:
                pass
        if time.time() - _USAGE["flushed"] > 30:
            await asyncio.to_thread(_flush_usage)
    response = await call_next(request)
    # The web server in front keeps lines open and now and then used one that uvicorn was just closing, which gave a random error 500
    response.headers["Connection"] = "close"
    return response


DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()
FAILS: dict[str, list] = defaultdict(list)


class LoginIn(BaseModel):
    email: str
    password: str
    remember: bool = False
    portal: str = "auto"   # "auto", "user" or "admin": which account to open when one email has more than one


class SignupIn(BaseModel):
    name: str
    email: str
    password: str
    phone: str = ""
    admin_id: int | None = None   # the admin (business) this person belongs to, picked on the signup page
    business_id: int | None = None  # which of that admin's businesses this person works for


# ---------------- helpers ----------------
TOKEN_PREFIX = {"user": "u", "admin": "a", "superadmin": "s"}
PREFIX_KIND = {v: k for k, v in TOKEN_PREFIX.items()}


def make_token(kind: str, account_id: int, seconds: int) -> str:
    return jwt.encode({"sub": f"{TOKEN_PREFIX[kind]}:{account_id}", "exp": int(time.time()) + seconds},
                      SECRET, algorithm="HS256")


def get_account(kind: str, account_id: int):
    """kind: 'user', 'admin' or 'superadmin'. See accounts.load_account for the dict that comes back."""
    with pool.connection() as conn:
        return load_account(conn, kind, account_id)


def read_token(token: str):
    try:
        sub = str(jwt.decode(token, SECRET, algorithms=["HS256"])["sub"])
        prefix, _, num = sub.partition(":")
        kind, account_id = PREFIX_KIND[prefix], int(num)
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    try:
        return get_account(kind, account_id)
    except psycopg.Error as e:             # the database is busy or away for a moment: that is no reason to sign anybody out
        print(f"[sign-in] the account could not be read: {type(e).__name__}")
        raise HTTPException(503, "The server is busy. Please try again in a moment.")


def current_user(request: Request):
    user = read_token(request.cookies.get(COOKIE, ""))
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user


def require_manager(user=Depends(current_user)):
    """An admin or the super admin."""
    if user["kind"] != "admin":
        raise HTTPException(403, "Only admins can do this.")
    return user


require_super = require_manager   # the Admin Portal: admins (their own users) and the super admin (everybody)


def require_user(user=Depends(current_user)):
    if user["kind"] != "user":
        raise HTTPException(403, "This is only for normal user accounts.")
    return user


COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes")


def set_login_cookie(response: Response, kind: str, account_id: int, remember: bool):
    """kind: 'user', 'admin' or 'superadmin'. Remember me keeps you signed in for 30 days,
    otherwise System Settings > Security > Session timeout. Set COOKIE_SECURE=true in .env on HTTPS."""
    try:
        hours = int(get_system(pool)["security"].get("session_hours") or 24)
    except Exception:
        hours = 24
    seconds = 30 * 86400 if remember else max(1, hours) * 3600
    response.set_cookie(
        COOKIE, make_token(kind, account_id, seconds), httponly=True, samesite="lax",
        secure=COOKIE_SECURE, max_age=seconds if remember else None,
    )


def public(u: dict):
    out = {"name": u["name"], "email": u["email"], "plan": u["plan"], "role": u["role"],
           "phone": u.get("phone") or "", "kind": u["kind"]}
    if u["kind"] == "user":
        out["userid"] = u["userid"]
    if u.get("admin_role"):
        out["admin_role"] = u["admin_role"]
        out["company"] = u.get("company") or ""
        out["account_id"] = u.get("superadminid") or u.get("adminid")
    return out


def audit(conn, actor_id, action, job_id=None, detail=None, status="success"):
    """actor_id is the id inside the app (see accounts.py): users positive, admins negative,
    the super admin very negative. admin_id records whose area this happened in (for the admin's Audit Logs)."""
    uid, aid, sid = split_actor(actor_id)
    conn.execute(
        "INSERT INTO audit_log (actor_id, actor_admin_id, actor_superadmin_id, admin_id, action, job_id, detail, ip, status) "
        "VALUES (%s,%s,%s, COALESCE(%s, (SELECT adminid FROM users WHERE userid=%s)), %s,%s,%s,%s,%s)",
        (uid, aid, sid, aid, uid, action, job_id, Jsonb(detail) if detail else None, CLIENT_IP.get() or None, status),
    )


def check_password(pw: str):
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise HTTPException(400, "Password must be at least 8 characters with a letter and a number.")
    try:
        strong = get_system(pool)["security"].get("strong_passwords")
    except Exception:
        strong = False
    if strong and (not re.search(r"[A-Z]", pw) or not re.search(r"[^A-Za-z0-9]", pw)):
        raise HTTPException(400, "Password needs a capital letter and a symbol too (strong passwords are switched on).")
    if len(pw.encode()) > 72:
        raise HTTPException(400, "Password is too long (maximum 72 bytes).")


# ---------------- Auth ----------------
@app.get("/api/auth/signup/admins")
def signup_admins():
    """The list on the signup page: only active admins' names and business types (no emails or phones)."""
    with pool.connection() as conn:
        rows = conn.execute("SELECT adminid AS id, adminfullname AS name, businesstype AS business FROM admins "
                            "WHERE is_active ORDER BY adminfullname").fetchall()
        biz = conn.execute("SELECT b.id, b.admin_id, b.name, b.business_type, b.type_name, b.user_limit, "
                           "(SELECT COUNT(*) FROM users u WHERE u.business_id=b.id) AS used FROM admin_businesses b "
                           "WHERE b.status='active' ORDER BY b.id").fetchall()
    for a in rows:
        a["businesses"] = [{"id": b["id"], "name": b["name"], "type": business.label(b["business_type"], b["type_name"]),
                            "full": b["used"] >= b["user_limit"]} for b in biz if b["admin_id"] == a["id"]]
    return {"admins": rows}


@app.post("/api/auth/signup")
def signup(body: SignupIn, response: Response):
    """Someone signs up alone (not created by an admin) and picks their admin from the list. The new user
    is saved under that admin, who is notified. With no admins yet, the super admin can give them to one later. Can be switched off in System Settings > Users."""
    name = body.name.strip()
    email = body.email.strip().lower()
    pw = body.password
    if not (2 <= len(name) <= 100):
        raise HTTPException(400, "Name must be 2 to 100 characters.")
    if not EMAIL_RE.match(email) or len(email) > 255:
        raise HTTPException(400, "Enter a valid email address.")
    phone = accounts.clean_phone(body.phone, required=True)
    rules = get_system(pool)["users"]
    if not rules.get("allow_signup", True):
        raise HTTPException(403, "New sign-ups are closed right now. Please ask your administrator to create your account.")
    check_password(pw)
    with pool.connection() as conn:
        taken = accounts.email_taken(conn, email)
        any_admin = conn.execute("SELECT 1 FROM admins WHERE is_active LIMIT 1").fetchone()
        admin = None
        if body.admin_id is not None:
            admin = conn.execute("SELECT adminid FROM admins WHERE adminid=%s AND is_active",
                                 (body.admin_id,)).fetchone()
    if any_admin and not admin:
        raise HTTPException(400, "Choose your admin (the business that gave you access) from the list.")
    if taken:
        raise HTTPException(409, "An account with this email already exists. Please sign in instead.")
    with pool.connection() as conn:   # the business must be one of that admin's, with a free seat
        biz_id = business.check_seat(conn, admin["adminid"] if admin else None, body.business_id, required=True)
    pending = bool(rules.get("require_approval"))
    pw_hash = bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()
    try:
        with pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO users (userfullname, useremail, userphonenumber, userpasswordhash, status, adminid, business_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING userid",
                (name, email, phone, pw_hash, "pending" if pending else "active",
                 admin["adminid"] if admin else None, biz_id)).fetchone()
            audit(conn, row["userid"], "user_signup", detail={"pending": pending})
            notify_admins(conn, "signup", "users", None,
                          f"{name} signed up" + (" and is waiting for approval" if pending else ""), user_id=row["userid"])
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "An account with this email already exists.")
    email_welcome(pool, "user", name, email, row["userid"])
    if pending:
        return {"pending": True, "message": "Your account was created. An administrator will approve it soon."}
    set_login_cookie(response, "user", row["userid"], False)
    return {"user": public(get_account("user", row["userid"]))}


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    """One login page for all three portals. The email is looked up in superadmins, admins and users;
    the password decides which account opens when the same email is in more than one table."""
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    try:
        settings = get_system(pool)
    except Exception:
        settings = None
    max_tries = int((settings or {}).get("security", {}).get("max_login_attempts") or 5)
    email = body.email.strip().lower()
    who = f"{ip}|{email}"          # one person who forgot the password must not lock out the whole office behind the same internet line
    for key, most in ((who, max_tries), (ip, max_tries * 6)):
        FAILS[key] = [t for t in FAILS[key] if now - t < 60]
        if len(FAILS[key]) >= most:
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
    if len(FAILS) > 5000:
        for key in [k for k, v in list(FAILS.items()) if not v or now - v[-1] > 60]:
            FAILS.pop(key, None)
    with pool.connection() as conn:
        found = []
        if body.portal != "user":
            s = conn.execute("SELECT superadminid AS id, superadminpasswordhash AS h, TRUE AS active, 'active' AS status "
                             "FROM superadmins WHERE superadminemail=%s", (email,)).fetchone()
            a = conn.execute("SELECT adminid AS id, adminpasswordhash AS h, is_active AS active, 'active' AS status "
                             "FROM admins WHERE adminemail=%s", (email,)).fetchone()
            found += [("superadmin", s), ("admin", a)]
        if body.portal != "admin":
            u = conn.execute("SELECT u.userid AS id, u.userpasswordhash AS h, COALESCE(a.is_active, TRUE) AS active, u.status "
                             "FROM users u LEFT JOIN admins a ON a.adminid = u.adminid WHERE u.useremail=%s", (email,)).fetchone()
            found.append(("user", u))
    pw_bytes = body.password.encode()
    kind = row = None
    if len(pw_bytes) <= 72:
        for k, r in found:
            if r and bcrypt.checkpw(pw_bytes, r["h"].encode()):
                kind, row = k, r
                break
        if not any(r for _, r in found):
            bcrypt.checkpw(pw_bytes, DUMMY_HASH.encode())  # same timing when the email is unknown
    if not row:
        FAILS[ip].append(now)
        FAILS[who].append(now)
        first = next(((k, r) for k, r in found if r), None)
        with pool.connection() as conn:
            audit(conn, internal_id(first[0], first[1]["id"]) if first else None,
                  "login_failed", detail={"email": email[:255]}, status="failed")
        raise HTTPException(401, "Incorrect email or password")
    if not row["active"]:
        raise HTTPException(403, "This account is switched off. Please contact your administrator.")
    if kind == "user":
        if row["status"] == "pending":
            raise HTTPException(403, "Your account is waiting for administrator approval.")
        if row["status"] == "suspended":
            raise HTTPException(403, "Your account is suspended. Please contact your administrator.")
        if row["status"] != "active":
            raise HTTPException(403, "This account is not active. Please contact your administrator.")
        if settings and settings["advanced"].get("maintenance_mode"):
            raise HTTPException(503, "PAPACADEMY Social Media is under maintenance. Please try again soon.")
    with pool.connection() as conn:
        if kind == "user":
            conn.execute("UPDATE users SET last_active_at = NOW() WHERE userid = %s", (row["id"],))
        elif kind == "admin":
            conn.execute("UPDATE admins SET last_login_at = NOW() WHERE adminid = %s", (row["id"],))
        else:
            conn.execute("UPDATE superadmins SET last_login_at = NOW() WHERE superadminid = %s", (row["id"],))
        audit(conn, internal_id(kind, row["id"]), f"{kind}_login")
    set_login_cookie(response, kind, row["id"], body.remember)
    return {"user": public(get_account(kind, row["id"]))}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    out = public(user)
    with pool.connection() as conn:
        out["has_user"] = user["kind"] == "user" or bool(conn.execute(
            "SELECT 1 FROM users WHERE useremail=%s AND status='active'", (user["email"],)).fetchone())
        out["has_admin"] = user["kind"] == "admin" or bool(conn.execute(
            "SELECT 1 FROM admins WHERE adminemail=%s AND is_active", (user["email"],)).fetchone())
    return out


PW_COLUMNS = {"user": ("users", "userpasswordhash", "userid"),
              "admin": ("admins", "adminpasswordhash", "adminid"),
              "superadmin": ("superadmins", "superadminpasswordhash", "superadminid")}


def account_kind(user: dict) -> str:
    return "superadmin" if is_super(user) else user["kind"]


def account_number(user: dict) -> int:
    return user.get("superadminid") or user.get("adminid") or user.get("userid")


class PasswordIn(BaseModel):
    current: str
    new: str


@app.post("/api/auth/change-password")
def change_password(body: PasswordIn, user=Depends(current_user)):
    key = f"pw:{user['id']}"
    now = time.time()
    FAILS[key] = [t for t in FAILS[key] if now - t < 60]
    if len(FAILS[key]) >= 5:
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    check_password(body.new)
    table, col, idcol = PW_COLUMNS[account_kind(user)]
    acct = account_number(user)
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {col} AS h FROM {table} WHERE {idcol}=%s", (acct,)).fetchone()
        cur_bytes = body.current.encode()
        if len(cur_bytes) > 72 or not bcrypt.checkpw(cur_bytes, row["h"].encode()):
            FAILS[key].append(now)
            raise HTTPException(400, "Your current password is incorrect.")
        new_hash = bcrypt.hashpw(body.new.encode(), bcrypt.gensalt()).decode()
        conn.execute(f"UPDATE {table} SET {col}=%s, updated_at=NOW() WHERE {idcol}=%s", (new_hash, acct))
        audit(conn, user["id"], "password_changed", None)
    email_password_changed(pool, user["name"], user["email"])
    return {"ok": True}


# ---------------- Dashboard and workflows ----------------
@app.get("/api/workflows/{wid}")
def get_workflow(wid: str, user=Depends(current_user)):
    with pool.connection() as conn:
        row = conn.execute("SELECT data FROM saved_workflows WHERE owner=%s AND wid=%s", (user["id"], wid[:60])).fetchone()
    return {"nodes": [], "edges": [], **((row or {}).get("data") or {})}


@app.put("/api/workflows/{wid}")
def save_workflow(wid: str, body: dict, user=Depends(current_user)):
    nodes, edges = body.get("nodes") or [], body.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) > 60 or len(edges) > 200:
        raise HTTPException(400, "This workflow is too large to save.")
    data = {"nodes": nodes, "edges": edges, "name": str(body.get("name") or "")[:80]}
    if len(str(data)) > 200_000:
        raise HTTPException(400, "This workflow is too large to save.")
    with pool.connection() as conn:
        conn.execute("INSERT INTO saved_workflows (owner, wid, data) VALUES (%s,%s,%s) "
                     "ON CONFLICT (owner, wid) DO UPDATE SET data=EXCLUDED.data, updated_at=NOW()", (user["id"], wid[:60], Jsonb(data)))
    return {"saved": True}


# ---------------- Integrations, activity, health ----------------
def _set(*names):
    return all(os.environ.get(n, "").strip() for n in names)


@app.get("/api/integrations")
def list_integrations(user=Depends(current_user)):
    """What the server is connected to. Only names and statuses are returned, never key values."""
    return server_integrations()


def server_integrations():
    items = []
    for b in limits.all_brains():
        name = provider_name(b["url"])
        named = next(([n[2], n[3]] for n in brain.NAMED if n[0] == b["idx"]), None)
        env = named or ([f"LLM_{b['idx']}_KEY", f"LLM_{b['idx']}_URL", f"LLM_{b['idx']}_MODEL"] if b["idx"]
               else ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"])
        items.append({"key": f"brain-{b['idx']}", "name": name, "category": "ai", "status": "connected",
                      "description": "AI brain · " + ", ".join(b["models"][:2]), "env": env,
                      "key_label": f"{name} API Key"})
    for idx, name, key, model, _, _ in brain.NAMED:
        if not _set(key):
            items.append({"key": f"brain-{idx}", "name": name, "category": "ai", "status": "not_connected", "description": "AI brain · writes the texts, scripts and "
                          "picture descriptions", "env": [key, model], "key_label": f"{name} API Key"})
    items.append({"key": "cloudflare", "name": "Cloudflare Workers AI", "category": "ai",
                  "status": "connected" if _set("CF_ACCOUNT_ID", "CF_API_TOKEN") else "not_connected",
                  "description": "Free images every day · FLUX", "env": ["CF_ACCOUNT_ID", "CF_API_TOKEN"],
                  "key_label": "Cloudflare API Token"})
    items.append({"key": "huggingface", "name": "Hugging Face", "category": "ai", "status": "connected" if _set("HF_TOKEN") else "not_connected",
                  "description": "Its token opens LTX 2.3, free real videos from text, used first. The other models there use up credits and come last",
                  "env": ["HF_TOKEN", "HF_IMAGE_MODEL", "HF_IMAGE_PROVIDER", "HF_VIDEO_MODEL", "HF_VIDEO_PROVIDER"], "key_label": "Hugging Face token"})
    items.append({"key": "fal", "name": "fal.ai", "category": "ai", "status": "connected" if studio_tools.fal_ready() else "not_connected",
                  "description": "The widest choice of picture, video and music models, paid for each one", "env": ["FAL_KEY"], "key_label": "fal.ai API key"})
    items.append({"key": "agnes", "name": "Agnes AI", "category": "ai", "status": "connected" if _set("AGNES_API_KEY") else "not_connected",
                  "description": "Free pictures and free real videos, used first", "env": ["AGNES_API_KEY"], "key_label": "Agnes AI API key"})
    items.append({"key": "alibaba", "name": "Alibaba Cloud (Wan)", "category": "ai", "status": "connected" if _set("DASHSCOPE_API_KEY") else "not_connected",
                  "description": "Pictures and real videos, a free amount for new accounts", "env": ["DASHSCOPE_API_KEY", "DASHSCOPE_URL"], "key_label": "Alibaba Cloud API key"})
    if _set("PEXELS_API_KEY"):           # Pexels gives out no new keys at the moment, so it is only shown to those who have one
        items.append({"key": "pexels", "name": "Pexels", "category": "ai", "status": "connected",
                      "description": "Free filmed clips, used when no AI video can be made", "env": ["PEXELS_API_KEY"], "key_label": "Pexels API key"})
    items.append({"key": "postgres", "name": "PostgreSQL", "category": "storage", "status": "connected",
                  "description": "Database · users, content and history", "env": ["DATABASE_URL"]})
    items.append({"key": "files", "name": "Server file storage", "category": "storage", "status": "connected",
                  "description": "Images, videos and uploads", "env": []})
    items.append({"key": "ffmpeg", "name": "FFmpeg", "category": "automation",
                  "status": "connected" if (os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg")) else "not_connected",
                  "description": "Video processing · logo overlay", "env": ["FFMPEG_PATH"]})
    for key, name, desc in [("instagram", "Instagram", "Photos, carousels and reels (professional account)"),
                            ("facebook", "Facebook", "Posts, photos and videos on your Facebook Page"),
                            ("youtube", "YouTube", "Video uploads to your channel (videos only)"),
                            ("linkedin", "LinkedIn", "Posts on your personal profile"),
                            ("x", "X (Twitter)", "Posts with images or video")]:
        items.append({"key": key, "name": name, "category": "social", "status": "connected" if key in oauth_ready() else "not_connected",
                      "description": desc, "env": []})
    for key, name, desc in [("tiktok", "TikTok", "Not available in India"),
                            ("pinterest", "Pinterest", "Pins, boards, analytics"),
                            ("telegram", "Telegram", "Channel posts, automation")]:
        items.append({"key": key, "name": name, "category": "social", "status": "planned",
                      "description": desc, "env": []})
    return items


@app.get("/api/activity")
def recent_activity(user=Depends(current_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT s.tool_name, s.status, s.created_at, j.id AS job_id,
                   left(COALESCE(j.seo_title, j.instruction), 60) AS title
            FROM job_steps s JOIN content_jobs j ON j.id = s.job_id
            WHERE j.owner_id = %s AND s.tool_name <> 'read_inputs' AND s.status IN ('done', 'failed')
            ORDER BY s.created_at DESC
            LIMIT 12
            """,
            (user["id"],),
        ).fetchall()
    return rows


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/agents/status")
def agents_status(user=Depends(current_user)):
    """Which parts of the agent are ready. Never returns keys, only yes/no and a short note."""
    models = model_options()
    images, videos = media.image_chain(), media.video_chain()
    if videos and not media.ffmpeg_path():
        videos = []
    live = publish_mode() == "live"
    with pool.connection() as conn:
        have = {r["platform"]: r["n"] for r in conn.execute(
            "SELECT platform, COUNT(*) AS n FROM platform_connections WHERE user_id=%s GROUP BY platform", (user["id"],)).fetchall()}
    n = sum(have.values())
    return {
        "content": {"ready": bool(models), "detail": f"{len(models)} AI model{'s' if len(models) != 1 else ''} ready" if models else "No AI model key in .env"},
        "image": {"ready": bool(images), "detail": f"{images[0]['label']} ready" if images else "No image key in .env"},
        "video": {"ready": bool(videos), "detail": f"{videos[0]['label']} ready" if videos else "No video key in .env (HF_TOKEN or AGNES_API_KEY, both free)"},
        "publisher": {"ready": n > 0, "detail": (f"{n} account{'s' if n != 1 else ''} connected" + ("" if live else " · test mode"))
                      if n else "Connect an account on Integrations"},
        "platforms": {p: p in have for p in PLATFORMS},
    }


# ---------------- Content jobs (AI agent) ----------------
def get_job_or_404(job_id: int, user: dict):
    with pool.connection() as conn:
        job = conn.execute(
            "SELECT id, owner_id, status, instruction, seo_title, description, hashtags, "
            "copy_by_platform, keywords, created_at, rejection_reason, admin_note, scheduled_at, scheduled_platform, selected_asset_ids, "
            "media_options, gen_state, pub_state, pub_after, first_publish_at, post_format, 'POST-' || (100000 + id) AS post_code, "
            "EXTRACT(EPOCH FROM (CASE WHEN status='generating' THEN NOW() ELSE gen_finished_at END - created_at))::int AS elapsed, "
            "(SELECT adminid FROM users WHERE userid = owner_id) AS owner_admin FROM content_jobs WHERE id = %s",
            (job_id,),
        ).fetchone()
    # a user sees only his own posts, an admin only the posts of his own users, the super admin all posts
    allowed = job and (job["owner_id"] == user["id"] or is_super(user)
                       or (user["kind"] == "admin" and job["owner_admin"] == admin_id_of(user)))
    if not allowed:
        raise HTTPException(404, "Job not found.")
    return job


@app.get("/api/content-types")
def list_content_types(user=Depends(current_user)):
    mine = business.example_types(user)      # the example text fits the user's own business
    return [{"key": k, "label": v["label"], "hint": topics.hint_for(mine, k, v["hint"])} for k, v in CONTENT_TYPES.items()]


@app.get("/api/models")
def list_models(user=Depends(current_user)):
    return model_options()



@app.get("/api/media-models")
def list_media_models(user=Depends(current_user)):
    """Image and video models for Advanced options. ready=false means its key is not in .env yet."""
    return media_model_options()


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...), language: str = Form(""), user=Depends(current_user)):
    """Voice prompt backup for browsers without built-in speech typing. Uses Groq Whisper (free)
    through the Groq key you already have as an LLM_n_KEY, or GROQ_API_KEY."""
    from openai import OpenAI
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        for b in brains():
            if "groq" in b["url"]:
                key = b["key"]
                break
    if not key:
        raise HTTPException(400, "Voice typing needs a Groq key (GROQ_API_KEY) for this browser. Use Chrome or Edge instead.")
    data = await file.read(25 * 1024 * 1024 + 1)
    if not data or len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "The recording is empty or too long.")
    langs = {"English": "en", "Hindi": "hi", "Telugu": "te", "Tamil": "ta", "Kannada": "kn", "Malayalam": "ml",
             "Marathi": "mr", "Bengali": "bn", "Gujarati": "gu"}
    try:
        client = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1", timeout=60)
        kwargs = {"model": "whisper-large-v3-turbo", "file": (file.filename or "voice.webm", data)}
        if langs.get(language):
            kwargs["language"] = langs[language]
        text = client.audio.transcriptions.create(**kwargs).text
    except Exception as e:
        raise HTTPException(502, f"Voice typing failed: {type(e).__name__}")
    return {"text": (text or "").strip()}

ALLOWED_UPLOADS = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".md", ".csv"}
MAX_FILES = 5
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 9 * 1024 * 1024


class PlanIn(BaseModel):
    prompt: str = ""
    post_format: str = ""


@app.post("/api/media-plan")
def media_plan(body: PlanIn, user=Depends(current_user)):
    """What the agent understood from the words, shown on the Content page BEFORE anything is made."""
    p = media.plan_media(body.prompt[:4000], body.post_format)
    return {**p, "video_ready": bool(media.video_chain()) and bool(media.ffmpeg_path()), "image_ready": bool(media.image_chain()),
            "voice_ready": studio_tools.voice_ready(),
            "voice_langs": [{"key": k, "label": v[0]} for k, v in studio_tools.VOICE_LANGS.items()],
            "max_images": media.MAX_IMAGES, "max_seconds": media.MAX_VIDEO_SECONDS, "min_seconds": media.MIN_VIDEO_SECONDS}


def _options(raw: str) -> dict | None:
    """The numbers the user saw and confirmed on the Content page."""
    if not raw.strip():
        return None
    try:
        o = json.loads(raw)
        track = str(o.get("track") or "")        # the music picked on the Content page: "" = the agent chooses
        return {"images": max(0, min(media.MAX_IMAGES, int(o.get("images") or 0))), "video": bool(o.get("video")),
                "seconds": int(o.get("seconds") or 0), "aspect": str(o.get("aspect") or ""), "sound": bool(o.get("sound", True)),
                "edited": bool(o.get("edited")), "track": track if track == "none" or soundbank.known(track) else "",
                **{k: bool(o[k]) for k in ("voice", "captions") if k in o}, "voice_lang": o["voice_lang"] if o.get("voice_lang") in studio_tools.VOICE_LANGS else "", "style": "single" if o.get("style") == "single" else "scenes"}
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, "The image and video choice could not be read. Reload the page.")


HOURLY_POSTS = 20       # new posts of one user in one hour, against a page or a script that runs wild. The real limits are on Daily limits


def _start_job(user: dict, *, instruction: str, prompt: str, content_type: str, model: str, post_format: str, image_model: str, video_model: str, brand_id: str,
               tpl: int | None, plan: dict, track: str, planned, need_images: int, uploads: list, lessons: list[str] | None = None, recipe: dict | None = None) -> dict:
    """Saves the new post, takes today's credits and puts it in the line of the agent."""
    with pool.connection() as conn:
        # One new post of a user at a time, so two clicks in the same moment cannot both pass the checks below
        conn.execute("SELECT pg_advisory_xact_lock(7301, %s)", (user["id"],))
        recent = conn.execute(
            "SELECT COUNT(*) AS n FROM content_jobs WHERE owner_id=%s AND status<>'failed' AND created_at > clock_timestamp() - INTERVAL '1 hour'",
            (user["id"],),
        ).fetchone()["n"]
        if recent >= HOURLY_POSTS:                      # a failed post does not count: it is not the user's fault
            raise HTTPException(429, f"You made {recent} posts in the last hour. Wait a little and try again.")
        # brands.py adds a line with the business name to the saved text, so that line is allowed after the same words
        twin = conn.execute("SELECT id FROM content_jobs WHERE owner_id=%s AND status='generating' AND created_at > NOW() - "
                            "INTERVAL '10 minutes' AND post_format=%s AND (instruction=%s OR starts_with(instruction, %s)) "
                            "AND COALESCE(media_options->'recipe'->'from'->>'idea', '')=%s",
                            (user["id"], post_format, instruction, instruction + "\nThis post is for ", ((recipe or {}).get("from") or {}).get("idea", ""))).fetchone()
        if twin:      # a double click, or the same request sent again: never pay twice for it
            raise HTTPException(409, f"The agent is already making this post ({post_code(twin['id'])}). Wait until it is ready.")
        job = conn.execute(
            "INSERT INTO content_jobs (owner_id, instruction, brief, status, content_type, model_choice, "
            "user_prompt, post_format, image_model, video_model, template_id, media_options, scheduled_at, scheduled_platform) "
            "VALUES (%s,%s,'','generating',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (user["id"], instruction, content_type, model, prompt, post_format, image_model, video_model, tpl,
             Jsonb({**{k: plan[k] for k in ("images", "video", "seconds", "aspect", "sound", "voice", "captions", "style")}, "track": track, "voice_lang": plan.get("voice_lang", ""),
                    **({"lessons": lessons} if lessons else {}), **({"recipe": recipe} if recipe else {})}), planned, "all" if planned else None),
        ).fetchone()
        daily.reserve(conn, user["id"], user.get("admin_id"), job["id"], need_images, 1 if plan["video"] else 0)   # today's credits
        audit(conn, user["id"], "job_created", job["id"])
        if brand_id == "auto":  # one business only: the post is for it, and the agent is told its name and type
            own = brands.user_brands(conn, user["id"])
            if len(own) == 1 and business.allowed_brand_ids(conn, user["id"]) is not None:
                brand_id = str(own[0]["id"])
        brands.apply_brand_choice(conn, job["id"], user["id"], brand_id)

    if uploads:
        folder = STORAGE_DIR / "uploads" / f"job_{job['id']}"
        folder.mkdir(parents=True, exist_ok=True)
        for i, (ext, data) in enumerate(uploads, 1):
            (folder / f"attachment_{i}{ext}").write_bytes(data)

    with pool.connection() as conn:     # after the files are saved: a worker may start at once
        worker.queue_generation(conn, job["id"])
    worker.WAKE_GEN.set()
    return {"id": job["id"]}


@app.post("/api/jobs")
async def create_job(
    instruction: str = Form(...),
    content_type: str = Form("auto"),
    model: str = Form("auto"),
    prompt: str = Form(""),
    post_format: str = Form(""),
    image_model: str = Form("auto"),
    video_model: str = Form("auto"),
    brand_id: str = Form("auto"),
    template_id: str = Form(""),
    options: str = Form(""),
    voice_lang: str = Form(""),
    schedule_at: str = Form(""),
    files: list[UploadFile] | None = File(default=None),
    user=Depends(require_user),
):
    if image_model != "auto" and image_model not in IMAGE_BY_ID:
        raise HTTPException(400, "That image model is not available.")
    if video_model != "auto" and video_model not in VIDEO_BY_ID:
        raise HTTPException(400, "That video model is not available.")
    if post_format not in media.FORMATS:
        raise HTTPException(400, "Choose what to make first: Single image, Carousel, Reel, YouTube Short, Video, or Images and video.")
    prompt = prompt.strip()[:4000]
    instruction = instruction.strip()
    if not 5 <= len(instruction) <= 4000:
        raise HTTPException(400, "Describe what you want to create (5 to 4000 characters).")
    if content_type not in CONTENT_TYPES:
        raise HTTPException(400, "Unknown content type.")
    if model != "auto" and model not in {o["id"] for o in model_options()}:
        raise HTTPException(400, "That model is not available.")
    files = files or []
    if len(files) > MAX_FILES:
        raise HTTPException(400, f"You can attach up to {MAX_FILES} files.")

    uploads, total = [], 0
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in ALLOWED_UPLOADS:
            raise HTTPException(400, "Allowed attachments: images, PDF, TXT, MD and CSV.")
        data = await f.read(MAX_FILE_BYTES + 1)
        total += len(data)
        if len(data) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise HTTPException(400, "Attachments are too large (9 MB in total).")
        uploads.append((ext, data))

    # What will be made: the numbers confirmed on screen, else the user's words (media.py)
    opts, words = _options(options), prompt or instruction
    plan = media.plan_media(words, post_format, opts)
    if not plan.get("voice_lang") and voice_lang in studio_tools.VOICE_LANGS:
        plan["voice_lang"] = voice_lang
    attached = sum(1 for ext, _ in uploads if ext in IMAGE_MIME)
    need_images = plan["images"]
    if attached and USE_ATTACHED.search(words):      # "use these photos": the user's own pictures cost no credit
        if opts and opts["edited"]:
            need_images = max(0, plan["images"] - attached)
        else:
            plan["images"], need_images = min(media.MAX_IMAGES, attached), 0
    if need_images and not media.image_chain(image_model):
        raise HTTPException(409, "No image service is ready yet. Please tell your admin.")
    if plan["video"] and not (media.video_chain(video_model) and media.ffmpeg_path()):
        raise HTTPException(409, "Real AI videos are not switched on yet (the owner must add a video key). Choose images only, or ask your admin.")
    planned = _when(schedule_at) if schedule_at.strip() else None

    # Plans & Subscriptions / Usage & Quotas: stop here when this month's plan limit is used up
    limits.check_can_create(pool, user, new_upload_bytes=total, with_video_hint=plan["video"])
    # The user's business (set by the Super Admin): a post for another business is blocked and shows the permission popup
    # Only the user's own words are judged, not the lines the screen adds (tone, business name, address)
    asked = prompt if prompt and instruction.startswith(prompt) else f"{instruction}\n{prompt}"
    await asyncio.to_thread(business.guard_generation, user, asked, content_type, "create")
    tpl = None
    if template_id.strip().isdigit():
        with pool.connection() as conn:
            t = conn.execute("SELECT id FROM workflow_templates WHERE id=%s AND status='active'",
                             (int(template_id),)).fetchone()
        tpl = t["id"] if t else None

    return await asyncio.to_thread(
        _start_job, user, instruction=instruction, prompt=prompt, content_type=content_type, model=model, post_format=post_format, image_model=image_model,
        video_model=video_model, brand_id=brand_id, tpl=tpl, plan=plan, track=(opts or {}).get("track", ""), planned=planned, need_images=need_images, uploads=uploads)


class ImproveIn(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=10)


class AgainIn(BaseModel):
    from_pictures: bool = False


@app.post("/api/jobs/{job_id}/again")
def make_again(job_id: int, body: AgainIn, user=Depends(require_user)):
    """A post that failed or was stopped is made again with one click. from_pictures: the user chose a video of moving pictures, which needs no video service."""
    if get_job_or_404(job_id, user)["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the author can do this.")
    business.guard_simple(user, "generate")
    with pool.connection() as conn:
        full = conn.execute("SELECT * FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
    if full["status"] != "failed":
        raise HTTPException(409, "Only a post that was not finished can be made again.")
    options = full["media_options"] or {}
    out = _again(full, user, full["post_format"] or "", options, options.get("lessons") or [], options.get("recipe"), "slideshow" if body.from_pictures else "")
    with pool.connection() as conn:
        audit(conn, user["id"], "job_again", out["id"], {"from": job_id, "from_pictures": body.from_pictures})
    return out


@app.post("/api/viral/{job_id}/remake")
def viral_remake(job_id: int, body: ImproveIn, user=Depends(require_user)):
    """A better version of the post: the agent makes new text, pictures, video and sound with what was learned from the famous posts.
    The old post stays as it is."""
    full, row = _viral_source(job_id, user)
    chosen = [i for i in row["ideas"] if i.get("id") in set(body.ids)]
    out = _again(full, user, full["post_format"] or "", full["media_options"] or {}, viral.viral_study.lessons_for(row, chosen))
    with pool.connection() as conn:
        audit(conn, user["id"], "viral_remade", out["id"], {"from": job_id, "ids": body.ids})
    return out


@app.post("/api/viral/{job_id}/restyle")
def viral_restyle(job_id: int, body: ImproveIn, user=Depends(require_user)):
    """One click on "Make in this style": a new post with its own post id starts at once. The subject, the voice and the length are the ones of the old post,
    the way of filming, the hashtags, the keywords and the SEO words come from the ticked viral ideas (viral_style.py). The old post stays as it is."""
    full, row = _viral_source(job_id, user)
    ideas = [i for x in body.ids for i in row["ideas"] if i.get("id") == x]
    if not ideas:
        raise HTTPException(400, "Tick at least one viral idea.")
    old, famous = full["media_options"] or {}, viral_style.best_post(ideas[0])
    kind = full["post_format"] if full["post_format"] in ("reel", "short", "video") else viral_style.kind_of(famous) if famous else full["post_format"] or "reel"
    is_video = kind in ("reel", "short", "video")
    count = int(old.get("images") or 0)
    options = {"images": 0 if is_video else (count if count > 1 else 3) if kind == "carousel" else 1, "video": is_video,
               "seconds": old.get("seconds") or media.default_seconds(), "sound": is_video, "voice": is_video and bool(old.get("voice") and old.get("voice_lang")),
               "voice_lang": old.get("voice_lang") or "", "captions": is_video and old.get("captions") is not False, "style": "scenes", "track": "",
               "aspect": old.get("aspect") or "" if kind == full["post_format"] else ""}
    recipe = viral_style.one_click(job_id, ideas, row["styles"].get(ideas[0]["id"]) or {})
    out = _again(full, user, kind, options, viral.viral_study.lessons_for(row, ideas), recipe)
    with pool.connection() as conn:
        audit(conn, user["id"], "viral_restyled", out["id"], {"from": job_id, "ideas": [i["id"] for i in ideas]})
    return {**out, "post_code": post_code(out["id"])}


def _viral_source(job_id: int, user: dict) -> tuple[dict, dict]:
    """The post and its finished viral search, for its author only."""
    if get_job_or_404(job_id, user)["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the author can do this.")
    business.guard_simple(user, "generate")
    with pool.connection() as conn:
        full = conn.execute("SELECT * FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
        row = conn.execute("SELECT status, ideas, study, styles FROM viral_research WHERE job_id=%s", (job_id,)).fetchone()
    if full["status"] == "generating":
        raise HTTPException(409, "Wait for the agent to finish first.")
    if not row or row["status"] != "ready":
        raise HTTPException(409, "The viral search has not finished yet.")
    return full, row


def _again(full: dict, user: dict, post_format: str, options: dict, lessons: list[str], recipe: dict | None = None, video_model: str = "") -> dict:
    """Starts a new post from the words, the attachments and the business of an earlier one."""
    words = (full["user_prompt"] or "").strip() or full["instruction"]
    plan = media.plan_media(words, post_format, {**options, "edited": True} if options else None)
    if options.get("voice_lang"):
        plan["voice_lang"] = options["voice_lang"]
    if plan["images"] and not media.image_chain(full["image_model"] or "auto"):
        raise HTTPException(409, "No image service is ready yet. Please tell your admin.")
    if plan["video"] and not (media.video_chain(video_model or full["video_model"] or "auto") and media.ffmpeg_path()):
        raise HTTPException(409, "Real AI videos are not switched on yet. Please tell your admin.")
    instruction = re.sub(r"(Post type chosen on screen: )[^\n]*", lambda m: f"{m[1]}{media.FORMATS.get(post_format, 'Post')}.", full["instruction"])
    folder = media_store.folder(STORAGE_DIR / "uploads" / f"job_{full['id']}")
    uploads = [(p.suffix.lower(), p.read_bytes()) for p in sorted(folder.iterdir()) if p.is_file()] if folder.is_dir() else []
    limits.check_can_create(pool, user, new_upload_bytes=sum(len(d) for _, d in uploads), with_video_hint=plan["video"])
    out = _start_job(user, instruction=instruction, prompt=full["user_prompt"] or "", content_type=full["content_type"], model=full["model_choice"] or "auto",
                     post_format=post_format, image_model=full["image_model"] or "auto", video_model=video_model or full["video_model"] or "auto", brand_id="auto",
                     tpl=None, plan=plan, track=options.get("track", ""), planned=None, need_images=plan["images"], uploads=uploads, lessons=lessons, recipe=recipe)
    if full["brand_ids"]:
        with pool.connection() as conn:
            conn.execute("UPDATE content_jobs SET brand_ids=%s WHERE id=%s", (full["brand_ids"], out["id"]))
    return out


@app.get("/api/jobs")
def list_jobs(user=Depends(current_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT j.id, 'POST-' || (100000 + j.id) AS post_code, j.status, j.seo_title, j.gen_state,
                   EXTRACT(EPOCH FROM (CASE WHEN j.status='generating' THEN NOW() ELSE j.gen_finished_at END - j.created_at))::int AS elapsed,
                   left(j.instruction, 100) AS instruction, j.created_at, j.scheduled_at, j.scheduled_platform,
                   j.updated_at, j.first_publish_at, j.pub_state, j.pub_after, j.rejection_reason, j.selected_asset_ids, j.content_type, j.post_format,
                   (SELECT string_agg(b.name, ', ' ORDER BY b.name) FROM brands b WHERE b.id = ANY(j.brand_ids)) AS business,
                   COALESCE((SELECT jsonb_agg(jsonb_build_object('platform', p.platform, 'status', p.status, 'account', p.account_name,
                             'error', p.error) ORDER BY p.id) FROM platform_posts p WHERE p.job_id=j.id AND p.status <> 'skipped'), '[]') AS results,
                   (SELECT a.id FROM assets a WHERE a.job_id = j.id AND a.kind = 'image'
                    ORDER BY (a.id = ANY(j.selected_asset_ids)) DESC, a.id LIMIT 1) AS thumb,
                   (SELECT COUNT(*) FROM assets a WHERE a.job_id = j.id AND a.kind = 'image') AS images,
                   EXISTS (SELECT 1 FROM assets a WHERE a.job_id = j.id AND a.kind = 'video') AS has_video,
                   COALESCE((SELECT s.output->>'aspect_ratio' FROM job_steps s
                             WHERE s.job_id = j.id AND s.tool_name = 'plan_content' AND s.status = 'done'
                             ORDER BY s.step_no DESC LIMIT 1), '') AS aspect
            FROM content_jobs j
            WHERE j.owner_id = %s
            ORDER BY j.created_at DESC
            LIMIT 200
            """,
            (user["id"],),
        ).fetchall()
    return rows
@app.get("/api/jobs/{job_id}")
def read_job(job_id: int, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    with pool.connection() as conn:
        steps = conn.execute(
            "SELECT id, step_no, tool_name, status, output, "
            "EXTRACT(EPOCH FROM (CASE WHEN status='running' THEN NOW() ELSE finished_at END - created_at))::int AS seconds "
            "FROM job_steps WHERE job_id=%s ORDER BY step_no",
            (job_id,),
        ).fetchall()
        raw = conn.execute(
            "SELECT id, kind, storage_path FROM assets WHERE job_id=%s ORDER BY id", (job_id,)
        ).fetchall()
    gone = media_store.missing([a["storage_path"] for a in raw])
    assets = [{"id": a["id"], "kind": a["kind"], "missing": a["storage_path"] in gone} for a in raw]
    with pool.connection() as conn:
        line = worker.place_in_line(conn, job_id) if job["gen_state"] == "queued" else 0
        usual = _usual_seconds(conn, job) if job["status"] == "generating" else None
    options = job["media_options"] or {}
    return {**job, "from_viral": bool(options.get("recipe") or options.get("lessons")), "usual_seconds": usual, "steps": steps, "assets": assets, "waiting_before": line, "needs_selection": _needs_choice(job, assets)}


def _usual_seconds(conn, job: dict) -> int | None:
    """How long the last posts of the same kind (with or without a video) took, so the user knows what to expect."""
    video = str(bool((job["media_options"] or {}).get("video"))).lower()
    row = conn.execute(
        "SELECT COUNT(*) AS n, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY took) AS s FROM (SELECT EXTRACT(EPOCH FROM (gen_finished_at - gen_started_at)) AS took "
        "FROM content_jobs WHERE gen_state='done' AND status <> 'failed' AND gen_finished_at > gen_started_at AND media_options->>'video'=%s "
        "ORDER BY gen_finished_at DESC LIMIT 20) x", (video,)).fetchone()
    return int(row["s"]) if row["n"] >= 3 else None


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: int, user=Depends(require_user)):
    """Stops a post that waits in line or is being made. What is ready is kept as a draft, the credits of the rest come back."""
    job = get_job_or_404(job_id, user)
    if job["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the author can cancel this.")
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE content_jobs SET gen_state='cancelled', gen_finished_at=NOW(), updated_at=NOW(), status=CASE WHEN seo_title IS NOT NULL AND EXISTS "
            "(SELECT 1 FROM assets WHERE job_id=content_jobs.id AND provider <> 'upload') THEN 'draft' ELSE 'failed' END "
            "WHERE id=%s AND status='generating' RETURNING status", (job_id,)).fetchone()
        if not row:
            raise HTTPException(409, "This post is already finished.")
        conn.execute("UPDATE job_steps SET status='failed', finished_at=NOW(), output=%s WHERE job_id=%s AND status='running'",
                     (Jsonb({"error": "Stopped by you."}), job_id))
        audit(conn, user["id"], "job_cancelled", job_id)
    run_control.stop(job_id)
    settle(pool, job_id, failed=row["status"] == "failed")
    worker.WAKE_GEN.set()
    return {"ok": True, "status": row["status"]}


def _needs_choice(job: dict, assets: list) -> bool:
    """True while the user still has to pick what goes out (never picked by the app itself)."""
    return len(assets) > 1 and not set(job["selected_asset_ids"] or []) & {a["id"] for a in assets}


class SelectionIn(BaseModel):
    asset_ids: list[int]


@app.put("/api/jobs/{job_id}/selection")
def select_media(job_id: int, body: SelectionIn, user=Depends(require_user)):
    """The user clicked the picture(s) and/or the video to post. Exactly these are shown to the admin and posted."""
    job = get_job_or_404(job_id, user)
    if job["status"] not in ("draft", "rejected"):
        raise HTTPException(409, "The choice can be changed only before the post is sent to the admin.")
    want = list(dict.fromkeys(body.asset_ids))
    with pool.connection() as conn:
        have = {r["id"] for r in conn.execute("SELECT id FROM assets WHERE job_id=%s", (job_id,)).fetchall()}
        if any(i not in have for i in want):
            raise HTTPException(400, "That picture does not belong to this post.")
        conn.execute("UPDATE content_jobs SET selected_asset_ids=%s, updated_at=NOW() WHERE id=%s", (want, job_id))
        audit(conn, user["id"], "media_selected", job_id, {"assets": want})
    return {"ok": True, "selected_asset_ids": want}


def _when(raw: str) -> datetime:
    try:
        at = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "The date and time could not be read.")
    return _check_when(at)


def _check_when(at: datetime) -> datetime:
    if at.tzinfo is None:
        raise HTTPException(400, "The scheduled time must include a time zone.")
    if at < datetime.now(timezone.utc) + timedelta(seconds=30):
        raise HTTPException(400, "Choose a time in the future.")
    if at > datetime.now(timezone.utc) + timedelta(days=366):
        raise HTTPException(400, "Choose a date within one year.")
    return at


# ---------------- Manager approval and calendar actions ----------------
class ScheduleIn(BaseModel):
    scheduled_at: datetime
    platform: str


class RejectIn(BaseModel):
    reason: str = ""


@app.get("/api/approvals")
def approvals(user=Depends(require_manager)):
    """Everything waiting for approval from this admin's users (the super admin sees all), oldest first."""
    cond, params = accounts.users_scope(user)
    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT j.id, j.seo_title, left(j.instruction, 100) AS instruction, j.created_at, u.userfullname AS owner,
                   (SELECT a.id FROM assets a WHERE a.job_id = j.id AND a.kind = 'image'
                    ORDER BY a.id LIMIT 1) AS thumb,
                   EXISTS (SELECT 1 FROM assets a WHERE a.job_id = j.id AND a.kind = 'video') AS has_video
            FROM content_jobs j JOIN users u ON u.userid = j.owner_id
            WHERE j.status = 'pending_approval' AND """ + cond + """
            ORDER BY j.created_at
            """, params
        ).fetchall()


class DecisionIn(BaseModel):
    message: str = ""   # Approve: optional note for the user
    reason: str = ""    # Revoke: why (required)
    brand_ids: list[int] | None = None  # Approve: the business(es) the admin picked

@app.post("/api/jobs/{job_id}/approve")
def approve_job(job_id: int, body: DecisionIn | None = None,
                user=Depends(require_manager)):
    job = get_job_or_404(job_id, user)
    if job["status"] != "pending_approval":
        raise HTTPException(409, "Only content that is waiting for approval can be approved.")
    note = ((body.message or body.reason) if body else "").strip()[:500] or None
    code = post_code(job_id)
    if body and body.brand_ids:
        with pool.connection() as conn:
            brands.set_job_brands(conn, job_id, job["owner_id"], body.brand_ids, "admin")
    else:
        brands.refresh_auto(pool, job_id)
    with pool.connection() as conn:
        if brands.targets(conn, job_id)["needs_choice"]:
            raise HTTPException(409, "Choose which business this post is for, then approve.")
    later = job["scheduled_at"] and job["scheduled_at"] > datetime.now(timezone.utc)
    auto = get_ws()["automation"].get("auto_publish", True)
    text = f"POST ID: {code} is approved by Admin" + (
        f" and will be posted on {business._loc(job['scheduled_at']):%d-%m-%Y at %H:%M}" if later else
        "" if auto else ". Press Post now on Pending Actions to post it") + (f". Message from Admin: {note}" if note else "")
    with pool.connection() as conn:
        done = conn.execute(
            "UPDATE content_jobs SET status='approved', approved_by_admin=%s, approved_at=NOW(), decided_at=NOW(), pub_state=NULL, "
            "pub_after=NULL, rejection_reason=NULL, admin_note=%s, updated_at=NOW() WHERE id=%s AND status='pending_approval'",
            (admin_id_of(user), note, job_id)).rowcount
        if not done:
            raise HTTPException(409, "This post was already answered.")
        audit(conn, user["id"], "job_approved", job_id, {"message": note} if note else None)
        notify(conn, "user", job["owner_id"], "approved", "pending", job_id, text)
        if auto and not later:      # the posting queue does the rest; a planned post waits for its time (worker.py)
            worker.queue_publish(conn, job_id)
    worker.WAKE_PUB.set()
    return {"ok": True, "post_code": code, "scheduled_at": job["scheduled_at"].isoformat() if later else None}


@app.post("/api/jobs/{job_id}/reject")
def reject_job(job_id: int, body: DecisionIn, user=Depends(require_manager)):
    job = get_job_or_404(job_id, user)
    if job["status"] != "pending_approval":
        raise HTTPException(409, "Only content that is waiting for approval can be revoked.")
    reason = (body.reason or body.message).strip()[:500]
    if len(reason) < 3:
        raise HTTPException(400, "Please type a short reason so the user knows what to fix.")
    code = post_code(job_id)
    with pool.connection() as conn:
        conn.execute(
            "UPDATE content_jobs SET status='rejected', rejection_reason=%s, admin_note=%s, decided_at=NOW(), scheduled_at=NULL, "
            "scheduled_platform=NULL, updated_at=NOW() WHERE id=%s", (reason, reason, job_id))
        audit(conn, user["id"], "job_rejected", job_id, {"reason": reason})
        notify(conn, "user", job["owner_id"], "revoked", "pending", job_id,
               f"POST ID: {code} was revoked by Admin. Reason: {reason}")
    return {"ok": True, "post_code": code}


def _post_text(title, description, copy) -> str:
    """The words of a finished post, for the business check: title, description and every caption."""
    return "\n".join(str(x) for x in (title, description, *dict.fromkeys((copy or {}).values())) if x)


def post_types(images: int, video: bool) -> list[str]:
    """The post types that fit what the user selected."""
    if video:
        return ["post"] if images else ["reel", "short", "video"]
    return ["carousel"] if images > 1 else ["image"] if images else ["post"]


@app.post("/api/jobs/{job_id}/reel")
def pictures_to_reel(job_id: int, user=Depends(require_user)):
    """Turns the selected pictures into a vertical video with movement and music, so they can go out as a Reel or a Short."""
    job = get_job_or_404(job_id, user)
    if job["owner_id"] != user["id"] or job["status"] not in ("draft", "rejected"):
        raise HTTPException(409, "This can be done only with your own post, before it is sent to the admin.")
    if not media.ffmpeg_path():
        raise HTTPException(409, "ffmpeg is not installed on the server, so a video cannot be made.")
    with pool.connection() as conn:
        have = conn.execute("SELECT id, kind, storage_path, provider FROM assets WHERE job_id=%s ORDER BY id", (job_id,)).fetchall()
        about = conn.execute("SELECT content_type, COALESCE(seo_title, '') || ' ' || LEFT(COALESCE(user_prompt, ''), 300) AS topic "
                             "FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
    pics = [a for a in have if a["kind"] == "image"]
    chosen = [a for i in (job["selected_asset_ids"] or []) for a in pics if a["id"] == i] or (pics if len(pics) == 1 else [])
    if not chosen:
        raise HTTPException(409, "First click the pictures that go into the reel.")
    if sum(1 for a in have if a["provider"] == "pictures") >= 3:
        raise HTTPException(409, "You already made 3 reels from the pictures of this post. Pick one of them.")
    try:
        path, seconds = media.pictures_video([media_store.here(STORAGE_DIR / a["storage_path"]) for a in chosen[:5]], STORAGE_DIR / f"job_{job_id}",
                                             about["content_type"] or "", about["topic"])
    except Exception as e:
        print(f"[main] job {job_id} pictures to reel: {e!r}")
        raise HTTPException(500, "The reel could not be made from these pictures. Try again.")
    with pool.connection() as conn:
        aid = conn.execute("INSERT INTO assets (job_id, kind, storage_path, provider) VALUES (%s,'video',%s,'pictures') RETURNING id",
                           (job_id, str(path.relative_to(STORAGE_DIR)).replace("\\", "/"))).fetchone()["id"]
        conn.execute("UPDATE content_jobs SET selected_asset_ids=%s, updated_at=NOW() WHERE id=%s", ([aid], job_id))
        audit(conn, user["id"], "reel_from_pictures", job_id, {"pictures": len(chosen), "seconds": seconds})
    media_store.keep()
    return {"asset_id": aid, "seconds": seconds}


class SubmitIn(BaseModel):
    post_format: str = ""       # image | carousel | reel | short | video | post


@app.post("/api/jobs/{job_id}/submit")
def submit_job(job_id: int, body: SubmitIn | None = None, user=Depends(require_user)):
    """The user pressed OK: send a draft (or a revoked item) to the admin."""
    job = get_job_or_404(job_id, user)

    if job["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the author can send this for approval.")

    if job["status"] not in ("draft", "rejected"):
        raise HTTPException(409, "Only drafts and revoked items can be sent for approval.")

    # The finished post must still be for the user's own business (and sending must not be switched off)
    business.guard_generation(user, _post_text(job["seo_title"], job["description"], job["copy_by_platform"]), "auto", "submit")

    code = post_code(job_id)

    brands.refresh_auto(pool, job_id)

    with pool.connection() as conn:
        have = conn.execute("SELECT id, kind FROM assets WHERE job_id=%s", (job_id,)).fetchall()
        if _needs_choice(job, have):
            raise HTTPException(409, "First click the picture (or the video) you want to post, then send it.")
        picked = [a for a in have if a["id"] in (job["selected_asset_ids"] or [])] or have
        fits = post_types(sum(1 for a in picked if a["kind"] == "image"), any(a["kind"] == "video" for a in picked))
        fmt = (body.post_format if body else "") or (job["post_format"] if job["post_format"] in fits else "") or (fits[0] if len(fits) == 1 else "")
        if not fmt:
            raise HTTPException(409, "Choose how the video goes out: Reel, YouTube Short or Video.")
        if fmt not in fits:
            raise HTTPException(409, f"{media.FORMATS.get(fmt, 'This post type')} does not fit what you selected. "
                                     f"Choose {' or '.join(media.FORMATS[f] for f in fits)}, or change the selection.")
        daily.take_submit(conn, user["id"], user.get("admin_id"), job_id)
        sent = conn.execute(
            "UPDATE content_jobs SET status='pending_approval', submitted_at=NOW(), pub_state=NULL, pub_after=NULL, "
            "post_format=%s, rejection_reason=NULL, updated_at=NOW() WHERE id=%s AND status IN ('draft','rejected')",
            (fmt, job_id)
        ).rowcount
        if not sent:
            raise HTTPException(409, "This post was already sent.")

        audit(conn, user["id"], "job_submitted", job_id, {"post_type": media.FORMATS[fmt]})

        notify_admins(
            conn,
            "approval_request",
            "approvals",
            job_id,
            f"New content waiting for approval: POST ID {code} ({media.FORMATS[fmt]}) from {user['name']}"
        )

    return {"ok": True, "post_code": code}

@app.post("/api/jobs/{job_id}/publish")
def publish_now(job_id: int, user=Depends(current_user)):
    """Retry posting. Works only for content an admin has approved."""
    job = get_job_or_404(job_id, user)
    if job["status"] not in ("approved", "partly_failed"):
        raise HTTPException(409, "Only approved content can be posted.")
    business.guard_simple(user, "publish")
    with pool.connection() as conn:
        if job["scheduled_at"] and job["scheduled_at"] > datetime.now(timezone.utc):   # "Post now" instead of waiting
            conn.execute("UPDATE content_jobs SET scheduled_at=NOW() WHERE id=%s", (job_id,))
        worker.queue_publish(conn, job_id)
    worker.WAKE_PUB.set()
    return {"ok": True}

@app.get("/api/jobs/{job_id}/checks")
def ready_checks(job_id: int, user=Depends(current_user)):
    """What will happen on every connected account, before anything is sent, approved or posted."""
    get_job_or_404(job_id, user)
    with pool.connection() as conn:
        return {"checks": publisher.checks(conn, job_id)}


@app.get("/api/good-times")
def good_times(job_id: int = 0, day: str = "", user=Depends(require_user)):
    """The next free times that are good for this kind of post. Times that already have a post, and two hours around them, are left out."""
    kind = ""
    if job_id:
        kind = agent.kind_of(pool, get_job_or_404(job_id, user))
    now = worker.now_local()
    try:
        start = datetime.fromisoformat(day).replace(tzinfo=now.tzinfo) if day else now
    except ValueError:
        raise HTTPException(400, "The day must look like 2026-12-31.")
    with pool.connection() as conn:
        if not kind:
            row = conn.execute("SELECT b.business_type FROM users u JOIN admin_businesses b ON b.id=u.business_id WHERE u.userid=%s", (user["id"],)).fetchone()
            kind = row["business_type"] if row else ""
        taken = [r["scheduled_at"].astimezone(now.tzinfo) for r in conn.execute(
            "SELECT scheduled_at FROM content_jobs WHERE owner_id=%s AND id<>%s AND scheduled_at > NOW() - INTERVAL '3 hours' AND status IN "
            "('generating','draft','rejected','pending_approval','approved')", (user["id"], job_id)).fetchall()]
    return {"times": [t.isoformat() for t in craft.next_times(kind, taken, max(now, start))]}


CAN_PLAN = ("draft", "rejected", "pending_approval", "approved")


def _plan_job(conn, user: dict, job: dict, at: datetime, platform: str) -> None:
    if job["status"] not in CAN_PLAN:
        raise HTTPException(409, f"{post_code(job['id'])} is already posted or still being made, so it cannot be planned.")
    if platform != "all" and platform not in PLATFORMS:
        raise HTTPException(400, "Unknown platform.")
    n = conn.execute("UPDATE content_jobs SET scheduled_at=%s, scheduled_platform=%s, pub_state=NULL, pub_after=NULL, updated_at=NOW() "
                     "WHERE id=%s AND pub_state IS DISTINCT FROM 'running'", (at, platform, job["id"])).rowcount
    if not n:
        raise HTTPException(409, "This post is being posted right now.")
    audit(conn, user["id"], "job_scheduled", job["id"], {"at": at.isoformat(), "platform": platform})


@app.put("/api/jobs/{job_id}/schedule")
def schedule_job(job_id: int, body: ScheduleIn, user=Depends(current_user)):
    """Any post that is not out yet can get a date. It goes out at that time once the admin has approved it."""
    job = get_job_or_404(job_id, user)
    with pool.connection() as conn:
        _plan_job(conn, user, job, _check_when(body.scheduled_at), body.platform)
    return {"ok": True, "waiting_for_approval": job["status"] != "approved"}


@app.delete("/api/jobs/{job_id}/schedule")
def unschedule_job(job_id: int, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    if job["status"] not in CAN_PLAN:
        raise HTTPException(409, "This post is already out.")
    with pool.connection() as conn:
        conn.execute("UPDATE content_jobs SET scheduled_at=NULL, scheduled_platform=NULL, updated_at=NOW() WHERE id=%s", (job_id,))
        audit(conn, user["id"], "job_unscheduled", job_id)
    return {"ok": True}


class BulkScheduleIn(BaseModel):
    job_ids: list[int]
    first_at: datetime
    every_hours: int = 24
    platform: str = "all"


@app.post("/api/calendar/bulk")
def bulk_schedule(body: BulkScheduleIn, user=Depends(require_user)):
    """Bulk schedule: the first post at first_at, the next ones every_hours later each."""
    ids = list(dict.fromkeys(body.job_ids))
    if not 1 <= len(ids) <= 60:
        raise HTTPException(400, "Choose 1 to 60 posts.")
    if not 1 <= body.every_hours <= 24 * 14:
        raise HTTPException(400, "The time between posts must be 1 hour to 14 days.")
    jobs, at = [get_job_or_404(i, user) for i in ids], _check_when(body.first_at)
    with pool.connection() as conn:
        for i, job in enumerate(jobs):
            _plan_job(conn, user, job, at + timedelta(hours=body.every_hours * i), body.platform)
    return {"ok": True, "count": len(jobs)}


@app.post("/api/jobs/{job_id}/draft")
def move_to_draft(job_id: int, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    if job["status"] in ("generating", "publishing", "published"):
        raise HTTPException(409, "This item cannot be moved to draft right now.")
    with pool.connection() as conn:
        conn.execute(
            "UPDATE content_jobs SET status='draft', scheduled_at=NULL, scheduled_platform=NULL, pub_state=NULL, pub_after=NULL, "
            "approved_by=NULL, approved_at=NULL, updated_at=NOW() WHERE id=%s",
            (job_id,),
        )
        audit(conn, user["id"], "job_moved_to_draft", job_id)
    return {"ok": True}


@app.post("/api/jobs/{job_id}/duplicate")
def duplicate_job(job_id: int, user=Depends(require_user)):
    old = get_job_or_404(job_id, user)
    business.guard_simple(user, "generate")
    if old["status"] == "generating":
        raise HTTPException(409, "Wait for the agent to finish first.")
    with pool.connection() as conn:
        new = conn.execute(
            "INSERT INTO content_jobs (owner_id, instruction, brief, status, seo_title, description, hashtags, "
            "copy_by_platform, content_type, model_choice) "
            "SELECT %s::bigint, instruction, brief, 'draft', seo_title, description, hashtags, "
            "copy_by_platform, content_type, model_choice FROM content_jobs WHERE id=%s RETURNING id",
            (user["id"], job_id),
        ).fetchone()
        assets = conn.execute(
            "SELECT kind, storage_path, provider FROM assets WHERE job_id=%s ORDER BY id", (job_id,)
        ).fetchall()
        folder = STORAGE_DIR / f"job_{new['id']}"
        for a in assets:
            src = media_store.here(STORAGE_DIR / a["storage_path"])
            if not src:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            dst = folder / src.name
            shutil.copy2(src, dst)
            conn.execute(
                "INSERT INTO assets (job_id, kind, storage_path, provider) VALUES (%s,%s,%s,%s)",
                (new["id"], a["kind"], str(dst.relative_to(STORAGE_DIR)).replace("\\", "/"), a["provider"]),
            )
        audit(conn, user["id"], "job_duplicated", new["id"], {"from": job_id})
    media_store.keep()
    return {"id": new["id"]}

@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: int, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    if job["status"] == "publishing":
        raise HTTPException(409, "This post is going out right now. Wait a moment.")
    if job["status"] == "generating":
        with pool.connection() as conn:      # still waiting in line: it can be cancelled and the credits come back
            waiting = conn.execute("UPDATE content_jobs SET gen_state='done', status='failed' WHERE id=%s AND gen_state='queued' "
                                   "AND gen_attempts=0 RETURNING id", (job_id,)).fetchone()
            if not waiting:
                raise HTTPException(409, "The agent is still working on this. Press Cancel first.")
            daily.settle(conn, job_id, 0, 0, failed=True)
    root = STORAGE_DIR.resolve()
    with pool.connection() as conn:
        paths = [r["storage_path"] for r in conn.execute(
            "SELECT storage_path FROM assets WHERE job_id=%s", (job_id,)).fetchall()]
        audit(conn, user["id"], "job_deleted", None, {"job_id": job_id, "title": job["seo_title"],
                                                        "post": reports.snapshot(conn, job_id)})
        conn.execute("DELETE FROM content_jobs WHERE id=%s", (job_id,))  # steps, assets and posts go with it

    removed = 0
    for rel in paths:  # every file the database knew about
        p = (STORAGE_DIR / rel).resolve()
        if p.is_relative_to(root) and p.is_file():
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    for folder in (STORAGE_DIR / f"job_{job_id}", STORAGE_DIR / "uploads" / f"job_{job_id}"):
        if folder.is_dir():  # anything else left in this content's folders
            removed += sum(1 for f in folder.rglob("*") if f.is_file())
            shutil.rmtree(folder, ignore_errors=True)
    return {"ok": True, "files_removed": removed}
class JobEdit(BaseModel):
    seo_title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
    copy_by_platform: dict[str, str] | None = None


def _check_edit(user, job, title, desc, copy) -> None:
    """A post already sent to the admin is checked again when its words change. Drafts are checked when they are sent."""
    before = _post_text(job["seo_title"], job["description"], job["copy_by_platform"])
    after = _post_text(title, desc, copy)
    if job["owner_id"] == user["id"] and job["status"] not in ("draft", "rejected") and after != before:
        business.guard_generation(user, after, "auto", "edit")


EDITABLE_STATUSES = ("draft", "rejected", "pending_approval")


@app.patch("/api/jobs/{job_id}")
def edit_job(job_id: int, body: JobEdit, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    if job["owner_id"] != user["id"]:
        raise HTTPException(403, "Only the author can edit this content.")
    if job["status"] not in EDITABLE_STATUSES:
        raise HTTPException(409, "Only drafts, rejected items and items awaiting approval can be edited.")
    business.guard_simple(user, "generate")

    title, desc = job["seo_title"], job["description"]
    tags, copy = list(job["hashtags"] or []), dict(job["copy_by_platform"] or {})

    if body.seo_title is not None:
        title = body.seo_title.strip()
        if not 3 <= len(title) <= 200:
            raise HTTPException(400, "The title must be 3 to 200 characters.")
    if body.description is not None:
        desc = body.description.strip()
        if not 1 <= len(desc) <= 5000:
            raise HTTPException(400, "The description must be 1 to 5000 characters.")
    if body.hashtags is not None:
        tags = []
        for h in body.hashtags[:30]:
            h = "#" + "".join(ch for ch in h if ch.isalnum() or ch == "_")
            if len(h) > 1 and h not in tags:
                tags.append(h)
        if not tags:
            raise HTTPException(400, "Add at least one hashtag.")
    if body.copy_by_platform is not None:
        for p, text in body.copy_by_platform.items():
            if p not in PLATFORMS:
                raise HTTPException(400, f"Unknown platform: {p}.")
            text = text.strip()
            if len(text) > 3000:
                raise HTTPException(400, f"The {p} caption is too long (3000 characters maximum).")
            if p == "x" and len(text) > 280:
                raise HTTPException(400, "The X caption must be 280 characters or fewer.")
            copy[p] = text
    _check_edit(user, job, title, desc, copy)

    with pool.connection() as conn:
        conn.execute(
            "UPDATE content_jobs SET seo_title=%s, description=%s, hashtags=%s, copy_by_platform=%s, "
            "updated_at=NOW() WHERE id=%s",
            (title, desc, tags, Jsonb(copy), job_id),
        )
        audit(conn, user["id"], "job_edited", job_id)
    return {"ok": True}

# ---------------- Assets (images and videos) ----------------
@app.get("/api/assets/{asset_id}/file")
def asset_file(asset_id: int, download: int = 0, user=Depends(current_user)):
    with pool.connection() as conn:
        asset = conn.execute(
            "SELECT a.storage_path, a.kind, j.owner_id, u.adminid AS owner_admin FROM assets a "
            "JOIN content_jobs j ON j.id = a.job_id JOIN users u ON u.userid = j.owner_id WHERE a.id = %s",
            (asset_id,),
        ).fetchone()

    # same answer for "missing" and "not yours", so nobody can probe which IDs exist
    if not asset or not (asset["owner_id"] == user["id"] or is_super(user)
                         or (user["kind"] == "admin" and asset["owner_admin"] == admin_id_of(user))):
        raise HTTPException(404, "Not found.")

    path = media_store.here(STORAGE_DIR / asset["storage_path"])
    if not path:
        raise HTTPException(404, "Not found.")

    media = "video/mp4" if asset["kind"] == "video" else (mimetypes.guess_type(str(path))[0] or "image/jpeg")
    return FileResponse(path, media_type=media, filename=path.name if download else None)


# ---------------- Settings ----------------
LANG_OPTS = ["English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam", "Marathi", "Bengali", "Gujarati"]
TZ_OPTS = ["Asia/Kolkata", "UTC", "Asia/Dubai", "Asia/Singapore", "Europe/London",
           "America/New_York", "America/Los_Angeles", "Australia/Sydney"]
DATE_OPTS = ["MMM DD, YYYY", "DD/MM/YYYY", "YYYY-MM-DD"]
FONT_OPTS = ["Poppins", "Inter", "Montserrat", "Roboto", "Playfair Display"]
AUTO_KEYS = ["auto_publish", "ai_captions", "auto_reschedule", "suggestions"]
WS_DEFAULTS = {
    "workspace_name": "PAPACADEMY Social Media", "language": "English", "timezone": "Asia/Kolkata",
    "date_format": "MMM DD, YYYY", "brand_colors": ["#d946ef", "#7c3aed", "#3b82f6"], "brand_font": "Poppins",
    "automation": {"auto_publish": True, "ai_captions": True, "auto_reschedule": True, "suggestions": True},
    "logo": "",
}
USER_DEFAULTS = {"theme": "dark", "notifications": {"email": True, "in_app": True, "marketing": False}}


def get_ws() -> dict:
    with pool.connection() as conn:
        row = conn.execute("SELECT data FROM workspace_settings WHERE id = 1").fetchone()
    data = (row["data"] if row else None) or {}
    return {**WS_DEFAULTS, **data, "automation": {**WS_DEFAULTS["automation"], **(data.get("automation") or {})}}


def save_ws(data: dict, user_id: int):
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO workspace_settings (id, data, updated_by) VALUES (1,%s,%s) "
            "ON CONFLICT (id) DO UPDATE SET data=EXCLUDED.data, updated_by=EXCLUDED.updated_by, updated_at=NOW()",
            (Jsonb(data), user_id),
        )
        audit(conn, user_id, "workspace_updated", None)

def _settings_key(uid: int) -> tuple[str, int]:
    u, a, sa = split_actor(uid)
    return ("user", u) if u else (("admin", a) if a else ("superadmin", sa))


def _user_settings(conn, uid: int) -> dict:
    row = conn.execute("SELECT settings FROM account_settings WHERE account_kind=%s AND account_id=%s",
                       _settings_key(uid)).fetchone()
    return (row["settings"] if row else None) or {}


def _save_user_settings(conn, uid: int, data: dict):
    conn.execute("INSERT INTO account_settings (account_kind, account_id, settings) VALUES (%s,%s,%s) "
                 "ON CONFLICT (account_kind, account_id) DO UPDATE SET settings=EXCLUDED.settings, updated_at=NOW()",
                 (*_settings_key(uid), Jsonb(data)))
class WorkspaceIn(BaseModel):
    workspace_name: str | None = None
    language: str | None = None
    timezone: str | None = None
    date_format: str | None = None
    brand_colors: list[str] | None = None
    brand_font: str | None = None
    automation: dict[str, bool] | None = None


class MeIn(BaseModel):
    name: str | None = None
    theme: str | None = None
    notifications: dict[str, bool] | None = None


@app.get("/api/settings")
def read_settings(user=Depends(current_user)):
    with pool.connection() as conn:
        mine_raw = _user_settings(conn, user["id"])
    mine = {**USER_DEFAULTS, **mine_raw}
    mine["notifications"] = {**USER_DEFAULTS["notifications"], **(mine.get("notifications") or {})}
    ws = get_ws()
    return {
        "workspace": {k: v for k, v in ws.items() if k != "logo"},
        "has_logo": bool(ws.get("logo")),
        "me": {**public(user), "prefs": mine},
    }


@app.put("/api/settings/workspace")
def update_workspace(body: WorkspaceIn, user=Depends(require_manager)):
    cur = get_ws()
    if body.workspace_name is not None:
        name = body.workspace_name.strip()
        if not 2 <= len(name) <= 100:
            raise HTTPException(400, "Workspace name must be 2 to 100 characters.")
        cur["workspace_name"] = name
    for field, allowed in (("language", LANG_OPTS), ("timezone", TZ_OPTS), ("date_format", DATE_OPTS), ("brand_font", FONT_OPTS)):
        value = getattr(body, field)
        if value is not None:
            if value not in allowed:
                raise HTTPException(400, f"Unknown {field.replace('_', ' ')}.")
            cur[field] = value
    if body.brand_colors is not None:
        if len(body.brand_colors) > 6 or any(not re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in body.brand_colors):
            raise HTTPException(400, "Use up to 6 colours in #RRGGBB format.")
        cur["brand_colors"] = [c.lower() for c in body.brand_colors]
    if body.automation is not None:
        if any(k not in AUTO_KEYS for k in body.automation):
            raise HTTPException(400, "Unknown automation setting.")
        cur["automation"] = {**cur["automation"], **{k: bool(v) for k, v in body.automation.items()}}
    save_ws(cur, user["id"])
    return {"ok": True}


@app.put("/api/settings/me")
def update_me(body: MeIn, user=Depends(current_user)):
    with pool.connection() as conn:
        mine = {**USER_DEFAULTS, **_user_settings(conn, user["id"])}
        mine["notifications"] = {**USER_DEFAULTS["notifications"], **(mine.get("notifications") or {})}
        name = None
        if body.name is not None:
            name = body.name.strip()
            if not 2 <= len(name) <= 100:
                raise HTTPException(400, "Name must be 2 to 100 characters.")
        if body.theme is not None:
            if body.theme not in ("light", "dark", "system"):
                raise HTTPException(400, "Unknown theme.")
            mine["theme"] = body.theme
        if body.notifications is not None:
            if any(k not in USER_DEFAULTS["notifications"] for k in body.notifications):
                raise HTTPException(400, "Unknown notification setting.")
            mine["notifications"] = {**mine["notifications"], **{k: bool(v) for k, v in body.notifications.items()}}
        _save_user_settings(conn, user["id"], mine)
        if name:
            table, col, idcol = {"user": ("users", "userfullname", "userid"), "admin": ("admins", "adminfullname", "adminid"),
                                 "superadmin": ("superadmins", "superadminfullname", "superadminid")}[account_kind(user)]
            conn.execute(f"UPDATE {table} SET {col}=%s, updated_at=NOW() WHERE {idcol}=%s", (name, account_number(user)))
        if name:
            audit(conn, user["id"], "profile_updated", None)
    return {"ok": True}


# ---------------- Team ----------------
@app.get("/api/team")
def team(user=Depends(current_user)):
    """The people in your area: an admin sees his users, a user sees himself. New users are added in User Management."""
    with pool.connection() as conn:
        if user["kind"] == "admin":
            cond, params = accounts.users_scope(user)
            return conn.execute(
                "SELECT u.userid AS id, u.userfullname AS name, u.useremail AS email, 'user' AS role, u.plan, "
                f"u.status = 'active' AS is_active FROM users u WHERE {cond} ORDER BY u.created_at", params).fetchall()
        return conn.execute(
            "SELECT userid AS id, userfullname AS name, useremail AS email, 'user' AS role, plan, status = 'active' AS is_active "
            "FROM users WHERE userid=%s", (user["id"],)).fetchall()


# ---------------- Brand logo and profile photos ----------------
def _image_ok(data: bytes) -> bool:
    return data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff"


@app.post("/api/brand/logo")
async def upload_logo(file: UploadFile = File(...), user=Depends(require_manager)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise HTTPException(400, "Use a PNG or JPG image.")
    data = await file.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "The logo is larger than 5 MB.")
    if not _image_ok(data):
        raise HTTPException(400, "That file is not a real PNG or JPG image.")
    folder = STORAGE_DIR / "brand"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("logo.*"):
        old.unlink(missing_ok=True)
    (folder / f"logo{ext}").write_bytes(data)
    cur = get_ws()
    cur["logo"] = f"brand/logo{ext}"
    save_ws(cur, user["id"])
    with pool.connection() as conn:
        media_store.forget(conn, "brand/logo.")
    media_store.keep()
    return {"ok": True}


@app.get("/api/brand/logo")
def get_logo(user=Depends(current_user)):
    rel = get_ws().get("logo")
    if not rel:
        raise HTTPException(404, "No logo yet.")
    path = media_store.here(STORAGE_DIR / rel)
    if not path:
        raise HTTPException(404, "No logo yet.")
    return FileResponse(path, media_type="image/png" if path.suffix == ".png" else "image/jpeg",
                        headers={"Cache-Control": "no-cache"})


@app.post("/api/me/photo")
async def upload_photo(file: UploadFile = File(...), user=Depends(current_user)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise HTTPException(400, "Use a PNG or JPG image.")
    data = await file.read(3 * 1024 * 1024 + 1)
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(400, "The photo is larger than 3 MB.")
    if not _image_ok(data):
        raise HTTPException(400, "That file is not a real PNG or JPG image.")
    folder = STORAGE_DIR / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"user_{user['id']}.*"):
        old.unlink(missing_ok=True)
    (folder / f"user_{user['id']}{ext}").write_bytes(data)
    with pool.connection() as conn:
        s = _user_settings(conn, user["id"])
        s["photo"] = f"avatars/user_{user['id']}{ext}"
        _save_user_settings(conn, user["id"], s)
        media_store.forget(conn, f"avatars/user_{user['id']}.")
    media_store.keep()
    return {"ok": True}


def _photo_response(uid: int):
    with pool.connection() as conn:
        rel = _user_settings(conn, uid).get("photo")
    if not rel:
        raise HTTPException(404, "No photo.")
    path = media_store.here(STORAGE_DIR / rel)
    if not path:
        raise HTTPException(404, "No photo.")
    return FileResponse(path, media_type="image/png" if path.suffix == ".png" else "image/jpeg",
                        headers={"Cache-Control": "no-cache"})


@app.get("/api/me/photo")
def my_photo(user=Depends(current_user)):
    return _photo_response(user["id"])


@app.get("/api/users/{uid}/photo")
def user_photo(uid: int, user=Depends(current_user)):
    if uid != user["id"]:
        with pool.connection() as conn:
            if user["kind"] != "admin" or not accounts.can_manage_user(conn, user, uid):
                raise HTTPException(404, "No photo.")
    return _photo_response(uid)

# ---------------- Pending Actions (user) and Approval Workflows (admin) ----------------
@app.get("/api/pending-actions")
def pending_actions(user=Depends(require_user)):
    with pool.connection() as conn:
        jobs = conn.execute(
            """
            SELECT j.id, 'POST-' || (100000 + j.id) AS post_code, COALESCE(j.seo_title, left(j.instruction, 80)) AS title,
                   j.status, j.updated_at, j.approved_at, j.rejection_reason, j.admin_note, j.scheduled_at, j.pub_state, j.pub_after,
                    (SELECT string_agg(b.name, ', ' ORDER BY b.name) FROM brands b WHERE b.id = ANY(j.brand_ids)) AS business,
                   COALESCE((SELECT MAX(a.created_at) FROM audit_log a WHERE a.job_id = j.id
                             AND a.action IN ('job_submitted','job_resubmitted')), j.created_at) AS submitted_at
            FROM content_jobs j
            WHERE j.owner_id = %s AND j.status IN ('pending_approval','approved','rejected','publishing','published','partly_failed')
            ORDER BY j.updated_at DESC LIMIT 50
            """, (user["id"],)).fetchall()
        ids = [j["id"] for j in jobs]
        posts = conn.execute(
            "SELECT job_id, platform, status, error, account_name, brand_name, target FROM platform_posts "
            "WHERE job_id = ANY(%s) ORDER BY id", (ids,)
        ).fetchall() if ids else []
        have = conn.execute("SELECT COUNT(*) AS n FROM platform_connections WHERE user_id=%s", (user["id"],)).fetchone()["n"]
        today = worker.day_posts(conn, user["id"], business.today_local())
        credits = daily.mine(conn, user["id"], user.get("admin_id"))
    by_job: dict = {}
    for p in posts:
        by_job.setdefault(p["job_id"], []).append(p)
    count = lambda r: sum(1 for x in today if x["result"] == r)
    return {"mode": publish_mode(), "connected": have, "credits": credits, "mail_hour": worker.mail_hour(),
            "today": {"day": business.today_local().isoformat(), "total": len(today), "posted": count("posted"), "partly": count("partly"),
                      "failed": count("failed"), "posts": [{**x, "lines": [{"text": t, "ok": ok} for t, ok in x["lines"]]} for x in today]},
            "items": [{**j, "platforms": by_job.get(j["id"], [])} for j in jobs]}


@app.get("/api/admin/approvals")
def admin_approvals(status: str = "pending", user_id: int | None = None, date_from: str | None = None,
                    date_to: str | None = None, q: str | None = None, business_type: str | None = None,
                    business_id: int | None = None, platform: str | None = None, admin_id: int | None = None,
                    user=Depends(require_super)):
    groups = {"pending": ["pending_approval"],
              "approved": ["approved", "publishing", "published", "partly_failed"],
              "revoked": ["rejected"]}
    groups["all"] = groups["pending"] + groups["approved"] + groups["revoked"]
    if status not in groups:
        raise HTTPException(400, "Unknown status filter.")

    def day(s):
        if not s:
            return None
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(400, "Dates must look like 2026-11-30.")

    d1, d2 = day(date_from), day(date_to)       # whole days in India time
    params = {"st": groups[status], "uid": user_id, "df": business._bounds(d1)[0] if d1 else None,
              "dt": business._bounds(d2)[1] if d2 else None, "bt": business_type or None, "bid": business_id, "pf": platform or None,
              "adm": admin_id,
              "q": f"%{q.strip()}%" if q and q.strip() else None, "aid": admin_id_of(user)}
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM (
              SELECT j.id, 'POST-' || (100000 + j.id) AS post_code, COALESCE(j.seo_title, left(j.instruction, 80)) AS title,
                     j.status, j.owner_id, u.userfullname AS owner, u.useremail AS owner_email, j.rejection_reason, j.admin_note,
                     COALESCE((SELECT MAX(a.created_at) FROM audit_log a WHERE a.job_id = j.id
                               AND a.action IN ('job_submitted','job_resubmitted')), j.created_at) AS submitted_at,
                     (SELECT a.id FROM assets a WHERE a.job_id = j.id AND a.kind = 'image'
                      AND (j.selected_asset_ids = '{}' OR a.id = ANY(j.selected_asset_ids)) ORDER BY a.id LIMIT 1) AS thumb,
                     EXISTS (SELECT 1 FROM assets a WHERE a.job_id = j.id AND a.kind = 'video'
                      AND (j.selected_asset_ids = '{}' OR a.id = ANY(j.selected_asset_ids))) AS has_video,
                     j.scheduled_at, j.scheduled_platform, j.post_format, u.adminid AS admin_id, ad.adminfullname AS admin_name,
                     COALESCE((SELECT string_agg(b.name, ', ' ORDER BY b.name) FROM brands b WHERE b.id = ANY(j.brand_ids)), ub.name) AS business,
                     COALESCE((SELECT array_agg(DISTINCT b.category) FROM brands b WHERE b.id = ANY(j.brand_ids)), ARRAY[ub.business_type]) AS business_types,
                     COALESCE((SELECT string_agg(DISTINCT x.type_name, ', ') FROM brands b JOIN admin_businesses x ON x.id = b.business_id
                               WHERE b.id = ANY(j.brand_ids) AND x.business_type = 'other' AND x.type_name <> ''), ub.type_name) AS type_name
              FROM content_jobs j JOIN users u ON u.userid = j.owner_id LEFT JOIN admins ad ON ad.adminid = u.adminid
              LEFT JOIN admin_businesses ub ON ub.id = u.business_id
              WHERE j.status = ANY(%(st)s)
                AND (%(aid)s::bigint IS NULL OR u.adminid = %(aid)s::bigint)
                AND (%(adm)s::bigint IS NULL OR u.adminid = %(adm)s::bigint)
                AND (%(uid)s::bigint IS NULL OR j.owner_id = %(uid)s::bigint)
                AND (%(bid)s::bigint IS NULL OR u.business_id = %(bid)s::bigint OR EXISTS (SELECT 1 FROM brands b
                     WHERE b.id = ANY(j.brand_ids) AND b.business_id = %(bid)s::bigint))
                AND (%(pf)s::text IS NULL OR j.scheduled_platform = %(pf)s::text
                     OR EXISTS (SELECT 1 FROM platform_posts p WHERE p.job_id = j.id AND p.platform = %(pf)s::text AND p.status <> 'skipped')
                     OR (COALESCE(j.scheduled_platform, 'all') = 'all' AND EXISTS (SELECT 1 FROM platform_connections c
                         WHERE c.user_id = j.owner_id AND c.platform = %(pf)s::text)))
                AND (%(q)s::text IS NULL OR j.seo_title ILIKE %(q)s OR j.instruction ILIKE %(q)s)
            ) t
            WHERE (%(df)s::timestamptz IS NULL OR t.submitted_at >= %(df)s::timestamptz)
              AND (%(dt)s::timestamptz IS NULL OR t.submitted_at < %(dt)s::timestamptz)
              AND (%(bt)s::text IS NULL OR %(bt)s::text = ANY(t.business_types))
            ORDER BY t.submitted_at DESC LIMIT 200
            """, params).fetchall()
        c = conn.execute(
            "SELECT COALESCE(SUM((status = 'pending_approval')::int),0) AS pending, "
            "COALESCE(SUM((status IN ('approved','publishing','published','partly_failed'))::int),0) AS approved, "
            "COALESCE(SUM((status = 'rejected')::int),0) AS revoked FROM content_jobs j "
            "WHERE %(aid)s::bigint IS NULL OR j.owner_id IN (SELECT userid FROM users WHERE adminid = %(aid)s::bigint)",
            {"aid": admin_id_of(user)}).fetchone()
    items = [{**r, "post_type": media.FORMATS.get(r["post_format"] or "", ""), "business_label": ", ".join(business.label(t, r["type_name"]) for t in (r["business_types"] or []) if t)} for r in rows]
    return {"items": items, "counts": {k: int(v) for k, v in c.items()}}
# ---------------- Audit log ----------------
@app.get("/api/audit")
def audit_logs(user=Depends(require_manager)):
    aid = admin_id_of(user)
    with pool.connection() as conn:
        return conn.execute(
            "SELECT a.id, a.action, a.created_at, COALESCE(u.userfullname, ad.adminfullname, s.superadminfullname) AS actor, "
            "j.seo_title AS job_title, a.job_id "
            "FROM audit_log a LEFT JOIN users u ON u.userid = a.actor_id "
            "LEFT JOIN admins ad ON ad.adminid = a.actor_admin_id "
            "LEFT JOIN superadmins s ON s.superadminid = a.actor_superadmin_id "
            "LEFT JOIN content_jobs j ON j.id = a.job_id "
            "WHERE %(aid)s::bigint IS NULL OR a.admin_id = %(aid)s::bigint ORDER BY a.created_at DESC LIMIT 30",
            {"aid": aid}).fetchall()


TAB_HREF = {
    "user": {"pending": "/app/pending", "support": "/app/support", "plan": "/app/dashboard",
             "announcement": "/app/dashboard", "integrations": "/app/integrations", "business": "/app/integrations"},
    "admin": {"approvals": "/admin/approvals", "support": "/admin/support", "users": "/admin/users",
              "moderation": "/admin/moderation", "usage": "/admin/usage", "billing": "/admin/plans",
              "permissions": "/super/permissions", "access": "/admin/dashboard", "business": "/admin/users"},
    "superadmin": {"services": "/admin/ai-models", "permissions": "/super/permissions", "access": "/super/permissions", "users": "/super/users",
                   "admins": "/super/admins", "support": "/admin/support", "approvals": "/admin/approvals",
                   "business": "/super/business"},
}


def _recipient(user: dict):
    uid, aid, sid = split_actor(user["id"])
    return ("user", uid) if uid else (("admin", aid) if aid else ("superadmin", sid))


@app.get("/api/notifications")
def notifications(user=Depends(current_user)):
    kind, rid = _recipient(user)
    with pool.connection() as conn:
        if (_user_settings(conn, user["id"]).get("notifications") or {}).get("in_app") is False:
            return {"items": [], "unread": 0, "by_tab": {}, "muted": True}
        rows = conn.execute(
            "SELECT id, kind, tab, text, created_at, read_at FROM notifications "
            "WHERE recipient_kind=%s AND recipient_id=%s ORDER BY created_at DESC LIMIT 20", (kind, rid)).fetchall()
        tabs = conn.execute(
            "SELECT tab, COUNT(*) AS n FROM notifications WHERE recipient_kind=%s AND recipient_id=%s "
            "AND read_at IS NULL GROUP BY tab", (kind, rid)).fetchall()
    home = {"admin": "/admin/dashboard", "superadmin": "/super/dashboard"}.get(kind, "/app/dashboard")
    items = [{"id": r["id"], "kind": r["kind"], "tab": r["tab"], "text": r["text"], "at": r["created_at"].isoformat(),
              "read": r["read_at"] is not None, "href": TAB_HREF[kind].get(r["tab"], home)} for r in rows]
    by_tab = {t["tab"]: t["n"] for t in tabs}
    return {"items": items, "unread": sum(by_tab.values()), "by_tab": by_tab, "muted": False}


@app.post("/api/notifications/read")
def notifications_read(body: dict, user=Depends(current_user)):
    """Marks notifications as read: one (id), one tab (tab), or everything."""
    kind, rid = _recipient(user)
    base = "UPDATE notifications SET read_at = NOW() WHERE recipient_kind=%s AND recipient_id=%s AND read_at IS NULL"
    with pool.connection() as conn:
        if body.get("id") is not None:
            conn.execute(base + " AND id=%s", (kind, rid, int(body["id"])))
        elif body.get("tab"):
            conn.execute(base + " AND tab=%s", (kind, rid, str(body["tab"])))
        else:
            conn.execute(base, (kind, rid))
    return {"ok": True}

# ---------------- Super admin overview ----------------
def _month_bounds(month: str | None):
    now = datetime.now(timezone.utc)
    try:
        y, m = (int(p) for p in month.split("-")) if month else (now.year, now.month)
        start = datetime(y, m, 1, tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, "Month must look like 2026-11.")
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    prev = datetime(y - (m == 1), 12 if m == 1 else m - 1, 1, tzinfo=timezone.utc)
    return start, end, prev


def _pct(cur: int, prev: int):
    return None if not prev else round((cur - prev) / prev * 100, 1)


@app.get("/api/admin/overview")
def admin_overview(month: str | None = None, user=Depends(require_super)):
    """Admin Dashboard. An admin sees only his own users and their posts; the super admin sees everything."""
    start, end, prev = _month_bounds(month)
    days = (end - start).days
    aid = admin_id_of(user)
    mine = "(SELECT userid FROM users WHERE adminid = %(aid)s)"
    where = {   # the rows this person may count, per table
        "users": "TRUE" if aid is None else "adminid = %(aid)s",
        "content_jobs": "TRUE" if aid is None else f"owner_id IN {mine}",
        "assets": "TRUE" if aid is None else f"job_id IN (SELECT id FROM content_jobs WHERE owner_id IN {mine})",
        "job_steps": "TRUE" if aid is None else f"job_id IN (SELECT id FROM content_jobs WHERE owner_id IN {mine})",
        "payments": "TRUE" if aid is None else f"user_id IN {mine}",
    }
    t0 = time.perf_counter()
    with pool.connection() as conn:
        conn.execute("SELECT 1").fetchone()
        db_ms = round((time.perf_counter() - t0) * 1000)

        def n(q: str, a: dict | None = None):
            return conn.execute(q, {"aid": aid, **(a or {})}).fetchone()["n"]

        def between(table: str, a, b):
            return n(f"SELECT COUNT(*) AS n FROM {table} WHERE {where[table]} AND created_at >= %(a)s AND created_at < %(b)s",
                     {"a": a, "b": b})

        def daily(table: str):
            rows = conn.execute(
                f"SELECT EXTRACT(DAY FROM created_at AT TIME ZONE 'UTC')::int AS d, COUNT(*) AS n FROM {table} "
                f"WHERE {where[table]} AND created_at >= %(a)s AND created_at < %(b)s GROUP BY 1",
                {"aid": aid, "a": start, "b": end}).fetchall()
            out = [0] * days
            for r in rows:
                out[r["d"] - 1] = r["n"]
            return out

        def paid(a, b):
            return float(n(f"SELECT COALESCE(SUM(amount),0) AS n FROM payments WHERE {where['payments']} AND status='paid' "
                           "AND created_at >= %(a)s AND created_at < %(b)s", {"a": a, "b": b}))

        W, J, A = where["users"], where["content_jobs"], where["assets"]
        data = {
            "month": start.strftime("%Y-%m"),
            "days": days,
            "kpi": {
                "total_users": n(f"SELECT COUNT(*) AS n FROM users WHERE {W}"),
                "users_delta": _pct(between("users", start, end), between("users", prev, start)),
                "active_subs": n(f"SELECT COUNT(*) AS n FROM users WHERE {W} AND status='active' AND plan <> 'Free Plan'"),
                "revenue": paid(start, end),
                "revenue_prev": paid(prev, start),
                "runs": n(f"SELECT COUNT(*) AS n FROM content_jobs WHERE {J}"),
                "runs_delta": _pct(between("content_jobs", start, end), between("content_jobs", prev, start)),
                "content": n(f"SELECT COUNT(*) AS n FROM assets WHERE {A}"),
                "content_delta": _pct(between("assets", start, end), between("assets", prev, start)),
            },
            "series": {"users": daily("users"), "content": daily("content_jobs"), "steps": daily("job_steps")},
            "plans": conn.execute(f"SELECT plan, COUNT(*) AS n FROM users WHERE {W} GROUP BY plan ORDER BY n DESC",
                                  {"aid": aid}).fetchall(),
            "recent_users": conn.execute(
                "SELECT userid AS id, userfullname AS name, useremail AS email, plan, 'user' AS role, "
                f"status = 'active' AS is_active, created_at FROM users WHERE {W} ORDER BY created_at DESC LIMIT 5",
                {"aid": aid}).fetchall(),
            "activity": conn.execute(
                "SELECT a.id, a.action, a.created_at, COALESCE(u.userfullname, ad.adminfullname, s.superadminfullname) AS actor "
                "FROM audit_log a LEFT JOIN users u ON u.userid = a.actor_id "
                "LEFT JOIN admins ad ON ad.adminid = a.actor_admin_id "
                "LEFT JOIN superadmins s ON s.superadminid = a.actor_superadmin_id "
                "WHERE %(aid)s::bigint IS NULL OR a.admin_id = %(aid)s::bigint ORDER BY a.created_at DESC LIMIT 8",
                {"aid": aid}).fetchall(),
            "top": {
                "images": n(f"SELECT COUNT(*) AS n FROM assets WHERE {A} AND kind='image'"),
                "videos": n(f"SELECT COUNT(*) AS n FROM assets WHERE {A} AND kind='video'"),
                "posts": n(f"SELECT COUNT(*) AS n FROM content_jobs WHERE {J} AND seo_title IS NOT NULL"),
                "carousels": n(
                    "SELECT COUNT(*) AS n FROM (SELECT j.id FROM content_jobs j JOIN assets a ON a.job_id=j.id AND a.kind='image' "
                    f"WHERE j.{J.replace('owner_id', 'owner_id', 1)} GROUP BY j.id HAVING COUNT(*) >= 4 AND NOT EXISTS "
                    "(SELECT 1 FROM assets v WHERE v.job_id=j.id AND v.kind='video')) t" if aid is not None else
                    "SELECT COUNT(*) AS n FROM (SELECT j.id FROM content_jobs j JOIN assets a ON a.job_id=j.id AND a.kind='image' "
                    "GROUP BY j.id HAVING COUNT(*) >= 4 AND NOT EXISTS "
                    "(SELECT 1 FROM assets v WHERE v.job_id=j.id AND v.kind='video')) t"),
                "reels": n(f"SELECT COUNT(DISTINCT job_id) AS n FROM job_steps WHERE {where['job_steps']} AND tool_name='plan_content' "
                           "AND status='done' AND output->>'aspect_ratio'='9:16'"),
            },
        }

    data["health"] = health_items(db_ms)
    data["uptime_seconds"] = int(time.time() - START_TIME)
    data["db_ms"] = db_ms
    return data


def health_items(db_ms: int | None = None):
    """Platform Health box (dashboard) and System Settings > System Status."""
    if db_ms is None:
        t0 = time.perf_counter()
        with pool.connection() as conn:
            conn.execute("SELECT 1").fetchone()
        db_ms = round((time.perf_counter() - t0) * 1000)
    models = model_options()
    cf_ok = bool(os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN"))
    video_ok = bool(os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg"))
    storage_ok = STORAGE_DIR.exists() and os.access(STORAGE_DIR, os.W_OK)
    return [
        {"name": "Application Services", "ok": True, "note": "Running"},
        {"name": "AI Model Services", "ok": bool(models), "note": f"{len(models)} model(s) ready" if models else "No model key in .env"},
        {"name": "Media Generation", "ok": cf_ok and video_ok, "note": "Image and video tools ready" if cf_ok and video_ok else "A key or tool is missing"},
        {"name": "Storage", "ok": storage_ok, "note": "Writable" if storage_ok else "Storage folder is not writable"},
        {"name": "Database", "ok": True, "note": f"{db_ms} ms"},
    ]


# ---------------- Edit and clean up content ----------------
def _missing_jobs(conn, ids: list) -> set:
    """Ids of jobs with at least one image or video that is neither in the database nor in the storage folder."""
    if not ids:
        return set()
    rows = conn.execute("SELECT job_id, storage_path FROM assets WHERE job_id = ANY(%s)", (ids,)).fetchall()
    gone = media_store.missing([p["storage_path"] for p in rows])
    return {p["job_id"] for p in rows if p["storage_path"] in gone}


class JobEdit(BaseModel):
    seo_title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
    copy_by_platform: dict[str, str] | None = None


@app.put("/api/jobs/{job_id}")
def save_job_text(job_id: int, body: JobEdit, user=Depends(current_user)):
    job = get_job_or_404(job_id, user)
    if job["status"] in ("generating", "publishing", "published"):
        raise HTTPException(409, "This item cannot be edited right now.")
    title, desc, tags = job["seo_title"], job["description"], job["hashtags"]
    copy = dict(job["copy_by_platform"] or {})
    if body.seo_title is not None:
        title = body.seo_title.strip()
        if not 5 <= len(title) <= 200:
            raise HTTPException(400, "The title must be 5 to 200 characters.")
    if body.description is not None:
        desc = body.description.strip()
        if not 10 <= len(desc) <= 3000:
            raise HTTPException(400, "The description must be 10 to 3000 characters.")
    if body.hashtags is not None:
        tags = []
        for t in body.hashtags:
            t = "#" + "".join(ch for ch in t if ch.isalnum() or ch == "_")
            if len(t) > 2 and t not in tags:
                tags.append(t)
        if not 1 <= len(tags) <= 15:
            raise HTTPException(400, "Use 1 to 15 valid hashtags.")
    if body.copy_by_platform is not None:
        for p, text in body.copy_by_platform.items():
            if p not in PLATFORMS:
                raise HTTPException(400, "Unknown platform.")
            text = text.strip()
            if len(text) > 3000 or (p == "x" and len(text) > 280):
                raise HTTPException(400, f"The {p} caption is too long." + (" X allows 280 characters." if p == "x" else ""))
            copy[p] = text
    _check_edit(user, job, title, desc, copy)
    resend = job["status"] == "approved"   # changed text must be approved again
    with pool.connection() as conn:
        conn.execute(
            "UPDATE content_jobs SET seo_title=%s, description=%s, hashtags=%s, copy_by_platform=%s, updated_at=NOW() WHERE id=%s",
            (title, desc, tags, Jsonb(copy), job_id),
        )
        if resend:
            conn.execute(
                "UPDATE content_jobs SET status='pending_approval', pub_state=NULL, pub_after=NULL, "
                "approved_by=NULL, approved_at=NULL WHERE id=%s", (job_id,),
            )
        audit(conn, user["id"], "job_edited", job_id, {"sent_back": resend})
    return {"ok": True, "sent_back_for_approval": resend}


@app.post("/api/jobs/cleanup-missing")
def cleanup_missing(user=Depends(current_user)):
    """Delete this user's items whose image or video files are gone from the database and the storage folder."""
    with pool.connection() as conn:
        ids = [r["id"] for r in conn.execute(
            "SELECT id FROM content_jobs WHERE owner_id=%s AND status <> 'generating'", (user["id"],)).fetchall()]
        bad = sorted(_missing_jobs(conn, ids))
        for jid in bad:
            kept = reports.snapshot(conn, jid)
            audit(conn, user["id"], "job_deleted", None, {"job_id": jid, "title": kept.get("title"), "why": "Its files were missing", "post": kept})
        if bad:
            conn.execute("DELETE FROM content_jobs WHERE id = ANY(%s)", (bad,))
            audit(conn, user["id"], "jobs_cleaned_up", None, {"count": len(bad)})
    for jid in bad:
        shutil.rmtree(STORAGE_DIR / f"job_{jid}", ignore_errors=True)
        shutil.rmtree(STORAGE_DIR / "uploads" / f"job_{jid}", ignore_errors=True)
    return {"removed": len(bad)}


# ---------------- Real social sign-in (OAuth) and public media links for Instagram ----------------
app.include_router(build_router(pool, require_user, audit))
app.include_router(brands.build_router(pool, require_user, current_user, audit, publish_mode, oauth_ready, PLATFORMS))

# ---------------- New screens: user dashboard, forgot password, support, admin pages (User Management .. Support) ----------------
app.include_router(user_api.build_router(pool, current_user, require_user, audit, notify, notify_admins, check_password))
app.include_router(admin_api.build_router(pool, require_super, audit, notify, notify_admins, check_password,
                                          server_integrations, health_items))

# ---------------- Super Admin portal, tab permissions, OTP password reset, Google sign-in, portal switch ----------------
app.include_router(super_api.build_router(pool, current_user, audit, notify, check_password, EMAIL_RE))
app.include_router(auth_extra.build_router(pool, current_user, set_login_cookie, audit, notify_admins, check_password, DUMMY_HASH))

# ---------------- Viral Content tab: top 10 viral ideas for a post (viral.py) ----------------
app.include_router(viral.build_router(pool, require_user, audit))
app.include_router(business.build_router(pool, current_user, audit))

# ---------------- Daily limits, Excel reports, post ideas ----------------
app.include_router(daily.build_router(pool, current_user, audit))
app.include_router(reports.build_router(pool, current_user, audit))
app.include_router(planner.build_router(pool, require_user, audit))
app.include_router(soundbank.build_router(require_user))
