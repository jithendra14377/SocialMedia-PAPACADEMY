"""Every picture and video lives in the database (table media_files). The storage folder is only a working copy.

  keep(pool)        puts every new or changed file of the storage folder into the database (worker.py calls it after each post and every minute)
  here(path)        the file, ready to open: when the working copy is gone it is written again from the database. None = it is in neither place
  exists(path)      the same question without reading the file
  tidy(pool)        removes working copies older than MEDIA_KEEP_DAYS (default 7) that are safe in the database, so the disk does not fill up
  start_fresh(...)  the Super Admin deletes every post, picture and video; the next post is POST-100001 again

Why both: ffmpeg and the social platforms need a real file, and a web page opens a file faster than a database row. The database is the original:
one database backup (pg_dump) holds the texts and the media together, and a second server only needs the database.
"""
import hashlib
import mimetypes
import os
import shutil
import threading
import time
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent / "storage"
LARGEST = 200 * 1024 * 1024            # one file; PostgreSQL itself allows 1 GB
KINDS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".webm", ".pdf", ".txt", ".docx"}
SQL = """
CREATE TABLE IF NOT EXISTS media_files (
    path       TEXT        PRIMARY KEY,                    -- the same path as assets.storage_path, e.g. job_12/video_1.mp4
    job_id     BIGINT      REFERENCES content_jobs(id) ON DELETE CASCADE,   -- NULL = a profile photo or the logo
    mime       VARCHAR(80) NOT NULL,
    bytes      BIGINT      NOT NULL,
    sha256     CHAR(64)    NOT NULL,
    data       BYTEA       NOT NULL,                       -- the picture or video itself
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE media_files ALTER COLUMN data SET STORAGE EXTERNAL;   -- pictures and videos are compressed already
CREATE INDEX IF NOT EXISTS media_files_job_idx ON media_files (job_id);
"""
POOL = None
_busy = threading.Lock()
_seen: dict[str, tuple] = {}           # path -> (size, time of change) that is already in the database


def install(pool) -> None:
    """Runs at every start, so an update needs no extra step (the same lines are in database/09_media.sql)."""
    global POOL
    POOL = pool
    with pool.connection() as conn:
        if not conn.execute("SELECT to_regclass('public.media_files') IS NOT NULL AS ok").fetchone()["ok"]:
            conn.execute(SQL)


def _rel(path) -> str | None:
    p = Path(path).resolve()
    return p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) and p != ROOT else None


def _job_of(rel: str) -> int | None:
    folder = next((x for x in rel.split("/") if x.startswith("job_")), "")
    return int(folder[4:]) if folder[4:].isdigit() else None


def _wanted():
    for top in list(ROOT.glob("job_*")) + [ROOT / "uploads", ROOT / "avatars", ROOT / "brand"]:
        for f in top.rglob("*") if top.is_dir() else []:
            rel = f.relative_to(ROOT).as_posix()
            if f.suffix.lower() in KINDS and "/clips_" not in rel and not f.name.startswith("_") and f.is_file():
                yield rel, f


def save(conn, rel: str, f: Path) -> None:
    data = f.read_bytes()
    conn.execute("INSERT INTO media_files (path, job_id, mime, bytes, sha256, data) VALUES (%s,%s,%s,%s,%s,%s) "
                 "ON CONFLICT (path) DO UPDATE SET mime=EXCLUDED.mime, bytes=EXCLUDED.bytes, sha256=EXCLUDED.sha256, data=EXCLUDED.data, updated_at=NOW()",
                 (rel, _job_of(rel), mimetypes.guess_type(f.name)[0] or "application/octet-stream", len(data), hashlib.sha256(data).hexdigest(), data))


def keep(pool=None) -> int:
    """How many files were put into the database. Files of a post that is still being made wait until it is ready."""
    pool = pool or POOL
    if not _busy.acquire(blocking=False):
        return 0
    n = 0
    try:
        files = [(rel, f) for rel, f in _wanted()]
        if not files:
            return 0
        with pool.connection() as conn:
            stored = {r["path"]: r["bytes"] for r in conn.execute("SELECT path, bytes FROM media_files").fetchall()} if any(r not in _seen for r, _ in files) else {}
            jobs = {r["id"]: r["busy"] for r in conn.execute("SELECT id, (gen_state='running') IS TRUE AS busy FROM content_jobs WHERE id = ANY(%s)",
                                                             (list({j for j in (_job_of(r) for r, _ in files) if j}),)).fetchall()}
        for rel, f in files:
            job = _job_of(rel)
            if job and jobs.get(job, True):              # being made right now, or the post was deleted
                continue
            try:
                st = f.stat()
                mark = (st.st_size, st.st_mtime_ns)
                if _seen.get(rel) == mark or not 0 < st.st_size <= LARGEST:
                    continue
                if rel not in _seen and stored.get(rel) == st.st_size and time.time() - st.st_mtime > 3600:    # after a restart: it was stored before
                    _seen[rel] = mark
                    continue
                with pool.connection() as conn:
                    save(conn, rel, f)
                _seen[rel] = mark
                n += 1
            except (OSError, psycopg.errors.ForeignKeyViolation) as e:
                print(f"[storage] {rel} is not in the database yet: {type(e).__name__}")
    finally:
        _busy.release()
    return n


