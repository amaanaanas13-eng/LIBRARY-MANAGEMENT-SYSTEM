"""
Database Migration Script for Vendor and Purchase Management
Run this script to update the database schema with proper foreign keys and constraints.

Usage: python fix_vendor_purchase_schema.py
"""

import mysql.connector
from mysql.connector import Error
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def get_db_connection():
    """Create database connection"""
    try:
        conn = mysql.connector.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            user=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'lms_db')
        )
        return conn
    except Error as e:
        print(f"Error connecting to MySQL: {e}")
        return None

def run_migration():
    """Run the database migration"""
    conn = get_db_connection()
    if not conn:
        print("Failed to connect to database. Please check your .env configuration.")
        return False
    
    cursor = conn.cursor()
    
    try:
        print("Starting database migration...")
        
        # Disable foreign key checks temporarily
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        
        # =========================================================================
        # 1. Update tbl_vendor - Add unique constraint on vendor name
        # =========================================================================
        print("\n1. Updating tbl_vendor...")
        
        # Check if unique key on vd_name exists
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.STATISTICS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_vendor' 
            AND INDEX_NAME = 'vd_name'
            AND NON_UNIQUE = 0
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            # Add unique constraint on vendor name
            cursor.execute("""
                ALTER TABLE tbl_vendor 
                ADD UNIQUE INDEX vd_name (vd_name)
            """)
            print("   - Added unique constraint on vd_name")
        else:
            print("   - Unique constraint on vd_name already exists")
        
        # Ensure vd_email is unique (it should be already)
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.STATISTICS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_vendor' 
            AND INDEX_NAME = 'vd_email'
            AND NON_UNIQUE = 0
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_vendor 
                ADD UNIQUE INDEX vd_email (vd_email)
            """)
            print("   - Added unique constraint on vd_email")
        
        # =========================================================================
        # 2. Update tbl_acquisition - Add missing fields and constraints
        # =========================================================================
        print("\n2. Updating tbl_acquisition...")
        
        # Check current columns
        cursor.execute("DESCRIBE tbl_acquisition")
        columns = [col[0] for col in cursor.fetchall()]
        
        # Add invoice_number if not exists
        if 'invoice_number' not in columns:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD COLUMN invoice_number VARCHAR(50) AFTER purchase_date
            """)
            print("   - Added invoice_number column")
        
        # Add unit_price if not exists
        if 'unit_price' not in columns:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD COLUMN unit_price DECIMAL(10,2) DEFAULT 0 AFTER invoice_number
            """)
            print("   - Added unit_price column")
        
        # Add total_price if not exists
        if 'total_price' not in columns:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD COLUMN total_price DECIMAL(10,2) DEFAULT 0 AFTER unit_price
            """)
            print("   - Added total_price column")
        
        # Add status if not exists
        if 'status' not in columns:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD COLUMN status ENUM('Pending','Received','Cancelled') DEFAULT 'Pending' AFTER total_price
            """)
            print("   - Added status column")
        
        # Add unique constraint on invoice_number
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.STATISTICS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_acquisition' 
            AND INDEX_NAME = 'invoice_number'
            AND NON_UNIQUE = 0
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD UNIQUE INDEX invoice_number (invoice_number)
            """)
            print("   - Added unique constraint on invoice_number")
        
        # =========================================================================
        # 3. Ensure Foreign Key Constraints exist
        # =========================================================================
        print("\n3. Checking foreign key constraints...")
        
        # Check and add foreign key for tbl_acquisition.vendor_id -> tbl_vendor.vd_id
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_acquisition' 
            AND CONSTRAINT_NAME = 'fk_acq_vendor'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD CONSTRAINT fk_acq_vendor 
                FOREIGN KEY (vendor_id) REFERENCES tbl_vendor (vd_id) 
                ON DELETE CASCADE ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_acquisition.vendor_id -> tbl_vendor.vd_id")
        
        # Check and add foreign key for tbl_acquisition.book_id -> tbl_books.book_id
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_acquisition' 
            AND CONSTRAINT_NAME = 'fk_acq_book'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_acquisition 
                ADD CONSTRAINT fk_acq_book 
                FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) 
                ON DELETE SET NULL ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_acquisition.book_id -> tbl_books.book_id")
        
        # =========================================================================
        # 4. Add ON DELETE/UPDATE rules to existing foreign keys if needed
        # =========================================================================
        print("\n4. Verifying existing foreign keys...")
        
        # Check tbl_book_items -> tbl_books
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_book_items' 
            AND CONSTRAINT_NAME = 'fk_items_book'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_book_items 
                ADD CONSTRAINT fk_items_book 
                FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) 
                ON DELETE CASCADE ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_book_items.book_id -> tbl_books.book_id")
        
        # Check tbl_issue -> tbl_book_items
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_issue' 
            AND CONSTRAINT_NAME = 'fk_issue_item'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_issue 
                ADD CONSTRAINT fk_issue_item 
                FOREIGN KEY (item_id) REFERENCES tbl_book_items (item_id) 
                ON DELETE CASCADE ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_issue.item_id -> tbl_book_items.item_id")
        
        # Check tbl_return -> tbl_issue
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_return' 
            AND CONSTRAINT_NAME = 'fk_return_issue'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_return 
                ADD CONSTRAINT fk_return_issue 
                FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) 
                ON DELETE CASCADE ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_return.issue_id -> tbl_issue.issue_id")
        
        # Check tbl_fine -> tbl_issue
        cursor.execute("""
            SELECT COUNT(*) as cnt 
            FROM information_schema.TABLE_CONSTRAINTS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = 'tbl_fine' 
            AND CONSTRAINT_NAME = 'fk_fine_issue'
            AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """)
        result = cursor.fetchone()
        
        if result[0] == 0:
            cursor.execute("""
                ALTER TABLE tbl_fine 
                ADD CONSTRAINT fk_fine_issue 
                FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) 
                ON DELETE CASCADE ON UPDATE CASCADE
            """)
            print("   - Added FK: tbl_fine.issue_id -> tbl_issue.issue_id")
        
        # Re-enable foreign key checks
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        
        conn.commit()
        print("\n✓ Migration completed successfully!")
        return True
        
    except Error as e:
        print(f"\n✗ Migration failed: {e}")
        conn.rollback()
        return False
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    print("=" * 60)
    print("Vendor & Purchase Management Database Migration")
    print("=" * 60)
    run_migration()
