"""Excel reports about posts and users (Part D for the Super Admin, Part F for each admin).

One report day is one calendar day in India: 00:00:00 to 23:59:59 (REPORT_UTC_OFFSET in .env, default +05:30).
A post belongs to the day of its FIRST posting (content_jobs.first_publish_at). That time is written once and never
changes, also when a failed platform is tried again later, so every post is in exactly one daily report.

The first sheet has every post with any activity in these days: made, sent, approved, rejected, posted, failed or deleted.
Only a post that was really posted counts as published, and only on the day of its first posting. A deleted post stays in the
report, because the app keeps a short copy of it in the audit log (snapshot).

The Super Admin's file has every admin. An admin's file has only that admin's users.
"""
import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response

import business
import xlsx
from accounts import admin_id_of, is_super
from media import FORMATS

PLATFORM_NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube", "linkedin": "LinkedIn",
                  "x": "X (Twitter)", "tiktok": "TikTok"}
APPROVAL = {"draft": "Not sent yet", "generating": "Not sent yet", "failed": "Not sent yet",
            "pending_approval": "Waiting for approval", "rejected": "Rejected by admin"}
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_DAYS = 92
# The first sheet, one line for each post, in the order in which people read it: who, what, was it posted, where, why not
POST_COLS = ["No.", "Post ID", "Super Admin ID", "Admin", "Admin ID", "User", "User ID", "Business", "What was created", "Title", "Created on",
             "Approval", "Posted?", "Platforms", "Posted on", "ID on the platform", "Failure reason", "What to do"]
WHAT_TO_DO = (      # words in the reason -> one simple step. The first match counts
    (r"no social media account|not connected|test mode only", "Open Integrations and connect the account, then press Post now."),
    (r"sign-in|token|expired|session|OAuth|permission|HTTP 40[13]\b|not authori[sz]ed|password", "The user opens Integrations, presses Disconnect and Connect for this account, then Post now."),
    (r"PUBLIC_BASE_URL|ffmpeg|\.env|API key", "The Super Admin corrects this setting (see the book, chapter .env), then Post now."),
    (r"credit|balance|free amount|used up", "The Super Admin checks the credits and keys on AI Models."),
    (r"backend stopped", "First look at the account. Press Post now only when the post is not there."),
    (r"busy|overloaded|too slow|took (?:too long|longer)|could not be reached|HTTP 5\d\d|HTTP 429|try again in", "Nothing is wrong with the post. Try again in a few minutes."),
    (r"limit|quota|too many", "Wait until the next day, then press Post now."),
    (r"image|video|picture|format|size|aspect", "Make the post again, or choose another picture or video."),
)


def file_name(d1: date, d2: date) -> str:
    a, b = d1.strftime("%d-%m-%Y"), d2.strftime("%d-%m-%Y")
    return f"{a} Daily Report.xlsx" if d1 == d2 else f"{a} to {b} Report.xlsx"


def publishing_status(p: dict) -> str:
    ok, bad, test = p["ok"], p["bad"], p["test"]
    if ok + bad:
        done = "Published (test mode)" if test and test == ok else "Published"
        return done if not bad else ("Failed" if not ok else "Partly published")
    if p["status"] in ("approved", "publishing"):
        if p["scheduled_at"] and p["scheduled_at"] > datetime.now(timezone.utc):
            return "Scheduled"
        return "Waiting to post"
    return "Not published"


def advice(reason: str) -> str:
    return next((text for words, text in WHAT_TO_DO if re.search(words, reason, re.I)), "Read the reason, correct the post and send it again.") if reason else ""


def asked(r: dict) -> str:
    """The user's own words, without the line that brands.py adds."""
    return (r["instruction"] or "").split("\nThis post is for ")[0].strip()[:120]


def created(r: dict) -> str:
    """What the user made, for example: Reel (1 video), Carousel (3 pictures)."""
    n = [f"{r[k]} {word}{'' if r[k] == 1 else 's'}" for k, word in (("images", "picture"), ("videos", "video")) if r[k]]
    kind = FORMATS.get(r.get("post_format") or "", "Post")
    return f"{kind} ({' and '.join(n)})" if n else f"{kind} (nothing was made)"


def posted(r: dict) -> str:
    """The one word everybody looks for."""
    if r["deleted_at"] and not r["ok"]:
        return "No, deleted"
    if r["ok"]:
        return ("Yes" if not r["bad"] else "Partly") + (" (test mode)" if r["test"] == r["ok"] else "")
    if r["status"] == "failed" and not r["bad"]:
        return "Not made"
    return "Failed" if r["bad"] else "No, scheduled" if r["publishing"] == "Scheduled" else "No"


