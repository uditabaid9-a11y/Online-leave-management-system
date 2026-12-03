# ------------------------------------------------------------
#  LeaveDesk - Online Leave Management System (college students)
#  Backend written in Python using Flask + SQLite
#
#  How to run:
#     pip install flask
#     python app.py
#  then open  http://127.0.0.1:5000  in the browser
#
#  The database (leavedesk.db) is created automatically the first
#  time you run this file, and some sample data is put in it.
# ------------------------------------------------------------

import os
import sqlite3
from datetime import date, datetime, timedelta

from flask import Flask, request, jsonify, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "leavedesk.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# the html/css/js files are kept inside the "static" folder
app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = os.environ.get("SECRET_KEY", "change-this-to-anything-secret")
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024        # 3 MB upload limit

MAX_LEAVE_DAYS = 15        # leave days a student can take in one semester
MIN_ATTENDANCE = 75        # college rule: 75% attendance needed
ALLOWED_FILES = {"pdf", "jpg", "jpeg", "png"}


# ============================================================
#  Database helpers
# ============================================================

def get_db():
    """Open a connection to the database. Rows behave like dictionaries."""
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con


def run(query, params=(), one=False):
    """Run a SELECT query and return the rows as a list of dicts."""
    con = get_db()
    rows = [dict(r) for r in con.execute(query, params).fetchall()]
    con.close()
    if one:
        return rows[0] if rows else None
    return rows


def change(query, params=()):
    """Run INSERT / UPDATE / DELETE. Returns the id of the new row."""
    con = get_db()
    cur = con.execute(query, params)
    con.commit()
    new_id = cur.lastrowid
    con.close()
    return new_id


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def notify(role, user_id, message, kind="info"):
    """Save a notification for one user. kind = info / urgent / reminder"""
    change("INSERT INTO notifications (role, user_id, message, kind, is_read, created_at) "
           "VALUES (?, ?, ?, ?, 0, ?)", (role, user_id, message, kind, now()))


# ============================================================
#  Creating tables + sample data (only runs the first time)
# ============================================================

