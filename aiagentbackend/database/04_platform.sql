-- =====================================================================================
-- 04_platform.sql  -  settings, AI model switches, workflow templates, announcements,
--                     support tickets
-- Needs 01, 02 and 03 first. Safe to run again.
-- =====================================================================================

CREATE TABLE IF NOT EXISTS workspace_settings (              -- one row: workspace + System Settings (data->'system')
    id         SMALLINT PRIMARY KEY CHECK (id = 1),
    data       JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_by BIGINT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_model_settings (               -- AI Model Management switches
    model_id      VARCHAR(160) PRIMARY KEY,                 -- e.g. '1:gemini-2.5-flash' or 'cloudflare:flux-1-schnell'
    enabled       BOOLEAN       NOT NULL DEFAULT TRUE,
    monthly_quota INT,
    cost_per_1k   NUMERIC(12,4),
    notes         TEXT          NOT NULL DEFAULT '',
    updated_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS workflow_templates (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name             VARCHAR(100) NOT NULL,
    description      VARCHAR(300) NOT NULL DEFAULT '',
    category         VARCHAR(30)  NOT NULL DEFAULT 'content',
    platforms        TEXT[]       NOT NULL DEFAULT '{}',
    steps            TEXT[]       NOT NULL DEFAULT ARRAY['Input','AI Generate','Schedule','Publish'],
    content_type     VARCHAR(30)  NOT NULL DEFAULT 'auto',
    post_format      VARCHAR(20)  NOT NULL DEFAULT 'post',
    prompt_template  TEXT         NOT NULL DEFAULT '',
    tags             TEXT[]       NOT NULL DEFAULT '{}',
    status           VARCHAR(10)  NOT NULL DEFAULT 'active' CHECK (status IN ('active','paused')),
    is_popular       BOOLEAN      NOT NULL DEFAULT FALSE,
    created_by_admin BIGINT REFERENCES admins(adminid) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'content_jobs_template_id_fkey') THEN
    ALTER TABLE content_jobs ADD CONSTRAINT content_jobs_template_id_fkey
      FOREIGN KEY (template_id) REFERENCES workflow_templates(id) ON DELETE SET NULL;
  END IF;
END $$;

-- Announcements: admin_id = the admin who sent it (goes to his users only).
-- Empty admin_id = sent by the super admin to everybody.
CREATE TABLE IF NOT EXISTS announcements (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title            VARCHAR(120) NOT NULL,
    message          VARCHAR(500) NOT NULL,
    type             VARCHAR(20)  NOT NULL DEFAULT 'general'
        CHECK (type IN ('general','feature','promotion','maintenance','update','event','policy')),
    audience         TEXT[]       NOT NULL DEFAULT ARRAY['all'],   -- 'all' or plan names
    status           VARCHAR(10)  NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','scheduled','published')),
    publish_at       TIMESTAMPTZ,
    expires_at       TIMESTAMPTZ,
    send_in_app      BOOLEAN      NOT NULL DEFAULT TRUE,
    send_email       BOOLEAN      NOT NULL DEFAULT FALSE,
    notified_at      TIMESTAMPTZ,
    admin_id         BIGINT REFERENCES admins(adminid) ON DELETE CASCADE,
    created_by_admin BIGINT REFERENCES admins(adminid) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS announcement_views (
    announcement_id BIGINT      NOT NULL REFERENCES announcements(id) ON DELETE CASCADE,
    user_id         BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    seen_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    dismissed_at    TIMESTAMPTZ,
    PRIMARY KEY (announcement_id, user_id)
);

-- Support tickets: a user's ticket is answered by that user's admin (the super admin can see all).
CREATE TABLE IF NOT EXISTS support_tickets (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id           BIGINT       NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    subject           VARCHAR(160) NOT NULL,
    category          VARCHAR(30)  NOT NULL DEFAULT 'general',
    priority          VARCHAR(10)  NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high','critical')),
    status            VARCHAR(12)  NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','resolved','closed')),
    assigned_admin_id BIGINT REFERENCES admins(adminid) ON DELETE SET NULL,
    rating            SMALLINT CHECK (rating BETWEEN 1 AND 5),
    first_response_at TIMESTAMPTZ,
    resolved_at       TIMESTAMPTZ,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON support_tickets (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tickets_user   ON support_tickets (user_id);
CREATE TABLE IF NOT EXISTS ticket_messages (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id   BIGINT      NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    author_kind VARCHAR(10) NOT NULL CHECK (author_kind IN ('user','admin','superadmin')),
    author_id   BIGINT      NOT NULL,
    body        TEXT        NOT NULL,
    internal    BOOLEAN     NOT NULL DEFAULT FALSE,          -- internal notes are only seen by admins
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ticket_msgs ON ticket_messages (ticket_id, created_at);