def posts(conn, d1: date, d2: date, aid: int | None = None, *, admin_id: int | None = None, business_type: str | None = None,
          business_id: int | None = None, user_id: int | None = None, platform: str | None = None,
          posted_only: bool = False, job_ids: list[int] | None = None) -> list[dict]:
    """One dict per post that was made, sent, answered or posted in these days (posted_only: first posted in these days)."""
    a, b = business._bounds(d1)[0], business._bounds(d2)[1]
    p = {"a": a, "b": b, "aid": aid, "adm": admin_id, "bt": business_type or None, "bid": business_id, "uid": user_id,
         "pf": platform or None}
    span = lambda c: f"(j.{c} >= %(a)s AND j.{c} < %(b)s)"
    when = span("first_publish_at") if posted_only else \
        "(" + " OR ".join(span(c) for c in ("created_at", "submitted_at", "decided_at", "first_publish_at")) + ")"
    if job_ids is not None:      # these posts, whatever their day is
        when, p["ids"] = "j.id = ANY(%(ids)s)", job_ids
    rows = conn.execute(f"""
        SELECT * FROM (
          SELECT j.id, j.status, (SELECT COUNT(*) FROM platform_posts k WHERE k.job_id=j.id AND k.status='skipped') AS skipped, j.seo_title, j.description, j.instruction, j.post_format, j.rejection_reason, j.scheduled_at, j.scheduled_platform,
                 j.created_at, j.submitted_at, j.decided_at, j.first_publish_at, u.userid, u.userfullname, u.adminid,
                 a.adminfullname, a.superadminid,
                 COALESCE((SELECT array_agg(DISTINCT x.id) FROM brands br JOIN admin_businesses x ON x.id=br.business_id
                           WHERE br.id = ANY(j.brand_ids)), ARRAY[u.business_id]) AS bids,
                 COALESCE((SELECT string_agg(DISTINCT br.name, ', ') FROM brands br WHERE br.id = ANY(j.brand_ids)), ub.name) AS business,
                 COALESCE((SELECT array_agg(DISTINCT br.category) FROM brands br WHERE br.id = ANY(j.brand_ids)),
                          ARRAY[ub.business_type]) AS types,
                 COALESCE((SELECT string_agg(DISTINCT x.type_name, ', ') FROM brands b JOIN admin_businesses x ON x.id = b.business_id
                               WHERE b.id = ANY(j.brand_ids) AND x.business_type = 'other' AND x.type_name <> ''), ub.type_name) AS type_name,
                 (SELECT COUNT(*) FROM assets s WHERE s.job_id=j.id AND s.kind='image') AS images,
                 (SELECT COUNT(*) FROM assets s WHERE s.job_id=j.id AND s.kind='video') AS videos,
                 CASE WHEN j.status='failed' THEN (SELECT st.output->>'error' FROM job_steps st WHERE st.job_id=j.id AND st.status='failed'
                      ORDER BY st.tool_name='agent_error', st.step_no DESC LIMIT 1) END AS make_error,
                 COALESCE((SELECT jsonb_agg(jsonb_build_object('platform', pp.platform, 'account', pp.account_name,
                           'business', pp.brand_name, 'status', pp.status, 'error', pp.error, 'link', pp.external_id,
                           'at', COALESCE(pp.attempted_at, pp.posted_at, pp.created_at)) ORDER BY pp.id)
                           FROM platform_posts pp WHERE pp.job_id=j.id AND pp.status <> 'skipped'), '[]'::jsonb) AS results
          FROM content_jobs j JOIN users u ON u.userid=j.owner_id LEFT JOIN admins a ON a.adminid=u.adminid
          LEFT JOIN admin_businesses ub ON ub.id=u.business_id
          WHERE {when} AND (%(aid)s::bigint IS NULL OR u.adminid=%(aid)s) AND (%(adm)s::bigint IS NULL OR u.adminid=%(adm)s)
            AND (%(uid)s::bigint IS NULL OR u.userid=%(uid)s)
        ) t
        WHERE (%(bt)s::text IS NULL OR %(bt)s = ANY(t.types)) AND (%(bid)s::bigint IS NULL OR %(bid)s = ANY(t.bids))
          AND (%(pf)s::text IS NULL OR t.results @> jsonb_build_array(jsonb_build_object('platform', %(pf)s::text)))
        ORDER BY COALESCE(t.first_publish_at, t.submitted_at, t.created_at), t.id""", p).fetchall()
    out = []
    for r in rows:
        r = dict(r)
        res = [x for x in r["results"] if not platform or x["platform"] == platform]
        r["results"] = res
        r["ok"] = sum(1 for x in res if x["status"] in ("posted", "simulated"))
        r["test"] = sum(1 for x in res if x["status"] == "simulated")
        r["bad"] = sum(1 for x in res if x["status"] == "failed")
        r["code"] = f"POST-{100000 + r['id']}"
        r["publishing"] = publishing_status(r)
        r["approval"] = APPROVAL.get(r["status"], "Approved")
        r["type_label"] = ", ".join(business.label(t, r["type_name"]) for t in (r["types"] or []) if t)
        r["platforms"] = ", ".join(dict.fromkeys(PLATFORM_NAMES.get(x["platform"], x["platform"]) for x in res))
        r["reason"] = "; ".join(f"{PLATFORM_NAMES.get(x['platform'], x['platform'])}: {x['error']}"
                                for x in res if x["status"] == "failed" and x["error"]) \
            or (r["rejection_reason"] if r["status"] == "rejected" else r["make_error"]) or ""
        if r["status"] == "approved" and r["skipped"] and not r["ok"] + r["bad"]:      # the queue tried it, but there was no account
            r["publishing"], r["reason"] = "Not published", r["reason"] or "No social media account is connected for this business."
        r["deleted_at"] = None
        r["posted_here"] = bool(r["first_publish_at"] and a <= r["first_publish_at"] < b)
        out.append(r)
    return out


