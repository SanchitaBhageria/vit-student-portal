"""SQLite helpers. All data is stored persistently in instance/portal.db."""
import os
import sqlite3

from flask import current_app, g

from common import stamp

DEFAULT_SETTINGS = {
    "shuttle_timing": "Shuttle service runs after 8:30 AM (exact start time, end time and breaks to be confirmed).",
    "shuttle_note": "Not live GPS tracking. Timings and stops are maintained by the portal admin.",
    "data_notice": "",
}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    with app.app_context():
        db = get_db()
        with open(os.path.join(app.root_path, "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())
        for key, value in DEFAULT_SETTINGS.items():
            db.execute("INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                       (key, value, stamp()))
        db.commit()


def q(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def setting(key, default=""):
    row = q("SELECT value FROM settings WHERE key = ?", (key,), one=True)
    return row["value"] if row and row["value"] is not None else default
