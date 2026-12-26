"""Real "Connect" for social platforms, using each platform's own sign-in page (OAuth).
The user signs in on Facebook / Google / LinkedIn / X itself. We only receive a token, never a password.
Tokens are encrypted with TOKEN_KEY before they are saved in platform_connections."""
import base64
import hashlib
import hmac
import io
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
 
import httpx
import media_store
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response
 
STORAGE_DIR = Path(__file__).resolve().parent / "storage"
HTTP_TIMEOUT = 60
 
 
def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()
 
 
def graph_version() -> str:
    return env("META_GRAPH_VERSION", "v25.0")
 
 
def public_base() -> str:
    return env("PUBLIC_BASE_URL").rstrip("/")
 
 
def frontend_url() -> str:
    return env("FRONTEND_URL", "http://localhost:3000").rstrip("/")
 
 
def redirect_uri(platform: str) -> str:
    return f"{public_base()}/api/oauth/{platform}/callback"
 
 
# ---------------- which platforms are set up in .env ----------------
CREDS = {
    "facebook": ("META_APP_ID", "META_APP_SECRET"),
    "instagram": ("META_APP_ID", "META_APP_SECRET"),
    "youtube": ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"),
    "linkedin": ("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"),
    "x": ("X_CLIENT_ID", "X_CLIENT_SECRET"),
}
META_SCOPES = ("pages_show_list,pages_read_engagement,pages_manage_posts,business_management,"
               "instagram_basic,instagram_content_publish")
GOOGLE_SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
LINKEDIN_SCOPES = "openid profile w_member_social"
LINKEDIN_ORG_SCOPES = "rw_organization_admin w_organization_social"  # Company Page posting (Community Management API)
 
 
def linkedin_as_page() -> bool:
    return env("LINKEDIN_POST_AS").lower() == "organization"
X_SCOPES = "tweet.read tweet.write users.read media.write offline.access"
 
 
def ig_login() -> bool:
    """Instagram API with Instagram Login: users connect Instagram directly (no Facebook Page needed).
    Switched on when INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET (from the Meta app's Instagram product) are in .env."""
    return bool(env("INSTAGRAM_APP_ID") and env("INSTAGRAM_APP_SECRET"))


IG_SCOPES = "instagram_business_basic,instagram_business_content_publish"
IG_PREFIX = "ig:"   # external_id of accounts connected with Instagram Login (posted through graph.instagram.com)


def oauth_ready() -> list[str]:
    """Platforms whose platform-owner app keys are in .env (plus the shared settings every platform needs).
    These are YOUR keys (the app owner's), made once. End users never create developer apps: they just press Connect."""
    if not (public_base() and env("TOKEN_KEY")):
        return []
    ready = [p for p, (a, b) in CREDS.items() if env(a) and env(b)]
    if ig_login() and "instagram" not in ready:
        ready.append("instagram")
    return ready
 
 
# ---------------- token encryption ----------------
def _fernet() -> Fernet:
    key = env("TOKEN_KEY")
    if not key:
        raise RuntimeError("TOKEN_KEY is missing in .env.")
    return Fernet(key.encode())
 
 
def encrypt(value: str | None) -> str | None:
    return _fernet().encrypt(value.encode()).decode() if value else None
 
 
