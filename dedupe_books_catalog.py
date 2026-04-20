"""
One-off: merge duplicate tbl_books rows that share the same normalized title + author.
Keeps the lowest book_id, repoints items/issues/requests/acquisitions, refreshes total_stock.

Run from repo root (with DB env vars or defaults matching app.py):
  python backend/dedupe_books_catalog.py
"""
from __future__ import annotations

import os
import re
import sys

import mysql.connector


def connect():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db"),
    )


def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def table_exists(cur, name: str) -> bool:
    cur.execute(
        """
        SELECT 1 FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s LIMIT 1
        """,
        (name,),
    )
    return cur.fetchone() is not None


def main() -> int:
    conn = connect()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT book_id, title, author, isbn, subcat_id, price, total_stock,
                   description, book_image, publisher, edition
            FROM tbl_books
            ORDER BY book_id
            """
        )
        rows = cur.fetchall()
        groups: dict[tuple[str, str], list] = {}
        for r in rows:
            key = (norm(r.get("title")), norm(r.get("author")))
            if not key[0] or not key[1]:
                continue
            groups.setdefault(key, []).append(r)

        has_acquisition = table_exists(cur, "tbl_acquisition")

        merged_ids: list[int] = []
        for key, lst in groups.items():
            if len(lst) < 2:
                continue
            lst.sort(key=lambda x: int(x["book_id"]))
            keeper = lst[0]
            others = lst[1:]
            kid = int(keeper["book_id"])
            oids = [int(o["book_id"]) for o in others]

            # Enrich keeper from duplicates (non-destructive)
            desc = keeper.get("description") or ""
            img = keeper.get("book_image") or ""
            pub = keeper.get("publisher") or ""
            ed = keeper.get("edition") or ""
            isbn = (keeper.get("isbn") or "").strip() or None
            try:
                best_price = float(keeper.get("price") or 0)
            except (TypeError, ValueError):
                best_price = 0.0
            for o in others:
                if not desc and o.get("description"):
                    desc = o["description"]
                if not img and o.get("book_image"):
                    img = o["book_image"]
                if not pub and o.get("publisher"):
                    pub = o["publisher"]
                if not ed and o.get("edition"):
                    ed = o["edition"]
                if not isbn and o.get("isbn"):
                    cand = str(o["isbn"]).strip()
                    if cand:
                        isbn = cand
                try:
                    p = float(o.get("price") or 0)
                    if p > best_price:
                        best_price = p
                except (TypeError, ValueError):
                    pass

            cur.execute(
                """
                UPDATE tbl_books
                SET description = %s, book_image = %s, publisher = %s, edition = %s,
                    isbn = %s, price = %s
                WHERE book_id = %s
                """,
                (
                    desc or None,
                    img or None,
                    pub or None,
                    ed or None,
                    isbn,
                    best_price,
                    kid,
                ),
            )

            for oid in oids:
                cur.execute("UPDATE tbl_book_items SET book_id = %s WHERE book_id = %s", (kid, oid))
                cur.execute("UPDATE tbl_issue SET book_id = %s WHERE book_id = %s", (kid, oid))
                cur.execute("UPDATE tbl_book_requests SET book_id = %s WHERE book_id = %s", (kid, oid))
                if has_acquisition:
                    cur.execute("UPDATE tbl_acquisition SET book_id = %s WHERE book_id = %s", (kid, oid))

            placeholders = ",".join(["%s"] * len(oids))
            cur.execute(f"DELETE FROM tbl_books WHERE book_id IN ({placeholders})", tuple(oids))
            merged_ids.extend(oids)
            print(f"Merged duplicate titles {key!r}: kept book_id={kid}, removed {oids}")

        cur.execute(
            """
            UPDATE tbl_books b
            SET total_stock = (
                SELECT COUNT(*) FROM tbl_book_items bi WHERE bi.book_id = b.book_id
            )
            """
        )
        conn.commit()
        print(f"Done. Removed {len(merged_ids)} duplicate catalog row(s); total_stock recalculated from items.")
        return 0
    except Exception as ex:
        conn.rollback()
        print(f"Error: {ex}", file=sys.stderr)
        return 1
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
