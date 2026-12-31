"""All pages of the four portals: Admin, Teacher, Student and Parent."""
import datetime as dt
import secrets
import sqlite3
import time

import db
from web import (SCHOOL_NAME, SESSION_DAYS, Abort, Redirect, area, badge, card, csrf_input, e, form, inp, oldest_session,
                 page, route, select, table, whatsapp_link)

EVERYONE = ("admin", "teacher", "student", "parent")
STAFF = ("admin", "teacher")
STUDENT_SQL = ("SELECT students.*, u.name, u.username, c.name AS class_name, p.name AS parent_name, "
               "p.phone AS parent_phone, p.username AS parent_username FROM students "
               "JOIN users u ON u.id=students.user_id JOIN classes c ON c.id=students.class_id "
               "JOIN users p ON p.id=students.parent_id ")
COLOURS = {"Present": "green", "Absent": "red", "Leave": "amber"}


def today():
    return dt.date.today().isoformat()


def done(url, message):
    sep = "&" if "?" in url else "?"
    raise Redirect(f"{url}{sep}ok={message.replace(' ', '+')}")


# ---------------------------------------------------------------- access rules
def classes_for(req):
    if req.user["role"] == "teacher":
        return req.rows("SELECT c.* FROM classes c JOIN teacher_classes t ON t.class_id=c.id "
                        "WHERE t.teacher_id=? ORDER BY length(c.name), c.name", req.user["id"])
    return req.rows("SELECT * FROM classes ORDER BY length(name), name")


def require_class(req, class_id):
    if not any(str(c["id"]) == str(class_id) for c in classes_for(req)):
        raise Abort(403, "This class is not assigned to you")


def get_student(req, student_id):
    """Return a student only if the logged in user is allowed to see them."""
    s = req.one(STUDENT_SQL + "WHERE students.id=?", student_id)
    if not s:
        raise Abort(404, "Student not found")
    role, uid = req.user["role"], req.user["id"]
    if role == "parent" and s["parent_id"] != uid or role == "student" and s["user_id"] != uid:
        raise Abort(403, "You cannot view this record")
    if role == "teacher":
        require_class(req, s["class_id"])
    return s


def me(req):
    s = req.one(STUDENT_SQL + "WHERE students.user_id=?", req.user["id"])
    if not s:
        raise Abort(404, "Student record not found")
    return s


# ---------------------------------------------------------------- login
LOGIN_FAILS = {}


@route("/login")
def login(req):
    error = ""
    if req.method == "POST":
        name, password = req.field("username"), req.field("password")
        count, since = LOGIN_FAILS.get(name.lower(), (0, 0))
        if count >= 5 and time.time() - since < 300:
            error = "Too many wrong attempts. Try again in 5 minutes."
        else:
            user = req.one("SELECT * FROM users WHERE username=?", name)
            if user and db.check_password(password, user["pw_hash"]):
                LOGIN_FAILS.pop(name.lower(), None)
                token = secrets.token_urlsafe(32)
                req.run("DELETE FROM sessions WHERE created<?", oldest_session())
                req.run("INSERT INTO sessions VALUES(?,?,?,?)",
                        token, user["id"], secrets.token_urlsafe(24), today())
                secure = "; Secure" if req.secure else ""
                raise Redirect("/", f"sid={token}; Path=/; HttpOnly; SameSite=Lax; "
                                    f"Max-Age={SESSION_DAYS * 86400}{secure}")
            LOGIN_FAILS[name.lower()] = (count + 1, time.time())
            error = "Wrong username or password."
    message = f'<p>{badge(error, "red")}</p>' if error else ""
    body = (message + '<form method="post" action="/login">' + inp("Username", "username", extra='autocapitalize="none"')
            + inp("Password", "password", "password") + "<button>Login</button></form>")
    return page(req, f"Welcome to {SCHOOL_NAME}", card("Sign in", body) +
                '<p class="muted">Admin, teacher, parent and student all sign in here.</p>')


@route("/logout", *EVERYONE)
def logout(req):
    if req.method == "POST":
        req.run("DELETE FROM sessions WHERE token=?", req.token)
        raise Redirect("/login", "sid=; Path=/; Max-Age=0")
    raise Redirect("/account")


