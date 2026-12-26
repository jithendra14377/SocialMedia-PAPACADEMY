"""Images and videos for PAPACADEMY Social Media.

What is in this file:
  1. parse_media_request()  reads "2 images, 10 sec video" from the user's prompt
  2. IMAGE_MODELS / VIDEO_MODELS  the models shown in Advanced options > Image / Video
  3. one small function per provider: Cloudflare (pictures) and Agnes AI (pictures and real video). Both are free.
     Hugging Face is in huggingface.py; fal.ai, Alibaba Cloud and Zhipu are in more_models.py
  4. make_image() / make_video()  try the chosen model first, then the others as backups
  5. make_video()  joins AI clips with ffmpeg and cuts them to EXACTLY the asked length

The text models (Gemini, Groq, Grok ...) are NOT used here. They only write the title,
description, hashtags, captions and the scene prompts.
"""
import base64, io, json, math, os, re, shutil, subprocess, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

import clear_look
import run_control
import soundbank

UA = {"User-Agent": "SocialFlowAI/1.0"}


def env(name, default=""):
    return os.environ.get(name, default).strip()


def env_int(name, default):
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


import free_video                                # noqa: E402  the same
import more_models                               # noqa: E402  it uses env() above

MAX_IMAGES = 5                                   # most images one post can have
MAX_VIDEO_SECONDS = 45                           # longest video
MIN_VIDEO_SECONDS = 3                            # Instagram and LinkedIn refuse shorter videos


def default_images():
    """How many pictures when the user writes "images" without a number."""
    return max(1, min(MAX_IMAGES, env_int("DEFAULT_IMAGES", 3)))


def default_seconds():
    return max(MIN_VIDEO_SECONDS, min(MAX_VIDEO_SECONDS, env_int("DEFAULT_VIDEO_SECONDS", 10)))


# =====================================================================================
# 1. Reading counts, length and shape from the prompt
#
# The rule (Part C): make ONLY what the user asked for.
#     "make a video about our villas"          -> one video, no pictures
#     "five images of our biryani"             -> five pictures, no video
#     "3 images and one 10 second video"       -> exactly that
#     nothing said about pictures or video     -> what the chosen format makes (Post = one picture)
# The Content page shows this plan before the agent starts, and the user can change every number there.
# =====================================================================================
WORDS = {"a": 1, "an": 1, "one": 1, "single": 1, "two": 2, "couple": 2, "pair": 2, "three": 3, "few": 3,
         "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15,
         "twenty": 20, "thirty": 30, "forty": 40, "fortyfive": 45, "sixty": 60, "half": 0.5}
NUM = r"(\d{1,3}(?:\.\d+)?|a|an|one|single|two|couple|pair|three|few|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|sixty)"
# Not a request for media: "our video editing course", "photo studio", "photo frames"
_NOT_IMG = r"(?!\s*-?\s*(?:studios?|edit\w*|frames?|shops?|albums?|booths?|shoots?|copier|copy|gallery|paper|print\w*|framing|walk)\b)"
_NOT_VID = r"(?!\s*-?\s*(?:courses?|edit\w*|production|games?|gaming|calls?|calling|conferenc\w*|streaming|cameras?|studios?|marketing|lessons?|lectures?|classes|tutorials?|kyc|door)\b)"
# short forms and common typos count too: img, imgs, imge, imgae, pic, pix, pics, photo ...
IMG = (r"(?:images?|imgs?|imges?|imgaes?|imags?|imaes?|immages?|imagez|pics?|pix|pictures?|pictres?|photos?|fotos?|"
       r"photographs?|posters?|slides?|creatives?|banners?|illustrations?)\b" + _NOT_IMG)
# vid, vids, vdo, vdos, vedio, vidio ... all mean video. "shorts" alone can be clothes, so it needs "youtube" in front.
VID = (r"(?:videos?|vids?|vdos?|vedios?|vidios?|vidoes?|viedos?|reels?|(?:youtube|yt)\s+shorts?|shorts?\s+(?=videos?)|"
       r"(?<!paper )(?<!hair )clips?|animations?)\b" + _NOT_VID)
# up to 3 describing words between the number and "images", but never a word that the number itself belongs to ("5 star", "3 bhk")
GAP = (r"(?:(?!(?:s|sec|secs|seconds?|mins?|minutes?|videos?|vids?|vdos?|reels?|clips?|and|with|or|of|to|for|in|on|at|star|stars|days?|"
       r"weeks?|months?|years?|hours?|bhk|percent|off|rupees|rs|acres?|floors?|people|students?|members?|am|pm|inch|kg|grams?|"
       r"litres?|times|steps?|rooms?|bedrooms?|cents?|yards?)\b)[a-z]+[\s-]+){0,3}")
SEC = r"(?:s|sec|secs|second|seconds)"
MIN = r"(?:m|min|mins|minute|minutes)"
# Telugu and Hindi, in their own letters and in English letters, turned into the English words above
_LOCAL = {
    "వీడియోలు": " videos ", "వీడియో": " video ", "రీల్స్": " reels ", "రీల్": " reel ",
    "చిత్రాలు": " images ", "చిత్రం": " image ", "ఫోటోలు": " photos ", "ఫొటోలు": " photos ", "ఫోటో": " photo ", "ఫొటో": " photo ",
    "ఇమేజ్‌లు": " images ", "ఇమేజెస్": " images ", "ఇమేజ్": " image ", "బొమ్మలు": " images ", "బొమ్మ": " image ",
    "సెకన్ల": " seconds ", "సెకండ్ల": " seconds ", "సెకన్లు": " seconds ", "సెకండ్లు": " seconds ", "నిమిషం": " minute ", "నిమిషాల": " minutes ",
    "మాత్రమే": " only ", "వద్దు": " notwanted ", "సంగీతం": " music ",
    "ఒకటి": " one ", "ఒక ": " one ", "రెండు": " two ", "మూడు": " three ", "నాలుగు": " four ", "ఐదు": " five ",
    "वीडियो": " video ", "तस्वीरें": " images ", "तस्वीर": " image ", "फोटो": " photo ", "इमेज": " image ", "सेकंड": " seconds ", "सेकेंड": " seconds ",
    "मिनट": " minute ", "केवल": " only ", "सिर्फ": " only ", "नहीं चाहिए": " notwanted ", "एक ": " one ", "दो ": " two ", "तीन": " three ", "चार": " four ",
    "पांच": " five ", "पाँच": " five ",
}
_LOCAL_LATIN = [
    (r"\bvideolu\b", "videos"), (r"\breelslu\b", "reels"), (r"\b(?:photolu|fotolu|imagelu|imageslu|bommalu|chitralu|chitraalu|tasveerein|tasveeren)\b", "images"),
    (r"\b(?:bomma|chitram|tasveer)\b", "image"), (r"\b(?:seconds?la|secondla|sekanla|sekandla)\b", "seconds"),
    (r"\b(?:matrame|maatrame|matram|maatram)\b", "only"), (r"\b(?:vaddu|voddu|vaddhu|nahi\s+chahiye|nahin\s+chahiye|not\s+(?:needed|required))\b", "notwanted"),
    (r"\bsirf\b", "only"), (r"\b(?:oka|okka|okati|ek)\b(?=\s)", "one"), (r"\b(?:rendu)\b", "two"),
    (r"\b(?:moodu|mudu|teen)\b(?=\s+(?:images?|photos?|pics?|pictures?|videos?|posters?))", "three"),
    (r"\b(?:nalugu|naalugu|char|chaar)\b(?=\s+(?:images?|photos?|pics?|pictures?|videos?|posters?))", "four"),
    (r"\b(?:aidu|ayidu|paanch|panch)\b", "five"),
]


def _num(tok):
    tok = tok.lower()
    try:
        return float(tok)
    except ValueError:
        return float(WORDS.get(tok, 0))


FORMAT_DEFAULTS = {          # (images, video, shape) when the words do not say. Video length: DEFAULT_VIDEO_SECONDS (10)
    "post": (1, False, "1:1"),
    "image": (1, False, "1:1"),
    "carousel": (3, False, "1:1"),
    "video": (0, True, "1:1"),
    "reel": (0, True, "9:16"),
    "short": (0, True, "9:16"),
}
# What the user picks on the Content page before anything is made. It decides what the post is; the words decide the numbers.
FORMATS = {"image": "Single image", "carousel": "Carousel", "reel": "Reel", "short": "YouTube Short", "video": "Video", "post": "Images and video"}


