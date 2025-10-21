from flask import Flask, render_template, request, redirect, flash, session, jsonify
import psycopg2
import os
import hashlib
from datetime import datetime, timedelta
import re
from functools import wraps  

def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            username = session.get("username")
            if not username:
                flash("Please log in first.", "error")
                return redirect("/login")
            if role and UserRepository.get_position(username) != role:
                flash("Access denied.", "error")
                return redirect("/dashboard")
            return f(username, *args, **kwargs)
        return wrapped
    return decorator

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "super-secret")

class Database:
    @staticmethod
    def get_connection():
        return psycopg2.connect(
            dbname=os.getenv("DB_NAME", "postgres"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            host=os.getenv("DB_HOST", "localhost"),
            port=os.getenv("DB_PORT", "5432")
        )

#USER REPOSITORY
class UserRepository:
    @staticmethod
    def init_table():
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            name VARCHAR(120) NOT NULL,
            age INT NOT NULL,
            gender VARCHAR(10) NOT NULL,
            address VARCHAR(255) NOT NULL,
            position VARCHAR(50) NOT NULL,
            password TEXT NOT NULL
        );
        """)
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def create_user(data):
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO users (name, age, gender, address, position, password)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            data["name"].strip(),
            int(data["age"]),
            data["gender"],
            data["address"].strip(),
            data["position"],
            data["password"]
        ))
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def get_password_by_name(name):
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT password FROM users WHERE name=%s", (name,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None

    @staticmethod
    def get_position(name):
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT position FROM users WHERE name=%s", (name,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        return row[0] if row else None

#SCHEDULE REPOSITORY
class ScheduleRepository:
    @staticmethod
    def init_table():
        """Creates the schedules table if it doesn't exist."""
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            id SERIAL PRIMARY KEY,
            created_by VARCHAR(120),
            collector_name VARCHAR(120),
            title VARCHAR(255) NOT NULL,
            start_date TIMESTAMP NOT NULL,
            end_date TIMESTAMP NOT NULL,
            status VARCHAR(50) DEFAULT 'Incomplete'
        );
        """)
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def add_event(created_by, collector_name, title, start_date, end_date, status="Incomplete"):
        """Adds a new schedule event with default status."""
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO schedules (created_by, collector_name, title, start_date, end_date, status)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (created_by, collector_name, title, start_date, end_date, status))
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def get_events():
        """Fetches all scheduled events."""
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, title, start_date, end_date FROM schedules ORDER BY start_date ASC")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [{"id": r[0], "title": r[1], "start": str(r[2]), "end": str(r[3])} for r in rows]

#REQUEST REPOSITORY
class RequestRepository:
    @staticmethod
    def init_table():
        """Initialize the requests table and ensure required columns exist."""
        conn = Database.get_connection()
        cur = conn.cursor()

        cur.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id SERIAL PRIMARY KEY,
            user_name VARCHAR(120) NOT NULL,
            house_available BOOLEAN NOT NULL DEFAULT FALSE,
            location VARCHAR(255),
            address VARCHAR(255) NOT NULL DEFAULT '',
            status VARCHAR(50) NOT NULL DEFAULT 'Pending'
        );
        """)

        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def add_request(user_name, house_available, location=None):
        """Add a collection request. Uses the user's address automatically."""
        conn = Database.get_connection()
        cur = conn.cursor()

        #Get the user's address
        cur.execute("SELECT address FROM users WHERE name=%s", (user_name,))
        row = cur.fetchone()
        address = row[0] if row else "Unknown"

        #Insert the request with default status 'Pending'
        cur.execute("""
            INSERT INTO requests (user_name, house_available, location, address, status)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_name, house_available, location, address, "Pending"))

        conn.commit()
        cur.close()
        conn.close()

#REPORT REPOSITORY
class ReportRepository:
    @staticmethod
    def init_table():
        """Creates the reports table if it doesn't exist."""
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id SERIAL PRIMARY KEY,
                user_name VARCHAR(120) NOT NULL,
                content TEXT NOT NULL,
                report_type VARCHAR(50),
                details TEXT NOT NULL DEFAULT '',
                report_time TIMESTAMP DEFAULT NOW()
            );
        """)
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def add_report(user_name, content, report_type=None, details=None):
        """Adds a new report safely, ensuring details is never NULL."""
        if details is None:
            details = content
        if report_type is None:
            report_type = "Other"

        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO reports (user_name, content, report_type, details)
            VALUES (%s, %s, %s, %s)
        """, (user_name, content, report_type, details))
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def get_reports():
        """Fetches all reports ordered by report_time descending."""
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, user_name, content, report_type, report_time
            FROM reports
            ORDER BY report_time DESC
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [
            {
                "id": r[0],
                "user_name": r[1],
                "content": r[2],
                "report_type": r[3],
                "time": str(r[4])
            }
            for r in rows
        ]

