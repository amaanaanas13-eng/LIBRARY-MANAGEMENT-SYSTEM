-- =============================================================================
-- Subcategory / category cleanup — reference SQL + safe one-off fixes
-- =============================================================================
-- Full duplicate merge (re-point tbl_books / tbl_ejournal, delete extra rows)
-- must use the Python runner so foreign keys stay valid:
--   python clean_subcategories.py --dry-run   # preview (rolled back)
--   python clean_subcategories.py --execute   # apply
--
-- Optional: print mapping only:
--   python clean_subcategories.py --print-map
-- =============================================================================

USE lms_db;

-- Trim whitespace on all subcategory names (non-destructive)
UPDATE tbl_subcategory SET subcat_name = TRIM(subcat_name) WHERE subcat_name <> TRIM(subcat_name);

-- Trim category names
UPDATE tbl_category SET cat_name = TRIM(cat_name) WHERE cat_name <> TRIM(cat_name);

-- Known typo (safe if column matches; harmless if already fixed)
UPDATE tbl_subcategory
SET subcat_name = REPLACE(subcat_name, 'PRINICPLES', 'PRINCIPLES')
WHERE subcat_name LIKE '%PRINICPLES%';

-- Example of manual merge pattern (replace IDs with real duplicates from your DB):
-- START TRANSACTION;
-- UPDATE tbl_books SET subcat_id = <keeper_id> WHERE subcat_id IN (<dup_id1>, <dup_id2>);
-- UPDATE tbl_ejournal SET subcat_id = <keeper_id> WHERE subcat_id IN (<dup_id1>, <dup_id2>);
-- DELETE FROM tbl_subcategory WHERE subcat_id IN (<dup_id1>, <dup_id2>);
-- COMMIT;