KEPT = ("status", "description", "userid", "userfullname", "adminid", "adminfullname", "superadminid", "business", "types", "bids",
        "images", "videos", "results", "ok", "bad", "test", "publishing", "approval", "type_label", "platforms", "reason",
        "rejection_reason", "scheduled_platform", "post_format")
TIMES = ("created_at", "submitted_at", "decided_at", "first_publish_at", "scheduled_at")


def snapshot(conn, job_id: int) -> dict:
    """What the audit log keeps about a post before it is deleted, so the reports of its days stay complete."""
    today = business.today_local()
    row = next(iter(posts(conn, today, today, job_ids=[job_id])), None)
    if not row:
        return {}
    text = {"title": row["seo_title"], "instruction": (row["instruction"] or "")[:200]}
    return {**{k: row[k] for k in KEPT}, **text, "description": (row["description"] or "")[:400],
            **{k: row[k].isoformat() if row[k] else None for k in TIMES}}


def deleted_posts(conn, d1: date, d2: date, aid: int | None = None, *, admin_id: int | None = None, business_type: str | None = None,
                  business_id: int | None = None, user_id: int | None = None, platform: str | None = None) -> list[dict]:
    """The same dicts as posts(), for posts that were deleted later. Posts deleted before the app kept a copy have fewer facts."""
    a, b = business._bounds(d1)[0], business._bounds(d2)[1]
    logs = conn.execute("""
        SELECT l.created_at, l.detail, u.userid, u.userfullname, a.adminid, a.adminfullname, a.superadminid, u.business_id,
               ub.name AS business, ub.business_type, ub.type_name
        FROM audit_log l LEFT JOIN users u ON u.userid=COALESCE((l.detail->'post'->>'userid')::bigint, l.actor_id)
        LEFT JOIN admins a ON a.adminid=u.adminid LEFT JOIN admin_businesses ub ON ub.id=u.business_id
        WHERE l.action='job_deleted' AND l.created_at >= %s ORDER BY l.created_at""", (a,)).fetchall()
    current = {x["id"]: x for x in conn.execute("SELECT id, name, business_type, type_name FROM admin_businesses").fetchall()} if logs else {}
    out = []
    for x in logs:
        kept = (x["detail"] or {}).get("post") or {}
        r = {"status": "draft", "description": "", "types": [x["business_type"]], "bids": [x["business_id"]], "images": 0, "videos": 0,
             "results": [], "ok": 0, "bad": 0, "test": 0, "publishing": "Not published", "approval": "Not known", "platforms": "",
             "reason": "", "rejection_reason": None, "scheduled_platform": None, "instruction": "",
             "type_label": business.label(x["business_type"], x["type_name"]) if x["business_type"] else "",
             **{k: x[k] for k in ("userid", "userfullname", "adminid", "adminfullname", "superadminid", "business")}, **kept}
        now = [current[i] for i in (r["bids"] or []) if i in current]
        if now:      # a changed business name or type shows here too, the same as for posts that still exist
            r["business"], r["types"] = ", ".join(n["name"] for n in now), [n["business_type"] for n in now]
            r["type_label"] = ", ".join(dict.fromkeys(business.label(n["business_type"], n["type_name"]) for n in now))
        for k in TIMES:
            r[k] = datetime.fromisoformat(kept[k]) if kept.get(k) else None
        r["id"] = (x["detail"] or {}).get("job_id") or 0
        r["code"], r["seo_title"] = f"POST-{100000 + r['id']}", (x["detail"] or {}).get("title")
        r["deleted_at"] = x["created_at"]
        if not any(r[k] and a <= r[k] < b for k in ("created_at", "submitted_at", "decided_at", "first_publish_at", "deleted_at")):
            continue
        if (aid and r["adminid"] != aid) or (admin_id and r["adminid"] != admin_id) or (user_id and r["userid"] != user_id) \
                or (business_type and business_type not in (r["types"] or [])) or (business_id and business_id not in (r["bids"] or [])):
            continue
        if platform:
            r["results"] = [z for z in r["results"] if z["platform"] == platform]
            if not r["results"]:
                continue
            r["platforms"] = PLATFORM_NAMES.get(platform, platform)
            r["ok"] = sum(1 for z in r["results"] if z["status"] in ("posted", "simulated"))
            r["bad"] = sum(1 for z in r["results"] if z["status"] == "failed")
            r["test"] = sum(1 for z in r["results"] if z["status"] == "simulated")
        r["posted_here"] = bool(r["first_publish_at"] and a <= r["first_publish_at"] < b)
        out.append(r)
    return out


