import mysql.connector
from datetime import date


def _next_book_no_start(cursor):
    cursor.execute("SELECT COALESCE(MAX(book_no), 1000) AS m FROM tbl_book_items")
    row = cursor.fetchone()
    return int(row[0]) if row and row[0] is not None else 1000


def populate_books():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db",
        )
        cursor = conn.cursor()
        max_acc = _next_book_no_start(cursor)

        # Format: (subcat_id, title, author, publisher, edition, isbn, quantity, description, price)
        books_data = [
            (6, "Management", "Stephen P. Robbins", "Pearson", "15th ed", "978-0134527819", 5, "Comprehensive introduction to management principles.", 0),
            (6, "The Practice of Management", "Peter Drucker", "Harper Business", "Classic ed", "978-0060110956", 3, "Foundational work by the father of modern management.", 0),
            (1, "Logistics and Supply Chain Management", "Martin Christopher", "FT Publishing", "5th ed", "978-1292083698", 4, "Integration of logistics and supply chain strategies.", 0),
            (2, "Supply Chain Management", "Sunil Chopra", "Pearson", "7th ed", "978-0134731889", 4, "Strategic planning and operation of supply chains.", 0),
            (8, "Human Resource Management", "Gary Dessler", "Pearson", "16th ed", "978-0134235455", 6, "Leading textbook in HR management.", 0),
            (31, "Financial Accounting", "Jerry J. Weygandt", "Wiley", "10th ed", "978-1118334324", 5, "Introduction to financial accounting principles.", 0),
            (31, "Accounting Made Simple", "Mike Piper", "Simple Subjects", "2nd ed", "978-0981454221", 8, "Fast tracking accounting concepts.", 0),
            (34, "Auditing and Assurance Services", "Alvin A. Arens", "Pearson", "16th ed", "978-0134065823", 4, "Integrated approach to auditing.", 0),
            (37, "Economics", "Paul Samuelson", "McGraw Hill", "19th ed", "978-0073344232", 5, "Classic introductory economics textbook.", 0),
            (37, "The Wealth of Nations", "Adam Smith", "Modern Library", "Reprint", "978-0679783367", 3, "Seminal work on free market economic theory.", 0),
            (37, "The General Theory", "John Maynard Keynes", "Palgrave Macmillan", "Reprint", "978-1842321522", 3, "Foundational work on macroeconomics.", 0),
            (56, "Marketing Management", "Philip Kotler", "Pearson", "16th ed", "978-0133856460", 6, "The definitive text on marketing.", 0),
            (56, "Influence: The Psychology of Persuasion", "Robert Cialdini", "Harper Business", "Rev ed", "978-0061241895", 10, "Psychological principles of marketing.", 0),
            (160, "Introduction to the Constitution of India", "D.D. Basu", "LexisNexis", "22nd ed", "978-9351433231", 12, "Detailed analysis of the Indian Constitution.", 0),
            (160, "Indian Constitutional Law", "M.P. Jain", "LexisNexis", "8th ed", "978-9351439264", 5, "Comprehensive scholarly work on Indian Law.", 0),
            (19, "Mathematics: A Very Short Introduction", "Timothy Gowers", "Oxford", "1st ed", "978-0192853615", 5, "Lucid introduction to mathematical thought.", 0),
            (22, "Calculus", "James Stewart", "Cengage", "8th ed", "978-1285740621", 6, "Standard university calculus textbook.", 0),
            (171, "Fundamentals of Computer Graphics", "Peter Shirley", "A K Peters", "4th ed", "978-1568814698", 4, "Comprehensive computer graphics textbook.", 0),
            (171, "Computer Graphics: Principles and Practice", "James D. Foley", "Addison-Wesley", "3rd ed", "978-0321399526", 3, "The bible of computer graphics.", 0),
            (170, "Godaan", "Premchand", "Diamond Pocket Books", "Reprint", "978-8171822232", 10, "Greatest novel of modern Hindi literature.", 0),
            (170, "Madhushala", "Harivansh Rai Bachchan", "Rajpal & Sons", "Reprint", "978-8170281223", 5, "Famous Hindi poetry collection.", 0),
            (56, "Blue Ocean Strategy", "W. Chan Kim", "HBR Press", "Exp ed", "978-1591396192", 7, "How to create uncontested market space.", 0),
            (56, "Contagious", "Jonah Berger", "Simon & Schuster", "1st ed", "978-1451686579", 5, "Why things catch on in marketing.", 0),
            (24, "The Art of Statistics", "David Spiegelhalter", "Pelican", "1st ed", "978-1541618510", 4, "How to learn from data.", 0),
            (24, "Naked Statistics", "Charles Wheelan", "W. W. Norton", "1st ed", "978-0393071955", 6, "Stripping the dread from the data.", 0),
            (171, "Clean Code", "Robert C. Martin", "Prentice Hall", "1st ed", "978-0132350884", 8, "A handbook of agile software craftsmanship.", 0),
            (171, "The Pragmatic Programmer", "Andrew Hunt", "Addison-Wesley", "20th ed", "978-0135957059", 5, "Your journey to mastery.", 0),
            (49, "The Intelligent Investor", "Benjamin Graham", "Harper Business", "Rev ed", "978-0060555665", 12, "The definitive book on value investing.", 0),
            (49, "Principles", "Ray Dalio", "Simon & Schuster", "1st ed", "978-1501124020", 6, "Life and work principles from a finance legend.", 0),
            (37, "Freakonomics", "Steven Levitt", "William Morrow", "Ill ed", "978-0060731328", 15, "A rogue economist explores the hidden side of everything.", 0),
            (118, "Basic Economics", "Thomas Sowell", "Basic Books", "5th ed", "978-0465060733", 8, "A common sense guide to the economy.", 0),
            (161, "Contract Law", "Ewan McKendrick", "Oxford", "12th ed", "978-0192896575", 4, "A clear and direct guide to contract law.", 0),
            (12, "The Lean Startup", "Eric Ries", "Crown Business", "1st ed", "978-0307887894", 10, "How constant innovation creates radical success.", 0),
            (89, "Start with Why", "Simon Sinek", "Portfolio", "1st ed", "978-1591846444", 8, "How great leaders inspire everyone to take action.", 0),
            # Additional titles across current categories
            (5, "Competitive Strategy", "Michael Porter", "Free Press", "1st ed", "978-0684849579", 4, "Classic framework for industry analysis and strategy.", 0),
            (58, "Predictably Irrational", "Dan Ariely", "Harper", "Rev ed", "978-0061353246", 5, "Behavioral economics applied to consumer decisions.", 0),
            (147, "Introduction to Operations Research", "Frederick Hillier", "McGraw Hill", "11th ed", "978-1259873860", 3, "Quantitative methods for managerial decisions.", 0),
            (139, "Global Marketing", "Warren Keegan", "Pearson", "10th ed", "978-1292269569", 3, "International marketing strategy and practice.", 0),
            (172, "Learning Web Design", "Jennifer Niederst", "O'Reilly", "5th ed", "978-1491960202", 4, "HTML, CSS, JavaScript and web graphics.", 0),
            (100, "OpenIntro Statistics", "David Diez", "OpenIntro", "4th ed", "978-1943450046", 6, "Introductory statistics with real-world data.", 0),
            (133, "Security Analysis", "Benjamin Graham", "McGraw Hill", "2nd ed", "978-0071592536", 3, "Classic text on investment analysis.", 0),
            (116, "Indian Economy", "Ramesh Singh", "McGraw Hill", "12th ed", "978-9354602856", 8, "Overview of Indian economic structure and policy.", 0),
            (151, "Research Methods in Business", "Uma Sekaran", "Wiley", "6th ed", "978-8126562872", 4, "Business research design and methodology.", 0),
            (85, "Operations Management", "William Stevenson", "McGraw Hill", "13th ed", "978-1259667473", 3, "Process design, quality, and supply chain.", 0),
            (163, "Labour and Industrial Laws", "P.L. Malik", "Eastern Book", "15th ed", "978-9389172415", 5, "Statutes and case law for HR and compliance.", 0),
        ]

        today = date.today().isoformat()
        books_added = 0
        items_added = 0

        for subcat_id, title, author, publisher, edition, isbn, quantity, desc, price in books_data:
            cursor.execute(
                """
                INSERT IGNORE INTO tbl_books
                    (subcat_id, title, author, publisher, edition, isbn, total_stock, description, price)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (subcat_id, title, author, publisher, edition, isbn, quantity, desc, price),
            )

            if cursor.rowcount > 0:
                book_id = cursor.lastrowid
                books_added += 1

                for i in range(quantity):
                    max_acc += 1
                    cursor.execute(
                        """
                        INSERT IGNORE INTO tbl_book_items (book_id, book_no, status, added_date)
                        VALUES (%s, %s, 'Available', %s)
                        """,
                        (book_id, max_acc, today),
                    )
                    items_added += cursor.rowcount

        conn.commit()
        print(f"Successfully added {books_added} new book titles and {items_added} physical copies.")

    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if "conn" in locals() and conn.is_connected():
            cursor.close()
            conn.close()


if __name__ == "__main__":
    populate_books()