def fit_format(plan: dict, fmt: str) -> dict:
    """Makes the plan match the chosen post type."""
    asked, had_video = plan["images"], plan["video"]
    on = plan["sound_wanted"]
    if fmt in ("reel", "short", "video", "post") and not plan["video"]:
        plan.update(video=True, seconds=plan["seconds"] or default_seconds(), sound=on, music=on, effects=on, voice=on, captions=True)
    if fmt == "post":
        plan["images"] = max(1, asked)
    elif fmt in ("image", "carousel"):
        plan["video"], plan["seconds"] = False, 0
        plan["sound"] = plan["music"] = plan["effects"] = plan["voice"] = plan["captions"] = False
        if fmt == "carousel" and asked < 2:
            plan["images"] = 3
        plan["images"] = max(1, plan["images"])
        if had_video:
            plan["notes"].append(f"You picked {FORMATS[fmt]}, so no video is made. Pick Reel, YouTube Short or Video for a video.")
    elif fmt in ("reel", "short", "video"):
        if asked and plan["asked_images"]:
            plan["notes"].append(f"You picked {FORMATS[fmt]}, so only the video is made. Pick Images and video if you want both.")
        plan["images"] = 0
        if fmt != "video":
            plan["aspect"] = "9:16"
    return plan


def _plain(text: str) -> str:
    t = re.sub(r"https?://\S+", " ", text or "").lower()       # numbers inside links must not count
    for k in sorted(_LOCAL, key=len, reverse=True):
        t = t.replace(k, _LOCAL[k])
    t = t.replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'")
    for pat, word in _LOCAL_LATIN:
        t = re.sub(pat, word, t)
    return re.sub(r"[ \t]+", " ", t)


def parse_media_request(text: str, fmt: str = "") -> dict:
    """Reads what the user asked for, see the rule above. fit_format() then applies the chosen post type."""
    t = _plain(text)
    d_images, d_video, d_aspect = FORMAT_DEFAULTS.get(fmt, FORMAT_DEFAULTS["post"])
    notes = []

    # ---- refused in words: "no video", "without images", "video vaddu" ----
    no = r"\b(?:no|without|skip|zero|0|don'?t\s+(?:want|need|make|create|generate|add))\s+(?:an?\s+|any\s+|the\s+)?"
    refuse = lambda w: bool(re.search(no + w, t) or re.search(rf"\b{w}\s*notwanted\b", t))
    no_images, no_video = refuse(IMG), refuse(VID)
    if re.search(rf"\b(?:only|just)\s+(?:an?\s+|the\s+)?(?:{NUM}\s+)?(?:[\w-]+\s+){{0,2}}?{VID}|\b{VID}\s+only\b", t) and \
            not re.search(rf"\b(?:only|just)\s+(?:the\s+)?(?:{NUM}\s+)?{IMG}", t):
        no_images = True
    if re.search(rf"\b(?:only|just)\s+(?:the\s+)?(?:{NUM}\s+)?{IMG}|\b{IMG}\s+only\b", t):
        no_video = True

    # ---- images ----
    # "a video of our photos" asks for a video; "2 images and a video" asks for both
    m = re.search(rf"\bcarousel\s+(?:of|with)\s+{NUM}\b", t) or re.search(rf"(?<![\d.₹$])\b{NUM}[\s-]*{GAP}\b{IMG}", t)
    images = int(_num(m.group(1))) if m else 0
    said_images = images >= 1
    if not said_images:
        bare = re.search(r"(?:\b(?:generate|create|make|give|need|want|design|prepare|some|more|send|post|cheyi|kavali|banao|chahiye)\b[^.\n]{{0,25}}?|"
                         rf"\b(?:and|with|plus)\s+|^\s*)\b({IMG})", t) or re.search(rf"\b({IMG})\s+(?:and|with|plus|posts?|kavali|chahiye|cheyi|banao)\b", t)
        if not bare and not re.search(rf"\b{VID}", t):              # "5 star hotel images"
            bare = re.search(rf"\b({IMG})\s*$", t)
        if bare:
            said_images = True
            images = default_images() if bare.group(1).strip().endswith(("s", "z", "x")) else 1
        elif re.search(r"\bcarousel\b", t):
            said_images, images = True, 3
    t_video = re.sub(rf"{no}{VID}", " ", t)
    said_video = not no_video and bool(re.search(rf"\b{VID}", t_video))

    # ---- seconds ----
    seconds = None
    m = re.search(rf"(\d{{1,3}})\s*(?:-|to)\s*(\d{{1,3}})\s*-?\s*{SEC}\b", t)        # "10-15 sec" -> 15
    if m:
        seconds = int(m.group(2))
    else:
        m = re.search(rf"(\d{{1,3}}(?:\.\d+)?)\s*-?\s*{SEC}\b", t) or \
            re.search(rf"\b(five|six|eight|ten|fifteen|twenty|thirty|forty)\s*-?\s*(?:sec|secs|seconds?)\b", t)
        if m:
            seconds = int(round(_num(m.group(1))))
        else:
            m = re.search(rf"\b(\d{{1,2}}(?:\.\d+)?|a|an|one|half\s+an?|half)\s*-?\s*{MIN}\b", t)
            if m and said_video:      # "10 minutes from the metro" is not a video length
                tok = m.group(1).replace(" an", "").replace(" a", "").strip()
                seconds = int(round(_num(tok) * 60))
    if seconds and not said_video and (said_images or no_video):
        seconds = None
    asked_seconds = bool(seconds)

    # ---- which of the two ----
    video = False if no_video else (said_video or asked_seconds)
    if no_images:
        images, said_images = 0, True
    if not said_images and not video and not no_video:       # nothing said: the format decides
        images, video = d_images, d_video
    elif not said_images and not video:                      # only "no video" was said
        images = max(1, d_images)
    if images == 0 and not video:
        if no_images and not no_video:
            video = True
        else:
            images = 1                                       # a post needs something to show
    if images > MAX_IMAGES:
        notes.append(f"You asked for {images} images. The limit is {MAX_IMAGES}, so {MAX_IMAGES} are made.")
        images = MAX_IMAGES
    if seconds is None:
        seconds = default_seconds()
    if seconds > MAX_VIDEO_SECONDS:
        notes.append(f"You asked for a {seconds} second video. The limit is {MAX_VIDEO_SECONDS} seconds.")
    seconds = max(MIN_VIDEO_SECONDS, min(MAX_VIDEO_SECONDS, seconds))
    m = re.search(r"\b(\d{1,2}|two|three|four|five)\s+(?:[a-z-]+\s+){0,2}?(?:videos|vids|vdos|vedios|reels)\b", t)
    if video and m and _num(m.group(1)) > 1:
        notes.append("One post has one video. Make a new post for each extra video.")

    # ---- shape ----
    if re.search(r"\b9\s*:\s*16\b|\bvertical\b|\bportrait\b|\breels?\b|\bstor(?:y|ies)\b|\b(?:youtube|yt)\s+shorts?\b|\btiktok\b", t):
        aspect = "9:16"
    elif re.search(r"\b16\s*:\s*9\b|\blandscape\b|\bwidescreen\b|\bhorizontal\b", t):
        aspect = "16:9"
    elif re.search(r"\b4\s*:\s*5\b", t):
        aspect = "4:5"
    elif re.search(r"\b1\s*:\s*1\b|\bsquare\b", t):
        aspect = "1:1"
    else:
        aspect = d_aspect

    # ---- sound on the video ----
    if re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:sounds?(?!\s*effects?)|audio)\b|\b(?:silent|mute|muted)\b", t):
        sound = False
    elif re.search(r"\b(?:sounds?|audio|music|sfx|bgm|sound\s*effects?)\b", t):
        sound = True
    else:
        sound = env("DEFAULT_SOUND", "1") == "1"

    # background music and sound effects can each be switched off in the prompt ("no music", "only sound effects")
    music = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:background\s+)?(?:music|bgm)\b"
                          r"|\bonly\s+(?:the\s+)?(?:sound\s*effects?|sfx)\b|\bmusic\s*notwanted\b", t)
    effects = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:sound\s*effects?|sfx)\b"
                            r"|\bonly\s+(?:the\s+)?(?:background\s+)?music\b", t)
    asked_music = bool(re.search(r"\b(?:music|bgm|song)\b", t)) and music
    # voice-over, words on screen, and "one shot" instead of several edited scenes
    voice = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:voice|voice[\s-]*over|narrat\w+|speech|talking)\b|\bonly\s+(?:the\s+)?(?:background\s+)?music\b", t)
    captions = not re.search(r"\b(?:no|without|skip)\s+(?:any\s+)?(?:captions?|subtitles?|text|words|titles?)\b", t)
    one_take = bool(re.search(r"\b(?:one|single)\s+(?:continuous\s+)?(?:take|shot)\b|\bcontinuous\s+shot\b", t))
    wanted = sound
    sound = bool(video and sound and (music or effects or voice))
    return {"images": images, "video": video, "seconds": seconds if video else 0, "aspect": aspect,
            "sound": sound, "music": sound and music, "effects": sound and effects, "asked_music": asked_music,
            "voice": sound and voice, "captions": bool(video and captions), "style": "single" if one_take else "scenes", "sound_wanted": wanted,
            "asked_images": said_images, "asked_video": said_video, "asked_seconds": asked_seconds, "notes": notes}


