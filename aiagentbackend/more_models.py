"""More models that turn words into a picture or a video. Each service is switched on by its key in .env:

  FAL_KEY             fal.ai, paid for each picture or second. One key opens every fal.ai model below.
  DASHSCOPE_API_KEY   Alibaba Cloud Model Studio, the makers of Wan: pictures and videos. New accounts in Singapore start with a free amount for 90 days.
                      DASHSCOPE_URL = your own workspace address, when Alibaba shows you one
  ZHIPU_API_KEY       Zhipu (open.bigmodel.cn): CogVideoX-Flash and CogView-3-Flash, free, simple quality

To add a fal.ai model: copy one row of FAL_VIDEOS or FAL_IMAGES. The last part of a row is what the model wants to be asked, as its page on fal.ai says.
media.py reads VIDEOS and IMAGES for the lists in Advanced options and calls video() and image().
"""
import math
import time

import httpx

import media
import run_control


def _shape(aspect: str, four_five="3:4") -> str:
    return four_five if aspect == "4:5" else aspect


# id, name on screen, note, path, shortest and longest clip in seconds, sound, several scenes in one request, what it wants to be asked
FAL_VIDEOS = [
    ("wan-2.2-fast", "Wan 2.2 Fast", "open model, by far the cheapest: about $0.025 for each clip of up to 5 s, a clip of its own for every scene, no sound of its own",
     "fal-ai/wan/v2.2-5b/text-to-video/fast-wan", 2, 5, False, False,
     lambda n, a: {"num_frames": min(121, n * 24 + 1), "frames_per_second": 24, "resolution": "720p", "aspect_ratio": "9:16" if a == "4:5" else a,
                   "interpolator_model": "none", "num_interpolated_frames": 0, "video_quality": "high"}),
    ("muse-video-2", "Muse Video 2", "best rated for text to video, films a whole script of up to 30 s with its own cuts, about $0.08 a second",
     "meta/muse-video-2/text-to-video", 4, 30, True, True, lambda n, a: {"duration": n, "aspect_ratio": _shape(a)}),
    ("pixverse-v7", "PixVerse V7", "second best rated, up to 60 s with several shots, about $0.07 a second",
     "pixverse/v7/text-to-video", 3, 60, True, True, lambda n, a: {"duration": n, "resolution": "720p", "aspect_ratio": _shape(a), "generate_audio_switch": True}),
    ("wan-3", "Wan 3.0", "follows long descriptions closely, up to 30 s, about $0.10 a second",
     "alibaba/wan-3.0/text-to-video", 2, 30, True, True, lambda n, a: {"duration": n, "resolution": "720p", "aspect_ratio": _shape(a), "audio": True}),
    ("kling-4", "Kling 4.0", "strong movement and people, up to 30 s, about $0.16 a second",
     "kling/v4/text-to-video", 3, 30, True, True, lambda n, a: {"duration": n, "resolution": "720p", "aspect_ratio": _shape(a)}),
    ("veo-3.1-fast", "Google Veo 3.1 Fast", "film look with natural sound, one scene of up to 8 s, about $0.15 a second",
     "fal-ai/veo3.1/fast", 4, 8, True, False,
     lambda n, a: {"duration": f"{4 if n <= 4 else 6 if n <= 6 else 8}s", "resolution": "720p", "aspect_ratio": "16:9" if a == "16:9" else "9:16", "generate_audio": True}),
    ("ltx-2.5", "LTX 2.5", "open model, quick and steady, up to 20 s, about $0.13 a second",
     "lightricks/ltx-2.5/text-to-video/fast", 6, 20, True, True,
     lambda n, a: {"duration": min(20, n + n % 2), "resolution": "1080p", "aspect_ratio": "16:9" if a == "16:9" else "9:16", "generate_audio": True}),
    ("wan-2.2", "Wan 2.2", "open model, a clip of its own for every scene, no sound of its own, about $0.08 a second",
     "fal-ai/wan/v2.2-a14b/text-to-video", 2, 6, False, False,
     lambda n, a: {"num_frames": min(161, n * 16 + 1), "resolution": "720p", "aspect_ratio": "9:16" if a == "4:5" else a}),
]
# id, name on screen, note, path, what it wants to be asked
FAL_IMAGES = [
    ("muse-image-2", "Muse Image 2", "natural people and places, about $0.01 a picture",
     "meta/muse-image-2", lambda w, h: {"image_size": {"width": w, "height": h}, "output_format": "jpeg"}),
    ("nano-banana-2.1", "Nano Banana 2.1", "Google, understands long descriptions best, a few cents a picture",
     "google/nano-banana-2.1", lambda w, h: {"aspect_ratio": media.shape_name(w, h), "resolution": "1K", "output_format": "jpeg"}),
    ("gpt-image-2.6", "GPT Image 2.6 Flare", "OpenAI, exact scenes and correct words in the picture, a few cents a picture",
     "openai/gpt-image-2.6/flare/text-to-image", lambda w, h: {"image_size": {"width": w, "height": h}, "quality": "medium", "output_format": "jpeg"}),
    ("seedream-5-pro", "Seedream 5.0 Pro", "sharp photographs and products, about $0.07 a picture",
     "bytedance/seedream/v5/pro/text-to-image", lambda w, h: {"image_size": {"width": w, "height": h}}),
    ("z-image-turbo", "Z-Image Turbo", "quick real photographs, the cheapest, about $0.01 a picture",
     "fal-ai/z-image/turbo", lambda w, h: {"image_size": {"width": w, "height": h}, "output_format": "jpeg"}),
]

