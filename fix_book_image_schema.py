import mysql.connector

def fix_schema():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor()
        
        print("Altering tbl_books to support longer image URLs...")
        
        # Modify the column to TEXT (supports 65,535 chars)
        cursor.execute("ALTER TABLE tbl_books MODIFY COLUMN book_image TEXT")
        
        conn.commit()
        print("✓ Successfully updated tbl_books schema.")
        
    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    fix_schema()
