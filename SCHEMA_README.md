# Library Management System – MySQL Schema

This folder contains the full MySQL schema for the Library Management System (from your document specs), aligned with your existing `app.py` and `setup_db.py`.

## Files

| File | Purpose |
|------|--------|
| `schema_library_management.sql` | Full schema: all tables from your design (tbl_staff, tbl_vendor, tbl_category, tbl_subcategory, tbl_books, tbl_book_items, tbl_students, tbl_acquisition, tbl_issue, tbl_return, tbl_fine, tbl_ejournal, tbl_policy) plus the `login` table used by the app. |

## How to use in MySQL Workbench

1. Open MySQL Workbench and connect to your MySQL server.
2. **File → Open SQL Script** and choose `schema_library_management.sql`.
3. Run the script (lightning icon or Ctrl+Shift+Enter).
4. To get the **EER diagram**: **Database → Reverse Engineer**, select your connection and the `lms_db` database, then follow the wizard. Workbench will generate the diagram from the existing tables.

## Compatibility with your current code

- **`login`**  
  The schema creates a `login` table with `login_id`, `name`, `email`, `password`, `role` so it matches what `app.py` and `setup_db.py` use. `tbl_staff.log_id` and `tbl_students.log_id` reference `login.login_id`.

- **`tbl_category`**  
  Already used by `app.py` (`/categories`). The script creates it with `cat_id`, `cat_name`.

- **`tbl_book` vs `tbl_books`**  
  Your app currently uses a **simplified** `tbl_book` (e.g. in `/books`, `/borrow`, `/my-books`). The document design uses **`tbl_books`** (title/master) and **`tbl_book_items`** (per-copy). This script creates **`tbl_books`** and **`tbl_book_items`** only. It does **not** create the old `tbl_book`.  
  - If you still need the old API to work without changing code, run your existing `setup_db.py` **before** running this script so that `tbl_book` and the old `tbl_issue` exist; then run this script. Note: this script creates **`tbl_issue`** with columns `student_id`, `item_id` (per the document). That **replaces** the previous `tbl_issue` (with `book_id`, `user_id`) if you run the script on the same database.  
  - Recommended: run this schema on a new or dedicated database, then gradually migrate the app to use `tbl_books`, `tbl_book_items`, and the new `tbl_issue` (student_id + item_id).

- **`tbl_issue`**  
  Document design: `issue_id`, `student_id`, `item_id`, `issue_date`, `due_date`. Your current app uses `book_id`, `user_id`, `due_date`, `return_date`, `status`, `fine_amount`. The script implements the **document** version. Migrating the app would mean issuing by **item_id** (specific copy) and **student_id** (from `tbl_students`), and moving return/fine data to `tbl_return` and `tbl_fine`.

## Table order and relationships

Tables are created in dependency order:

1. `login` (referenced by staff, students)
2. `tbl_staff`, `tbl_vendor`, `tbl_category`
3. `tbl_subcategory` → `tbl_category`
4. `tbl_books` → `tbl_subcategory`
5. `tbl_book_items` → `tbl_books`
6. `tbl_students` → `login`
7. `tbl_acquisition` → `tbl_vendor`, `tbl_books`
8. `tbl_issue` → `tbl_students`, `tbl_book_items`
9. `tbl_return`, `tbl_fine` → `tbl_issue`
10. `tbl_ejournal` → `tbl_staff`
11. `tbl_policy` (no FKs)

## Note on `book_no`

In `tbl_book_items`, `book_no` is the globally unique number for each physical copy (UNIQUE, NOT NULL). It is not AUTO_INCREMENT (MySQL allows only one AUTO_INCREMENT column per table). The app assigns sequential numbers when adding copies. Each issue in `tbl_issue` stores a snapshot in `book_no` at checkout.
