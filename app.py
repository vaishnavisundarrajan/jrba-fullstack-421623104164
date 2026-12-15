# app.py - Aadukalam Sports Arena: Flask API, login and booking page server
# AI-assisted (Claude), checked by me - routes, validation and error handlers
import os
import re
import sqlite3
from datetime import date
from functools import wraps

from flask import Flask, jsonify, request, session, g
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import pricing

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---- settings from environment variables (Task 3) ----
APP_ENV = os.environ.get("APP_ENV", "development")
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "arena.db")

if APP_ENV == "production" and SECRET_KEY in ("", "dev-only-secret"):
    raise RuntimeError("SECRET_KEY must be set in production")

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["SECRET_KEY"] = SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
if APP_ENV == "production":
    app.config["SESSION_COOKIE_SECURE"] = True

# Test accounts only - these passwords are public on purpose.
SEED_PASSWORDS = {
    "nandhini@aadukalam.in": "Staff@2026",  # staff
    "arun@example.com": "Arun@2026",
    "divya@example.com": "Divya@2026",
    "farhan@example.com": "Farhan@2026",
}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- database
def get_db():
    db = sqlite3.connect(DATABASE_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db():
    """Rebuild the tables from schema.sql + seed.sql and set real password hashes."""
    db = get_db()
    try:
        with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())
        with open(os.path.join(BASE_DIR, "seed.sql"), encoding="utf-8") as f:
            db.executescript(f.read())
        for email, password in SEED_PASSWORDS.items():
            db.execute(
                "UPDATE users SET password_hash = ? WHERE email = ?",
                (generate_password_hash(password), email),
            )
        db.commit()
    finally:
        db.close()


# The live host (gunicorn) never runs __main__, so build the database on import.
if not os.path.exists(DATABASE_PATH):
    init_db()


def query_all(sql, params=()):
    db = get_db()
    try:
        return [dict(r) for r in db.execute(sql, params).fetchall()]
    finally:
        db.close()


def query_one(sql, params=()):
    rows = query_all(sql, params)
    return rows[0] if rows else None


# ----------------------------------------------------------------- helpers
def error(message, status, details=None):
    body = {"error": message}
    if details is not None:
        body["details"] = details
    return jsonify(body), status


def validation_failed(details):
    return error("Validation failed", 400, details)


