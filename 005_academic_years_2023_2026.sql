-- Optional: restrict academic years to 2023–2026 (use if the app’s automatic legacy replacement
-- did not run). Students store admission year as a value, not a FK to this table.

DELETE FROM tbl_academic_year WHERE year_value < 2023 OR year_value > 2026;

INSERT IGNORE INTO tbl_academic_year (label, year_value, is_active) VALUES
('2023', 2023, 1),
('2024', 2024, 1),
('2025', 2025, 1),
('2026', 2026, 1);
