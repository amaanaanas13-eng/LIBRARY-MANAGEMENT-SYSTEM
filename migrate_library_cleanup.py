"""
Apply library_db_cleanup.sql (drops backup tables, removes test rows, widens columns, backfills nulls).
"""
import os
import re
import mysql.connector


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    sql_path = os.path.join(here, "library_db_cleanup.sql")
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = _strip_comments(f.read())

    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db"),
    )
    cur = conn.cursor()
    for stmt in sql.split(";"):
        s = stmt.strip()
        if not s:
            continue
        cur.execute(s)
    conn.commit()
    cur.close()
    conn.close()
    print("library_db_cleanup.sql applied successfully.")


if __name__ == "__main__":
    main()
