
from flask import Flask, render_template, request, redirect, session, url_for
import mysql.connector
import os
import uuid
import re
from datetime import date, datetime
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = "smart_campus_secret_key"

print("APP ROOT:", app.root_path)
print("STATIC FOLDER:", app.static_folder)

image_path = os.path.join(
    app.root_path,
    "static",
    "images",
    "college-campus.png"
)

print("IMAGE PATH:", image_path)
print("IMAGE EXISTS:", os.path.exists(image_path))


# --------------------------------------------------
# NOTICE IMAGE UPLOAD SETTINGS
# --------------------------------------------------

UPLOAD_FOLDER = os.path.join(
    app.root_path, "static", "uploads", "notices"
)

ALLOWED_IMAGE_EXTENSIONS = {
    "png", "jpg", "jpeg", "gif", "webp"
}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_notice_image(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_IMAGE_EXTENSIONS
    )


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_db_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST"),
        port=4000,
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        database=os.environ.get("DB_NAME"),
        ssl_ca="/etc/ssl/certs/ca-certificates.crt",
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        use_pure=True
    )

# --------------------------------------------------
# NOTICE DATABASE SUPPORT
# --------------------------------------------------

def ensure_notice_schema(cursor):

    cursor.execute(
        "SHOW COLUMNS FROM notices LIKE 'image_filename'"
    )

    if cursor.fetchone() is None:
        cursor.execute("""
            ALTER TABLE notices
            ADD COLUMN image_filename VARCHAR(255) NULL
        """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS student_notice_reads (
            student_id INT NOT NULL,
            notice_id INT NOT NULL,
            read_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (student_id, notice_id)
        )
    """)


# --------------------------------------------------
# AUTOMATIC NOTICE DATE DETECTION
# --------------------------------------------------

def extract_notice_date(title, description):

    text = f"{title or ''} {description or ''}"

    month_names = {
        "jan": 1, "january": 1,
        "feb": 2, "february": 2,
        "mar": 3, "march": 3,
        "apr": 4, "april": 4,
        "may": 5,
        "jun": 6, "june": 6,
        "jul": 7, "july": 7,
        "aug": 8, "august": 8,
        "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10,
        "nov": 11, "november": 11,
        "dec": 12, "december": 12
    }

    patterns = [
        (
            r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\.?\s+(\d{4})\b",
            "day_month"
        ),
        (
            r"\b([A-Za-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
            "month_day"
        ),
        (
            r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b",
            "numeric"
        ),
        (
            r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b",
            "iso"
        )
    ]

    for pattern, format_type in patterns:

        for match in re.finditer(pattern, text, re.IGNORECASE):

            parts = match.groups()

            try:

                if format_type == "day_month":
                    day_value = int(parts[0])
                    month_value = month_names[parts[1].lower()]
                    year_value = int(parts[2])

                elif format_type == "month_day":
                    month_value = month_names[parts[0].lower()]
                    day_value = int(parts[1])
                    year_value = int(parts[2])

                elif format_type == "numeric":
                    day_value = int(parts[0])
                    month_value = int(parts[1])
                    year_value = int(parts[2])

                else:
                    year_value = int(parts[0])
                    month_value = int(parts[1])
                    day_value = int(parts[2])

                return date(
                    year_value,
                    month_value,
                    day_value
                )

            except (ValueError, KeyError):
                continue

    return None


# --------------------------------------------------
# EVENT DATABASE SUPPORT
# --------------------------------------------------

def ensure_events_table(cursor):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INT AUTO_INCREMENT PRIMARY KEY,
            title VARCHAR(150) NULL,
            event_name VARCHAR(150) NULL,
            event_date DATE NOT NULL,
            event_time VARCHAR(20) NULL,
            venue VARCHAR(150) NULL,
            description TEXT NULL,
            poster_file VARCHAR(255) NULL,
            brochure_file VARCHAR(255) NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    required_columns = {
        "title": "VARCHAR(150) NULL",
        "event_name": "VARCHAR(150) NULL",
        "event_time": "VARCHAR(20) NULL",
        "venue": "VARCHAR(150) NULL",
        "description": "TEXT NULL",
        "poster_file": "VARCHAR(255) NULL",
        "brochure_file": "VARCHAR(255) NULL"
    }

    for column_name, column_definition in required_columns.items():

        cursor.execute(
            f"SHOW COLUMNS FROM events LIKE '{column_name}'"
        )

        if cursor.fetchone() is None:
            cursor.execute(
                f"ALTER TABLE events ADD COLUMN "
                f"{column_name} {column_definition}"
            )

    # Copy old event names into the title column.
    cursor.execute("""
        UPDATE events
        SET title = event_name
        WHERE (title IS NULL OR title = '')
        AND event_name IS NOT NULL
    """)

    cursor.execute("""
        UPDATE events
        SET event_name = title
        WHERE (event_name IS NULL OR event_name = '')
        AND title IS NOT NULL
    """)

    ensure_event_competitions_table(cursor)


def ensure_event_competitions_table(cursor):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_competitions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            event_id INT NOT NULL,
            competition_name VARCHAR(150) NOT NULL,
            competition_time VARCHAR(30) NULL,
            venue VARCHAR(150) NULL
        )
    """)


