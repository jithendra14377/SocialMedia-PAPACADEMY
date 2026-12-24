-- 07_business.sql - Businesses under each admin, and the Super Admin's control over them.
-- Safe to run again (python setup_db.py runs it).
--
--   Super Admin creates admin "Suresh" with 3 businesses:
--       Suresh Properties (real_estate, 5 users) | Suresh Education Academy (education, 5) | Suresh Restaurant (food, 5)
--   Suresh (or signup) puts every user into ONE of his businesses (users.business_id).
--   A user may only connect accounts and make posts for that business. Anything else is blocked, counted
--   as an attempt (users.business_strikes), and the user can ask the Super Admin (business_requests).
--   When the Super Admin approves, the user gets that extra business (user_business_grants).

-- ---------- 1. The businesses of each admin ----------
CREATE TABLE IF NOT EXISTS admin_businesses (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    admin_id      BIGINT       NOT NULL REFERENCES admins(adminid) ON DELETE CASCADE,
    name          VARCHAR(80)  NOT NULL,
    business_type VARCHAR(30)  NOT NULL DEFAULT 'other',        -- real_estate, food, education ... (business.py)
    user_limit    INT          NOT NULL DEFAULT 5 CHECK (user_limit >= 0),
    status        VARCHAR(10)  NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
    created_by    BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
-- The real business type the Super Admin types when they pick "Other"
ALTER TABLE admin_businesses ADD COLUMN IF NOT EXISTS type_name VARCHAR(60) NOT NULL DEFAULT '';
CREATE UNIQUE INDEX IF NOT EXISTS admin_businesses_name_uq ON admin_businesses (admin_id, LOWER(name));

-- ---------- 2. Each user's business and restrictions ----------
ALTER TABLE users ADD COLUMN IF NOT EXISTS business_id BIGINT REFERENCES admin_businesses(id) ON DELETE SET NULL;
ALTER TABLE users ADD COLUMN IF NOT EXISTS restrict_integrate BOOLEAN NOT NULL DEFAULT FALSE;  -- no new accounts
ALTER TABLE users ADD COLUMN IF NOT EXISTS restrict_generate  BOOLEAN NOT NULL DEFAULT FALSE;  -- no new posts
ALTER TABLE users ADD COLUMN IF NOT EXISTS restrict_publish   BOOLEAN NOT NULL DEFAULT FALSE;  -- nothing is posted
ALTER TABLE users ADD COLUMN IF NOT EXISTS business_strikes   INT     NOT NULL DEFAULT 0;      -- blocked attempts
CREATE INDEX IF NOT EXISTS idx_users_business ON users (business_id);

-- A brand (business inside the user portal) now points at the admin's business it stands for
ALTER TABLE brands ADD COLUMN IF NOT EXISTS business_id BIGINT REFERENCES admin_businesses(id) ON DELETE SET NULL;

-- Extra businesses the Super Admin allowed for one user (besides users.business_id)
CREATE TABLE IF NOT EXISTS user_business_grants (
    user_id     BIGINT      NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    business_id BIGINT      NOT NULL REFERENCES admin_businesses(id) ON DELETE CASCADE,
    request_id  BIGINT,
    granted_by  BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    granted_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, business_id)
);

-- ---------- 3. "Ask permission from Super Admin" ----------
CREATE TABLE IF NOT EXISTS business_requests (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind           VARCHAR(20)  NOT NULL CHECK (kind IN ('integration','content','new_business','unrestrict')),
    user_id        BIGINT REFERENCES users(userid) ON DELETE CASCADE,             -- empty when the admin asks
    admin_id       BIGINT       NOT NULL REFERENCES admins(adminid) ON DELETE CASCADE,
    business_id    BIGINT REFERENCES admin_businesses(id) ON DELETE SET NULL,      -- the user's own business
    requested_type VARCHAR(30)  NOT NULL DEFAULT 'other',
    requested_name VARCHAR(80)  NOT NULL DEFAULT '',
    platform       VARCHAR(20),
    user_limit     INT,
    reason         TEXT         NOT NULL DEFAULT '',
    excerpt        TEXT         NOT NULL DEFAULT '',                               -- the prompt that was blocked
    status         VARCHAR(10)  NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    granted_business_id BIGINT REFERENCES admin_businesses(id) ON DELETE SET NULL,
    decided_by     BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    decided_at     TIMESTAMPTZ,
    decision_note  TEXT         NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
ALTER TABLE business_requests ADD COLUMN IF NOT EXISTS requested_type_name VARCHAR(60) NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS idx_business_requests_status ON business_requests (status, created_at DESC);

-- ---------- 4. Every blocked attempt (warnings), kept even if the user is deleted later ----------
CREATE TABLE IF NOT EXISTS security_events (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     BIGINT,
    user_name   VARCHAR(100) NOT NULL DEFAULT '',
    admin_id    BIGINT,
    business_id BIGINT,
    kind        VARCHAR(30)  NOT NULL,       -- content_mismatch, integration_other_business, business_create, restricted ...
    detail      JSONB        NOT NULL DEFAULT '{}'::jsonb,
    strikes     INT          NOT NULL DEFAULT 0,
    auto_restricted BOOLEAN  NOT NULL DEFAULT FALSE,
    reviewed_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_security_events_time ON security_events (created_at DESC);

-- ---------- 5. Daily report e-mails already sent ----------
CREATE TABLE IF NOT EXISTS daily_reports (
    day        DATE PRIMARY KEY,
    sent_to    TEXT[]      NOT NULL DEFAULT '{}',
    sent_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------- 6. Existing admins: turn their "business type" text into their first business ----------
INSERT INTO admin_businesses (admin_id, name, business_type, user_limit)
SELECT a.adminid,
       LEFT(COALESCE(NULLIF(TRIM(a.businesstype), ''), a.adminfullname || ' business'), 80),
       CASE
         WHEN a.businesstype ~* '(real|estate|propert|realty|home|villa|plot|construct|builder)' THEN 'real_estate'
         WHEN a.businesstype ~* '(food|restaur|cafe|café|hotel|kitchen|bakery|catering|biryani)' THEN 'food'
         WHEN a.businesstype ~* '(educat|school|academy|coach|institut|college|tuition|training|class)' THEN 'education'
         WHEN a.businesstype ~* '(fashion|boutique|cloth|saree|jewel|apparel)' THEN 'fashion'
         WHEN a.businesstype ~* '(gym|fitness|yoga|health|wellness)' THEN 'fitness'
         WHEN a.businesstype ~* '(tech|software|it |saas|digital|app)' THEN 'tech'
         WHEN a.businesstype ~* '(travel|tour|holiday|resort)' THEN 'travel'
         WHEN a.businesstype ~* '(event|wedding|party|decor)' THEN 'events'
         WHEN a.businesstype ~* '(job|recruit|hiring|placement)' THEN 'jobs'
         WHEN a.businesstype ~* '(shop|store|product|retail|ecommerce|e-commerce)' THEN 'product'
         ELSE 'other'
       END,
       GREATEST(5, COALESCE(cardinality(a.userids), 0))
FROM admins a
WHERE NOT EXISTS (SELECT 1 FROM admin_businesses b WHERE b.admin_id = a.adminid);

-- Users of an admin with exactly one business go into it
UPDATE users u SET business_id = (SELECT b.id FROM admin_businesses b WHERE b.admin_id = u.adminid)
WHERE u.business_id IS NULL AND u.adminid IS NOT NULL
  AND (SELECT COUNT(*) FROM admin_businesses b WHERE b.admin_id = u.adminid) = 1;
