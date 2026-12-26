"""The client's own logo on every picture and video that the app makes.

The Super Admin uploads it on Super Admin > Admins: one logo for the admin, and if needed another one for a single business.
The very same file is put into the TOP RIGHT corner. No picture model ever sees it, so it is never drawn again: only its size changes, its colours,
letters, shape and transparent parts stay as they are. On tall videos it sits a little lower, below the buttons of Instagram and YouTube.
When the logo would be hard to see (a white logo on a white wall) a soft shadow or light is put BEHIND it.

  for_job(pool, job)     the logo file for this post, or None (no logo uploaded, or the user wrote "no logo")
  refused(words)         the user does not want it: "don't put the logo", "cancel logo", "without logo", "logo vaddu", "लोगो नहीं" ...
  on_picture(jpeg, f)    the picture with the logo, as JPEG
  on_video(path, f)      puts it on the video file

Files: storage/brand/admin_<id>_<time>.png, also kept in the database (media_store.py). Columns: admins.logo_path, admin_businesses.logo_path.
"""
import io
import re
import time
from pathlib import Path

from PIL import Image, ImageCms, ImageFilter, ImageOps, ImageStat

import media
import media_store

STORAGE = Path(__file__).resolve().parent / "storage"
LARGEST = 5 * 1024 * 1024
WIDE, TALL, EDGE = 0.24, 0.13, 0.04          # of the shorter side: the most room for the logo, and its distance from the border
TALL_VIDEO = 0.085                           # of the height: on 9:16 the first part of the screen belongs to the buttons of the platforms
TYPES = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}

_NO = re.compile(
    r"\b(?:do\s*n[o']?t|don\W?t|dont|never|no|without|remove|cancel|skip|hide|avoid|delete|drop|omit|not)\b"
    r"(?:(?!\b(?:but|keep|other|another|only)\b)[^.,;\n]){0,45}?\blogos?\b"
    r"|\blogos?\b[^.,;\n]{0,25}?\b(?:not\s+(?:needed|required|wanted|necessary)|off|vaddu|vadhu|voddu|vaddhu|nahi|nahin|mat|venda|beda|cancel|(?:is\s+)?no\s+need)\b"
    r"|(?:లోగో\S*)[^.,;\n]{0,25}(?:వద్దు|లేకుండా|తీసేయ)|(?:लोगो)[^.,;\n]{0,25}(?:नहीं|मत|न\s|हटा)|बिना\s+लोगो|(?:लोगो)\s+के\s+बिना", re.I)


# "don't remove the logo" and "do not forget the logo" ask FOR it
_KEEP = re.compile(r"\b(?:do\s*not|don'?t|never|without|not)\s+(?:remov\w*|cancel\w*|skip\w*|hid\w*|delet\w*|drop\w*|omit\w*|avoid\w*|forget\w*|miss\w*|chang\w*|edit\w*|touch\w*)\b", re.I)


def refused(words: str) -> bool:
    return bool(_NO.search(_KEEP.sub(" ", (words or "").replace("\u2019", "'"))))


