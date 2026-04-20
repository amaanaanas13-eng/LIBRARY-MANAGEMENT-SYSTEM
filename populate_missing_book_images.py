import mysql.connector
import time
import requests
from urllib.parse import quote


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "lmsproject5566",
    "database": "lms_db",
}


DEFAULT_IMG = "https://images.unsplash.com/photo-1543002588-bfa74002ed7e?auto=format&fit=crop&w=500&q=60"


def get_google_books_cover(title, author, isbn=None):
    """
    Fetch book cover from Google Books API.
    Returns the thumbnail URL if found, None otherwise.
    """
    try:
        if isbn and str(isbn).strip():
            clean_isbn = str(isbn).strip().replace("-", "")
            url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{clean_isbn}"
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                data = response.json()
                if data.get("totalItems", 0) > 0:
                    items = data.get("items", [])
                    if items and "volumeInfo" in items[0]:
                        image_links = items[0]["volumeInfo"].get("imageLinks", {}) or {}
                        cover_url = (
                            image_links.get("large")
                            or image_links.get("medium")
                            or image_links.get("thumbnail")
                            or image_links.get("smallThumbnail")
                        )
                        if cover_url:
                            cover_url = cover_url.replace("http:", "https:")
                            cover_url = cover_url.replace("&edge=curl", "")
                            return cover_url

        # Fallback to title/author search
        query = f"{title} {author}".strip()
        url = f"https://www.googleapis.com/books/v1/volumes?q={quote(query)}"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data.get("totalItems", 0) > 0:
                items = data.get("items", [])
                if items and "volumeInfo" in items[0]:
                    image_links = items[0]["volumeInfo"].get("imageLinks", {}) or {}
                    cover_url = (
                        image_links.get("large")
                        or image_links.get("medium")
                        or image_links.get("thumbnail")
                        or image_links.get("smallThumbnail")
                    )
                    if cover_url:
                        cover_url = cover_url.replace("http:", "https:")
                        cover_url = cover_url.replace("&edge=curl", "")
                        return cover_url
    except Exception:
        return None

    return None


def get_openlibrary_cover(title, author, isbn=None):
    """
    Fetch book cover from Open Library API.
    Returns the cover URL if found, None otherwise.
    """
    try:
        if isbn and str(isbn).strip():
            clean_isbn = str(isbn).strip().replace("-", "")
            cover_url = f"https://covers.openlibrary.org/b/isbn/{clean_isbn}-L.jpg"
            # Some missing-covers return tiny 1x1 images; we check size.
            response = requests.head(cover_url, timeout=10)
            if response.status_code == 200:
                content_length = int(response.headers.get("content-length", 0) or 0)
                if content_length > 1000:
                    return cover_url

        search_url = (
            f"https://openlibrary.org/search.json?title={quote(title)}&author={quote(author)}&limit=1"
        )
        response = requests.get(search_url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            docs = data.get("docs", []) or []
            if docs:
                cover_id = docs[0].get("cover_i")
                if cover_id:
                    return f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
                isbn_list = docs[0].get("isbn", []) or []
                if isbn_list:
                    return f"https://covers.openlibrary.org/b/isbn/{isbn_list[0]}-L.jpg"
    except Exception:
        return None

    return None


def main() -> None:
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT book_id, title, author, isbn
            FROM tbl_books
            WHERE book_image IS NULL OR book_image = ''
            """
        )
        books = cur.fetchall() or []

        print("Missing books to update:", len(books))
        updated = 0

        for idx, book in enumerate(books, start=1):
            book_id = book["book_id"]
            title = book.get("title") or ""
            author = book.get("author") or ""
            isbn = book.get("isbn") or ""
            print(f"[{idx}/{len(books)}] Updating book_id={book_id}: {title}")

            cover_url = get_google_books_cover(title, author, isbn=isbn)
            if not cover_url:
                cover_url = get_openlibrary_cover(title, author, isbn=isbn)

            if not cover_url:
                cover_url = DEFAULT_IMG

            cur.execute(
                "UPDATE tbl_books SET book_image = %s WHERE book_id = %s",
                (cover_url, book_id),
            )
            updated += 1

            time.sleep(0.2)

        conn.commit()
        print("Updated books:", updated)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

