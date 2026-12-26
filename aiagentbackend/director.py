"""Turns a script into an edited video, the way a video editor works:

  1. the agent writes the script as scenes: what we see, the words on screen, the spoken words
  2. every scene gets its own length, so the picture changes together with the voice
  3. every scene is filmed straight from its words. Only with the user's own product photo a clip starts from a picture
  4. every scene becomes its own AI clip (models that cut between shots themselves get the whole script in one request)
  5. clip_check.py looks at each clip: one still picture with a slow zoom is filmed again
  6. ffmpeg edits it: cut to length, hard cuts, words on screen, fade-out. When a model made one long shot out of several scenes,
     the edit cuts it into those scenes itself, each with another view

The voice-over and the music are mixed afterwards in media.add_audio.
"""
import math
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import clear_look
import clip_check
import media
import real_look
import run_control

CROSS = 0.3                     # seconds of cross-fade between two scenes
MIN_SCENE = 2.0                 # a shorter scene cannot be understood
AGAIN = 170                     # seconds that must be left to film a clip a second time
MOVE = "People and things really move in every shot: somebody does something from the first moment to the last. Not a still picture, not only a camera move. "
VIEWS = ((1.0, 0.5, 0.5), (1.38, 0.5, 0.36), (1.15, 0.42, 0.5), (1.5, 0.56, 0.6))       # zoom and place of the picture part, for cuts made here
WORDS_PER_SECOND = 2.1          # calm speaking speed in English and Hindi
LONG_WORDS = {"te": 1.5, "ta": 1.5, "kn": 1.5}     # these languages have longer words


PACE = 2.8                      # seconds for one scene when nothing else is known
MOST_SCENES = 12


def scene_count(seconds: float, every: float = 0) -> int:
    """How many scenes a video of this length gets: 10 s = 4, 15 s = 5, 20 s = 7, 30 s = 11, from 34 s on 12.
    every: the pace of the content type or of a famous post (seconds between two cuts). It only makes the cuts a little faster or
    slower: also when the famous post is one person who talks without a cut, our video stays an edited story of at least 3 scenes."""
    low = 1 if seconds < 4 else 2 if seconds < 7 else 3
    return max(low, min(MOST_SCENES, round(seconds / max(MIN_SCENE, min(3.8, every or PACE)))))


def max_words(seconds: float, lang: str = "") -> int:
    return max(5, int((seconds - 0.8) * LONG_WORDS.get(lang, WORDS_PER_SECOND)))


def clean_scenes(raw, shots, look="") -> list[dict]:
    """The agent's scenes in one form. Falls back to the plain shot descriptions."""
    out = []
    for s in raw or []:
        if isinstance(s, dict) and str(s.get("shot") or "").strip():
            out.append({k: " ".join(str(s.get(k) or "").split()) for k in ("shot", "text", "say", "find")})
    if not out:
        out = [{"shot": s, "text": "", "say": "", "find": ""} for s in shots]
    if not real_look.DRAWN.get():
        for s in out:
            s["shot"] = real_look.clean(s["shot"])
        look = real_look.clean(str(look or ""))
    look = " ".join(str(look or "").split())[:300]
    for s in out:
        s["shot"] = (s["shot"][:900] + (f" Same in every scene: {look}" if look else "")).strip()
        s["text"] = s["text"][:60]
    return out


def scene_lengths(scenes: list[dict], seconds: float) -> list[float]:
    """Half of the time is shared equally, half follows the number of spoken words. Adds up to exactly `seconds`."""
    n = len(scenes)
    words = [len(s["say"].split()) for s in scenes]
    total = sum(words)
    share = [0.5 / n + 0.5 * (w / total if total else 1 / n) for w in words]
    low = min(MIN_SCENE, seconds / n)
    spare = seconds - low * n
    lens = [round(low + spare * x, 2) for x in share]
    lens[-1] = round(seconds - sum(lens[:-1]), 2)
    return lens


# ---------------- the clips ----------------
def _groups(lens, longest):
    """For models that make several scenes in one request: consecutive scenes that fit into one clip."""
    if sum(lens) <= longest:              # one clip needs no cross-fade
        return [list(range(len(lens)))]
    out, now = [], []
    for i, x in enumerate(lens):
        if now and sum(lens[j] for j in now) + x + CROSS > longest:
            out.append(now)
            now = []
        now.append(i)
    return out + [now]


def _split(lens, parts, longest):
    """The scenes in order, in about equally long parts, each short enough for one clip."""
    total = sum(lens)
    for k in range(min(parts, len(lens)), len(lens) + 1):
        out, t = [[] for _ in range(k)], 0.0
        for i, x in enumerate(lens):
            out[min(k - 1, int((t + x / 2) / (total / k)))].append(i)
            t += x
        out = [g for g in out if g]
        if all(sum(lens[i] for i in g) + CROSS <= longest for g in out):
            return out
    return [[i] for i in range(len(lens))]


