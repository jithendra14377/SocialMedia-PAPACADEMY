"""Images and videos for PAPACADEMY Social Media.
 
What is in this file:
  1. parse_media_request()  reads "2 images, 10 sec video" from the user's prompt
  2. IMAGE_MODELS / VIDEO_MODELS  the models shown in Advanced options > Image / Video
  3. one small function per provider (Cloudflare, Hugging Face, Pollinations, Zhipu)
  4. make_image() / make_video()  try the chosen model first, then the others as backups
  5. build_video()  joins AI clips with ffmpeg and cuts them to EXACTLY the asked length
 
The text models (Gemini, Groq, Grok ...) are NOT used here. They only write the title,
description, hashtags, captions and the scene prompts.
"""
import base64, io, json, math, os, re, shutil, subprocess, tempfile, time
from pathlib import Path
from urllib.parse import quote, urlparse
 
import httpx
from PIL import Image, ImageDraw, ImageFont
 
UA = {"User-Agent": "SocialFlowAI/1.0"}
 
 
def env(name, default=""):
    return os.environ.get(name, default).strip()
 
 
def env_int(name, default):
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default
 
 
MAX_IMAGES = 5                                   # most images one post can have
MAX_VIDEO_SECONDS = 45                           # longest video
MIN_VIDEO_SECONDS = 3                            # Instagram and LinkedIn refuse shorter videos
 
 
def default_images():
    return max(1, min(MAX_IMAGES, env_int("DEFAULT_IMAGES", 3)))
 
 
def default_seconds():
    return max(MIN_VIDEO_SECONDS, min(MAX_VIDEO_SECONDS, env_int("DEFAULT_VIDEO_SECONDS", 10)))
 
 
# =====================================================================================
# 1. Reading counts, length and shape from the prompt
# =====================================================================================
WORDS = {"a": 1, "an": 1, "one": 1, "single": 1, "two": 2, "couple": 2, "pair": 2, "three": 3, "few": 3,
         "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15,
         "twenty": 20, "thirty": 30, "forty": 40, "fortyfive": 45, "sixty": 60, "half": 0.5}
NUM = r"(\d{1,3}(?:\.\d+)?|a|an|one|single|two|couple|pair|three|few|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|sixty)"
# short forms and common typos count too: img, imgs, imge, imgae, pic, pix, pics, photo ...
IMG = r"(?:images?|imgs?|imges?|imgaes?|imags?|imaes?|immages?|imagez|pics?|pix|pictures?|pictres?|photos?|fotos?|photographs?|posters?|slides?|creatives?|banners?|illustrations?)"
# vid, vids, vdo, vdos, vedio, vidio ... all mean video
VID = r"(?:videos?|vids?|vdos?|vedios?|vidios?|vidoes?|viedos?|reels?|shorts|youtube\s+short|clips?|animations?)"
# up to 3 describing words between the number and "images", but never a word about time or video
GAP = r"(?:(?!(?:s|sec|secs|seconds?|mins?|minutes?|videos?|vids?|vdos?|reels?|clips?|and|with|or|of|to|for)\b)[a-z]+[\s-]+){0,3}"
SEC = r"(?:s|sec|secs|second|seconds)"
MIN = r"(?:m|min|mins|minute|minutes)"
 
 
def _num(tok):
    tok = tok.lower()
    try:
        return float(tok)
    except ValueError:
        return float(WORDS.get(tok, 0))
 
 
