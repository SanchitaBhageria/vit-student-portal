-- SQLite schema for VIT Student Portal

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS faculty (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    school TEXT,
    cabin TEXT,
    email TEXT,
    phone TEXT,
    office_hours TEXT,
    source TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS faculty_courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    branch TEXT,
    semester TEXT,
    section TEXT,
    FOREIGN KEY (faculty_id) REFERENCES faculty(id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS faculty_likes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id INTEGER NOT NULL,
    voter TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (faculty_id, voter),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT,
    subject TEXT,
    publisher TEXT,
    edition TEXT,
    isbn TEXT,
    total_copies INTEGER NOT NULL DEFAULT 0,
    available_copies INTEGER NOT NULL DEFAULT 0,
    location TEXT,
    earliest_return TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS outlets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    outlet_type TEXT,
    area TEXT,
    location_detail TEXT,
    hours TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS menu_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outlet_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    price REAL,
    is_veg INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT,
    FOREIGN KEY (outlet_id) REFERENCES outlets(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS labs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_type TEXT NOT NULL,
    building TEXT,
    room TEXT,
    source TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS lab_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    label TEXT,
    FOREIGN KEY (lab_id) REFERENCES labs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS classrooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    building TEXT NOT NULL,
    room TEXT NOT NULL,
    access_verified INTEGER NOT NULL DEFAULT 0,
    source TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS class_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    classroom_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    label TEXT,
    FOREIGN KEY (classroom_id) REFERENCES classrooms(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS shuttle_stops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    position INTEGER NOT NULL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS arrival_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stop_id INTEGER NOT NULL,
    reporter TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_ts REAL NOT NULL,
    FOREIGN KEY (stop_id) REFERENCES shuttle_stops(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_faculty_courses_course
ON faculty_courses(course_id);

CREATE INDEX IF NOT EXISTS idx_faculty_courses_faculty
ON faculty_courses(faculty_id);

CREATE INDEX IF NOT EXISTS idx_menu_items_outlet
ON menu_items(outlet_id);

CREATE INDEX IF NOT EXISTS idx_lab_slots_lab_day
ON lab_slots(lab_id, day);

CREATE INDEX IF NOT EXISTS idx_class_slots_room_day
ON class_slots(classroom_id, day);

CREATE INDEX IF NOT EXISTS idx_arrival_reports_stop_time
ON arrival_reports(stop_id, created_ts);