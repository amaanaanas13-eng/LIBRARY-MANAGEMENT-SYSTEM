import mysql.connector

try:
    conn = mysql.connector.connect(host='localhost', user='root', password='lmsproject5566', database='lms_db')
    cursor = conn.cursor()
    
    print('=== SUBCATEGORIES ===')
    cursor.execute('DESCRIBE tbl_subcategory')
    print('Columns:', [row[0] for row in cursor.fetchall()])
    
    cursor.execute('SELECT * FROM tbl_subcategory')
    for row in cursor.fetchall():
        print(row)

    print('\n=== CATEGORIES ===')
    cursor.execute('DESCRIBE tbl_category')
    print('Columns:', [row[0] for row in cursor.fetchall()])
    
    cursor.execute('SELECT * FROM tbl_category')
    for row in cursor.fetchall():
        print(row)
    
    conn.close()
except Exception as e:
    print(f'Error: {e}')
