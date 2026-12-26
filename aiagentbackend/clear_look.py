"""Only clear pictures and videos: a check on this computer that needs no service and no key, and the last touch.

  flaws(img, dark_ok)   [] when the picture is clear, else what is wrong: blurry, too dark, pale, dotted. media.make_image then makes it again
  finish(img, dark_ok)  a little more light when it is dim and fine edges after the size was changed. It never changes the subject or the colours
  video_flaws(path)     the same question for a finished clip (a few of its pictures are looked at)
  video_filter(path)    the light for a dim clip, for the edit in director.py
  DARK_OK               set by agent.py: the user asked for night, candles, a dark studio ... so a dark picture is right

CLEAR_CHECK=0 in .env switches the check off.
"""
import contextvars
import io
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

import media

DARK_OK: contextvars.ContextVar = contextvars.ContextVar("dark_ok", default=False)
_DARK = re.compile(r"\b(?:night|midnight|evening|dusk|dark|candle(?:s|light)?|moon(?:light)?|stars?|starry|silhouette|low[- ]key|diya|diyas|deepavali|diwali|firework|fireworks|bonfire|"
                   r"campfire|concert|night ?club|theatre|cinema hall|cave|black background|neon)\b|రాత్రి|रात", re.I)
SIDE = 768                       # every picture is measured at this size, so the numbers mean the same for all of them
BLUR = 6.0                       # strength of the finest edges in the sharpest parts. Test photographs had 7.6 to 49, the same ones out of focus 2 to 6
DARK, PALE = 58, 16              # of 255: the mean light, and how far light and shade are apart
DOTS = 0.32                      # how regular a fine pattern repeats, 0 to 1. Photographs of grass, gravel and bricks had 0.02 at most, dotted ones 0.34 and more
HINT = {"blurry": "Tack sharp focus on the main subject, fine detail clearly visible, no motion blur.",
        "too dark": "Bright, evenly lit scene in open daylight, details visible everywhere.",
        "pale": "Clear light with real shadows and full natural colours, no haze or fog.",
        "dotted": "Smooth, clean surfaces like in a normal photograph. No dots, no grain, no halftone, no mosaic, no texture over the picture."}


def dark_wanted(words: str) -> bool:
    return bool(_DARK.search(words or ""))


def on() -> bool:
    import real_look                                 # a drawing the user asked for has flat colours and soft edges on purpose
    return media.env("CLEAR_CHECK", "1") == "1" and not real_look.DRAWN.get()


def _small(img: Image.Image) -> Image.Image:
    g = img.convert("L")
    s = SIDE / max(g.size)
    return g.resize((max(64, round(g.width * s)), max(64, round(g.height * s))), Image.LANCZOS) if s < 1 else g


def _tiles(img, n=6):
    w, h = img.width // n, img.height // n
    return [img.crop((x * w, y * h, (x + 1) * w, (y + 1) * h)) for y in range(n) for x in range(n)]


def sharpness(grey: Image.Image) -> float:
    """The finest edges in the sharpest tenth of the picture: a blurred background is fine, a blurred subject is not."""
    fine = grey.filter(ImageFilter.Kernel((3, 3), (0, -1, 0, -1, 4, -1, 0, -1, 0), 1, 128))
    fine = fine.crop((2, 2, fine.width - 2, fine.height - 2))
    each = sorted((ImageStat.Stat(t).stddev[0] for t in _tiles(fine)), reverse=True)
    return sum(each[1:5]) / 4                        # not the very first: a caption or a border alone does not make a picture sharp


def _dots(tile: Image.Image) -> float:
    """How strongly a fine pattern repeats itself after 3 to 12 points, sideways AND downwards. Bricks or cloth repeat in one tile, a dotted picture everywhere."""
    high = ImageChops.subtract(tile, tile.filter(ImageFilter.GaussianBlur(3)), 1, 128)
    m = 14
    base = high.crop((m, m, high.width - m, high.height - m))
    v = ImageStat.Stat(base).var[0]
    if v < 6:                                        # a smooth part has no pattern
        return 0.0
    best = []
    for dx, dy in ((1, 0), (0, 1)):
        line = []
        for d in range(1, 13):
            moved = high.crop((m + dx * d, m + dy * d, high.width - m + dx * d, high.height - m + dy * d))
            line.append(1 - ImageStat.Stat(ImageChops.difference(base, moved)).sum2[0] / (base.width * base.height) / (2 * v))
        low = next((i for i in range(1, 11) if line[i] < line[i - 1] and line[i] <= line[i + 1]), None)       # first it falls, then the next dot comes
        best.append(max(line[low + 1:]) - max(0, line[low]) if low is not None else 0.0)
    return max(0.0, min(best))


