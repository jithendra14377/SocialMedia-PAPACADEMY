"""Admin > AI Models: is every picture and video service really working?

  keys()            asks each service whether the key in .env is accepted. This makes nothing and costs nothing.
  start(model_id)   makes one real test picture or a 5 second test video with ONE model, without a backup, in the background
  state(model_id)   how far it is: running, ready (with the file) or failed with the reason
  last_lines()      the last answers of the services (storage/logs/services.log, written by media.note)
"""
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

import brain
import media
import more_models
import run_control

FOLDER = Path(__file__).parent / "storage" / "_check"
LOG = Path(__file__).parent / "storage" / "logs" / "services.log"
PROMPT = ("A street vendor in an Indian market throws dough high into the air, catches it and slaps it on a hot iron plate, steam rises, "
          "the evening crowd walks past behind him, close view from the side.")
# Where the owner makes the key of a service that is not switched on yet
WHERE = {
    "openai": "https://platform.openai.com/api-keys", "fal": "https://fal.ai/dashboard/keys", "agnes": "https://platform.agnes-ai.com",
    "alibaba": "https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key", "cloudflare": "https://dash.cloudflare.com", "huggingface": "https://huggingface.co/settings/tokens",
    "ltx": "https://huggingface.co/settings/tokens",
}
_state: dict[str, dict] = {}
_lock = threading.Lock()


def _ask(provider: str) -> tuple[int, str]:
    """(answer code, text) of a request that makes nothing."""
    bearer = lambda key: {"Authorization": f"Bearer {media.env(key)}", **media.UA}
    with httpx.Client(timeout=20) as c:
        if provider == "agnes":
            r = c.get(media.AGNES + "/v1/models", headers=bearer("AGNES_API_KEY"))
        elif provider == "cloudflare":
            r = c.get(f"https://api.cloudflare.com/client/v4/accounts/{media.env('CF_ACCOUNT_ID')}/ai/models/search?per_page=1", headers=bearer("CF_API_TOKEN"))
        elif provider in ("huggingface", "ltx"):
            r = c.get("https://huggingface.co/api/whoami-v2", headers=bearer("HF_TOKEN"))
        elif provider == "fal":            # a request without words is refused by the model and not charged; a wrong key or an empty account is refused before that
            r = c.post("https://fal.run/fal-ai/z-image/turbo", headers={"Authorization": f"Key {media.env('FAL_KEY')}", **media.UA}, json={})
            return (200, "") if r.status_code == 422 else (r.status_code, r.text)
        elif provider == "google":
            import studio_tools
            r = c.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", headers={"x-goog-api-key": studio_tools.gemini_key(), **media.UA})
        elif provider == "pexels":
            r = c.get("https://api.pexels.com/v1/videos/search", params={"query": "tea", "per_page": 1}, headers={"Authorization": media.env("PEXELS_API_KEY"), **media.UA})
        elif provider == "alibaba":        # an unknown task: the key is read first
            base = (media.env("DASHSCOPE_URL") or "https://dashscope-intl.aliyuncs.com").rstrip("/").removesuffix("/api/v1")
            r = c.get(base + "/api/v1/tasks/00000000-0000-0000-0000-000000000000", headers=bearer("DASHSCOPE_API_KEY"))
            return (r.status_code, r.text) if r.status_code in (401, 403) else (200, "")
        else:
            r = c.get(more_models.ZHIPU + "/async-result/0", headers=bearer("ZHIPU_API_KEY"))
            return (r.status_code, r.text) if r.status_code in (401, 403) else (200, "")
    return r.status_code, r.text


def _key(provider: str) -> dict:
    name = media.SERVICE.get(provider, provider)
    rows = [m for m in media.IMAGE_MODELS + media.VIDEO_MODELS if m["provider"] == provider]
    base = {"provider": provider, "name": name, "makes": sorted({"video" if m in media.VIDEO_MODELS else "picture" for m in rows}), "needs": media.missing(provider),
            "where": WHERE.get(provider, "")}
    ready = media.provider_ready(provider)
    if provider == "google" and not ready:
        import studio_tools
        ready = False if not studio_tools.gemini_key() else None
        if ready is None:
            return {**base, "state": "off", "text": "The key is there. Google charges for videos, so they stay off until GEMINI_PAID=1 is in .env."}
    if not ready and provider == "pexels":
        return {**base, "state": "off", "text": "Not needed. Pexels gives out no new keys at the moment. If you have an old one, put it into PEXELS_API_KEY in the .env file of the backend."}
    if not ready:
        return {**base, "state": "off", "text": f"Not switched on. Add {base['needs']} to the .env file of the backend."}
    try:
        code, text = _ask(provider)
    except httpx.HTTPError as e:
        return {**base, "state": "bad", "text": f"{name} could not be reached from this computer ({type(e).__name__})."}
    if code == 200:
        if provider == "ltx":
            return {**base, "state": "ok", "text": "The Hugging Face token is accepted. LTX makes free videos with it, a few every day. Press Test on LTX 2.3 to make one."}
        if provider == "huggingface":
            return {**base, "state": "ok", "text": "The token is accepted. Pictures and videos there use up credits, press Test on a model to see if some are left."}
        return {**base, "state": "ok", "text": "The key is accepted."}
    if code in (401, 402, 403):
        used_up = re.search(r"balance|credit|arrear|locked|billing", text, re.I)
        return {**base, "state": "bad", "text": f"The credits at {name} are used up." if used_up else f"{name} refused the key. Make a new one and put it into .env."}
    return {**base, "state": "busy", "text": f"{name} is busy right now (HTTP {code})."}


