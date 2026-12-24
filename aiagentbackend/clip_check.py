"""Looks at a finished clip: does something really happen in it, and does it cut between scenes by itself?

  only_zooms(path)   True when the clip is one still picture with a slow zoom or slide. director.py films such a clip again.
  cuts(path)         the seconds at which the picture changes to another scene. When a model should have cut and did not, director.edit does it.
"""
import re
import subprocess

from PIL import Image, ImageChops, ImageStat

import media

W, H, STEP = 90, 90, 2              # small grey pictures, two in a second
STILL = 2.3                         # of 255: what is left after the camera move is taken away. Film with real movement leaves more
CUT = 25                            # more than this is a cut to another scene, not movement


def _frames(path, most=12):
    p = subprocess.run([media.ffmpeg_path(), "-v", "error", "-i", str(path), "-t", str(most), "-vf", f"fps={STEP},scale={W}:{H}:flags=area,format=gray,gblur=sigma=1.6",
                        "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    n = W * H
    return [Image.frombytes("L", (W, H), p.stdout[i:i + n]) for i in range(0, len(p.stdout) - n + 1, n)]


def _left_over(a, b) -> float:
    """How different b is from a when the best zoom and slide of a is allowed (first a wide search, then finer ones)."""
    edge = 9
    inner = (edge, edge, W - edge, H - edge)
    b = b.crop(inner)

    def far(z, dx, dy):
        moved = a.transform((W, H), Image.AFFINE, (z, 0, W / 2 * (1 - z) + dx, 0, z, H / 2 * (1 - z) + dy), Image.BILINEAR)
        return ImageStat.Stat(ImageChops.difference(moved.crop(inner), b)).mean[0]

    best, dz, d = (far(1, 0, 0), 1.0, 0.0, 0.0), 0.03, 2.0
    for _ in range(5):
        _, z0, x0, y0 = best
        best = min([best] + [(far(z, x, y), z, x, y) for z in (z0 - dz, z0, z0 + dz) for x in (x0 - d, x0, x0 + d) for y in (y0 - d, y0, y0 + d)])
        dz, d = dz / 2, d / 2
    return best[0]


def movement(path) -> float:
    """The strongest real movement in the clip. Cuts between scenes do not count."""
    f = _frames(path)
    return max((x for x in (_left_over(a, b) for a, b in zip(f, f[1:])) if x < CUT), default=255.0)


def only_zooms(path) -> bool:
    try:
        return movement(path) < STILL
    except Exception as e:                       # the check never costs the user a video
        print(f"[check] clip not checked: {type(e).__name__}: {str(e)[:120]}")
        return False


def cuts(path) -> list[float]:
    try:
        p = subprocess.run([media.ffmpeg_path(), "-hide_banner", "-i", str(path), "-vf", "scale=160:-2,select='gt(scene,0.22)',showinfo", "-an", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    except Exception:
        return []
    out = []
    for t in re.findall(r"pts_time:([\d.]+)", p.stderr):
        if not out or float(t) - out[-1] > 0.4:
            out.append(float(t))
    return out
