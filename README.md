# 🎓 VIT Student Portal - Task 2
**Submitted by:** Sanchita Bhageria
*Chosen Task:* Task2 - <Build a useful VIT-centric project>

A colourful, mobile-friendly campus information website for VIT students. It brings five everyday services into one place:

| Module | What students can do |
|---|---|
| 👩‍🏫 **Teachers** | Search a course by code or name → see all faculty → filter by branch, semester and section → open a profile (school, cabin, official email/contact, consultation hours) → ❤️ like a teacher |
| 📚 **Library** | Choose Mathematics, Literature or All Subjects → search by title/author → see total & available copies, shelf location, and the earliest expected return date |
| 🍔 **Canteen** | Browse messes, canteens, cafés, vending machines and snack counters by area/type → open menus & prices → search one item (e.g. cold coffee) across all outlets and sort by price |
| 🧪 **Labs & Classrooms** | Pick a lab type → see rooms, current availability, "free until" and next booking. Separate classroom finder: pick a building → see rooms with no class at a chosen time, plus the full-day timetable |
| 🚌 **Transport** | Shuttle timing shown at the top → Stop Finder (Main Gate loop) → Bus Arrival Report (students report "Shuttle has arrived", others see how recently) |

## Task 2 Implementation & Verification

- **Implemented:** Set up and configured the five-module VIT Student Portal web application (Teachers, Library, Canteen, Labs & Classrooms, and Transport) using Flask and SQLite (`schema.sql`, `db.py`, `app.py`), organized the Jinja2 templates (`templates/` and `templates/admin/`) and static assets (`static/`), configured the admin CRUD panel and `rowid` lookup for site settings in `admin.py`, and seeded sample campus records via `seed_demo.py`.
- **Verification:**
  1. Created a virtual environment, installed dependencies from `requirements.txt`, and initialized the SQLite database (`instance/portal.db`).
  2. Created an authenticated admin account via `flask --app app create-admin` and verified login, CSRF-protected forms, and persistent add/edit/delete operations across all modules including Site Settings.
  3. Tested student-facing search, filtering, anonymous teacher likes, and shuttle arrival reporting locally at `http://127.0.0.1:5000`.
- **Known limitations:** Uses clearly labelled sample data rather than live VIT institutional APIs; shuttle timings and library stock are manually updated by admins rather than synced in real time.
-
Students browse **without logging in**. Only an authenticated **admin** can add, edit or delete information.

Built with **Python (Flask) + SQLite**, plain HTML/CSS/JS. No heavy frameworks.

---

## 🚀 Run it on your computer

You need **Python 3.10 or newer**.

```bash
# 1. Go into the project folder
cd vit-student-portal

# 2. Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac / Linux:
source venv/bin/activate

# 3. Install the requirements
pip install -r requirements.txt

# 4. (Optional) Add clearly-labelled SAMPLE data so you can demo it
flask --app app seed-demo

# 5. Create your admin account (you choose the password; min 10 characters)
flask --app app create-admin

# 6. Start the website
flask --app app run --debug
```

Open **http://127.0.0.1:5000** in your browser. Click **🔐 Admin login** in the top bar to manage data.

> The database is created automatically at `instance/portal.db`. All admin edits are saved there permanently, so nothing is lost when the server restarts.

---

## 🔐 Admin & security

