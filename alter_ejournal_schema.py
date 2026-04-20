import mysql.connector

def update_ejournal_schema():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor()
        
        print("Altering tbl_ejournal schema...")
        
        # Add new columns if they don't exist
        columns = [
            ("ADD COLUMN link TEXT AFTER title", "link"),
            ("ADD COLUMN subcat_id INT AFTER description", "subcat_id"),
            ("ADD COLUMN subscription_start DATE AFTER subcat_id", "subscription_start"),
            ("ADD COLUMN subscription_end DATE AFTER subscription_start", "subscription_end"),
            ("MODIFY COLUMN title VARCHAR(255) NOT NULL", "title"),
            ("MODIFY COLUMN file_path VARCHAR(255)", "file_path")
        ]
        
        for query, col_name in columns:
            try:
                cursor.execute(f"ALTER TABLE tbl_ejournal {query}")
                print(f"✓ Applied: {query}")
            except mysql.connector.Error as err:
                if "Duplicate column" in str(err):
                    print(f"⚠ Skipping {col_name}: Already exists")
                else:
                    print(f"✗ Error applying {query}: {err}")
                    
        # Add Foreign Key
        try:
            cursor.execute("ALTER TABLE tbl_ejournal ADD CONSTRAINT fk_ejournal_subcat FOREIGN KEY (subcat_id) REFERENCES tbl_subcategory(subcat_id) ON DELETE SET NULL")
            print("✓ Added Foreign Key for subcat_id")
        except mysql.connector.Error as err:
            if "Duplicate key" in str(err):
                print("⚠ FK already exists")
            else:
                print(f"✗ FK Error: {err}")

        conn.commit()
        print("\nSchema update complete.")
        
    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    update_ejournal_schema()