def json_body():
    """Return the JSON object sent by the client, or None if it is not a JSON object."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def valid_date(text):
    if not isinstance(text, str) or not DATE_RE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def public_user(row):
    return {"id": row["id"], "name": row["name"], "email": row["email"], "role": row["role"]}


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return query_one("SELECT id, name, email, role FROM users WHERE id = ?", (user_id,))


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return error("Login required", 401)
        g.user = user
        return view(*args, **kwargs)
    return wrapper


def staff_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return error("Login required", 401)
        if user["role"] != "staff":
            return error("Staff only", 403)
        g.user = user
        return view(*args, **kwargs)
    return wrapper


def start_session(user_id):
    session.clear()
    session["user_id"] = user_id


# ------------------------------------------------------------ error pages
@app.errorhandler(404)
def not_found(_e):
    return error("Not found", 404)


@app.errorhandler(405)
def method_not_allowed(_e):
    return error("Method not allowed", 405)


@app.errorhandler(Exception)
def server_error(e):
    if isinstance(e, HTTPException):
        return error(e.name, e.code)
    return error("Internal server error", 500)


# ------------------------------------------------------------------- pages
@app.route("/")
def home():
    return app.send_static_file("index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "env": APP_ENV})


# ------------------------------------------------------------ public API
@app.route("/api/courts")
def list_courts():
    sport = request.args.get("sport")
    sql = "SELECT id, name, sport, price_per_hour FROM courts WHERE is_active = 1"
    params = ()
    if sport:
        sql += " AND LOWER(sport) = LOWER(?)"
        params = (sport,)
    courts = query_all(sql + " ORDER BY id", params)
    return jsonify({"count": len(courts), "courts": courts})


def find_active_court(court_id):
    return query_one(
        "SELECT id, name, sport, price_per_hour FROM courts WHERE id = ? AND is_active = 1",
        (court_id,),
    )


@app.route("/api/courts/<int:court_id>")
def get_court(court_id):
    court = find_active_court(court_id)
    if court is None:
        return error("Court not found", 404)
    return jsonify(court)


@app.route("/api/courts/<int:court_id>/slots")
def court_slots(court_id):
    court = find_active_court(court_id)
    if court is None:
        return error("Court not found", 404)
    play_date = request.args.get("date")
    if not valid_date(play_date):
        return validation_failed({"date": "date must be a real date in YYYY-MM-DD format"})
    taken = set()
    for b in query_all(
        "SELECT start_hour, hours FROM bookings "
        "WHERE court_id = ? AND play_date = ? AND status = 'booked'",
        (court_id, play_date),
    ):
        taken.update(range(b["start_hour"], b["start_hour"] + b["hours"]))
    slots = [
        {"hour": h, "available": h not in taken}
        for h in range(pricing.OPEN_HOUR, pricing.CLOSE_HOUR)
    ]
    return jsonify({"court_id": court_id, "date": play_date, "slots": slots})


# ---------------------------------------------------- booking validation
def validate_booking_fields(court_id, play_date, start_hour, hours):
    """Shared by /api/quote and POST /api/bookings. Returns a details dict (empty if fine)."""
    details = {}
    if not is_int(court_id):
        details["court_id"] = "court_id must be a number"
    if not valid_date(play_date):
        details["date"] = "date must be a real date in YYYY-MM-DD format"
    if not is_int(start_hour) or not (pricing.OPEN_HOUR <= start_hour < pricing.CLOSE_HOUR):
        details["start_hour"] = "start_hour must be a whole number from 6 to 21"
    if not is_int(hours) or not (1 <= hours <= pricing.MAX_HOURS):
        details["hours"] = "hours must be a whole number from 1 to 3"
    if "start_hour" not in details and "hours" not in details:
        message = pricing.check_slot(start_hour, hours)
        if message:
            details["slot"] = message
    return details


@app.route("/api/quote")
def get_quote():
    def to_int(text):
        try:
            return int(text)
        except (TypeError, ValueError):
            return None

    court_id = to_int(request.args.get("court_id"))
    play_date = request.args.get("date")
    start_hour = to_int(request.args.get("start_hour"))
    hours = to_int(request.args.get("hours"))
    details = validate_booking_fields(court_id, play_date, start_hour, hours)
    if details:
        return validation_failed(details)
    court = find_active_court(court_id)
    if court is None:
        return error("Court not found", 404)
    result = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)
    return jsonify({
        "court_id": court_id, "date": play_date, "start_hour": start_hour, "hours": hours,
        "lines": result["lines"], "subtotal": result["subtotal"],
        "gst": result["gst"], "total": result["total"],
    })


# ------------------------------------------------------------- auth API
@app.route("/api/auth/register", methods=["POST"])
def register():
    data = json_body()
    if data is None:
        return error("Request body must be JSON", 400)
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    details = {}
    if not isinstance(name, str) or not (2 <= len(name.strip()) <= 60):
        details["name"] = "name must be 2 to 60 characters"
    if not isinstance(email, str) or not EMAIL_RE.match(email.strip()):
        details["email"] = "email must be a valid email address"
    if (
        not isinstance(password, str)
        or len(password) < 8
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"\d", password)
    ):
        details["password"] = "password must be 8+ characters with a letter and a digit"
    if details:
        return validation_failed(details)
    email = email.strip().lower()
    db = get_db()
    try:
        try:
            cur = db.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'customer')",
                (name.strip(), email, generate_password_hash(password)),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return error("Email already registered", 409)
        user_id = cur.lastrowid
    finally:
        db.close()
    start_session(user_id)
    return jsonify({"user": public_user(current_user())}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = json_body()
    if data is None:
        return error("Request body must be JSON", 400)
    email = data.get("email")
    password = data.get("password")
    row = None
    if isinstance(email, str) and isinstance(password, str):
        row = query_one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))
    # one message for a wrong email and a wrong password
    if row is None or not check_password_hash(row["password_hash"], password):
        return error("Invalid email or password", 401)
    start_session(row["id"])
    return jsonify({"user": public_user(row)})


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"status": "logged out"})


@app.route("/api/auth/me")
@login_required
def me():
    return jsonify({"user": public_user(g.user)})


# ---------------------------------------------------------- bookings API
BOOKING_SELECT = (
    "SELECT b.id, b.user_id, b.court_id, c.name AS court_name, b.play_date, "
    "b.start_hour, b.hours, b.amount, b.status "
    "FROM bookings b JOIN courts c ON c.id = b.court_id "
)


@app.route("/api/bookings", methods=["POST"])
@login_required
def create_booking():
    data = json_body()
    if data is None:
        return error("Request body must be JSON", 400)
    # any "amount" sent by the browser is ignored on purpose
    court_id = data.get("court_id")
    play_date = data.get("date")
    start_hour = data.get("start_hour")
    hours = data.get("hours")
    details = validate_booking_fields(court_id, play_date, start_hour, hours)
    if details:
        return validation_failed(details)
    court = find_active_court(court_id)
    if court is None:
        return error("Court not found", 404)
    amount = pricing.quote(court["price_per_hour"], play_date, start_hour, hours)["total"]
    db = get_db()
    try:
        clash = db.execute(
            "SELECT 1 FROM bookings WHERE court_id = ? AND play_date = ? AND status = 'booked' "
            "AND start_hour < ? AND start_hour + hours > ?",
            (court_id, play_date, start_hour + hours, start_hour),
        ).fetchone()
        if clash:
            return error("Slot already booked", 409)
        cur = db.execute(
            "INSERT INTO bookings (user_id, court_id, play_date, start_hour, hours, amount, status) "
            "VALUES (?, ?, ?, ?, ?, ?, 'booked')",
            (g.user["id"], court_id, play_date, start_hour, hours, amount),
        )
        db.commit()
        booking_id = cur.lastrowid
    finally:
        db.close()
    booking = query_one(BOOKING_SELECT + "WHERE b.id = ?", (booking_id,))
    return jsonify(booking), 201


@app.route("/api/bookings/mine")
@login_required
def my_bookings():
    rows = query_all(
        BOOKING_SELECT + "WHERE b.user_id = ? ORDER BY b.play_date, b.start_hour",
        (g.user["id"],),
    )
    return jsonify({"count": len(rows), "bookings": rows})


@app.route("/api/bookings/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    booking = query_one(BOOKING_SELECT + "WHERE b.id = ?", (booking_id,))
    if booking is None:
        return error("Booking not found", 404)
    if booking["user_id"] != g.user["id"] and g.user["role"] != "staff":
        return error("Not your booking", 403)
    if booking["status"] == "cancelled":
        return error("Booking already cancelled", 409)
    db = get_db()
    try:
        db.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        db.commit()
    finally:
        db.close()
    booking["status"] = "cancelled"
    return jsonify(booking)


@app.route("/api/admin/bookings")
@staff_required
def admin_bookings():
    play_date = request.args.get("date")
    if not valid_date(play_date):
        return validation_failed({"date": "date must be a real date in YYYY-MM-DD format"})
    rows = query_all(
        "SELECT b.id, b.user_id, u.name AS customer_name, b.court_id, c.name AS court_name, "
        "b.play_date, b.start_hour, b.hours, b.amount, b.status "
        "FROM bookings b JOIN courts c ON c.id = b.court_id JOIN users u ON u.id = b.user_id "
        "WHERE b.play_date = ? ORDER BY b.court_id, b.start_hour",
        (play_date,),
    )
    return jsonify({"count": len(rows), "bookings": rows})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