FORMAT_DEFAULTS = {          # (images, video, shape) when the prompt does not say. Video length: DEFAULT_VIDEO_SECONDS (10)
    "post": (None, True, "1:1"),      # None = DEFAULT_IMAGES (3)  -> 3 images + a 10 second video
    "image": (None, False, "1:1"),    # 3 images, no video
    "carousel": (None, False, "1:1"), # 3 images, no video
    "video": (0, True, "1:1"),        # one 10 second video
    "reel": (0, True, "9:16"),        # one 10 second vertical video
}
 
 
def parse_media_request(text: str, fmt: str = "") -> dict:
    """Reads what the user asked for. Example: "promote our course, 2 images and a video up to 10 sec"
    gives {"images": 2, "video": True, "seconds": 10}. Anything the prompt does not say comes from the
    format chosen on screen (Post, Image, Video, Reel/Short, Carousel), then from the .env defaults.
    The user's own words always win."""
    t = re.sub(r"https?://\S+", " ", text or "").lower()       # numbers inside links must not count
    t = t.replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'")
    d_images, d_video, d_aspect = FORMAT_DEFAULTS.get(fmt, (None, True, "1:1"))
    if d_images is None:
        d_images = default_images()
    notes = []
 
    # ---- images ----
    images, asked_images = None, False
    if re.search(rf"\b(?:no|without|skip|zero|0)\s+(?:any\s+)?{IMG}", t) or \
            re.search(rf"\b(?:only|just)\s+(?:an?\s+|one\s+|the\s+)?{VID}\b|\b{VID}\s+only\b", t):
        images, asked_images = 0, True
    else:
        m = re.search(rf"\bcarousel\s+of\s+{NUM}\b", t) or re.search(rf"\b{NUM}[\s-]*{GAP}{IMG}\b", t)
        if m:
            n = int(_num(m.group(1)))
            if n >= 1:
                images, asked_images = n, True
    if images is None:
        images = d_images
    if images > MAX_IMAGES:
        notes.append(f"You asked for {images} images. The limit is {MAX_IMAGES}, so {MAX_IMAGES} are made.")
        images = MAX_IMAGES
 
    # ---- video yes / no ----
    no_video = re.search(rf"\b(?:no|without|skip)\s+(?:an?\s+|any\s+|the\s+)?{VID}\b", t) or \
        re.search(rf"\b(?:only|just)\s+(?:the\s+)?(?:{NUM}\s+)?{IMG}\b|\b{IMG}\s+only\b", t)
    said_video = bool(re.search(rf"\b{VID}\b", t))
 
    # ---- seconds ----
    seconds = None
    m = re.search(rf"(\d{{1,3}})\s*(?:-|to)\s*(\d{{1,3}})\s*-?\s*{SEC}\b", t)        # "10-15 sec" -> 15
    if m:
        seconds = int(m.group(2))
    else:
        m = re.search(rf"(\d{{1,3}}(?:\.\d+)?)\s*-?\s*{SEC}\b", t)
        if m:
            seconds = int(round(float(m.group(1))))
        else:
            m = re.search(rf"\b(\d{{1,2}}(?:\.\d+)?|a|an|one|half\s+an?|half)\s*-?\s*{MIN}\b", t)
            if m:
                tok = m.group(1).replace(" an", "").replace(" a", "").strip()
                seconds = int(round(_num(tok) * 60))
    asked_seconds = bool(seconds)
    if seconds is None:
        seconds = default_seconds()
    if seconds > MAX_VIDEO_SECONDS:
        notes.append(f"You asked for a {seconds} second video. The limit is {MAX_VIDEO_SECONDS} seconds.")
        seconds = MAX_VIDEO_SECONDS
    seconds = max(MIN_VIDEO_SECONDS, seconds)
 
    if no_video:
        video = False
    elif said_video or asked_seconds:
        video = True
    else:
        video = d_video
    if images == 0 and not video:
        video = True            # a post needs something to show
 
    # ---- shape ----
    if re.search(r"\b9\s*:\s*16\b|\bvertical\b|\bportrait\b|\breels?\b|\bstor(?:y|ies)\b|\bshorts\b|\btiktok\b", t):
        aspect = "9:16"
    elif re.search(r"\b16\s*:\s*9\b|\blandscape\b|\bwidescreen\b|\bhorizontal\b", t):
        aspect = "16:9"
    elif re.search(r"\b4\s*:\s*5\b", t):
        aspect = "4:5"
    elif re.search(r"\b1\s*:\s*1\b|\bsquare\b", t):
        aspect = "1:1"
    else:
        aspect = d_aspect
 
    # ---- sound effects on the video ----
    if re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:sounds?(?!\s*effects?)|audio)\b|\b(?:silent|mute|muted)\b", t):
        sound = False
    elif re.search(r"\b(?:sounds?|audio|music|sfx|bgm|sound\s*effects?)\b", t):
        sound = True
    else:
        sound = env("DEFAULT_SOUND", "1") == "1"
 
    # background music and sound effects can each be switched off in the prompt ("no music", "only sound effects")
    music = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:background\s+)?(?:music|bgm)\b"
                          r"|\bonly\s+(?:the\s+)?(?:sound\s*effects?|sfx)\b", t)
    effects = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:sound\s*effects?|sfx)\b"
                            r"|\bonly\s+(?:the\s+)?(?:background\s+)?music\b", t)
    sound = bool(video and sound and (music or effects))
    return {"images": images, "video": video, "seconds": seconds if video else 0, "aspect": aspect,
            "sound": sound, "music": sound and music, "effects": sound and effects,
            "asked_images": asked_images, "asked_seconds": asked_seconds, "notes": notes}
 
 
# Instagram feed pictures must be between 4:5 (tall) and 1.91:1 (wide), so tall posts use 4:5 pictures.
IMAGE_SIZE = {"1:1": (1080, 1080), "4:5": (1080, 1350), "9:16": (1080, 1350), "16:9": (1600, 900)}
VIDEO_SIZE = {"1:1": (1080, 1080), "4:5": (1080, 1350), "9:16": (1080, 1920), "16:9": (1920, 1080)}
 
 
# =====================================================================================
# 2. The models shown in Advanced options
# =====================================================================================
IMAGE_MODELS = [
    {"id": "cloudflare:flux-2-klein-4b", "provider": "cloudflare", "model": "@cf/black-forest-labs/flux-2-klein-4b",
     "label": "FLUX.2 klein 4B", "note": "Cloudflare · newer FLUX, follows prompts closely, cheap"},
    {"id": "cloudflare:flux-1-schnell", "provider": "cloudflare", "model": "@cf/black-forest-labs/flux-1-schnell",
     "label": "FLUX.1 schnell", "note": "Cloudflare · fastest, most free images per day"},
    {"id": "cloudflare:flux-2-klein-9b", "provider": "cloudflare", "model": "@cf/black-forest-labs/flux-2-klein-9b",
     "label": "FLUX.2 klein 9B", "note": "Cloudflare · sharper detail than 4B"},
    {"id": "cloudflare:flux-2-dev", "provider": "cloudflare", "model": "@cf/black-forest-labs/flux-2-dev",
     "label": "FLUX.2 dev", "note": "Cloudflare · best FLUX quality, uses the free quota fast"},
    {"id": "cloudflare:lucid-origin", "provider": "cloudflare", "model": "@cf/leonardo/lucid-origin",
     "label": "Leonardo Lucid Origin", "note": "Cloudflare · photo-real, only 3 or 4 free images a day"},
    {"id": "cloudflare:phoenix-1.0", "provider": "cloudflare", "model": "@cf/leonardo/phoenix-1.0",
     "label": "Leonardo Phoenix 1.0", "note": "Cloudflare · strong prompt following"},
    {"id": "huggingface:flux-schnell", "provider": "huggingface", "model": "black-forest-labs/FLUX.1-schnell",
     "label": "FLUX.1 schnell (HF)", "note": "Hugging Face credits · fast"},
    {"id": "huggingface:flux-dev", "provider": "huggingface", "model": "black-forest-labs/FLUX.1-dev",
     "label": "FLUX.1 dev (HF)", "note": "Hugging Face credits · higher quality"},
    {"id": "pollinations:flux", "provider": "pollinations", "model": "flux",
     "label": "FLUX (Pollinations)", "note": "Pollinations · free sign-up credit"},
    {"id": "pollinations:z-image-turbo", "provider": "pollinations", "model": "tongyi-mai/z-image-turbo",
     "label": "Z-Image Turbo", "note": "Pollinations · realistic, fast"},
    {"id": "zhipu:cogview-3-flash", "provider": "zhipu", "model": "cogview-3-flash",
     "label": "CogView-3 Flash", "note": "Zhipu AI · free model"},
]
 