def ensure_event_registrations_table(cursor):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_registrations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            event_id INT NOT NULL,
            student_id INT NOT NULL,
            competition_name VARCHAR(150) NOT NULL,
            participation_type VARCHAR(20) NOT NULL,
            additional_details TEXT NULL,
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY unique_event_student (event_id, student_id)
        )
    """)


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("login.html")


# --------------------------------------------------
# STUDENT LOGIN
# --------------------------------------------------

@app.route("/student-login", methods=["GET", "POST"])
def student_login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT * FROM students WHERE username=%s",
                (username,)
            )

            student = cursor.fetchone()

        finally:
            cursor.close()
            db.close()

        if student and check_password_hash(
            student["password"], password
        ):

            # Remove any previous admin/student login before starting a new student session.
            session.clear()
            session["student_id"] = student["id"]
            session["student_name"] = student["name"]

            if student.get("profile_completed") == 0:
                return redirect("/complete-profile")

            return redirect("/student-dashboard")

        return "Invalid Student Username or Password!"

    return render_template("student_login.html")


# --------------------------------------------------
# COMPLETE / UPDATE STUDENT PROFILE
# --------------------------------------------------

@app.route("/complete-profile", methods=["GET", "POST"])
def complete_profile():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            dob = request.form.get("dob", "").strip()
            gender = request.form.get("gender", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()

            if not all([
                dob, gender, email, phone, address
            ]):
                return "Please fill all profile details!"

            cursor.execute("""
                UPDATE students
                SET dob=%s,
                    gender=%s,
                    email=%s,
                    phone=%s,
                    address=%s,
                    profile_completed=1
                WHERE id=%s
            """, (
                dob,
                gender,
                email,
                phone,
                address,
                session["student_id"]
            ))

            db.commit()

            return redirect("/student-dashboard")

        cursor.execute("""
            SELECT dob, gender, email, phone, address
            FROM students
            WHERE id=%s
        """, (session["student_id"],))

        student = cursor.fetchone()

        if not student:
            session.clear()
            return redirect("/student-login")

        return render_template(
            "student_profile.html",
            student=student
        )

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT DASHBOARD
# --------------------------------------------------

@app.route("/student-dashboard")
def student_dashboard():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    student = None
    notice_count = 0
    complaint_count = 0
    upcoming_notices = []
    upcoming_events = []

    try:

        cursor.execute("""
            SELECT profile_completed
            FROM students
            WHERE id=%s
        """, (session["student_id"],))

        student = cursor.fetchone()

        if student:

            ensure_notice_schema(cursor)
            ensure_events_table(cursor)
            db.commit()

            # UNREAD NOTICE COUNT
            cursor.execute("""
                SELECT COUNT(*) AS notice_count
                FROM notices n
                LEFT JOIN student_notice_reads r
                    ON r.notice_id = n.id
                    AND r.student_id = %s
                WHERE r.notice_id IS NULL
            """, (session["student_id"],))

            notice_count = cursor.fetchone()["notice_count"]

            # UNREAD COMPLAINT MESSAGE COUNT
            cursor.execute("""
                SELECT COUNT(*) AS complaint_count
                FROM complaints
                WHERE student_id = %s
                AND message_read = 0
            """, (session["student_id"],))

            complaint_count = cursor.fetchone()["complaint_count"]

            # GET NOTICES
            cursor.execute("""
                SELECT id, title, description
                FROM notices
                ORDER BY created_at DESC, id DESC
            """)

            all_notices = cursor.fetchall()
            today = date.today()

            for notice in all_notices:

                notice_date = extract_notice_date(
                    notice["title"],
                    notice["description"]
                )

                if notice_date:

                    days_remaining = (
                        notice_date - today
                    ).days

                    if 0 <= days_remaining <= 2:
                        notice["event_date"] = notice_date
                        upcoming_notices.append(notice)

            # GET UPCOMING EVENTS
            cursor.execute("""
                SELECT id, title, event_date, description,
                       poster_file, brochure_file
                FROM events
                WHERE event_date >= CURDATE()
                ORDER BY event_date ASC, id DESC
            """)

            upcoming_events = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    if not student:
        session.clear()
        return redirect("/student-login")

    if student["profile_completed"] == 0:
        return redirect("/complete-profile")

    return render_template(
        "student_dashboard.html",
        student_name=session.get("student_name", ""),
        notice_count=notice_count,
        complaint_count=complaint_count,
        upcoming_notices=upcoming_notices,
        upcoming_events=upcoming_events
    )


# --------------------------------------------------
# ADMIN LOGIN
# --------------------------------------------------

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get("password", "")

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:

            cursor.execute(
                "SELECT * FROM admins WHERE username=%s",
                (username,)
            )

            admin = cursor.fetchone()

        finally:
            cursor.close()
            db.close()

        if admin and check_password_hash(
            admin["password"], password
        ):

            # Remove any previous student login so the admin layout is shown.
            session.clear()
            session["admin_id"] = admin["id"]

            return redirect("/admin-dashboard")

        return "Invalid Admin Username or Password!"

    return render_template("admin_login.html")


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------

@app.route("/admin-dashboard")
def admin_dashboard():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT COUNT(*) AS admin_complaint_count
            FROM complaints
            WHERE admin_read = 0
        """)

        admin_complaint_count = cursor.fetchone()[
            "admin_complaint_count"
        ]

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_dashboard.html",
        admin_complaint_count=admin_complaint_count
    )


# --------------------------------------------------
# ADMIN MARKS MENU
# --------------------------------------------------

@app.route("/admin-marks-menu")
def admin_marks_menu():

    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template("admin_marks_menu.html")


# --------------------------------------------------
# STUDENT MANAGEMENT
# --------------------------------------------------

@app.route("/students")
def students():

    if "admin_id" not in session:
        return redirect("/admin-login")

    year = request.args.get("year", "").strip()

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if year:

            cursor.execute("""
                SELECT id, register_no, name,
                       username, department, year
                FROM students
                WHERE year=%s
                ORDER BY CAST(register_no AS UNSIGNED) ASC
            """, (year,))

        else:

            cursor.execute("""
                SELECT id, register_no, name,
                       username, department, year
                FROM students
                ORDER BY year,
                         CAST(register_no AS UNSIGNED) ASC
            """)

        student_list = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "students.html",
        students=student_list,
        selected_year=year if year else None
    )


# --------------------------------------------------
# VIEW STUDENT PROFILE
# --------------------------------------------------

