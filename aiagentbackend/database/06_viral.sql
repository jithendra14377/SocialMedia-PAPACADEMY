-- 06_viral.sql - Viral Content tab and SEO keywords. Safe to run again (python setup_db.py runs it).

-- SEO keywords written by the content agent (shown with the title, description and hashtags)
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS keywords TEXT[] NOT NULL DEFAULT '{}';

-- The Viral Content agent's top 10 for one post, so reopening the tab costs no API quota
CREATE TABLE IF NOT EXISTS viral_research (
    job_id     BIGINT PRIMARY KEY REFERENCES content_jobs(id) ON DELETE CASCADE,
    owner_id   BIGINT NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    status     VARCHAR(10) NOT NULL DEFAULT 'running' CHECK (status IN ('running','ready','failed')),
    topic      TEXT,
    queries    JSONB,
    ideas      JSONB NOT NULL DEFAULT '[]',
    notes      JSONB NOT NULL DEFAULT '{}',
    chosen     JSONB NOT NULL DEFAULT '[]',
    error      TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS viral_research_owner_idx ON viral_research (owner_id);