VIDEO_MODELS = [
    {"id": "huggingface:wan-2.2", "provider": "huggingface", "model": "Wan-AI/Wan2.2-TI2V-5B", "clip": 3,
     "label": "Wan 2.2", "note": "Hugging Face credits · good motion, about 3.5 s per clip"},
    {"id": "zhipu:cogvideox-flash", "provider": "zhipu", "model": "cogvideox-flash", "clip": 5,
     "label": "CogVideoX Flash", "note": "Zhipu AI · free model"},
    {"id": "pollinations:wan", "provider": "pollinations", "model": "wan", "clip": 15,
     "label": "Wan (Pollinations)", "note": "Pollinations · PAID balance only, up to 15 s per clip"},
    {"id": "cloudflare:vidu-q3", "provider": "cloudflare", "model": "vidu/q3-pro", "clip": 16,
     "label": "Vidu Q3 Pro", "note": "Cloudflare · PAID, about $0.05 per second at 540p"},
    {"id": "slideshow", "provider": "slideshow", "model": "ffmpeg", "clip": 999,
     "label": "Cloudflare images to video", "note": "Free · moving video made from Cloudflare FLUX pictures"},
]
IMAGE_BY_ID = {m["id"]: m for m in IMAGE_MODELS}
VIDEO_BY_ID = {m["id"]: m for m in VIDEO_MODELS}
 
 
def hf_token():
    """HF_TOKEN if set, else the LLM_n_KEY whose LLM_n_URL is Hugging Face."""
    if env("HF_TOKEN"):
        return env("HF_TOKEN")
    for i in range(1, 6):
        if "huggingface" in env(f"LLM_{i}_URL").lower() and env(f"LLM_{i}_KEY"):
            return env(f"LLM_{i}_KEY")
    return ""
 
 
def provider_ready(provider):
    if provider == "cloudflare":
        return bool(env("CF_ACCOUNT_ID") and env("CF_API_TOKEN"))
    if provider == "huggingface":
        return bool(hf_token())
    if provider == "pollinations":
        return bool(env("POLLINATIONS_API_KEY"))
    if provider == "zhipu":
        return bool(env("ZHIPU_API_KEY"))
    if provider == "slideshow":
        return bool(ffmpeg_path())
    return False
 
 
def _ready(m):
    if m["id"] == "cloudflare:vidu-q3" and env("CF_VIDEO_ENABLED") != "1":
        return False      # paid: only offered when switched on in .env
    return provider_ready(m["provider"])
 
 
def media_model_options():
    """For the Image / Video tabs. Never returns keys."""
    def rows(models):
        return [{"id": m["id"], "label": m["label"], "provider": m["provider"], "note": m["note"],
                 "ready": _ready(m)} for m in models]
    return {"image": rows(IMAGE_MODELS), "video": rows(VIDEO_MODELS),
            "limits": {"images": MAX_IMAGES, "seconds": MAX_VIDEO_SECONDS}}
 
 
# Auto (recommended) = CLOUDFLARE ONLY, for images and for video. Other services are used only when
# you pick them yourself in Advanced options, and if that pick fails, Cloudflare takes over.
AUTO_IMAGE = ["cloudflare:flux-2-klein-4b", "cloudflare:flux-1-schnell", "cloudflare:flux-2-klein-9b",
              "cloudflare:phoenix-1.0"]
# Cloudflare's only AI video model (Vidu Q3) is PAID, so it is used only with CF_VIDEO_ENABLED=1.
# Otherwise Auto video = a moving video (slow zoom, scene by scene) built from Cloudflare FLUX pictures.
AUTO_VIDEO = ["cloudflare:vidu-q3", "slideshow"]
 
 
def image_chain(choice="auto"):
    """The chosen model first, then the Cloudflare models as backups. Only models whose keys are in .env."""
    chain = []
    if choice and choice != "auto" and choice in IMAGE_BY_ID:
        chain.append(IMAGE_BY_ID[choice])
    chain += [IMAGE_BY_ID[i] for i in AUTO_IMAGE if IMAGE_BY_ID[i] not in chain]
    return [m for m in chain if _ready(m)]
 
 
def video_chain(choice="auto"):
    chain = []
    if choice and choice != "auto" and choice in VIDEO_BY_ID:
        chain.append(VIDEO_BY_ID[choice])
    chain += [VIDEO_BY_ID[i] for i in AUTO_VIDEO if VIDEO_BY_ID[i] not in chain]
    return [m for m in chain if _ready(m)]
 
 
# =====================================================================================
# 3. Providers
# =====================================================================================
class MediaError(RuntimeError):
    pass
 
 
def _http_error(name, r):
    hints = {
        "cloudflare": {429: " (daily free limit used up; resets 05:30 IST)",
                       401: " (CF_API_TOKEN wrong or missing the Workers AI permission)"},
        "huggingface": {401: " (HF token needs the 'Make calls to Inference Providers' permission)",
                        402: " (no Hugging Face Inference credits left this month)",
                        403: " (HF token lacks the Inference Providers permission)"},
        "pollinations": {401: " (POLLINATIONS_API_KEY wrong)", 402: " (Pollinations balance used up)"},
        "zhipu": {401: " (ZHIPU_API_KEY wrong)", 429: " (Zhipu rate limit, try later)"},
    }
    hint = hints.get(name, {}).get(r.status_code, "")
    return MediaError(f"{name} HTTP {r.status_code}{hint}: {r.text[:160]}")
 
 