@app.route("/student-details/<int:student_id>")
def student_details(student_id):

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, register_no, name, department, year,
                   dob, gender, email, phone, address,
                   profile_completed
            FROM students
            WHERE id=%s
        """, (student_id,))

        student = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not student:
        return "Student Record Not Found!"

    return render_template(
        "student_details.html",
        student=student
    )


# --------------------------------------------------
# ADD STUDENT
# --------------------------------------------------

@app.route("/add-student", methods=["GET", "POST"])
def add_student():

    if "admin_id" not in session:
        return redirect("/admin-login")

    if request.method == "POST":

        register_no = request.form.get(
            "register_no", ""
        ).strip()

        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()

        if not all([
            register_no, name, username,
            password, department, year
        ]):
            return "Please fill all student details!"

        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()

        try:

            cursor.execute("""
                INSERT INTO students
                (register_no, name, username, password,
                 department, year, profile_completed)
                VALUES (%s, %s, %s, %s, %s, %s, 0)
            """, (
                register_no,
                name,
                username,
                hashed_password,
                department,
                year
            ))

            db.commit()

        except mysql.connector.IntegrityError:

            db.rollback()

            return "Register number or username already exists!"

        finally:
            cursor.close()
            db.close()

        return redirect("/students")

    return render_template("add_student.html")


# --------------------------------------------------
# ADMIN ATTENDANCE MENU
# --------------------------------------------------

@app.route("/admin-attendance-menu")
def admin_attendance_menu():

    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template("admin_attendance_menu.html")


# --------------------------------------------------
# ADMIN MARK ATTENDANCE
# --------------------------------------------------

@app.route("/admin-attendance", methods=["GET", "POST"])
def admin_attendance():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            attendance_date = request.form.get(
                "attendance_date", ""
            ).strip()

            hour_number = request.form.get(
                "hour_number", ""
            ).strip()

            try:
                date.fromisoformat(attendance_date)
                hour_number = int(hour_number)

            except (ValueError, TypeError):
                return "Please select a valid date and hour!"

            if hour_number < 1 or hour_number > 8:
                return "Hour must be between 1 and 8!"

            cursor.execute("SELECT id FROM students")
            student_list = cursor.fetchall()

            if not student_list:
                return "No students found!"

            for student in student_list:

                student_id = student["id"]

                status = request.form.get(
                    "status_" + str(student_id),
                    "Present"
                )

                if status not in ["Present", "Absent"]:
                    return "Invalid Attendance Status!"

                cursor.execute("""
                    INSERT INTO attendance
                    (student_id, attendance_date,
                     hour_number, status)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                    status = VALUES(status)
                """, (
                    student_id,
                    attendance_date,
                    hour_number,
                    status
                ))

            db.commit()

            return redirect(
                url_for("admin_attendance", saved=1)
            )

        cursor.execute("""
            SELECT id, register_no, name, department, year
            FROM students
            ORDER BY CAST(register_no AS UNSIGNED) ASC
        """)

        student_list = cursor.fetchall()
        saved = request.args.get("saved") == "1"

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_attendance.html",
        students=student_list,
        saved=saved
    )


# --------------------------------------------------
# ADMIN VIEW AND UPDATE ATTENDANCE
# --------------------------------------------------

@app.route("/admin-view-attendance", methods=["GET", "POST"])
def admin_view_attendance():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            attendance_date = request.form.get(
                "attendance_date", ""
            ).strip()

            hour_number = request.form.get(
                "hour_number", ""
            ).strip()

            try:
                date.fromisoformat(attendance_date)
                hour_number = int(hour_number)

            except (ValueError, TypeError):
                return "Please select a valid date and hour!"

            if hour_number < 1 or hour_number > 8:
                return "Hour must be between 1 and 8!"

            cursor.execute("SELECT id FROM students")
            student_list = cursor.fetchall()

            for student in student_list:

                student_id = student["id"]

                status = request.form.get(
                    "status_" + str(student_id), ""
                )

                if not status:
                    continue

                if status not in ["Present", "Absent"]:
                    return "Invalid Attendance Status!"

                cursor.execute("""
                    INSERT INTO attendance
                    (student_id, attendance_date,
                     hour_number, status)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                    status = VALUES(status)
                """, (
                    student_id,
                    attendance_date,
                    hour_number,
                    status
                ))

            db.commit()

            return redirect(url_for(
                "admin_view_attendance",
                attendance_date=attendance_date,
                hour_number=hour_number,
                saved=1
            ))

        selected_date = request.args.get(
            "attendance_date", ""
        ).strip()

        selected_hour = request.args.get(
            "hour_number", ""
        ).strip()

        saved = request.args.get("saved") == "1"

        student_list = []
        attendance_map = {}

        if selected_date and selected_hour:

            try:
                date.fromisoformat(selected_date)
                selected_hour = int(selected_hour)

            except (ValueError, TypeError):
                return "Please select a valid date and hour!"

            if selected_hour < 1 or selected_hour > 8:
                return "Please select a valid hour!"

            cursor.execute("""
                SELECT id, register_no, name, department, year
                FROM students
                ORDER BY CAST(register_no AS UNSIGNED) ASC
            """)

            student_list = cursor.fetchall()

            cursor.execute("""
                SELECT student_id, status
                FROM attendance
                WHERE attendance_date = %s
                AND hour_number = %s
            """, (selected_date, selected_hour))

            records = cursor.fetchall()

            attendance_map = {
                record["student_id"]: record["status"]
                for record in records
            }

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_view_attendance.html",
        students=student_list,
        attendance_map=attendance_map,
        selected_date=selected_date,
        selected_hour=selected_hour,
        saved=saved
    )


# --------------------------------------------------
# STUDENT ATTENDANCE
# --------------------------------------------------

@app.route("/student-attendance")
def student_attendance():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT attendance_date, hour_number, status
            FROM attendance
            WHERE student_id=%s
            ORDER BY attendance_date DESC, hour_number ASC
        """, (session["student_id"],))

        attendance_records = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    total_hours = len(attendance_records)

    present_hours = sum(
        1 for record in attendance_records
        if record["status"] == "Present"
    )

    absent_hours = sum(
        1 for record in attendance_records
        if record["status"] == "Absent"
    )

    percentage = (
        round((present_hours / total_hours) * 100, 2)
        if total_hours else 0
    )

    return render_template(
        "student_attendance.html",
        attendance_records=attendance_records,
        total_hours=total_hours,
        present_hours=present_hours,
        absent_hours=absent_hours,
        percentage=percentage
    )


# --------------------------------------------------
# ADMIN MARKS
# --------------------------------------------------