@route("/account", *EVERYONE)
def account(req):
    if req.method == "POST":
        if not db.check_password(req.field("old_password"), req.user["pw_hash"]):
            raise Abort(400, "Old password is wrong")
        new = req.field("new_password")
        if len(new) < 6:
            raise Abort(400, "New password needs at least 6 characters")
        req.run("UPDATE users SET pw_hash=? WHERE id=?", db.hash_password(new), req.user["id"])
        req.run("DELETE FROM sessions WHERE user_id=? AND token<>?", req.user["id"], req.token)
        done("/account", "Password changed")
    body = card("Change password", form(req, "/account", inp("Old password", "old_password", "password") +
                                        inp("New password", "new_password", "password")))
    body += card("", form(req, "/logout", "", "Logout", "danger"))
    return page(req, "My Account", body)


# ---------------------------------------------------------------- home for each role
@route("/", *EVERYONE)
def home(req):
    role = req.user["role"]
    if role == "parent":
        return parent_home(req)
    if role == "student":
        s = me(req)
        pending = req.one("SELECT COUNT(*) FROM works w WHERE class_id=? AND NOT EXISTS(SELECT 1 FROM submissions "
                          "WHERE work_id=w.id AND student_id=?)", s["class_id"], s["id"])[0]
        stats = [("/work", pending, "Pending work"), ("/record", attendance_percent(req, s["id"]), "Attendance")]
        extra = card("My details", f'<p><b>{e(s["name"])}</b><br>{e(s["class_name"])} · Roll {e(s["roll_no"])}'
                                   f'<br>Parent: {e(s["parent_name"])}</p>')
    elif role == "teacher":
        classes = classes_for(req)
        count = req.one("SELECT COUNT(*) FROM students WHERE class_id IN "
                        "(SELECT class_id FROM teacher_classes WHERE teacher_id=?)", req.user["id"])[0]
        stats = [("/work", "+", "Give work / quiz"), ("/attendance", "✓", "Mark attendance"),
                 ("/results", "%", "Upload results"), ("/students", count, "My students")]
        extra = card("My classes", " ".join(badge(c["name"]) for c in classes) or "No class assigned yet.")
    else:
        num = lambda sql: req.one(sql)[0]
        stats = [("/students", num("SELECT COUNT(*) FROM students"), "Students"),
                 ("/people", num("SELECT COUNT(*) FROM users WHERE role='teacher'"), "Teachers"),
                 ("/fees", num("SELECT COUNT(*) FROM fees WHERE paid=0"), "Unpaid fees"),
                 ("/news", "📢", "Send announcement")]
        extra = ""
    grid = "".join(f'<a class="stat" href="{u}"><b>{v}</b>{t}</a>' for u, v, t in stats)
    return page(req, "Dashboard", f'<div class="grid">{grid}</div>{extra}')


# ---------------------------------------------------------------- shared student record
def attendance_percent(req, student_id):
    row = req.one("SELECT COUNT(*) total, SUM(status='Present') present FROM attendance WHERE student_id=?",
                  student_id)
    return f'{round(100 * row["present"] / row["total"])}%' if row["total"] else "—"


def record_html(req, s):
    att = req.rows("SELECT * FROM attendance WHERE student_id=? ORDER BY day DESC LIMIT 15", s["id"])
    res = req.rows("SELECT * FROM results WHERE student_id=? ORDER BY exam, subject", s["id"])
    works = req.rows("SELECT w.*, s.score, s.submitted FROM works w LEFT JOIN submissions s ON s.work_id=w.id "
                     "AND s.student_id=? WHERE w.class_id=? ORDER BY w.due_date DESC", s["id"], s["class_id"])
    fees = req.rows("SELECT * FROM fees WHERE student_id=? ORDER BY month DESC", s["id"])
    out = f'<h3>Attendance ({attendance_percent(req, s["id"])} present)</h3>'
    out += table(["Date", "Status"], [[a["day"], badge(a["status"], COLOURS[a["status"]])] for a in att])
    out += "<h3>Results</h3>" + table(["Exam", "Subject", "Marks"],
                                      [[e(r["exam"]), e(r["subject"]), f'{r["marks"]:g} / {r["total"]:g}']
                                       for r in res])
    out += "<h3>Assignments, homework, projects and quizzes</h3>" + table(
        ["Title", "Due", "Status"],
        [[f'{e(w["title"])}<br>{badge(w["kind"])}', w["due_date"], work_status(w)] for w in works])
    out += "<h3>Fees</h3>" + table(["Month", "Amount", "Status"],
                                   [[f["month"], f'Rs {f["amount"]:,}',
                                     badge("Paid", "green") if f["paid"] else badge("Unpaid", "red")] for f in fees])
    return out


