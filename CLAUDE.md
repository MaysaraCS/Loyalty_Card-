# Loyalty Card POC

QR + wallet loyalty program for coffee shops in Egypt. Customer joins by QR, gets a Google Wallet card,
cashier adds stamps, owner sees stats. Multi-tenant: every row has restaurant_id.

## Stack
FastAPI, SQLAlchemy 2 (SQLite for POC, PostgreSQL later), Jinja2 pages, pytest.

## Layout
- app/services.py  business rules (phone normalization, stamp, redeem, stats). No wallet calls here.
- app/wallet/      WalletProvider interface: mock.py (demo), google.py (real). Apple comes later.
- app/i18n.py      all UI strings (en + ar). New text goes here, never hardcoded in templates.
- app/assets.py    generated wallet images. app/tools/google_check.py checks the Google setup.
- app/main.py      routes: customer (/r, /card, /google), staff (/staff, /api/staff), owner (/owner)
- tests/           run with `python -m pytest`

## Rules
- A wallet failure must never block a stamp (see push_update in main.py).
- Every staff query is filtered by the staff member's restaurant_id.
- Keep customer and staff pages one-screen simple.

## Open decisions (see the proposal PDF, section 1)
Standalone vs CO-BITE, pricing, WhatsApp OTP, Apple timing, stamp-limit hours. Do not build these until decided.