@app.route("/admin-marks", methods=["GET", "POST"])
def admin_marks():

    if "admin_id" not in session:
        return redirect("/admin-login")

    subjects = [
        "5G TECHNOLOGY",
        "DATA VISUALIZATION"
    ]

    selected_subject = (
        request.form.get("subject", "").strip()
        if request.method == "POST"
        else request.args.get("subject", "").strip()
    )

    if selected_subject not in subjects:
        selected_subject = ""

    assessments = [
        ("CA1", 60),
        ("CA2", 60),
        ("CA3", 60),
        ("CA4", 100)
    ]

    students = []
    marks_data = {}
    message = ""
    error = ""

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, register_no, name
            FROM students
            ORDER BY CAST(register_no AS UNSIGNED) ASC
        """)

        students = cursor.fetchall()

        if selected_subject and request.method == "POST":

            entries = []

            for student in students:

                for ca_name, total_marks in assessments:

                    raw_mark = request.form.get(
                        f"mark_{student['id']}_{ca_name}",
                        ""
                    ).strip()

                    if raw_mark == "":
                        continue

                    try:
                        mark_value = int(raw_mark)

                    except ValueError:
                        error = (
                            f"Invalid marks for "
                            f"{student['name']} - {ca_name}"
                        )
                        break

                    if mark_value < 0 or mark_value > total_marks:

                        error = (
                            f"{student['name']} - {ca_name}: "
                            f"Enter marks between 0 and {total_marks}"
                        )
                        break

                    entries.append((
                        student["id"],
                        f"{selected_subject} - {ca_name}",
                        mark_value
                    ))

                if error:
                    break

            if not error:

                for student_id, subject_name, mark_value in entries:

                    cursor.execute("""
                        SELECT id
                        FROM marks
                        WHERE student_id=%s AND subject=%s
                        LIMIT 1
                    """, (student_id, subject_name))

                    existing = cursor.fetchone()

                    if existing:

                        cursor.execute("""
                            UPDATE marks
                            SET marks=%s
                            WHERE id=%s
                        """, (
                            mark_value,
                            existing["id"]
                        ))

                    else:

                        cursor.execute("""
                            INSERT INTO marks
                            (student_id, subject, marks)
                            VALUES (%s, %s, %s)
                        """, (
                            student_id,
                            subject_name,
                            mark_value
                        ))

                db.commit()

                return redirect(url_for(
                    "admin_marks",
                    subject=selected_subject,
                    saved=1
                ))

        if selected_subject:

            cursor.execute("""
                SELECT student_id, subject, marks
                FROM marks
                WHERE subject LIKE %s
            """, (selected_subject + " - CA%",))

            for record in cursor.fetchall():

                ca_name = record["subject"].split(" - ")[-1]

                if ca_name in ("CA1", "CA2", "CA3", "CA4"):

                    marks_data.setdefault(
                        record["student_id"], {}
                    )[ca_name] = record["marks"]

        if request.args.get("saved") == "1":
            message = "All entered marks saved successfully."

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_marks.html",
        subjects=subjects,
        selected_subject=selected_subject,
        students=students,
        assessments=assessments,
        marks_data=marks_data,
        message=message,
        error=error
    )


# OLD MARKS URL REDIRECT
@app.route("/admin-view-marks")
def admin_view_marks():
    return redirect(url_for("admin_marks"))


# --------------------------------------------------
# STUDENT MARKS
# --------------------------------------------------

@app.route("/student-marks")
def student_marks():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT subject, marks
            FROM marks
            WHERE student_id=%s
        """, (session["student_id"],))

        records = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    marks_data = {
        record["subject"]: record["marks"]
        for record in records
    }

    fiveg_keys = [
        "5G TECHNOLOGY - CA1",
        "5G TECHNOLOGY - CA2",
        "5G TECHNOLOGY - CA3",
        "5G TECHNOLOGY - CA4"
    ]

    dv_keys = [
        "DATA VISUALIZATION - CA1",
        "DATA VISUALIZATION - CA2",
        "DATA VISUALIZATION - CA3",
        "DATA VISUALIZATION - CA4"
    ]

    fiveg_total = None
    dv_total = None

    if all(key in marks_data for key in fiveg_keys):
        fiveg_total = sum(
            float(marks_data[key]) for key in fiveg_keys
        )

    if all(key in marks_data for key in dv_keys):
        dv_total = sum(
            float(marks_data[key]) for key in dv_keys
        )

    return render_template(
        "student_marks.html",
        marks_data=marks_data,
        fiveg_total=fiveg_total,
        dv_total=dv_total,
        inhouse_total=None
    )


# --------------------------------------------------
# ADMIN NOTICE MANAGEMENT
# --------------------------------------------------

@app.route("/admin-notices", methods=["GET", "POST"])
def admin_notices():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    message = ""
    image_filename = None
    show_all = False
    notices = []

    try:

        ensure_notice_schema(cursor)
        db.commit()

        if request.method == "POST":

            title = request.form.get("title", "").strip()
            description = request.form.get(
                "description", ""
            ).strip()

            image = request.files.get("notice_image")

            if not title or not description:

                message = (
                    "Please enter both notice title and description."
                )

            elif (
                image
                and image.filename
                and not allowed_notice_image(image.filename)
            ):

                message = (
                    "Upload only JPG, JPEG, PNG, GIF or WEBP images."
                )

            else:

                if image and image.filename:

                    safe_name = secure_filename(image.filename)
                    extension = safe_name.rsplit(".", 1)[1].lower()

                    image_filename = (
                        f"{uuid.uuid4().hex}.{extension}"
                    )

                    saved_path = os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        image_filename
                    )

                    image.save(saved_path)

                try:

                    cursor.execute("""
                        INSERT INTO notices
                        (title, description, image_filename)
                        VALUES (%s, %s, %s)
                    """, (
                        title,
                        description,
                        image_filename
                    ))

                    db.commit()

                    message = "Notice published successfully!"

                except Exception:

                    db.rollback()

                    if image_filename:

                        saved_path = os.path.join(
                            app.config["UPLOAD_FOLDER"],
                            image_filename
                        )

                        if os.path.isfile(saved_path):
                            os.remove(saved_path)

                    raise

        show_all = request.args.get("view") == "all"

        if show_all:

            cursor.execute("""
                SELECT id, title, description,
                       image_filename, created_at
                FROM notices
                ORDER BY created_at DESC, id DESC
            """)

            notices = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_notices.html",
        notices=notices,
        message=message,
        show_all=show_all
    )


# --------------------------------------------------
# DELETE NOTICE
# --------------------------------------------------

