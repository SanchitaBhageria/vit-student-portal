"""SAMPLE / DEMO data only.

None of this is real VIT information: names, rooms, prices, books, timetables and stops are
invented placeholders so the portal can be demonstrated. Replace them with verified data
through the Admin panel. Emails use the reserved example.edu domain on purpose.
"""
import time

from common import stamp

NOTICE = ("Demo mode: everything shown is SAMPLE data for demonstration, not official VIT information. "
          "Admins can replace it and clear this notice in Admin > Site settings.")


def seed(db):
    ts = stamp()
    ex = db.execute

    # ---------- Teachers
    courses = [("SAMPLE101", "Programming in Python (sample)"),
               ("SAMPLE102", "Engineering Chemistry (sample)"),
               ("SAMPLE103", "Multivariable Calculus (sample)"),
               ("SAMPLE104", "Technical English (sample)")]
    cids = [ex("INSERT INTO courses (code, name) VALUES (?, ?)", c).lastrowid for c in courses]
    fids = []
    for i in range(1, 7):
        fids.append(ex(
            "INSERT INTO faculty (name, school, cabin, email, phone, office_hours, source, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (f"Dr. Sample Faculty {i}", ["School of Sample Sciences", "School of Demo Engineering"][i % 2],
             f"Sample Block {chr(64 + i)} - Cabin {100 + i}", f"faculty{i}@example.edu", None,
             ["Mon & Wed 2:00-3:00 PM (sample)", "Tue & Thu 4:00-5:00 PM (sample)"][i % 2],
             "Sample data - not verified", ts)).lastrowid)
    assignments = [(0, 0, "IT", "1", "A1"), (0, 0, "CSE", "1", "B1"), (1, 0, "CSE", "1", "A2"),
                   (1, 2, "IT", "1", "A1"), (2, 1, "BT", "1", "C1"), (3, 1, "IT", "1", "A2"),
                   (3, 3, "CSE", "1", "B2"), (4, 2, "CSE", "1", "B1"), (5, 3, "IT", "1", "A1"),
                   (5, 0, "IT", "2", "A1")]
    for f, c, br, sem, sec in assignments:
        ex("INSERT INTO faculty_courses (faculty_id, course_id, branch, semester, section) VALUES (?, ?, ?, ?, ?)",
           (fids[f], cids[c], br, sem, sec))

    # ---------- Library
    books = [
        ("Sample Calculus Workbook", "A. Author", "Mathematics", 5, 3, None),
        ("Sample Linear Algebra Notes", "B. Writer", "Mathematics", 2, 0, "2026-12-15"),
        ("Sample Short Stories", "C. Novelist", "Literature", 3, 3, None),
        ("Sample Poetry Collection", "D. Poet", "Literature", 1, 0, None),
        ("Sample Python Handbook", "E. Coder", "Computer Science", 4, 1, None),
        ("Sample Organic Chemistry Guide", "F. Chemist", "Chemistry", 2, 0, "2026-12-20"),
        ("Sample Circuits Primer", "G. Engineer", "Electronics", 3, 2, None),
    ]
    for i, (t, a, s, tot, av, ret) in enumerate(books, 1):
        ex("INSERT INTO books (title, author, subject, publisher, edition, isbn, total_copies, available_copies, "
           "location, earliest_return, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
           (t, a, s, "Sample Publisher", "1st (sample)", None, tot, av,
            f"Floor {i % 3 + 1}, Rack {i} (sample)", ret, ts))

    # ---------- Canteen
    outlets = [("Sample Mess North", "Mess", "Sample Area North", "7:00 AM - 9:30 PM (sample)"),
               ("Sample Canteen", "Canteen", "Sample Area North", "8:00 AM - 8:00 PM (sample)"),
               ("Sample Cafe", "Restaurant / Cafe", "Sample Area South", "10:00 AM - 10:00 PM (sample)"),
               ("Sample Coffee Counter", "Snack / Coffee counter", "Sample Area South", "9:00 AM - 6:00 PM (sample)"),
               ("Sample Vending Machine", "Vending machine", "Sample Area North", "24 hours (sample)")]
    oids = [ex("INSERT INTO outlets (name, outlet_type, area, location_detail, hours, updated_at) "
               "VALUES (?, ?, ?, ?, ?, ?)", (n, t, a, "Ground floor (sample)", h, ts)).lastrowid
            for n, t, a, h in outlets]
    menu = {0: [("Veg Thali", 60, 1), ("Chicken Curry Meal", 90, 0)],
            1: [("Masala Dosa", 40, 1), ("Cold Coffee", 45, 1), ("Egg Puff", 25, 0), ("Veg Sandwich", 35, 1)],
            2: [("Cold Coffee", 80, 1), ("Paneer Wrap", 110, 1), ("Chicken Burger", 130, 0)],
            3: [("Filter Coffee", 20, 1), ("Cold Coffee", 50, 1), ("Samosa", 15, 1)],
            4: [("Packaged Chips", 20, 1), ("Canned Cold Coffee", 60, 1)]}
    for o, items in menu.items():
        for name, price, veg in items:
            ex("INSERT INTO menu_items (outlet_id, name, price, is_veg, updated_at) VALUES (?, ?, ?, ?, ?)",
               (oids[o], name, price, veg, ts))

    # ---------- Labs & classrooms
    labs = [("Python Lab", "Sample Block A", "A-101"), ("Python Lab", "Sample Block A", "A-102"),
            ("Chemistry Lab", "Sample Block B", "B-201"), ("Electronics Lab", "Sample Block C", "C-005")]
    for lt, b, r in labs:
        lid = ex("INSERT INTO labs (lab_type, building, room, source, updated_at) VALUES (?, ?, ?, ?, ?)",
                 (lt, b, r, "Sample schedule - not official", ts)).lastrowid
        for d in ("Mon", "Tue", "Wed", "Thu", "Fri"):
            ex("INSERT INTO lab_slots (lab_id, day, start_time, end_time, label) VALUES (?, ?, ?, ?, ?)",
               (lid, d, "08:00", "09:40", "Sample batch L1"))
            ex("INSERT INTO lab_slots (lab_id, day, start_time, end_time, label) VALUES (?, ?, ?, ?, ?)",
               (lid, d, "14:00", "15:40", "Sample batch L2"))
    for b in ("Sample Block A", "Sample Block B"):
        for n in range(1, 4):
            rid = ex("INSERT INTO classrooms (building, room, access_verified, source, updated_at) "
                     "VALUES (?, ?, 0, ?, ?)", (b, f"{b[-1]}-3{n:02d}", "Sample timetable - not official",
                                                  ts)).lastrowid
            for d in ("Mon", "Tue", "Wed", "Thu", "Fri"):
                if n != 3:
                    ex("INSERT INTO class_slots (classroom_id, day, start_time, end_time, label) VALUES (?, ?, ?, ?, ?)",
                       (rid, d, "09:00", "09:50", "SAMPLE101 (sample)"))
                ex("INSERT INTO class_slots (classroom_id, day, start_time, end_time, label) VALUES (?, ?, ?, ?, ?)",
                   (rid, d, "11:00", "11:50", "SAMPLE103 (sample)"))

    # ---------- Transport
    stops = ["Main Gate", "Sample Stop 2 (to be confirmed)", "Sample Stop 3 (to be confirmed)",
             "Sample Stop 4 (to be confirmed)"]
    sids = [ex("INSERT INTO shuttle_stops (name, position, note) VALUES (?, ?, ?)",
               (s, i, "Loop start / end" if i == 1 else "Sample stop")).lastrowid for i, s in enumerate(stops, 1)]
    ex("INSERT INTO arrival_reports (stop_id, reporter, created_at, created_ts) VALUES (?, ?, ?, ?)",
       (sids[0], "sample-seed", ts, time.time() - 600))

    ex("UPDATE settings SET value = ?, updated_at = ? WHERE key = 'data_notice'", (NOTICE, ts))
    db.commit()
