"""Routes for normal users: the new Home dashboard, their plan, workflow templates, announcements,
support tickets, and forgot / reset password. Added to the app at the bottom of main.py."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

import limits
from accounts import internal_id
from settings_mail import email_password_changed, send_mail, smtp_ready
from settings_mail import get_system

PLATFORMS = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"]
TICKET_CATEGORIES = ["general", "technical", "billing", "account", "content", "integration", "feature_request"]


class ForgotIn(BaseModel):
    email: str


class ResetIn(BaseModel):
    token: str
    password: str


class TicketIn(BaseModel):
    subject: str
    category: str = "general"
    priority: str = "medium"
    message: str


class MessageIn(BaseModel):
    body: str


class RateIn(BaseModel):
    rating: int


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def daily(conn, sql: str, params: dict, days: int) -> list[int]:
    """sql must return columns d (date) and n, for rows since %(since)s."""
    start = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date()
    out = [0] * days
    for r in conn.execute(sql, {**params, "since": start}).fetchall():
        i = (r["d"] - start).days
        if 0 <= i < days:
            out[i] = int(r["n"])
    return out


def ticket_code(tid: int) -> str:
    return f"T-{28000 + tid}"


def build_router(pool, current_user, require_user, audit, notify, notify_admins, check_password) -> APIRouter:
    r = APIRouter()

    # ---------------- forgot / reset password ----------------
    @r.post("/api/auth/forgot-password")
    def forgot_password(body: ForgotIn, request: Request):
        email = body.email.strip().lower()
        with pool.connection() as conn:
            row = conn.execute("SELECT userid AS id, userfullname AS name FROM users WHERE useremail=%s "
                               "AND status <> 'inactive'", (email,)).fetchone()
            kind = "user"
            if not row:
                row = conn.execute("SELECT adminid AS id, adminfullname AS name FROM admins WHERE adminemail=%s AND is_active",
                                   (email,)).fetchone()
                kind = "admin"
            if not row:
                row = conn.execute("SELECT superadminid AS id, superadminfullname AS name FROM superadmins "
                                   "WHERE superadminemail=%s AND is_active", (email,)).fetchone()
                kind = "superadmin"
            if row:
                recent = conn.execute(
                    "SELECT COUNT(*) AS n FROM password_resets WHERE account_kind=%s AND account_id=%s "
                    "AND created_at > NOW() - INTERVAL '15 minutes'", (kind, row["id"])).fetchone()["n"]
                if recent >= 3:
                    row = None  # quietly stop email floods
        if row:
            token = secrets.token_urlsafe(32)
            with pool.connection() as conn:
                conn.execute("INSERT INTO password_resets (token_hash, account_kind, account_id, expires_at) "
                             "VALUES (%s,%s,%s,NOW() + INTERVAL '30 minutes')", (_hash(token), kind, row["id"]))
                audit(conn, internal_id(kind, row["id"]), "password_reset_requested")
            base = (os.environ.get("FRONTEND_URL") or get_system(pool)["general"].get("platform_url") or "http://localhost:3000").rstrip("/")
            link = f"{base}/reset-password?token={token}"
            text = (f"Hi {row['name']},\n\nSomeone asked to reset the password of your PAPACADEMY Social Media account.\n"
                    f"Open this link within 30 minutes to choose a new password:\n\n{link}\n\n"
                    "If it was not you, ignore this email. Your password stays the same.")
            sent, err = send_mail(pool, email, "Reset your PAPACADEMY Social Media password", text)
            if not sent:
                # No email server yet: the link is printed in the backend terminal only (never sent to the browser)
                print(f"[password reset] email not sent ({err}). Reset link for {email}: {link}")
        # Same answer whether or not the email exists, so nobody can test which emails have accounts
        return {"ok": True, "email_ready": smtp_ready(pool)}

    @r.get("/api/auth/reset-password/check")
    def reset_check(token: str = ""):
        with pool.connection() as conn:
            row = conn.execute("SELECT 1 FROM password_resets WHERE token_hash=%s AND used_at IS NULL AND expires_at > NOW()",
                               (_hash(token),)).fetchone()
        return {"valid": bool(row)}

    @r.post("/api/auth/reset-password")
    def reset_password(body: ResetIn):
        check_password(body.password)
        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE password_resets SET used_at=NOW() WHERE token_hash=%s AND used_at IS NULL AND expires_at > NOW() "
                "RETURNING account_kind, account_id, email", (_hash(body.token),)).fetchone()
            done = []
            if row:
                pw_hash = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
                tables = (("user", "users", "userpasswordhash", "useremail", "userid"),
                          ("admin", "admins", "adminpasswordhash", "adminemail", "adminid"),
                          ("superadmin", "superadmins", "superadminpasswordhash", "superadminemail", "superadminid"))
                for kind, table, col, ecol, idcol in tables:
                    if row["account_kind"] == "email":      # after the 6-digit code: every account with this email
                        hit = conn.execute(f"UPDATE {table} SET {col}=%s, updated_at=NOW() WHERE {ecol}=%s "
                                           f"RETURNING {idcol} AS id, {ecol} AS email", (pw_hash, row["email"])).fetchone()
                    elif row["account_kind"] == kind:      # an emailed reset link for one account
                        hit = conn.execute(f"UPDATE {table} SET {col}=%s, updated_at=NOW() WHERE {idcol}=%s "
                                           f"RETURNING {idcol} AS id, {ecol} AS email", (pw_hash, row["account_id"])).fetchone()
                        conn.execute("UPDATE password_resets SET used_at=NOW() WHERE account_kind=%s AND account_id=%s "
                                     "AND used_at IS NULL", (kind, row["account_id"]))
                    else:
                        hit = None
                    if hit:
                        audit(conn, internal_id(kind, hit["id"]), "password_reset_done",
                              detail={"by": "otp"} if row["account_kind"] == "email" else None)
                        done.append(hit["email"])
        if not row:
            raise HTTPException(400, "This reset link is invalid or has expired. Ask for a new one.")
        for e in dict.fromkeys(done):
            email_password_changed(pool, "there", e)
        return {"ok": True}

    # ---------------- Home dashboard ----------------
    @r.get("/api/dashboard/overview")
    def dashboard_overview(user=Depends(require_user)):
        u = user["id"]
        now = datetime.now(timezone.utc)
        d30, d60 = now - timedelta(days=30), now - timedelta(days=60)
        p = {"u": u, "d30": d30, "d60": d60, "now": now}
        with pool.connection() as conn:
            def two(sql):  # (total, last 30 days, the 30 days before)
                row = conn.execute(sql, p).fetchone()
                return int(row["t"]), int(row["a"]), int(row["b"])

            def periods(table_time):
                return (f"COUNT(*) AS t, COUNT(*) FILTER (WHERE {table_time} >= %(d30)s) AS a, "
                        f"COUNT(*) FILTER (WHERE {table_time} >= %(d60)s AND {table_time} < %(d30)s) AS b")

            content = two(f"SELECT {periods('created_at')} FROM content_jobs WHERE owner_id=%(u)s")
            videos = two(f"SELECT {periods('a.created_at')} FROM assets a JOIN content_jobs j ON j.id=a.job_id "
                         "WHERE j.owner_id=%(u)s AND a.kind='video'")
            images = two(f"SELECT {periods('a.created_at')} FROM assets a JOIN content_jobs j ON j.id=a.job_id "
                         "WHERE j.owner_id=%(u)s AND a.kind='image'")
            steps = two(f"SELECT {periods('s.created_at')} FROM job_steps s JOIN content_jobs j ON j.id=s.job_id "
                        "WHERE j.owner_id=%(u)s")
            flows = two(f"SELECT {periods('created_at')} FROM content_jobs WHERE owner_id=%(u)s AND template_id IS NOT NULL")
            sched = conn.execute(
                "SELECT COUNT(*) FILTER (WHERE scheduled_at >= NOW()) AS t, "
                "COUNT(*) FILTER (WHERE scheduled_at >= %(d30)s) AS a, "
                "COUNT(*) FILTER (WHERE scheduled_at >= %(d60)s AND scheduled_at < %(d30)s) AS b "
                "FROM content_jobs WHERE owner_id=%(u)s AND scheduled_at IS NOT NULL", p).fetchone()

            sp = {"u": u}
            s_content = daily(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE owner_id=%(u)s "
                                    "AND created_at >= %(since)s GROUP BY 1", sp, 30)
            s_videos = daily(conn, "SELECT a.created_at::date AS d, COUNT(*) AS n FROM assets a JOIN content_jobs j ON j.id=a.job_id "
                                   "WHERE j.owner_id=%(u)s AND a.kind='video' AND a.created_at >= %(since)s GROUP BY 1", sp, 30)
            s_images = daily(conn, "SELECT a.created_at::date AS d, COUNT(*) AS n FROM assets a JOIN content_jobs j ON j.id=a.job_id "
                                   "WHERE j.owner_id=%(u)s AND a.kind='image' AND a.created_at >= %(since)s GROUP BY 1", sp, 30)
            s_steps = daily(conn, "SELECT s.created_at::date AS d, COUNT(*) AS n FROM job_steps s JOIN content_jobs j ON j.id=s.job_id "
                                  "WHERE j.owner_id=%(u)s AND s.created_at >= %(since)s GROUP BY 1", sp, 30)
            s_flows = daily(conn, "SELECT created_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE owner_id=%(u)s "
                                  "AND template_id IS NOT NULL AND created_at >= %(since)s GROUP BY 1", sp, 30)
            s_sched = daily(conn, "SELECT scheduled_at::date AS d, COUNT(*) AS n FROM content_jobs WHERE owner_id=%(u)s "
                                  "AND scheduled_at >= %(since)s GROUP BY 1", sp, 30)

            posts = conn.execute(
                "SELECT p.platform, COUNT(*) FILTER (WHERE p.status IN ('posted','simulated')) AS ok, "
                "COUNT(*) FILTER (WHERE p.status IN ('posted','simulated','failed')) AS tried "
                "FROM platform_posts p JOIN content_jobs j ON j.id=p.job_id WHERE j.owner_id=%(u)s GROUP BY 1", sp).fetchall()
            conns = conn.execute("SELECT platform, COUNT(*) AS n FROM platform_connections WHERE user_id=%(u)s GROUP BY 1", sp).fetchall()
            recent = conn.execute(
                "SELECT a.id, a.kind, a.job_id, COALESCE(j.seo_title, left(j.instruction, 60)) AS title, a.created_at "
                "FROM assets a JOIN content_jobs j ON j.id=a.job_id WHERE j.owner_id=%(u)s ORDER BY a.id DESC LIMIT 6", sp).fetchall()
            upcoming = conn.execute(
                "SELECT j.id, COALESCE(j.seo_title, left(j.instruction, 60)) AS title, j.scheduled_at, j.scheduled_platform, j.status, "
                "(SELECT a.id FROM assets a WHERE a.job_id=j.id AND a.kind='image' ORDER BY a.id LIMIT 1) AS thumb "
                "FROM content_jobs j WHERE j.owner_id=%(u)s AND j.scheduled_at >= NOW() ORDER BY j.scheduled_at LIMIT 5", sp).fetchall()
            plan = limits.plan_for(conn, user.get("plan") or "Free Plan")
            used = limits.usage_for(pool, conn, u)

        def kpi(t):
            total, a, b = t
            return {"total": total, "delta": None if not b else round((a - b) * 100 / b, 1)}

        sched_t = (int(sched["t"]), int(sched["a"]), int(sched["b"]))
        by_post = {r["platform"]: r for r in posts}
        by_conn = {r["platform"]: int(r["n"]) for r in conns}
        platforms = []
        for pf in PLATFORMS:
            row = by_post.get(pf)
            tried = int(row["tried"]) if row else 0
            ok = int(row["ok"]) if row else 0
            platforms.append({"platform": pf, "posted": ok, "tried": tried, "accounts": by_conn.get(pf, 0),
                              "rate": round(ok * 100 / tried) if tried else None})
        return {
            "name": user["name"], "plan": {**plan, "used": used},
            "kpi": {"content": kpi(content), "videos": kpi(videos), "images": kpi(images), "executions": kpi(steps),
                    "workflows": kpi(flows), "scheduled": kpi(sched_t)},
            "series": {"content": s_content, "videos": s_videos, "images": s_images, "executions": s_steps,
                       "workflows": s_flows, "scheduled": s_sched},
            "performance": {"start": (now - timedelta(days=29)).date().isoformat(),
                            "posts": s_content, "videos": s_videos, "images": s_images},
            "platforms": platforms, "recent": recent, "upcoming": upcoming,
        }

    @r.get("/api/me/plan")
    def my_plan(user=Depends(require_user)):
        with pool.connection() as conn:
            plan = limits.plan_for(conn, user.get("plan") or "Free Plan")
            used = limits.usage_for(pool, conn, user["id"])
            sub = conn.execute("SELECT billing, amount, status, started_at, next_billing_at FROM subscriptions "
                               "WHERE user_id=%s AND status='active' ORDER BY id DESC LIMIT 1", (user["id"],)).fetchone()
        return {**plan, "used": used, "subscription": sub}

    # ---------------- workflow templates (to start content from) ----------------
    @r.get("/api/templates")
    def list_templates(user=Depends(current_user)):
        with pool.connection() as conn:
            return conn.execute(
                "SELECT id, name, description, category, platforms, steps, content_type, post_format, prompt_template, tags, is_popular "
                "FROM workflow_templates WHERE status='active' ORDER BY is_popular DESC, name").fetchall()

    @r.get("/api/templates/{tid}")
    def get_template(tid: int, user=Depends(current_user)):
        with pool.connection() as conn:
            row = conn.execute("SELECT id, name, description, category, platforms, steps, content_type, post_format, "
                               "prompt_template, tags FROM workflow_templates WHERE id=%s AND status='active'", (tid,)).fetchone()
        if not row:
            raise HTTPException(404, "Template not found.")
        return row

    # ---------------- announcements for users ----------------
    def _visible(conn, user):
        return conn.execute(
            """SELECT a.id, a.title, a.message, a.type, COALESCE(a.publish_at, a.created_at) AS at
               FROM announcements a
               WHERE a.status IN ('published','scheduled') AND COALESCE(a.publish_at, a.created_at) <= NOW()
                 AND (a.expires_at IS NULL OR a.expires_at > NOW()) AND a.send_in_app
                 AND ('all' = ANY(a.audience) OR %(plan)s = ANY(a.audience))
                 AND (a.admin_id IS NULL OR a.admin_id = %(admin)s)
                 AND NOT EXISTS (SELECT 1 FROM announcement_views v WHERE v.announcement_id=a.id
                                 AND v.user_id=%(u)s AND v.dismissed_at IS NOT NULL)
               ORDER BY at DESC LIMIT 3""", {"plan": user.get("plan") or "Free Plan", "u": user["id"], "admin": user.get("admin_id")}).fetchall()

    @r.get("/api/announcements/active")
    def active_announcements(user=Depends(current_user)):
        if user["kind"] != "user":
            return []
        with pool.connection() as conn:
            rows = _visible(conn, user)
            for a in rows:
                conn.execute("INSERT INTO announcement_views (announcement_id, user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                             (a["id"], user["id"]))
        return rows

    @r.post("/api/announcements/{aid}/dismiss")
    def dismiss_announcement(aid: int, user=Depends(require_user)):
        with pool.connection() as conn:
            conn.execute("INSERT INTO announcement_views (announcement_id, user_id, dismissed_at) VALUES (%s,%s,NOW()) "
                         "ON CONFLICT (announcement_id, user_id) DO UPDATE SET dismissed_at=NOW()", (aid, user["id"]))
        return {"ok": True}

    # ---------------- support tickets (user side) ----------------
    def _my_ticket(conn, tid, user):
        t = conn.execute("SELECT * FROM support_tickets WHERE id=%s AND user_id=%s", (tid, user["id"])).fetchone()
        if not t:
            raise HTTPException(404, "Ticket not found.")
        return t

    @r.get("/api/support/tickets")
    def my_tickets(user=Depends(require_user)):
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT t.id, t.subject, t.category, t.priority, t.status, t.rating, t.created_at, t.updated_at, "
                "(SELECT COUNT(*) FROM ticket_messages m WHERE m.ticket_id=t.id AND NOT m.internal) AS messages "
                "FROM support_tickets t WHERE t.user_id=%s ORDER BY t.updated_at DESC", (user["id"],)).fetchall()
        return [{**t, "code": ticket_code(t["id"])} for t in rows]

    @r.post("/api/support/tickets")
    def create_ticket(body: TicketIn, user=Depends(require_user)):
        subject, msg = body.subject.strip(), body.message.strip()
        if not 4 <= len(subject) <= 160:
            raise HTTPException(400, "The subject must be 4 to 160 characters.")
        if not 5 <= len(msg) <= 5000:
            raise HTTPException(400, "Describe the problem in 5 to 5000 characters.")
        cat = body.category if body.category in TICKET_CATEGORIES else "general"
        pri = body.priority if body.priority in ("low", "medium", "high", "critical") else "medium"
        with pool.connection() as conn:
            n = conn.execute("SELECT COUNT(*) AS n FROM support_tickets WHERE user_id=%s AND created_at > NOW() - INTERVAL '1 hour'",
                             (user["id"],)).fetchone()["n"]
            if n >= 5:
                raise HTTPException(429, "You opened 5 tickets in the last hour. Please wait a little.")
            t = conn.execute("INSERT INTO support_tickets (user_id, subject, category, priority) VALUES (%s,%s,%s,%s) RETURNING id",
                             (user["id"], subject, cat, pri)).fetchone()
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_kind, author_id, body) VALUES (%s,'user',%s,%s)",
                         (t["id"], user["id"], msg))
            audit(conn, user["id"], "ticket_created", None, {"ticket": ticket_code(t["id"])})
            notify_admins(conn, "ticket", "support", None, f"New support ticket {ticket_code(t['id'])} from {user['name']}: {subject}", user_id=user["id"])
        return {"id": t["id"], "code": ticket_code(t["id"])}

    @r.get("/api/support/tickets/{tid}")
    def read_my_ticket(tid: int, user=Depends(require_user)):
        with pool.connection() as conn:
            t = _my_ticket(conn, tid, user)
            msgs = conn.execute(
                "SELECT m.id, m.author_kind, m.body, m.created_at, "
                "CASE WHEN m.author_kind='admin' THEN (SELECT adminfullname FROM admins s WHERE s.adminid=m.author_id) "
                "WHEN m.author_kind='superadmin' THEN (SELECT superadminfullname FROM superadmins s WHERE s.superadminid=m.author_id) "
                "ELSE (SELECT userfullname FROM users u WHERE u.userid=m.author_id) END AS author "
                "FROM ticket_messages m WHERE m.ticket_id=%s AND NOT m.internal ORDER BY m.created_at", (tid,)).fetchall()
        return {**t, "code": ticket_code(t["id"]), "messages": msgs}

    @r.post("/api/support/tickets/{tid}/messages")
    def reply_my_ticket(tid: int, body: MessageIn, user=Depends(require_user)):
        text = body.body.strip()
        if not 1 <= len(text) <= 5000:
            raise HTTPException(400, "Write a message (up to 5000 characters).")
        with pool.connection() as conn:
            t = _my_ticket(conn, tid, user)
            if t["status"] == "closed":
                raise HTTPException(409, "This ticket is closed. Open a new one.")
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_kind, author_id, body) VALUES (%s,'user',%s,%s)",
                         (tid, user["id"], text))
            conn.execute("UPDATE support_tickets SET updated_at=NOW(), status=CASE WHEN status='resolved' THEN 'open' ELSE status END "
                         "WHERE id=%s", (tid,))
            if t["assigned_admin_id"]:
                notify(conn, "admin", t["assigned_admin_id"], "ticket", "support", None,
                       f"{user['name']} replied on ticket {ticket_code(tid)}", user_id=user["id"])
            else:
                notify_admins(conn, "ticket", "support", None, f"{user['name']} replied on ticket {ticket_code(tid)}", user_id=user["id"])
        return {"ok": True}

    @r.post("/api/support/tickets/{tid}/rate")
    def rate_ticket(tid: int, body: RateIn, user=Depends(require_user)):
        if not 1 <= body.rating <= 5:
            raise HTTPException(400, "Rating must be 1 to 5.")
        with pool.connection() as conn:
            t = _my_ticket(conn, tid, user)
            if t["status"] not in ("resolved", "closed"):
                raise HTTPException(409, "You can rate a ticket after it is resolved.")
            conn.execute("UPDATE support_tickets SET rating=%s WHERE id=%s", (body.rating, tid))
        return {"ok": True}

    @r.post("/api/support/tickets/{tid}/close")
    def close_my_ticket(tid: int, user=Depends(require_user)):
        with pool.connection() as conn:
            _my_ticket(conn, tid, user)
            conn.execute("UPDATE support_tickets SET status='closed', resolved_at=COALESCE(resolved_at, NOW()), updated_at=NOW() "
                         "WHERE id=%s", (tid,))
        return {"ok": True}

    return r
