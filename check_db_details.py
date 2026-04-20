import mysql.connector

try:
    print("Connecting to database...")
    db = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db"
    )
    
    if db.is_connected():
        print("✅ Database Connection SUCCESSFUL!")
        print(f"Connected to: {db.database}")
        
        cursor = db.cursor()
        
        # List Tables
        print("\n--- TABLES ---")
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        for (table_name,) in tables:
            print(f"- {table_name}")
            
        # Describe capabilities for typical LMS tables
        expected_tables = ['login', 'tbl_book', 'tbl_issue', 'tbl_category']
        
        print("\n--- TABLE STRUCTURES ---")
        for table in expected_tables:
            # Check if table exists in the list we just fetched
            if any(table in t for t in tables):
                print(f"\nStructure of '{table}':")
                cursor.execute(f"DESCRIBE {table}")
                columns = cursor.fetchall()
                for col in columns:
                    print(f"  {col[0]} ({col[1]})")
            else:
                print(f"\n⚠️ Table '{table}' NOT FOUND. (Need to create it?)")

    else:
        print("❌ Database Connection FAILED (is_connected returned False).")

except mysql.connector.Error as err:
    print(f"❌ Database Connection ERROR: {err}")
except Exception as e:
    print(f"❌ Unexpected Error: {e}")