def dotted(img: Image.Image) -> float:
    """The typical value of all parts with a pattern, at full size, because dots disappear when a picture is made smaller."""
    g = img.convert("L")
    each = sorted(_dots(t) for t in _tiles(g, 5))
    return each[len(each) // 2]


def measure(img: Image.Image) -> dict:
    g = _small(img)
    light = ImageStat.Stat(g)
    return {"sharp": round(sharpness(g), 1), "light": round(light.mean[0]), "spread": round(light.stddev[0]), "dots": round(dotted(img), 2)}


def flaws(img: Image.Image, dark_ok: bool | None = None) -> list[str]:
    dark_ok = DARK_OK.get() if dark_ok is None else dark_ok
    m = measure(img)
    out = []
    if m["dots"] > DOTS:
        out.append("dotted")
    if m["sharp"] < BLUR:
        out.append("blurry")
    if m["light"] < DARK and not dark_ok:
        out.append("too dark")
    if m["spread"] < PALE:
        out.append("pale")
    return out


def hint(found: list[str]) -> str:
    return " ".join(HINT[f] for f in found)


def _lift(mean: float) -> float:
    """The gamma that brings a dim picture up to a normal light, never more than a good photographer would."""
    return 1.0 if mean >= 92 else round(min(1.45, 1 + (92 - max(30, mean)) / 110), 2)


def finish(img: Image.Image, dark_ok: bool | None = None) -> Image.Image:
    dark_ok = DARK_OK.get() if dark_ok is None else dark_ok
    if not dark_ok:
        g = _lift(ImageStat.Stat(img.convert("L").resize((64, 64))).mean[0])
        if g > 1:
            img = img.point([round(255 * (i / 255) ** (1 / g)) for i in range(256)] * 3)
    return img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=3))


# ---------------- videos ----------------
def _frames(path, n=3) -> list[Image.Image]:
    length = media.clip_seconds(path)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(n):
            f = Path(tmp) / f"{i}.png"
            subprocess.run([media.ffmpeg_path(), "-v", "error", "-y", "-ss", f"{length * (i + 0.5) / n:.2f}", "-i", str(path), "-frames:v", "1", str(f)], capture_output=True, timeout=60)
            if f.exists():
                out.append(Image.open(io.BytesIO(f.read_bytes())).convert("RGB"))
    return out


def video_flaws(path, dark_ok: bool | None = None) -> list[str]:
    """What is wrong in most of the looked at pictures. People and cameras move in a film, so it may be softer than a photograph."""
    if not on():
        return []
    try:
        seen = [measure(f) for f in _frames(path)]
    except Exception as e:                           # the check never costs the user a video
        print(f"[clear] clip not checked: {type(e).__name__}: {str(e)[:120]}")
        return []
    dark_ok = DARK_OK.get() if dark_ok is None else dark_ok
    tests = {"dotted": lambda m: m["dots"] > DOTS, "blurry": lambda m: m["sharp"] < BLUR * 0.5, "too dark": lambda m: m["light"] < DARK - 14 and not dark_ok,
             "pale": lambda m: m["spread"] < PALE - 5}
    return [name for name, bad in tests.items() if seen and sum(bad(m) for m in seen) * 2 > len(seen)]


def video_filter(path, dark_ok: bool | None = None) -> str:
    """"eq=gamma=1.2," for a dim clip, "" for all others."""
    if not on() or (DARK_OK.get() if dark_ok is None else dark_ok):
        return ""
    try:
        seen = [ImageStat.Stat(f.convert("L").resize((64, 64))).mean[0] for f in _frames(path)]
    except Exception:
        return ""
    g = _lift(sum(seen) / len(seen)) if seen else 1.0
    return f"eq=gamma={g}," if g > 1.03 else ""
