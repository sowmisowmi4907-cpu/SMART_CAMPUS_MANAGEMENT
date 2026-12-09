from flask import Flask, render_template, request, redirect, session
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import date

app = Flask(__name__)
app.secret_key = "smart_campus_secret_key"


# DATABASE CONNECTION
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="smart_campus_db"
    )


# HOME PAGE
@app.route("/")
def home():
    return render_template("login.html")


# STUDENT LOGIN
@app.route("/student-login", methods=["GET", "POST"])
def student_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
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

        if student and check_password_hash(student["password"], password):
            session["student_id"] = student["id"]
            session["student_name"] = student["name"]

            if student.get("profile_completed", 0) == 0:
                return redirect("/complete-profile")

            return redirect("/student-dashboard")

        return "Invalid Student Username or Password!"

    return render_template("student_login.html")


# COMPLETE STUDENT PROFILE
@app.route("/complete-profile", methods=["GET", "POST"])
def complete_profile():
    if "student_id" not in session:
        return redirect("/student-login")

    if request.method == "POST":
        dob = request.form.get("dob") or None
        gender = request.form.get("gender", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        db = get_db_connection()
        cursor = db.cursor()
        try:
            cursor.execute(
                """
                UPDATE students
                SET dob=%s, gender=%s, email=%s, phone=%s,
                    address=%s, profile_completed=1
                WHERE id=%s
                """,
                (
                    dob, gender, email, phone, address,
                    session["student_id"]
                )
            )
            db.commit()
        finally:
            cursor.close()
            db.close()

        return redirect("/student-dashboard")

    return render_template("student_profile.html")


# ADMIN LOGIN
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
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

        if admin and check_password_hash(admin["password"], password):
            session["admin_id"] = admin["id"]
            return redirect("/admin-dashboard")

        return "Invalid Admin Username or Password!"

    return render_template("admin_login.html")


# STUDENT DASHBOARD
@app.route("/student-dashboard")
def student_dashboard():
    if "student_id" not in session:
        return redirect("/student-login")

    return render_template(
        "student_dashboard.html",
        student_name=session.get("student_name", "Student")
    )


# ADMIN DASHBOARD
@app.route("/admin-dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template("admin_dashboard.html")


# STUDENT MANAGEMENT - YEAR SELECTION
@app.route("/students")
def students():
    if "admin_id" not in session:
        return redirect("/admin-login")

    return render_template(
        "students.html",
        selected_year=None,
        students=[]
    )


# YEAR-WISE STUDENT LIST
@app.route("/students/<year>")
def year_students(year):
    if "admin_id" not in session:
        return redirect("/admin-login")

    allowed_years = ["I YEAR", "II YEAR", "III YEAR"]
    if year not in allowed_years:
        return redirect("/students")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT register_no, name, username, department, year
            FROM students
            WHERE year=%s
            ORDER BY register_no
            """,
            (year,)
        )
        student_list = cursor.fetchall()
    finally:
        cursor.close()
        db.close()

    return render_template(
        "students.html",
        students=student_list,
        selected_year=year
    )


# ADD STUDENT
@app.route("/add-student", methods=["GET", "POST"])
def add_student():
    if "admin_id" not in session:
        return redirect("/admin-login")

    if request.method == "POST":
        register_no = request.form.get("register_no", "").strip()
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        department = request.form.get("department", "").strip()
        year = request.form.get("year", "").strip()

        if not all([register_no, name, username, password, department, year]):
            return "Please fill all student details!"

        hashed_password = generate_password_hash(password)
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id FROM students
                WHERE username=%s OR register_no=%s
                """,
                (username, register_no)
            )
            if cursor.fetchone():
                return "Username or Register Number already exists!"

            cursor.execute(
                """
                INSERT INTO students
                (register_no, name, username, password, department, year)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    register_no, name, username, hashed_password,
                    department, year
                )
            )
            db.commit()
        finally:
            cursor.close()
            db.close()

        return redirect("/students")

    return render_template("add_student.html")


# ADMIN - MARK ATTENDANCE
@app.route("/admin-attendance", methods=["GET", "POST"])
def admin_attendance():
    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        if request.method == "POST":
            attendance_date = request.form.get("attendance_date")
            hour_number = request.form.get("hour_number")

            if not attendance_date or not hour_number:
                return "Please select date and hour."

            try:
                hour_number = int(hour_number)
            except ValueError:
                return "Invalid hour number."

            if hour_number < 1 or hour_number > 8:
                return "Hour number must be between 1 and 8."

            cursor.execute("SELECT id FROM students")
            all_students = cursor.fetchall()

            for student in all_students:
                status = request.form.get(f"status_{student['id']}")
                if status not in ("Present", "Absent"):
                    continue

                cursor.execute(
                    """
                    INSERT INTO attendance
                    (student_id, attendance_date, hour_number, status)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE status=VALUES(status)
                    """,
                    (
                        student["id"], attendance_date,
                        hour_number, status
                    )
                )

            db.commit()

        cursor.execute(
            """
            SELECT id, register_no, name
            FROM students
            ORDER BY register_no
            """
        )
        student_list = cursor.fetchall()
    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin_attendance.html",
        students=student_list,
        today=date.today().isoformat()
    )


# STUDENT - VIEW OWN ATTENDANCE
@app.route("/student-attendance")
def student_attendance():
    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT attendance_date, hour_number, status
            FROM attendance
            WHERE student_id=%s
            ORDER BY attendance_date DESC, hour_number
            """,
            (session["student_id"],)
        )
        attendance_records = cursor.fetchall()
    finally:
        cursor.close()
        db.close()

    total_hours = len(attendance_records)
    present_hours = sum(
        1 for row in attendance_records if row["status"] == "Present"
    )
    absent_hours = sum(
        1 for row in attendance_records if row["status"] == "Absent"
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


# ADMIN - ENTER CA MARKS
@app.route("/admin-marks", methods=["GET", "POST"])
def admin_marks():
    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        if request.method == "POST":
            student_id = request.form.get("student_id")
            if not student_id:
                return "Please select a student."

            try:
                student_id = int(student_id)
            except ValueError:
                return "Invalid student selection."

            mark_fields = [
                ("5G TECHNOLOGY - CA1", "fiveg_ca1", 60),
                ("5G TECHNOLOGY - CA2", "fiveg_ca2", 60),
                ("5G TECHNOLOGY - CA3", "fiveg_ca3", 60),
                ("5G TECHNOLOGY - CA4", "fiveg_ca4", 100),
                ("DATA VISUALIZATION - CA1", "dv_ca1", 60),
                ("DATA VISUALIZATION - CA2", "dv_ca2", 60),
                ("DATA VISUALIZATION - CA3", "dv_ca3", 60),
                ("DATA VISUALIZATION - CA4", "dv_ca4", 100)
            ]

            cursor.execute("SELECT id FROM students WHERE id=%s", (student_id,))
            if not cursor.fetchone():
                return "Selected student was not found."

            for subject, field_name, maximum in mark_fields:
                raw_value = request.form.get(field_name, "").strip()
                if raw_value == "":
                    return f"Please enter {field_name}."

                try:
                    mark_value = int(raw_value)
                except ValueError:
                    return f"Enter a valid number for {field_name}."

                if mark_value < 0 or mark_value > maximum:
                    return f"{field_name} must be between 0 and {maximum}."

                cursor.execute(
                    """
                    SELECT id FROM marks
                    WHERE student_id=%s AND subject=%s
                    LIMIT 1
                    """,
                    (student_id, subject)
                )
                existing_mark = cursor.fetchone()

                if existing_mark:
                    cursor.execute(
                        "UPDATE marks SET marks=%s WHERE id=%s",
                        (mark_value, existing_mark["id"])
                    )
                else:
                    cursor.execute(
                        """
                        INSERT INTO marks (student_id, subject, marks)
                        VALUES (%s, %s, %s)
                        """,
                        (student_id, subject, mark_value)
                    )

            db.commit()
            return redirect("/admin-marks")

        cursor.execute(
            """
            SELECT id, register_no, name
            FROM students
            ORDER BY register_no
            """
        )
        student_list = cursor.fetchall()
    finally:
        cursor.close()
        db.close()

    return render_template("admin_marks.html", students=student_list)


# STUDENT - VIEW OWN CA MARKS
@app.route("/student-marks")
def student_marks():
    if "student_id" not in session:
        return redirect("/student-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT subject, marks
            FROM marks
            WHERE student_id=%s
            """,
            (session["student_id"],)
        )
        rows = cursor.fetchall()
    finally:
        cursor.close()
        db.close()

    marks_data = {row["subject"]: row["marks"] for row in rows}

    return render_template(
        "student_marks.html",
        marks_data=marks_data
    )


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# RUN PROJECT
if __name__ == "__main__":
    app.run(debug=True)
