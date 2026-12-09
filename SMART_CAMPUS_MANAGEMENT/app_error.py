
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
                            message = f"{subject} saved successfully."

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
        "admin_marks.html",
        students=student_list,
        message=message
    )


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


# ADMIN - VIEW INDIVIDUAL STUDENT PROFILE
@app.route("/student-details/<int:student_id>")
def student_details(student_id):
    if "admin_id" not in session:
        return redirect("/admin-login")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, name, username, register_no, department, year,
                   dob, gender, email, phone, address, profile_completed
            FROM students
            WHERE id=%s
            """,
            (student_id,)
        )
        student = cursor.fetchone()
    finally:
        cursor.close()
        db.close()

    if not student:
        return "Student not found!", 404

    return render_template("student_details.html", student=student)


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# RUN PROJECT
if __name__ == "__main__":
    app.run(debug=True)