@app.route("/delete-notice/<int:notice_id>", methods=["POST"])
def delete_notice(notice_id):

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    image_filename = None

    try:

        ensure_notice_schema(cursor)

        cursor.execute("""
            SELECT image_filename
            FROM notices
            WHERE id=%s
        """, (notice_id,))

        notice = cursor.fetchone()

        if notice:
            image_filename = notice.get("image_filename")

        cursor.execute(
            "DELETE FROM notices WHERE id=%s",
            (notice_id,)
        )

        db.commit()

    finally:
        cursor.close()
        db.close()

    if image_filename:

        saved_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            image_filename
        )

        if os.path.isfile(saved_path):
            os.remove(saved_path)

    return redirect("/admin-notices?view=all")


# --------------------------------------------------
# STUDENT NOTICE PAGE
# --------------------------------------------------

@app.route("/student-notices")
def student_notices():

    if "student_id" not in session:
        return redirect("/student-login")

    student_id = session["student_id"]
    show_all = request.args.get("view") == "all"

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_notice_schema(cursor)
        db.commit()

        cursor.execute("""
            SELECT n.id, n.title, n.description,
                   n.image_filename, n.created_at
            FROM notices n
            LEFT JOIN student_notice_reads r
                ON r.notice_id = n.id
                AND r.student_id = %s
            WHERE r.notice_id IS NULL
            ORDER BY n.created_at DESC, n.id DESC
        """, (student_id,))

        unread_notices = cursor.fetchall()

        if show_all:

            cursor.execute("""
                SELECT id, title, description,
                       image_filename, created_at
                FROM notices
                ORDER BY created_at DESC, id DESC
            """)

            notices = cursor.fetchall()

        else:
            notices = []

        # MARK NOTICES AS READ
        cursor.execute("""
            INSERT IGNORE INTO student_notice_reads
            (student_id, notice_id)
            SELECT %s, id FROM notices
        """, (student_id,))

        db.commit()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "student_notices.html",
        unread_notices=unread_notices,
        notices=notices,
        show_all=show_all
    )


# --------------------------------------------------
# TIMETABLE SETTINGS
# --------------------------------------------------

TIMETABLE_PERIODS = [
    (1, "9:20–10:10 AM"),
    (2, "10:10–11:00 AM"),
    (3, "11:10–12:00 PM"),
    (4, "12:00–12:50 PM"),
    (5, "1:30–2:20 PM"),
    (6, "2:20–3:10 PM"),
    (7, "3:20–4:10 PM"),
    (8, "4:10–5:00 PM")
]

TIMETABLE_DAYS = [
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY"
]


