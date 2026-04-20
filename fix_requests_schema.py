import mysql.connector

def fix_requests_table():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = conn.cursor()
        
        # Add missing columns to tbl_book_requests (without IF NOT EXISTS)
        alter_queries = [
            # Add shelf location columns - check if column exists first
            "ALTER TABLE tbl_book_requests ADD COLUMN shelf_no VARCHAR(50)",
            "ALTER TABLE tbl_book_requests ADD COLUMN item_copy_no INT(10)",
            "ALTER TABLE tbl_book_requests ADD COLUMN pickup_deadline DATE",
            "ALTER TABLE tbl_book_requests ADD COLUMN approved_date TIMESTAMP NULL",
            "ALTER TABLE tbl_book_requests ADD COLUMN remarks TEXT",
            "ALTER TABLE tbl_book_requests ADD COLUMN processed_date TIMESTAMP NULL",
        ]
        
        for query in alter_queries:
            try:
                cursor.execute(query)
                print(f"Executed: {query}")
            except Exception as e:
                # Ignore duplicate column errors
                if "Duplicate column" in str(e):
                    print(f"Column already exists: {query}")
                else:
                    print(f"Error (may already exist): {e}")
        
        # First update any status values that might not be in the new ENUM
        # Then update status ENUM to include all needed values
        try:
            cursor.execute("UPDATE tbl_book_requests SET status = 'Pending' WHERE status NOT IN ('Pending', 'Approved', 'Rejected', 'Fulfilled')")
            cursor.execute("ALTER TABLE tbl_book_requests MODIFY COLUMN status ENUM('Pending', 'Approved', 'Rejected', 'Fulfilled', 'Issued', 'Cancelled', 'Expired') NOT NULL DEFAULT 'Pending'")
            print("Updated status ENUM")
        except Exception as e:
            print(f"Error updating ENUM: {e}")
        
        conn.commit()
        print("Table tbl_book_requests updated successfully.")
        
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    fix_requests_table()
