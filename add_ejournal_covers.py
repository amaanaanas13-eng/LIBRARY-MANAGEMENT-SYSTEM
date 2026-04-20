"""
Script to add cover images for existing e-journals
"""
import mysql.connector

def add_ejournal_covers():
    """Add cover images to existing e-journals"""
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        # Get all e-journals without cover images
        cursor.execute("SELECT ejournal_id, title, subcat_id FROM tbl_ejournal WHERE ejournal_image IS NULL OR ejournal_image = ''")
        ejournals = cursor.fetchall()
        
        if not ejournals:
            print("No e-journals found without cover images")
            return
        
        # Define cover image mappings based on subcategory
        # Using placeholder images - in production, these would be real cover images
        cover_by_subcat = {
            1: "https://placehold.co/150x200/001f5b/white?text=CS",
            2: "https://placehold.co/150x200/2ecc71/white?text=EE",
            3: "https://placehold.co/150x200/e74c3c/white?text=MBA",
            4: "https://placehold.co/150x200/9b59b6/white?text=Arts",
            5: "https://placehold.co/150x200/f39c12/white?text=Science",
        }
        
        # Also use title-based covers for specific journals
        title_covers = {
            "acm": "https://placehold.co/150x200/1a73e8/white?text=ACM",
            "ieee": "https://placehold.co/150x200/0066cc/white?text=IEEE",
            "springer": "https://placehold.co/150x200/e1001f/white?text=Springer",
            "elsevier": "https://placehold.co/150x200/ff6b35/white?text=Elsevier",
            "wiley": "https://placehold.co/150x200/fudan/white?text=Wiley",
            "nature": "https://placehold.co/150x200/00b894/white?text=Nature",
            "science": "https://placehold.co/150x200/6c5ce7/white?text=Science",
            "artificial intelligence": "https://placehold.co/150x200/00cec9/white?text=AI",
            "machine learning": "https://placehold.co/150x200/fd79a8/white?text=ML",
            "data mining": "https://placehold.co/150x200/a29bfe/white?text=DM",
            "neural": "https://placehold.co/150x200/ffeaa7/white?text=Neural",
            "software": "https://placehold.co/150x200/74b9ff/white?text=SW",
            "electronics": "https://placehold.co/150x200/55efc4/white?text=EE",
            "communication": "https://placehold.co/150x200/81ecec/white?text=Comm",
            "business": "https://placehold.co/150x200/fab1a0/white?text=Business",
            "management": "https://placehold.co/150x200/dfe6e9/white?text=Management",
            "finance": "https://placehold.co/150x200/00b894/white?text=Finance",
            "economics": "https://placehold.co/150x200/e17055/white?text=Econ",
            "marketing": "https://placehold.co/150x200=d63031/white?text=Marketing",
            "chemistry": "https://placehold.co/150x200/0984e3/white?text=Chem",
            "physics": "https://placehold.co/150x200/636e72/white?text=Physics",
            "mathematics": "https://placehold.co/150x200/2d3436/white?text=Math",
            "biology": "https://placehold.co/150x200/00b894/white?text=Bio",
            "medicine": "https://placehold.co/150x200/e74c3c/white?text=Med",
            "psychology": "https://placehold.co/150x200/9b59b6/white?text=Psych",
            "sociology": "https://placehold.co/150x200/95a5a6/white?text=Soc",
            "history": "https://placehold.co/150x200/8e44ad/white?text=History",
            "literature": "https://placehold.co/150x200/d35400/white?text=Lit",
            "philosophy": "https://placehold.co/150x200/34495e/white?text=Phil",
        }
        
        default_cover = "https://placehold.co/150x200/001f5b/white?text=E-Journal"
        
        updated = 0
        for ej in ejournals:
            ej_id = ej['ejournal_id']
            title = ej['title'].lower() if ej['title'] else ""
            subcat_id = ej.get('subcat_id', 1)
            
            # First try title-based match
            cover_image = None
            for key, url in title_covers.items():
                if key in title:
                    cover_image = url
                    break
            
            # Then try subcategory-based
            if not cover_image:
                cover_image = cover_by_subcat.get(subcat_id, default_cover)
            
            # Update the e-journal
            cursor.execute(
                "UPDATE tbl_ejournal SET ejournal_image = %s WHERE ejournal_id = %s",
                (cover_image, ej_id)
            )
            updated += 1
            print(f"Updated e-journal {ej_id}: {ej['title']} -> {cover_image}")
        
        conn.commit()
        print(f"\nSuccessfully updated {updated} e-journals with cover images")
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    add_ejournal_covers()
