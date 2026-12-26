"""Real posting, one function per platform. Each one gets a Post and returns the platform's id for the new post.
Used by publisher.py for connections made with the real "Connect" (mode='live')."""
import mimetypes
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import httpx
from PIL import Image

import fit_media
from social_oauth import Busy, again, check, env, graph_version, public_media_url

TIMEOUT = httpx.Timeout(300, connect=30)
CAPTION_LIMITS = {"x": 280, "instagram": 2200, "linkedin": 2500, "facebook": 5000, "youtube": 4900}
TAG_LIMITS = {"instagram": 5, "facebook": 3, "linkedin": 3, "x": 2, "youtube": 10}      # Instagram refuses more than 5 since December 2025; on the others few exact ones work better


def _mime(path: Path) -> str:
    return mimetypes.guess_type(str(path))[0] or "image/jpeg"


class Skip(Exception):
    """This post can't go to this platform (for example YouTube without a video). Not counted as a failure."""


@dataclass
class Post:
    job: dict
    account_id: str          # Page id / IG user id / channel id / LinkedIn person id / X user id
    token: str
    images: list = field(default_factory=list)   # [(asset_id, Path)]
    video: tuple | None = None                    # (asset_id, Path)

    def caption(self, platform: str) -> str:
        """The platform's caption plus the job's hashtags (the ones not already in it), within each platform's limit."""
        text = ((self.job.get("copy_by_platform") or {}).get(platform) or "").strip()
        if not text:
            text = (self.job.get("description") or "").strip()
        have = {t.lower() for t in re.findall(r"#\w+", text)}
        tags = [t for t in (self.job.get("hashtags") or []) if t.lower() not in have]
        most = TAG_LIMITS.get(platform, 10)
        if platform == "instagram" and len(re.findall(r"#\w+", text)) > most:
            n = iter(range(1000))
            text = re.sub(r"[ \t]*#\w+", lambda m: m.group(0) if next(n) < most else "", text).strip()
        tags = tags[:max(0, most - len(have))]
        limit = CAPTION_LIMITS.get(platform, 2200)
        sep = "\n\n"
        for t in tags:
            if len(text) + len(sep) + len(t) > limit:
                break
            text += sep + t
            sep = " "
        return text


def _wait(get_state, done, failed, what: str, seconds: int = 300, every: int = 5):
    end = time.time() + seconds
    while time.time() < end:
        st = again(get_state)
        if st in done:
            return
        if st in failed:
            raise RuntimeError(f"{what} failed while processing ({st}).")
        time.sleep(every)
    raise RuntimeError(f"{what} is still processing after {seconds // 60} minutes. Press Post now later to retry.")


# ---------------- Facebook Page ----------------
def post_facebook(p: Post) -> str:
    g, page, text = f"https://graph.facebook.com/{graph_version()}", p.account_id, p.caption("facebook")
    with httpx.Client(timeout=TIMEOUT) as h:
        if p.video:
            with open(p.video[1], "rb") as f:
                r = check(h.post(f"https://graph-video.facebook.com/{graph_version()}/{page}/videos",
                                 data={"description": text, "title": (p.job.get("seo_title") or "")[:100],
                                       "access_token": p.token},
                                 files={"source": (p.video[1].name, f, "video/mp4")})).json()
            return r["id"]
        if len(p.images) == 1:
            with open(p.images[0][1], "rb") as f:
                r = check(h.post(f"{g}/{page}/photos", data={"message": text, "access_token": p.token},
                                 files={"source": (p.images[0][1].name, f, _mime(p.images[0][1]))})).json()
            return r.get("post_id") or r["id"]
        if p.images:
            ids = []
            for _, path in p.images[:10]:
                data = path.read_bytes()
                ids.append(again(lambda: check(h.post(f"{g}/{page}/photos", data={"published": "false", "access_token": p.token},
                                                      files={"source": (path.name, data, _mime(path))}))).json()["id"])
            data = {"message": text, "access_token": p.token}
            for i, mid in enumerate(ids):
                data[f"attached_media[{i}]"] = f'{{"media_fbid":"{mid}"}}'
            return check(h.post(f"{g}/{page}/feed", data=data)).json()["id"]
        return check(h.post(f"{g}/{page}/feed", data={"message": text, "access_token": p.token})).json()["id"]


