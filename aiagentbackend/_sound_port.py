"""Background music + sound effects for SocialFlow / PAPACADEMY videos (19 Dec 2026).
Run from the aiagentbackend folder:  python sound_port.py
Changes media.py and agent.py (backups in _backup_sound/). Safe to run twice."""
import pathlib, shutil, sys
BACK = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
BK = BACK / "_backup_sound"
EDITS = []
def edit(path, old, new, done_marker):
    EDITS.append((path, old, new, done_marker))
MD = BACK / "media.py"
edit(MD, '''    if re.search(r"\\b(?:no|without|skip)\\s+(?:any\\s+)?(?:sounds?|audio|music|sfx|bgm)\\b|\\b(?:silent|mute|muted)\\b", t):
        sound = False''', '''    if re.search(r"\\b(?:no|without|skip)\\s+(?:any\\s+)?(?:sounds?(?!\\s*effects?)|audio)\\b|\\b(?:silent|mute|muted)\\b", t):
        sound = False''', "sounds?(?!")
edit(MD, '''    return {"images": images, "video": video, "seconds": seconds if video else 0, "aspect": aspect,
            "sound": bool(video and sound), "asked_images": asked_images, "asked_seconds": asked_seconds, "notes": notes}''',
     '''    # background music and sound effects can each be switched off in the prompt ("no music", "only sound effects")
    music = not re.search(r"\\b(?:no|without|skip)\\s+(?:any\\s+)?(?:background\\s+)?(?:music|bgm)\\b"
                          r"|\\bonly\\s+(?:the\\s+)?(?:sound\\s*effects?|sfx)\\b", t)
    effects = not re.search(r"\\b(?:no|without|skip)\\s+(?:any\\s+)?(?:sound\\s*effects?|sfx)\\b"
                            r"|\\bonly\\s+(?:the\\s+)?(?:background\\s+)?music\\b", t)
    sound = bool(video and sound and (music or effects))
    return {"images": images, "video": video, "seconds": seconds if video else 0, "aspect": aspect,
            "sound": sound, "music": sound and music, "effects": sound and effects,
            "asked_images": asked_images, "asked_seconds": asked_seconds, "notes": notes}''', '"music": sound and music')
