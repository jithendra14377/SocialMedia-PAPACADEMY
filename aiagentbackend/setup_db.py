"""
PAPACADEMY Social Media - create or update the database.

Run from the aiagentbackend folder with the venv active:
    python setup_db.py            create the database if needed, then create/update every table
    python setup_db.py --check    only check, change nothing

It reads DATABASE_URL from .env, for example
    DATABASE_URL=postgresql://papacademy_app:YourAppPassword@localhost:5432/papacademy_social

1. If that database or login does not exist yet, it asks for the "postgres" password
   (typed only in your terminal, never shown or saved) and creates the login and the database.
2. It runs database/01_accounts.sql ... 09_media.sql in order. The files only add what is missing,
   so running this again is safe: it never deletes users or data.
3. It checks every table and prints OK.
"""
import getpass
import sys
import os
from pathlib import Path

import psycopg
from psycopg import sql
from dotenv import load_dotenv
from psycopg.conninfo import conninfo_to_dict, make_conninfo

HERE = Path(__file__).resolve().parent
DB_DIR = HERE / "database"
load_dotenv(HERE / ".env")
URL = os.environ.get("DATABASE_URL", "")
if not URL:
    sys.exit("DATABASE_URL is not set in aiagentbackend\\.env")

TABLES = ["superadmins", "admins", "users", "account_settings", "admin_access_grants", "admin_access_requests",
          "admin_tab_access", "password_otps", "password_resets", "user_identities", "brands", "platform_connections",
          "oauth_states", "content_jobs", "job_steps", "assets", "platform_posts", "notifications", "audit_log",
          "plans", "subscriptions", "payments", "api_usage", "workspace_settings", "ai_model_settings",
          "workflow_templates", "announcements", "announcement_views", "support_tickets", "ticket_messages",
          "viral_research", "admin_businesses", "user_business_grants", "business_requests", "security_events",
          "daily_reports", "usage_ledger", "limit_overrides", "user_digests", "saved_workflows", "media_files"]


def sql_files():
    files = sorted(DB_DIR.glob("[0-9][0-9]_*.sql"))
    if not files:
        sys.exit(f"No .sql files found in {DB_DIR}")
    return files


def check(conn):
    missing = [t for t in TABLES if not conn.execute("SELECT to_regclass(%s) IS NOT NULL", (f"public.{t}",)).fetchone()[0]]
    blocked = []
    for t in TABLES:
        if t in missing:
            continue
        if not conn.execute("SELECT has_table_privilege(current_user, %s, 'SELECT,INSERT,UPDATE,DELETE')",
                            (f"public.{t}",)).fetchone()[0]:
            blocked.append(t)
    return missing, blocked


def create_login_and_database(info):
    """Connects as postgres to the same server and creates the app login and the database when missing."""
    app_user, app_pw, db = info.get("user"), info.get("password"), info.get("dbname")
    if not (app_user and app_pw and db):
        sys.exit("DATABASE_URL must contain a user, a password and a database name.")
    print(f"\nThe login '{app_user}' or the database '{db}' is not ready yet.")
    pw = getpass.getpass("Password of the 'postgres' user (input hidden): ")
    admin = make_conninfo(URL, user="postgres", password=pw, dbname="postgres")
    with psycopg.connect(admin, autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (app_user,)).fetchone():
            c.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(app_user), sql.Literal(app_pw)))
            print(f"Created login {app_user}.")
        if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db,)).fetchone():
            c.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(sql.Identifier(db), sql.Identifier(app_user)))
            print(f"Created database {db} (owner {app_user}).")
    # the app login owns the public schema of its database, so it can create the tables itself
    with psycopg.connect(make_conninfo(URL, user="postgres", password=pw), autocommit=True) as c:
        c.execute(sql.SQL("GRANT ALL ON SCHEMA public TO {}").format(sql.Identifier(app_user)))


def main():
    only_check = "--check" in sys.argv
    info = conninfo_to_dict(URL)
    try:
        conn = psycopg.connect(URL, autocommit=True)
    except psycopg.OperationalError as e:
        if only_check:
            sys.exit(f"Cannot connect: {e}")
        create_login_and_database(info)
        conn = psycopg.connect(URL, autocommit=True)
    with conn:
        user, db = conn.execute("SELECT current_user, current_database()").fetchone()
        print(f"Connected to database '{db}' as '{user}'.")
        if not only_check:
            for f in sql_files():
                print(f"Running {f.name} ...")
                conn.execute(f.read_text(encoding="utf-8"))
        missing, blocked = check(conn)
        if missing:
            print("Missing tables: " + ", ".join(missing))
        if blocked:
            print(f"'{user}' cannot read/write: " + ", ".join(blocked))
        if missing or blocked:
            sys.exit("NOT OK" + ("" if not only_check else " - run: python setup_db.py"))
        n = conn.execute("SELECT (SELECT COUNT(*) FROM superadmins) AS s, (SELECT COUNT(*) FROM admins) AS a, "
                         "(SELECT COUNT(*) FROM users) AS u").fetchone()
        print(f"OK - all {len(TABLES)} tables are ready. Super admins: {n[0]}, admins: {n[1]}, users: {n[2]}.")
        if n[0] == 0:
            print("Next step: python manage_accounts.py create-superadmin")


if __name__ == "__main__":
    main()
