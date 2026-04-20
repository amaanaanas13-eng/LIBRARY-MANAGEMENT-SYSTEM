import mysql.connector

def update_book_prices():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = conn.cursor()

        # Realistic prices for each book based on title
        # Format: (title_partial, price)
        price_updates = [
            # Management
            ("Management", 850),
            ("Practice of Management", 1200),
            ("Lean Startup", 650),
            ("Blue Ocean Strategy", 750),
            
            # Logistics/SCM
            ("Logistics and Supply Chain", 920),
            ("Supply Chain Management", 780),
            
            # HR
            ("Human Resource Management", 950),
            
            # Accounting
            ("Financial Accounting", 1100),
            ("Accounting Made Simple", 450),
            
            # Auditing
            ("Auditing and Assurance", 1050),
            
            # Economics
            ("Economics", 1250),
            ("Wealth of Nations", 550),
            ("General Theory", 680),
            ("Freakonomics", 480),
            ("Basic Economics", 720),
            
            # Marketing
            ("Marketing Management", 1150),
            ("Influence", 520),
            ("Contagious", 490),
            ("Start with Why", 550),
            
            # Constitution
            ("Constitution of India", 850),
            ("Indian Constitutional Law", 1450),
            
            # Mathematics
            ("Mathematics", 380),
            ("Calculus", 950),
            
            # Computer Graphics
            ("Computer Graphics", 1350),
            ("Fundamentals of Computer Graphics", 1180),
            
            # Hindi Literature
            ("Godaan", 250),
            ("Madhushala", 180),
            
            # Statistics
            ("Art of Statistics", 520),
            ("Naked Statistics", 480),
            
            # Computer Science
            ("Clean Code", 680),
            ("Pragmatic Programmer", 750),
            
            # Finance/Investment
            ("Intelligent Investor", 780),
            ("Principles", 1100),
            
            # Law
            ("Contract Law", 920),
        ]

        updated = 0
        for title_pattern, price in price_updates:
            cursor.execute("""
                UPDATE tbl_books 
                SET price = %s 
                WHERE title LIKE %s AND (price IS NULL OR price = 0)
            """, (price, f"%{title_pattern}%"))
            updated += cursor.rowcount

        conn.commit()
        print(f"Successfully updated {updated} books with prices.")
        
        # Also set default price for any remaining books without prices
        cursor.execute("""
            UPDATE tbl_books 
            SET price = 500 
            WHERE price IS NULL OR price = 0
        """)
        conn.commit()
        
        default_updated = cursor.rowcount
        print(f"Set default price of 500 for {default_updated} remaining books.")
        
        # Verify
        cursor.execute("SELECT COUNT(*) FROM tbl_books WHERE price > 0")
        total = cursor.fetchone()[0]
        print(f"Total books with prices: {total}")

    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    update_book_prices()
