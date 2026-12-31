"""Build preview.html: a single offline file showing every screen of the app with sample data.

Run:  python make_preview.py
"""
import json
import os
import re
import tempfile

import db
from test_app import Client
from web import SCHOOL_NAME, STYLE

LOGINS = {"Admin": ("admin", "admin123"), "Teacher": ("teacher1", "teacher123"),
          "Parent": ("parent1", "parent123"), "Student": ("ali", "student123")}

TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ - Preview</title>
<style>__STYLE__
#bar{position:sticky;top:0;z-index:5;background:#111827;color:#fff;padding:8px;text-align:center;font-size:.8rem}
#bar button{padding:6px 11px;margin:4px 2px;background:#374151;font-size:.82rem}
#bar button.on{background:#2563eb}
#toast{position:fixed;left:12px;right:12px;bottom:80px;background:#111827;color:#fff;padding:12px;border-radius:10px;
white-space:pre-line;display:none;z-index:9;max-width:600px;margin:auto}
</style></head><body>
<div id="bar">DEMO PREVIEW with sample data &middot; nothing is saved<br><span id="roles"></span></div>
<div id="screen"></div><div id="toast"></div>
<script>
const PAGES = __PAGES__;
const screen = document.getElementById('screen'), toastBox = document.getElementById('toast');
let role = 'Parent', timer;
function toast(text) {
  toastBox.textContent = text; toastBox.style.display = 'block';
  clearTimeout(timer); timer = setTimeout(() => toastBox.style.display = 'none', 6000);
}
function show(url) {
  if (!(url in PAGES[role])) return toast('This screen works in the real Python app.');
  screen.innerHTML = PAGES[role][url]; scrollTo(0, 0);
}
function pick(name) {
  role = name;
  for (const b of document.querySelectorAll('#roles button')) b.classList.toggle('on', b.textContent === name);
  show('/');
}
for (const name of Object.keys(PAGES)) {
  const b = document.createElement('button'); b.textContent = name; b.onclick = () => pick(name);
  document.getElementById('roles').append(b);
}
screen.addEventListener('click', ev => {
  const a = ev.target.closest('a'); if (!a) return;
  ev.preventDefault();
  const href = a.getAttribute('href');
  if (href.startsWith('https://wa.me/'))
    toast('In the real app WhatsApp opens with this message:\\n\\n' + new URL(href).searchParams.get('text'));
  else show(href);
});
screen.addEventListener('submit', ev => {
  ev.preventDefault();
  const q = ev.target.querySelector('input[name=q]');
  if (!q) return toast('Demo only. Run the Python app to save data.');
  const word = q.value.trim().toLowerCase();
  const rows = screen.querySelectorAll('main table tr');
  if (role === 'Parent') {
    for (const card of screen.querySelectorAll('main section.card'))
      if (card.querySelector('h2'))
        card.hidden = !(card.querySelector('h2').textContent + card.querySelector('p').textContent)
          .toLowerCase().includes(word);
  } else rows.forEach((r, i) => { if (i) r.hidden = !r.textContent.toLowerCase().includes(word); });
});
pick('Parent');
</script></body></html>
"""


def capture(client):
    """Follow every menu link for one user and keep the visible part of each page."""
    pages, queue = {}, ["/"]
    while queue:
        url = queue.pop(0)
        if url in pages:
            continue
        status, html, _ = client.request(url)
        if status != 200:
            continue
        pages[url] = re.search(r"<body>(.*)</body>", html, re.S).group(1)
        queue += [u for u in re.findall(r'<a [^>]*href="(/[^"]*)"', pages[url]) if u not in pages]
    return pages


def build(output):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "preview.db")
        db.init(path)
        pages = {role: capture(Client(path).login(*login)) for role, login in LOGINS.items()}
    data = json.dumps(pages).replace("</", "<\\/")  # keep the JSON safe inside <script>
    with open(output, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__TITLE__", SCHOOL_NAME).replace("__STYLE__", STYLE).replace("__PAGES__", data))
    return {role: len(p) for role, p in pages.items()}


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    print(build(os.path.join(here, "preview.html")))
