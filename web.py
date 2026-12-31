"""A tiny web layer: routing, sessions, CSRF protection and HTML helpers."""
import datetime as dt
import html
import re
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote

import db

SCHOOL_NAME = "Bright Future School"
COUNTRY_CODE = "92"  # used to turn 03xx... numbers into WhatsApp format

SESSION_DAYS = 30

ROUTES = []


class Abort(Exception):
    def __init__(self, status, message=""):
        self.status, self.message = status, message


class Redirect(Exception):
    def __init__(self, url, cookie=None):
        self.url, self.cookie = url, cookie


def route(pattern, *roles):
    """Register a page. No roles = public page."""
    def wrap(fn):
        ROUTES.append((re.compile(f"^{pattern}$"), roles, fn))
        return fn
    return wrap


def e(value):
    return html.escape(str("" if value is None else value), quote=True)


def is_https(environ):
    return environ.get("wsgi.url_scheme") == "https" or environ.get("HTTP_X_FORWARDED_PROTO") == "https"


def oldest_session():
    """Logins older than this date have expired."""
    return (dt.date.today() - dt.timedelta(days=SESSION_DAYS)).isoformat()


class Request:
    def __init__(self, environ, con):
        self.con = con
        self.method = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO", "/")
        self.secure = is_https(environ)
        self.query = parse_qs(environ.get("QUERY_STRING", ""))
        self.form = {}
        if self.method == "POST":
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                raise Abort(400, "Bad request")
            if length > 200_000:
                raise Abort(413, "Form too large")
            self.form = parse_qs(environ["wsgi.input"].read(length).decode("utf-8", "replace"))
        cookie = SimpleCookie(environ.get("HTTP_COOKIE", ""))
        self.token = cookie["sid"].value if "sid" in cookie else None
        self.user = None
        self.csrf = ""
        if self.token:
            row = con.execute("SELECT users.*, sessions.csrf FROM sessions JOIN users ON users.id=sessions.user_id "
                              "WHERE token=? AND sessions.created>=?", (self.token, oldest_session())).fetchone()
            if row:
                self.user, self.csrf = row, row["csrf"]

    def get(self, name, default=""):
        return self.query.get(name, [default])[0].strip()

    def field(self, name, required=True, default=""):
        value = self.form.get(name, [default])[0].strip()
        if required and not value:
            raise Abort(400, f"Please fill in: {name.replace('_', ' ')}")
        return value

    def number(self, name, low=0, high=10_000_000, kind=int):
        try:
            value = kind(self.field(name))
        except ValueError:
            raise Abort(400, f"{name.replace('_', ' ')} must be a number")
        if not low <= value <= high:
            raise Abort(400, f"{name.replace('_', ' ')} must be between {low} and {high}")
        return value

    def date(self, name):
        value = self.field(name)
        try:
            return dt.date.fromisoformat(value).isoformat()
        except ValueError:
            raise Abort(400, "Invalid date")

    def rows(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.con.execute(sql, args).fetchone()

    def run(self, sql, *args):
        return self.con.execute(sql, args)


def csrf_input(req):
    return f'<input type="hidden" name="csrf" value="{e(req.csrf)}">'


def form(req, action, body, button="Save", css=""):
    return (f'<form method="post" action="{action}" class="{css}">{csrf_input(req)}{body}'
            f'<button>{button}</button></form>')


def inp(label, name, kind="text", value="", required=True, extra=""):
    req = "required" if required else ""
    return f'<label>{label}<input type="{kind}" name="{name}" value="{e(value)}" {req} {extra}></label>'


def area(label, name, required=False):
    return f'<label>{label}<textarea name="{name}" rows="3" {"required" if required else ""}></textarea></label>'


def select(label, name, options, chosen=None):
    opts = "".join(f'<option value="{e(v)}" {"selected" if str(v) == str(chosen) else ""}>{e(t)}</option>'
                   for v, t in options)
    return f'<label>{label}<select name="{name}">{opts}</select></label>'


def card(title, body):
    head = f"<h2>{title}</h2>" if title else ""
    return f'<section class="card">{head}{body}</section>'


def table(headers, rows, empty="Nothing here yet."):
    """Cells are raw HTML: escape user text with e() before passing it in."""
    if not rows:
        return f'<p class="muted">{empty}</p>'
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>'


def badge(text, colour="blue"):
    return f'<span class="badge {colour}">{e(text)}</span>'


def whatsapp_link(phone, message, label="WhatsApp"):
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = COUNTRY_CODE + digits[1:]
    if len(digits) < 10:
        return '<span class="muted">No WhatsApp number</span>'
    return (f'<a class="btn wa" target="_blank" rel="noopener" '
            f'href="https://wa.me/{digits}?text={quote(message)}">{label}</a>')


NAV = {
    "admin": [("/", "Home"), ("/students", "Students"), ("/fees", "Fees"), ("/people", "Staff"), ("/news", "News")],
    "teacher": [("/", "Home"), ("/work", "Work"), ("/attendance", "Attendance"), ("/results", "Results"),
                ("/students", "Students")],
    "student": [("/", "Home"), ("/work", "Work"), ("/record", "My Record")],
    "parent": [("/", "My Children")],
}


def banners(req):
    today = dt.date.today().isoformat()
    week_ago = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    # Upcoming events first; past ones stay visible for a week.
    rows = req.rows("SELECT * FROM announcements WHERE event_date>=? ORDER BY event_date LIMIT 4", week_ago)
    out = ""
    for r in rows:
        when = "TODAY" if r["event_date"] == today else r["event_date"]
        out += (f'<div class="banner {r["kind"]} {"today" if r["event_date"] == today else ""}">'
                f'<b>{e(r["kind"].title())} · {when}: {e(r["title"])}</b><span>{e(r["message"])}</span></div>')
    return out


def page(req, title, body):
    header = nav = top = ""
    if req.user:
        header = (f'<header><div><b>{SCHOOL_NAME}</b><small>{e(req.user["name"])} · '
                  f'{e(req.user["role"].title())} Portal</small></div>'
                  f'<nav><a href="/account">Account</a></nav></header>')
        top = banners(req)
        links = "".join(f'<a href="{u}" class="{"on" if u == req.path else ""}">{t}</a>'
                        for u, t in NAV[req.user["role"]])
        nav = f'<footer>{links}</footer>'
    flash = f'<div class="flash">{e(req.get("ok"))}</div>' if req.get("ok") else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            f'<meta name="theme-color" content="#1e3a8a"><link rel="manifest" href="/manifest.json">'
            f'<link rel="icon" href="/icon.svg"><title>{e(title)} · {SCHOOL_NAME}</title>'
            f'<link rel="stylesheet" href="/style.css"></head>'
            f'<body>{header}<main>{top}{flash}<h1>{e(title)}</h1>{body}</main>{nav}</body></html>')


