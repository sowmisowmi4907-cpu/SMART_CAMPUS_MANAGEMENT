
from flask import Flask, render_template, request, redirect, session
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash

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

        username = request.form["username"]
        password = request.form["password"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM students WHERE username=%s",
            (username,)
        )

        student = cursor.fetchone()

        cursor.close()
        db.close()

        if student and check_password_hash(
            student["password"], password
        ):
            session["student_id"] = student["id"]
            session["student_name"] = student["name"]

            return redirect("/student-dashboard")

        return "Invalid Student Username or Password!"

    return render_template("student_login.html")


# ADMIN LOGIN
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM admins WHERE username=%s",
            (username,)
        )

        admin = cursor.fetchone()

        cursor.close()
        db.close()

        if admin and check_password_hash(
            admin["password"], password
        ):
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
        student_name=session["student_name"]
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
            WHERE year = %s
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

        register_no = request.form["register_no"].strip()
        name = request.form["name"].strip()
        username = request.form["username"].strip()
        password = request.form["password"]
        department = request.form["department"]
        year = request.form["year"]

        if not all([
            register_no, name, username,
            password, department, year
        ]):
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

            existing_student = cursor.fetchone()

            if existing_student:
                return "Username or Register Number already exists!"

            cursor.execute(
                """
                INSERT INTO students
                (register_no, name, username, password, department, year)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    register_no,
                    name,
                    username,
                    hashed_password,
                    department,
                    year
                )
            )

            db.commit()

        finally:
            cursor.close()
            db.close()

        return redirect("/students")

    return render_template("add_student.html")


# LOGOUT
@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")


# RUN PROJECT
if __name__ == "__main__":
    app.run(debug=True)
