"""Tools that make the videos better, each switched on by a key in .env. Without a key a tool is simply not offered.

  Voice-over   Google Gemini TTS     free line, all languages. Uses GEMINI_API_KEY, or the Gemini key that already writes the texts (LLM_1..3)
               Sarvam Bulbul v3      backup for Telugu, Hindi, Tamil, Kannada and English. SARVAM_API_KEY (free start credit, then paid)
               Cloudflare Aura       backup for English only, with the Cloudflare key of the pictures
  Video        Gemini Omni 1.2 Flash paid. GEMINI_PAID=1
               Seedance 2.5          paid. FAL_KEY (fal.ai)
  Music        ACE-Step 1.5          free on your own computer or server with ACE_STEP_URL, or paid with FAL_KEY
               Google Lyria 3        paid. GEMINI_PAID=1
               Eleven Music          paid. FAL_KEY

Every key belongs to the owner of the application. Users never see or need one.
"""
import base64
import io
import json
import re
import time
import wave

import httpx

import media
import run_control

GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
FAL = "https://queue.fal.run/"


# ---------------- keys ----------------
def gemini_key() -> str:
    """GEMINI_API_KEY, else the Gemini key that is already in .env for the texts."""
    if media.env("GEMINI_API_KEY"):
        return media.env("GEMINI_API_KEY")
    for i in range(1, 10):
        if "generativelanguage.googleapis.com" in media.env(f"LLM_{i}_URL") and media.env(f"LLM_{i}_KEY"):
            return media.env(f"LLM_{i}_KEY")
    return ""


def google_paid() -> bool:
    """GEMINI_PAID=1: the owner switched on billing at Google, so the paid video and music models may be used."""
    return media.env("GEMINI_PAID") == "1" and bool(gemini_key())


def fal_ready() -> bool:
    """A fal.ai key has two parts with a ":" between them. With the first part alone every request is refused."""
    return ":" in media.env("FAL_KEY").strip(":")


def voice_ready() -> bool:
    return bool(gemini_key() or media.env("SARVAM_API_KEY")) and media.env("VOICE_OVER", "1") == "1"


# The voice languages on the Content page: the user picks one. (name, first and last letter of its own script)
VOICE_LANGS = {"te": ("Telugu", "\u0c00", "\u0c7f"), "hi": ("Hindi", "\u0900", "\u097f"), "ta": ("Tamil", "\u0b80", "\u0bff"),
               "kn": ("Kannada", "\u0c80", "\u0cff"), "en": ("English", "a", "z")}


def written_in(text: str, lang: str) -> bool:
    """The words are in the letters of this language. A brand name or two in other letters is fine."""
    _, a, z = VOICE_LANGS[lang]
    marks = [c for c in text.lower() if c.isalpha() or c >= "\u0900"]
    return bool(marks) and sum(a <= c <= z for c in marks) >= 0.6 * len(marks)


# ---------------- requests ----------------
def _google(path: str, body: dict, timeout: int = 600) -> dict:
    model = "google:" + path.split("/")[-1].split(":")[0]
    if media.resting(model):
        raise media.resting(model)
    with httpx.Client(timeout=max(15, min(timeout, run_control.left()))) as c:
        r = c.post(f"{GOOGLE}/{path}", headers={"x-goog-api-key": gemini_key(), **media.UA}, json=body)
    if r.status_code == 429:                     # every Google model has its own free amount per minute and per day
        error = media._http_error("google", r)
        if re.search(r"PerDay|per day|daily|limit: 0\b", r.text, re.I):
            error = media.MediaError("Today's free amount of the Google AI key is used up. It starts again at about 1:30 PM India time. Until then posts have no AI voice from Google and pictures are not checked.")
            media.rest(model, 1800, error)
            media.tell_owner("google", str(error))
        else:
            wait = re.search(r'"retryDelay":\s*"(\d+)', r.text)
            media.rest(model, min(120, int(wait[1]) if wait else 45), error)
        raise error
    if r.status_code != 200:
        raise media._http_error("google", r)
    return r.json()


