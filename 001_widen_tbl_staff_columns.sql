-- Fix staff creation: college emails exceed VARCHAR(25). Align with login.email (255).
-- Run once against your lms_db (or your DB_NAME).

ALTER TABLE tbl_staff
  MODIFY COLUMN fname VARCHAR(100) NOT NULL,
  MODIFY COLUMN lname VARCHAR(100) NOT NULL,
  MODIFY COLUMN email VARCHAR(255) NOT NULL,
  MODIFY COLUMN designation VARCHAR(100) NOT NULL;