def _download(url, limit=200 * 1024 * 1024, timeout=180):
    if urlparse(url).scheme != "https":
        raise MediaError("the provider returned an unexpected link")
    with httpx.Client(timeout=timeout, follow_redirects=True, headers=UA) as h:
        r = h.get(url)
    if r.status_code != 200:
        raise MediaError(f"download failed: HTTP {r.status_code}")
    return r.content[:limit]
 
 
def _b64(s):
    if s.startswith("data:"):
        s = s.split(",", 1)[1]
    return base64.b64decode(s)
 
 
def _image_from_json(data):
    """Finds the picture in the many shapes providers answer with."""
    res = data.get("result", data) if isinstance(data, dict) else data
    if isinstance(res, dict):
        for key in ("image", "images", "url", "output"):
            v = res.get(key)
            if isinstance(v, list) and v:
                v = v[0]
            if isinstance(v, dict):
                v = v.get("url") or v.get("b64_json") or v.get("image")
            if isinstance(v, str) and v:
                return _download(v) if v.startswith("http") else _b64(v)
    raise MediaError("no image in the answer: " + json.dumps(data)[:160])
 
 
def _cf_url(model):
    return f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/ai/run/{model}"
 
 
def image_cloudflare(m, prompt, w, h):
    auth = {"Authorization": f"Bearer {env('CF_API_TOKEN')}", **UA}
    model = m["model"]
    cw, ch = (min(1440, w), min(1440, h)) if "lucid" in model or "phoenix" in model else (1024, int(1024 * h / w) // 16 * 16)
    with httpx.Client(timeout=120) as c:
        if "flux-2" in model:                       # FLUX.2 models take a multipart form
            form = {"prompt": (None, prompt), "width": (None, str(cw)), "height": (None, str(ch))}
            r = c.post(_cf_url(model), headers=auth, files=form)
        elif "flux-1-schnell" in model:             # fixed 1024 x 1024, we crop afterwards
            r = c.post(_cf_url(model), headers=auth, json={"prompt": prompt, "steps": 4})
        else:                                       # Leonardo models
            r = c.post(_cf_url(model), headers=auth, json={"prompt": prompt, "width": cw, "height": ch, "num_steps": 20})
    if r.status_code != 200:
        raise _http_error("cloudflare", r)
    if r.headers.get("content-type", "").startswith("image/"):
        return r.content
    return _image_from_json(r.json())
 
 
def image_huggingface(m, prompt, w, h):
    """Same call your working Hugging Face setup uses: InferenceClient -> fal-ai."""
    from huggingface_hub import InferenceClient
    client = InferenceClient(provider=env("HF_IMAGE_PROVIDER", "fal-ai"), api_key=hf_token(), timeout=180)
    try:
        img = client.text_to_image(prompt=prompt, model=m["model"], width=w // 16 * 16, height=h // 16 * 16)
    except Exception as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        hint = {401: " (HF token needs the 'Make calls to Inference Providers' permission)",
                402: " (no Hugging Face Inference credits left this month)"}.get(code, "")
        raise MediaError(f"huggingface {type(e).__name__}{hint}: {str(e)[:160]}")
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
 
 
def image_pollinations(m, prompt, w, h):
    url = f"https://gen.pollinations.ai/image/{quote(prompt, safe='')}"
    params = {"model": m["model"], "width": min(w, 1344), "height": min(h, 1344), "seed": -1, "nologo": "true"}
    with httpx.Client(timeout=180, follow_redirects=True) as c:
        r = c.get(url, params=params, headers={"Authorization": f"Bearer {env('POLLINATIONS_API_KEY')}", **UA})
    if r.status_code != 200:
        raise _http_error("pollinations", r)
    if not r.headers.get("content-type", "").startswith("image/"):
        raise MediaError("pollinations did not return a picture: " + r.text[:120])
    return r.content
 
 
def _zhipu_base():
    return env("ZHIPU_BASE_URL", "https://open.bigmodel.cn/api/paas/v4").rstrip("/")
 
 
def image_zhipu(m, prompt, w, h):
    size = "1024x1024" if w == h else ("864x1152" if h > w else "1344x768")
    with httpx.Client(timeout=180) as c:
        r = c.post(f"{_zhipu_base()}/images/generations", headers={"Authorization": f"Bearer {env('ZHIPU_API_KEY')}", **UA},
                   json={"model": m["model"], "prompt": prompt[:1000], "size": size})
    if r.status_code != 200:
        raise _http_error("zhipu", r)
    data = r.json().get("data") or []
    if not data or not data[0].get("url"):
        raise MediaError("zhipu returned no image")
    return _download(data[0]["url"])
 
 
IMAGE_FUNCS = {"cloudflare": image_cloudflare, "huggingface": image_huggingface,
               "pollinations": image_pollinations, "zhipu": image_zhipu}
 
 
def cover(img, size):
    """Crop to fill exactly size=(w, h) without stretching."""
    W, H = size
    s = max(W / img.width, H / img.height)
    img = img.resize((max(W, round(img.width * s)), max(H, round(img.height * s))), Image.LANCZOS)
    left, top = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))
 
 
def to_jpeg(raw, aspect):
    """Every post picture becomes a JPEG of the right shape (Instagram only accepts JPEG)."""
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise MediaError("the provider sent something that is not a picture")
    if img.width < 256 or img.height < 256:
        raise MediaError("the picture was too small")
    out = io.BytesIO()
    cover(img, IMAGE_SIZE.get(aspect, (1080, 1080))).save(out, "JPEG", quality=92)
    return out.getvalue()
 
 
def _key_problem(e):
    """Wrong key or no credits: the provider's other models will fail the same way, so skip them."""
    t = str(e)
    return any(x in t for x in ("HTTP 401", "HTTP 402", "HTTP 403", "credits", "permission"))
 
 