# ---------------- Instagram (professional account linked to a Facebook Page) ----------------
def post_instagram(p: Post) -> str:
    g, ig, tok = f"https://graph.facebook.com/{graph_version()}", p.account_id, p.token
    if ig.startswith("ig:"):   # connected with Instagram Login (no Facebook Page): same calls on graph.instagram.com
        g, ig = f"https://graph.instagram.com/{os.environ.get('INSTAGRAM_GRAPH_VERSION', 'v23.0').strip()}", ig[3:]
    caption = p.caption("instagram")[:2200]
    with httpx.Client(timeout=TIMEOUT) as h:
        def container(**params) -> str:
            cid = again(lambda: check(h.post(f"{g}/{ig}/media", data={**params, "access_token": tok}))).json()["id"]
            _wait(lambda: check(h.get(f"{g}/{cid}", params={"fields": "status_code", "access_token": tok}))
                  .json().get("status_code"), {"FINISHED"}, {"ERROR", "EXPIRED"}, "Instagram media",
                  seconds=300, every=5)
            return cid

        if p.video:
            cid = container(media_type="REELS", video_url=public_media_url(*p.video), caption=caption, share_to_feed="true")
        elif len(p.images) >= 2:
            kids = [container(image_url=public_media_url(*x), is_carousel_item="true") for x in p.images[:10]]
            cid = container(media_type="CAROUSEL", children=",".join(kids), caption=caption)
        elif p.images:
            cid = container(image_url=public_media_url(*p.images[0]), caption=caption)
        else:
            raise Skip("Instagram needs an image or a video.")
        for n in range(3):
            try:
                return check(h.post(f"{g}/{ig}/media_publish", data={"creation_id": cid, "access_token": tok})).json()["id"]
            except (Busy, RuntimeError, httpx.TransportError) as e:
                # No clear answer: ask Instagram whether the post is out, so it is never lost and never posted twice
                st = again(lambda: check(h.get(f"{g}/{cid}", params={"fields": "status_code", "access_token": tok}))).json().get("status_code")
                if st == "PUBLISHED":
                    new = check(h.get(f"{g}/{ig}/media", params={"fields": "id", "limit": 1, "access_token": tok})).json().get("data") or [{}]
                    return new[0].get("id") or cid
                waiting = isinstance(e, (Busy, httpx.TransportError)) or re.search(r"not (?:ready|available)|media id is not", str(e), re.I)
                if n == 2 or not waiting:
                    raise
                time.sleep(8 * (n + 1))


# ---------------- YouTube ----------------
SLIDE_SECONDS = 3  # each image is shown this long in the slideshow Short