def work_status(w):
    if w["score"] is not None:
        return badge(f'{w["score"]} / {w["total"]}', "green")
    if w["submitted"]:
        return badge("Submitted", "blue")
    return badge("Pending", "amber")


def parent_home(req):
    search = req.get("q")
    children = req.rows(STUDENT_SQL + "WHERE students.parent_id=? ORDER BY students.id", req.user["id"])
    shown = [c for c in children
             if search.lower() in f'{c["name"]} {c["class_name"]} {c["roll_no"]}'.lower()]
    body = card("", '<form method="get" action="/">' +
                inp("Search by child name or class", "q", value=search, required=False) +
                "<button>Search</button></form>")
    body += f'<p class="muted">Showing {len(shown)} of {len(children)} children</p>'
    for c in shown:
        unpaid = req.one("SELECT COALESCE(SUM(amount),0) FROM fees WHERE student_id=? AND paid=0", c["id"])[0]
        fee = badge(f"Fee due Rs {unpaid:,}", "red") if unpaid else badge("Fees clear", "green")
        body += card(e(c["name"]),
                     f'<p>{badge(c["class_name"])} Roll {e(c["roll_no"])} · Attendance '
                     f'{attendance_percent(req, c["id"])} · {fee}</p>'
                     f'<details {"open" if len(shown) == 1 else ""}><summary>View full record</summary>'
                     f'{record_html(req, c)}</details>')
    if not shown:
        body += card("", "No child found.")
    return page(req, "My Children", body)


@route("/record", "student")
def my_record(req):
    s = me(req)
    return page(req, "My Record", card(f'{e(s["name"])} · {e(s["class_name"])}', record_html(req, s)))


@route(r"/student/(\d+)", "admin", "teacher", "parent", "student")
def student_page(req, sid):
    s = get_student(req, sid)
    info = f'<p>{badge(s["class_name"])} Roll {e(s["roll_no"])}<br>Father / Parent: {e(s["parent_name"])}</p>'
    body = card(e(s["name"]), info + record_html(req, s))
    if req.user["role"] == "admin":
        fields = (inp("Student name", "name", value=s["name"]) +
                  select("Class", "class_id", [(c["id"], c["name"]) for c in classes_for(req)], s["class_id"]) +
                  inp("Roll number", "roll_no", value=s["roll_no"]) +
                  inp("Parent WhatsApp number", "phone", "tel", s["parent_phone"]))
        body += card("Edit record", form(req, f"/student/{sid}/edit", fields))
        body += card("", '<details><summary>Delete this student</summary><p class="muted">Removes the login, '
                         'attendance, results and fees. This cannot be undone.</p>' +
                     form(req, f"/student/{sid}/delete", "", "Delete permanently", "danger") + "</details>")
    return page(req, "Student Record", body)


@route(r"/student/(\d+)/edit", "admin")
def edit_student(req, sid):
    s = get_student(req, sid)
    if req.method == "POST":
        class_id = req.field("class_id")
        require_class(req, class_id)
        req.run("UPDATE users SET name=? WHERE id=?", req.field("name"), s["user_id"])
        req.run("UPDATE students SET class_id=?, roll_no=? WHERE id=?", class_id, req.field("roll_no"), sid)
        req.run("UPDATE users SET phone=? WHERE id=?", req.field("phone"), s["parent_id"])
    done(f"/student/{sid}", "Record updated")


@route(r"/student/(\d+)/delete", "admin")
def delete_student(req, sid):
    s = get_student(req, sid)
    if req.method == "POST":
        req.run("DELETE FROM users WHERE id=?", s["user_id"])
        done("/students", "Student deleted")
    raise Redirect(f"/student/{sid}")


@route("/students", *STAFF)
def students(req):
    search = req.get("q")
    mine = {c["id"] for c in classes_for(req)}
    rows = [s for s in req.rows(STUDENT_SQL + "ORDER BY length(c.name), c.name, students.roll_no")
            if s["class_id"] in mine and
            search.lower() in f'{s["name"]} {s["class_name"]} {s["roll_no"]} {s["parent_name"]}'.lower()]
    body = card("", '<form method="get" action="/students">' +
                inp("Search name, class, roll or father", "q", value=search, required=False) +
                "<button>Search</button></form>")
    body += card(f"Students ({len(rows)})", table(
        ["Name", "Class", "Parent"],
        [[f'<a href="/student/{s["id"]}">{e(s["name"])}</a><br><small>Roll {e(s["roll_no"])}</small>',
          e(s["class_name"]), e(s["parent_name"])] for s in rows], "No students found."))
    if req.user["role"] == "admin":
        body += admission_form(req)
    return page(req, "Student Records", body)