def decrypt(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise RuntimeError("Saved sign-in can't be read (TOKEN_KEY changed?). Disconnect and connect again.")
 
 
# ---------------- signed public links (Instagram downloads the media from our server) ----------------
def _media_sig(asset_id: int, exp: int) -> str:
    key = env("JWT_SECRET").encode()
    return hmac.new(key, f"media:{asset_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]
 
 
def public_media_url(asset_id: int, path=None, minutes: int = 60) -> str:
    """path: the file that goes out. When fit_media.py made a copy that Instagram accepts, the link leads to that copy."""
    if not public_base():
        raise RuntimeError("PUBLIC_BASE_URL is missing in .env. Instagram must download the media from a public https address.")
    exp = int(time.time()) + minutes * 60
    return f"{public_base()}/api/public/media/{asset_id}?e={exp}&s={_media_sig(asset_id, exp)}" + ("&f=1" if path is not None and path.parent.name == "fitted" else "")
 
 
# ---------------- small HTTP helper that turns platform errors into readable text ----------------
def platform_error(r: httpx.Response) -> str:
    try:
        j = r.json()
    except Exception:
        return f"HTTP {r.status_code}: {r.text[:200]}"
    if isinstance(j, dict):
        e = j.get("error")
        if isinstance(e, dict):
            return str(e.get("message") or e)[:300]
        for k in ("error_description", "message", "detail", "title"):
            if j.get(k):
                return str(j[k])[:300]
        if j.get("errors"):
            return str(j["errors"])[:300]
        if e:
            return str(e)[:300]
    return f"HTTP {r.status_code}: {str(j)[:200]}"
 
 
class Busy(RuntimeError):
    """The platform had a hiccup: the same request may work in a moment."""


_HICCUP = re.compile(r"unexpected error|please (?:re)?try|try again|temporar|unknown error|internal error|backend ?error|service unavailable|timeout", re.I)


def check(r: httpx.Response) -> httpx.Response:
    if r.status_code >= 400:
        text = platform_error(r)
        try:
            err = r.json().get("error")
            soft = isinstance(err, dict) and err.get("is_transient")
        except (ValueError, AttributeError):
            soft = False
        if r.status_code in (429, 500, 502, 503, 504) or soft or (r.status_code < 500 and _HICCUP.search(text)):
            raise Busy(text if text.startswith("HTTP") else f"HTTP {r.status_code}: {text}")
        raise RuntimeError(text)
    return r


def again(call, tries: int = 3):
    """Runs a step that can be repeated without harm (preparing a file, asking for a state). Never used for the step that makes the post visible."""
    for n in range(tries):
        try:
            return call()
        except (Busy, httpx.TransportError):
            if n == tries - 1:
                raise
            time.sleep(4 * (n + 1))
 
 
# ---------------- per-platform sign-in ----------------
def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge
 
 
def auth_url(platform: str, state: str, challenge: str | None) -> str:
    ru = redirect_uri(platform)
    if platform == "instagram" and ig_login():
        q = {"client_id": env("INSTAGRAM_APP_ID"), "redirect_uri": ru, "state": state, "response_type": "code",
             "scope": env("INSTAGRAM_SCOPES") or IG_SCOPES}
        return f"https://www.instagram.com/oauth/authorize?{urlencode(q)}"
    if platform in ("facebook", "instagram"):
        q = {"client_id": env("META_APP_ID"), "redirect_uri": ru, "state": state, "response_type": "code"}
        if env("META_CONFIG_ID"):  # "Facebook Login for Business" configuration, if your app uses one
            q["config_id"] = env("META_CONFIG_ID")
        else:
            q["scope"] = env("META_SCOPES") or META_SCOPES
        return f"https://www.facebook.com/{graph_version()}/dialog/oauth?{urlencode(q)}"
    if platform == "youtube":
        q = {"client_id": env("GOOGLE_CLIENT_ID"), "redirect_uri": ru, "state": state, "response_type": "code",
             "scope": GOOGLE_SCOPES, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"}
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(q)}"
    if platform == "linkedin":
        q = {"client_id": env("LINKEDIN_CLIENT_ID"), "redirect_uri": ru, "state": state, "response_type": "code",
             "scope": LINKEDIN_ORG_SCOPES if linkedin_as_page() else LINKEDIN_SCOPES}
        return f"https://www.linkedin.com/oauth/v2/authorization?{urlencode(q, quote_via=quote)}"
    if platform == "x":
        q = {"client_id": env("X_CLIENT_ID"), "redirect_uri": ru, "state": state, "response_type": "code",
             "scope": X_SCOPES, "code_challenge": challenge, "code_challenge_method": "S256"}
        return f"https://x.com/i/oauth2/authorize?{urlencode(q, quote_via=quote)}"
    raise HTTPException(400, "This platform can't be connected.")
 
 
def _expires(seconds) -> datetime | None:
    return datetime.now(timezone.utc) + timedelta(seconds=int(seconds)) if seconds else None
 
 
def finish_sign_in(platform: str, code: str, verifier: str | None) -> list[dict]:
    """Swap the one-time code for tokens and find EVERY account this sign-in can post to
    (all Facebook Pages, all linked Instagram accounts, all LinkedIn Company Pages, the chosen YouTube channel).
    Returns a list of {account_name, external_id, token, refresh, expires_at}."""
    ru = redirect_uri(platform)
    with httpx.Client(timeout=HTTP_TIMEOUT) as h:
        if platform == "instagram" and ig_login():
            t = check(h.post("https://api.instagram.com/oauth/access_token", data={
                "client_id": env("INSTAGRAM_APP_ID"), "client_secret": env("INSTAGRAM_APP_SECRET"),
                "grant_type": "authorization_code", "redirect_uri": ru, "code": code})).json()
            if isinstance(t.get("data"), list) and t["data"]:   # newer answers wrap it in "data"
                t = t["data"][0]
            long = check(h.get("https://graph.instagram.com/access_token", params={
                "grant_type": "ig_exchange_token", "client_secret": env("INSTAGRAM_APP_SECRET"),
                "access_token": t["access_token"]})).json()
            me = check(h.get(f"https://graph.instagram.com/{env('INSTAGRAM_GRAPH_VERSION', 'v23.0')}/me", params={
                "fields": "user_id,username,account_type", "access_token": long["access_token"]})).json()
            ig_id = str(me.get("user_id") or t.get("user_id"))
            # the long-lived token is also what we refresh with (Instagram has no separate refresh token)
            return [{"account_name": "@" + (me.get("username") or ig_id), "external_id": IG_PREFIX + ig_id,
                     "token": long["access_token"], "refresh": long["access_token"],
                     "expires_at": _expires(long.get("expires_in"))}]

        if platform in ("facebook", "instagram"):
            g = f"https://graph.facebook.com/{graph_version()}"
            cid, sec = env("META_APP_ID"), env("META_APP_SECRET")
            short = check(h.get(f"{g}/oauth/access_token", params={
                "client_id": cid, "client_secret": sec, "redirect_uri": ru, "code": code})).json()["access_token"]
            # long-lived user token -> the Page tokens we get from it do not expire
            long = check(h.get(f"{g}/oauth/access_token", params={
                "grant_type": "fb_exchange_token", "client_id": cid, "client_secret": sec,
                "fb_exchange_token": short})).json()["access_token"]
            pages = check(h.get(f"{g}/me/accounts", params={
                "access_token": long, "limit": 100,
                "fields": "id,name,access_token,instagram_business_account{id,username}"})).json().get("data", [])
            if not pages:
                raise RuntimeError("No Facebook Page found. Create a Facebook Page (you must be its admin) "
                                   "and tick it when Facebook asks which Pages to share.")
            if platform == "facebook":
                return [{"account_name": p["name"], "external_id": p["id"], "token": p["access_token"],
                         "refresh": None, "expires_at": None} for p in pages]
            igs = [{"account_name": "@" + (p["instagram_business_account"].get("username") or p["instagram_business_account"]["id"]),
                    "external_id": p["instagram_business_account"]["id"], "token": p["access_token"],
                    "refresh": None, "expires_at": None} for p in pages if p.get("instagram_business_account")]
            if igs:
                return igs
            raise RuntimeError("No Instagram professional account is linked to your Facebook Pages. "
                               "In the Instagram app switch to a Business or Creator account and link it to your Page.")
 
        if platform == "youtube":
            t = check(h.post("https://oauth2.googleapis.com/token", data={
                "code": code, "client_id": env("GOOGLE_CLIENT_ID"), "client_secret": env("GOOGLE_CLIENT_SECRET"),
                "redirect_uri": ru, "grant_type": "authorization_code"})).json()
            ch = check(h.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                             headers={"Authorization": f"Bearer {t['access_token']}"})).json().get("items", [])
            if not ch:
                raise RuntimeError("This Google account has no YouTube channel. Open youtube.com, create a channel, then connect again.")
            return [{"account_name": c["snippet"]["title"], "external_id": c["id"], "token": t["access_token"],
                     "refresh": t.get("refresh_token"), "expires_at": _expires(t.get("expires_in"))} for c in ch[:1]]
 
        if platform == "linkedin":
            t = check(h.post("https://www.linkedin.com/oauth/v2/accessToken", data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": ru,
                "client_id": env("LINKEDIN_CLIENT_ID"), "client_secret": env("LINKEDIN_CLIENT_SECRET")})).json()
            auth = {"Authorization": f"Bearer {t['access_token']}"}
            if linkedin_as_page():  # post as a Company Page the member is an ADMINISTRATOR of
                hdr = {**auth, "LinkedIn-Version": env("LINKEDIN_VERSION", "202611"), "X-Restli-Protocol-Version": "2.0.0"}
                acls = check(h.get("https://api.linkedin.com/rest/organizationAcls", headers=hdr, params={
                    "q": "roleAssignee", "role": "ADMINISTRATOR", "state": "APPROVED"})).json().get("elements", [])
                orgs = [a.get("organizationTarget") or a.get("organization") for a in acls]
                orgs = [o for o in orgs if o]
                want = env("LINKEDIN_ORG_ID")
                if want:
                    orgs = [o for o in orgs if o.endswith(":" + want)]
                if not orgs:
                    raise RuntimeError("No LinkedIn Company Page found where you are a Super admin"
                                       + (f" with id {want}" if want else "") + ".")
                out = []
                for org in dict.fromkeys(orgs):  # every Company Page you are a Super admin of
                    name = "LinkedIn Company Page"
                    r = h.get(f"https://api.linkedin.com/rest/organizations/{org.rsplit(':', 1)[1]}", headers=hdr)
                    if r.status_code < 400:
                        name = r.json().get("localizedName") or name
                    out.append({"account_name": name, "external_id": org, "token": t["access_token"],
                                "refresh": t.get("refresh_token"), "expires_at": _expires(t.get("expires_in"))})
                return out
            me = check(h.get("https://api.linkedin.com/v2/userinfo", headers=auth)).json()
            return [{"account_name": me.get("name") or "LinkedIn member", "external_id": me["sub"],
                     "token": t["access_token"], "refresh": t.get("refresh_token"),
                     "expires_at": _expires(t.get("expires_in"))}]
 
        if platform == "x":
            t = check(h.post("https://api.x.com/2/oauth2/token", auth=(env("X_CLIENT_ID"), env("X_CLIENT_SECRET")), data={
                "code": code, "grant_type": "authorization_code", "redirect_uri": ru,
                "code_verifier": verifier, "client_id": env("X_CLIENT_ID")})).json()
            me = check(h.get("https://api.x.com/2/users/me",
                             headers={"Authorization": f"Bearer {t['access_token']}"})).json()["data"]
            return [{"account_name": "@" + me["username"], "external_id": me["id"], "token": t["access_token"],
                     "refresh": t.get("refresh_token"), "expires_at": _expires(t.get("expires_in"))}]
    raise RuntimeError("This platform can't be connected.")
 
 
