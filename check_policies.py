import mysql.connector

def check_policies():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM tbl_policy")
        rows = cur.fetchall()
        print("Policies:")
        for r in rows:
            print(r)
            
        cur.execute("DESCRIBE tbl_book_requests")
        print("\ntbl_book_requests Structure:")
        for r in cur.fetchall():
            print(r)
            
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_policies()
