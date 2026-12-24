-- =====================================================================================
-- 08_limits_queue_reports.sql  -  Parts A to G
--   content warnings and the frozen Content tab, picking the image to post, daily limits and credits,
--   the work queue (making and posting), scheduled posts, and the one-email-a-day summary.
-- Only adds what is missing, so running it again is safe. It never deletes users, posts or files.
-- =====================================================================================

-- ---------- Part A: content warnings are counted apart from the "add account" attempts ----------
ALTER TABLE users ADD COLUMN IF NOT EXISTS content_strikes   INT NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN IF NOT EXISTS content_frozen_at TIMESTAMPTZ;

-- ---------- Part C: what the user asked for, and the picture(s) the user picked ----------
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS media_options      JSONB;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS selected_asset_ids BIGINT[] NOT NULL DEFAULT '{}';

-- ---------- Part E: the work queue. Work waits in the database, so a restart loses nothing ----------
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS gen_state      VARCHAR(10);   -- queued | running | done | cancelled
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS gen_queued_at  TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS gen_started_at TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS gen_finished_at TIMESTAMPTZ;
ALTER TABLE job_steps    ADD COLUMN IF NOT EXISTS finished_at    TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS gen_attempts   INT NOT NULL DEFAULT 0;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS pub_state      VARCHAR(10);   -- queued | running
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS pub_after      TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS pub_attempts   INT NOT NULL DEFAULT 0;

-- ---------- Parts D and F: the one day a post belongs to in the reports (never changes once set) ----------
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS submitted_at     TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS decided_at       TIMESTAMPTZ;
ALTER TABLE content_jobs ADD COLUMN IF NOT EXISTS first_publish_at TIMESTAMPTZ;
ALTER TABLE platform_posts ADD COLUMN IF NOT EXISTS attempted_at   TIMESTAMPTZ;

UPDATE platform_posts SET attempted_at = COALESCE(posted_at, created_at) WHERE attempted_at IS NULL;
UPDATE content_jobs j SET first_publish_at = x.at
  FROM (SELECT job_id, MIN(attempted_at) AS at FROM platform_posts
        WHERE status IN ('posted','simulated','failed') GROUP BY job_id) x
 WHERE x.job_id = j.id AND j.first_publish_at IS NULL;
UPDATE content_jobs j SET submitted_at = x.at
  FROM (SELECT job_id, MAX(created_at) AS at FROM audit_log
        WHERE action IN ('job_submitted','job_resubmitted') GROUP BY job_id) x
 WHERE x.job_id = j.id AND j.submitted_at IS NULL;
UPDATE content_jobs SET decided_at = approved_at WHERE decided_at IS NULL AND approved_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS content_jobs_gen_idx   ON content_jobs (gen_queued_at) WHERE gen_state = 'queued';
CREATE INDEX IF NOT EXISTS content_jobs_pub_idx   ON content_jobs (pub_after)     WHERE pub_state = 'queued';
CREATE INDEX IF NOT EXISTS content_jobs_sched_idx ON content_jobs (scheduled_at)  WHERE status = 'approved' AND scheduled_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS content_jobs_first_pub ON content_jobs (first_publish_at);

-- ---------- Part E: every image, video, draft, sent post and published post is one line here ----------
CREATE TABLE IF NOT EXISTS usage_ledger (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    day        DATE        NOT NULL,                          -- the calendar day in India (REPORT_UTC_OFFSET)
    user_id    BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    admin_id   BIGINT      REFERENCES admins(adminid) ON DELETE SET NULL,
    job_id     BIGINT      REFERENCES content_jobs(id) ON DELETE SET NULL,
    kind       VARCHAR(10) NOT NULL CHECK (kind IN ('draft','image','video','submit','publish')),
    reserved   INT         NOT NULL DEFAULT 0,                -- held when the work starts
    used       INT,                                           -- what was really made (NULL = still working)
    cost_usd   NUMERIC(10,4) NOT NULL DEFAULT 0,
    note       TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS usage_ledger_day_user ON usage_ledger (day, user_id, kind);
CREATE UNIQUE INDEX IF NOT EXISTS usage_ledger_job_day ON usage_ledger (day, job_id, kind) WHERE kind IN ('submit','publish');

-- Different limits for one user or for one admin's whole team (the Super Admin sets them)
CREATE TABLE IF NOT EXISTS limit_overrides (
    scope      VARCHAR(10) NOT NULL CHECK (scope IN ('user','admin')),
    scope_id   BIGINT      NOT NULL,
    limits     JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (scope, scope_id)
);

-- ---------- Part G: one email per user per day ----------
CREATE TABLE IF NOT EXISTS user_digests (
    user_id    BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    day        DATE        NOT NULL,
    posts      INT         NOT NULL DEFAULT 0,
    status     VARCHAR(10) NOT NULL DEFAULT 'sending' CHECK (status IN ('sending','sent','failed')),
    attempts   INT         NOT NULL DEFAULT 0,
    error      TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, day)
);

-- ---------- Workflow and AI Agents layouts are kept after a restart ----------
CREATE TABLE IF NOT EXISTS saved_workflows (
    owner      BIGINT      NOT NULL,                          -- the id inside the app (see accounts.py)
    wid        VARCHAR(60) NOT NULL,
    data       JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (owner, wid)
);