# ---------------- a valid token for posting (refreshes YouTube and X automatically) ----------------
def access_token(pool, acct: dict) -> str:
    token = decrypt(acct.get("token_enc"))
    if not token:
        raise RuntimeError("No saved sign-in. Open Integrations and press Connect.")
    exp = acct.get("expires_at")
    ig = acct["platform"] == "instagram" and str(acct.get("external_id", "")).startswith(IG_PREFIX)
    # Instagram Login tokens last 60 days and can only be renewed before they expire, so renew them 10 days early
    early = timedelta(days=10) if ig else timedelta(minutes=3)
    if not exp or exp > datetime.now(timezone.utc) + early:
        return token
    refresh, p = decrypt(acct.get("refresh_enc")), acct["platform"]
    if not refresh:
        raise RuntimeError(f"Your {p} sign-in expired. Open Integrations, Disconnect, then Connect again.")
    with httpx.Client(timeout=HTTP_TIMEOUT) as h:
        if ig:
            if exp <= datetime.now(timezone.utc):
                raise RuntimeError("Your Instagram sign-in expired. Open Integrations, Disconnect, then Connect again.")
            t = check(h.get("https://graph.instagram.com/refresh_access_token", params={
                "grant_type": "ig_refresh_token", "access_token": token})).json()
            t["refresh_token"] = t["access_token"]
        elif p == "youtube":
            t = check(h.post("https://oauth2.googleapis.com/token", data={
                "grant_type": "refresh_token", "refresh_token": refresh,
                "client_id": env("GOOGLE_CLIENT_ID"), "client_secret": env("GOOGLE_CLIENT_SECRET")})).json()
        elif p == "x":
            t = check(h.post("https://api.x.com/2/oauth2/token", auth=(env("X_CLIENT_ID"), env("X_CLIENT_SECRET")), data={
                "grant_type": "refresh_token", "refresh_token": refresh, "client_id": env("X_CLIENT_ID")})).json()
        elif p == "linkedin":
            t = check(h.post("https://www.linkedin.com/oauth/v2/accessToken", data={
                "grant_type": "refresh_token", "refresh_token": refresh,
                "client_id": env("LINKEDIN_CLIENT_ID"), "client_secret": env("LINKEDIN_CLIENT_SECRET")})).json()
        else:
            raise RuntimeError(f"Your {p} sign-in expired. Connect again.")
    new_refresh = t.get("refresh_token") or refresh  # X gives a new refresh token every time
    with pool.connection() as conn:
        conn.execute("UPDATE platform_connections SET token_enc=%s, refresh_enc=%s, expires_at=%s WHERE id=%s",
                     (encrypt(t["access_token"]), encrypt(new_refresh), _expires(t.get("expires_in")), acct["id"]))
    return t["access_token"]
 
 