def day_rows(conn, d1: date, d2: date, aid: int | None = None, **filters) -> list[dict]:
    """Every post with activity in these days, the deleted ones too. This is what the page and the Excel both show."""
    rows = posts(conn, d1, d2, aid, **filters) + deleted_posts(conn, d1, d2, aid, **filters)
    rows.sort(key=lambda r: (r["created_at"] or r["deleted_at"], r["id"]))
    for r in rows:
        r["platforms"] = r["platforms"] or PLATFORM_NAMES.get(r["scheduled_platform"] or "", "Not posted yet")
        r["latest"], r["latest_at"] = latest(r)
        if re.search(r"write_copy|create_media|submit_for_approval", r["reason"]):      # a note from the agent to itself
            r["reason"] = "The agent could not finish this post. Make it again."
        r["created"], r["posted"], r["advice"] = created(r), posted(r), advice(r["reason"])
        r["links"] = "; ".join(f"{PLATFORM_NAMES.get(x['platform'], x['platform'])}: {x['link']}" for x in r["results"] if x.get("link"))
    return _mark(rows, d1, d2)


def latest(r: dict) -> tuple[str, datetime]:
    if r["deleted_at"]:
        return "Deleted", r["deleted_at"]
    steps = [("Making failed" if r["status"] == "failed" and not r["results"] else "Made", r["created_at"]),
             ("Sent for approval", r["submitted_at"]),
             ("Rejected by admin" if r["status"] == "rejected" else "Approved by admin" if r["approval"] == "Approved" else "Answered by admin",
              r["decided_at"]),
             (r["publishing"], r["first_publish_at"])]
    return max((s for s in steps if s[1]), key=lambda s: s[1])


def _details(r: dict) -> str:
    made = " + ".join(x for x in (f"{r['images']} image(s)" if r["images"] else "", f"{r['videos']} video(s)" if r["videos"] else "") if x)
    media = ": ".join(x for x in (FORMATS.get(r.get("post_format") or "", ""), made) if x)
    text = r["seo_title"] or (r["instruction"] or "")[:200]
    return text + (f"\n{r['description'][:400]}" if r["description"] else "") + (f"\n[{media}]" if media else "")


def _post_row(n: int, r: dict) -> list:
    return [n, r["code"], r["superadminid"], r["adminfullname"] or "No admin", r["adminid"], r["userfullname"], r["userid"], r["business"], r["created"],
            r["seo_title"] or asked(r), business._loc(r["created_at"]), r["approval"], r["posted"], r["platforms"],
            business._loc(r["first_publish_at"]) or "", r["links"], r["reason"], r["advice"]]


def counts(rows: list[dict]) -> dict:
    mine = [r for r in rows if r["posted_here"]]
    return {"posts": len(mine), "published": sum(1 for r in mine if r["ok"] and not r["bad"]),
            "partly": sum(1 for r in mine if r["ok"] and r["bad"]), "failed": sum(1 for r in mine if r["bad"] and not r["ok"]),
            "submitted": sum(1 for r in rows if r["submitted_in"]), "approved": sum(1 for r in rows if r["approved_in"]),
            "rejected": sum(1 for r in rows if r["rejected_in"]), "drafts": sum(1 for r in rows if r["created_in"]),
            "deleted": sum(1 for r in rows if r.get("deleted_in")), "users": len({r["userid"] for r in rows})}


def _mark(rows: list[dict], d1: date, d2: date) -> list[dict]:
    a, b = business._bounds(d1)[0], business._bounds(d2)[1]
    inside = lambda v: bool(v and a <= v < b)
    for r in rows:
        r["created_in"], r["submitted_in"] = inside(r["created_at"]), inside(r["submitted_at"])
        r["deleted_in"] = inside(r["deleted_at"])
        r["approved_in"] = inside(r["decided_at"]) and r["approval"] == "Approved"
        r["rejected_in"] = inside(r["decided_at"]) and r["status"] == "rejected"
    return rows


