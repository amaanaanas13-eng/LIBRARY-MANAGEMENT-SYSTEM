"""Add columns needed for admin: login.active, subcategory shelf fields, policy_value, acquisition.invoice_number."""
import mysql.connector

conn = mysql.connector.connect(
    host="localhost", user="root", password="lmsproject5566", database="lms_db"
)
cur = conn.cursor()
changes = []

# login.active
try:
    cur.execute("ALTER TABLE login ADD COLUMN active TINYINT(1) NOT NULL DEFAULT 1")
    conn.commit()
    changes.append("login.active")
except mysql.connector.Error as e:
    if "Duplicate column" not in str(e):
        print("login.active:", e)
    conn.rollback()

# tbl_subcategory: call_number, shelf_row, shelf_column
for col in ["call_number VARCHAR(50) DEFAULT ''", "shelf_row VARCHAR(25) DEFAULT ''", "shelf_column VARCHAR(25) DEFAULT ''"]:
    name = col.split()[0]
    try:
        cur.execute(f"ALTER TABLE tbl_subcategory ADD COLUMN {col}")
        conn.commit()
        changes.append(f"tbl_subcategory.{name}")
    except mysql.connector.Error as e:
        if "Duplicate column" not in str(e):
            print(f"tbl_subcategory.{name}:", e)
        conn.rollback()

# tbl_policy.policy_value
try:
    cur.execute("ALTER TABLE tbl_policy ADD COLUMN policy_value VARCHAR(50) DEFAULT NULL")
    conn.commit()
    changes.append("tbl_policy.policy_value")
except mysql.connector.Error as e:
    if "Duplicate column" not in str(e):
        print("tbl_policy.policy_value:", e)
    conn.rollback()

# tbl_acquisition.invoice_number
try:
    cur.execute("ALTER TABLE tbl_acquisition ADD COLUMN invoice_number VARCHAR(50) DEFAULT NULL")
    conn.commit()
    changes.append("tbl_acquisition.invoice_number")
except mysql.connector.Error as e:
    if "Duplicate column" not in str(e):
        print("tbl_acquisition.invoice_number:", e)
    conn.rollback()

cur.close()
conn.close()
print("Migration done. Added:", changes or "none (already present)")
