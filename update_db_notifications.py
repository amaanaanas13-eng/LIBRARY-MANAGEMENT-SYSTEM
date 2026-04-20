import mysql.connector

def update_db():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cur = conn.cursor()
        
        # Ensure policy_value column exists in tbl_policy
        try:
            cur.execute("ALTER TABLE tbl_policy ADD COLUMN policy_value VARCHAR(100) AFTER policy_type")
            print("Added policy_value to tbl_policy")
        except mysql.connector.Error as err:
            if "Duplicate column name" in str(err):
                print("policy_value already exists")
            else:
                print(f"Error adding column: {err}")

        # Add notification_seen column to tbl_book_requests
        try:
            cur.execute("ALTER TABLE tbl_book_requests ADD COLUMN notification_seen BOOLEAN DEFAULT FALSE")
            print("Added notification_seen to tbl_book_requests")
        except mysql.connector.Error as err:
            if "Duplicate column name" in str(err):
                print("notification_seen already exists")
            else:
                print(f"Error adding column: {err}")

        # Add notification_seen column to tbl_issue
        try:
            cur.execute("ALTER TABLE tbl_issue ADD COLUMN notification_seen BOOLEAN DEFAULT FALSE")
            print("Added notification_seen to tbl_issue")
        except mysql.connector.Error as err:
            if "Duplicate column name" in str(err):
                print("notification_seen already exists in tbl_issue")
            else:
                print(f"Error adding column to tbl_issue: {err}")
        policies = [
            ('Loan Period Days', '14 days for students'),
            ('Fine Per Day', '10')
        ]
        
        for p_type, p_val in policies:
            cur.execute("SELECT * FROM tbl_policy WHERE policy_type = %s", (p_type,))
            if not cur.fetchone():
                cur.execute("INSERT INTO tbl_policy (policy_type, policy_value) VALUES (%s, %s)", (p_type, p_val))
                print(f"Added policy: {p_type}")
            else:
                print(f"Policy {p_type} already exists")
        
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    update_db()
