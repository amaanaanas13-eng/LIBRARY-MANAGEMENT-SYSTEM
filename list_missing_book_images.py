import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "lmsproject5566",
    "database": "lms_db",
}


def main() -> None:
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT book_id, title, author, isbn, book_image
            FROM tbl_books
            WHERE book_image IS NULL OR book_image = ''
            LIMIT 50
            """
        )
        rows = cur.fetchall()
        print("Missing books:", len(rows))
        for r in rows:
            print({k: r.get(k) for k in ["book_id", "title", "author", "isbn"]})
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