def plan_media(text: str, fmt: str = "", options: dict | None = None) -> dict:
    """The final plan. `options` = what the user saw and confirmed on the Content page: it is followed exactly."""
    plan = fit_format(parse_media_request(text, fmt), fmt)
    if not options:
        return plan
    images = max(0, min(MAX_IMAGES, int(options.get("images") or 0)))
    video = bool(options.get("video"))
    if fmt in ("image", "carousel"):             # the chosen post type decides the kind, the numbers come from the screen
        images, video = max(2 if fmt == "carousel" else 1, images), False
    elif fmt in ("reel", "short", "video"):
        images, video = 0, True
    if not images and not video:
        images = 1
    plan.update(images=images, video=video, asked_images=True, notes=[])
    plan["seconds"] = max(MIN_VIDEO_SECONDS, min(MAX_VIDEO_SECONDS, int(options.get("seconds") or default_seconds()))) if video else 0
    if options.get("aspect") in IMAGE_SIZE:
        plan["aspect"] = options["aspect"]
    want = video and bool(options.get("sound", plan["sound"] or not plan["video"]))
    if want and not plan["sound"]:
        plan["music"], plan["effects"], plan["voice"] = True, True, True
    plan["sound"] = want
    if not want:
        plan["music"] = plan["effects"] = plan["voice"] = False
    for k in ("voice", "captions"):
        if k in options:
            plan[k] = video and bool(options[k]) and (k != "voice" or want)
    if options.get("voice_lang"):
        plan["voice_lang"] = str(options["voice_lang"])
    if options.get("style") in ("scenes", "single"):
        plan["style"] = options["style"]
    track = str(options.get("track") or "")
    if want and track == "none":
        plan["music"] = False
        plan["sound"] = plan["effects"] or plan["voice"]
    elif want and track:                         # the user picked this track in the Music list
        plan["music"], plan["track"] = True, track
    return fit_format(plan, fmt)


IMAGE_SIZE = {"1:1": (1080, 1080), "4:5": (1080, 1350), "9:16": (1080, 1350), "16:9": (1600, 900)}
VIDEO_SIZE = {"1:1": (1080, 1080), "4:5": (1080, 1350), "9:16": (1080, 1920), "16:9": (1920, 1080)}


# =====================================================================================
# 2. The models shown in Advanced options
# =====================================================================================
IMAGE_MODELS = [
    {"id": "agnes:image-2.5-flash", "provider": "agnes", "model": "agnes-image-2.5-flash",
     "label": "Agnes Image 2.5 Flash", "note": "Agnes AI · free, sharp 2K pictures, can keep the product in your attached photo"},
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
    *more_models.IMAGES,
]

VIDEO_MODELS = [
    *free_video.VIDEOS,
    {"id": "agnes:video-2.5-flash", "provider": "agnes", "model": "agnes-video-2.5-flash", "clip": 12, "min": 4, "audio": True,
     "label": "Agnes Video 2.5 Flash", "note": "Agnes AI · free real video, one take of up to 12 s, 720p"},
    {"id": "agnes:video-2.5", "provider": "agnes", "model": "agnes-video-2.5", "clip": 12, "min": 4, "audio": True, "size": "1080P",
     "paid": True, "label": "Agnes Video 2.5 (1080p)", "note": "Agnes AI · paid, full HD"},
    {"id": "agnes:video-3.0-preview", "provider": "agnes", "model": "agnes-video-3.0-preview", "clip": 10, "min": 4, "audio": True,
     "size": "1080P", "paid": True, "text_only": True, "label": "Agnes Video 3.0 Preview (1080p)", "note": "Agnes AI · paid, best quality"},
    {"id": "google:omni-1.2-flash", "provider": "google", "model": "gemini-omni-1.2-flash", "clip": 15, "min": 3, "audio": True, "paid": True,
     "multi": True, "label": "Gemini Omni 1.2 Flash", "note": "Google · paid, follows a script closely, cuts between scenes itself"},
    {"id": "fal:h3-max", "provider": "fal", "model": "h3-max", "clip": 15, "min": 5, "audio": True, "paid": True, "multi": True, "still": True,
     "label": "MiniMax H3 Max", "note": "fal.ai · paid, the fastest: a video in less than a minute, films a whole script of up to 15 s"},
    {"id": "fal:seedance-2.5", "provider": "fal", "model": "seedance-2.5", "clip": 30, "min": 4, "audio": True, "paid": True,
     "multi": True, "label": "Seedance 2.5", "note": "fal.ai · paid, top quality, up to 30 s with several scenes, most expensive"},
    *more_models.VIDEOS,
    {"id": "pexels:footage", "provider": "pexels", "model": "footage", "clip": 60, "min": 1,
     "label": "Real filmed clips", "note": "Pexels · free and fast, clips filmed by real people, not your own product or place"},
    {"id": "slideshow", "provider": "slideshow", "model": "ffmpeg", "clip": 999,
     "label": "Picture video", "note": "Free · NOT a real video: still pictures with a slow zoom, only made when you pick it"},
]
IMAGE_BY_ID = {m["id"]: m for m in IMAGE_MODELS}
VIDEO_BY_ID = {m["id"]: m for m in VIDEO_MODELS}


def provider_ready(provider):
    if provider == "cloudflare":
        return bool(env("CF_ACCOUNT_ID") and env("CF_API_TOKEN"))
    if provider == "agnes":
        return bool(env("AGNES_API_KEY"))
    if provider == "pexels":
        return bool(env("PEXELS_API_KEY") and ffmpeg_path())
    if provider == "slideshow":
        return bool(ffmpeg_path())
    if provider == "huggingface":
        import huggingface
        return huggingface.ready()
    if provider in ("google", "fal"):
        return paid_on(provider)
    if provider == "ltx":
        return free_video.ready()
    if provider in more_models.KEYS:
        return more_models.ready(provider)
    return False


def paid_on(provider="agnes"):
    """The owner switched a paid service on in .env: AGNES_PAID=1, GEMINI_PAID=1, or a fal.ai key."""
    import studio_tools
    return {"agnes": env("AGNES_PAID") == "1", "google": studio_tools.google_paid(), "fal": studio_tools.fal_ready()}.get(provider, False)


def _ready(m):
    return provider_ready(m["provider"]) and (not m.get("paid") or paid_on(m["provider"]))


NEEDS = {"cloudflare": "CF_ACCOUNT_ID and CF_API_TOKEN", "agnes": "AGNES_API_KEY", "huggingface": "HF_TOKEN", "ltx": "HF_TOKEN", "google": "GEMINI_PAID=1", "fal": "FAL_KEY",
         "pexels": "PEXELS_API_KEY", **more_models.KEYS}


