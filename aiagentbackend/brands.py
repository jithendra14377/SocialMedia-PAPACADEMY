"""Businesses (brands) for clients who run more than one business.
 
Example: one client owns "Sri Homes" (real estate), "Amma's Kitchen" (food) and "Bright Academy" (education).
Each business has its own Instagram, Facebook, YouTube and LinkedIn accounts.
 
- Integrations: the client creates businesses and links every connected account to one business.
- Content page: the client picks the business, or leaves "Auto detect".
- Auto detect: business name in the prompt > the content type > the business keywords > the AI brain > the default business.
- Approval Workflows: the admin sees which business (and which accounts) the post goes to, and can change it.
- publisher.py posts only to the accounts of the chosen business(es).
 
A client with no businesses (or only one) works exactly like before: every connected account gets every post.
"""
import json
import re
 
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
 
from content_types import CONTENT_TYPES
from social_oauth import meta_mode
 
PLATFORM_NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube",
                  "linkedin": "LinkedIn", "x": "X (Twitter)", "tiktok": "TikTok"}
 
# Words that usually mean a post belongs to this kind of business. Keys are the content type keys.
CATEGORY_WORDS = {
    "real_estate": "real estate realty property properties flat flats apartment apartments villa villas plot plots land "
                   "house houses home homes bhk 1bhk 2bhk 3bhk 4bhk sqft sq.ft gated community rent lease resale builder "
                   "construction possession rera duplex penthouse commercial office space site venture layout",
    "food": "food restaurant cafe café hotel kitchen menu dish dishes biryani dosa idli coffee tea chai pizza burger "
            "breakfast lunch dinner snacks sweets bakery cake meal meals recipe taste tasty delicious spicy veg non-veg "
            "thali catering takeaway delivery buffet chef cuisine dessert juice",
    "education": "course courses class classes coaching academy institute school college university admission admissions "
                 "student students exam exams training tuition learn learning teacher teachers syllabus batch batches "
                 "certificate certification degree online-class workshop bootcamp education study scholarship",
    "fashion": "fashion clothing clothes dress dresses saree sarees kurta shirt shirts jeans boutique collection wear "
               "outfit style designer jewellery jewelry footwear shoes",
    "fitness": "gym fitness workout yoga trainer exercise diet weight muscle cardio zumba health wellness",
    "tech": "software app apps website tech technology ai cloud saas digital it laptop mobile gadget coding developer "
            "startup",
    "travel": "travel trip tour tours holiday vacation resort hotel booking package packages destination trek beach",
    "product": "product products buy shop store sale offer discount price launch order",
    "events": "event events wedding party celebration festival concert conference meetup launch-event decoration",
    "jobs": "job jobs hiring vacancy vacancies recruitment career careers apply resume interview walk-in",
    "nature": "wildlife nature forest animal animals jungle safari",
}


def _category_words(category: str) -> list[str]:
    if category in CATEGORY_WORDS:
        return CATEGORY_WORDS[category].split()
    from topics import OWN              # the newer types have their words there
    return sorted(OWN.get(category, set()))


GENERIC = {"the", "and", "pvt", "ltd", "private", "limited", "company", "co", "business", "group", "services", "service",
           "india", "solutions", "enterprises", "official", "store", "shop", "my", "our", "for", "of", "new"}
 
WORD_RE = re.compile(r"[\w.'’-]+", re.UNICODE)
 
 
def _norm(s: str) -> str:
    return " " + " ".join(w.strip(".'’-") for w in WORD_RE.findall((s or "").lower())) + " "
 
 
def _has(text: str, phrase: str) -> bool:
    phrase = _norm(phrase).strip()
    return bool(phrase) and f" {phrase} " in text
 
 
def category_options() -> list[dict]:
    opts = [{"key": k, "label": v["label"]} for k, v in CONTENT_TYPES.items() if k != "auto"]
    return opts + [{"key": "other", "label": "Other"}]
 
 
# ---------------- reading ----------------
def user_brands(conn, user_id: int) -> list[dict]:
    """The user's businesses. A user under an admin sees only the businesses the Super Admin allows (business.py)."""
    import business
    ok = business.allowed_brand_ids(conn, user_id)
    if ok is None:
        return conn.execute(
            "SELECT id, name, category, keywords, is_default FROM brands WHERE user_id=%s ORDER BY LOWER(name)",
            (user_id,)).fetchall()
    return conn.execute(
        "SELECT id, name, category, keywords, is_default FROM brands WHERE user_id=%s AND id = ANY(%s) ORDER BY LOWER(name)",
        (user_id, ok)).fetchall()
 
 