def renew_sign_ins(pool) -> None:
    """Twice a day (worker.py): sign-ins that end soon are renewed, also when their owner posts nothing for weeks.
    What cannot be renewed by us is told to the user in time, once a week."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, user_id, platform, account_name, external_id, token_enc, refresh_enc, expires_at FROM platform_connections "
            "WHERE mode='live' AND platform IN ('instagram','linkedin','tiktok') AND expires_at < NOW() + INTERVAL '10 days'").fetchall()
    for a in rows:
        try:
            access_token(pool, a)
            if a["refresh_enc"]:
                continue
        except Exception as e:
            print(f"[sign-in] {a['platform']} of user {a['user_id']}: {type(e).__name__}")
        name = {"instagram": "Instagram", "linkedin": "LinkedIn", "tiktok": "TikTok"}[a["platform"]]
        text = f"Your {name} sign-in for {a['account_name']} ends soon or has ended. Open Integrations and connect it again, so your posts keep going out."
        with pool.connection() as conn:
            conn.execute("INSERT INTO notifications (recipient_kind, recipient_id, kind, tab, text) SELECT 'user', %s, 'reconnect', 'integrations', %s "
                         "WHERE NOT EXISTS (SELECT 1 FROM notifications WHERE recipient_kind='user' AND recipient_id=%s AND text=%s "
                         "AND created_at > NOW() - INTERVAL '7 days')", (a["user_id"], text, a["user_id"], text))


# ---------------- plain-language help for end users ----------------
META = {"facebook", "instagram"}


def meta_mode() -> str:
    """META_APP_MODE in .env: 'live' once Meta approved the app (App Review + Business Verification),
    otherwise 'development' (only people added as testers in the Meta app can connect)."""
    return "live" if env("META_APP_MODE").lower() == "live" else "development"


def friendly_error(platform: str, msg: str) -> str:
    """Turns the platform's technical error into what the user should do next."""
    m = (msg or "").lower()
    name = {"facebook": "Facebook", "instagram": "Instagram", "youtube": "YouTube", "linkedin": "LinkedIn"}.get(platform, platform)
    if platform in META and any(k in m for k in ("not active", "development", "app not set up", "feature unavailable",
                                                 "insufficient developer role", "not available", "tester")):
        return (f"{name} is in early access for this app. Ask your admin to add you as a tester, "
                f"accept the invite on Facebook, then press Connect again.")
    if any(k in m for k in ("can't load url", "cannot load url", "redirect_uri", "redirect uri", "domain of this url")):
        return f"{name} sign-in is being set up by the app team. Please try again later or tell your admin."
    if any(k in m for k in ("access_denied", "denied", "cancel")):
        return f"You closed the {name} page or pressed Cancel. Press Connect again and choose Allow."
    if "unverified" in m or "verification" in m:
        return f"{name} is still being verified for this app. Please try again later or tell your admin."
    return msg