def ensure_timetable_schema(cursor):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS timetable (
            id INT AUTO_INCREMENT PRIMARY KEY,
            day_name VARCHAR(15) NOT NULL,
            period_no TINYINT NOT NULL,
            subject_name VARCHAR(100) NOT NULL DEFAULT '',
            faculty_name VARCHAR(100) NOT NULL DEFAULT '',
            duration_hours TINYINT NOT NULL DEFAULT 1,
            UNIQUE KEY unique_day_period (day_name, period_no)
        )
    """)

    cursor.execute(
        "SHOW COLUMNS FROM timetable LIKE 'duration_hours'"
    )

    if cursor.fetchone() is None:

        cursor.execute("""
            ALTER TABLE timetable
            ADD COLUMN duration_hours TINYINT NOT NULL DEFAULT 1
        """)


def get_timetable_records(cursor):

    cursor.execute("""
        SELECT day_name, period_no, subject_name,
               faculty_name, duration_hours
        FROM timetable
        ORDER BY FIELD(
            day_name,
            'MONDAY',
            'TUESDAY',
            'WEDNESDAY',
            'THURSDAY',
            'FRIDAY'
        ), period_no
    """)

    return cursor.fetchall()


def build_timetable_map(records):

    return {
        (row["day_name"], row["period_no"]): row
        for row in records
    }


# --------------------------------------------------
# ADMIN TIMETABLE MENU
# --------------------------------------------------

@app.route("/admin-timetable-menu")
def admin_timetable_menu():

    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template("admin_timetable_menu.html")


# --------------------------------------------------
# ADMIN VIEW TIMETABLE
# --------------------------------------------------

@app.route("/admin-view-timetable")
def admin_view_timetable():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_timetable_schema(cursor)
        db.commit()

        timetable_records = get_timetable_records(cursor)

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_view_timetable.html",
        days=TIMETABLE_DAYS,
        periods=TIMETABLE_PERIODS,
        timetable_map=build_timetable_map(timetable_records)
    )


# --------------------------------------------------
# ADMIN EDIT TIMETABLE
# --------------------------------------------------

@app.route("/admin-edit-timetable", methods=["GET", "POST"])
def admin_edit_timetable():

    if "admin_id" not in session:
        return redirect("/admin-login")

    selected_day = request.values.get(
        "day_name", "MONDAY"
    ).strip().upper()

    try:
        selected_period = int(
            request.values.get("period_no", "1")
        )

    except (TypeError, ValueError):
        selected_period = 1

    if selected_day not in TIMETABLE_DAYS:
        selected_day = "MONDAY"

    if selected_period not in range(1, 9):
        selected_period = 1

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    saved = request.args.get("saved") == "1"
    error = ""
    edit_item = None
    timetable_records = []

    try:

        ensure_timetable_schema(cursor)
        db.commit()

        if request.method == "POST":

            subject_name = request.form.get(
                "subject_name", ""
            ).strip()

            faculty_name = request.form.get(
                "faculty_name", ""
            ).strip()

            try:
                duration_hours = int(
                    request.form.get("duration_hours", "1")
                )

            except (TypeError, ValueError):
                duration_hours = 0

            if not subject_name:

                error = "Please enter the subject name."

            elif duration_hours not in range(1, 9):

                error = "Select a valid number of hours."

            elif selected_period + duration_hours - 1 > 8:

                error = (
                    "This block goes beyond Period 8. "
                    "Choose a shorter duration."
                )

            else:

                block_end = (
                    selected_period + duration_hours - 1
                )

                cursor.execute("""
                    SELECT period_no, duration_hours
                    FROM timetable
                    WHERE day_name=%s
                    AND period_no<>%s
                """, (
                    selected_day,
                    selected_period
                ))

                existing_blocks = cursor.fetchall()

                overlap = any(
                    int(row["period_no"]) <= block_end
                    and (
                        int(row["period_no"])
                        + int(row["duration_hours"] or 1) - 1
                    ) >= selected_period
                    for row in existing_blocks
                )

                if overlap:

                    error = (
                        "These hours overlap with another saved "
                        "timetable block. Select a free period."
                    )

                else:

                    cursor.execute("""
                        INSERT INTO timetable
                        (day_name, period_no, subject_name,
                         faculty_name, duration_hours)
                        VALUES (%s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                        subject_name=VALUES(subject_name),
                        faculty_name=VALUES(faculty_name),
                        duration_hours=VALUES(duration_hours)
                    """, (
                        selected_day,
                        selected_period,
                        subject_name,
                        faculty_name,
                        duration_hours
                    ))

                    db.commit()

                    return redirect(url_for(
                        "admin_edit_timetable",
                        day_name=selected_day,
                        period_no=selected_period,
                        saved=1
                    ))

        cursor.execute("""
            SELECT day_name, period_no, subject_name,
                   faculty_name, duration_hours
            FROM timetable
            WHERE day_name=%s AND period_no=%s
        """, (
            selected_day,
            selected_period
        ))

        edit_item = cursor.fetchone()

        timetable_records = get_timetable_records(cursor)

    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_edit_timetable.html",
        days=TIMETABLE_DAYS,
        periods=TIMETABLE_PERIODS,
        selected_day=selected_day,
        selected_period=selected_period,
        edit_item=edit_item,
        saved=saved,
        error=error,
        timetable_map=build_timetable_map(timetable_records)
    )


# --------------------------------------------------
# STUDENT TIMETABLE
# --------------------------------------------------

@app.route("/student-timetable")
def student_timetable():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_timetable_schema(cursor)
        db.commit()

        cursor.execute("""
            SELECT year, department
            FROM students
            WHERE id=%s
        """, (session["student_id"],))

        student = cursor.fetchone()

        if not student:
            session.clear()
            return redirect("/student-login")

        year_value = str(
            student.get("year") or ""
        ).strip().upper()

        department_value = str(
            student.get("department") or ""
        ).strip().upper()

        if not (
            year_value in (
                "III", "III YEAR", "3", "3RD YEAR"
            )
            and department_value in (
                "CSE",
                "COMPUTER SCIENCE AND ENGINEERING"
            )
        ):
            return (
                "This timetable is available only "
                "for III YEAR CSE students."
            )

        timetable_records = get_timetable_records(cursor)

    finally:
        cursor.close()
        db.close()

    return render_template(
        "student_timetable.html",
        days=TIMETABLE_DAYS,
        periods=TIMETABLE_PERIODS,
        timetable_map=build_timetable_map(timetable_records)
    )


# --------------------------------------------------
# STUDENT COMPLAINT MENU
# --------------------------------------------------

@app.route("/student-complaint-menu")
def student_complaint_menu():

    if "student_id" not in session:
        return redirect("/student-login")

    return render_template("student_complaint_menu.html")


# --------------------------------------------------
# STUDENT COMPLAINT
# --------------------------------------------------

@app.route("/student-complaint", methods=["GET", "POST"])
def student_complaint():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            subject = request.form.get(
                "subject", ""
            ).strip()

            category = request.form.get(
                "category", ""
            ).strip()

            description = request.form.get(
                "description", ""
            ).strip()

            if not subject or not category or not description:
                return "Please fill all complaint details!"

            cursor.execute("""
                INSERT INTO complaints
                (student_id, subject, category, description)
                VALUES (%s, %s, %s, %s)
            """, (
                session["student_id"],
                subject,
                category,
                description
            ))

            db.commit()

            return redirect("/student-my-complaints")

        return render_template("student_complaint.html")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT VIEW MY COMPLAINTS
# --------------------------------------------------

@app.route("/student-my-complaints")
def student_my_complaints():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute("""
            UPDATE complaints
            SET message_read = 1
            WHERE student_id = %s
        """, (session["student_id"],))

        db.commit()

        cursor.execute("""
            SELECT *
            FROM complaints
            WHERE student_id = %s
            ORDER BY created_at DESC
        """, (session["student_id"],))

        complaints = cursor.fetchall()

        return render_template(
            "student_my_complaints.html",
            complaints=complaints
        )

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT DELETE COMPLAINT
# --------------------------------------------------

@app.route(
    "/student-delete-complaint/<int:complaint_id>",
    methods=["POST"]
)
def student_delete_complaint(complaint_id):

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor()

    try:

        cursor.execute("""
            DELETE FROM complaints
            WHERE id=%s AND student_id=%s
        """, (
            complaint_id,
            session["student_id"]
        ))

        db.commit()

        if cursor.rowcount == 0:
            return (
                "Complaint not found or you cannot "
                "delete this complaint!"
            )

        return redirect("/student-my-complaints")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN COMPLAINT MANAGEMENT
# --------------------------------------------------

@app.route("/admin-complaints", methods=["GET", "POST"])
def admin_complaints():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        if request.method == "POST":

            complaint_id = request.form.get(
                "complaint_id", ""
            ).strip()

            status = request.form.get(
                "status", ""
            ).strip()

            if status not in [
                "Pending",
                "In Process",
                "Resolved"
            ]:
                return "Invalid complaint status!"

            try:
                complaint_id = int(complaint_id)

            except (TypeError, ValueError):
                return "Invalid complaint ID!"

            cursor.execute("""
                UPDATE complaints
                SET status = %s,
                    message_read = 0
                WHERE id = %s
            """, (
                status,
                complaint_id
            ))

            db.commit()

            return redirect(
                url_for("admin_complaints", updated=1)
            )

        # MARK ADMIN NOTIFICATIONS AS READ
        cursor.execute("""
            UPDATE complaints
            SET admin_read = 1
            WHERE admin_read = 0
        """)

        db.commit()

        cursor.execute("""
            SELECT c.id, c.student_id, c.subject,
                   c.category, c.description, c.status,
                   c.created_at,
                   s.name AS student_name,
                   s.register_no
            FROM complaints c
            LEFT JOIN students s
                ON s.id = c.student_id
            ORDER BY c.created_at DESC, c.id DESC
        """)

        complaints = cursor.fetchall()

        updated = request.args.get("updated") == "1"

        return render_template(
            "admin_complaints.html",
            complaints=complaints,
            updated=updated
        )

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN EVENTS MENU
# --------------------------------------------------

@app.route("/admin-events-menu")
def admin_events_menu():

    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template("admin_events_menu.html")


# --------------------------------------------------
# ADMIN ADD NEW EVENT
# --------------------------------------------------

@app.route("/admin-new-event", methods=["GET", "POST"])
def admin_new_event():

    if "admin_id" not in session:
        return redirect("/admin-login")

    upload_folder = os.path.join(
        app.root_path,
        "static",
        "uploads",
        "events"
    )

    os.makedirs(upload_folder, exist_ok=True)

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    saved_files = []

    try:

        ensure_events_table(cursor)
        db.commit()

        if request.method == "POST":

            event_name = request.form.get(
                "title", ""
            ).strip()

            event_date_text = request.form.get(
                "event_date", ""
            ).strip()

            description = request.form.get(
                "description", ""
            ).strip() or None

            names = request.form.getlist(
                "competition_name[]"
            )

            hours = request.form.getlist(
                "competition_hour[]"
            )

            minutes = request.form.getlist(
                "competition_minute[]"
            )

            ampms = request.form.getlist(
                "competition_ampm[]"
            )

            venues = request.form.getlist(
                "competition_venue[]"
            )

            if not event_name or not event_date_text:
                return "Please enter event name and date!", 400

            try:

                event_date = datetime.strptime(
                    event_date_text,
                    "%d-%m-%Y"
                ).date()

            except ValueError:

                return (
                    "Invalid date! Enter date as DD-MM-YYYY.",
                    400
                )

            competitions = []

            if not (
                len(names) == len(hours)
                == len(minutes) == len(ampms) == len(venues)
            ):
                return "Invalid competition details!", 400

            for name, hour, minute, ampm, venue in zip(
                names, hours, minutes, ampms, venues
            ):

                name = name.strip()
                hour = hour.strip()
                minute = minute.strip()
                ampm = ampm.strip()
                venue = venue.strip()

                if name or hour or minute or ampm or venue:

                    if not all([
                        name, hour, minute, ampm, venue
                    ]):
                        return (
                            "Complete all competition details!",
                            400
                        )

                    if hour not in {
                        "01", "02", "03", "04", "05", "06",
                        "07", "08", "09", "10", "11", "12"
                    }:
                        return "Invalid competition hour!", 400

                    if minute not in {
                        "00", "15", "30", "45"
                    }:
                        return "Invalid competition minute!", 400

                    if ampm not in {"AM", "PM"}:
                        return "Select AM or PM!", 400

                    competition_time = f"{hour}:{minute} {ampm}"

                    competitions.append((
                        name,
                        competition_time,
                        venue
                    ))

            poster_name = None
            brochure_name = None

            uploaded_files = request.files.getlist(
                "event_files"
            )

            for file in uploaded_files:

                if not file or not file.filename:
                    continue

                filename = secure_filename(file.filename)

                extension = (
                    filename.rsplit(".", 1)[-1].lower()
                    if "." in filename else ""
                )

                if extension in {"jpg", "jpeg", "png"}:

                    if poster_name is not None:
                        return "Upload only one poster!", 400

                    unique_name = (
                        str(uuid.uuid4()) + "." + extension
                    )

                    file.save(
                        os.path.join(upload_folder, unique_name)
                    )

                    saved_files.append(unique_name)
                    poster_name = unique_name

                elif extension == "pdf":

                    if brochure_name is not None:
                        return "Upload only one PDF brochure!", 400

                    unique_name = str(uuid.uuid4()) + ".pdf"

                    file.save(
                        os.path.join(upload_folder, unique_name)
                    )

                    saved_files.append(unique_name)
                    brochure_name = unique_name

                else:

                    return (
                        "Only JPG, PNG and PDF files are allowed!",
                        400
                    )

            cursor.execute("""
                INSERT INTO events
                (title, event_name, event_date,
                 description, poster_file, brochure_file)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                event_name,
                event_name,
                event_date,
                description,
                poster_name,
                brochure_name
            ))

            event_id = cursor.lastrowid

            for name, competition_time, venue in competitions:

                cursor.execute("""
                    INSERT INTO event_competitions
                    (event_id, competition_name,
                     competition_time, venue)
                    VALUES (%s, %s, %s, %s)
                """, (
                    event_id,
                    name,
                    competition_time,
                    venue
                ))

            db.commit()

            return redirect("/admin-events")

        return render_template("admin_new_event.html")

    except Exception:

        db.rollback()

        for filename in saved_files:

            saved_path = os.path.join(
                upload_folder,
                filename
            )

            if os.path.isfile(saved_path):
                os.remove(saved_path)

        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN VIEW EVENTS