#GARBAGE COLLECTOR STATUS REPOSITORY
class GarbageStatusRepository:
    @staticmethod
    def init_table():
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS garbage_status (
            id SERIAL PRIMARY KEY,
            collector_name VARCHAR(120) NOT NULL,
            location VARCHAR(255) NOT NULL,
            status VARCHAR(50) NOT NULL,
            update_time TIMESTAMP DEFAULT NOW()
        );
        """)
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def add_status(collector_name, location, status):
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO garbage_status (collector_name, location, status)
            VALUES (%s, %s, %s)
        """, (collector_name, location, status))
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def update_status(status_id, status):
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            UPDATE garbage_status SET status=%s, update_time=NOW()
            WHERE id=%s
        """, (status, status_id))
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def get_statuses():
        conn = Database.get_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, collector_name, location, status, update_time
            FROM garbage_status
            ORDER BY update_time DESC
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [
            {"id": r[0], "collector_name": r[1], "location": r[2], "status": r[3], "time": str(r[4])}
            for r in rows
        ]

#VALIDATORS
import re

class ValidationStrategy:
    def validate(self, data):
        raise NotImplementedError

# ---------------- USER FORM VALIDATORS ----------------
class NameValidator(ValidationStrategy):
    def validate(self, data):
        name = data.get("name", "").strip()
        if not name:
            return "Please input name."
        if not re.match(r"^[A-Za-z\s]+$", name):
            return "Invalid input for name."

class AgeValidator(ValidationStrategy):
    def validate(self, data):
        age = data.get("age", "").strip()
        if not age:
            return "Please input age."
        if not age.isdigit():
            return "Age must be a whole number."

class GenderValidator(ValidationStrategy):
    def __init__(self, choices):
        self.choices = choices
    def validate(self, data):
        gender = data.get("gender")
        if not gender:
            return "Please select gender."
        if gender not in self.choices:
            return "Invalid gender selected."

class AddressValidator(ValidationStrategy):
    def validate(self, data):
        if not data.get("address", "").strip():
            return "Please input address."

class PositionValidator(ValidationStrategy):
    def __init__(self, choices):
        self.choices = choices
    def validate(self, data):
        pos = data.get("position")
        if not pos:
            return "Please choose a position."
        if pos not in self.choices:
            return "Invalid position selected."

class PasswordValidator(ValidationStrategy):
    def validate(self, data):
        pw = data.get("password", "")
        if not pw:
            return "Please input password."
        if len(pw) < 6:
            return "Password must be at least 6 characters long."

class FormValidator:
    def __init__(self, strategies):
        self.strategies = strategies
    def validate(self, data):
        return [err for s in self.strategies if (err := s.validate(data))]

#REQUEST VALIDATOR
class RequestValidator:
    def validate(self, data):
        ha = data.get("house_available")
        loc = data.get("location")
        if ha not in ["Yes", "No"]:
            return "Please select house availability."
        if ha == "Yes" and not loc:
            return "Please provide location if house is available."
        return None

#REPORT VALIDATOR
class ReportValidator:
    @staticmethod
    def validate(data):
        content = data.get("content", "").strip()
        if not content:
            return "Report cannot be empty."
        return None

#CONSTANTS
POSITIONS = ["Resident", "LGU", "Garbage Collector"]
GENDERS = ["Female", "Male"]

#HELPER FUNCTIONS
def hash_password(password):
    """Hashes a password using SHA-256."""
    return hashlib.sha256(password.encode()).hexdigest()

def login_user(username):
    """Stores username in session."""
    session["username"] = username

def logout_user():
    """Clears session data."""
    session.clear()

#LOGIN AND REGISTER
@app.route("/")
def home():
    return redirect("/login")

#REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.form
        validator = FormValidator([
            NameValidator(), AgeValidator(), GenderValidator(GENDERS),
            AddressValidator(), PositionValidator(POSITIONS), PasswordValidator()
        ])
        errors = validator.validate(data)
        if errors:
            for e in errors: 
                flash(e, "error")
            return redirect("/register")

        # Hash password
        hashed_pw = hash_password(data["password"])

        #POSITION NORM
        position = data["position"].strip()
        if position.lower() == "resident":
            position = "Resident"
        elif position.lower() == "lgu":
            position = "LGU"
        elif position.lower() == "garbage collector":
            position = "Garbage Collector"

        #CREATE USER
        UserRepository.create_user({**data, "position": position, "password": hashed_pw})

        # LOGS USER IN
        login_user(data["name"].strip())
        flash("User registered successfully!", "success")
        return redirect("/dashboard")

    return render_template("form.html", genders=GENDERS, positions=POSITIONS)

#LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pw = request.form.get("password", "")
        if not name or not pw:
            flash("Please provide both name and password.", "error")
            return redirect("/login")
        stored_hash = UserRepository.get_password_by_name(name)
        if stored_hash and hash_password(pw) == stored_hash:
            login_user(name)
            flash("Login successful!", "success")
            return redirect("/dashboard")
        else:
            flash("Invalid name or password.", "error")
            return redirect("/login")
    return render_template("login.html")

#LOGOUT
@app.route("/logout")
def logout():
    logout_user()
    flash("User logged out", "success")
    return redirect("/login")

#DASHBOARDS
from datetime import datetime, timedelta
@app.route("/dashboard")
@login_required()
def dashboard(username):
    position = UserRepository.get_position(username)
    today_event = None
    upcoming_event = None

    if position == "Resident":
        conn = Database.get_connection()
        cur = conn.cursor()

        now = datetime.now()

        # Today's event (still ongoing)
        cur.execute("""
            SELECT title, end_date
            FROM schedules
            WHERE start_date <= %s AND end_date >= %s
            ORDER BY start_date ASC LIMIT 1
        """, (now, now))
        row = cur.fetchone()
        if row:
            today_event = {"title": row[0], "end": row[1]}

        # Upcoming event (future)
        cur.execute("""
            SELECT title, start_date
            FROM schedules
            WHERE start_date > %s
            ORDER BY start_date ASC LIMIT 1
        """, (now,))
        upcoming = cur.fetchone()
        if upcoming:
            upcoming_event = {"title": upcoming[0], "start": upcoming[1]}

        cur.close()
        conn.close()

        return render_template(
            "dashboard_resident.html",
            username=username,
            today_event=today_event,
            upcoming_event=upcoming_event,
            now=now
        )

    elif position == "LGU":
        return render_template("dashboard_lgu.html", username=username)
    elif position == "Garbage Collector":
        return render_template("dashboard_gc.html", username=username)

    flash("Unknown user position.", "error")
    return redirect("/login")

@app.route("/request_collection", methods=["GET", "POST"])
@login_required("Resident")
def request_collection(username):
    if request.method == "POST":
        ha = request.form.get("house_available")
        loc = request.form.get("location", "").strip()
        validator = RequestValidator()
        err = validator.validate({"house_available": ha, "location": loc})
        if err:
            flash(err, "error")
            return redirect("/request_collection")

        RequestRepository.add_request(username, ha == "Yes", loc if loc else None)
        flash("Collection request submitted!", "success")
        return redirect("/dashboard")

    return render_template("request_collection.html")

#good luck html templates
from jinja2 import DictLoader
app.jinja_loader = DictLoader({
    "base.html": """
    <!doctype html>
    <html lang="en">
    <head>
      <meta charset="utf-8">
      <title>{% block title %}My App{% endblock %}</title>
      <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
      <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;600&display=swap" rel="stylesheet">
      <style>
        body { background: linear-gradient(135deg, #008080, #20c997); font-family: 'Poppins', sans-serif; color: #fff; min-height: 100vh; display: flex; justify-content: center; align-items: center; }
        .card { background: #ffffff; color: #212529; border-radius: 16px; box-shadow: 0 8px 20px rgba(0,0,0,0.2); padding: 2rem; width: 100%; max-width: 600px; text-align: center; }
        h1.title-banner { font-weight: 700; font-size: 1.8rem; margin-bottom: 1rem; color: #fff; text-align: center; }
        h2 { font-weight: 600; margin-bottom: 1.2rem; }
        .btn-primary, .btn-success { background: #20c997; border: none; font-weight: 600; border-radius: 12px; }
        .btn-primary:hover, .btn-success:hover { background: #17a589; box-shadow: 0 0 10px rgba(23,165,137,0.6); }
        .btn-danger { border-radius: 12px; }
        #calendar { max-width: 100%; margin: 0 auto; background: #fff; border-radius: 12px; padding: 1rem; color: #000; height: 600px; }
      </style>
      {% block head %}{% endblock %}
    </head>
    <body>
      <div class="container d-flex flex-column align-items-center">
        <h1 class="title-banner">Garbage Collection Manager</h1>
        <div class="card">
          <h2>{% block header %}{% endblock %}</h2>
          {% include "messages.html" %}
          {% block content %}{% endblock %}
        </div>
      </div>
    </body>
    </html>
    """,

    #MESSAGES
    "messages.html": """
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        <div class="mb-3">
          {% for category, msg in messages %}
            <div class="alert alert-{{ 'danger' if category == 'error' else category }} alert-dismissible fade show text-start">
              {{ msg }}<button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
          {% endfor %}
        </div>
      {% endif %}
    {% endwith %}
    """
})

app.jinja_loader.mapping.update({
    #LOGIN
    "login.html": """
    {% extends "base.html" %}
    {% block title %}Login{% endblock %}
    {% block header %}Login{% endblock %}
    {% block content %}
    <form method="POST">
      <div class="mb-3 text-start">
        <label class="form-label">Name</label>
        <input type="text" name="name" class="form-control">
      </div>
      <div class="mb-3 text-start">
        <label class="form-label">Password</label>
        <input type="password" name="password" class="form-control">
      </div>
      <div class="d-grid"><button type="submit" class="btn btn-primary">Login</button></div>
      <p class="mt-3">Don’t have an account? <a href="/register">Register here</a></p>
    </form>
    {% endblock %}
    """,

    #REGISTER
    "form.html": """
    {% extends "base.html" %}
    {% block title %}Register{% endblock %}
    {% block header %}Register{% endblock %}
    {% block content %}
    <form method="POST">
      <div class="mb-3 text-start">
        <label class="form-label">Name</label>
        <input type="text" name="name" class="form-control">
      </div>
      <div class="mb-3 text-start">
        <label class="form-label">Age</label>
        <input type="number" name="age" class="form-control">
      </div>
      <div class="mb-3 text-start">
        <label class="form-label d-block">Gender</label>
        {% for gender in genders %}
          <div class="form-check form-check-inline">
            <input class="form-check-input" type="radio" name="gender" value="{{ gender }}">
            <label class="form-check-label">{{ gender }}</label>
          </div>
        {% endfor %}
      </div>
      <div class="mb-3 text-start">
        <label class="form-label">Address</label>
        <input type="text" name="address" class="form-control">
      </div>
      <div class="mb-3 text-start">
        <label class="form-label">Position</label>
        <select name="position" class="form-select">
          {% for pos in positions %}
            <option value="{{ pos }}">{{ pos }}</option>
          {% endfor %}
        </select>
      </div>
      <div class="mb-3 text-start">
        <label class="form-label">Password</label>
        <input type="password" name="password" class="form-control">
      </div>
      <div class="d-grid"><button type="submit" class="btn btn-primary">Register</button></div>
      <p class="mt-3">Already registered? <a href="/login">Login here</a></p>
    </form>
    {% endblock %}
    """
})

app.jinja_loader.mapping.update({
    #RESIDENT DASHBOARD
    "dashboard_resident.html": """
    {% extends "base.html" %}
    {% block title %}Resident Dashboard{% endblock %}
    {% block header %}Welcome, {{ username }}{% endblock %}
    {% block content %}
    <div class="d-grid gap-3">
      <a href="/request_collection" class="btn btn-lg btn-success">Request Collection</a>
      <a href="/report" class="btn btn-lg btn-success">Report</a>
      <a href="/logout" class="btn btn-lg btn-danger">Logout</a>
    </div>

    {% if today_event and today_event.end > now %}
    <script>
        alert("Reminder: Today is scheduled for collection: {{ today_event.title }}");
    </script>
    {% endif %}

    {% if upcoming_event %}
    <script>
        alert("Upcoming collection soon: {{ upcoming_event.title }}");
    </script>
    {% endif %}
    {% endblock %}
    
    """,

    #LGU DASHBOARD
    "dashboard_lgu.html": """
    {% extends "base.html" %}
    {% block title %}LGU Dashboard{% endblock %}
    {% block header %}Welcome, {{ username }}{% endblock %}
    {% block content %}
    <div class="d-grid gap-3">
      <a href="/schedule" class="btn btn-lg btn-success">Manage Schedule</a>
      <a href="/collection_data" class="btn btn-lg btn-success">Collection Data</a>
      <a href="/report" class="btn btn-lg btn-success">Reports</a>
      <a href="/logout" class="btn btn-lg btn-danger">Logout</a>
    </div>
    {% endblock %}
    """,

    #GARBAGE COLLECTOR DASHBOARD
    "dashboard_gc.html": """
    {% extends "base.html" %}
    {% block title %}Garbage Collector Dashboard{% endblock %}
    {% block header %}Welcome, {{ username }}{% endblock %}
    {% block content %}
    <div class="d-grid gap-3">
      <a href="/scheduled_routes" class="btn btn-lg btn-success">Scheduled Routes</a>
      <a href="/update_status" class="btn btn-lg btn-success">Update Status</a>
      <a href="/logout" class="btn btn-lg btn-danger">Logout</a>
    </div>
    {% endblock %}
    """
})

app.jinja_loader.mapping.update({
    "report.html": """
{% extends "base.html" %}
{% block title %}Report{% endblock %}
{% block header %}Reports{% endblock %}
{% block content %}

{% if position != "LGU" %}
<!-- Only non-LGU users can submit -->
<div class="card mb-3 p-3">
  <h5 class="mb-3 text-start">Submit a Report</h5>
  <form method="POST">
    <div class="mb-3 text-start">
      <label class="form-label">Report Type</label>
      <select name="report_type" class="form-select">
        <option value="">Select Type</option>
        <option value="Missed Pickup">Missed Pickup</option>
        <option value="Broken Bin">Broken Bin</option>
        <option value="Other">Other</option>
      </select>
    </div>
    <div class="mb-3 text-start">
      <label class="form-label">Report</label>
      <textarea name="content" class="form-control" rows="4" placeholder="Enter your report"></textarea>
    </div>
    <div class="d-grid gap-2">
      <button type="submit" class="btn btn-success">Submit</button>
    </div>
  </form>
</div>
{% endif %}

{% if position == "LGU" %}
  <h5 class="mb-3 text-start">Submitted Reports</h5>
  {% if reports %}
    <div class="row g-3">
      {% for r in reports %}
        <div class="col-md-6">
          <div class="card p-3 h-100 shadow-sm">
            <div class="fw-bold">{{ r.user_name }} <small class="text-muted">({{ r.report_type }})</small></div>
            <small class="text-muted mb-2 d-block">{{ r.time }}</small>
            <p class="mb-0">{{ r.content }}</p>
          </div>
        </div>
      {% endfor %}
    </div>
  {% else %}
    <div class="alert alert-info text-center">No reports submitted yet.</div>
  {% endif %}
{% endif %}

<div class="d-grid gap-2 mt-3">
  <a href="/dashboard" class="btn btn-secondary">Back</a>
</div>
{% endblock %}
"""
})

app.jinja_loader.mapping.update({
    "request_collection.html": """
{% extends "base.html" %}
{% block title %}Request Collection{% endblock %}
{% block header %}Request Garbage Collection{% endblock %}
{% block content %}
<form method="POST">
  <div class="mb-3 text-start">
    <label class="form-label d-block">Is your house available for pickup?</label>
    <div class="form-check form-check-inline">
      <input class="form-check-input" type="radio" name="house_available" value="Yes">
      <label class="form-check-label">Yes</label>
    </div>
    <div class="form-check form-check-inline">
      <input class="form-check-input" type="radio" name="house_available" value="No">
      <label class="form-check-label">No</label>
    </div>
  </div>
  <div class="mb-3 text-start">
    <label class="form-label">Location (if available)</label>
    <input type="text" name="location" class="form-control" placeholder="Enter pickup location">
  </div>
  <div class="d-grid gap-2">
    <button type="submit" class="btn btn-success">Submit Request</button>
    <a href="/dashboard" class="btn btn-secondary">Back</a>
  </div>
</form>
{% endblock %}
""",

    "schedule.html": """
{% extends "base.html" %}
{% block title %}Collection Schedule{% endblock %}
{% block header %}
<div class="d-flex justify-content-between align-items-center">
  <span>Collection Schedule</span>
  <a href="/dashboard" class="btn btn-secondary btn-sm">Back</a>
</div>
{% endblock %}

{% block content %}

{% if position == "LGU" %}
<div class="mb-3">
  <h5>Add New Event</h5>
  <form method="POST" class="row g-2">
    <div class="col-md-4">
      <input type="text" name="title" class="form-control" placeholder="Event Title" required>
    </div>
    <div class="col-md-3">
      <label class="form-label small">Start</label>
      <input type="datetime-local" name="start_date" class="form-control" required>
    </div>
    <div class="col-md-3">
      <label class="form-label small">End</label>
      <input type="datetime-local" name="end_date" class="form-control" required>
    </div>
    <div class="col-md-2 d-grid">
      <button type="submit" class="btn btn-success">Add Event</button>
    </div>
  </form>
</div>

{% if schedules %}
<div class="card mt-4 p-3">
  <h5 class="mb-3">Existing Events</h5>
  <table class="table table-striped table-bordered text-dark">
    <thead>
      <tr>
        <th>Title</th>
        <th>Start</th>
        <th>End</th>
      </tr>
    </thead>
    <tbody>
      {% for e in schedules %}
      <tr>
        <td>{{ e.title }}</td>
        <td>{{ e.start }}</td>
        <td>{{ e.end }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
{% else %}
<p>No events scheduled yet.</p>
{% endif %}
{% endif %}

{% endblock %}
"""
})

#COLLECTION DATA (LGU)
app.jinja_loader.mapping.update({
    "collection_data.html": """
    {% extends "base.html" %}
{% block title %}Collection Data{% endblock %}
{% block header %}Garbage Collection Requests & Status{% endblock %}
{% block content %}

<div class="card p-3 mb-4">
  <h5 class="mb-3 text-start">Collection Requests</h5>
  {% if requests %}
    <ul class="list-group list-group-flush text-start">
      {% for r in requests %}
        <li class="list-group-item">
          <strong>{{ r.user_name }}</strong> - House Available: {{ 'Yes' if r.house_available else 'No' }}
          {% if r.location %}- Location: {{ r.location }}{% endif %}
        </li>
      {% endfor %}
    </ul>
  {% else %}
    <div class="text-center text-muted">
      <em>No collection requests yet.</em>
    </div>
  {% endif %}
</div>

{% if statuses %}
<div class="card p-3">
  <h5 class="mb-3 text-start">Garbage Collector Status Updates</h5>
  <table class="table table-striped table-bordered text-dark">
    <thead>
      <tr>
        <th>Collector</th>
        <th>Task/Location</th>
        <th>Status</th>
        <th>Last Updated</th>
      </tr>
    </thead>
    <tbody>
      {% for s in statuses %}
      <tr>
        <td>{{ s.collector_name }}</td>
        <td>{{ s.location }}</td>
        <td>{{ s.status }}</td>
        <td>{{ s.time }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
{% endif %}
<a href="/dashboard" class="btn btn-secondary mt-3">Back</a>
{% endblock %}
    """
})

#SCHEDULED ROUTES (Garbage Collector)
app.jinja_loader.mapping.update({
    "scheduled_routes.html": """
    {% extends "base.html" %}
    {% block title %}Scheduled Routes{% endblock %}
    {% block header %}Your Scheduled Routes{% endblock %}
    {% block content %}
    {% if schedules %}
      <ul class="list-group text-start">
        {% for s in schedules %}
          <li class="list-group-item">
            <strong>{{ s.title }}</strong>: {{ s.start }} - {{ s.end }}
          </li>
        {% endfor %}
      </ul>
    {% else %}
      <p>No scheduled routes assigned.</p>
    {% endif %}
    <a href="/dashboard" class="btn btn-secondary mt-3">Back</a>
    {% endblock %}
    """
})

app.jinja_loader.mapping.update({
    "gc_status.html": """
    {% extends "base.html" %}
    {% block title %}Garbage Collector Status{% endblock %}
    {% block header %}Garbage Collector Status Updates{% endblock %}
    {% block content %}
    {% if statuses %}
    <table class="table table-striped table-bordered text-dark">
      <thead>
        <tr>
          <th>Collector</th>
          <th>Task/Location</th>
          <th>Status</th>
          <th>Last Updated</th>
        </tr>
      </thead>
      <tbody>
        {% for s in statuses %}
        <tr>
          <td>{{ s.collector_name }}</td>
          <td>{{ s.location }}</td>
          <td>{{ s.status }}</td>
          <td>{{ s.time }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    {% else %}
    <p>No updates yet.</p>
    {% endif %}
    <a href="/dashboard" class="btn btn-secondary mt-3">Back</a>
    {% endblock %}
    """
})

#UPDATE STATUS (Garbage Collector)
app.jinja_loader.mapping.update({
    "update_status.html": """
    {% extends "base.html" %}
    {% block title %}Update Status{% endblock %}
    {% block header %}Update Collection Status{% endblock %}
    {% block content %}
    {% if schedules %}
  <form method="POST">
    <ul class="list-group text-start mb-3">
      {% for s in schedules %}
      <li class="list-group-item d-flex justify-content-between align-items-center">
        <span>{{ s.title }}: {{ s.start }} - {{ s.end }}</span>
        <select name="status_{{ s.id }}" class="form-select w-auto">
          <option value="Incomplete" {% if s.status=='Incomplete' %}selected{% endif %}>Incomplete</option>
          <option value="Ongoing" {% if s.status=='Ongoing' %}selected{% endif %}>Ongoing</option>
          <option value="Finished" {% if s.status=='Finished' %}selected{% endif %}>Finished</option>
        </select>
      </li>
      {% endfor %}
    </ul>
    <div class="d-grid gap-2">
      <button type="submit" class="btn btn-success">Update Status</button>
      <a href="/dashboard" class="btn btn-secondary">Back</a>
    </div>
  </form>
{% else %}
  <p>No routes available to update.</p>
  <a href="/dashboard" class="btn btn-secondary mt-3">Back</a>
{% endif %}
    {% endblock %}
    """
})

#LGU ROUTES
#MANAGE SCHEDULE
@app.route("/schedule", methods=["GET", "POST"])
@login_required("LGU")
def schedule(username):
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        start = request.form.get("start_date")
        end = request.form.get("end_date")

        if not title or not start or not end:
            flash("All fields are required.", "error")
        else:
            start = start.replace("T", " ") + ":00"
            end = end.replace("T", " ") + ":00"
            ScheduleRepository.add_event(created_by=username, collector_name=None, title=title, start_date=start, end_date=end)
            flash("Event added successfully!", "success")

        return redirect("/schedule")

    conn = Database.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, title, start_date, end_date FROM schedules ORDER BY start_date ASC")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    schedules = [{"id": r[0], "title": r[1], "start": r[2].strftime("%Y-%m-%d %H:%M"), "end": r[3].strftime("%Y-%m-%d %H:%M")} for r in rows]
    return render_template("schedule.html", schedules=schedules, position="LGU")

#COLLECTION DATA
@app.route("/collection_data")
@login_required("LGU")
def collection_data(username):
    conn = Database.get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id, user_name, house_available, location FROM requests ORDER BY id DESC")
    requests_rows = cur.fetchall()
    requests = [{"id": r[0], "user_name": r[1], "house_available": r[2], "location": r[3]} for r in requests_rows]

    cur.execute("SELECT id, collector_name, location, status, update_time FROM garbage_status ORDER BY update_time DESC")
    statuses_rows = cur.fetchall()
    statuses = [{"id": r[0], "collector_name": r[1], "location": r[2], "status": r[3], "time": r[4].strftime("%Y-%m-%d %H:%M")} for r in statuses_rows]

    cur.close()
    conn.close()
    return render_template("collection_data.html", requests=requests, statuses=statuses)

#REPORTS
@app.route("/report", methods=["GET", "POST"])
@login_required()
def report(username):
    position = UserRepository.get_position(username)
    # Submission by non-LGU users
    if request.method == "POST" and position != "LGU":
        report_type = request.form.get("report_type", "").strip() or "Other"
        content = request.form.get("content", "").strip()
        if not content:
            flash("Report cannot be empty.", "error")
            return redirect("/report")
        ReportRepository.add_report(username, content, report_type)
        flash("Report submitted!", "success")
        return redirect("/report")
    # LGU view
    reports = []
    if position == "LGU":
        conn = Database.get_connection()
        cur = conn.cursor()
        # Fetch all reports submitted by non-LGU users
        cur.execute("""
            SELECT r.id, r.user_name, r.content, r.report_type, r.details, r.report_time
            FROM reports r
            JOIN users u ON r.user_name = u.name
            WHERE u.position != 'LGU'
            ORDER BY r.report_time DESC
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()

        reports = [
            {
                "id": r[0],
                "user_name": r[1],
                "content": r[2],
                "report_type": r[3],
                "details": r[4],
                "time": str(r[5])
            } for r in rows
        ]

    return render_template("report.html", reports=reports, position=position)

#SCHEDULED ROUTES (Garbage Collector)
@app.route("/scheduled_routes")
@login_required("Garbage Collector")
def scheduled_routes(username):
    conn = Database.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, title, start_date, end_date FROM schedules ORDER BY start_date ASC")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    schedules = [{"id": r[0], "title": r[1], "start": str(r[2]), "end": str(r[3])} for r in rows]
    return render_template("scheduled_routes.html", schedules=schedules)

#UPDATE STATUS (Garbage Collector)
@app.route("/update_status", methods=["GET", "POST"])
@login_required("Garbage Collector")
def update_status(username):
    conn = Database.get_connection()
    cur = conn.cursor()

    if request.method == "POST":
        for key, value in request.form.items():
            if key.startswith("status_"):
                event_id = int(key.split("_")[1])

                # Update schedule with status and assign collector if not set
                cur.execute("""
                    UPDATE schedules
                    SET status=%s, collector_name = COALESCE(collector_name, %s)
                    WHERE id=%s
                """, (value, username, event_id))

                # Get the schedule title to store in garbage_status
                cur.execute("SELECT title FROM schedules WHERE id=%s", (event_id,))
                schedule_title = cur.fetchone()[0]

                # Check if a status record exists for this collector & schedule
                cur.execute("""
                    SELECT id FROM garbage_status
                    WHERE collector_name=%s AND location=%s
                """, (username, schedule_title))
                row = cur.fetchone()
                if row:
                    cur.execute("""
                        UPDATE garbage_status
                        SET status=%s, update_time=NOW()
                        WHERE id=%s
                    """, (value, row[0]))
                else:
                    GarbageStatusRepository.add_status(
                        collector_name=username,
                        location=schedule_title,
                        status=value
                    )

        conn.commit()
        flash("Statuses updated successfully!", "success")
        return redirect("/update_status")

    # Fetch schedules assigned to this collector or unassigned
    cur.execute("""
        SELECT id, title, start_date, end_date, status
        FROM schedules
        WHERE collector_name IS NULL OR collector_name=%s
        ORDER BY start_date ASC
    """, (username,))
    rows = cur.fetchall()
    conn.close()

    schedules = [
        {
            "id": r[0],
            "title": r[1],
            "start": r[2].strftime("%Y-%m-%d %H:%M"),
            "end": r[3].strftime("%Y-%m-%d %H:%M"),
            "status": r[4]
        } for r in rows
    ]
    return render_template("update_status.html", schedules=schedules)

#check events
@app.route("/events")
def events():
    conn = Database.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, title, start_date, end_date FROM schedules ORDER BY start_date ASC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    
    events = [
        {"id": r[0], "title": r[1], "start": r[2].isoformat(), "end": r[3].isoformat()}
        for r in rows
    ]
    return jsonify(events)

@app.route("/add_event", methods=["POST"])
@login_required("LGU")
def add_event(username):
    data = request.get_json()
    title = data.get("title")
    start = data.get("start")
    end = data.get("end")
    ScheduleRepository.add_event(created_by=username, collector_name=None, title=title, start_date=start, end_date=end)
    return "Event added", 200

@app.route("/delete_event/<int:event_id>", methods=["DELETE"])
@login_required("LGU")
def delete_event(event_id, username):
    conn = Database.get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM schedules WHERE id=%s", (event_id,))
    conn.commit()
    cur.close()
    conn.close()
    return "Deleted", 200

#to make sure if there are any missing tables
def ensure_table_columns(table_name, columns):
    conn = Database.get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name=%s;
    """, (table_name,))
    existing_columns = [row[0] for row in cur.fetchall()]
    for col_name, col_def in columns.items():
        if col_name not in existing_columns:
            cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};")
            print(f"Added column '{col_name}' to table '{table_name}'.")
    conn.commit()
    cur.close()
    conn.close()

#run code
if __name__ == "__main__":
  
    UserRepository.init_table()
    ScheduleRepository.init_table()
    RequestRepository.init_table()
    ReportRepository.init_table()
    GarbageStatusRepository.init_table()

    ensure_table_columns("schedules", {
        "collector_name": "VARCHAR(120)",
        "status": "VARCHAR(50) DEFAULT 'Incomplete'"
    })

    ensure_table_columns("requests", {
        "location": "VARCHAR(255)",
        "house_available": "BOOLEAN NOT NULL DEFAULT FALSE"
    })

    ensure_table_columns("reports", {
        "content": "TEXT NOT NULL DEFAULT ''",
        "report_time": "TIMESTAMP DEFAULT NOW()"
    })

    ensure_table_columns("garbage_status", {
        "collector_name": "VARCHAR(120) NOT NULL",
        "location": "VARCHAR(255) NOT NULL",
        "status": "VARCHAR(50) NOT NULL",
        "update_time": "TIMESTAMP DEFAULT NOW()"
    })

    print("All tables and columns ensured. Starting app...")

    app.run(debug=True)