def _other_eyes() -> list[tuple]:
    """ChatGPT can look at pictures too (not at videos): [(brain, model)]."""
    import agent
    import brain
    return [(b, m) for b in agent.awake_brains() if brain.kind(b) != "google" for m in b["models"] if brain.can_see(b, m)]


def can_look() -> bool:
    return bool(gemini_key() or _other_eyes())


def _with_others(parts: list, timeout: int) -> dict:
    import brain
    said, last = [], media.MediaError("no model could look at it")
    for p in parts:
        if "text" in p:
            said.append({"type": "text", "text": p["text"]})
        elif p.get("inline_data", {}).get("mime_type", "").startswith("image/"):
            said.append({"type": "image_url", "image_url": {"url": f"data:{p['inline_data']['mime_type']};base64,{p['inline_data']['data']}"}})
        else:                                    # a video: only Gemini can watch it
            raise last
    for b, m in _other_eyes()[:2]:
        try:
            r = brain.client(b, max(10, min(timeout, run_control.left()))).chat.completions.create(model=m, messages=[{"role": "user", "content": said}])
            text = r.choices[0].message.content or ""
            return json.loads(text[text.find("{"):text.rfind("}") + 1])
        except Exception as e:
            print(f"[studio] {m} could not look: {type(e).__name__}: {str(e)[:150]}")
            last = e
    raise last


