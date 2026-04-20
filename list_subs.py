import mysql.connector
conn = mysql.connector.connect(host='localhost', user='root', password='lmsproject5566', database='lms_db')
cur = conn.cursor(dictionary=True)
cur.execute('SELECT subcat_id, subcat_name FROM tbl_subcategory')
for row in cur.fetchall():
    print(f"{row['subcat_id']}: {row['subcat_name']}")
cur.close()
conn.close()
