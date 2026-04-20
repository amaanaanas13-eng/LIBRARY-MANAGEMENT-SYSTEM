"""Add sample book request for pickup testing"""
import mysql.connector

def add_sample_request():
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db"
    )
    cur = conn.cursor(dictionary=True)
    
    # Check existing students
    cur.execute("SELECT student_id, fname, lname FROM tbl_students LIMIT 3")
    students = cur.fetchall()
    print("Available students:")
    for s in students:
        print(f"  ID: {s['student_id']}, Name: {s['fname']} {s['lname']}")
    
    # Check existing books
    cur.execute("SELECT book_id, title FROM tbl_books LIMIT 3")
    books = cur.fetchall()
    print("\nAvailable books:")
    for b in books:
        print(f"  ID: {b['book_id']}, Title: {b['title']}")
    
    # Check existing book items
    cur.execute("SELECT item_id, book_id, status FROM tbl_book_items LIMIT 5")
    items = cur.fetchall()
    print("\nAvailable book items:")
    for i in items:
        print(f"  ID: {i['item_id']}, Book ID: {i['book_id']}, Status: {i['status']}")
    
    # Check existing requests
    cur.execute("SELECT request_id, student_id, book_id, status, pickup_token FROM tbl_book_requests")
    requests = cur.fetchall()
    print("\nExisting requests:")
    for r in requests:
        print(f"  ID: {r['request_id']}, Student: {r['student_id']}, Book: {r['book_id']}, Status: {r['status']}, Token: {r['pickup_token']}")
    
    # Add a sample request with approved status if none exists
    if students and books:
        # Get first available book item
        cur.execute("SELECT item_id, book_id FROM tbl_book_items WHERE status = 'Available' LIMIT 1")
        item = cur.fetchone()
        
        if item:
            # Insert sample request with Approved status and token
            import datetime
            import secrets
            import string
            
            token = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            deadline = (datetime.datetime.now() + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
            
            cur.execute("""
                INSERT INTO tbl_book_requests 
                (student_id, book_id, request_date, status, pickup_token, pickup_deadline, approved_date, token_generated_date)
                VALUES (%s, %s, NOW(), 'Approved', %s, %s, NOW(), NOW())
            """, (students[0]['student_id'], item['book_id'], token, deadline))
            
            conn.commit()
            print(f"\n✓ Added sample request with token: {token}")
            
            # Show the added request
            cur.execute("SELECT * FROM tbl_book_requests WHERE pickup_token = %s", (token,))
            new_req = cur.fetchone()
            print(f"\nNew request details:")
            for key, value in new_req.items():
                print(f"  {key}: {value}")
        else:
            print("\nNo available book items found!")
    
    cur.close()
    conn.close()

if __name__ == "__main__":
    add_sample_request()
