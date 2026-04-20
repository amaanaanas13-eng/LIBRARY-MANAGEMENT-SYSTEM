"""Check pickup status"""
import mysql.connector

conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="lmsproject5566",
    database="lms_db"
)
cur = conn.cursor(dictionary=True)

cur.execute("""
    SELECT request_id, student_id, book_id, status, pickup_token, picked_up_date
    FROM tbl_book_requests 
    WHERE pickup_token = '22AK2B'
""")
req = cur.fetchone()

if req:
    print(f"Request {req['request_id']}:")
    print(f"  Status: {req['status']}")
    print(f"  Picked up: {req['picked_up_date']}")
    
# Check issues
cur.execute("""
    SELECT issue_id, student_id, book_id, item_id, issue_date, due_date, status
    FROM tbl_issue
    ORDER BY issue_id DESC LIMIT 5
""")
issues = cur.fetchall()
print("\nRecent issues:")
for i in issues:
    print(f"  ID: {i['issue_id']}, Student: {i['student_id']}, Status: {i['status']}")

cur.close()
conn.close()
