"""Create the admin account for the online site, or reset its password.

Run:  python3 setup_online.py
"""
import getpass
import sys

import db
from app import DB_PATH

MIN_LENGTH = 10
DEMO_LOGINS = [("admin", "admin123"), ("teacher1", "teacher123"), ("parent1", "parent123"), ("ali", "student123")]


def set_admin(path, password):
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Password needs at least {MIN_LENGTH} characters.")
    db.init(path, demo=False, default_admin=False)
    con = db.connect(path)
    try:
        for username, demo_password in DEMO_LOGINS:
            row = con.execute("SELECT pw_hash FROM users WHERE username=?", (username,)).fetchone()
            if username != "admin" and row and db.check_password(demo_password, row["pw_hash"]):
                raise ValueError("This database holds demo accounts. Delete the 'data' folder and run again.")
        admin = con.execute("SELECT id FROM users WHERE username='admin'").fetchone()
        if admin:
            con.execute("UPDATE users SET pw_hash=? WHERE id=?", (db.hash_password(password), admin["id"]))
            con.execute("DELETE FROM sessions WHERE user_id=?", (admin["id"],))
        else:
            db.add_user(con, "admin", password, "admin", "School Admin")
        con.commit()
    finally:
        con.close()


if __name__ == "__main__":
    first = getpass.getpass(f"New admin password ({MIN_LENGTH}+ characters, hidden while typing): ")
    if first != getpass.getpass("Type it again: "):
        sys.exit("The two passwords do not match.")
    try:
        set_admin(DB_PATH, first)
    except ValueError as error:
        sys.exit(str(error))
    print("Done. Sign in with username: admin")
