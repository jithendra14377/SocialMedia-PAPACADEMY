"""Hugging Face: pictures and videos from open models, through its Inference Providers (fal.ai and WaveSpeed).

.env
  HF_TOKEN            the key (a token with the permission "Make calls to Inference Providers")
  HF_IMAGE_MODEL      the picture model that is used first, for example ideogram-ai/ideogram-4-fp8
  HF_IMAGE_PROVIDER   fal-ai or wavespeed (empty = the first one that has the model)
  HF_VIDEO_MODEL      the video model that is used first, for example MiniMaxAI/MiniMax-H3
  HF_VIDEO_PROVIDER   fal-ai or wavespeed

Any other model of huggingface.co that one of the two providers has works too: only its name is needed.
Without HF_IMAGE_MODEL / HF_VIDEO_MODEL nothing is used by itself: the models can only be picked in Advanced options.
Hugging Face charges the price of the provider, so Agnes AI and Cloudflare stay as the free backups.
"""
import base64
import json
import math
import re
import time
from urllib.parse import urlparse

import httpx

import media
import run_control

HUB = "https://huggingface.co"
ROUTER = "https://router.huggingface.co"
PROVIDERS = ("fal-ai", "wavespeed")

IMAGES = [
    {"id": "huggingface:ideogram-4", "model": "ideogram-ai/ideogram-4-fp8", "via": "fal-ai", "path": "ideogram/v4",
     "extra": {"rendering_speed": "QUALITY"},
     "label": "Ideogram 4", "note": "Hugging Face · follows the words closely, best for text inside the picture"},
    {"id": "huggingface:fibo-2", "model": "briaai/Fibo-2.0-dev", "via": "wavespeed", "path": "bria/fibo-2.0/text-to-image",
     "label": "Fibo 2.0", "note": "Hugging Face · highest rated open picture model there, exact layout and light"},
    {"id": "huggingface:krea-2-turbo", "model": "krea/Krea-2-Turbo", "via": "fal-ai", "path": "fal-ai/krea-2/turbo",
     "label": "Krea 2 Turbo", "note": "Hugging Face · the most natural photographs of people and places, fast and the cheapest of these"},
    {"id": "huggingface:qwen-image-2512", "model": "Qwen/Qwen-Image-2512", "via": "fal-ai", "path": "fal-ai/qwen-image-2512",
     "label": "Qwen-Image 2512", "note": "Hugging Face · free licence, good text in the picture"},
    {"id": "huggingface:z-image-turbo", "model": "Tongyi-MAI/Z-Image-Turbo", "via": "fal-ai", "path": "fal-ai/z-image/turbo",
     "label": "Z-Image Turbo", "note": "Hugging Face · quick real photographs, the cheapest of these"},
    {"id": "huggingface:flux-1-dev", "model": "black-forest-labs/FLUX.1-dev", "via": "fal-ai", "path": "fal-ai/flux/dev",
     "label": "FLUX.1 dev", "note": "Hugging Face · well known open model, soft photo look"},
]
VIDEOS = [
    {"id": "huggingface:wan-2.2", "model": "Wan-AI/Wan2.2-T2V-A14B", "via": "fal-ai", "path": "fal-ai/wan/v2.2-a14b/text-to-video",
     "clip": 6, "min": 2, "audio": False, "frames": 16, "text": True, "extra": {"resolution": "720p"},
     "label": "Wan 2.2", "note": "Hugging Face · made for text to video, films every scene as its own clip"},
    {"id": "huggingface:hunyuan-1.5", "model": "tencent/HunyuanVideo-1.5", "via": "fal-ai", "path": "fal-ai/hunyuan-video-v1.5/text-to-video",
     "clip": 5, "min": 5, "audio": False, "text": True, "tall": True, "extra": {},
     "label": "HunyuanVideo 1.5", "note": "Hugging Face · text to video, calm natural movement, smaller picture (480p)"},
    {"id": "huggingface:minimax-h3", "model": "MiniMaxAI/MiniMax-H3", "via": "fal-ai", "path": "minimax/h3/image-to-video",
     "clip": 15, "min": 5, "audio": True, "multi": True, "still": True, "extra": {"resolution": "768P", "prompt_expansion_mode": "fast"},
     "words": "minimax/h3/text-to-video", "label": "MiniMax H3", "note": "Hugging Face · known for picture to video, films a script of up to 15 s with its own sound"},
]
# Older models: still possible, but the free services make better results, so these are only a last backup.
OLD = {"black-forest-labs/flux.1-schnell", "lightricks/ltx-video", "lightricks/ltx-video-0.9.7-distilled", "lightricks/ltx-video-0.9.8-13b-distilled",
       "wan-ai/wan2.1-t2v-14b", "wan-ai/wan2.1-t2v-1.3b", "wan-ai/wan2.2-ti2v-5b", "stabilityai/stable-diffusion-xl-base-1.0"}

# MiniMax H3 is strongest when it moves a finished picture. Our videos are made from words, so it only helps when the others cannot.
BEHIND = {"minimaxai/minimax-h3"}

