yimport mysql.connector

def populate_ejournals():
    """Populate e-journals based on existing categories and subcategories"""
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        # Get a valid staff_id
        cursor.execute("SELECT staff_id FROM tbl_staff LIMIT 1")
        staff = cursor.fetchone()
        if staff:
            staff_id = staff['staff_id']
        else:
            # Create a dummy staff if none exists
            cursor.execute("INSERT INTO login (name, email, password, role) VALUES ('Admin', 'admin@library.com', 'password', 'admin')")
            log_id = cursor.lastrowid
            cursor.execute("INSERT INTO tbl_staff (fname, lname, email, phone, hire_date, designation, log_id) VALUES ('Admin', 'Root', 'admin@library.com', '1234567890', CURDATE(), 'Librarian', %s)", (log_id,))
            staff_id = cursor.lastrowid
        
        # Define e-journals by subcategory - mapping to subcat_id from our database
        # Format: (title, link, description)
        ejournals_by_subcat = {
            # COMPUTER SCIENCE (cat_id=1, subcat_id=1)
            1: [
                ("ACM Computing Surveys", "https://dl.acm.org/journal/csur", "Comprehensive surveys in all areas of computing science."),
                ("IEEE Transactions on Pattern Analysis", "https://www.computer.org/tpami", "Leading journal on computer vision and pattern recognition."),
                ("Journal of the ACM", "https://dl.acm.org/joc", "Premier journal covering all aspects of computing."),
                ("Artificial Intelligence", "https://www.sciencedirect.com/journal/artificial-intelligence", "Leading AI research journal."),
                ("Machine Learning", "https://link.springer.com/journal/10994", "Core machine learning research."),
                ("Neural Networks", "https://www.sciencedirect.com/journal/neural-networks", "Neural networks and learning systems."),
                ("Expert Systems with Applications", "https://www.sciencedirect.com/journal/expert-systems-with-applications", "AI and expert systems applications."),
                ("Data Mining and Knowledge Discovery", "https://link.springer.com/journal/10618", "Data mining research and applications."),
                ("IEEE Software", "https://www.computer.org/software", "Software engineering and development."),
                ("Communications of the ACM", "https://dl.acm.org/contents", "Computing news and research."),
            ],
            # ELECTRONICS (cat_id=2, subcat_id=2)
            2: [
                ("IEEE Transactions on Communications", "https://www.computer.org/tcom", "Communications systems and theory."),
                ("IEEE Transactions on Wireless Communications", "https://www.computer.org/twcomm", "Wireless communication research."),
                ("IEEE Transactions on Aerospace and Electronic Systems", "https://www.computer.org/taes", "Aerospace and electronic engineering."),
                ("Proceedings of the IEEE", "https://www.proceedings.org/v101-issues.php", "Comprehensive engineering reviews."),
                ("Electronics Letters", "https://digital-library.theiet.org/content/journals/ell", "Rapid communications in electronics."),
                ("IEEE Journal of Solid-State Circuits", "https://www.jssc.org", "Solid-state electronics research."),
                ("IEEE Transactions on Circuits and Systems", "https://www.cas-Transactions.com", "Circuits and systems research."),
                ("Sensors and Actuators", "https://www.sciencedirect.com/journal/sensors-and-actuators-a-physical", "Sensor technology research."),
            ],
            # MANAGEMENT (cat_id=3)
            6: [  # subcat_id for MANAGEMENT
                ("Harvard Business Review", "https://hbr.org", "Leading management research and practice."),
                ("Academy of Management Review", "https://aom.org/amr", "Management theory research."),
                ("Academy of Management Journal", "https://aom.org/amj", "Empirical management research."),
                ("Journal of Management", "https://journals.sagepub.com/home/jom", "Management theory and practice."),
                ("Strategic Management Journal", "https://onlinelibrary.wiley.com/journal/1097", "Strategic management research."),
                ("MIT Sloan Management Review", "https://sloanreview.mit.edu", "Management innovation and research."),
                ("Journal of Business Venturing", "https://www.sciencedirect.com/journal/journal-of-business-venturing", "Entrepreneurship research."),
                ("Organizational Research Methods", "https://journals.sagepub.com/home/orm", "Research methods in organizations."),
                ("Journal of Organizational Behavior", "https://onlinelibrary.wiley.com/journal/1099", "Organizational behavior studies."),
                ("Management Science", "https://pubsonline.informs.org/journal/mnsc", "Operations research and management."),
            ],
            # HUMAN RESOURCES (cat_id=3, subcat_id=8)
            8: [
                ("Human Resource Management", "https://onlinelibrary.wiley.com/journal/1099", "HR strategies and practices."),
                ("Journal of Applied Psychology", "https://www.apa.org/pubs/journals/apl", "Workplace psychology research."),
                ("Personnel Psychology", "https://onlinelibrary.wiley.com/journal/peps", "HR and organizational psychology."),
                ("Human Resource Development Quarterly", "https://onlinelibrary.wiley.com/journal/hrdq", "HR development research."),
                ("Journal of Vocational Behavior", "https://www.sciencedirect.com/journal/journal-of-vocational-behavior", "Career development research."),
                ("International Journal of Human Resource Management", "https://www.tandfonline.com/journals/ijhrm", "Global HR practices."),
            ],
            # MATHEMATICS (cat_id=4, subcat_id=19)
            19: [
                ("Annals of Mathematics", "https://annals.math.princeton.edu", "Pure mathematics research."),
                ("Inventiones Mathematicae", "https://link.springer.com/journal/222", "Core mathematical research."),
                ("Journal of the American Mathematical Society", "https://www.ams.org/jams", "Pure and applied mathematics."),
                ("Proceedings of the National Academy of Sciences", "https://www.pnas.org", "Multidisciplinary research."),
                ("Bulletin of the American Mathematical Society", "https://www.ams.org/bull", "Mathematical surveys."),
                ("SIAM Review", "https://www.siam.org/publications/siam-review", "Applied mathematics reviews."),
                ("Acta Mathematica", "https://link.springer.com/journal/11560", "Highest quality mathematics."),
            ],
            # STATISTICS (cat_id=4, subcat_id=24)
            24: [
                ("Journal of the Royal Statistical Society", "https://onlinelibrary.wiley.com/journal/rssa", "Statistical methodology."),
                ("Biometrika", "https://academic.oup.com/biometrika", "Statistical theory and methods."),
                ("Annals of Statistics", "https://www.imstat.org/aos", "Statistical theory research."),
                ("Journal of the American Statistical Association", "https://www.tandfonline.com/jasa", "Statistical applications."),
                ("Statistical Science", "https://www.imstat.org/sts", "Statistical review articles."),
                ("Technometrics", "https://www.tandfonline.com/technometrics", "Statistical engineering."),
                ("Statistics in Medicine", "https://onlinelibrary.wiley.com/journal/sim", "Medical statistics."),
            ],
            # ACCOUNTING (cat_id=7, subcat_id=29)
            29: [
                ("The Accounting Review", "https://aaajournals.org/loi/aar", "Accounting research."),
                ("Journal of Accounting Research", "https://onlinelibrary.wiley.com/jar", "Accounting theory research."),
                ("Journal of Accounting and Economics", "https://www.sciencedirect.com/jjae", "Accounting and economics."),
                ("Accounting, Organizations and Society", "https://www.sciencedirect.com/aos", "Accounting and organizations."),
                ("Contemporary Accounting Research", "https://aaajournals.org/loi/car", "Accounting research."),
                ("Review of Accounting Studies", "https://link.springer.com/journal/11163", "Accounting studies."),
                ("Journal of Management Accounting Research", "https://aaajournals.org/loi/mar", "Management accounting."),
                ("Auditing: A Journal of Practice & Theory", "https://aaajournals.org/loi/ajpt", "Auditing research."),
            ],
            # COST ACCOUNTING (cat_id=7, subcat_id=28)
            28: [
                ("Journal of Cost Management", "https://www.aicpa.org/cipc/cost", "Cost accounting practices."),
                ("Cost Management", "https://www.cmaaustralia.edu.au", "Cost management strategies."),
                ("Management Accounting Research", "https://www.sciencedirect.com/mar", "Management accounting research."),
            ],
            # ECONOMICS (cat_id=8, subcat_id=37)
            37: [
                ("American Economic Review", "https://www.aeaweb.org/aer", "Leading economics research."),
                ("Quarterly Journal of Economics", "https://academic.oup.com/qje", "Economic theory and policy."),
                ("Journal of Political Economy", "https://www.journals.uchicago.edu/jpe", "Political economy research."),
                ("Review of Economic Studies", "https://restud.oxfordjournals.org", "Economic theory research."),
                ("Journal of Economic Literature", "https://www.aeaweb.org/jel", "Economic literature reviews."),
                ("Econometrica", "https://onlinelibrary.wiley.com/journal/ecma", "Quantitative economics."),
                ("The Economic Journal", "https://onlinelibrary.wiley.com/journal/eoj", "Economic research."),
                ("World Development", "https://www.sciencedirect.com/worlddev", "Development economics."),
            ],
            # FINANCIAL MANAGEMENT (cat_id=9, subcat_id=46)
            46: [
                ("Journal of Finance", "https://onlinelibrary.wiley.com/journal/jofi", "Finance research."),
                ("Journal of Financial Economics", "https://www.sciencedirect.com/jjfinec", "Financial economics."),
                ("Review of Financial Studies", "https://academic.oup.com/rfs", "Finance theory research."),
                ("Journal of Corporate Finance", "https://www.sciencedirect.com/jcorfin", "Corporate finance."),
                ("Financial Management", "https://onlinelibrary.wiley.com/journal/fima", "Financial management."),
                ("European Financial Management", "https://onlinelibrary.wiley.com/journal/eufm", "European finance."),
                ("Journal of Financial Markets", "https://www.sciencedirect.com/jfmkt", "Financial markets research."),
                ("Journal of Banking & Finance", "https://www.sciencedirect.com/jbankfin", "Banking and finance."),
            ],
            # BANKING (cat_id=9, subcat_id=49)
            49: [
                ("Journal of Money, Credit and Banking", "https://onlinelibrary.wiley.com/jmcb", "Monetary economics."),
                ("Journal of Financial Intermediation", "https://www.sciencedirect.com/jfi", "Financial intermediaries."),
                ("International Journal of Central Banking", "https://www.ijcb.org", "Central banking research."),
                ("Review of Banking & Financial Stability", "https://www.bis.org/publ/rpf", "Banking stability."),
            ],
            # MARKETING (cat_id=10, subcat_id=56)
            56: [
                ("Journal of Marketing", "https://journals.sagepub.com/home/jmkt", "Marketing research."),
                ("Journal of Marketing Research", "https://www.ama.org/jmr", "Marketing research methods."),
                ("Marketing Science", "https://pubsonline.informs.org/mksc", "Marketing analytics."),
                ("Journal of Consumer Research", "https://academic.oup.com/jcr", "Consumer behavior."),
                ("Journal of Consumer Psychology", "https://onlinelibrary.wiley.com/journal/jcpsy", "Consumer psychology."),
                ("International Journal of Research in Marketing", "https://www.sciencedirect.com/ijresmar", "Marketing research."),
                ("Journal of Advertising", "https://www.tandfonline.com/rjoa", "Advertising research."),
                ("Journal of Brand Management", "https://link.springer.com/journal/41262", "Brand management."),
            ],
            # RESEARCH METHODOLOGY (cat_id=11, subcat_id=64)
            64: [
                ("Journal of Management", "https://journals.sagepub.com/home/jom", "Management research."),
                ("Organizational Research Methods", "https://journals.sagepub.com/home/orm", "Research methods."),
                ("Qualitative Research", "https://journals.sagepub.com/home/qrp", "Qualitative methods."),
                ("Structural Equation Modeling", "https://www.tandfonline.com/hsem", "Statistical modeling."),
                ("Educational Researcher", "https://journals.sagepub.com/home/er", "Educational research."),
            ],
            # TAXATION (cat_id=12, subcat_id=65)
            65: [
                ("The Tax Advisor", "https://www.taxadvisor.org", "Tax planning and advice."),
                ("Journal of the American Taxation Association", "https://aaajournals.org/loi/jata", "Taxation research."),
                ("Taxes - The Tax Magazine", "https://taxes.thetaxbook.com", "Taxation insights."),
                ("International Tax and Public Finance", "https://link.springer.com/journal/10797", "International taxation."),
            ],
            # LAW (cat_id=12, subcat_id=167)
            167: [
                ("Harvard Law Review", "https://harvardlawreview.org", "Legal scholarship."),
                ("Yale Law Journal", "https://yalelawjournal.org", "Legal research."),
                ("Stanford Law Review", "https://law.stanford.edu/stanford-law-review", "Legal analysis."),
                ("Columbia Law Review", "https://columbialawreview.org", "Legal studies."),
                ("Journal of Law and Economics", "https://www.journals.uchicago.edu/jle", "Law and economics."),
                ("Journal of Legal Studies", "https://www.journals.uchicago.edu/jls", "Legal research."),
            ],
            # COMPUTER SCIENCE & DESIGN (cat_id=22, subcat_id=171)
            171: [
                ("IEEE Computer Graphics and Applications", "https://www.computer.org/cga", "Computer graphics research."),
                ("Graphical Models", "https://www.sciencedirect.com/gmjp", "Graphical modeling."),
                ("Journal of Computer Graphics Techniques", "https://jcgt.org", "Graphics techniques."),
                ("Visual Computer", "https://link.springer.com/journal/371", "Computer visualization."),
                ("Computer Graphics Forum", "https://onlinelibrary.wiley.com/journal/cgf", "European graphics research."),
            ],
            # MULTIMEDIA (cat_id=22, subcat_id=172)
            172: [
                ("IEEE Transactions on Multimedia", "https://www.computer.org/tmm", "Multimedia research."),
                ("Multimedia Systems", "https://link.springer.com/journal/s530", "Multimedia systems."),
                ("Journal of Visual Communication", "https://journals.sagepub.com/home/jvc", "Visual communication."),
                ("Signal, Image and Video Processing", "https://link.springer.com/journal/s11760", "Video processing."),
            ],
            # LITERATURE (cat_id=21, subcat_id=170)
            170: [
                ("PMLA", "https://www.mlajournals.org/pmla", "Modern language research."),
                ("College Literature", "https://muse.jhu.edu/journal/292", "Literature studies."),
                ("Journal of English and Germanic Philology", "https://www.jstor.org/journal/englgermphil", "English literature."),
                ("Twentieth-Century Literature", "https://muse.jhu.edu/journal/208", "20th century literature."),
                ("Modern Language Review", "https://www.mhra.org.uk/journals/mlr", "Language studies."),
            ],
        }
        
        # Insert e-journals
        total_added = 0
        for subcat_id, journals in ejournals_by_subcat.items():
            for title, link, description in journals:
                # Check if already exists
                cursor.execute("SELECT ejournal_id FROM tbl_ejournal WHERE title = %s AND subcat_id = %s", (title, subcat_id))
                if not cursor.fetchone():
                    cursor.execute("""
                        INSERT INTO tbl_ejournal (title, link, description, subcat_id, staff_id, added_date)
                        VALUES (%s, %s, %s, %s, %s, NOW())
                    """, (title, link, description, subcat_id, staff_id))
                    total_added += 1
        
        conn.commit()
        print(f"Successfully added {total_added} new e-journals!")
        
        # Show count
        cursor.execute("SELECT COUNT(*) as cnt FROM tbl_ejournal")
        result = cursor.fetchone()
        print(f"Total e-journals in database: {result['cnt']}")
        
        # Show by category
        print("\n=== E-Journals by Category ===")
        cursor.execute("""
            SELECT c.cat_name, COUNT(e.ejournal_id) as cnt
            FROM tbl_category c
            LEFT JOIN tbl_subcategory s ON c.cat_id = s.cat_id
            LEFT JOIN tbl_ejournal e ON s.subcat_id = e.subcat_id
            GROUP BY c.cat_id, c.cat_name
            ORDER BY cnt DESC
        """)
        for row in cursor.fetchall():
            print(f"  {row['cat_name']}: {row['cnt']}")
        
        cursor.close()
        conn.close()
        
    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    populate_ejournals()
