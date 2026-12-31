"""Entry point for online hosting (PythonAnywhere or any WSGI server).

Run setup_online.py once before starting the site.
"""
import os
import time

# Servers usually run on UTC; "today" must follow the school's own clock.
os.environ["TZ"] = os.environ.get("SCHOOL_TZ", "Asia/Karachi")
if hasattr(time, "tzset"):  # not available on Windows
    time.tzset()

import db  # noqa: E402
from app import DB_PATH, application  # noqa: E402,F401

db.init(DB_PATH, demo=False, default_admin=False)