FIRST = {"image": [], "video": []}       # the model from .env, used before the free services
LAST = {"image": [], "video": []}        # the same, when it is an older model


def ready() -> bool:
    return bool(media.env("HF_TOKEN"))


def register() -> None:
    """Called once at the start, after .env was read: adds the models to Advanced options."""
    for kind, mine, rows, by_id in (("image", IMAGES, media.IMAGE_MODELS, media.IMAGE_BY_ID), ("video", VIDEOS, media.VIDEO_MODELS, media.VIDEO_BY_ID)):
        rows[:] = [m for m in rows if m["provider"] != "huggingface"]
        for k in [k for k in by_id if k.startswith("huggingface:")]:
            del by_id[k]
        FIRST[kind], LAST[kind] = [], []
        new = [{**m, "provider": "huggingface"} for m in mine]
        name = media.env(f"HF_{kind.upper()}_MODEL").strip("\"'/ ")
        if re.fullmatch(r"[\w.-]+/[\w.-]+", name):
            via = media.env(f"HF_{kind.upper()}_PROVIDER").strip("\"' ").lower()
            m = next((x for x in new if x["model"].lower() == name.lower()), None)
            if not m:
                m = {"id": f"huggingface:{kind}-env", "provider": "huggingface", "model": name, "via": "", "path": "",
                     "label": name.split("/")[1][:40], "note": "Hugging Face · the model from .env"}
                if kind == "video":
                    m.update(clip=5, min=2, still=True, audio=True)
                new.insert(0, m)
            if via in PROVIDERS and via != m["via"]:
                m.update(via=via, path="")
            (LAST if name.lower() in OLD | BEHIND else FIRST)[kind].append(m["id"])
            if kind == "video" and name.lower() in BEHIND:           # the token is there, so the text-to-video model goes before it
                LAST[kind].insert(0, "huggingface:wan-2.2")
        elif name:
            print(f"[media] HF_{kind.upper()}_MODEL in .env must look like owner/model")
        # on top of the list when .env names one, else after the free ones (the picture video stays last)
        at = 0 if FIRST[kind] else next((i for i, m in enumerate(rows) if m["provider"] == "slideshow"), len(rows))
        rows[at:at] = new
        by_id.update({m["id"]: m for m in new})


# ---------------- one request ----------------
_known: dict[str, tuple[float, dict]] = {}


def _where(m) -> tuple[str, str, str]:
    """(provider, its own name for the model, the kind of work). Hugging Face knows this for every model."""
    saved = _known.get(m["model"])
    if not saved or time.time() - saved[0] > 6 * 3600:
        rows = {}
        try:
            with httpx.Client(timeout=20, headers={**media.UA, "Authorization": f"Bearer {media.env('HF_TOKEN')}"}) as c:
                r = c.get(f"{HUB}/api/models/{m['model']}", params={"expand[]": "inferenceProviderMapping"})
            if r.status_code == 200:
                got = r.json().get("inferenceProviderMapping") or {}
                rows = {x["provider"]: x for x in got if x.get("provider")} if isinstance(got, list) else got
            elif not m["path"]:
                print(f"[media] huggingface {m['model']} HTTP {r.status_code}: {r.text[:200]}")
        except httpx.HTTPError as e:
            print(f"[media] huggingface.co did not answer: {type(e).__name__}")
        saved = (time.time(), rows)
        if rows:
            _known[m["model"]] = saved
    rows = saved[1]
    for via in dict.fromkeys([m["via"], *PROVIDERS]):
        x = rows.get(via)
        if x and x.get("providerId") and x.get("status") != "error" and not x.get("adapterWeightsPath"):
            return via, x["providerId"], x.get("task") or ""
    if m["path"]:
        return m["via"], m["path"], ""
    raise media.MediaError(f"Hugging Face has no provider for {m['model']}. Choose another model in .env.")


def _send(c, url, head, bodies):
    """The first body has every wish. A model that does not know one of them gets the plain request."""
    for i, body in enumerate(bodies):
        run_control.check()
        r = c.post(url, headers=head, json=body)
        if r.status_code in (400, 422) and i < len(bodies) - 1:
            print(f"[media] huggingface: asked again with fewer settings ({r.text[:200]})")
            continue
        if r.status_code not in (200, 201, 202):
            raise media._http_error("huggingface", r)
        return r.json()


