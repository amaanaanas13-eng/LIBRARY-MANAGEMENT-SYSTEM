import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "lmsproject5566",
    "database": "lms_db",
}


def column_exists(cur, table_name: str, column_name: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = %s
          AND column_name = %s
        LIMIT 1
        """,
        (table_name, column_name),
    )
    return cur.fetchone() is not None


def table_exists(cur, table_name: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = DATABASE()
          AND table_name = %s
        LIMIT 1
        """,
        (table_name,),
    )
    return cur.fetchone() is not None


def exec_safe(cur, sql: str, label: str) -> None:
    try:
        cur.execute(sql)
        print(f"OK: {label}")
    except Exception as e:
        # Non-fatal: keep going so we can finish the whole migration.
        print(f"ERR: {label} -> {e}")


def main() -> None:
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()

    try:
        # ---- tbl_issue: returned_date ----
        if not column_exists(cur, "tbl_issue", "returned_date"):
            exec_safe(
                cur,
                "ALTER TABLE tbl_issue ADD COLUMN returned_date DATETIME NULL AFTER return_date",
                "tbl_issue.returned_date add",
            )

        # ---- tbl_fine: issue_id + paid_date ----
        if not column_exists(cur, "tbl_fine", "issue_id"):
            exec_safe(cur, "ALTER TABLE tbl_fine ADD COLUMN issue_id INT NULL", "tbl_fine.issue_id add")
        if not column_exists(cur, "tbl_fine", "paid_date"):
            exec_safe(cur, "ALTER TABLE tbl_fine ADD COLUMN paid_date DATETIME NULL", "tbl_fine.paid_date add")

        # Backfill issue_id for existing fines (if possible).
        exec_safe(
            cur,
            """
            UPDATE tbl_fine f
            SET f.issue_id = (
                SELECT r.issue_id
                FROM tbl_return r
                WHERE r.return_id = f.return_id
                LIMIT 1
            )
            WHERE f.issue_id IS NULL
            """,
            "Backfill tbl_fine.issue_id",
        )

        # Index for faster lookups used by unpaid-fine validation.
        exec_safe(cur, "CREATE INDEX IF NOT EXISTS idx_tbl_fine_issue_id ON tbl_fine(issue_id)", "tbl_fine.issue_id index")

        # ---- tbl_tokens ----
        if not table_exists(cur, "tbl_tokens"):
            exec_safe(
                cur,
                """
                CREATE TABLE tbl_tokens (
                    token_id INT NOT NULL AUTO_INCREMENT,
                    request_id INT NOT NULL,
                    token_value VARCHAR(100) NOT NULL,
                    expiry_date DATE NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'Active',
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (token_id),
                    UNIQUE KEY uniq_token_value (token_value),
                    UNIQUE KEY uniq_request_id (request_id),
                    CONSTRAINT fk_tokens_request
                        FOREIGN KEY (request_id) REFERENCES tbl_book_requests(request_id)
                        ON DELETE CASCADE
                )
                """,
                "tbl_tokens create",
            )

        # ---- Triggers ----
        # tbl_fine.issue_id
        exec_safe(cur, "DROP TRIGGER IF EXISTS trg_fine_set_issue_id", "Drop trg_fine_set_issue_id")
        exec_safe(
            cur,
            """
            CREATE TRIGGER trg_fine_set_issue_id
            BEFORE INSERT ON tbl_fine
            FOR EACH ROW
            BEGIN
              IF NEW.issue_id IS NULL OR NEW.issue_id = 0 THEN
                SET NEW.issue_id = (
                  SELECT r.issue_id
                  FROM tbl_return r
                  WHERE r.return_id = NEW.return_id
                  LIMIT 1
                );
              END IF;
            END
            """,
            "Create trg_fine_set_issue_id",
        )

        # tbl_fine.paid_date
        exec_safe(cur, "DROP TRIGGER IF EXISTS trg_fine_paid_date", "Drop trg_fine_paid_date")
        exec_safe(
            cur,
            """
            CREATE TRIGGER trg_fine_paid_date
            BEFORE UPDATE ON tbl_fine
            FOR EACH ROW
            BEGIN
              IF NEW.status = 'Paid' AND (OLD.status <> 'Paid' OR OLD.paid_date IS NULL) THEN
                SET NEW.paid_date = CURDATE();
              END IF;
            END
            """,
            "Create trg_fine_paid_date",
        )

        # tbl_issue.returned_date sync
        exec_safe(cur, "DROP TRIGGER IF EXISTS trg_issue_set_returned_date", "Drop trg_issue_set_returned_date")
        exec_safe(
            cur,
            """
            CREATE TRIGGER trg_issue_set_returned_date
            BEFORE UPDATE ON tbl_issue
            FOR EACH ROW
            BEGIN
              IF NEW.status = 'Returned' THEN
                SET NEW.returned_date = NEW.return_date;
              END IF;
            END
            """,
            "Create trg_issue_set_returned_date",
        )

        # Ensure tbl_issue.user_id always matches student's login_id (for consistent student queries).
        exec_safe(cur, "DROP TRIGGER IF EXISTS trg_issue_set_user_id", "Drop trg_issue_set_user_id")
        exec_safe(
            cur,
            """
            CREATE TRIGGER trg_issue_set_user_id
            BEFORE INSERT ON tbl_issue
            FOR EACH ROW
            BEGIN
              DECLARE v_log_id INT;
              SELECT log_id INTO v_log_id
              FROM tbl_students
              WHERE student_id = NEW.student_id
              LIMIT 1;

              IF v_log_id IS NOT NULL THEN
                SET NEW.user_id = v_log_id;
              END IF;
            END
            """,
            "Create trg_issue_set_user_id",
        )

        # Sync tbl_tokens with tbl_book_requests status.
        exec_safe(cur, "DROP TRIGGER IF EXISTS trg_book_requests_tokens_sync", "Drop trg_book_requests_tokens_sync")
        exec_safe(
            cur,
            """
            CREATE TRIGGER trg_book_requests_tokens_sync
            AFTER UPDATE ON tbl_book_requests
            FOR EACH ROW
            BEGIN
              IF NEW.status = 'Approved' AND NEW.pickup_token IS NOT NULL AND NEW.pickup_deadline IS NOT NULL THEN
                INSERT INTO tbl_tokens (request_id, token_value, expiry_date, status)
                VALUES (NEW.request_id, NEW.pickup_token, NEW.pickup_deadline, 'Active')
                ON DUPLICATE KEY UPDATE
                  token_value = NEW.pickup_token,
                  expiry_date = NEW.pickup_deadline,
                  status = 'Active';

              ELSEIF NEW.status = 'Picked_up' THEN
                UPDATE tbl_tokens
                SET status = 'Used'
                WHERE request_id = NEW.request_id;

              ELSEIF NEW.status = 'Expired' THEN
                UPDATE tbl_tokens
                SET status = 'Expired'
                WHERE request_id = NEW.request_id;

              ELSEIF NEW.status IN ('Rejected','Cancelled','Pending') THEN
                UPDATE tbl_tokens
                SET status = 'Expired'
                WHERE request_id = NEW.request_id;
              END IF;
            END
            """,
            "Create trg_book_requests_tokens_sync",
        )

        conn.commit()
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

