# Aadukalam Sports Arena – booking app

Live app: **<paste your Render link here>**

Flask + sqlite3 API, plain HTML/CSS/JavaScript page, session-cookie login, tests on GitHub Actions.

## Run locally
```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                    # http://127.0.0.1:5000
python -m pytest
node --test tests/quote.test.js
```
The database `arena.db` is built from `schema.sql` + `seed.sql` the first time the app starts.

Test accounts: `arun@example.com / Arun@2026` (customer), `nandhini@aadukalam.in / Staff@2026` (staff).

## Environment variables
| Name | Default | Meaning |
|------|---------|---------|
| APP_ENV | development | `production` turns on Secure cookies and refuses the default secret |
| SECRET_KEY | dev-only-secret | Signs the session cookie. Required when APP_ENV=production |
| DATABASE_PATH | arena.db | SQLite file |

## API endpoints
| Method and path | Login | Purpose |
|---|---|---|
| GET /api/health | – | `{"status","env"}` |
| GET /api/courts[?sport=] | – | Active courts |
| GET /api/courts/<id> | – | One active court |
| GET /api/courts/<id>/slots?date= | – | 16 hourly slots |
| GET /api/quote?court_id=&date=&start_hour=&hours= | – | Price breakdown |
| POST /api/auth/register | – | Create customer and log in |
| POST /api/auth/login | – | Log in |
| POST /api/auth/logout | – | Log out |
| GET /api/auth/me | yes | Current user |
| POST /api/bookings | yes | Book (price calculated by the server) |
| GET /api/bookings/mine | yes | My bookings |
| POST /api/bookings/<id>/cancel | owner or staff | Cancel |
| GET /api/admin/bookings?date= | staff | All bookings for a day |
# jrba-fullstack-421623104164