def make_slideshow(images: list) -> Path:
    """Turn the post's images into a vertical 1080x1920 Short: each image ~3 s on a plain background in its own edge colour,
    with a fade between images and a silent audio track. Saved next to the images and reused on retries."""
    ffmpeg = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed on the server, so the images can't be turned into a YouTube Short.")
    pics = [path for _, path in images[:10]]
    out = pics[0].parent / "youtube_slideshow.mp4"
    if out.is_file() and out.stat().st_size > 0:
        return out
    n, d = len(pics), SLIDE_SECONDS
    cmd = [ffmpeg, "-y"]
    for pic in pics:
        cmd += ["-loop", "1", "-t", str(d), "-i", str(pic)]
    cmd += ["-f", "lavfi", "-t", str(n * d), "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    parts = []
    for i, pic in enumerate(pics):
        with Image.open(pic) as img:
            colour = "0x%02x%02x%02x" % fit_media.edge_colour(img.convert("RGB"))
        parts.append(
            f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color={colour},fps=25,setsar=1,format=yuv420p,"
            f"fade=t=in:st=0:d=0.4,fade=t=out:st={d - 0.4}:d=0.4[v{i}]")
    graph = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    cmd += ["-filter_complex", graph, "-map", "[v]", "-map", f"{n}:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not out.is_file():
        out.unlink(missing_ok=True)
        raise RuntimeError("Could not build the YouTube slideshow: " + proc.stderr[-200:])
    return out


def _upload(h, url: str, data: bytes) -> str:
    """Sends the video. When the line breaks, YouTube is asked how much arrived and the rest follows, so there is never a second copy."""
    done, size = 0, len(data)
    for n in range(5):
        try:
            head = {"Content-Type": "video/mp4", **({"Content-Range": f"bytes {done}-{size - 1}/{size}"} if done else {})}
            r = h.put(url, content=data[done:], headers=head)
            if r.status_code != 308:
                return check(r).json()["id"]
        except (Busy, httpx.TransportError):
            if n == 4:
                raise
        time.sleep(3 * (n + 1))
        r = again(lambda: h.put(url, headers={"Content-Range": f"bytes */{size}"}))
        if r.status_code in (200, 201):
            return r.json()["id"]
        if r.status_code != 308:
            check(r)
        got = re.search(r"-(\d+)$", r.headers.get("Range", ""))
        done = int(got.group(1)) + 1 if got else 0
    raise Busy("The line to YouTube broke several times.")


def post_youtube(p: Post):
    slideshow = False
    if p.video:
        path = p.video[1]
    elif p.images:
        path, slideshow = make_slideshow(p.images), True  # YouTube takes videos only, so images become a Short
    else:
        raise Skip("YouTube needs a video or images. This post has neither.")
    clean = lambda s: re.sub(r"[<>]", "", s or "")
    title = clean(p.job.get("seo_title") or p.caption("youtube"))[:100] or "New video"
    desc = clean(p.caption("youtube"))[:4900]
    if (slideshow or p.job.get("post_format") == "short") and "#shorts" not in desc.lower():
        desc = (desc + " #Shorts")[:4990]
    meta = {
        "snippet": {"title": title, "description": desc,
                    "tags": [t.lstrip("#") for t in (p.job.get("hashtags") or [])][:15], "categoryId": "22"},
        "status": {"privacyStatus": env("YOUTUBE_PRIVACY", "public"), "selfDeclaredMadeForKids": False},
    }
    size = path.stat().st_size
    with httpx.Client(timeout=TIMEOUT) as h:
        start = again(lambda: check(h.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            json=meta, headers={"Authorization": f"Bearer {p.token}", "X-Upload-Content-Type": "video/mp4",
                                "X-Upload-Content-Length": str(size)})))
        vid = _upload(h, start.headers["Location"], path.read_bytes())
    return (vid, "Posted as a slideshow Short made from the images.") if slideshow else vid


# ---------------- LinkedIn (personal profile) ----------------
_LI_RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")


def linkedin_text(s: str) -> str:
    """LinkedIn's "little text" format: reserved characters ( ) [ ] { } < > @ | ~ _ * \\ # must be escaped with \\,
    or LinkedIn cuts or garbles the post. Hashtags stay as plain #Word, which LinkedIn shows as clickable hashtags
    (underscores are removed from hashtags, because _ is a reserved character)."""
    out, last = [], 0
    for m in re.finditer(r"#(\w+)", s):
        out.append(_LI_RESERVED.sub(r"\\\1", s[last:m.start()]))
        out.append("#" + m.group(1).replace("_", ""))
        last = m.end()
    out.append(_LI_RESERVED.sub(r"\\\1", s[last:]))
    return "".join(out)[:3000]


def post_linkedin(p: Post) -> str:
    # a personal profile stores the person id; a Company Page stores its full urn:li:organization:… id
    owner = p.account_id if p.account_id.startswith("urn:li:") else f"urn:li:person:{p.account_id}"
    hdr = {"Authorization": f"Bearer {p.token}", "LinkedIn-Version": env("LINKEDIN_VERSION", "202611"),
           "X-Restli-Protocol-Version": "2.0.0"}
    api = "https://api.linkedin.com/rest"
    with httpx.Client(timeout=TIMEOUT) as h:
        def ready(kind: str, urn: str):
            _wait(lambda: check(h.get(f"{api}/{kind}/{quote(urn, safe='')}", headers=hdr)).json().get("status"),
                  {"AVAILABLE"}, {"PROCESSING_FAILED"}, f"LinkedIn {kind[:-1]}", seconds=300, every=5)

        content = None
        if p.video:
            data = p.video[1].read_bytes()
            v = check(h.post(f"{api}/videos?action=initializeUpload", headers=hdr, json={"initializeUploadRequest": {
                "owner": owner, "fileSizeBytes": len(data), "uploadCaptions": False, "uploadThumbnail": False}})).json()["value"]
            etags = []
            for part in v["uploadInstructions"]:
                r = again(lambda: check(h.put(part["uploadUrl"], content=data[part["firstByte"]:part["lastByte"] + 1],
                                              headers={"Content-Type": "application/octet-stream"})))
                etags.append(r.headers.get("etag", "").strip('"'))
            check(h.post(f"{api}/videos?action=finalizeUpload", headers=hdr, json={"finalizeUploadRequest": {
                "video": v["video"], "uploadToken": v.get("uploadToken", ""), "uploadedPartIds": etags}}))
            ready("videos", v["video"])
            content = {"media": {"id": v["video"], "title": (p.job.get("seo_title") or "")[:200]}}
        elif p.images:
            urns = []
            for _, path in p.images[:20]:
                i = again(lambda: check(h.post(f"{api}/images?action=initializeUpload", headers=hdr,
                                               json={"initializeUploadRequest": {"owner": owner}}))).json()["value"]
                again(lambda: check(h.put(i["uploadUrl"], content=path.read_bytes(), headers={"Authorization": f"Bearer {p.token}"})))
                urns.append(i["image"])
            for u in urns:
                ready("images", u)
            content = ({"media": {"id": urns[0]}} if len(urns) == 1
                       else {"multiImage": {"images": [{"id": u} for u in urns]}})

        body = {"author": owner, "commentary": linkedin_text(p.caption("linkedin")), "visibility": "PUBLIC",
                "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
                "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
        if content:
            body["content"] = content
        r = check(h.post(f"{api}/posts", headers=hdr, json=body))
        return r.headers.get("x-restli-id", "") or "posted"


# ---------------- X (Twitter) ----------------
def post_x(p: Post) -> str:
    text = p.caption("x")
    if len(text) > 280:
        text = text[:279].rstrip() + "…"
    auth = {"Authorization": f"Bearer {p.token}"}
    api = "https://api.x.com/2"
    with httpx.Client(timeout=TIMEOUT) as h:
        media_ids = []
        if p.video:
            data = p.video[1].read_bytes()
            mid = check(h.post(f"{api}/media/upload/initialize", headers=auth, json={
                "media_type": "video/mp4", "total_bytes": len(data), "media_category": "tweet_video"})).json()["data"]["id"]
            step = 4 * 1024 * 1024
            for n, i in enumerate(range(0, len(data), step)):
                again(lambda: check(h.post(f"{api}/media/upload/{mid}/append", headers=auth, data={"segment_index": str(n)},
                                           files={"media": ("chunk", data[i:i + step], "application/octet-stream")})))
            fin = check(h.post(f"{api}/media/upload/{mid}/finalize", headers=auth)).json().get("data", {})
            if fin.get("processing_info"):
                _wait(lambda: (check(h.get(f"{api}/media/upload", headers=auth,
                                           params={"command": "STATUS", "media_id": mid})).json()
                               .get("data", {}).get("processing_info", {}).get("state")),
                      {"succeeded"}, {"failed"}, "X video", seconds=300, every=3)
            media_ids.append(mid)
        else:
            for _, path in p.images[:4]:
                r = check(h.post(f"{api}/media/upload", headers=auth, data={"media_category": "tweet_image"},
                                 files={"media": (path.name, path.read_bytes(), _mime(path))})).json()
                media_ids.append(r["data"]["id"])
        body = {"text": text}
        if media_ids:
            body["media"] = {"media_ids": media_ids}
        return check(h.post(f"{api}/tweets", headers=auth, json=body)).json()["data"]["id"]


ADAPTERS = {"facebook": post_facebook, "instagram": post_instagram, "youtube": post_youtube,
            "linkedin": post_linkedin, "x": post_x}