def create_tables():
    con = get_db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS students (
        roll_no TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
        branch TEXT, semester INTEGER, year INTEGER, section TEXT,
        guardian_name TEXT, guardian_phone TEXT, password TEXT);

    CREATE TABLE IF NOT EXISTS faculty (
        emp_id TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
        department TEXT, designation TEXT, subject_code TEXT, password TEXT);

    CREATE TABLE IF NOT EXISTS hods (
        hod_id TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
        department TEXT, password TEXT);

    -- days = which weekdays the class happens, e.g. "Mon,Wed,Fri"
    CREATE TABLE IF NOT EXISTS subjects (
        code TEXT PRIMARY KEY, name TEXT, branch TEXT, semester INTEGER, days TEXT);

    CREATE TABLE IF NOT EXISTS attendance (
        roll_no TEXT, subject_code TEXT, attended INTEGER, total INTEGER);

    CREATE TABLE IF NOT EXISTS leaves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        roll_no TEXT, leave_type TEXT, from_date TEXT, to_date TEXT, days INTEGER,
        reason TEXT, urgency INTEGER, is_urgent INTEGER, document TEXT,
        address TEXT, contact TEXT,
        status TEXT,               -- Pending / Recommended / Approved / Rejected / Cancelled
        faculty_id TEXT, faculty_remark TEXT, faculty_time TEXT,
        hod_id TEXT, hod_remark TEXT, hod_time TEXT,
        created_at TEXT);

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT, user_id TEXT, message TEXT, kind TEXT, is_read INTEGER, created_at TEXT);
    """)
    con.commit()
    con.close()


SUBJECTS = [
    # code, name, branch, semester, days
    ("ESC501", "Software Engineering", "CSE", 5, "Mon,Wed,Fri"),
    ("PCC-CS501", "Compiler Design", "CSE", 5, "Mon,Tue,Thu"),
    ("PCC-CS502", "Operating Systems", "CSE", 5, "Tue,Wed,Fri"),
    ("PCC-CS503", "Object Oriented Programming", "CSE", 5, "Mon,Thu,Sat"),
    ("PEC-IT501B", "Artificial Intelligence", "CSE", 5, "Wed,Thu"),
    ("HSMC-501", "Industrial Management", "CSE", 5, "Tue,Sat"),
    ("PCC-CS301", "Data Structures", "CSE", 3, "Mon,Wed,Fri"),
    ("PCC-CS302", "Computer Organisation", "CSE", 3, "Tue,Thu,Sat"),
    ("BSC-301", "Mathematics III", "CSE", 3, "Mon,Tue,Thu"),
    ("ESC-301", "Analog & Digital Electronics", "CSE", 3, "Wed,Fri"),
    ("PCC-IT501", "Database Management Systems", "IT", 5, "Mon,Wed,Fri"),
    ("PCC-IT502", "Computer Networks", "IT", 5, "Tue,Thu,Sat"),
    ("PCC-IT503", "Web Technology", "IT", 5, "Mon,Thu"),
    ("PEC-IT501", "Cloud Computing", "IT", 5, "Wed,Fri"),
]


def make_attendance(roll_no, branch, semester):
    """Gives a new student some attendance numbers for the demo.
    (In a real college this would come from the attendance register.)"""
    subjects = run("SELECT code FROM subjects WHERE branch=? AND semester=?", (branch, semester))
    seed = sum(ord(c) for c in roll_no)          # same student -> same numbers every time
    for i, s in enumerate(subjects):
        total = 30 + (seed + i * 3) % 10
        percent = 71 + (seed * (i + 7)) % 26       # somewhere between 71% and 96%
        attended = round(total * percent / 100)
        change("INSERT INTO attendance VALUES (?, ?, ?, ?)", (roll_no, s["code"], attended, total))


def add_sample_data():
    if run("SELECT COUNT(*) AS n FROM subjects", one=True)["n"] > 0:
        return      # already done before

    for s in SUBJECTS:
        change("INSERT INTO subjects VALUES (?, ?, ?, ?, ?)", s)

    pw = generate_password_hash("pass123")

    students = [
        ("CSE/22/001", "Udita Baid", "CSE", 5, 3, "A", "Rakesh Baid", "9830012345"),
        ("CSE/22/002", "Mehak Sharma", "CSE", 5, 3, "A", "Anil Sharma", "9831122334"),
        ("CSE/22/003", "Aaditya Sen", "CSE", 5, 3, "A", "Subhas Sen", "9874455667"),
        ("CSE/22/004", "Ishita Dutta", "CSE", 5, 3, "B", "Partha Dutta", "9007788990"),
        ("CSE/22/005", "Rohan Das", "CSE", 5, 3, "B", "Bikash Das", "9903344556"),
        ("CSE/22/006", "Sneha Ghosh", "CSE", 5, 3, "B", "Tapas Ghosh", "9836677889"),
        ("CSE/23/014", "Arnab Mitra", "CSE", 3, 2, "A", "Sanjay Mitra", "9830099887"),
        ("IT/22/008", "Priya Roy", "IT", 5, 3, "A", "Debasish Roy", "9748811223"),
    ]
    for roll, name, br, sem, yr, sec, gname, gphone in students:
        email = name.split()[0].lower() + "@student.college.edu"
        change("INSERT INTO students VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (roll, name, email, "98" + roll[-3:] + "54321", br, sem, yr, sec, gname, gphone, pw))
        make_attendance(roll, br, sem)

    # make one student fall short of attendance so the warning shows up in the demo
    change("UPDATE attendance SET attended = 21, total = 34 WHERE roll_no='CSE/22/004' AND subject_code='ESC501'")

    teachers = [
        ("F101", "Dr. Sourav Banerjee", "CSE", "Associate Professor", "ESC501"),
        ("F102", "Prof. Ananya Chakraborty", "CSE", "Assistant Professor", "PCC-CS502"),
        ("F103", "Prof. Kunal Saha", "CSE", "Assistant Professor", "PCC-CS501"),
        ("F104", "Prof. Rina Paul", "IT", "Assistant Professor", "PCC-IT501"),
    ]
    for emp, name, dept, desig, subj in teachers:
        email = name.split()[-1].lower() + "@college.edu"
        change("INSERT INTO faculty VALUES (?,?,?,?,?,?,?,?)",
               (emp, name, email, "9830" + emp[1:] + "000", dept, desig, subj, pw))

    change("INSERT INTO hods VALUES (?,?,?,?,?,?)",
           ("H01", "Dr. Moumita Ghosh", "hod.cse@college.edu", "9830500500", "CSE", pw))
    change("INSERT INTO hods VALUES (?,?,?,?,?,?)",
           ("H02", "Dr. Arindam Pal", "hod.it@college.edu", "9830600600", "IT", pw))

    # a few leave applications in different stages, dated around today
    t = date.today()
    d = lambda n: (t + timedelta(days=n)).isoformat()
    old = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
    sample_leaves = [
        # roll, type, from, to, reason, urgency, urgent, status, faculty, remark, hod, hod remark, created
        ("CSE/22/001", "Medical Leave", d(-20), d(-18), "High fever and throat infection, doctor advised rest.",
         2, 0, "Approved", "F101", "Genuine case, certificate attached.", "H01", "Approved.", d(-21) + " 09:15"),
        ("CSE/22/001", "Event / Competition", d(-6), d(-5), "Selected for the inter-college hackathon at Jadavpur University.",
         2, 0, "Approved", "F102", "Good opportunity, recommended.", "H01", "Approved as duty leave.", d(-9) + " 11:40"),
        ("CSE/22/002", "Personal Leave", d(3), d(4), "Cousin's wedding in Asansol, need to travel with family.",
         1, 0, "Pending", None, None, None, None, old),
        ("CSE/22/003", "Family Emergency", d(0), d(2), "Grandfather admitted to hospital, I have to go home to Siliguri immediately.",
         4, 1, "Pending", None, None, None, None, now()),
        ("CSE/22/004", "Medical Leave", d(5), d(9), "Scheduled minor surgery (appendix), hospital papers attached.",
         3, 0, "Recommended", "F101", "Attendance is low in SE but medical reason is valid.", None, None, d(-1) + " 16:05"),
        ("CSE/22/005", "Personal Leave", d(-12), d(-10), "Going home for Bhai Phonta.",
         1, 0, "Rejected", "F102", "Clashes with internal assessment.", None, None, d(-15) + " 10:00"),
    ]
    for (roll, ltype, f, to, reason, urg, urgent, status, fac, frem, hod, hrem, created) in sample_leaves:
        days = (date.fromisoformat(to) - date.fromisoformat(f)).days + 1
        change("""INSERT INTO leaves (roll_no, leave_type, from_date, to_date, days, reason, urgency,
                  is_urgent, document, address, contact, status, faculty_id, faculty_remark, faculty_time,
                  hod_id, hod_remark, hod_time, created_at)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (roll, ltype, f, to, days, reason, urg, urgent, None, "Home address", "9830012345",
                status, fac, frem, created if fac else None, hod, hrem, created if hod else None, created))

    notify("student", "CSE/22/001", "Your Event / Competition leave has been approved by the HOD.")
    notify("faculty", "F101", "Mehak Sharma (CSE/22/002) applied for Personal Leave.")
    notify("faculty", "F101", "URGENT: Aaditya Sen (CSE/22/003) applied for Family Emergency leave.", "urgent")
    notify("hod", "H01", "URGENT: Aaditya Sen (CSE/22/003) applied for Family Emergency leave.", "urgent")
    notify("hod", "H01", "Dr. Sourav Banerjee recommended the leave of Ishita Dutta (CSE/22/004).")


