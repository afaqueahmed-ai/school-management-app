"""Database schema, password hashing and demo data (SQLite, standard library only)."""
import datetime as dt
import hashlib
import os
import secrets
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL COLLATE NOCASE,
  pw_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('admin','teacher','parent','student')),
  name TEXT NOT NULL, phone TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
  csrf TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS students(
  id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL REFERENCES users ON DELETE CASCADE,
  class_id INTEGER NOT NULL REFERENCES classes, roll_no TEXT NOT NULL,
  parent_id INTEGER NOT NULL REFERENCES users);
CREATE TABLE IF NOT EXISTS teacher_classes(
  teacher_id INTEGER REFERENCES users ON DELETE CASCADE, class_id INTEGER REFERENCES classes ON DELETE CASCADE,
  PRIMARY KEY(teacher_id, class_id));
CREATE TABLE IF NOT EXISTS works(
  id INTEGER PRIMARY KEY, class_id INTEGER NOT NULL REFERENCES classes, teacher_id INTEGER NOT NULL REFERENCES users,
  kind TEXT NOT NULL CHECK(kind IN('assignment','homework','project','quiz')),
  title TEXT NOT NULL, details TEXT DEFAULT '', due_date TEXT NOT NULL, total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
  text TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL, c TEXT DEFAULT '', d TEXT DEFAULT '', correct TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS submissions(
  work_id INTEGER REFERENCES works ON DELETE CASCADE, student_id INTEGER REFERENCES students ON DELETE CASCADE,
  answer TEXT DEFAULT '', score INTEGER, submitted TEXT NOT NULL, PRIMARY KEY(work_id, student_id));
CREATE TABLE IF NOT EXISTS attendance(
  student_id INTEGER REFERENCES students ON DELETE CASCADE, day TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN('Present','Absent','Leave')), PRIMARY KEY(student_id, day));
CREATE TABLE IF NOT EXISTS results(
  student_id INTEGER REFERENCES students ON DELETE CASCADE, exam TEXT NOT NULL, subject TEXT NOT NULL,
  marks REAL NOT NULL, total REAL NOT NULL, PRIMARY KEY(student_id, exam, subject));
CREATE TABLE IF NOT EXISTS fees(
  id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students ON DELETE CASCADE,
  month TEXT NOT NULL, amount INTEGER NOT NULL, paid INTEGER NOT NULL DEFAULT 0, UNIQUE(student_id, month));
CREATE TABLE IF NOT EXISTS announcements(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN('holiday','function','notice')),
  title TEXT NOT NULL, message TEXT DEFAULT '', event_date TEXT NOT NULL, created TEXT NOT NULL);
"""

ITERATIONS = 200_000


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return f"{salt}${digest.hex()}"


def check_password(password, stored):
    return secrets.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def connect(path):
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def add_user(con, username, password, role, name, phone=""):
    return con.execute("INSERT INTO users(username,pw_hash,role,name,phone) VALUES(?,?,?,?,?)",
                       (username, hash_password(password), role, name, phone)).lastrowid


def init(path, demo=True, default_admin=True):
    """Create tables. On a new database add an admin, plus sample data when demo=True.

    Online servers pass default_admin=False so no well-known password ever exists there.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = connect(path)
    con.executescript(SCHEMA)
    if default_admin and not con.execute("SELECT 1 FROM users").fetchone():
        add_user(con, "admin", "admin123", "admin", "School Admin")
        if demo:
            seed(con)
    con.commit()
    con.close()


def seed(con):
    today = dt.date.today()
    day = lambda n: (today + dt.timedelta(days=n)).isoformat()
    classes = {n: con.execute("INSERT INTO classes(name) VALUES(?)", (f"Class {n}",)).lastrowid
               for n in (1, 3, 5, 7, 8, 10)}
    teacher = add_user(con, "teacher1", "teacher123", "teacher", "Sir Imran", "03000000001")
    for cid in classes.values():
        con.execute("INSERT INTO teacher_classes VALUES(?,?)", (teacher, cid))
    parent = add_user(con, "parent1", "parent123", "parent", "Mr. Ahmed Khan", "03000000000")
    family = [("ali", "Ali Ahmed", 10), ("bilal", "Bilal Ahmed", 8), ("hamza", "Hamza Ahmed", 7),
              ("usman", "Usman Ahmed", 5), ("ayesha", "Ayesha Ahmed", 3), ("fatima", "Fatima Ahmed", 1)]
    ids = []
    for i, (username, name, cls) in enumerate(family, 1):
        uid = add_user(con, username, "student123", "student", name)
        sid = con.execute("INSERT INTO students(user_id,class_id,roll_no,parent_id) VALUES(?,?,?,?)",
                          (uid, classes[cls], str(100 + i), parent)).lastrowid
        ids.append(sid)
        con.execute("INSERT INTO attendance VALUES(?,?,?)", (sid, day(-1), "Present"))
        con.execute("INSERT INTO attendance VALUES(?,?,?)", (sid, day(0), "Absent" if i == 3 else "Present"))
        con.execute("INSERT INTO results VALUES(?,?,?,?,?)", (sid, "Mid Term", "English", 70 + i * 3, 100))
        con.execute("INSERT INTO results VALUES(?,?,?,?,?)", (sid, "Mid Term", "Mathematics", 65 + i * 4, 100))
        con.execute("INSERT INTO fees(student_id,month,amount,paid) VALUES(?,?,?,?)",
                    (sid, today.strftime("%Y-%m"), 2500, 1 if i % 3 == 0 else 0))

    def work(kind, title, details, total, due):
        return con.execute("INSERT INTO works(class_id,teacher_id,kind,title,details,due_date,total) "
                           "VALUES(?,?,?,?,?,?,?)",
                           (classes[10], teacher, kind, title, details, day(due), total)).lastrowid

    work("assignment", "Essay: My School", "Write 200 words about your school.", 20, 3)
    work("homework", "Algebra Exercise 4.2", "Solve questions 1 to 10.", 10, 1)
    work("project", "Solar System Model", "Make a model and write a short report.", 50, 14)
    quiz = work("quiz", "General Science Quiz", "Choose one answer for each question.", 2, 5)
    for row in [("Which planet is known as the Red Planet?", "Venus", "Mars", "Jupiter", "Saturn", "B"),
                ("Water boils at what temperature (Celsius)?", "90", "80", "100", "120", "C")]:
        con.execute("INSERT INTO questions(work_id,text,a,b,c,d,correct) VALUES(?,?,?,?,?,?,?)", (quiz, *row))
    con.execute("INSERT INTO announcements(kind,title,message,event_date,created) VALUES(?,?,?,?,?)",
                ("holiday", "Winter Holiday", "School will remain closed. Enjoy your holiday!", day(0), day(0)))
    con.execute("INSERT INTO announcements(kind,title,message,event_date,created) VALUES(?,?,?,?,?)",
                ("function", "Annual Prize Distribution", "Parents are invited at 10:00 AM.", day(12), day(0)))
