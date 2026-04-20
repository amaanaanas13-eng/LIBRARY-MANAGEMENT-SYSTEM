import mysql.connector

def populate():
    try:
        conn = mysql.connector.connect(
            host="localhost",
            user="root",
            password="lmsproject5566",
            database="lms_db"
        )
        cursor = conn.cursor()

        # Categories
        categories = [
            "Management", "Mathematics", "Accounting", "Economics", 
            "Finance", "Marketing", "Research & Methodology", "Taxation & Law",
            "Literature & Languages", "Computer Science & Design"
        ]

        cat_ids = {}
        for cat in categories:
            cursor.execute("INSERT IGNORE INTO tbl_category (cat_name) VALUES (%s)", (cat,))
            cursor.execute("SELECT cat_id FROM tbl_category WHERE cat_name = %s", (cat,))
            cat_ids[cat] = cursor.fetchone()[0]

        # Subjects
        subjects = [
            # Management
            ("Management", "LOGISTICS MANAGEMENT", "658.5", "1,2,3", "1"),
            ("Management", "SUPPLY CHAIN MANAGEMENT", "658.7", "4,5", "1"),
            ("Management", "PURCHASING/MATERIALS MANAGEMENT", "658.7", "6", "1"),
            ("Management", "EXPORT MANAGEMENT", "658.84", "1", "2"),
            ("Management", "STRATEGIC MANAGEMENT", "658.4012", "6", "2"),
            ("Management", "MANAGEMENT", "658", "1,2,3", "3"),
            ("Management", "BUSINESS COMMUNICATION", "658.45", "4,5", "3"),
            ("Management", "HUMAN RESOURCES MANAGEMENT", "658.3", "1,2,3", "4"),
            ("Management", "PERSONNEL MANAGEMENT", "658.3", "5,6", "4"),
            ("Management", "PRINICPLES OF BUSINESS DECISIONS", "658.40301", "1", "3"),
            ("Management", "BUSINESS ETHICS", "174.4", "2", "3"),
            ("Management", "ENTREPRENEURSHIP", "658.42", "3,4", "3"),
            ("Management", "ORGANIZATIONAL BEHAVIOUR", "658.402", "3,4,5,6", "4"),
            ("Management", "METHODOLOGY OF BUSINESS STUDIES", "658", "4", "3"),
            ("Management", "BUSINESS POLICY AND STRATEGIC MANAGEMENT", "658.4012", "5", "3"),
            ("Management", "MANAGEMENT INFORMATION SYSTEM", "658.4038", "1", "3"),
            ("Management", "PRODUCTION AND OPERATIONS MANAGEMENT", "658.5", "2", "3"),
            ("Management", "RETAIL MANAGEMENT", "658.87", "6", "3"),
            ("Management", "TOTAL QUALITY MANAGEMENT", "658.4013", "1", "1"),
            ("Management", "E-COMMERCE", "658.84", "2", "1"),
            ("Management", "LEADERSHIP", "658.4092", "3", "1"),
            ("Management", "TRAINING AND DEVELOPMENT", "658.312404", "4", "1"),
            ("Management", "PRODUCT MANAGEMENT", "658.5", "5", "1"),
            ("Management", "PRODUCT POLICY AND BRAND MANAGEMENT", "658.5", "5", "1"),
            ("Management", "PROJECT MANAGEMENT", "658.404", "2", "2"),
            ("Management", "CORPORATE GOVERNANCE", "658.4", "6", "1"),

            # Mathematics
            ("Mathematics", "MATHEMATICS", "510", "1", "1"),
            ("Mathematics", "BUSINESS MATHEMATICS", "510", "2,3,4", "1"),
            ("Mathematics", "GRAPH THEORY/ALGEBRA/ETC", "510", "5", "1"),
            ("Mathematics", "CALCULUS", "515.43", "6", "1"),
            ("Mathematics", "STATISTICS FOR MANAGEMENT", "515.5068", "1", "2"),
            ("Mathematics", "STATISTICS", "519.5", "2,3", "2"),
            ("Mathematics", "BUSINESS STATISTICS", "519.5", "4,5,6", "2"),
            ("Mathematics", "QUANTITATIVE TECHNIQUES", "519.5", "2", "3"),
            ("Mathematics", "DISCRETE MATHEMATICS", "511.1", "3", "3"),

            # Accounting
            ("Accounting", "COST ACCOUNTING", "657.42", "1,2,3,4", "1"),
            ("Accounting", "ACCOUNTING", "657", "5,6", "1"),
            ("Accounting", "ADVANCED ACCOUNTANCY", "657.046", "1,2,3,4,5,6", "2"),
            ("Accounting", "FINANCIAL ACCOUNTING", "657", "1,2", "1"),
            ("Accounting", "MANAGEMENT ACCOUNTING", "658.1511", "3,4", "1"),
            ("Accounting", "CORPORATE ACCOUNTING", "657.95", "5", "1"),
            ("Accounting", "AUDITING", "657.45", "6", "1"),
            ("Accounting", "FINANCIAL ACCOUNTING (NEW)", "657", "4,5", "3"), # from new image
            ("Accounting", "AUDITING (NEW)", "657.45", "1", "4"),
            ("Accounting", "COST ACCOUNTING (NEW)", "657.42", "2", "4"),
            ("Accounting", "ACCOUNTING (NEW)", "657", "3", "4"),
            ("Accounting", "CORPORATE ACCOUNTING (NEW)", "657.95", "4", "4"),

            # Economics
            ("Economics", "INDIAN ECONOMY", "330", "1", "2"),
            ("Economics", "INTERNATIONAL ECONOMY", "330", "1", "2"),
            ("Economics", "ECONOMICS", "330", "3", "2"),
            ("Economics", "MANAGERIAL ECONOMICS", "330.068", "4", "2"),
            ("Economics", "PUBLIC FINANCE", "327.1", "5", "2"),
            ("Economics", "FOREIGN POLICY", "327.1", "5", "2"),
            ("Economics", "MICRO ECONOMICS & MACRO ECONOMICS", "339", "1", "3"),
            ("Economics", "INDUSTRIAL RELATION", "331", "4", "4"),
            ("Economics", "GLOBAL ECONOMY AND BUSINESS ENVIRONMENT", "658.1599", "1", "4"),
            ("Economics", "ECONOMICS (NEW)", "330", "5,6", "2"),

            # Finance
            ("Finance", "INDIAN/INTERNATIONAL FINANCIAL MGMT", "658.15", "2", "2"),
            ("Finance", "FINANCIAL SERVICES", "658.15", "2", "2"),
            ("Finance", "FINANCIAL MANAGEMENT", "658.15", "3,4,5", "2"),
            ("Finance", "CORPORATE FINANCE", "658.15", "5", "1"),
            ("Finance", "CAPITAL MARKET", "332.0415", "6", "2"),
            ("Finance", "BANKING", "332.1", "2,3,4,5", "3"),
            ("Finance", "SECURITY ANALYSIS AND PORTFOLIO MGMT", "658.472", "3", "4"),
            ("Finance", "INVESTMENT", "332.6", "4,5", "4"),
            ("Finance", "INDIAN FINANCIAL SYSTEMS", "658.0954", "6", "2"),
            ("Finance", "INTERNATIONAL FINANCIAL SYSTEM", "658.1599", "6", "2"),
            ("Finance", "BANKING (NEW)", "332.1", "4", "2"),
            ("Finance", "DERIVATIVES MARKETS", "332.632", "3", "2"),

            # Marketing
            ("Marketing", "MARKETING RESEARCH", "658.83", "1,2", "1"),
            ("Marketing", "INTERNATIONAL MARKETING", "658.8", "3", "1"),
            ("Marketing", "MARKETING MANAGEMENT", "658.8", "4,5,6", "1"),
            ("Marketing", "ADVERTISING", "659.1", "1,2", "4"),
            ("Marketing", "CONSUMER BEHAVIOUR", "658.8342", "6", "4"),
            ("Marketing", "SALES MANAGEMENT", "658.91", "2", "4"),
            ("Marketing", "MARKETING MANAGEMENT (NEW)", "658.8", "1,2,3,4,5", "3"),
            ("Marketing", "SERVICES MARKETING", "658.8", "3", "4"),
            ("Marketing", "BRAND MANAGEMENT", "658.827", "4", "2"),

            # Research & Methodology
            ("Research & Methodology", "OPERATIONS RESEARCH", "658.072", "1,2,3", "2"),
            ("Research & Methodology", "BUSINESS RESEARCH", "658.072", "4", "2"),
            ("Research & Methodology", "MANAGEMENT RESEARCH", "658.072", "4", "2"),
            ("Research & Methodology", "EDUCATIONAL/SOCIAL RESEARCH", "370.72", "4", "2"),
            ("Research & Methodology", "RESEARCH METHODOLOGY", "001.42", "5", "2"),

            # Taxation & Law
            ("Taxation & Law", "INCOME TAX", "343.052", "1,2", "1"),
            ("Taxation & Law", "INDIRECT TAX", "343.052", "3", "1"),
            ("Taxation & Law", "DIRECT TAX", "343.052", "4", "1"),
            ("Taxation & Law", "INSURANCE", "368", "2,3", "3"),
            ("Taxation & Law", "DIRECT AND INDIRECT TAX", "343.052", "1", "2"),
            ("Taxation & Law", "CORPORATE TAX PLANNING", "343.052", "2", "2"),
            ("Taxation & Law", "GOODS AND SERVICES TAX (GST)", "343.05", "3", "2"),
            ("Taxation & Law", "MERCANTILE LAW", "343.49", "1", "1"),
            ("Taxation & Law", "THE CONSTITUTION OF INDIA", "342", "2", "1"),
            ("Taxation & Law", "CONTRACT LAW", "346.4202", "3", "1"),
            ("Taxation & Law", "CORPORATE LAWS", "346.066", "3", "1"),
            ("Taxation & Law", "LABOUR LAWS AND INDUSTRIAL LAWS", "344.01", "4", "1"),
            ("Taxation & Law", "LAW LEXICON", "340", "5", "1"),
            ("Taxation & Law", "INTELLECTUAL PROPERTY AND OTHER LAW", "340", "5", "1"),
            ("Taxation & Law", "BUSINESS AND CORPORATE LAWS", "346.066", "1", "2"),
            ("Taxation & Law", "BUSINESS LAWS", "344.07", "2,3", "2"),
            ("Taxation & Law", "COMPANY LAWS", "346.066", "4,5", "2"),
            ("Taxation & Law", "CUSTOMS LAW AND FOREIGN TRADE MGMT", "343.056", "6", "2"),

            # Literature & Languages
            ("Literature & Languages", "HINDI", "891.438", "1,2,3,4,5", "1"),

            # Computer Science & Design
            ("Computer Science & Design", "COMPUTER GRAPHICS", "006.6", "1,2,3", "1"),
            ("Computer Science & Design", "MULTIMEDIA", "006.7", "4,5", "1"),
            ("Computer Science & Design", "ANIMATION", "791.4334", "1,2", "2"),
            ("Computer Science & Design", "GRAPHIC DESIGN", "745.4", "3,4,5", "2"),
            ("Computer Science & Design", "PHOTOGRAPHY", "770", "2", "2"),
        ]

        for cat_name, sub_name, call, row, col in subjects:
            cursor.execute("""
                INSERT IGNORE INTO tbl_subcategory (cat_id, subcat_name, call_number, shelf_row, shelf_column)
                VALUES (%s, %s, %s, %s, %s)
            """, (cat_ids[cat_name], sub_name, call, row, col))

        conn.commit()
        print(f"Successfully inserted {len(subjects)} subjects across {len(categories)} categories.")

    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    populate()