def admission_form(req):
    classes = [(c["id"], c["name"]) for c in classes_for(req)]
    if not classes:
        return card("Admit a student", 'Add a class first on the <a href="/people">Staff</a> page.')
    parents = [("", "— New parent (fill below) —")] + [
        (p["id"], f'{p["name"]} ({p["username"]})')
        for p in req.rows("SELECT * FROM users WHERE role='parent' ORDER BY name")]
    fields = (inp("Student name", "name") + select("Class", "class_id", classes) + inp("Roll number", "roll_no") +
              inp("Student username", "username") + inp("Student password (6+)", "password", "password") +
              '<h3>Parent</h3><p class="muted">For a brother or sister, pick the existing parent.</p>' +
              select("Existing parent", "parent_id", parents) +
              inp("New parent name", "parent_name", required=False) +
              inp("Parent WhatsApp number", "parent_phone", "tel", required=False) +
              inp("Parent username", "parent_username", required=False) +
              inp("Parent password (6+)", "parent_password", "password", required=False))
    return card("Admit a student", form(req, "/students/add", fields, "Add student"))


def new_login(req, username, password, role, name, phone=""):
    if len(password) < 6:
        raise Abort(400, "Password needs at least 6 characters")
    try:
        return db.add_user(req.con, username, password, role, name, phone)
    except sqlite3.IntegrityError:
        raise Abort(400, f"Username '{username}' is already taken")


@route("/students/add", "admin")
def add_student(req):
    if req.method != "POST":
        raise Redirect("/students")
    class_id = req.field("class_id")
    require_class(req, class_id)
    parent_id = req.field("parent_id", required=False)
    if parent_id:
        if not req.one("SELECT 1 FROM users WHERE id=? AND role='parent'", parent_id):
            raise Abort(400, "Parent not found")
    else:
        parent_id = new_login(req, req.field("parent_username"), req.field("parent_password"), "parent",
                              req.field("parent_name"), req.field("parent_phone"))
    uid = new_login(req, req.field("username"), req.field("password"), "student", req.field("name"))
    req.run("INSERT INTO students(user_id,class_id,roll_no,parent_id) VALUES(?,?,?,?)",
            uid, class_id, req.field("roll_no"), parent_id)
    done("/students", "Student added")


# ---------------------------------------------------------------- admin: staff, classes, passwords
@route("/people", "admin")
def people(req):
    if req.method == "POST":
        action = req.field("action")
        if action == "class":
            try:
                req.run("INSERT INTO classes(name) VALUES(?)", req.field("class_name"))
            except sqlite3.IntegrityError:
                raise Abort(400, "This class already exists")
            done("/people", "Class added")
        if action == "teacher":
            chosen = req.form.get("classes", [])
            uid = new_login(req, req.field("username"), req.field("password"), "teacher", req.field("name"),
                            req.field("phone", required=False))
            for cid in chosen:
                require_class(req, cid)
                req.run("INSERT OR IGNORE INTO teacher_classes VALUES(?,?)", uid, cid)
            done("/people", "Teacher added")
        if action == "assign":
            tid, cid = req.field("teacher_id"), req.field("class_id")
            if not req.one("SELECT 1 FROM users WHERE id=? AND role='teacher'", tid):
                raise Abort(400, "Teacher not found")
            require_class(req, cid)
            req.run("INSERT OR IGNORE INTO teacher_classes VALUES(?,?)", tid, cid)
            done("/people", "Class assigned")
        if action == "reset":
            user = req.one("SELECT * FROM users WHERE username=?", req.field("username"))
            password = req.field("password")
            if not user or len(password) < 6:
                raise Abort(400, "Check the username; password needs at least 6 characters")
            req.run("UPDATE users SET pw_hash=? WHERE id=?", db.hash_password(password), user["id"])
            req.run("DELETE FROM sessions WHERE user_id=?", user["id"])
            done("/people", "Password reset")
        raise Abort(400, "Unknown action")
    classes = classes_for(req)
    teachers = req.rows("SELECT u.*, (SELECT group_concat(c.name, ', ') FROM teacher_classes t JOIN classes c "
                        "ON c.id=t.class_id WHERE t.teacher_id=u.id) classes FROM users u WHERE role='teacher'")
    body = card("Teachers", table(["Name", "Username", "Classes"],
                                  [[e(t["name"]), e(t["username"]), e(t["classes"] or "—")] for t in teachers]))
    hidden = lambda a: f'<input type="hidden" name="action" value="{a}">'
    boxes = "".join(f'<label><input type="checkbox" name="classes" value="{c["id"]}" style="display:inline;width:auto">'
                    f' {e(c["name"])}</label>' for c in classes)
    body += card("Add teacher", form(req, "/people", hidden("teacher") + inp("Name", "name") +
                                     inp("Phone", "phone", "tel", required=False) + inp("Username", "username") +
                                     inp("Password (6+)", "password", "password") + boxes, "Add teacher"))
    if teachers and classes:
        body += card("Assign class to teacher", form(req, "/people", hidden("assign") +
                     select("Teacher", "teacher_id", [(t["id"], t["name"]) for t in teachers]) +
                     select("Class", "class_id", [(c["id"], c["name"]) for c in classes]), "Assign"))
    body += card("Add class", form(req, "/people", hidden("class") + inp("Class name", "class_name"), "Add class"))
    body += card("Reset anyone's password", form(req, "/people", hidden("reset") + inp("Username", "username") +
                                                 inp("New password", "password", "password"), "Reset"))
    return page(req, "Staff & Classes", body)


