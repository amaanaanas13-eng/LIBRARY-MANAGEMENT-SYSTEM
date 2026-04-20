import mysql.connector

# Connect to database
conn = mysql.connector.connect(
    host='localhost',
    user='root',
    password='lmsproject5566',
    database='lms_db'
)

cur = conn.cursor(dictionary=True)

# Get student user info
cur.execute("SELECT login_id, name, email FROM login WHERE login_id = 4 AND role = 'student'")
user = cur.fetchone()

if user:
    # Split name into first and last
    name_parts = user['name'].split(' ', 1)
    fname = name_parts[0]
    lname = name_parts[1] if len(name_parts) > 1 else ''
    
    # Check if student record already exists
    cur.execute("SELECT * FROM tbl_students WHERE log_id = 4")
    existing = cur.fetchone()
    
    if not existing:
        # Create student record with only required fields
        cur.execute("""
            INSERT INTO tbl_students (fname, email, admission_no, course, admission_year, log_id)
            VALUES (%s, %s, 'ADM2024001', 'Computer Science', 2024, 4)
        """, (fname, user['email']))
        conn.commit()
        print(f"Student record created for {user['name']}")
    else:
        print("Student record already exists")
else:
    print("No student user found with login_id 4")

cur.close()
conn.close()
