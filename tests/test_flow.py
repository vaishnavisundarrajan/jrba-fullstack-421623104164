import os
# AI-assisted (Claude), checked by me
os.environ["DATABASE_PATH"] = "test_arena.db"

import pytest
import app as arena


@pytest.fixture
def client():
    arena.init_db()
    return arena.app.test_client()


def test_customer_journey(client):
    # register (also logs in) -> me
    reg = client.post("/api/auth/register", json={
        "name": "Meena K", "email": "meena@example.com", "password": "Meena2026"})
    assert reg.status_code == 201
    assert client.get("/api/auth/me").get_json()["user"]["email"] == "meena@example.com"

    # slots -> book -> slot now unavailable
    url = "/api/courts/3/slots?date=2026-12-16"
    assert next(s for s in client.get(url).get_json()["slots"] if s["hour"] == 10)["available"]
    book = client.post("/api/bookings", json={
        "court_id": 3, "date": "2026-12-16", "start_hour": 10, "hours": 2})
    assert book.status_code == 201
    booking = book.get_json()
    assert booking["amount"] == 944  # 2 x 400 + 18% GST, weekday, off-peak
    taken = [s["hour"] for s in client.get(url).get_json()["slots"] if not s["available"]]
    assert taken == [10, 11]

    # my bookings -> cancel -> slot is free again
    mine = client.get("/api/bookings/mine").get_json()
    assert [b["id"] for b in mine["bookings"]] == [booking["id"]]
    cancel = client.post(f"/api/bookings/{booking['id']}/cancel")
    assert cancel.status_code == 200 and cancel.get_json()["status"] == "cancelled"
    assert all(s["available"] for s in client.get(url).get_json()["slots"])

    # logout -> my bookings is 401
    assert client.post("/api/auth/logout").get_json() == {"status": "logged out"}
    assert client.get("/api/bookings/mine").status_code == 401


def test_cannot_cancel_someone_elses_booking(client):
    client.post("/api/auth/login", json={"email": "arun@example.com", "password": "Arun@2026"})
    response = client.post("/api/bookings/3/cancel")  # booking 3 belongs to Farhan
    assert response.status_code == 403
    assert response.get_json() == {"error": "Not your booking"}
    # and it is still booked
    client.post("/api/auth/login", json={"email": "farhan@example.com", "password": "Farhan@2026"})
    statuses = {b["id"]: b["status"] for b in client.get("/api/bookings/mine").get_json()["bookings"]}
    assert statuses[3] == "booked"
