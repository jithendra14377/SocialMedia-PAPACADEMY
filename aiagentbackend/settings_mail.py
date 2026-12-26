"""System Settings (stored in the one workspace_settings row, under data["system"]) and sending email.

Email goes out through SMTP: the settings on the System Settings > Email screen, or SMTP_* lines in .env.
send_mail()        sends now and returns (sent, error).
send_mail_later()  sends in the background, so a page never waits for the mail server.
The ready-made emails (welcome, verification code, post published ...) are at the bottom.
Nothing here prints a password.
"""
import copy
import html as _html
import os
import smtplib
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage

from psycopg.types.json import Jsonb

APP_NAME = "PAPACADEMY Social Media"


SYSTEM_DEFAULTS = {
    "general": {"platform_description": "AI Social Media Agent Studio - Create, automate, and manage social media content with AI.",
                "platform_url": "http://localhost:3000", "default_theme": "dark"},
    "security": {"strong_passwords": False, "session_hours": 24, "max_login_attempts": 5},
    "users": {"allow_signup": True, "require_approval": False},
    "smtp": {"host": "", "port": 587, "username": "", "password_enc": "", "from_email": "", "use_tls": True},
    "storage": {"total_quota_gb": 100, "allow_uploads": True},
    "automation": {"scheduled_publishing": True, "auto_retry": True},
    "advanced": {"maintenance_mode": False, "rate_limit_per_minute": 0},
    "quotas": {"enforce": True, "auto_suspend": False, "alerts": True,
               "global": {"ai_content": 1000000, "video": 200000, "storage_gb": 5000, "api_requests": 50000000, "workflows": 10000}},
    "moderation": {"auto_scan": True,
                   "blocked_words": ["kill", "murder", "terror", "bomb", "nude", "porn", "sex", "drugs", "cocaine",
                                     "gun", "weapon", "hate", "racist", "suicide", "gamble", "casino", "scam"]},
    "audit": {"retention_days": 365},
    # Limits for a day, a week and a month (daily.py). Empty = automatic, from the models that are switched on and the budget in dollars a month (costs.py).
    # plan_users / plan_admins: share the numbers as if this many people were there already. 0 = the people who are really there.
    "limits": {}, "budget": 50, "plan_users": 0, "plan_admins": 0,
    # The order in which image and video services are tried for "Auto" (media.py). Empty = the built-in order.
    "media": {"image_order": [], "video_order": []},
}

_cache = {"at": 0.0, "value": None}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def get_system(pool, fresh: bool = False) -> dict:
    if not fresh and _cache["value"] is not None and time.time() - _cache["at"] < 5:
        return _cache["value"]
    with pool.connection() as conn:
        row = conn.execute("SELECT data FROM workspace_settings WHERE id = 1").fetchone()
    data = ((row or {}).get("data") or {}).get("system") or {}
    value = _merge(SYSTEM_DEFAULTS, data)
    _cache.update(at=time.time(), value=value)
    return value


def save_system(pool, value: dict, admin_id: int | None = None) -> None:
    with pool.connection() as conn:
        row = conn.execute("SELECT data FROM workspace_settings WHERE id = 1").fetchone()
        data = dict((row or {}).get("data") or {})
        data["system"] = value
        conn.execute(
            "INSERT INTO workspace_settings (id, data) VALUES (1, %s) "
            "ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data, updated_at = NOW()", (Jsonb(data),))
    _cache.update(at=0.0, value=None)


def get_workspace(pool) -> dict:
    with pool.connection() as conn:
        row = conn.execute("SELECT data FROM workspace_settings WHERE id = 1").fetchone()
    return dict((row or {}).get("data") or {})


# ---------------- email (SMTP) ----------------
def _decrypt(value: str) -> str:
    if not value:
        return ""
    try:
        from social_oauth import decrypt
        return decrypt(value) or ""
    except Exception:
        return ""


def smtp_config(pool) -> dict:
    s = get_system(pool)["smtp"]
    return {
        "host": (s.get("host") or os.environ.get("SMTP_HOST", "")).strip(),
        "port": int(s.get("port") or os.environ.get("SMTP_PORT", 587) or 587),
        "username": (s.get("username") or os.environ.get("SMTP_USERNAME", "")).strip(),
        "password": os.environ.get("SMTP_PASSWORD", "").strip() or _decrypt(s.get("password_enc", "")),
        "from_email": (s.get("from_email") or os.environ.get("SMTP_FROM", "") or s.get("username") or "").strip(),
        "use_tls": bool(s.get("use_tls", True)),
    }


