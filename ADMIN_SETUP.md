# Admin Panel Setup

## First-time admin login

1. Ensure the `login` table has an admin user. If not, create one (e.g. in MySQL Workbench or via Register with role `admin` from an API client):

   - **Option A – SQL (set your own password hash):**  
     Use Python to hash a password, then insert:
     ```python
     from werkzeug.security import generate_password_hash
     print(generate_password_hash("YourAdminPassword"))
     ```
     Then in MySQL:
     ```sql
     INSERT INTO login (name, email, password, role, active)
     VALUES ('Admin', 'admin@rajagiricollege.edu.in', '<paste_hash_here>', 'admin', 1);
     ```

   - **Option B – Register API:**  
     If your app allows registering with `role: "admin"`, send a POST to `/register` with `name`, `email`, `password`, and `role: "admin"`.

2. Open the app, go to **Login**, and sign in with the admin email and password. You will be redirected to **Admin** (`/admin`).

3. Only users with `role = 'admin'` can access `/admin`. Students and staff are redirected to the normal dashboard if they try to open `/admin`.

## Admin features

- **Dashboard** – Total books, students, staff, books issued, total fine collected  
- **View All Users** – List students and staff; activate/deactivate accounts  
- **Add Staff** – Create staff login (role = staff) and staff record  
- **Categories** – Add categories (e.g. Computer Science, Management, Law)  
- **Subjects** – Add/edit/delete subjects with call number, shelf row, shelf column  
- **Books** – Add book, update quantity, remove book  
- **Issue / Return** – View issued books, mark returned, record fine  
- **Vendors** – Add vendor  
- **Purchases** – Record book purchases (invoice, vendor, date, quantity)  
- **Library Policy** – Borrow limit, fine per day (₹), loan period (days)
