-- Optional manual DDL when upgrading older databases. Prefer: restart Flask so
-- ensure_library_book_no_columns() runs (see app.py).
--
-- Uncomment only if the live DB still has the *old* item/issue column names below.
-- After migration, all tables use book_no only.

-- tbl_book_items (old unique index was often named like the old column)
-- ALTER TABLE tbl_book_items DROP INDEX accession_no;
-- ALTER TABLE tbl_book_items CHANGE COLUMN accession_no book_no INT(10) NOT NULL COMMENT 'Unique library copy number';
-- ALTER TABLE tbl_book_items ADD UNIQUE KEY uq_book_items_book_no (book_no);

-- tbl_issue
-- ALTER TABLE tbl_issue CHANGE COLUMN accession_no book_no INT(10) NULL COMMENT 'Copy book_no at checkout';

-- UPDATE tbl_issue i INNER JOIN tbl_book_items bi ON i.item_id = bi.item_id
-- SET i.book_no = bi.book_no WHERE i.item_id IS NOT NULL AND i.book_no IS NULL;