def _job(conn, job_id: int) -> dict | None:
    return conn.execute(
        "SELECT id, owner_id, status, instruction, user_prompt, content_type, seo_title, description, hashtags, "
        "brand_ids, brand_source, brand_reason FROM content_jobs WHERE id=%s", (job_id,)).fetchone()
 
 
# ---------------- auto detect ----------------
def score(brands: list[dict], job: dict) -> list[tuple[int, dict, list[str]]]:
    """Points for each business. The user's own words count most; the AI's title and description help."""
    own = _norm(job.get("user_prompt") or job.get("instruction") or "")
    made = _norm(" ".join([job.get("seo_title") or "", job.get("description") or "",
                           " ".join(h.lstrip("#") for h in (job.get("hashtags") or []))]))
    out = []
    for b in brands:
        pts, why = 0, []
        name = b["name"]
        if _has(own, name) or _has(own, name.replace(" ", "")):
            pts += 20; why.append(f'the prompt names "{name}"')
        elif _has(made, name):
            pts += 8; why.append(f'the post text names "{name}"')
        else:
            parts = [w for w in _norm(name).split() if len(w) >= 4 and w not in GENERIC]
            hit = [w for w in parts if f" {w} " in own]
            if hit:
                pts += 6; why.append(f'the prompt says "{hit[0]}"')
        ct = job.get("content_type") or "auto"
        if ct != "auto" and ct == b["category"]:
            pts += 6; why.append(f"content type is {CONTENT_TYPES.get(ct, {}).get('label', ct)}")
        kws = [k.strip() for k in (b["keywords"] or "").split(",") if k.strip()]
        k_own = [k for k in kws if _has(own, k)]
        k_made = [k for k in kws if k not in k_own and _has(made, k)]
        if k_own or k_made:
            pts += 4 * len(k_own) + 2 * len(k_made); why.append("keywords: " + ", ".join((k_own + k_made)[:3]))
        words = _category_words(b["category"])
        c_own = {w for w in words if f" {w} " in own}
        c_made = {w for w in words if w not in c_own and f" {w} " in made}
        if c_own or c_made:
            pts += min(9, 3 * len(c_own) + len(c_made))
            why.append(f"words like \"{sorted(c_own or c_made)[0]}\" fit {CONTENT_TYPES.get(b['category'], {}).get('label', b['category'])}")
        out.append((pts, b, why))
    out.sort(key=lambda t: -t[0])
    return out
 
 
def ask_brain(brands: list[dict], job: dict) -> list[int]:
    """Tie-breaker: ask the AI brain (the same free text models the agent uses). Returns [] when unsure."""
    try:
        from openai import OpenAI
        from agent import awake_brains, tired
        lst = "\n".join(f'{b["id"]}: {b["name"]} ({CONTENT_TYPES.get(b["category"], {}).get("label", b["category"])}'
                        + (f'; keywords: {b["keywords"]}' if b["keywords"] else "") + ")" for b in brands)
        post = (f"User request: {(job.get('user_prompt') or job.get('instruction') or '')[:1500]}\n"
                f"Title: {job.get('seo_title') or ''}\nDescription: {(job.get('description') or '')[:800]}")
        msg = ("A client runs these businesses:\n" + lst + "\n\nWhich business is this social media post for?\n\n" + post +
               '\n\nAnswer ONLY with JSON like {"ids": [2]}. Use several ids only if the post is clearly for several. '
               'Use {"ids": []} if you cannot tell.')
        for b in awake_brains():
            for m in b["models"][:1]:
                try:
                    c = OpenAI(api_key=b["key"], base_url=b["url"], timeout=25.0, max_retries=0)
                    r = c.chat.completions.create(model=m, messages=[{"role": "user", "content": msg}], temperature=0)
                    found = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
                    ids = json.loads(found.group(0)).get("ids", []) if found else []
                    valid = {b2["id"] for b2 in brands}
                    return [int(i) for i in ids if str(i).isdigit() and int(i) in valid]
                except Exception as e:
                    tired(m, e)
                    print(f"[brands] brain {b['idx']} could not pick a business: {type(e).__name__}")
    except Exception as e:
        print(f"[brands] brain tie-breaker skipped: {e!r}")
    return []
 
 
