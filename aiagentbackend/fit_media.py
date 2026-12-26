"""Makes the approved picture or video fit what each platform accepts, just before it is posted. The files of the post itself are never changed.

  Instagram   JPEG up to 8 MB, between 4:5 and 1.91:1. All pictures of a carousel are cut to the shape of the first one, so they get one shape here
  Facebook    JPEG up to 4 MB is taken without being made smaller
  X           JPEG up to 5 MB, video H.264 up to 140 seconds
  LinkedIn    JPEG
  all videos  MP4 with H.264 picture, yuv420p, AAC sound and the index at the front

Nothing is cut away: a picture that is too tall or too wide gets a plain border in the colour of its own edge, so no words and no logo are lost.
"""
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageOps, ImageStat

import media

MB = 1024 * 1024
LARGEST = {"instagram": 8 * MB, "facebook": 4 * MB, "x": 5 * MB, "linkedin": 8 * MB}
SHAPES = {"instagram": (0.8, 1.91)}                    # narrowest and widest picture (width : height)
WIDEST = {"instagram": 1440, "facebook": 2048, "linkedin": 3000, "x": 4096}
LONGEST_VIDEO = {"x": 140, "instagram": 900, "youtube": 43200, "facebook": 14400, "linkedin": 1800}
SHORTEST_VIDEO = {"instagram": 3, "linkedin": 3}
NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube", "linkedin": "LinkedIn", "x": "X (Twitter)", "tiktok": "TikTok"}


def edge_colour(img: Image.Image) -> tuple:
    """The mean colour of the outer edge, for a quiet border."""
    w, h = img.size
    t = max(1, min(w, h) // 50)
    parts = [ImageStat.Stat(img.crop(b)).mean for b in ((0, 0, w, t), (0, h - t, w, h), (0, 0, t, h), (w - t, 0, w, h))]
    return tuple(round(sum(p[i] for p in parts) / 4) for i in range(3))


def _open(path: Path) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path))
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        white = Image.new("RGB", img.size, "white")
        white.paste(img, mask=img.getchannel("A"))
        return white
    return img.convert("RGB")


def _to_shape(img: Image.Image, shape: float) -> Image.Image:
    w, h = img.size
    if abs(w / h - shape) < 0.01:
        return img
    size = (round(h * shape), h) if w / h < shape else (w, round(w / shape))
    out = Image.new("RGB", size, edge_colour(img))
    out.paste(img, ((size[0] - w) // 2, (size[1] - h) // 2))
    return out


def fits(path: Path, platform: str) -> bool:
    with Image.open(path) as img:
        low, high = SHAPES.get(platform, (0, 99))
        return (img.format == "JPEG" and img.mode == "RGB" and img.getexif().get(0x0112, 1) == 1 and path.stat().st_size <= LARGEST.get(platform, 8 * MB)
                and img.width <= WIDEST.get(platform, 4096) and low - 0.005 <= img.width / img.height <= high + 0.005)


def pictures(images: list, platform: str) -> list:
    """[(asset id, path)] in, the same list out with files that this platform accepts. New files stand in a folder next to the post."""
    if platform not in LARGEST or not images:
        return images
    sizes = []
    for _, path in images:
        with Image.open(path) as img:
            sizes.append(ImageOps.exif_transpose(img).size)
    low, high = SHAPES.get(platform, (0, 99))
    first = sizes[0][0] / sizes[0][1]
    one_shape = platform == "instagram" and len(images) > 1 and any(abs(w / h - first) > 0.01 for w, h in sizes)
    out = []
    for (aid, path), (w, h) in zip(images, sizes):
        shape = max(low, min(high, first if one_shape else w / h))
        if fits(path, platform) and abs(w / h - shape) < 0.01:
            out.append((aid, path))
            continue
        new = path.parent / "fitted" / f"{platform}_{path.stem}.jpg"
        new.parent.mkdir(exist_ok=True)
        img = _to_shape(_open(path), shape)
        if img.width > WIDEST[platform]:
            img = img.resize((WIDEST[platform], round(img.height * WIDEST[platform] / img.width)), Image.LANCZOS)
        for quality in (95, 90, 84, 76, 66):
            img.save(new, "JPEG", quality=quality, subsampling=0 if quality >= 90 else 2)
            if new.stat().st_size <= LARGEST[platform]:
                break
        out.append((aid, new))
    return out


def probe(path: Path) -> dict:
    """What is inside a video: {"seconds", "video", "pixels", "audio", "width", "height"}. {} when ffprobe is not there."""
    tool = Path(media.ffmpeg_path() or "ffmpeg")
    tool = tool.with_name(tool.name.replace("ffmpeg", "ffprobe"))
    try:
        p = subprocess.run([str(tool), "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,pix_fmt,width,height", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=30)
        d = json.loads(p.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        return {}
    return {"seconds": float(d.get("format", {}).get("duration") or 0), "video": v.get("codec_name"), "pixels": v.get("pix_fmt"),
            "audio": a.get("codec_name") if a else None, "width": v.get("width") or 0, "height": v.get("height") or 0}


def video_problem(path: Path, platform: str) -> str:
    """Why this platform would refuse the video, "" when it is fine."""
    d = probe(path)
    if not d:
        return ""
    n, name = d["seconds"], NAMES.get(platform, platform)
    if n > LONGEST_VIDEO.get(platform, 1e9):
        return f"{name} takes videos of up to {LONGEST_VIDEO[platform]} seconds, this one has {n:.0f}."
    if n and n < SHORTEST_VIDEO.get(platform, 0):
        return f"{name} needs a video of at least {SHORTEST_VIDEO[platform]} seconds, this one has {n:.0f}."
    return ""


def video(clip: tuple) -> tuple:
    """(asset id, path) of a video every platform can play. Videos made by the app already fit and are used as they are."""
    aid, path = clip
    d = probe(path)
    if not d or (d["video"] == "h264" and d["pixels"] == "yuv420p" and d["audio"] in ("aac", None) and path.suffix.lower() == ".mp4"):
        return clip
    new = path.parent / "fitted" / f"video_{path.stem}.mp4"
    new.parent.mkdir(exist_ok=True)
    if new.is_file() and new.stat().st_size and new.stat().st_mtime >= path.stat().st_mtime:
        return aid, new
    part = new.with_suffix(".part.mp4")
    p = subprocess.run([media.ffmpeg_path(), "-y", "-v", "error", "-i", str(path), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(part)], capture_output=True, text=True, timeout=600)
    if p.returncode or not part.is_file():
        print(f"[publisher] {path.name} could not be converted: {p.stderr[-200:]}")
        return clip
    part.replace(new)
    return aid, new