def _run(via, path, bodies, minutes) -> dict:
    """Starts the work, waits for it and returns the answer of the provider."""
    head = {"Authorization": f"Bearer {media.env('HF_TOKEN')}", **media.UA}
    end = time.monotonic() + min(minutes * 60, run_control.left())
    with httpx.Client(timeout=90) as c:
        if via == "fal-ai":
            job = _send(c, f"{ROUTER}/fal-ai/{path}?_subdomain=queue", head, bodies)
            # the answer names fal's own address; the same path is asked through Hugging Face, so the key only goes there
            place = urlparse(str(job.get("response_url") or "")).path
            if not place:
                raise media.MediaError("Hugging Face did not start the work.")
            status, result = f"{ROUTER}/fal-ai{place}/status?_subdomain=queue", f"{ROUTER}/fal-ai{place}?_subdomain=queue"
        else:
            job = _send(c, f"{ROUTER}/wavespeed/api/v3/{path}", head, bodies)
            place = urlparse(str(((job.get("data") or {}).get("urls") or {}).get("get") or "")).path
            if not place:
                raise media.MediaError("Hugging Face did not start the work.")
            status = result = f"{ROUTER}/wavespeed{place}"
        misses = 0
        while time.monotonic() < end:
            run_control.pause(2)
            try:
                r = c.get(status, headers=head)
            except httpx.TransportError:
                r = None
            if r is None or r.status_code in (429, 500, 502, 503, 504):
                misses += 1
                if misses > 20:
                    raise media.MediaError("Hugging Face is busy right now. Try again in a few minutes.")
                continue
            if r.status_code not in (200, 202):
                raise media._http_error("huggingface", r)
            misses, d = 0, r.json()
            if via == "wavespeed":
                d = d.get("data") or {}
                if d.get("status") == "completed":
                    return d
                if d.get("status") == "failed":
                    _refused(d.get("error"))
            elif d.get("status") == "COMPLETED":
                if d.get("error"):
                    _refused(d["error"])
                r = c.get(result, headers=head)
                if r.status_code != 200:
                    raise media._http_error("huggingface", r)
                return r.json()
    raise media.TooSlow("Hugging Face took too long.")


def _refused(why):
    print(f"[media] huggingface: {str(why)[:300]}")
    raise media.MediaError("Hugging Face could not make this. Change the words a little and try again.")


def _ratio(w, h) -> str:
    return media.shape_name(w, h)


# ---------------- pictures and videos ----------------
def image(m, prompt, w, h):
    via, path, task = _where(m)
    if task and task != "text-to-image":
        raise media.MediaError(f"{m['model']} does not make pictures from words. Choose another HF_IMAGE_MODEL in .env.")
    if via == "fal-ai":
        body = {"prompt": prompt, "image_size": {"width": round(w / 32) * 32, "height": round(h / 32) * 32}, **m.get("extra", {})}
    elif path.startswith("bria/"):
        body = {"prompt": prompt, "aspect_ratio": _ratio(w, h)}
    else:
        body = {"prompt": prompt, "size": f"{round(w / 32) * 32}*{round(h / 32) * 32}", "aspect_ratio": _ratio(w, h)}
    d = _run(via, path, [body, {"prompt": prompt}], 4)
    return media._image_from_json({"images": d.get("outputs") or d.get("images") or []})


def _result(via, d):
    url = (d.get("outputs") or [None])[0] if via == "wavespeed" else (d.get("video") or {}).get("url")
    if not str(url or "").startswith("https://"):
        print(f"[media] huggingface answered without a video: {json.dumps(d)[:300]}")
        raise media.MediaError("Hugging Face finished without a video.")
    return media._download(url)


_no_words: set[str] = set()              # models whose text-to-video address Hugging Face does not pass on


def video(m, prompt, seconds, aspect, first=None):
    """From the words. first: an opening picture, only when the user's own product must be in the video."""
    via, path, task = _where(m)
    n = max(m["min"], min(m["clip"], int(math.ceil(seconds))))
    shape = "9:16" if aspect == "4:5" else aspect
    if m.get("text"):
        body = {"prompt": prompt, **m["extra"], "aspect_ratio": ("16:9" if aspect == "16:9" else "9:16") if m.get("tall") else shape}
        if m.get("frames"):
            body["num_frames"] = n * m["frames"] + 1
        return _result(via, _run(via, path, [body, {"prompt": prompt, "aspect_ratio": body["aspect_ratio"]}, {"prompt": prompt}], 15))
    if m.get("words") and via == "fal-ai" and not first and m["id"] not in _no_words:
        try:
            return _result(via, _run(via, m["words"], [{"prompt": prompt, "duration": n, "aspect_ratio": shape, **m["extra"]}], 15))
        except (media.KeyProblem, media.TooSlow):
            raise
        except media.MediaError as e:                # the older address below needs a picture for a tall video
            print(f"[media] {m['id']} not from the words alone: {str(e)[:120]}")
            _no_words.add(m["id"])
    if not first and (task == "image-to-video" or aspect != "16:9") and task != "text-to-video" and m.get("still"):
        first = media.opening(m, prompt, aspect, before=None, must=True)
    plain = {"prompt": prompt}
    if task != "text-to-video" and first:
        plain["image_url" if via == "fal-ai" else "image"] = first
    elif task == "image-to-video":
        raise media.MediaError(f"{m['model']} needs an opening picture, and none could be made.")
    elif aspect != "16:9" and task != "text-to-video":
        plain["prompt"] += " Keep the main subject in the middle of the frame."
    if m.get("multi"):
        plain["duration"] = n
    body = {**plain, **m.get("extra", {})}
    if task == "text-to-video":
        body["aspect_ratio"] = shape
    return _result(via, _run(via, path, [body, plain], 15))       # the time of the post (run_control) ends it earlier


def as_text(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