def detect(brands: list[dict], job: dict, use_brain: bool = True) -> tuple[list[int], str]:
    """Returns (business ids, reason). ([], reason) means: could not decide, someone must pick."""
    if not brands:
        return [], "no businesses"
    if len(brands) == 1:
        return [brands[0]["id"]], "the only business"
    ranked = score(brands, job)
    named = [b for p, b, w in ranked if any(x.startswith(("the prompt names", "the post text names")) for x in w)
             and p >= 20]
    if len(named) >= 2:  # "post this for Sri Homes and Bright Academy"
        return [b["id"] for b in named], "the prompt names " + " and ".join(b["name"] for b in named)
    top, second = ranked[0], ranked[1]
    if top[0] >= 3 and top[0] >= second[0] + 3:
        return [top[1]["id"]], "; ".join(top[2])
    if use_brain:
        ids = ask_brain(brands, job)
        if ids:
            names = ", ".join(b["name"] for b in brands if b["id"] in ids)
            return ids, f"the AI read the post and picked {names}"
    default = [b for b in brands if b["is_default"]]
    if default:
        return [default[0]["id"]], "default business (the agent could not tell)"
    return [], "the agent could not tell which business this is for"
 
 
def refresh_auto(pool, job_id: int, use_brain: bool = True) -> None:
    """Detect again unless the user or the admin already chose. Call it when the user sends the post for approval."""
    with pool.connection() as conn:
        job = _job(conn, job_id)
        if not job or job["brand_source"] in ("user", "admin"):
            return
        brands = user_brands(conn, job["owner_id"])
    ids, why = detect(brands, job, use_brain)
    with pool.connection() as conn:
        conn.execute("UPDATE content_jobs SET brand_ids=%s, brand_source='auto', brand_reason=%s WHERE id=%s "
                     "AND brand_source='auto'", (ids, why[:300], job_id))
 
 
def targets(conn, job_id: int) -> dict:
    """Which businesses and which accounts a post goes to. Used by the pages and by publisher.py."""
    job = _job(conn, job_id)
    brands = user_brands(conn, job["owner_id"])
    accounts = conn.execute(
        "SELECT c.id, c.user_id, c.platform, c.account_name, c.mode, c.token_enc, c.refresh_enc, c.expires_at, "
        "c.external_id, c.brand_id, b.name AS brand_name FROM platform_connections c "
        "LEFT JOIN brands b ON b.id = c.brand_id WHERE c.user_id=%s ORDER BY c.platform, c.id",
        (job["owner_id"],)).fetchall()
    import business
    if business.allowed_brand_ids(conn, job["owner_id"]) is not None:
        # under an admin: only accounts linked to an allowed business (never one of another business)
        accounts = [a for a in accounts if any(b["id"] == a["brand_id"] for b in brands)]
    ids = [i for i in (job["brand_ids"] or []) if any(b["id"] == i for b in brands)]
    if len(brands) <= 1:
        # No businesses (or just one): every connected account, exactly like before this update
        chosen, picked, need = brands, accounts, False
        reason = job["brand_reason"] or ("the only business" if brands else "all connected accounts")
    else:
        chosen = [b for b in brands if b["id"] in ids]
        picked = [a for a in accounts if a["brand_id"] in ids]
        need = not chosen
        reason = job["brand_reason"] or ""
    return {
        "job": job, "brands": brands, "chosen": chosen, "accounts": picked, "needs_choice": need,
        "source": job["brand_source"], "reason": reason,
        "unassigned": [a for a in accounts if a["brand_id"] is None] if len(brands) > 1 else [],
    }
 
 
def public_targets(t: dict) -> dict:
    """targets() without tokens, for the browser."""
    acc = lambda a: {"id": a["id"], "platform": a["platform"], "account_name": a["account_name"], "mode": a["mode"],
                     "brand_id": a["brand_id"], "brand_name": a["brand_name"]}
    br = lambda b: {"id": b["id"], "name": b["name"], "category": b["category"], "is_default": b["is_default"]}
    return {"brands": [br(b) for b in t["brands"]], "chosen": [br(b) for b in t["chosen"]],
            "accounts": [acc(a) for a in t["accounts"]], "needs_choice": t["needs_choice"],
            "source": t["source"], "reason": t["reason"], "unassigned": [acc(a) for a in t["unassigned"]]}
 
 