def make_image(prompt, aspect="1:1", choice="auto"):
    """Returns (jpeg_bytes, model_id). Tries the chosen model, then the backups."""
    chain = image_chain(choice)
    if not chain:
        raise MediaError("No image service is set up. Add CF_ACCOUNT_ID and CF_API_TOKEN (or another image key) to .env")
    w, h = IMAGE_SIZE.get(aspect, (1080, 1080))
    errors, dead = [], set()
    for m in chain:
        if m["provider"] in dead:
            continue
        try:
            return to_jpeg(IMAGE_FUNCS[m["provider"]](m, prompt, w, h), aspect), m["id"]
        except Exception as e:
            print(f"[media] image {m['id']} failed: {str(e)[:200]}")
            errors.append(f"{m['label']}: {str(e)[:160]}")
            if _key_problem(e):
                dead.add(m["provider"])
    raise MediaError(" | ".join(errors))
 
 
# ---------------- video providers: each returns the bytes of ONE mp4 clip ----------------
def _aspect_ratio(aspect):
    return "9:16" if aspect in ("9:16", "4:5") else aspect
 
 
def video_huggingface(m, prompt, seconds, aspect):
    from huggingface_hub import InferenceClient
    client = InferenceClient(provider=env("HF_VIDEO_PROVIDER", "fal-ai"), api_key=hf_token(), timeout=900)
    last = None
    for extra in ({"aspect_ratio": _aspect_ratio(aspect)}, None):   # if the shape is refused, try without it
        try:
            raw = (client.text_to_video(prompt=prompt, model=m["model"], extra_body=extra) if extra
                   else client.text_to_video(prompt=prompt, model=m["model"]))
            break
        except Exception as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            hint = {401: " (HF token needs the 'Make calls to Inference Providers' permission)",
                    402: " (no Hugging Face Inference credits left this month)",
                    403: " (HF token lacks the Inference Providers permission)"}.get(code, "")
            last = MediaError(f"huggingface {type(e).__name__}{hint}: {str(e)[:160]}")
            if code in (401, 402, 403):
                raise last
    else:
        raise last
    return bytes(raw)
 
 
def video_zhipu(m, prompt, seconds, aspect):
    size = {"9:16": "1080x1920", "4:5": "1080x1920", "16:9": "1920x1080"}.get(aspect, "1024x1024")
    body = {"model": m["model"], "prompt": prompt[:500], "size": size, "with_audio": False}
    if m["model"] == "cogvideox-3":
        body["duration"] = 10 if seconds > 5 else 5
    auth = {"Authorization": f"Bearer {env('ZHIPU_API_KEY')}", **UA}
    with httpx.Client(timeout=60) as c:
        r = c.post(f"{_zhipu_base()}/videos/generations", headers=auth, json=body)
        if r.status_code != 200:
            raise _http_error("zhipu", r)
        task = r.json().get("id")
        if not task:
            raise MediaError("zhipu gave no task id: " + r.text[:120])
        deadline = time.time() + 900
        while time.time() < deadline:
            time.sleep(6)
            s = c.get(f"{_zhipu_base()}/async-result/{task}", headers=auth)
            if s.status_code != 200:
                raise _http_error("zhipu", s)
            data = s.json()
            if data.get("task_status") == "SUCCESS":
                url = ((data.get("video_result") or [{}])[0]).get("url")
                if not url:
                    raise MediaError("zhipu finished without a video link")
                return _download(url)
            if data.get("task_status") == "FAIL":
                raise MediaError("zhipu could not make this clip: " + json.dumps(data)[:160])
    raise MediaError("zhipu took longer than 15 minutes")
 
 
def video_pollinations(m, prompt, seconds, aspect):
    w, h = {"9:16": (720, 1280), "4:5": (720, 1280), "16:9": (1280, 720)}.get(aspect, (960, 960))
    url = f"https://gen.pollinations.ai/video/{quote(prompt[:900], safe='')}"
    params = {"model": m["model"], "duration": max(2, min(m["clip"], int(math.ceil(seconds)))), "width": w, "height": h}
    with httpx.Client(timeout=900, follow_redirects=True) as c:
        r = c.get(url, params=params, headers={"Authorization": f"Bearer {env('POLLINATIONS_API_KEY')}", **UA})
    if r.status_code != 200:
        raise _http_error("pollinations", r)
    ctype = r.headers.get("content-type", "")
    if ctype.startswith("video/"):
        return r.content
    if "json" in ctype:
        data = r.json()
        link = data.get("url") or data.get("video") or (data.get("result") or {}).get("video")
        if link:
            return _download(link)
    raise MediaError("pollinations did not return a video: " + r.text[:120])
 
 
def video_cloudflare(m, prompt, seconds, aspect):
    url = f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/ai/run"
    body = {"model": m["model"], "input": {"prompt": prompt, "duration": max(1, min(16, int(math.ceil(seconds)))),
                                            "resolution": "540p", "audio": False,
                                            "aspect_ratio": _aspect_ratio(aspect) if aspect != "4:5" else "3:4"}}
    with httpx.Client(timeout=900) as c:
        r = c.post(url, headers={"Authorization": f"Bearer {env('CF_API_TOKEN')}", **UA}, json=body)
    if r.status_code != 200:
        raise _http_error("cloudflare", r)
    data = r.json()
    res = data.get("result") or data
    for path in (("result", "video"), ("video",), ("url",)):
        v = res
        for k in path:
            v = v.get(k) if isinstance(v, dict) else None
        if isinstance(v, str) and v.startswith("http"):
            return _download(v)
    raise MediaError("cloudflare video answer had no video link: " + json.dumps(data)[:160])
 
 
VIDEO_FUNCS = {"huggingface": video_huggingface, "zhipu": video_zhipu,
               "pollinations": video_pollinations, "cloudflare": video_cloudflare}
 
 
# =====================================================================================
# 4. ffmpeg: measure, join and cut the clips to the exact length
# =====================================================================================
def ffmpeg_path():
    return env("FFMPEG_PATH") or shutil.which("ffmpeg")
 
 
