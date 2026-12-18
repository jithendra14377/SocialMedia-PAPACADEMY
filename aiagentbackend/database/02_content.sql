-- =====================================================================================
-- 02_content.sql  -  businesses, social accounts, posts, publishing results,
--                    notifications and the audit log (who did what)
-- Needs 01_accounts.sql first. Safe to run again.
-- =====================================================================================

-- ---------- 1. A user's businesses (brands), e.g. "Sri Homes", "Amma's Kitchen" ----------
CREATE TABLE IF NOT EXISTS brands (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    name        VARCHAR(80) NOT NULL,
    category    VARCHAR(30) NOT NULL DEFAULT 'other',     -- a content type key: real_estate, food, education ...
    keywords    TEXT        NOT NULL DEFAULT '',
    is_default  BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS brands_user_name_uq ON brands (user_id, LOWER(name));

-- ---------- 2. Connected social accounts (tokens are encrypted, passwords are never stored) ----------
CREATE TABLE IF NOT EXISTS platform_connections (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      BIGINT       NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    platform     VARCHAR(20)  NOT NULL CHECK (platform IN ('instagram','facebook','youtube','linkedin','x','tiktok')),
    account_name VARCHAR(120) NOT NULL,
    mode         VARCHAR(10)  NOT NULL DEFAULT 'test' CHECK (mode IN ('test','live')),
    external_id  VARCHAR(120) NOT NULL,
    token_enc    TEXT,
    refresh_enc  TEXT,
    expires_at   TIMESTAMPTZ,
    brand_id     BIGINT REFERENCES brands(id) ON DELETE SET NULL,
    connected_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS platform_connections_account_uq ON platform_connections (user_id, platform, external_id);

CREATE TABLE IF NOT EXISTS oauth_states (                    -- one row while a "Connect" sign-in is in progress
    state      VARCHAR(80) PRIMARY KEY,
    user_id    BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    platform   VARCHAR(20) NOT NULL,
    verifier   VARCHAR(128),
    brand_id   BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------- 3. Posts made by the AI agent ----------
CREATE TABLE IF NOT EXISTS content_jobs (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id           BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    instruction        TEXT        NOT NULL,
    brief              TEXT        NOT NULL,
    user_prompt        TEXT,
    status             VARCHAR(20) NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','generating','pending_approval','approved','rejected','publishing',
                          'published','partly_failed','failed')),
    content_type       VARCHAR(30)  NOT NULL DEFAULT 'auto',
    post_format        VARCHAR(20),
    model_choice       VARCHAR(120) NOT NULL DEFAULT 'auto',
    image_model        VARCHAR(60)  NOT NULL DEFAULT 'auto',
    video_model        VARCHAR(60)  NOT NULL DEFAULT 'auto',
    seo_title          VARCHAR(200),
    description        TEXT,
    hashtags           TEXT[]      NOT NULL DEFAULT '{}',
    copy_by_platform   JSONB       NOT NULL DEFAULT '{}'::jsonb,
    brand_ids          BIGINT[]    NOT NULL DEFAULT '{}',
    brand_source       VARCHAR(10) NOT NULL DEFAULT 'auto',  -- auto | user | admin
    brand_reason       TEXT,
    template_id        BIGINT,                                -- FK added in 04_platform.sql
    approved_by        BIGINT REFERENCES users(userid) ON DELETE SET NULL,
    approved_by_admin  BIGINT REFERENCES admins(adminid) ON DELETE SET NULL,
    approved_at        TIMESTAMPTZ,
    rejection_reason   TEXT,
    admin_note         TEXT,
    scheduled_at       TIMESTAMPTZ,
    scheduled_platform VARCHAR(20),
    flagged            BOOLEAN     NOT NULL DEFAULT FALSE,
    flag_reason        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_jobs_owner  ON content_jobs (owner_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON content_jobs (status);
CREATE INDEX IF NOT EXISTS idx_jobs_scheduled ON content_jobs (scheduled_at) WHERE scheduled_at IS NOT NULL;

CREATE TABLE IF NOT EXISTS job_steps (                       -- each step the agent took for a post
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id     BIGINT      NOT NULL REFERENCES content_jobs(id) ON DELETE CASCADE,
    step_no    INT         NOT NULL,
    tool_name  VARCHAR(50) NOT NULL,
    input      JSONB,
    output     JSONB,
    status     VARCHAR(20) NOT NULL DEFAULT 'running' CHECK (status IN ('running','done','failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (job_id, step_no)
);

CREATE TABLE IF NOT EXISTS assets (                          -- images and videos of a post (files are in storage/)
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id       BIGINT      NOT NULL REFERENCES content_jobs(id) ON DELETE CASCADE,
    kind         VARCHAR(10) NOT NULL CHECK (kind IN ('image','video')),
    storage_path TEXT        NOT NULL,
    provider     VARCHAR(50),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_assets_job ON assets (job_id);

CREATE TABLE IF NOT EXISTS platform_posts (                  -- one result row per account a post went to
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id        BIGINT      NOT NULL REFERENCES content_jobs(id) ON DELETE CASCADE,
    platform      VARCHAR(20) NOT NULL CHECK (platform IN ('instagram','facebook','youtube','linkedin','x','tiktok')),
    target        VARCHAR(60) NOT NULL DEFAULT '',
    connection_id BIGINT,
    account_name  VARCHAR(120),
    brand_name    VARCHAR(80),
    status        VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','posted','simulated','failed','skipped')),
    external_id   TEXT,                                      -- the post id the platform gave back
    error         TEXT,
    posted_at     TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS platform_posts_target_uq ON platform_posts (job_id, platform, target);

-- ---------- 4. Bell notifications in all three portals ----------
CREATE TABLE IF NOT EXISTS notifications (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recipient_kind VARCHAR(10) NOT NULL CHECK (recipient_kind IN ('user','admin','superadmin')),
    recipient_id   BIGINT      NOT NULL,
    kind           VARCHAR(30) NOT NULL,
    tab            VARCHAR(30) NOT NULL,
    job_id         BIGINT REFERENCES content_jobs(id) ON DELETE CASCADE,
    text           TEXT        NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at        TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_notif_recipient ON notifications (recipient_kind, recipient_id, read_at, created_at DESC);

-- ---------- 5. Audit log: every action, by whom, and under which admin ----------
-- admin_id is the admin the action belongs to (the user's admin, or the admin himself),
-- so an admin can see "what my users are doing" quickly, and the super admin can see everything.
CREATE TABLE IF NOT EXISTS audit_log (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id            BIGINT REFERENCES users(userid) ON DELETE SET NULL,          -- a user did it
    actor_admin_id      BIGINT REFERENCES admins(adminid) ON DELETE SET NULL,        -- an admin did it
    actor_superadmin_id BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    admin_id            BIGINT REFERENCES admins(adminid) ON DELETE CASCADE,         -- whose area it is in
    action              VARCHAR(50) NOT NULL,
    job_id              BIGINT REFERENCES content_jobs(id) ON DELETE SET NULL,
    detail              JSONB,
    ip                  VARCHAR(64),
    status              VARCHAR(10) NOT NULL DEFAULT 'success',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_time  ON audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_admin ON audit_log (admin_id, created_at DESC);
