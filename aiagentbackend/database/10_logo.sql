-- 10_logo.sql  -  the client's own logo for all pictures and videos (post_logo.py). Running it again is safe.
ALTER TABLE admins           ADD COLUMN IF NOT EXISTS logo_path TEXT NOT NULL DEFAULT '';   -- a file below storage/, also kept in media_files
ALTER TABLE admin_businesses ADD COLUMN IF NOT EXISTS logo_path TEXT NOT NULL DEFAULT '';   -- empty = the admin's logo is used
