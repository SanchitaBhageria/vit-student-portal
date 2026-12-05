"""Admin area: login/logout and add/edit/delete for every module.

Every write route here requires an authenticated admin session (plus the CSRF check in app.py).
Table and column names come only from the TABLES whitelist below, never from user input.
"""
import secrets
import sqlite3
import time
from datetime import datetime
from functools import wraps

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from common import DAYS, OUTLET_TYPES, SUBJECTS, TIME_RE, stamp
from db import get_db, q

bp = Blueprint("admin", __name__, url_prefix="/admin")

_FAILED_LOGINS = {}          # ip -> [timestamps]; simple brute-force protection
_DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


class F:
    """Form field definition."""

    def __init__(self, name, label, kind="text", required=False, options=None, fk=None, help=""):
        self.name, self.label, self.kind = name, label, kind
        self.required, self.options, self.fk, self.help = required, options, fk, help


TABLES = {
    # ---- Teachers
    "courses": dict(label="Courses", module="Teachers", order="code", list=["code", "name"], fields=[
        F("code", "Course code", required=True), F("name", "Course name", required=True)]),
    "faculty": dict(label="Faculty", module="Teachers", order="name", stamp=True,
                    list=["name", "school", "cabin", "updated_at"], fields=[
        F("name", "Full name", required=True),
        F("school", "Department / School"),
        F("cabin", "Cabin / room number"),
        F("email", "Official VIT email", help="Official address only - never a private email."),
        F("phone", "Official contact number", help="Only if publicly provided by VIT. Never a personal phone."),
        F("office_hours", "Consultation / office hours", "textarea"),
        F("source", "Source of this information", help="e.g. official VIT faculty page")]),
    "faculty_courses": dict(label="Faculty - course assignments", module="Teachers", order="id",
                            list=["faculty_id", "course_id", "branch", "semester", "section"], fields=[
        F("faculty_id", "Faculty", "fk", required=True, fk=("faculty", "name")),
        F("course_id", "Course", "fk", required=True, fk=("courses", "code || ' - ' || name")),
        F("branch", "Branch"), F("semester", "Semester"), F("section", "Section / slot")]),
    # ---- Library
    "books": dict(label="Books", module="Library", order="title", stamp=True,
                  list=["title", "author", "subject", "available_copies", "total_copies", "updated_at"], fields=[
        F("title", "Title", required=True), F("author", "Author"),
        F("subject", "Subject", "select", required=True, options=SUBJECTS),
        F("publisher", "Publisher"), F("edition", "Edition"), F("isbn", "ISBN"),
        F("total_copies", "Total copies", "int", required=True),
        F("available_copies", "Available copies", "int", required=True),
        F("location", "Shelf / floor / rack"),
        F("earliest_return", "Earliest expected return date", "date",
          help="Only from reliable library records. Leave empty if unknown.")]),
    # ---- Canteen
    "outlets": dict(label="Food outlets", module="Canteen", order="name", stamp=True,
                    list=["name", "outlet_type", "area", "hours"], fields=[
        F("name", "Outlet name", required=True),
        F("outlet_type", "Outlet type", "select", required=True, options=OUTLET_TYPES),
        F("area", "Campus area", help="e.g. SJT, PRP - use the same spelling each time so filters work."),
        F("location_detail", "Exact location"), F("hours", "Opening hours")]),
    "menu_items": dict(label="Menu items", module="Canteen", order="name", stamp=True,
                       list=["outlet_id", "name", "price", "is_veg", "updated_at"], fields=[
        F("outlet_id", "Outlet", "fk", required=True, fk=("outlets", "name || ' (' || IFNULL(area, '-') || ')'")),
        F("name", "Item name", required=True), F("price", "Price (Rs)", "number"),
        F("is_veg", "Vegetarian", "bool")]),
    # ---- Labs & classrooms
    "labs": dict(label="Labs", module="Labs & Classrooms", order="lab_type", stamp=True,
                 list=["lab_type", "building", "room", "updated_at"], fields=[
        F("lab_type", "Lab type", required=True, help="e.g. Python Lab, Chemistry Lab"),
        F("building", "Building", required=True), F("room", "Room number", required=True),
        F("source", "Schedule source", help="Where the booking schedule comes from")]),
    "lab_slots": dict(label="Lab bookings", module="Labs & Classrooms", order="lab_id", touch="labs:lab_id",
                      list=["lab_id", "day", "start_time", "end_time", "label"], fields=[
        F("lab_id", "Lab", "fk", required=True, fk=("labs", "lab_type || ' - ' || building || ' ' || room")),
        F("day", "Day", "select", required=True, options=DAYS),
        F("start_time", "Start", "time", required=True), F("end_time", "End", "time", required=True),
        F("label", "Booked for", help="e.g. course / batch")]),
    "classrooms": dict(label="Classrooms", module="Labs & Classrooms", order="building", stamp=True,
                       list=["building", "room", "access_verified", "updated_at"], fields=[
        F("building", "Building", required=True), F("room", "Room number", required=True),
        F("access_verified", "Students verified as allowed to use this room when free", "bool"),
        F("source", "Timetable source")]),
    "class_slots": dict(label="Classroom timetable", module="Labs & Classrooms", order="classroom_id",
                        touch="classrooms:classroom_id",
                        list=["classroom_id", "day", "start_time", "end_time", "label"], fields=[
        F("classroom_id", "Classroom", "fk", required=True, fk=("classrooms", "building || ' ' || room")),
        F("day", "Day", "select", required=True, options=DAYS),
        F("start_time", "Start", "time", required=True), F("end_time", "End", "time", required=True),
        F("label", "Class / course")]),
    # ---- Transport
    "shuttle_stops": dict(label="Shuttle stops", module="Transport", order="position",
                          list=["position", "name", "note"], fields=[
        F("name", "Stop name", required=True),
        F("position", "Order in loop", "int", required=True, help="1 = Main Gate (start), then 2, 3, ..."),
        F("note", "Note")]),
    "arrival_reports": dict(label="Student arrival reports", module="Transport", order="created_ts DESC",
                            readonly=True, list=["stop_id", "created_at"], fields=[
        F("stop_id", "Stop", "fk", fk=("shuttle_stops", "name")), F("created_at", "Reported at")]),
    # ---- Site
    "settings": dict(label="Site settings", module="Site", order="key", stamp=True,
                     list=["key", "value", "updated_at"], fields=[
        F("key", "Key", required=True,
          help="shuttle_timing, shuttle_note, data_notice (empty data_notice hides the banner)"),
        F("value", "Value", "textarea")]),
}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        aid = session.get("admin_id")
        if not aid or not q("SELECT 1 FROM admins WHERE id = ?", (aid,), one=True):
            session.pop("admin_id", None)
            flash("Please log in as admin.", "info")
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)
    return wrapped