def look(parts: list, timeout: int = 90, tries: int = 2) -> dict:
    """Gemini looks at a picture or a video and answers with JSON. When one model is busy or not known, the next one is asked:
    VIRAL_WATCH_MODEL, then the Gemini models that already write the texts. A picture can also be shown to the other brains."""
    if not gemini_key():
        return _with_others(parts, timeout)
    models = [media.env("VIRAL_WATCH_MODEL", "gemini-3.8-flash")]
    for i in range(1, 10):
        if "generativelanguage.googleapis.com" in media.env(f"LLM_{i}_URL"):
            models += [m.strip() for m in media.env(f"LLM_{i}_MODEL").split(",")]
    last = media.MediaError("no model could look at it")
    for model in [m for m in dict.fromkeys(models) if m][:max(1, tries)]:
        try:
            d = _google(f"models/{model}:generateContent", {"contents": [{"role": "user", "parts": parts}],
                                                            "generationConfig": {"responseMimeType": "application/json"}}, timeout=timeout)
            text = "".join(p.get("text", "") for p in ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
            got = json.loads(text[text.find("{"):text.rfind("}") + 1])
            if isinstance(got, dict):
                return got
        except Exception as e:
            print(f"[studio] {model} could not look: {type(e).__name__}: {str(e)[:150]}")
            last = e
    try:
        return _with_others(parts, timeout)
    except Exception:
        raise last


def _fal(endpoint: str, body: dict, minutes: int = 20) -> dict:
    """fal.ai: put the request in its line, wait, fetch the result."""
    head = {"Authorization": f"Key {media.env('FAL_KEY')}", **media.UA}
    with httpx.Client(timeout=60) as c:
        r = c.post(FAL + endpoint, headers=head, json=body)
        if r.status_code not in (200, 201, 202):
            raise media._http_error("fal", r)
        job = r.json()
        status, result = str(job.get("status_url") or ""), str(job.get("response_url") or "")
        if not (status.startswith(FAL) and result.startswith(FAL)):      # the key goes only to fal.ai
            raise media.MediaError("fal.ai did not start the job.")
        end = time.time() + min(minutes * 60, run_control.left())
        while time.time() < end:
            run_control.pause(3)
            s = c.get(status, headers=head)
            if s.status_code in (429, 500, 502, 503, 504):
                continue
            if s.status_code not in (200, 202):
                raise media._http_error("fal", s)
            d = s.json()
            if d.get("status") == "COMPLETED":
                if d.get("error"):
                    print(f"[studio] fal.ai {endpoint}: {str(d['error'])[:300]}")
                    raise media.MediaError("fal.ai could not make this. Change the words a little and try again.")
                out = c.get(result, headers=head)
                if out.status_code != 200:
                    raise media._http_error("fal", out)
                return out.json()
    raise media.TooSlow("fal.ai took too long.")


def _https(url: str) -> bytes:
    if not str(url or "").startswith("https://"):
        raise media.MediaError("The service finished without a file.")
    return media._download(url)


# ---------------- voice-over ----------------
def make_voice(text: str, folder, lang: str = ""):
    """The narration as a sound file, spoken in the language of the text. lang: the language the user picked, for the accent."""
    text = re.sub(r"[<>\[\]{}]", " ", text or "").strip()[:1500]
    if not text:
        raise media.MediaError("there are no words to speak")
    style = media.env("VOICE_STYLE", "warm, natural and confident, like a real presenter in a short advertisement")
    if lang in VOICE_LANGS:
        style += f". Native {VOICE_LANGS[lang][0]} speaker from India, clear {VOICE_LANGS[lang][0]} pronunciation"
    models = [] if not gemini_key() else [m.strip() for m in media.env("VOICE_MODEL", "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts").split(",") if m.strip()]
    last = None
    for model in models:
        body = {"contents": [{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": style}}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"voice": media.env("VOICE_NAME", "Kore")}}}}
        try:
            d = _google(f"models/{model}:generateContent", body, timeout=75)
            parts = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
            got = next((p["inlineData"] for p in parts if p.get("inlineData")), None)
            if not got:
                raise media.MediaError("the voice came back empty")
            raw = base64.b64decode(got["data"])
            if not raw.startswith(b"RIFF"):              # sound without a header: 24 kHz, mono, 16 bit
                b = io.BytesIO()
                with wave.open(b, "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(24000)
                    w.writeframes(raw)
                raw = b.getvalue()
            path = folder / "_voice.wav"
            path.write_bytes(raw)
            return path
        except Exception as e:
            print(f"[studio] voice {model}: {str(e)[:200]}")
            last = e
    spoken = next((k for k in ([lang] if lang in VOICE_LANGS else VOICE_LANGS) if written_in(text, k)), "")
    if spoken and media.env("SARVAM_API_KEY"):
        try:
            return _sarvam_voice(text, spoken, folder)
        except Exception as e:
            print(f"[studio] voice Sarvam: {str(e)[:200]}")
            last = last or e
    if english(text) and media.provider_ready("cloudflare"):       # the last voice speaks English only
        try:
            return _cloudflare_voice(text, folder)
        except Exception as e:
            print(f"[studio] voice Cloudflare: {str(e)[:200]}")
    raise last or media.MediaError("no voice model")


def _sarvam_voice(text: str, lang: str, folder):
    with httpx.Client(timeout=60) as c:
        r = c.post("https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": media.env("SARVAM_API_KEY"), **media.UA},
                   json={"text": text[:2400], "language_code": f"{lang}-IN", "model": "bulbul:v3", "speaker": media.env("SARVAM_VOICE", "shubh")})
    if r.status_code != 200:
        raise media._http_error("sarvam", r)
    got = (r.json().get("audios") or [""])[0]
    if len(got) < 1000:
        raise media.MediaError("the voice came back empty")
    path = folder / "_voice.wav"
    path.write_bytes(base64.b64decode(got))
    return path


_ENGLISH = set("the a an and or of in on at to for with from your you we our is are it this that be have get now more all today come make every".split())


def english(text: str) -> bool:
    """True only for plain English: Telugu or Hindi, also in English letters, would sound wrong in an English voice."""
    w = re.findall(r"[a-z']+", text.lower())
    return text.replace("₹", "").replace("’", "'").replace("–", "-").replace("—", "-").isascii() and len(w) > 2 \
        and sum(x in _ENGLISH for x in w) >= 0.2 * len(w)


def _cloudflare_voice(text: str, folder):
    """The backup voice, with the Cloudflare key that also makes the backup pictures. About 1,360 free units for 1,000 letters."""
    with httpx.Client(timeout=60) as c:
        r = c.post(media._cf_url("@cf/deepgram/aura-1"), headers={"Authorization": f"Bearer {media.env('CF_API_TOKEN')}", **media.UA},
                   json={"text": text.replace("₹", "rupees "), "speaker": media.env("CF_VOICE", "asteria"), "encoding": "mp3"})
    if r.status_code != 200:
        raise media._http_error("cloudflare", r)
    if len(r.content) < 1000 or "json" in r.headers.get("content-type", ""):
        raise media.MediaError("the backup voice came back empty")
    path = folder / "_voice.mp3"
    path.write_bytes(r.content)
    return path


# ---------------- video: one request makes several connected scenes ----------------
def video_omni(m, prompt, seconds, aspect, look=""):
    n = max(m["min"], min(m["clip"], int(-(-seconds // 1))))
    if aspect in ("1:1", "4:5"):         # it makes 9:16 and 16:9 only; the app cuts the other shapes out of the middle
        prompt += " Keep the main subject in the middle of the frame, with free space above and below."
    d = _google("interactions", {"model": m["model"], "input": prompt, "store": False, "response_format": {
        "type": "video", "duration": f"{n}s", "aspect_ratio": "16:9" if aspect == "16:9" else "9:16",
        "resolution": media.env("OMNI_RESOLUTION", "720p"), "delivery": "uri"}}, timeout=900)
    items = [c for s in d.get("steps") or [] for c in (s.get("content") or []) if c.get("type") == "video"]
    if not items:
        print(f"[studio] omni answered without a video: {json.dumps(d)[:300]}")
        raise media.MediaError("Google could not make this video. Change the words a little and try again.")
    if items[0].get("data"):
        return base64.b64decode(items[0]["data"])
    name = re.search(r"files/([\w-]+)", str(items[0].get("uri") or ""))
    if not name:
        raise media.MediaError("Google finished without a video link.")
    head, end = {"x-goog-api-key": gemini_key(), **media.UA}, time.time() + 600
    with httpx.Client(timeout=180, follow_redirects=True) as c:
        while time.time() < end:
            st = c.get(f"{GOOGLE}/files/{name[1]}", headers=head)
            state = st.json().get("state") if st.status_code == 200 else ""
            if state == "ACTIVE":
                r = c.get(f"{GOOGLE}/files/{name[1]}:download", params={"alt": "media"}, headers=head)
                if r.status_code != 200:
                    raise media._http_error("google", r)
                return r.content
            if state == "FAILED":
                break
            run_control.pause(5)
    raise media.MediaError("Google did not finish the video.")


def video_seedance(m, prompt, seconds, aspect, look=""):
    n = max(m["min"], min(m["clip"], int(-(-seconds // 1))))
    d = _fal("bytedance/seedance-2.5/text-to-video", {
        "prompt": prompt, "duration": str(n), "aspect_ratio": "3:4" if aspect == "4:5" else aspect,
        "resolution": media.env("SEEDANCE_RESOLUTION", "720p"), "generate_audio": True})
    return _https((d.get("video") or {}).get("url"))


def video_h3_max(m, prompt, seconds, aspect, first=""):
    n = max(m["min"], min(m["clip"], int(-(-seconds // 1))))
    body = {"prompt": prompt, "duration": n, "prompt_expansion_mode": "fast"}        # 768p is its normal size
    if first:
        d = _fal("minimax/h3-max/image-to-video", {**body, "image_url": first})
    else:
        d = _fal("minimax/h3-max/text-to-video", {**body, "aspect_ratio": "3:4" if aspect == "4:5" else aspect})
    return _https((d.get("video") or {}).get("url"))


# ---------------- music made for one video ----------------
MUSIC_TOOLS = {"ai:ace": "New AI music (ACE-Step)", "ai:lyria": "New AI music (Google Lyria)", "ai:eleven": "New AI music (Eleven Music)"}


def music_tools() -> list[dict]:
    """The music tools that are switched on, for the Music list on the Content page."""
    on = {"ai:ace": bool(media.env("ACE_STEP_URL")) or fal_ready(), "ai:lyria": google_paid(), "ai:eleven": fal_ready()}
    return [{"id": k, "label": v} for k, v in MUSIC_TOOLS.items() if on[k]]


def make_music(tool: str, mood: str, topic: str, seconds: float, folder):
    """(file, name) of a new instrumental track made for this video."""
    if tool not in {t["id"] for t in music_tools()}:
        raise media.MediaError("that music tool is not switched on")
    words = (f"Instrumental background music for a short social media video. Mood and style: {mood or 'warm, modern, upbeat'}. "
             f"The video is about: {re.sub(r'https?://[^ ]+', '', topic or '')[:150]}. A clear beat from the first second, a gentle build "
             "and a clean ending. Instrumental only, no vocals.")
    length = max(10, int(-(-seconds // 1)) + 2)
    if tool == "ai:lyria":
        d = _google("models/lyria-3-clip-preview:generateContent", {"contents": [{"parts": [{"text": words}]}]}, timeout=300)
        parts = (((d.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        got = next((p["inlineData"] for p in parts if p.get("inlineData")), None)
        if not got:
            raise media.MediaError("Google Lyria sent no music")
        raw = base64.b64decode(got["data"])
    elif tool == "ai:eleven":
        d = _fal("fal-ai/elevenlabs/music", {"prompt": words, "music_length_ms": length * 1000, "force_instrumental": True}, minutes=6)
        raw = _https((d.get("audio") or {}).get("url"))
    elif media.env("ACE_STEP_URL"):
        raw = _ace_own(words, length)
    else:
        d = _fal("fal-ai/ace-step/prompt-to-audio", {"prompt": words, "instrumental": True, "duration": length}, minutes=6)
        raw = _https((d.get("audio") or {}).get("url"))
    if len(raw) < 5000:
        raise media.MediaError("the music came back empty")
    path = folder / "_music.audio"
    path.write_bytes(raw)
    return path, MUSIC_TOOLS[tool]


def _ace_own(words: str, length: int) -> bytes:
    """ACE-Step 1.5 on the owner's computer or server (its start_api_server file, normally http://127.0.0.1:8001)."""
    base = media.env("ACE_STEP_URL").rstrip("/")
    head = {"Authorization": f"Bearer {media.env('ACE_STEP_KEY')}"} if media.env("ACE_STEP_KEY") else {}
    with httpx.Client(timeout=60, headers=head) as c:
        r = c.post(base + "/release_task", json={"prompt": words, "lyrics": "[Instrumental]", "audio_duration": length,
                                                 "audio_format": "mp3", "batch_size": 1})
        r.raise_for_status()
        task = (r.json().get("data") or {}).get("task_id")
        end = time.time() + min(900, max(20, run_control.left()))
        while task and time.time() < end:
            run_control.pause(3)
            q = c.post(base + "/query_result", json={"task_id_list": [task]})
            q.raise_for_status()
            row = (q.json().get("data") or [{}])[0]
            if row.get("status") == 2:
                break
            if row.get("status") == 1:
                got = row.get("result")
                got = json.loads(got) if isinstance(got, str) else got
                f = c.get(base + "/" + str(got[0]["file"]).lstrip("/"))
                f.raise_for_status()
                return f.content
    raise media.MediaError("ACE-Step could not make the music")
