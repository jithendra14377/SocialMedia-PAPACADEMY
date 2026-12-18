-- =====================================================================================
-- 01_accounts.sql  -  PAPACADEMY Social Media: the three kinds of accounts
--
--   superadmins  (the owner who sells the app)      ids start at 1
--      └── admins (a paying client / business)      ids start at 1001   admins.superadminid -> superadmins
--             └── users (people the admin creates)  ids start at 100001 users.adminid      -> admins
--
-- The database creates every id by itself (GENERATED ALWAYS AS IDENTITY). Nobody types an id.
-- superadmins.adminids and admins.userids are filled in automatically by triggers (bottom of
-- this file), so they always show exactly who is under whom.
-- Passwords are only ever stored as bcrypt hashes (the *passwordhash columns).
-- Safe to run again: everything uses IF NOT EXISTS / CREATE OR REPLACE.
-- =====================================================================================

-- ---------- 1. Super admins ----------
CREATE TABLE IF NOT EXISTS superadmins (
    superadminid           BIGINT GENERATED ALWAYS AS IDENTITY (START WITH 1) PRIMARY KEY,
    superadminfullname     VARCHAR(100) NOT NULL,
    superadminemail        VARCHAR(255) NOT NULL UNIQUE,      -- needed to sign in and for forgot password
    superadminphonenumber  VARCHAR(20)  NOT NULL DEFAULT '',
    superadminpasswordhash VARCHAR(255) NOT NULL,             -- bcrypt hash, never the password itself
    adminids               BIGINT[]     NOT NULL DEFAULT '{}',-- filled by trigger: admins under this super admin
    is_active              BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at             TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_login_at          TIMESTAMPTZ,
    CONSTRAINT superadmins_email_lower CHECK (superadminemail = LOWER(superadminemail))
);

-- ---------- 2. Admins (clients) ----------
CREATE TABLE IF NOT EXISTS admins (
    adminid           BIGINT GENERATED ALWAYS AS IDENTITY (START WITH 1001) PRIMARY KEY,
    adminfullname     VARCHAR(100) NOT NULL,
    businesstype      VARCHAR(150) NOT NULL DEFAULT '',
    adminphonenumber  VARCHAR(20)  NOT NULL DEFAULT '',
    adminemail        VARCHAR(255) NOT NULL UNIQUE,
    adminpasswordhash VARCHAR(255) NOT NULL,                  -- bcrypt hash
    userids           BIGINT[]     NOT NULL DEFAULT '{}',     -- filled by trigger: users under this admin
    superadminid      BIGINT       NOT NULL REFERENCES superadmins(superadminid) ON DELETE RESTRICT,
    is_active         BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_login_at     TIMESTAMPTZ,
    CONSTRAINT admins_email_lower CHECK (adminemail = LOWER(adminemail))
);
CREATE INDEX IF NOT EXISTS idx_admins_superadmin ON admins (superadminid);

-- ---------- 3. Users ----------
CREATE TABLE IF NOT EXISTS users (
    userid           BIGINT GENERATED ALWAYS AS IDENTITY (START WITH 100001) PRIMARY KEY,
    userfullname     VARCHAR(100) NOT NULL,
    userphonenumber  VARCHAR(20)  NOT NULL DEFAULT '',
    useremail        VARCHAR(255) NOT NULL UNIQUE,
    userpasswordhash VARCHAR(255) NOT NULL,                   -- bcrypt hash
    adminid          BIGINT REFERENCES admins(adminid) ON DELETE CASCADE,  -- the admin who created this user
                                                              -- (empty only for someone who signed up alone)
    -- columns the user portal needs to work:
    status           VARCHAR(12)  NOT NULL DEFAULT 'active'
                     CHECK (status IN ('active','pending','suspended','inactive')),
    plan             VARCHAR(40)  NOT NULL DEFAULT 'Free Plan',
    last_active_at   TIMESTAMPTZ,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT users_email_lower CHECK (useremail = LOWER(useremail))
);
CREATE INDEX IF NOT EXISTS idx_users_admin ON users (adminid, created_at DESC);

-- ---------- 3b. Each person's own preferences (theme, notifications) from the Settings page ----------
CREATE TABLE IF NOT EXISTS account_settings (
    account_kind VARCHAR(10) NOT NULL CHECK (account_kind IN ('user','admin','superadmin')),
    account_id   BIGINT      NOT NULL,
    settings     JSONB       NOT NULL DEFAULT '{}'::jsonb,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (account_kind, account_id)
);