def post_sheets(conn, d1: date, d2: date, aid: int | None = None, **filters) -> list[tuple]:
    rows = day_rows(conn, d1, d2, aid, **filters)
    n, loc = counts(rows), business._loc
    shown = d1.strftime("%d-%m-%Y") + ("" if d1 == d2 else d2.strftime(" to %d-%m-%Y"))
    head = [["Report", f"{shown} Daily Report" if d1 == d2 else f"{shown} Report"],
            ["Time covered", "00:00:00 to 23:59:59 (India time)"]]
    if aid:
        adm = conn.execute("SELECT adminfullname FROM admins WHERE adminid=%s", (aid,)).fetchone()
        head.append(["Admin", f"{adm['adminfullname']} (ID {aid})" if adm else aid])
    if filters.get("admin_id"):
        head.append(["Only this admin ID", filters["admin_id"]])
    if filters.get("business_type"):
        head.append(["Only this business type", business.label(filters["business_type"])])
    if filters.get("business_id"):
        b = conn.execute("SELECT name FROM admin_businesses WHERE id=%s", (filters["business_id"],)).fetchone()
        head.append(["Only this business", b["name"] if b else filters["business_id"]])
    if filters.get("user_id"):
        head.append(["Only this user ID", filters["user_id"]])
    if filters.get("platform"):
        head.append(["Only this platform", PLATFORM_NAMES.get(filters["platform"], filters["platform"])])
    head += [["Posts in the first sheet", len(rows)], ["Posted (each counted once)", n["posts"]], ["  Published", n["published"]], ["  Partly published", n["partly"]],
             ["  Failed", n["failed"]], ["New posts made", n["drafts"]], ["Sent for approval", n["submitted"]],
             ["Approved", n["approved"]], ["Rejected by the admin", n["rejected"]], ["Deleted", n["deleted"]], ["Users with activity", n["users"]]]
    each = [[r["code"], loc(datetime.fromisoformat(x["at"])) if x["at"] else None, r["adminid"], r["userid"], r["userfullname"],
             x["business"] or r["business"], PLATFORM_NAMES.get(x["platform"], x["platform"]), x["account"],
             {"posted": "Published", "simulated": "Published (test mode)", "failed": "Failed"}.get(x["status"], x["status"]),
             x["error"] if x["status"] == "failed" else "", x["link"]] for r in rows if r["posted_here"] for x in r["results"]]
    allp = [[r["code"], r["adminid"], r["userid"], r["userfullname"], r["business"], r["type_label"], r["platforms"], _details(r),
             loc(r["created_at"]), loc(r["submitted_at"]), loc(r["decided_at"]), loc(r["first_publish_at"]), loc(r["deleted_at"]),
             r["approval"], r["publishing"], r["reason"]] for r in rows]
    people: dict[int, list] = {}
    for r in rows:
        u = people.setdefault(r["userid"], [r["adminid"], r["userid"], r["userfullname"], r["business"], r["type_label"], 0, 0, 0, 0, 0, 0, 0])
        for i, k in enumerate(("created_in", "submitted_in", "approved_in", "rejected_in"), 5):
            u[i] += int(r[k])
        u[9] += int(r["posted_here"] and r["ok"] > 0)
        u[10] += int(r["posted_here"] and r["bad"] > 0 and not r["ok"])
        u[11] += int(r["deleted_in"])
    empty = [""] * 9 + ["No post had any activity in this time."]
    word = lambda n, one, many: f"{n} {one if n == 1 else many}"
    first = {"title": f"SocialFlow report · {shown}", "note": f"{word(len(rows), 'post', 'posts')} · {n['published'] + n['partly']} posted · {n['failed']} failed · {sum(1 for r in rows if r['posted'] == 'Not made')} could not be made · {n['approved']} approved · "
             f"{n['rejected']} rejected · 00:00 to 23:59 India time"}
    return [
        ("Daily Report" if d1 == d2 else "Report", POST_COLS, [_post_row(i, r) for i, r in enumerate(rows, 1)] or [empty], first),
        ("Summary", ["Item", "Value"], head),
        ("All posts (every stage)", ["Post ID", "Admin ID", "User ID", "User name", "Business name", "Business type", "Platform",
                                     "Content/post details", "Made", "Sent for approval", "Approved or rejected", "Posted", "Deleted",
                                     "Approval status", "Publishing status", "Reason"], allp),
        ("Each platform", ["Post ID", "Time", "Admin ID", "User ID", "User name", "Business", "Platform", "Account", "Result",
                           "Failure reason", "Platform post ID"], each),
        ("Users in this report", ["Admin ID", "User ID", "User name", "Business name", "Business type", "Made", "Sent for approval",
                                  "Approved", "Rejected", "Posted", "Failed", "Deleted"], list(people.values())),
    ]


