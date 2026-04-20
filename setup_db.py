import mysql.connector

def create_tables():
    try:
        db = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = db.cursor()

        # 1. tbl_book
        print("Checking/Creating 'tbl_issue'...")
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS tbl_issue (
            issue_id INT AUTO_INCREMENT PRIMARY KEY,
            book_id INT NOT NULL,
            user_id INT NOT NULL,  -- Linking to 'login' table via login_id? Needs clarify. usually user_id
            issue_date DATETIME DEFAULT CURRENT_TIMESTAMP,
            due_date DATETIME,
            return_date DATETIME,
            status ENUM('Issued', 'Returned', 'Overdue') DEFAULT 'Issued',
            fine_amount DECIMAL(10, 2) DEFAULT 0.00
        )
        """)
        print("✅ tbl_issue ready.")

        # 2. tbl_book (Ensure status column exists and insert sample data if empty)
        print("Checking/Creating 'tbl_book'...")
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS tbl_book (
            book_id INT AUTO_INCREMENT PRIMARY KEY,
            book_name VARCHAR(255) NOT NULL,
            author VARCHAR(255),
            status ENUM('Available', 'Issued') DEFAULT 'Available',
            cat_id INT,
            cover_image VARCHAR(255)
        )
        """)
        
        # Check if books exist, add some if none
        cursor.execute("SELECT COUNT(*) FROM tbl_book")
        count = cursor.fetchone()[0]
        if count == 0:
            print("Adding sample books...")
            sample_books = [
                ("Advanced Python Programming", "Dr. Jane Doe", "Available", 1),
                ("Data Structures & Algorithms", "John Smith", "Available", 1), 
                ("Financial Analysis 101", "Alice Johnson", "Available", 3)
            ]
            cursor.executemany("INSERT INTO tbl_book (book_name, author, status, cat_id) VALUES (%s, %s, %s, %s)", sample_books)
            db.commit()
            print(f"✅ Added {len(sample_books)} sample books.")
        else:
            print(f"✅ tbl_book has {count} books.")

        # 3. tbl_fine (Optional, could just be a column in tbl_issue for now)
        # But user asked for a module to process fines.
        # Let's add a simple check.
        
        # 3. tbl_students (Linked to login)
        print("Checking/Creating 'tbl_students'...")
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS tbl_students (
            student_id INT AUTO_INCREMENT PRIMARY KEY,
            fname VARCHAR(15) NOT NULL,
            lname VARCHAR(15) NOT NULL,
            phone VARCHAR(10) NOT NULL,
            email VARCHAR(25) NOT NULL UNIQUE,
            admission_no VARCHAR(25) NOT NULL UNIQUE,
            course VARCHAR(25) NOT NULL,
            admission_year YEAR NOT NULL,
            reg_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            upd_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            log_id INT NOT NULL,
            FOREIGN KEY (log_id) REFERENCES login(login_id) ON DELETE CASCADE
        )
        """)
        print("✅ tbl_students ready.")
        
        db.close()
        print("\n🎉 Database setup complete! Tables ready for development.")

    except mysql.connector.Error as err:
        print(f"❌ Error: {err}")

if __name__ == "__main__":
    create_tables()
