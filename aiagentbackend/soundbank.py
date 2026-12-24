"""Background music and sound effects for the videos.

Everything here works without a key, without the internet and without a daily limit:
  audio/music     208 tracks that ship with the app, sorted by content type and style in music_tracks.py
  audio/effects   26 sound effects that ship with the app
  storage/music   the owner's own tracks (or the folder in MUSIC_LIBRARY_DIR); they are offered in the same list
"""
import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import topics
from content_types import CONTENT_TYPES
from music_tracks import STYLES, TRACKS

HERE = Path(__file__).resolve().parent
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg")

IGNORE = {"music", "background", "track", "song", "sound", "with", "and", "the", "for", "light", "video", "our", "your"}


class MusicIn(BaseModel):
    content_type: str = "auto"
    prompt: str = Field("", max_length=8000)


def own_folder() -> Path:
    return Path(os.environ.get("MUSIC_LIBRARY_DIR", "").strip() or HERE / "storage" / "music")


def _files(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if p.suffix.lower() in AUDIO_EXT and p.stat().st_size > 1000) if folder.is_dir() else []
    except OSError:
        return []


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if len(w) > 1} - IGNORE


def tracks() -> dict[str, dict]:
    """Every track a user can pick: {id: {label, own, path, words}}. The owner's own files come first."""
    out = {}
    for p in _files(own_folder()):
        out[f"own:{p.name}"] = {"types": [], "style": "", "label": re.sub(r"[-_]+", " ", p.stem).strip().capitalize()[:60], "own": True, "path": p, "words": _words(p.stem.replace("_", " "))}
    for p in _files(HERE / "audio" / "music"):
        t = TRACKS.get(p.stem) or {"label": p.stem.replace("-", " ").capitalize(), "words": p.stem.replace("-", " "), "types": [], "style": "other"}
        out[p.stem] = {"label": t["label"], "own": False, "path": p, "words": _words(t["words"]), "types": t["types"], "style": t["style"]}
    return out


def known(track_id: str) -> bool:
    """A track, or a switched-on AI music tool, from the Music list."""
    if track_id.startswith("ai:"):
        import studio_tools
        return track_id in {t["id"] for t in studio_tools.music_tools()}
    return track_id in tracks()


def type_for(content_type: str, prompt: str) -> tuple[str, bool]:
    """(content type, found in the words?). The type the user chose wins; on Auto detect the words of the request decide."""
    if content_type in CONTENT_TYPES and content_type != "auto":
        return content_type, False
    found = topics.guess(prompt)
    return (found, True) if found in CONTENT_TYPES else ("", False)


def pick_music(mood: str, content_type: str = "", topic: str = "") -> dict | None:
    """The track that fits best: it must suit the kind of content, then the mood words and the topic of the post decide."""
    mood_w, topic_w = _words(mood), _words(topic)
    xmas = {"christmas", "xmas"} & (mood_w | topic_w)
    lib = {k: t for k, t in tracks().items() if xmas or "christmas" not in t["words"]}      # a Christmas song never lands under another festival
    if not lib:
        return None
    kind = type_for(content_type, topic)[0]

    def score(item):
        key, t = item
        first = t["types"].index(kind) if kind in t["types"] else -1        # the first type of a track is the one it suits best
        return 3 * len(mood_w & t["words"]) + len(topic_w & t["words"]) + (4 - 0.3 * first if first >= 0 else 0)
    best = max(score(i) for i in lib.items())
    close = sorted(k for k, t in lib.items() if score((k, t)) >= best - 0.7)       # equally good ones take turns, so posts do not all sound the same
    return lib[close[sum(map(ord, topic)) % len(close)]]


def pick_effect(words: str) -> Path | None:
    """The built-in sound effect that shares the most words with the request, or None when nothing fits."""
    stem = lambda w: re.sub(r"(ing|es|s)$", "", w) if len(w) > 4 else w
    want = {stem(w) for w in _words(words)}
    best, top = None, 0
    for p in _files(HERE / "audio" / "effects"):
        n = len(want & {stem(w) for w in p.stem.split("-")})
        if n > top:
            best, top = p, n
    return best


def build_router(require_user) -> APIRouter:
    r = APIRouter()

    @r.get("/api/music")
    def music(user=Depends(require_user)):
        import studio_tools
        return [{**t, "own": False, "ai": True} for t in studio_tools.music_tools()] + \
            [{"id": k, "label": t["label"], "own": t["own"], "ai": False, "types": t["types"], "style": t["style"]} for k, t in tracks().items()]

    @r.post("/api/music/type")
    def music_type(body: MusicIn, user=Depends(require_user)):
        """The content type whose tracks are shown first, read from the chosen type or from the user's words."""
        key, found = type_for(body.content_type, body.prompt)
        have = {k for t in tracks().values() for k in t["types"]}
        return {"type": key, "found": found, "types": [{"key": k, "label": v["label"]} for k, v in CONTENT_TYPES.items() if k in have],
                "styles": [{"key": k, "label": label} for k, label, _ in STYLES]}

    @r.get("/api/music/{track_id}/file")
    def listen(track_id: str, user=Depends(require_user)):
        t = tracks().get(track_id)      # only names from the list, so no path can be asked for
        if not t:
            raise HTTPException(404, "That track is not available any more.")
        return FileResponse(t["path"], headers={"Cache-Control": "private, max-age=3600"})

    return r
