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
        cur.execute("SELECT COUNT(*) FROM tbl_books")
        books = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM tbl_books WHERE book_image IS NULL OR book_image = ''")
        books_missing = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM tbl_ejournal")
        ejournals = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM tbl_ejournal WHERE ejournal_image IS NULL OR ejournal_image = ''")
        ejournals_missing = cur.fetchone()[0]

        print(f"Books: {books}")
        print(f"Books missing images: {books_missing}")
        print(f"E-Journals: {ejournals}")
        print(f"E-Journals missing images: {ejournals_missing}")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

