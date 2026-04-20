import mysql.connector
import requests
import time
from urllib.parse import quote

def get_google_books_cover(title, author, isbn=None):
    """
    Fetch book cover from Google Books API
    Returns the thumbnail URL if found, None otherwise
    """
    try:
        # Try ISBN first if available
        if isbn and isbn.strip():
            clean_isbn = isbn.strip().replace('-', '')
            url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{clean_isbn}"
            response = requests.get(url, timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('totalItems', 0) > 0:
                    items = data.get('items', [])
                    if items and 'volumeInfo' in items[0]:
                        image_links = items[0]['volumeInfo'].get('imageLinks', {})
                        # Prefer larger images
                        cover_url = (image_links.get('large') or 
                                   image_links.get('medium') or 
                                   image_links.get('thumbnail') or 
                                   image_links.get('smallThumbnail'))
                        if cover_url:
                            # Upgrade to HTTPS and higher quality
                            cover_url = cover_url.replace('http:', 'https:')
                            cover_url = cover_url.replace('&edge=curl', '')
                            return cover_url
        
        # Fallback to title + author search
        query = f"{title} {author}".strip()
        url = f"https://www.googleapis.com/books/v1/volumes?q={quote(query)}"
        response = requests.get(url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('totalItems', 0) > 0:
                items = data.get('items', [])
                if items and 'volumeInfo' in items[0]:
                    image_links = items[0]['volumeInfo'].get('imageLinks', {})
                    cover_url = (image_links.get('large') or 
                               image_links.get('medium') or 
                               image_links.get('thumbnail') or 
                               image_links.get('smallThumbnail'))
                    if cover_url:
                        cover_url = cover_url.replace('http:', 'https:')
                        cover_url = cover_url.replace('&edge=curl', '')
                        return cover_url
    except Exception as e:
        print(f"Google Books API error for '{title}': {e}")
    
    return None

def get_openlibrary_cover(title, author, isbn=None):
    """
    Fetch book cover from Open Library API
    Returns the cover URL if found, None otherwise
    """
    try:
        # Try ISBN first
        if isbn and isbn.strip():
            clean_isbn = isbn.strip().replace('-', '')
            # Try both ISBN-10 and ISBN-13
            cover_url = f"https://covers.openlibrary.org/b/isbn/{clean_isbn}-L.jpg"
            
            # Check if image exists (Open Library returns 1x1 pixel for missing covers)
            response = requests.head(cover_url, timeout=5)
            if response.status_code == 200:
                content_length = int(response.headers.get('content-length', 0))
                if content_length > 1000:  # Real cover images are larger than 1KB
                    return cover_url
        
        # Fallback: Search by title
        search_url = f"https://openlibrary.org/search.json?title={quote(title)}&author={quote(author)}&limit=1"
        response = requests.get(search_url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            docs = data.get('docs', [])
            if docs:
                # Try to get cover_i (cover ID)
                cover_id = docs[0].get('cover_i')
                if cover_id:
                    return f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
                
                # Try ISBN from search results
                isbn_list = docs[0].get('isbn', [])
                if isbn_list:
                    return f"https://covers.openlibrary.org/b/isbn/{isbn_list[0]}-L.jpg"
    
    except Exception as e:
        print(f"Open Library API error for '{title}': {e}")
    
    return None

def populate_book_images_from_apis():
    """
    Populate book images using official sources:
    1. Google Books API
    2. Open Library API
    3. Fallback to generic book image
    """
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='lmsproject5566',
            database='lms_db'
        )
        cursor = conn.cursor(dictionary=True)
        
        # Fetch all books
        cursor.execute("SELECT book_id, title, author, isbn, book_image FROM tbl_books")
        books = cursor.fetchall()
        
        print(f"Found {len(books)} books to process...")
        print("=" * 60)
        
        updated_count = 0
        failed_count = 0
        
        for book in books:
            book_id = book['book_id']
            title = book['title']
            author = book['author'] or ''
            isbn = book['isbn']
            current_image = book['book_image']
            
            print(f"\nProcessing: {title} by {author}")
            print(f"  ISBN: {isbn}")
            
            # Skip if already has a valid image (not Unsplash)
            # if current_image and 'unsplash.com' not in current_image:
            #     print(f"  ✓ Already has official cover, skipping...")
            #     continue
            
            cover_url = None
            source = None
            
            # Try Google Books first
            cover_url = get_google_books_cover(title, author, isbn)
            if cover_url:
                source = "Google Books"
            else:
                # Try Open Library
                cover_url = get_openlibrary_cover(title, author, isbn)
                if cover_url:
                    source = "Open Library"
            
            if cover_url:
                # Update database
                update_cursor = conn.cursor()
                update_cursor.execute(
                    "UPDATE tbl_books SET book_image = %s WHERE book_id = %s",
                    (cover_url, book_id)
                )
                update_cursor.close()
                
                print(f"  ✓ Updated from {source}")
                print(f"  URL: {cover_url[:80]}...")
                updated_count += 1
            else:
                print(f"  ✗ No cover found, keeping current/default")
                failed_count += 1
            
            # Be nice to APIs - add small delay
            time.sleep(0.3)
        
        # Set default for books with no image
        default_img = "https://images.unsplash.com/photo-1543002588-bfa74002ed7e?auto=format&fit=crop&w=500&q=60"
        cursor.execute(
            "UPDATE tbl_books SET book_image = %s WHERE book_image IS NULL OR book_image = ''",
            (default_img,)
        )
        
        conn.commit()
        
        print("\n" + "=" * 60)
        print(f"✓ Successfully updated {updated_count} book covers")
        print(f"✗ Could not find covers for {failed_count} books")
        print("=" * 60)
        
    except mysql.connector.Error as err:
        print(f"Database Error: {err}")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if 'conn' in locals() and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == "__main__":
    print("Fetching official book covers from Google Books and Open Library...")
    print("This may take a few minutes depending on the number of books.\n")
    populate_book_images_from_apis()