def here(path) -> Path | None:
    f = Path(path).resolve()
    rel = _rel(f)
    if not rel:
        return None
    if f.is_file():
        return f
    if POOL is None:
        return None
    with POOL.connection() as conn:
        row = conn.execute("SELECT data FROM media_files WHERE path=%s", (rel,)).fetchone()
    if not row:
        return None
    f.parent.mkdir(parents=True, exist_ok=True)
    part = f.with_name(f"_{threading.get_ident()}_{f.name}")
    part.write_bytes(row["data"])
    os.replace(part, f)                                  # nobody ever sees half a file
    st = f.stat()
    _seen[rel] = (st.st_size, st.st_mtime_ns)
    return f


def folder(path) -> Path:
    """All files of one folder (the user's attachments of a post) are on the disk afterwards."""
    rel = _rel(path)
    if rel and POOL is not None:
        with POOL.connection() as conn:
            rows = conn.execute("SELECT path FROM media_files WHERE starts_with(path, %s)", (rel + "/",)).fetchall()
        for r in rows:
            here(ROOT / r["path"])
    return Path(path)


def forget(conn, start: str) -> None:
    """A photo or logo was replaced, or its account was deleted."""
    conn.execute("DELETE FROM media_files WHERE job_id IS NULL AND starts_with(path, %s)", (start,))
    for rel in [r for r in _seen if r.startswith(start)]:
        _seen.pop(rel, None)


def sizes(conn, paths) -> dict:
    return {r["path"]: r["bytes"] for r in conn.execute("SELECT path, bytes FROM media_files WHERE path = ANY(%s)", (list(paths),)).fetchall()}


def missing(paths) -> set:
    """Which of these storage paths are neither on the disk nor in the database."""
    gone = [p for p in dict.fromkeys(paths) if not (_rel(ROOT / p) and (ROOT / p).is_file())]
    if not gone or POOL is None:
        return set(gone)
    with POOL.connection() as conn:
        have = {r["path"] for r in conn.execute("SELECT path FROM media_files WHERE path = ANY(%s)", (gone,)).fetchall()}
    return set(gone) - have


def exists(path) -> bool:
    rel = _rel(path)
    return bool(rel) and not missing([rel])


def tidy(pool=None) -> int:
    """Removes old working copies that are in the database with the same content size."""
    days = float(os.environ.get("MEDIA_KEEP_DAYS", "").strip() or 7)
    if days < 0:
        return 0
    old = [(rel, f) for rel, f in _wanted() if rel.startswith("job_") and f.stat().st_mtime < time.time() - days * 86400]
    if not old:
        return 0
    with (pool or POOL).connection() as conn:
        stored = {r["path"]: r["bytes"] for r in conn.execute("SELECT path, bytes FROM media_files WHERE path = ANY(%s)", ([r for r, _ in old],)).fetchall()}
    n = 0
    for rel, f in old:
        try:
            if stored.get(rel) == f.stat().st_size:
                f.unlink()
                n += 1
                if not any(f.parent.iterdir()):
                    f.parent.rmdir()
        except OSError:
            pass
    return n


def totals(conn) -> dict:
    r = conn.execute("SELECT COUNT(*) AS files, COALESCE(SUM(bytes),0)::bigint AS bytes, COUNT(*) FILTER (WHERE mime LIKE 'video/%%') AS videos, "
                     "COUNT(*) FILTER (WHERE mime LIKE 'image/%%' AND job_id IS NOT NULL) AS images FROM media_files", ()).fetchone()
    return dict(r)


def start_fresh(conn) -> dict:
    """Deletes every post with its pictures, videos, results and used credits. Accounts, businesses, plans, connections, templates and settings stay.
    The caller checks who asks, and writes the audit line. Files are removed afterwards with clear_files()."""
    conn.execute("LOCK TABLE content_jobs IN ACCESS EXCLUSIVE MODE")
    if conn.execute("SELECT 1 FROM content_jobs WHERE status='publishing' OR gen_state='running' OR pub_state='running' LIMIT 1").fetchone():
        raise RuntimeError("A post is being made or posted right now. Wait until it is ready, or cancel it, then try again.")
    n = conn.execute("SELECT (SELECT COUNT(*) FROM content_jobs) AS posts, (SELECT COUNT(*) FROM assets WHERE kind='image') AS images, "
                     "(SELECT COUNT(*) FROM assets WHERE kind='video') AS videos").fetchone()
    conn.execute("DELETE FROM audit_log WHERE job_id IS NOT NULL OR action LIKE 'job\\_%%' OR action IN ('draft_ready','media_selected','reel_from_pictures')", ())
    for table in ("notifications", "viral_lessons"):
        conn.execute(f"DELETE FROM {table} WHERE job_id IS NOT NULL")
    conn.execute("DELETE FROM usage_ledger")
    conn.execute("DELETE FROM content_jobs")                                # steps, assets, media_files and results go with it
    conn.execute("SELECT setval(pg_get_serial_sequence('content_jobs','id'), 1, false)")
    return dict(n)


def clear_files() -> int:
    n = 0
    for folder in list(ROOT.glob("job_*")) + list((ROOT / "uploads").glob("job_*")) + [ROOT / "_check"]:
        if folder.is_dir():
            n += sum(1 for f in folder.rglob("*") if f.is_file())
            shutil.rmtree(folder, ignore_errors=True)
    for rel in [r for r in _seen if _job_of(r)]:
        _seen.pop(rel, None)
    return n