# ============================================================
#  Small helper functions used by many routes
# ============================================================

def logged_in(role):
    """Returns the user id if the person is logged in with this role, otherwise None."""
    if session.get("role") == role:
        return session.get("user_id")
    return None


def need_login(role):
    return jsonify({"error": "Please log in as " + role + " first."}), 401


def classes_missed(branch, semester, from_date, to_date):
    """For every subject, count how many of its classes fall inside the leave dates."""
    subjects = run("SELECT * FROM subjects WHERE branch=? AND semester=?", (branch, semester))
    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)
    result = {}
    for s in subjects:
        class_days = s["days"].split(",")
        count = 0
        day = start
        while day <= end:
            if day.strftime("%a") in class_days:      # e.g. "Mon"
                count += 1
            day += timedelta(days=1)
        result[s["code"]] = count
    return result


def attendance_report(roll_no, from_date=None, to_date=None):
    """Attendance of a student for every subject. If leave dates are given,
    it also works out the attendance after missing those classes."""
    st = run("SELECT * FROM students WHERE roll_no=?", (roll_no,), one=True)
    rows = run("""SELECT a.*, s.name AS subject_name, s.days FROM attendance a
                  JOIN subjects s ON s.code = a.subject_code WHERE a.roll_no=?""", (roll_no,))
    missed = {}
    if from_date and to_date:
        missed = classes_missed(st["branch"], st["semester"], from_date, to_date)

    total_att, total_cls, total_after = 0, 0, 0
    for r in rows:
        r["percent"] = round(r["attended"] * 100 / r["total"], 1) if r["total"] else 0
        r["missed"] = missed.get(r["subject_code"], 0)
        new_total = r["total"] + r["missed"]
        r["percent_after"] = round(r["attended"] * 100 / new_total, 1) if new_total else 0
        total_att += r["attended"]
        total_cls += r["total"]
        total_after += new_total

    overall = round(total_att * 100 / total_cls, 1) if total_cls else 0
    overall_after = round(total_att * 100 / total_after, 1) if total_after else 0
    return {"subjects": rows, "overall": overall, "overall_after": overall_after}