# ---------------------------------------------------------------- admin: fees + WhatsApp
def fee_message(parent, items):
    lines = "\n".join(f"- {i['name']} ({i['class_name']}), {i['month']}: Rs {i['amount']:,}" for i in items)
    total = sum(i["amount"] for i in items)
    return (f"Dear {parent},\nThis is a reminder from {SCHOOL_NAME}. The following fee is pending:\n{lines}\n"
            f"Total: Rs {total:,}\nKindly pay at your earliest. Thank you.")


@route("/fees", "admin")
def fees(req):
    if req.method == "POST":
        month, amount, cid = req.field("month"), req.number("amount", 1), req.field("class_id")
        try:
            dt.datetime.strptime(month, "%Y-%m")
        except ValueError:
            raise Abort(400, "Month must look like 2027-01")
        added = req.run("INSERT OR IGNORE INTO fees(student_id,month,amount) SELECT id,?,? FROM students "
                        "WHERE ?='all' OR class_id=?", month, amount, cid, cid).rowcount
        done("/fees", f"Fee added for {added} students")
    unpaid = req.rows("SELECT f.*, u.name, c.name class_name, p.id parent_id, p.name parent_name, p.phone "
                      "FROM fees f JOIN students s ON s.id=f.student_id JOIN users u ON u.id=s.user_id "
                      "JOIN classes c ON c.id=s.class_id JOIN users p ON p.id=s.parent_id WHERE f.paid=0 "
                      "ORDER BY p.name, p.id, f.month")
    families = {}
    for row in unpaid:
        families.setdefault(row["parent_id"], []).append(row)
    body = ""
    for items in families.values():
        first = items[0]
        rows = [[e(i["name"]), i["month"], f'Rs {i["amount"]:,}',
                 form(req, f'/fees/{i["id"]}/paid', "", "Mark paid", "inline")] for i in items]
        body += card(e(first["parent_name"]),
                     f'<p>{e(first["phone"])} · Total <b>Rs {sum(i["amount"] for i in items):,}</b> '
                     f'{whatsapp_link(first["phone"], fee_message(first["parent_name"], items), "Send fee message")}</p>'
                     + table(["Child", "Month", "Amount", ""], rows))
    body = body or card("", "No unpaid fees. 🎉")
    options = [("all", "All classes")] + [(c["id"], c["name"]) for c in classes_for(req)]
    body += card("Add monthly fee", form(req, "/fees", inp("Month", "month", "month", today()[:7],
                                                           extra='placeholder="YYYY-MM"') +
                 inp("Amount (Rs)", "amount", "number", "2500") + select("For", "class_id", options), "Add fee"))
    return page(req, "Fees", body)


@route(r"/fees/(\d+)/paid", "admin")
def fee_paid(req, fid):
    if req.method == "POST":
        req.run("UPDATE fees SET paid=1 WHERE id=?", fid)
    done("/fees", "Marked as paid")