def smtp_ready(pool) -> bool:
    c = smtp_config(pool)
    return bool(c["host"] and c["from_email"])


def send_mail(pool, to: str, subject: str, text: str, html: str | None = None,
              attachments: list[tuple[str, bytes]] | None = None) -> tuple[bool, str]:
    """Returns (sent, error message). attachments: [(file name, bytes)], for example the daily Excel report."""
    c = smtp_config(pool)
    if not (c["host"] and c["from_email"]):
        return False, "Email (SMTP) is not set up. Open System Settings > Email (SMTP)."
    msg = EmailMessage()
    sender = c["from_email"]
    msg["From"] = sender if "<" in sender else f"{APP_NAME} <{sender}>"
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    for name, data in attachments or []:
        import mimetypes
        kind = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if name.endswith(".xlsx")
                else mimetypes.guess_type(name)[0] or "application/octet-stream").split("/", 1)
        msg.add_attachment(data, maintype=kind[0], subtype=kind[1], filename=name)
    try:
        if c["port"] == 465:
            with smtplib.SMTP_SSL(c["host"], c["port"], timeout=20, context=ssl.create_default_context()) as s:
                if c["username"]:
                    s.login(c["username"], c["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(c["host"], c["port"], timeout=20) as s:
                if c["use_tls"]:
                    s.starttls(context=ssl.create_default_context())
                if c["username"]:
                    s.login(c["username"], c["password"])
                s.send_message(msg)
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:200]}"


# ---------------- background sending ----------------
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="mail")


def send_mail_later(pool, to: str, subject: str, text: str, html: str | None = None) -> None:
    """Sends in the background. When email is not set up yet, the message is printed in the backend terminal."""
    if not to:
        return

    def job():
        sent, err = send_mail(pool, to, subject, text, html)
        if not sent:
            print(f"[email] not sent to {to} ({err}). Subject: {subject}")
    _POOL.submit(job)


def login_url(pool) -> str:
    base = os.environ.get("FRONTEND_URL", "").strip() or get_system(pool)["general"].get("platform_url") or "http://localhost:3000"
    return base.rstrip("/")