def _script(scenes, lens, ids):
    """[0-3s] ... [3-6s] ...  The video models read these times and cut between the shots themselves."""
    t, lines = 0.0, []
    for i in ids:
        lines.append(f"[{t:.0f}-{t + lens[i]:.0f}s] {scenes[i]['shot']}")
        t += lens[i]
    return (("" if real_look.DRAWN.get() else "Real live-action footage. ") + f"An edited video of {len(ids)} different shots with a hard cut at every new time. Each shot has its own "
            "place in the scene, camera position and action. Never one long take, never a zoom over a still picture. " + "\n".join(lines))


def make_clips(m, make, scenes, lens, aspect, folder, refs=(), extra="", log=print):
    """[(file, length)] in story order. One scene that fails twice is left out, as long as most of the story is there."""
    # The time of a service grows with the length and the number of its clips, so the script is cut into few parts that are filmed side by side
    total = sum(lens)
    if m["provider"] == "huggingface" and m.get("multi") and total >= 9:
        groups = _split(lens, 2, m["clip"])
    elif m.get("multi"):
        groups = _groups(lens, m["clip"])
    elif m["provider"] == "agnes":                       # its free line starts about one clip a minute
        groups = _split(lens, 2 if total <= 15 else 3 if total <= 30 else 4, m["clip"])
    else:
        groups = [[i] for i in range(len(scenes))]
    jobs = [(_script(scenes, lens, g) if len(g) > 1 else scenes[g[0]]["shot"], sum(lens[i] for i in g), scenes[g[0]]["shot"], g) for g in groups]
    first = media.opening(m, jobs[0][2], aspect, refs)        # "" unless the user attached a photo of the product

    def one(k):
        prompt, length, shot, ids = jobs[k]
        still = first if k == 0 or not first else media.opening(m, shot, aspect, refs, before=first)
        error, kept = None, None
        again = m["provider"] != "ltx"           # its free time a day is short, so a finished clip is kept
        for attempt in range(2):
            try:
                log(f"[director] {m['id']} scene {k + 1} of {len(jobs)}: {shot[:70]}")
                raw = make(m, prompt + extra, length + CROSS, aspect, still)
                if not raw or len(raw) < 5000:
                    raise media.MediaError("the clip came back empty")
                path = folder / f"scene_{k + 1}{'' if attempt == 0 else '_again'}.mp4"
                path.write_bytes(raw)
                if again and attempt == 0 and run_control.left() > AGAIN and clip_check.only_zooms(path):
                    media.note(f"{m['id']} scene {k + 1}: only a zoom over one picture, filmed again")
                    kept, still, prompt = (path, length, ids), "", MOVE + prompt
                    continue
                bad = clear_look.video_flaws(path) if again and attempt == 0 and run_control.left() > AGAIN else []
                if bad:
                    media.note(f"{m['id']} scene {k + 1}: {', '.join(bad)}, filmed again")
                    kept, prompt = (path, length, ids), prompt + " " + clear_look.hint(bad)
                    continue
                return path, length, ids
            except media.KeyProblem:
                if kept:
                    return kept
                raise
            except media.TooSlow as e:
                return kept or e
            except Exception as e:
                error, still = e, ""        # the second try uses the words only
                print(f"[director] scene {k + 1}, try {attempt + 1}: {str(e)[:200]}")
        return kept or error

    at_once = max(1, min(len(jobs), 3))
    with ThreadPoolExecutor(max_workers=at_once) as pool:
        got = list(pool.map(run_control.carry(one), range(len(jobs))))
    good = [g for g in got if isinstance(g, tuple)]
    if len(good) < math.ceil(len(jobs) * 0.5):
        raise next(g for g in got if not isinstance(g, tuple))
    # a part that did not arrive is told with another view of the part before it, so the story and the length stay whole
    return [g if isinstance(g, tuple) else (min(good, key=lambda x: abs(x[2][0] - jobs[k][3][0]))[0], jobs[k][1], jobs[k][3]) for k, g in enumerate(got)]


