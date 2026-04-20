import mysql.connector


def main() -> None:
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="lmsproject5566",
        database="lms_db",
    )
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT login_id, name, email, role, active, is_active FROM login ORDER BY login_id DESC LIMIT 50")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    print("login rows:")
    for r in rows:
        print(r)

    admins = [r for r in rows if (r.get("role") == "admin" and r.get("active", 1) == 1)]
    staff = [r for r in rows if (r.get("role") == "staff" and r.get("active", 1) == 1)]
    print("\nActive admin:", [a["login_id"] for a in admins])
    print("Active staff:", [s["login_id"] for s in staff])


if __name__ == "__main__":
    main()

