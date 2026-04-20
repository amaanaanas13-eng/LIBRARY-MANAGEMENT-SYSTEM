import mysql.connector

def populate_ejournals():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        # Get a valid staff_id
        cursor.execute("SELECT staff_id FROM tbl_staff LIMIT 1")
        staff = cursor.fetchone()
        
        if not staff:
            # Create a dummy staff if none exists
            cursor.execute("INSERT INTO login (name, email, password, role) VALUES ('Admin', 'admin@library.com', 'password', 'admin')")
            log_id = cursor.lastrowid
            cursor.execute("INSERT INTO tbl_staff (fname, lname, email, phone, hire_date, designation, log_id) VALUES ('Admin', 'Root', 'admin@library.com', '1234567890', CURDATE(), 'Librarian', %s)", (log_id,))
            staff_id = cursor.lastrowid
        else:
            staff_id = staff['staff_id']
        
        journals = [
            ("Nature", "https://www.nature.com", "Weekly international journal publishing the finest peer-reviewed research.", 1),
            ("The Lancet", "https://www.thelancet.com", "An independent, innovative general medical journal.", 1),
            ("IEEE Spectrum", "https://spectrum.ieee.org", "The latest technology news and analysis.", 2)
        ]
        
        cursor.executemany("""
            INSERT INTO tbl_ejournal (title, link, description, subcat_id, staff_id, added_date)
            VALUES (%s, %s, %s, %s, %s, NOW())
        """, [j + (staff_id,) for j in journals])
        
        conn.commit()
        print(f"Added {len(journals)} sample journals with staff_id {staff_id}.")
        
    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    populate_ejournals()