# ---------------- the words on screen ----------------
def _time(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_captions(lines, W, H, path):
    """An .ass subtitle file: [(start, end, words)]. Its renderer also joins Telugu, Hindi and other Indian letters correctly."""
    font = media.env("CAPTION_FONT") or ("Nirmala UI" if os.name == "nt" else "Noto Sans")
    size = int(min(W, H) * 0.078)
    low = int(H * (0.20 if H > W else 0.09))              # above the buttons of Instagram and YouTube on a tall video
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Main,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00201010,&H80000000,-1,0,0,0,100,100,0,0,1,{max(2, size // 16)},{max(1, size // 24)},"
            f"2,{int(W * 0.08)},{int(W * 0.08)},{low},1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    body = ""
    for a, b, words in lines:
        words = re.sub(r"[{}\\\r\n]", " ", words).strip()
        if words:
            body += f"Dialogue: 0,{_time(a)},{_time(b)},Main,,0,0,0,,{{\\fad(180,140)\\fscx88\\fscy88\\t(0,180,\\fscx100\\fscy100)}}{words}\n"
    if not body:
        return False
    path.write_text(head + body, encoding="utf-8")
    return True


def can_caption() -> bool:
    try:
        p = subprocess.run([media.ffmpeg_path(), "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30)
        return bool(re.search(r"\sass\s", p.stdout))
    except Exception:
        return False


# ---------------- the edit ----------------
def _pieces(clips, lens):
    """[(file, length, [scene], start in the file, seconds of the file, view)]. A clip that shows several scenes in one long take is cut here."""
    out, used = [], {}
    for path, length, ids in clips:
        have, again = media.clip_seconds(path), used.get(path, 0)
        used[path] = again + 1
        if len(ids) > 1 and not clip_check.cuts(path):
            total, at = sum(lens[i] for i in ids), 0.0
            for k, i in enumerate(ids):
                part = have * lens[i] / total
                out.append((path, length * lens[i] / total, [i], at, part, VIEWS[(k + again) % len(VIEWS)]))
                at += part
        else:
            out.append((path, length, ids, 0.0, have, VIEWS[again % len(VIEWS)]))
    return out


def edit(clips, scenes, lens, seconds, aspect, out, captions=True, own_sound=True):
    """Joins the clips into one video of exactly `seconds` seconds."""
    W, H = media.VIDEO_SIZE.get(aspect, (1080, 1080))
    clips, out = _pieces(clips, lens), out.resolve()
    n = len(clips)
    scale = seconds / sum(c[1] for c in clips)             # more than 1 only when a scene was left out
    takes = [c[1] * scale for c in clips]
    cross = min(CROSS if real_look.DRAWN.get() else 0.1, min(takes) / 3) if n > 1 else 0       # filmed reels cut hard
    cmd, parts, light = [media.ffmpeg_path(), "-y", "-hide_banner"], [], {}
    for i, (path, _, _, start, have, (zoom, x, y)) in enumerate(clips):
        cmd += [*(["-ss", f"{start:.3f}"] if start else []), "-i", str(path.resolve())]
        need = takes[i] + (cross if i < n - 1 else 0)
        # a clip that is a little too short is slowed down a little; the last picture is held only for what is still missing
        slow = min(1.35, max(1.0, need / max(0.1, have)))
        closer = "" if zoom == 1 else f"scale={round(W * zoom / 2) * 2}:{round(H * zoom / 2) * 2},crop={W}:{H}:(iw-ow)*{x}:(ih-oh)*{y},"
        if path not in light:
            light[path] = clear_look.video_filter(path)
        parts.append(f"[{i}:v]setpts={slow:.4f}*(PTS-STARTPTS),scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},{closer}{light[path]}{media.SHARPER},fps=25,"
                     f"setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=30,"
                     f"trim=0:{need:.3f},setpts=PTS-STARTPTS,settb=AVTB[v{i}]")
        sound = f"[{i}:a]atempo={1 / slow:.4f},aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,apad," if own_sound and media.has_sound(path) \
            else "anullsrc=channel_layout=stereo:sample_rate=44100,"
        parts.append(f"{sound}atrim=0:{need:.3f},asetpts=PTS-STARTPTS[a{i}]")
    v, a, at = "v0", "a0", 0.0
    for i in range(1, n):
        at += takes[i - 1]
        parts.append(f"[{v}][v{i}]xfade=transition=fade:duration={cross:.3f}:offset={at:.3f}[x{i}]")
        parts.append(f"[{a}][a{i}]acrossfade=d={cross:.3f}[y{i}]")
        v, a = f"x{i}", f"y{i}"
    last = f"fade=t=out:st={max(0, seconds - 0.4):.2f}:d=0.4"
    ass = out.parent / "_captions.ass"
    if captions:
        lines, t = [], 0.0
        at_scale = [x * scale for x in lens]
        for _, _, ids, *_ in clips:
            for i in ids:
                lines.append((t + 0.25, min(seconds - 0.15, t + at_scale[i] - 0.1), scenes[i]["text"]))
                t += at_scale[i]
        if write_captions(lines, W, H, ass) and can_caption():
            last = f"ass={ass.name}," + last                 # the name only: ffmpeg runs in that folder, so a Windows path cannot break it
    parts.append(f"[{v}]{last}[vo]")
    try:
        media._run(cmd + ["-filter_complex", ";".join(parts), "-map", "[vo]", "-map", f"[{a}]", "-t", f"{seconds:.2f}", "-c:v", "libx264",
                          "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
                          str(out)], timeout=900, cwd=str(out.parent))
    finally:
        ass.unlink(missing_ok=True)
    return media.clip_seconds(out)