def missing(provider: str) -> str:
    """What has to be written into .env for this service."""
    import studio_tools
    if provider == "fal" and env("FAL_KEY") and not studio_tools.fal_ready():
        return "the whole FAL_KEY (now only its first half is there, the part after the : is missing)"
    return NEEDS.get(provider, "")


def needs(m) -> str:
    """The line of .env that switches this model on. "" = it is on."""
    if provider_ready(m["provider"]) and (not m.get("paid") or paid_on(m["provider"])):
        return ""
    return "AGNES_PAID=1" if m["provider"] == "agnes" and m.get("paid") and provider_ready("agnes") else missing(m["provider"])


def media_model_options():
    """For the Image / Video tabs: every model, the ones that are ready first. Never returns keys."""
    def rows(models):
        return sorted(({"id": m["id"], "label": m["label"], "provider": m["provider"], "note": m["note"], "ready": _ready(m), "paid": bool(m.get("paid")) or m["provider"] == "huggingface",
                        "needs": needs(m)} for m in models), key=lambda r: not r["ready"])
    return {"image": rows(IMAGE_MODELS), "video": rows(VIDEO_MODELS),
            "limits": {"images": MAX_IMAGES, "seconds": MAX_VIDEO_SECONDS, "min_seconds": MIN_VIDEO_SECONDS},
            "auto": {k: next((m["label"] for m in _chain(k, "auto")), "") for k in ("image", "video")},
            "video_ready": bool(video_chain()), "image_ready": bool(image_chain())}


# Auto: the free services come first (LTX for videos, Agnes AI, Cloudflare for pictures, then the free amount of Alibaba Cloud, then Zhipu for videos), the paid ones, the cheapest first, after them as far as their key
# is in .env, and Hugging Face last, because its credits are used up fastest (huggingface.py). A slow or full service does not stop a post: the next one starts
# next to it. The 4B model of Cloudflare comes before 9B, which uses up the free day after about 7 pictures.
# The Super Admin can change the order on Super Admin > Limits and Credits (system settings "media").
# A video is always filmed by a video model. Still pictures with a zoom ("Picture video") are never used by themselves, only when somebody picks them.
AUTO_IMAGE = ["agnes:image-2.5-flash", "cloudflare:flux-2-klein-4b", "cloudflare:flux-1-schnell", "alibaba:wan-2.7-image", "cloudflare:flux-2-klein-9b",
              "cloudflare:phoenix-1.0", "zhipu:cogview-3-flash", "fal:muse-image-2"]
AUTO_VIDEO = ["ltx:2.3", "agnes:video-2.5-flash", "alibaba:wan-2.7", "zhipu:cogvideox-flash", "fal:wan-2.2-fast", "fal:muse-video-2",
              "google:omni-1.2-flash", "agnes:video-2.5", "agnes:video-3.0-preview"]
ORDER: dict = {"image": None, "video": None}   # limits.install() puts a function here that reads the Super Admin's order


def auto_order(kind):
    built_in, by_id = (AUTO_IMAGE, IMAGE_BY_ID) if kind == "image" else (AUTO_VIDEO, VIDEO_BY_ID)
    try:
        mine = [i for i in (ORDER[kind]() if ORDER[kind] else []) if i in by_id]
    except Exception:
        mine = []
    order = mine or built_in
    # when the Super Admin's order has no working service in it, or stops at one, the others still help
    order = order + [i for i in built_in if i not in order and i in by_id and not by_id[i].get("paid")]
    import huggingface as hf             # a place that the Super Admin gave to one of them stays
    return order + [i for i in hf.LAST[kind] if i not in order]


def _chain(kind, choice):
    by_id = IMAGE_BY_ID if kind == "image" else VIDEO_BY_ID
    chain = [by_id[choice]] if choice and choice != "auto" and choice in by_id else []
    chain += [by_id[i] for i in auto_order(kind) if by_id[i] not in chain]
    if kind == "video" and by_id["pexels:footage"] not in chain:      # when no AI video can be made
        chain.append(by_id["pexels:footage"])
    return [m for m in chain if _ready(m) and (m["id"] != "slideshow" or choice == "slideshow")]


def image_chain(choice="auto"):
    """The chosen model first, then the others as backups. Only models whose keys are in .env."""
    return _chain("image", choice)


def video_chain(choice="auto"):
    return _chain("video", choice)


# =====================================================================================
# 3. Providers
# =====================================================================================
class MediaError(RuntimeError):
    pass


class KeyProblem(MediaError):
    """The key is wrong or today's free amount is used up: the other models of the same service would fail too."""


class TooSlow(MediaError):
    """The time for this service is over: do not start the same thing again."""


SERVICE = {"huggingface": "Hugging Face", "ltx": "LTX", "cloudflare": "Cloudflare", "agnes": "Agnes AI", "freesound": "Freesound", "google": "Google", "fal": "fal.ai", "pexels": "Pexels", "sarvam": "Sarvam AI",
           "alibaba": "Alibaba Cloud", "zhipu": "Zhipu"}


def note(text: str) -> None:
    """The last answers of the services, for the owner: storage/logs/services.log. Keys never appear in an answer; anything that looks like one is taken out."""
    try:
        f = Path(__file__).parent / "storage" / "logs" / "services.log"
        f.parent.mkdir(parents=True, exist_ok=True)
        if f.exists() and f.stat().st_size > 300_000:
            f.write_text(f.read_text(encoding="utf-8", errors="replace")[-100_000:], encoding="utf-8")
        text = re.sub(r"[A-Za-z0-9_\-:.]{28,}", "***", " ".join(text.split()))
        with f.open("a", encoding="utf-8") as h:
            h.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    except OSError:
        pass


# ---------------- a service that said no is left alone for a while ----------------
_RESTING: dict[str, tuple] = {}        # service, or google:model -> (until, what it said)


def rest(name: str, seconds: float, error: Exception) -> None:
    _RESTING[name] = (time.monotonic() + seconds, error)


def resting(name: str):
    """What the service said when its credits were used up a moment ago (then it is not asked again), or None."""
    until, error = _RESTING.get(name, (0, None))
    return error if time.monotonic() < until else None


def wake(name: str = "") -> None:
    """After the owner added credits: ask again at once."""
    for k in list(_RESTING):
        if not name or k.split(":")[0] == name:
            _RESTING.pop(k, None)


def tell_owner(name: str, text: str) -> None:
    """One message a day for every Super Admin when the credits or the key of a service stop working."""
    import media_store
    if media_store.POOL is None:
        return
    try:
        with media_store.POOL.connection() as conn:
            conn.execute("INSERT INTO notifications (recipient_kind, recipient_id, kind, tab, text) "
                         "SELECT 'superadmin', s.superadminid, 'service', 'services', %s FROM superadmins s WHERE s.is_active AND NOT EXISTS ("
                         "SELECT 1 FROM notifications n WHERE n.recipient_kind='superadmin' AND n.recipient_id=s.superadminid AND n.text=%s "
                         "AND n.created_at > NOW() - INTERVAL '1 day')", (text, text))
    except Exception as e:
        print(f"[media] the Super Admin was not told about {name}: {type(e).__name__}")


def _http_error(name, r):
    """The full answer goes to the backend window. The user reads one short sentence."""
    error = _answer(name, r)
    if name == "alibaba" and "FreeTier" in r.text:      # every model there has its own free amount, so the others go on
        return error
    if isinstance(error, KeyProblem) and (r.status_code != 403 or "used up" in str(error)):
        rest(name, 1200, error)
        tell_owner(name, str(error))
    return error