def apply_brand_choice(conn, job_id: int, user_id: int, choice: str) -> None:
    """Content page: brand_id form field. 'auto' (default), 'all', or a business id.
    Picking a business also sets the content type (if it was Auto) and tells the agent the business name."""
    choice = (choice or "auto").strip()
    if choice == "auto":
        return
    brands = user_brands(conn, user_id)
    if choice == "all":
        picked = brands
    else:
        picked = [b for b in brands if str(b["id"]) == choice]
    if not picked:
        return  # unknown id: stay on Auto detect
    conn.execute("UPDATE content_jobs SET brand_ids=%s, brand_source='user', brand_reason=%s WHERE id=%s",
                 ([b["id"] for b in picked], "chosen by the user", job_id))
    if len(picked) == 1:
        b = picked[0]
        conn.execute(
            "UPDATE content_jobs SET instruction = instruction || %s, "
            "content_type = CASE WHEN content_type='auto' AND %s THEN %s ELSE content_type END WHERE id=%s",
            (f'\nThis post is for the business "{b["name"]}".',
             b["category"] in CONTENT_TYPES and b["category"] != "auto", b["category"], job_id))
 
 
def set_job_brands(conn, job_id: int, owner_id: int, ids: list[int], source: str) -> None:
    """Admin (or the author before approval) picks the business(es). An empty list = back to Auto detect."""
    own = {b["id"] for b in user_brands(conn, owner_id)}
    bad = [i for i in ids if i not in own]
    if bad:
        raise HTTPException(400, "That business does not belong to this user.")
    if ids:
        conn.execute("UPDATE content_jobs SET brand_ids=%s, brand_source=%s, brand_reason=%s WHERE id=%s",
                     (sorted(set(ids)), source, f"chosen by the {'admin' if source == 'admin' else 'user'}", job_id))
    else:
        conn.execute("UPDATE content_jobs SET brand_ids='{}', brand_source='auto', brand_reason=NULL WHERE id=%s",
                     (job_id,))
 
 
# ---------------- routes ----------------
class BrandIn(BaseModel):
    name: str
    category: str = "other"
    keywords: str = ""
    is_default: bool = False
 
 
class AssignIn(BaseModel):
    brand_id: int | None = None
 
 
class ConnectIn(BaseModel):
    account_name: str
    brand_id: int | None = None
 
 
class JobBrandsIn(BaseModel):
    brand_ids: list[int] = []
 
 