# ---------------------------------------------------------------- admin: announcements
@route("/news", "admin")
def news(req):
    if req.method == "POST":
        kind = req.field("kind")
        if kind not in ("holiday", "function", "notice"):
            raise Abort(400, "Invalid type")
        req.run("INSERT INTO announcements(kind,title,message,event_date,created) VALUES(?,?,?,?,?)",
                kind, req.field("title"), req.field("message", required=False), req.date("event_date"), today())
        done("/news", "Announcement is now visible to everyone")
    body = card("New announcement", form(req, "/news", select("Type", "kind", [
        ("holiday", "Holiday"), ("function", "Function"), ("notice", "Notice")]) + inp("Title", "title") +
        area("Message", "message") + inp("Date", "event_date", "date", today()), "Publish to everyone"))
    parents = req.rows("SELECT * FROM users WHERE role='parent' ORDER BY name")
    for a in req.rows("SELECT * FROM announcements ORDER BY id DESC LIMIT 10"):
        text = f'{SCHOOL_NAME} - {a["kind"].title()}: {a["title"]} ({a["event_date"]})\n{a["message"]}'
        send = table(["Parent", ""], [[e(p["name"]), whatsapp_link(p["phone"], text, "Send")] for p in parents])
        body += card(e(a["title"]),
                     f'<p>{badge(a["kind"])} {a["event_date"]}<br>{e(a["message"])}</p>'
                     f'<details><summary>Send on WhatsApp</summary>{send}</details>' +
                     form(req, f'/news/{a["id"]}/delete', "", "Remove", "inline danger"))
    return page(req, "Announcements", body)


@route(r"/news/(\d+)/delete", "admin")
def delete_news(req, aid):
    if req.method == "POST":
        req.run("DELETE FROM announcements WHERE id=?", aid)
    done("/news", "Removed")


# ---------------------------------------------------------------- work: assignments, homework, projects, quizzes
def get_work(req, wid):
    w = req.one("SELECT w.*, c.name class_name FROM works w JOIN classes c ON c.id=w.class_id WHERE w.id=?", wid)
    if not w:
        raise Abort(404, "Not found")
    if req.user["role"] == "student":
        if me(req)["class_id"] != w["class_id"]:
            raise Abort(403, "This is not for your class")
    else:
        require_class(req, w["class_id"])
    return w


@route("/work", "teacher", "student")
def work_list(req):
    if req.user["role"] == "student":
        s = me(req)
        works = req.rows("SELECT w.*, s.score, s.submitted FROM works w LEFT JOIN submissions s ON "
                         "s.work_id=w.id AND s.student_id=? WHERE w.class_id=? ORDER BY w.due_date", s["id"],
                         s["class_id"])
        return page(req, "My Work", card("", table(["Title", "Due", "Status"], [
            [f'<a href="/work/{w["id"]}">{e(w["title"])}</a><br>{badge(w["kind"])}', w["due_date"], work_status(w)]
            for w in works])))
    works = req.rows("SELECT w.*, c.name class_name, (SELECT COUNT(*) FROM submissions WHERE work_id=w.id) n "
                     "FROM works w JOIN classes c ON c.id=w.class_id WHERE w.class_id IN "
                     "(SELECT class_id FROM teacher_classes WHERE teacher_id=?) ORDER BY w.id DESC", req.user["id"])
    body = card("Sent work", table(["Title", "Class", "Submitted"], [
        [f'<a href="/work/{w["id"]}">{e(w["title"])}</a><br>{badge(w["kind"])}', e(w["class_name"]), w["n"]]
        for w in works]))
    classes = [(c["id"], c["name"]) for c in classes_for(req)]
    if not classes:
        return page(req, "Class Work", card("", "No class assigned yet. Ask the admin."))
    common = (select("Class", "class_id", classes) + inp("Title", "title") + area("Instructions", "details") +
              inp("Due date", "due_date", "date", today()))
    kinds = [("assignment", "Assignment"), ("homework", "Homework"), ("project", "Project")]
    body += card("Send assignment / homework / project", form(
        req, "/work/add", select("Type", "kind", kinds) + common + inp("Total marks", "total", "number", "10"),
        "Send to class"))
    questions = ""
    for i in range(1, 11):
        fields = (inp("Question", f"q{i}", required=i == 1) + inp("Option A", f"q{i}a", required=i == 1) +
                  inp("Option B", f"q{i}b", required=i == 1) + inp("Option C", f"q{i}c", required=False) +
                  inp("Option D", f"q{i}d", required=False) +
                  select("Correct answer", f"q{i}k", [(x, x) for x in "ABCD"]))
        questions += f'<details {"open" if i == 1 else ""}><summary>Question {i}</summary>{fields}</details>'
    body += card("Give a quiz (auto marked)", form(
        req, "/work/add", '<input type="hidden" name="kind" value="quiz">' + common + questions, "Send quiz"))
    return page(req, "Class Work", body)