ACTIONS = {"job_created": "Post started", "job_deleted": "Post deleted", "job_submitted": "Post sent for approval",
           "job_approved": "Post approved", "job_rejected": "Post rejected", "job_posted": "Post sent to the platforms",
           "job_edited": "Post edited", "job_scheduled": "Post scheduled", "job_unscheduled": "Schedule removed",
           "reel_from_pictures": "Reel made from pictures", "draft_ready": "Draft ready", "media_selected": "Picture or video chosen", "viral_applied": "Viral version used",
           "viral_search": "Viral ideas searched", "business_updated": "Business changed", "report_downloaded": "Report downloaded",
           "daily_limits_updated": "Limits changed", "logo_uploaded": "Client logo added", "logo_removed": "Client logo removed", "user_login": "User signed in", "admin_login": "Admin signed in",
           "superadmin_login": "Super Admin signed in", "login_failed": "Sign-in failed"}


def action_label(action: str, detail: dict | None) -> str:
    d = detail or {}
    if action == "business_updated" and d.get("business_type") and \
            (d.get("old_type"), d.get("old_type_name") or "") != (d["business_type"], d.get("type_name") or ""):
        return "Business type changed"
    return ACTIONS.get(action, action.replace("_", " ").capitalize())


def action_details(detail: dict | None, job_id: int | None, business_name: str | None = None) -> str:
    """The audit log's details as one readable line."""
    d = {k: v for k, v in (detail or {}).items() if v not in (None, "", []) and not isinstance(v, dict)}
    post = job_id or d.pop("job_id", None)
    bits = [f"POST-{100000 + int(post)}"] if post else []
    if business_name and not d.get("name"):
        bits.append(f"Business: {business_name}")
    new, old = d.pop("business_type", None), d.pop("old_type", None)
    own, own_old = d.pop("type_name", None), d.pop("old_type_name", None)
    if new:
        was, now = business.label(old, own_old) if old else "", business.label(new, own)
        bits.append(f"Type: {was} to {now}" if was and was != now else f"Type: {now}")
    for k, v in d.items():
        bits.append(f"{k.replace('_', ' ').capitalize()}: {', '.join(str(x) for x in v) if isinstance(v, list) else v}")
    return " | ".join(bits)[:1000]


def action_sheet(conn, d1: date, d2: date, aid: int | None = None, *, admin_id: int | None = None, business_type: str | None = None,
                 business_id: int | None = None, user_id: int | None = None, platform: str | None = None) -> tuple:
    """Everything that was done in these days, like the Audit Logs page: sign-ins, posts, answers, business changes."""
    rows = conn.execute("""
        SELECT l.created_at, l.action, l.job_id, l.detail, l.ip, l.status, own.adminfullname AS admin, b.name AS business,
               COALESCE(u.userfullname, ad.adminfullname, s.superadminfullname, 'System') AS who,
               CASE WHEN l.actor_id IS NOT NULL THEN 'User' WHEN l.actor_admin_id IS NOT NULL THEN 'Admin'
                    WHEN l.actor_superadmin_id IS NOT NULL THEN 'Super Admin' ELSE 'System' END AS role,
               COALESCE(l.actor_id, l.actor_admin_id, l.actor_superadmin_id) AS id
        FROM audit_log l LEFT JOIN users u ON u.userid=l.actor_id LEFT JOIN admins ad ON ad.adminid=l.actor_admin_id
        LEFT JOIN superadmins s ON s.superadminid=l.actor_superadmin_id
        LEFT JOIN content_jobs j ON j.id=l.job_id LEFT JOIN users o ON o.userid=j.owner_id
        LEFT JOIN admin_businesses b ON b.id::text = l.detail->>'business_id'
        LEFT JOIN admins own ON own.adminid=COALESCE(l.admin_id, o.adminid, b.admin_id)
        LEFT JOIN users pu ON pu.userid=COALESCE(l.actor_id, j.owner_id) LEFT JOIN admin_businesses ub ON ub.id=pu.business_id
        WHERE l.created_at >= %(a)s AND l.created_at < %(b)s
          AND (%(aid)s::bigint IS NULL OR own.adminid=%(aid)s) AND (%(adm)s::bigint IS NULL OR own.adminid=%(adm)s)
          AND (%(uid)s::bigint IS NULL OR pu.userid=%(uid)s)
          AND (%(bid)s::bigint IS NULL OR %(bid)s IN (b.id, ub.id))
          AND (%(bt)s::text IS NULL OR %(bt)s IN (b.business_type, ub.business_type))
        ORDER BY l.created_at LIMIT 20000""",
        {"a": business._bounds(d1)[0], "b": business._bounds(d2)[1], "aid": aid, "adm": admin_id, "uid": user_id,
         "bid": business_id, "bt": business_type or None}).fetchall()
    return ("All actions", ["Time", "Who", "Role", "ID", "Admin", "Action", "Details", "Result", "IP address"],
            [[business._loc(r["created_at"]), r["who"], r["role"], r["id"], r["admin"], action_label(r["action"], r["detail"]),
              action_details(r["detail"], r["job_id"], r["business"]), r["status"].capitalize(), r["ip"]] for r in rows])


