"""Background music and sound effects for the videos.

Everything here works without a key, without the internet and without a daily limit:
  audio/music     12 tracks that ship with the app
  audio/effects   26 sound effects that ship with the app
  storage/music   the owner's own tracks (or the folder in MUSIC_LIBRARY_DIR); they are offered in the same list
"""
import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

HERE = Path(__file__).resolve().parent
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg")

# file name: (name on screen, words that point to it)
TRACKS = {
    "upbeat-corporate": ("Upbeat corporate", "upbeat corporate business motivational optimistic inspiring company office success hiring job jobs "
                                             "career professional marketing launch offer property estate apartment"),
    "calm-guitar": ("Calm guitar", "calm acoustic guitar soft gentle warm family home nature morning village organic countryside"),
    "festive-indian": ("Festive Indian", "festive festival indian traditional sitar shehnai tabla dhol wedding celebration diwali deepavali sankranti "
                                         "sankranthi ugadi dasara dussehra holi navratri ethnic bollywood classical telugu saree"),
    "peaceful-flute": ("Peaceful flute", "peaceful flute devotional temple spiritual meditation prayer yoga bhakti serene healing wellness spa bansuri "
                                         "ambient clinic hospital"),
    "cinematic": ("Cinematic", "cinematic epic dramatic orchestral powerful trailer tense intense hunt hunting chase wildlife safari adventure heroic grand"),
    "happy-playful": ("Happy and playful", "happy playful fun kids children cheerful cute funny ukulele whistle school birthday cartoon toys bright"),
    "soft-piano": ("Soft piano", "piano emotional romantic elegant luxury love sad tender graceful beautiful jewellery villa premium bridal touching"),
    "energetic": ("Energetic", "energetic energy electronic dance edm gym workout fitness sports party fast rock beat pumping club hype"),
    "chill-lofi": ("Chill lo-fi", "chill lofi hop relaxed mellow cool stylish fashion lifestyle urban smooth trendy beauty salon groovy study"),
    "cafe-jazz": ("Cafe jazz", "jazz cafe coffee restaurant food dining bakery kitchen cooking tea breakfast lunch dinner swing bistro dish recipe"),
    "tropical-travel": ("Tropical travel", "tropical travel summer beach holiday vacation trip tour island resort sunny hills marimba reggae ocean"),
    "modern-tech": ("Modern tech", "modern technology tech digital innovation futuristic software app startup minimal synth coding course python ai data science "
                                   "electronics gadget"),
}
FOR_TYPE = {"real_estate": "upbeat-corporate", "food": "cafe-jazz", "education": "modern-tech", "fashion": "chill-lofi", "fitness": "energetic",
            "tech": "modern-tech", "travel": "tropical-travel", "product": "upbeat-corporate", "events": "festive-indian", "jobs": "upbeat-corporate",
            "nature": "cinematic", "illustration": "happy-playful"}
IGNORE = {"music", "background", "track", "song", "sound", "with", "and", "the", "for", "light", "video", "our", "your"}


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
        out[f"own:{p.name}"] = {"label": re.sub(r"[-_]+", " ", p.stem).strip().capitalize()[:60], "own": True, "path": p, "words": _words(p.stem.replace("_", " "))}
    for p in _files(HERE / "audio" / "music"):
        label, words = TRACKS.get(p.stem, (p.stem.replace("-", " ").capitalize(), p.stem.replace("-", " ")))
        out[p.stem] = {"label": label, "own": False, "path": p, "words": _words(words)}
    return out


def known(track_id: str) -> bool:
    """A track, or a switched-on AI music tool, from the Music list."""
    if track_id.startswith("ai:"):
        import studio_tools
        return track_id in {t["id"] for t in studio_tools.music_tools()}
    return track_id in tracks()


def pick_music(mood: str, content_type: str = "", topic: str = "") -> dict | None:
    """The track that fits best: the mood words first, then the topic of the post, then the kind of content."""
    lib = tracks()
    if not lib:
        return None
    mood_w, topic_w, usual = _words(mood), _words(topic), FOR_TYPE.get(content_type, "upbeat-corporate")

    def score(item):
        key, t = item
        return 3 * len(mood_w & t["words"]) + len(topic_w & t["words"]) + (0.5 if key == usual else 0)
    return max(lib.items(), key=score)[1]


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
            [{"id": k, "label": t["label"], "own": t["own"], "ai": False} for k, t in tracks().items()]

    @r.get("/api/music/{track_id}/file")
    def listen(track_id: str, user=Depends(require_user)):
        t = tracks().get(track_id)      # only names from the list, so no path can be asked for
        if not t:
            raise HTTPException(404, "That track is not available any more.")
        return FileResponse(t["path"], headers={"Cache-Control": "private, max-age=3600"})

    return r