def _brain(b: dict) -> dict:
    """Asks a text brain for its list of models. That is free and shows whether the key is accepted."""
    base = {"provider": f"brain:{b['idx']}", "name": brain.name_of(b["url"]), "makes": ["text brain"], "needs": ""}
    try:
        brain.client(b, 20, 0).api.models.list()
        return {**base, "state": "ok", "text": f"The key is accepted. Model: {', '.join(b['models'])}."}
    except Exception as e:
        code = getattr(e, "status_code", None)
        if code in (401, 403):
            return {**base, "state": "bad", "text": f"{base['name']} refused the key. Make a new one and put it into .env."}
        if code == 402:
            return {**base, "state": "bad", "text": f"The credits at {base['name']} are used up."}
        return {**base, "state": "busy", "text": f"{base['name']} gave no clear answer ({'HTTP ' + str(code) if code else type(e).__name__}). Try again in a moment."}


def keys() -> list[dict]:
    media.wake()                 # the owner may have added credits just now
    names = list(dict.fromkeys(m["provider"] for m in media.VIDEO_MODELS + media.IMAGE_MODELS if m["provider"] != "slideshow"))
    with ThreadPoolExecutor(8) as pool:
        brains, makers = pool.map(_brain, brain.configured()), pool.map(_key, names)
        wrong = [{"provider": f"brain-problem:{i}", "name": "Text brain", "makes": [], "needs": "", "state": "bad", "text": text} for i, text in enumerate(brain.problems())]
        missing = [{"provider": f"brain:{idx}", "name": name, "makes": ["text brain"], "needs": key, "state": "off", "where": WHERE.get(idx, ""),
                    "text": f"Not switched on. Add {key} to the .env file of the backend."} for idx, name, key, *_ in brain.NAMED if not media.env(key)]
        return [*brains, *missing, *wrong, *makers]


def model(model_id: str):
    """("image" or "video", the model), or (None, None)."""
    if model_id in media.VIDEO_BY_ID and model_id != "slideshow":
        return "video", media.VIDEO_BY_ID[model_id]
    if model_id in media.IMAGE_BY_ID:
        return "image", media.IMAGE_BY_ID[model_id]
    return None, None


def _file(model_id: str, kind: str) -> Path:
    return FOLDER / (re.sub(r"[^\w.-]", "_", model_id) + (".mp4" if kind == "video" else ".jpg"))


def _make(kind: str, m: dict) -> str:
    """Makes the file and returns a remark for the owner."""
    import clip_check
    import real_look
    FOLDER.mkdir(parents=True, exist_ok=True)
    out = _file(m["id"], kind)
    if kind == "image":
        out.write_bytes(media.to_jpeg(media.IMAGE_FUNCS[m["provider"]](m, real_look.photo(PROMPT), 1080, 1344), "4:5"))
        return ""
    if m["provider"] == "pexels":
        import stock
        tmp = Path(tempfile.mkdtemp(dir=FOLDER))
        try:
            got, _ = stock.make_clips([{"shot": PROMPT, "find": "street food cooking"}], [5], "9:16", tmp)
            shutil.move(got[0][0], out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return ""
    raw = media.VIDEO_FUNCS[m["provider"]](m, PROMPT + real_look.film(), max(5, m["min"]), "9:16", None)
    if not raw or len(raw) < 5000:
        raise media.MediaError("the clip came back empty")
    out.write_bytes(raw)
    return "Careful: this clip is only a zoom over one picture." if clip_check.only_zooms(out) else ""


def start(model_id: str) -> dict:
    kind, m = model(model_id)
    if not m:
        raise ValueError("Unknown model.")
    if media.needs(m):
        raise ValueError(f"This model is not switched on. Add {media.needs(m)} to the .env file of the backend first.")
    with _lock:
        if _state.get(model_id, {}).get("status") == "running":
            return state(model_id)
        if sum(1 for s in _state.values() if s["status"] == "running") >= 3:
            raise ValueError("Three tests are running already. Wait until one is ready.")
        _state[model_id] = {"status": "running", "kind": kind, "at": time.time()}

    def work():
        t = time.time()
        try:
            with run_control.limit(9 if kind == "video" else 3):
                remark = _make(kind, m)
            done = {"status": "ready", "remark": remark}
            media.wake(m["provider"])
            media.note(f"test {model_id}: ready")
        except Exception as e:
            print(f"[check] {model_id}: {type(e).__name__}: {str(e)[:300]}")
            media.note(f"test {model_id}: {type(e).__name__}: {str(e)[:200]}")
            done = {"status": "failed", "error": media.say(e)}
        _state[model_id] = {**done, "kind": kind, "at": t, "seconds": round(time.time() - t)}
    threading.Thread(target=work, daemon=True, name="service-check").start()
    return state(model_id)


def state(model_id: str) -> dict:
    s = _state.get(model_id)
    if not s:
        return {"status": "none"}
    return {**s, "seconds": s.get("seconds", round(time.time() - s["at"]))}


def file(model_id: str) -> Path | None:
    kind, m = model(model_id)
    f = _file(model_id, kind) if m else None
    return f if f and f.exists() and _state.get(model_id, {}).get("status") == "ready" else None


def last_lines(n: int = 40) -> list[str]:
    try:
        return LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-n:][::-1]
    except OSError:
        return []