def _run(cmd, timeout=600):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise MediaError("ffmpeg failed: " + p.stderr[-300:])
    return p
 
 
def clip_seconds(path):
    """Length of a video in seconds (read from ffmpeg's own output, so ffprobe is not needed)."""
    p = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=60)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
    if not m:
        raise MediaError("this clip is not a readable video")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
 
 
def join_clips(clips, seconds, aspect, out):
    """Scale and crop every clip to one size, join them in order and cut to EXACTLY `seconds`.
    If the clips are a little short, the last frame is held for the missing part."""
    W, H = VIDEO_SIZE.get(aspect, (1080, 1080))
    ff = ffmpeg_path()
    total = sum(clip_seconds(c) for c in clips)
    norm = ",".join([f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", "fps=25", "setsar=1",
                     "format=yuv420p"])
    parts = "".join(f"[{i}:v]{norm}[v{i}];" for i in range(len(clips)))
    chain = parts + "".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[j]"
    pad = max(0.0, seconds - total)
    chain += f";[j]tpad=stop_mode=clone:stop_duration={pad + 0.5:.2f}[v]" if pad > 0 else ";[j]null[v]"
    cmd = [ff, "-y", "-hide_banner"]
    for c in clips:
        cmd += ["-i", str(c)]
    # a silent sound track: some apps treat videos without one as broken
    cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-filter_complex", chain, "-map", "[v]", "-map", f"{len(clips)}:a",
            "-t", f"{seconds:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(out)]
    _run(cmd, timeout=900)
    return clip_seconds(out)
 
 
def _caption(img, text):
    if not text:
        return img
    W, H = img.size
    base = img.convert("RGBA")
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(int(H * 0.65), H):
        gd.line([(0, y), (W, y)], fill=(8, 6, 30, int(215 * (y - H * 0.65) / (H * 0.35))))
    base = Image.alpha_composite(base, grad)
    d = ImageDraw.Draw(base)
    font = None
    for name in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 56)
            break
        except OSError:
            pass
    font = font or ImageFont.load_default()
    words, lines, line = text.split(), [], ""
    for w_ in words:
        trial = (line + " " + w_).strip()
        if d.textlength(trial, font=font) <= W - 160:
            line = trial
        else:
            lines.append(line)
            line = w_
    lines.append(line)
    y = H - 80 - len(lines[:3]) * 70
    for ln in lines[:3]:
        d.text((80, y), ln, font=font, fill="white")
        y += 70
    return base.convert("RGB")
 
 