def user_sheets(conn, aid: int | None) -> list[tuple]:
    loc, p = business._loc, {"a": aid}
    today = business._bounds(business.today_local())[0]
    users = conn.execute("""
        SELECT a.superadminid, u.adminid, a.adminfullname, u.userid, u.userfullname, u.useremail, u.userphonenumber,
               b.name AS business, b.business_type, b.type_name, u.plan, u.status, u.restrict_generate, u.content_strikes, u.created_at, u.last_active_at,
               (SELECT COUNT(*) FROM platform_connections c WHERE c.user_id=u.userid) AS accounts,
               (SELECT COUNT(*) FROM content_jobs j WHERE j.owner_id=u.userid) AS posts,
               (SELECT COUNT(*) FROM content_jobs j WHERE j.owner_id=u.userid AND j.status='published') AS published,
               (SELECT COUNT(*) FROM content_jobs j WHERE j.owner_id=u.userid AND j.first_publish_at >= %(t)s) AS today
        FROM users u LEFT JOIN admins a ON a.adminid=u.adminid LEFT JOIN admin_businesses b ON b.id=u.business_id
        WHERE %(a)s::bigint IS NULL OR u.adminid=%(a)s ORDER BY u.adminid NULLS LAST, u.userid""", {**p, "t": today}).fetchall()
    biz = conn.execute("""SELECT b.admin_id, a.adminfullname, b.id, b.name, b.business_type, b.type_name, b.user_limit, b.status,
        (SELECT COUNT(*) FROM users u WHERE u.business_id=b.id) AS users FROM admin_businesses b JOIN admins a ON a.adminid=b.admin_id
        WHERE %(a)s::bigint IS NULL OR b.admin_id=%(a)s ORDER BY b.admin_id, b.id""", p).fetchall()
    n = lambda s: sum(1 for u in users if u["status"] == s)
    types: dict[str, int] = {}
    for u in users:
        t = business.label(u["business_type"], u["type_name"]) if u["business_type"] else "No business"
        types[t] = types.get(t, 0) + 1
    summary = [["Made on", loc(datetime.now(timezone.utc))], ["All users", len(users)], ["Active", n("active")], ["Waiting", n("pending")],
               ["Suspended", n("suspended")], ["Inactive", n("inactive")],
               ["Content tab frozen", sum(1 for u in users if u["restrict_generate"])], ["Businesses", len(biz)]]
    summary += [[f"Users in {t}", c] for t, c in sorted(types.items(), key=lambda x: -x[1])]
    sheets = [("Summary", ["Item", "Value"], summary)]
    if aid is None:
        admins = conn.execute("""SELECT a.superadminid, a.adminid, a.adminfullname, a.adminemail, a.is_active, a.created_at,
            (SELECT COUNT(*) FROM admin_businesses b WHERE b.admin_id=a.adminid) AS biz,
            (SELECT COUNT(*) FROM users u WHERE u.adminid=a.adminid) AS users,
            (SELECT COUNT(*) FROM users u WHERE u.adminid=a.adminid AND u.status='active') AS active
            FROM admins a ORDER BY a.adminid""").fetchall()
        sheets.append(("Admins", ["Super Admin ID", "Admin ID", "Admin name", "Email", "Status", "Businesses", "Users", "Active users", "Created"],
                       [[r["superadminid"], r["adminid"], r["adminfullname"], r["adminemail"], "Active" if r["is_active"] else "Switched off",
                         r["biz"], r["users"], r["active"], loc(r["created_at"])] for r in admins]))
    sheets += [
        ("Users", ["Super Admin ID", "Admin ID", "Admin name", "User ID", "User name", "Email", "Phone", "Business name", "Business type",
                   "Plan", "Status", "Content tab", "Content warnings", "Connected accounts", "All posts", "Published posts",
                   "Posted today", "Created", "Last active"],
         [[u["superadminid"], u["adminid"], u["adminfullname"], u["userid"], u["userfullname"], u["useremail"], u["userphonenumber"],
           u["business"], business.label(u["business_type"], u["type_name"]) if u["business_type"] else "", u["plan"], u["status"].title(),
           "Frozen" if u["restrict_generate"] else "Open", u["content_strikes"], u["accounts"], u["posts"], u["published"], u["today"],
           loc(u["created_at"]), loc(u["last_active_at"])] for u in users]),
        ("Businesses", ["Admin ID", "Admin name", "Business ID", "Business name", "Business type", "Users", "User limit", "Status"],
         [[b["admin_id"], b["adminfullname"], b["id"], b["name"], business.label(b["business_type"], b["type_name"]), b["users"], b["user_limit"],
           b["status"].title()] for b in biz])]
    return sheets


