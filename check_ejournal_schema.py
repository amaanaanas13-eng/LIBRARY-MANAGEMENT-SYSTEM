import mysql.connector

def check_schema():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        print("Inspecting tbl_ejournal schema...")
        cursor.execute("DESCRIBE tbl_ejournal")
        columns = cursor.fetchall()
        
        for col in columns:
            print(f"{col['Field']}: {col['Type']}")
            
    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    check_schema()
