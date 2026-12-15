import os
# AI-assisted (Claude), checked by me
os.environ["DATABASE_PATH"] = "test_arena.db"  # tests use their own database

import pytest
import app as arena
import pricing


@pytest.fixture
def client():
    arena.init_db()  # fresh tables + seed data for every test
    return arena.app.test_client()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_quote_weekday_morning():
    assert pricing.quote(400, "2026-12-14", 7, 1)["total"] == 472


def test_courts_list_and_sport_filter(client):
    data = client.get("/api/courts").get_json()
    assert data["count"] == 5
    assert [c["id"] for c in data["courts"]] == [1, 2, 3, 4, 5]
    assert client.get("/api/courts?sport=badminton").get_json()["count"] == 2


def test_inactive_court_is_404(client):
    response = client.get("/api/courts/6")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Court not found"}


def test_json_404_and_405(client):
    assert client.get("/api/nothing").get_json() == {"error": "Not found"}
    response = client.delete("/api/courts")
    assert response.status_code == 405
    assert response.get_json() == {"error": "Method not allowed"}


def test_slots_booked_and_cancelled(client):
    slots = client.get("/api/courts/1/slots?date=2026-12-12").get_json()["slots"]
    assert len(slots) == 16
    assert [s["hour"] for s in slots if not s["available"]] == [18, 19, 20]
    # booking 5 on court 2 is cancelled, so every hour is free
    slots = client.get("/api/courts/2/slots?date=2026-12-13").get_json()["slots"]
    assert all(s["available"] for s in slots)
    # booking 7 (9:00, 3 hours) blocks 9, 10 and 11
    slots = client.get("/api/courts/2/slots?date=2026-12-12").get_json()["slots"]
    assert [s["hour"] for s in slots if not s["available"]] == [9, 10, 11]


def test_slots_bad_date(client):
    response = client.get("/api/courts/1/slots?date=2026-02-30")
    assert response.status_code == 400
    assert "date" in response.get_json()["details"]


def test_register_validation_and_role_ignored(client):
    response = client.post("/api/auth/register", json={"name": "K", "email": "bad", "password": "short"})
    assert response.status_code == 400
    assert set(response.get_json()["details"]) == {"name", "email", "password"}
    response = client.post("/api/auth/register", json={
        "name": "Kavin", "email": "Kavin@Example.com", "password": "Kavin2026", "role": "staff"})
    assert response.status_code == 201
    user = response.get_json()["user"]
    assert user["role"] == "customer" and user["email"] == "kavin@example.com"
    assert "password_hash" not in user
    again = client.post("/api/auth/register", json={
        "name": "Kavin", "email": "kavin@example.com", "password": "Kavin2026"})
    assert again.status_code == 409


def test_login_same_message_for_wrong_email_and_password(client):
    wrong_password = login(client, "arun@example.com", "wrong")
    wrong_email = login(client, "nobody@example.com", "Arun@2026")
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.get_json() == wrong_email.get_json() == {"error": "Invalid email or password"}


def test_me_requires_login_and_cookie_flags(client):
    assert client.get("/api/auth/me").status_code == 401
    response = login(client, "arun@example.com", "Arun@2026")
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert client.get("/api/auth/me").get_json()["user"]["name"] == "Arun Kumar"


def test_booking_ignores_client_amount_and_detects_clash(client):
    login(client, "arun@example.com", "Arun@2026")
    body = {"court_id": 1, "date": "2026-12-12", "start_hour": 16, "hours": 2, "amount": 1}
    response = client.post("/api/bookings", json=body)
    assert response.status_code == 201
    assert response.get_json()["amount"] == 3068  # (1300 + 1300) + 18% GST, weekend
    clash = client.post("/api/bookings", json={**body, "start_hour": 19, "hours": 1})
    assert clash.status_code == 409
    assert clash.get_json() == {"error": "Slot already booked"}


def test_booking_validation_details(client):
    login(client, "arun@example.com", "Arun@2026")
    response = client.post("/api/bookings", json={
        "court_id": "1", "date": "12-12-2026", "start_hour": 5, "hours": 4})
    assert response.status_code == 400
    assert set(response.get_json()["details"]) == {"court_id", "date", "start_hour", "hours"}
    assert client.post("/api/bookings", data="not json").get_json() == {"error": "Request body must be JSON"}


def test_my_bookings_and_admin_access(client):
    login(client, "arun@example.com", "Arun@2026")
    mine = client.get("/api/bookings/mine").get_json()
    assert [b["id"] for b in mine["bookings"]] == [1, 4, 8]
    response = client.get("/api/admin/bookings?date=2026-12-12")
    assert response.status_code == 403 and response.get_json() == {"error": "Staff only"}
    login(client, "nandhini@aadukalam.in", "Staff@2026")
    admin = client.get("/api/admin/bookings?date=2026-12-12").get_json()
    assert admin["count"] == 4 and "customer_name" in admin["bookings"][0]


def test_quote_endpoint_requires_contract_names(client):
    ok = client.get("/api/quote?court_id=4&date=2026-12-14&start_hour=9&hours=1")
    assert ok.status_code == 200 and ok.get_json()["total"] == 472
    old_name = client.get("/api/quote?court_id=4&date=2026-12-14&start=9&hours=1")
    assert old_name.status_code == 400
    assert "start_hour" in old_name.get_json()["details"]
    assert client.get("/api/quote?court_id=6&date=2026-12-14&start_hour=9&hours=1").status_code == 404


def test_peak_hours_start_at_6_pm():
    assert pricing.is_peak(18) is True
    assert pricing.is_peak(17) is False
    # Badminton 400/hour on a Monday: 6 PM is peak -> 500
    assert pricing.hourly_rate(400, "2026-12-14", 18) == 500
    assert pricing.quote(400, "2026-12-14", 17, 2)["total"] == 1062  # 400 + 500, + 18% GST


def test_last_slot_9_pm_is_bookable():
    assert pricing.check_slot(21, 1) is None
    assert pricing.check_slot(19, 3) is None
    assert pricing.check_slot(20, 3) == "Arena closes at 22:00"
    assert pricing.check_slot(21, 2) == "Arena closes at 22:00"


def test_quote_9_pm_via_api(client):
    response = client.get("/api/quote?court_id=4&date=2026-12-15&start_hour=21&hours=1")
    assert response.status_code == 200
    assert response.get_json()["total"] == 590
    bad = client.get("/api/quote?court_id=3&date=2026-12-14&start_hour=20&hours=3")
    assert bad.status_code == 400
    assert bad.get_json()["details"] == {"slot": "Arena closes at 22:00"}


def test_gst_rounds_half_up():
    result = pricing.quote(300, "2026-12-14", 19, 1)  # Cricket Net, Monday 7 PM
    assert result["subtotal"] == 375
    assert result["gst"] == 68  # 67.5 rounds up
    assert result["total"] == 443
    assert pricing.quote(1200, "2026-12-12", 18, 2)["total"] == 3776


def test_production_refuses_default_secret():
    import subprocess, sys
    env = {**os.environ, "APP_ENV": "production"}
    env.pop("SECRET_KEY", None)
    result = subprocess.run([sys.executable, "-c", "import app"], env=env,
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "SECRET_KEY must be set in production" in result.stderr


def test_unexpected_crash_returns_json_500(client):
    def boom():
        raise ValueError("boom")
    arena.app.view_functions["health"] = boom
    try:
        response = client.get("/api/health")
    finally:
        arena.app.view_functions["health"] = arena.health
    assert response.status_code == 500
    assert response.get_json() == {"error": "Internal server error"}
