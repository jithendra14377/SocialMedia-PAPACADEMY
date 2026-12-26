"""Free text to video: LTX 2.3 of Lightricks, on the maker's own page at Hugging Face (huggingface.co/spaces/Lightricks/LTX-2-3).

It makes up to 10 seconds from the words alone, usually in less than a minute. HF_TOKEN in .env is enough, no credit is needed:
a free Hugging Face account has 5 minutes of computer time a day there (a PRO account 40). The day starts with the first video.
This is not the paid part of Hugging Face (huggingface.py), so it also works when the credits there are used up.
The page can change or be switched off by its maker. Then the next service of Auto makes the video, and the Super Admin reads the reason.
"""
import base64
import json
import math
import re

import httpx

import media
import run_control

SPACE = "https://lightricks-ltx-2-3.hf.space"
SIZE = {"16:9": (576, 1024), "1:1": (768, 768)}          # height, width; everything else is tall
VIDEOS = [{"id": "ltx:2.3", "provider": "ltx", "model": "LTX-2.3", "min": 3, "clip": 10, "audio": False, "multi": True, "label": "LTX 2.3 (free)",
           "note": "Free real video from text, up to 10 s in one piece, in about a minute. Needs only the free Hugging Face token"}]


def ready() -> bool:
    return bool(media.env("HF_TOKEN"))


def _head() -> dict:
    return {"Authorization": f"Bearer {media.env('HF_TOKEN')}", **media.UA}


def _problem(text: str) -> Exception:
    print(f"[media] ltx: {text[:300]}")
    media.note(f"ltx: {text[:200]}")
    if re.search(r"quota|exceeded|^null$", text, re.I):        # an error without a reason: the page says so when the free time is over
        error = media.KeyProblem("Today's free videos of LTX are used up. They come back 24 hours after the first one.")
        media.rest("ltx", 1200, error)
        return error
    if re.search(r"No GPU|queue|busy|timed? ?out|aborted", text, re.I):
        return media.MediaError("LTX is busy right now. Try again in a few minutes.")
    return media.MediaError("LTX could not make this video. Change the words a little and try again.")


def _picture(c: httpx.Client, first: str):
    """The user's own product photo as the first picture of the video."""
    if not first.startswith("data:"):
        return None
    r = c.post(f"{SPACE}/gradio_api/upload", headers=_head(), files={"files": ("first.jpg", base64.b64decode(first.split(",", 1)[1]), "image/jpeg")})
    if r.status_code != 200:
        raise _problem(f"HTTP {r.status_code}: {r.text}")
    return {"path": r.json()[0], "meta": {"_type": "gradio.FileData"}}


def video(m, prompt, seconds, aspect, first=None):
    n = max(m["min"], min(m["clip"], int(math.ceil(seconds))))
    height, width = SIZE.get(aspect, (1024, 576))
    with httpx.Client(timeout=httpx.Timeout(60, read=90)) as c:
        try:
            r = c.post(f"{SPACE}/gradio_api/call/generate_video", headers=_head(),
                       json={"data": [_picture(c, first) if first else None, prompt[:3000], n, False, 42, True, height, width]})
            if r.status_code != 200:
                raise _problem(f"HTTP {r.status_code}: {r.text}")
            event = ""
            with c.stream("GET", f"{SPACE}/gradio_api/call/generate_video/{r.json()['event_id']}", headers=_head()) as s:
                for line in s.iter_lines():                    # a sign of life comes every few seconds
                    run_control.check()
                    if run_control.left() <= 0:
                        raise media.TooSlow("LTX took too long.")
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:") and event == "error":
                        raise _problem(line[5:].strip() or "error without a reason")
                    elif line.startswith("data:") and event == "complete":
                        file = json.loads(line[5:])[0] or {}
                        url = str((file.get("video") or file).get("url") or "")
                        if not url.startswith(SPACE + "/"):
                            raise _problem("the answer has no video")
                        return media._download(url)
        except httpx.HTTPError as e:
            raise _problem(f"timeout or no connection ({type(e).__name__})")
    raise _problem("the answer ended without a video")
