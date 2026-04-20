import mysql.connector


def describe_table(cur, table_name: str) -> None:
    print(f"\n== {table_name} ==")
    cur.execute(f"DESCRIBE {table_name}")
    cols = cur.fetchall()
    for row in cols:
        print(row)


def main() -> None:
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db",
    )
    cur = conn.cursor()

    tables = [
        "tbl_books",
        "tbl_book_items",
        "tbl_students",
        "tbl_staff",
        "login",
        "tbl_book_requests",
        "tbl_subject",
        "tbl_return",
        "tbl_tokens",
        "tbl_category",
        "tbl_subcategory",
        "tbl_issue",
        "tbl_fine",
        "tbl_ejournal",
        "tbl_acquisition",
        "tbl_vendor",
        "tbl_policy",
        "tbl_book",
    ]

    for t in tables:
        try:
            describe_table(cur, t)
        except Exception as e:
            print(f"\n== {t} ==\nmissing/error: {e}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()