- **There is no default password.** The owner sets it at setup with `flask --app app create-admin` (run it again with the same username to reset a password), or through the `ADMIN_USERNAME` / `ADMIN_PASSWORD` environment variables on first start.
- Passwords are stored as **salted hashes** (Werkzeug scrypt), never in plain text.
- Login uses **secure session cookies** (HttpOnly, SameSite), an 8-hour session and logout. After 5 failed logins from one address, login is blocked for 15 minutes.
- **Every** add/edit/delete route checks for an admin session on the server, and every form is protected with a **CSRF token**.
- The admin panel validates input (for example, available copies cannot exceed total copies, and a booking's end time must come after its start time).
- **Likes and arrival reports are anonymous.** The site stores only a salted hash of a random browser token, never names, emails or registration numbers. Likes toggle (one per browser per teacher), and the button is locked while saving to stop accidental double clicks. Arrival reports have a per-stop cooldown and an hourly limit.

---

## 🗂️ Project structure

```
vit-student-portal/
├── app.py            # Flask app: student pages, security, CLI commands
├── admin.py          # Admin login + add/edit/delete for every module
├── db.py             # SQLite connection helpers
├── common.py         # Shared constants (days, subjects, outlet types)
├── schema.sql        # Database tables
├── seed_demo.py      # SAMPLE data for demos (not real VIT data)
├── templates/        # HTML pages (Jinja2)
│   └── admin/        # Admin pages
├── static/
│   ├── style.css     # Colourful responsive design
│   └── app.js        # Mobile menu, like button, small helpers
├── test_app.py       # Automated tests (python -m pytest -q)
├── requirements.txt
├── .gitignore        # Ignores venv/, instance/, and cache files 
```

---

## ✏️ Managing data (Admin panel)

After logging in, the dashboard lists every table, grouped by module:

- **Teachers:** Courses, Faculty, Faculty–course assignments (branch / semester / section)
- **Library:** Books (copies, shelf location, earliest return date)
- **Canteen:** Food outlets (type, area, hours), Menu items (price, veg/non-veg)
- **Labs & Classrooms:** Labs, Lab bookings, Classrooms (with an "access verified" tick), Classroom timetable
- **Transport:** Shuttle stops (order in the loop; position 1 = Main Gate), Student arrival reports (can be deleted for moderation)
- **Site settings:**
  - `shuttle_timing` sets the timing text at the top of the Transport page
  - `shuttle_note` sets the small note below it
  - `data_notice` sets the yellow banner on every page. **Set it to empty to hide it** once real data is in.

"Last updated" timestamps are recorded automatically whenever something is saved.

**Removing the demo data:** delete `instance/portal.db` and restart. A fresh, empty database is created; then run `create-admin` again.

---

## 🌐 Deploy free on Render

1. Push this folder to a GitHub repository.
2. On [render.com](https://render.com), choose **New → Blueprint** and pick your repo. `render.yaml` sets everything up. If you prefer manual setup instead, create a **Web Service** with:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn "app:create_app()"`
3. In **Environment**, set `ADMIN_USERNAME` and `ADMIN_PASSWORD` (10+ characters). Render generates `SECRET_KEY` for you.
4. Deploy. Then log in at `/admin/login`.

> ⚠️ On Render's **free** plan the disk is temporary, so the SQLite file is reset on every redeploy/restart. For permanent data, attach a **Render Disk** (paid) and set `DATABASE_PATH=/var/data/portal.db`, or run the project on your own machine for demos.

---

## ✅ Data accuracy rules

- The portal **never invents** real VIT faculty, rooms, timetables, book stock, menus, prices, shuttle stops or timings. The included demo data is labelled **SAMPLE** everywhere.
- Enter only official / verified information. For faculty, use only the **official** VIT email and **publicly provided** contact numbers, never personal ones.
- Library data is admin-maintained and **not** connected to the live library system. The site says so.
- An empty classroom timetable **does not** mean the room is unlocked or usable. Only rooms ticked "access verified" are shown as student-usable.
- Bus arrival reports come from students. They are **not GPS tracking** and not a guaranteed ETA.

## 📝 Still to confirm (before adding real data)

- Course catalogue and faculty-to-branch/semester/section assignments
- Official consultation hours and public contact details
- Library catalogue source and whether due dates can be maintained
- Verified outlet list, locations, menus, prices and hours
- Real lab/classroom names, rooms, schedules and student access rules
- Exact shuttle stop order (Main Gate → … → Main Gate), what "after 8:30 AM" means exactly, end time and breaks
- Who is authorised to be an admin

## 🔮 Future ideas

Live GPS shuttle tracking (with transport-team access), live library inventory integration, student login with VIT email, a dark mode, and a PWA "install on phone" option.

## 🧪 Tests

```bash
python -m pytest -q
```
## Credits & Attribution

- Built with Python, Flask, Jinja2, SQLite, HTML, CSS, and JavaScript.
- Developed for the VIT Stellar Round 1 Website & Technology recruitment task using standard Python/Flask documentation and starter project layout.
-