-- =============================================================================
-- Library Management System — canonical MySQL schema (dependency order)
-- Rajagiri College of Management and Applied Sciences
--
-- New database: CREATE DATABASE IF NOT EXISTS lms_db; then run this script.
-- Existing database: use migrate_library_cleanup.py / library_db_cleanup.sql for
-- column fixes; do not duplicate backup_* tables in production.
--
-- Table order: auth → catalog → copies → people → circulation → requests/tokens → policy
-- Legacy tbl_book is NOT used; catalog is tbl_books + tbl_book_items only.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS lms_db;
USE lms_db;

SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------------
-- A. Authentication
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `login` (
    `login_id`   INT(11)      NOT NULL AUTO_INCREMENT,
    `name`       VARCHAR(100) NOT NULL,
    `email`      VARCHAR(255) NOT NULL,
    `password`   VARCHAR(255) NOT NULL,
    `role`       VARCHAR(25)  NOT NULL DEFAULT 'student',
    `is_active`  TINYINT(1)   DEFAULT 1,
    `created_at` TIMESTAMP    NULL DEFAULT CURRENT_TIMESTAMP,
    `active`     TINYINT(1)   NOT NULL DEFAULT 1,
    PRIMARY KEY (`login_id`),
    UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- B. Staff & vendors (before books and ejournals)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_staff` (
    `staff_id`    INT(10)      NOT NULL AUTO_INCREMENT,
    `fname`       VARCHAR(100) NOT NULL,
    `lname`       VARCHAR(100) NOT NULL,
    `email`       VARCHAR(255) NOT NULL,
    `phone`       VARCHAR(15)  NOT NULL,
    `hire_date`   DATE         NOT NULL,
    `designation` VARCHAR(100) NOT NULL,
    `log_id`      INT(11)      NULL,
    PRIMARY KEY (`staff_id`),
    UNIQUE KEY `email` (`email`),
    UNIQUE KEY `phone` (`phone`),
    KEY `fk_staff_log` (`log_id`),
    CONSTRAINT `fk_staff_log` FOREIGN KEY (`log_id`) REFERENCES `login` (`login_id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_vendor` (
    `vd_id`    INT(10)                    NOT NULL AUTO_INCREMENT,
    `vd_name`  VARCHAR(25)                NOT NULL,
    `vd_phone` VARCHAR(15)                NOT NULL,
    `vd_email` VARCHAR(25)                NOT NULL,
    `status`   ENUM('active','inactive')   NOT NULL DEFAULT 'active',
    PRIMARY KEY (`vd_id`),
    UNIQUE KEY `vd_phone` (`vd_phone`),
    UNIQUE KEY `vd_email` (`vd_email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- C. Catalog: category → subcategory → book title → physical copies
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_category` (
    `cat_id`   INT(10)     NOT NULL AUTO_INCREMENT,
    `cat_name` VARCHAR(100) NOT NULL,
    PRIMARY KEY (`cat_id`),
    UNIQUE KEY `cat_name` (`cat_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_subcategory` (
    `subcat_id`   INT(10)     NOT NULL AUTO_INCREMENT,
    `cat_id`      INT(10)     NOT NULL,
    `subcat_name` VARCHAR(200) NOT NULL,
    PRIMARY KEY (`subcat_id`),
    KEY `fk_subcat_category` (`cat_id`),
    CONSTRAINT `fk_subcat_category` FOREIGN KEY (`cat_id`) REFERENCES `tbl_category` (`cat_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_books` (
    `book_id`      INT(10)      NOT NULL AUTO_INCREMENT,
    `subcat_id`    INT(10)      NOT NULL,
    `title`        VARCHAR(200) NOT NULL,
    `author`       VARCHAR(150) NOT NULL,
    `publisher`    VARCHAR(120) DEFAULT NULL,
    `edition`      VARCHAR(50)  DEFAULT NULL,
    `isbn`         VARCHAR(32)  DEFAULT NULL,
    `price`        DECIMAL(10,2) DEFAULT 0.00,
    `total_stock`  INT(11)      DEFAULT 0,
    `description`  TEXT         DEFAULT NULL,
    `book_image`   VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (`book_id`),
    UNIQUE KEY `isbn` (`isbn`),
    KEY `fk_books_subcat` (`subcat_id`),
    CONSTRAINT `fk_books_subcat` FOREIGN KEY (`subcat_id`) REFERENCES `tbl_subcategory` (`subcat_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_book_items` (
    `item_id`      INT(10)                                     NOT NULL AUTO_INCREMENT,
    `book_id`      INT(10)                                     NOT NULL,
    `book_no`      INT(10)                                     NOT NULL COMMENT 'Globally unique number for each physical copy',
    `status`       ENUM('Available','Issued','Lost','Damaged') NOT NULL DEFAULT 'Available',
    `added_date`   DATE                                        NOT NULL,
    PRIMARY KEY (`item_id`),
    UNIQUE KEY `uq_book_items_book_no` (`book_no`),
    KEY `fk_items_book` (`book_id`),
    CONSTRAINT `fk_items_book` FOREIGN KEY (`book_id`) REFERENCES `tbl_books` (`book_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- D. Students
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_students` (
    `student_id`     INT(10)      NOT NULL AUTO_INCREMENT,
    `fname`          VARCHAR(15)  NOT NULL,
    `lname`          VARCHAR(15)  NOT NULL,
    `phone`          VARCHAR(10)  NOT NULL,
    `email`          VARCHAR(25)  NOT NULL,
    `admission_no`   VARCHAR(25)  NOT NULL,
    `course`         VARCHAR(25)  NOT NULL,
    `admission_year` YEAR         NOT NULL,
    `reg_time`       TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `upd_time`       TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    `log_id`         INT(11)      NOT NULL,
    PRIMARY KEY (`student_id`),
    UNIQUE KEY `email` (`email`),
    UNIQUE KEY `admission_no` (`admission_no`),
    KEY `fk_students_log` (`log_id`),
    CONSTRAINT `fk_students_log` FOREIGN KEY (`log_id`) REFERENCES `login` (`login_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- D2. Academic structure (student registration / admin)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_academic_year` (
    `academic_year_id` INT NOT NULL AUTO_INCREMENT,
    `label`              VARCHAR(128) NOT NULL,
    `year_value`         SMALLINT NOT NULL,
    `is_active`          TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (`academic_year_id`),
    UNIQUE KEY `uq_ay_year_value` (`year_value`),
    UNIQUE KEY `uq_ay_label` (`label`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_department` (
    `department_id` INT NOT NULL AUTO_INCREMENT,
    `dept_name`     VARCHAR(255) NOT NULL,
    PRIMARY KEY (`department_id`),
    UNIQUE KEY `uq_dept_name` (`dept_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_programme` (
    `programme_id`   INT NOT NULL AUTO_INCREMENT,
    `department_id`  INT NOT NULL,
    `programme_name` VARCHAR(255) NOT NULL,
    PRIMARY KEY (`programme_id`),
    KEY `idx_prog_dept` (`department_id`),
    CONSTRAINT `fk_prog_dept` FOREIGN KEY (`department_id`) REFERENCES `tbl_department` (`department_id`) ON DELETE CASCADE,
    UNIQUE KEY `uq_prog_dept_name` (`department_id`, `programme_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- E. Acquisition / purchasing
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_acquisition` (
    `acquisition_id` INT(10) NOT NULL AUTO_INCREMENT,
    `vendor_id`      INT(10) NOT NULL,
    `book_id`        INT(10) NOT NULL,
    `quantity`       INT(10) NOT NULL,
    `purchase_date`  DATE    NOT NULL,
    `invoice_number` VARCHAR(50) DEFAULT NULL,
    `unit_price`     DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    `total_price`    DECIMAL(10,2) DEFAULT 0.00,
    `status`         VARCHAR(20) DEFAULT 'Pending',
    PRIMARY KEY (`acquisition_id`),
    KEY `fk_acq_vendor` (`vendor_id`),
    KEY `fk_acq_book` (`book_id`),
    CONSTRAINT `fk_acq_vendor` FOREIGN KEY (`vendor_id`) REFERENCES `tbl_vendor` (`vd_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_acq_book`   FOREIGN KEY (`book_id`)   REFERENCES `tbl_books` (`book_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- F. Circulation (matches app.py: item-level issue, optional legacy book_id / user_id)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_issue` (
    `issue_id`   INT(10) NOT NULL AUTO_INCREMENT,
    `issue_date` DATE    NOT NULL,
    `due_date`   DATE    NOT NULL,
    `return_date` DATETIME DEFAULT NULL,
    `returned_date` DATETIME DEFAULT NULL,
    `status`     VARCHAR(20) DEFAULT 'issued',
    `fine_amount` DECIMAL(10,2) DEFAULT 0.00,
    `notification_seen` TINYINT(1) DEFAULT 0,
    `item_id`    INT(10) DEFAULT NULL,
    `book_no` INT(10) DEFAULT NULL COMMENT 'Physical copy book_no at checkout (matches tbl_book_items.book_no)',
    `staff_id`   INT(10) DEFAULT NULL,
    `student_id` INT(10) DEFAULT NULL,
    `book_id`    INT(10) DEFAULT NULL,
    `user_id`    INT(11) DEFAULT NULL,
    `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`issue_id`),
    KEY `fk_issue_student_1` (`student_id`),
    KEY `fk_issue_item_1` (`item_id`),
    CONSTRAINT `fk_issue_item_1` FOREIGN KEY (`item_id`) REFERENCES `tbl_book_items` (`item_id`),
    CONSTRAINT `fk_issue_student_1` FOREIGN KEY (`student_id`) REFERENCES `tbl_students` (`student_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_return` (
    `return_id`   INT(10)     NOT NULL AUTO_INCREMENT,
    `issue_id`    INT(10)     NOT NULL,
    `return_date` DATE        NOT NULL,
    `remarks`     VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (`return_id`),
    KEY `fk_return_issue` (`issue_id`),
    CONSTRAINT `fk_return_issue` FOREIGN KEY (`issue_id`) REFERENCES `tbl_issue` (`issue_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_fine` (
    `fine_id`  INT(10) NOT NULL AUTO_INCREMENT,
    `issue_id` INT(10) NOT NULL,
    `amount`   DECIMAL(10,2) NOT NULL,
    `status`   ENUM('Paid','Unpaid') NOT NULL DEFAULT 'Unpaid',
    PRIMARY KEY (`fine_id`),
    KEY `fk_fine_issue` (`issue_id`),
    CONSTRAINT `fk_fine_issue` FOREIGN KEY (`issue_id`) REFERENCES `tbl_issue` (`issue_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- G. E-journals
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_ejournal` (
    `ejournal_id`    INT(10)     NOT NULL AUTO_INCREMENT,
    `staff_id`       INT(10)     NOT NULL,
    `title`          VARCHAR(50) NOT NULL,
    `description`    TEXT        DEFAULT NULL,
    `file_path`      VARCHAR(50) NOT NULL,
    `ejournal_image` VARCHAR(50) DEFAULT NULL,
    `added_date`     TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`ejournal_id`),
    KEY `fk_ejournal_staff` (`staff_id`),
    CONSTRAINT `fk_ejournal_staff` FOREIGN KEY (`staff_id`) REFERENCES `tbl_staff` (`staff_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- H. Student book requests & pickup tokens
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_book_requests` (
    `request_id`   INT(10) NOT NULL AUTO_INCREMENT,
    `student_id`   INT(10) NOT NULL,
    `book_id`      INT(10) NOT NULL,
    `request_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `status`       VARCHAR(20) DEFAULT 'pending',
    `shelf_no`     VARCHAR(50) DEFAULT NULL,
    `pickup_deadline` DATE DEFAULT NULL,
    `notification_seen` TINYINT(1) DEFAULT 0,
    `item_copy_no` INT(10) DEFAULT NULL,
    `approved_date` TIMESTAMP NULL DEFAULT NULL,
    `remarks` TEXT DEFAULT NULL,
    `processed_date` TIMESTAMP NULL DEFAULT NULL,
    `pickup_token` VARCHAR(100) DEFAULT NULL,
    `token_generated_date` TIMESTAMP NULL DEFAULT NULL,
    `picked_up_date` TIMESTAMP NULL DEFAULT NULL,
    PRIMARY KEY (`request_id`),
    UNIQUE KEY `pickup_token` (`pickup_token`),
    KEY `fk_req_student` (`student_id`),
    KEY `fk_req_book` (`book_id`),
    CONSTRAINT `fk_req_book` FOREIGN KEY (`book_id`) REFERENCES `tbl_books` (`book_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_req_student` FOREIGN KEY (`student_id`) REFERENCES `tbl_students` (`student_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `tbl_tokens` (
    `token_id`    INT(10) NOT NULL AUTO_INCREMENT,
    `request_id`  INT(10) NOT NULL,
    `token_value` VARCHAR(100) NOT NULL,
    `expiry_date` DATE DEFAULT NULL,
    `status`      VARCHAR(20) NOT NULL DEFAULT 'Active',
    `created_at`  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`token_id`),
    UNIQUE KEY `uniq_token_value` (`token_value`),
    UNIQUE KEY `uniq_request_id` (`request_id`),
    CONSTRAINT `fk_tokens_request` FOREIGN KEY (`request_id`) REFERENCES `tbl_book_requests` (`request_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------------
-- I. Policy (numeric limits stored in policy_value)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `tbl_policy` (
    `policy_id`          INT(10)   NOT NULL AUTO_INCREMENT,
    `policy_type`        VARCHAR(80) NOT NULL,
    `policy_description` TEXT       DEFAULT NULL,
    `policy_value`       VARCHAR(100) DEFAULT NULL,
    `updated_date`       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`policy_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