-- ---------- 4. Which Admin Portal tabs each admin may open (set by the super admin) ----------
-- Tab keys: dashboard, approvals, users, plans, usage, moderation, ai-models, integrations,
--           workflows, settings, reports, audit, announcements, support
CREATE TABLE IF NOT EXISTS admin_access_grants (             -- history of every approval / removal
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    admin_id     BIGINT        NOT NULL REFERENCES admins(adminid) ON DELETE CASCADE,
    action       VARCHAR(10)   NOT NULL CHECK (action IN ('grant','revoke')),
    tabs         TEXT[]        NOT NULL,
    amount       NUMERIC(12,2) NOT NULL DEFAULT 0,           -- what the client pays per month (INR)
    valid_until  DATE,
    note         TEXT          NOT NULL DEFAULT '',
    approved_by  BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    created_at   TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_access_grants_admin ON admin_access_grants (admin_id, created_at DESC);

CREATE TABLE IF NOT EXISTS admin_tab_access (                -- what is switched on right now
    admin_id     BIGINT      NOT NULL REFERENCES admins(adminid) ON DELETE CASCADE,
    tab          VARCHAR(30) NOT NULL,
    grant_id     BIGINT REFERENCES admin_access_grants(id) ON DELETE SET NULL,
    valid_until  DATE,
    granted_by   BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    granted_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (admin_id, tab)
);

CREATE TABLE IF NOT EXISTS admin_access_requests (           -- an admin asks for a locked tab
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    admin_id      BIGINT      NOT NULL REFERENCES admins(adminid) ON DELETE CASCADE,
    tabs          TEXT[]      NOT NULL,
    message       TEXT        NOT NULL DEFAULT '',
    status        VARCHAR(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    decided_by    BIGINT REFERENCES superadmins(superadminid) ON DELETE SET NULL,
    decided_at    TIMESTAMPTZ,
    decision_note TEXT        NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_access_requests_status ON admin_access_requests (status, created_at DESC);

-- ---------- 5. Forgot password: 6-digit code, then a short reset ticket ----------
CREATE TABLE IF NOT EXISTS password_otps (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email      VARCHAR(255) NOT NULL,
    code_hash  VARCHAR(64)  NOT NULL,                        -- sha256; the code itself is only in the email
    attempts   INT          NOT NULL DEFAULT 0,
    expires_at TIMESTAMPTZ  NOT NULL,
    used_at    TIMESTAMPTZ,
    ip         VARCHAR(64),
    created_at TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_password_otps_email ON password_otps (email, created_at DESC);

CREATE TABLE IF NOT EXISTS password_resets (
    token_hash   VARCHAR(64) PRIMARY KEY,
    account_kind VARCHAR(10) NOT NULL CHECK (account_kind IN ('user','admin','superadmin','email')),
    account_id   BIGINT      NOT NULL,
    email        VARCHAR(255),
    expires_at   TIMESTAMPTZ NOT NULL,
    used_at      TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------- 6. "Continue with Google" links a user to their Google account ----------
CREATE TABLE IF NOT EXISTS user_identities (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       BIGINT       NOT NULL REFERENCES users(userid) ON DELETE CASCADE,
    provider      VARCHAR(20)  NOT NULL,                     -- 'google'
    provider_sub  VARCHAR(255) NOT NULL,                     -- Google's id for the person
    email         VARCHAR(255) NOT NULL DEFAULT '',
    avatar_url    TEXT         NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ,
    UNIQUE (provider, provider_sub)
);
CREATE INDEX IF NOT EXISTS idx_user_identities_user ON user_identities (user_id);

-- ---------- 7. Triggers that keep adminids and userids correct ----------
CREATE OR REPLACE FUNCTION trg_admins_keep_adminids() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE','DELETE') AND (TG_OP = 'DELETE' OR OLD.superadminid IS DISTINCT FROM NEW.superadminid) THEN
        UPDATE superadmins SET adminids = array_remove(adminids, OLD.adminid) WHERE superadminid = OLD.superadminid;
    END IF;
    IF TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND OLD.superadminid IS DISTINCT FROM NEW.superadminid) THEN
        UPDATE superadmins SET adminids = array_append(array_remove(adminids, NEW.adminid), NEW.adminid)
         WHERE superadminid = NEW.superadminid;
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS admins_keep_adminids ON admins;
CREATE TRIGGER admins_keep_adminids AFTER INSERT OR DELETE OR UPDATE OF superadminid ON admins
    FOR EACH ROW EXECUTE FUNCTION trg_admins_keep_adminids();

CREATE OR REPLACE FUNCTION trg_users_keep_userids() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('UPDATE','DELETE') AND OLD.adminid IS NOT NULL
       AND (TG_OP = 'DELETE' OR OLD.adminid IS DISTINCT FROM NEW.adminid) THEN
        UPDATE admins SET userids = array_remove(userids, OLD.userid) WHERE adminid = OLD.adminid;
    END IF;
    IF (TG_OP = 'INSERT' OR (TG_OP = 'UPDATE' AND OLD.adminid IS DISTINCT FROM NEW.adminid)) AND NEW.adminid IS NOT NULL THEN
        UPDATE admins SET userids = array_append(array_remove(userids, NEW.userid), NEW.userid)
         WHERE adminid = NEW.adminid;
    END IF;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS users_keep_userids ON users;
CREATE TRIGGER users_keep_userids AFTER INSERT OR DELETE OR UPDATE OF adminid ON users
    FOR EACH ROW EXECUTE FUNCTION trg_users_keep_userids();
