
"""Forgot password with a 6-digit code (OTP), "Continue with Google", and switching between portals.

OTP:     /api/auth/otp/send   -> emails a 6-digit code (valid 10 minutes, 5 tries)
         /api/auth/otp/verify -> a correct code gives a short reset ticket (15 minutes)
         /api/auth/reset-password (user_api.py) -> the ticket sets the new password
Google:  /api/auth/google/start -> Google's account chooser -> /api/auth/google/callback
         Needs GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env (see the guide).
         We never see the Google password: Google tells us the person's name and verified email.
Switch:  /api/auth/switch -> the same person (same email) moves between the User and Admin portals,
         after typing the password of the account they move to.
"""
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

import bcrypt
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from accounts import internal_id
from settings_mail import email_otp, email_welcome, get_system, send_mail, smtp_ready

OTP_MINUTES = 10
TICKET_MINUTES = 15
STATE_COOKIE = "sf_gstate"
_HITS: dict[str, list[float]] = defaultdict(list)


class OtpSendIn(BaseModel):
    email: str


class OtpVerifyIn(BaseModel):
    email: str
    code: str


class SwitchIn(BaseModel):
    to: str          # "user" or "admin"
    password: str


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _limited(key: str, limit: int, seconds: int) -> bool:
    now = time.time()
    _HITS[key] = [t for t in _HITS[key] if now - t < seconds]
    if len(_HITS[key]) >= limit:
        return True
    _HITS[key].append(now)
    return False


def frontend_base(pool) -> str:
    try:
        url = get_system(pool)["general"].get("platform_url")
    except Exception:
        url = None
    return (os.environ.get("FRONTEND_URL") or url or "http://localhost:3000").rstrip("/")


def google_ready() -> bool:
    return bool(os.environ.get("GOOGLE_CLIENT_ID", "").strip() and os.environ.get("GOOGLE_CLIENT_SECRET", "").strip())


def _post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read().decode())


def _get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read().decode())


def google_profile(code: str, redirect_uri: str) -> dict:
    """Swaps Google's one-time code for the person's profile: sub, email, email_verified, name, picture."""
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "code": code, "client_id": os.environ["GOOGLE_CLIENT_ID"].strip(),
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"].strip(),
        "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    return _get_json("https://openidconnect.googleapis.com/v1/userinfo", tok["access_token"])