def _answer(name, r):
    print(f"[media] {name} HTTP {r.status_code}: {r.text[:300]}")
    note(f"{name} HTTP {r.status_code}: {r.text[:200]}")
    who, code = SERVICE.get(name, name), r.status_code
    if name == "huggingface" and (code == 402 or re.search(r"credit|billing|exceeded your monthly", r.text, re.I) and code in (401, 403, 429)):
        return KeyProblem("The Hugging Face credits are used up. The owner can add credits at huggingface.co/settings/billing.")
    if name == "alibaba" and "FreeTier" in r.text:
        return KeyProblem("The free amount of this model at Alibaba Cloud is used up.")
    if code == 402 or (name == "fal" and re.search(r"balance|locked", r.text, re.I)) or (name == "alibaba" and re.search(r"arrear|quota|FreeTier", r.text, re.I)):
        if name in ("fal", "alibaba"):
            return KeyProblem(f"The credits at {who} are used up. The owner can add credits in the {who} account.")
    if code in (401, 403):
        return KeyProblem(f"The {who} key in .env is wrong or is not allowed to do this.")
    if code == 402 or (name == "cloudflare" and code == 429 and re.search(r"neuron|allocation|4006", r.text)):
        return KeyProblem(f"Today's free amount at {who} is used up." + (" It starts again at 5:30 AM India time." if name == "cloudflare" else ""))
    if code in (429, 502, 503, 504):
        return MediaError(f"{who} is busy right now. Try again in a few minutes.")
    return MediaError(f"{who} did not accept this request (HTTP {code}).")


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
        for key in ("image", "images", "data", "url", "output"):
            v = res.get(key)
            if isinstance(v, list) and v:
                v = v[0]
            if isinstance(v, dict):
                v = v.get("url") or v.get("b64_json") or v.get("image")
            if isinstance(v, str) and v:
                return _download(v) if v.startswith("http") else _b64(v)
    print(f"[media] no picture in the answer: {json.dumps(data)[:300]}")
    raise MediaError("The service answered without a picture. Try again.")


def data_uri(path):
    """A local picture as text, so it can travel inside a request (our files are not public)."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((1536, 1536))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


AGNES = "https://apihub.agnes-ai.com"
# How many videos may be started at the same moment. The free line starts about 1 a minute, so the others wait here.
# With a paid plan raise AGNES_VIDEO_SLOTS and GENERATION_WORKERS in .env.
AGNES_VIDEO = threading.BoundedSemaphore(max(1, min(20, env_int("AGNES_VIDEO_SLOTS", 1))))


def _agnes(method, path, body=None, params=None, wait=0):
    """One request to Agnes AI. When its free line is full (429 / 503) it is asked again for up to `wait` seconds."""
    wait = min(wait, run_control.left())
    head, end, pause = {"Authorization": f"Bearer {env('AGNES_API_KEY')}", **UA}, time.time() + wait, 15.0
    with httpx.Client(timeout=max(20, min(240, run_control.left()))) as c:
        while True:
            run_control.check()
            r = c.request(method, AGNES + path, headers=head, json=body, params=params)
            if r.status_code == 200 or r.status_code == 201:
                return r.json()
            if r.status_code not in (429, 502, 503, 504) or time.time() + pause > end:
                error = _http_error("agnes", r)
                error.busy = r.status_code in (429, 502, 503, 504)
                raise error
            run_control.pause(pause)
            pause = min(60.0, pause * 1.5)


def _agnes_picture(m, prompt, ratio, size, refs=()):
    extra = {"response_format": "url"}
    if refs:                                     # the same model edits from the attached pictures
        extra["image"] = list(refs)[:3]
    return _agnes("POST", "/v1/images/generations", wait=90, body={
        "model": m["model"], "prompt": prompt, "size": size, "extra_body": extra, "ratio": ratio})


def image_agnes(m, prompt, w, h, refs=()):
    ratio = "1:1" if w == h else ("16:9" if w > h else "3:4")
    try:
        return _image_from_json(_agnes_picture(m, prompt, ratio, "2K", refs))     # made at 2K, then made smaller, for more detail
    except KeyProblem:
        raise
    except MediaError:                           # the 2K line is smaller than the 1K line
        return _image_from_json(_agnes_picture(m, prompt, ratio, "1K", refs))


def from_picture(refs=()) -> bool:
    """A video is made straight from the words: a clip that starts from a finished still often only moves the camera over it.
    Only the user's own product photo is a reason to start from a picture. VIDEO_FROM_PICTURE=1 in .env does it for every video."""
    return bool(refs) or env("VIDEO_FROM_PICTURE") == "1"


def first_frame(prompt, ratio, refs=(), same=False):
    """A sharp still of the scene, for a clip that starts from a picture (from_picture above).
    refs: the user's own product photos, or (same=True) the first scene, so every scene shows the same person, product and place.
    Returns the picture's web address, or "" when it could not be made (then the video is made from the words only)."""
    import real_look
    try:
        d = _agnes_picture(IMAGE_BY_ID["agnes:image-2.5-flash"], ("Keep the same people, product, clothes, place and colours as in the reference picture, but show a new camera shot: "
                                                                      if same else "The first frame of a video. ") + real_look.photo(prompt), ratio, "2K", refs)
        url = ((d.get("data") or [{}])[0] or {}).get("url") or ""
        return url if url.startswith("https://") else ""
    except Exception as e:
        print(f"[media] no first frame, the video is made from the words only: {str(e)[:150]}")
        return ""


def video_agnes(m, prompt, seconds, aspect, first=None):
    """first: the still this clip starts from. Without one the clip is made from the words."""
    n = max(m["min"], min(m["clip"], int(math.ceil(seconds))))
    ratio = "3:4" if aspect == "4:5" else aspect
    frame = "" if m.get("text_only") else first or ""
    try:
        return _agnes_clip(m, prompt, n, ratio, frame)
    except (KeyProblem, TooSlow):
        raise
    except MediaError:
        if not frame:
            raise
        return _agnes_clip(m, prompt, n, ratio, "")      # once more from the words only


AGNES_WAIT = 75                  # seconds a new video waits for a place in the free line of Agnes AI
_agnes_full = -1e9               # when the line was found full


def _agnes_clip(m, prompt, n, ratio, frame):
    body = {"model": m["model"], "mode": "text", "prompt": prompt, "size": m.get("size", "720P"), "seconds": str(n), "n": 1,
            "aspect_ratio": ratio}
    if frame:
        body.update(mode="keyframe", first_frame=frame)
    with run_control.turn(AGNES_VIDEO) as mine:      # only the start waits in line, so the next scene starts while this one is filmed
        if not mine:
            raise TooSlow("Agnes AI is very busy right now, so the video took too long.")
        global _agnes_full
        try:
            job = _agnes("POST", "/v1/videos", wait=0 if time.monotonic() - _agnes_full < 60 else AGNES_WAIT, body=body)
        except KeyProblem:
            raise
        except MediaError as e:
            if not getattr(e, "busy", False):
                raise
            _agnes_full = time.monotonic()       # the other scenes do not wait again, the next service takes over
            raise KeyProblem("The free video line of Agnes AI is full right now.")
    vid = job.get("video_id") or job.get("id")
    if not vid:
        raise MediaError("Agnes AI did not start the video.")
    end = time.time() + min(600, run_control.left())
    while time.time() < end:
        run_control.pause(5)
        st = _agnes("GET", "/agnesapi", params={"video_id": vid, "model_name": m["model"]}, wait=120)
        if st.get("status") == "completed":
            url = st.get("url") or (st.get("metadata") or {}).get("url")
            if not url:
                raise MediaError("Agnes AI finished without a video link.")
            return _download(url)
        if st.get("status") == "failed":
            print(f"[media] agnes video failed: {json.dumps(st)[:300]}")
            raise MediaError("Agnes AI could not make this video. Change the words a little and try again.")
    raise TooSlow("Agnes AI is very busy right now, so the video took too long.")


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
    import huggingface
    return huggingface.image(m, prompt, w, h)


IMAGE_FUNCS = {"cloudflare": image_cloudflare, "agnes": image_agnes, "huggingface": image_huggingface, "fal": more_models.image, "alibaba": more_models.image, "zhipu": more_models.image}


def video_google(m, prompt, seconds, aspect, first=None):
    import studio_tools
    return studio_tools.video_omni(m, prompt, seconds, aspect)


def video_fal(m, prompt, seconds, aspect, first=None):
    import studio_tools
    if m.get("path"):
        return more_models.video(m, prompt, seconds, aspect)
    if m["model"] == "h3-max":
        return studio_tools.video_h3_max(m, prompt, seconds, aspect, first or "")
    return studio_tools.video_seedance(m, prompt, seconds, aspect)