# --------------------------------------------------

@app.route("/admin-events", methods=["GET"])
def admin_events():

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        db.commit()

        cursor.execute("""
            SELECT *
            FROM events
            ORDER BY event_date ASC, id DESC
        """)

        events = cursor.fetchall()

        for event in events:

            cursor.execute("""
                SELECT competition_name,
                       competition_time,
                       venue
                FROM event_competitions
                WHERE event_id = %s
                ORDER BY id ASC
            """, (event["id"],))

            event["competitions"] = cursor.fetchall()

        return render_template(
            "admin_view_events.html",
            events=events
        )

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN EDIT EVENT
# --------------------------------------------------

@app.route("/edit-event/<int:event_id>", methods=["GET", "POST"])
def edit_event(event_id):

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        db.commit()

        if request.method == "POST":

            event_name = request.form.get(
                "event_name", ""
            ).strip()

            event_date_text = request.form.get(
                "event_date", ""
            ).strip()

            event_time = request.form.get(
                "event_time", ""
            ).strip() or None

            venue = request.form.get(
                "venue", ""
            ).strip() or None

            description = request.form.get(
                "description", ""
            ).strip() or None

            if not event_name or not event_date_text:
                return "Please enter the event name and date!", 400

            try:

                event_date = date.fromisoformat(
                    event_date_text
                )

            except ValueError:

                return "Please enter a valid event date!", 400

            cursor.execute("""
                UPDATE events
                SET title=%s,
                    event_name=%s,
                    event_date=%s,
                    event_time=%s,
                    venue=%s,
                    description=%s
                WHERE id=%s
            """, (
                event_name,
                event_name,
                event_date,
                event_time,
                venue,
                description,
                event_id
            ))

            db.commit()

            return redirect("/admin-events")

        cursor.execute(
            "SELECT * FROM events WHERE id=%s",
            (event_id,)
        )

        event_to_edit = cursor.fetchone()

        if not event_to_edit:
            return "Event not found!", 404

        cursor.execute("""
            SELECT *
            FROM events
            ORDER BY event_date ASC, id DESC
        """)

        events = cursor.fetchall()

        return render_template(
            "admin_events.html",
            events=events,
            event_to_edit=event_to_edit
        )

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN DELETE EVENT
# --------------------------------------------------

