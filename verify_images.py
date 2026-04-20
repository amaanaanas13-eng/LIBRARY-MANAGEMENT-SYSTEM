import mysql.connector

def verify_images():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        print("Verifying book image URLs...")
        cursor.execute("SELECT book_id, title, book_image, LENGTH(book_image) as url_len FROM tbl_books WHERE book_image IS NOT NULL")
        books = cursor.fetchall()
        
        long_urls = 0
        truncated = 0
        
        print("\nChanged Books Sample:")
        for book in books[:5]:
            print(f"[{book['book_id']}] {book['title'][:20]}... | Len: {book['url_len']} | URL: {book['book_image'][:60]}...")
            
        for book in books:
            if book['url_len'] > 50:
                long_urls += 1
            if book['url_len'] == 50:
                truncated += 1
                
        print("\n" + "="*40)
        print(f"Total books with images: {len(books)}")
        print(f"Books with long URLs (>50 chars): {long_urls}")
        print(f"Books with potentially truncated URLs (=50 chars): {truncated}")
        print("="*40)
        
        if long_urls > 0:
            print("✓ SUCCESS: Database is accepting long URLs.")
        else:
            print("✗ FAILURE: No long URLs found.")

    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    verify_images()
