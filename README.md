# Loyalty Card POC

Proof of concept for a QR + wallet loyalty program for coffee shops in Egypt.

**Flow:** customer scans a table QR -> joins with name + phone -> gets a wallet card -> cashier adds a stamp ->
the card updates -> owner sees stats.

- Backend: FastAPI + SQLAlchemy (SQLite for the POC), simple server-rendered pages
- Wallet: demo wallet (works with no account) or real Google Wallet (needs credentials, see below)
- Full proposal, diagrams and open decisions: [`docs/Loyalty_Card_Proposal_Team_Draft.pdf`](docs/Loyalty_Card_Proposal_Team_Draft.pdf)

---

## Option A: run on localhost (Python)

Needs Python 3.11+ (tested on 3.12).

**Windows (PowerShell)**
```powershell
git clone <repo-url>
cd <repo-folder>
python -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**macOS / Linux**
```bash
git clone <repo-url> && cd <repo-folder>
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open http://localhost:8000 . A demo cafe is created automatically.

## Option B: run with Docker

Needs Docker Desktop (or Docker + Compose).

```bash
cp .env.example .env        # Windows: copy .env.example .env   (optional, defaults work)
docker compose up --build
```

Open http://localhost:8000 . The database is stored in a Docker volume, so data survives restarts.
Reset everything with `docker compose down -v`.

---

## Demo logins

| Who | Where | Login |
|---|---|---|
| Customer | http://localhost:8000/r/demo-cafe (or scan the QR on the home page) | none |
| Cashier | http://localhost:8000/staff/demo-cafe | PIN `1234` |
| Owner | http://localhost:8000/owner/demo-cafe | PIN `9999` |

## Test it as a team (5-minute script)

1. Open the home page and scan the QR with a phone on the **same Wi-Fi**. For the phone to reach your laptop, set
   `BASE_URL=http://<your-laptop-ip>:8000` in `.env` (find the IP with `ipconfig` / `ifconfig`) and restart. Allow
   Python (or Docker) through the firewall on private networks.
2. Enter a name and an Egyptian mobile number (for example `01012345678`), tick consent, tap **Get my card**.
3. Tap **Add to Google Wallet (demo)**. A wallet-style card opens.
4. On a laptop open the cashier page, search the phone number, tap **+1 Stamp**. The phone card updates in about 2 s.
5. The demo cafe rewards at **6 stamps**. After the 6th stamp the reward unlocks (confetti) and **Redeem** becomes active.
6. Open the owner page for the stats.

## Automated tests

```bash
python -m pytest
```

38 tests: join and phone formats, Arabic/English, generated images, stamp to reward to redeem, stamp-limit rule, owner access,
wallet save/delete callback, reward notification, database migration, Google payloads, signed save link, and the setup-check tool
(Google is simulated in tests).

## Demo wallet vs real Google Wallet

`WALLET_MODE=mock` (default) imitates the wallet with our own page (same banner and stamp picture the real card shows).
`WALLET_MODE=google` uses the real adapter in `app/wallet/google.py`.

**Step-by-step setup (accounts, tunnel, testing): [`docs/GOOGLE_WALLET_SETUP.md`](docs/GOOGLE_WALLET_SETUP.md).**
Then run the check tool, which tells you in plain language what is missing:

```bash
python -m app.tools.google_check
```

> The real Google adapter has been tested with simulated Google responses, but not yet against Google's live servers.

## What the demo includes

- Customer pages in **Arabic and English** (toggle on every page, remembered), right-to-left layout for Arabic
- Join, card page with live stamp animation, reward celebration (confetti), card QR for the cashier
- Cashier page with **camera QR scanner** (needs https or localhost), PIN login, +1 Stamp, Redeem
- Owner stats page, including real "cards saved in wallet" (via Google's save/delete callback)
- Printable table poster: `/r/demo-cafe/poster`
- Generated wallet images: logo, banner and a **stamp-progress strip** that changes with every stamp
- Optional nearby notification (set `DEMO_LATITUDE` / `DEMO_LONGITUDE`), reward notification to the phone

## Project structure

```
app/
  main.py          routes: customer (/r, /card, /google), staff (/staff, /api/staff), owner (/owner), images, callback
  services.py      business rules: phone check, stamp, redeem, stats (no wallet calls here)
  i18n.py          Arabic + English strings
  assets.py        generated logo, banner and stamp strip (Pillow)
  tools/           google_check.py (setup check)
  models.py        Restaurant, StaffUser, Customer, Card, Visit (every row belongs to a restaurant)
  wallet/          WalletProvider interface + mock.py (demo) + google.py (real)
  templates/       pages            static/  CSS, confetti, QR scanner, wallet-buttons/
tests/             pytest suite
docs/              proposal PDF + GOOGLE_WALLET_SETUP.md
```

## Not in the POC (on purpose)

Apple Wallet, WhatsApp OTP/offers/campaigns, CO-BITE auto-stamp, billing, multi-branch management,
login rate limiting, verification of Google callback signatures. These wait for the team decisions listed in the proposal.

## Before a real cafe uses it

- Switch SQLite to PostgreSQL (`DATABASE_URL`) and add Alembic migrations.
- Replace demo PIN hashing with bcrypt/argon2 and add login rate limiting.
- Set a strong `SECRET_KEY`, serve over HTTPS, and set `SEED_DEMO=0`.