def build_router(pool, current_user, set_login_cookie, audit, notify_admins, check_password, dummy_hash) -> APIRouter:
    r = APIRouter()

    def redirect_uri() -> str:
        return os.environ.get("GOOGLE_REDIRECT_URI", "").strip() or f"{frontend_base(pool)}/api/auth/google/callback"

    # ---------------- Forgot password: 6-digit code ----------------
    @r.post("/api/auth/otp/send")
    def otp_send(body: OtpSendIn, request: Request):
        email = body.email.strip().lower()
        ip = request.client.host if request.client else "unknown"
        if _limited(f"otp-ip:{ip}", 10, 900):
            raise HTTPException(429, "Too many requests. Please wait a few minutes and try again.")
        if not email or len(email) > 255 or "@" not in email:
            raise HTTPException(400, "Enter a valid email address.")
        with pool.connection() as conn:
            name = None
            u = conn.execute("SELECT userfullname AS name FROM users WHERE useremail=%s AND status <> 'inactive'",
                             (email,)).fetchone()
            a = conn.execute("SELECT adminfullname AS name FROM admins WHERE adminemail=%s AND is_active", (email,)).fetchone() \
                or conn.execute("SELECT superadminfullname AS name FROM superadmins WHERE superadminemail=%s AND is_active",
                                (email,)).fetchone()
            if u or a:
                name = (u or a)["name"]
                recent = conn.execute("SELECT COUNT(*) AS n FROM password_otps WHERE email=%s "
                                      "AND created_at > NOW() - INTERVAL '15 minutes'", (email,)).fetchone()["n"]
                last = conn.execute("SELECT created_at FROM password_otps WHERE email=%s ORDER BY created_at DESC LIMIT 1",
                                    (email,)).fetchone()
                if recent >= 5:
                    raise_later = "Too many codes were sent. Please wait 15 minutes and try again."
                elif last and (time.time() - last["created_at"].timestamp()) < 30:
                    raise_later = "Please wait 30 seconds before asking for a new code."
                else:
                    raise_later = None
                if not raise_later:
                    code = f"{secrets.randbelow(1_000_000):06d}"
                    conn.execute("UPDATE password_otps SET used_at=NOW() WHERE email=%s AND used_at IS NULL", (email,))
                    conn.execute("INSERT INTO password_otps (email, code_hash, expires_at, ip) "
                                 "VALUES (%s,%s,NOW() + make_interval(mins => %s),%s)",
                                 (email, _sha(f"{email}:{code}"), OTP_MINUTES, ip))
            else:
                raise_later = None
        if (u or a) and raise_later:
            raise HTTPException(429, raise_later)
        if u or a:
            subject, text, html = email_otp(name, code, OTP_MINUTES)
            sent, err = send_mail(pool, email, subject, text, html)
            if not sent:
                # Email is not set up yet: the code is printed only in the backend terminal (never sent to the browser)
                print(f"[forgot password] email not sent ({err}). Code for {email}: {code}")
        # The same answer whether or not the email has an account, so nobody can test which emails exist
        return {"ok": True, "minutes": OTP_MINUTES, "email_ready": smtp_ready(pool)}

    @r.post("/api/auth/otp/verify")
    def otp_verify(body: OtpVerifyIn, request: Request):
        email = body.email.strip().lower()
        code = "".join(ch for ch in body.code if ch.isdigit())
        ip = request.client.host if request.client else "unknown"
        if _limited(f"otp-verify:{ip}", 30, 900):
            raise HTTPException(429, "Too many tries. Please wait a few minutes.")
        if len(code) != 6:
            raise HTTPException(400, "Enter the 6-digit code from the email.")
        with pool.connection() as conn:
            row = conn.execute("SELECT id, code_hash, attempts FROM password_otps WHERE email=%s AND used_at IS NULL "
                               "AND expires_at > NOW() ORDER BY created_at DESC LIMIT 1", (email,)).fetchone()
            result, token = "expired", None
            if row and row["attempts"] >= 5:
                result = "locked"
            elif row and hmac.compare_digest(row["code_hash"], _sha(f"{email}:{code}")):
                conn.execute("UPDATE password_otps SET used_at=NOW() WHERE id=%s", (row["id"],))
                token = secrets.token_urlsafe(32)
                conn.execute("INSERT INTO password_resets (token_hash, account_kind, account_id, email, expires_at) "
                             "VALUES (%s,'email',0,%s,NOW() + make_interval(mins => %s))", (_sha(token), email, TICKET_MINUTES))
                result = "ok"
            elif row:
                conn.execute("UPDATE password_otps SET attempts=attempts+1 WHERE id=%s", (row["id"],))
                left = 4 - row["attempts"]
                result = f"wrong:{left}"
        if result == "ok":
            return {"token": token, "minutes": TICKET_MINUTES}
        if result == "locked":
            raise HTTPException(429, "Too many wrong codes. Ask for a new code.")
        if result.startswith("wrong"):
            left = int(result.split(":")[1])
            raise HTTPException(400, "Wrong code. " + (f"{left} tries left." if left > 0 else "Ask for a new code."))
        raise HTTPException(400, "This code has expired. Ask for a new code.")

    # ---------------- Continue with Google ----------------
    @r.get("/api/auth/google/status")
    def google_status():
        # Open http://localhost:8000/api/auth/google/status to see the exact address to paste into Google Cloud.
        return {"ready": google_ready(), "redirect_uri": redirect_uri(),
                "paste_this_in_google_cloud": "Authorized redirect URIs -> " + redirect_uri()}

    @r.get("/api/auth/google/start")
    def google_start():
        if not google_ready():
            return RedirectResponse("/login?google=notset", status_code=302)
        state = secrets.token_urlsafe(24)
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": os.environ["GOOGLE_CLIENT_ID"].strip(), "redirect_uri": redirect_uri(),
            "response_type": "code", "scope": "openid email profile", "state": state,
            "prompt": "select_account", "access_type": "online"})
        print(f"[google sign-in] redirect_uri sent to Google: {redirect_uri()}  (must be listed in Google Cloud > Credentials)")
        res = RedirectResponse(url, status_code=302)
        res.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax", secure=False)
        return res

    @r.get("/api/auth/google/callback")
    def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
        def back(query: str):
            res = RedirectResponse(f"/login?{query}", status_code=302)
            res.delete_cookie(STATE_COOKIE)
            return res

        if error:
            return back("google=cancelled")
        saved = request.cookies.get(STATE_COOKIE, "")
        if not (code and state and saved and hmac.compare_digest(saved, state)):
            return back("google=failed")
        if not google_ready():
            return back("google=notset")
        try:
            prof = google_profile(code, redirect_uri())
        except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as e:
            print(f"[google sign-in] could not read the Google profile: {type(e).__name__}")
            return back("google=failed")
        email = str(prof.get("email") or "").strip().lower()
        sub = str(prof.get("sub") or "")
        if not (email and sub and prof.get("email_verified") in (True, "true")):
            return back("google=unverified")
        name = (str(prof.get("name") or "").strip() or email.split("@")[0])[:100]
        picture = str(prof.get("picture") or "")[:1000]

        rules = get_system(pool)
        created = pending = False

        # 1) Is this email the Super Admin or an Admin? Then open THEIR portal and never create a user row.
        with pool.connection() as conn:
            staff = conn.execute("SELECT superadminid AS id, is_active, 'superadmin' AS kind FROM superadmins "
                                 "WHERE superadminemail=%s", (email,)).fetchone() \
                or conn.execute("SELECT adminid AS id, is_active, 'admin' AS kind FROM admins WHERE adminemail=%s",
                                (email,)).fetchone()
            if staff and staff["is_active"]:
                if staff["kind"] == "admin":
                    conn.execute("UPDATE admins SET last_login_at=NOW() WHERE adminid=%s", (staff["id"],))
                else:
                    conn.execute("UPDATE superadmins SET last_login_at=NOW() WHERE superadminid=%s", (staff["id"],))
                audit(conn, internal_id(staff["kind"], staff["id"]), f"{staff['kind']}_login", detail={"provider": "google"})
        if staff:
            if not staff["is_active"]:
                return back("google=inactive")
            home = "/super/dashboard" if staff["kind"] == "superadmin" else "/admin/dashboard"
            res = RedirectResponse(home, status_code=302)
            res.delete_cookie(STATE_COOKIE)
            set_login_cookie(res, staff["kind"], staff["id"], True)
            return res

        # 2) A user: sign in to the existing account (made by an admin), or register a new one if sign-up is open.
        with pool.connection() as conn:
            ident = conn.execute("SELECT user_id FROM user_identities WHERE provider='google' AND provider_sub=%s",
                                 (sub,)).fetchone()
            user = None
            if ident:
                user = conn.execute("SELECT userid, status FROM users WHERE userid=%s", (ident["user_id"],)).fetchone()
            if not user:
                user = conn.execute("SELECT userid, status FROM users WHERE useremail=%s", (email,)).fetchone()
            if not user and rules["users"].get("allow_signup", True):
                pending = bool(rules["users"].get("require_approval"))
                # A random password nobody knows. The person can set one later with "Forgot password".
                pw_hash = bcrypt.hashpw(secrets.token_urlsafe(24).encode(), bcrypt.gensalt()).decode()
                try:
                    user = conn.execute(
                        "INSERT INTO users (userfullname, useremail, userpasswordhash, status) VALUES (%s,%s,%s,%s) "
                        "RETURNING userid, status", (name, email, pw_hash, "pending" if pending else "active")).fetchone()
                    created = True
                    audit(conn, user["userid"], "user_signup", detail={"provider": "google", "pending": pending})
                    notify_admins(conn, "signup", "users", None,
                                  f"{name} signed up with Google" + (" and is waiting for approval" if pending else ""),
                                  user_id=user["userid"])
                except psycopg.errors.UniqueViolation:
                    user = None
            if user:
                conn.execute(
                    "INSERT INTO user_identities (user_id, provider, provider_sub, email, avatar_url, last_login_at) "
                    "VALUES (%s,'google',%s,%s,%s,NOW()) ON CONFLICT (provider, provider_sub) "
                    "DO UPDATE SET email=EXCLUDED.email, avatar_url=EXCLUDED.avatar_url, last_login_at=NOW()",
                    (user["userid"], sub, email, picture))
        if not user:
            return back("google=closed")
        if created:
            email_welcome(pool, "user", name, email, user["userid"])
        if user["status"] == "pending":
            return back("pending=1")
        if user["status"] == "suspended":
            return back("google=suspended")
        if user["status"] != "active":
            return back("google=inactive")
        if rules["advanced"].get("maintenance_mode"):
            return back("google=maintenance")
        with pool.connection() as conn:
            conn.execute("UPDATE users SET last_active_at=NOW() WHERE userid=%s", (user["userid"],))
            if not created:
                audit(conn, user["userid"], "user_login", detail={"provider": "google"})
        res = RedirectResponse("/app/dashboard" + ("?welcome=1" if created else ""), status_code=302)
        res.delete_cookie(STATE_COOKIE)
        set_login_cookie(res, "user", user["userid"], True)
        return res

    @r.post("/api/auth/switch")
    def switch(body: SwitchIn, request: Request, user=Depends(current_user)):
        """The same person (same email) moves between the User portal and the Admin / Super Admin portal."""
        ip = request.client.host if request.client else "unknown"
        if _limited(f"switch:{ip}", 8, 60):
            raise HTTPException(429, "Too many attempts. Try again in a minute.")
        if body.to not in ("user", "admin"):
            raise HTTPException(400, "Choose the user or the admin portal.")
        if body.to == ("admin" if user["kind"] == "admin" else "user"):
            return {"ok": True, "home": None}
        with pool.connection() as conn:
            if body.to == "user":
                rows = [("user", conn.execute("SELECT userid AS id, userpasswordhash AS h FROM users "
                                              "WHERE useremail=%s AND status='active'", (user["email"],)).fetchone())]
            else:
                rows = [("superadmin", conn.execute("SELECT superadminid AS id, superadminpasswordhash AS h FROM superadmins "
                                                    "WHERE superadminemail=%s AND is_active", (user["email"],)).fetchone()),
                        ("admin", conn.execute("SELECT adminid AS id, adminpasswordhash AS h FROM admins "
                                               "WHERE adminemail=%s AND is_active", (user["email"],)).fetchone())]
        pw = body.password.encode()
        kind = row = None
        for k, found in rows:
            if found and len(pw) <= 72 and bcrypt.checkpw(pw, found["h"].encode()):
                kind, row = k, found
                break
        if not row:
            if len(pw) <= 72:
                bcrypt.checkpw(pw, dummy_hash.encode())
            raise HTTPException(401, "That password is not right for the other portal.")
        from fastapi.responses import JSONResponse
        home = {"user": "/app/dashboard", "admin": "/admin/dashboard", "superadmin": "/super/dashboard"}[kind]
        res = JSONResponse({"ok": True, "home": home})
        set_login_cookie(res, kind, row["id"], False)
        with pool.connection() as conn:
            audit(conn, internal_id(kind, row["id"]), "portal_switch", detail={"to": kind})
        return res

    return r
