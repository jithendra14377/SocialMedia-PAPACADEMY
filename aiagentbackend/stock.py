"""Real filmed clips from Pexels, for when no AI video can be made (free, needs PEXELS_API_KEY in .env).

One search for every scene, the best fitting clip is downloaded, and director.edit makes one video of them.
These clips show the topic, never the user's own product or place. So they are used by themselves only as the
last backup, and never when the user attached a photo. Users can also pick them in Advanced options.
"""
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import httpx

import media
import run_control

API = "https://api.pexels.com/v1/videos/search"
KEEP = 24 * 3600                 # the same words are not searched twice in a day: the free key allows 200 searches an hour
_CACHE: dict = {}
_LOCK = threading.Lock()

_SKIP = set("""a an the and or of in on at to for with from by into over under near is are was be being its his her their this that same every
scene shot video cinematic camera slowly slow motion close closeup up wide view angle pushing push pans pan panning tracking zoom zooms moving moves
move shown showing shows different handheld light lighting lit warm soft golden bright natural professional realistic high quality background while
as it he she they them one two three frame focus shallow depth field then very through across toward towards around behind front""".split())


def ready() -> bool:
    return bool(media.env("PEXELS_API_KEY"))


def words(scene: dict) -> list[str]:
    """What to search for: the agent's own words first, then shorter and simpler ones."""
    mine = re.findall(r"[a-z0-9]+", str(scene.get("find") or "").lower())[:6]
    shot = [w for w in re.findall(r"[a-z]+", str(scene.get("shot") or "").lower()) if w not in _SKIP and len(w) > 2]
    shot = list(dict.fromkeys(shot))
    tries = [mine, mine[:2], shot[:4], shot[:2], shot[:1]]
    return list(dict.fromkeys(" ".join(t) for t in tries if t))


def search(query: str, aspect: str) -> list[dict]:
    shape = {"16:9": "landscape", "1:1": "square"}.get(aspect, "portrait")
    key = (query, shape)
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
    with httpx.Client(timeout=30, headers=media.UA) as c:
        r = c.get(API, params={"query": query, "orientation": shape, "size": "medium", "per_page": 20},
                  headers={"Authorization": media.env("PEXELS_API_KEY")})
    if r.status_code != 200:
        raise media._http_error("pexels", r)
    rows = r.json().get("videos") or []
    with _LOCK:
        if len(_CACHE) > 2000:
            _CACHE.clear()
        _CACHE[key] = (time.time() + KEEP, rows)
    return rows


def _file(video: dict, aspect: str) -> str:
    """The smallest file that is still sharp enough."""
    W, H = media.VIDEO_SIZE.get(aspect, (1080, 1080))
    files = [f for f in video.get("video_files") or [] if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")
             and urlparse(str(f.get("link"))).scheme == "https" and re.search(r"(^|\.)pexels\.com$", urlparse(str(f.get("link"))).hostname or "")]
    if not files:
        return ""
    # how much the file must be enlarged to fill the picture: 1 or less is sharp
    grow = lambda f: max(W / f["width"], H / f["height"])
    sharp = [f for f in files if grow(f) <= 1.05]
    return (min(sharp, key=lambda f: f["width"] * f["height"]) if sharp else min(files, key=grow))["link"]


def make_clips(scenes, lens, aspect, folder, log=print):
    """[(file, length, [scene])] like director.make_clips, and the names of the people who filmed them."""
    picks, used = [], set()
    for s, need in zip(scenes, lens):
        run_control.check()
        found = None
        for q in words(s):
            rows = [v for v in search(q, aspect) if v.get("id") not in used and (v.get("duration") or 0) >= need + 0.5 and _file(v, aspect)]
            if rows:
                found = random.choice(rows[:6])      # not always the first one, so two users do not get the same video
                log(f"[stock] \"{q}\": {found.get('url')}")
                break
        if found:
            used.add(found["id"])
        picks.append(found)
    if not any(picks) or sum(1 for p in picks if p) < len(picks) * 0.6:
        raise media.MediaError("Pexels has no filmed clips for this topic.")

    def get(i):
        path = folder / f"stock_{i + 1}.mp4"
        path.write_bytes(media._download(_file(picks[i], aspect), timeout=90))
        return path, lens[i], [i]

    todo = [i for i, p in enumerate(picks) if p]
    with ThreadPoolExecutor(max_workers=3) as pool:
        clips = list(pool.map(run_control.carry(get), todo))
    names = dict.fromkeys(str((picks[i].get("user") or {}).get("name") or "").strip()[:60] for i in todo)
    return clips, [n for n in names if n]