def slideshow_clips(image_paths, captions, seconds, aspect, folder):
    """The old storyboard video: each picture with a slow zoom. Only used when chosen or as the last backup."""
    W, H = VIDEO_SIZE.get(aspect, (1080, 1080))
    per = max(1.0, seconds / max(1, len(image_paths)))
    frames = int(per * 25)
    clips = []
    for i, p in enumerate(image_paths):
        frame = _caption(cover(Image.open(p).convert("RGB"), (W, H)), captions[i] if i < len(captions) else "")
        png = folder / f"_slide_{i + 1}.png"
        frame.save(png)
        clip = folder / f"_slide_{i + 1}.mp4"
        zoom = "'min(zoom+0.0010,1.2)'" if i % 2 == 0 else "'if(eq(on,1),1.2,max(zoom-0.0010,1.0))'"
        vf = (f"scale={W * 2}:{H * 2},zoompan=z={zoom}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=25,"
              "format=yuv420p")
        _run([ffmpeg_path(), "-y", "-hide_banner", "-i", str(png), "-vf", vf, "-frames:v", str(frames),
              "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], timeout=300)
        png.unlink(missing_ok=True)
        clips.append(clip)
    return clips
 
 
def make_video(shots, seconds, aspect, choice, folder, image_paths=(), captions=(), log=print):
    """Makes ONE video of exactly `seconds` seconds from the shot descriptions.
    Clips are made until they cover the length, then joined and cut. Returns (path, model_id, clips_used)."""
    if not ffmpeg_path():
        raise MediaError("ffmpeg is not installed, so clips can't be joined. Install it and set FFMPEG_PATH in .env")
    chain = video_chain(choice)
    if not chain:
        raise MediaError("No video service is set up. Add HF_TOKEN, ZHIPU_API_KEY or POLLINATIONS_API_KEY to .env "
                         "(or choose Slideshow in Advanced options > Video)")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "video_1.mp4"
    shots = [s.strip() for s in shots if s and s.strip()] or ["A cinematic shot of the subject"]
    errors, dead = [], set()
    for m in chain:
        if m["provider"] in dead:
            continue
        tmp = Path(tempfile.mkdtemp(prefix="clips_", dir=folder))
        try:
            if m["provider"] == "slideshow":
                frames, caps = list(image_paths), list(captions)
                if len(frames) < 2:
                    # Not enough post pictures (for example a video-only reel): draw one scene per shot with
                    # Cloudflare. These frames are only used inside the video, not added as post pictures.
                    want = max(2, min(6, math.ceil(seconds / 4)))
                    frames, caps = frames[:1], caps[:1]
                    for k in range(want - len(frames)):
                        jpg, _ = make_image(shots[k % len(shots)], "1:1" if aspect == "1:1" else ("16:9" if aspect == "16:9" else "4:5"))
                        f = tmp / f"frame_{k + 1}.jpg"
                        f.write_bytes(jpg)
                        frames.append(f)
                        caps.append("")
                clips = slideshow_clips(frames, caps, seconds, aspect, tmp)
            else:
                clips, have, i = [], 0.0, 0
                max_clips = min(12, int(math.ceil(seconds / max(2, m["clip"] - 1))) + 2)
                while have < seconds - 0.3 and len(clips) < max_clips:
                    left = seconds - have
                    prompt = shots[i % len(shots)]
                    if i >= len(shots):
                        prompt += ", continuing the same scene from a different camera angle"
                    log(f"[media] {m['id']} clip {i + 1}: {prompt[:80]}")
                    raw = VIDEO_FUNCS[m["provider"]](m, prompt, left, aspect)
                    if not raw or len(raw) < 5000:
                        raise MediaError("the clip came back empty")
                    path = tmp / f"clip_{i + 1}.mp4"
                    path.write_bytes(raw)
                    have += clip_seconds(path)
                    clips.append(path)
                    i += 1
                if have < seconds * 0.6:
                    log(f"[media] clips only cover {have:.1f}s of {seconds}s; the last frame is held for the rest")
            length = join_clips(clips, seconds, aspect, out)
            return out, m["id"], len(clips), round(length, 1)
        except Exception as e:
            print(f"[media] video {m['id']} failed: {str(e)[:300]}")
            errors.append(f"{m['label']}: {str(e)[:200]}")
            if _key_problem(e):
                dead.add(m["provider"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    raise MediaError(" | ".join(errors))
 
 
def clip_length(choice="auto"):
    chain = video_chain(choice)
    return chain[0]["clip"] if chain else 5
 
 
def sound_ready():
    return bool(env("FREESOUND_API_KEY") or env("ELEVENLABS_API_KEY") or music_library())


# ---------------- background music + sound effects ----------------
# Music: the owner's own licensed tracks in storage/music (Pixabay Music, Mixkit, bought tracks...), else Freesound (CC0).
# Effects: Freesound short sounds (CC0), else ElevenLabs AI sound effects. ffmpeg mixes both under the video:
# music quiet and looped with fades, effects louder near the start. Volumes: MUSIC_VOLUME, SFX_VOLUME in .env.
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg")


def _vol(name, default):
    try:
        return max(0.0, min(2.0, float(env(name, str(default)))))
    except ValueError:
        return default


def music_library():
    """Audio files in storage/music (or MUSIC_LIBRARY_DIR). Name files by mood, e.g. upbeat-corporate-01.mp3;
    a .txt with the same name holds the licence / credit line (shown in the progress list)."""
    d = Path(env("MUSIC_LIBRARY_DIR") or (Path(__file__).resolve().parent / "storage" / "music"))
    try:
        return sorted(p for p in d.iterdir() if p.suffix.lower() in AUDIO_EXT) if d.is_dir() else []
    except OSError:
        return []


def _words(s):
    return [w.lower() for w in re.findall(r"[a-zA-Z]+", s or "") if len(w) > 2]


def _from_library(words):
    files = music_library()
    if not files:
        return None
    want = set(_words(words)) - {"music", "background", "track", "song"}
    score = lambda p: len(want & set(re.findall(r"[a-z]+", p.stem.lower())))
    best = max(files, key=score)
    if score(best) == 0:
        if env("FREESOUND_API_KEY"):
            return None  # nothing matches the mood: let Freesound search for it
        best = files[sum(map(ord, words or "x")) % len(files)]
    note = best.with_suffix(".txt")
    credit = note.read_text(encoding="utf-8", errors="ignore").strip()[:120] if note.exists() else best.name
    return best.read_bytes(), f"music from your library: {credit}"


def _freesound(words, dmin, dmax):
    ws = _words(words)[:5] or ["ambience"]
    tries = [" ".join(ws), " ".join(ws[:2]), ws[0]]
    with httpx.Client(timeout=60, follow_redirects=True, headers=UA) as c:
        for q in dict.fromkeys(tries):
            r = c.get("https://freesound.org/apiv2/search/", params={
                "query": q, "token": env("FREESOUND_API_KEY"), "page_size": 8, "sort": "score",
                "filter": f'license:"Creative Commons 0" duration:[{dmin:g} TO {dmax:g}]',
                "fields": "id,name,username,duration,previews"})
            if r.status_code in (401, 403):
                raise MediaError("freesound HTTP 401 (FREESOUND_API_KEY wrong)")
            if r.status_code != 200:
                raise _http_error("freesound", r)
            for hit in r.json().get("results") or []:
                url = (hit.get("previews") or {}).get("preview-hq-mp3")
                if url:
                    return _download(url, limit=30 * 1024 * 1024), f"\"{hit['name'][:40]}\" by {hit['username']} (Freesound, CC0)"
    raise MediaError(f"freesound found nothing for '{tries[0]}'")


def _get_music(words, seconds):
    errors = []
    got = _from_library(words)
    if got:
        return got
    if env("FREESOUND_API_KEY"):
        q = words if "music" in words.lower() else f"{words} music"
        try:
            audio, credit = _freesound(q, max(5, min(seconds, 30) // 2), 600)
            return audio, "music " + credit
        except Exception as e:
            errors.append(str(e)[:150])
    raise MediaError("no background music found: " + (" | ".join(errors) or "add tracks to storage/music or FREESOUND_API_KEY"))


def _get_effect(words, description, seconds):
    errors = []
    order = ["freesound", "elevenlabs"]
    if env("SOUND_PROVIDER") == "elevenlabs":
        order.reverse()
    for name in order:
        try:
            if name == "freesound" and env("FREESOUND_API_KEY"):
                audio, credit = _freesound(words, 0.5, max(3, min(15, seconds)))
                return audio, "effect " + credit
            if name == "elevenlabs" and env("ELEVENLABS_API_KEY"):
                audio, _ = sound_elevenlabs(words, description or words, min(seconds, 10))
                return audio, "effect by ElevenLabs AI"
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
    raise MediaError("no sound effect found: " + (" | ".join(errors) or "add FREESOUND_API_KEY or ELEVENLABS_API_KEY"))


def _mix(video, music_file, effect_file, seconds):
    """Mixes music (looped, faded) and/or one effect under the video. The picture is not re-encoded."""
    cmd, parts, labels, n = [ffmpeg_path(), "-y", "-hide_banner", "-i", str(video)], [], [], 1
    fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"
    if music_file:
        cmd += ["-stream_loop", "-1", "-i", str(music_file)]
        fo = max(0.0, seconds - 1.5)
        parts.append(f"[{n}:a]{fmt},volume={_vol('MUSIC_VOLUME', 0.35)},afade=t=in:st=0:d=1,afade=t=out:st={fo:.2f}:d=1.5[m]")
        labels.append("[m]")
        n += 1
    if effect_file:
        cmd += ["-i", str(effect_file)]
        delay = int(float(env("SFX_DELAY_SECONDS", "0.4") or 0.4) * 1000)
        parts.append(f"[{n}:a]{fmt},volume={_vol('SFX_VOLUME', 1.0)},adelay={delay}|{delay},apad[s]")
        labels.append("[s]")
    if len(labels) == 2:
        parts.append("[m][s]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        parts.append(f"{labels[0]}anull[a]")
    out = video.with_name("_with_sound.mp4")
    _run(cmd + ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", str(out)], timeout=300)
    out.replace(video)


def add_audio(video, music, effects, description, seconds):
    """Background music and/or a sound effect under the video. music / effects = a few English words, or "" for none.
    Returns a credit note for the progress list. A part that fails is skipped; raises only if nothing could be added."""
    music_file = effect_file = None
    credits, errors = [], []
    try:
        if music:
            audio, credit = _get_music(music, seconds)
            music_file = video.with_name("_music.audio")
            music_file.write_bytes(audio)
            credits.append(credit)
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if effects:
            audio, credit = _get_effect(effects, description, seconds)
            effect_file = video.with_name("_effect.audio")
            effect_file.write_bytes(audio)
            credits.append(credit)
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if not (music_file or effect_file):
            raise MediaError(" | ".join(errors) or "no music or effect asked for")
        try:
            _mix(video, music_file, effect_file, seconds)
        except Exception as e:  # e.g. an old ffmpeg without amix normalize: keep just the music
            if not (music_file and effect_file):
                raise
            print(f"[media] mixing music + effect failed, keeping music only: {str(e)[:200]}")
            _mix(video, music_file, None, seconds)
            credits = credits[:1]
        return " · ".join(credits) + (f" (skipped: {'; '.join(errors)})" if errors else "")
    finally:
        for f in (music_file, effect_file):
            if f:
                f.unlink(missing_ok=True)
 
 
def sound_freesound(keywords, description, seconds):
    words = [w for w in re.findall(r"[a-zA-Z]+", keywords or description or "") if len(w) > 2][:5] or ["ambience"]
    tries = [" ".join(words), " ".join(words[:2]), words[0]]
    with httpx.Client(timeout=60, follow_redirects=True, headers=UA) as c:
        for q in dict.fromkeys(tries):
            r = c.get("https://freesound.org/apiv2/search/", params={
                "query": q, "token": env("FREESOUND_API_KEY"), "page_size": 8, "sort": "score",
                "filter": f'license:"Creative Commons 0" duration:[{max(2, min(seconds, 20) // 2)} TO 300]',
                "fields": "id,name,username,duration,previews"})
            if r.status_code in (401, 403):
                raise MediaError("freesound HTTP 401 (FREESOUND_API_KEY wrong)")
            if r.status_code != 200:
                raise _http_error("freesound", r)
            for hit in r.json().get("results") or []:
                url = (hit.get("previews") or {}).get("preview-hq-mp3")
                if url:
                    return _download(url, limit=30 * 1024 * 1024), f"Freesound: \"{hit['name'][:40]}\" by {hit['username']} (CC0)"
    raise MediaError(f"freesound found no free sound for '{tries[0]}'")
 
 
def sound_elevenlabs(keywords, description, seconds):
    with httpx.Client(timeout=120) as c:
        r = c.post("https://api.elevenlabs.io/v1/sound-generation",
                   headers={"xi-api-key": env("ELEVENLABS_API_KEY"), **UA},
                   json={"text": (description or keywords)[:450], "duration_seconds": float(min(30, max(1, seconds))),
                         "prompt_influence": 0.5, "model_id": env("ELEVENLABS_SFX_MODEL", "eleven_text_to_sound_v3")})
    if r.status_code != 200:
        raise _http_error("elevenlabs", r)
    return r.content, "ElevenLabs AI sound"
 
 
def sound_chain():
    order = ["freesound", "elevenlabs"]
    if env("SOUND_PROVIDER") == "elevenlabs":
        order.reverse()
    keys = {"freesound": "FREESOUND_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY"}
    return [n for n in order if env(keys[n])]
 
 
def add_sound(video, keywords, description, seconds):
    """Puts a sound track under the video (looped to the full length, soft fade in and out).
    Returns a note for the progress list. The picture is not re-encoded."""
    funcs = {"freesound": sound_freesound, "elevenlabs": sound_elevenlabs}
    errors = []
    for name in sound_chain():
        try:
            audio, credit = funcs[name](keywords, description, seconds)
            if len(audio) < 2000:
                raise MediaError("the sound came back empty")
            src = video.with_name("_sound.mp3")
            src.write_bytes(audio)
            out = video.with_name("_with_sound.mp4")
            fade_out = max(0.0, seconds - 1.0)
            _run([ffmpeg_path(), "-y", "-hide_banner", "-i", str(video), "-stream_loop", "-1", "-i", str(src),
                  "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                  "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.2f}:d=1,volume=0.9",
                  "-c:a", "aac", "-b:a", "128k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", str(out)], timeout=300)
            src.unlink(missing_ok=True)
            out.replace(video)
            return credit
        except Exception as e:
            print(f"[media] sound {name} failed: {str(e)[:200]}")
            errors.append(f"{name}: {str(e)[:150]}")
    raise MediaError(" | ".join(errors) or "no sound service set up (add FREESOUND_API_KEY to .env)")

