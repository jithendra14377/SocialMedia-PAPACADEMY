-- =====================================================================================
-- 03_billing.sql  -  plans, subscriptions, payments and API usage counts
-- Needs 01_accounts.sql first. Safe to run again.
-- =====================================================================================

CREATE TABLE IF NOT EXISTS plans (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name         VARCHAR(40)   NOT NULL UNIQUE,              -- the same text as users.plan, e.g. 'Pro Plan'
    tagline      VARCHAR(120)  NOT NULL DEFAULT '',
    price_month  NUMERIC(12,2) NOT NULL DEFAULT 0,
    price_year   NUMERIC(12,2) NOT NULL DEFAULT 0,
    currency     VARCHAR(3)    NOT NULL DEFAULT 'INR',
    features     TEXT[]        NOT NULL DEFAULT '{}',
    limits       JSONB         NOT NULL DEFAULT '{}'::jsonb,  -- ai_content, video, social_accounts, workflows,
                                                              -- storage_gb, api_requests, team_members (-1 = unlimited)
    is_popular   BOOLEAN       NOT NULL DEFAULT FALSE,
    is_active    BOOLEAN       NOT NULL DEFAULT TRUE,
    sort_order   INT           NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id          BIGINT        NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    plan_id          BIGINT        NOT NULL REFERENCES plans(id),
    billing          VARCHAR(10)   NOT NULL DEFAULT 'monthly' CHECK (billing IN ('monthly','yearly')),
    amount           NUMERIC(12,2) NOT NULL DEFAULT 0,
    status           VARCHAR(12)   NOT NULL DEFAULT 'active' CHECK (status IN ('active','cancelled','expired')),
    started_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    next_billing_at  TIMESTAMPTZ,
    ended_at         TIMESTAMPTZ,
    created_by_admin BIGINT REFERENCES admins(adminid) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_subs_user ON subscriptions (user_id, status);

CREATE TABLE IF NOT EXISTS payments (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id          BIGINT REFERENCES users(userid) ON DELETE SET NULL,
    subscription_id  BIGINT REFERENCES subscriptions(id) ON DELETE SET NULL,
    kind             VARCHAR(12)   NOT NULL DEFAULT 'subscription' CHECK (kind IN ('subscription','refund','other')),
    description      VARCHAR(200)  NOT NULL DEFAULT '',
    amount           NUMERIC(12,2) NOT NULL,                  -- refunds are negative
    method           VARCHAR(30)   NOT NULL DEFAULT 'manual',
    status           VARCHAR(12)   NOT NULL DEFAULT 'paid' CHECK (status IN ('paid','failed','refunded')),
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    created_by_admin BIGINT REFERENCES admins(adminid) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_payments_time ON payments (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_user ON payments (user_id);

CREATE TABLE IF NOT EXISTS api_usage (                       -- API requests per user per day
    day      DATE   NOT NULL,
    user_id  BIGINT NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    requests INT    NOT NULL DEFAULT 0,
    PRIMARY KEY (day, user_id)
);
