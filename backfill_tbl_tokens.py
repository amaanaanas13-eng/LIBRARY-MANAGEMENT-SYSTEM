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
        sql = """
            INSERT INTO tbl_tokens (request_id, token_value, expiry_date, status)
            SELECT r.request_id, r.pickup_token, r.pickup_deadline, 'Active'
            FROM tbl_book_requests r
            LEFT JOIN tbl_tokens t ON t.request_id = r.request_id
            WHERE r.status = 'Approved'
              AND r.pickup_token IS NOT NULL
              AND r.pickup_deadline IS NOT NULL
              AND t.request_id IS NULL
        """
        cur.execute(sql)
        print("Inserted rows:", cur.rowcount)
        conn.commit()
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