def _spec(table):
    spec = TABLES.get(table)
    if not spec:
        abort(404)
    return spec


def _fk_options(field):
    table, label_sql = field.fk
    return q(f"SELECT id, {label_sql} AS label FROM {table} ORDER BY label")


# --------------------------------------------------------------------------- auth
@bp.route("/login", methods=["GET", "POST"])
def login():
    has_admin = q("SELECT COUNT(*) FROM admins", one=True)[0] > 0
    if session.get("admin_id"):
        return redirect(url_for("admin.dashboard"))
    if request.method == "POST" and has_admin:
        ip = request.remote_addr or "?"
        now = time.time()
        recent = [t for t in _FAILED_LOGINS.get(ip, []) if t > now - 900]
        if len(recent) >= 5:
            flash("Too many failed attempts. Please wait 15 minutes.", "error")
        else:
            row = q("SELECT * FROM admins WHERE username = ?", (request.form.get("username", "").strip(),), one=True)
            ok = check_password_hash(row["password_hash"] if row else _DUMMY_HASH, request.form.get("password", ""))
            if row and ok:
                session.clear()
                session["admin_id"] = row["id"]
                session["admin_name"] = row["username"]
                session["csrf"] = secrets.token_urlsafe(32)
                session.permanent = True
                _FAILED_LOGINS.pop(ip, None)
                flash(f"Welcome, {row['username']}!", "success")
                return redirect(url_for("admin.dashboard"))
            recent.append(now)
            flash("Invalid username or password.", "error")
        _FAILED_LOGINS[ip] = recent
    return render_template("admin/login.html", has_admin=has_admin)


