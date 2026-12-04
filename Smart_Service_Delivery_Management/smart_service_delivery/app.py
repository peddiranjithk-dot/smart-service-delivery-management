"""
Smart Service Delivery Management
---------------------------------
A simple Flask + SQLite web app where:
  * Customers register, log in and raise service requests
  * Admin assigns requests to staff members
  * Staff update status (Assigned -> In Progress -> Completed)
  * Customers track progress and leave feedback (rating) when completed

Run:  python app.py   ->  http://127.0.0.1:5000
Default admin: admin / admin123
"""
import os
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "service.db")

app = Flask(__name__)
app.secret_key = "change-this-secret-key-in-production"

STATUSES = ["Pending", "Assigned", "In Progress", "Completed"]
CATEGORIES = ["Plumbing", "Electrical", "Cleaning", "IT Support",
              "Appliance Repair", "Other"]
PRIORITIES = ["Low", "Medium", "High"]


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','staff','customer')),
            phone TEXT
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            staff_id INTEGER,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Medium',
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            rating INTEGER,
            feedback TEXT,
            FOREIGN KEY(customer_id) REFERENCES users(id),
            FOREIGN KEY(staff_id) REFERENCES users(id)
        );
        """
    )
    # default admin
    if not db.execute("SELECT 1 FROM users WHERE username='admin'").fetchone():
        db.execute(
            "INSERT INTO users(name,username,password,role) VALUES(?,?,?,?)",
            ("Administrator", "admin", generate_password_hash("admin123"),
             "admin"),
        )
    db.commit()
    db.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------ auth helpers
def login_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if roles and session.get("role") not in roles:
                flash("You are not allowed to view that page.", "danger")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


# ------------------------------------------------------------------ routes
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        phone = request.form.get("phone", "").strip()
        if not (name and username and password):
            flash("Name, username and password are required.", "danger")
            return render_template("register.html")
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE username=?",
                      (username,)).fetchone():
            flash("Username already taken.", "danger")
            return render_template("register.html")
        db.execute(
            "INSERT INTO users(name,username,password,role,phone) "
            "VALUES(?,?,?,?,?)",
            (name, username, generate_password_hash(password), "customer",
             phone),
        )
        db.commit()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        user = get_db().execute("SELECT * FROM users WHERE username=?",
                                (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Welcome, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required()
def dashboard():
    db = get_db()
    role, uid = session["role"], session["user_id"]
    if role == "admin":
        stats = {s: db.execute("SELECT COUNT(*) FROM requests WHERE status=?",
                               (s,)).fetchone()[0] for s in STATUSES}
        stats["Total"] = sum(stats.values())
        avg = db.execute(
            "SELECT ROUND(AVG(rating),1) FROM requests "
            "WHERE rating IS NOT NULL").fetchone()[0]
        rows = db.execute(
            "SELECT r.*, c.name AS customer, s.name AS staff FROM requests r "
            "JOIN users c ON c.id=r.customer_id "
            "LEFT JOIN users s ON s.id=r.staff_id "
            "ORDER BY r.id DESC LIMIT 10").fetchall()
        return render_template("admin_dashboard.html", stats=stats,
                               avg=avg, rows=rows)
    if role == "staff":
        rows = db.execute(
            "SELECT r.*, c.name AS customer, c.phone AS phone FROM requests r "
            "JOIN users c ON c.id=r.customer_id "
            "WHERE r.staff_id=? ORDER BY "
            "CASE r.status WHEN 'Completed' THEN 1 ELSE 0 END, r.id DESC",
            (uid,)).fetchall()
        return render_template("staff_dashboard.html", rows=rows,
                               statuses=STATUSES[1:])
    rows = db.execute(
        "SELECT r.*, s.name AS staff FROM requests r "
        "LEFT JOIN users s ON s.id=r.staff_id "
        "WHERE r.customer_id=? ORDER BY r.id DESC", (uid,)).fetchall()
    return render_template("customer_dashboard.html", rows=rows)


# ---- customer
@app.route("/request/new", methods=["GET", "POST"])
@login_required("customer")
def new_request():
    if request.method == "POST":
        title = request.form["title"].strip()
        desc = request.form["description"].strip()
        if not (title and desc):
            flash("Title and description are required.", "danger")
            return render_template("new_request.html",
                                   categories=CATEGORIES,
                                   priorities=PRIORITIES)
        db = get_db()
        db.execute(
            "INSERT INTO requests(customer_id,title,category,description,"
            "priority,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (session["user_id"], title, request.form["category"], desc,
             request.form["priority"], "Pending", now(), now()))
        db.commit()
        flash("Service request submitted.", "success")
        return redirect(url_for("dashboard"))
    return render_template("new_request.html", categories=CATEGORIES,
                           priorities=PRIORITIES)


@app.route("/request/<int:rid>/feedback", methods=["POST"])
@login_required("customer")
def feedback(rid):
    db = get_db()
    req = db.execute("SELECT * FROM requests WHERE id=? AND customer_id=?",
                     (rid, session["user_id"])).fetchone()
    if not req or req["status"] != "Completed":
        flash("Feedback is only possible for your completed requests.",
              "danger")
        return redirect(url_for("dashboard"))
    rating = int(request.form.get("rating", 5))
    rating = min(max(rating, 1), 5)
    db.execute("UPDATE requests SET rating=?, feedback=?, updated_at=? "
               "WHERE id=?",
               (rating, request.form.get("feedback", "").strip(), now(), rid))
    db.commit()
    flash("Thank you for your feedback!", "success")
    return redirect(url_for("dashboard"))


# ---- admin
@app.route("/admin/requests")
@login_required("admin")
def all_requests():
    db = get_db()
    status = request.args.get("status", "")
    sql = ("SELECT r.*, c.name AS customer, s.name AS staff FROM requests r "
           "JOIN users c ON c.id=r.customer_id "
           "LEFT JOIN users s ON s.id=r.staff_id ")
    params = ()
    if status in STATUSES:
        sql += "WHERE r.status=? "
        params = (status,)
    rows = db.execute(sql + "ORDER BY r.id DESC", params).fetchall()
    staff = db.execute("SELECT id,name FROM users WHERE role='staff' "
                       "ORDER BY name").fetchall()
    return render_template("all_requests.html", rows=rows, staff=staff,
                           statuses=STATUSES, current=status)


@app.route("/admin/request/<int:rid>/assign", methods=["POST"])
@login_required("admin")
def assign(rid):
    staff_id = request.form.get("staff_id")
    if not staff_id:
        flash("Select a staff member.", "danger")
        return redirect(url_for("all_requests"))
    db = get_db()
    db.execute("UPDATE requests SET staff_id=?, status='Assigned', "
               "updated_at=? WHERE id=?", (staff_id, now(), rid))
    db.commit()
    flash(f"Request #{rid} assigned.", "success")
    return redirect(url_for("all_requests"))


@app.route("/admin/staff", methods=["GET", "POST"])
@login_required("admin")
def manage_staff():
    db = get_db()
    if request.method == "POST":
        name = request.form["name"].strip()
        username = request.form["username"].strip().lower()
        password = request.form["password"]
        phone = request.form.get("phone", "").strip()
        if not (name and username and password):
            flash("All fields except phone are required.", "danger")
        elif db.execute("SELECT 1 FROM users WHERE username=?",
                        (username,)).fetchone():
            flash("Username already exists.", "danger")
        else:
            db.execute(
                "INSERT INTO users(name,username,password,role,phone) "
                "VALUES(?,?,?,?,?)",
                (name, username, generate_password_hash(password), "staff",
                 phone))
            db.commit()
            flash("Staff member added.", "success")
        return redirect(url_for("manage_staff"))
    staff = db.execute(
        "SELECT u.*, (SELECT COUNT(*) FROM requests r WHERE r.staff_id=u.id "
        "AND r.status!='Completed') AS open_jobs FROM users u "
        "WHERE role='staff' ORDER BY name").fetchall()
    return render_template("manage_staff.html", staff=staff)


# ---- staff
@app.route("/staff/request/<int:rid>/status", methods=["POST"])
@login_required("staff")
def update_status(rid):
    status = request.form.get("status")
    if status not in STATUSES[1:]:
        flash("Invalid status.", "danger")
        return redirect(url_for("dashboard"))
    db = get_db()
    cur = db.execute("UPDATE requests SET status=?, updated_at=? "
                     "WHERE id=? AND staff_id=?",
                     (status, now(), rid, session["user_id"]))
    db.commit()
    if cur.rowcount:
        flash(f"Request #{rid} marked {status}.", "success")
    else:
        flash("Request not found.", "danger")
    return redirect(url_for("dashboard"))


init_db()

if __name__ == "__main__":
    app.run(debug=True)
