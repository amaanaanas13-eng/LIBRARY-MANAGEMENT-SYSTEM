"""
Script to add user_id column to tbl_issue and populate it from tbl_students
"""
import mysql.connector

def add_user_id_column():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",  # Change this to your MySQL password
            database="lms_db"
        )
        cursor = conn.cursor()
        
        # Check if user_id column already exists
        cursor.execute("SHOW COLUMNS FROM tbl_issue LIKE 'user_id'")
        result = cursor.fetchone()
        
        if not result:
            print("Adding user_id column to tbl_issue...")
            cursor.execute("ALTER TABLE tbl_issue ADD COLUMN user_id INT(11) DEFAULT NULL")
            
            # Populate user_id from tbl_students
            print("Populating user_id from tbl_students...")
            cursor.execute("""
                UPDATE tbl_issue i
                INNER JOIN tbl_students s ON i.student_id = s.student_id
                SET i.user_id = s.log_id
            """)
            
            conn.commit()
            print("Successfully added and populated user_id column!")
        else:
            print("user_id column already exists.")
            
        cursor.close()
        conn.close()
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    add_user_id_column()