# ---------------- routes ----------------
def build_router(pool, require_user, audit) -> APIRouter:
    r = APIRouter()
 
    @r.get("/api/oauth/{platform}/start")
    def oauth_start(platform: str, brand_id: int | None = None, user=Depends(require_user)):
        if platform == "tiktok":
            raise HTTPException(400, "TikTok is not available in India, so it can't be connected.")
        if platform not in CREDS:
            raise HTTPException(400, "Unknown platform.")
        if platform not in oauth_ready():
            a, b = CREDS[platform]
            print(f"[connect] {platform} is not set up: add {a}, {b}, PUBLIC_BASE_URL and TOKEN_KEY to .env and restart.")
            raise HTTPException(409, f"Connecting {platform.capitalize()} isn't switched on for this app yet. "
                                     "Please tell your admin; you don't need to create anything yourself.")
        state = secrets.token_urlsafe(32)
        verifier, challenge = _pkce() if platform == "x" else (None, None)
        with pool.connection() as conn:
            if brand_id and not conn.execute("SELECT 1 FROM brands WHERE id=%s AND user_id=%s",
                                             (brand_id, user["id"])).fetchone():
                brand_id = None
        import business  # a user under an admin may only connect accounts for their own business
        brand_id = business.guard_integration(user, brand_id, platform)
        with pool.connection() as conn:
            conn.execute("DELETE FROM oauth_states WHERE created_at < NOW() - INTERVAL '15 minutes'")
            conn.execute("INSERT INTO oauth_states (state, user_id, platform, verifier, brand_id) VALUES (%s,%s,%s,%s,%s)",
                         (state, user["id"], platform, verifier, brand_id))
        return {"url": auth_url(platform, state, challenge)}
 
    @r.get("/api/oauth/{platform}/callback")
    def oauth_callback(platform: str, state: str = "", code: str = "", error: str = "",
                       error_description: str = ""):
        back = f"{frontend_url()}/app/integrations"
 
        def fail(msg: str):
            print(f"[connect] {platform} failed: {msg[:300]}")
            msg = friendly_error(platform, msg)
            return RedirectResponse(f"{back}?{urlencode({'platform': platform, 'error': msg[:300]})}", status_code=303)
 
        with pool.connection() as conn:
            row = conn.execute(
                "DELETE FROM oauth_states WHERE state=%s AND platform=%s AND created_at > NOW() - INTERVAL '15 minutes' "
                "RETURNING user_id, verifier, brand_id", (state, platform)).fetchone()
        if not row:
            return fail("The sign-in link expired or was already used. Press Connect again.")
        if error or not code:
            return fail(error_description or error or "Sign-in was cancelled.")
        try:
            found = finish_sign_in(platform, code, row["verifier"])
        except Exception as e:
            return fail(str(e))
        uid, brand = row["user_id"], row["brand_id"]
        new = 0
        import business
        with pool.connection() as conn:
            if not brand:  # under an admin: new accounts belong to the user's own business
                brand = business.primary_brand_id(conn, uid)
            for acc in found:
                had = conn.execute("SELECT brand_id FROM platform_connections WHERE user_id=%s AND platform=%s "
                                   "AND external_id=%s", (uid, platform, acc["external_id"])).fetchone()
                # The business you pressed Connect for gets the account, if this sign-in found just one.
                # With several (e.g. 3 Facebook Pages) you link each one to its business on the Integrations page.
                # An account you had already linked keeps its business.
                b = had["brand_id"] if had else (brand if len(found) == 1 or business.primary_brand_id(conn, uid) else None)
                conn.execute(
                    "INSERT INTO platform_connections (user_id, platform, account_name, mode, token_enc, refresh_enc, "
                    "expires_at, external_id, brand_id) VALUES (%s,%s,%s,'live',%s,%s,%s,%s,%s) "
                    "ON CONFLICT (user_id, platform, external_id) DO UPDATE SET account_name=EXCLUDED.account_name, "
                    "mode='live', token_enc=EXCLUDED.token_enc, refresh_enc=EXCLUDED.refresh_enc, "
                    "expires_at=EXCLUDED.expires_at, brand_id=EXCLUDED.brand_id, connected_at=NOW()",
                    (uid, platform, acc["account_name"][:120], encrypt(acc["token"]), encrypt(acc["refresh"]),
                     acc["expires_at"], acc["external_id"], b))
                new += 0 if had else 1
            # A business with one account and the matching typed test account: drop the test one
            conn.execute("DELETE FROM platform_connections WHERE user_id=%s AND platform=%s AND mode='test'",
                         (uid, platform))
            audit(conn, uid, "platform_connected", None, {"platform": platform, "mode": "live", "accounts": len(found)})
        q = {"connected": platform, "found": len(found), "new": new}
        return RedirectResponse(f"{back}?{urlencode(q)}", status_code=303)
 
    @r.get("/api/public/media/{asset_id}")
    def public_media(asset_id: int, e: int = 0, s: str = "", f: int = 0):
        """No login: Instagram's servers download the photo/video from here. The link is signed and expires."""
        if e < time.time() or not hmac.compare_digest(s, _media_sig(asset_id, e)):
            raise HTTPException(404, "Not found.")
        with pool.connection() as conn:
            a = conn.execute("SELECT kind, storage_path FROM assets WHERE id=%s", (asset_id,)).fetchone()
        if not a:
            raise HTTPException(404, "Not found.")
        path = media_store.here(STORAGE_DIR / a["storage_path"])
        if not path:
            raise HTTPException(404, "Not found.")
        copy = path.parent / "fitted" / (f"video_{path.stem}.mp4" if a["kind"] == "video" else f"instagram_{path.stem}.jpg")
        if f and copy.is_file():
            path = copy
        if a["kind"] == "video":
            return FileResponse(path, media_type="video/mp4")
        if path.suffix.lower() in (".jpg", ".jpeg"):
            return FileResponse(path, media_type="image/jpeg")
        from PIL import Image  # Instagram accepts JPEG only
        buf = io.BytesIO()
        Image.open(path).convert("RGB").save(buf, "JPEG", quality=92)
        return Response(buf.getvalue(), media_type="image/jpeg")
 
    return r
 