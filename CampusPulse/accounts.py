"""Teacher accounts and the lock after too many wrong passwords."""
import hmac
import os
from datetime import datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from database import db

MAX_TRIES = 5
LOCK_TIME = timedelta(minutes=15)


def main_admin():
    return os.getenv("ADMIN_USERNAME", "admin").strip().lower()


def find(username):
    with db() as cur:
        cur.execute("SELECT * FROM teachers WHERE username = %s", (username,))
        return cur.fetchone()


def login(username, password):
    """Returns (session data, None) or (None, error message)."""
    username = username.strip().lower()[:50]
    now = datetime.now()
    with db() as cur:
        cur.execute("INSERT INTO login_attempts (username) VALUES (%s) ON CONFLICT DO NOTHING", (username,))
        # FOR UPDATE: many guesses at the same moment are counted one by one
        cur.execute("SELECT * FROM login_attempts WHERE username = %s FOR UPDATE", (username,))
        attempt = cur.fetchone()
        if attempt["locked_until"] and attempt["locked_until"] > now:
            minutes = int((attempt["locked_until"] - now).total_seconds() // 60) + 1
            return None, f"Too many wrong passwords. Try again in {minutes} minutes."

        user = None
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        if username == main_admin():
            if admin_password and hmac.compare_digest(password.encode(), admin_password.encode()):
                user = {"user": username, "name": "Main Admin", "main": True}
        else:
            cur.execute("SELECT * FROM teachers WHERE username = %s", (username,))
            teacher = cur.fetchone()
            if teacher and check_password_hash(teacher["password_hash"], password):
                user = {"user": username, "name": teacher["full_name"], "main": False,
                        "stamp": teacher["password_hash"][-16:]}

        if user:
            cur.execute("DELETE FROM login_attempts WHERE username = %s", (username,))
            return user, None
        failures = attempt["failures"] + 1
        if failures >= MAX_TRIES:
            cur.execute("UPDATE login_attempts SET failures = 0, locked_until = %s WHERE username = %s",
                        (now + LOCK_TIME, username))
            return None, "Too many wrong passwords. This login is locked for 15 minutes."
        cur.execute("UPDATE login_attempts SET failures = %s, locked_until = NULL WHERE username = %s",
                    (failures, username))
        return None, f"Wrong username or password. {MAX_TRIES - failures} tries left."


def set_password(username, password):
    with db() as cur:
        cur.execute("UPDATE teachers SET password_hash = %s WHERE username = %s",
                    (generate_password_hash(password), username))
        cur.execute("DELETE FROM login_attempts WHERE username = %s", (username,))


def add(username, full_name, password):
    with db() as cur:
        cur.execute("INSERT INTO teachers (username, full_name, password_hash) VALUES (%s, %s, %s)"
                    " ON CONFLICT (username) DO NOTHING", (username, full_name, generate_password_hash(password)))
        return cur.rowcount == 1