def video_huggingface(m, prompt, seconds, aspect, first=None):
    import huggingface
    return huggingface.video(m, prompt, seconds, aspect, first)


VIDEO_FUNCS = {"agnes": video_agnes, "google": video_google, "fal": video_fal, "huggingface": video_huggingface,
               "alibaba": more_models.video, "zhipu": more_models.video, "ltx": free_video.video}


def opening(m, prompt, aspect, refs=(), before="", must=False):
    """The still a clip starts from, made for the video model m. "" = that model works from the words only.
    before: the opening of the first scene, so that every scene shows the same person, product and place.
    must: this model cannot make the clip without a picture."""
    if not before and not must and not from_picture(refs):
        return ""
    if m["provider"] == "agnes" and not m.get("text_only"):
        return first_frame(prompt, "3:4" if aspect == "4:5" else aspect, [before] if before else refs, same=bool(before))
    if not m.get("still"):
        return ""
    import huggingface
    words = ("Keep the same people, product, clothes, place and colours as in the reference picture, but show a new camera shot: " if before
             else "The first frame of a video. ") + prompt
    try:
        return huggingface.as_text(make_image(words, aspect, refs=[before] if before else refs, size=VIDEO_SIZE.get(aspect))[0])
    except Exception as e:
        print(f"[media] no opening picture, the video is made from the words only: {str(e)[:150]}")
        return ""


def shape_name(w, h) -> str:
    """The name of the nearest usual picture shape, for models that take names and no numbers."""
    return min(("1:1", "4:5", "3:4", "9:16", "16:9"), key=lambda r: abs(math.log(w / h * int(r.split(":")[1]) / int(r.split(":")[0]))))


def cover(img, size):
    """Crop to fill exactly size=(w, h) without stretching."""
    W, H = size
    s = max(W / img.width, H / img.height)
    img = img.resize((max(W, round(img.width * s)), max(H, round(img.height * s))), Image.LANCZOS)
    left, top = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))


def to_jpeg(raw, aspect, size=None):
    """Every post picture becomes a JPEG of the right shape (Instagram only accepts JPEG)."""
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise MediaError("the provider sent something that is not a picture")
    if img.width < 256 or img.height < 256:
        raise MediaError("the picture was too small")
    if max(ImageStat.Stat(img.resize((64, 64))).stddev) < 3:
        raise MediaError("the picture came back empty (one flat colour)")
    img = cover(img, size or IMAGE_SIZE.get(aspect, (1080, 1080)))
    if clear_look.on():
        img = clear_look.finish(img)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95, subsampling=0)       # 0: colour edges stay as sharp as the light
    return out.getvalue()


def make_image(prompt, aspect="1:1", choice="auto", refs=(), size=None):
    """Returns (jpeg_bytes, model_id). A picture that looks drawn or shows the wrong thing is made once more, and the better one is used."""
    import real_look
    data, model = _make_image(real_look.photo(prompt), aspect, choice, refs, size)
    if not real_look.can_check() or run_control.left() < 150:                      # clear_look.py already looked at it on this computer
        return data, model
    seen = real_look.check(data, prompt)
    if not seen or seen["score"] >= real_look.GOOD or run_control.left() < 130:
        return data, model
    print(f"[look] {model}: {seen['score']:g} of 10, made again ({seen['flaw']})")
    try:
        again, model2 = _make_image(real_look.photo(prompt) + (f" Take special care of this: {seen['flaw']}." if seen["flaw"] else ""), aspect, choice, refs, size)
    except MediaError:
        return data, model
    new = real_look.check(again, prompt)
    return (again, model2) if not new or new["score"] >= seen["score"] else (data, model)


def _make_image(prompt, aspect="1:1", choice="auto", refs=(), size=None):
    """Tries the chosen model, then the backups. refs = the user's own product pictures."""
    chain = image_chain(choice)
    if not chain:
        raise MediaError("No picture service is ready. The owner must add the Cloudflare keys or FAL_KEY to .env")
    if refs:                                     # only Agnes AI can look at the attached product picture
        chain.sort(key=lambda m: m["provider"] != "agnes")
    w, h = size or IMAGE_SIZE.get(aspect, (1080, 1080))
    errors, dead, best, asked, again = [], set(), None, prompt, 0
    todo = list(chain)
    while todo:
        m = todo.pop(0)
        if m["provider"] in dead:
            continue
        run_control.check()
        try:
            if resting(m["provider"]):
                raise resting(m["provider"])
            extra = {"refs": refs} if refs and m["provider"] == "agnes" else {}
            made = to_jpeg(IMAGE_FUNCS[m["provider"]](m, asked, w, h, **extra), aspect, size)
            bad = clear_look.flaws(Image.open(io.BytesIO(made))) if clear_look.on() and not refs else []
            if best is None or len(bad) < best[0]:
                best = (len(bad), made, m["id"])
            if not bad:
                break
            # blurry, dark, pale or dotted: made again, by the next model or once more by this one, at most twice
            note(f"picture from {m['id']}: {', '.join(bad)}")
            again += 1
            if again > 2 or run_control.left() < 60:
                break
            asked = prompt + " " + clear_look.hint(bad)
            if not todo:
                todo.append(m)
        except Exception as e:
            print(f"[media] image {m['id']} failed: {str(e)[:200]}")
            errors.append(say(e))
            if isinstance(e, KeyProblem):
                dead.add(m["provider"])
            elif best:                           # a picture is there, no need to try every other service
                break
    if best:
        return best[1], best[2]
    raise MediaError(" ".join(dict.fromkeys(errors)))


def say(e):
    """One short sentence for the user. Technical text stays in the backend window."""
    return str(e) if isinstance(e, MediaError) else "The service could not be reached. Try again in a few minutes."


# =====================================================================================
# 4. ffmpeg: measure, join and cut the clips to the exact length
# =====================================================================================
def ffmpeg_path():
    return env("FFMPEG_PATH") or shutil.which("ffmpeg")


def _run(cmd, timeout=600, cwd=None):
    run_control.check()
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd)
    run_control.check()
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


def has_sound(path):
    p = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=60)
    return "Audio:" in p.stderr


SHARPER = "unsharp=5:5:0.45:5:5:0"                # fine edges after a clip was made larger; the colours stay as they are