VIDEOS = [{"id": f"fal:{i}", "provider": "fal", "model": i, "path": path, "min": low, "clip": high, "audio": sound, "multi": multi, "paid": True, "ask": ask,
           "label": label, "note": f"fal.ai · {note}"} for i, label, note, path, low, high, sound, multi, ask in FAL_VIDEOS] + [
    {"id": "alibaba:wan-2.7", "provider": "alibaba", "model": "wan2.7-t2v", "min": 2, "clip": 15, "audio": True, "multi": True,
     "label": "Wan 2.7 (Alibaba)", "note": "Alibaba Cloud · a free amount for new accounts, films a script of up to 15 s with several shots"},
    {"id": "zhipu:cogvideox-flash", "provider": "zhipu", "model": "cogvideox-flash", "min": 5, "clip": 5, "audio": True, "short": 500,
     "label": "CogVideoX Flash", "note": "Zhipu · free, one short clip for every scene, simple quality"},
]
IMAGES = [{"id": f"fal:{i}", "provider": "fal", "model": i, "path": path, "paid": True, "ask": ask, "label": label, "note": f"fal.ai · {note}"}
          for i, label, note, path, ask in FAL_IMAGES] + [
    {"id": "alibaba:wan-2.7-image", "provider": "alibaba", "model": "wan2.7-image", "label": "Wan 2.7 Image (Alibaba)",
     "note": "Alibaba Cloud · a free amount for new accounts, sharp pictures, thinks about the words first"},
    {"id": "zhipu:cogview-3-flash", "provider": "zhipu", "model": "cogview-3-flash", "label": "CogView 3 Flash", "note": "Zhipu · free, simple quality"},
]
KEYS = {"alibaba": "DASHSCOPE_API_KEY", "zhipu": "ZHIPU_API_KEY"}
ZHIPU = "https://open.bigmodel.cn/api/paas/v4"


def ready(provider: str) -> bool:
    return bool(media.env(KEYS[provider]))


def _call(name, method, url, **kw) -> dict:
    head = {"Authorization": f"Bearer {media.env(KEYS[name])}", **media.UA, **kw.pop("headers", {})}
    with httpx.Client(timeout=max(10, min(120, run_control.left()))) as c:
        r = c.request(method, url, headers=head, **kw)
    if r.status_code not in (200, 201, 202):
        raise media._http_error(name, r)
    return r.json()


