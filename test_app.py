"""Run:  python -m unittest -v"""
import datetime as dt
import io
import os
import re
import tempfile
import unittest
from urllib.parse import urlencode

import db
from app import application

TODAY = dt.date.today().isoformat()


class Client:
    def __init__(self, path, https=False):
        self.db, self.cookie, self.csrf, self.https = path, "", "", https

    def request(self, url, data=None, csrf=True):
        path, _, query = url.partition("?")
        if data is not None and csrf:
            data = {"csrf": self.csrf, **data}
        body = urlencode(data or {}, doseq=True).encode()
        env = {"REQUEST_METHOD": "GET" if data is None else "POST", "PATH_INFO": path, "QUERY_STRING": query,
               "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body), "HTTP_COOKIE": self.cookie,
               "school.db": self.db,
               "wsgi.url_scheme": "https" if self.https else "http"}
        out = {}
        chunks = application(env, lambda s, h: out.update(status=int(s.split()[0]), headers=dict(h)))
        if "Set-Cookie" in out["headers"]:
            self.cookie = out["headers"]["Set-Cookie"].split(";")[0]
        return out["status"], b"".join(chunks).decode(), out["headers"]

    def login(self, user, password):
        status, _, _ = self.request("/login", {"username": user, "password": password}, csrf=False)
        assert status == 303, f"login failed for {user}"
        found = re.search(r'name="csrf" value="([^"]+)"', self.request("/account")[1])
        self.csrf = found.group(1)
        return self


class AppTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "t.db")
        db.init(self.path)
        self.admin = Client(self.path).login("admin", "admin123")
        self.teacher = Client(self.path).login("teacher1", "teacher123")
        self.parent = Client(self.path).login("parent1", "parent123")
        self.student = Client(self.path).login("ali", "student123")

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, sql, *args):
        con = db.connect(self.path)
        try:
            return con.execute(sql, args).fetchone()
        finally:
            con.close()

    def ok(self, client, url, data=None):
        status, body, headers = client.request(url, data)
        self.assertEqual(status, 200 if data is None else 303, f"{url}: {body[-600:]}")
        return body

    def test_every_menu_page_opens(self):
        pages = {self.admin: ["/", "/students", "/fees", "/people", "/news", "/student/1", "/account"],
                 self.teacher: ["/", "/work", "/work/1", "/work/4", "/attendance", "/results", "/students"],
                 self.student: ["/", "/work", "/work/1", "/work/4", "/record"],
                 self.parent: ["/", "/student/1"]}
        for client, urls in pages.items():
            for url in urls:
                self.ok(client, url)

    def test_parent_sees_all_six_children_and_can_search(self):
        body = self.ok(self.parent, "/")
        self.assertIn("Showing 6 of 6", body)
        self.assertIn("Fatima Ahmed", body)
        self.assertIn("Showing 1 of 6", self.ok(self.parent, "/?q=class+8"))
        self.assertIn("Showing 1 of 6", self.ok(self.parent, "/?q=ayesha"))

    def test_permissions(self):
        self.ok(self.admin, "/students/add", {
            "name": "Other Child", "class_id": "1", "roll_no": "9", "username": "other", "password": "secret1",
            "parent_id": "", "parent_name": "Other Dad", "parent_phone": "03111111111",
            "parent_username": "otherdad", "parent_password": "secret1"})
        other = self.q("SELECT MAX(id) FROM students")[0]
        self.assertEqual(self.parent.request(f"/student/{other}")[0], 403)
        self.assertEqual(self.student.request("/student/2")[0], 403)
        for client, url in [(self.parent, "/fees"), (self.student, "/attendance"), (self.teacher, "/news"),
                            (self.student, "/students")]:
            self.assertEqual(client.request(url)[0], 403, url)
        self.assertEqual(Client(self.path).request("/")[0], 303)
        self.assertEqual(self.admin.request("/news/1/delete", {"csrf": "wrong"}, csrf=False)[0], 403)

    def test_announcement_reaches_everyone_and_is_escaped(self):
        self.ok(self.admin, "/news", {"kind": "holiday", "title": "Eid <b>Break</b>", "message": "Closed",
                                      "event_date": TODAY})
        for client in (self.admin, self.teacher, self.parent, self.student):
            body = self.ok(client, "/")
            self.assertIn("TODAY: Eid &lt;b&gt;Break&lt;/b&gt;", body)

    def test_fee_whatsapp_and_paid(self):
        body = self.ok(self.admin, "/fees")
        self.assertIn("https://wa.me/923000000000?text=Dear%20Mr.%20Ahmed%20Khan", body)
        before = self.q("SELECT COUNT(*) FROM fees WHERE paid=0")[0]
        self.ok(self.admin, "/fees/1/paid", {})
        self.assertEqual(self.q("SELECT COUNT(*) FROM fees WHERE paid=0")[0], before - 1)
        self.ok(self.admin, "/fees", {"month": "2099-01", "amount": "3000", "class_id": "all"})
        self.assertEqual(self.q("SELECT COUNT(*) FROM fees WHERE month='2099-01'")[0], 6)

    def test_teacher_work_quiz_attendance_results(self):
        cls = self.q("SELECT class_id FROM students WHERE id=1")[0]
        self.ok(self.teacher, "/work/add", {"kind": "quiz", "class_id": cls, "title": "Maths quiz",
                                            "due_date": TODAY, "q1": "2+2?", "q1a": "3", "q1b": "4", "q1k": "B"})
        quiz = self.q("SELECT MAX(id) FROM works")[0]
        question = self.q("SELECT id FROM questions WHERE work_id=?", quiz)[0]
        self.ok(self.student, f"/work/{quiz}", {f"q{question}": "B"})
        self.assertEqual(self.q("SELECT score FROM submissions WHERE work_id=?", quiz)[0], 1)
        self.assertEqual(self.student.request(f"/work/{quiz}", {f"q{question}": "A"})[0], 400)

        self.ok(self.student, "/work/1", {"answer": "My school is great"})
        self.assertIn("My school is great", self.ok(self.teacher, "/work/1"))
        self.ok(self.teacher, "/work/1/grade", {"student_id": "1", "score": "18"})
        self.assertIn("18 / 20", self.ok(self.parent, "/"))
        self.assertEqual(self.teacher.request("/work/1/grade", {"student_id": "1", "score": "99"})[0], 400)

        self.ok(self.teacher, "/attendance", {"class_id": cls, "day": TODAY, "s1": "Leave"})
        self.assertEqual(self.q("SELECT status FROM attendance WHERE student_id=1 AND day=?", TODAY)[0], "Leave")
        self.ok(self.teacher, "/results", {"class_id": cls, "exam": "Final", "subject": "Urdu", "total": "100",
                                           "s1": "88"})
        self.assertIn("88 / 100", self.ok(self.parent, "/"))

    def test_admin_adds_teacher_class_and_resets_password(self):
        self.ok(self.admin, "/people", {"action": "class", "class_name": "Class 2"})
        cid = self.q("SELECT id FROM classes WHERE name='Class 2'")[0]
        self.ok(self.admin, "/people", {"action": "teacher", "name": "Miss Sara", "username": "sara",
                                        "password": "sara123", "classes": [cid]})
        sara = Client(self.path).login("sara", "sara123")
        self.assertEqual(sara.request("/work/1")[0], 403)
        self.assertEqual(sara.request("/student/1")[0], 403)
        self.ok(self.admin, "/people", {"action": "reset", "username": "sara", "password": "newpass1"})
        self.assertEqual(sara.request("/")[0], 303)
        Client(self.path).login("sara", "newpass1")

    def test_edit_and_delete_student(self):
        self.ok(self.admin, "/student/6/edit", {"name": "Fatima A.", "class_id": "1", "roll_no": "106",
                                                "phone": "03222222222"})
        self.assertIn("923222222222", self.ok(self.admin, "/fees"))
        self.ok(self.admin, "/student/6/delete", {})
        self.assertIn("Showing 5 of 5", self.ok(self.parent, "/"))


if __name__ == "__main__":
    unittest.main()
