import mysql.connector

def reset_password():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cur = conn.cursor()
        cur.execute("UPDATE login SET password = %s WHERE email = %s", ('admin123', 'admin@rajagiricollege.edu.in'))
        conn.commit()
        print("Password updated successfully to 'admin123'")
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    reset_password()
