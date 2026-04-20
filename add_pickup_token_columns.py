"""
Migration script to add pickup token fields to tbl_book_requests
Run this script to add the pickup token functionality to existing databases
"""

import mysql.connector
import os

def add_pickup_token_columns():
    # Connect to database using environment variables or defaults
    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db")
    )
    
    cur = conn.cursor()
    
    try:
        # Check if columns already exist
        cur.execute("""
            SELECT COLUMN_NAME 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = %s 
            AND TABLE_NAME = 'tbl_book_requests'
            AND COLUMN_NAME IN ('pickup_token', 'token_generated_date', 'picked_up_date')
        """, (os.getenv("DB_NAME", "lms_db"),))
        existing_columns = [row[0] for row in cur.fetchall()]
        
        # Add pickup_token column if not exists
        if 'pickup_token' not in existing_columns:
            cur.execute("""
                ALTER TABLE tbl_book_requests 
                ADD COLUMN pickup_token VARCHAR(10) NULL
            """)
            print("[OK] Added pickup_token column")
        
        # Add token_generated_date column if not exists
        if 'token_generated_date' not in existing_columns:
            cur.execute("""
                ALTER TABLE tbl_book_requests 
                ADD COLUMN token_generated_date DATETIME NULL
            """)
            print("[OK] Added token_generated_date column")
        
        # Add picked_up_date column if not exists
        if 'picked_up_date' not in existing_columns:
            cur.execute("""
                ALTER TABLE tbl_book_requests 
                ADD COLUMN picked_up_date DATETIME NULL
            """)
            print("[OK] Added picked_up_date column")
        
        conn.commit()
        print("\n[MIGRATION COMPLETED] All pickup token columns have been added successfully!")
        
    except Exception as e:
        print(f"[ERROR] {e}")
        conn.rollback()
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    add_pickup_token_columns()
