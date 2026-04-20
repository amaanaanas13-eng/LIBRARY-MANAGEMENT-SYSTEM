import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "lmsproject5566",
    "database": "lms_db",
}


def main() -> None:
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()
    try:
        cur.execute("ALTER TABLE tbl_fine MODIFY return_id INT NULL")
        conn.commit()
        print("Updated: tbl_fine.return_id is now NULLable")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

