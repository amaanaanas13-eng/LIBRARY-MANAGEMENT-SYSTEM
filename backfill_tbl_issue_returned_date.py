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
        cur.execute(
            """
            UPDATE tbl_issue
            SET returned_date = return_date
            WHERE status = 'Returned'
              AND returned_date IS NULL
              AND return_date IS NOT NULL
            """
        )
        print("Updated rows:", cur.rowcount)
        conn.commit()
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

