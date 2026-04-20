# =============================================================================
# IMPROVED BACKEND ROUTES - Proper Integration
# Field naming: student_id, item_id, roll_number consistent throughout
# Proper issue/return/fine workflow
# =============================================================================

from flask import Flask, jsonify, request
from flask_cors import CORS
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta
import os
import re

# Database connection helper
def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "lmsproject5566"),
        database=os.getenv("DB_NAME", "lms_db")
    )

def make_response(status, data=None, message=None):
    """Consistent response format"""
    resp = {"status": status}
    if message:
        resp["message"] = message
    if data is not None:
        resp["data"] = data
    return resp

# =============================================================================
# AUTH ROUTES
# =============================================================================

def login_route():
    """POST /login - Authenticate user and return details"""
    data = request.json
    email = data.get("email")
    password = data.get("password")
    
    if not email or not password:
        return jsonify(make_response("error", message="Email and password required")), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT login_id, name, role, password FROM login WHERE email = %s", (email,))
        user = cur.fetchone()
        
        if not user or not check_password_hash(user["password"], password):
            return jsonify(make_response("error", message="Invalid credentials")), 401
        
        # Get detailed info based on role
        user_data = {
            "login_id": user["login_id"],
            "email": email,
            "name": user["name"],
            "role": user["role"]
        }
        
        if user["role"] == "student":
            cur.execute("""
                SELECT student_id, fname, lname, admission_no, course 
                FROM tbl_students WHERE log_id = %s
            """, (user["login_id"],))
            student = cur.fetchone()
            if student:
                user_data.update({
                    "student_id": student["student_id"],
                    "admission_no": student["admission_no"],
                    "course": student["course"]
                })
        
        return jsonify(make_response("success", data=user_data)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

# =============================================================================
# BOOKS ROUTES
# =============================================================================

def get_books():
    """GET /books - Get all available books"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT b.book_id, b.title, b.author, b.publisher, b.edition, b.isbn,
                   b.total_stock, b.description, b.book_image,
                   c.cat_name, s.subcat_name
            FROM tbl_books b
            LEFT JOIN tbl_subcategory s ON b.subcat_id = s.subcat_id
            LEFT JOIN tbl_category c ON s.cat_id = c.cat_id
            ORDER BY b.title
        """)
        books = cur.fetchall()
        return jsonify(make_response("success", data=books)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

def get_available_copies(book_id):
    """GET /books/<book_id>/available - Get available copies of a book"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT bi.item_id, bi.book_no, bi.status, bi.added_date
            FROM tbl_book_items bi
            WHERE bi.book_id = %s AND bi.status = 'Available'
            ORDER BY bi.added_date
        """, (book_id,))
        copies = cur.fetchall()
        return jsonify(make_response("success", data=copies)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

# =============================================================================
# ISSUE ROUTES
# =============================================================================

def issue_book():
    """POST /issue - Issue a book to a student"""
    data = request.json
    student_id = data.get("student_id")
    item_id = data.get("item_id")
    
    if not student_id or not item_id:
        return jsonify(make_response("error", message="student_id and item_id required")), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Validate student exists
        cur.execute("SELECT student_id FROM tbl_students WHERE student_id = %s", (student_id,))
        if not cur.fetchone():
            return jsonify(make_response("error", message="Student not found")), 404
        
        # Validate item exists and is available
        cur.execute("""
            SELECT bi.item_id, bi.book_id, bi.status, bi.book_no, b.title
            FROM tbl_book_items bi
            JOIN tbl_books b ON bi.book_id = b.book_id
            WHERE bi.item_id = %s
        """, (item_id,))
        item = cur.fetchone()
        
        if not item:
            return jsonify(make_response("error", message="Book copy not found")), 404
        
        if item["status"] != "Available":
            return jsonify(make_response("error", message=f"Book is currently {item['status']}")), 400
        
        # Check if student already has this book issued
        cur.execute("""
            SELECT issue_id FROM tbl_issue 
            WHERE student_id = %s AND item_id = %s AND NOT EXISTS (
                SELECT 1 FROM tbl_return WHERE issue_id = tbl_issue.issue_id
            )
        """, (student_id, item_id))
        if cur.fetchone():
            return jsonify(make_response("error", message="Student already has this book")), 400
        
        # Calculate due date (from policy or default 14 days)
        cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Loan Period Days'")
        policy_row = cur.fetchone()
        loan_days = int(policy_row["policy_value"]) if policy_row else 14
        
        issue_date = datetime.now().date()
        due_date = issue_date + timedelta(days=loan_days)
        
        # Create issue record (book_no = unique library copy number per physical book)
        book_no = item.get("book_no")
        cur.execute("""
            INSERT INTO tbl_issue (student_id, item_id, book_no, issue_date, due_date)
            VALUES (%s, %s, %s, %s, %s)
        """, (student_id, item_id, book_no, issue_date, due_date))
        issue_id = cur.lastrowid
        
        # Update item status
        cur.execute("UPDATE tbl_book_items SET status = 'Issued' WHERE item_id = %s", (item_id,))
        
        # Decrease book stock
        cur.execute("UPDATE tbl_books SET total_stock = total_stock - 1 WHERE book_id = %s", (item["book_id"],))
        
        conn.commit()
        return jsonify(make_response("success", 
            data={"issue_id": issue_id, "due_date": due_date.isoformat()},
            message=f"Book '{item['title']}' issued successfully"
        )), 201
    
    except Exception as e:
        conn.rollback()
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

def get_issued_books(student_id=None):
    """GET /issued - Get all issued books (optionally filtered by student)"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        if student_id:
            cur.execute("""
                SELECT i.issue_id, i.student_id, i.item_id, i.issue_date, i.due_date,
                       b.book_id, b.title, b.author, s.fname, s.lname,
                       bi.book_no, bi.status,
                       CASE WHEN i.issue_date + INTERVAL 14 DAY < CURDATE() THEN 'Late' ELSE 'On Time' END as status_flag
                FROM tbl_issue i
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                WHERE i.student_id = %s AND NOT EXISTS (
                    SELECT 1 FROM tbl_return WHERE issue_id = i.issue_id
                )
                ORDER BY i.issue_date DESC
            """, (student_id,))
        else:
            cur.execute("""
                SELECT i.issue_id, i.student_id, i.item_id, i.issue_date, i.due_date,
                       b.book_id, b.title, b.author, s.fname, s.lname,
                       bi.book_no, bi.status,
                       CASE WHEN i.issue_date + INTERVAL 14 DAY < CURDATE() THEN 'Late' ELSE 'On Time' END as status_flag
                FROM tbl_issue i
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                WHERE NOT EXISTS (
                    SELECT 1 FROM tbl_return WHERE issue_id = i.issue_id
                )
                ORDER BY i.issue_date DESC
            """)
        
        issues = cur.fetchall()
        return jsonify(make_response("success", data=issues)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

# =============================================================================
# RETURN ROUTES
# =============================================================================

def return_book():
    """POST /return - Process book return and calculate fine"""
    data = request.json
    issue_id = data.get("issue_id")
    remarks = data.get("remarks", "")
    
    if not issue_id:
        return jsonify(make_response("error", message="issue_id required")), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Get issue details
        cur.execute("""
            SELECT i.issue_id, i.student_id, i.item_id, i.due_date,
                   bi.book_id, b.title
            FROM tbl_issue i
            JOIN tbl_book_items bi ON i.item_id = bi.item_id
            JOIN tbl_books b ON bi.book_id = b.book_id
            WHERE i.issue_id = %s
        """, (issue_id,))
        issue = cur.fetchone()
        
        if not issue:
            return jsonify(make_response("error", message="Issue not found")), 404
        
        # Check if already returned
        cur.execute("SELECT return_id FROM tbl_return WHERE issue_id = %s", (issue_id,))
        if cur.fetchone():
            return jsonify(make_response("error", message="Book already returned")), 400
        
        # Calculate fine
        return_date = datetime.now().date()
        fine_amount = 0
        
        if return_date > issue["due_date"]:
            cur.execute("SELECT policy_value FROM tbl_policy WHERE policy_type = 'Fine Per Day'")
            policy_row = cur.fetchone()
            fine_per_day = float(policy_row["policy_value"]) if policy_row else 10.0
            
            days_late = (return_date - issue["due_date"]).days
            fine_amount = days_late * fine_per_day
        
        # Record return
        cur.execute("""
            INSERT INTO tbl_return (issue_id, return_date, remarks)
            VALUES (%s, %s, %s)
        """, (issue_id, return_date, remarks))
        return_id = cur.lastrowid
        
        # Record fine if applicable
        if fine_amount > 0:
            cur.execute("""
                INSERT INTO tbl_fine (issue_id, amount, status)
                VALUES (%s, %s, 'Unpaid')
            """, (issue_id, fine_amount))
        
        # Update item status back to Available
        cur.execute("UPDATE tbl_book_items SET status = 'Available' WHERE item_id = %s", (issue["item_id"],))
        
        # Increase book stock
        cur.execute("UPDATE tbl_books SET total_stock = total_stock + 1 WHERE book_id = %s", (issue["book_id"],))
        
        conn.commit()
        
        return jsonify(make_response("success",
            data={"return_id": return_id, "fine_amount": fine_amount},
            message=f"Book '{issue['title']}' returned successfully" + (f". Fine: ₹{fine_amount}" if fine_amount > 0 else ". No fine.")
        )), 200
    
    except Exception as e:
        conn.rollback()
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

def get_return_history(student_id=None):
    """GET /return-history - Get return history"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        if student_id:
            cur.execute("""
                SELECT r.return_id, r.issue_id, r.return_date, r.remarks,
                       i.issue_date, i.due_date, i.student_id,
                       b.title, b.author, s.fname, s.lname,
                       COALESCE(f.amount, 0) as fine_amount
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                LEFT JOIN tbl_fine f ON i.issue_id = f.issue_id
                WHERE i.student_id = %s
                ORDER BY r.return_date DESC
            """, (student_id,))
        else:
            cur.execute("""
                SELECT r.return_id, r.issue_id, r.return_date, r.remarks,
                       i.issue_date, i.due_date, i.student_id,
                       b.title, b.author, s.fname, s.lname,
                       COALESCE(f.amount, 0) as fine_amount
                FROM tbl_return r
                JOIN tbl_issue i ON r.issue_id = i.issue_id
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                LEFT JOIN tbl_fine f ON i.issue_id = f.issue_id
                ORDER BY r.return_date DESC
            """)
        
        returns = cur.fetchall()
        return jsonify(make_response("success", data=returns)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

# =============================================================================
# FINE ROUTES
# =============================================================================

def get_fines(student_id=None):
    """GET /fines - Get fines (optionally filtered by student)"""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        if student_id:
            cur.execute("""
                SELECT f.fine_id, f.issue_id, f.amount, f.status,
                       i.issue_date, r.return_date,
                       b.title, b.author, s.fname, s.lname
                FROM tbl_fine f
                JOIN tbl_issue i ON f.issue_id = i.issue_id
                JOIN tbl_return r ON i.issue_id = r.issue_id
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                WHERE i.student_id = %s
                ORDER BY f.fine_id DESC
            """, (student_id,))
        else:
            cur.execute("""
                SELECT f.fine_id, f.issue_id, f.amount, f.status,
                       i.issue_date, r.return_date,
                       b.title, b.author, s.fname, s.lname, i.student_id
                FROM tbl_fine f
                JOIN tbl_issue i ON f.issue_id = i.issue_id
                JOIN tbl_return r ON i.issue_id = r.issue_id
                JOIN tbl_book_items bi ON i.item_id = bi.item_id
                JOIN tbl_books b ON bi.book_id = b.book_id
                JOIN tbl_students s ON i.student_id = s.student_id
                ORDER BY f.fine_id DESC
            """)
        
        fines = cur.fetchall()
        return jsonify(make_response("success", data=fines)), 200
    except Exception as e:
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

def pay_fine():
    """POST /fines/<fine_id>/pay - Mark fine as paid"""
    data = request.json
    fine_id = data.get("fine_id")
    
    if not fine_id:
        return jsonify(make_response("error", message="fine_id required")), 400
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        # Verify fine exists
        cur.execute("SELECT fine_id, amount FROM tbl_fine WHERE fine_id = %s", (fine_id,))
        fine = cur.fetchone()
        
        if not fine:
            return jsonify(make_response("error", message="Fine not found")), 404
        
        # Update fine status
        cur.execute("UPDATE tbl_fine SET status = 'Paid' WHERE fine_id = %s", (fine_id,))
        conn.commit()
        
        return jsonify(make_response("success",
            data={"fine_id": fine_id, "amount": fine["amount"]},
            message=f"Fine of ₹{fine['amount']} marked as paid"
        )), 200
    except Exception as e:
        conn.rollback()
        return jsonify(make_response("error", message=str(e))), 500
    finally:
        cur.close()
        conn.close()

# =============================================================================
# EXPORT ALL ROUTES (to be integrated into main app.py)
# =============================================================================

routes = {
    "POST /login": login_route,
    "GET /books": get_books,
    "GET /books/<book_id>/available": get_available_copies,
    "POST /issue": issue_book,
    "GET /issued": get_issued_books,
    "POST /return": return_book,
    "GET /return-history": get_return_history,
    "GET /fines": get_fines,
    "POST /fines/<fine_id>/pay": pay_fine,
}
