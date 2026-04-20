-- Library DB: remove duplicate backup tables, test data, widen columns, backfill nulls.
-- Run against lms_db after backup. Safe to re-run (uses conditional deletes).

USE lms_db;

SET FOREIGN_KEY_CHECKS = 0;

-- Remove legacy backup copies (duplicate of live tables)
DROP TABLE IF EXISTS backup_books;
DROP TABLE IF EXISTS backup_students;

-- Remove automated test catalog row and its copies
DELETE FROM tbl_book_items WHERE book_id = 58;
DELETE FROM tbl_books WHERE book_id = 58 OR LOWER(title) LIKE '%testbook%';

-- Remove test subcategory when no books reference it
DELETE FROM tbl_subcategory
WHERE subcat_id = 176
  AND (SELECT COUNT(*) FROM tbl_books WHERE subcat_id = 176) = 0;

SET FOREIGN_KEY_CHECKS = 1;

-- Widen fields so titles, publishers, and editions stay complete (aligns with app usage)
ALTER TABLE tbl_books
  MODIFY COLUMN title VARCHAR(200) NOT NULL,
  MODIFY COLUMN author VARCHAR(150) NOT NULL,
  MODIFY COLUMN publisher VARCHAR(120) NULL,
  MODIFY COLUMN edition VARCHAR(50) NULL,
  MODIFY COLUMN isbn VARCHAR(32) NULL;

-- Backfill missing metadata for reporting and display
UPDATE tbl_books SET publisher = 'Various' WHERE publisher IS NULL OR TRIM(publisher) = '';
UPDATE tbl_books SET edition = 'Latest' WHERE edition IS NULL OR TRIM(edition) = '';
UPDATE tbl_books SET description = CONCAT('Holding in Rajagiri library: ', title)
  WHERE description IS NULL OR TRIM(description) = '';
UPDATE tbl_books SET price = 0.00 WHERE price IS NULL;
