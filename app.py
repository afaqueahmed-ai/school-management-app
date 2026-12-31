"""School Management Mobile App. Run:  python app.py"""
import json
import os
import secrets
import socket
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

import db
import views  # noqa: F401  (registers the pages)
from web import ROUTES, SCHOOL_NAME, Abort, Redirect, Request, e, is_https, page

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SCHOOL_DB", os.path.join(BASE, "data", "school.db"))
PORT = int(os.environ.get("PORT", "8000"))

ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="96" '
        'fill="#1e3a8a"/><path fill="#fff" d="M256 120 48 210l208 90 160-69v105h32V210zM128 290v70c70 60 186 60 '
        '256 0v-70l-128 56z"/></svg>')
MANIFEST = json.dumps({"name": SCHOOL_NAME, "short_name": "School", "start_url": "/", "display": "standalone",
                       "background_color": "#eef2f9", "theme_color": "#1e3a8a",
                       "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]})


def respond(start_response, status, body, content_type="text/html; charset=utf-8", headers=()):
    data = body.encode()
    start_response(status, [("Content-Type", content_type), ("Content-Length", str(len(data))),
                            ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), *headers])
    return [data]


def handle(req):
    for pattern, roles, view in ROUTES:
        match = pattern.match(req.path)
        if not match:
            continue
        if roles:
            if not req.user:
                raise Redirect("/login")
            if req.user["role"] not in roles:
                raise Abort(403, "This page is not for your portal")
            if req.method == "POST" and not secrets.compare_digest(
                    req.form.get("csrf", [""])[0].encode(), req.csrf.encode()):
                raise Abort(403, "Page expired. Go back, refresh and try again.")
        return view(req, *match.groups())
    raise Abort(404, "Page not found")


def application(environ, start_response):
    if is_https(environ):  # tell browsers to keep using HTTPS
        plain_start = start_response

        def start_response(status, headers):
            return plain_start(status, headers + [("Strict-Transport-Security", "max-age=31536000")])

    from web import STYLE
    path = environ.get("PATH_INFO", "/")
    if path == "/style.css":
        return respond(start_response, "200 OK", STYLE, "text/css")
    if path == "/icon.svg":
        return respond(start_response, "200 OK", ICON, "image/svg+xml")
    if path == "/manifest.json":
        return respond(start_response, "200 OK", MANIFEST, "application/manifest+json")

    con = db.connect(environ.get("school.db", DB_PATH))
    try:
        req = None
        try:
            req = Request(environ, con)
            body = handle(req)
            con.commit()
            return respond(start_response, "200 OK", body, headers=[("Cache-Control", "no-store")])
        except Redirect as r:
            con.commit()
            headers = [("Location", r.url)] + ([("Set-Cookie", r.cookie)] if r.cookie else [])
            return respond(start_response, "303 See Other", "", headers=headers)
        except Abort as a:
            con.rollback()
            text = f'<section class="card">{e(a.message)}<p><a href="/">Back to home</a></p></section>'
            html = page(req, "Oops", text) if req else e(a.message)
            return respond(start_response, f"{a.status} Error", html)
    finally:
        con.close()


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    demo = "--empty" not in sys.argv
    db.init(DB_PATH, demo=demo)
    host = os.environ.get("HOST", "0.0.0.0")
    with make_server(host, PORT, application, server_class=Server) as httpd:
        print(f"\n{SCHOOL_NAME} app is running.")
        print(f"  On this computer:     http://localhost:{PORT}")
        if host == "0.0.0.0":
            print(f"  On phone (same WiFi): http://{local_ip()}:{PORT}")
        print("  Press Ctrl+C to stop.\n", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