def _wait(name, url, read):
    """Asks every few seconds. read(answer) gives the address of the video, "" = not ready yet, None = it failed."""
    who, end, misses = media.SERVICE[name], time.time() + min(900, run_control.left()), 0
    while time.time() < end:
        run_control.pause(5)
        try:
            d = _call(name, "GET", url)
        except media.KeyProblem:
            raise
        except (media.MediaError, httpx.HTTPError):          # one missed answer is no reason to lose the video
            misses += 1
            if misses > 6:
                raise media.MediaError(f"{who} is busy right now. Try again in a few minutes.")
            continue
        got = read(d)
        if got is None:
            print(f"[media] {name}: {str(d)[:300]}")
            raise media.MediaError(f"{who} could not make this. Change the words a little and try again.")
        if got:
            return media._download(got)
    raise media.TooSlow(f"{who} took too long.")


def _alibaba() -> str:
    base = (media.env("DASHSCOPE_URL") or "https://dashscope-intl.aliyuncs.com").rstrip("/").removesuffix("/api/v1")
    if not base.startswith("https://"):
        raise media.KeyProblem("DASHSCOPE_URL in .env must start with https://")
    return base


def video(m, prompt, seconds, aspect, first=None):
    n = max(m["min"], min(m["clip"], int(math.ceil(seconds))))
    if m["provider"] == "fal":
        import studio_tools
        d = studio_tools._fal(m["path"], {"prompt": prompt, **m["ask"](n, aspect)})
        return studio_tools._https((d.get("video") or {}).get("url"))
    if m["provider"] == "alibaba":
        base = _alibaba()
        d = _call("alibaba", "POST", base + "/api/v1/services/aigc/video-generation/video-synthesis", headers={"X-DashScope-Async": "enable"},
                  json={"model": m["model"], "input": {"prompt": prompt[:5000]},
                        "parameters": {"resolution": "720P", "ratio": _shape(aspect), "duration": n, "prompt_extend": False, "watermark": False}})
        task = (d.get("output") or {}).get("task_id")
        if not task:
            raise media.MediaError("Alibaba Cloud did not start the video.")

        def read(d):
            o = d.get("output") or {}
            return o.get("video_url") or None if o.get("task_status") == "SUCCEEDED" else None if o.get("task_status") in ("FAILED", "CANCELED", "UNKNOWN") else ""
        return _wait("alibaba", f"{base}/api/v1/tasks/{task}", read)
    size = {"16:9": "1920x1080", "1:1": "1024x1024"}.get(aspect, "1080x1920")
    d = _call("zhipu", "POST", ZHIPU + "/videos/generations",
              json={"model": m["model"], "prompt": prompt[:m["short"]], "size": size, "quality": "quality", "with_audio": True, "watermark_enabled": False})
    if not d.get("id"):
        raise media.MediaError("Zhipu did not start the video.")

    def read(d):
        return ((d.get("video_result") or [{}])[0].get("url") or None) if d.get("task_status") == "SUCCESS" else None if d.get("task_status") == "FAIL" else ""
    return _wait("zhipu", f"{ZHIPU}/async-result/{d['id']}", read)


def image(m, prompt, w, h):
    w, h = round(w / 16) * 16, round(h / 16) * 16
    if m["provider"] == "fal":
        import studio_tools
        return media._image_from_json(studio_tools._fal(m["path"], {"prompt": prompt, "num_images": 1, **m["ask"](w, h)}, minutes=4))
    if m["provider"] == "alibaba":
        more = min(1.4, 2000 / math.sqrt(w * h))         # asked for larger and made smaller afterwards: that keeps fine detail sharp
        d = _call("alibaba", "POST", _alibaba() + "/api/v1/services/aigc/multimodal-generation/generation",
                  json={"model": m["model"], "input": {"messages": [{"role": "user", "content": [{"text": prompt[:5000]}]}]},
                        "parameters": {"size": f"{round(w * more / 16) * 16}*{round(h * more / 16) * 16}", "n": 1, "watermark": False}})
        parts = [c for x in (d.get("output") or {}).get("choices") or [] for c in (x.get("message") or {}).get("content") or [] if c.get("image")]
        return media._image_from_json({"url": parts[0]["image"] if parts else ""})
    size = "1024x1024" if w == h else "1344x768" if w > h else "864x1152"
    return media._image_from_json(_call("zhipu", "POST", ZHIPU + "/images/generations", json={"model": m["model"], "prompt": prompt[:1000], "size": size}))