def leave_days_used(roll_no):
    row = run("SELECT COALESCE(SUM(days),0) AS n FROM leaves WHERE roll_no=? AND status='Approved'",
              (roll_no,), one=True)
    return row["n"]


def leave_with_student(leave):
    """Adds the student's details to a leave row (used in faculty and HOD pages)."""
    st = run("SELECT roll_no, name, branch, semester, section, phone, guardian_name, guardian_phone "
             "FROM students WHERE roll_no=?", (leave["roll_no"],), one=True)
    leave["student"] = st
    if leave.get("faculty_id"):
        f = run("SELECT name FROM faculty WHERE emp_id=?", (leave["faculty_id"],), one=True)
        leave["faculty_name"] = f["name"] if f else leave["faculty_id"]
    return leave


def teachers_of_class(branch, semester):
    return run("""SELECT f.emp_id FROM faculty f JOIN subjects s ON s.code = f.subject_code
                  WHERE s.branch=? AND s.semester=?""", (branch, semester))


def hods_of(department):
    return run("SELECT hod_id FROM hods WHERE department=?", (department,))


# ============================================================
#  Pages
# ============================================================

@app.route("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


# ============================================================
#  Register / Login / Logout
# ============================================================

@app.route("/api/subjects")
def list_subjects():
    return jsonify(run("SELECT * FROM subjects ORDER BY branch, semester, code"))


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json()
    role = data.get("role")
    pw = data.get("password", "")
    if len(pw) < 6:
        return jsonify({"error": "Password should be at least 6 characters."}), 400

    # check that nothing important is empty
    required = {
        "student": ["roll_no", "name", "email", "phone", "branch", "semester", "year", "section",
                    "guardian_name", "guardian_phone"],
        "faculty": ["emp_id", "name", "email", "phone", "department", "designation", "subject_code"],
        "hod": ["hod_id", "name", "email", "phone", "department"],
    }
    if role not in required:
        return jsonify({"error": "Unknown role."}), 400
    for field in required[role]:
        if not str(data.get(field, "")).strip():
            return jsonify({"error": "Please fill in " + field.replace("_", " ") + "."}), 400

    hashed = generate_password_hash(pw)

    if role == "student":
        roll = data["roll_no"].strip().upper()
        if run("SELECT 1 FROM students WHERE roll_no=?", (roll,)):
            return jsonify({"error": "This roll number is already registered."}), 400
        change("INSERT INTO students VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (roll, data["name"], data["email"], data["phone"], data["branch"], int(data["semester"]),
                int(data["year"]), data["section"], data["guardian_name"], data["guardian_phone"], hashed))
        make_attendance(roll, data["branch"], int(data["semester"]))
        notify("student", roll, "Welcome to LeaveDesk! You can apply for leave from your dashboard.")

    elif role == "faculty":
        emp = data["emp_id"].strip().upper()
        if run("SELECT 1 FROM faculty WHERE emp_id=?", (emp,)):
            return jsonify({"error": "This employee ID is already registered."}), 400
        change("INSERT INTO faculty VALUES (?,?,?,?,?,?,?,?)",
               (emp, data["name"], data["email"], data["phone"], data["department"],
                data["designation"], data["subject_code"], hashed))

    else:
        hid = data["hod_id"].strip().upper()
        if run("SELECT 1 FROM hods WHERE hod_id=?", (hid,)):
            return jsonify({"error": "This HOD ID is already registered."}), 400
        change("INSERT INTO hods VALUES (?,?,?,?,?,?)",
               (hid, data["name"], data["email"], data["phone"], data["department"], hashed))

    return jsonify({"message": "Registered successfully. You can log in now."})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    role = data.get("role")
    user_id = data.get("user_id", "").strip().upper()
    table = {"student": ("students", "roll_no"),
             "faculty": ("faculty", "emp_id"),
             "hod": ("hods", "hod_id")}.get(role)
    if not table:
        return jsonify({"error": "Choose student, faculty or HOD."}), 400

    user = run(f"SELECT * FROM {table[0]} WHERE {table[1]}=?", (user_id,), one=True)
    if not user or not check_password_hash(user["password"], data.get("password", "")):
        return jsonify({"error": "Wrong ID or password."}), 401

    session["role"] = role
    session["user_id"] = user_id
    return jsonify({"message": "ok", "role": role})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


