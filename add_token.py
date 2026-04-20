"""Add pickup token to existing approved request"""
import mysql.connector
import datetime
import secrets
import string

def add_token():
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db"
    )
    cur = conn.cursor(dictionary=True)
    
    # Generate token
    token = '22AK2B'  # Use the token from the user
    
    # Get an approved request without token
    cur.execute("""
        SELECT request_id, student_id, book_id, status 
        FROM tbl_book_requests 
        WHERE status = 'Approved' AND (pickup_token IS NULL OR pickup_token = '')
        LIMIT 1
    """)
    req = cur.fetchone()
    
    if req:
        # Add deadline
        deadline = (datetime.datetime.now() + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
        
        # Update with token
        cur.execute("""
            UPDATE tbl_book_requests 
            SET pickup_token = %s, 
                pickup_deadline = %s,
                token_generated_date = NOW(),
                approved_date = NOW()
            WHERE request_id = %s
        """, (token, deadline, req['request_id']))
        
        conn.commit()
        print(f"Added token {token} to request {req['request_id']}")
    else:
        # Check if 22AK2B already has a request
        cur.execute("""
            SELECT request_id, student_id, book_id, status, pickup_token
            FROM tbl_book_requests 
            WHERE pickup_token = '22AK2B'
        """)
        existing = cur.fetchone()
        if existing:
            print(f"Token 22AK2B already exists for request {existing['request_id']}")
            print(f"Status: {existing['status']}")
        else:
            print("No approved request found without token")
    
    cur.close()
    conn.close()

if __name__ == "__main__":
    add_token()
