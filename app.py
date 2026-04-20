from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta, date as date_cls
from decimal import Decimal
import math
from functools import wraps
import os
import json
import secrets

from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

from subcategory_utils import (
    normalize_category_key,
    normalize_subject_key,
    standardize_category_display,
    standardize_subject_display,
)

app = Flask(__name__)
CORS(app)

_staff_table_columns_migrated = False
_students_table_columns_migrated = False
_vendor_lead_days_migrated = False
_issue_due_notify_migrated = False
_issue_issued_notify_migrated = False
_fine_student_notify_migrated = False
_students_fine_reminder_migrated = False
_email_otp_migrated = False
_students_department_migrated = False
_academic_struct_tables_ensured = False
_library_book_no_migrated = False

# Default seed for department → programmes (used when tbl_department is empty).
_DEPT_PROGRAMME_SEED = [
    ("Department of Animation and Graphic Design", ["BA Animation"]),
    ("Department of English", ["BA English"]),
    (
        "Department of Commerce",
        [
            "B.Com (Model 1 Finance and Taxation)",
            "B.Com (Model 2 Finance and Taxation)",
            "B.Com (Model 1 Computer Application)",
            "B.Com (Model 2 Computer Application)",
            "B.Com (Model 1 Marketing)",
            "B.Com (Model 2 Marketting)",
        ],
    ),
    ("Department of Computer Science", ["bca"]),
    ("Department of Management", ["BBA"]),
    ("Department of Psychology", ["BSc Psychology"]),
    ("Department of Social Work", ["BSW"]),
]


def ensure_tbl_issue_issued_notify():
    """Flag on tbl_issue so students see a one-time 'book issued to you' notification."""
    global _issue_issued_notify_migrated
    if _issue_issued_notify_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_issue'
              AND COLUMN_NAME = 'issue_issued_notify_pending'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                """
                ALTER TABLE tbl_issue
                ADD COLUMN issue_issued_notify_pending TINYINT(1) NOT NULL DEFAULT 0
                COMMENT '1 = show student book-issued notification until dismissed'
                """
            )
            conn.commit()
            app.logger.info("tbl_issue.issue_issued_notify_pending added for issue alerts.")
    except Exception as ex:
        app.logger.warning("tbl_issue issue_issued_notify_pending migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _issue_issued_notify_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _flag_issue_issued_notify_pending(cur, issue_id):
    if not issue_id:
        return
    try:
        cur.execute(
            "UPDATE tbl_issue SET issue_issued_notify_pending = 1 WHERE issue_id = %s",
            (issue_id,),
        )
    except mysql.connector.Error as ex:
        if getattr(ex, "errno", None) != 1054:
            raise


def ensure_tbl_fine_student_notify():
    """Flag on tbl_fine: student sees one-time 'fine marked paid' notification."""
    global _fine_student_notify_migrated
    if _fine_student_notify_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_fine'
              AND COLUMN_NAME = 'stu_notify_fine_paid'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                """
                ALTER TABLE tbl_fine
                ADD COLUMN stu_notify_fine_paid TINYINT(1) NOT NULL DEFAULT 0
                COMMENT '1 = show student fine-paid notification until dismissed'
                """
            )
            conn.commit()
            app.logger.info("tbl_fine.stu_notify_fine_paid added for student alerts.")
    except Exception as ex:
        app.logger.warning("tbl_fine stu_notify_fine_paid migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _fine_student_notify_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tbl_students_fine_reminder():
    """Snooze timestamp for aggregate 'you have unpaid fines' student notification."""
    global _students_fine_reminder_migrated
    if _students_fine_reminder_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_students'
              AND COLUMN_NAME = 'fine_reminder_snoozed_until'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                """
                ALTER TABLE tbl_students
                ADD COLUMN fine_reminder_snoozed_until DATETIME NULL
                COMMENT 'Until this time, hide aggregate unpaid-fine reminder'
                """
            )
            conn.commit()
            app.logger.info("tbl_students.fine_reminder_snoozed_until added.")
    except Exception as ex:
        app.logger.warning("tbl_students fine_reminder_snoozed_until migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _students_fine_reminder_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_academic_struct_tables():
    """Create academic year, department, and programme tables; seed if empty."""
    global _academic_struct_tables_ensured
    if _academic_struct_tables_ensured:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tbl_academic_year (
                academic_year_id INT NOT NULL AUTO_INCREMENT,
                label VARCHAR(128) NOT NULL,
                year_value SMALLINT NOT NULL,
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                PRIMARY KEY (academic_year_id),
                UNIQUE KEY uq_ay_year_value (year_value),
                UNIQUE KEY uq_ay_label (label)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tbl_department (
                department_id INT NOT NULL AUTO_INCREMENT,
                dept_name VARCHAR(255) NOT NULL,
                PRIMARY KEY (department_id),
                UNIQUE KEY uq_dept_name (dept_name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tbl_programme (
                programme_id INT NOT NULL AUTO_INCREMENT,
                department_id INT NOT NULL,
                programme_name VARCHAR(255) NOT NULL,
                PRIMARY KEY (programme_id),
                KEY idx_prog_dept (department_id),
                CONSTRAINT fk_prog_dept FOREIGN KEY (department_id)
                    REFERENCES tbl_department (department_id) ON DELETE CASCADE,
                UNIQUE KEY uq_prog_dept_name (department_id, programme_name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        conn.commit()

        cur.execute("SHOW COLUMNS FROM tbl_academic_year")
        _ay_colnames = {row[0] for row in cur.fetchall()}
        if "sort_order" in _ay_colnames:
            cur.execute("ALTER TABLE tbl_academic_year DROP COLUMN sort_order")
            conn.commit()
            app.logger.info("tbl_academic_year: dropped sort_order column.")

        cur.execute("SHOW COLUMNS FROM tbl_department")
        _dept_colnames = {row[0] for row in cur.fetchall()}
        if "sort_order" in _dept_colnames:
            cur.execute("ALTER TABLE tbl_department DROP COLUMN sort_order")
            conn.commit()
            app.logger.info("tbl_department: dropped sort_order column.")

        cur.execute("SHOW COLUMNS FROM tbl_programme")
        _prog_colnames = {row[0] for row in cur.fetchall()}
        if "sort_order" in _prog_colnames:
            cur.execute("ALTER TABLE tbl_programme DROP COLUMN sort_order")
            conn.commit()
            app.logger.info("tbl_programme: dropped sort_order column.")

        cur.execute("SELECT COUNT(*) FROM tbl_department")
        if cur.fetchone()[0] == 0:
            for dept_name, programmes in _DEPT_PROGRAMME_SEED:
                cur.execute(
                    "INSERT INTO tbl_department (dept_name) VALUES (%s)",
                    (dept_name,),
                )
                did = cur.lastrowid
                for pname in programmes:
                    cur.execute(
                        """
                        INSERT INTO tbl_programme (department_id, programme_name)
                        VALUES (%s, %s)
                        """,
                        (did, pname),
                    )
            conn.commit()
            app.logger.info("Seeded tbl_department / tbl_programme from defaults.")

        cur.execute(
            "SELECT COUNT(*), MIN(year_value), MAX(year_value) FROM tbl_academic_year"
        )
        ay_row = cur.fetchone()
        ay_count = (ay_row[0] or 0) if ay_row else 0
        ay_min = ay_row[1] if ay_row else None
        ay_max = ay_row[2] if ay_row else None

        def _insert_academic_years_2023_2026():
            for y in range(2023, 2027):
                cur.execute(
                    """
                    INSERT INTO tbl_academic_year (label, year_value, is_active)
                    VALUES (%s, %s, 1)
                    """,
                    (str(y), y),
                )

        if ay_count == 0:
            _insert_academic_years_2023_2026()
            conn.commit()
            app.logger.info("Seeded tbl_academic_year with years 2023–2026.")
        elif ay_min == 2018 and ay_max == 2035 and ay_count >= 18:
            # Legacy wide seed from older builds — replace with 2023–2026 only.
            cur.execute("DELETE FROM tbl_academic_year")
            _insert_academic_years_2023_2026()
            conn.commit()
            app.logger.info("Replaced legacy tbl_academic_year seed with 2023–2026.")
    except Exception as ex:
        app.logger.warning("ensure_academic_struct_tables skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _academic_struct_tables_ensured = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _clear_fine_reminder_snooze_for_issue(cur, issue_id):
    """New library fine: show unpaid-fine reminder again for affected student."""
    if not issue_id:
        return
    try:
        cur.execute(
            """
            UPDATE tbl_students s
            INNER JOIN tbl_issue i ON (
                (i.student_id IS NOT NULL AND s.student_id = i.student_id)
                OR (s.log_id IS NOT NULL AND s.log_id = i.user_id)
                OR (s.student_id = i.user_id)
            )
            SET s.fine_reminder_snoozed_until = NULL
            WHERE i.issue_id = %s
            """,
            (issue_id,),
        )
    except mysql.connector.Error as ex:
        if getattr(ex, "errno", None) != 1054:
            raise


def _sum_unpaid_fines_for_login(cur, login_id):
    """Total unpaid tbl_fine amount for this login (matches staff fines join semantics)."""
    cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
    stu = cur.fetchone()
    sid = stu["student_id"] if stu else None
    try:
        if sid is not None:
            cur.execute(
                """
                SELECT COALESCE(SUM(f.amount), 0) AS s
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        else:
            cur.execute(
                """
                SELECT COALESCE(SUM(f.amount), 0) AS s
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.user_id = %s
                """,
                (login_id,),
            )
        return float(cur.fetchone()["s"])
    except mysql.connector.Error as ex:
        if getattr(ex, "errno", None) != 1054:
            raise
        if sid is not None:
            cur.execute(
                """
                SELECT COALESCE(SUM(f.amount), 0) AS s
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        else:
            cur.execute(
                """
                SELECT COALESCE(SUM(f.amount), 0) AS s
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.user_id = %s
                """,
                (login_id,),
            )
        return float(cur.fetchone()["s"])


def _student_total_pending_fines_for_blocking(cur, login_id):
    """
    Total outstanding fines for a student: unpaid tbl_fine rows for their issues
    plus estimated per-day overdue amounts for active loans that have no unpaid fine row yet.
    Aligns with GET /student/pending-fines aggregation for consistent blocking.
    """
    unpaid_sum = _sum_unpaid_fines_for_login(cur, login_id)
    cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
    stu = cur.fetchone()
    sid = stu["student_id"] if stu else None

    seen_issue_ids = set()
    try:
        if sid is not None:
            cur.execute(
                """
                SELECT DISTINCT i.issue_id
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.issue_id IS NOT NULL
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        else:
            cur.execute(
                """
                SELECT DISTINCT i.issue_id
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.issue_id IS NOT NULL
                  AND i.user_id = %s
                """,
                (login_id,),
            )
        for row in cur.fetchall():
            if row.get("issue_id") is not None:
                seen_issue_ids.add(int(row["issue_id"]))
    except mysql.connector.Error as ex:
        if getattr(ex, "errno", None) != 1054:
            raise
        if sid is not None:
            cur.execute(
                """
                SELECT DISTINCT i.issue_id
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.issue_id IS NOT NULL
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        else:
            cur.execute(
                """
                SELECT DISTINCT i.issue_id
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND i.issue_id IS NOT NULL
                  AND i.user_id = %s
                """,
                (login_id,),
            )
        for row in cur.fetchall():
            if row.get("issue_id") is not None:
                seen_issue_ids.add(int(row["issue_id"]))

    fine_per_day = _fine_per_day_from_cursor(cur)
    sc_where, sc_params = _student_scope_bind(login_id, cur)
    cur.execute(
        f"""
        SELECT i.issue_id, i.due_date
        FROM tbl_issue i
        WHERE {sc_where}
          AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
          AND i.due_date IS NOT NULL
          AND DATE(i.due_date) <= CURDATE()
        """,
        sc_params,
    )
    accrued = 0.0
    for irow in cur.fetchall():
        iid = irow.get("issue_id")
        if iid is None or int(iid) in seen_issue_ids:
            continue
        days_overdue = _days_past_due(irow.get("due_date"))
        # Fine starts "on the due date" => include due date as day 1.
        if irow.get("due_date") is not None:
            accrued += (days_overdue + 1) * float(fine_per_day)

    return float(unpaid_sum) + accrued


def ensure_tbl_issue_due_date_notify():
    """Flag on tbl_issue so students can be notified when staff/admin changes due date."""
    global _issue_due_notify_migrated
    if _issue_due_notify_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_issue'
              AND COLUMN_NAME = 'due_date_notify_pending'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                """
                ALTER TABLE tbl_issue
                ADD COLUMN due_date_notify_pending TINYINT(1) NOT NULL DEFAULT 0
                COMMENT '1 = student should see due-date change notification'
                """
            )
            conn.commit()
            app.logger.info("tbl_issue.due_date_notify_pending added for due-date change alerts.")
    except Exception as ex:
        app.logger.warning("tbl_issue due_date_notify_pending migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _issue_due_notify_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_library_book_no_columns():
    """Ensure tbl_book_items.book_no and tbl_issue.book_no exist (globally unique copy id).

    Older databases may still have the previous column name; DDL below must reference
    that legacy name until CHANGE COLUMN renames it to book_no.
    """
    global _library_book_no_migrated
    if _library_book_no_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SHOW COLUMNS FROM tbl_book_items")
        item_fields = {row[0] for row in cur.fetchall()}
        if "accession_no" in item_fields and "book_no" not in item_fields:
            try:
                cur.execute("ALTER TABLE tbl_book_items DROP INDEX accession_no")
            except Exception:
                pass
            cur.execute(
                """
                ALTER TABLE tbl_book_items
                CHANGE COLUMN accession_no book_no INT(10) NOT NULL
                COMMENT 'Unique library copy number'
                """
            )
            try:
                cur.execute(
                    "ALTER TABLE tbl_book_items ADD UNIQUE KEY uq_book_items_book_no (book_no)"
                )
            except Exception:
                pass
            conn.commit()
            app.logger.info("tbl_book_items: legacy copy-id column renamed to book_no.")
        cur.execute("SHOW COLUMNS FROM tbl_issue")
        issue_fields = {row[0] for row in cur.fetchall()}
        if "accession_no" in issue_fields and "book_no" not in issue_fields:
            cur.execute(
                """
                ALTER TABLE tbl_issue
                CHANGE COLUMN accession_no book_no INT(10) NULL
                COMMENT 'Copy book_no at checkout'
                """
            )
            conn.commit()
            app.logger.info("tbl_issue: legacy copy-id column renamed to book_no.")
        elif "book_no" not in issue_fields:
            cur.execute(
                """
                ALTER TABLE tbl_issue
                ADD COLUMN book_no INT(10) NULL
                COMMENT 'Copy book_no at checkout'
                """
            )
            conn.commit()
        cur.execute("SHOW COLUMNS FROM tbl_issue")
        issue_fields = {row[0] for row in cur.fetchall()}
        cur.execute("SHOW COLUMNS FROM tbl_book_items")
        item_fields = {row[0] for row in cur.fetchall()}
        if "book_no" in issue_fields and "book_no" in item_fields:
            cur.execute(
                """
                UPDATE tbl_issue i
                INNER JOIN tbl_book_items bi ON i.item_id = bi.item_id
                SET i.book_no = bi.book_no
                WHERE i.item_id IS NOT NULL AND i.book_no IS NULL
                """
            )
            if cur.rowcount:
                conn.commit()
                app.logger.info("Backfilled tbl_issue.book_no from tbl_book_items.")
    except Exception as ex:
        app.logger.warning("ensure_library_book_no_columns skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _library_book_no_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tbl_vendor_lead_days():
    """Add vd_lead_days (delivery lead in calendar days) for invoice expected-date calculation."""
    global _vendor_lead_days_migrated
    if _vendor_lead_days_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_vendor'
              AND COLUMN_NAME = 'vd_lead_days'
            """
        )
        if cur.fetchone()[0] == 0:
            cur.execute(
                """
                ALTER TABLE tbl_vendor
                ADD COLUMN vd_lead_days INT NOT NULL DEFAULT 0
                COMMENT 'Calendar days from order to expected delivery (invoice)'
                """
            )
            conn.commit()
            app.logger.info("tbl_vendor.vd_lead_days added for purchase invoice dates.")
    except Exception as ex:
        app.logger.warning("tbl_vendor vd_lead_days migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _vendor_lead_days_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tbl_staff_column_widths():
    """
    Live DBs may still have tbl_staff.email VARCHAR(25), which breaks @rajagiricollege.edu.in addresses.
    Widen columns once per process if needed (no-op when already migrated).
    """
    global _staff_table_columns_migrated
    if _staff_table_columns_migrated:
        return
    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT CHARACTER_MAXIMUM_LENGTH
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_staff'
              AND COLUMN_NAME = 'email'
            """
        )
        row = cur.fetchone()
        maxlen = int(row[0]) if row and row[0] is not None else 0
        if maxlen < 255:
            cur.execute(
                """
                ALTER TABLE tbl_staff
                  MODIFY COLUMN fname VARCHAR(100) NOT NULL,
                  MODIFY COLUMN lname VARCHAR(100) NOT NULL,
                  MODIFY COLUMN email VARCHAR(255) NOT NULL,
                  MODIFY COLUMN designation VARCHAR(100) NOT NULL
                """
            )
            conn.commit()
            app.logger.info("tbl_staff columns widened for longer emails (email -> VARCHAR(255)).")
    except Exception as ex:
        app.logger.warning("tbl_staff auto-migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _staff_table_columns_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tbl_students_column_widths():
    """
    Live DBs may still have tbl_students.email VARCHAR(25), which breaks @rajagiricollege.edu.in addresses.
    Widen columns once per process if needed (no-op when already migrated).
    """
    global _students_table_columns_migrated
    if _students_table_columns_migrated:
        return

    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT CHARACTER_MAXIMUM_LENGTH
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = 'tbl_students'
              AND COLUMN_NAME = 'email'
            """
        )
        row = cur.fetchone()
        maxlen = int(row[0]) if row and row[0] is not None else 0

        if maxlen < 255:
            cur.execute(
                """
                ALTER TABLE tbl_students
                  MODIFY COLUMN fname VARCHAR(100) NOT NULL,
                  MODIFY COLUMN lname VARCHAR(100) NOT NULL,
                  MODIFY COLUMN email VARCHAR(255) NOT NULL
                """
            )
            conn.commit()
            app.logger.info("tbl_students columns widened for longer emails (email -> VARCHAR(255)).")
    except Exception as ex:
        app.logger.warning("tbl_students auto-migration skipped: %s", ex)
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
    finally:
        _students_table_columns_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@app.before_request
def _run_staff_schema_migration_once():
    ensure_tbl_vendor_lead_days()
    ensure_tbl_staff_column_widths()
    ensure_tbl_students_column_widths()
    ensure_tbl_issue_due_date_notify()
    ensure_library_book_no_columns()
    ensure_tbl_issue_issued_notify()
    ensure_tbl_fine_student_notify()
    ensure_tbl_students_fine_reminder()
    ensure_academic_struct_tables()


@app.errorhandler(500)
def handle_500_error(e):
    app.logger.exception("Internal server error: %s", e)
    return jsonify({"error": "Internal Server Error"}), 500

@app.errorhandler(Exception)
def handle_exception(e):
    app.logger.exception("Unhandled exception: %s", e)
    return jsonify({"error": "Unhandled Exception"}), 500

def get_db():
    host = os.getenv("DB_HOST", "localhost")
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "lmsproject5566")
    database = os.getenv("DB_NAME", "lms_db")
    return mysql.connector.connect(
        host=host,
        user=user,
        password=password,
        database=database
    )


def _mysql_rows_json_safe(rows):
    """Convert mysql-connector dict rows to JSON-serializable dicts (datetime, Decimal, bytes)."""
    safe = []
    for row in rows or []:
        d = {}
        for k, v in row.items():
            if isinstance(v, datetime):
                d[k] = v.isoformat(sep=" ", timespec="seconds")
            elif isinstance(v, date_cls):
                d[k] = v.isoformat()
            elif isinstance(v, Decimal):
                d[k] = float(v)
            elif isinstance(v, (bytes, bytearray)):
                d[k] = v.decode("utf-8", errors="replace")
            else:
                d[k] = v
        safe.append(d)
    return safe


def require_role(roles):
    """Verify request is from a user with specified roles."""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            login_id = request.headers.get("X-Login-Id") or request.args.get("login_id")
            if not login_id and request.is_json:
                login_id = (request.json or {}).get("login_id")
            if not login_id:
                return jsonify({"message": "Unauthorized"}), 401
            try:
                login_id = int(login_id)
            except (TypeError, ValueError):
                return jsonify({"message": "Invalid login_id"}), 401
            conn = get_db()
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT role, active FROM login WHERE login_id = %s", (login_id,))
            user = cur.fetchone()
            cur.close()
            conn.close()
            if not user or user.get("role") not in roles:
                return jsonify({"message": f"{', '.join(roles)} only"}), 403
            if user.get("active") == 0:
                return jsonify({"message": "Account deactivated"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

# Replace old require_admin with new generic one where used
def require_admin(f):
    return require_role(['admin'])(f)

def require_staff(f):
    return require_role(['admin', 'staff'])(f)


def _staff_allowed_email_domains():
    """Comma-separated list from env STAFF_ALLOWED_EMAIL_DOMAINS (default: rajagiricollege.edu.in)."""
    raw = os.getenv("STAFF_ALLOWED_EMAIL_DOMAINS", "rajagiricollege.edu.in")
    return [d.strip().lower() for d in raw.split(",") if d.strip()]


def _staff_email_domain_ok(email: str) -> bool:
    el = (email or "").strip().lower()
    if "@" not in el or el.count("@") != 1:
        return False
    _local, dom = el.split("@", 1)
    if not _local or not dom or "." not in dom:
        return False
    dom = dom.strip().lower()
    return dom in _staff_allowed_email_domains()


def _normalize_staff_phone(raw) -> str:
    return "".join(c for c in str(raw or "") if c.isdigit())


def _staff_phone_taken(cur, phone_digits: str, exclude_staff_id=None) -> bool:
    if exclude_staff_id is not None:
        cur.execute(
            "SELECT phone FROM tbl_staff WHERE staff_id <> %s",
            (int(exclude_staff_id),),
        )
    else:
        cur.execute("SELECT phone FROM tbl_staff")
    for row in cur.fetchall():
        p = row[0] if not isinstance(row, dict) else row.get("phone")
        if _normalize_staff_phone(p) == phone_digits:
            return True
    return False


def _student_phone_taken(cur, phone_digits: str, exclude_student_id=None) -> bool:
    if exclude_student_id is not None:
        cur.execute(
            "SELECT phone FROM tbl_students WHERE student_id <> %s",
            (int(exclude_student_id),),
        )
    else:
        cur.execute("SELECT phone FROM tbl_students")
    for row in cur.fetchall():
        p = row[0] if not isinstance(row, dict) else row.get("phone")
        if _normalize_staff_phone(p) == phone_digits:
            return True
    return False


# tbl_issue.user_id may store student_id or login (log_id); align with pickup/issue flows.
_STAFF_ISSUE_STUDENT_JOIN = """
JOIN tbl_students s ON (
    s.student_id = i.user_id
    OR s.log_id = i.user_id
    OR (i.student_id IS NOT NULL AND s.student_id = i.student_id)
)
"""


def _student_scope_bind(login_id, cur):
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id = "student_id" in issue_cols
    cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
    stu = cur.fetchone()
    sid = stu["student_id"] if stu else None
    if sid is not None:
        if has_student_id:
            return (
                "(i.user_id = %s OR i.user_id = %s OR (i.student_id IS NOT NULL AND i.student_id = %s))",
                (login_id, sid, sid),
            )
        return (
            "(i.user_id = %s OR i.user_id = %s)",
            (login_id, sid),
        )
    return ("i.user_id = %s", (login_id,))


def _student_active_loan_count(cur, login_id, student_id):
    """Active loans for catalog/request limits: user_id may be login_id or tbl_students.student_id."""
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id_col = "student_id" in issue_cols
    if student_id is not None:
        if has_student_id_col:
            cur.execute(
                """
                SELECT COUNT(*) AS c FROM tbl_issue i
                WHERE LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
                  AND (
                      i.user_id = %s OR i.user_id = %s
                      OR (i.student_id IS NOT NULL AND i.student_id = %s)
                  )
                """,
                (login_id, student_id, student_id),
            )
        else:
            cur.execute(
                """
                SELECT COUNT(*) AS c FROM tbl_issue i
                WHERE LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
                  AND (i.user_id = %s OR i.user_id = %s)
                """,
                (login_id, student_id),
            )
    else:
        cur.execute(
            """
            SELECT COUNT(*) AS c FROM tbl_issue i
            WHERE LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
              AND i.user_id = %s
            """,
            (login_id,),
        )
    row = cur.fetchone()
    return int((row or {}).get("c") or 0)


def _student_issue_borrower_predicate(alias, has_student_id_col):
    """SQL fragment and param tuple length for matching tbl_issue rows to a student (login + table id)."""
    if has_student_id_col:
        return (
            f"({alias}.user_id = %s OR {alias}.user_id = %s OR ({alias}.student_id IS NOT NULL AND {alias}.student_id = %s))",
            3,
        )
    return (f"({alias}.user_id = %s OR {alias}.user_id = %s)", 2)


def _student_slot_reserving_request_count(cur, login_id, student_id):
    """
    Requests that still consume the (issued + requested) cap: all Pending, and Approved only
    when the student does not already have an active loan on that title and has not finished a
    return cycle after the request (stale Approved after return must not count).
    """
    if student_id is None:
        return 0
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id_col = "student_id" in issue_cols
    b_pred, n = _student_issue_borrower_predicate("i", has_student_id_col)
    if n == 3:
        bp = (login_id, student_id, student_id)
    else:
        bp = (login_id, student_id)

    sql = f"""
    SELECT COUNT(*) AS c
    FROM tbl_book_requests r
    WHERE r.student_id = %s
      AND (
        LOWER(TRIM(COALESCE(r.status, ''))) = 'pending'
        OR (
          LOWER(TRIM(COALESCE(r.status, ''))) = 'approved'
          AND NOT EXISTS (
            SELECT 1 FROM tbl_issue i
            WHERE i.book_id = r.book_id
              AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
              AND {b_pred}
          )
          AND NOT EXISTS (
            SELECT 1 FROM tbl_issue i
            WHERE i.book_id = r.book_id
              AND LOWER(TRIM(COALESCE(i.status, ''))) = 'returned'
              AND {b_pred}
              AND COALESCE(i.return_date, i.returned_date) IS NOT NULL
              AND DATE(COALESCE(i.return_date, i.returned_date)) >= DATE(COALESCE(r.approved_date, r.request_date))
          )
        )
      )
    """
    cur.execute(sql, (student_id,) + bp + bp)
    return int((cur.fetchone() or {}).get("c") or 0)


def _student_overdue_count(cur, login_id, student_id):
    """Overdue or issued-and-past-due, same borrower scope as _student_active_loan_count."""
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id_col = "student_id" in issue_cols
    cond = """(
        LOWER(TRIM(COALESCE(i.status, ''))) = 'overdue'
        OR (
            LOWER(TRIM(COALESCE(i.status, ''))) = 'issued'
            AND i.due_date IS NOT NULL AND DATE(i.due_date) < CURDATE()
        )
    )"""
    if student_id is not None:
        if has_student_id_col:
            cur.execute(
                f"""
                SELECT COUNT(*) AS c FROM tbl_issue i
                WHERE {cond}
                  AND (
                      i.user_id = %s OR i.user_id = %s
                      OR (i.student_id IS NOT NULL AND i.student_id = %s)
                  )
                """,
                (login_id, student_id, student_id),
            )
        else:
            cur.execute(
                f"""
                SELECT COUNT(*) AS c FROM tbl_issue i
                WHERE {cond}
                  AND (i.user_id = %s OR i.user_id = %s)
                """,
                (login_id, student_id),
            )
    else:
        cur.execute(
            f"SELECT COUNT(*) AS c FROM tbl_issue i WHERE {cond} AND i.user_id = %s",
            (login_id,),
        )
    row = cur.fetchone()
    return int((row or {}).get("c") or 0)


def _student_all_issues_count(cur, login_id, student_id):
    """Total issue rows for this borrower (any status)."""
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id_col = "student_id" in issue_cols
    if student_id is not None:
        if has_student_id_col:
            cur.execute(
                """
                SELECT COUNT(*) AS c FROM tbl_issue i
                WHERE i.user_id = %s OR i.user_id = %s
                   OR (i.student_id IS NOT NULL AND i.student_id = %s)
                """,
                (login_id, student_id, student_id),
            )
        else:
            cur.execute(
                "SELECT COUNT(*) AS c FROM tbl_issue i WHERE i.user_id = %s OR i.user_id = %s",
                (login_id, student_id),
            )
    else:
        cur.execute("SELECT COUNT(*) AS c FROM tbl_issue i WHERE i.user_id = %s", (login_id,))
    row = cur.fetchone()
    return int((row or {}).get("c") or 0)


def _resolve_student_table_id_from_issue_row(cur, issue_row):
    """Return tbl_students.student_id for tbl_book_requests updates."""
    if not issue_row:
        return None
    sid = issue_row.get("student_id")
    if sid is not None:
        try:
            return int(sid)
        except (TypeError, ValueError):
            pass
    uid = issue_row.get("user_id")
    if uid is None:
        return None
    try:
        uid_int = int(uid)
    except (TypeError, ValueError):
        return None
    cur.execute(
        "SELECT student_id FROM tbl_students WHERE log_id = %s OR student_id = %s LIMIT 1",
        (uid_int, uid_int),
    )
    r = cur.fetchone()
    if r and r.get("student_id") is not None:
        return int(r["student_id"])
    return uid_int


def _finalize_book_request_after_return(cur, student_table_id, book_id):
    """After return, close queue rows that still look open (Approved or staff-set Issued)."""
    if student_table_id is None or book_id is None:
        return
    try:
        cur.execute(
            """
            UPDATE tbl_book_requests
            SET status = 'Picked_up', picked_up_date = COALESCE(picked_up_date, NOW())
            WHERE student_id = %s AND book_id = %s
              AND LOWER(TRIM(COALESCE(status, ''))) IN ('approved', 'issued')
            """,
            (int(student_table_id), int(book_id)),
        )
    except Exception as ex:
        app.logger.warning("finalize book request on return: %s", ex)


def _reconcile_stale_approved_requests_after_return(cur, login_id, student_id):
    """
    Heal Approved rows that survived return (older data or return paths without finalize).
    Requires a returned issue for the same title/borrower after the request was made,
    and no active loan on that title.
    """
    if student_id is None:
        return
    cur.execute("SHOW COLUMNS FROM tbl_issue")
    issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
    has_student_id_col = "student_id" in issue_cols
    if has_student_id_col:
        borrower_i = (
            "(i.user_id = %s OR i.user_id = %s OR (i.student_id IS NOT NULL AND i.student_id = %s))"
        )
        borrower_ia = (
            "(ia.user_id = %s OR ia.user_id = %s OR (ia.student_id IS NOT NULL AND ia.student_id = %s))"
        )
        bp = (login_id, student_id, student_id)
    else:
        borrower_i = "(i.user_id = %s OR i.user_id = %s)"
        borrower_ia = "(ia.user_id = %s OR ia.user_id = %s)"
        bp = (login_id, student_id)
    try:
        cur.execute(
            f"""
            UPDATE tbl_book_requests r
            INNER JOIN tbl_issue i ON i.book_id = r.book_id
              AND LOWER(TRIM(COALESCE(i.status, ''))) = 'returned'
              AND {borrower_i}
              AND COALESCE(i.return_date, i.returned_date) IS NOT NULL
              AND DATE(COALESCE(i.return_date, i.returned_date)) >= DATE(COALESCE(r.approved_date, r.request_date))
            SET r.status = 'Picked_up',
                r.picked_up_date = COALESCE(r.picked_up_date, NOW())
            WHERE r.student_id = %s
              AND LOWER(TRIM(COALESCE(r.status, ''))) = 'approved'
              AND NOT EXISTS (
                SELECT 1 FROM tbl_issue ia
                WHERE ia.book_id = r.book_id
                  AND LOWER(TRIM(COALESCE(ia.status, ''))) IN ('issued', 'overdue')
                  AND {borrower_ia}
              )
            """,
            bp + (student_id,) + bp,
        )
    except Exception as ex:
        app.logger.warning("reconcile stale approved requests: %s", ex)


def _fine_per_day_from_cursor(cur):
    cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Fine Per Day'")
    p_row = cur.fetchone()
    rate = 20.0
    if p_row and p_row.get("policy_value") not in (None, ""):
        try:
            rate = float(str(p_row["policy_value"]).strip().split()[0])
        except (TypeError, ValueError):
            rate = 20.0
    return rate


def _days_past_due(due):
    if not due:
        return 0
    if isinstance(due, datetime):
        d = due.date()
    elif isinstance(due, date_cls):
        d = due
    else:
        return 0
    return max(0, (date_cls.today() - d).days)


def _normalize_isbn(isbn_raw):
    """Strip spaces and hyphens; uppercase for final X in ISBN-10."""
    import re

    s = re.sub(r"[\s\-]", "", str(isbn_raw or "").strip(), flags=re.IGNORECASE)
    return s.upper()


def _isbn_10_or_13_ok(isbn_norm):
    """True if normalized ISBN is valid ISBN-10 or ISBN-13 (digits + optional X as check digit)."""
    import re

    if not isbn_norm:
        return False
    return bool(re.match(r"^\d{9}[\dX]$|^\d{13}$", isbn_norm))


def _find_existing_book_id(cur, title, author, edition=None, publisher=None, isbn=None, strict=False):
    """
    Try to match an already existing book to avoid duplicate catalog rows.
    Priority: normalized ISBN match; then strict title+author+edition+publisher.
    If strict=False (e.g. vendor purchase), also match title+author and fuzzy title-only.
    """
    isbn_n = _normalize_isbn(isbn) if isbn else ""
    if isbn_n:
        cur.execute(
            """
            SELECT book_id FROM tbl_books
            WHERE REPLACE(REPLACE(UPPER(TRIM(COALESCE(isbn, ''))), '-', ''), ' ', '') = %s
            LIMIT 1
            """,
            (isbn_n,),
        )
        row = cur.fetchone()
        if row:
            return row["book_id"] if isinstance(row, dict) else row[0]

    cur.execute(
        """
        SELECT book_id
        FROM tbl_books
        WHERE LOWER(TRIM(COALESCE(title, ''))) = LOWER(TRIM(%s))
          AND LOWER(TRIM(COALESCE(author, ''))) = LOWER(TRIM(%s))
          AND LOWER(TRIM(COALESCE(edition, ''))) = LOWER(TRIM(%s))
          AND LOWER(TRIM(COALESCE(publisher, ''))) = LOWER(TRIM(%s))
        LIMIT 1
        """,
        (title or "", author or "", edition or "", publisher or ""),
    )
    row = cur.fetchone()
    if row:
        return row["book_id"] if isinstance(row, dict) else row[0]

    if strict:
        return None

    cur.execute(
        """
        SELECT book_id
        FROM tbl_books
        WHERE LOWER(TRIM(COALESCE(title, ''))) = LOWER(TRIM(%s))
          AND LOWER(TRIM(COALESCE(author, ''))) = LOWER(TRIM(%s))
        LIMIT 1
        """,
        (title or "", author or ""),
    )
    row = cur.fetchone()
    if row:
        return row["book_id"] if isinstance(row, dict) else row[0]

    import re

    def _norm(v):
        return re.sub(r"\s+", " ", str(v or "").strip()).lower()

    target = _norm(title)
    if not target:
        return None
    cur.execute("SELECT book_id, title FROM tbl_books")
    for row in cur.fetchall():
        bid = row["book_id"] if isinstance(row, dict) else row[0]
        t = row["title"] if isinstance(row, dict) else row[1]
        if _norm(t) == target:
            return bid
    return None


def _admin_ejournal_staff_id(cur):
    """
    tbl_ejournal.staff_id is required. Prefer staff linked to X-Login-Id; else lowest staff_id
    so pure admin logins (no tbl_staff row) can still add e-journals when staff exist.
    """
    login_hdr = request.headers.get("X-Login-Id")
    try:
        lid = int(login_hdr) if login_hdr else None
    except (TypeError, ValueError):
        lid = None
    if lid:
        cur.execute("SELECT staff_id FROM tbl_staff WHERE log_id = %s", (lid,))
        row = cur.fetchone()
        if row:
            return row["staff_id"] if isinstance(row, dict) else row[0]
    cur.execute("SELECT staff_id FROM tbl_staff ORDER BY staff_id ASC LIMIT 1")
    row = cur.fetchone()
    if row:
        return row["staff_id"] if isinstance(row, dict) else row[0]
    return None


def internal_calculate_fine(issue_id, cur):
    """Late return fine: days_late * rate (default ₹10/day per policy or 10 if unset)."""
    cur.execute("SELECT due_date, status FROM tbl_issue WHERE issue_id = %s", (issue_id,))
    issue = cur.fetchone()
    if not issue or issue['status'] == 'Returned':
        return 0, False

    cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Fine Per Day'")
    p_row = cur.fetchone()
    fine_per_day = 20.0
    if p_row and p_row.get('policy_value') not in (None, ''):
        try:
            fine_per_day = float(str(p_row['policy_value']).strip().split()[0])
        except (TypeError, ValueError):
            fine_per_day = 20.0

    due_raw = issue['due_date']
    if isinstance(due_raw, datetime):
        due_date = due_raw.date()
    elif isinstance(due_raw, date_cls):
        due_date = due_raw
    else:
        try:
            due_date = datetime.strptime(str(due_raw)[:10], "%Y-%m-%d").date() if due_raw else None
        except Exception:
            due_date = None
    return_date = date_cls.today()
    fine_amount = 0
    if due_date and return_date > due_date:
        days_overdue = (return_date - due_date).days
        fine_amount = days_overdue * fine_per_day
    return fine_amount, True


def _insert_fine_unpaid(cur, issue_id, return_id, amount):
    """Insert unpaid fine; include issue_id when column exists."""
    if amount is None or float(amount) <= 0:
        return
    try:
        cur.execute(
            "INSERT INTO tbl_fine (issue_id, return_id, amount, status) VALUES (%s, %s, %s, 'Unpaid')",
            (issue_id, return_id, float(amount)),
        )
    except Exception:
        cur.execute(
            "INSERT INTO tbl_fine (return_id, amount, status) VALUES (%s, %s, 'Unpaid')",
            (return_id, float(amount)),
        )
    _clear_fine_reminder_snooze_for_issue(cur, issue_id)


def _upsert_tbl_tokens(cur, request_id, token_value, expiry_date):
    """Store pickup token for validation/expiry (tbl_tokens)."""
    try:
        cur.execute(
            """
            INSERT INTO tbl_tokens (request_id, token_value, expiry_date, status)
            VALUES (%s, %s, %s, 'Active')
            ON DUPLICATE KEY UPDATE
                token_value = VALUES(token_value),
                expiry_date = VALUES(expiry_date),
                status = 'Active'
            """,
            (request_id, token_value, expiry_date),
        )
    except Exception as e:
        app.logger.warning("tbl_tokens upsert skipped: %s", e)

@app.route("/")
def home():
    return jsonify({"message": "Study Material LMS Backend Running"})

@app.route("/categories", methods=["GET"])
def get_categories():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM tbl_category")
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify(data)

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = data.get("email")
    password = data.get("password")
    if (
        email is None
        or password is None
        or str(email).strip() == ""
        or str(password).strip() == ""
    ):
        return jsonify({"message": "Email and password are required"}), 400
    print(f"DEBUG: Login attempt for {email}")
    
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM login WHERE email=%s", (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    if not user:
        return jsonify({"message": "Invalid email"}), 401
    
    # Only enforce college email domain for students
    if user.get("role") == "student" and not email.endswith("@rajagiricollege.edu.in"):
        return jsonify({"message": "Only @rajagiricollege.edu.in email addresses are allowed for students."}), 403

    if user.get("active", 1) == 0:
        return jsonify({"message": "Account deactivated"}), 403
    try:
        if not check_password_hash(user["password"], password):
            # Fallback for plain text passwords
            if user["password"] != password:
                return jsonify({"message": "Invalid password"}), 401
    except Exception as e:
        # If it's not a hash, try plain comparison
        if user["password"] != password:
             return jsonify({"message": "Invalid password"}), 401

    return jsonify({
        "message": "Login successful",
        "login_id": user["login_id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"] or "student"
    }), 200

@app.route("/staff/dashboard-stats", methods=["GET"])
@require_staff
def staff_dashboard_stats():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    out = {}
    try:
        # Books issued today
        cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE DATE(issue_date) = CURDATE()")
        out["booksIssuedToday"] = cur.fetchone()["c"]
        
        # Returns due today
        cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE DATE(due_date) = CURDATE() AND status != 'Returned'")
        out["returnsDueToday"] = cur.fetchone()["c"]
        
        # New students registered (all time, shown as member count)
        cur.execute("SELECT COUNT(*) as c FROM tbl_students")
        out["newStudents"] = cur.fetchone()["c"]
        
        # Total active issues
        cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued', 'Overdue')")
        out["activeIssues"] = cur.fetchone()["c"]
        
        # Pending requests
        cur.execute("SELECT COUNT(*) as c FROM tbl_book_requests WHERE status = 'Pending'")
        out["pendingRequests"] = cur.fetchone()["c"]

        # Total Book Titles (from tbl_books - the main catalog)
        cur.execute("SELECT COUNT(*) as c FROM tbl_books")
        out["totalBooks"] = cur.fetchone()["c"]
        
        # Total Physical Copies (sum of all stock across all titles)
        cur.execute("SELECT COALESCE(SUM(total_stock), 0) as c FROM tbl_books")
        out["totalCopies"] = int(cur.fetchone()["c"])

        # Total E-Journals
        cur.execute("SELECT COUNT(*) as c FROM tbl_ejournal")
        out["totalEjournals"] = cur.fetchone()["c"]
        
        # Overdue books count
        cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued','Overdue') AND due_date < NOW()")
        out["overdueCount"] = cur.fetchone()["c"]
        
        # Total unpaid fines
        cur.execute("SELECT COALESCE(SUM(amount), 0) as s FROM tbl_fine WHERE status = 'Unpaid'")
        out["totalUnpaidFines"] = float(cur.fetchone()["s"])

        try:
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_items WHERE status = 'Available'")
            out["available_books"] = int(cur.fetchone()["c"])
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_items WHERE status = 'Issued'")
            out["issued_books"] = int(cur.fetchone()["c"])
        except Exception:
            out["available_books"] = out.get("totalCopies", 0) - out.get("activeIssues", 0)
            out["issued_books"] = out.get("activeIssues", 0)

        out["total_books"] = out.get("totalBooks", 0)
        out["overdue_books"] = out.get("overdueCount", 0)
        out["unpaid_fines"] = out.get("totalUnpaidFines", 0)

        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/books", methods=["GET"])
def get_books():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        try:
            q = (request.args.get("q") or request.args.get("title") or "").strip()
            cat_id = request.args.get("cat_id")
            subcat_id = request.args.get("subcat_id")
            sort = (request.args.get("sort") or "id_desc").lower()

            base_from = """
                FROM tbl_books b
                LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            """
            avail_expr = (
                "(b.total_stock - (SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = b.book_id AND bi.status = 'Issued'))"
            )
            avail_book_nos = (
                "(SELECT GROUP_CONCAT(bi2.book_no ORDER BY bi2.book_no SEPARATOR ',') "
                "FROM tbl_book_items bi2 "
                "WHERE bi2.book_id = b.book_id AND bi2.status = 'Available')"
            )
            select_sql = f"""
                SELECT b.book_id, b.title, b.title as book_name, b.author, b.publisher, b.isbn, b.edition, b.price,
                       b.total_stock, b.description, b.book_image,
                       s.subcat_id, c.cat_id,
                       s.subcat_name, c.cat_name,
                       COALESCE(s.shelf_row, 'A') as shelf_row,
                       COALESCE(s.shelf_column, '101') as shelf_column,
                       {avail_expr} as available_copies,
                       {avail_book_nos} as available_book_nos
                {base_from}
            """
            where_clauses = []
            params = []
            if q:
                where_clauses.append("(b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s)")
                like = f"%{q}%"
                params.extend([like, like, like])
            if cat_id:
                try:
                    where_clauses.append("c.cat_id = %s")
                    params.append(int(cat_id))
                except (TypeError, ValueError):
                    pass
            if subcat_id:
                try:
                    where_clauses.append("s.subcat_id = %s")
                    params.append(int(subcat_id))
                except (TypeError, ValueError):
                    pass
            where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            order_sql = " ORDER BY b.book_id DESC"
            if sort == "availability" or sort == "available":
                order_sql = f" ORDER BY {avail_expr} DESC, b.title ASC"
            elif sort == "title":
                order_sql = " ORDER BY b.title ASC"

            cursor.execute(select_sql + where_sql + order_sql, tuple(params))
            data = cursor.fetchall()
            return jsonify(data)
        except Exception as err:
            # Detailed error logging
            app.logger.exception("Error in get_books: %s", err)
            try:
                # Simpler fallback - just get available columns from tbl_books
                cursor.execute("""
                    SELECT b.book_id, b.title, b.author, b.publisher, b.isbn, b.edition, b.price,
                           b.total_stock, b.description, b.book_image,
                           s.subcat_id, c.cat_id, s.subcat_name, c.cat_name,
                           (b.total_stock - (SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = b.book_id AND bi.status = 'Issued')) AS available_copies,
                           (SELECT GROUP_CONCAT(bi2.book_no ORDER BY bi2.book_no SEPARATOR ',')
                            FROM tbl_book_items bi2
                            WHERE bi2.book_id = b.book_id AND bi2.status = 'Available') AS available_book_nos
                    FROM tbl_books b
                    LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                    LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                    ORDER BY b.book_id DESC
                """)
                data = cursor.fetchall()
                return jsonify(data)
            except Exception as fallback_err:
                app.logger.exception("Fallback query also failed: %s", fallback_err)
                return jsonify([]), 500
        finally:
            cursor.close()
            conn.close()
    except Exception as e:
        app.logger.exception("Error in get_books outer: %s", e)
        return jsonify({"error": str(e)}), 500

@app.route("/borrow", methods=["POST"])
def borrow_book():
    """Student self-borrow: uses tbl_books + tbl_book_items (tbl_book is legacy and unused)."""
    data = request.get_json(silent=True) or {}
    book_id = data.get("book_id")
    login_id = data.get("user_id")
    try:
        book_id = int(book_id)
        login_id = int(login_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Missing or invalid book_id or user_id"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT role FROM login WHERE login_id = %s", (login_id,))
        login_row = cur.fetchone()
        if not login_row:
            return jsonify({"message": "User not found"}), 404
        if (login_row.get("role") or "").lower() != "student":
            return jsonify({"message": "Only student accounts can borrow books here."}), 403

        cur.execute("SELECT total_stock FROM tbl_books WHERE book_id = %s", (book_id,))
        book = cur.fetchone()
        if not book:
            return jsonify({"message": "Book not found"}), 404
        if (book.get("total_stock") or 0) <= 0:
            return jsonify({"message": "Book out of stock"}), 400

        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
        p_row = cur.fetchone()
        loan_days = int(p_row["policy_value"]) if p_row and p_row.get("policy_value") else 14

        cur.execute("SELECT policy_type, policy_value FROM tbl_policy")
        policies = {
            (row["policy_type"] or "").lower().replace(" ", "_"): row["policy_value"]
            for row in cur.fetchall()
        }
        try:
            borrow_limit = int(str(policies.get("borrow_limit") or "3").strip().split()[0])
        except (TypeError, ValueError, IndexError):
            borrow_limit = 3

        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        stu = cur.fetchone()
        student_pk = stu["student_id"] if stu else None

        scope_where, scope_params = _student_scope_bind(login_id, cur)
        issue_scope = scope_where.replace("i.", "")
        cur.execute(
            f"""
            SELECT COUNT(*) AS c FROM tbl_issue
            WHERE status IN ('Issued', 'Overdue') AND ({issue_scope})
            """,
            scope_params,
        )
        active_count = int(cur.fetchone()["c"] or 0)
        if active_count >= borrow_limit:
            return jsonify(
                {
                    "message": f"You have reached the borrow limit ({borrow_limit} active books).",
                    "active_count": active_count,
                }
            ), 400

        cur.execute(
            """
            SELECT item_id, book_no FROM tbl_book_items
            WHERE book_id = %s AND status = 'Available' LIMIT 1
            """,
            (book_id,),
        )
        item = cur.fetchone()
        item_id = item["item_id"] if item else None
        book_no = item.get("book_no") if item else None
        if not item_id:
            return jsonify({"message": "No available copy to issue"}), 400

        issue_date = datetime.now()
        due_date = issue_date + timedelta(days=loan_days)

        cur.execute(
            """
            INSERT INTO tbl_issue (user_id, book_id, item_id, book_no, issue_date, due_date, status, student_id)
            VALUES (%s, %s, %s, %s, %s, %s, 'Issued', %s)
            """,
            (login_id, book_id, item_id, book_no, issue_date.date(), due_date.date(), student_pk),
        )
        _flag_issue_issued_notify_pending(cur, cur.lastrowid)

        cur.execute("UPDATE tbl_books SET total_stock = total_stock - 1 WHERE book_id = %s", (book_id,))
        cur.execute("UPDATE tbl_book_items SET status = 'Issued' WHERE item_id = %s", (item_id,))

        conn.commit()
        return jsonify(
            {
                "message": "Book issued successfully",
                "due_date": due_date.strftime("%Y-%m-%d"),
                "book_no": book_no,
            }
        ), 201
    except Exception as e:
        conn.rollback()
        app.logger.exception("borrow_book: %s", e)
        return jsonify({"message": "Could not complete borrow", "error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/my-books", methods=["GET"])
def my_books():
    try:
        user_id = request.args.get("user_id") or request.args.get("id")
        if not user_id:
            return jsonify({"message": "User ID required"}), 400
        try:
            login_id = int(user_id)
        except (TypeError, ValueError):
            return jsonify({"message": "Invalid user id"}), 400

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        sc_where, sc_params = _student_scope_bind(login_id, cursor)
        cursor.execute(
            f"""
            SELECT
                i.issue_id,
                COALESCE(b.title, 'Unknown Book') AS book_name,
                COALESCE(b.author, 'Unknown') AS author,
                i.issue_date,
                i.due_date,
                i.return_date,
                COALESCE(i.status, 'Issued') AS status,
                COALESCE(i.fine_amount, 0) AS fine_amount,
                COALESCE(i.book_no, bi.book_no) AS book_no
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            WHERE {sc_where}
            ORDER BY i.issue_date DESC
            """,
            sc_params,
        )

        result = cursor.fetchall()

        cursor.close()
        conn.close()

        return jsonify(result)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


def ensure_tbl_email_otp():
    """Create OTP storage table for student email verification (if missing)."""
    global _email_otp_migrated
    if _email_otp_migrated:
        return

    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tbl_email_otp (
                otp_id INT AUTO_INCREMENT PRIMARY KEY,
                email VARCHAR(255) NOT NULL,
                otp_code VARCHAR(10) NOT NULL,
                expires_at DATETIME NOT NULL,
                purpose VARCHAR(50) NOT NULL DEFAULT 'student_registration',
                consumed TINYINT(1) NOT NULL DEFAULT 0,
                verified_at DATETIME NULL,
                registration_token VARCHAR(255) NULL,
                used_for_registration TINYINT(1) NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL DEFAULT NOW()
            )
            """
        )
        conn.commit()
    except Exception as ex:
        app.logger.warning("tbl_email_otp ensure skipped: %s", ex)
    finally:
        _email_otp_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tbl_students_department():
    """Add tbl_students.department column if missing."""
    global _students_department_migrated
    if _students_department_migrated:
        return

    conn = None
    cur = None
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SHOW COLUMNS FROM tbl_students")
        cols = {row[0] for row in cur.fetchall()}
        if "department" not in cols:
            cur.execute(
                """
                ALTER TABLE tbl_students
                ADD COLUMN department VARCHAR(255) NOT NULL DEFAULT ''
                """
            )
            conn.commit()
    except Exception as ex:
        app.logger.warning("tbl_students.department ensure skipped: %s", ex)
    finally:
        _students_department_migrated = True
        if cur:
            try:
                cur.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def send_otp_email(to_email: str, otp: str) -> tuple[bool, dict]:
    """
    Send OTP email using SendGrid.

    Notes:
    - Requires env var: SENDGRID_API_KEY
    - Uses a verified sender email. Set via env var `SENDGRID_VERIFIED_SENDER_EMAIL`
      (or replace the default string below manually).
    """
    def _get_env(name: str) -> str:
        v = (os.getenv(name) or "").strip()
        if v:
            return v
        # Flask debug reloader sometimes runs with a child process missing env vars.
        # On Windows, also check HKCU user environment variables.
        try:
            import sys
            if sys.platform != "win32":
                return ""
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as k:
                val, _ = winreg.QueryValueEx(k, name)
                return (val or "").strip()
        except Exception:
            return ""

    api_key = _get_env("SENDGRID_API_KEY")
    if not api_key:
        print("SendGrid error: SENDGRID_API_KEY is missing.")
        return False, {"sendgrid_error": "SENDGRID_API_KEY is missing"}

    # Replace default sender manually if needed; ideally set env var instead.
    sender_email = _get_env("SENDGRID_VERIFIED_SENDER_EMAIL")
    if not sender_email:
        sender_email = "REPLACE_WITH_VERIFIED_SENDER_EMAIL"
    if not sender_email or sender_email.startswith("REPLACE_"):
        print("SendGrid error: set SENDGRID_VERIFIED_SENDER_EMAIL to a verified sender email.")
        return False, {"sendgrid_error": "SENDGRID_VERIFIED_SENDER_EMAIL is not set to a verified sender"}

    html_content = f"""
        <div style="font-family:Arial,sans-serif;">
            <h2 style="margin-bottom:10px;">OTP Verification</h2>
            <p style="margin:0 0 14px 0;">Your OTP for registration is:</p>
            <div style="display:inline-block;font-size:28px;font-weight:800;letter-spacing:6px;padding:14px 22px;background:#f0f7ff;border-radius:10px;border:1px solid #cfe3ff;color:#0b3d91;">
                {otp}
            </div>
            <p style="margin:14px 0 0 0;color:#666;">This OTP will expire in 10 minutes.</p>
        </div>
    """

    try:
        plain_text_content = (
            f"Your OTP for registration is: {otp}\n"
            f"This OTP will expire in 10 minutes."
        )
        message = Mail(
            from_email=sender_email,
            to_emails=to_email,
            subject="OTP Verification",
            plain_text_content=plain_text_content,
            html_content=html_content,
        )
        sg = SendGridAPIClient(api_key)
        response = sg.send(message)
        status = getattr(response, "status_code", None)
        headers = getattr(response, "headers", None) or {}
        body = getattr(response, "body", None)
        body_str = ""
        if body is not None:
            body_str = (
                body.decode("utf-8", errors="replace")
                if isinstance(body, (bytes, bytearray))
                else str(body)
            )

        # SendGrid returns 202 on accepted send. This does not guarantee inbox delivery,
        # but it confirms API call + message acceptance.
        msg_id = headers.get("X-Message-Id") or headers.get("x-message-id") or ""
        print(f"SendGrid response: status={status} message_id={msg_id} body={body_str}")

        # Sometimes SendGrid can return an "accepted" status while the body contains an error
        # (for example, recipient suppressed / sandbox / invalid settings). Parse if possible.
        sendgrid_errors = None
        try:
            parsed = json.loads(body_str) if body_str and body_str.strip().startswith("{") else None
            if isinstance(parsed, dict):
                sendgrid_errors = parsed.get("errors")
        except Exception:
            sendgrid_errors = None

        ok_status = status in (200, 202)
        ok = bool(ok_status and not sendgrid_errors)
        meta = {
            "sendgrid_status": status,
            "sendgrid_message_id": msg_id,
            "sendgrid_body": body_str,
            "sendgrid_errors": sendgrid_errors,
        }

        if not ok:
            print(f"SendGrid send considered failed: ok_status={ok_status} errors={sendgrid_errors}")
        return ok, meta
    except Exception as ex:
        print("SendGrid send failed:", str(ex))
        return False, {"sendgrid_exception": str(ex)}


@app.route("/student/send-email-otp", methods=["POST"])
def student_send_email_otp():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()
    if not email:
        return jsonify({"message": "Email is required"}), 400

    email_norm = email.lower()
    if not email_norm.endswith("@rajagiricollege.edu.in"):
        return jsonify({"message": "Only @rajagiricollege.edu.in email addresses are allowed."}), 403

    ensure_tbl_email_otp()

    conn = get_db()
    cur = conn.cursor()
    try:
        otp_code = f"{secrets.randbelow(1000000):06d}"
        expires_at = datetime.now() + timedelta(minutes=10)
        cur.execute(
            """
            INSERT INTO tbl_email_otp (email, otp_code, expires_at, purpose)
            VALUES (%s, %s, %s, 'student_registration')
            """,
            (email_norm, otp_code, expires_at),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    ok, meta = send_otp_email(email_norm, otp_code)
    if ok:
        return jsonify({
            "message": "OTP sent to your email. Please enter it to complete registration.",
            "sendgrid_message_id": meta.get("sendgrid_message_id"),
            "sendgrid_status": meta.get("sendgrid_status"),
        }), 200

    # Fallback for testing: log OTP to console, but do NOT expose it in API response.
    print(f"[OTP DEBUG] email={email_norm} otp={otp_code} meta={meta}")
    # Note: we intentionally do not include otp_code in the response (security).
    user_hint = "Please check your email/spam folder. If it still doesn't arrive, verify SendGrid configuration."
    if meta.get("sendgrid_errors"):
        user_hint = f"SendGrid error: {meta['sendgrid_errors']}. " + user_hint
    return jsonify({"message": "Could not deliver OTP email. " + user_hint}), 500


@app.route("/student/verify-email-otp", methods=["POST"])
def student_verify_email_otp():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip()
    otp = (data.get("otp") or "").strip()

    if not email or not otp:
        return jsonify({"message": "Email and OTP are required"}), 400

    email_norm = email.lower()
    if not email_norm.endswith("@rajagiricollege.edu.in"):
        return jsonify({"message": "Only @rajagiricollege.edu.in email addresses are allowed."}), 403

    ensure_tbl_email_otp()

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT otp_id, otp_code, expires_at, consumed
            FROM tbl_email_otp
            WHERE LOWER(TRIM(email)) = %s
              AND LOWER(TRIM(purpose)) = 'student_registration'
              AND consumed = 0
            ORDER BY otp_id DESC
            LIMIT 1
            """,
            (email_norm,),
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"message": "No active OTP found. Please request a new OTP."}), 400

        # expiry check
        if row.get("expires_at") is not None and datetime.now() > row["expires_at"]:
            return jsonify({"message": "OTP expired. Please request a new OTP."}), 400

        if str(row.get("otp_code") or "").strip() != otp:
            return jsonify({"message": "Invalid OTP. Please try again."}), 400

        registration_token = secrets.token_urlsafe(32)
        cur.execute(
            """
            UPDATE tbl_email_otp
            SET consumed = 1,
                verified_at = NOW(),
                registration_token = %s
            WHERE otp_id = %s
            """,
            (registration_token, row["otp_id"]),
        )
        conn.commit()

        return jsonify({"message": "Email verified successfully.", "token": registration_token}), 200
    except Exception as ex:
        app.logger.exception("Email OTP verify error: %s", ex)
        conn.rollback()
        return jsonify({"message": "OTP verification failed.", "error": str(ex)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/register", methods=["POST"])
def register():
    # request.json is None if body missing / not JSON — would crash on data.get
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    fname = data.get("fname")
    lname = data.get("lname")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role", "student")
    admission_no = data.get("admission_no") if role == "student" else None
    phone = data.get("phone", "") if role == "student" else ""
    course = data.get("course", "") if role == "student" else ""
    admission_year = data.get("admission_year", "") if role == "student" else ""
    department = data.get("department", "") if role == "student" else ""

    # Use fname and lname if provided, otherwise fall back to splitting name
    if fname and lname:
        full_name = f"{fname} {lname}".strip()
    elif name:
        full_name = name
        name_parts = name.split(" ", 1)
        fname = name_parts[0]
        lname = name_parts[1] if len(name_parts) > 1 else ""
    else:
        return jsonify({"message": "Name is required"}), 400

    if not all([full_name, email, password]):
        return jsonify({"message": "Missing fields"}), 400
        
    if role == "student" and (not admission_no or not str(admission_no).strip()):
        return jsonify({"message": "Admission number is required"}), 400
    
    if role == "student" and (not phone or not str(phone).strip()):
        return jsonify({"message": "Phone number is required"}), 400
    
    if role == "student" and (not course or not str(course).strip()):
        return jsonify({"message": "Course is required"}), 400
    
    if role == "student" and (not admission_year or not str(admission_year).strip()):
        return jsonify({"message": "Admission year is required"}), 400

    if role == "student" and (not department or not str(department).strip()):
        return jsonify({"message": "Department is required"}), 400
    
    # Validate email domain - only @rajagiricollege.edu.in allowed
    if not email.endswith("@rajagiricollege.edu.in"):
        return jsonify({"message": "Only @rajagiricollege.edu.in email addresses are allowed."}), 403

    email_norm = str(email).strip().lower()
    email_otp_token = data.get("email_otp_token") or data.get("otp_token") or data.get("emailOtpToken")
    
    hashed_password = generate_password_hash(password)
    conn = None
    cursor = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        otp_id_to_consume = None
        cursor.execute("SELECT * FROM login WHERE email=%s", (email,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({"message": "Email already registered"}), 409

        if role == "student":
            ensure_tbl_email_otp()
            if not email_otp_token or str(email_otp_token).strip() == "":
                cursor.close()
                conn.close()
                return jsonify({"message": "Email verification required. Please verify OTP before registering."}), 403

            cursor.execute(
                """
                SELECT otp_id
                FROM tbl_email_otp
                WHERE registration_token = %s
                  AND LOWER(TRIM(email)) = %s
                  AND used_for_registration = 0
                  AND LOWER(TRIM(purpose)) = 'student_registration'
                  AND verified_at IS NOT NULL
                  AND expires_at >= NOW()
                LIMIT 1
                """,
                (str(email_otp_token).strip(), email_norm),
            )
            otp_row = cursor.fetchone()
            if not otp_row:
                cursor.close()
                conn.close()
                return jsonify({"message": "Invalid or expired OTP token. Please request a new OTP."}), 403
            otp_id_to_consume = otp_row[0]

        student_id_col = "roll_number"
        if role == "student":
            cursor.execute("SHOW COLUMNS FROM tbl_students")
            col_names = {row[0] for row in cursor.fetchall()}
            if "roll_number" in col_names:
                student_id_col = "roll_number"
            elif "admission_no" in col_names:
                student_id_col = "admission_no"
            cursor.execute(
                f"SELECT student_id FROM tbl_students WHERE {student_id_col}=%s",
                (admission_no,),
            )
            if cursor.fetchone():
                cursor.close()
                conn.close()
                return jsonify({"message": "Admission number already registered"}), 409

        cursor.execute(
            "INSERT INTO login (name, email, password, role) VALUES (%s, %s, %s, %s)",
            (full_name, email, hashed_password, role)
        )
        login_id = cursor.lastrowid

        if role == "student":
            ensure_tbl_students_department()
            cursor.execute(
                f"""INSERT INTO tbl_students (fname, lname, phone, email, {student_id_col}, course, admission_year, log_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (fname, lname, phone, email, admission_no, course, admission_year, login_id),
            )

            # Insert department if the column exists (older schemas may differ).
            try:
                cursor.execute("SHOW COLUMNS FROM tbl_students")
                cols_now = {r[0] for r in cursor.fetchall()}
                if "department" in cols_now:
                    cursor.execute(
                        f"UPDATE tbl_students SET department = %s WHERE {student_id_col} = %s AND log_id = %s",
                        (str(department).strip(), admission_no, login_id),
                    )
            except Exception:
                pass

        if role == "student" and otp_id_to_consume is not None:
            cursor.execute(
                "UPDATE tbl_email_otp SET used_for_registration = 1 WHERE otp_id = %s",
                (otp_id_to_consume,),
            )

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"message": f"User registered successfully as {role}"}), 201
    except mysql.connector.Error as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass
        return jsonify({"message": "Registration failed", "error": str(err)}), 500
    except Exception as err:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if conn:
            try:
                conn.close()
            except Exception:
                pass
        return jsonify({"message": "Registration failed", "error": str(err)}), 500

# ---------- ADMIN ROUTES ----------
def admin_headers():
    return {"X-Login-Id": request.headers.get("X-Login-Id") or (request.json or request.args or {}).get("login_id")}

@app.route("/admin/dashboard-stats", methods=["GET"])
@require_admin
def admin_dashboard_stats():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    out = {}
    try:
        # Use tbl_book_items for total physical copies
        cur.execute("SELECT COUNT(*) as c FROM tbl_book_items")
        out["total_books"] = cur.fetchone()["c"]
    except Exception as e:
        print(f"Error getting total books: {e}")
        out["total_books"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_students")
        out["total_students"] = cur.fetchone()["c"]
    except Exception:
        out["total_students"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_staff")
        out["total_staff"] = cur.fetchone()["c"]
    except Exception:
        out["total_staff"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued','Overdue')")
        out["books_issued"] = cur.fetchone()["c"]
    except Exception:
        out["books_issued"] = 0
    try:
        cur.execute("SELECT COALESCE(SUM(amount),0) as s FROM tbl_fine WHERE status = 'Paid'")
        out["total_fine_collected"] = float(cur.fetchone()["s"] or 0)
    except Exception:
        out["total_fine_collected"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_ejournal")
        out["total_ejournals"] = cur.fetchone()["c"]
    except Exception:
        out["total_ejournals"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_book_requests WHERE status = 'Pending'")
        out["pending_requests"] = cur.fetchone()["c"]
    except Exception:
        out["pending_requests"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_vendor")
        out["total_vendors"] = cur.fetchone()["c"]
    except Exception:
        out["total_vendors"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_category")
        out["total_categories"] = cur.fetchone()["c"]
    except Exception:
        out["total_categories"] = 0
    try:
        cur.execute("SELECT COUNT(*) as c FROM tbl_subject")
        out["total_subjects"] = cur.fetchone()["c"]
    except Exception:
        out["total_subjects"] = 0
    cur.close()
    conn.close()
    return jsonify(out)

@app.route("/admin/users", methods=["GET"])
@require_staff
def admin_users():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    students = []
    staff = []
    try:
        cur.execute("SHOW COLUMNS FROM tbl_students")
        stu_cols = {str(r.get("Field") or r.get("field") or "").lower() for r in cur.fetchall()}
        dept_fallback = """
            (
                SELECT d.dept_name
                FROM tbl_programme p
                JOIN tbl_department d ON d.department_id = p.department_id
                WHERE LOWER(TRIM(p.programme_name)) = LOWER(TRIM(COALESCE(s.course, '')))
                ORDER BY d.dept_name ASC
                LIMIT 1
            )
        """
        dept_select = (
            f"COALESCE(NULLIF(TRIM(s.department), ''), {dept_fallback}, '') AS department"
            if "department" in stu_cols
            else f"COALESCE({dept_fallback}, '') AS department"
        )

        cur.execute(f"""
            SELECT
                s.student_id, s.fname, s.lname, s.email, s.phone, s.roll_number,
                COALESCE(NULLIF(TRIM(s.course), ''), '') AS course, s.admission_year,
                {dept_select},
                s.log_id,
                l.name as login_name, l.role, COALESCE(l.active, 1) as active
            FROM tbl_students s
            JOIN login l ON s.log_id = l.login_id
        """)
        students = cur.fetchall()
    except Exception:
        pass
    try:
        cur.execute("""
            SELECT st.staff_id, st.fname, st.lname, st.email, st.phone, st.designation, st.hire_date, st.log_id,
                   l.name as login_name, l.role, COALESCE(l.active, 1) as active
            FROM tbl_staff st
            LEFT JOIN login l ON st.log_id = l.login_id
        """)
        staff = cur.fetchall()
    except Exception:
        pass
    cur.close()
    conn.close()
    return jsonify({"students": students, "staff": staff})

@app.route("/admin/staff", methods=["POST"])
@require_admin
def admin_add_staff():
    data = request.json or {}
    fname = (data.get("fname") or "").strip()
    lname = (data.get("lname") or "").strip()
    email = (data.get("email") or "").strip()
    password = data.get("password")
    password = "" if password is None else str(password)
    designation = (data.get("designation") or "").strip()
    hire_date = (data.get("hire_date") or "").strip()
    phone_digits = _normalize_staff_phone(data.get("phone"))

    if not fname or not lname:
        return jsonify({"message": "First name and last name are required."}), 400
    if not email:
        return jsonify({"message": "Email is required."}), 400
    if not password:
        return jsonify({"message": "Password is required."}), 400
    if len(password) < 8:
        return jsonify({"message": "Password must be at least 8 characters."}), 400
    if not designation:
        return jsonify({"message": "Designation is required."}), 400
    if not hire_date:
        return jsonify({"message": "Joining date is required."}), 400
    if len(phone_digits) < 10 or len(phone_digits) > 15:
        return jsonify({"message": "Phone must contain 10 to 15 digits."}), 400

    email_norm = email.lower()
    if not _staff_email_domain_ok(email):
        allowed = ", ".join(_staff_allowed_email_domains())
        return jsonify(
            {"message": f"Staff must use an official college email address (allowed domain(s): {allowed})."}
        ), 400

    conn = get_db()
    cur = conn.cursor()
    try:
        conn.autocommit = False
        cur.execute("SELECT login_id FROM login WHERE LOWER(TRIM(email)) = %s", (email_norm,))
        if cur.fetchone():
            conn.rollback()
            cur.close()
            conn.close()
            return jsonify({"message": "This email is already registered for a login account."}), 409
        cur.execute(
            "SELECT staff_id FROM tbl_staff WHERE LOWER(TRIM(COALESCE(email, ''))) = %s",
            (email_norm,),
        )
        if cur.fetchone():
            conn.rollback()
            cur.close()
            conn.close()
            return jsonify({"message": "A staff member with this email already exists."}), 409
        if _staff_phone_taken(cur, phone_digits):
            conn.rollback()
            cur.close()
            conn.close()
            return jsonify({"message": "This phone number is already registered to another staff member."}), 409

        from werkzeug.security import generate_password_hash

        hashed = generate_password_hash(password)
        display_name = f"{fname} {lname}".strip()
        cur.execute(
            "INSERT INTO login (name, email, password, role) VALUES (%s, %s, %s, 'staff')",
            (display_name, email_norm, hashed),
        )
        log_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO tbl_staff (fname, lname, email, phone, hire_date, designation, log_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (fname, lname, email_norm, phone_digits, hire_date, designation, log_id),
        )
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Staff added successfully"}), 201
    except mysql.connector.Error as e:
        conn.rollback()
        try:
            cur.close()
            conn.close()
        except Exception:
            pass
        err_msg = str(e)
        if getattr(e, "errno", None) == 1062:
            return jsonify({"message": "Duplicate entry: email or phone must be unique."}), 409
        app.logger.exception("admin_add_staff: %s", err_msg)
        return jsonify({"message": err_msg, "error": err_msg}), 500

@app.route("/admin/users/<int:login_id>/active", methods=["PATCH"])
@require_admin
def admin_toggle_active(login_id):
    data = request.json or {}
    active = data.get("active", 1)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE login SET active = %s WHERE login_id = %s", (1 if active else 0, login_id))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200


def _table_column_names_lower(cur, table_name):
    """Field names for SHOW COLUMNS (MySQL dict cursor)."""
    try:
        cur.execute(f"SHOW COLUMNS FROM {table_name}")
        out = set()
        for r in cur.fetchall() or []:
            if not r:
                continue
            fn = r.get("Field") or r.get("field")
            if not fn and isinstance(r, dict):
                fn = next(iter(r.values()), None)
            if fn:
                out.add(str(fn).lower())
        return out
    except mysql.connector.Error:
        return set()


def _admin_user_details_student_history(cur, login_id, sid):
    """Borrowing history; omit fine_amount if tbl_issue has no such column."""
    try:
        cols = _table_column_names_lower(cur, "tbl_issue")
        fine_sel = "i.fine_amount AS fine" if "fine_amount" in cols else "CAST(0 AS DECIMAL(10,2)) AS fine"
        cur.execute(
            f"""
            SELECT i.issue_id, i.issue_date, i.return_date, i.status, {fine_sel},
                   b.title, b.author,
                   COALESCE(i.book_no, bi.book_no) AS book_no
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            WHERE i.user_id = %s OR i.student_id = %s
            ORDER BY i.issue_date DESC
            """,
            (login_id, sid),
        )
        return _mysql_rows_json_safe(cur.fetchall())
    except Exception:
        app.logger.exception("_admin_user_details_student_history")
        return []


def _admin_user_details_student_fines(cur, login_id, sid):
    """
    Unpaid fines for a student. Schema varies: tbl_fine may have issue_id only,
    return_id only, or both (see _insert_fine_unpaid fallbacks).
    """
    fcols = _table_column_names_lower(cur, "tbl_fine")
    if not fcols:
        return []
    has_issue = "issue_id" in fcols
    has_return = "return_id" in fcols
    try:
        if has_issue:
            cur.execute(
                """
                SELECT f.fine_id, f.issue_id, f.amount, f.status,
                       COALESCE(b.title, '') AS title, 'Late Return' AS reason
                FROM tbl_fine f
                INNER JOIN tbl_issue i ON f.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        elif has_return:
            cur.execute(
                """
                SELECT f.fine_id, f.return_id, f.amount, f.status,
                       COALESCE(b.title, '') AS title, 'Late Return' AS reason
                FROM tbl_fine f
                INNER JOIN tbl_return r ON f.return_id = r.return_id
                INNER JOIN tbl_issue i ON r.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                  AND (i.user_id = %s OR i.student_id = %s)
                """,
                (login_id, sid),
            )
        else:
            return []
        return _mysql_rows_json_safe(cur.fetchall())
    except Exception:
        app.logger.exception("_admin_user_details_student_fines")
        return []


@app.route("/admin/users/<int:login_id>/details", methods=["GET"])
@require_staff
def admin_user_details(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT role FROM login WHERE login_id = %s", (login_id,))
        login = cur.fetchone()
        if not login:
            return jsonify({"error": "User not found."}), 404
        
        role = str(login.get("role") or "").strip().lower()
        data = {"role": role, "history": [], "requests": [], "fines": [], "issued": [], "returned": []}
        
        if role == "student":
            cur.execute("SELECT * FROM tbl_students WHERE log_id = %s", (login_id,))
            student = cur.fetchone()
            try:
                data["profile"] = _mysql_rows_json_safe([student])[0] if student else None
            except Exception:
                app.logger.exception("admin_user_details profile sanitize")
                data["profile"] = None
            if student:
                sid = student["student_id"]
                data["history"] = _admin_user_details_student_history(cur, login_id, sid)
                data["fines"] = _admin_user_details_student_fines(cur, login_id, sid)
                try:
                    cur.execute("""
                        SELECT req.request_id, req.request_date, req.status, b.title, b.author
                        FROM tbl_book_requests req
                        LEFT JOIN tbl_books b ON req.book_id = b.book_id
                        WHERE req.student_id = %s
                        ORDER BY req.request_date DESC
                    """, (sid,))
                    data["requests"] = _mysql_rows_json_safe(cur.fetchall())
                except Exception:
                    app.logger.exception("admin_user_details requests")
                    data["requests"] = []

        elif role == "staff":
            cur.execute("SELECT * FROM tbl_staff WHERE log_id = %s", (login_id,))
            staff = cur.fetchone()
            data["profile"] = _mysql_rows_json_safe([staff])[0] if staff else None
            if staff:
                stid = staff["staff_id"]
                # Books issued by this staff
                cur.execute("""
                    SELECT i.issue_id, i.issue_date, b.title, s.fname, s.lname, s.roll_number,
                           COALESCE(i.book_no, bi.book_no) AS book_no
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    LEFT JOIN tbl_students s ON i.user_id = s.log_id
                    WHERE i.staff_id = %s
                    ORDER BY i.issue_date DESC
                """, (stid,))
                data["issued"] = _mysql_rows_json_safe(cur.fetchall())
                data["returned"] = []

        return jsonify(data), 200
        
    except Exception as e:
        app.logger.exception("admin_user_details: %s", e)
        return jsonify({"error": "Internal server error"}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/admin/categories", methods=["GET", "POST"])
@require_staff
def admin_categories():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute("SELECT * FROM tbl_category")
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)
    data = request.get_json(silent=True) or {}
    cat_name = standardize_category_display(data.get("cat_name") or "")
    if not cat_name:
        return jsonify({"message": "Category name cannot be empty"}), 400

    cur.execute("SELECT cat_id, cat_name FROM tbl_category")
    for row in cur.fetchall():
        if normalize_category_key(row["cat_name"]) == normalize_category_key(cat_name):
            cur.close()
            conn.close()
            return jsonify({"message": "Category already exists (same name, ignoring case and spacing)."}), 400

    try:
        cur.execute("INSERT INTO tbl_category (cat_name) VALUES (%s)", (cat_name,))
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "Category already exists."}), 400
        raise
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Category added"}), 201

@app.route("/admin/categories/<int:cat_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_modify_category(cat_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        cat_name = standardize_category_display(data.get("cat_name") or "")
        if not cat_name:
            return jsonify({"message": "Name cannot be empty"}), 400

        # Rule: category names with child subjects must not be renamed.
        cur.execute("SELECT COUNT(*) as cnt FROM tbl_subcategory WHERE cat_id = %s", (cat_id,))
        sub_count = cur.fetchone()
        if sub_count and int(sub_count.get("cnt", 0)) > 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Cannot rename category while it has subjects. Remove/reassign subjects first."}), 400

        cur.execute("SELECT cat_id, cat_name FROM tbl_category WHERE cat_id != %s", (cat_id,))
        for row in cur.fetchall():
            if normalize_category_key(row["cat_name"]) == normalize_category_key(cat_name):
                cur.close()
                conn.close()
                return jsonify({"message": "A category with this name already exists."}), 400

        try:
            cur.execute("SELECT cat_name FROM tbl_category WHERE cat_id = %s", (cat_id,))
            existing = cur.fetchone()
            if not existing:
                cur.close()
                conn.close()
                return jsonify({"message": "Category not found"}), 404
            old_cat_name = existing.get("cat_name") or ""

            cur.execute("UPDATE tbl_category SET cat_name = %s WHERE cat_id = %s", (cat_name, cat_id))
            if normalize_category_key(old_cat_name) != normalize_category_key(cat_name):
                cur.execute("SELECT subcat_id, subcat_name FROM tbl_subcategory WHERE cat_id = %s", (cat_id,))
                rows = cur.fetchall()
                seen = {}
                updates = []
                for row in rows:
                    subcat_id = row["subcat_id"]
                    old_name = row["subcat_name"] or ""
                    new_name = standardize_subject_display(old_name, cat_name)
                    nk = normalize_subject_key(new_name)
                    if nk in seen and seen[nk] != subcat_id:
                        conn.rollback()
                        cur.close()
                        conn.close()
                        return jsonify({"message": "Cannot rename category because related subject names would collide."}), 400
                    seen[nk] = subcat_id
                    if new_name != old_name:
                        updates.append((new_name, subcat_id))
                for new_name, subcat_id in updates:
                    cur.execute("UPDATE tbl_subcategory SET subcat_name = %s WHERE subcat_id = %s", (new_name, subcat_id))
        except mysql.connector.Error as upd_err:
            if getattr(upd_err, "errno", None) == 1062:
                cur.close()
                conn.close()
                return jsonify({"message": "A category with this name already exists."}), 400
            raise
        conn.commit()
        msg = "Category updated"
    elif request.method == "DELETE":
        # Check if used by subcategories
        cur.execute("SELECT COUNT(*) as cnt FROM tbl_subcategory WHERE cat_id = %s", (cat_id,))
        count_data = cur.fetchone()
        if count_data and count_data['cnt'] > 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Operation Blocked: This category has associated subjects/taxonomies. Delete them first."}), 400
        
        cur.execute("DELETE FROM tbl_category WHERE cat_id = %s", (cat_id,))
        conn.commit()
        msg = "Category deleted"
    
    cur.close()
    conn.close()
    return jsonify({"message": msg}), 200


@app.route("/public/academic-years", methods=["GET"])
def public_academic_years():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT academic_year_id, label, year_value
        FROM tbl_academic_year
        WHERE is_active = 1
        ORDER BY year_value DESC
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.route("/public/departments", methods=["GET"])
def public_departments():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT department_id, dept_name FROM tbl_department ORDER BY dept_name ASC"
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.route("/public/programmes", methods=["GET"])
def public_programmes():
    did = request.args.get("department_id", type=int)
    if not did:
        return jsonify({"message": "department_id is required"}), 400
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT programme_id, department_id, programme_name
        FROM tbl_programme
        WHERE department_id = %s
        ORDER BY programme_name ASC
        """,
        (did,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.route("/admin/academic-years", methods=["GET", "POST"])
@require_staff
def admin_academic_years():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute(
            "SELECT * FROM tbl_academic_year ORDER BY year_value DESC"
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(rows)
    data = request.get_json(silent=True) or {}
    label = str(data.get("label") or "").strip()
    try:
        year_value = int(data.get("year_value"))
    except (TypeError, ValueError):
        year_value = None
    is_active = 1 if data.get("is_active", True) else 0
    if not label:
        cur.close()
        conn.close()
        return jsonify({"message": "Label is required"}), 400
    if year_value is None or year_value < 1990 or year_value > 2100:
        cur.close()
        conn.close()
        return jsonify({"message": "Admission year must be between 1990 and 2100"}), 400
    try:
        cur.execute(
            """
            INSERT INTO tbl_academic_year (label, year_value, is_active)
            VALUES (%s, %s, %s)
            """,
            (label, year_value, is_active),
        )
        conn.commit()
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "That label or year value already exists."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Academic year added"}), 201


@app.route("/admin/academic-years/<int:academic_year_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_academic_year_edit(academic_year_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "DELETE":
        cur.execute(
            "DELETE FROM tbl_academic_year WHERE academic_year_id = %s",
            (academic_year_id,),
        )
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
    data = request.get_json(silent=True) or {}
    label = str(data.get("label") or "").strip()
    try:
        year_value = int(data.get("year_value"))
    except (TypeError, ValueError):
        year_value = None
    is_active = 1 if data.get("is_active", True) else 0
    if not label or year_value is None or year_value < 1990 or year_value > 2100:
        cur.close()
        conn.close()
        return jsonify({"message": "Valid label and year (1990–2100) are required"}), 400
    try:
        cur.execute(
            """
            UPDATE tbl_academic_year
            SET label = %s, year_value = %s, is_active = %s
            WHERE academic_year_id = %s
            """,
            (label, year_value, is_active, academic_year_id),
        )
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "That label or year value already exists."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200


@app.route("/admin/departments", methods=["GET", "POST"])
@require_staff
def admin_departments():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute(
            """
            SELECT d.department_id, d.dept_name,
                   (SELECT COUNT(*) FROM tbl_programme p
                    WHERE p.department_id = d.department_id) AS programme_count
            FROM tbl_department d
            ORDER BY d.dept_name ASC
            """
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(rows)
    data = request.get_json(silent=True) or {}
    dept_name = str(data.get("dept_name") or "").strip()
    if not dept_name:
        cur.close()
        conn.close()
        return jsonify({"message": "Department name is required"}), 400
    try:
        cur.execute(
            "INSERT INTO tbl_department (dept_name) VALUES (%s)",
            (dept_name,),
        )
        conn.commit()
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "A department with this name already exists."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Department added"}), 201


@app.route("/admin/departments/<int:department_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_department_edit(department_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "DELETE":
        cur.execute(
            "DELETE FROM tbl_department WHERE department_id = %s", (department_id,)
        )
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
    data = request.get_json(silent=True) or {}
    dept_name = str(data.get("dept_name") or "").strip()
    if not dept_name:
        cur.close()
        conn.close()
        return jsonify({"message": "Department name is required"}), 400
    cur.execute(
        "SELECT COUNT(*) AS programme_count FROM tbl_programme WHERE department_id = %s",
        (department_id,),
    )
    _pc = cur.fetchone() or {}
    if int(_pc.get("programme_count", 0) or 0) > 0:
        cur.close()
        conn.close()
        return jsonify(
            {
                "message": "Cannot rename a department that has programmes. "
                "Delete or move those programmes first."
            }
        ), 400
    try:
        cur.execute(
            """
            UPDATE tbl_department SET dept_name = %s
            WHERE department_id = %s
            """,
            (dept_name, department_id),
        )
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "A department with this name already exists."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200


@app.route("/admin/programmes", methods=["GET", "POST"])
@require_staff
def admin_programmes():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute(
            """
            SELECT p.programme_id, p.department_id, p.programme_name,
                   d.dept_name
            FROM tbl_programme p
            JOIN tbl_department d ON d.department_id = p.department_id
            ORDER BY d.dept_name ASC, p.programme_name ASC
            """
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(rows)
    data = request.get_json(silent=True) or {}
    dept_id = data.get("department_id")
    programme_name = str(data.get("programme_name") or "").strip()
    try:
        dept_id = int(dept_id)
    except (TypeError, ValueError):
        dept_id = None
    if not dept_id or not programme_name:
        cur.close()
        conn.close()
        return jsonify({"message": "Department and programme name are required"}), 400
    cur.execute(
        "SELECT department_id FROM tbl_department WHERE department_id = %s", (dept_id,)
    )
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Department not found"}), 400
    try:
        cur.execute(
            """
            INSERT INTO tbl_programme (department_id, programme_name)
            VALUES (%s, %s)
            """,
            (dept_id, programme_name),
        )
        conn.commit()
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "This programme already exists under that department."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Programme added"}), 201


@app.route("/admin/programmes/<int:programme_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_programme_edit(programme_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "DELETE":
        cur.execute("DELETE FROM tbl_programme WHERE programme_id = %s", (programme_id,))
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
    data = request.get_json(silent=True) or {}
    programme_name = str(data.get("programme_name") or "").strip()
    dept_id = data.get("department_id")
    try:
        dept_id = int(dept_id)
    except (TypeError, ValueError):
        dept_id = None
    if not dept_id or not programme_name:
        cur.close()
        conn.close()
        return jsonify({"message": "Department and programme name are required"}), 400
    cur.execute(
        "SELECT department_id FROM tbl_department WHERE department_id = %s", (dept_id,)
    )
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Department not found"}), 400
    try:
        cur.execute(
            """
            UPDATE tbl_programme
            SET department_id = %s, programme_name = %s
            WHERE programme_id = %s
            """,
            (dept_id, programme_name, programme_id),
        )
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"message": "Not found"}), 404
        conn.commit()
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "This programme already exists under that department."}), 400
        raise
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200


@app.route("/admin/subjects", methods=["GET", "POST"])
@require_staff
def admin_subjects_list():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        try:
            cur.execute("""
                SELECT s.subcat_id, s.cat_id, s.subcat_name, c.cat_name,
                       COALESCE(s.call_number,'') as call_number, COALESCE(s.shelf_row,'') as shelf_row, COALESCE(s.shelf_column,'') as shelf_column
                FROM tbl_subcategory s
                JOIN tbl_category c ON s.cat_id = c.cat_id
            """)
        except Exception:
            cur.execute("SELECT s.*, c.cat_name FROM tbl_subcategory s JOIN tbl_category c ON s.cat_id = c.cat_id")
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)
    d = request.json or {}
    cat_id = d.get("cat_id")
    subcat_name = d.get("subcat_name")
    call_number = d.get("call_number", "")
    shelf_row = d.get("shelf_row", "")
    shelf_column = d.get("shelf_column", "")
    if not cat_id or not subcat_name or not str(subcat_name).strip():
        return jsonify({"message": "Category ID and Subject Name cannot be empty"}), 400

    cur.execute("SELECT cat_name FROM tbl_category WHERE cat_id = %s", (cat_id,))
    cat_row = cur.fetchone()
    cat_name = (cat_row or {}).get("cat_name") or ""
    subcat_name = standardize_subject_display(str(subcat_name).strip(), cat_name)
    if not subcat_name:
        return jsonify({"message": "Subject name cannot be empty"}), 400

    cur.execute("SELECT subcat_id, subcat_name FROM tbl_subcategory WHERE cat_id = %s", (cat_id,))
    for row in cur.fetchall():
        if normalize_subject_key(row["subcat_name"]) == normalize_subject_key(subcat_name):
            cur.close()
            conn.close()
            return jsonify({"message": "Subject already exists under this category (same name after normalization)."}), 400

    try:
        cur.execute("""
            INSERT INTO tbl_subcategory (cat_id, subcat_name, call_number, shelf_row, shelf_column)
            VALUES (%s, %s, %s, %s, %s)
        """, (cat_id, subcat_name, call_number, shelf_row, shelf_column))
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "Subject already exists under this category."}), 400
        if getattr(ins_err, "errno", None) == 1054:
            try:
                cur.execute(
                    "INSERT INTO tbl_subcategory (cat_id, subcat_name) VALUES (%s, %s)",
                    (cat_id, subcat_name),
                )
            except mysql.connector.Error as ins2:
                if getattr(ins2, "errno", None) == 1062:
                    cur.close()
                    conn.close()
                    return jsonify({"message": "Subject already exists under this category."}), 400
                cur.close()
                conn.close()
                return jsonify({"message": "Could not add subject.", "error": str(ins2)}), 500
        else:
            cur.close()
            conn.close()
            return jsonify({"message": "Could not add subject.", "error": str(ins_err)}), 500
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Subject added"}), 201

@app.route("/admin/subjects/<int:subcat_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_subject_edit(subcat_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "DELETE":
        cur.execute("DELETE FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
    d = request.json or {}
    subcat_name = d.get("subcat_name")
    call_number = d.get("call_number", "")
    shelf_row = d.get("shelf_row", "")
    shelf_column = d.get("shelf_column", "")
    cur.execute("SELECT cat_id FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    sc_row = cur.fetchone()
    if not sc_row:
        cur.close()
        conn.close()
        return jsonify({"message": "Subject not found"}), 404
    cat_id = sc_row["cat_id"]
    cur.execute("SELECT cat_name FROM tbl_category WHERE cat_id = %s", (cat_id,))
    cat_row = cur.fetchone()
    cat_name = (cat_row or {}).get("cat_name") or ""
    subcat_standard = standardize_subject_display(str(subcat_name or "").strip(), cat_name)
    if not subcat_standard:
        cur.close()
        conn.close()
        return jsonify({"message": "Subject name cannot be empty"}), 400
    cur.execute(
        "SELECT subcat_id, subcat_name FROM tbl_subcategory WHERE cat_id = %s AND subcat_id != %s",
        (cat_id, subcat_id),
    )
    for row in cur.fetchall():
        if normalize_subject_key(row["subcat_name"]) == normalize_subject_key(subcat_standard):
            cur.close()
            conn.close()
            return jsonify({"message": "Another subject under this category already uses this name."}), 400
    try:
        cur.execute("""
            UPDATE tbl_subcategory SET subcat_name=%s, call_number=%s, shelf_row=%s, shelf_column=%s WHERE subcat_id=%s
        """, (subcat_standard, call_number, shelf_row, shelf_column, subcat_id))
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1062:
            cur.close()
            conn.close()
            return jsonify({"message": "Another subject under this category already uses this name."}), 400
        if getattr(upd_err, "errno", None) == 1054:
            try:
                cur.execute(
                    "UPDATE tbl_subcategory SET subcat_name=%s WHERE subcat_id=%s",
                    (subcat_standard, subcat_id),
                )
            except mysql.connector.Error as upd2:
                if getattr(upd2, "errno", None) == 1062:
                    cur.close()
                    conn.close()
                    return jsonify({"message": "Another subject under this category already uses this name."}), 400
                raise
        else:
            raise
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200


def _parse_ymd(s):
    """Return YYYY-MM-DD string if valid, else None."""
    if s is None or s == "":
        return None
    if not isinstance(s, str):
        s = str(s)
    s = s.strip()
    if len(s) < 10:
        return None
    try:
        datetime.strptime(s[:10], "%Y-%m-%d")
        return s[:10]
    except ValueError:
        return None


def _date_range_from_request():
    """(date_from, date_to) as YYYY-MM-DD strings, or (None, None) if not both valid."""
    d0 = _parse_ymd(
        (request.args.get("date_from") or request.args.get("from") or "").strip()
    )
    d1 = _parse_ymd(
        (request.args.get("date_to") or request.args.get("to") or "").strip()
    )
    if not d0 or not d1:
        return None, None
    if d0 > d1:
        d0, d1 = d1, d0
    return d0, d1


@app.route("/admin/recent-activity", methods=["GET"])
@require_admin
def admin_recent_activity():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        activities = []
        rng_from, rng_to = _date_range_from_request()
        use_range = rng_from is not None
        if use_range:
            app.logger.debug("admin_recent_activity range %s .. %s", rng_from, rng_to)

        issue_limit = 500 if use_range else 10
        ret_limit = 500 if use_range else 10
        req_limit = 500 if use_range else 10
        out_limit = 1000 if use_range else 15

        # Get issues - join with both student_id and user_id for better coverage
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'ISSUE' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       COALESCE(i.status, 'Issued') as status
                FROM tbl_issue i
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                WHERE i.issue_date IS NOT NULL AND CAST(i.issue_date AS DATE) BETWEEN %s AND %s
                ORDER BY i.issue_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, issue_limit),
                )
            else:
                cur.execute("""
                SELECT 'ISSUE' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       COALESCE(i.status, 'Issued') as status
                FROM tbl_issue i
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                ORDER BY i.issue_date DESC LIMIT 10
            """)
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching issues: {e}")

        # Get returns
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'RETURN' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       'Returned' as status
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                WHERE r.return_date IS NOT NULL AND CAST(r.return_date AS DATE) BETWEEN %s AND %s
                ORDER BY r.return_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, ret_limit),
                )
            else:
                cur.execute("""
                SELECT 'RETURN' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       'Returned' as status
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                ORDER BY r.return_date DESC LIMIT 10
            """)
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching returns: {e}")

        # Get requests
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'REQUEST' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       COALESCE(DATE_FORMAT(req.request_date, '%Y-%m-%d'), DATE_FORMAT(NOW(), '%Y-%m-%d')) as date,
                       COALESCE(req.status, 'Pending') as status,
                       COALESCE(t.token_value, req.pickup_token) as token_value,
                       COALESCE(DATE_FORMAT(t.expiry_date, '%Y-%m-%d'), DATE_FORMAT(req.pickup_deadline, '%Y-%m-%d')) as token_expiry,
                       COALESCE(
                          t.status,
                          CASE
                            WHEN req.pickup_deadline IS NOT NULL AND req.pickup_deadline < CURDATE() THEN 'Expired'
                            ELSE 'Active'
                          END
                       ) as token_status
                FROM tbl_book_requests req
                LEFT JOIN tbl_books b ON req.book_id = b.book_id
                LEFT JOIN tbl_students s ON req.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON req.request_id = t.request_id
                WHERE CAST(req.request_date AS DATE) BETWEEN %s AND %s
                ORDER BY req.request_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, req_limit),
                )
            else:
                cur.execute("""
                SELECT 'REQUEST' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       COALESCE(DATE_FORMAT(req.request_date, '%Y-%m-%d'), DATE_FORMAT(NOW(), '%Y-%m-%d')) as date,
                       COALESCE(req.status, 'Pending') as status,
                       COALESCE(t.token_value, req.pickup_token) as token_value,
                       COALESCE(DATE_FORMAT(t.expiry_date, '%Y-%m-%d'), DATE_FORMAT(req.pickup_deadline, '%Y-%m-%d')) as token_expiry,
                       COALESCE(
                          t.status,
                          CASE
                            WHEN req.pickup_deadline IS NOT NULL AND req.pickup_deadline < CURDATE() THEN 'Expired'
                            ELSE 'Active'
                          END
                       ) as token_status
                FROM tbl_book_requests req
                LEFT JOIN tbl_books b ON req.book_id = b.book_id
                LEFT JOIN tbl_students s ON req.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON req.request_id = t.request_id
                ORDER BY req.request_date DESC LIMIT 10
            """)
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching requests: {e}")

        # Sort by date and limit
        activities.sort(key=lambda x: x.get('date', ''), reverse=True)
        return jsonify(activities[:out_limit])
    except Exception as e:
        print(f"Error in admin_recent_activity: {e}")
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()


@app.route("/staff/recent-activity", methods=["GET"])
@require_staff
def staff_recent_activity():
    """
    Staff activity list (students only), similar to admin recent-activity.
    Used for the staff report page activity log preview/export.
    """
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        activities = []
        rng_from, rng_to = _date_range_from_request()
        use_range = rng_from is not None
        if use_range:
            app.logger.debug("staff_recent_activity range %s .. %s", rng_from, rng_to)

        issue_limit = 500 if use_range else 10
        ret_limit = 500 if use_range else 10
        req_limit = 500 if use_range else 10
        out_limit = 1000 if use_range else 15

        # Issues (student checkout actions)
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'ISSUE' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       COALESCE(i.status, 'Issued') as status
                FROM tbl_issue i
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                WHERE i.issue_date IS NOT NULL AND CAST(i.issue_date AS DATE) BETWEEN %s AND %s
                ORDER BY i.issue_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, issue_limit),
                )
            else:
                cur.execute(
                    """
                SELECT 'ISSUE' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       COALESCE(i.status, 'Issued') as status
                FROM tbl_issue i
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                ORDER BY i.issue_date DESC
                LIMIT 10
                """
                )
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching issues: {e}")

        # Returns
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'RETURN' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       'Returned' as status
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                WHERE r.return_date IS NOT NULL AND CAST(r.return_date AS DATE) BETWEEN %s AND %s
                ORDER BY r.return_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, ret_limit),
                )
            else:
                cur.execute(
                    """
                SELECT 'RETURN' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       CASE
                           WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d')
                           ELSE '-'
                       END as date,
                       'Returned' as status
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON (
                    s.student_id = i.student_id
                    OR s.log_id = i.user_id
                    OR s.student_id = i.user_id
                )
                ORDER BY r.return_date DESC
                LIMIT 10
                """
                )
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching returns: {e}")

        # Book requests (student activity)
        try:
            if use_range:
                cur.execute(
                    """
                SELECT 'REQUEST' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       COALESCE(DATE_FORMAT(req.request_date, '%Y-%m-%d'), DATE_FORMAT(NOW(), '%Y-%m-%d')) as date,
                       COALESCE(req.status, 'Pending') as status,
                       COALESCE(t.token_value, req.pickup_token) as token_value,
                       COALESCE(DATE_FORMAT(t.expiry_date, '%Y-%m-%d'), DATE_FORMAT(req.pickup_deadline, '%Y-%m-%d')) as token_expiry,
                       COALESCE(
                          t.status,
                          CASE
                            WHEN req.pickup_deadline IS NOT NULL AND req.pickup_deadline < CURDATE() THEN 'Expired'
                            ELSE 'Active'
                          END
                       ) as token_status
                FROM tbl_book_requests req
                LEFT JOIN tbl_books b ON req.book_id = b.book_id
                LEFT JOIN tbl_students s ON req.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON req.request_id = t.request_id
                WHERE CAST(req.request_date AS DATE) BETWEEN %s AND %s
                ORDER BY req.request_date DESC
                LIMIT %s
                """,
                    (rng_from, rng_to, req_limit),
                )
            else:
                cur.execute(
                    """
                SELECT 'REQUEST' as type,
                       COALESCE(b.title, 'Unknown Book') as title,
                       '' as author,
                       COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown User') as user,
                       COALESCE(DATE_FORMAT(req.request_date, '%Y-%m-%d'), DATE_FORMAT(NOW(), '%Y-%m-%d')) as date,
                       COALESCE(req.status, 'Pending') as status,
                       COALESCE(t.token_value, req.pickup_token) as token_value,
                       COALESCE(DATE_FORMAT(t.expiry_date, '%Y-%m-%d'), DATE_FORMAT(req.pickup_deadline, '%Y-%m-%d')) as token_expiry,
                       COALESCE(
                          t.status,
                          CASE
                            WHEN req.pickup_deadline IS NOT NULL AND req.pickup_deadline < CURDATE() THEN 'Expired'
                            ELSE 'Active'
                          END
                       ) as token_status
                FROM tbl_book_requests req
                LEFT JOIN tbl_books b ON req.book_id = b.book_id
                LEFT JOIN tbl_students s ON req.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON req.request_id = t.request_id
                ORDER BY req.request_date DESC
                LIMIT 10
                """
                )
            activities.extend(cur.fetchall())
        except Exception as e:
            print(f"Error fetching requests: {e}")

        # Sort by date (string YYYY-MM-DD) desc
        activities.sort(key=lambda x: x.get("date", ""), reverse=True)
        return jsonify(activities[:out_limit])
    except Exception as e:
        print(f"Error in staff_recent_activity: {e}")
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()

@app.route("/admin/books", methods=["GET", "POST"])
@require_staff
def admin_books():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cat_id = request.args.get("cat_id", type=int)
        subcat_id = request.args.get("subcat_id", type=int)
        sql = """
            SELECT b.*, s.subcat_name, c.cat_name
            FROM tbl_books b
            JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            JOIN tbl_category c ON s.cat_id = c.cat_id
        """
        params = []
        where = []
        if cat_id is not None:
            where.append("c.cat_id = %s")
            params.append(cat_id)
        if subcat_id is not None:
            where.append("s.subcat_id = %s")
            params.append(subcat_id)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY b.title ASC, b.book_id DESC"
        cur.execute(sql, tuple(params))
        data = cur.fetchall()
        for row in data:
            if row.get("price") is not None:
                try:
                    row["price"] = float(row["price"])
                except (TypeError, ValueError):
                    row["price"] = 0.0
        cur.close()
        conn.close()
        return jsonify(data)
    d = request.json or {}
    title = str(d.get("title") or "").strip()
    author = str(d.get("author") or "").strip()
    edition = str(d.get("edition") or "").strip()
    publisher = str(d.get("publisher") or "").strip()
    isbn_raw = d.get("isbn")
    price_raw = d.get("price")
    if price_raw is None or str(price_raw).strip() == "":
        cur.close()
        conn.close()
        return jsonify({"message": "Price is required"}), 400
    try:
        price = float(price_raw)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "Price must be a valid number."}), 400
    if not math.isfinite(price) or price <= 0 or price > 999999999.99:
        cur.close()
        conn.close()
        return jsonify({"message": "Price must be greater than 0 and at most 999,999,999.99."}), 400
    description = d.get("description")
    book_image = d.get("book_image")
    subcat_id = d.get("subcat_id")

    if not title:
        cur.close()
        conn.close()
        return jsonify({"message": "Book title is required"}), 400
    if not author:
        cur.close()
        conn.close()
        return jsonify({"message": "Author is required"}), 400
    if not publisher:
        cur.close()
        conn.close()
        return jsonify({"message": "Publisher is required"}), 400
    if not edition:
        cur.close()
        conn.close()
        return jsonify({"message": "Edition is required"}), 400
    if isbn_raw is None or not str(isbn_raw).strip():
        cur.close()
        conn.close()
        return jsonify({"message": "ISBN is required"}), 400
    if not subcat_id:
        cur.close()
        conn.close()
        return jsonify({"message": "Category and subject (subcategory) are required"}), 400

    isbn_clean = _normalize_isbn(isbn_raw)
    if not _isbn_10_or_13_ok(isbn_clean):
        cur.close()
        conn.close()
        return jsonify(
            {"message": "ISBN must be exactly 10 or 13 characters (digits; ISBN-10 may end in X). Hyphens are optional."}
        ), 400

    cur.execute("SELECT subcat_id FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Selected subject does not exist"}), 400

    existing_book_id = _find_existing_book_id(
        cur, title, author, edition, publisher, isbn_clean, strict=True
    )

    try:
        if existing_book_id:
            cur.close()
            conn.close()
            return jsonify(
                {
                    "message": "This book is already in the catalog: same ISBN, or the same title, author, edition, and publisher. "
                    "Add copies via stock or vendor purchase instead of creating a duplicate.",
                }
            ), 409

        try:
            cur.execute("""
                INSERT INTO tbl_books (subcat_id, title, author, publisher, edition, isbn, price, total_stock, description, book_image)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s)
            """, (
                subcat_id,
                title,
                author,
                publisher,
                edition,
                isbn_clean,
                price,
                (str(description).strip() if description is not None and str(description).strip() else None),
                (str(book_image).strip() if book_image is not None and str(book_image).strip() else None),
            ))
        except mysql.connector.Error as ins_err:
            # Backward compatibility: some DBs may not yet have description/book_image columns.
            if getattr(ins_err, "errno", None) == 1054:
                cur.execute("""
                    INSERT INTO tbl_books (subcat_id, title, author, publisher, edition, isbn, price, total_stock)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
                """, (subcat_id, title, author, publisher, edition, isbn_clean, price))
            elif getattr(ins_err, "errno", None) == 1062:
                conn.rollback()
                cur.close()
                conn.close()
                return jsonify({"message": "This ISBN is already assigned to another catalog entry."}), 409
            else:
                raise
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    cur.close()
    conn.close()
    return jsonify({"message": "Book added"}), 201

@app.route("/admin/books/<int:book_id>", methods=["GET"])
@require_staff
def admin_get_book(book_id):
    """Get a single book's details by ID"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT b.*, s.subcat_name, c.cat_name 
            FROM tbl_books b
            JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            JOIN tbl_category c ON s.cat_id = c.cat_id
            WHERE b.book_id = %s
        """, (book_id,))
        book = cur.fetchone()
        if not book:
            return jsonify({"message": "Book not found"}), 404
        if book.get("price") is not None:
            try:
                book["price"] = float(book["price"])
            except (TypeError, ValueError):
                book["price"] = 0.0
        return jsonify(book), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/admin/books/<int:book_id>/quantity", methods=["PATCH"])
@require_staff
def admin_book_quantity(book_id):
    data = request.json or {}
    quantity = data.get("quantity")
    if quantity is None:
        return jsonify({"message": "quantity required"}), 400
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        return jsonify({"message": "quantity must be a number"}), 400
    if quantity < 0:
        return jsonify({"message": "quantity cannot be negative"}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT total_stock FROM tbl_books WHERE book_id = %s", (book_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return jsonify({"message": "Book not found"}), 404
    current = row[0]
    diff = quantity - current
    from datetime import date
    today = date.today().isoformat()
    if diff > 0:
        # Get max book_no across ALL books (global sequential)
        cur.execute("SELECT MAX(book_no) as max_acc FROM tbl_book_items")
        row = cur.fetchone()
        try:
            max_acc = int(row[0]) if row and row[0] else 1000
        except (ValueError, TypeError):
            max_acc = 1000
        
        # Generate sequential book_no for new copies
        for i in range(diff):
            acc = max_acc + i + 1
            cur.execute(
                "INSERT INTO tbl_book_items (book_id, book_no, status, added_date) VALUES (%s, %s, 'Available', %s)",
                (book_id, acc, today)
            )
        cur.execute("UPDATE tbl_books SET total_stock = %s WHERE book_id = %s", (quantity, book_id))
    elif diff < 0:
        cur.execute("SELECT item_id FROM tbl_book_items WHERE book_id = %s AND status = 'Available' LIMIT %s", (book_id, -diff))
        ids = [r[0] for r in cur.fetchall()]
        if len(ids) < -diff:
            cur.close()
            conn.close()
            return jsonify({"message": "Not enough available copies to reduce stock. Return issued copies first."}), 400
        for iid in ids:
            cur.execute("DELETE FROM tbl_book_items WHERE item_id = %s", (iid,))
        cur.execute("UPDATE tbl_books SET total_stock = %s WHERE book_id = %s", (quantity, book_id))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Quantity updated"}), 200

@app.route("/admin/books/<int:book_id>", methods=["DELETE"])
@require_staff
def admin_book_remove(book_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM tbl_book_items WHERE book_id = %s", (book_id,))
    cur.execute("DELETE FROM tbl_books WHERE book_id = %s", (book_id,))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Book removed"}), 200

@app.route("/admin/issued", methods=["GET"])
@require_staff
def admin_issued():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # NOTE: Your schema uses `tbl_books`, not `tbl_book` (older code expected tbl_book).
        cur.execute("""
            SELECT
              i.issue_id,
              i.book_id,
              i.user_id,
              i.student_id,
              i.issue_date,
              i.due_date,
              i.status,
              i.fine_amount,
              COALESCE(i.book_no, bi.book_no) AS book_no,
              b.title AS book_name,
              b.author,
              COALESCE(l.name, CONCAT(s.fname, ' ', s.lname)) AS user_name,
              COALESCE(l.email, s.email) AS email
            FROM tbl_issue i
            JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            LEFT JOIN tbl_students s ON i.student_id = s.student_id
            LEFT JOIN login l ON (s.log_id = l.login_id OR i.user_id = l.login_id)
            ORDER BY i.issue_date DESC
        """)
        data = cur.fetchall()
    except Exception:
        data = []
    cur.close()
    conn.close()
    return jsonify(data)


@app.route("/admin/issue/<int:issue_id>/due-date", methods=["PATCH"])
@require_staff
def admin_update_issue_due_date(issue_id):
    """Update due date for an active loan; student gets a notification (due_date_notify_pending)."""
    body = request.get_json(silent=True) or {}
    raw_due = body.get("due_date")
    if not raw_due:
        return jsonify({"message": "due_date is required (YYYY-MM-DD)."}), 400
    try:
        new_due = datetime.strptime(str(raw_due)[:10], "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"message": "Invalid due_date format. Use YYYY-MM-DD."}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT issue_id, issue_date, due_date, status, student_id, user_id, book_id
            FROM tbl_issue
            WHERE issue_id = %s
            """,
            (issue_id,),
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"message": "Issue not found."}), 404

        st = (row.get("status") or "").strip()
        st_lower = st.lower()
        if st_lower in ("returned",):
            return jsonify({"message": "Cannot change due date for a returned book."}), 400
        if st_lower not in ("issued", "overdue"):
            return jsonify({"message": "Due date can only be changed for active loans."}), 400

        issue_date_val = row.get("issue_date")
        if issue_date_val is None:
            return jsonify({"message": "Issue record has no issue date."}), 400
        if hasattr(issue_date_val, "date"):
            issue_d = issue_date_val.date()
        else:
            issue_d = datetime.strptime(str(issue_date_val)[:10], "%Y-%m-%d").date()

        if new_due < issue_d:
            return jsonify({"message": "Due date cannot be before the issue date."}), 400

        sid = row.get("student_id")
        if not sid and row.get("user_id"):
            cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (row["user_id"],))
            stu = cur.fetchone()
            if stu:
                sid = stu["student_id"]
        if not sid:
            return jsonify({"message": "This loan is not linked to a student profile; notification cannot be sent."}), 400

        today = date_cls.today()
        new_status = "Overdue" if new_due < today else "Issued"
        old_due = row.get("due_date")
        if hasattr(old_due, "strftime"):
            old_due_str = old_due.strftime("%Y-%m-%d")
        elif old_due:
            old_due_str = str(old_due)[:10]
        else:
            old_due_str = ""

        try:
            cur.execute(
                """
                UPDATE tbl_issue
                SET due_date = %s,
                    status = %s,
                    due_date_notify_pending = 1
                WHERE issue_id = %s
                """,
                (new_due.strftime("%Y-%m-%d"), new_status, issue_id),
            )
        except mysql.connector.Error as ex:
            if getattr(ex, "errno", None) == 1054:
                cur.execute(
                    """
                    UPDATE tbl_issue
                    SET due_date = %s,
                        status = %s
                    WHERE issue_id = %s
                    """,
                    (new_due.strftime("%Y-%m-%d"), new_status, issue_id),
                )
            else:
                raise

        conn.commit()
        return jsonify(
            {
                "message": "Due date updated.",
                "issue_id": issue_id,
                "due_date": new_due.strftime("%Y-%m-%d"),
                "previous_due_date": old_due_str,
                "status": new_status,
            }
        ), 200
    except Exception as e:
        conn.rollback()
        app.logger.exception("admin_update_issue_due_date: %s", e)
        return jsonify({"message": str(e)}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/admin/return", methods=["POST"])
@require_staff
def admin_approve_return():
    data = request.get_json(silent=True) or {}
    issue_id = data.get("issue_id")
    if not issue_id:
        return jsonify({"message": "issue_id required"}), 400
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT issue_id, book_id, item_id, student_id, user_id, due_date, status FROM tbl_issue WHERE issue_id = %s",
            (issue_id,),
        )
        issue_row = cur.fetchone()
        if not issue_row:
            return jsonify({"message": "Issue not found"}), 404

        if (issue_row.get("status") or "").strip().lower() == "returned":
            return jsonify({"message": "This book is already marked as returned."}), 400
        
        book_id = issue_row['book_id']
        item_id = issue_row.get('item_id')
        remarks = data.get("remarks", "Returned by admin")
        fine_amount, success = internal_calculate_fine(issue_id, cur)

        # Insert into tbl_return (keeps admin recent-activity accurate).
        return_dt = datetime.now()
        cur.execute("""
            INSERT INTO tbl_return (issue_id, return_date, remarks)
            VALUES (%s, %s, %s)
        """, (issue_id, return_dt.strftime('%Y-%m-%d %H:%M:%S'), remarks))
        return_id = cur.lastrowid

        # Update issue record (Returned + due/fine snapshot).
        cur.execute("""
            UPDATE tbl_issue
            SET status = 'Returned',
                return_date = %s,
                fine_amount = %s,
                notification_seen = 0
            WHERE issue_id = %s
        """, (return_dt.strftime('%Y-%m-%d %H:%M:%S'), fine_amount, issue_id))

        if fine_amount > 0:
            _insert_fine_unpaid(cur, issue_row['issue_id'], return_id, fine_amount)

        # Update physical availability
        if item_id:
            cur.execute("UPDATE tbl_book_items SET status = 'Available' WHERE item_id = %s", (item_id,))
        cur.execute("UPDATE tbl_books SET total_stock = total_stock + 1 WHERE book_id = %s", (book_id,))

        stu_tbl_id = _resolve_student_table_id_from_issue_row(cur, issue_row)
        _finalize_book_request_after_return(cur, stu_tbl_id, book_id)

        conn.commit()
        return jsonify({"message": "Return approved", "fine_amount": fine_amount})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/admin/book-requests", methods=["GET"])
@require_staff
def admin_book_requests():
    """
    Full request history for admins: every book request with student/book details + token + pickup info.
    """
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SHOW COLUMNS FROM tbl_book_requests")
        req_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        cur.execute("SHOW COLUMNS FROM tbl_students")
        stu_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        cur.execute("SHOW TABLES LIKE 'tbl_tokens'")
        has_tokens = bool(cur.fetchone())
        tok_cols = set()
        if has_tokens:
            cur.execute("SHOW COLUMNS FROM tbl_tokens")
            tok_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}

        roll_expr = "s.roll_number" if "roll_number" in stu_cols else (
            "s.admission_no" if "admission_no" in stu_cols else "NULL"
        )
        pickup_deadline_expr = "r.pickup_deadline" if "pickup_deadline" in req_cols else "NULL"
        pickup_token_expr = "r.pickup_token" if "pickup_token" in req_cols else "NULL"
        picked_up_date_expr = "r.picked_up_date" if "picked_up_date" in req_cols else "NULL"
        remarks_expr = "r.remarks" if "remarks" in req_cols else "NULL"

        token_value_expr = "NULL"
        token_expiry_expr = pickup_deadline_expr
        token_status_expr = (
            "CASE "
            "WHEN LOWER(TRIM(COALESCE(r.status,''))) = 'picked_up' THEN 'Used' "
            "WHEN LOWER(TRIM(COALESCE(r.status,''))) IN ('expired','rejected','cancelled') THEN 'Expired' "
            f"WHEN {pickup_deadline_expr} IS NOT NULL AND {pickup_deadline_expr} < CURDATE() THEN 'Expired' "
            f"WHEN {pickup_token_expr} IS NOT NULL THEN 'Active' "
            "ELSE NULL END"
        )
        token_join = ""
        if has_tokens and "request_id" in tok_cols:
            token_join = "LEFT JOIN tbl_tokens t ON r.request_id = t.request_id"
            if "token_value" in tok_cols:
                token_value_expr = f"COALESCE(t.token_value, {pickup_token_expr})"
            else:
                token_value_expr = pickup_token_expr
            if "expiry_date" in tok_cols:
                token_expiry_expr = f"COALESCE(t.expiry_date, {pickup_deadline_expr})"
            if "status" in tok_cols:
                token_status_expr = f"COALESCE(t.status, {token_status_expr})"

        cur.execute(
            f"""
            SELECT
              r.request_id,
              r.request_date,
              r.status,
              {pickup_deadline_expr} AS pickup_deadline,
              {pickup_token_expr} AS request_pickup_token,
              {pickup_token_expr} AS pickup_token,
              {picked_up_date_expr} AS picked_up_date,
              {remarks_expr} AS remarks,
              b.title,
              b.author,
              s.fname,
              s.lname,
              {roll_expr} AS roll_number,
              s.log_id AS student_login_id,
              {token_value_expr} AS token_value,
              {token_expiry_expr} AS token_expiry,
              {token_status_expr} AS token_status,
              COALESCE(
                (SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = r.book_id AND bi.status = 'Available'),
                0
              ) AS available_copies,
              COALESCE(
                (SELECT SUM(f.amount)
                   FROM tbl_fine f
                   JOIN tbl_issue i ON f.issue_id = i.issue_id
                  WHERE LOWER(TRIM(COALESCE(f.status,''))) = 'unpaid'
                    AND (i.student_id = r.student_id OR i.user_id = s.log_id)),
                0
              ) AS unpaid_fines
            FROM tbl_book_requests r
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            {token_join}
            ORDER BY r.request_date DESC
            """
        )
        return jsonify(cur.fetchall()), 200
    except Exception as e:
        return jsonify({"error": str(e), "data": []}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/admin/fine", methods=["GET", "POST"])
@require_staff
def admin_fine():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        status = (request.args.get("status") or "all").strip().lower()
        if status in ("unpaid", "paid"):
            cur.execute(
                """
                SELECT * FROM tbl_fine
                WHERE LOWER(TRIM(COALESCE(status, ''))) = %s
                ORDER BY fine_id DESC
                """,
                (status,),
            )
        else:
            cur.execute("SELECT * FROM tbl_fine ORDER BY fine_id DESC")
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)
    data = request.get_json(silent=True) or {}
    issue_id = data.get("issue_id")
    amount = data.get("amount")
    if not issue_id or amount is None or str(amount).strip() == "":
        return jsonify({"message": "issue_id and amount required"}), 400
    try:
        issue_id = int(issue_id)
        amount_f = float(amount)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "issue_id and amount must be valid numbers"}), 400
    if not math.isfinite(amount_f) or amount_f <= 0:
        cur.close()
        conn.close()
        return jsonify({"message": "Fine amount must be greater than zero"}), 400
    cur.execute("SELECT issue_id FROM tbl_issue WHERE issue_id = %s", (issue_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Issue not found"}), 404
    cur.execute(
        "INSERT INTO tbl_fine (issue_id, amount, status) VALUES (%s, %s, 'Unpaid')",
        (issue_id, amount_f),
    )
    _clear_fine_reminder_snooze_for_issue(cur, int(issue_id))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Fine recorded"}), 201

@app.route("/admin/vendors", methods=["GET", "POST"])
@require_staff
def admin_vendors():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute("SELECT * FROM tbl_vendor")
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)
    d = request.get_json(silent=True) or {}
    vd_name = d.get("vd_name", "").strip()
    vd_phone = d.get("vd_phone", "").strip()
    vd_email = d.get("vd_email", "").strip()
    
    if not vd_name or not vd_phone or not vd_email:
        return jsonify({"message": "Vendor name, phone, and email are required"}), 400
    
    # Validate phone number
    vd_phone_clean = "".join(filter(str.isdigit, str(vd_phone)))
    if len(vd_phone_clean) < 10 or len(vd_phone_clean) > 15:
        return jsonify({"message": "Phone number must be valid (10-15 digits)"}), 400

    # Validate email format
    import re
    if not re.match(r"[^@]+@[^@]+\.[^@]+", vd_email):
        return jsonify({"message": "Invalid email address format"}), 400
    
    # Check for duplicate vendor name
    cur.execute("SELECT vd_id FROM tbl_vendor WHERE vd_name = %s", (vd_name,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "A vendor with this name already exists"}), 400
    
    # Check for duplicate email
    cur.execute("SELECT vd_id FROM tbl_vendor WHERE vd_email = %s", (vd_email,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "A vendor with this email already exists"}), 400

    cur.execute("SELECT vd_phone FROM tbl_vendor")
    for row in cur.fetchall():
        existing_digits = "".join(filter(str.isdigit, str(row.get("vd_phone", "") or "")))
        if existing_digits == vd_phone_clean:
            cur.close()
            conn.close()
            return jsonify({"message": "A vendor with this phone number already exists"}), 400

    try:
        vd_lead_days = int(d.get("vd_lead_days", 0) or 0)
    except (TypeError, ValueError):
        vd_lead_days = 0
    vd_lead_days = max(0, min(730, vd_lead_days))
    try:
        cur.execute(
            """
            INSERT INTO tbl_vendor (vd_name, vd_phone, vd_email, vd_lead_days)
            VALUES (%s, %s, %s, %s)
            """,
            (vd_name, vd_phone, vd_email, vd_lead_days),
        )
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1054:
            cur.execute(
                "INSERT INTO tbl_vendor (vd_name, vd_phone, vd_email) VALUES (%s, %s, %s)",
                (vd_name, vd_phone, vd_email),
            )
        else:
            raise
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Vendor added"}), 201

@app.route("/admin/vendors/<int:vendor_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_vendor_detail(vendor_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        if request.method == "PUT":
            d = request.get_json(silent=True) or {}
            vd_name = d.get("vd_name", "").strip()
            vd_phone = d.get("vd_phone", "").strip()
            vd_email = d.get("vd_email", "").strip()
            
            if not all([vd_name, vd_phone, vd_email]):
                return jsonify({"message": "vd_name, vd_phone, vd_email required"}), 400

            try:
                vd_lead_days = int(d.get("vd_lead_days", 0) or 0)
            except (TypeError, ValueError):
                vd_lead_days = 0
            vd_lead_days = max(0, min(730, vd_lead_days))
            
            # Validate phone
            vd_phone_clean = "".join(filter(str.isdigit, str(vd_phone)))
            if len(vd_phone_clean) < 10 or len(vd_phone_clean) > 15:
                return jsonify({"message": "Phone number must be valid (10-15 digits)"}), 400
            
            # Check for duplicate vendor name (excluding current vendor)
            cur.execute("SELECT vd_id FROM tbl_vendor WHERE vd_name = %s AND vd_id != %s", (vd_name, vendor_id))
            if cur.fetchone():
                return jsonify({"message": "A vendor with this name already exists"}), 400
            
            # Check for duplicate email (excluding current vendor)
            cur.execute("SELECT vd_id FROM tbl_vendor WHERE vd_email = %s AND vd_id != %s", (vd_email, vendor_id))
            if cur.fetchone():
                return jsonify({"message": "A vendor with this email already exists"}), 400

            cur.execute("SELECT vd_id, vd_phone FROM tbl_vendor WHERE vd_id <> %s", (vendor_id,))
            for row in cur.fetchall():
                existing_digits = "".join(filter(str.isdigit, str(row.get("vd_phone", "") or "")))
                if existing_digits == vd_phone_clean:
                    return jsonify({"message": "A vendor with this phone number already exists"}), 400
            
            try:
                cur.execute(
                    """
                    UPDATE tbl_vendor
                    SET vd_name = %s, vd_phone = %s, vd_email = %s, vd_lead_days = %s
                    WHERE vd_id = %s
                    """,
                    (vd_name, vd_phone, vd_email, vd_lead_days, vendor_id),
                )
            except mysql.connector.Error as upd_err:
                if getattr(upd_err, "errno", None) == 1054:
                    cur.execute(
                        """
                        UPDATE tbl_vendor
                        SET vd_name = %s, vd_phone = %s, vd_email = %s
                        WHERE vd_id = %s
                        """,
                        (vd_name, vd_phone, vd_email, vendor_id),
                    )
                else:
                    raise
            conn.commit()
            return jsonify({"message": "Vendor updated"}), 200
        elif request.method == "DELETE":
            # Check if vendor has any purchases
            cur.execute("SELECT COUNT(*) as cnt FROM tbl_acquisition WHERE vendor_id = %s", (vendor_id,))
            result = cur.fetchone()
            if result and result['cnt'] > 0:
                return jsonify({"message": "Cannot delete vendor with existing purchases"}), 400
            cur.execute("DELETE FROM tbl_vendor WHERE vd_id = %s", (vendor_id,))
            conn.commit()
            return jsonify({"message": "Vendor deleted"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/admin/purchases", methods=["GET", "POST"])
@require_staff
def admin_purchases():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    
    if request.method == "GET":
        try:
            cur.execute("""
                SELECT a.*, v.vd_name, v.vd_lead_days, b.title as book_title, b.author
                FROM tbl_acquisition a
                JOIN tbl_vendor v ON a.vendor_id = v.vd_id
                LEFT JOIN tbl_books b ON a.book_id = b.book_id
                ORDER BY a.purchase_date DESC
            """)
            data = cur.fetchall()
        except Exception:
            cur.execute("SELECT * FROM tbl_acquisition")
            data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)
    
    # POST - Create new purchase(s)
    d = request.get_json(silent=True) or {}
    vendor_id = d.get("vendor_id")
    # Purchase date is recorded automatically by the server.
    # The client may still send purchase_date, but it is ignored.
    purchase_date = datetime.now().strftime("%Y-%m-%d")
    invoice_number = (d.get("invoice_number") or "").strip()
    items = d.get("items")

    book_id = d.get("book_id")
    try:
        quantity = int(d.get("quantity", 1) or 1)
    except (TypeError, ValueError):
        quantity = 1
    try:
        unit_price = float(d.get("unit_price", 0) or 0)
    except (TypeError, ValueError):
        unit_price = 0

    if (d.get("new_book_title") or "").strip():
        cur.close()
        conn.close()
        return jsonify(
            {
                "message": "New titles must be added from Book inventory first. This form only records purchases for books already in the catalog.",
            }
        ), 400

    if not vendor_id:
        cur.close()
        conn.close()
        return jsonify({"message": "Vendor is required"}), 400
    # purchase_date validation is not needed because we always set it above.

    cur.execute("SELECT vd_id FROM tbl_vendor WHERE vd_id = %s", (vendor_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Vendor does not exist"}), 400

    if not invoice_number:
        invoice_number = f"INV-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    # --- Multi-line order: several catalog titles, same vendor / date / invoice ---
    if items and isinstance(items, list) and len(items) > 0:
        normalized = []
        for it in items:
            bid = it.get("book_id")
            try:
                qty = int(it.get("quantity", 0) or 0)
            except (TypeError, ValueError):
                qty = 0
            try:
                up = float(it.get("unit_price", 0) or 0)
            except (TypeError, ValueError):
                up = 0
            if not bid or qty <= 0 or up <= 0:
                cur.close()
                conn.close()
                return jsonify(
                    {"message": "Each line needs a catalog book, quantity between 1 and 99999, and unit price greater than 0."}
                ), 400
            if qty > 99999:
                cur.close()
                conn.close()
                return jsonify({"message": "Quantity per line cannot exceed 99999."}), 400
            cur.execute("SELECT book_id FROM tbl_books WHERE book_id = %s", (bid,))
            if not cur.fetchone():
                cur.close()
                conn.close()
                return jsonify({"message": f"Book id {bid} does not exist."}), 400
            normalized.append((int(bid), qty, up))

        book_ids_in_order = [b for b, _, _ in normalized]
        if len(book_ids_in_order) != len(set(book_ids_in_order)):
            cur.close()
            conn.close()
            return jsonify(
                {"message": "Each book can appear only once per order. Combine quantities on one line."}
            ), 400

        try:
            conn.autocommit = False
            purchase_ids = []
            for bid, qty, up in normalized:
                tp = qty * up
                cur.execute(
                    """
                    INSERT INTO tbl_acquisition
                    (vendor_id, book_id, quantity, purchase_date, invoice_number,
                     unit_price, total_price, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
                    """,
                    (vendor_id, bid, qty, purchase_date, invoice_number, up, tp),
                )
                purchase_ids.append(cur.lastrowid)
                try:
                    cur.execute(
                        "UPDATE tbl_books SET price = %s WHERE book_id = %s",
                        (up, bid),
                    )
                except mysql.connector.Error:
                    pass
            conn.commit()
            cur.close()
            conn.close()
            return jsonify(
                {
                    "message": f"{len(purchase_ids)} line(s) logged on invoice {invoice_number}.",
                    "invoice_number": invoice_number,
                    "purchase_ids": purchase_ids,
                }
            ), 201
        except Exception as e:
            conn.rollback()
            cur.close()
            conn.close()
            return jsonify({"message": f"Error creating purchase: {str(e)}"}), 500

    # --- Single-line legacy: top-level book_id + quantity + unit_price (catalog only) ---
    if quantity <= 0:
        cur.close()
        conn.close()
        return jsonify({"message": "Quantity must be greater than 0"}), 400

    if unit_price <= 0:
        cur.close()
        conn.close()
        return jsonify({"message": "Unit price must be greater than 0"}), 400

    if not book_id:
        cur.close()
        conn.close()
        return jsonify(
            {"message": "Add at least one catalog book line (book, quantity, and unit price per line)."}
        ), 400

    cur.execute("SELECT book_id FROM tbl_books WHERE book_id = %s", (book_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Book does not exist"}), 400

    try:
        total_price = unit_price * quantity
        cur.execute(
            """
            INSERT INTO tbl_acquisition
            (vendor_id, book_id, quantity, purchase_date, invoice_number,
             unit_price, total_price, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending')
            """,
            (vendor_id, book_id, quantity, purchase_date, invoice_number, unit_price, total_price),
        )
        purchase_id = cur.lastrowid
        try:
            cur.execute(
                "UPDATE tbl_books SET price = %s WHERE book_id = %s",
                (unit_price, book_id),
            )
        except mysql.connector.Error:
            pass
        conn.commit()
        cur.close()
        conn.close()
        return jsonify(
            {
                "message": f"Purchase recorded. Invoice: {invoice_number}",
                "invoice_number": invoice_number,
                "purchase_id": purchase_id,
            }
        ), 201
    except Exception as e:
        conn.rollback()
        cur.close()
        conn.close()
        return jsonify({"message": f"Error creating purchase: {str(e)}"}), 500

@app.route("/admin/purchases/<int:purchase_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_update_purchase(purchase_id):
    """Update purchase status - mark as Received to update book stock"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    
    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        status = data.get("status")
        
        if not status:
            return jsonify({"message": "status required"}), 400
        
        try:
            # Get current purchase details
            cur.execute("SELECT * FROM tbl_acquisition WHERE acquisition_id = %s", (purchase_id,))
            purchase = cur.fetchone()
            
            if not purchase:
                return jsonify({"message": "Purchase not found"}), 404
            
            # If status is 'Received' and was not received before, update stock and create items
            if status == 'Received' and purchase.get('status') != 'Received':
                quantity = purchase['quantity']
                book_id = purchase['book_id']
                
                if book_id:
                    # Update book stock
                    cur.execute("""
                        UPDATE tbl_books
                        SET total_stock = total_stock + %s
                        WHERE book_id = %s
                    """, (quantity, book_id))
                    
                    from datetime import date
                    today = date.today().isoformat()
                    
                    # Get max book_no across ALL books (global sequential)
                    cur.execute("SELECT MAX(book_no) as max_acc FROM tbl_book_items")
                    row = cur.fetchone()
                    try:
                        max_acc = int(row['max_acc']) if row and row['max_acc'] else 1000
                    except (ValueError, TypeError):
                        max_acc = 1000
                    
                    # Create book items (copies) with sequential book_no
                    for i in range(quantity):
                        new_acc = max_acc + i + 1
                        cur.execute("""
                            INSERT INTO tbl_book_items (book_id, book_no, status, added_date)
                            VALUES (%s, %s, 'Available', %s)
                        """, (book_id, new_acc, today))
                    
                    conn.commit()
                    message = f"Purchase received. {quantity} books added to stock."
                else:
                    message = "Purchase status updated (no book linked)."
            else:
                message = f"Purchase status updated to {status}"
            
            # Update status in database
            cur.execute("UPDATE tbl_acquisition SET status = %s WHERE acquisition_id = %s", (status, purchase_id))
            conn.commit()
            
            return jsonify({"message": message}), 200
            
        except Exception as e:
            conn.rollback()
            return jsonify({"error": str(e)}), 500
        finally:
            cur.close()
            conn.close()
    
    elif request.method == "DELETE":
        try:
            conn.autocommit = False
            cur.execute("SELECT * FROM tbl_acquisition WHERE acquisition_id = %s", (purchase_id,))
            purchase = cur.fetchone()

            if not purchase:
                conn.rollback()
                return jsonify({"message": "Purchase not found"}), 404

            raw_st = purchase.get("status")
            if isinstance(raw_st, (bytes, bytearray)):
                raw_st = raw_st.decode(errors="ignore")
            st = (str(raw_st).strip().lower() if raw_st is not None else "") or "pending"

            # Pending / ordered / legacy empty: remove log line only (stock not yet applied)
            if st in ("pending", "ordered", ""):
                cur.execute("DELETE FROM tbl_acquisition WHERE acquisition_id = %s", (purchase_id,))
                conn.commit()
                return jsonify({"message": "Purchase removed"}), 200

            if st == "cancelled":
                cur.execute("DELETE FROM tbl_acquisition WHERE acquisition_id = %s", (purchase_id,))
                conn.commit()
                return jsonify({"message": "Purchase removed"}), 200

            if st == "received":
                book_id = purchase.get("book_id")
                try:
                    qty = int(purchase.get("quantity") or 0)
                except (TypeError, ValueError):
                    qty = 0
                if not book_id or qty <= 0:
                    conn.rollback()
                    return jsonify({"message": "Cannot remove this purchase (missing book or quantity)."}), 400

                cur.execute(
                    """
                    SELECT COUNT(*) AS c FROM tbl_book_items
                    WHERE book_id = %s AND status = 'Available'
                    """,
                    (book_id,),
                )
                avail_row = cur.fetchone() or {}
                try:
                    avail = int(avail_row.get("c", 0))
                except (TypeError, ValueError):
                    avail = 0
                if avail < qty:
                    conn.rollback()
                    return jsonify(
                        {
                            "message": "Cannot remove: not enough available copies on the shelf "
                            "(some may already be issued). Return those copies first or adjust stock."
                        }
                    ), 400

                cur.execute(
                    """
                    SELECT item_id FROM tbl_book_items
                    WHERE book_id = %s AND status = 'Available'
                    ORDER BY item_id DESC
                    LIMIT %s
                    """,
                    (book_id, qty),
                )
                item_ids = [r["item_id"] if isinstance(r, dict) else r[0] for r in cur.fetchall()]
                if len(item_ids) < qty:
                    conn.rollback()
                    return jsonify({"message": "Could not locate copies to remove."}), 400

                for iid in item_ids:
                    cur.execute("DELETE FROM tbl_book_items WHERE item_id = %s", (iid,))
                cur.execute(
                    """
                    UPDATE tbl_books
                    SET total_stock = GREATEST(0, COALESCE(total_stock, 0) - %s)
                    WHERE book_id = %s
                    """,
                    (qty, book_id),
                )
                cur.execute("DELETE FROM tbl_acquisition WHERE acquisition_id = %s", (purchase_id,))
                conn.commit()
                return jsonify({"message": "Purchase removed and stock adjusted."}), 200

            conn.rollback()
            return jsonify({"message": f"Cannot remove purchases with status: {raw_st}"}), 400

        except Exception as e:
            conn.rollback()
            return jsonify({"error": str(e)}), 500
        finally:
            cur.close()
            conn.close()

@app.route("/admin/policy", methods=["GET", "PUT"])
@require_admin
def admin_policy():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute("SELECT * FROM tbl_policy")
        rows = cur.fetchall()
        out = {}
        for r in rows:
            key = (r.get("policy_type") or "").strip().lower().replace(" ", "_")
            out[key] = r.get("policy_value") or r.get("policy_description") or ""
        cur.close()
        conn.close()
        return jsonify(out)
    d = request.get_json(silent=True) or {}
    for key in ["borrow_limit", "fine_per_day", "loan_period_days"]:
        val = d.get(key)
        if val is None:
            continue
        ptype = key.replace("_", " ").title()
        cur.execute("SELECT policy_id FROM tbl_policy WHERE policy_type = %s", (ptype,))
        row = cur.fetchone()
        try:
            if row:
                cur.execute("UPDATE tbl_policy SET policy_value = %s WHERE policy_id = %s", (str(val), row["policy_id"]))
            else:
                cur.execute("INSERT INTO tbl_policy (policy_type, policy_value) VALUES (%s, %s)", (ptype, str(val)))
        except Exception:
            cur.execute("SELECT policy_id FROM tbl_policy WHERE policy_type = %s", (ptype,))
            r2 = cur.fetchone()
            if r2:
                cur.execute("UPDATE tbl_policy SET policy_description = %s WHERE policy_id = %s", (str(val), r2["policy_id"]))
            else:
                cur.execute("INSERT INTO tbl_policy (policy_type, policy_description) VALUES (%s, %s)", (ptype, str(val)))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Policy updated"}), 200

# ---------- STAFF ROUTES ----------

@app.route("/staff/search-student", methods=["GET"])
@require_staff
def staff_search_student():
    query = request.args.get("query")
    if not query:
        return jsonify([])
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT student_id, fname, lname, email, phone, roll_number, course
        FROM tbl_students
        WHERE student_id LIKE %s OR email LIKE %s OR roll_number LIKE %s OR fname LIKE %s
    """, (f"%{query}%", f"%{query}%", f"%{query}%", f"%{query}%"))
    data = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(data)

@app.route("/staff/check-eligibility/<int:student_id>", methods=["GET"])
@require_staff
def staff_check_eligibility(student_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    
    # Get policies
    cur.execute("SELECT policy_type, policy_value FROM tbl_policy")
    policies = {row['policy_type'].lower().replace(' ', '_'): row['policy_value'] for row in cur.fetchall()}
    borrow_limit = int(policies.get('borrow_limit', 3))
    
    cur.execute("SELECT log_id FROM tbl_students WHERE student_id = %s", (student_id,))
    _stu = cur.fetchone()
    _login_id = int(_stu["log_id"]) if _stu and _stu.get("log_id") is not None else int(student_id)
    
    # Check current issues (tbl_issue.user_id may be log_id or student_id)
    active_count = _student_active_loan_count(cur, _login_id, student_id)
    
    # Check unpaid fines
    cur.execute("SELECT SUM(amount) as total_fine FROM tbl_fine f JOIN tbl_issue i ON f.issue_id = i.issue_id WHERE i.student_id = %s AND f.status = 'Unpaid'", (student_id,))
    unpaid_fine = float(cur.fetchone()['total_fine'] or 0)
    
    # Check overdue books
    overdue_count = _student_overdue_count(cur, _login_id, student_id)
    
    cur.close()
    conn.close()
    
    eligible = active_count < borrow_limit and unpaid_fine <= 0 and overdue_count <= 0
    
    reasons = []
    if active_count >= borrow_limit: reasons.append(f"Reached borrow limit ({borrow_limit})")
    if unpaid_fine > 0: reasons.append(f"Unpaid fines: ₹{unpaid_fine}")
    if overdue_count > 0: reasons.append(f"Has {overdue_count} overdue book(s)")
    
    return jsonify({
        "eligible": eligible,
        "active_count": active_count,
        "borrow_limit": borrow_limit,
        "unpaid_fine": unpaid_fine,
        "overdue_count": overdue_count,
        "reasons": reasons
    })

@app.route("/staff/issue-book", methods=["POST"])
@require_staff
def staff_issue_book():
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id") or data.get("user_id")
    book_id = data.get("book_id")
    request_id = data.get("request_id")
    item_id = data.get("item_id")  # Optional: specific book item
    
    if not student_id or not book_id:
        return jsonify({"message": "Missing student_id/user_id or book_id"}), 400
        
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    
    # Verify book availability
    cur.execute("SELECT total_stock FROM tbl_books WHERE book_id = %s", (book_id,))
    book = cur.fetchone()
    if not book or book['total_stock'] <= 0:
        cur.close()
        conn.close()
        return jsonify({"message": "Book out of stock"}), 400
        
    # Get loan period from policy
    cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
    p_row = cur.fetchone()
    loan_days = int(p_row['policy_value']) if p_row and p_row['policy_value'] else 14
    
    issue_date = datetime.now()
    due_date = issue_date + timedelta(days=loan_days)
    
    try:
        # Resolve physical copy and its library book_no (globally unique per copy).
        item = None
        if item_id:
            cur.execute(
                """
                SELECT item_id, book_no FROM tbl_book_items
                WHERE item_id = %s AND book_id = %s AND status = 'Available'
                """,
                (item_id, book_id),
            )
            item = cur.fetchone()
        else:
            cur.execute(
                """
                SELECT item_id, book_no FROM tbl_book_items
                WHERE book_id = %s AND status = 'Available' LIMIT 1
                """,
                (book_id,),
            )
            item = cur.fetchone()
        item_id = item["item_id"] if item else None
        book_no = item.get("book_no") if item else None
        if not item_id:
            cur.close()
            conn.close()
            return jsonify({"message": "No available copy to issue"}), 400

        # Insert into tbl_issue with consistent column name (user_id)
        cur.execute(
            """
            INSERT INTO tbl_issue (user_id, book_id, item_id, book_no, issue_date, due_date, status)
            VALUES (%s, %s, %s, %s, %s, %s, 'Issued')
            """,
            (student_id, book_id, item_id, book_no, issue_date, due_date),
        )
        
        issue_id = cur.lastrowid
        _flag_issue_issued_notify_pending(cur, issue_id)
        
        # Update book stock
        cur.execute("UPDATE tbl_books SET total_stock = total_stock - 1 WHERE book_id = %s", (book_id,))
        
        # Update specific book item if available
        if item_id:
            cur.execute("UPDATE tbl_book_items SET status = 'Issued' WHERE item_id = %s", (item_id,))
        
        # If this issue fulfills a request, update the request status
        if request_id:
            cur.execute("UPDATE tbl_book_requests SET status = 'Issued' WHERE request_id = %s", (request_id,))
        else:
            cur.execute(
                """
                UPDATE tbl_book_requests
                SET status = 'Issued'
                WHERE student_id = %s AND book_id = %s
                  AND LOWER(TRIM(COALESCE(status, ''))) = 'approved'
                """,
                (student_id, book_id),
            )
        
        conn.commit()
        return jsonify({
            "message": "Book issued successfully",
            "due_date": due_date.strftime("%Y-%m-%d"),
            "issue_id": issue_id,
            "book_no": book_no,
        }), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/active-issues", methods=["GET"])
@require_staff
def staff_active_issues():
    query = request.args.get("query")
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    
    sql = """
        SELECT i.issue_id, i.issue_date, i.due_date, i.status,
               COALESCE(i.book_no, bi.book_no) AS book_no,
               b.title, b.author, b.book_id,
               s.fname, s.lname, s.roll_number, s.student_id
        FROM tbl_issue i
        JOIN tbl_books b ON i.book_id = b.book_id
        LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
        JOIN tbl_students s ON (
            s.student_id = i.user_id
            OR s.log_id = i.user_id
            OR (i.student_id IS NOT NULL AND s.student_id = i.student_id)
        )
        WHERE i.status IN ('Issued', 'Overdue')
    """
    params = []
    if query:
        sql += " AND (s.roll_number LIKE %s OR s.email LIKE %s OR b.title LIKE %s)"
        params = [f"%{query}%", f"%{query}%", f"%{query}%"]
        
    cur.execute(sql, params)
    data = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(data)

@app.route("/staff/return-book", methods=["POST"])
@require_staff
def staff_return_book():
    data = request.get_json(silent=True) or {}
    issue_id = data.get("issue_id")
    remarks = data.get("remarks", "")
    if not issue_id:
        return jsonify({"message": "issue_id required"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    cur.execute(
        "SELECT book_id, due_date, item_id, status, student_id, user_id FROM tbl_issue WHERE issue_id = %s",
        (issue_id,),
    )
    issue = cur.fetchone()
    if not issue:
        cur.close()
        conn.close()
        return jsonify({"message": "Issue record not found"}), 404

    if (issue.get("status") or "").strip().lower() == "returned":
        cur.close()
        conn.close()
        return jsonify({"message": "This book is already marked as returned."}), 400

    try:
        fine_amount, _ = internal_calculate_fine(int(issue_id), cur)
        return_date = datetime.now()

        cur.execute(
            """
            INSERT INTO tbl_return (issue_id, return_date, remarks)
            VALUES (%s, %s, %s)
            """,
            (issue_id, return_date.strftime("%Y-%m-%d %H:%M:%S"), remarks),
        )
        return_id = cur.lastrowid

        cur.execute("SHOW COLUMNS FROM tbl_issue")
        issue_cols = {str(c.get("Field") or "").lower() for c in cur.fetchall()}
        set_parts = ["status = 'Returned'", "return_date = %s"]
        update_params = [return_date.strftime("%Y-%m-%d %H:%M:%S")]
        if "fine_amount" in issue_cols:
            set_parts.append("fine_amount = %s")
            update_params.append(fine_amount)
        if "notification_seen" in issue_cols:
            set_parts.append("notification_seen = 0")
        update_params.append(issue_id)
        cur.execute(
            f"UPDATE tbl_issue SET {', '.join(set_parts)} WHERE issue_id = %s",
            tuple(update_params),
        )

        if fine_amount > 0:
            _insert_fine_unpaid(cur, int(issue_id), return_id, fine_amount)

        if issue.get("item_id"):
            cur.execute(
                "UPDATE tbl_book_items SET status = 'Available' WHERE item_id = %s",
                (issue["item_id"],),
            )

        cur.execute(
            "UPDATE tbl_books SET total_stock = total_stock + 1 WHERE book_id = %s",
            (issue["book_id"],),
        )

        stu_tbl_id = _resolve_student_table_id_from_issue_row(cur, issue)
        _finalize_book_request_after_return(cur, stu_tbl_id, issue.get("book_id"))

        conn.commit()
        return jsonify(
            {
                "message": "Book returned successfully",
                "fine_amount": fine_amount,
                "overdue": fine_amount > 0,
            }
        ), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/fines", methods=["GET"])
@require_staff
def staff_get_fines():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Summary stats (match ENUM / any casing)
        cur.execute(
            "SELECT COALESCE(SUM(amount),0) AS total FROM tbl_fine WHERE LOWER(TRIM(status)) = 'unpaid'"
        )
        total_unpaid = float(cur.fetchone()["total"])
        cur.execute(
            "SELECT COALESCE(SUM(amount),0) AS total FROM tbl_fine WHERE LOWER(TRIM(status)) = 'paid'"
        )
        total_paid = float(cur.fetchone()["total"])
        cur.execute("SELECT COUNT(*) AS c FROM tbl_fine WHERE LOWER(TRIM(status)) = 'unpaid'")
        unpaid_count = int(cur.fetchone()["c"])

        # List: one row per tbl_fine. Use LEFT JOIN for issue/books — INNER JOINs dropped rows when
        # return_id was orphan, issue_id/book_id missing, or book row deleted (summary still counted tbl_fine).
        _fine_list_sql_with_issue_col = """
                SELECT
                    f.fine_id,
                    f.amount,
                    f.status,
                    i.issue_date,
                    i.due_date,
                    COALESCE(r.return_date, i.return_date) AS return_date,
                    COALESCE(b.title, '(Book unavailable)') AS book_title,
                    COALESCE(i.book_no, bi.book_no) AS book_no,
                    COALESCE(
                        NULLIF(TRIM(s.fname), ''),
                        SUBSTRING_INDEX(TRIM(COALESCE(lo.name, 'Member')), ' ', 1),
                        'Member'
                    ) AS fname,
                    COALESCE(
                        NULLIF(TRIM(s.lname), ''),
                        CASE
                            WHEN LOCATE(' ', TRIM(COALESCE(lo.name, ''))) > 0
                            THEN TRIM(SUBSTRING_INDEX(TRIM(lo.name), ' ', -1))
                            ELSE ''
                        END,
                        ''
                    ) AS lname,
                    COALESCE(NULLIF(TRIM(s.roll_number), ''), '—') AS roll_number,
                    COALESCE(NULLIF(TRIM(s.email), ''), NULLIF(TRIM(lo.email), ''), '') AS email
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                LEFT JOIN tbl_students s ON (
                    (i.student_id IS NOT NULL AND s.student_id = i.student_id)
                    OR (s.log_id IS NOT NULL AND s.log_id = i.user_id)
                    OR (s.student_id = i.user_id)
                )
                LEFT JOIN login lo ON lo.login_id = i.user_id
                ORDER BY
                    CASE LOWER(TRIM(f.status)) WHEN 'unpaid' THEN 0 ELSE 1 END,
                    COALESCE(r.return_date, i.return_date) DESC,
                    f.fine_id DESC
        """
        _fine_list_sql_legacy_fine = """
                SELECT
                    f.fine_id,
                    f.amount,
                    f.status,
                    i.issue_date,
                    i.due_date,
                    COALESCE(r.return_date, i.return_date) AS return_date,
                    COALESCE(b.title, '(Book unavailable)') AS book_title,
                    COALESCE(i.book_no, bi.book_no) AS book_no,
                    COALESCE(
                        NULLIF(TRIM(s.fname), ''),
                        SUBSTRING_INDEX(TRIM(COALESCE(lo.name, 'Member')), ' ', 1),
                        'Member'
                    ) AS fname,
                    COALESCE(
                        NULLIF(TRIM(s.lname), ''),
                        CASE
                            WHEN LOCATE(' ', TRIM(COALESCE(lo.name, ''))) > 0
                            THEN TRIM(SUBSTRING_INDEX(TRIM(lo.name), ' ', -1))
                            ELSE ''
                        END,
                        ''
                    ) AS lname,
                    COALESCE(NULLIF(TRIM(s.roll_number), ''), '—') AS roll_number,
                    COALESCE(NULLIF(TRIM(s.email), ''), NULLIF(TRIM(lo.email), ''), '') AS email
                FROM tbl_fine f
                LEFT JOIN tbl_return r ON f.return_id = r.return_id
                LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                LEFT JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                LEFT JOIN tbl_students s ON (
                    (i.student_id IS NOT NULL AND s.student_id = i.student_id)
                    OR (s.log_id IS NOT NULL AND s.log_id = i.user_id)
                    OR (s.student_id = i.user_id)
                )
                LEFT JOIN login lo ON lo.login_id = i.user_id
                ORDER BY CASE LOWER(TRIM(f.status)) WHEN 'unpaid' THEN 0 ELSE 1 END,
                    COALESCE(r.return_date, i.return_date) DESC,
                    f.fine_id DESC
        """
        try:
            cur.execute(_fine_list_sql_with_issue_col)
        except mysql.connector.Error as qerr:
            if getattr(qerr, "errno", None) != 1054:
                raise
            cur.execute(_fine_list_sql_legacy_fine)
        data = cur.fetchall()
        status_q = (request.args.get("status") or "all").strip().lower()
        if status_q in ("unpaid", "paid"):
            data = [
                row
                for row in data
                if str(row.get("status") or "").strip().lower() == status_q
            ]
        cur.close()
        conn.close()
        return jsonify(
            {
                "fines": data,
                "summary": {
                    "total_unpaid": total_unpaid,
                    "total_paid": total_paid,
                    "unpaid_count": unpaid_count,
                },
            }
        )
    except Exception as e:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass
        return jsonify({"error": str(e)}), 500

@app.route("/staff/pay-fine", methods=["POST"])
@require_staff
def staff_pay_fine():
    data = request.get_json(silent=True) or {}
    fine_id = data.get("fine_id")
    if not fine_id:
        return jsonify({"message": "fine_id required"}), 400
    
    conn = get_db()
    cur = conn.cursor()
    try:
        try:
            cur.execute(
                "UPDATE tbl_fine SET status = 'Paid', paid_date = NOW() WHERE fine_id = %s",
                (fine_id,),
            )
        except mysql.connector.Error as ex:
            if getattr(ex, "errno", None) == 1054:
                cur.execute("UPDATE tbl_fine SET status = 'Paid' WHERE fine_id = %s", (fine_id,))
            else:
                raise
        try:
            cur.execute(
                "UPDATE tbl_fine SET stu_notify_fine_paid = 1 WHERE fine_id = %s AND LOWER(TRIM(status)) = 'paid'",
                (fine_id,),
            )
        except mysql.connector.Error as ex2:
            if getattr(ex2, "errno", None) != 1054:
                raise
        conn.commit()
    except Exception as e:
        conn.rollback()
        cur.close()
        conn.close()
        return jsonify({"message": str(e)}), 500
    cur.close()
    conn.close()
    return jsonify({"message": "Fine marked as paid"})

@app.route("/staff/reports/circulation", methods=["GET"])
@require_staff
def staff_report_circulation():
    data = request.args
    date_str = data.get("date") or datetime.now().strftime("%Y-%m-%d")

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    rate = _fine_per_day_from_cursor(cur)

    cur.execute(
        """
        SELECT i.issue_id, i.issue_date, i.due_date, i.status, i.fine_amount,
               b.title, b.author,
               COALESCE(i.book_no, bi.book_no) AS book_no,
               s.fname, s.lname, s.email, s.roll_number
        FROM tbl_issue i
        JOIN tbl_books b ON i.book_id = b.book_id
        LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
        """
        + _STAFF_ISSUE_STUDENT_JOIN
        + """
        WHERE DATE(i.issue_date) = %s
        ORDER BY i.issue_date ASC
        """,
        (date_str,),
    )
    issues = cur.fetchall()

    cur.execute(
        """
        SELECT i.issue_id, i.issue_date, i.return_date, i.due_date, i.status, i.fine_amount,
               b.title, b.author,
               COALESCE(i.book_no, bi.book_no) AS book_no,
               s.fname, s.lname, s.email, s.roll_number
        FROM tbl_issue i
        JOIN tbl_books b ON i.book_id = b.book_id
        LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
        """
        + _STAFF_ISSUE_STUDENT_JOIN
        + """
        WHERE DATE(i.return_date) = %s
        ORDER BY i.return_date ASC
        """,
        (date_str,),
    )
    returns = cur.fetchall()

    cur.close()
    conn.close()
    return jsonify({"issues": issues, "returns": returns, "fine_per_day": rate})

@app.route("/staff/reports/overdue", methods=["GET"])
@require_staff
def staff_report_overdue():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    rate = _fine_per_day_from_cursor(cur)
    cur.execute(
        """
        SELECT i.issue_id, i.issue_date, i.due_date, i.status,
               b.title, b.author,
               COALESCE(i.book_no, bi.book_no) AS book_no,
               s.fname, s.lname, s.email, s.roll_number
        FROM tbl_issue i
        JOIN tbl_books b ON i.book_id = b.book_id
        LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
        """
        + _STAFF_ISSUE_STUDENT_JOIN
        + """
        WHERE i.status IN ('Issued', 'Overdue') AND i.due_date < NOW()
        ORDER BY i.due_date ASC
        """
    )
    rows = cur.fetchall()
    for o in rows:
        days = _days_past_due(o.get("due_date"))
        o["days_overdue"] = days
        o["est_fine"] = round(days * rate, 2)
    cur.close()
    conn.close()
    return jsonify({"rows": rows, "fine_per_day": rate})


@app.route("/staff/reports/active-loans", methods=["GET"])
@require_staff
def staff_report_active_loans():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT i.issue_id, i.issue_date, i.due_date, i.status,
               b.title, b.author, b.book_id,
               COALESCE(i.book_no, bi.book_no) AS book_no,
               s.fname, s.lname, s.email, s.roll_number
        FROM tbl_issue i
        JOIN tbl_books b ON i.book_id = b.book_id
        LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
        """
        + _STAFF_ISSUE_STUDENT_JOIN
        + """
        WHERE i.status IN ('Issued', 'Overdue')
        ORDER BY i.due_date ASC
        """
    )
    rows = cur.fetchall()
    today = date_cls.today()
    for r in rows:
        due = r.get("due_date")
        if due and hasattr(due, "date"):
            d = due.date()
        elif isinstance(due, date_cls):
            d = due
        else:
            d = None
        if d:
            r["days_until_due"] = (d - today).days
        else:
            r["days_until_due"] = None
    cur.close()
    conn.close()
    return jsonify(rows)


def _try_report_exports():
    try:
        import report_exports as rex
        return rex
    except ImportError:
        return None


@app.route("/staff/reports/export", methods=["GET"])
@require_staff
def staff_reports_export():
    rex = _try_report_exports()
    if not rex:
        return jsonify({"error": "Export not available: install openpyxl and reportlab."}), 500

    fmt = (request.args.get("format") or "xlsx").lower()
    report = (request.args.get("report") or "circulation").lower()
    date_str = request.args.get("date") or datetime.now().strftime("%Y-%m-%d")
    rng_from, rng_to = _date_range_from_request()

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    def _pdf(buf, name):
        return send_file(buf, as_attachment=True, download_name=name, mimetype="application/pdf")

    def _xlsx(buf, name):
        return send_file(
            buf,
            as_attachment=True,
            download_name=name,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    try:
        rate = _fine_per_day_from_cursor(cur)

        if report == "summary":
            pairs = []
            cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE DATE(issue_date) = %s", (date_str,))
            pairs.append((f"Issues on {date_str}", cur.fetchone()["c"]))
            cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE DATE(return_date) = %s", (date_str,))
            pairs.append((f"Returns on {date_str}", cur.fetchone()["c"]))
            cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued','Overdue')")
            pairs.append(("Active loans", cur.fetchone()["c"]))
            cur.execute(
                "SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued','Overdue') AND due_date < NOW()"
            )
            pairs.append(("Overdue loans", cur.fetchone()["c"]))
            cur.execute("SELECT COALESCE(SUM(amount),0) as s FROM tbl_fine WHERE status='Unpaid'")
            pairs.append(("Unpaid fines total (₹)", round(float(cur.fetchone()["s"]), 2)))
            cur.execute("SELECT COUNT(*) as c FROM tbl_fine WHERE status='Unpaid'")
            pairs.append(("Unpaid fine records", cur.fetchone()["c"]))
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_requests WHERE status = 'Pending'")
            pairs.append(("Pending book requests", cur.fetchone()["c"]))
            if fmt == "pdf":
                buf = rex.pdf_key_values(
                    "Staff library snapshot",
                    pairs,
                    subtitle=f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                )
                return _pdf(buf, f"staff_summary_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet(
                [{"title": "Summary", "headers": ["Metric", "Value"], "rows": [list(p) for p in pairs]}]
            )
            return _xlsx(buf, f"staff_summary_{date_str}.xlsx")

        if report == "overdue":
            cur.execute(
                """
                SELECT i.issue_id, i.due_date, b.title, b.author,
                       COALESCE(i.book_no, bi.book_no) AS book_no,
                       s.fname, s.lname, s.email, s.roll_number
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                """
                + _STAFF_ISSUE_STUDENT_JOIN
                + """
                WHERE i.status IN ('Issued', 'Overdue') AND i.due_date < NOW()
                ORDER BY i.due_date ASC
                """
            )
            rows = cur.fetchall()
            headers = [
                "Student",
                "Email",
                "Roll",
                "Book",
                "Author",
                "Book #",
                "Due date",
                "Days overdue",
                f"Est. fine (₹{rate}/day)",
            ]
            data_rows = []
            for o in rows:
                due = o.get("due_date")
                days = _days_past_due(due)
                data_rows.append(
                    [
                        f"{o.get('fname', '')} {o.get('lname', '')}".strip(),
                        o.get("email") or "",
                        o.get("roll_number") or "",
                        o.get("title") or "",
                        o.get("author") or "",
                        o.get("book_no") if o.get("book_no") is not None else "",
                        rex.cell_str(due),
                        days,
                        round(days * rate, 2),
                    ]
                )
            sub = f"Count: {len(rows)} · Policy ₹{rate}/day · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Overdue loans", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_overdue_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Overdue", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_overdue_{date_str}.xlsx")

        if report == "active_loans":
            cur.execute(
                """
                SELECT i.issue_id, i.issue_date, i.due_date, i.status, b.title, b.author,
                       COALESCE(i.book_no, bi.book_no) AS book_no,
                       s.fname, s.lname, s.email, s.roll_number
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                """
                + _STAFF_ISSUE_STUDENT_JOIN
                + """
                WHERE i.status IN ('Issued', 'Overdue')
                ORDER BY i.due_date ASC
                """
            )
            rows = cur.fetchall()
            headers = ["Student", "Email", "Roll", "Book", "Author", "Book #", "Issued", "Due", "Status"]
            data_rows = [
                [
                    f"{o.get('fname', '')} {o.get('lname', '')}".strip(),
                    o.get("email") or "",
                    o.get("roll_number") or "",
                    o.get("title") or "",
                    o.get("author") or "",
                    o.get("book_no") if o.get("book_no") is not None else "",
                    rex.cell_str(o.get("issue_date")),
                    rex.cell_str(o.get("due_date")),
                    o.get("status") or "",
                ]
                for o in rows
            ]
            sub = f"Active loans: {len(rows)} · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Active loans", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_active_loans_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Active loans", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_active_loans_{date_str}.xlsx")

        # Filtered borrowers report for staff:
        # who borrowed books under category/subcategory/book filters for the selected date range.
        if report in ("borrowed_books", "book_borrowers", "borrowers_by_book"):
            try:
                cat_id = request.args.get("category_id", "").strip()
                subcat_id = request.args.get("subcat_id", "").strip()
                book_id = request.args.get("book_id", "").strip()

                def _maybe_int(v: str):
                    if not v:
                        return None
                    try:
                        return int(v)
                    except Exception:
                        return None

                cat_id_i = _maybe_int(cat_id)
                subcat_id_i = _maybe_int(subcat_id)
                book_id_i = _maybe_int(book_id)

                # Base where clause: date range on issue_date (borrow time).
                where = []
                params = []
                if rng_from and rng_to:
                    where.append("CAST(i.issue_date AS DATE) BETWEEN %s AND %s")
                    params.extend([rng_from, rng_to])
                else:
                    where.append("CAST(i.issue_date AS DATE) = %s")
                    params.append(date_str)

                if cat_id_i is not None:
                    where.append("c.cat_id = %s")
                    params.append(cat_id_i)
                if subcat_id_i is not None:
                    where.append("sc.subcat_id = %s")
                    params.append(subcat_id_i)
                if book_id_i is not None:
                    where.append("i.book_id = %s")
                    params.append(book_id_i)

                where_sql = " AND ".join(where) if where else "1=1"

                cur.execute(
                    f"""
                    SELECT
                        COALESCE(c.cat_name, '') AS category,
                        COALESCE(sc.subcat_name, '') AS subcategory,
                        COALESCE(b.title, '') AS book_title,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        COALESCE(CONCAT(s.fname, ' ', s.lname), '') AS borrower,
                        COALESCE(s.email, '') AS email,
                        i.issue_id,
                        i.status AS issue_status,
                        DATE_FORMAT(i.issue_date, '%Y-%m-%d') AS issue_date,
                        DATE_FORMAT(r.return_date, '%Y-%m-%d') AS return_date,
                        -- Some DBs may not have fine_amount on tbl_issue; always return 0.
                        0 AS fine_amount
                    FROM tbl_issue i
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    LEFT JOIN tbl_subcategory sc ON b.subcat_id = sc.subcat_id
                    LEFT JOIN tbl_category c ON sc.cat_id = c.cat_id
                    LEFT JOIN tbl_students s ON (
                        s.student_id = i.student_id
                        OR s.log_id = i.user_id
                        OR s.student_id = i.user_id
                    )
                    LEFT JOIN tbl_return r ON r.issue_id = i.issue_id
                    WHERE {where_sql}
                    ORDER BY c.cat_name, sc.subcat_name, b.title, i.issue_date DESC, i.issue_id DESC
                    """,
                    tuple(params),
                )

                rows = cur.fetchall()
                headers = [
                    "Category",
                    "Subcategory",
                    "Book title",
                    "Book #",
                    "Borrower",
                    "Email",
                    "Issue date",
                    "Status",
                    "Return date",
                    "Fine",
                ]
                data_rows = [
                    [
                        r.get("category") or "",
                        r.get("subcategory") or "",
                        r.get("book_title") or "",
                        r.get("book_no") if r.get("book_no") is not None else "",
                        r.get("borrower") or "",
                        r.get("email") or "",
                        r.get("issue_date") or "",
                        r.get("issue_status") or "",
                        r.get("return_date") or "",
                        r.get("fine_amount") if r.get("fine_amount") is not None else "",
                    ]
                    for r in rows
                ]

                stamp = datetime.now().strftime("%Y%m%d_%H%M")
                filt = f"cat={cat_id_i or 'all'} subcat={subcat_id_i or 'all'} book={book_id_i or 'all'}"
                subtitle = f"{rng_from or date_str} → {rng_to or date_str} · {len(data_rows)} row(s) · {filt}"

                if fmt == "json":
                    return jsonify(
                        {"headers": headers, "rows": data_rows, "subtitle": subtitle, "row_count": len(data_rows)}
                    )

                if fmt == "pdf":
                    buf = rex.pdf_table("Book borrowers (filtered)", headers, data_rows, subtitle=subtitle)
                    return _pdf(buf, f"staff_book_borrowers_{stamp}.pdf")

                buf = rex.xlsx_multi_sheet([{"title": "Book borrowers", "headers": headers, "rows": data_rows}])
                return _xlsx(buf, f"staff_book_borrowers_{stamp}.xlsx")
            except Exception as ex:
                app.logger.exception("borrowed_books export failed: %s", ex)
                return jsonify({"error": "Unhandled Exception", "details": str(ex)}), 500

        if report == "fines":
            fine_rows = []
            try:
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, f.status, i.due_date,
                           COALESCE(r.return_date, i.return_date) AS ret_dt,
                           b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.roll_number, s.email
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    """
                    + _STAFF_ISSUE_STUDENT_JOIN
                    + """
                    WHERE f.status = 'Unpaid'
                    ORDER BY f.fine_id DESC
                    """
                )
                fine_rows = cur.fetchall()
            except mysql.connector.Error as qe:
                if getattr(qe, "errno", None) != 1054:
                    raise
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, f.status, i.due_date, r.return_date AS ret_dt,
                           b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.roll_number, s.email
                    FROM tbl_fine f
                    JOIN tbl_return r ON f.return_id = r.return_id
                    JOIN tbl_issue i ON r.issue_id = i.issue_id
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    """
                    + _STAFF_ISSUE_STUDENT_JOIN
                    + """
                    WHERE f.status = 'Unpaid'
                    ORDER BY f.fine_id DESC
                    """
                )
                fine_rows = cur.fetchall()
            headers = ["Fine ID", "Student", "Email", "Roll", "Book", "Book #", "Due", "Returned", "Amount (₹)", "Status"]
            data_rows = [
                [
                    fr.get("fine_id"),
                    f"{fr.get('fname', '')} {fr.get('lname', '')}".strip(),
                    fr.get("email") or "",
                    fr.get("roll_number") or "",
                    fr.get("title") or "",
                    fr.get("book_no") if fr.get("book_no") is not None else "",
                    rex.cell_str(fr.get("due_date")),
                    rex.cell_str(fr.get("ret_dt")),
                    fr.get("amount"),
                    fr.get("status") or "",
                ]
                for fr in fine_rows
            ]
            sub = f"Unpaid fines: {len(fine_rows)} · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Unpaid fines", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_fines_unpaid_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Unpaid fines", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_fines_unpaid_{date_str}.xlsx")

        if report == "vendors":
            try:
                cur.execute(
                    """
                    SELECT vd_id, vd_name, vd_phone, vd_email, vd_lead_days, status
                    FROM tbl_vendor
                    ORDER BY vd_name
                    """
                )
            except mysql.connector.Error as ve:
                if getattr(ve, "errno", None) != 1054:
                    raise
                cur.execute(
                    """
                    SELECT vd_id, vd_name, vd_phone, vd_email, status
                    FROM tbl_vendor
                    ORDER BY vd_name
                    """
                )
            vrows = cur.fetchall()
            if vrows and "vd_lead_days" in vrows[0]:
                headers = ["ID", "Name", "Phone", "Email", "Lead days", "Status"]
                data_rows = [
                    [
                        r.get("vd_id"),
                        r.get("vd_name") or "",
                        r.get("vd_phone") or "",
                        r.get("vd_email") or "",
                        r.get("vd_lead_days"),
                        r.get("status") or "",
                    ]
                    for r in vrows
                ]
            else:
                headers = ["ID", "Name", "Phone", "Email", "Status"]
                data_rows = [
                    [
                        r.get("vd_id"),
                        r.get("vd_name") or "",
                        r.get("vd_phone") or "",
                        r.get("vd_email") or "",
                        r.get("status") or "",
                    ]
                    for r in vrows
                ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} vendors · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Vendors", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_vendors_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Vendors", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_vendors_{stamp}.xlsx")

        if report == "purchases":
            cur.execute(
                """
                SELECT a.acquisition_id, a.vendor_id, v.vd_name, a.book_id,
                       b.title AS book_title, b.author AS book_author,
                       a.quantity, a.purchase_date, a.invoice_number,
                       a.unit_price, a.total_price, a.status
                FROM tbl_acquisition a
                JOIN tbl_vendor v ON a.vendor_id = v.vd_id
                LEFT JOIN tbl_books b ON a.book_id = b.book_id
                ORDER BY a.purchase_date DESC, a.acquisition_id DESC
                """
            )
            prows = cur.fetchall()
            hdr = [
                "Acquisition ID",
                "Vendor ID",
                "Vendor",
                "Book ID",
                "Title",
                "Author",
                "Qty",
                "Purchase date",
                "Invoice",
                "Unit price",
                "Total",
                "Status",
            ]
            data_rows = [
                [
                    p.get("acquisition_id"),
                    p.get("vendor_id"),
                    p.get("vd_name") or "",
                    p.get("book_id"),
                    p.get("book_title") or "",
                    p.get("book_author") or "",
                    p.get("quantity"),
                    rex.cell_str(p.get("purchase_date")),
                    p.get("invoice_number") or "",
                    p.get("unit_price"),
                    p.get("total_price"),
                    p.get("status") or "",
                ]
                for p in prows
            ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} line(s) · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Purchases / acquisitions", hdr, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_purchases_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Purchases", "headers": hdr, "rows": data_rows}])
            return _xlsx(buf, f"staff_purchases_{stamp}.xlsx")

        if report == "categories":
            cur.execute("SELECT cat_id, cat_name FROM tbl_category ORDER BY cat_name")
            crows = cur.fetchall()
            headers = ["ID", "Category"]
            data_rows = [[r.get("cat_id"), r.get("cat_name") or ""] for r in crows]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} rows · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Categories", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_categories_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Categories", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_categories_{stamp}.xlsx")

        if report == "subjects":
            cur.execute(
                """
                SELECT s.subcat_id, s.subcat_name, c.cat_id, c.cat_name
                FROM tbl_subcategory s
                JOIN tbl_category c ON s.cat_id = c.cat_id
                ORDER BY c.cat_name, s.subcat_name
                """
            )
            srows = cur.fetchall()
            headers = ["Subject ID", "Subject", "Category ID", "Category"]
            data_rows = [
                [r.get("subcat_id"), r.get("subcat_name") or "", r.get("cat_id"), r.get("cat_name") or ""]
                for r in srows
            ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} rows · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Subjects (subcategories)", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_subjects_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Subjects", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_subjects_{stamp}.xlsx")

        if report == "ejournals":
            try:
                cur.execute(
                    """
                    SELECT j.ejournal_id, j.title, j.link, j.description,
                           s.subcat_name, c.cat_name, j.added_date
                    FROM tbl_ejournal j
                    LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
                    LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                    ORDER BY j.added_date DESC
                    """
                )
            except mysql.connector.Error as je:
                if getattr(je, "errno", None) != 1054:
                    raise
                cur.execute(
                    """
                    SELECT j.ejournal_id, j.title, j.link, j.description,
                           s.subcat_name, c.cat_name
                    FROM tbl_ejournal j
                    LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
                    LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                    ORDER BY j.title
                    """
                )
            jrows = cur.fetchall()
            if jrows and "added_date" in jrows[0]:
                headers = ["ID", "Title", "Link", "Description", "Subject", "Category", "Added"]
                data_rows = [
                    [
                        r.get("ejournal_id"),
                        r.get("title") or "",
                        r.get("link") or "",
                        (r.get("description") or "")[:500],
                        r.get("subcat_name") or "",
                        r.get("cat_name") or "",
                        rex.cell_str(r.get("added_date")),
                    ]
                    for r in jrows
                ]
            else:
                headers = ["ID", "Title", "Link", "Description", "Subject", "Category"]
                data_rows = [
                    [
                        r.get("ejournal_id"),
                        r.get("title") or "",
                        r.get("link") or "",
                        (r.get("description") or "")[:500],
                        r.get("subcat_name") or "",
                        r.get("cat_name") or "",
                    ]
                    for r in jrows
                ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} journals · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("E-journals", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_ejournals_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "E-journals", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_ejournals_{stamp}.xlsx")

        if report == "policy":
            try:
                cur.execute(
                    "SELECT policy_type, policy_value, policy_description FROM tbl_policy ORDER BY policy_type"
                )
            except mysql.connector.Error as pe:
                if getattr(pe, "errno", None) != 1054:
                    raise
                cur.execute("SELECT policy_type, policy_value FROM tbl_policy ORDER BY policy_type")
            prows = cur.fetchall()
            if prows and "policy_description" in prows[0]:
                headers = ["Policy", "Value", "Description"]
                data_rows = [
                    [
                        r.get("policy_type") or "",
                        r.get("policy_value") or "",
                        (r.get("policy_description") or "")[:300],
                    ]
                    for r in prows
                ]
            else:
                headers = ["Policy", "Value"]
                data_rows = [[r.get("policy_type") or "", r.get("policy_value") or ""] for r in prows]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Library policy", headers, data_rows, subtitle=sub)
                return _pdf(buf, f"staff_policy_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Policy", "headers": headers, "rows": data_rows}])
            return _xlsx(buf, f"staff_policy_{stamp}.xlsx")

        if report == "books":
            cur.execute(
                """
                SELECT b.book_id, b.title, b.author, b.isbn, b.total_stock, s.subcat_name, c.cat_name
                FROM tbl_books b
                JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                JOIN tbl_category c ON s.cat_id = c.cat_id
                ORDER BY b.title
                """
            )
            books = cur.fetchall()
            rows = [
                [
                    b.get("book_id"),
                    b.get("title"),
                    b.get("author"),
                    b.get("isbn"),
                    b.get("cat_name"),
                    b.get("subcat_name"),
                    b.get("total_stock"),
                ]
                for b in books
            ]
            headers = ["ID", "Title", "Author", "ISBN", "Category", "Subject", "Stock"]
            if fmt == "pdf":
                buf = rex.pdf_table("Book inventory", headers, rows)
                return _pdf(buf, f"staff_books_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Books", "headers": headers, "rows": rows}])
            return _xlsx(buf, f"staff_books_inventory_{date_str}.xlsx")

        if report == "users":
            students = []
            staff_list = []
            try:
                cur.execute(
                    """
                    SELECT s.student_id, s.fname, s.lname, s.email, s.roll_number, s.course,
                           COALESCE(l.active, 1) as active
                    FROM tbl_students s
                    JOIN login l ON s.log_id = l.login_id
                    ORDER BY s.lname, s.fname
                    """
                )
                students = cur.fetchall()
            except Exception:
                pass
            try:
                cur.execute(
                    """
                    SELECT st.staff_id, st.fname, st.lname, st.email, st.designation,
                           COALESCE(l.active, 1) as active
                    FROM tbl_staff st
                    LEFT JOIN login l ON st.log_id = l.login_id
                    ORDER BY st.lname, st.fname
                    """
                )
                staff_list = cur.fetchall()
            except Exception:
                pass
            stu_rows = [
                [s.get("roll_number"), s.get("fname"), s.get("lname"), s.get("email"), s.get("course"), "Yes" if s.get("active") else "No"]
                for s in students
            ]
            st_rows = [
                [s.get("staff_id"), s.get("fname"), s.get("lname"), s.get("email"), s.get("designation"), "Yes" if s.get("active") else "No"]
                for s in staff_list
            ]
            if fmt == "pdf":
                buf = rex.pdf_table(
                    "Students",
                    ["Roll", "First", "Last", "Email", "Course", "Active"],
                    stu_rows,
                    subtitle="Staff directory: use Excel export for full staff sheet.",
                )
                return _pdf(buf, f"staff_users_students_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet(
                [
                    {"title": "Students", "headers": ["Roll", "First", "Last", "Email", "Course", "Active"], "rows": stu_rows},
                    {"title": "Staff", "headers": ["Staff ID", "First", "Last", "Email", "Designation", "Active"], "rows": st_rows},
                ]
            )
            return _xlsx(buf, f"staff_users_{date_str}.xlsx")

        if report == "issued":
            cur.execute(
                """
                SELECT
                  i.issue_id,
                  i.issue_date,
                  i.due_date,
                  i.return_date,
                  i.status,
                  i.fine_amount,
                  b.title AS book_name,
                  b.author,
                  COALESCE(l.name, CONCAT(s.fname, ' ', s.lname)) AS user_name,
                  COALESCE(l.email, s.email) AS email
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON i.student_id = s.student_id
                LEFT JOIN login l ON (s.log_id = l.login_id OR i.user_id = l.login_id)
                ORDER BY i.issue_date DESC
                LIMIT 2000
                """
            )
            issued = cur.fetchall()
            rows = [
                [
                    i.get("issue_id"),
                    i.get("user_name"),
                    i.get("email"),
                    i.get("book_name"),
                    i.get("author"),
                    rex.cell_str(i.get("issue_date")),
                    rex.cell_str(i.get("due_date")),
                    rex.cell_str(i.get("return_date")),
                    i.get("status"),
                    i.get("fine_amount"),
                ]
                for i in issued
            ]
            headers = ["Issue ID", "Member", "Email", "Book", "Author", "Issued", "Due", "Returned", "Status", "Fine"]
            if fmt == "pdf":
                buf = rex.pdf_table("Issue / return register", headers, rows)
                return _pdf(buf, f"staff_issued_{date_str}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Issued", "headers": headers, "rows": rows}])
            return _xlsx(buf, f"staff_issue_register_{date_str}.xlsx")

        if report == "activity":
            activities = []
            act_label = f"{rng_from}_to_{rng_to}" if rng_from and rng_to else "recent"
            act_cap = 2000 if rng_from and rng_to else 400
            try:
                if rng_from and rng_to:
                    cur.execute(
                        """
                        SELECT 'ISSUE' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d') ELSE '-' END as dt,
                               COALESCE(i.status, '') as status
                        FROM tbl_issue i
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        WHERE DATE(i.issue_date) BETWEEN %s AND %s
                        ORDER BY i.issue_date DESC
                        LIMIT 1500
                        """,
                        (rng_from, rng_to),
                    )
                else:
                    cur.execute(
                        """
                        SELECT 'ISSUE' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d') ELSE '-' END as dt,
                               COALESCE(i.status, '') as status
                        FROM tbl_issue i
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        ORDER BY i.issue_date DESC LIMIT 300
                        """
                    )
                activities.extend(cur.fetchall())
            except Exception:
                pass
            try:
                if rng_from and rng_to:
                    cur.execute(
                        """
                        SELECT 'RETURN' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d') ELSE '-' END as dt,
                               'Returned' as status
                        FROM tbl_return r
                        JOIN tbl_issue i ON r.issue_id = i.issue_id
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        WHERE DATE(r.return_date) BETWEEN %s AND %s
                        ORDER BY r.return_date DESC
                        LIMIT 1500
                        """,
                        (rng_from, rng_to),
                    )
                else:
                    cur.execute(
                        """
                        SELECT 'RETURN' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d') ELSE '-' END as dt,
                               'Returned' as status
                        FROM tbl_return r
                        JOIN tbl_issue i ON r.issue_id = i.issue_id
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        ORDER BY r.return_date DESC LIMIT 300
                        """
                    )
                activities.extend(cur.fetchall())
            except Exception:
                pass

            # Requests (student book requests) to match the staff UI activity log.
            try:
                if rng_from and rng_to:
                    cur.execute(
                        """
                        SELECT 'REQUEST' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               COALESCE(
                                   DATE_FORMAT(req.request_date, '%Y-%m-%d'),
                                   DATE_FORMAT(NOW(), '%Y-%m-%d')
                               ) as dt,
                               COALESCE(req.status, 'Pending') as status
                        FROM tbl_book_requests req
                        LEFT JOIN tbl_books b ON req.book_id = b.book_id
                        LEFT JOIN tbl_students s ON req.student_id = s.student_id
                        WHERE DATE(req.request_date) BETWEEN %s AND %s
                        ORDER BY req.request_date DESC
                        LIMIT 1500
                        """,
                        (rng_from, rng_to),
                    )
                else:
                    cur.execute(
                        """
                        SELECT 'REQUEST' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               COALESCE(
                                   DATE_FORMAT(req.request_date, '%Y-%m-%d'),
                                   DATE_FORMAT(NOW(), '%Y-%m-%d')
                               ) as dt,
                               COALESCE(req.status, 'Pending') as status
                        FROM tbl_book_requests req
                        LEFT JOIN tbl_books b ON req.book_id = b.book_id
                        LEFT JOIN tbl_students s ON req.student_id = s.student_id
                        ORDER BY req.request_date DESC
                        LIMIT 300
                        """
                    )
                activities.extend(cur.fetchall())
            except Exception:
                pass

            activities.sort(key=lambda x: str(x.get("dt") or ""), reverse=True)
            activities = activities[:act_cap]
            rows = [
                [a.get("type"), a.get("title"), a.get("user_name"), a.get("dt"), a.get("status")]
                for a in activities
            ]
            headers = ["Type", "Book", "Member", "Date", "Status"]
            pdf_title = f"Activity {act_label}" if rng_from and rng_to else "Recent activity"
            safe_name = act_label.replace("/", "-")
            if fmt == "pdf":
                buf = rex.pdf_table(pdf_title, headers, rows)
                return _pdf(buf, f"staff_activity_{safe_name}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Activity", "headers": headers, "rows": rows}])
            return _xlsx(buf, f"staff_activity_{safe_name}.xlsx")

        if report == "book_requests":
            cur.execute(
                """
                SELECT
                  r.request_id,
                  r.request_date,
                  r.status,
                  r.pickup_deadline,
                  r.picked_up_date,
                  r.remarks,
                  b.title,
                  b.author,
                  s.fname,
                  s.lname,
                  s.roll_number,
                  COALESCE(t.token_value, r.pickup_token) AS token_value,
                  COALESCE(t.expiry_date, r.pickup_deadline) AS token_expiry,
                  COALESCE(
                    t.status,
                    CASE
                      WHEN r.status = 'Picked_up' THEN 'Used'
                      WHEN r.status = 'Expired' THEN 'Expired'
                      WHEN r.status IN ('Rejected', 'Cancelled') THEN 'Expired'
                      WHEN r.pickup_deadline IS NOT NULL AND r.pickup_deadline < CURDATE() THEN 'Expired'
                      WHEN r.pickup_token IS NOT NULL THEN 'Active'
                      ELSE NULL
                    END
                  ) AS token_status,
                  COALESCE(
                    (SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = r.book_id AND bi.status = 'Available'),
                    0
                  ) AS available_copies,
                  COALESCE(
                    (SELECT SUM(f.amount)
                       FROM tbl_fine f
                       JOIN tbl_issue i ON f.issue_id = i.issue_id
                      WHERE f.status = 'Unpaid' AND i.student_id = r.student_id),
                    0
                  ) AS unpaid_fines
                FROM tbl_book_requests r
                JOIN tbl_books b ON r.book_id = b.book_id
                JOIN tbl_students s ON r.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON r.request_id = t.request_id
                ORDER BY r.request_date DESC
                """
            )
            br = cur.fetchall()
            hdr = [
                "Request ID",
                "Student",
                "Roll",
                "Book",
                "Author",
                "Request date",
                "Status",
                "Pickup deadline",
                "Token",
                "Token status",
                "Picked up",
                "Remarks",
                "Unpaid fines",
                "Avail. copies",
            ]
            rows = []
            for r in br:
                rows.append(
                    [
                        r.get("request_id"),
                        f"{r.get('fname') or ''} {r.get('lname') or ''}".strip(),
                        r.get("roll_number") or "",
                        r.get("title") or "",
                        r.get("author") or "",
                        rex.cell_str(r.get("request_date")),
                        r.get("status") or "",
                        rex.cell_str(r.get("pickup_deadline")),
                        r.get("token_value") or "",
                        r.get("token_status") or "",
                        rex.cell_str(r.get("picked_up_date")),
                        r.get("remarks") or "",
                        r.get("unpaid_fines") if r.get("unpaid_fines") is not None else "",
                        r.get("available_copies"),
                    ]
                )
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            if fmt == "pdf":
                buf = rex.pdf_table(
                    "Book requests (full history)",
                    hdr,
                    rows,
                    subtitle=f"Exported {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                )
                return _pdf(buf, f"staff_book_requests_{stamp}.pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Book requests", "headers": hdr, "rows": rows}])
            return _xlsx(buf, f"staff_book_requests_{stamp}.xlsx")

        if report == "circulation":
            cur.execute(
                """
                SELECT i.issue_id, i.issue_date, i.status, b.title, b.author,
                       COALESCE(i.book_no, bi.book_no) AS book_no,
                       s.fname, s.lname, s.email, s.roll_number
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                """
                + _STAFF_ISSUE_STUDENT_JOIN
                + """
                WHERE DATE(i.issue_date) = %s
                ORDER BY i.issue_date ASC
                """,
                (date_str,),
            )
            issues = cur.fetchall()
            cur.execute(
                """
                SELECT i.issue_id, i.return_date, i.fine_amount, b.title, b.author,
                       COALESCE(i.book_no, bi.book_no) AS book_no,
                       s.fname, s.lname, s.email, s.roll_number
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                """
                + _STAFF_ISSUE_STUDENT_JOIN
                + """
                WHERE DATE(i.return_date) = %s
                ORDER BY i.return_date ASC
                """,
                (date_str,),
            )
            returns = cur.fetchall()

            if fmt == "pdf":
                pdf_rows = []
                for i in issues:
                    pdf_rows.append(
                        [
                            "Issue",
                            f"{i.get('fname', '')} {i.get('lname', '')}".strip(),
                            i.get("roll_number") or "",
                            i.get("email") or "",
                            i.get("title") or "",
                            i.get("book_no") if i.get("book_no") is not None else "",
                            rex.cell_str(i.get("issue_date")),
                            i.get("status") or "",
                            "",
                        ]
                    )
                for r in returns:
                    pdf_rows.append(
                        [
                            "Return",
                            f"{r.get('fname', '')} {r.get('lname', '')}".strip(),
                            r.get("roll_number") or "",
                            r.get("email") or "",
                            r.get("title") or "",
                            r.get("book_no") if r.get("book_no") is not None else "",
                            rex.cell_str(r.get("return_date")),
                            r.get("status") or "",
                            r.get("fine_amount") if r.get("fine_amount") is not None else "",
                        ]
                    )
                headers = ["Type", "Borrower", "Roll", "Email", "Book", "Book #", "When", "Loan status", "Fine ₹"]
                buf = rex.pdf_table(
                    f"Daily circulation ({date_str})",
                    headers,
                    pdf_rows,
                    subtitle=f"Issues: {len(issues)} · Returns: {len(returns)} · {datetime.now().strftime('%H:%M')}",
                )
                return _pdf(buf, f"staff_circulation_{date_str}.pdf")

            issue_headers = ["Borrower", "Roll", "Email", "Book", "Author", "Book #", "Issue time", "Status"]
            issue_rows = [
                [
                    f"{i.get('fname', '')} {i.get('lname', '')}".strip(),
                    i.get("roll_number") or "",
                    i.get("email") or "",
                    i.get("title") or "",
                    i.get("author") or "",
                    i.get("book_no") if i.get("book_no") is not None else "",
                    rex.cell_str(i.get("issue_date")),
                    i.get("status") or "",
                ]
                for i in issues
            ]
            ret_headers = ["Borrower", "Roll", "Email", "Book", "Author", "Book #", "Return time", "Fine ₹"]
            ret_rows = [
                [
                    f"{r.get('fname', '')} {r.get('lname', '')}".strip(),
                    r.get("roll_number") or "",
                    r.get("email") or "",
                    r.get("title") or "",
                    r.get("author") or "",
                    r.get("book_no") if r.get("book_no") is not None else "",
                    rex.cell_str(r.get("return_date")),
                    r.get("fine_amount") if r.get("fine_amount") is not None else "",
                ]
                for r in returns
            ]
            buf = rex.xlsx_multi_sheet(
                [
                    {"title": "Issues", "headers": issue_headers, "rows": issue_rows},
                    {"title": "Returns", "headers": ret_headers, "rows": ret_rows},
                ]
            )
            return _xlsx(buf, f"staff_circulation_{date_str}.xlsx")

        return jsonify({"error": f"Unknown report type: {report}"}), 400
    finally:
        cur.close()
        conn.close()


@app.route("/admin/reports/export", methods=["GET"])
@require_admin
def admin_reports_export():
    rex = _try_report_exports()
    if not rex:
        return jsonify({"error": "Export not available: install openpyxl and reportlab."}), 500

    fmt = (request.args.get("format") or "xlsx").lower()
    report = (request.args.get("report") or "summary").lower()
    date_str = request.args.get("date") or datetime.now().strftime("%Y-%m-%d")
    rng_from, rng_to = _date_range_from_request()

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        if report == "summary":
            stats = {}
            try:
                cur.execute("SELECT COUNT(*) as c FROM tbl_book_items")
                stats["Physical copies (items)"] = cur.fetchone()["c"]
            except Exception:
                stats["Physical copies (items)"] = ""
            try:
                cur.execute("SELECT COUNT(*) as c FROM tbl_students")
                stats["Students"] = cur.fetchone()["c"]
            except Exception:
                stats["Students"] = ""
            try:
                cur.execute("SELECT COUNT(*) as c FROM tbl_staff")
                stats["Staff"] = cur.fetchone()["c"]
            except Exception:
                stats["Staff"] = ""
            try:
                cur.execute("SELECT COUNT(*) as c FROM tbl_issue WHERE status IN ('Issued','Overdue')")
                stats["Active loans"] = cur.fetchone()["c"]
            except Exception:
                stats["Active loans"] = ""
            try:
                cur.execute("SELECT COUNT(*) as c FROM tbl_ejournal")
                stats["E-journals"] = cur.fetchone()["c"]
            except Exception:
                stats["E-journals"] = ""
            try:
                cur.execute("SELECT COALESCE(SUM(amount),0) as s FROM tbl_fine WHERE status = 'Paid'")
                stats["Fines collected"] = float(cur.fetchone()["s"] or 0)
            except Exception:
                stats["Fines collected"] = ""
            pairs = list(stats.items())
            if fmt == "pdf":
                buf = rex.pdf_key_values("Library summary", pairs, subtitle=f"As of {datetime.now().strftime('%Y-%m-%d %H:%M')}")
                return send_file(buf, as_attachment=True, download_name="admin_summary.pdf", mimetype="application/pdf")
            buf = rex.xlsx_multi_sheet(
                [{"title": "Summary", "headers": ["Metric", "Value"], "rows": pairs}]
            )
            return send_file(
                buf,
                as_attachment=True,
                download_name="admin_summary.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "circulation":
            circ_label = f"{rng_from}_to_{rng_to}" if rng_from and rng_to else date_str
            if rng_from and rng_to:
                cur.execute(
                    """
                    SELECT i.issue_id, i.issue_date, i.status, b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.email
                    FROM tbl_issue i
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    JOIN tbl_students s ON i.user_id = s.student_id
                    WHERE DATE(i.issue_date) BETWEEN %s AND %s
                    """,
                    (rng_from, rng_to),
                )
                issues = cur.fetchall()
                cur.execute(
                    """
                    SELECT i.issue_id, r.return_date, i.fine_amount, b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.email
                    FROM tbl_return r
                    JOIN tbl_issue i ON r.issue_id = i.issue_id
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    JOIN tbl_students s ON i.user_id = s.student_id
                    WHERE DATE(r.return_date) BETWEEN %s AND %s
                    """,
                    (rng_from, rng_to),
                )
                returns = cur.fetchall()
            else:
                cur.execute(
                    """
                    SELECT i.issue_id, i.issue_date, i.status, b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.email
                    FROM tbl_issue i
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    JOIN tbl_students s ON i.user_id = s.student_id
                    WHERE DATE(i.issue_date) = %s
                    """,
                    (date_str,),
                )
                issues = cur.fetchall()
                cur.execute(
                    """
                    SELECT i.issue_id, i.return_date, i.fine_amount, b.title,
                           COALESCE(i.book_no, bi.book_no) AS book_no,
                           s.fname, s.lname, s.email
                    FROM tbl_issue i
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    JOIN tbl_students s ON i.user_id = s.student_id
                    WHERE DATE(i.return_date) = %s
                    """,
                    (date_str,),
                )
                returns = cur.fetchall()
            issue_rows = [
                [
                    f"{i.get('fname', '')} {i.get('lname', '')}".strip(),
                    i.get("email") or "",
                    i.get("title") or "",
                    i.get("book_no") if i.get("book_no") is not None else "",
                    rex.cell_str(i.get("issue_date")),
                    i.get("status") or "",
                ]
                for i in issues
            ]
            ret_rows = [
                [
                    f"{r.get('fname', '')} {r.get('lname', '')}".strip(),
                    r.get("email") or "",
                    r.get("title") or "",
                    r.get("book_no") if r.get("book_no") is not None else "",
                    rex.cell_str(r.get("return_date")),
                    r.get("fine_amount") if r.get("fine_amount") is not None else "",
                ]
                for r in returns
            ]
            if fmt == "pdf":
                pdf_rows = []
                for i in issues:
                    pdf_rows.append(
                        [
                            "Issue",
                            f"{i.get('fname', '')} {i.get('lname', '')}".strip(),
                            i.get("email") or "",
                            i.get("title") or "",
                            i.get("book_no") if i.get("book_no") is not None else "",
                            rex.cell_str(i.get("issue_date")),
                            "",
                        ]
                    )
                for r in returns:
                    pdf_rows.append(
                        [
                            "Return",
                            f"{r.get('fname', '')} {r.get('lname', '')}".strip(),
                            r.get("email") or "",
                            r.get("title") or "",
                            r.get("book_no") if r.get("book_no") is not None else "",
                            rex.cell_str(r.get("return_date")),
                            r.get("fine_amount") if r.get("fine_amount") is not None else "",
                        ]
                    )
                buf = rex.pdf_table(
                    f"Circulation {circ_label}",
                    ["Type", "Borrower", "Email", "Book", "Book #", "When", "Fine"],
                    pdf_rows,
                )
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_circulation_{circ_label.replace('/', '-')}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet(
                [
                    {"title": "Issues", "headers": ["Borrower", "Email", "Book", "Book #", "Issue time", "Status"], "rows": issue_rows},
                    {"title": "Returns", "headers": ["Borrower", "Email", "Book", "Book #", "Return time", "Fine"], "rows": ret_rows},
                ]
            )
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_circulation_{circ_label.replace('/', '-')}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        # Filtered borrowers report: who borrowed books under a category/subcategory/title filter.
        if report in ("borrowers_by_book", "borrowed_books", "book_borrowers"):
            try:
                cat_id = request.args.get("category_id", "").strip()
                subcat_id = request.args.get("subcat_id", "").strip()
                book_id = request.args.get("book_id", "").strip()

                def _maybe_int(v: str):
                    if not v:
                        return None
                    try:
                        return int(v)
                    except Exception:
                        return None

                cat_id_i = _maybe_int(cat_id)
                subcat_id_i = _maybe_int(subcat_id)
                book_id_i = _maybe_int(book_id)

                # Base where clause: date range on issue_date (borrow time).
                where = []
                params = []
                if rng_from and rng_to:
                    where.append("CAST(i.issue_date AS DATE) BETWEEN %s AND %s")
                    params.extend([rng_from, rng_to])
                else:
                    where.append("CAST(i.issue_date AS DATE) = %s")
                    params.append(date_str)

                if cat_id_i is not None:
                    where.append("c.cat_id = %s")
                    params.append(cat_id_i)
                if subcat_id_i is not None:
                    where.append("sc.subcat_id = %s")
                    params.append(subcat_id_i)
                if book_id_i is not None:
                    where.append("i.book_id = %s")
                    params.append(book_id_i)

                where_sql = " AND ".join(where) if where else "1=1"

                cur.execute(
                    f"""
                    SELECT
                        COALESCE(c.cat_name, '') AS category,
                        COALESCE(sc.subcat_name, '') AS subcategory,
                        COALESCE(b.title, '') AS book_title,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        COALESCE(CONCAT(s.fname, ' ', s.lname), '') AS borrower,
                        COALESCE(s.email, '') AS email,
                        i.issue_id,
                        i.status AS issue_status,
                        DATE_FORMAT(i.issue_date, '%Y-%m-%d') AS issue_date,
                        DATE_FORMAT(r.return_date, '%Y-%m-%d') AS return_date,
                        -- Some DBs may not have fine_amount on tbl_issue; always return 0.
                        0 AS fine_amount
                    FROM tbl_issue i
                    JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    LEFT JOIN tbl_subcategory sc ON b.subcat_id = sc.subcat_id
                    LEFT JOIN tbl_category c ON sc.cat_id = c.cat_id
                    LEFT JOIN tbl_students s ON (
                        s.student_id = i.student_id
                        OR s.log_id = i.user_id
                        OR s.student_id = i.user_id
                    )
                    LEFT JOIN tbl_return r ON r.issue_id = i.issue_id
                    WHERE {where_sql}
                    ORDER BY c.cat_name, sc.subcat_name, b.title, i.issue_date DESC, i.issue_id DESC
                    """,
                    tuple(params),
                )

                rows = cur.fetchall()
                headers = [
                    "Category",
                    "Subcategory",
                    "Book title",
                    "Book #",
                    "Borrower",
                    "Email",
                    "Issue date",
                    "Status",
                    "Return date",
                    "Fine",
                ]
                data_rows = [
                    [
                        r.get("category") or "",
                        r.get("subcategory") or "",
                        r.get("book_title") or "",
                        r.get("book_no") if r.get("book_no") is not None else "",
                        r.get("borrower") or "",
                        r.get("email") or "",
                        r.get("issue_date") or "",
                        r.get("issue_status") or "",
                        r.get("return_date") or "",
                        r.get("fine_amount") if r.get("fine_amount") is not None else "",
                    ]
                    for r in rows
                ]

                stamp = datetime.now().strftime("%Y%m%d_%H%M")
                filt = f"cat={cat_id_i or 'all'} subcat={subcat_id_i or 'all'} book={book_id_i or 'all'}"
                subtitle = f"{rng_from or date_str} → {rng_to or date_str} · {len(data_rows)} row(s) · {filt}"

                if fmt == "json":
                    return jsonify(
                        {
                            "headers": headers,
                            "rows": data_rows,
                            "subtitle": subtitle,
                            "row_count": len(data_rows),
                        }
                    )

                if fmt == "pdf":
                    buf = rex.pdf_table("Book borrowers (filtered)", headers, data_rows, subtitle=subtitle)
                    return send_file(buf, as_attachment=True, download_name=f"admin_book_borrowers_{stamp}.pdf", mimetype="application/pdf")

                buf = rex.xlsx_multi_sheet([{"title": "Book borrowers", "headers": headers, "rows": data_rows}])
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_book_borrowers_{stamp}.xlsx",
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            except Exception as ex:
                app.logger.exception("borrowed_books export failed: %s", ex)
                return jsonify({"error": "Unhandled Exception", "details": str(ex)}), 500

        if report == "overdue":
            cur.execute(
                """
                SELECT i.*, b.title, s.fname, s.lname, s.email, s.roll_number
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                JOIN tbl_students s ON i.user_id = s.student_id
                WHERE i.status = 'Issued' AND i.due_date < NOW()
                ORDER BY i.due_date ASC
                """
            )
            rows = cur.fetchall()
            data_rows = []
            for o in rows:
                due = o.get("due_date")
                days = _days_past_due(due)
                data_rows.append(
                    [
                        f"{o.get('fname', '')} {o.get('lname', '')}".strip(),
                        o.get("email") or "",
                        o.get("roll_number") or "",
                        o.get("title") or "",
                        rex.cell_str(due),
                        days,
                        days * 10,
                    ]
                )
            headers = ["Student", "Email", "Roll", "Book", "Due date", "Days overdue", "Est. fine"]
            if fmt == "pdf":
                buf = rex.pdf_table("Overdue loans", headers, data_rows)
                return send_file(buf, as_attachment=True, download_name="admin_overdue.pdf", mimetype="application/pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Overdue", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name="admin_overdue.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "users":
            students = []
            staff = []
            try:
                cur.execute(
                    """
                    SELECT s.student_id, s.fname, s.lname, s.email, s.roll_number, s.course,
                           COALESCE(l.active, 1) as active
                    FROM tbl_students s
                    JOIN login l ON s.log_id = l.login_id
                    ORDER BY s.lname, s.fname
                    """
                )
                students = cur.fetchall()
            except Exception:
                pass
            try:
                cur.execute(
                    """
                    SELECT st.staff_id, st.fname, st.lname, st.email, st.designation,
                           COALESCE(l.active, 1) as active
                    FROM tbl_staff st
                    LEFT JOIN login l ON st.log_id = l.login_id
                    ORDER BY st.lname, st.fname
                    """
                )
                staff = cur.fetchall()
            except Exception:
                pass
            stu_rows = [
                [s.get("roll_number"), s.get("fname"), s.get("lname"), s.get("email"), s.get("course"), "Yes" if s.get("active") else "No"]
                for s in students
            ]
            st_rows = [
                [s.get("staff_id"), s.get("fname"), s.get("lname"), s.get("email"), s.get("designation"), "Yes" if s.get("active") else "No"]
                for s in staff
            ]
            if fmt == "pdf":
                buf = rex.pdf_table(
                    "Students",
                    ["Roll", "First", "Last", "Email", "Course", "Active"],
                    stu_rows,
                    subtitle="Staff list on following pages not supported in single PDF; use Excel for full directory.",
                )
                return send_file(buf, as_attachment=True, download_name="admin_users_students.pdf", mimetype="application/pdf")
            buf = rex.xlsx_multi_sheet(
                [
                    {"title": "Students", "headers": ["Roll", "First", "Last", "Email", "Course", "Active"], "rows": stu_rows},
                    {"title": "Staff", "headers": ["Staff ID", "First", "Last", "Email", "Designation", "Active"], "rows": st_rows},
                ]
            )
            return send_file(
                buf,
                as_attachment=True,
                download_name="admin_users.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "books":
            cur.execute(
                """
                SELECT b.book_id, b.title, b.author, b.isbn, b.total_stock, s.subcat_name, c.cat_name
                FROM tbl_books b
                JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                JOIN tbl_category c ON s.cat_id = c.cat_id
                ORDER BY b.title
                """
            )
            books = cur.fetchall()
            rows = [
                [
                    b.get("book_id"),
                    b.get("title"),
                    b.get("author"),
                    b.get("isbn"),
                    b.get("cat_name"),
                    b.get("subcat_name"),
                    b.get("total_stock"),
                ]
                for b in books
            ]
            headers = ["ID", "Title", "Author", "ISBN", "Category", "Subject", "Stock"]
            if fmt == "pdf":
                buf = rex.pdf_table("Book inventory", headers, rows)
                return send_file(buf, as_attachment=True, download_name="admin_books.pdf", mimetype="application/pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Books", "headers": headers, "rows": rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name="admin_books_inventory.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "issued":
            cur.execute(
                """
                SELECT
                  i.issue_id,
                  i.issue_date,
                  i.due_date,
                  i.return_date,
                  i.status,
                  i.fine_amount,
                  b.title AS book_name,
                  b.author,
                  COALESCE(l.name, CONCAT(s.fname, ' ', s.lname)) AS user_name,
                  COALESCE(l.email, s.email) AS email
                FROM tbl_issue i
                JOIN tbl_books b ON i.book_id = b.book_id
                LEFT JOIN tbl_students s ON i.student_id = s.student_id
                LEFT JOIN login l ON (s.log_id = l.login_id OR i.user_id = l.login_id)
                ORDER BY i.issue_date DESC
                LIMIT 2000
                """
            )
            issued = cur.fetchall()
            rows = [
                [
                    i.get("issue_id"),
                    i.get("user_name"),
                    i.get("email"),
                    i.get("book_name"),
                    i.get("author"),
                    rex.cell_str(i.get("issue_date")),
                    rex.cell_str(i.get("due_date")),
                    rex.cell_str(i.get("return_date")),
                    i.get("status"),
                    i.get("fine_amount"),
                ]
                for i in issued
            ]
            headers = ["Issue ID", "Member", "Email", "Book", "Author", "Issued", "Due", "Returned", "Status", "Fine"]
            if fmt == "pdf":
                buf = rex.pdf_table("Issue / return register", headers, rows)
                return send_file(buf, as_attachment=True, download_name="admin_issued.pdf", mimetype="application/pdf")
            buf = rex.xlsx_multi_sheet([{"title": "Issued", "headers": headers, "rows": rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name="admin_issue_register.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "activity":
            activities = []
            act_label = f"{rng_from}_to_{rng_to}" if rng_from and rng_to else "recent"
            act_cap = 2000 if rng_from and rng_to else 400
            try:
                if rng_from and rng_to:
                    cur.execute(
                        """
                        SELECT 'ISSUE' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d') ELSE '-' END as dt,
                               COALESCE(i.status, '') as status
                        FROM tbl_issue i
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        WHERE DATE(i.issue_date) BETWEEN %s AND %s
                        ORDER BY i.issue_date DESC
                        LIMIT 1500
                        """,
                        (rng_from, rng_to),
                    )
                else:
                    cur.execute(
                        """
                        SELECT 'ISSUE' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN i.issue_date IS NOT NULL THEN DATE_FORMAT(i.issue_date, '%Y-%m-%d') ELSE '-' END as dt,
                               COALESCE(i.status, '') as status
                        FROM tbl_issue i
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        ORDER BY i.issue_date DESC LIMIT 300
                        """
                    )
                activities.extend(cur.fetchall())
            except Exception:
                pass
            try:
                if rng_from and rng_to:
                    cur.execute(
                        """
                        SELECT 'RETURN' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d') ELSE '-' END as dt,
                               'Returned' as status
                        FROM tbl_return r
                        JOIN tbl_issue i ON r.issue_id = i.issue_id
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        WHERE DATE(r.return_date) BETWEEN %s AND %s
                        ORDER BY r.return_date DESC
                        LIMIT 1500
                        """,
                        (rng_from, rng_to),
                    )
                else:
                    cur.execute(
                        """
                        SELECT 'RETURN' as type,
                               COALESCE(b.title, 'Unknown') as title,
                               COALESCE(CONCAT(s.fname, ' ', s.lname), 'Unknown') as user_name,
                               CASE WHEN r.return_date IS NOT NULL THEN DATE_FORMAT(r.return_date, '%Y-%m-%d') ELSE '-' END as dt,
                               'Returned' as status
                        FROM tbl_return r
                        JOIN tbl_issue i ON r.issue_id = i.issue_id
                        LEFT JOIN tbl_books b ON i.book_id = b.book_id
                        LEFT JOIN tbl_students s ON i.student_id = s.student_id OR i.user_id = s.log_id
                        ORDER BY r.return_date DESC LIMIT 300
                        """
                    )
                activities.extend(cur.fetchall())
            except Exception:
                pass
            activities.sort(key=lambda x: str(x.get("dt") or ""), reverse=True)
            activities = activities[:act_cap]
            rows = [
                [a.get("type"), a.get("title"), a.get("user_name"), a.get("dt"), a.get("status")]
                for a in activities
            ]
            headers = ["Type", "Book", "Member", "Date", "Status"]
            pdf_title = f"Activity {act_label}" if rng_from and rng_to else "Recent activity"
            safe_name = act_label.replace("/", "-")
            if fmt == "pdf":
                buf = rex.pdf_table(pdf_title, headers, rows)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_activity_{safe_name}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Activity", "headers": headers, "rows": rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_activity_{safe_name}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "book_requests":
            cur.execute(
                """
                SELECT
                  r.request_id,
                  r.request_date,
                  r.status,
                  r.pickup_deadline,
                  r.picked_up_date,
                  r.remarks,
                  b.title,
                  b.author,
                  s.fname,
                  s.lname,
                  s.roll_number,
                  COALESCE(t.token_value, r.pickup_token) AS token_value,
                  COALESCE(t.expiry_date, r.pickup_deadline) AS token_expiry,
                  COALESCE(
                    t.status,
                    CASE
                      WHEN r.status = 'Picked_up' THEN 'Used'
                      WHEN r.status = 'Expired' THEN 'Expired'
                      WHEN r.status IN ('Rejected', 'Cancelled') THEN 'Expired'
                      WHEN r.pickup_deadline IS NOT NULL AND r.pickup_deadline < CURDATE() THEN 'Expired'
                      WHEN r.pickup_token IS NOT NULL THEN 'Active'
                      ELSE NULL
                    END
                  ) AS token_status,
                  COALESCE(
                    (SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = r.book_id AND bi.status = 'Available'),
                    0
                  ) AS available_copies,
                  COALESCE(
                    (SELECT SUM(f.amount)
                       FROM tbl_fine f
                       JOIN tbl_issue i ON f.issue_id = i.issue_id
                      WHERE f.status = 'Unpaid' AND i.student_id = r.student_id),
                    0
                  ) AS unpaid_fines
                FROM tbl_book_requests r
                JOIN tbl_books b ON r.book_id = b.book_id
                JOIN tbl_students s ON r.student_id = s.student_id
                LEFT JOIN tbl_tokens t ON r.request_id = t.request_id
                ORDER BY r.request_date DESC
                """
            )
            br = cur.fetchall()
            hdr = [
                "Request ID",
                "Student",
                "Roll",
                "Book",
                "Author",
                "Request date",
                "Status",
                "Pickup deadline",
                "Token",
                "Token status",
                "Picked up",
                "Remarks",
                "Unpaid fines",
                "Avail. copies",
            ]
            rows = []
            for r in br:
                rows.append(
                    [
                        r.get("request_id"),
                        f"{r.get('fname') or ''} {r.get('lname') or ''}".strip(),
                        r.get("roll_number") or "",
                        r.get("title") or "",
                        r.get("author") or "",
                        rex.cell_str(r.get("request_date")),
                        r.get("status") or "",
                        rex.cell_str(r.get("pickup_deadline")),
                        r.get("token_value") or "",
                        r.get("token_status") or "",
                        rex.cell_str(r.get("picked_up_date")),
                        r.get("remarks") or "",
                        r.get("unpaid_fines") if r.get("unpaid_fines") is not None else "",
                        r.get("available_copies"),
                    ]
                )
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            if fmt == "pdf":
                buf = rex.pdf_table(
                    "Book requests (full history)",
                    hdr,
                    rows,
                    subtitle=f"Exported {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                )
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_book_requests_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Book requests", "headers": hdr, "rows": rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_book_requests_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "vendors":
            try:
                cur.execute(
                    """
                    SELECT vd_id, vd_name, vd_phone, vd_email, vd_lead_days, status
                    FROM tbl_vendor
                    ORDER BY vd_name
                    """
                )
            except mysql.connector.Error as ve:
                if getattr(ve, "errno", None) != 1054:
                    raise
                cur.execute(
                    """
                    SELECT vd_id, vd_name, vd_phone, vd_email, status
                    FROM tbl_vendor
                    ORDER BY vd_name
                    """
                )
            vrows = cur.fetchall()
            if vrows and "vd_lead_days" in vrows[0]:
                headers = ["ID", "Name", "Phone", "Email", "Lead days", "Status"]
                data_rows = [
                    [
                        r.get("vd_id"),
                        r.get("vd_name") or "",
                        r.get("vd_phone") or "",
                        r.get("vd_email") or "",
                        r.get("vd_lead_days"),
                        r.get("status") or "",
                    ]
                    for r in vrows
                ]
            else:
                headers = ["ID", "Name", "Phone", "Email", "Status"]
                data_rows = [
                    [
                        r.get("vd_id"),
                        r.get("vd_name") or "",
                        r.get("vd_phone") or "",
                        r.get("vd_email") or "",
                        r.get("status") or "",
                    ]
                    for r in vrows
                ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} vendors · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Vendors", headers, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_vendors_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Vendors", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_vendors_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "purchases":
            cur.execute(
                """
                SELECT a.acquisition_id, a.vendor_id, v.vd_name, a.book_id,
                       b.title AS book_title, b.author AS book_author,
                       a.quantity, a.purchase_date, a.invoice_number,
                       a.unit_price, a.total_price, a.status
                FROM tbl_acquisition a
                JOIN tbl_vendor v ON a.vendor_id = v.vd_id
                LEFT JOIN tbl_books b ON a.book_id = b.book_id
                ORDER BY a.purchase_date DESC, a.acquisition_id DESC
                """
            )
            prows = cur.fetchall()
            hdr = [
                "Acquisition ID",
                "Vendor ID",
                "Vendor",
                "Book ID",
                "Title",
                "Author",
                "Qty",
                "Purchase date",
                "Invoice",
                "Unit price",
                "Total",
                "Status",
            ]
            data_rows = [
                [
                    p.get("acquisition_id"),
                    p.get("vendor_id"),
                    p.get("vd_name") or "",
                    p.get("book_id"),
                    p.get("book_title") or "",
                    p.get("book_author") or "",
                    p.get("quantity"),
                    rex.cell_str(p.get("purchase_date")),
                    p.get("invoice_number") or "",
                    p.get("unit_price"),
                    p.get("total_price"),
                    p.get("status") or "",
                ]
                for p in prows
            ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} line(s) · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Purchases / acquisitions", hdr, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_purchases_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Purchases", "headers": hdr, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_purchases_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "categories":
            cur.execute("SELECT cat_id, cat_name FROM tbl_category ORDER BY cat_name")
            crows = cur.fetchall()
            headers = ["ID", "Category"]
            data_rows = [[r.get("cat_id"), r.get("cat_name") or ""] for r in crows]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} rows · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Categories", headers, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_categories_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Categories", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_categories_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "subjects":
            cur.execute(
                """
                SELECT s.subcat_id, s.subcat_name, c.cat_id, c.cat_name
                FROM tbl_subcategory s
                JOIN tbl_category c ON s.cat_id = c.cat_id
                ORDER BY c.cat_name, s.subcat_name
                """
            )
            srows = cur.fetchall()
            headers = ["Subject ID", "Subject", "Category ID", "Category"]
            data_rows = [
                [r.get("subcat_id"), r.get("subcat_name") or "", r.get("cat_id"), r.get("cat_name") or ""]
                for r in srows
            ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} rows · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Subjects (subcategories)", headers, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_subjects_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Subjects", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_subjects_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "ejournals":
            try:
                cur.execute(
                    """
                    SELECT j.ejournal_id, j.title, j.link, j.description,
                           s.subcat_name, c.cat_name, j.added_date
                    FROM tbl_ejournal j
                    LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
                    LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                    ORDER BY j.added_date DESC
                    """
                )
            except mysql.connector.Error as je:
                if getattr(je, "errno", None) != 1054:
                    raise
                cur.execute(
                    """
                    SELECT j.ejournal_id, j.title, j.link, j.description,
                           s.subcat_name, c.cat_name
                    FROM tbl_ejournal j
                    LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
                    LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                    ORDER BY j.title
                    """
                )
            jrows = cur.fetchall()
            if jrows and "added_date" in jrows[0]:
                headers = ["ID", "Title", "Link", "Description", "Subject", "Category", "Added"]
                data_rows = [
                    [
                        r.get("ejournal_id"),
                        r.get("title") or "",
                        r.get("link") or "",
                        (r.get("description") or "")[:500],
                        r.get("subcat_name") or "",
                        r.get("cat_name") or "",
                        rex.cell_str(r.get("added_date")),
                    ]
                    for r in jrows
                ]
            else:
                headers = ["ID", "Title", "Link", "Description", "Subject", "Category"]
                data_rows = [
                    [
                        r.get("ejournal_id"),
                        r.get("title") or "",
                        r.get("link") or "",
                        (r.get("description") or "")[:500],
                        r.get("subcat_name") or "",
                        r.get("cat_name") or "",
                    ]
                    for r in jrows
                ]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{len(data_rows)} journals · {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("E-journals", headers, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_ejournals_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "E-journals", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_ejournals_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "policy":
            try:
                cur.execute(
                    "SELECT policy_type, policy_value, policy_description FROM tbl_policy ORDER BY policy_type"
                )
            except mysql.connector.Error as pe:
                if getattr(pe, "errno", None) != 1054:
                    raise
                cur.execute("SELECT policy_type, policy_value FROM tbl_policy ORDER BY policy_type")
            prows = cur.fetchall()
            if prows and "policy_description" in prows[0]:
                headers = ["Policy", "Value", "Description"]
                data_rows = [
                    [
                        r.get("policy_type") or "",
                        r.get("policy_value") or "",
                        (r.get("policy_description") or "")[:300],
                    ]
                    for r in prows
                ]
            else:
                headers = ["Policy", "Value"]
                data_rows = [[r.get("policy_type") or "", r.get("policy_value") or ""] for r in prows]
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            sub = f"{datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if fmt == "pdf":
                buf = rex.pdf_table("Library policy", headers, data_rows, subtitle=sub)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"admin_policy_{stamp}.pdf",
                    mimetype="application/pdf",
                )
            buf = rex.xlsx_multi_sheet([{"title": "Policy", "headers": headers, "rows": data_rows}])
            return send_file(
                buf,
                as_attachment=True,
                download_name=f"admin_policy_{stamp}.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        if report == "member_activity":
            member_login = request.args.get("login_id", type=int)
            if not member_login:
                return jsonify({"error": "login_id is required"}), 400
            cur.execute("SELECT role FROM login WHERE login_id = %s", (member_login,))
            login_row = cur.fetchone()
            if not login_row:
                return jsonify({"error": "User not found"}), 404
            role = login_row.get("role") or ""
            safe_slug = f"login{member_login}"
            profile_pairs = []
            xlsx_sheets = []

            if role == "student":
                cur.execute("SELECT * FROM tbl_students WHERE log_id = %s", (member_login,))
                student = cur.fetchone()
                if not student:
                    return jsonify({"error": "Student record not found"}), 404
                sid = student["student_id"]
                fn = (student.get("fname") or "").strip()
                ln = (student.get("lname") or "").strip()
                safe_slug = f"{fn}_{ln}_{student.get('roll_number') or member_login}".replace(" ", "_")[:80]

                profile_pairs = [
                    ("Name", f"{fn} {ln}".strip()),
                    ("Roll number", student.get("roll_number") or ""),
                    ("Email", student.get("email") or ""),
                    ("Course", student.get("course") or ""),
                    ("Login ID", member_login),
                ]
                xlsx_sheets.append(
                    {
                        "title": "Profile",
                        "headers": ["Field", "Value"],
                        "rows": [list(p) for p in profile_pairs],
                    }
                )

                cur.execute(
                    """
                    SELECT i.issue_id, i.issue_date, i.return_date, i.status, i.fine_amount as fine,
                           b.title, b.author
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE i.user_id = %s
                    ORDER BY i.issue_date DESC
                    """,
                    (member_login,),
                )
                history = cur.fetchall()
                hist_hdr = ["Issue ID", "Book", "Author", "Issued", "Returned", "Status", "Fine"]
                hist_rows = [
                    [
                        h.get("issue_id"),
                        h.get("title") or "",
                        h.get("author") or "",
                        rex.cell_str(h.get("issue_date")),
                        rex.cell_str(h.get("return_date")),
                        h.get("status") or "",
                        h.get("fine") if h.get("fine") is not None else "",
                    ]
                    for h in history
                ]

                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, f.status, b.title, 'Late Return' as reason
                    FROM tbl_fine f
                    JOIN tbl_return r ON f.return_id = r.return_id
                    JOIN tbl_issue i ON r.issue_id = i.issue_id
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE i.user_id = %s AND f.status = 'Unpaid'
                    """,
                    (member_login,),
                )
                fines = cur.fetchall()
                fine_hdr = ["Fine ID", "Amount", "Status", "Book", "Reason"]
                fine_rows = [
                    [
                        f.get("fine_id"),
                        f.get("amount"),
                        f.get("status") or "",
                        f.get("title") or "",
                        f.get("reason") or "",
                    ]
                    for f in fines
                ]

                cur.execute(
                    """
                    SELECT req.request_id, req.request_date, req.status, b.title, b.author
                    FROM tbl_book_requests req
                    LEFT JOIN tbl_books b ON req.book_id = b.book_id
                    WHERE req.student_id = %s
                    ORDER BY req.request_date DESC
                    """,
                    (sid,),
                )
                reqs = cur.fetchall()
                req_hdr = ["Request ID", "Book", "Author", "Requested", "Status"]
                req_rows = [
                    [
                        q.get("request_id"),
                        q.get("title") or "",
                        q.get("author") or "",
                        rex.cell_str(q.get("request_date")),
                        q.get("status") or "",
                    ]
                    for q in reqs
                ]

                xlsx_sheets.extend(
                    [
                        {"title": "Fines (unpaid)", "headers": fine_hdr, "rows": fine_rows},
                        {"title": "Book requests", "headers": req_hdr, "rows": req_rows},
                        {"title": "Borrowing history", "headers": hist_hdr, "rows": hist_rows},
                    ]
                )

                sub = f"{fn} {ln} • Roll {student.get('roll_number') or '—'}"
                pdf_title = "Student activity report"
                if fmt == "pdf":
                    buf = rex.pdf_report_sections(
                        pdf_title,
                        [
                            {"title": "Profile", "headers": ["Field", "Value"], "rows": [list(p) for p in profile_pairs]},
                            {"title": "Unpaid fines", "headers": fine_hdr, "rows": fine_rows},
                            {"title": "Book requests", "headers": req_hdr, "rows": req_rows},
                            {"title": "Borrowing history", "headers": hist_hdr, "rows": hist_rows},
                        ],
                        subtitle=sub,
                    )
                    return send_file(
                        buf,
                        as_attachment=True,
                        download_name=f"student_activity_{safe_slug}.pdf",
                        mimetype="application/pdf",
                    )
                buf = rex.xlsx_multi_sheet(xlsx_sheets)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"student_activity_{safe_slug}.xlsx",
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

            if role == "staff":
                cur.execute("SELECT * FROM tbl_staff WHERE log_id = %s", (member_login,))
                staff = cur.fetchone()
                if not staff:
                    return jsonify({"error": "Staff record not found"}), 404
                stid = staff["staff_id"]
                fn = (staff.get("fname") or "").strip()
                ln = (staff.get("lname") or "").strip()
                safe_slug = f"staff_{fn}_{ln}_{stid}".replace(" ", "_")[:80]
                profile_pairs = [
                    ("Name", f"{fn} {ln}".strip()),
                    ("Staff ID", stid),
                    ("Email", staff.get("email") or ""),
                    ("Designation", staff.get("designation") or ""),
                    ("Login ID", member_login),
                ]
                xlsx_sheets.append(
                    {
                        "title": "Profile",
                        "headers": ["Field", "Value"],
                        "rows": [list(p) for p in profile_pairs],
                    }
                )
                cur.execute(
                    """
                    SELECT i.issue_id, i.issue_date, b.title, s.fname, s.lname, s.roll_number
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_students s ON i.user_id = s.log_id
                    WHERE i.staff_id = %s
                    ORDER BY i.issue_date DESC
                    """,
                    (stid,),
                )
                issued = cur.fetchall()
                iss_hdr = ["Issue ID", "Date", "Book", "Student", "Roll"]
                iss_rows = [
                    [
                        x.get("issue_id"),
                        rex.cell_str(x.get("issue_date")),
                        x.get("title") or "",
                        f"{x.get('fname') or ''} {x.get('lname') or ''}".strip(),
                        x.get("roll_number") or "",
                    ]
                    for x in issued
                ]
                xlsx_sheets.append({"title": "Books issued", "headers": iss_hdr, "rows": iss_rows})
                sub = f"{fn} {ln} • Staff ID {stid}"
                if fmt == "pdf":
                    buf = rex.pdf_report_sections(
                        "Staff activity report",
                        [
                            {"title": "Profile", "headers": ["Field", "Value"], "rows": [list(p) for p in profile_pairs]},
                            {"title": "Books issued to students", "headers": iss_hdr, "rows": iss_rows},
                        ],
                        subtitle=sub,
                    )
                    return send_file(
                        buf,
                        as_attachment=True,
                        download_name=f"staff_activity_{safe_slug}.pdf",
                        mimetype="application/pdf",
                    )
                buf = rex.xlsx_multi_sheet(xlsx_sheets)
                return send_file(
                    buf,
                    as_attachment=True,
                    download_name=f"staff_activity_{safe_slug}.xlsx",
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

            return jsonify({"error": "Exports are only available for student or staff accounts."}), 400

        return jsonify({"error": f"Unknown report type: {report}"}), 400
    finally:
        cur.close()
        conn.close()


@app.route("/staff/subjects", methods=["GET"])
@require_staff
def staff_subjects_list():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT s.subcat_id, s.cat_id, s.subcat_name, c.cat_name
        FROM tbl_subcategory s
        JOIN tbl_category c ON s.cat_id = c.cat_id
        ORDER BY c.cat_name, s.subcat_name
    """)
    data = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(data)

# ---------- E-JOURNAL ROUTES ----------

@app.route("/admin/ejournals", methods=["GET", "POST"])
@require_staff
def admin_ejournals():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute("""
            SELECT j.*, s.subcat_name, c.cat_name
            FROM tbl_ejournal j
            LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            ORDER BY j.added_date DESC
        """)
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)

    d = request.json or {}
    title = str(d.get("title", "")).strip()
    link = str(d.get("link", "")).strip()
    description = str(d.get("description", "")).strip() or None
    subcat_id = d.get("subcat_id")
    file_path = str(d.get("file_path", "")).strip() or "-"
    ejournal_image = str(d.get("ejournal_image", "")).strip() or None

    if not title or not link:
        return jsonify({"message": "Title and Link are required"}), 400
    try:
        subcat_id = int(subcat_id)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "Subject (subcategory) is required"}), 400
    cur.execute("SELECT 1 FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Selected subject does not exist"}), 400

    staff_id = d.get("staff_id")
    try:
        staff_id = int(staff_id) if staff_id is not None and str(staff_id).strip() != "" else None
    except (TypeError, ValueError):
        staff_id = None
    if not staff_id:
        staff_id = _admin_ejournal_staff_id(cur)
    if not staff_id:
        cur.close()
        conn.close()
        return jsonify(
            {"message": "No staff member is available to attach to this record. Add at least one staff user first."}
        ), 400
    cur.execute("SELECT 1 FROM tbl_staff WHERE staff_id = %s", (staff_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Invalid staff selection"}), 400

    cur.execute("SELECT ejournal_id FROM tbl_ejournal WHERE LOWER(title) = LOWER(%s)", (title,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "An E-Journal with this title already exists"}), 400

    try:
        cur.execute(
            """
            INSERT INTO tbl_ejournal (
                staff_id, title, link, description, subcat_id,
                subscription_start, subscription_end, file_path, ejournal_image
            )
            VALUES (%s, %s, %s, %s, %s, NULL, NULL, %s, %s)
            """,
            (staff_id, title, link, description, subcat_id, file_path, ejournal_image),
        )
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1054:
            try:
                cur.execute(
                    """
                    INSERT INTO tbl_ejournal (staff_id, title, link, description, subcat_id, file_path, ejournal_image)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (staff_id, title, link, description, subcat_id, file_path, ejournal_image),
                )
            except mysql.connector.Error as ins2:
                cur.close()
                conn.close()
                return jsonify({"message": "Could not add e-journal.", "error": str(ins2)}), 500
        else:
            cur.close()
            conn.close()
            return jsonify({"message": "Could not add e-journal.", "error": str(ins_err)}), 500
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "E-Journal added"}), 201

@app.route("/admin/ejournals/<int:journal_id>", methods=["PUT", "DELETE"])
@require_staff
def admin_ejournal_detail(journal_id):
    conn = get_db()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute("DELETE FROM tbl_ejournal WHERE ejournal_id = %s", (journal_id,))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
        
    d = request.json or {}
    title = str(d.get("title", "")).strip()
    link = str(d.get("link", "")).strip()
    description = str(d.get("description", "")).strip() or None
    subcat_id = d.get("subcat_id")
    file_path = str(d.get("file_path", "")).strip() or "-"
    ejournal_image = str(d.get("ejournal_image", "")).strip() or None

    if not title or not link:
        cur.close()
        conn.close()
        return jsonify({"message": "Title and Link are required"}), 400
    try:
        subcat_id = int(subcat_id)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "Subject (subcategory) is required"}), 400
    cur.execute("SELECT 1 FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Selected subject does not exist"}), 400

    cur.execute(
        "SELECT 1 FROM tbl_ejournal WHERE LOWER(title) = LOWER(%s) AND ejournal_id <> %s LIMIT 1",
        (title, journal_id),
    )
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Another e-journal already uses this title."}), 409

    staff_id = d.get("staff_id")
    try:
        staff_id = int(staff_id) if staff_id is not None and str(staff_id).strip() != "" else None
    except (TypeError, ValueError):
        staff_id = None
    if not staff_id:
        cur.execute("SELECT staff_id FROM tbl_ejournal WHERE ejournal_id = %s", (journal_id,))
        row = cur.fetchone()
        if row:
            staff_id = row[0]
    if not staff_id:
        staff_id = _admin_ejournal_staff_id(cur)
    if not staff_id:
        cur.close()
        conn.close()
        return jsonify({"message": "Could not resolve staff for this e-journal."}), 400
    cur.execute("SELECT 1 FROM tbl_staff WHERE staff_id = %s", (staff_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Invalid staff selection"}), 400

    try:
        cur.execute(
            """
            UPDATE tbl_ejournal
            SET staff_id=%s, title=%s, link=%s, description=%s, subcat_id=%s,
                subscription_start=NULL, subscription_end=NULL,
                file_path=%s, ejournal_image=%s
            WHERE ejournal_id=%s
            """,
            (staff_id, title, link, description, subcat_id, file_path, ejournal_image, journal_id),
        )
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1054:
            cur.execute(
                """
                UPDATE tbl_ejournal
                SET staff_id=%s, title=%s, link=%s, description=%s, subcat_id=%s, file_path=%s, ejournal_image=%s
                WHERE ejournal_id=%s
                """,
                (staff_id, title, link, description, subcat_id, file_path, ejournal_image, journal_id),
            )
        else:
            cur.close()
            conn.close()
            return jsonify({"message": "Could not update e-journal.", "error": str(upd_err)}), 500
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200

@app.route("/ejournals", methods=["GET"])
def get_ejournals():
    """List e-journals for catalog/home. Uses joined query when schema supports it; falls back if
    tbl_ejournal predates link/subcat_id migrations (unknown column would otherwise yield [])."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    search = (request.args.get("search") or "").strip()
    search_like = f"%{search}%" if search else None

    def _fetch_joined():
        query = """
            SELECT j.*, s.subcat_name, c.cat_name
            FROM tbl_ejournal j
            LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
        """
        params = []
        if search:
            query += " WHERE (j.title LIKE %s OR s.subcat_name LIKE %s OR c.cat_name LIKE %s OR j.description LIKE %s)"
            params = [search_like, search_like, search_like, search_like]
        query += " ORDER BY j.title ASC"
        cur.execute(query, tuple(params))
        return cur.fetchall()

    def _fetch_simple():
        if search:
            cur.execute(
                "SELECT * FROM tbl_ejournal WHERE title LIKE %s ORDER BY title ASC",
                (search_like,),
            )
        else:
            cur.execute("SELECT * FROM tbl_ejournal ORDER BY title ASC")
        rows = cur.fetchall()
        for r in rows:
            r.setdefault("subcat_name", None)
            r.setdefault("cat_name", None)
        return rows

    try:
        try:
            data = _fetch_joined()
        except Exception as e:
            app.logger.warning("get_ejournals joined query failed, using simple SELECT: %s", e)
            try:
                conn.rollback()
            except Exception:
                pass
            data = _fetch_simple()
        return jsonify(data)
    except Exception as e:
        app.logger.exception("get_ejournals: %s", e)
        return jsonify([])
    finally:
        cur.close()
        conn.close()

@app.route("/student/dashboard-stats/<int:login_id>", methods=["GET"])
def student_dashboard_stats(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        sid = student['student_id'] if student else None
        
        # Issue rows may use user_id = login_id or user_id = student_id (pickup / staff desk).
        total_borrowed = _student_all_issues_count(cur, login_id, sid)
        active_loans = _student_active_loan_count(cur, login_id, sid)
        
        # Get pending requests
        pending_requests = 0
        if sid:
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_requests WHERE student_id = %s AND status = 'Pending'", (sid,))
            pending_requests = cur.fetchone()['c']
        
        # Includes dynamically accrued overdue fines, so the dashboard card updates as time passes.
        fine_amount = _student_total_pending_fines_for_blocking(cur, login_id)
        
        overdue_count = _student_overdue_count(cur, login_id, sid)

        total_books = available_books = issued_books_cnt = 0
        try:
            cur.execute("SELECT COUNT(*) as c FROM tbl_books")
            total_books = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_items WHERE status = 'Available'")
            available_books = cur.fetchone()["c"]
            cur.execute("SELECT COUNT(*) as c FROM tbl_book_items WHERE status = 'Issued'")
            issued_books_cnt = cur.fetchone()["c"]
        except Exception:
            pass
        
        return jsonify({
            "totalBorrowed": total_borrowed,
            "activeLoans": active_loans,
            "pendingRequests": pending_requests,
            "fineAmount": fine_amount,
            "booksOverdue": overdue_count,
            "total_books": total_books,
            "available_books": available_books,
            "issued_books": issued_books_cnt,
            "unpaid_fines_total": fine_amount,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/issued-books/<int:login_id>", methods=["GET"])
def student_issued_books(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SHOW COLUMNS FROM tbl_issue")
        issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        cur.execute("SHOW COLUMNS FROM tbl_book_items")
        item_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}

        fine_expr = "COALESCE(i.fine_amount, 0)" if "fine_amount" in issue_cols else "0"
        if "book_no" in issue_cols and "book_no" in item_cols:
            book_no_expr = "COALESCE(i.book_no, bi.book_no)"
        elif "book_no" in item_cols:
            book_no_expr = "bi.book_no"
        elif "book_no" in issue_cols:
            book_no_expr = "i.book_no"
        else:
            book_no_expr = "NULL"
        item_join = (
            "LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id"
            if "item_id" in issue_cols
            else "LEFT JOIN tbl_book_items bi ON 1 = 0"
        )

        sc_where, sc_params = _student_scope_bind(login_id, cur)
        cur.execute(
            f"""
            SELECT i.issue_id, b.title AS book_title, i.issue_date, i.due_date, i.return_date,
                   i.status, {book_no_expr} AS book_no, b.book_image, b.author, b.isbn,
                   {fine_expr} AS issue_fine_recorded,
                   COALESCE((
                       SELECT SUM(f.amount) FROM tbl_fine f
                       WHERE f.issue_id = i.issue_id
                         AND LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                   ), 0) AS unpaid_fine_sum
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            {item_join}
            WHERE {sc_where}
            ORDER BY i.issue_date DESC
            """,
            sc_params,
        )
        results = cur.fetchall()

        today = date_cls.today()
        for row in results:
            uf = float(row.pop("unpaid_fine_sum", 0) or 0)
            ir = float(row.pop("issue_fine_recorded", 0) or 0)
            row["fine_amount"] = uf if uf > 0 else ir

            due_raw = row.get("due_date")
            if due_raw is not None and hasattr(due_raw, "date"):
                due_d = due_raw.date()
            elif isinstance(due_raw, date_cls):
                due_d = due_raw
            else:
                due_d = None

            st = (row.get("status") or "").strip().lower()
            if st in ("issued", "overdue", "returned"):
                row["status"] = st.title()
            elif st:
                row["status"] = st.title()
            else:
                row["status"] = "Issued"
            if due_d and st in ("issued", "overdue") and due_d < today:
                row["status"] = "Overdue"

            st2 = row["status"]
            if due_d and st2 in ("Issued", "Overdue"):
                row["days_remaining"] = (due_d - today).days
                row["is_overdue"] = due_d < today
            else:
                row["days_remaining"] = None
                row["is_overdue"] = False

        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/fines/<int:login_id>", methods=["GET"])
def student_fines(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT f.fine_id, f.amount, f.status, r.return_date, 
                   b.title as book_title, i.issue_date, i.due_date
            FROM tbl_fine f
            JOIN tbl_return r ON f.return_id = r.return_id
            JOIN tbl_issue i ON r.issue_id = i.issue_id
            JOIN tbl_books b ON i.book_id = b.book_id
            WHERE i.user_id = %s
            ORDER BY r.return_date DESC
        """, (login_id,))
        return jsonify(cur.fetchall())
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/recommendations/<int:login_id>", methods=["GET"])
def student_recommendations(login_id):
    """Get book recommendations based on student's reading history"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get categories the student has borrowed from
        cur.execute("""
            SELECT DISTINCT b.subcat_id, s.subcat_name
            FROM tbl_issue i
            JOIN tbl_book_items bi ON i.item_id = bi.item_id
            JOIN tbl_books b ON bi.book_id = b.book_id
            JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            WHERE i.user_id = %s
        """, (login_id,))
        borrowed_categories = cur.fetchall()
        
        recommendations = []
        
        if borrowed_categories and len(borrowed_categories) > 0:
            # Get books from the same categories that are available
            category_ids = [c['subcat_id'] for c in borrowed_categories]
            placeholders = ','.join(['%s'] * len(category_ids))
            
            cur.execute(f"""
                SELECT b.book_id, b.title, b.author, b.price, b.total_stock, b.book_image,
                       s.subcat_name
                FROM tbl_books b
                JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                WHERE b.subcat_id IN ({placeholders}) AND b.total_stock > 0
                ORDER BY b.total_stock DESC
                LIMIT 8
            """, category_ids)
            recommendations = cur.fetchall()
        
        # If no recommendations yet, return popular/trending books
        if not recommendations:
            cur.execute("""
                SELECT b.book_id, b.title, b.author, b.price, b.total_stock, b.book_image,
                       s.subcat_name
                FROM tbl_books b
                JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                WHERE b.total_stock > 0
                ORDER BY b.total_stock DESC
                LIMIT 8
            """)
            recommendations = cur.fetchall()
        
        return jsonify(recommendations)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/notifications/<int:login_id>", methods=["GET"])
def student_notifications(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get Loan Period for messages
        loan_days = "14"
        try:
            cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
            p_row = cur.fetchone()
            if p_row and p_row.get('policy_value'):
                loan_days = str(p_row['policy_value']).split(" ")[0]
        except:
            pass
        
        # 1. Check for newly Accepted requests
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        sid = student['student_id'] if student else None
        
        notifications = []
        
        if sid:
            try:
                cur.execute(
                    """
                    SELECT r.request_id, r.pickup_deadline, b.title AS book_title
                    FROM tbl_book_requests r
                    JOIN tbl_books b ON r.book_id = b.book_id
                    WHERE r.student_id = %s
                      AND LOWER(TRIM(r.status)) IN ('approved', 'accepted')
                      AND COALESCE(r.notification_seen, 0) = 0
                    """,
                    (sid,),
                )
                accepted_reqs = cur.fetchall()
                for req in accepted_reqs:
                    notifications.append(
                        {
                            "id": f"req_{req['request_id']}",
                            "title": "Book request approved",
                            "message": (
                                f"Your request for “{req['book_title']}” was approved. "
                                f"Pick it up by {req.get('pickup_deadline') or 'the deadline shown in My Requests'}."
                            ),
                            "db_type": "request",
                            "db_id": req["request_id"],
                        }
                    )
            except Exception:
                pass

            try:
                cur.execute(
                    """
                    SELECT i.issue_id, b.title AS book_title, i.due_date, i.issue_date
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE COALESCE(i.issue_issued_notify_pending, 0) = 1
                      AND LOWER(TRIM(i.status)) IN ('issued', 'overdue')
                      AND (i.student_id = %s OR i.user_id = %s)
                    """,
                    (sid, login_id),
                )
                issued_rows = cur.fetchall()
                for ir in issued_rows:
                    due_s = ir.get("due_date")
                    if hasattr(due_s, "strftime"):
                        due_s = due_s.strftime("%Y-%m-%d")
                    elif due_s:
                        due_s = str(due_s)[:10]
                    else:
                        due_s = "—"
                    notifications.append(
                        {
                            "id": f"iss_{ir['issue_id']}",
                            "title": "Book issued to you",
                            "message": (
                                f"“{ir.get('book_title') or 'A book'}” is now on your account. "
                                f"Return due: {due_s}."
                            ),
                            "db_type": "issue_issued",
                            "db_id": ir["issue_id"],
                        }
                    )
            except Exception as ex:
                app.logger.warning("issue_issued notifications: %s", ex)

            try:
                cur.execute(
                    """
                    SELECT i.issue_id, b.title AS book_title, i.due_date
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE i.student_id = %s
                      AND COALESCE(i.due_date_notify_pending, 0) = 1
                      AND LOWER(TRIM(i.status)) IN ('issued', 'overdue')
                    """,
                    (sid,),
                )
                due_changes = cur.fetchall()
                for dc in due_changes:
                    due_s = dc.get("due_date")
                    if hasattr(due_s, "strftime"):
                        due_s = due_s.strftime("%Y-%m-%d")
                    elif due_s:
                        due_s = str(due_s)[:10]
                    else:
                        due_s = "—"
                    notifications.append({
                        "id": f"due_{dc['issue_id']}",
                        "title": "Due date updated 📅",
                        "message": (
                            f"The library has updated the return due date for “{dc.get('book_title') or 'your book'}”. "
                            f"New due date: {due_s}."
                        ),
                        "db_type": "due_change",
                        "db_id": dc["issue_id"],
                    })
            except Exception as ex:
                app.logger.warning("due_date_notify notifications: %s", ex)
        
        # 2. Overdue (only if student has not dismissed this reminder for the active loan)
        try:
            if sid:
                cur.execute(
                    """
                    SELECT i.issue_id, b.title AS book_title, i.due_date
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE (i.student_id = %s OR i.user_id = %s)
                      AND LOWER(TRIM(i.status)) IN ('issued', 'overdue')
                      AND i.due_date < CURDATE()
                      AND COALESCE(i.notification_seen, 0) = 0
                    """,
                    (sid, login_id),
                )
                overdue_books = cur.fetchall()
                for book in overdue_books:
                    notifications.append({
                        "id": f"ovr_{book['issue_id']}",
                        "title": "Return Reminder ⚠️",
                        "message": f"The book '{book.get('book_title', 'Unknown')}' was due on {book.get('due_date')}. "
                                   f"Please return it to avoid further fines.",
                        "db_type": "overdue",
                        "db_id": book['issue_id']
                    })
        except Exception as e:
            print(f"Overdue books error: {e}")
        
        # 3. Return recorded (library processed your return)
        # Use tbl_fine aggregate instead of tbl_issue.fine_amount for schema compatibility.
        try:
            if sid:
                cur.execute(
                    """
                    SELECT
                        i.issue_id,
                        COALESCE(b.title, 'your book') AS book_title,
                        COALESCE((
                            SELECT SUM(f.amount)
                            FROM tbl_fine f
                            LEFT JOIN tbl_return rr ON f.return_id = rr.return_id
                            WHERE (
                                (f.issue_id IS NOT NULL AND f.issue_id = i.issue_id)
                                OR (rr.issue_id = i.issue_id)
                            )
                        ), 0) AS fine_amount
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE (i.student_id = %s OR i.user_id = %s)
                      AND LOWER(TRIM(i.status)) = 'returned'
                      AND COALESCE(i.notification_seen, 0) = 0
                    """,
                    (sid, login_id),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        i.issue_id,
                        COALESCE(b.title, 'your book') AS book_title,
                        COALESCE((
                            SELECT SUM(f.amount)
                            FROM tbl_fine f
                            LEFT JOIN tbl_return rr ON f.return_id = rr.return_id
                            WHERE (
                                (f.issue_id IS NOT NULL AND f.issue_id = i.issue_id)
                                OR (rr.issue_id = i.issue_id)
                            )
                        ), 0) AS fine_amount
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE i.user_id = %s
                      AND LOWER(TRIM(i.status)) = 'returned'
                      AND COALESCE(i.notification_seen, 0) = 0
                    """,
                    (login_id,),
                )
            returned_books = cur.fetchall()
        except mysql.connector.Error as qre:
            if getattr(qre, "errno", None) != 1054:
                raise
            if sid:
                cur.execute(
                    """
                    SELECT
                        i.issue_id,
                        COALESCE(b.title, 'your book') AS book_title,
                        COALESCE((
                            SELECT SUM(f.amount)
                            FROM tbl_fine f
                            LEFT JOIN tbl_return rr ON f.return_id = rr.return_id
                            WHERE rr.issue_id = i.issue_id
                        ), 0) AS fine_amount
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE (i.student_id = %s OR i.user_id = %s)
                      AND LOWER(TRIM(i.status)) = 'returned'
                      AND COALESCE(i.notification_seen, 0) = 0
                    """,
                    (sid, login_id),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        i.issue_id,
                        COALESCE(b.title, 'your book') AS book_title,
                        COALESCE((
                            SELECT SUM(f.amount)
                            FROM tbl_fine f
                            LEFT JOIN tbl_return rr ON f.return_id = rr.return_id
                            WHERE rr.issue_id = i.issue_id
                        ), 0) AS fine_amount
                    FROM tbl_issue i
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE i.user_id = %s
                      AND LOWER(TRIM(i.status)) = 'returned'
                      AND COALESCE(i.notification_seen, 0) = 0
                    """,
                    (login_id,),
                )
            returned_books = cur.fetchall()
        except Exception as e:
            print(f"Returned books error: {e}")
            returned_books = []

        for book in returned_books:
            fa = book.get("fine_amount") or 0
            try:
                fa_f = float(fa)
            except (TypeError, ValueError):
                fa_f = 0
            fine_msg = f" A fine of ₹{fa_f:.2f} was recorded." if fa_f > 0 else " No fine on this return."
            notifications.append(
                {
                    "id": f"ret_{book['issue_id']}",
                    "title": "Return processed",
                    "message": f"Your return for “{book.get('book_title') or 'your book'}” is recorded.{fine_msg}",
                    "db_type": "return",
                    "db_id": book["issue_id"],
                }
            )

        # 4. Fine marked paid at desk (staff/admin)
        paid_rows = []
        try:
            if sid is not None:
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, COALESCE(b.title, 'your book') AS book_title
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE COALESCE(f.stu_notify_fine_paid, 0) = 1
                      AND LOWER(TRIM(COALESCE(f.status, ''))) = 'paid'
                      AND (i.user_id = %s OR i.student_id = %s)
                    """,
                    (login_id, sid),
                )
            else:
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, COALESCE(b.title, 'your book') AS book_title
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE COALESCE(f.stu_notify_fine_paid, 0) = 1
                      AND LOWER(TRIM(COALESCE(f.status, ''))) = 'paid'
                      AND i.user_id = %s
                    """,
                    (login_id,),
                )
            paid_rows = cur.fetchall()
        except mysql.connector.Error as qfp:
            if getattr(qfp, "errno", None) != 1054:
                raise
            if sid is not None:
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, COALESCE(b.title, 'your book') AS book_title
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE COALESCE(f.stu_notify_fine_paid, 0) = 1
                      AND LOWER(TRIM(COALESCE(f.status, ''))) = 'paid'
                      AND (i.user_id = %s OR i.student_id = %s)
                    """,
                    (login_id, sid),
                )
            else:
                cur.execute(
                    """
                    SELECT f.fine_id, f.amount, COALESCE(b.title, 'your book') AS book_title
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    WHERE COALESCE(f.stu_notify_fine_paid, 0) = 1
                      AND LOWER(TRIM(COALESCE(f.status, ''))) = 'paid'
                      AND i.user_id = %s
                    """,
                    (login_id,),
                )
            paid_rows = cur.fetchall()
        try:
            for fr in paid_rows:
                amt = float(fr.get("amount") or 0)
                notifications.append(
                    {
                        "id": f"fpaid_{fr['fine_id']}",
                        "title": "Fine cleared",
                        "message": (
                            f"Your library fine of ₹{amt:.2f} for “{fr.get('book_title') or 'a book'}” "
                            "was marked as paid at the library."
                        ),
                        "db_type": "fine_paid",
                        "db_id": fr["fine_id"],
                    }
                )
        except Exception as ex:
            app.logger.warning("fine_paid notification build: %s", ex)

        # 5. Outstanding fines reminder (aggregate; snooze 24h when dismissed)
        try:
            unpaid_total = _sum_unpaid_fines_for_login(cur, login_id)
            if unpaid_total > 0:
                show = True
                if sid:
                    try:
                        cur.execute(
                            "SELECT fine_reminder_snoozed_until FROM tbl_students WHERE student_id = %s",
                            (sid,),
                        )
                        srow = cur.fetchone()
                        until = srow.get("fine_reminder_snoozed_until") if srow else None
                        if until is not None:
                            now = datetime.now()
                            if isinstance(until, datetime):
                                if until > now:
                                    show = False
                            elif isinstance(until, date_cls):
                                if datetime.combine(until, datetime.min.time()) > now:
                                    show = False
                            else:
                                try:
                                    udt = datetime.fromisoformat(str(until)[:19])
                                    if udt > now:
                                        show = False
                                except Exception:
                                    pass
                    except mysql.connector.Error as sne:
                        if getattr(sne, "errno", None) != 1054:
                            raise
                if show:
                    notifications.append(
                        {
                            "id": f"fine_rem_{login_id}",
                            "title": "Outstanding fines",
                            "message": (
                                f"You have unpaid library fines totaling ₹{unpaid_total:.2f}. "
                                "Open Fines under your account to review them."
                            ),
                            "db_type": "fine_reminder",
                            "db_id": login_id,
                        }
                    )
        except Exception as ex:
            app.logger.warning("fine reminder notification: %s", ex)
        
        return jsonify(notifications)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/mark-notified", methods=["POST"])
def mark_notified():
    data = request.get_json(silent=True) or {}
    db_type = data.get("db_type")
    db_id = data.get("db_id")
    
    if not db_type or db_id is None or db_id == "":
        return jsonify({"error": "Missing info"}), 400
    try:
        db_id = int(db_id)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid db_id"}), 400
        
    conn = get_db()
    cur = conn.cursor()
    try:
        if db_type == "request":
            cur.execute("UPDATE tbl_book_requests SET notification_seen = TRUE WHERE request_id = %s", (db_id,))
        elif db_type == "return":
            try:
                cur.execute("UPDATE tbl_issue SET notification_seen = TRUE WHERE issue_id = %s", (db_id,))
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        elif db_type == "overdue":
            # Optional: for overdue we could keep it false to remind every login, 
            # or set to true to only show once. 
            # I'll set to true for now so it doesn't annoy the user once they close it.
            # However, status will still be 'Overdue' or 'Issued' but deadline is past.
            # To avoid it showing again next time, we need a way to track 'last notified' for overdue.
            # For simplicity, let's treat it like return for now.
            try:
                cur.execute("UPDATE tbl_issue SET notification_seen = TRUE WHERE issue_id = %s", (db_id,))
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        elif db_type == "due_change":
            try:
                cur.execute(
                    "UPDATE tbl_issue SET due_date_notify_pending = 0 WHERE issue_id = %s",
                    (db_id,),
                )
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        elif db_type == "issue_issued":
            try:
                cur.execute(
                    "UPDATE tbl_issue SET issue_issued_notify_pending = 0 WHERE issue_id = %s",
                    (db_id,),
                )
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        elif db_type == "fine_paid":
            try:
                cur.execute(
                    "UPDATE tbl_fine SET stu_notify_fine_paid = 0 WHERE fine_id = %s",
                    (db_id,),
                )
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        elif db_type == "fine_reminder":
            try:
                cur.execute(
                    """
                    UPDATE tbl_students
                    SET fine_reminder_snoozed_until = DATE_ADD(NOW(), INTERVAL 24 HOUR)
                    WHERE log_id = %s
                    """,
                    (db_id,),
                )
            except mysql.connector.Error as ex:
                if getattr(ex, "errno", None) != 1054:
                    raise
        
        conn.commit()
        return jsonify({"message": "Marked as notified"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/request-book", methods=["POST"])
def student_request_book():
    data = request.get_json(silent=True) or {}
    login_id = data.get("login_id")
    book_id = data.get("book_id")
    
    if not login_id or not book_id:
        return jsonify({"message": "Missing login_id or book_id"}), 400
    
    # Validate input types
    try:
        login_id = int(login_id)
        book_id = int(book_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Invalid login_id or book_id format"}), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get student ID from login table
        cur.execute("SELECT login_id FROM login WHERE login_id = %s AND (role = 'student' OR role = 'user')", (login_id,))
        user = cur.fetchone()
        if not user:
            return jsonify({"message": "Student not found"}), 404
        
        # Try to get student_id from tbl_students table
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        
        if not student:
            return jsonify({"message": "Student profile not found. Please complete your registration or contact the librarian."}), 404
        
        sid = student['student_id']
        _reconcile_stale_approved_requests_after_return(cur, login_id, sid)
        
        # Check maximum request/issue limit (3 different books at a time).
        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Maximum Book Issue'")
        policy = cur.fetchone()
        try:
            max_limit = (
                int(str(policy["policy_value"]).strip().split()[0])
                if (policy and policy.get("policy_value") not in (None, ""))
                else 3
            )
        except (TypeError, ValueError, IndexError):
            max_limit = 3
        
        # Active loans: tbl_issue.user_id may be login_id or student_id (see pickup / staff issue).
        current_loans = _student_active_loan_count(cur, login_id, sid)

        # Reservations: Pending + Approved that are not stale (see _student_slot_reserving_request_count).
        current_reserved = _student_slot_reserving_request_count(cur, login_id, sid)

        total_active = int(current_loans) + int(current_reserved)
        if total_active >= max_limit:
            msg = (
                f"You have reached your maximum limit of {max_limit} books (issued + requested). "
                "Cancel a Pending request to free a slot."
            )
            if int(current_loans) > 0:
                msg += (
                    " If “On loan” is greater than zero, open Borrowed Books—loans may be listed there "
                    "even when checkout used a different ID field in the past."
                )
            return jsonify({
                "message": msg,
                "current_issued": int(current_loans),
                "current_requested": int(current_reserved),
            }), 403

        # Block new requests when student has pending fines (tbl_fine unpaid + accrued overdue like Fines page)
        pending_fines = _student_total_pending_fines_for_blocking(cur, login_id)
        if pending_fines > 0:
            return jsonify({
                "message": "You have pending library fines. Please clear them at the library before requesting new books.",
                "unpaid_fines": round(pending_fines, 2),
            }), 403

        # Same student: one active queue slot per title (pending/approved). Completed pickups
        # (picked_up) or terminal states must not block—another student can always request too.
        cur.execute("SHOW COLUMNS FROM tbl_issue")
        _dup_issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        _dup_has_si = "student_id" in _dup_issue_cols
        _b_dup, _ = _student_issue_borrower_predicate("i", _dup_has_si)
        _dup_bp = (login_id, sid, sid) if _dup_has_si else (login_id, sid)
        cur.execute(
            f"""
            SELECT r.request_id
            FROM tbl_book_requests r
            WHERE r.student_id = %s
              AND r.book_id = %s
              AND LOWER(TRIM(COALESCE(r.status, ''))) NOT IN (
                  'cancelled', 'rejected', 'expired', 'picked_up', 'picked up', 'issued'
              )
              AND NOT (
                LOWER(TRIM(COALESCE(r.status, ''))) = 'approved'
                AND NOT EXISTS (
                    SELECT 1 FROM tbl_issue i
                    WHERE i.book_id = r.book_id
                      AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
                      AND {_b_dup}
                )
                AND EXISTS (
                    SELECT 1 FROM tbl_issue i
                    WHERE i.book_id = r.book_id
                      AND LOWER(TRIM(COALESCE(i.status, ''))) = 'returned'
                      AND {_b_dup}
                      AND COALESCE(i.return_date, i.returned_date) IS NOT NULL
                      AND DATE(COALESCE(i.return_date, i.returned_date)) >= DATE(COALESCE(r.approved_date, r.request_date))
                )
              )
            LIMIT 1
            """,
            (sid, book_id) + _dup_bp + _dup_bp,
        )
        if cur.fetchone():
            return jsonify({"message": "You already requested this book. Cancel it (Pending) if you want to try again."}), 409

        # At least one available copy required (same basis as staff approval / catalog).
        cur.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM tbl_book_items WHERE book_id = %s AND status = 'Available') AS available_copies
            """,
            (book_id,),
        )
        stock_row = cur.fetchone()
        avail = int(stock_row["available_copies"] or 0) if stock_row else 0
        if avail <= 0:
            return jsonify({
                "message": "This book has no copies available to borrow. You cannot request it until stock is available.",
                "available_copies": 0,
            }), 400
            
        # Already have an active loan on this title?
        cur.execute("SHOW COLUMNS FROM tbl_issue")
        _issue_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        _has_si = "student_id" in _issue_cols
        if _has_si:
            cur.execute(
                """
                SELECT i.issue_id FROM tbl_issue i
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                WHERE bi.book_id = %s
                  AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
                  AND (
                      i.user_id = %s OR i.user_id = %s
                      OR (i.student_id IS NOT NULL AND i.student_id = %s)
                  )
                LIMIT 1
                """,
                (book_id, login_id, sid, sid),
            )
        else:
            cur.execute(
                """
                SELECT i.issue_id FROM tbl_issue i
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                WHERE bi.book_id = %s
                  AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
                  AND (i.user_id = %s OR i.user_id = %s)
                LIMIT 1
                """,
                (book_id, login_id, sid),
            )
        if cur.fetchone():
            return jsonify({"message": "This book is already issued to you"}), 409
            
        # Insert the request - foreign key constraint will validate book_id
        cur.execute("INSERT INTO tbl_book_requests (student_id, book_id, status) VALUES (%s, %s, 'Pending')", (sid, book_id))
        conn.commit()
        return jsonify({"message": "Request submitted successfully"}), 201
    except Exception as e:
        app.logger.exception("Error in student_request_book: %s", e)
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/requests/<int:login_id>", methods=["GET"])
def student_requests(login_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        
        if not student:
            return jsonify([])  # Return empty array if student not found
        
        sid = student['student_id']
        
        # LEFT JOIN: orphan/legacy request rows still appear so students can cancel them
        # (INNER JOIN hid rows that had no matching tbl_books row while the cap counter still counted them).
        cur.execute(
            """
            SELECT r.*,
                   COALESCE(b.title, '(Book record missing)') AS book_title,
                   COALESCE(b.author, '—') AS author
            FROM tbl_book_requests r
            LEFT JOIN tbl_books b ON r.book_id = b.book_id
            WHERE r.student_id = %s
            ORDER BY r.request_date DESC
            """,
            (sid,),
        )
        return jsonify(_mysql_rows_json_safe(cur.fetchall()))
    except Exception as e:
        app.logger.exception("student_requests: %s", e)
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/cancel-request", methods=["POST"])
def student_cancel_request():
    """Allow students to cancel their request.

    - Pending: can cancel anytime (until processed)
    - Approved: can cancel until pickup_deadline (inclusive); after that request should be treated as expired/processed
    """
    data = request.get_json(silent=True) or {}
    login_id = data.get("login_id")
    request_id = data.get("request_id")
    
    if not login_id or not request_id:
        return jsonify({"message": "Missing login_id or request_id"}), 400
    
    # Validate input types
    try:
        login_id = int(login_id)
        request_id = int(request_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Invalid login_id or request_id format"}), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get student_id, with proper validation
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        
        if not student:
            return jsonify({"message": "Student profile not found. Please complete your registration or contact the librarian."}), 404
        
        sid = student['student_id']

        # Fetch request row first so we can enforce pickup deadline rules for Approved requests.
        cur.execute(
            """
            SELECT request_id, status, pickup_deadline
            FROM tbl_book_requests
            WHERE request_id = %s AND student_id = %s
            """,
            (request_id, sid),
        )
        req = cur.fetchone()
        if not req:
            return jsonify({"message": "Cannot cancel. Request not found."}), 404

        st_raw = str(req.get("status") or "")
        st = st_raw.strip().lower()

        # Idempotent: already cancelled.
        if st in ("cancelled", "canceled"):
            return jsonify({"message": "Request already cancelled."}), 200

        if st == "pending":
            allowed = True
        else:
            # For any non-pending status, allow cancel only if:
            # - pickup_deadline exists and is in the future (inclusive)
            # - request is not already picked/issued/returned/expired.
            blocked_statuses = {"picked_up", "picked up", "issued", "returned", "used", "expired"}
            is_blocked = st in blocked_statuses

            pickup_deadline = req.get("pickup_deadline")
            if not pickup_deadline:
                return jsonify(
                    {"message": "Cannot cancel. Pickup deadline is missing for this request.", "current_status": st_raw}
                ), 400

            if hasattr(pickup_deadline, "date"):
                deadline_date = pickup_deadline.date()
            elif isinstance(pickup_deadline, date_cls):
                deadline_date = pickup_deadline
            else:
                try:
                    deadline_date = datetime.strptime(str(pickup_deadline)[:10], "%Y-%m-%d").date()
                except Exception:
                    deadline_date = None

            if not deadline_date:
                return jsonify(
                    {"message": "Cannot cancel. Invalid pickup deadline for this request.", "current_status": st_raw}
                ), 400

            allowed = (date_cls.today() <= deadline_date) and (not is_blocked)
            if not allowed:
                return jsonify(
                    {
                        "message": "Cannot cancel. Request is already processed or pickup deadline has passed.",
                        "current_status": st_raw,
                        "today": str(date_cls.today()),
                        "pickup_deadline": str(deadline_date),
                        "is_blocked": is_blocked,
                    }
                ), 400

        if allowed:
            # Mark cancelled so it no longer blocks new requests.
            cur.execute(
                """
                UPDATE tbl_book_requests
                SET status = 'Cancelled',
                    pickup_deadline = NULL,
                    approved_date = NULL,
                    pickup_token = NULL,
                    token_generated_date = NULL
                WHERE request_id = %s AND student_id = %s
                """,
                (request_id, sid),
            )
            # Invalidate any stored token record, if present.
            try:
                cur.execute("UPDATE tbl_tokens SET status = 'Expired' WHERE request_id = %s", (request_id,))
            except Exception:
                pass

            conn.commit()
            if cur.rowcount > 0:
                return jsonify({"message": "Request cancelled successfully"}), 200

            return jsonify({"message": "Cannot cancel. Request may already be processed."}), 400

        return jsonify({"message": "Cannot cancel this request."}), 400
    except Exception as e:
        app.logger.exception("Error in student_cancel_request: %s", e)
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/pending-requests", methods=["GET"])
@require_staff
def staff_pending_requests():
    """Get all request history, with pending rows for staff action."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SHOW COLUMNS FROM tbl_book_requests")
        req_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}
        cur.execute("SHOW COLUMNS FROM tbl_students")
        stu_cols = {str(r.get("Field") or "").lower() for r in cur.fetchall()}

        roll_expr = (
            "s.roll_number"
            if "roll_number" in stu_cols
            else ("s.admission_no" if "admission_no" in stu_cols else "NULL")
        )
        student_join_parts = []
        if "student_id" in req_cols:
            student_join_parts.append("r.student_id = s.student_id")
            student_join_parts.append("r.student_id = s.log_id")
        if "user_id" in req_cols:
            student_join_parts.append("r.user_id = s.log_id")
            student_join_parts.append("r.user_id = s.student_id")

        student_select_id = "s.student_id AS student_id" if "student_id" in stu_cols else "NULL AS student_id"
        if student_join_parts:
            student_join = " OR ".join(student_join_parts)
            cur.execute(
                f"""
                SELECT
                    r.request_id,
                    r.book_id,
                    {student_select_id},
                    r.request_date,
                    r.status,
                    COALESCE(b.title, '(Book unavailable)') AS title,
                    b.author,
                    s.fname,
                    s.lname,
                    {roll_expr} AS roll_number,
                    NULL AS shelf_row,
                    NULL AS shelf_column
                FROM tbl_book_requests r
                LEFT JOIN tbl_books b ON r.book_id = b.book_id
                LEFT JOIN tbl_students s ON ({student_join})
                ORDER BY
                    CASE WHEN LOWER(TRIM(COALESCE(r.status, ''))) = 'pending' THEN 0 ELSE 1 END,
                    r.request_date DESC
                """
            )
        else:
            # Last-resort path for unexpected schemas: still return request rows.
            cur.execute(
                """
                SELECT
                    r.request_id,
                    r.book_id,
                    NULL AS student_id,
                    r.request_date,
                    r.status,
                    COALESCE(b.title, '(Book unavailable)') AS title,
                    b.author,
                    NULL AS fname,
                    NULL AS lname,
                    NULL AS roll_number,
                    NULL AS shelf_row,
                    NULL AS shelf_column
                FROM tbl_book_requests r
                LEFT JOIN tbl_books b ON r.book_id = b.book_id
                ORDER BY
                    CASE WHEN LOWER(TRIM(COALESCE(r.status, ''))) = 'pending' THEN 0 ELSE 1 END,
                    r.request_date DESC
                """
            )
        results = cur.fetchall()

        # Add stock/fine with guarded fallbacks so one schema issue cannot blank the page.
        for row in results:
            try:
                cur.execute(
                    "SELECT COUNT(*) as c FROM tbl_book_items WHERE book_id = %s AND status = 'Available'",
                    (row.get("book_id"),),
                )
                stock_row = cur.fetchone() or {"c": 0}
                row["total_stock"] = int(stock_row.get("c") or 0)
            except Exception:
                try:
                    cur.execute("SELECT COALESCE(total_stock, 0) AS c FROM tbl_books WHERE book_id = %s", (row.get("book_id"),))
                    stock_row = cur.fetchone() or {"c": 0}
                    row["total_stock"] = int(stock_row.get("c") or 0)
                except Exception:
                    row["total_stock"] = 0

            row["total_unpaid_fines"] = 0.0
            sid = row.get("student_id")
            if sid:
                try:
                    cur.execute(
                        "SELECT COALESCE(SUM(fine_amount), 0) as f FROM tbl_issue WHERE student_id = %s AND fine_amount > 0",
                        (sid,),
                    )
                    fine_row = cur.fetchone() or {"f": 0}
                    row["total_unpaid_fines"] = float(fine_row.get("f") or 0)
                except Exception:
                    try:
                        cur.execute(
                            "SELECT COALESCE(SUM(fine_amount), 0) as f FROM tbl_issue WHERE user_id = %s AND fine_amount > 0",
                            (sid,),
                        )
                        fine_row = cur.fetchone() or {"f": 0}
                        row["total_unpaid_fines"] = float(fine_row.get("f") or 0)
                    except Exception:
                        row["total_unpaid_fines"] = 0.0

            st = str(row.get("status") or "").strip().lower()
            row["status"] = st.title() if st else "Pending"
            row["is_pending"] = st == "pending"
            if not row.get("fname"):
                row["fname"] = "Unknown"
            if not row.get("lname"):
                row["lname"] = "Student"

            row["title"] = row.get("title", "")
            if row.get("shelf_row") or row.get("shelf_column"):
                row["auto_shelf_location"] = f"{row.get('shelf_row', '')}-{row.get('shelf_column', '')}".strip("-")
            else:
                row["auto_shelf_location"] = ""

        return jsonify(results)
    except Exception as e:
        app.logger.exception("Error in pending requests: %s", e)
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()

@app.route("/staff/approved-requests", methods=["GET"])
@require_staff
def staff_approved_requests():
    """Get approved requests waiting for pickup (status = 'Approved')"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT r.request_id, r.student_id, r.book_id, r.request_date, r.status,
                   r.shelf_no, r.pickup_deadline, r.notification_seen, r.item_copy_no,
                   r.approved_date, r.remarks, r.processed_date, r.token_generated_date,
                   r.picked_up_date,
                   COALESCE(t.token_value, r.pickup_token) AS pickup_token,
                   b.title AS book_title, b.author,
                   s.fname, s.lname, s.roll_number
            FROM tbl_book_requests r
            LEFT JOIN tbl_tokens t ON t.request_id = r.request_id
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE r.status = 'Approved'
            ORDER BY r.approved_date ASC
        """)
        results = cur.fetchall()
        return jsonify(results)
    except Exception as e:
        print(f"Error in approved requests: {e}")
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()

@app.route("/staff/expire-requests", methods=["POST"])
@require_staff
def staff_expire_requests():
    """Auto-expire approved requests that have passed their pickup deadline"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Find approved requests with passed pickup deadline
        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Expired', remarks = 'Pickup deadline expired'
            WHERE status = 'Approved'
            AND pickup_deadline < CURDATE()
        """)
        expired_count = cur.rowcount
        conn.commit()
        return jsonify({
            "message": f"{expired_count} requests marked as Expired",
            "expired_count": expired_count
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/cancel-approval", methods=["POST"])
@require_staff
def staff_cancel_approval():
    """Cancel an approved request (set back to Pending or Rejected)"""
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id")
    if not request_id:
        return jsonify({"message": "Missing request_id"}), 400
    
    conn = get_db()
    cur = conn.cursor()
    try:
        # Reset to Pending status
        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Pending', pickup_deadline = NULL, approved_date = NULL
            WHERE request_id = %s AND LOWER(TRIM(COALESCE(status, ''))) = 'approved'
        """, (request_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"message": "Request not found or is not in Approved status."}), 400
        return jsonify({"message": "Approval cancelled, request reset to Pending"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/accept-request", methods=["POST"])
@require_staff
def staff_accept_request():
    """Approve a book request - changes status from Pending to Approved and generates pickup token"""
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id")
    pickup_days = data.get("pickup_days", 3)
    
    if not request_id:
        return jsonify({"message": "Missing request_id"}), 400
    
    try:
        pickup_days = int(pickup_days)
    except (TypeError, ValueError):
        pickup_days = 3
    deadline = (datetime.now() + timedelta(days=pickup_days)).strftime('%Y-%m-%d')
    token_expiry_date = (datetime.now() + timedelta(days=3)).date()
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Check if request exists and get student_id and book_id
        cur.execute("""
            SELECT request_id, student_id, book_id, status
            FROM tbl_book_requests 
            WHERE request_id = %s
        """, (request_id,))
        request_record = cur.fetchone()
        if not request_record:
            return jsonify({"message": "Request not found"}), 404
        st = str(request_record.get("status") or "").strip().lower()
        if st != "pending":
            return jsonify({"message": "Only pending requests can be approved."}), 409
        
        student_id = request_record['student_id']
        book_id = request_record['book_id']
        
        cur.execute("SELECT log_id FROM tbl_students WHERE student_id = %s", (student_id,))
        _acc_stu = cur.fetchone()
        accept_login_id = int(_acc_stu["log_id"]) if _acc_stu and _acc_stu.get("log_id") is not None else int(student_id)
        
        # Validation 1: Check for unpaid fines
        cur.execute("""
            SELECT COALESCE(SUM(amount), 0) as total_fines 
            FROM tbl_fine 
            WHERE status = 'Unpaid' AND issue_id IN (
                SELECT issue_id FROM tbl_issue WHERE student_id = %s
            )
        """, (student_id,))
        fine_record = cur.fetchone()
        if fine_record and fine_record['total_fines'] > 0:
            return jsonify({
                "message": "Cannot accept request. Student has unpaid fines.",
                "total_unpaid_fines": float(fine_record['total_fines'])
            }), 400
        
        # Validation 2: Check if student has not exceeded 3-book borrow limit
        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Maximum Book Issue'")
        _max_pol = cur.fetchone()
        _max_books = int(_max_pol["policy_value"]) if _max_pol and _max_pol.get("policy_value") else 3
        active_borrowings = _student_active_loan_count(cur, accept_login_id, student_id)
        if active_borrowings >= _max_books:
            return jsonify({
                "message": f"Cannot accept request. Student has already borrowed the maximum allowed books ({_max_books}).",
                "current_borrowed": active_borrowings
            }), 400
        
        # Validation 3: Check if book has at least one copy available
        cur.execute("""
            SELECT total_stock, 
                   (SELECT COUNT(*) FROM tbl_book_items WHERE book_id = tbl_books.book_id AND status = 'Available') as available_copies
            FROM tbl_books 
            WHERE book_id = %s
        """, (book_id,))
        book_record = cur.fetchone()
        if not book_record or book_record['available_copies'] <= 0:
            copies = book_record['available_copies'] if book_record else 0
            return jsonify({
                "message": "Cannot accept request. Book has no available copies in library.",
                "available_copies": copies
            }), 400
        
        pickup_token = generate_pickup_token()
        for _ in range(20):
            cur.execute("SELECT 1 FROM tbl_tokens WHERE token_value = %s", (pickup_token,))
            if not cur.fetchone():
                break
            pickup_token = generate_pickup_token()

        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Approved', pickup_deadline = %s,
                approved_date = NOW(), pickup_token = %s, token_generated_date = NOW(),
                notification_seen = 0
            WHERE request_id = %s
        """, (deadline, pickup_token, request_id))
        _upsert_tbl_tokens(cur, request_id, pickup_token, token_expiry_date)
        conn.commit()
        return jsonify({
            "message": "Request approved. Pickup token generated successfully.",
            "deadline": deadline,
            "token_expiry": str(token_expiry_date),
            "status": "Approved",
            "pickup_token": pickup_token
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/reject-request", methods=["POST"])
@require_staff
def staff_reject_request():
    """Reject a book request"""
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id")
    reason = data.get("reason", "Request rejected by staff")
    
    if not request_id:
        return jsonify({"message": "Missing request_id"}), 400
        
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Rejected', remarks = %s, processed_date = NOW()
            WHERE request_id = %s AND LOWER(TRIM(COALESCE(status, ''))) = 'pending'
        """, (reason, request_id))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"message": "Request not found or already processed."}), 400
        return jsonify({"message": "Request rejected", "status": "Rejected"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/staff/all-requests", methods=["GET"])
@require_staff
def staff_all_requests():
    """Get all book requests with their status"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT r.request_id, r.request_date, r.status, r.pickup_deadline,
                   COALESCE(t.token_value, r.pickup_token) AS pickup_token,
                   r.picked_up_date, r.remarks,
                   b.title, b.author,
                   s.fname, s.lname, s.roll_number
            FROM tbl_book_requests r
            LEFT JOIN tbl_tokens t ON t.request_id = r.request_id
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            ORDER BY r.request_date DESC
        """)
        requests = cur.fetchall()
        return jsonify(requests), 200
    except Exception as e:
        print(f"Error fetching all requests: {e}")
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()


@app.route("/staff/issued-books", methods=["GET"])
@require_staff
def staff_issued_books():
    """Get all currently issued books with details"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT i.issue_id, i.book_id, i.issue_date, i.due_date, i.status,
                   b.title, b.author,
                   COALESCE(i.book_no, bi.book_no) AS book_no,
                   s.student_id, s.fname, s.lname, s.roll_number,
                   DATEDIFF(CURDATE(), i.due_date) as days_overdue,
                   (SELECT SUM(amount) FROM tbl_fine f WHERE f.issue_id = i.issue_id AND f.status = 'Unpaid') as fine_amount
            FROM tbl_issue i
            JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            JOIN tbl_students s ON (
                s.student_id = i.user_id
                OR s.log_id = i.user_id
                OR (i.student_id IS NOT NULL AND s.student_id = i.student_id)
            )
            WHERE i.status IN ('Issued', 'Overdue')
            ORDER BY i.issue_date DESC
        """)
        issues = cur.fetchall()
        
        # Calculate fine for overdue books
        for issue in issues:
            if issue['days_overdue'] > 0:
                # Calculate fine based on days overdue (e.g., Rs. 5 per day)
                issue['calculated_fine'] = issue['days_overdue'] * 5
                issue['is_overdue'] = True
            else:
                issue['calculated_fine'] = 0
                issue['is_overdue'] = False
            
            # Use calculated fine if no recorded fine
            issue['total_fine'] = issue['fine_amount'] or issue['calculated_fine']
        
        return jsonify(issues), 200
    except Exception as e:
        print(f"Error fetching issued books: {e}")
        return jsonify([]), 200
    finally:
        cur.close()
        conn.close()


def _tracking_json_value(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        try:
            return float(v)
        except Exception:
            return str(v)
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date_cls):
        return v.isoformat()
    return v


def _tracking_json_rows(rows):
    return [{k: _tracking_json_value(val) for k, val in (row or {}).items()} for row in (rows or [])]


def _tracking_parse_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    try:
        return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


@app.route("/staff/circulation-tracking", methods=["GET"])
@require_staff
def staff_circulation_tracking():
    """Single view for staff/admin: active loans, awaiting pickup, request log, expired tokens/deadlines."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    out = {
        "active_loans": [],
        "awaiting_pickup": [],
        "book_requests": [],
        "expired_pickups": [],
        "counts": {
            "active_loans": 0,
            "awaiting_pickup": 0,
            "book_requests": 0,
            "expired_pickups": 0,
        },
    }
    today = date_cls.today()

    def _safe_exec(label, fn):
        try:
            fn()
        except Exception as e:
            app.logger.warning("circulation-tracking %s: %s", label, e)

    def _load_active():
        cur.execute(
            """
            SELECT i.issue_id, i.book_id, i.issue_date, i.due_date, i.status,
                   b.title AS book_title, b.author,
                   COALESCE(i.book_no, bi.book_no) AS book_no,
                   s.student_id, s.fname, s.lname, s.roll_number, s.email,
                   DATEDIFF(CURDATE(), i.due_date) AS days_overdue,
                   (SELECT COALESCE(SUM(amount), 0) FROM tbl_fine f
                    WHERE f.issue_id = i.issue_id AND f.status = 'Unpaid') AS unpaid_fine_amount
            FROM tbl_issue i
            JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            JOIN tbl_students s ON (
                s.student_id = i.user_id
                OR s.log_id = i.user_id
                OR (i.student_id IS NOT NULL AND s.student_id = i.student_id)
            )
            WHERE i.status IN ('Issued', 'Overdue')
            ORDER BY i.issue_date DESC
            """
        )
        loans = cur.fetchall()
        for row in loans:
            try:
                d = int(row.get("days_overdue") or 0)
            except (TypeError, ValueError):
                d = 0
            row["is_overdue"] = d > 0
        out["active_loans"] = _tracking_json_rows(loans)
        out["counts"]["active_loans"] = len(out["active_loans"])

    def _load_awaiting():
        cur.execute(
            """
            SELECT
                r.request_id,
                r.book_id,
                r.student_id,
                r.request_date,
                r.approved_date,
                r.pickup_deadline,
                r.pickup_token,
                r.status,
                b.title AS book_title,
                b.author,
                s.fname,
                s.lname,
                s.roll_number,
                s.email,
                (SELECT token_value FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS tbl_token_value,
                (SELECT expiry_date FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS token_expiry_date,
                (SELECT status FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS token_record_status
            FROM tbl_book_requests r
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE LOWER(TRIM(COALESCE(r.status, ''))) = 'approved'
            ORDER BY r.approved_date ASC, r.request_date ASC
            """
        )
        awaiting = cur.fetchall()
        for row in awaiting:
            deadline_d = _tracking_parse_date(row.get("pickup_deadline"))
            exp_d = _tracking_parse_date(row.get("token_expiry_date"))
            tok_st = (row.get("token_record_status") or "").strip()
            token_expired = tok_st == "Expired" or (exp_d is not None and exp_d < today)
            deadline_passed = deadline_d is not None and deadline_d < today
            row["token_expired"] = bool(token_expired)
            row["deadline_passed"] = bool(deadline_passed)
            row["needs_attention"] = bool(token_expired or deadline_passed)
        out["awaiting_pickup"] = _tracking_json_rows(awaiting)
        out["counts"]["awaiting_pickup"] = len(out["awaiting_pickup"])

    def _load_requests():
        raw_lim = request.args.get("request_limit", "500")
        try:
            lim = max(1, min(2000, int(raw_lim)))
        except (TypeError, ValueError):
            lim = 500
        cur.execute(
            """
            SELECT r.request_id, r.request_date, r.status, r.pickup_deadline, r.pickup_token,
                   r.picked_up_date, r.approved_date, r.remarks,
                   b.title AS book_title, b.author,
                   s.fname, s.lname, s.roll_number, s.email, s.student_id
            FROM tbl_book_requests r
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            ORDER BY r.request_date DESC
            LIMIT %s
            """,
            (lim,),
        )
        out["book_requests"] = _tracking_json_rows(cur.fetchall())
        out["counts"]["book_requests"] = len(out["book_requests"])

    def _load_expired():
        cur.execute(
            """
            SELECT
                r.request_id,
                r.book_id,
                r.student_id,
                r.request_date,
                r.approved_date,
                r.pickup_deadline,
                r.pickup_token,
                r.status,
                b.title AS book_title,
                b.author,
                s.fname,
                s.lname,
                s.roll_number,
                s.email,
                (SELECT token_value FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS tbl_token_value,
                (SELECT expiry_date FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS token_expiry_date,
                (SELECT status FROM tbl_tokens WHERE request_id = r.request_id
                 ORDER BY token_id DESC LIMIT 1) AS token_record_status,
                CASE
                    WHEN r.pickup_deadline IS NOT NULL AND r.pickup_deadline < CURDATE() THEN 'deadline_passed'
                    WHEN EXISTS (
                        SELECT 1 FROM tbl_tokens t
                        WHERE t.request_id = r.request_id
                          AND (t.status = 'Expired'
                               OR (t.status = 'Active' AND t.expiry_date IS NOT NULL
                                   AND t.expiry_date < CURDATE()))
                    ) THEN 'token_expired'
                    ELSE 'other'
                END AS expiry_reason
            FROM tbl_book_requests r
            JOIN tbl_books b ON r.book_id = b.book_id
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE LOWER(TRIM(COALESCE(r.status, ''))) = 'approved'
              AND (
                (r.pickup_deadline IS NOT NULL AND r.pickup_deadline < CURDATE())
                OR EXISTS (
                    SELECT 1 FROM tbl_tokens t
                    WHERE t.request_id = r.request_id
                      AND (t.status = 'Expired'
                           OR (t.status = 'Active' AND t.expiry_date IS NOT NULL
                               AND t.expiry_date < CURDATE()))
                )
              )
            ORDER BY r.pickup_deadline ASC, r.approved_date ASC
            """
        )
        out["expired_pickups"] = _tracking_json_rows(cur.fetchall())
        out["counts"]["expired_pickups"] = len(out["expired_pickups"])

    try:
        _safe_exec("active_loans", _load_active)
        _safe_exec("awaiting_pickup", _load_awaiting)
        _safe_exec("book_requests", _load_requests)
        _safe_exec("expired_pickups", _load_expired)
        return jsonify(out), 200
    finally:
        cur.close()
        conn.close()


@app.route("/staff/validate-pickup-token", methods=["POST"])
@require_staff
def staff_validate_pickup_token():
    """Validate a pickup token without issuing (tbl_tokens + legacy pickup_token)."""
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    if not token:
        return jsonify({"valid": False, "message": "Missing token"}), 400
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT t.token_id, t.status AS tstatus, t.expiry_date, r.*, s.fname, s.lname, s.roll_number
            FROM tbl_tokens t
            JOIN tbl_book_requests r ON t.request_id = r.request_id
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE t.token_value = %s
            """,
            (token,),
        )
        row = cur.fetchone()
        if row:
            if row.get("tstatus") == "Used" or row.get("status") == "Picked_up":
                return jsonify({"valid": False, "message": "Token already used", "reason": "used"}), 200
            exp = row.get("expiry_date")
            if exp and datetime.now().date() > exp:
                try:
                    cur.execute(
                        "UPDATE tbl_tokens SET status = 'Expired' WHERE token_id = %s",
                        (row["token_id"],),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                return jsonify({"valid": False, "message": "Token expired", "reason": "expired"}), 200
            if row.get("status") != "Approved":
                return jsonify(
                    {"valid": False, "message": f"Request status is {row.get('status')}", "reason": "status"}
                ), 200
            return jsonify({"valid": True, "message": "Token is valid", "request_id": row["request_id"]}), 200

        cur.execute(
            """
            SELECT r.*, s.fname, s.lname, s.roll_number
            FROM tbl_book_requests r
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE r.pickup_token = %s AND r.status = 'Approved'
            """,
            (token,),
        )
        req = cur.fetchone()
        if not req:
            return jsonify({"valid": False, "message": "Invalid token", "reason": "not_found"}), 200
        if req.get("pickup_deadline"):
            deadline = datetime.strptime(str(req["pickup_deadline"]), "%Y-%m-%d").date()
            if datetime.now().date() > deadline:
                return jsonify({"valid": False, "message": "Pickup deadline passed", "reason": "expired"}), 200
        return jsonify({"valid": True, "message": "Token is valid (legacy)", "request_id": req["request_id"]}), 200
    finally:
        cur.close()
        conn.close()


@app.route("/staff/verify-pickup-token", methods=["POST"])
@app.route("/staff/process-pickup", methods=["POST"])
@require_staff
def staff_process_pickup():
    """Process book pickup - verify token and issue book"""
    data = request.get_json(silent=True) or {}
    token = data.get("token")
    
    if not token:
        return jsonify({"message": "Missing token"}), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        token_id_for_update = None
        cur.execute(
            """
            SELECT t.token_id, t.status AS tstatus, t.expiry_date, r.*, s.fname, s.lname, s.roll_number
            FROM tbl_tokens t
            JOIN tbl_book_requests r ON t.request_id = r.request_id
            JOIN tbl_students s ON r.student_id = s.student_id
            WHERE t.token_value = %s AND r.status = 'Approved'
            """,
            (token,),
        )
        req = cur.fetchone()
        if req:
            token_id_for_update = req.get("token_id")
            if req.get("tstatus") == "Used":
                return jsonify({"message": "This pickup token was already used", "used": True}), 400
            exp = req.get("expiry_date")
            if exp and datetime.now().date() > exp:
                try:
                    cur.execute(
                        "UPDATE tbl_tokens SET status = 'Expired' WHERE token_id = %s",
                        (token_id_for_update,),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                return jsonify({
                    "message": "Pickup token has expired. Please request again.",
                    "expired": True
                }), 400
        
        if not req:
            cur.execute("""
                SELECT r.*, s.fname, s.lname, s.roll_number
                FROM tbl_book_requests r
                JOIN tbl_students s ON r.student_id = s.student_id
                WHERE r.pickup_token = %s AND r.status = 'Approved'
            """, (token,))
            req = cur.fetchone()
        
        if not req:
            cur.execute("""
                SELECT r.*, s.fname, s.lname, s.roll_number
                FROM tbl_book_requests r
                JOIN tbl_students s ON r.student_id = s.student_id
                WHERE r.pickup_token = %s
            """, (token,))
            req = cur.fetchone()
            if req:
                if req['status'] == 'Picked_up':
                    return jsonify({"message": "This book has already been picked up"}), 400
                elif req['status'] != 'Approved':
                    return jsonify({"message": f"Request status is {req['status']}, not Approved"}), 400
            return jsonify({"message": "Invalid token or request not found"}), 404
        
        if not token_id_for_update and req.get('pickup_deadline'):
            deadline = datetime.strptime(str(req['pickup_deadline']), '%Y-%m-%d').date()
            if datetime.now().date() > deadline:
                return jsonify({
                    "message": "Pickup token has expired. Please request again.",
                    "expired": True
                }), 400
        
        # Get loan period from policy
        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
        policy = cur.fetchone()
        loan_days = int(policy['policy_value'].split()[0]) if policy and policy['policy_value'] else 14
        
        due_date = (datetime.now() + timedelta(days=loan_days)).strftime('%Y-%m-%d')
        
        # Get book details
        book_title = "Unknown Book"
        book_author = "Unknown"
        if req.get('book_id'):
            cur.execute("SELECT title, author FROM tbl_books WHERE book_id = %s", (req['book_id'],))
            book = cur.fetchone()
            if book:
                book_title = book['title']
                book_author = book['author']
        
        # Get available physical copy and book_no
        item_id = None
        book_no = None
        if req.get('book_id'):
            cur.execute(
                "SELECT item_id, book_no FROM tbl_book_items WHERE book_id = %s AND status = 'Available' LIMIT 1",
                (req['book_id'],),
            )
            item = cur.fetchone()
            item_id = item['item_id'] if item else None
            book_no = item.get('book_no') if item else None

        if not item_id:
            return jsonify({"message": "No available copy found for this book."}), 400
        
        # Validate required fields before insert
        if not req.get('student_id'):
            return jsonify({"error": "Missing student_id"}), 400
        if not req.get('book_id'):
            return jsonify({"error": "Missing book_id"}), 400
        
        # Debug log
        print("Insert Data:", req['student_id'], req['book_id'], item_id)
        
        # Create issue record - include ALL required fields
        cur.execute("""
            INSERT INTO tbl_issue (student_id, user_id, book_id, item_id, book_no, issue_date, due_date, status, created_at)
            VALUES (%s, %s, %s, %s, %s, CURDATE(), %s, 'Issued', NOW())
        """, (req['student_id'], req['student_id'], req['book_id'], item_id, book_no, due_date))
        issue_id = cur.lastrowid
        _flag_issue_issued_notify_pending(cur, issue_id)
        
        # Update book item status if available
        if item_id:
            cur.execute("UPDATE tbl_book_items SET status = 'Issued' WHERE item_id = %s", (item_id,))
        
        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Picked_up', picked_up_date = NOW()
            WHERE request_id = %s
        """, (req['request_id'],))
        if token_id_for_update:
            try:
                cur.execute(
                    "UPDATE tbl_tokens SET status = 'Used' WHERE token_id = %s",
                    (token_id_for_update,),
                )
            except Exception:
                pass
        
        conn.commit()
        
        return jsonify({
            "message": "Book issued successfully!",
            "success": True,
            "issue_id": issue_id,
            "book_no": book_no,
            "student_name": f"{req['fname']} {req['lname']}",
            "roll_number": req.get('roll_number'),
            "book_title": book_title,
            "author": book_author,
            "due_date": due_date,
            "loan_days": loan_days
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


def generate_pickup_token():
    """Generate a unique 6-digit alphanumeric token for book pickup"""
    import secrets
    import string
    chars = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(chars) for _ in range(6))

@app.route("/staff/generate-token", methods=["POST"])
@require_staff
def staff_generate_token():
    """Generate a pickup token for an approved request"""
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id")
    
    if not request_id:
        return jsonify({"message": "Missing request_id"}), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Check if request is approved
        cur.execute("SELECT * FROM tbl_book_requests WHERE request_id = %s AND status = 'Approved'", (request_id,))
        req = cur.fetchone()
        
        if not req:
            return jsonify({"message": "Request not found or not approved"}), 404
        
        # Generate token
        token = generate_pickup_token()
        
        # Update request with token
        cur.execute("""
            UPDATE tbl_book_requests
            SET pickup_token = %s, token_generated_date = NOW()
            WHERE request_id = %s
        """, (token, request_id))
        conn.commit()
        
        # Fetch updated request with student info
        cur.execute("""
            SELECT r.*, s.fname, s.lname, b.title
            FROM tbl_book_requests r
            JOIN tbl_students s ON r.student_id = s.student_id
            JOIN tbl_books b ON r.book_id = b.book_id
            WHERE r.request_id = %s
        """, (request_id,))
        updated_req = cur.fetchone()
        
        return jsonify({
            "message": "Token generated successfully",
            "token": token,
            "student_name": f"{updated_req['fname']} {updated_req['lname']}",
            "book_title": updated_req['title']
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/book-pickup", methods=["POST"])
def student_book_pickup():
    """Mark that student has picked up the book using token"""
    data = request.get_json(silent=True) or {}
    login_id = data.get("login_id")
    token = data.get("token")
    
    if not login_id or not token:
        return jsonify({"message": "Missing login_id or token"}), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Find student
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        student = cur.fetchone()
        
        if not student:
            return jsonify({"message": "Student not found"}), 404
        
        # Find request with this token
        cur.execute("""
            SELECT * FROM tbl_book_requests
            WHERE pickup_token = %s AND student_id = %s AND status = 'Approved'
        """, (token, student['student_id']))
        req = cur.fetchone()
        
        if not req:
            return jsonify({"message": "Invalid token or request not found"}), 404
        
        # Create issue record (book is now issued)
        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
        policy = cur.fetchone()
        loan_days = int(policy['policy_value'].split()[0]) if policy and policy['policy_value'] else 14
        
        due_date = (datetime.now() + timedelta(days=loan_days)).strftime('%Y-%m-%d')

        # Reserve an available physical copy (matches your workflow + keeps duplicates prevention correct).
        cur.execute(
            "SELECT item_id, book_no FROM tbl_book_items WHERE book_id = %s AND status = 'Available' LIMIT 1",
            (req["book_id"],),
        )
        item = cur.fetchone()
        item_id = item["item_id"] if item else None
        book_no = item.get("book_no") if item else None
        if not item_id:
            return jsonify({"message": "No available copy found for this book."}), 400
        
        cur.execute("""
            INSERT INTO tbl_issue (student_id, user_id, book_id, item_id, book_no, issue_date, due_date, status, created_at)
            VALUES (%s, %s, %s, %s, %s, CURDATE(), %s, 'Issued', NOW())
        """, (student["student_id"], login_id, req['book_id'], item_id, book_no, due_date))

        # mysql-connector sometimes returns 0 for lastrowid on cursor(dictionary=True),
        # so we explicitly read LAST_INSERT_ID().
        cur.execute("SELECT LAST_INSERT_ID() AS issue_id")
        issue_id = cur.fetchone()["issue_id"]
        _flag_issue_issued_notify_pending(cur, issue_id)

        # Mark the selected copy as issued.
        cur.execute("UPDATE tbl_book_items SET status = 'Issued' WHERE item_id = %s", (item_id,))
        
        # Update request status to Picked_up
        cur.execute("""
            UPDATE tbl_book_requests
            SET status = 'Picked_up', picked_up_date = NOW()
            WHERE request_id = %s
        """, (req['request_id'],))
        
        conn.commit()
        
        # Get book details
        cur.execute("SELECT title, author FROM tbl_books WHERE book_id = %s", (req['book_id'],))
        book = cur.fetchone()
        
        return jsonify({
            "message": "Book picked up successfully!",
            "issue_id": issue_id,
            "book_no": book_no,
            "book_title": book['title'],
            "author": book['author'],
            "due_date": due_date,
            "loan_days": loan_days
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/active-loans/<int:login_id>", methods=["GET"])
def student_active_loans(login_id):
    """Get currently issued books for a student (same borrower scope as borrow/request limits)."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # tbl_issue.user_id may be login_id or tbl_students.student_id; staff desk often stores student_id only.
        sc_where, sc_params = _student_scope_bind(login_id, cur)
        cur.execute(
            f"""
            SELECT i.issue_id, i.book_id, COALESCE(b.title, '(Unknown title)') AS title,
                   COALESCE(b.author, '—') AS author, i.issue_date, i.due_date,
                   i.status, COALESCE(i.book_no, bi.book_no) AS book_no,
                   c.cat_name AS category_name, s.subcat_name,
                   DATEDIFF(i.due_date, CURDATE()) AS days_remaining
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            WHERE {sc_where}
              AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
            ORDER BY i.due_date ASC
            """,
            sc_params,
        )
        loans = cur.fetchall()
        
        # Calculate fine for each overdue book
        for loan in loans:
            if loan['status'] == 'Overdue' or (loan['due_date'] and loan['due_date'] < datetime.now().date()):
                cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Fine Per Day'")
                p_row = cur.fetchone()
                fine_per_day = float(p_row['policy_value']) if p_row and p_row['policy_value'] else 10.0
                
                days_overdue = max(0, (datetime.now().date() - loan['due_date']).days)
                loan['fine_amount'] = days_overdue * fine_per_day
            else:
                loan['fine_amount'] = 0
        
        return jsonify(_mysql_rows_json_safe(loans)), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/issued-history/<int:login_id>", methods=["GET"])
def student_issued_history(login_id):
    """Get return history for a student (same borrower scope as borrow/request limits)."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        sc_where, sc_params = _student_scope_bind(login_id, cur)
        cur.execute(
            f"""
            SELECT i.issue_id, i.book_id, COALESCE(b.title, '(Unknown title)') AS title,
                   COALESCE(b.author, '—') AS author, i.issue_date, i.due_date,
                   i.status, i.fine_amount, i.return_date,
                   COALESCE(i.book_no, bi.book_no) AS book_no,
                   c.cat_name AS category_name
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            WHERE {sc_where}
              AND LOWER(TRIM(COALESCE(i.status, ''))) = 'returned'
            ORDER BY i.return_date DESC
            LIMIT 50
            """,
            sc_params,
        )
        history = cur.fetchall()
        return jsonify(_mysql_rows_json_safe(history)), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

@app.route("/student/pending-fines/<int:login_id>", methods=["GET"])
def student_pending_fines(login_id):
    """Unpaid rows from tbl_fine for this student (aligned with staff register)."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT student_id FROM tbl_students WHERE log_id = %s", (login_id,))
        stu = cur.fetchone()
        sid = stu["student_id"] if stu else None
        try:
            if sid is not None:
                cur.execute(
                    """
                    SELECT
                        f.fine_id,
                        f.amount AS fine_amount,
                        f.status,
                        i.issue_id,
                        i.book_id,
                        COALESCE(b.title, '(Book unavailable)') AS title,
                        b.author,
                        b.isbn,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        i.due_date,
                        COALESCE(r.return_date, i.return_date) AS returned_date,
                        GREATEST(
                            0,
                            DATEDIFF(
                                COALESCE(DATE(r.return_date), DATE(i.return_date), CURDATE()),
                                DATE(i.due_date)
                            )
                        ) AS days_overdue
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                      AND (i.user_id = %s OR i.student_id = %s)
                    ORDER BY f.fine_id DESC
                    """,
                    (login_id, sid),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        f.fine_id,
                        f.amount AS fine_amount,
                        f.status,
                        i.issue_id,
                        i.book_id,
                        COALESCE(b.title, '(Book unavailable)') AS title,
                        b.author,
                        b.isbn,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        i.due_date,
                        COALESCE(r.return_date, i.return_date) AS returned_date,
                        GREATEST(
                            0,
                            DATEDIFF(
                                COALESCE(DATE(r.return_date), DATE(i.return_date), CURDATE()),
                                DATE(i.due_date)
                            )
                        ) AS days_overdue
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = COALESCE(r.issue_id, f.issue_id)
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                      AND i.user_id = %s
                    ORDER BY f.fine_id DESC
                    """,
                    (login_id,),
                )
            fines = cur.fetchall()
        except mysql.connector.Error as qerr:
            if getattr(qerr, "errno", None) != 1054:
                raise
            if sid is not None:
                cur.execute(
                    """
                    SELECT
                        f.fine_id,
                        f.amount AS fine_amount,
                        f.status,
                        i.issue_id,
                        i.book_id,
                        COALESCE(b.title, '(Book unavailable)') AS title,
                        b.author,
                        b.isbn,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        i.due_date,
                        COALESCE(r.return_date, i.return_date) AS returned_date,
                        GREATEST(
                            0,
                            DATEDIFF(
                                COALESCE(DATE(r.return_date), DATE(i.return_date), CURDATE()),
                                DATE(i.due_date)
                            )
                        ) AS days_overdue
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                      AND (i.user_id = %s OR i.student_id = %s)
                    ORDER BY f.fine_id DESC
                    """,
                    (login_id, sid),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        f.fine_id,
                        f.amount AS fine_amount,
                        f.status,
                        i.issue_id,
                        i.book_id,
                        COALESCE(b.title, '(Book unavailable)') AS title,
                        b.author,
                        b.isbn,
                        COALESCE(i.book_no, bi.book_no) AS book_no,
                        i.due_date,
                        COALESCE(r.return_date, i.return_date) AS returned_date,
                        GREATEST(
                            0,
                            DATEDIFF(
                                COALESCE(DATE(r.return_date), DATE(i.return_date), CURDATE()),
                                DATE(i.due_date)
                            )
                        ) AS days_overdue
                    FROM tbl_fine f
                    LEFT JOIN tbl_return r ON f.return_id = r.return_id
                    LEFT JOIN tbl_issue i ON i.issue_id = r.issue_id
                    LEFT JOIN tbl_books b ON i.book_id = b.book_id
                    LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
                    WHERE LOWER(TRIM(COALESCE(f.status, ''))) = 'unpaid'
                      AND i.user_id = %s
                    ORDER BY f.fine_id DESC
                    """,
                    (login_id,),
                )
            fines = cur.fetchall()

        fine_per_day = _fine_per_day_from_cursor(cur)

        # Recalculate unpaid fine_amount using "₹20/day starting from due date"
        # so the student panel reflects increasing fines even if tbl_fine amounts are stale.
        today = date_cls.today()
        for f in fines:
            due_raw = f.get("due_date")
            due_d = None
            if due_raw is not None and hasattr(due_raw, "date"):
                due_d = due_raw.date()
            elif isinstance(due_raw, date_cls):
                due_d = due_raw
            else:
                try:
                    due_d = datetime.strptime(str(due_raw)[:10], "%Y-%m-%d").date() if due_raw else None
                except Exception:
                    due_d = None

            # SQL days_overdue is based on DATEDIFF(..., due_date) with GREATEST(0,...).
            # We include the due date itself as day 1 => +1.
            base_days = int(float(f.get("days_overdue") or 0))
            if due_d and due_d <= today:
                inclusive_days = base_days + 1
                f["days_overdue"] = inclusive_days
                f["fine_amount"] = round(inclusive_days * float(fine_per_day), 2)

        seen_issue_ids = {int(f.get("issue_id")) for f in fines if f.get("issue_id") is not None}
        sc_where, sc_params = _student_scope_bind(login_id, cur)
        cur.execute(
            f"""
            SELECT i.issue_id, i.book_id, i.due_date, i.return_date,
                   COALESCE(b.title, '(Book unavailable)') AS title,
                   b.author, b.isbn,
                   COALESCE(i.book_no, bi.book_no) AS book_no
            FROM tbl_issue i
            LEFT JOIN tbl_books b ON i.book_id = b.book_id
            LEFT JOIN tbl_book_items bi ON i.item_id = bi.item_id
            WHERE {sc_where}
              AND LOWER(TRIM(COALESCE(i.status, ''))) IN ('issued', 'overdue')
              AND i.due_date IS NOT NULL
              AND DATE(i.due_date) <= CURDATE()
            ORDER BY i.issue_id DESC
            """,
            sc_params,
        )
        overdue_active = cur.fetchall()
        for irow in overdue_active:
            issue_id = irow.get("issue_id")
            if issue_id is None or int(issue_id) in seen_issue_ids:
                continue
            days_overdue = _days_past_due(irow.get("due_date"))
            # Fine starts on due date => include due date itself as day 1.
            accrued_days = days_overdue + 1
            accrued = round(accrued_days * float(fine_per_day), 2)
            fines.append(
                {
                    "fine_id": None,
                    "fine_amount": accrued,
                    "status": "Unpaid",
                    "issue_id": issue_id,
                    "book_id": irow.get("book_id"),
                    "title": irow.get("title") or "(Book unavailable)",
                    "author": irow.get("author"),
                    "isbn": irow.get("isbn"),
                    "book_no": irow.get("book_no"),
                    "due_date": irow.get("due_date"),
                    "returned_date": irow.get("return_date"),
                    "days_overdue": accrued_days,
                    "is_accrued": True,
                }
            )

        total_fine = sum(float(f.get("fine_amount") or 0) for f in fines)
        return jsonify({"fines": fines, "total_fine": total_fine, "count": len(fines)}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()

# ---------- STAFF E-JOURNAL ROUTES ----------

@app.route("/staff/ejournals", methods=["GET", "POST"])
@require_staff
def staff_ejournals():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == "GET":
        cur.execute("""
            SELECT j.*, s.subcat_name, c.cat_name
            FROM tbl_ejournal j
            LEFT JOIN tbl_subcategory s ON j.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            ORDER BY j.added_date DESC
        """)
        data = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(data)

    d = request.json or {}
    title = str(d.get("title", "")).strip()
    link = str(d.get("link", "")).strip()
    description = str(d.get("description", "")).strip() or None
    subcat_id = d.get("subcat_id")
    file_path = str(d.get("file_path", "")).strip() or "-"
    ejournal_image = str(d.get("ejournal_image", "")).strip() or None

    if not title or not link:
        cur.close()
        conn.close()
        return jsonify({"message": "Title and Link are required"}), 400
    try:
        subcat_id = int(subcat_id)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "Subject (subcategory) is required"}), 400
    cur.execute("SELECT 1 FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Selected subject does not exist"}), 400

    staff_id = d.get("staff_id")
    try:
        staff_id = int(staff_id) if staff_id is not None else None
    except (TypeError, ValueError):
        staff_id = None
    if not staff_id:
        login_hdr = request.headers.get("X-Login-Id")
        try:
            lid = int(login_hdr) if login_hdr else None
        except (TypeError, ValueError):
            lid = None
        if lid:
            cur.execute("SELECT staff_id FROM tbl_staff WHERE log_id = %s", (lid,))
            row = cur.fetchone()
            if row:
                staff_id = row["staff_id"] if isinstance(row, dict) else row[0]
    if not staff_id:
        cur.close()
        conn.close()
        return jsonify({"message": "Staff profile not linked to this login."}), 400
    cur.execute("SELECT 1 FROM tbl_staff WHERE staff_id = %s", (staff_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Invalid staff selection"}), 400

    cur.execute("SELECT ejournal_id FROM tbl_ejournal WHERE LOWER(title) = LOWER(%s)", (title,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "An E-Journal with this title already exists"}), 400

    try:
        cur.execute(
            """
            INSERT INTO tbl_ejournal (
                staff_id, title, link, description, subcat_id,
                subscription_start, subscription_end, file_path, ejournal_image
            )
            VALUES (%s, %s, %s, %s, %s, NULL, NULL, %s, %s)
            """,
            (staff_id, title, link, description, subcat_id, file_path, ejournal_image),
        )
    except mysql.connector.Error as ins_err:
        if getattr(ins_err, "errno", None) == 1054:
            try:
                cur.execute(
                    """
                    INSERT INTO tbl_ejournal (staff_id, title, link, description, subcat_id, file_path, ejournal_image)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (staff_id, title, link, description, subcat_id, file_path, ejournal_image),
                )
            except mysql.connector.Error as ins2:
                cur.close()
                conn.close()
                return jsonify({"message": "Could not add e-journal.", "error": str(ins2)}), 500
        else:
            cur.close()
            conn.close()
            return jsonify({"message": "Could not add e-journal.", "error": str(ins_err)}), 500
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "E-Journal added"}), 201

@app.route("/staff/ejournals/<int:journal_id>", methods=["PUT", "DELETE"])
@require_staff
def staff_ejournal_detail(journal_id):
    conn = get_db()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute("DELETE FROM tbl_ejournal WHERE ejournal_id = %s", (journal_id,))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"}), 200
        
    d = request.json or {}
    title = str(d.get("title", "")).strip()
    link = str(d.get("link", "")).strip()
    description = str(d.get("description", "")).strip() or None
    subcat_id = d.get("subcat_id")
    file_path = str(d.get("file_path", "")).strip() or "-"
    ejournal_image = str(d.get("ejournal_image", "")).strip() or None

    if not title or not link:
        cur.close()
        conn.close()
        return jsonify({"message": "Title and Link are required"}), 400
    try:
        subcat_id = int(subcat_id)
    except (TypeError, ValueError):
        cur.close()
        conn.close()
        return jsonify({"message": "Subject (subcategory) is required"}), 400
    cur.execute("SELECT 1 FROM tbl_subcategory WHERE subcat_id = %s", (subcat_id,))
    if not cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Selected subject does not exist"}), 400

    cur.execute(
        "SELECT 1 FROM tbl_ejournal WHERE LOWER(title) = LOWER(%s) AND ejournal_id <> %s LIMIT 1",
        (title, journal_id),
    )
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Another e-journal already uses this title."}), 409

    staff_id = d.get("staff_id")
    try:
        staff_id = int(staff_id) if staff_id is not None else None
    except (TypeError, ValueError):
        staff_id = None
    if not staff_id:
        login_hdr = request.headers.get("X-Login-Id")
        try:
            lid = int(login_hdr) if login_hdr else None
        except (TypeError, ValueError):
            lid = None
        if lid:
            cur.execute("SELECT staff_id FROM tbl_staff WHERE log_id = %s", (lid,))
            row = cur.fetchone()
            if row:
                staff_id = row[0] if not isinstance(row, dict) else row["staff_id"]
    if not staff_id:
        cur.close()
        conn.close()
        return jsonify({"message": "Staff profile not linked to this login."}), 400

    try:
        cur.execute(
            """
            UPDATE tbl_ejournal
            SET staff_id=%s, title=%s, link=%s, description=%s, subcat_id=%s,
                subscription_start=NULL, subscription_end=NULL,
                file_path=%s, ejournal_image=%s
            WHERE ejournal_id=%s
            """,
            (staff_id, title, link, description, subcat_id, file_path, ejournal_image, journal_id),
        )
    except mysql.connector.Error as upd_err:
        if getattr(upd_err, "errno", None) == 1054:
            cur.execute(
                """
                UPDATE tbl_ejournal
                SET staff_id=%s, title=%s, link=%s, description=%s, subcat_id=%s, file_path=%s, ejournal_image=%s
                WHERE ejournal_id=%s
                """,
                (staff_id, title, link, description, subcat_id, file_path, ejournal_image, journal_id),
            )
        else:
            cur.close()
            conn.close()
            return jsonify({"message": "Could not update e-journal.", "error": str(upd_err)}), 500
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"}), 200

@app.route("/staff/profile", methods=["GET"])
@require_staff
def staff_profile_get():
    """Current user's staff row + login summary for the profile page."""
    login_id = request.headers.get("X-Login-Id") or (request.args.get("login_id"))
    if not login_id and request.is_json:
        login_id = (request.json or {}).get("login_id")
    try:
        login_id = int(login_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Invalid login"}), 400
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            "SELECT login_id, name, email, role FROM login WHERE login_id = %s",
            (login_id,),
        )
        login_row = cur.fetchone()
        if not login_row:
            return jsonify({"message": "User not found"}), 404
        cur.execute(
            """
            SELECT staff_id, fname, lname, email, phone
            FROM tbl_staff
            WHERE log_id = %s
            LIMIT 1
            """,
            (login_id,),
        )
        staff_row = cur.fetchone()
        if staff_row:
            return jsonify(
                {
                    "login_id": login_id,
                    "staff_id": staff_row.get("staff_id"),
                    "fname": staff_row.get("fname") or "",
                    "lname": staff_row.get("lname") or "",
                    "email": staff_row.get("email") or "",
                    "phone": staff_row.get("phone") or "",
                    "has_staff_record": True,
                }
            ), 200
        return jsonify(
            {
                "login_id": login_id,
                "staff_id": None,
                "fname": "",
                "lname": "",
                "email": login_row.get("email") or "",
                "phone": "",
                "has_staff_record": False,
            }
        ), 200
    finally:
        cur.close()
        conn.close()


@app.route("/student/profile", methods=["GET"])
@require_role(["student", "user"])
def student_profile_get():
    login_id = request.headers.get("X-Login-Id") or request.args.get("login_id")
    if not login_id and request.is_json:
        login_id = (request.json or {}).get("login_id")
    try:
        login_id = int(login_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Invalid login"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SHOW COLUMNS FROM tbl_students")
        cols = {str(r.get("Field") or r.get("field") or "").lower() for r in cur.fetchall()}
        id_col = "roll_number" if "roll_number" in cols else ("admission_no" if "admission_no" in cols else None)
        dept_select = "COALESCE(department, '') AS department" if "department" in cols else "'' AS department"
        if not id_col:
            return jsonify({"message": "Student profile schema is not available."}), 500
        cur.execute(
            f"""
            SELECT student_id, fname, lname, phone, email, {id_col} AS roll_number,
                   COALESCE(course, '') AS course, COALESCE(admission_year, '') AS admission_year,
                   {dept_select}
            FROM tbl_students
            WHERE log_id = %s
            LIMIT 1
            """,
            (login_id,),
        )
        row = cur.fetchone()
        if row:
            return jsonify(row), 200
        return jsonify({"message": "Student profile not found"}), 404
    finally:
        cur.close()
        conn.close()


@app.route("/update-profile", methods=["POST"])
def update_profile():
    data = request.get_json(silent=True) or {}
    login_id = data.get("login_id")
    name = data.get("name")
    email = data.get("email")
    new_password = data.get("new_password")
    
    if not login_id:
        return jsonify({"error": "Login ID is required"}), 400
    
    # Validate input types
    try:
        login_id = int(login_id)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid login ID format"}), 400
    
    # Validate password if provided
    if new_password:
        if len(new_password) < 6:
            return jsonify({"error": "Password must be at least 6 characters long"}), 400
        if not any(c.isupper() for c in new_password):
            return jsonify({"error": "Password must contain at least one uppercase letter"}), 400
        if not any(c.islower() for c in new_password):
            return jsonify({"error": "Password must contain at least one lowercase letter"}), 400
        if not any(c.isdigit() for c in new_password):
            return jsonify({"error": "Password must contain at least one digit"}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Verify user exists
        cur.execute("SELECT login_id, role FROM login WHERE login_id = %s", (login_id,))
        login_exists = cur.fetchone()
        if not login_exists:
            return jsonify({"error": "User not found"}), 404

        cur.execute(
            """
            SELECT student_id, fname, lname, email, phone, course, admission_year
            FROM tbl_students
            WHERE log_id = %s
            LIMIT 1
            """,
            (login_id,),
        )
        student_row = cur.fetchone()

        cur.execute(
            """
            SELECT staff_id, fname, lname, email, phone
            FROM tbl_staff
            WHERE log_id = %s
            LIMIT 1
            """,
            (login_id,),
        )
        staff_row = cur.fetchone()

        if student_row:
            cur.execute("SHOW COLUMNS FROM tbl_students")
            col_names = {str(r.get("Field") or r.get("field") or "").lower() for r in cur.fetchall()}
            id_col = "roll_number" if "roll_number" in col_names else ("admission_no" if "admission_no" in col_names else None)
            if not id_col:
                return jsonify({"error": "Student identifier column is missing."}), 500

            fname = str(data.get("fname") or "").strip()
            lname = str(data.get("lname") or "").strip()
            email_in = data.get("email")
            phone_raw = data.get("phone")
            roll_number = str(data.get("roll_number") or "").strip()
            course = str(data.get("course") or "").strip()
            admission_year = str(data.get("admission_year") or "").strip()

            if not fname or not lname:
                return jsonify({"error": "First name and last name are required."}), 400
            if email_in is None or not str(email_in).strip():
                return jsonify({"error": "Email is required."}), 400
            email_norm = str(email_in).strip()
            if "@" not in email_norm or email_norm.count("@") != 1:
                return jsonify({"error": "Enter a valid email address."}), 400
            if not roll_number:
                return jsonify({"error": "Roll number is required."}), 400

            phone_digits = _normalize_staff_phone(phone_raw)
            if phone_digits and (len(phone_digits) < 10 or len(phone_digits) > 15):
                return jsonify({"error": "Phone must contain 10 to 15 digits."}), 400
            if admission_year and (not admission_year.isdigit() or len(admission_year) != 4):
                return jsonify({"error": "Admission year must be a 4-digit year."}), 400

            sid = int(student_row["student_id"])
            cur.execute(
                """
                SELECT student_id FROM tbl_students
                WHERE LOWER(TRIM(COALESCE(email, ''))) = LOWER(TRIM(%s))
                  AND student_id <> %s
                LIMIT 1
                """,
                (email_norm, sid),
            )
            if cur.fetchone():
                return jsonify({"error": "Another student already uses this email."}), 409
            cur.execute(
                f"""
                SELECT student_id FROM tbl_students
                WHERE LOWER(TRIM(COALESCE({id_col}, ''))) = LOWER(TRIM(%s))
                  AND student_id <> %s
                LIMIT 1
                """,
                (roll_number, sid),
            )
            if cur.fetchone():
                return jsonify({"error": "Another student already uses this roll number."}), 409
            if phone_digits and _student_phone_taken(cur, phone_digits, sid):
                return jsonify({"error": "This phone number is already registered to another student."}), 409
            cur.execute(
                "SELECT login_id FROM login WHERE LOWER(TRIM(email)) = LOWER(TRIM(%s)) AND login_id <> %s",
                (email_norm, login_id),
            )
            if cur.fetchone():
                return jsonify({"error": "This email is already registered to another account."}), 409

            cur.execute(
                f"""
                UPDATE tbl_students
                SET fname = %s, lname = %s, email = %s, phone = %s, {id_col} = %s, course = %s, admission_year = %s
                WHERE student_id = %s
                """,
                (fname, lname, email_norm, phone_digits or None, roll_number, course or None, admission_year or None, sid),
            )
            name = f"{fname} {lname}".strip()
            email = email_norm

        elif staff_row:
            fname = str(data.get("fname") or "").strip()
            lname = str(data.get("lname") or "").strip()
            email_in = data.get("email")
            phone_raw = data.get("phone")
            if not fname or not lname:
                return jsonify({"error": "First name and last name are required."}), 400
            if email_in is None or not str(email_in).strip():
                return jsonify({"error": "Email is required."}), 400
            email_norm = str(email_in).strip()
            if "@" not in email_norm or email_norm.count("@") != 1:
                return jsonify({"error": "Enter a valid email address."}), 400
            old_staff_email = (staff_row.get("email") or "").strip().lower()
            if email_norm.lower() != old_staff_email and not _staff_email_domain_ok(email_norm):
                return jsonify(
                    {
                        "error": "Staff email must use an allowed college domain "
                        f"({', '.join(_staff_allowed_email_domains())}).",
                    }
                ), 400
            phone_digits = _normalize_staff_phone(phone_raw)
            if len(phone_digits) < 10 or len(phone_digits) > 15:
                return jsonify({"error": "Phone must contain 10 to 15 digits."}), 400
            sid = int(staff_row["staff_id"])
            cur.execute(
                """
                SELECT staff_id FROM tbl_staff
                WHERE LOWER(TRIM(COALESCE(email, ''))) = LOWER(TRIM(%s))
                  AND staff_id <> %s
                LIMIT 1
                """,
                (email_norm, sid),
            )
            if cur.fetchone():
                return jsonify({"error": "Another staff member already uses this email."}), 409
            if _staff_phone_taken(cur, phone_digits, sid):
                return jsonify({"error": "This phone number is already registered to another staff member."}), 409
            cur.execute(
                "SELECT login_id FROM login WHERE LOWER(TRIM(email)) = LOWER(TRIM(%s)) AND login_id <> %s",
                (email_norm, login_id),
            )
            if cur.fetchone():
                return jsonify({"error": "This email is already registered to another account."}), 409
            display_name = f"{fname} {lname}".strip()
            cur.execute(
                """
                UPDATE tbl_staff
                SET fname = %s, lname = %s, email = %s, phone = %s
                WHERE staff_id = %s
                """,
                (fname, lname, email_norm, phone_digits, sid),
            )
            name = display_name
            email = email_norm

        if email is not None:
            email_norm_login = str(email).strip()
            if email_norm_login:
                cur.execute(
                    "SELECT login_id FROM login WHERE LOWER(email) = LOWER(%s) AND login_id <> %s",
                    (email_norm_login, login_id),
                )
                if cur.fetchone():
                    return jsonify({"error": "This email is already registered to another account."}), 409
            email = email_norm_login or email

        if new_password:
            hashed_pwd = generate_password_hash(new_password)
            cur.execute(
                "UPDATE login SET name = %s, email = %s, password = %s WHERE login_id = %s",
                (name, email, hashed_pwd, login_id),
            )
        else:
            cur.execute("UPDATE login SET name = %s, email = %s WHERE login_id = %s", (name, email, login_id))
        
        conn.commit()
        return jsonify({"message": "Profile updated successfully"}), 200
    except Exception as e:
        app.logger.exception("Error in update_profile: %s", e)
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


def _order_and_expected_delivery_for_invoice(purchase_row):
    """Order date string and expected delivery = order date + vendor vd_lead_days (calendar days)."""
    raw = purchase_row.get("purchase_date")
    try:
        lead = int(purchase_row.get("vd_lead_days") or 0)
    except (TypeError, ValueError):
        lead = 0
    lead = max(0, min(730, lead))
    base = None
    if raw is not None:
        if isinstance(raw, datetime):
            base = raw.date()
        elif isinstance(raw, date_cls):
            base = raw
        else:
            s = str(raw).strip()[:10]
            try:
                base = datetime.strptime(s, "%Y-%m-%d").date()
            except ValueError:
                pass
    order_s = base.isoformat() if base else (str(raw)[:10] if raw else "—")
    exp_s = (base + timedelta(days=lead)).isoformat() if base else "—"
    return order_s, exp_s, lead


@app.route("/admin/purchases/<int:purchase_id>/invoice", methods=["GET"])
@require_staff
def admin_generate_purchase_invoice(purchase_id):
    """Generate an invoice for a purchase"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get purchase details (vd_lead_days: expected delivery = order date + lead)
        try:
            cur.execute(
                """
                SELECT p.*, b.title as book_title, b.author, b.isbn,
                       v.vd_name, v.vd_email, v.vd_phone, v.vd_lead_days,
                       s.subcat_name, c.cat_name
                FROM tbl_acquisition p
                LEFT JOIN tbl_books b ON p.book_id = b.book_id
                LEFT JOIN tbl_vendor v ON p.vendor_id = v.vd_id
                LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                WHERE p.acquisition_id = %s
                """,
                (purchase_id,),
            )
        except mysql.connector.Error as qerr:
            if getattr(qerr, "errno", None) != 1054:
                raise
            cur.execute(
                """
                SELECT p.*, b.title as book_title, b.author, b.isbn,
                       v.vd_name, v.vd_email, v.vd_phone,
                       s.subcat_name, c.cat_name
                FROM tbl_acquisition p
                LEFT JOIN tbl_books b ON p.book_id = b.book_id
                LEFT JOIN tbl_vendor v ON p.vendor_id = v.vd_id
                LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
                LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
                WHERE p.acquisition_id = %s
                """,
                (purchase_id,),
            )
        purchase = cur.fetchone()
        
        if not purchase:
            return jsonify({"error": "Purchase not found"}), 404

        order_date_s, expected_date_s, lead_days = _order_and_expected_delivery_for_invoice(purchase)
        
        # Generate invoice HTML
        invoice_html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Invoice - Purchase #{purchase['acquisition_id']}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        .invoice {{ max-width: 800px; margin: 0 auto; border: 2px solid #333; padding: 20px; }}
        .header {{ text-align: center; border-bottom: 2px solid #333; padding-bottom: 20px; margin-bottom: 20px; }}
        .company {{ font-size: 24px; font-weight: bold; color: #001f5b; }}
        .invoice-title {{ font-size: 28px; font-weight: bold; margin-top: 10px; }}
        .invoice-number {{ color: #666; margin-top: 5px; }}
        .details {{ display: flex; justify-content: space-between; margin-bottom: 30px; }}
        .vendor-info, .purchase-info {{ width: 45%; }}
        .vendor-info h4, .purchase-info h4 {{ border-bottom: 1px solid #ccc; padding-bottom: 5px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
        th {{ background-color: #001f5b; color: white; }}
        .total-row {{ font-weight: bold; font-size: 18px; }}
        .total-row td {{ background-color: #f5f5f5; }}
        .footer {{ margin-top: 40px; text-align: center; color: #666; font-size: 12px; }}
        .status {{ display: inline-block; padding: 5px 15px; border-radius: 5px; font-weight: bold; }}
        .status-pending {{ background-color: #ffc107; color: #000; }}
        .status-received {{ background-color: #28a745; color: #fff; }}
    </style>
</head>
<body>
    <div class="invoice">
        <div class="header">
            <div class="company">📚 Library Management System</div>
            <div class="invoice-title">PURCHASE INVOICE</div>
            <div class="invoice-number">Invoice #: {purchase['invoice_number'] or f'PUR-{purchase["acquisition_id"]:05d}'}</div>
        </div>
        
        <div class="details">
            <div class="vendor-info">
                <h4>Vendor Details</h4>
                <p><strong>{purchase['vd_name'] or 'N/A'}</strong></p>
                <p>Email: {purchase['vd_email'] or 'N/A'}</p>
                <p>Phone: {purchase['vd_phone'] or 'N/A'}</p>
            </div>
            <div class="purchase-info">
                <h4>Purchase Details</h4>
                <p><strong>Purchase ID:</strong> #{purchase['acquisition_id']}</p>
                <p><strong>Order date:</strong> {order_date_s}</p>
                <p><strong>Vendor lead time:</strong> {lead_days} calendar day(s)</p>
                <p><strong>Expected delivery:</strong> {expected_date_s} <span style="color:#666;font-size:0.9em;">(order date + vendor lead)</span></p>
                <p><strong>Status:</strong> <span class="status status-{str(purchase['status']).lower()}">{purchase['status'] or 'Pending'}</span></p>
            </div>
        </div>
        
        <table>
            <thead>
                <tr>
                    <th>Item</th>
                    <th>ISBN</th>
                    <th>Category</th>
                    <th>Qty</th>
                    <th>Unit Price</th>
                    <th>Total</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td>
                        <strong>{purchase['book_title'] or purchase['new_book_title'] or 'New Book'}</strong><br>
                        <small>Author: {purchase['author'] or purchase['new_book_author'] or 'N/A'}</small>
                    </td>
                    <td>{purchase['isbn'] or purchase['new_book_isbn'] or 'N/A'}</td>
                    <td>{purchase['cat_name'] or 'General'}</td>
                    <td>{purchase['quantity']}</td>
                    <td>₹{float(purchase['unit_price'] or 0):.2f}</td>
                    <td>₹{float(purchase['total_price'] or 0):.2f}</td>
                </tr>
            </tbody>
            <tfoot>
                <tr class="total-row">
                    <td colspan="5" style="text-align: right;">TOTAL AMOUNT:</td>
                    <td>₹{float(purchase['total_price'] or 0):.2f}</td>
                </tr>
            </tfoot>
        </table>
        
        <div class="footer">
            <p>Thank you for your business!</p>
            <p>Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p>Library Management System - All Rights Reserved</p>
        </div>
    </div>
</body>
</html>
"""
        return invoice_html, 200, {"Content-Type": "text/html"}
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    app.run(debug=True)
