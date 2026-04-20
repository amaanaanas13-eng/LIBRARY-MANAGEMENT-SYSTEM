"""
Merge duplicate subcategories (same category + case-insensitive / (NEW)-insensitive key),
re-point foreign keys, delete empty duplicate rows, then standardize all names.

Usage:
  python clean_subcategories.py --dry-run    # print plan only
  python clean_subcategories.py --execute    # apply changes
  python clean_subcategories.py --print-map  # category → subjects (no DB changes)

Does not DROP or TRUNCATE tables. Deletes only tbl_subcategory rows after references moved.
"""
from __future__ import annotations

import argparse
import os
import sys

import mysql.connector

from subcategory_utils import normalize_subject_key, standardize_subject_display


def ensure_subcategory_name_width(cursor) -> None:
    """Allow full standardized names (schema reference uses VARCHAR(200))."""
    try:
        cursor.execute(
            "ALTER TABLE tbl_subcategory MODIFY COLUMN subcat_name VARCHAR(200) NOT NULL"
        )
    except mysql.connector.Error:
        pass


def get_conn():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db"),
    )


def table_has_column(cursor, table: str, column: str) -> bool:
    cursor.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = %s AND column_name = %s
        LIMIT 1
        """,
        (table, column),
    )
    return cursor.fetchone() is not None


def load_categories(cursor) -> dict[int, str]:
    cursor.execute("SELECT cat_id, cat_name FROM tbl_category")
    return {int(r[0]): (r[1] or "") for r in cursor.fetchall()}


def load_subcategories(cursor) -> list[dict]:
    cursor.execute(
        """
        SELECT subcat_id, cat_id, subcat_name,
               COALESCE(call_number,'') AS call_number,
               COALESCE(shelf_row,'') AS shelf_row,
               COALESCE(shelf_column,'') AS shelf_column
        FROM tbl_subcategory
        """
    )
    cols = ["subcat_id", "cat_id", "subcat_name", "call_number", "shelf_row", "shelf_column"]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


def book_counts(cursor) -> dict[int, int]:
    cursor.execute("SELECT subcat_id, COUNT(*) FROM tbl_books GROUP BY subcat_id")
    return {int(r[0]): int(r[1]) for r in cursor.fetchall()}


def ejournal_counts(cursor) -> dict[int, int]:
    if not table_has_column(cursor, "tbl_ejournal", "subcat_id"):
        return {}
    cursor.execute("SELECT subcat_id, COUNT(*) FROM tbl_ejournal GROUP BY subcat_id")
    return {int(r[0]): int(r[1]) for r in cursor.fetchall()}


def pick_keeper(rows: list[dict], books: dict[int, int], ej: dict[int, int]) -> int:
    def sort_key(r: dict) -> tuple:
        sid = int(r["subcat_id"])
        return (-(books.get(sid, 0) + ej.get(sid, 0)), sid)

    return min(rows, key=sort_key)["subcat_id"]


def merge_group(
    cursor,
    keeper_id: int,
    duplicate_ids: list[int],
    books: dict[int, int],
    ej: dict[int, int],
    has_ej: bool,
) -> list[str]:
    log: list[str] = []
    dup_str = ",".join(str(x) for x in duplicate_ids)
    log.append(f"MERGE keeper={keeper_id} <- duplicates [{dup_str}]")

    for did in duplicate_ids:
        cursor.execute("UPDATE tbl_books SET subcat_id = %s WHERE subcat_id = %s", (keeper_id, did))
        if cursor.rowcount:
            log.append(f"  tbl_books: moved {cursor.rowcount} rows from subcat_id={did}")
    if has_ej:
        for did in duplicate_ids:
            cursor.execute("UPDATE tbl_ejournal SET subcat_id = %s WHERE subcat_id = %s", (keeper_id, did))
            if cursor.rowcount:
                log.append(f"  tbl_ejournal: moved {cursor.rowcount} rows from subcat_id={did}")
    for did in duplicate_ids:
        cursor.execute("DELETE FROM tbl_subcategory WHERE subcat_id = %s", (did,))
        log.append(f"  deleted tbl_subcategory subcat_id={did}")
    return log


def merge_shelf_metadata(cursor, keeper: dict, others: list[dict]) -> None:
    """If keeper has empty shelf fields, copy from first duplicate that has values."""
    fields = ["call_number", "shelf_row", "shelf_column"]
    need = any(not (keeper.get(f) or "").strip() for f in fields)
    if not need:
        return
    donor = None
    for row in others:
        if any((row.get(f) or "").strip() for f in fields):
            donor = row
            break
    if not donor:
        return
    updates = {}
    for f in fields:
        if not (keeper.get(f) or "").strip() and (donor.get(f) or "").strip():
            updates[f] = donor[f]
    if not updates:
        return
    sets = ", ".join(f"{k}=%s" for k in updates)
    vals = list(updates.values()) + [keeper["subcat_id"]]
    cursor.execute(f"UPDATE tbl_subcategory SET {sets} WHERE subcat_id=%s", vals)


def standardize_all_names(cursor, cats: dict[int, str]) -> list[str]:
    cursor.execute(
        "SELECT subcat_id, cat_id, subcat_name FROM tbl_subcategory ORDER BY subcat_id"
    )
    rows = cursor.fetchall()
    log: list[str] = []
    for sid, cat_id, name in rows:
        cat_name = cats.get(int(cat_id), "")
        new_name = standardize_subject_display(name or "", cat_name)
        if new_name != (name or "").strip():
            log.append(f"RENAME subcat_id={sid}: {name!r} -> {new_name!r}")
            cursor.execute(
                "UPDATE tbl_subcategory SET subcat_name = %s WHERE subcat_id = %s",
                (new_name, sid),
            )
    return log


def run_merge_pass(cursor, cats: dict[int, str]) -> list[str]:
    subs = load_subcategories(cursor)
    books = book_counts(cursor)
    ej = ejournal_counts(cursor)
    has_ej = table_has_column(cursor, "tbl_ejournal", "subcat_id")

    groups: dict[tuple[int, str], list[dict]] = {}
    for row in subs:
        cat_id = int(row["cat_id"])
        key = normalize_subject_key(row["subcat_name"])
        if not key:
            continue
        groups.setdefault((cat_id, key), []).append(row)

    out: list[str] = []
    for (cat_id, key), rows in sorted(groups.items()):
        if len(rows) < 2:
            continue
        keeper_id = pick_keeper(rows, books, ej)
        keeper_row = next(r for r in rows if r["subcat_id"] == keeper_id)
        others = [r for r in rows if r["subcat_id"] != keeper_id]
        dup_ids = [r["subcat_id"] for r in others]
        merge_shelf_metadata(cursor, keeper_row, others)
        out.extend(merge_group(cursor, keeper_id, dup_ids, books, ej, has_ej))
        for did in dup_ids:
            books[keeper_id] = books.get(keeper_id, 0) + books.pop(did, 0)
            ej[keeper_id] = ej.get(keeper_id, 0) + ej.pop(did, 0)
    return out


def print_map(cursor) -> None:
    cursor.execute(
        """
        SELECT c.cat_name, s.subcat_name, s.subcat_id
        FROM tbl_subcategory s
        JOIN tbl_category c ON s.cat_id = c.cat_id
        ORDER BY c.cat_name, s.subcat_name
        """
    )
    current_cat = None
    for cat_name, sub_name, sid in cursor.fetchall():
        if cat_name != current_cat:
            current_cat = cat_name
            print(f"\n[{cat_name}]")
        print(f"  ({sid}) {sub_name}")


def main():
    p = argparse.ArgumentParser(description="Clean and merge subcategory rows.")
    p.add_argument("--dry-run", action="store_true", help="Show planned changes only")
    p.add_argument("--execute", action="store_true", help="Apply merges and renames")
    p.add_argument("--print-map", action="store_true", help="Print category → subcategory map")
    args = p.parse_args()

    if args.print_map:
        conn = get_conn()
        cur = conn.cursor()
        print_map(cur)
        cur.close()
        conn.close()
        return

    if not args.dry_run and not args.execute:
        print("Specify --dry-run or --execute", file=sys.stderr)
        sys.exit(1)
    if args.dry_run and args.execute:
        print("Use only one of --dry-run or --execute", file=sys.stderr)
        sys.exit(1)

    # Widen column outside the data transaction (MySQL may commit DDL; needed for long names).
    _ddl = get_conn()
    _ddl.autocommit = True
    _dc = _ddl.cursor()
    ensure_subcategory_name_width(_dc)
    _dc.close()
    _ddl.close()

    conn = get_conn()
    conn.autocommit = False
    cur = conn.cursor()
    cats = load_categories(cur)

    try:
        print("=== Pass 1: standardize subcategory names ===")
        for line in standardize_all_names(cur, cats):
            print(line)

        print("\n=== Pass 2: merge duplicates (same cat + normalized key) ===")
        merge_log = run_merge_pass(cur, cats)
        for line in merge_log:
            print(line)

        print("\n=== Pass 3: standardize again after merge ===")
        for line in standardize_all_names(cur, cats):
            print(line)

        print("\n=== Pass 4: merge again if names converged ===")
        for line in run_merge_pass(cur, cats):
            print(line)
        print("\n=== Pass 5: final standardize ===")
        for line in standardize_all_names(cur, cats):
            print(line)

        if args.dry_run:
            conn.rollback()
            print("\n(dry-run: all changes rolled back; database unchanged)")
        else:
            conn.commit()
            print("\nCommitted.")
    except Exception as e:
        conn.rollback()
        print(f"Error: {e}", file=sys.stderr)
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