def _file(sheets: list, name: str) -> Response:
    return Response(xlsx.workbook(sheets), media_type=XLSX_TYPE, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _days(d1: str | None, d2: str | None) -> tuple[date, date]:
    try:
        a = date.fromisoformat(d1) if d1 else business.today_local() - timedelta(days=1)
        b = date.fromisoformat(d2) if d2 else a
    except ValueError:
        raise HTTPException(400, "Dates must look like 2026-12-31.")
    if b < a:
        a, b = b, a
    if (b - a).days >= MAX_DAYS:
        raise HTTPException(400, f"Choose at most {MAX_DAYS} days.")
    return a, b


def build_router(pool, current_user, audit) -> APIRouter:
    r = APIRouter(prefix="/api/admin/exports")

    def need_admin(user=Depends(current_user)):
        if user["kind"] != "admin":
            raise HTTPException(403, "Only admins can open this.")
        return user

    def picked(business_type: str | None = None, business_id: int | None = None, user_id: int | None = None,
               platform: str | None = None, admin_id: int | None = None) -> dict:
        return {"business_type": business_type or None, "business_id": business_id, "user_id": user_id,
                "platform": platform or None, "admin_id": admin_id}

    @r.get("/filters")
    def filters(user=Depends(need_admin)):
        aid = admin_id_of(user)
        with pool.connection() as conn:
            biz = conn.execute("SELECT id, admin_id, name, business_type AS type FROM admin_businesses "
                               "WHERE %(a)s::bigint IS NULL OR admin_id=%(a)s ORDER BY name", {"a": aid}).fetchall()
            users = conn.execute("SELECT userid AS id, userfullname AS name, adminid AS admin_id, business_id FROM users "
                                 "WHERE %(a)s::bigint IS NULL OR adminid=%(a)s ORDER BY userfullname", {"a": aid}).fetchall()
            admins = conn.execute("SELECT adminid AS id, adminfullname AS name FROM admins ORDER BY adminfullname").fetchall() if is_super(user) else []
        types = [{"key": k, "label": v} for k, v in business.TYPES if is_super(user) or k in {b["type"] for b in biz}]
        return {"businesses": biz, "users": users, "admins": admins, "types": types, "today": business.today_local().isoformat(),
                "platforms": [{"key": k, "label": v} for k, v in PLATFORM_NAMES.items()]}

    @r.get("/posts")
    def preview(day: str | None = None, to: str | None = None, f: dict = Depends(picked), user=Depends(need_admin)):
        a, b = _days(day, to)
        with pool.connection() as conn:
            rows = day_rows(conn, a, b, admin_id_of(user), **f)
        t = lambda v: v.isoformat() if v else None
        return {"day": a.isoformat(), "to": b.isoformat(), "counts": counts(rows), "total": len(rows), "file": file_name(a, b),
                "rows": [{"id": x["id"], "code": x["code"], "admin_id": x["adminid"], "admin": x["adminfullname"], "user_id": x["userid"],
                          "user": x["userfullname"], "business": x["business"], "type": x["type_label"], "platforms": x["platforms"],
                          "superadmin_id": x["superadminid"], "created": x["created"], "posted": x["posted"], "links": x["links"], "advice": x["advice"],
                          "title": x["seo_title"] or asked(x), "publishing": x["publishing"], "approval": x["approval"],
                          "reason": x["reason"], "latest": x["latest"], "latest_at": t(x["latest_at"]),
                          "created_at": t(x["created_at"]), "submitted_at": t(x["submitted_at"]), "decided_at": t(x["decided_at"]),
                          "posted_at": t(x["first_publish_at"])} for x in rows[-300:][::-1]]}

    @r.get("/posts.xlsx")
    def posts_xlsx(day: str | None = None, to: str | None = None, f: dict = Depends(picked), user=Depends(need_admin)):
        a, b = _days(day, to)
        with pool.connection() as conn:
            aid = admin_id_of(user)
            sheets = post_sheets(conn, a, b, aid, **f)
            sheets.insert(1, action_sheet(conn, a, b, aid, **f))      # an admin gets only their own actions and their users' actions
            audit(conn, user["id"], "report_downloaded", detail={"from": a.isoformat(), "to": b.isoformat(),
                                                                 **{k: v for k, v in f.items() if v}})
        return _file(sheets, file_name(a, b))

    @r.get("/users.xlsx")
    def users_xlsx(user=Depends(need_admin)):
        with pool.connection() as conn:
            sheets = user_sheets(conn, admin_id_of(user))
            audit(conn, user["id"], "users_exported")
        return _file(sheets, f"{business.today_local():%d-%m-%Y} Users.xlsx")

    return r