# ---------------- the file ----------------
def read(data: bytes) -> tuple[Image.Image, str]:
    """(picture, ending) of an uploaded logo. ValueError with a sentence for the Super Admin when it cannot be used."""
    if len(data) > LARGEST:
        raise ValueError("The logo is larger than 5 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        kind = TYPES[img.format]
        if img.width * img.height > 40_000_000:
            raise ValueError
        img.load()
    except Exception:
        raise ValueError("Use a real PNG, JPG or WEBP picture. PNG with a transparent background looks best.")
    if max(img.size) < 200:
        raise ValueError("This logo is too small and would look blurred. Upload one that is at least 200 pixels wide.")
    return img, kind


def store(conn, kind: str, row_id: int, data: bytes) -> str:
    """Saves the uploaded file exactly as it is. kind: admin or business. Returns its path below storage/."""
    _, ending = read(data)
    rel = f"brand/{kind}_{row_id}_{int(time.time() * 1000)}{ending}"
    f = STORAGE / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    media_store.save(conn, rel, f)
    _point(conn, kind, row_id, rel)
    return rel


def remove(conn, kind: str, row_id: int) -> None:
    _point(conn, kind, row_id, "")


def _point(conn, kind: str, row_id: int, rel: str) -> None:
    table, col = ("admins", "adminid") if kind == "admin" else ("admin_businesses", "id")
    old = (conn.execute(f"SELECT logo_path FROM {table} WHERE {col}=%s", (row_id,)).fetchone() or {}).get("logo_path")
    conn.execute(f"UPDATE {table} SET logo_path=%s WHERE {col}=%s", (rel, row_id))
    if old and old != rel:
        media_store.forget(conn, old)
        (STORAGE / old).unlink(missing_ok=True)


def for_job(pool, job: dict) -> Path | None:
    """The logo of the business this post is for, else the one of the user's own business, else the admin's."""
    if refused(job.get("user_prompt") or job.get("instruction") or ""):
        return None
    try:
        with pool.connection() as conn:
            rel = conn.execute(
                "SELECT COALESCE((SELECT NULLIF(x.logo_path,'') FROM brands b JOIN admin_businesses x ON x.id=b.business_id WHERE b.id=ANY(%s) ORDER BY b.id LIMIT 1), "
                "NULLIF(own.logo_path,''), NULLIF(a.logo_path,'')) AS f FROM users u LEFT JOIN admins a ON a.adminid=u.adminid "
                "LEFT JOIN admin_businesses own ON own.id=u.business_id WHERE u.userid=%s", (job.get("brand_ids") or [], job["owner_id"])).fetchone()
        return media_store.here(STORAGE / rel["f"]) if rel and rel["f"] else None
    except Exception as e:                       # never lose a post because of its logo
        print(f"[logo] not found: {type(e).__name__}: {str(e)[:150]}")
        return None


# ---------------- putting it on ----------------
def _open(f: Path) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(f))
    profile = img.info.get("icc_profile")
    alpha = img.convert("RGBA").getchannel("A")
    if profile and img.mode in ("RGB", "RGBA", "CMYK"):       # a logo with its own colour profile: the same colours, written in the way all screens read
        try:
            base = img.convert("RGB") if img.mode == "RGBA" else img
            img = ImageCms.profileToProfile(base, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    img = img.convert("RGBA")
    img.putalpha(alpha)
    box = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()                  # empty transparent borders would push it away from the corner
    return img.crop(box) if box else img


def _placed(f: Path, W: int, H: int, video: bool) -> tuple[Image.Image, int, int]:
    """The logo in its final size, and the place of its upper left corner."""
    logo, short = _open(f), min(W, H)
    s = min(short * WIDE / logo.width, short * TALL / logo.height)
    if logo.width / logo.height < 1.3:           # round and square logos may be a little taller, else they look lost
        s = min(short * WIDE / logo.width, short * TALL * 1.25 / logo.height)
    logo = logo.resize((max(1, round(logo.width * s)), max(1, round(logo.height * s))), Image.LANCZOS)
    edge = round(short * EDGE)
    top = max(edge, round(H * TALL_VIDEO)) if video and H > W * 1.5 else edge
    return logo, W - edge - logo.width, top


def _behind(logo: Image.Image, under: Image.Image) -> Image.Image | None:
    """A soft shadow or light in the form of the logo, when logo and picture are nearly equally bright. None when it is easy to see."""
    a = logo.getchannel("A")
    if ImageStat.Stat(a).mean[0] > 245:          # it has its own background
        return None
    bright = ImageStat.Stat(logo.convert("RGB").convert("L"), a.point(lambda x: 255 if x > 60 else 0)).mean[0]
    if abs(bright - ImageStat.Stat(under.convert("L")).mean[0]) > 70:
        return None
    pad = max(6, min(logo.size) // 5)
    shape = Image.new("L", (logo.width + 2 * pad, logo.height + 2 * pad), 0)
    shape.paste(a, (pad, pad))
    shape = shape.filter(ImageFilter.GaussianBlur(pad / 2.4)).point(lambda x: min(215, round(x * 1.9)))
    back = Image.new("RGBA", shape.size, (0, 0, 0, 0) if bright > 128 else (255, 255, 255, 0))
    back.putalpha(shape)
    return back


def _layer(f: Path, size: tuple[int, int], look: Image.Image, video: bool) -> Image.Image:
    """A transparent picture of the whole size with only the logo in its corner."""
    logo, x, y = _placed(f, *size, video)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    back = _behind(logo, look.crop((x, y, x + logo.width, y + logo.height)))
    if back:
        pad = (back.width - logo.width) // 2
        out.paste(back, (x - pad, y - pad))
        out.alpha_composite(logo, (x, y))
    else:
        out.paste(logo, (x, y))
    return out


def on_picture(jpeg: bytes, f: Path) -> bytes:
    try:
        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
        layer = _layer(f, img.size, img, False)
        img.paste(layer, (0, 0), layer)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=95, subsampling=0)      # 0: a red logo keeps its red up to the edge
        return out.getvalue()
    except Exception as e:
        print(f"[logo] not on the picture: {type(e).__name__}: {str(e)[:150]}")
        return jpeg


def on_video(path: Path, f: Path) -> bool:
    """The sound is copied as it is. When something goes wrong the video stays as it was."""
    layer, out = path.with_name("_logo_layer.png"), path.with_name("_with_logo.mp4")
    still = path.with_name("_logo_still.png")
    try:
        media._run([media.ffmpeg_path(), "-y", "-v", "error", "-ss", f"{media.clip_seconds(path) / 3:.2f}", "-i", str(path), "-frames:v", "1", str(still)], timeout=60)
        with Image.open(still) as img:
            look = img.convert("RGB")
        full = _layer(f, look.size, look, True)
        box = full.getbbox()
        full.crop(box).save(layer)
        media._run([media.ffmpeg_path(), "-y", "-hide_banner", "-i", str(path), "-i", str(layer), "-filter_complex",
                    f"[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv444p[b];[1:v]format=rgba,scale=out_color_matrix=bt709:out_range=tv,format=yuva444p[l];"
                    f"[b][l]overlay={box[0]}:{box[1]}:format=yuv444,format=yuv420p[v]",
                    "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-color_range", "tv", "-c:a", "copy", "-movflags", "+faststart", str(out)], timeout=600)
        out.replace(path)
        return True
    except Exception as e:
        print(f"[logo] not on the video: {type(e).__name__}: {str(e)[:200]}")
        return False
    finally:
        for x in (layer, out, still):
            x.unlink(missing_ok=True)