edit(MD, '''def sound_ready():
    return bool(env("FREESOUND_API_KEY") or env("ELEVENLABS_API_KEY"))''', '''def sound_ready():
    return bool(env("FREESOUND_API_KEY") or env("ELEVENLABS_API_KEY") or music_library())


# ---------------- background music + sound effects ----------------
# Music: the owner's own licensed tracks in storage/music (Pixabay Music, Mixkit, bought tracks...), else Freesound (CC0).
# Effects: Freesound short sounds (CC0), else ElevenLabs AI sound effects. ffmpeg mixes both under the video:
# music quiet and looped with fades, effects louder near the start. Volumes: MUSIC_VOLUME, SFX_VOLUME in .env.
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg")


def _vol(name, default):
    try:
        return max(0.0, min(2.0, float(env(name, str(default)))))
    except ValueError:
        return default


def music_library():
    """Audio files in storage/music (or MUSIC_LIBRARY_DIR). Name files by mood, e.g. upbeat-corporate-01.mp3;
    a .txt with the same name holds the licence / credit line (shown in the progress list)."""
    d = Path(env("MUSIC_LIBRARY_DIR") or (Path(__file__).resolve().parent / "storage" / "music"))
    try:
        return sorted(p for p in d.iterdir() if p.suffix.lower() in AUDIO_EXT) if d.is_dir() else []
    except OSError:
        return []


def _words(s):
    return [w.lower() for w in re.findall(r"[a-zA-Z]+", s or "") if len(w) > 2]


def _from_library(words):
    files = music_library()
    if not files:
        return None
    want = set(_words(words)) - {"music", "background", "track", "song"}
    score = lambda p: len(want & set(re.findall(r"[a-z]+", p.stem.lower())))
    best = max(files, key=score)
    if score(best) == 0:
        if env("FREESOUND_API_KEY"):
            return None  # nothing matches the mood: let Freesound search for it
        best = files[sum(map(ord, words or "x")) % len(files)]
    note = best.with_suffix(".txt")
    credit = note.read_text(encoding="utf-8", errors="ignore").strip()[:120] if note.exists() else best.name
    return best.read_bytes(), f"music from your library: {credit}"


def _freesound(words, dmin, dmax):
    ws = _words(words)[:5] or ["ambience"]
    tries = [" ".join(ws), " ".join(ws[:2]), ws[0]]
    with httpx.Client(timeout=60, follow_redirects=True, headers=UA) as c:
        for q in dict.fromkeys(tries):
            r = c.get("https://freesound.org/apiv2/search/", params={
                "query": q, "token": env("FREESOUND_API_KEY"), "page_size": 8, "sort": "score",
                "filter": f'license:"Creative Commons 0" duration:[{dmin:g} TO {dmax:g}]',
                "fields": "id,name,username,duration,previews"})
            if r.status_code in (401, 403):
                raise MediaError("freesound HTTP 401 (FREESOUND_API_KEY wrong)")
            if r.status_code != 200:
                raise _http_error("freesound", r)
            for hit in r.json().get("results") or []:
                url = (hit.get("previews") or {}).get("preview-hq-mp3")
                if url:
                    return _download(url, limit=30 * 1024 * 1024), f"\\"{hit['name'][:40]}\\" by {hit['username']} (Freesound, CC0)"
    raise MediaError(f"freesound found nothing for '{tries[0]}'")


def _get_music(words, seconds):
    errors = []
    got = _from_library(words)
    if got:
        return got
    if env("FREESOUND_API_KEY"):
        q = words if "music" in words.lower() else f"{words} music"
        try:
            audio, credit = _freesound(q, max(5, min(seconds, 30) // 2), 600)
            return audio, "music " + credit
        except Exception as e:
            errors.append(str(e)[:150])
    raise MediaError("no background music found: " + (" | ".join(errors) or "add tracks to storage/music or FREESOUND_API_KEY"))


def _get_effect(words, description, seconds):
    errors = []
    order = ["freesound", "elevenlabs"]
    if env("SOUND_PROVIDER") == "elevenlabs":
        order.reverse()
    for name in order:
        try:
            if name == "freesound" and env("FREESOUND_API_KEY"):
                audio, credit = _freesound(words, 0.5, max(3, min(15, seconds)))
                return audio, "effect " + credit
            if name == "elevenlabs" and env("ELEVENLABS_API_KEY"):
                audio, _ = sound_elevenlabs(words, description or words, min(seconds, 10))
                return audio, "effect by ElevenLabs AI"
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
    raise MediaError("no sound effect found: " + (" | ".join(errors) or "add FREESOUND_API_KEY or ELEVENLABS_API_KEY"))


def _mix(video, music_file, effect_file, seconds):
    """Mixes music (looped, faded) and/or one effect under the video. The picture is not re-encoded."""
    cmd, parts, labels, n = [ffmpeg_path(), "-y", "-hide_banner", "-i", str(video)], [], [], 1
    fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"
    if music_file:
        cmd += ["-stream_loop", "-1", "-i", str(music_file)]
        fo = max(0.0, seconds - 1.5)
        parts.append(f"[{n}:a]{fmt},volume={_vol('MUSIC_VOLUME', 0.35)},afade=t=in:st=0:d=1,afade=t=out:st={fo:.2f}:d=1.5[m]")
        labels.append("[m]")
        n += 1
    if effect_file:
        cmd += ["-i", str(effect_file)]
        delay = int(float(env("SFX_DELAY_SECONDS", "0.4") or 0.4) * 1000)
        parts.append(f"[{n}:a]{fmt},volume={_vol('SFX_VOLUME', 1.0)},adelay={delay}|{delay},apad[s]")
        labels.append("[s]")
    if len(labels) == 2:
        parts.append("[m][s]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        parts.append(f"{labels[0]}anull[a]")
    out = video.with_name("_with_sound.mp4")
    _run(cmd + ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", str(out)], timeout=300)
    out.replace(video)


def add_audio(video, music, effects, description, seconds):
    """Background music and/or a sound effect under the video. music / effects = a few English words, or "" for none.
    Returns a credit note for the progress list. A part that fails is skipped; raises only if nothing could be added."""
    music_file = effect_file = None
    credits, errors = [], []
    try:
        if music:
            audio, credit = _get_music(music, seconds)
            music_file = video.with_name("_music.audio")
            music_file.write_bytes(audio)
            credits.append(credit)
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if effects:
            audio, credit = _get_effect(effects, description, seconds)
            effect_file = video.with_name("_effect.audio")
            effect_file.write_bytes(audio)
            credits.append(credit)
    except Exception as e:
        errors.append(str(e)[:200])
    try:
        if not (music_file or effect_file):
            raise MediaError(" | ".join(errors) or "no music or effect asked for")
        try:
            _mix(video, music_file, effect_file, seconds)
        except Exception as e:  # e.g. an old ffmpeg without amix normalize: keep just the music
            if not (music_file and effect_file):
                raise
            print(f"[media] mixing music + effect failed, keeping music only: {str(e)[:200]}")
            _mix(video, music_file, None, seconds)
            credits = credits[:1]
        return " · ".join(credits) + (f" (skipped: {'; '.join(errors)})" if errors else "")
    finally:
        for f in (music_file, effect_file):
            if f:
                f.unlink(missing_ok=True)''', "def add_audio(video, music, effects")

