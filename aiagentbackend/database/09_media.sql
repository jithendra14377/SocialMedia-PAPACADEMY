-- 09_media.sql  -  every picture and video is stored in the database (media_store.py). Running it again is safe.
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

