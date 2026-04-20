-- =============================================================================
-- Vendor and Purchase Management - Database Schema Update
-- Run this script to update your database schema
-- =============================================================================

USE lms_db;

SET FOREIGN_KEY_CHECKS = 0;

-- =============================================================================
-- 1. Update tbl_vendor - Add unique constraint on vendor name
-- =============================================================================
-- Add unique index on vendor name (if not exists)
ALTER TABLE tbl_vendor ADD UNIQUE INDEX vd_name (vd_name);

-- Ensure vd_email is unique (it should be already)
ALTER TABLE tbl_vendor ADD UNIQUE INDEX vd_email (vd_email);

-- =============================================================================
-- 2. Update tbl_acquisition - Add missing fields and constraints
-- =============================================================================
-- Add invoice_number column
ALTER TABLE tbl_acquisition ADD COLUMN invoice_number VARCHAR(50) AFTER purchase_date;

-- Add unit_price column  
ALTER TABLE tbl_acquisition ADD COLUMN unit_price DECIMAL(10,2) DEFAULT 0 AFTER invoice_number;

-- Add total_price column
ALTER TABLE tbl_acquisition ADD COLUMN total_price DECIMAL(10,2) DEFAULT 0 AFTER unit_price;

-- Add status column
ALTER TABLE tbl_acquisition ADD COLUMN status ENUM('Pending','Received','Cancelled') DEFAULT 'Pending' AFTER total_price;

-- Add unique constraint on invoice_number
ALTER TABLE tbl_acquisition ADD UNIQUE INDEX invoice_number (invoice_number);

-- =============================================================================
-- 3. Add Foreign Key Constraints (if not already present)
-- =============================================================================
-- tbl_acquisition -> tbl_vendor
ALTER TABLE tbl_acquisition 
ADD CONSTRAINT fk_acq_vendor 
FOREIGN KEY (vendor_id) REFERENCES tbl_vendor (vd_id) 
ON DELETE CASCADE ON UPDATE CASCADE;

-- tbl_acquisition -> tbl_books
ALTER TABLE tbl_acquisition 
ADD CONSTRAINT fk_acq_book 
FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) 
ON DELETE SET NULL ON UPDATE CASCADE;

-- tbl_book_items -> tbl_books
ALTER TABLE tbl_book_items 
ADD CONSTRAINT fk_items_book 
FOREIGN KEY (book_id) REFERENCES tbl_books (book_id) 
ON DELETE CASCADE ON UPDATE CASCADE;

-- tbl_issue -> tbl_book_items
ALTER TABLE tbl_issue 
ADD CONSTRAINT fk_issue_item 
FOREIGN KEY (item_id) REFERENCES tbl_book_items (item_id) 
ON DELETE CASCADE ON UPDATE CASCADE;

-- tbl_return -> tbl_issue
ALTER TABLE tbl_return 
ADD CONSTRAINT fk_return_issue 
FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) 
ON DELETE CASCADE ON UPDATE CASCADE;

-- tbl_fine -> tbl_issue
ALTER TABLE tbl_fine 
ADD CONSTRAINT fk_fine_issue 
FOREIGN KEY (issue_id) REFERENCES tbl_issue (issue_id) 
ON DELETE CASCADE ON UPDATE CASCADE;

SET FOREIGN_KEY_CHECKS = 1;

-- =============================================================================
-- Verify the structure
-- =============================================================================
DESCRIBE tbl_vendor;
DESCRIBE tbl_acquisition;

-- =============================================================================
-- Example Queries for Purchase Records
-- =============================================================================
-- Get all purchases with vendor and book details
SELECT 
    a.acquisition_id,
    a.quantity,
    a.purchase_date,
    a.invoice_number,
    a.unit_price,
    a.total_price,
    a.status,
    v.vd_id,
    v.vd_name AS vendor_name,
    v.vd_email AS vendor_email,
    b.book_id,
    b.title AS book_title,
    b.author
FROM tbl_acquisition a
JOIN tbl_vendor v ON a.vendor_id = v.vd_id
LEFT JOIN tbl_books b ON a.book_id = b.book_id
ORDER BY a.purchase_date DESC;

-- Get purchase summary by vendor
SELECT 
    v.vd_name AS vendor_name,
    COUNT(*) AS total_purchases,
    SUM(a.quantity) AS total_books,
    SUM(a.total_price) AS total_spent
FROM tbl_acquisition a
JOIN tbl_vendor v ON a.vendor_id = v.vd_id
GROUP BY v.vd_id, v.vd_name;

-- Get pending purchases
SELECT 
    a.acquisition_id,
    a.invoice_number,
    a.purchase_date,
    a.quantity,
    v.vd_name AS vendor_name,
    b.title AS book_title
FROM tbl_acquisition a
JOIN tbl_vendor v ON a.vendor_id = v.vd_id
LEFT JOIN tbl_books b ON a.book_id = b.book_id
WHERE a.status = 'Pending'
ORDER BY a.purchase_date DESC;
