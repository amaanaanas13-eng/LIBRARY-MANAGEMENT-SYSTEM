import mysql.connector

def dump_schema():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cur = conn.cursor()
        tables = [
            'login', 'tbl_students', 'tbl_books', 'tbl_book_items', 
            'tbl_book_requests', 'tbl_issue', 'tbl_return', 'tbl_fine', 
            'tbl_policy', 'tbl_ejournal', 'tbl_category', 'tbl_subcategory'
        ]
        
        with open('schema_dump.txt', 'w') as f:
            for table in tables:
                f.write(f"\n--- {table} ---\n")
                try:
                    cur.execute(f"DESCRIBE {table}")
                    columns = cur.fetchall()
                    for col in columns:
                        f.write(f"{col[0]} ({col[1]}) - Null: {col[2]}, Key: {col[3]}, Default: {col[4]}, Extra: {col[5]}\n")
                except Exception as e:
                    f.write(f"Error describing table {table}: {e}\n")
        
        cur.close()
        conn.close()
        print("Schema dumped to schema_dump.txt")
    except Exception as e:
        print(f"Connection error: {e}")

if __name__ == "__main__":
    dump_schema()
