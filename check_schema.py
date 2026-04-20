import mysql.connector
conn = mysql.connector.connect(host='localhost', user='root', password='lmsproject5566', database='lms_db')
cur = conn.cursor()
for table in ['tbl_category', 'tbl_books', 'tbl_issue']:
    cur.execute(f'SHOW COLUMNS FROM {table}')
    cols = [r[0] for r in cur.fetchall()]
    with open('schema_out.txt', 'a') as f:
        f.write(f'{table}: {cols}\n')
cur.close()
conn.close()