def _wrap(title: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> str:
    body = "".join(f'<p style="margin:0 0 14px;line-height:1.55">{p}</p>' for p in paragraphs)
    if button:
        body += (f'<p style="margin:22px 0"><a href="{_html.escape(button[1])}" style="background:#1FA9A0;color:#fff;'
                 f'padding:11px 22px;border-radius:8px;text-decoration:none;font-weight:600">{_html.escape(button[0])}</a></p>')
    return (f'<div style="font-family:Inter,Arial,sans-serif;background:#F5F8FA;padding:24px">'
            f'<div style="max-width:560px;margin:auto;background:#fff;border-radius:12px;overflow:hidden;border:1px solid #C7D0DC">'
            f'<div style="background:linear-gradient(135deg,#223C6B,#1FA9A0);color:#fff;padding:18px 24px;font-size:18px;font-weight:700">'
            f'{APP_NAME}</div><div style="padding:24px;color:#0E1726;font-size:15px">'
            f'<h2 style="margin:0 0 16px;font-size:20px">{_html.escape(title)}</h2>{body}</div>'
            f'<div style="padding:14px 24px;color:#4B5A6E;font-size:12px;border-top:1px solid #E5EAF0">'
            f'This email was sent by {APP_NAME}. If you did not expect it, you can ignore it.</div></div></div>')


ROLE_WORDS = {"superadmin": "Super Admin", "admin": "Admin", "user": "User"}


def email_welcome(pool, kind: str, name: str, email: str, account_id: int, created_by: str = "") -> None:
    """Welcome mail for a new super admin, admin or user. The password is never put in an email."""
    role = ROLE_WORDS.get(kind, "User")
    url = login_url(pool)
    who = f"{created_by} created" if created_by else "We created"
    text = (f"Hi {name},\n\nWelcome to {APP_NAME}!\n\n{who} a {role} account for you.\n"
            f"  {role} ID: {account_id}\n  Sign-in email: {email}\n\n"
            f"Sign in here: {url}/login\n"
            f"Your password is the one given to you by the person who created your account. "
            f"You can choose your own password any time with 'Forgot password' on the sign-in page "
            f"(we email you a 6-digit code).\n\nTeam {APP_NAME}")
    h = _html.escape
    html = _wrap(f"Welcome to {APP_NAME}", [
        f"Hi {h(name)},",
        f"{h(who)} a <b>{role}</b> account for you.",
        f"<b>{role} ID:</b> {account_id}<br><b>Sign-in email:</b> {h(email)}",
        "Your password is the one given to you by the person who created your account. You can choose your own "
        "password any time with <b>Forgot password</b> on the sign-in page.",
    ], ("Sign in", f"{url}/login"))
    send_mail_later(pool, email, f"Welcome to {APP_NAME}", text, html)


def email_otp(name: str, code: str, minutes: int) -> tuple[str, str, str]:
    subject = f"{code} is your {APP_NAME} verification code"
    text = (f"Hi {name},\n\nYour {APP_NAME} verification code is:\n\n    {code}\n\n"
            f"It works for {minutes} minutes. Enter it on the Forgot password screen to choose a new password.\n\n"
            "If you did not ask for this, ignore this email. Your password stays the same.")
    html = _wrap("Your verification code", [
        f"Hi {_html.escape(name)},",
        f'Your code is <span style="font-size:26px;font-weight:700;letter-spacing:6px">{code}</span>',
        f"It works for {minutes} minutes. Enter it on the Forgot password screen to choose a new password.",
        "If you did not ask for this, ignore this email. Your password stays the same.",
    ])
    return subject, text, html


def email_password_changed(pool, name: str, email: str) -> None:
    text = (f"Hi {name},\n\nThe password of your {APP_NAME} account ({email}) was just changed.\n"
            "If this was not you, use 'Forgot password' on the sign-in page right away.")
    html = _wrap("Your password was changed", [
        f"Hi {_html.escape(name)},",
        f"The password of your account (<b>{_html.escape(email)}</b>) was just changed.",
        "If this was not you, use <b>Forgot password</b> on the sign-in page right away.",
    ], ("Open sign-in page", f"{login_url(pool)}/login"))
    send_mail_later(pool, email, f"Your {APP_NAME} password was changed", text, html)


def email_day_summary(pool, name: str, email: str, day_text: str, posts: list[dict]) -> tuple[bool, str]:
    """Part G: ONE email in the morning with every post of yesterday.
    posts: [{code, title, business, time, lines: [(text, ok)]}]. Returns (sent, error)."""
    good = sum(1 for p in posts if p["result"] == "posted")
    bad = sum(1 for p in posts if p["result"] == "failed")
    part = len(posts) - good - bad
    bits = [f"{good} posted"] + ([f"{part} partly posted"] if part else []) + ([f"{bad} failed"] if bad else [])
    head = f"Your posts on {day_text}: {', '.join(bits)}"
    text, blocks = [f"Hi {name},", "", f"Here is everything that was posted for you on {day_text}.", ""], []
    h = _html.escape
    for p in posts:
        text.append(f"{p['time']}  {p['code']}  {p['title']}" + (f"  ({p['business']})" if p.get("business") else ""))
        text += [f"    {'OK    ' if ok else 'FAILED'} {line}" for line, ok in p["lines"]] + [""]
        rows = "<br>".join(f'<span style="color:{"#0E7C4A" if ok else "#B42318"}">{"&#10003;" if ok else "&#10007;"} {h(line)}</span>'
                           for line, ok in p["lines"])
        blocks.append(f'<b>{h(p["time"])} &middot; {h(p["code"])}</b>' + (f' &middot; {h(p["business"])}' if p.get("business") else "")
                      + f'<br>{h(p["title"])}<br>{rows}')
    link = f"{login_url(pool)}/app/pending"
    text.append(f"See the details: {link}")
    html = _wrap(head, [f"Hi {h(name)},", f"Here is everything that was posted for you on <b>{h(day_text)}</b>."] + blocks,
                 ("Open Pending Actions", link))
    return send_mail(pool, email, head, "\n".join(text), html)
