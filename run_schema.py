"""
Run the full LMS schema automatically. Uses same credentials as app.py.
Creates all missing tables without modifying existing ones.
"""
import mysql.connector

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "lmsproject5566",
    "database": "lms_db",
}

def run_schema():
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")

        tables_sql = [
            ("tbl_staff", """
                CREATE TABLE IF NOT EXISTS tbl_staff (
                    staff_id INT(10) NOT NULL AUTO_INCREMENT,
                    fname VARCHAR(25) NOT NULL,
                    lname VARCHAR(25) NOT NULL,
                    email VARCHAR(25) NOT NULL,
                    phone VARCHAR(15) NOT NULL,
                    hire_date DATE NOT NULL,
                    designation VARCHAR(25) NOT NULL,
                    log_id INT(11) NULL,
                    PRIMARY KEY (staff_id),
                    UNIQUE KEY email (email),
                    UNIQUE KEY phone (phone),
                    KEY fk_staff_log (log_id),
                    CONSTRAINT fk_staff_log FOREIGN KEY (log_id) REFERENCES login (login_id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_vendor", """
                CREATE TABLE IF NOT EXISTS tbl_vendor (
                    vd_id INT(10) NOT NULL AUTO_INCREMENT,
                    vd_name VARCHAR(25) NOT NULL,
                    vd_phone VARCHAR(15) NOT NULL,
                    vd_email VARCHAR(25) NOT NULL,
                    status ENUM('active','inactive') NOT NULL DEFAULT 'active',
                    PRIMARY KEY (vd_id),
                    UNIQUE KEY vd_phone (vd_phone),
                    UNIQUE KEY vd_email (vd_email)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_subcategory", """
                CREATE TABLE IF NOT EXISTS tbl_subcategory (
                    subcat_id INT(10) NOT NULL AUTO_INCREMENT,
                    cat_id INT(10) NOT NULL,
                    subcat_name VARCHAR(25) NOT NULL,
                    PRIMARY KEY (subcat_id),
                    KEY fk_subcat_category (cat_id),
                    CONSTRAINT fk_subcat_category FOREIGN KEY (cat_id) REFERENCES tbl_category (cat_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_books", """
                CREATE TABLE IF NOT EXISTS tbl_books (
                    book_id INT(10) NOT NULL AUTO_INCREMENT,
                    subcat_id INT(10) NOT NULL,
                    title VARCHAR(20) NOT NULL,
                    author VARCHAR(20) NOT NULL,
                    publisher VARCHAR(20) DEFAULT NULL,
                    edition VARCHAR(20) DEFAULT NULL,
                    isbn VARCHAR(20) DEFAULT NULL,
                    total_stock INT(11) DEFAULT 0,
                    description TEXT DEFAULT NULL,
                    book_image VARCHAR(50) DEFAULT NULL,
                    PRIMARY KEY (book_id),
                    UNIQUE KEY isbn (isbn),
                    KEY fk_books_subcat (subcat_id),
                    CONSTRAINT fk_books_subcat FOREIGN KEY (subcat_id) REFERENCES tbl_subcategory (subcat_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_book_items", """
                CREATE TABLE IF NOT EXISTS tbl_book_items (
                    item_id INT(10) NOT NULL AUTO_INCREMENT,
                    book_id INT(10) NOT NULL,
                    book_no INT(10) NOT NULL,
                    status ENUM('Available','Issued','Lost','Damaged') NOT NULL DEFAULT 'Available',
                    added_date DATE NOT NULL,
                    PRIMARY KEY (item_id),
                    UNIQUE KEY uq_book_items_book_no (book_no),
                    KEY fk_items_book (book_id),
                    CONSTRAINT fk_items_book FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_students", """
                CREATE TABLE IF NOT EXISTS tbl_students (
                    student_id INT(10) NOT NULL AUTO_INCREMENT,
                    fname VARCHAR(15) NOT NULL,
                    lname VARCHAR(15) NOT NULL,
                    phone VARCHAR(10) NOT NULL,
                    email VARCHAR(25) NOT NULL,
                    admission_no VARCHAR(25) NOT NULL,
                    course VARCHAR(25) NOT NULL,
                    admission_year YEAR NOT NULL,
                    reg_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    upd_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    log_id INT(11) NOT NULL,
                    PRIMARY KEY (student_id),
                    UNIQUE KEY email (email),
                    UNIQUE KEY admission_no (admission_no),
                    KEY fk_students_log (log_id),
                    CONSTRAINT fk_students_log FOREIGN KEY (log_id) REFERENCES login (login_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_academic_year", """
                CREATE TABLE IF NOT EXISTS tbl_academic_year (
                    academic_year_id INT NOT NULL AUTO_INCREMENT,
                    label VARCHAR(128) NOT NULL,
                    year_value SMALLINT NOT NULL,
                    is_active TINYINT(1) NOT NULL DEFAULT 1,
                    PRIMARY KEY (academic_year_id),
                    UNIQUE KEY uq_ay_year_value (year_value),
                    UNIQUE KEY uq_ay_label (label)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_department", """
                CREATE TABLE IF NOT EXISTS tbl_department (
                    department_id INT NOT NULL AUTO_INCREMENT,
                    dept_name VARCHAR(255) NOT NULL,
                    PRIMARY KEY (department_id),
                    UNIQUE KEY uq_dept_name (dept_name)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_programme", """
                CREATE TABLE IF NOT EXISTS tbl_programme (
                    programme_id INT NOT NULL AUTO_INCREMENT,
                    department_id INT NOT NULL,
                    programme_name VARCHAR(255) NOT NULL,
                    PRIMARY KEY (programme_id),
                    KEY idx_prog_dept (department_id),
                    CONSTRAINT fk_prog_dept FOREIGN KEY (department_id)
                        REFERENCES tbl_department (department_id) ON DELETE CASCADE,
                    UNIQUE KEY uq_prog_dept_name (department_id, programme_name)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_acquisition", """
                CREATE TABLE IF NOT EXISTS tbl_acquisition (
                    acquisition_id INT(10) NOT NULL AUTO_INCREMENT,
                    vendor_id INT(10) NOT NULL,
                    book_id INT(10) NOT NULL,
                    quantity INT(10) NOT NULL,
                    purchase_date DATE NOT NULL,
                    PRIMARY KEY (acquisition_id),
                    KEY fk_acq_vendor (vendor_id),
                    KEY fk_acq_book (book_id),
                    CONSTRAINT fk_acq_vendor FOREIGN KEY (vendor_id) REFERENCES tbl_vendor (vd_id) ON DELETE CASCADE,
                    CONSTRAINT fk_acq_book FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_return", """
                CREATE TABLE IF NOT EXISTS tbl_return (
                    return_id INT(10) NOT NULL AUTO_INCREMENT,
                    issue_id INT(10) NOT NULL,
                    return_date DATE NOT NULL,
                    remarks VARCHAR(25) DEFAULT NULL,
                    PRIMARY KEY (return_id),
                    KEY fk_return_issue (issue_id),
                    CONSTRAINT fk_return_issue FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_fine", """
                CREATE TABLE IF NOT EXISTS tbl_fine (
                    fine_id INT(10) NOT NULL AUTO_INCREMENT,
                    issue_id INT(10) NOT NULL,
                    amount DECIMAL(10,2) NOT NULL,
                    status ENUM('Paid','Unpaid') NOT NULL DEFAULT 'Unpaid',
                    PRIMARY KEY (fine_id),
                    KEY fk_fine_issue (issue_id),
                    CONSTRAINT fk_fine_issue FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_ejournal", """
                CREATE TABLE IF NOT EXISTS tbl_ejournal (
                    ejournal_id INT(10) NOT NULL AUTO_INCREMENT,
                    staff_id INT(10) NOT NULL,
                    title VARCHAR(50) NOT NULL,
                    description TEXT DEFAULT NULL,
                    file_path VARCHAR(50) NOT NULL,
                    ejournal_image VARCHAR(50) DEFAULT NULL,
                    added_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (ejournal_id),
                    KEY fk_ejournal_staff (staff_id),
                    CONSTRAINT fk_ejournal_staff FOREIGN KEY (staff_id) REFERENCES tbl_staff (staff_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
            ("tbl_policy", """
                CREATE TABLE IF NOT EXISTS tbl_policy (
                    policy_id INT(10) NOT NULL AUTO_INCREMENT,
                    policy_type VARCHAR(50) NOT NULL,
                    policy_description TEXT DEFAULT NULL,
                    updated_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    PRIMARY KEY (policy_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """),
        ]

        for name, sql in tables_sql:
            try:
                cursor.execute(sql)
                conn.commit()
                print(f"  OK: {name}")
            except mysql.connector.Error as e:
                print(f"  FAIL: {name} - {e}")
                conn.rollback()

        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        conn.commit()

        cursor.execute("SHOW TABLES")
        tables = [r[0] for r in cursor.fetchall()]
        print(f"\nDone. Tables in lms_db: {sorted(tables)}")

    except mysql.connector.Error as e:
        print(f"Database error: {e}")
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    print("Running LMS schema (creating missing tables)...\n")
    run_schema()
    print("\nSchema run complete.")
