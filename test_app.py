"""Run with:  python -m pytest -q"""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from db import get_db  # noqa: E402
from seed_demo import seed  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

PASSWORD = "correct-horse-battery"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    app = create_app({"TESTING": True})
    with app.app_context():
        seed(get_db())
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, path="/"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


def add_admin(app):
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                   ("owner", generate_password_hash(PASSWORD)))
        db.commit()


def login(client):
    tok = csrf(client, "/admin/login")
    return client.post("/admin/login", data={"username": "owner", "password": PASSWORD, "csrf_token": tok})


def test_public_pages_load(client):
    for path in ["/", "/teachers", "/teachers?q=python", "/teachers/course/1", "/teachers/course/1?branch=IT",
                 "/teachers/faculty/1", "/library", "/library?category=mathematics", "/library?category=all&subject=Chemistry",
                 "/library?q=sample", "/library/book/2", "/canteen", "/canteen?type=Mess", "/canteen/outlet/2?sort=price_desc",
                 "/canteen/search?q=cold+coffee&sort=price_asc", "/labs", "/labs/type/Python Lab",
                 "/labs/type/Python Lab?day=Mon&time=08:30", "/classrooms/Sample Block A?day=Mon&time=10:00&free=1",
                 "/transport"]:
        r = client.get(path)
        assert r.status_code == 200, path


def test_404(client):
    assert client.get("/teachers/faculty/999").status_code == 404
    assert client.get("/admin/t/not_a_table").status_code in (302, 404)


def test_course_filter(client):
    html = client.get("/teachers/course/1?branch=CSE").get_data(as_text=True)
    assert "Dr. Sample Faculty 1" in html and "Dr. Sample Faculty 2" in html
    assert "Dr. Sample Faculty 6" not in html


def test_book_statuses(client):
    html = client.get("/library?category=all").get_data(as_text=True)
    for label in ["Available now", "Partially available", "All copies issued", "Return date unknown"]:
        assert label in html
    assert "2026-12-15" in client.get("/library/book/2").get_data(as_text=True)


def test_food_sort(client):
    html = client.get("/canteen/search?q=cold+coffee&sort=price_asc").get_data(as_text=True)
    prices = [int(p) for p in re.findall(r"₹(\d+)", html)]
    assert prices == sorted(prices) and len(prices) == 4


def test_lab_availability(client):
    busy = client.get("/labs/type/Python Lab?day=Mon&time=08:30").get_data(as_text=True)
    assert "Booked" in busy and "until 09:40" in busy
    free = client.get("/labs/type/Python Lab?day=Mon&time=10:00").get_data(as_text=True)
    assert "No booking now" in free and "until 14:00" in free


def test_classroom_free_filter(client):
    html = client.get("/classrooms/Sample Block A?day=Mon&time=09:15&free=1").get_data(as_text=True)
    assert "A-303" in html and "A-301" not in html
    assert "does not mean a room is unlocked" in html


def test_like_requires_csrf_and_toggles(client):
    assert client.post("/teachers/faculty/1/like").status_code == 400
    tok = csrf(client)
    h = {"X-CSRF-Token": tok, "X-Requested-With": "fetch"}
    assert client.post("/teachers/faculty/1/like", headers=h).get_json() == {"liked": True, "count": 1}
    assert client.post("/teachers/faculty/1/like", headers=h).get_json() == {"liked": False, "count": 0}


def test_arrival_report_and_cooldown(client):
    tok = csrf(client)
    r = client.post("/transport/report", data={"stop_id": 2, "csrf_token": tok}, follow_redirects=True)
    assert "reported" in r.get_data(as_text=True)
    r = client.post("/transport/report", data={"stop_id": 2, "csrf_token": tok}, follow_redirects=True)
    assert "already reported" in r.get_data(as_text=True)


def test_no_default_admin(client):
    html = client.get("/admin/login").get_data(as_text=True)
    assert "No admin account has been set up yet" in html
    tok = csrf(client, "/admin/login")
    r = client.post("/admin/login", data={"username": "admin", "password": "admin123", "csrf_token": tok})
    assert b"Welcome" not in r.data


def test_admin_required_for_writes(client):
    tok = csrf(client)
    r = client.post("/admin/t/courses/1/delete", data={"csrf_token": tok})
    assert r.status_code == 302 and "/admin/login" in r.headers["Location"]
    assert client.get("/admin/").status_code == 302


def test_admin_crud_and_persistence(app, client):
    add_admin(app)
    tok = csrf(client, "/admin/login")
    assert client.post("/admin/login", data={"username": "owner", "password": "wrong", "csrf_token": tok}).status_code == 200
    r = login(client)
    assert r.status_code == 302
    tok = csrf(client, "/admin/")
    r = client.post("/admin/t/courses/new", data={"code": "NEW200", "name": "New Course", "csrf_token": tok})
    assert r.status_code == 302
    # bad data rejected
    r = client.post("/admin/t/books/new", data={"title": "X", "subject": "Mathematics", "total_copies": "1",
                                                "available_copies": "5", "csrf_token": tok})
    assert b"cannot be more than total" in r.data
    # persisted in SQLite: visible from a brand-new app instance on the same DB file
    app2 = create_app({"TESTING": True})
    assert b"NEW200" in app2.test_client().get("/teachers?q=NEW200").data
    # logout
    client.post("/admin/logout", data={"csrf_token": csrf(client, "/admin/")})
    assert client.get("/admin/").status_code == 302


def test_password_hashed(app):
    add_admin(app)
    with app.app_context():
        h = get_db().execute("SELECT password_hash FROM admins").fetchone()[0]
    assert PASSWORD not in h and h.startswith(("scrypt:", "pbkdf2:"))