@route("/work/add", "teacher")
def work_add(req):
    if req.method != "POST":
        raise Redirect("/work")
    kind, class_id = req.field("kind"), req.field("class_id")
    require_class(req, class_id)
    if kind not in ("assignment", "homework", "project", "quiz"):
        raise Abort(400, "Invalid type")
    questions = []
    if kind == "quiz":
        for i in range(1, 11):
            text = req.field(f"q{i}", required=False)
            if not text:
                continue
            opts = [req.field(f"q{i}{x}", required=False) for x in "abcd"]
            correct = req.field(f"q{i}k")
            if not (opts[0] and opts[1]) or correct not in "ABCD" or not opts["ABCD".index(correct)]:
                raise Abort(400, f"Question {i}: fill options A and B, and pick a correct option that is filled")
            questions.append((text, *opts, correct))
        if not questions:
            raise Abort(400, "Add at least one question")
    total = len(questions) if kind == "quiz" else req.number("total", 1, 1000)
    wid = req.run("INSERT INTO works(class_id,teacher_id,kind,title,details,due_date,total) VALUES(?,?,?,?,?,?,?)",
                  class_id, req.user["id"], kind, req.field("title"), req.field("details", required=False),
                  req.date("due_date"), total).lastrowid
    for q in questions:
        req.run("INSERT INTO questions(work_id,text,a,b,c,d,correct) VALUES(?,?,?,?,?,?,?)", wid, *q)
    done("/work", "Sent to the class")


@route(r"/work/(\d+)", "teacher", "student")
def work_page(req, wid):
    w = get_work(req, wid)
    info = (f'<p>{badge(w["kind"])} {e(w["class_name"])} · Due {w["due_date"]} · {w["total"]} marks</p>'
            f'<p>{e(w["details"])}</p>')
    questions = req.rows("SELECT * FROM questions WHERE work_id=? ORDER BY id", wid)
    if req.user["role"] == "teacher":
        rows = []
        for s in req.rows(STUDENT_SQL + "WHERE students.class_id=? ORDER BY roll_no", w["class_id"]):
            sub = req.one("SELECT * FROM submissions WHERE work_id=? AND student_id=?", wid, s["id"])
            score = "" if not sub or sub["score"] is None else sub["score"]
            if w["kind"] == "quiz":
                mark = badge(f'{score} / {w["total"]}', "green") if sub else badge("Pending", "amber")
            else:
                mark = form(req, f"/work/{wid}/grade", f'<input type="hidden" name="student_id" value="{s["id"]}">'
                            f'<input type="number" name="score" min="0" max="{w["total"]}" value="{score}" '
                            f'required style="width:80px">', "Save", "inline")
            answer = e(sub["answer"]) if sub and w["kind"] != "quiz" else ""
            rows.append([f'{e(s["name"])}<br><small>{answer}</small>', mark])
        return page(req, w["title"], card("", info) + card("Students", table(["Student / answer", "Marks"], rows)))

    s = me(req)
    sub = req.one("SELECT * FROM submissions WHERE work_id=? AND student_id=?", wid, s["id"])
    if req.method == "POST":
        if sub and (w["kind"] == "quiz" or sub["score"] is not None):
            raise Abort(400, "Already submitted")
        if w["kind"] == "quiz":
            score = sum(req.field(f'q{q["id"]}', required=False) == q["correct"] for q in questions)
            answer = ""
        else:
            score, answer = None, req.field("answer")
        req.run("INSERT OR REPLACE INTO submissions VALUES(?,?,?,?,?)", wid, s["id"], answer, score, today())
        done(f"/work/{wid}", "Submitted")
    if sub and sub["score"] is not None:
        action = f'<p>Your score: {badge(str(sub["score"]) + " / " + str(w["total"]), "green")}</p>'
    elif w["kind"] == "quiz":
        fields = ""
        for n, q in enumerate(questions, 1):
            fields += f'<h3>{n}. {e(q["text"])}</h3>' + "".join(
                f'<label><input type="radio" name="q{q["id"]}" value="{x}" required> {e(q[x.lower()])}</label>'
                for x in "ABCD" if q[x.lower()])
        action = form(req, f"/work/{wid}", fields, "Submit quiz")
    else:
        old = f'<p class="muted">Your submitted answer: {e(sub["answer"])}</p>' if sub else ""
        action = old + form(req, f"/work/{wid}", area("Your answer", "answer", True), "Submit")
    return page(req, w["title"], card("", info + action))


