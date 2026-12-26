"""What each picture and video model costs, and the automatic limits that follow from it (used by daily.py).

A free service has a number of pieces a day, a paid one has a price. automatic() turns these two and the monthly budget of the owner into limits for a
day, a week and a month, for one user, for one admin's team and for the whole app. Every number can be replaced on Super Admin > Limits and Credits.

The prices were read on the official pages in December 2026. They are only used to plan; the invoice of the service counts.
"""
import math

import media

FREE_A_DAY = {                       # pieces a day that cost nothing, for the whole key
    "cloudflare:flux-2-klein-4b": 95, "cloudflare:flux-1-schnell": 170, "cloudflare:flux-2-klein-9b": 7, "cloudflare:lucid-origin": 4, "cloudflare:phoenix-1.0": 4,
    "cloudflare:flux-2-dev": 4, "agnes:image-2.5-flash": 200, "zhipu:cogview-3-flash": 100, "agnes:video-2.5-flash": 40, "ltx:2.3": 5, "zhipu:cogvideox-flash": 20,
}
DOLLARS = {                          # for one picture, or for one second of video
    "fal:muse-image-2": 0.01, "fal:nano-banana-2.1": 0.034, "fal:gpt-image-2.6": 0.05, "fal:seedream-5-pro": 0.07,
    "fal:z-image-turbo": 0.01, "huggingface:krea-2-turbo": 0.01, "huggingface:z-image-turbo": 0.01, "huggingface:ideogram-4": 0.06,
    "fal:wan-2.2-fast": 0.01, "fal:muse-video-2": 0.08, "fal:pixverse-v7": 0.14, "fal:wan-3": 0.10, "fal:kling-4": 0.16,
    "fal:veo-3.1-fast": 0.15, "fal:ltx-2.5": 0.13, "fal:wan-2.2": 0.08, "fal:h3-max": 0.08, "fal:seedance-2.5": 0.40, "google:omni-1.2-flash": 0.07,
    "agnes:video-2.5": 0.08, "agnes:video-3.0-preview": 0.08, "alibaba:wan-2.7": 0.10, "alibaba:wan-2.7-image": 0.03, "huggingface:wan-2.2": 0.08, "huggingface:minimax-h3": 0.08, "huggingface:hunyuan-1.5": 0.08,
}
UNKNOWN = {"image": 0.04, "video": 0.10}
VIDEO_PART = 0.7                     # of the budget: videos cost much more than pictures
BUDGET = 50                          # dollars a month, until the Super Admin writes another number
PERIODS = ("day", "week", "month")
ONE_USER = {"image": (5, 35, 150), "video": (3, 21, 90)}      # what the owner wants for each user; the shares below only protect the whole app
WORK = {"drafts": (8, 40, 120), "submits": (5, 25, 80), "publishes": (5, 25, 80)}      # these cost nothing at the services


def price(kind: str, model: dict) -> float:
    """Dollars for one piece. 0 = free."""
    one = 0.0 if model["id"] in FREE_A_DAY or model["provider"] == "pexels" else DOLLARS.get(model["id"], UNKNOWN[kind])
    return one * (media.default_seconds() if kind == "video" else 1)


def spent(kind: str, model_id: str, seconds: float) -> float:
    """About what one finished picture or video cost, from the list price. 0 = free, made on this computer or uploaded."""
    known = {m["id"]: m for m in (media.VIDEO_MODELS if kind == "video" else media.IMAGE_MODELS)}
    if model_id not in known or model_id in FREE_A_DAY or known[model_id]["provider"] in ("slideshow", "pexels"):
        return 0.0
    return DOLLARS.get(model_id, UNKNOWN[kind]) * (max(1, seconds) if kind == "video" else 1)


def basis(kind: str, budget: float) -> dict:
    """Which models Auto uses now, how many free pieces a day they give and how many the budget pays in a month."""
    chain = [m for m in media._chain(kind, "auto") if m["provider"] not in ("pexels", "slideshow")]
    free, seen = 0, set()
    for m in chain:                  # the free amount belongs to the key, so each service counts once
        if m["id"] in FREE_A_DAY and m["provider"] not in seen:
            seen.add(m["provider"])
            free += FREE_A_DAY[m["id"]]
    paid = next((m for m in chain if m["id"] not in FREE_A_DAY), None)
    cost = price(kind, paid) if paid else 0
    money = budget * (VIDEO_PART if kind == "video" else 1 - VIDEO_PART)
    return {"first": chain[0]["label"] if chain else "", "first_service": media.SERVICE.get(chain[0]["provider"], "") if chain else "", "free_a_day": free,
            "paid": paid["label"] if paid else "", "price": round(cost, 3), "bought_a_month": int(money / cost + 1e-6) if cost else 0}


def automatic(budget: float, users: int, admins: int) -> tuple[dict, dict]:
    """(limits, what they are based on). The keys are the ones of daily.py: user_images, user_images_week, user_images_month ..."""
    out, why = {}, {}
    for word, numbers in WORK.items():
        for p, n in zip(PERIODS, numbers):
            out[key(f"user_{word}", p)] = n
    for kind in ("image", "video"):
        b = why[kind] = basis(kind, budget)
        month = b["free_a_day"] * 30 + b["bought_a_month"]
        # a tenth of the paid month may be used on one busy day, and a third in one week
        app = (b["free_a_day"] + math.ceil(b["bought_a_month"] / 10), b["free_a_day"] * 7 + math.ceil(b["bought_a_month"] / 3), month)
        for i, p in enumerate(PERIODS):
            whole = max(app[i], ONE_USER[kind][i])        # without any service the post fails with its own message, not with a limit of 0
            team = max(ONE_USER[kind][i], min(whole, math.ceil(whole * 2 / max(1, admins))))
            out[key(f"app_{kind}s", p)] = whole
            out[key(f"team_{kind}s", p)] = team
            out[key(f"user_{kind}s", p)] = ONE_USER[kind][i]
    return out, why


def key(name: str, period: str) -> str:
    return name if period == "day" else f"{name}_{period}"
