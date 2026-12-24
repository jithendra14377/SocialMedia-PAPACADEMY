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


-- What was learned by looking at the famous posts: the comparison for one post (study), and the general lessons that every
-- new post of the same content type uses (viral_lessons). Lessons are techniques only, no words or names from the posts.
ALTER TABLE viral_research ADD COLUMN IF NOT EXISTS study JSONB NOT NULL DEFAULT '{}';
-- "Make in this style": how one famous post is made, for each viral idea (viral_style.py)
ALTER TABLE viral_research ADD COLUMN IF NOT EXISTS styles JSONB NOT NULL DEFAULT '{}';
CREATE TABLE IF NOT EXISTS viral_lessons (
    id           BIGSERIAL PRIMARY KEY,
    content_type VARCHAR(30) NOT NULL,          -- a key from content_types.py
    area         VARCHAR(10) NOT NULL,          -- text, picture, video or sound
    lesson       TEXT NOT NULL,
    views        BIGINT NOT NULL DEFAULT 0,     -- of the posts it was learned from
    job_id       BIGINT REFERENCES content_jobs(id) ON DELETE SET NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS viral_lessons_type_idx ON viral_lessons (content_type, created_at DESC);