@route(r"/work/(\d+)/grade", "teacher")
def grade(req, wid):
    w = get_work(req, wid)
    if req.method == "POST":
        s = get_student(req, req.field("student_id"))
        if s["class_id"] != w["class_id"] or w["kind"] == "quiz":
            raise Abort(400, "Cannot grade this")
        score = req.number("score", 0, w["total"])
        req.run("INSERT INTO submissions VALUES(?,?,'',?,?) ON CONFLICT(work_id,student_id) DO UPDATE SET score=?",
                wid, s["id"], score, today(), score)
    done(f"/work/{wid}", "Marks saved")


# ---------------------------------------------------------------- attendance and results
def class_picker(url, classes, chosen, extra=""):
    return card("", f'<form method="get" action="{url}">' +
                select("Class", "class_id", [(c["id"], c["name"]) for c in classes], chosen) + extra +
                "<button>Open</button></form>")


@route("/attendance", "teacher")
def attendance(req):
    classes = classes_for(req)
    if not classes:
        return page(req, "Attendance", card("", "No class assigned yet."))
    source = req.form if req.method == "POST" else req.query
    class_id = source.get("class_id", [str(classes[0]["id"])])[0]
    require_class(req, class_id)
    day = source.get("day", [today()])[0]
    try:
        day = dt.date.fromisoformat(day).isoformat()
    except ValueError:
        raise Abort(400, "Invalid date")
    if day > today():
        raise Abort(400, "Attendance cannot be marked for a future date")
    pupils = req.rows(STUDENT_SQL + "WHERE students.class_id=? ORDER BY roll_no", class_id)
    if req.method == "POST":
        for s in pupils:
            status = req.field(f's{s["id"]}', required=False, default="Present")
            if status not in COLOURS:
                raise Abort(400, "Invalid status")
            req.run("INSERT OR REPLACE INTO attendance VALUES(?,?,?)", s["id"], day, status)
        done(f"/attendance?class_id={int(class_id)}&day={day}", "Attendance saved")
    saved = {r["student_id"]: r["status"] for r in req.rows("SELECT * FROM attendance WHERE day=?", day)}
    fields = (f'<input type="hidden" name="class_id" value="{e(class_id)}">'
              f'<input type="hidden" name="day" value="{day}">')
    for s in pupils:
        fields += select(f'{e(s["roll_no"])}. {e(s["name"])}', f's{s["id"]}', [(k, k) for k in COLOURS],
                         saved.get(s["id"], "Present"))
    body = class_picker("/attendance", classes, class_id, inp("Date", "day", "date", day))
    body += card(f"Attendance for {day}", form(req, "/attendance", fields, "Save attendance")
                 if pupils else "No students in this class.")
    return page(req, "Attendance", body)


@route("/results", "teacher")
def results(req):
    classes = classes_for(req)
    if not classes:
        return page(req, "Results", card("", "No class assigned yet."))
    source = req.form if req.method == "POST" else req.query
    class_id = source.get("class_id", [str(classes[0]["id"])])[0]
    require_class(req, class_id)
    pupils = req.rows(STUDENT_SQL + "WHERE students.class_id=? ORDER BY roll_no", class_id)
    if req.method == "POST":
        exam, subject = req.field("exam"), req.field("subject")
        total = req.number("total", 1, 1000, float)
        saved = 0
        for s in pupils:
            if req.field(f's{s["id"]}', required=False):
                marks = req.number(f's{s["id"]}', 0, total, float)
                req.run("INSERT OR REPLACE INTO results VALUES(?,?,?,?,?)", s["id"], exam, subject, marks, total)
                saved += 1
        done(f"/results?class_id={int(class_id)}", f"Results saved for {saved} students")
    fields = (f'<input type="hidden" name="class_id" value="{e(class_id)}">' + inp("Exam", "exam", value="Final Term") +
              inp("Subject", "subject") + inp("Total marks", "total", "number", "100"))
    for s in pupils:
        fields += inp(f'{e(s["roll_no"])}. {e(s["name"])} — marks', f's{s["id"]}', "number", required=False,
                      extra='step="0.5" min="0"')
    body = class_picker("/results", classes, class_id)
    body += card("Upload results", form(req, "/results", fields, "Upload") if pupils
                 else "No students in this class.")
    return page(req, "Results", body)
