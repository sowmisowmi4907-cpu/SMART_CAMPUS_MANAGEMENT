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

            if student["profile_completed"] == 0:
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

        dob = request.form["dob"]
        gender = request.form["gender"]
        email = request.form["email"].strip()
        phone = request.form["phone"].strip()
        address = request.form["address"].strip()

        if not all([dob, gender, email, phone, address]):
            return "Please fill all profile details!"

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                """
                UPDATE students
                SET dob=%s, gender=%s, email=%s,
                    phone=%s, address=%s, profile_completed=1
                WHERE id=%s
                """,
                (dob, gender, email, phone, address,
                 session["student_id"])
            )
            db.commit()
        finally:
            cursor.close()