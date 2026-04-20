-- Academic year, department, and programme tables (admin + student registration).
-- Safe to run on existing DBs: uses IF NOT EXISTS.
-- Order: department before programme (foreign key).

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
