#!/usr/bin/env python3
"""
Insert dummy unpaid fines (linked to existing issues) and extra staff accounts.
Safe to run multiple times: skips staff if emails exist; skips fines if issue already has unpaid fine.

Usage: python seed_dummy_fines_staff.py
"""
import os
import sys

import mysql.connector
from werkzeug.security import generate_password_hash


def get_conn():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db"),
    )


def main():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SHOW COLUMNS FROM tbl_fine")
        fine_cols = {row["Field"]: row for row in cur.fetchall()}
        has_return_id = "return_id" in fine_cols
        return_id_null = has_return_id and fine_cols["return_id"].get("Null", "").upper() == "YES"

        # Unpaid fines for student-linked issues
        cur.execute(
            """
            SELECT i.issue_id
            FROM tbl_issue i
            WHERE i.user_id IS NOT NULL
            ORDER BY i.issue_id DESC
            LIMIT 25
            """
        )
        candidates = [r["issue_id"] for r in cur.fetchall()]
        amounts = [50.00, 120.00, 75.00, 30.00, 200.00]
        added_fines = 0
        for idx, issue_id in enumerate(candidates):
            cur.execute(
                "SELECT COUNT(*) AS c FROM tbl_fine WHERE issue_id = %s AND status = 'Unpaid'",
                (issue_id,),
            )
            if cur.fetchone()["c"] > 0:
                continue
            amt = amounts[idx % len(amounts)]

            return_id = None
            if has_return_id:
                cur.execute(
                    "SELECT return_id FROM tbl_return WHERE issue_id = %s LIMIT 1",
                    (issue_id,),
                )
                rr = cur.fetchone()
                if rr:
                    return_id = rr["return_id"]

            try:
                if has_return_id and return_id is not None:
                    cur.execute(
                        """
                        INSERT INTO tbl_fine (issue_id, return_id, amount, status)
                        VALUES (%s, %s, %s, 'Unpaid')
                        """,
                        (issue_id, return_id, amt),
                    )
                elif has_return_id and return_id_null:
                    cur.execute(
                        """
                        INSERT INTO tbl_fine (issue_id, return_id, amount, status)
                        VALUES (%s, NULL, %s, 'Unpaid')
                        """,
                        (issue_id, amt),
                    )
                else:
                    cur.execute(
                        "INSERT INTO tbl_fine (issue_id, amount, status) VALUES (%s, %s, 'Unpaid')",
                        (issue_id, amt),
                    )
                added_fines += 1
                if added_fines >= 5:
                    break
            except mysql.connector.Error as ins_err:
                print(f"  fine insert skipped for issue_id={issue_id}: {ins_err}")
                continue

        conn.commit()
        print(f"tbl_fine: inserted {added_fines} unpaid row(s).")

        staff_rows = [
            ("Meera", "Iyer", "mi@rc.lib", "9000000901", "Senior Librarian", "2023-06-01"),
            ("Arjun", "Das", "ad@rc.lib", "9000000902", "Assistant", "2024-01-10"),
            ("Sana", "Rahman", "sr@rc.lib", "9000000903", "Circulation", "2024-03-15"),
        ]
        pwd = "StaffDemo123"
        hashed = generate_password_hash(pwd)
        added_staff = 0
        for fname, lname, email, phone, designation, hire_date in staff_rows:
            cur.execute("SELECT login_id FROM login WHERE email = %s", (email,))
            if cur.fetchone():
                print(f"  skip staff (email exists): {email}")
                continue
            name = f"{fname} {lname}"
            cur.execute(
                "INSERT INTO login (name, email, password, role, active) VALUES (%s, %s, %s, 'staff', 1)",
                (name, email, hashed),
            )
            log_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO tbl_staff (fname, lname, email, phone, hire_date, designation, log_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (fname, lname, email, phone, hire_date, designation, log_id),
            )
            added_staff += 1
        conn.commit()
        print(f"tbl_staff / login: inserted {added_staff} new staff (password: {pwd}).")

        if not candidates:
            print("Note: no tbl_issue rows with user_id — log in as a student with loans to see fines.")
        elif added_fines == 0:
            print("Note: no new fines (issues may already have unpaid fines, or inserts failed).")

    except mysql.connector.Error as e:
        conn.rollback()
        print(f"DB error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
