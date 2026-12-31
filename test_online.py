"""Tests for the online (hosted) setup."""
import os
import tempfile
import unittest

import db
from setup_online import set_admin
from test_app import Client


class OnlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "o.db")

    def tearDown(self):
        self.tmp.cleanup()

    def count(self, sql):
        con = db.connect(self.path)
        try:
            return con.execute(sql).fetchone()[0]
        finally:
            con.close()

    def test_no_default_accounts(self):
        db.init(self.path, demo=False, default_admin=False)
        self.assertEqual(self.count("SELECT COUNT(*) FROM users"), 0)

    def test_admin_setup_and_reset(self):
        self.assertRaises(ValueError, set_admin, self.path, "short")
        set_admin(self.path, "first-strong-pass")
        client = Client(self.path).login("admin", "first-strong-pass")
        set_admin(self.path, "second-strong-pass")
        self.assertEqual(client.request("/")[0], 303)  # old login is signed out
        Client(self.path).login("admin", "second-strong-pass")
        self.assertEqual(self.count("SELECT COUNT(*) FROM users"), 1)

    def test_demo_database_is_refused(self):
        db.init(self.path)
        self.assertRaises(ValueError, set_admin, self.path, "a-strong-password")

    def test_https_cookie_and_header(self):
        set_admin(self.path, "a-strong-password")
        client = Client(self.path, https=True)
        _, _, headers = client.request("/login", {"username": "admin", "password": "a-strong-password"}, csrf=False)
        self.assertIn("; Secure", headers["Set-Cookie"])
        self.assertIn("Strict-Transport-Security", headers)
        _, _, headers = Client(self.path).request("/login")
        self.assertNotIn("Strict-Transport-Security", headers)

    def test_old_login_expires(self):
        set_admin(self.path, "a-strong-password")
        client = Client(self.path).login("admin", "a-strong-password")
        con = db.connect(self.path)
        con.execute("UPDATE sessions SET created='2000-01-01'")
        con.commit()
        con.close()
        self.assertEqual(client.request("/")[0], 303)


if __name__ == "__main__":
    unittest.main()
