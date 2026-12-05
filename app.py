"""VIT Student Portal - Flask application.

Run locally:   flask --app app run --debug
Create admin:  flask --app app create-admin
Demo data:     flask --app app seed-demo
"""
import hashlib
import os
import secrets
import time
from datetime import timedelta

import click
from flask import (Flask, abort, current_app, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import generate_password_hash

from admin import bp as admin_bp
from common import DAYS, OUTLET_TYPES, SUBJECTS, TIME_RE, now_ist, stamp
from db import close_db, get_db, init_db, q, setting

LIBRARY_CATEGORIES = {"mathematics": "Mathematics", "literature": "Literature", "all": "All Subjects"}
REPORT_COOLDOWN = 180      # seconds between reports for the same stop from one browser
REPORT_HOURLY_LIMIT = 10   # reports per browser per hour
MIN_PASSWORD_LEN = 10


# --------------------------------------------------------------------------- setup
def _load_secret_key(instance_path):
    """Use SECRET_KEY env var, else a random key generated once and kept in instance/."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(instance_path, "secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.update(
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "portal.db")),
        SECRET_KEY=_load_secret_key(app.instance_path),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)

    app.teardown_appcontext(close_db)
    init_db(app)
    _bootstrap_admin_from_env(app)
    app.register_blueprint(admin_bp)
    _register_security(app)
    _register_helpers(app)
    _register_routes(app)
    _register_cli(app)
    return app


def _bootstrap_admin_from_env(app):
    """Create the first admin from ADMIN_USERNAME / ADMIN_PASSWORD env vars, only if none exists."""
    user, pw = os.environ.get("ADMIN_USERNAME"), os.environ.get("ADMIN_PASSWORD")
    if not (user and pw):
        return
    with app.app_context():
        if q("SELECT COUNT(*) FROM admins", one=True)[0]:
            return
        if len(pw) < MIN_PASSWORD_LEN:
            app.logger.warning("ADMIN_PASSWORD is shorter than %d characters; admin not created.", MIN_PASSWORD_LEN)
            return
        db = get_db()
        db.execute("INSERT INTO admins (username, password_hash, created_at) VALUES (?, ?, ?)",
                   (user.strip(), generate_password_hash(pw), stamp()))
        db.commit()
        app.logger.info("Admin '%s' created from environment variables.", user)


# --------------------------------------------------------------------------- security
def _register_security(app):
    @app.before_request
    def _before():
        # Anonymous random browser token (used for likes and report rate limits). Not linked to any identity.
        vid = request.cookies.get("vid", "")
        g.new_vid = None
        if len(vid) != 32 or not all(c in "0123456789abcdef" for c in vid):
            vid = g.new_vid = secrets.token_hex(16)
        g.vid = vid
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        if request.method == "POST":
            token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
            if not secrets.compare_digest(token, session["csrf"]):
                abort(400, "Security token missing or expired. Please reload the page and try again.")

    @app.after_request
    def _after(resp):
        if g.get("new_vid"):
            resp.set_cookie("vid", g.new_vid, max_age=60 * 60 * 24 * 365, httponly=True,
                            samesite="Lax", secure=app.config["SESSION_COOKIE_SECURE"])
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'self'")
        return resp


def voter_hash():
    """Salted hash of the anonymous browser token, so raw tokens are never stored."""
    return hashlib.sha256((current_app.config["SECRET_KEY"] + ":" + g.vid).encode()).hexdigest()


# --------------------------------------------------------------------------- helpers
def book_status(b):
    total, avail = b["total_copies"] or 0, b["available_copies"] or 0
    if avail > 0 and avail >= total:
        return ("Available now", "ok")
    if avail > 0:
        return ("Partially available", "warn")
    if b["earliest_return"]:
        return ("All copies issued", "bad")
    return ("Return date unknown", "muted")


def ago(ts):
    if not ts:
        return "never"
    secs = int(time.time() - ts)
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{secs // 60} min ago"
    if secs < 86400:
        return f"{secs // 3600} h {secs % 3600 // 60} min ago"
    return f"{secs // 86400} day(s) ago"


def chosen_time():
    """Day + HH:MM from ?day=&time=, defaulting to the current IST time."""
    now = now_ist()
    day = request.args.get("day", "")
    hm = request.args.get("time", "")
    if day not in DAYS:
        day = DAYS[now.weekday()]
    if not TIME_RE.match(hm):
        hm = now.strftime("%H:%M")
    return day, hm


def availability(slots, day, hm):
    """Work out whether a room is booked at day/hm, until when, and its next booking."""
    todays = sorted((s for s in slots if s["day"] == day), key=lambda s: s["start_time"])
    current = next((s for s in todays if s["start_time"] <= hm < s["end_time"]), None)
    if current:
        until = current["end_time"]
        for s in todays:  # merge back-to-back / overlapping bookings
            if s["start_time"] <= until < s["end_time"]:
                until = s["end_time"]
        nxt = next((s for s in todays if s["start_time"] >= until), None)
    else:
        until = None
        nxt = next((s for s in todays if s["start_time"] > hm), None)
        if nxt:
            until = nxt["start_time"]
    next_day = None
    if not nxt:
        di = DAYS.index(day)
        for k in range(1, 8):
            d = DAYS[(di + k) % 7]
            later = sorted((s for s in slots if s["day"] == d), key=lambda s: s["start_time"])
            if later:
                next_day = (d, later[0])
                break
    return {"free": current is None, "current": current, "until": until, "next": nxt,
            "next_day": next_day, "today": todays}


def _register_helpers(app):
    app.jinja_env.filters["ago"] = ago

    @app.context_processor
    def _ctx():
        return {
            "csrf_token": lambda: session.get("csrf", ""),
            "is_admin": bool(session.get("admin_id")),
            "data_notice": setting("data_notice"),
            "book_status": book_status,
            "DAYS": DAYS,
        }

    @app.errorhandler(400)
    @app.errorhandler(404)
    def _err(e):
        return render_template("error.html", code=e.code, message=e.description), e.code


# --------------------------------------------------------------------------- routes
def _register_routes(app):
    @app.get("/")
    def index():
        counts = {
            "teachers": q("SELECT COUNT(*) FROM faculty", one=True)[0],
            "books": q("SELECT COUNT(*) FROM books", one=True)[0],
            "outlets": q("SELECT COUNT(*) FROM outlets", one=True)[0],
            "labs": q("SELECT COUNT(*) FROM labs", one=True)[0] + q("SELECT COUNT(*) FROM classrooms", one=True)[0],
            "stops": q("SELECT COUNT(*) FROM shuttle_stops", one=True)[0],
        }
        return render_template("index.html", counts=counts, shuttle_timing=setting("shuttle_timing"))

    # ----- Teachers -----
    @app.get("/teachers")
    def teachers():
        term = request.args.get("q", "").strip()
        sql = ("SELECT c.*, COUNT(DISTINCT fc.faculty_id) AS n FROM courses c "
               "LEFT JOIN faculty_courses fc ON fc.course_id = c.id")
        args = []
        if term:
            sql += " WHERE c.code LIKE ? OR c.name LIKE ?"
            args = [f"%{term}%"] * 2
        sql += " GROUP BY c.id ORDER BY c.code"
        return render_template("teachers.html", courses=q(sql, args), term=term)

    @app.get("/teachers/course/<int:cid>")
    def course(cid):
        c = q("SELECT * FROM courses WHERE id = ?", (cid,), one=True) or abort(404)
        filters = {k: request.args.get(k, "") for k in ("branch", "semester", "section")}
        options = {k: [r[0] for r in q(
            f"SELECT DISTINCT {k} FROM faculty_courses WHERE course_id = ? AND IFNULL({k}, '') <> '' ORDER BY {k}",
            (cid,))] for k in filters}
        where, args = ["fc.course_id = ?"], [cid]
        for k, v in filters.items():
            if v:
                where.append(f"fc.{k} = ?")
                args.append(v)
        rows = q("SELECT DISTINCT fa.id, fa.name FROM faculty fa JOIN faculty_courses fc ON fc.faculty_id = fa.id "
                 f"WHERE {' AND '.join(where)} ORDER BY fa.name", args)
        cards = [{"id": r["id"], "name": r["name"], "courses": [x[0] for x in q(
            "SELECT DISTINCT c.code FROM faculty_courses fc JOIN courses c ON c.id = fc.course_id "
            "WHERE fc.faculty_id = ? ORDER BY c.code", (r["id"],))]} for r in rows]
        return render_template("course.html", course=c, cards=cards, filters=filters, options=options)

    @app.get("/teachers/faculty/<int:fid>")
    def faculty(fid):
        fa = q("SELECT * FROM faculty WHERE id = ?", (fid,), one=True) or abort(404)
        assignments = q(
            "SELECT c.id AS cid, c.code, c.name, fc.branch, fc.semester, fc.section FROM faculty_courses fc "
            "JOIN courses c ON c.id = fc.course_id WHERE fc.faculty_id = ? "
            "ORDER BY c.code, fc.branch, fc.semester, fc.section", (fid,))
        likes = q("SELECT COUNT(*) FROM faculty_likes WHERE faculty_id = ?", (fid,), one=True)[0]
        liked = bool(q("SELECT 1 FROM faculty_likes WHERE faculty_id = ? AND voter = ?", (fid, voter_hash()), one=True))
        return render_template("faculty.html", fa=fa, assignments=assignments, likes=likes, liked=liked,
                               back=request.args.get("back", type=int))

    @app.post("/teachers/faculty/<int:fid>/like")
    def like(fid):
        q("SELECT 1 FROM faculty WHERE id = ?", (fid,), one=True) or abort(404)
        db, v = get_db(), voter_hash()
        if q("SELECT 1 FROM faculty_likes WHERE faculty_id = ? AND voter = ?", (fid, v), one=True):
            db.execute("DELETE FROM faculty_likes WHERE faculty_id = ? AND voter = ?", (fid, v))
            liked = False
        else:
            db.execute("INSERT OR IGNORE INTO faculty_likes (faculty_id, voter, created_at) VALUES (?, ?, ?)",
                       (fid, v, stamp()))
            liked = True
        db.commit()
        count = q("SELECT COUNT(*) FROM faculty_likes WHERE faculty_id = ?", (fid,), one=True)[0]
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify(liked=liked, count=count)
        return redirect(url_for("faculty", fid=fid))

    # ----- Library -----
    @app.get("/library")
    def library():
        cat = request.args.get("category", "")
        cat = cat if cat in LIBRARY_CATEGORIES else ""
        term = request.args.get("q", "").strip()
        subject = request.args.get("subject", "")
        where, args = [], []
        if cat in ("mathematics", "literature"):
            where.append("subject = ?")
            args.append(LIBRARY_CATEGORIES[cat])
        elif cat == "all" and subject in SUBJECTS:
            where.append("subject = ?")
            args.append(subject)
        if term:
            where.append("(title LIKE ? OR author LIKE ?)")
            args += [f"%{term}%"] * 2
        show = bool(cat or term)
        books = q("SELECT * FROM books" + (" WHERE " + " AND ".join(where) if where else "") +
                  " ORDER BY title", args) if show else []
        last = q("SELECT MAX(updated_at) FROM books", one=True)[0]
        return render_template("library.html", books=books, cat=cat, term=term, subject=subject,
                               show=show, categories=LIBRARY_CATEGORIES, subjects=SUBJECTS, last=last)

    @app.get("/library/book/<int:bid>")
    def book(bid):
        b = q("SELECT * FROM books WHERE id = ?", (bid,), one=True) or abort(404)
        return render_template("book.html", b=b)

    # ----- Canteen -----
    def _menu_sql(sort):
        if sort == "price_asc":
            return " ORDER BY m.price IS NULL, m.price ASC, m.name"
        if sort == "price_desc":
            return " ORDER BY m.price IS NULL, m.price DESC, m.name"
        return " ORDER BY m.name"

    def _veg_clause(veg, where):
        if veg == "veg":
            where.append("m.is_veg = 1")
        elif veg == "nonveg":
            where.append("m.is_veg = 0")

    @app.get("/canteen")
    def canteen():
        area, otype = request.args.get("area", ""), request.args.get("type", "")
        where, args = [], []
        if area:
            where.append("o.area = ?")
            args.append(area)
        if otype:
            where.append("o.outlet_type = ?")
            args.append(otype)
        outlets = q("SELECT o.*, COUNT(m.id) AS n FROM outlets o LEFT JOIN menu_items m ON m.outlet_id = o.id" +
                    (" WHERE " + " AND ".join(where) if where else "") + " GROUP BY o.id ORDER BY o.area, o.name", args)
        areas = [r[0] for r in q("SELECT DISTINCT area FROM outlets WHERE IFNULL(area, '') <> '' ORDER BY area")]
        return render_template("canteen.html", outlets=outlets, areas=areas, area=area, otype=otype,
                               types=OUTLET_TYPES)

    @app.get("/canteen/outlet/<int:oid>")
    def outlet(oid):
        o = q("SELECT * FROM outlets WHERE id = ?", (oid,), one=True) or abort(404)
        sort, veg = request.args.get("sort", ""), request.args.get("veg", "")
        where = ["m.outlet_id = ?"]
        _veg_clause(veg, where)
        items = q("SELECT m.* FROM menu_items m WHERE " + " AND ".join(where) + _menu_sql(sort), (oid,))
        last = q("SELECT MAX(updated_at) FROM menu_items WHERE outlet_id = ?", (oid,), one=True)[0]
        return render_template("outlet.html", o=o, items=items, sort=sort, veg=veg, last=last)

    @app.get("/canteen/search")
    def food_search():
        term = request.args.get("q", "").strip()
        area, otype = request.args.get("area", ""), request.args.get("type", "")
        sort, veg = request.args.get("sort", "price_asc"), request.args.get("veg", "")
        items = []
        if term:
            where, args = ["m.name LIKE ?"], [f"%{term}%"]
            if area:
                where.append("o.area = ?")
                args.append(area)
            if otype:
                where.append("o.outlet_type = ?")
                args.append(otype)
            _veg_clause(veg, where)
            items = q("SELECT m.*, o.name AS outlet, o.area, o.outlet_type, o.id AS oid FROM menu_items m "
                      "JOIN outlets o ON o.id = m.outlet_id WHERE " + " AND ".join(where) + _menu_sql(sort), args)
        areas = [r[0] for r in q("SELECT DISTINCT area FROM outlets WHERE IFNULL(area, '') <> '' ORDER BY area")]
        return render_template("food_search.html", items=items, term=term, area=area, otype=otype, sort=sort,
                               veg=veg, areas=areas, types=OUTLET_TYPES)

    # ----- Labs & Classrooms -----
    @app.get("/labs")
    def labs():
        types = q("SELECT lab_type, COUNT(*) AS n FROM labs GROUP BY lab_type ORDER BY lab_type")
        buildings = q("SELECT building, COUNT(*) AS n FROM classrooms GROUP BY building ORDER BY building")
        return render_template("labs.html", types=types, buildings=buildings)

    @app.get("/labs/type/<path:lab_type>")
    def lab_type(lab_type):
        day, hm = chosen_time()
        rooms = q("SELECT * FROM labs WHERE lab_type = ? ORDER BY building, room", (lab_type,))
        if not rooms:
            abort(404)
        data = [(r, availability(q("SELECT * FROM lab_slots WHERE lab_id = ?", (r["id"],)), day, hm)) for r in rooms]
        return render_template("lab_type.html", lab_type=lab_type, data=data, day=day, hm=hm)

    @app.get("/classrooms/<path:building>")
    def building(building):
        day, hm = chosen_time()
        only_free = request.args.get("free") == "1"
        rooms = q("SELECT * FROM classrooms WHERE building = ? ORDER BY room", (building,))
        if not rooms:
            abort(404)
        data = [(r, availability(q("SELECT * FROM class_slots WHERE classroom_id = ?", (r["id"],)), day, hm))
                for r in rooms]
        if only_free:
            data = [d for d in data if d[1]["free"]]
        return render_template("building.html", building=building, data=data, day=day, hm=hm,
                               only_free=only_free, total=len(rooms))

    # ----- Transport -----
    @app.get("/transport")
    def transport():
        stops = q("SELECT * FROM shuttle_stops ORDER BY position, id")
        latest = {r["stop_id"]: r["ts"] for r in
                  q("SELECT stop_id, MAX(created_ts) AS ts FROM arrival_reports GROUP BY stop_id")}
        recent = q("SELECT r.created_ts, r.created_at, s.name FROM arrival_reports r "
                   "JOIN shuttle_stops s ON s.id = r.stop_id WHERE r.created_ts > ? "
                   "ORDER BY r.created_ts DESC LIMIT 10", (time.time() - 3 * 3600,))
        return render_template("transport.html", stops=stops, latest=latest, recent=recent,
                               timing=setting("shuttle_timing"), note=setting("shuttle_note"),
                               now_ts=time.time())

    @app.post("/transport/report")
    def report_arrival():
        stop_id = request.form.get("stop_id", type=int)
        stop = q("SELECT * FROM shuttle_stops WHERE id = ?", (stop_id,), one=True) if stop_id else None
        if not stop:
            flash("Please choose a valid stop.", "error")
            return redirect(url_for("transport") + "#report")
        v, now = voter_hash(), time.time()
        db = get_db()
        db.execute("DELETE FROM arrival_reports WHERE created_ts < ?", (now - 7 * 86400,))
        if q("SELECT 1 FROM arrival_reports WHERE reporter = ? AND stop_id = ? AND created_ts > ?",
             (v, stop_id, now - REPORT_COOLDOWN), one=True):
            flash("You already reported this stop a moment ago. Thanks!", "info")
        elif q("SELECT COUNT(*) FROM arrival_reports WHERE reporter = ? AND created_ts > ?",
               (v, now - 3600), one=True)[0] >= REPORT_HOURLY_LIMIT:
            flash("Report limit reached for this hour. Please try later.", "error")
        else:
            db.execute("INSERT INTO arrival_reports (stop_id, reporter, created_at, created_ts) VALUES (?, ?, ?, ?)",
                       (stop_id, v, stamp(), now))
            flash(f"Thanks! Shuttle arrival at {stop['name']} reported.", "success")
        db.commit()
        return redirect(url_for("transport") + "#report")


# --------------------------------------------------------------------------- CLI
def _register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--username", prompt="Admin username")
    @click.password_option(prompt="Admin password (min 10 characters)")
    def create_admin(username, password):
        """Create an admin account, or reset its password if it already exists."""
        username = username.strip()
        if not username:
            raise click.ClickException("Username cannot be empty.")
        if len(password) < MIN_PASSWORD_LEN:
            raise click.ClickException(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
        db = get_db()
        if q("SELECT 1 FROM admins WHERE username = ?", (username,), one=True):
            db.execute("UPDATE admins SET password_hash = ? WHERE username = ?",
                       (generate_password_hash(password), username))
            msg = "Password updated"
        else:
            db.execute("INSERT INTO admins (username, password_hash, created_at) VALUES (?, ?, ?)",
                       (username, generate_password_hash(password), stamp()))
            msg = "Admin created"
        db.commit()
        click.echo(f"{msg} for '{username}'.")

    @app.cli.command("seed-demo")
    @click.option("--force", is_flag=True, help="Add demo data even if data already exists.")
    def seed_demo_cmd(force):
        """Fill the database with clearly labelled SAMPLE data for demonstrations."""
        from seed_demo import seed
        if not force and q("SELECT COUNT(*) FROM courses", one=True)[0]:
            raise click.ClickException("Data already exists. Use --force to add demo data anyway.")
        seed(get_db())
        click.echo("Sample data added. A 'sample data' notice is shown on every page (edit it in Admin > Settings).")


if __name__ == "__main__":
    create_app().run(debug=True)
