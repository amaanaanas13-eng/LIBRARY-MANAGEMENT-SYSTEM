"""Print category → subcategory tree for verification."""
import os

import mysql.connector

from clean_subcategories import print_map


def main():
    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db"),
    )
    cur = conn.cursor()
    print_map(cur)
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
