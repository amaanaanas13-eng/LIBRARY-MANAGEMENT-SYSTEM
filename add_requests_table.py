import mysql.connector

def setup_requests_table():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = conn.cursor()
        
        # Create tbl_book_requests
        create_table_query = """
        CREATE TABLE IF NOT EXISTS `tbl_book_requests` (
            `request_id` INT(10) NOT NULL AUTO_INCREMENT,
            `student_id` INT(10) NOT NULL,
            `book_id` INT(10) NOT NULL,
            `request_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            `status` ENUM('Pending', 'Approved', 'Rejected', 'Fulfilled') NOT NULL DEFAULT 'Pending',
            PRIMARY KEY (`request_id`),
            KEY `fk_req_student` (`student_id`),
            KEY `fk_req_book` (`book_id`),
            CONSTRAINT `fk_req_student` FOREIGN KEY (`student_id`) REFERENCES `tbl_students` (`student_id`) ON DELETE CASCADE,
            CONSTRAINT `fk_req_book` FOREIGN KEY (`book_id`) REFERENCES `tbl_books` (`book_id`) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """
        cursor.execute(create_table_query)
        conn.commit()
        print("Table tbl_book_requests created successfully.")
        
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    setup_requests_table()
