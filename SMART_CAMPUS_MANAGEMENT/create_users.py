
import mysql.connector
from werkzeug.security import generate_password_hash

db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="",
    database="smart_campus_db"
)

cursor = db.cursor()

# CREATE ADMIN ACCOUNT
admin_password = generate_password_hash("Admin@123")

cursor.execute("""
INSERT INTO admins (username, password)
VALUES (%s, %s)
ON DUPLICATE KEY UPDATE password = VALUES(password)
""", ("admin", admin_password))


# CREATE STUDENT ACCOUNT
student_password = generate_password_hash("Student@123")

cursor.execute("""
INSERT INTO students
(name, username, password, register_no, department, year)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE password = VALUES(password)
""", (
    "Demo Student",
    "student",
    student_password,
    "1001",
    "CSE",
    "III YEAR"
))

db.commit()

print("Admin and Student Accounts Created Successfully!")

cursor.close()
db.close()
