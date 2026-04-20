import mysql.connector

def enhance_acquisition_schema():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = conn.cursor()
        
        # Add columns (MySQL doesn't support IF NOT EXISTS in ALTER TABLE)
        alter_queries = [
            ("ALTER TABLE tbl_acquisition ADD COLUMN book_name VARCHAR(255)", "book_name"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN author VARCHAR(255)", "author"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN edition VARCHAR(50)", "edition"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN isbn VARCHAR(50)", "isbn"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN unit_price DECIMAL(10,2) DEFAULT 0", "unit_price"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN total_price DECIMAL(10,2) DEFAULT 0", "total_price"),
            ("ALTER TABLE tbl_acquisition ADD COLUMN status VARCHAR(20) DEFAULT 'Pending'", "status"),
        ]
        
        for query, col_name in alter_queries:
            try:
                cursor.execute(query)
                print(f"Added column: {col_name}")
            except mysql.connector.Error as err:
                if err.errno == 1060:  # Duplicate column name
                    print(f"Column {col_name} already exists")
                else:
                    print(f"Error adding {col_name}: {err}")
        
        conn.commit()
        
        # Check current columns
        cursor.execute("DESCRIBE tbl_acquisition")
        columns = cursor.fetchall()
        print("\nCurrent tbl_acquisition columns:")
        for col in columns:
            print(f"  - {col[0]}: {col[1]}")
        
    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    enhance_acquisition_schema()
