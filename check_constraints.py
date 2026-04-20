"""Check existing constraints on tbl_issue"""
import mysql.connector

def check_constraints():
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db"
    )
    cur = conn.cursor()
    
    # Check existing constraints
    cur.execute("SHOW CREATE TABLE tbl_issue")
    result = cur.fetchone()
    print("Current table structure:")
    print(result[1])
    print("\n" + "="*50 + "\n")
    
    # Check all foreign keys
    cur.execute("""
        SELECT 
            CONSTRAINT_NAME,
            TABLE_NAME,
            COLUMN_NAME,
            REFERENCED_TABLE_NAME,
            REFERENCED_COLUMN_NAME
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA = 'lms_db' 
        AND TABLE_NAME = 'tbl_issue'
        AND REFERENCED_TABLE_NAME IS NOT NULL
    """)
    
    print("Foreign Key Constraints:")
    for row in cur.fetchall():
        print(f"  {row}")
    
    cur.close()
    conn.close()

if __name__ == "__main__":
    check_constraints()