AG = BACK / "agent.py"
edit(AG, '''- keywords: 2 to 4 plain English words a sound library understands, the main sound first (for example "savanna wind birds", "cafe ambience chatter", "upbeat corporate music", "rain thunder").''',
     '''- music: 2 to 4 plain English words for the BACKGROUND MUSIC mood and style (for example "upbeat corporate", "calm acoustic guitar", "festive indian", "cinematic epic"). Leave empty when the MEDIA PLAN says no music.
- effects: 1 to 3 plain English words for ONE SOUND EFFECT that fits the main action (for example "coffee pouring", "car engine", "birds wind", "crowd cheering", "whoosh"). Leave empty when the MEDIA PLAN says no effects.
- keywords: the music words again (kept for older code).''', "- music: 2 to 4 plain English words")
edit(AG, '''                "sound": {"type": "object", "properties": {"keywords": {"type": "string"},
                                                            "description": {"type": "string"}}},''',
     '''                "sound": {"type": "object", "properties": {"music": {"type": "string"},
                                                            "effects": {"type": "string"},
                                                            "keywords": {"type": "string"},
                                                            "description": {"type": "string"}}},''', '"effects": {"type": "string"},')
edit(AG, '''                    sid = log_step(pool, job_id, "add_sound", {"keywords": kw[:100], "description": desc[:300]})
                    try:
                        credit = media.add_sound(path, kw, desc, length)''',
     '''                    music = (str(snd.get("music") or "").strip() or kw) if plan.get("music", True) else ""
                    effects = str(snd.get("effects") or "").strip() if plan.get("effects", True) else ""
                    sid = log_step(pool, job_id, "add_sound", {"music": music[:100], "effects": effects[:100],
                                                               "description": desc[:300]})
                    try:
                        credit = media.add_audio(path, music, effects, desc, length)''', "media.add_audio(path, music, effects")
edit(AG, '''                      f"- sound: {'yes, give create_media a sound object' if plan['sound'] else 'no'}")''',
     '''                      f"- sound: {sound_line(plan)}")''', "sound_line(plan)")
edit(AG, '''        media_plan = (f"MEDIA PLAN (decided by the system from the user's words, follow it exactly):\\n"''',
     '''        def sound_line(p):
            if not p["sound"]:
                return "no"
            want = [w for w, on in (("background music", p.get("music", True)), ("one sound effect", p.get("effects", True))) if on]
            skip = "" if len(want) == 2 else (" (no sound effect: leave effects empty)" if p.get("music", True)
                                             else " (no music: leave music empty)")
            return f"yes, give create_media a sound object with {' and '.join(want)}{skip}"

        media_plan = (f"MEDIA PLAN (decided by the system from the user's words, follow it exactly):\\n"''', "def sound_line(p):")



def main():
    texts, plan, crlf = {}, [], {}
    for path, old, new, marker in EDITS:
        if path not in texts:
            raw = path.read_bytes(); crlf[path] = b"\r\n" in raw
            texts[path] = raw.decode("utf-8").replace("\r\n", "\n")
        t = texts[path]
        if marker in t:
            plan.append((path, "already done")); continue
        if t.count(old) != 1:
            sys.exit(f"STOP (nothing was changed): {path.name}: expected the code once, found {t.count(old)} times:\n{old[:160]}")
        texts[path] = t.replace(old, new); plan.append((path, "changed"))
    BK.mkdir(exist_ok=True)
    for path in {p for p, w in plan if w == "changed"}:
        dest = BK / path.name
        if not dest.exists():
            shutil.copy2(path, dest)
        with open(path, "r+b") as f:
            f.write((texts[path].replace("\n", "\r\n") if crlf[path] else texts[path]).encode("utf-8")); f.truncate()
    (BACK / "storage" / "music").mkdir(parents=True, exist_ok=True)
    for path, what in plan:
        print(f"{what:13} {path.name}")


if __name__ == "__main__":
    main()