def join_clips(clips, seconds, aspect, out, keep_sound=False):
    """Scale and crop every clip to one size, join them in order and cut to EXACTLY `seconds`.
    If the clips are a little short, the last frame is held for the missing part."""
    W, H = VIDEO_SIZE.get(aspect, (1080, 1080))
    ff = ffmpeg_path()
    total = sum(clip_seconds(c) for c in clips)
    norm = ",".join([f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={W}:{H}", SHARPER, "fps=25", "setsar=1",
                     "format=yuv420p"])
    keep = keep_sound and all(has_sound(c) for c in clips)     # the model made the sound together with the picture
    parts = "".join(f"[{i}:v]{norm}[v{i}];" for i in range(len(clips)))
    if keep:
        parts += "".join(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{i}];" for i in range(len(clips)))
        chain = parts + "".join(f"[v{i}][a{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=1[j][ja];[ja]apad[ao]"
    else:
        chain = parts + "".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[j]"
    pad = max(0.0, seconds - total)
    chain += f";[j]tpad=stop_mode=clone:stop_duration={pad + 0.5:.2f}[v]" if pad > 0 else ";[j]null[v]"
    cmd = [ff, "-y", "-hide_banner"]
    for c in clips:
        cmd += ["-i", str(c)]
    # a silent sound track: some apps treat videos without one as broken
    cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-filter_complex", chain, "-map", "[v]", "-map", "[ao]" if keep else f"{len(clips)}:a",
            "-t", f"{seconds:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)]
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

    def one(job):
        i, p = job
        frame = _caption(cover(Image.open(p).convert("RGB"), (W, H)), captions[i] if i < len(captions) else "")
        png = folder / f"_slide_{i + 1}.png"
        frame.save(png)
        clip = folder / f"_slide_{i + 1}.mp4"
        zoom = "'min(zoom+0.0010,1.2)'" if i % 2 == 0 else "'if(eq(on,1),1.2,max(zoom-0.0010,1.0))'"
        vf = (f"scale={W * 2}:{H * 2},zoompan=z={zoom}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=25,"
              "format=yuv420p")
        _run([ffmpeg_path(), "-y", "-hide_banner", "-i", str(png), "-vf", vf, "-frames:v", str(frames),
              "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(clip)], timeout=300)
        png.unlink(missing_ok=True)
        return clip
    with ThreadPoolExecutor(max_workers=3) as pool:
        clips = list(pool.map(run_control.carry(one), enumerate(image_paths)))
    return clips


# How the time of one post is used (run_control.GENERATION_MINUTES, 7 minutes):
#   the first video service starts at once; when it is not ready after SECOND_SERVICE seconds, the next free one films the same
#   script next to it (one that costs money after THIRD_SERVICE seconds) and the first finished video is taken; near the end filmed
#   clips from Pexels are taken as a spare. Still pictures are never sold as a video: without a filmed video the user reads the reason.
SECOND_SERVICE, THIRD_SERVICE = 75, 130
FREE_SERVICES = {"ltx", "agnes", "zhipu", "alibaba"}
QUICK = {"pexels", "slideshow"}


def quick_seconds(seconds):
    """How long the spare video needs, a slow computer included."""
    return 80 + 1.5 * seconds


def make_video(shots, seconds, aspect, choice, folder, image_paths=(), captions=(), log=print, keep_sound=False,
               scenes=None, lens=None, refs=(), subtitles=True, extra=""):
    """Makes ONE video of exactly `seconds` seconds from the shot descriptions.
    With two or more `scenes` (and their lengths `lens`) it is filmed scene by scene and edited, see director.py.
    image_paths: the pictures of the post, or a function that gives them. Returns (path, model_id, clips_used, seconds)."""
    if not ffmpeg_path():
        raise MediaError("ffmpeg is not installed, so clips can't be joined. Install it and set FFMPEG_PATH in .env")
    chain = video_chain(choice)
    if not chain:
        raise MediaError("No video service is switched on. The owner must add HF_TOKEN or AGNES_API_KEY (both free) to .env.")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "video_1.mp4"
    shots = [s.strip() for s in shots if s and s.strip()] or ["A cinematic shot of the subject"]
    waiting = [m for m in chain if m["provider"] != "pexels" or not refs or choice == m["id"]]      # the user's own product must be in the video
    running, errors, dead, spare, last_start = [], [], set(), None, 0.0
    for m in waiting:
        if resting(m["provider"]):
            dead.add(m["provider"])
            errors.append(str(resting(m["provider"])))

    def begin(m):
        mine = [dict(s) for s in scenes] if scenes else None
        log(f"[media] video {m['id']} starts, {run_control.left():.0f} s left")
        running.append((m, run_control.Branch(lambda: _one_video(m, shots, seconds, aspect, folder, image_paths, captions, log, keep_sound,
                                                                 mine, lens, refs, subtitles, extra))))

    def take(got):
        for _, b in running:
            b.stop()
        path, model_id, n, length, credit = got
        path.replace(out)
        shutil.rmtree(path.parent, ignore_errors=True)
        note(f"video ready from {model_id}: {n} clips, {length} s")
        if credit and scenes:
            scenes[0]["credit"] = credit
        return out, model_id, n, length

    try:
        while True:
            for m, b in list(running):
                if not b.done.is_set():
                    continue
                running.remove((m, b))
                if b.error is None:
                    if m["provider"] in QUICK and any(x["provider"] not in QUICK for x, _ in running) and run_control.left() > 12:
                        spare = b.result             # a filmed video may still arrive in the last seconds
                        continue
                    return take(b.result)
                print(f"[media] video {m['id']} failed: {str(b.error)[:300]}")
                note(f"video {m['id']} failed: {str(b.error)[:300]}")
                errors.append(say(b.error))
                if isinstance(b.error, KeyProblem):
                    dead.add(m["provider"])
            waiting = [m for m in waiting if m["provider"] not in dead]
            left, quick = run_control.left(), next((m for m in waiting if m["provider"] in QUICK), None)
            slow = [x for x, _ in running if x["provider"] not in QUICK]
            if spare and (not slow or left < 12):
                return take(spare)
            nxt = None
            if quick and left < quick_seconds(seconds) and not spare and len(slow) == len(running):
                nxt = quick                          # the time is nearly over
            elif not running and waiting:
                nxt = waiting[0]
            elif waiting and waiting[0]["provider"] not in QUICK and time.monotonic() - last_start > (SECOND_SERVICE if waiting[0]["provider"] in FREE_SERVICES else THIRD_SERVICE) \
                    and left > quick_seconds(seconds) + 60 and waiting[0]["provider"] not in {x["provider"] for x in slow}:
                nxt = waiting[0]
            if nxt and (left > 15 or not errors):
                waiting.remove(nxt)
                begin(nxt)
                last_start = time.monotonic()
            elif not running or left <= 0:
                raise MediaError(" ".join(dict.fromkeys(errors)) or f"The video services were too slow today. A post is stopped after {run_control.minutes():g} minutes. Please run it again.")
            run_control.pause(0.3)
    finally:
        for _, b in running:
            b.stop()


def _one_video(m, shots, seconds, aspect, folder, image_paths, captions, log, keep_sound, scenes, lens, refs, subtitles, extra):
    """The video from one service: (file, model id, clips, seconds, credit)."""
    import director
    tmp = Path(tempfile.mkdtemp(prefix="clips_", dir=folder))
    done = False
    try:
        out = tmp / "ready.mp4"
        filming = lambda: run_control.limit(max(5, run_control.left() - 12 - 0.5 * seconds) / 60)       # the rest is for the edit
        if m["provider"] == "slideshow":
            pictures = list(image_paths() if callable(image_paths) else image_paths)
            story = scenes or [{"shot": s, "text": ""} for s in shots][:6]
            if len(story) < 2:
                story = (story * 3)[:max(2, min(3, math.ceil(seconds / 4)))]
            each = [seconds / len(story)] * len(story)

            def draw(k):
                if k < len(pictures):
                    return pictures[k]
                shape = {"1:1": "1:1", "16:9": "16:9"}.get(aspect, "4:5")
                f = tmp / f"frame_{k + 1}.jpg"
                f.write_bytes(make_image(story[k]["shot"] + (extra if scenes else ""), shape)[0])
                return f
            with ThreadPoolExecutor(3) as pool:
                frames = list(pool.map(run_control.carry(draw), range(len(story))))
            clips = slideshow_clips(frames, [], (each[0] + director.CROSS) * len(frames), aspect, tmp)
            words = [{"text": s.get("text") or (captions[i] if not scenes and i < len(captions) else "")} for i, s in enumerate(story)]
            length, n = director.edit([(c, each[i], [i]) for i, c in enumerate(clips)], words, each, seconds, aspect, out, subtitles), len(clips)
        elif m["provider"] == "pexels":
            import stock
            scenes = scenes or [{"shot": shots[0], "text": ""}]
            lens = lens or [seconds / len(scenes)] * len(scenes)
            got, people = stock.make_clips(scenes, lens, aspect, tmp, log)
            length = director.edit(got, scenes, lens, seconds, aspect, out, subtitles, own_sound=False)
            done = True
            return out, m["id"], len(got), round(length, 1), "Clips from Pexels.com" + (" by " + ", ".join(people) if people else "")
        elif scenes and len(scenes) > 1:
            with filming():
                got = director.make_clips(m, VIDEO_FUNCS[m["provider"]], scenes, lens, aspect, tmp, refs, extra, log)
            length, n = director.edit(got, scenes, lens, seconds, aspect, out, subtitles), len(got)
        else:
            clips, have, i = [], 0.0, 0
            max_clips = min(12, int(math.ceil(seconds / max(2, m["clip"] - 1))) + 2)
            while have < seconds - 0.3 and len(clips) < max_clips:
                prompt = shots[i % len(shots)]
                if i >= len(shots):
                    prompt += ", continuing the same scene from a different camera angle"
                log(f"[media] {m['id']} clip {i + 1}: {prompt[:80]}")
                try:
                    with filming():
                        raw = VIDEO_FUNCS[m["provider"]](m, prompt, seconds - have, aspect, opening(m, prompt, aspect, refs) if refs else None)
                    if not raw or len(raw) < 5000:
                        raise MediaError("the clip came back empty")
                except MediaError:
                    if have < seconds * 0.6:
                        raise
                    break                            # most of the video is there: the last picture is held for the rest
                path = tmp / f"clip_{i + 1}.mp4"
                path.write_bytes(raw)
                have += clip_seconds(path)
                clips.append(path)
                i += 1
            n = len(clips)
            if scenes and subtitles and scenes[0].get("text"):     # one scene: the same edit, for its words on screen
                raw_out = tmp / "one.mp4"
                join_clips(clips, seconds, aspect, raw_out, keep_sound=keep_sound and bool(m.get("audio")))
                length = director.edit([(raw_out, seconds, [0])], scenes[:1], [seconds], seconds, aspect, out, True)
            else:
                length = join_clips(clips, seconds, aspect, out, keep_sound=keep_sound and bool(m.get("audio")))
        run_control.check()
        done = True
        return out, m["id"], n, round(length, 1), ""
    finally:
        if not done:
            shutil.rmtree(tmp, ignore_errors=True)


def pictures_video(paths, folder, content_type="", topic=""):
    """A vertical video from the user's own pictures: slow movement, cross-fades and music. Returns (path, seconds)."""
    import director
    import fit_media
    seconds = max(6, min(20, 3 * len(paths)))
    tmp = Path(tempfile.mkdtemp(prefix="clips_", dir=folder))
    try:
        each, frames = seconds / len(paths), []
        W, H = VIDEO_SIZE["9:16"]
        for i, p in enumerate(paths):        # the whole picture stays visible, on a plain background in the colour of its own edge
            img = Image.open(p).convert("RGB")
            back = Image.new("RGB", (W, H), fit_media.edge_colour(img))
            front = ImageOps.contain(img, (W, H), Image.LANCZOS)
            back.paste(front, ((W - front.width) // 2, (H - front.height) // 2))
            frames.append(tmp / f"picture_{i + 1}.png")
            back.save(frames[-1])
        clips = slideshow_clips(frames, [], (each + director.CROSS) * len(paths), "9:16", tmp)
        out = folder / f"reel_{int(time.time())}.mp4"
        director.edit([(c, each, [i]) for i, c in enumerate(clips)], [{"text": ""}] * len(clips), [each] * len(clips), seconds, "9:16", out, False)
        add_audio(out, "upbeat modern", "", seconds, content_type=content_type, topic=topic)
        return out, seconds
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sound_ready():
    return bool(soundbank.tracks())


# ---------------- background music + sound effects ----------------
# Music and effects come from soundbank.py (they ship with the app, or are the owner's own files), so every video gets its
# sound at once, for any number of users. Freesound is only asked for an effect that soundbank.py does not have.
# ffmpeg mixes: the video's own natural sound, music quiet and looped with fades, one effect near the start.
# Volumes: VIDEO_VOLUME, MUSIC_VOLUME, SFX_VOLUME in .env.
def _vol(name, default):
    try:
        return max(0.0, min(2.0, float(env(name, str(default)))))
    except ValueError:
        return default


def _words(s):
    return [w.lower() for w in re.findall(r"[a-zA-Z]+", s or "") if len(w) > 2]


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


def _get_music(words, track="", content_type="", topic="", seconds=30, folder=None):
    """(file, name) of the track the user picked (or a new AI track), else the one that fits the mood and the topic."""
    if track.startswith("ai:"):
        import studio_tools
        try:
            return studio_tools.make_music(track, words, topic, seconds, folder)
        except Exception as e:           # a video is never left without music because of one tool
            print(f"[media] {track} made no music, a built-in track is used: {str(e)[:200]}")
    t = soundbank.tracks().get(track) or soundbank.pick_music(words, content_type, topic)
    if not t:
        raise MediaError("no music files found in audio/music")
    return t["path"], t["label"]


def _get_effect(words, seconds, folder):
    """(file, name). Built-in first. Freesound's free key is for non-commercial use only: remove FREESOUND_API_KEY once you charge customers."""
    p = soundbank.pick_effect(words)
    if p:
        return p, p.stem.split("-")[0]
    if not env("FREESOUND_API_KEY"):
        raise MediaError(f"no effect fits '{words[:40]}'")
    audio, credit = _freesound(words, 0.5, max(3, min(15, seconds)))
    f = folder / "_effect.audio"
    f.write_bytes(audio)
    return f, credit


def _mix(video, music_file, effect_file, seconds, keep_own=False, voice_file=None):
    """Mixes music (looped, faded) and/or one effect under the video. keep_own: the video's natural sound stays in the mix.
    voice_file: the narration. It is always on top: the music goes down by itself while somebody speaks.
    The picture is not re-encoded."""
    cmd, parts, labels, n = [ffmpeg_path(), "-y", "-hide_banner", "-i", str(video)], [], [], 1
    fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"
    if keep_own:
        parts.append(f"[0:a]{fmt},volume={_vol('VIDEO_VOLUME', 0.8) * (0.4 if voice_file else 1):.3f},apad[o]")
        labels.append("[o]")
    if music_file:
        cmd += ["-stream_loop", "-1", "-i", str(music_file)]
        fo = max(0.0, seconds - 1.5)
        loud = _vol("MUSIC_VOLUME", 0.6) * (0.75 if keep_own else 1)      # a little lower when the video has its own sound
        parts.append(f"[{n}:a]{fmt},volume={loud:.3f},afade=t=in:st=0:d=0.5,afade=t=out:st={fo:.2f}:d=1.5[m]")
        labels.append("[m]")
        n += 1
    if effect_file:
        cmd += ["-i", str(effect_file)]
        delay = int(float(env("SFX_DELAY_SECONDS", "0.4") or 0.4) * 1000)
        parts.append(f"[{n}:a]{fmt},volume={_vol('SFX_VOLUME', 0.8)},adelay={delay}|{delay},apad[s]")
        labels.append("[s]")
        n += 1
    if voice_file:
        cmd += ["-i", str(voice_file)]
        room, spoken = max(1.0, seconds - 0.6), clip_seconds(voice_file)
        fast = min(1.35, max(1.0, spoken / room))              # a text that is a little too long is spoken a little faster
        parts.append(f"[{n}:a]atempo={fast:.3f},loudnorm=I=-16:TP=-1.5,{fmt},atrim=0:{room:.2f},afade=t=out:st={max(0, room - 0.25):.2f}:d=0.25,"
                     f"adelay=250|250,apad" + (",asplit=2[t][key]" if music_file else "[t]"))
        labels.append("[t]")
        if music_file:
            parts.append("[m][key]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=450[md]")
            labels[labels.index("[m]")] = "[md]"
    if len(labels) > 1:
        parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]")
    else:
        parts.append(f"{labels[0]}anull[a]")
    out = video.with_name("_with_sound.mp4")
    _run(cmd + ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", str(out)], timeout=300)
    out.replace(video)


def add_audio(video, music, effects, seconds, track="", content_type="", topic="", keep_own=False, voice_file=None):
    """Background music and/or a sound effect under the video. music / effects = a few English words, or "" for none.
    Returns a note for the progress list. A part that fails is skipped; raises only if nothing could be added."""
    music_file = effect_file = None
    credits, errors = [], []
    try:
        if music or track:
            music_file, name = _get_music(music, track, content_type, topic, seconds, video.parent)
            credits.append(f"music: {name}")
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if effects:
            effect_file, name = _get_effect(effects, seconds, video.parent)
            credits.append(f"effect: {name}")
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if voice_file:
            credits.insert(0, "voice-over")
        if not (music_file or effect_file or voice_file):
            raise MediaError(" | ".join(errors) or "no music or effect asked for")
        _mix(video, music_file, effect_file, seconds, keep_own, voice_file)
        return " · ".join(credits) + (f" (skipped: {'; '.join(errors)})" if errors else "")
    finally:
        (video.parent / "_effect.audio").unlink(missing_ok=True)      # only files made for this video; the library stays
        (video.parent / "_music.audio").unlink(missing_ok=True)