def build_router(pool, require_user, current_user, audit, publish_mode, oauth_ready, platforms) -> APIRouter:
    r = APIRouter()
 
    def clean(body: BrandIn) -> tuple[str, str, str]:
        name = re.sub(r"\s+", " ", body.name).strip()
        if not 2 <= len(name) <= 80:
            raise HTTPException(400, "Business name: 2 to 80 characters.")
        cat = body.category if body.category in CONTENT_TYPES and body.category != "auto" else "other"
        kws = ", ".join(dict.fromkeys(k.strip().lower() for k in body.keywords.split(",") if k.strip()))[:500]
        return name, cat, kws
 
    def own_brand(conn, uid: int, bid: int) -> dict:
        b = conn.execute("SELECT id FROM brands WHERE id=%s AND user_id=%s", (bid, uid)).fetchone()
        if not b:
            raise HTTPException(404, "Business not found.")
        return b
 
    # ----- businesses -----
    @r.get("/api/brands")
    def list_brands(user=Depends(require_user)):
        import business
        with pool.connection() as conn:
            ok = business.allowed_brand_ids(conn, user["id"])
            rows = conn.execute(
                "SELECT b.id, b.name, b.category, b.keywords, b.is_default, b.business_id, "
                "(SELECT COUNT(*) FROM platform_connections c WHERE c.brand_id=b.id) AS accounts "
                "FROM brands b WHERE b.user_id=%s ORDER BY b.is_default DESC, LOWER(b.name)", (user["id"],)).fetchall()
            st = business.user_state(conn, user["id"]) if ok is not None else None
        if ok is not None:
            rows = [x for x in rows if x["id"] in ok]
        return {"brands": rows, "categories": category_options(), "managed": ok is not None,
                "business": None if st is None else {
                    "admin_name": st["admin_name"], "primary": st["primary"], "active": st["active"],
                    "restrict_integrate": st["restrict_integrate"], "strikes": st["strikes"], "strike_limit": st["strike_limit"],
                    "types": [{"key": k, "label": v} for k, v in business.TYPES]}}
 
    @r.post("/api/brands")
    def create_brand(body: BrandIn, user=Depends(require_user)):
        name, cat, kws = clean(body)
        import business
        with pool.connection() as conn:
            st = business.user_state(conn, user["id"])
        if st.get("managed"):
            n, auto = business.record(st, "business_create", {"what": name, "detected_label": business.label(cat)},
                                      "restrict_integrate")
            raise business.blocked(st, "integration", "Your businesses are set by the Super Admin, so you can't add one here. "
                                                      "Ask the Super Admin for permission to use another business.",
                                   detected=cat, strikes=n, restricted=auto)
        with pool.connection() as conn:
            if conn.execute("SELECT 1 FROM brands WHERE user_id=%s AND LOWER(name)=LOWER(%s)", (user["id"], name)).fetchone():
                raise HTTPException(409, "You already have a business with this name.")
            if conn.execute("SELECT COUNT(*) AS n FROM brands WHERE user_id=%s", (user["id"],)).fetchone()["n"] >= 20:
                raise HTTPException(400, "Up to 20 businesses per account.")
            first = not conn.execute("SELECT 1 FROM brands WHERE user_id=%s", (user["id"],)).fetchone()
            if body.is_default:
                conn.execute("UPDATE brands SET is_default=FALSE WHERE user_id=%s", (user["id"],))
            b = conn.execute("INSERT INTO brands (user_id, name, category, keywords, is_default) VALUES (%s,%s,%s,%s,%s) "
                             "RETURNING id", (user["id"], name, cat, kws, body.is_default)).fetchone()
            if first:  # the first business gets every account that is already connected
                conn.execute("UPDATE platform_connections SET brand_id=%s WHERE user_id=%s AND brand_id IS NULL",
                             (b["id"], user["id"]))
            audit(conn, user["id"], "brand_created", None, {"brand": name})
        return {"id": b["id"]}
 
    @r.put("/api/brands/{bid}")
    def update_brand(bid: int, body: BrandIn, user=Depends(require_user)):
        name, cat, kws = clean(body)
        import business
        with pool.connection() as conn:
            own_brand(conn, user["id"], bid)
            ok = business.allowed_brand_ids(conn, user["id"])
            if ok is not None:  # name and type come from the Super Admin; the user may only change the keywords
                if bid not in ok:
                    raise HTTPException(404, "Business not found.")
                conn.execute("UPDATE brands SET keywords=%s WHERE id=%s", (kws, bid))
                return {"ok": True}
            if conn.execute("SELECT 1 FROM brands WHERE user_id=%s AND LOWER(name)=LOWER(%s) AND id<>%s",
                            (user["id"], name, bid)).fetchone():
                raise HTTPException(409, "You already have a business with this name.")
            if body.is_default:
                conn.execute("UPDATE brands SET is_default=FALSE WHERE user_id=%s", (user["id"],))
            conn.execute("UPDATE brands SET name=%s, category=%s, keywords=%s, is_default=%s WHERE id=%s",
                         (name, cat, kws, body.is_default, bid))
        return {"ok": True}
 
    @r.delete("/api/brands/{bid}")
    def delete_brand(bid: int, user=Depends(require_user)):
        import business
        with pool.connection() as conn:
            own_brand(conn, user["id"], bid)
            if business.allowed_brand_ids(conn, user["id"]) is not None:
                raise HTTPException(403, "Your businesses are set by the Super Admin and can't be deleted here.")
            conn.execute("DELETE FROM brands WHERE id=%s", (bid,))  # its accounts stay connected, just not linked
            conn.execute("UPDATE content_jobs SET brand_ids = array_remove(brand_ids, %s::bigint) "
                         "WHERE owner_id=%s AND %s::bigint = ANY(brand_ids)", (bid, user["id"], bid))
            audit(conn, user["id"], "brand_deleted", None, {"brand_id": bid})
        return {"ok": True}
 
    # ----- connected accounts (replaces the old /api/connections routes in main.py) -----
    @r.get("/api/connections")
    def my_connections(user=Depends(require_user)):
        import business
        with pool.connection() as conn:
            ok = business.allowed_brand_ids(conn, user["id"])
            rows = conn.execute(
                "SELECT c.id, c.platform, c.account_name, c.mode, c.connected_at, c.brand_id, b.name AS brand_name "
                "FROM platform_connections c LEFT JOIN brands b ON b.id=c.brand_id "
                "WHERE c.user_id=%s ORDER BY c.platform, c.account_name", (user["id"],)).fetchall()
        for x in rows:
            x["locked"] = ok is not None and x["brand_id"] not in ok
        return {"connections": rows, "mode": publish_mode(), "oauth": oauth_ready(), "meta_mode": meta_mode()}
 
    @r.put("/api/connections/{platform}")
    def connect_test(platform: str, body: ConnectIn, user=Depends(require_user)):
        """Test mode only: type an account name. Real accounts use Connect (sign-in on the platform's page)."""
        if platform not in platforms:
            raise HTTPException(400, "Unknown platform.")
        if publish_mode() == "live" or platform in oauth_ready():
            raise HTTPException(409, "Use Connect to sign in on the platform's own page. Test connections are switched off.")
        name = body.account_name.strip()
        if not re.fullmatch(r"[\w.@ -]{2,120}", name):
            raise HTTPException(400, "Enter your account or page name (2 to 120 characters: letters, numbers, . _ - @).")
        import business
        if body.brand_id:
            with pool.connection() as conn:
                own_brand(conn, user["id"], body.brand_id)
        body.brand_id = business.guard_integration(user, body.brand_id, platform)
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO platform_connections (user_id, platform, account_name, mode, external_id, brand_id) "
                "VALUES (%s,%s,%s,'test',%s,%s) ON CONFLICT (user_id, platform, external_id) DO UPDATE SET "
                "account_name=EXCLUDED.account_name, brand_id=COALESCE(EXCLUDED.brand_id, platform_connections.brand_id), "
                "connected_at=NOW()",
                (user["id"], platform, name, "test:" + name.lower(), body.brand_id))
            audit(conn, user["id"], "platform_connected", None, {"platform": platform, "mode": "test"})
        return {"ok": True}
 
    @r.put("/api/connections/account/{cid}/brand")
    def assign_account(cid: int, body: AssignIn, user=Depends(require_user)):
        import business
        with pool.connection() as conn:
            if body.brand_id is not None:
                own_brand(conn, user["id"], body.brand_id)
            managed = business.allowed_brand_ids(conn, user["id"]) is not None
        if managed:
            if body.brand_id is None:
                raise HTTPException(400, "Every account must belong to your business.")
            body.brand_id = business.guard_integration(user, body.brand_id)
        with pool.connection() as conn:
            n = conn.execute("UPDATE platform_connections SET brand_id=%s WHERE id=%s AND user_id=%s",
                             (body.brand_id, cid, user["id"])).rowcount
        if not n:
            raise HTTPException(404, "Account not found.")
        return {"ok": True}
 
    @r.delete("/api/connections/account/{cid}")
    def disconnect_account(cid: int, user=Depends(require_user)):
        with pool.connection() as conn:
            row = conn.execute("DELETE FROM platform_connections WHERE id=%s AND user_id=%s RETURNING platform, account_name",
                               (cid, user["id"])).fetchone()
            if not row:
                raise HTTPException(404, "Account not found.")
            audit(conn, user["id"], "platform_disconnected", None, {"platform": row["platform"], "account": row["account_name"]})
        return {"ok": True}
 
    # ----- which business a post goes to -----
    def job_for(conn, job_id: int, user: dict) -> dict:
        job = _job(conn, job_id)
        if not job or (job["owner_id"] != user["id"] and user.get("role") != "super_admin"):
            raise HTTPException(404, "Job not found.")
        return job
 
    @r.get("/api/jobs/{job_id}/targets")
    def job_targets(job_id: int, user=Depends(current_user)):
        with pool.connection() as conn:
            job = job_for(conn, job_id, user)
            n = len(user_brands(conn, job["owner_id"]))
        # Not decided yet (and not still being made): detect now so the page can show it
        if n > 1 and not job["brand_ids"] and job["brand_source"] == "auto" and job["status"] != "generating" \
                and not job["brand_reason"]:
            refresh_auto(pool, job_id)
        with pool.connection() as conn:
            return public_targets(targets(conn, job_id))
 
    @r.put("/api/jobs/{job_id}/brands")
    def change_job_brands(job_id: int, body: JobBrandsIn, user=Depends(current_user)):
        with pool.connection() as conn:
            job = job_for(conn, job_id, user)
            admin = user.get("role") == "super_admin"
            if not admin and job["status"] not in ("draft", "rejected", "pending_approval", "generating"):
                raise HTTPException(409, "This post is already approved. Ask the admin to change the business.")
            if job["status"] in ("publishing", "published"):
                raise HTTPException(409, "This post is already posted.")
            set_job_brands(conn, job_id, job["owner_id"], body.brand_ids, "admin" if admin else "user")
            audit(conn, user["id"], "job_brands_changed", job_id, {"brand_ids": body.brand_ids})
        if not body.brand_ids:
            refresh_auto(pool, job_id)
        with pool.connection() as conn:
            return public_targets(targets(conn, job_id))
 
    return r
 