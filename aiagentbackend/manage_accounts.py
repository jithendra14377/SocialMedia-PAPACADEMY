"""
PAPACADEMY Social Media - accounts from the terminal (aiagentbackend folder, venv active).

    python manage_accounts.py create-superadmin   make the Super Admin (the owner who sells the app)
    python manage_accounts.py list                every super admin, admin and how many users each has
    python manage_accounts.py reset-password      set a new password for any account by email
    python manage_accounts.py activate            switch a super admin / admin / user on or off

IDs are made by the database (super admins from 1, admins from 1001, users from 100001).
Admins are created by the Super Admin in the web app, users by their admin.
"""
import getpass
import os
import re
import sys
from pathlib import Path

import bcrypt
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")
if not os.environ.get("DATABASE_URL"):
    sys.exit("DATABASE_URL is not set in aiagentbackend\\.env")

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
TABLES = {  # kind -> table, id, name, email, phone, password columns
    "superadmin": ("superadmins", "superadminid", "superadminfullname", "superadminemail", "superadminphonenumber", "superadminpasswordhash"),
    "admin": ("admins", "adminid", "adminfullname", "adminemail", "adminphonenumber", "adminpasswordhash"),
    "user": ("users", "userid", "userfullname", "useremail", "userphonenumber", "userpasswordhash"),
}


def get_pool():
    p = ConnectionPool(os.environ["DATABASE_URL"], min_size=1, max_size=2, open=True, kwargs={"row_factory": dict_row})
    p.wait(timeout=15)
    return p


def ask(prompt, required=True):
    while True:
        v = input(prompt).strip()
        if v or not required:
            return v
        print("  This is required.")


def ask_email(prompt="Email: "):
    while True:
        e = ask(prompt).lower()
        if EMAIL_RE.match(e):
            return e
        print("  That is not a valid email.")


def ask_phone():
    while True:
        raw = ask("Phone number (with country code, e.g. +919876543210): ")
        digits = re.sub(r"\D", "", raw)
        if 7 <= len(digits) <= 15:
            return ("+" if raw.startswith("+") else "") + digits
        print("  Enter 7 to 15 digits.")


def ask_password():
    while True:
        pw = getpass.getpass("Password (hidden, 8+ chars with a letter and a number): ")
        if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw) or len(pw.encode()) > 72:
            print("  Too weak (or longer than 72 bytes). Try again.")
            continue
        if getpass.getpass("Type it again: ") != pw:
            print("  The two passwords are different. Try again.")
            continue
        return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def find_email(conn, email):
    for kind, (t, idc, namec, emailc, _p, _h) in TABLES.items():
        row = conn.execute(f"SELECT {idc} AS id, {namec} AS name FROM {t} WHERE {emailc}=%s", (email,)).fetchone()
        if row:
            return kind, row
    return None, None


def cmd_create_superadmin():
    print("Create the Super Admin\n")
    pool = get_pool()
    name = ask("Full name: ")
    email = ask_email()
    with pool.connection() as conn:
        kind, _ = find_email(conn, email)
    if kind:
        sys.exit(f"This email already belongs to a {kind}. Use another email.")
    phone = ask_phone()
    pw_hash = ask_password()
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO superadmins (superadminfullname, superadminemail, superadminphonenumber, superadminpasswordhash) "
            "VALUES (%s,%s,%s,%s) RETURNING superadminid", (name, email, phone, pw_hash)).fetchone()
        conn.execute("INSERT INTO audit_log (actor_superadmin_id, action, detail) VALUES (%s,'superadmin_created', "
                     "jsonb_build_object('by','terminal'))", (row["superadminid"],))
    print(f"\nDone. Super Admin ID {row['superadminid']} - {name} <{email}>")
    print("Sign in at the web app's /login page with this email and password.")
    try:
        from settings_mail import send_mail, smtp_ready, APP_NAME
        if smtp_ready(pool):
            ok, err = send_mail(pool, email, f"Welcome to {APP_NAME}",
                                f"Hi {name},\n\nWelcome to {APP_NAME}! Your Super Admin account is ready.\n"
                                f"Super Admin ID: {row['superadminid']}\nSign-in email: {email}\n\nTeam {APP_NAME}")
            print("Welcome email sent." if ok else f"Welcome email not sent: {err}")
        else:
            print("Email (SMTP) is not set up yet, so no welcome email was sent.")
    except Exception as e:  # the account is created either way
        print(f"Welcome email not sent: {type(e).__name__}")
    pool.close()


def cmd_list():
    pool = get_pool()
    with pool.connection() as conn:
        sups = conn.execute("SELECT superadminid, superadminfullname, superadminemail, is_active, "
                            "COALESCE(cardinality(adminids),0) AS admins FROM superadmins ORDER BY superadminid").fetchall()
        adms = conn.execute("SELECT adminid, adminfullname, adminemail, businesstype, is_active, superadminid, "
                            "COALESCE(cardinality(userids),0) AS users FROM admins ORDER BY adminid").fetchall()
        free = conn.execute("SELECT COUNT(*) AS n FROM users WHERE adminid IS NULL").fetchone()["n"]
        total = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    print("SUPER ADMINS")
    for s in sups:
        print(f"  {s['superadminid']:>6}  {s['superadminfullname']:<25} {s['superadminemail']:<32} "
              f"admins={s['admins']}{'' if s['is_active'] else '  (OFF)'}")
    print("ADMINS")
    for a in adms:
        print(f"  {a['adminid']:>6}  {a['adminfullname']:<25} {a['adminemail']:<32} users={a['users']:<5} "
              f"{a['businesstype'] or '':<18} superadmin={a['superadminid']}{'' if a['is_active'] else '  (OFF)'}")
    print(f"USERS: {total} in total ({free} self sign-ups without an admin)")
    pool.close()


def cmd_reset_password():
    pool = get_pool()
    email = ask_email("Email of the account: ")
    with pool.connection() as conn:
        kind, row = find_email(conn, email)
    if not kind:
        sys.exit("No account with that email.")
    print(f"Found {kind} #{row['id']} {row['name']}")
    pw_hash = ask_password()
    t, idc, _n, _e, _p, hc = TABLES[kind]
    with pool.connection() as conn:
        conn.execute(f"UPDATE {t} SET {hc}=%s, updated_at=NOW() WHERE {idc}=%s", (pw_hash, row["id"]))
    print("Password changed.")
    pool.close()


def cmd_activate():
    pool = get_pool()
    email = ask_email("Email of the account: ")
    with pool.connection() as conn:
        kind, row = find_email(conn, email)
        if not kind:
            sys.exit("No account with that email.")
        on = input(f"{kind} #{row['id']} {row['name']}: switch ON or OFF? [on/off]: ").strip().lower()
        if on not in ("on", "off"):
            sys.exit("Nothing changed.")
        t, idc, *_ = TABLES[kind]
        if kind == "user":
            conn.execute("UPDATE users SET status=%s, updated_at=NOW() WHERE userid=%s",
                         ("active" if on == "on" else "inactive", row["id"]))
        else:
            conn.execute(f"UPDATE {t} SET is_active=%s, updated_at=NOW() WHERE {idc}=%s", (on == "on", row["id"]))
    print(f"Switched {on}.")
    pool.close()


COMMANDS = {"create-superadmin": cmd_create_superadmin, "list": cmd_list,
            "reset-password": cmd_reset_password, "activate": cmd_activate}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    COMMANDS[sys.argv[1]]()