STYLE = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#eef2f9;color:#111827}
header{background:#1e3a8a;color:#fff;padding:12px 16px;display:flex;justify-content:space-between;align-items:center}
header small{display:block;opacity:.8}header a{color:#fff}
main{max-width:720px;margin:auto;padding:12px 12px 90px}h1{font-size:1.35rem;margin:8px 0 12px}
h2{font-size:1.05rem;margin:0 0 10px}h3{font-size:.95rem;margin:14px 0 6px}
.card{background:#fff;border-radius:14px;padding:14px;margin-bottom:12px;box-shadow:0 1px 4px #0001}
.banner{border-radius:12px;padding:10px 14px;margin-bottom:8px;background:#dbeafe;border-left:6px solid #2563eb}
.banner span{display:block;font-size:.9rem}.banner.holiday{background:#dcfce7;border-color:#16a34a}
.banner.function{background:#fef3c7;border-color:#d97706}.banner.today{outline:2px solid #dc2626}
.flash{background:#16a34a;color:#fff;border-radius:10px;padding:10px 14px;margin-bottom:8px}
label{display:block;font-size:.85rem;font-weight:600;margin-bottom:10px}
input,select,textarea{display:block;width:100%;padding:11px;border:1px solid #cbd5e1;border-radius:9px;font:inherit;margin-top:4px;background:#fff}
input[type=radio]{display:inline;width:auto;margin:0 8px 0 0}
button,.btn{display:inline-block;background:#1d4ed8;color:#fff;border:0;border-radius:9px;padding:11px 16px;font:inherit;font-weight:600;text-decoration:none;cursor:pointer}
form>button{width:100%}form.inline{display:inline}form.inline>button{width:auto;padding:6px 10px;font-size:.8rem}
.btn.wa{background:#15803d;padding:7px 11px;font-size:.85rem}button.danger,form.danger>button{background:#b91c1c}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:.88rem}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid #e5e7eb;vertical-align:middle}
.badge{border-radius:20px;padding:2px 9px;font-size:.75rem;font-weight:700;background:#dbeafe;color:#1e3a8a;white-space:nowrap}
.badge.green{background:#dcfce7;color:#166534}.badge.red{background:#fee2e2;color:#991b1b}.badge.amber{background:#fef3c7;color:#92400e}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:12px}
.stat{background:#fff;border-radius:14px;padding:14px;text-decoration:none;color:inherit}
.stat b{display:block;font-size:1.6rem;color:#1d4ed8}.muted{color:#6b7280;font-size:.88rem}
details{margin-bottom:8px}summary{cursor:pointer;font-weight:700;color:#1d4ed8;padding:6px 0}
footer{position:fixed;bottom:0;left:0;right:0;background:#fff;border-top:1px solid #e5e7eb;display:flex;justify-content:space-around;padding:6px 2px calc(6px + env(safe-area-inset-bottom))}
footer a{flex:1;text-align:center;padding:10px 2px;font-size:.78rem;text-decoration:none;color:#475569;font-weight:600;border-radius:9px}
footer a.on{background:#dbeafe;color:#1e3a8a}
"""