@bp.post("/logout")
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect(url_for("index"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    if request.method == "POST":
        row = q("SELECT * FROM admins WHERE id = ?", (session["admin_id"],), one=True)
        new, confirm = request.form.get("new", ""), request.form.get("confirm", "")
        if not check_password_hash(row["password_hash"], request.form.get("current", "")):
            flash("Current password is wrong.", "error")
        elif len(new) < 10:
            flash("New password must be at least 10 characters.", "error")
        elif new != confirm:
            flash("New passwords do not match.", "error")
        else:
            db = get_db()
            db.execute("UPDATE admins SET password_hash = ? WHERE id = ?", (generate_password_hash(new), row["id"]))
            db.commit()
            flash("Password changed.", "success")
            return redirect(url_for("admin.dashboard"))
    return render_template("admin/password.html")


# --------------------------------------------------------------------------- dashboard + CRUD
@bp.get("/")
@login_required
def dashboard():
    groups = {}
    for name, spec in TABLES.items():
        count = q(f"SELECT COUNT(*) FROM {name}", one=True)[0]
        groups.setdefault(spec["module"], []).append((name, spec["label"], count))
    return render_template("admin/dashboard.html", groups=groups)


@bp.get("/t/<table>")
@login_required
def list_rows(table):
    spec = _spec(table)
    term = request.args.get("q", "").strip()
    sql, args = f"SELECT rowid AS id, * FROM {table}", []
    text_cols = [c for c in spec["list"] if next((f for f in spec["fields"] if f.name == c and f.kind in
                                                  ("text", "textarea", "select")), None)]
    if term and text_cols:
        sql += " WHERE " + " OR ".join(f"{c} LIKE ?" for c in text_cols)
        args = [f"%{term}%"] * len(text_cols)
    rows = q(sql + f" ORDER BY {spec['order']} LIMIT 500", args)
    fk_labels = {f.name: {r["id"]: r["label"] for r in _fk_options(f)} for f in spec["fields"] if f.kind == "fk"}
    fields = {f.name: f for f in spec["fields"]}
    return render_template("admin/list.html", table=table, spec=spec, rows=rows, fk_labels=fk_labels,
                           fields=fields, term=term)


def _parse_form(spec):
    data, errors = {}, []
    for f in spec["fields"]:
        raw = request.form.get(f.name, "").strip()
        if f.kind == "bool":
            data[f.name] = 1 if request.form.get(f.name) else 0
            continue
        if not raw:
            if f.required:
                errors.append(f"{f.label} is required.")
            data[f.name] = None
            continue
        try:
            if f.kind == "int":
                value = int(raw)
                if value < 0:
                    raise ValueError
            elif f.kind == "number":
                value = round(float(raw), 2)
                if value < 0:
                    raise ValueError
            elif f.kind == "date":
                datetime.strptime(raw, "%Y-%m-%d")
                value = raw
            elif f.kind == "time":
                if not TIME_RE.match(raw):
                    raise ValueError
                value = raw
            elif f.kind == "select":
                if raw not in f.options:
                    raise ValueError
                value = raw
            elif f.kind == "fk":
                value = int(raw)
                if not q(f"SELECT 1 FROM {f.fk[0]} WHERE id = ?", (value,), one=True):
                    raise ValueError
            else:
                value = raw[:2000]
        except ValueError:
            errors.append(f"{f.label} is not valid.")
            value = raw
        data[f.name] = value
    # module-specific checks
    if not errors:
        if "available_copies" in data and data["available_copies"] > data["total_copies"]:
            errors.append("Available copies cannot be more than total copies.")
        if "start_time" in data and data["end_time"] <= data["start_time"]:
            errors.append("End time must be after start time.")
        if data.get("email") and "@" not in data["email"]:
            errors.append("Email address looks invalid.")
    return data, errors


def _touch_parent(spec, data):
    """When a schedule slot changes, refresh the parent room's 'last updated' time."""
    if spec.get("touch") and data:
        parent, col = spec["touch"].split(":")
        get_db().execute(f"UPDATE {parent} SET updated_at = ? WHERE id = ?", (stamp(), data.get(col)))


@bp.route("/t/<table>/new", methods=["GET", "POST"])
@bp.route("/t/<table>/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def edit_row(table, rid=None):
    spec = _spec(table)
    if spec.get("readonly"):
        abort(404)
    row = None
    if rid is not None:
        row = q(f"SELECT * FROM {table} WHERE rowid = ?", (rid,), one=True) or abort(404)
    values = dict(row) if row else {}
    if request.method == "POST":
        data, errors = _parse_form(spec)
        values = {**values, **data}
        if not errors:
            if spec.get("stamp"):
                data["updated_at"] = stamp()
            cols = list(data)
            db = get_db()
            try:
                if row:
                    db.execute(f"UPDATE {table} SET {', '.join(c + ' = ?' for c in cols)} WHERE rowid = ?",
                               [data[c] for c in cols] + [rid])
                else:
                    db.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                               [data[c] for c in cols])
                _touch_parent(spec, data)
                db.commit()
                flash("Saved.", "success")
                return redirect(url_for("admin.list_rows", table=table))
            except sqlite3.IntegrityError:
                db.rollback()
                errors.append("This conflicts with an existing record (for example, a duplicate code or key).")
        for e in errors:
            flash(e, "error")
    fk_opts = {f.name: _fk_options(f) for f in spec["fields"] if f.kind == "fk"}
    return render_template("admin/form.html", table=table, spec=spec, values=values, fk_opts=fk_opts, rid=rid)


@bp.post("/t/<table>/<int:rid>/delete")
@login_required
def delete_row(table, rid):
    spec = _spec(table)
    if table == "settings":
        flash("Settings cannot be deleted - set the value to empty instead.", "error")
        return redirect(url_for("admin.list_rows", table=table))
    row = q(f"SELECT * FROM {table} WHERE id = ?", (rid,), one=True) or abort(404)
    db = get_db()
    db.execute(f"DELETE FROM {table} WHERE id = ?", (rid,))
    _touch_parent(spec, dict(row))
    db.commit()
    flash("Deleted.", "success")
    return redirect(url_for("admin.list_rows", table=table))
