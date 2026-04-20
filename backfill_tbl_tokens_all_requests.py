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
            SELECT
                r.request_id,
                r.pickup_token,
                r.pickup_deadline,
                CASE
                    WHEN r.status = 'Picked_up' THEN 'Used'
                    WHEN r.status = 'Expired' THEN 'Expired'
                    WHEN r.status IN ('Rejected', 'Cancelled') THEN 'Expired'
                    ELSE 'Active'
                END AS token_status
            FROM tbl_book_requests r
            LEFT JOIN tbl_tokens t ON t.request_id = r.request_id
            WHERE t.request_id IS NULL
              AND r.pickup_token IS NOT NULL
        """
        cur.execute(sql)
        print("Inserted rows:", cur.rowcount)
        conn.commit()
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