@app.route("/delete-event/<int:event_id>", methods=["POST"])
def delete_event(event_id):

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        ensure_event_registrations_table(cursor)

        cursor.execute("""
            SELECT poster_file, brochure_file
            FROM events
            WHERE id=%s
        """, (event_id,))

        event = cursor.fetchone()

        if not event:
            return "Event not found!", 404

        cursor.execute("""
            DELETE FROM event_registrations
            WHERE event_id=%s
        """, (event_id,))

        cursor.execute("""
            DELETE FROM event_competitions
            WHERE event_id=%s
        """, (event_id,))

        cursor.execute("""
            DELETE FROM events
            WHERE id=%s
        """, (event_id,))

        db.commit()

        upload_folder = os.path.join(
            app.root_path,
            "static",
            "uploads",
            "events"
        )

        for filename in [
            event.get("poster_file"),
            event.get("brochure_file")
        ]:

            if filename:

                saved_path = os.path.join(
                    upload_folder,
                    filename
                )

                if os.path.isfile(saved_path):
                    os.remove(saved_path)

        return redirect("/admin-events")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT VIEW EVENTS
# --------------------------------------------------

@app.route("/student-events")
def student_events():

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        ensure_event_registrations_table(cursor)
        db.commit()

        cursor.execute("""
            SELECT *
            FROM events
            ORDER BY event_date ASC, id DESC
        """)

        events = cursor.fetchall()

        for event in events:

            cursor.execute("""
                SELECT competition_name,
                       competition_time,
                       venue
                FROM event_competitions
                WHERE event_id = %s
                ORDER BY id ASC
            """, (event["id"],))

            event["competitions"] = cursor.fetchall()

        cursor.execute("""
            SELECT name, register_no, department, year
            FROM students
            WHERE id = %s
        """, (session["student_id"],))

        student = cursor.fetchone()

        if not student:
            session.clear()
            return redirect("/student-login")

        cursor.execute("""
            SELECT event_id
            FROM event_registrations
            WHERE student_id = %s
        """, (session["student_id"],))

        registered_events = [
            row["event_id"]
            for row in cursor.fetchall()
        ]

        return render_template(
            "student_events.html",
            events=events,
            student=student,
            registered_events=registered_events,
            status=request.args.get("status")
        )

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT REGISTER FOR EVENT
# --------------------------------------------------

@app.route(
    "/student-events/register/<int:event_id>",
    methods=["POST"]
)
def register_for_event(event_id):

    if "student_id" not in session:
        return redirect("/student-login")

    competition_name = request.form.get(
        "competition_name", ""
    ).strip()

    participation_type = request.form.get(
        "participation_type", ""
    ).strip()

    additional_details = request.form.get(
        "additional_details", ""
    ).strip()

    if (
        not competition_name
        or participation_type not in ["Individual", "Team"]
    ):
        return redirect("/student-events?status=invalid")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        ensure_event_registrations_table(cursor)

        cursor.execute(
            "SELECT id FROM events WHERE id = %s",
            (event_id,)
        )

        if not cursor.fetchone():
            return redirect("/student-events?status=invalid")

        cursor.execute("""
            SELECT id
            FROM event_competitions
            WHERE event_id = %s
            AND competition_name = %s
        """, (
            event_id,
            competition_name
        ))

        if not cursor.fetchone():
            return redirect("/student-events?status=invalid")

        cursor.execute("""
            SELECT id
            FROM event_registrations
            WHERE event_id = %s
            AND student_id = %s
        """, (
            event_id,
            session["student_id"]
        ))

        if cursor.fetchone():
            return redirect("/student-events?status=already")

        cursor.execute("""
            INSERT INTO event_registrations
            (event_id, student_id, competition_name,
             participation_type, additional_details)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            event_id,
            session["student_id"],
            competition_name,
            participation_type,
            additional_details or None
        ))

        db.commit()

        return redirect("/student-events?status=success")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# STUDENT CANCEL EVENT REGISTRATION
# --------------------------------------------------

@app.route(
    "/student-events/cancel/<int:event_id>",
    methods=["POST"]
)
def cancel_event_registration(event_id):

    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor()

    try:

        cursor.execute("""
            DELETE FROM event_registrations
            WHERE event_id = %s
            AND student_id = %s
        """, (
            event_id,
            session["student_id"]
        ))

        db.commit()

        return redirect("/student-events?status=cancelled")

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# ADMIN VIEW EVENT REGISTERED STUDENTS
# --------------------------------------------------

@app.route("/admin-event-registrations/<int:event_id>")
def admin_event_registrations(event_id):

    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        ensure_events_table(cursor)
        ensure_event_registrations_table(cursor)
        db.commit()

        cursor.execute("""
            SELECT id, title, event_date
            FROM events
            WHERE id = %s
        """, (event_id,))

        event = cursor.fetchone()

        if not event:
            return "Event not found!", 404

        cursor.execute("""
            SELECT
                er.id,
                s.name,
                s.register_no,
                s.department,
                s.year,
                er.competition_name,
                er.participation_type,
                er.additional_details,
                er.registered_at
            FROM event_registrations er
            JOIN students s
                ON er.student_id = s.id
            WHERE er.event_id = %s
            ORDER BY er.registered_at DESC
        """, (event_id,))

        registrations = cursor.fetchall()

        return render_template(
            "admin_event_registrations.html",
            event=event,
            registrations=registrations
        )

    finally:
        cursor.close()
        db.close()


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