@app.route("/api/me")
def me():
    role, uid = session.get("role"), session.get("user_id")
    if not role:
        return jsonify({"error": "not logged in"}), 401
    table = {"student": ("students", "roll_no"), "faculty": ("faculty", "emp_id"), "hod": ("hods", "hod_id")}[role]
    user = run(f"SELECT * FROM {table[0]} WHERE {table[1]}=?", (uid,), one=True)
    user.pop("password", None)
    if role == "faculty":
        user["subject"] = run("SELECT * FROM subjects WHERE code=?", (user["subject_code"],), one=True)
    return jsonify({"role": role, "user": user})


# ============================================================
#  Notifications and reminders (all roles)
# ============================================================

def make_reminders(role, uid):
    """Reminders are worked out fresh every time the dashboard opens."""
    reminders = []
    today = date.today()

    if role == "student":
        for lv in run("SELECT * FROM leaves WHERE roll_no=? AND status NOT IN ('Rejected','Cancelled')", (uid,)):
            start = date.fromisoformat(lv["from_date"])
            if lv["leave_type"] in ("Medical Leave", "Medical Emergency") and not lv["document"] \
                    and lv["status"] in ("Pending", "Recommended"):
                reminders.append(f"Medical certificate missing for your leave from {lv['from_date']}. "
                                 "Please upload it from 'My applications'.")
            if lv["status"] == "Approved" and start == today + timedelta(days=1):
                reminders.append(f"Your {lv['leave_type']} starts tomorrow ({lv['from_date']}).")
            if lv["status"] in ("Pending", "Recommended") and start <= today + timedelta(days=1):
                reminders.append(f"Your leave from {lv['from_date']} is still waiting for a decision.")
        st = run("SELECT * FROM students WHERE roll_no=?", (uid,), one=True)
        rep = attendance_report(uid)
        low = [s["subject_name"] for s in rep["subjects"] if s["percent"] < MIN_ATTENDANCE]
        if low:
            reminders.append("Attendance below 75% in: " + ", ".join(low) + ".")

    elif role == "faculty":
        fac = run("SELECT * FROM faculty WHERE emp_id=?", (uid,), one=True)
        subj = run("SELECT * FROM subjects WHERE code=?", (fac["subject_code"],), one=True)
        if subj:
            pending = run("""SELECT l.* FROM leaves l JOIN students s ON s.roll_no = l.roll_no
                             WHERE s.branch=? AND s.semester=? AND l.status='Pending'""",
                          (subj["branch"], subj["semester"]))
            old = [p for p in pending if p["created_at"] < (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")]
            if old:
                reminders.append(f"{len(old)} leave request(s) have been waiting for more than a day.")
            urgent = [p for p in pending if p["is_urgent"]]
            if urgent:
                reminders.append(f"{len(urgent)} urgent request(s) need attention today.")

    elif role == "hod":
        hod = run("SELECT * FROM hods WHERE hod_id=?", (uid,), one=True)
        waiting = run("""SELECT l.* FROM leaves l JOIN students s ON s.roll_no = l.roll_no
                         WHERE s.branch=? AND (l.status='Recommended' OR (l.status='Pending' AND l.is_urgent=1))""",
                      (hod["department"],))
        if waiting:
            reminders.append(f"{len(waiting)} application(s) are waiting for your final approval.")
        low = run("""SELECT COUNT(DISTINCT a.roll_no) AS n FROM attendance a JOIN students s ON s.roll_no=a.roll_no
                     WHERE s.branch=? AND a.attended*100.0/a.total < ?""", (hod["department"], MIN_ATTENDANCE), one=True)
        if low["n"]:
            reminders.append(f"{low['n']} student(s) are below 75% attendance in at least one subject.")
    return reminders


@app.route("/api/notifications")
def notifications():
    role, uid = session.get("role"), session.get("user_id")
    if not role:
        return jsonify({"error": "not logged in"}), 401
    items = run("SELECT * FROM notifications WHERE role=? AND user_id=? ORDER BY id DESC LIMIT 30", (role, uid))
    return jsonify({"items": items, "reminders": make_reminders(role, uid),
                    "unread": sum(1 for i in items if not i["is_read"])})


@app.route("/api/notifications/read", methods=["POST"])
def mark_read():
    role, uid = session.get("role"), session.get("user_id")
    change("UPDATE notifications SET is_read=1 WHERE role=? AND user_id=?", (role, uid))
    return jsonify({"message": "ok"})


# ============================================================
#  STUDENT
# ============================================================

@app.route("/api/student/dashboard")
def student_dashboard():
    uid = logged_in("student")
    if not uid:
        return need_login("student")
    used = leave_days_used(uid)
    return jsonify({
        "attendance": attendance_report(uid),
        "leave_used": used,
        "leave_max": MAX_LEAVE_DAYS,
        "min_attendance": MIN_ATTENDANCE,
        "leaves": run("SELECT * FROM leaves WHERE roll_no=? ORDER BY id DESC", (uid,)),
    })


@app.route("/api/student/preview")
def leave_preview():
    """Called while the student is filling the form - shows classes missed + new attendance."""
    uid = logged_in("student")
    if not uid:
        return need_login("student")
    f, t = request.args.get("from"), request.args.get("to")
    try:
        if date.fromisoformat(t) < date.fromisoformat(f):
            return jsonify({"error": "End date is before start date."}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "Pick both dates."}), 400
    report = attendance_report(uid, f, t)
    report["days"] = (date.fromisoformat(t) - date.fromisoformat(f)).days + 1
    return jsonify(report)


@app.route("/api/student/leaves", methods=["POST"])
def apply_leave():
    uid = logged_in("student")
    if not uid:
        return need_login("student")

    form = request.form            # sent as a normal form because it can have a file
    ltype = form.get("leave_type", "")
    f, t = form.get("from_date", ""), form.get("to_date", "")
    reason = form.get("reason", "").strip()
    urgency = int(form.get("urgency", 1))

    # ---- checks ----
    if not ltype or not f or not t:
        return jsonify({"error": "Leave type and both dates are required."}), 400
    start, end = date.fromisoformat(f), date.fromisoformat(t)
    if end < start:
        return jsonify({"error": "End date cannot be before start date."}), 400
    if start < date.today() - timedelta(days=7):
        return jsonify({"error": "You can only apply for leave up to 7 days back."}), 400
    if len(reason) < 15:
        return jsonify({"error": "Please write the reason properly (at least 15 characters)."}), 400
    overlap = run("""SELECT 1 FROM leaves WHERE roll_no=? AND status NOT IN ('Rejected','Cancelled')
                     AND NOT (to_date < ? OR from_date > ?)""", (uid, f, t))
    if overlap:
        return jsonify({"error": "You already have a leave application for these dates."}), 400

    days = (end - start).days + 1

    # ---- supporting document (optional, but needed for medical leave) ----
    filename = None
    file = request.files.get("document")
    if file and file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower()
        if ext not in ALLOWED_FILES:
            return jsonify({"error": "Only PDF, JPG or PNG files are allowed."}), 400
        filename = secure_filename(f"{uid}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{ext}")
        file.save(os.path.join(UPLOAD_DIR, filename))

    # emergency leaves go straight to the HOD as well
    is_urgent = 1 if (urgency >= 4 or ltype in ("Family Emergency", "Medical Emergency")) else 0

    leave_id = change("""INSERT INTO leaves (roll_no, leave_type, from_date, to_date, days, reason, urgency,
                         is_urgent, document, address, contact, status, created_at)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,'Pending',?)""",
                      (uid, ltype, f, t, days, reason, urgency, is_urgent, filename,
                       form.get("address", ""), form.get("contact", ""), now()))

    st = run("SELECT * FROM students WHERE roll_no=?", (uid,), one=True)
    who = f"{st['name']} ({uid})"
    notify("student", uid, f"Your {ltype} application #{leave_id} was submitted.")
    for fac in teachers_of_class(st["branch"], st["semester"]):
        if is_urgent:
            notify("faculty", fac["emp_id"], f"URGENT: {who} applied for {ltype} ({f} to {t}).", "urgent")
        else:
            notify("faculty", fac["emp_id"], f"{who} applied for {ltype} ({f} to {t}).")
    if is_urgent:
        for h in hods_of(st["branch"]):
            notify("hod", h["hod_id"], f"URGENT: {who} applied for {ltype} ({f} to {t}). "
                                       "Sent directly to you because it is an emergency.", "urgent")

    msg = "Leave application submitted."
    if is_urgent:
        msg += " It is marked URGENT and has been sent to the HOD directly."
    return jsonify({"message": msg, "id": leave_id})


@app.route("/api/student/leaves/<int:leave_id>/cancel", methods=["POST"])
def cancel_leave(leave_id):
    uid = logged_in("student")
    if not uid:
        return need_login("student")
    lv = run("SELECT * FROM leaves WHERE id=? AND roll_no=?", (leave_id, uid), one=True)
    if not lv:
        return jsonify({"error": "Application not found."}), 404
    if lv["status"] not in ("Pending", "Recommended"):
        return jsonify({"error": "Only pending applications can be cancelled."}), 400
    change("UPDATE leaves SET status='Cancelled' WHERE id=?", (leave_id,))
    notify("student", uid, f"You cancelled application #{leave_id}.")
    return jsonify({"message": "Application cancelled."})


@app.route("/api/student/leaves/<int:leave_id>/document", methods=["POST"])
def upload_later(leave_id):
    """Upload the document later (e.g. medical certificate after visiting doctor)."""
    uid = logged_in("student")
    if not uid:
        return need_login("student")
    lv = run("SELECT * FROM leaves WHERE id=? AND roll_no=?", (leave_id, uid), one=True)
    file = request.files.get("document")
    if not lv or not file:
        return jsonify({"error": "Nothing to upload."}), 400
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_FILES:
        return jsonify({"error": "Only PDF, JPG or PNG files are allowed."}), 400
    filename = secure_filename(f"{uid}_{leave_id}_doc.{ext}")
    file.save(os.path.join(UPLOAD_DIR, filename))
    change("UPDATE leaves SET document=? WHERE id=?", (filename, leave_id))
    return jsonify({"message": "Document uploaded."})


@app.route("/uploads/<path:name>")
def get_upload(name):
    if not session.get("role"):
        return "Please log in", 401
    return send_from_directory(UPLOAD_DIR, name)


# ============================================================
#  FACULTY
# ============================================================

@app.route("/api/faculty/requests")
def faculty_requests():
    uid = logged_in("faculty")
    if not uid:
        return need_login("faculty")
    fac = run("SELECT * FROM faculty WHERE emp_id=?", (uid,), one=True)
    subj = run("SELECT * FROM subjects WHERE code=?", (fac["subject_code"],), one=True)
    if not subj:
        return jsonify({"pending": [], "done": [], "subject": None})

    # all leaves of students who study this teacher's subject
    leaves = run("""SELECT l.* FROM leaves l JOIN students s ON s.roll_no = l.roll_no
                    WHERE s.branch=? AND s.semester=? ORDER BY l.is_urgent DESC, l.id DESC""",
                 (subj["branch"], subj["semester"]))
    pending, done = [], []
    for lv in leaves:
        lv = leave_with_student(lv)
        # attendance of the student in THIS teacher's subject, and after the leave
        rep = attendance_report(lv["roll_no"], lv["from_date"], lv["to_date"])
        mine = next((s for s in rep["subjects"] if s["subject_code"] == subj["code"]), None)
        lv["my_subject"] = mine
        lv["overall"] = rep["overall"]
        lv["overall_after"] = rep["overall_after"]
        lv["leave_days_used"] = leave_days_used(lv["roll_no"])
        if lv["status"] == "Pending":
            pending.append(lv)
        elif lv["status"] != "Cancelled":
            done.append(lv)
    return jsonify({"pending": pending, "done": done, "subject": subj, "min_attendance": MIN_ATTENDANCE})


@app.route("/api/faculty/requests/<int:leave_id>", methods=["POST"])
def faculty_decision(leave_id):
    uid = logged_in("faculty")
    if not uid:
        return need_login("faculty")
    data = request.get_json()
    decision = data.get("decision")          # "recommend" or "reject"
    remark = data.get("remark", "").strip()
    lv = run("SELECT * FROM leaves WHERE id=?", (leave_id,), one=True)
    if not lv or lv["status"] != "Pending":
        return jsonify({"error": "This application was already processed."}), 400
    if decision == "reject" and not remark:
        return jsonify({"error": "Please write a remark when rejecting."}), 400

    fac = run("SELECT * FROM faculty WHERE emp_id=?", (uid,), one=True)
    st = run("SELECT * FROM students WHERE roll_no=?", (lv["roll_no"],), one=True)
    new_status = "Recommended" if decision == "recommend" else "Rejected"
    change("UPDATE leaves SET status=?, faculty_id=?, faculty_remark=?, faculty_time=? WHERE id=?",
           (new_status, uid, remark, now(), leave_id))

    if new_status == "Recommended":
        notify("student", st["roll_no"], f"{fac['name']} recommended your leave #{leave_id}. Waiting for HOD approval.")
        for h in hods_of(st["branch"]):
            kind = "urgent" if lv["is_urgent"] else "info"
            notify("hod", h["hod_id"], f"{fac['name']} recommended the leave of {st['name']} ({st['roll_no']}).", kind)
    else:
        notify("student", st["roll_no"], f"Your leave #{leave_id} was rejected by {fac['name']}. Remark: {remark}")
    return jsonify({"message": "Saved. Leave " + new_status.lower() + "."})


# ============================================================
#  HOD
# ============================================================

@app.route("/api/hod/requests")
def hod_requests():
    uid = logged_in("hod")
    if not uid:
        return need_login("hod")
    hod = run("SELECT * FROM hods WHERE hod_id=?", (uid,), one=True)
    leaves = run("""SELECT l.* FROM leaves l JOIN students s ON s.roll_no = l.roll_no
                    WHERE s.branch=? ORDER BY l.is_urgent DESC, l.id DESC""", (hod["department"],))
    waiting, others = [], []
    for lv in leaves:
        lv = leave_with_student(lv)
        rep = attendance_report(lv["roll_no"], lv["from_date"], lv["to_date"])
        lv["attendance"] = rep
        lv["leave_days_used"] = leave_days_used(lv["roll_no"])
        if lv["status"] == "Recommended" or (lv["status"] == "Pending" and lv["is_urgent"]):
            waiting.append(lv)
        else:
            others.append(lv)
    return jsonify({"waiting": waiting, "others": others, "department": hod["department"],
                    "min_attendance": MIN_ATTENDANCE, "max_leave": MAX_LEAVE_DAYS})


@app.route("/api/hod/requests/<int:leave_id>", methods=["POST"])
def hod_decision(leave_id):
    uid = logged_in("hod")
    if not uid:
        return need_login("hod")
    data = request.get_json()
    decision = data.get("decision")           # "approve" or "reject"
    remark = data.get("remark", "").strip()
    lv = run("SELECT * FROM leaves WHERE id=?", (leave_id,), one=True)
    if not lv or lv["status"] not in ("Pending", "Recommended"):
        return jsonify({"error": "This application was already processed."}), 400
    if decision == "reject" and not remark:
        return jsonify({"error": "Please write a remark when rejecting."}), 400

    new_status = "Approved" if decision == "approve" else "Rejected"
    change("UPDATE leaves SET status=?, hod_id=?, hod_remark=?, hod_time=? WHERE id=?",
           (new_status, uid, remark, now(), leave_id))

    st = run("SELECT * FROM students WHERE roll_no=?", (lv["roll_no"],), one=True)
    text = f"Your {lv['leave_type']} ({lv['from_date']} to {lv['to_date']}) was {new_status.lower()} by the HOD."
    if remark:
        text += " Remark: " + remark
    notify("student", st["roll_no"], text)
    if lv["faculty_id"]:
        notify("faculty", lv["faculty_id"], f"HOD {new_status.lower()} the leave of {st['name']} ({st['roll_no']}).")
    return jsonify({"message": "Leave " + new_status.lower() + "."})


@app.route("/api/hod/students")
def hod_students():
    """Attendance + leave summary of every student in the department (for records and reports)."""
    uid = logged_in("hod")
    if not uid:
        return need_login("hod")
    hod = run("SELECT * FROM hods WHERE hod_id=?", (uid,), one=True)
    students = run("SELECT roll_no, name, semester, section, phone FROM students WHERE branch=? "
                   "ORDER BY semester DESC, roll_no", (hod["department"],))
    for s in students:
        rep = attendance_report(s["roll_no"])
        s["overall"] = rep["overall"]
        s["subjects"] = rep["subjects"]
        s["short_in"] = [x["subject_name"] for x in rep["subjects"] if x["percent"] < MIN_ATTENDANCE]
        counts = run("SELECT status, COUNT(*) AS n, COALESCE(SUM(days),0) AS d FROM leaves "
                     "WHERE roll_no=? GROUP BY status", (s["roll_no"],))
        s["applied"] = sum(c["n"] for c in counts)
        s["approved_days"] = sum(c["d"] for c in counts if c["status"] == "Approved")
        s["rejected"] = sum(c["n"] for c in counts if c["status"] == "Rejected")
    return jsonify({"students": students, "max_leave": MAX_LEAVE_DAYS, "min_attendance": MIN_ATTENDANCE})


# ============================================================

create_tables()
add_sample_data()

if __name__ == "__main__":
    app.run(debug=True)
