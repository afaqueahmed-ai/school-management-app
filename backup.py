"""Save a safe copy of the database. Run:  python3 backup.py"""
import datetime as dt
import os
import sqlite3
import sys

from app import BASE, DB_PATH

if not os.path.exists(DB_PATH):
    sys.exit("No database yet.")
folder = os.path.join(BASE, "backups")
os.makedirs(folder, exist_ok=True)
target = os.path.join(folder, f"school-{dt.datetime.now():%Y%m%d-%H%M%S}.db")
source, copy = sqlite3.connect(DB_PATH), sqlite3.connect(target)
source.backup(copy)
copy.close()
source.close()
print("Backup saved:", target)
