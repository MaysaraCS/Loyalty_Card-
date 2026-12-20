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
5. The demo cafe rewards at **10 stamps**. After the 10th stamp the reward unlocks and **Redeem** becomes active.
   (Tip: set `stamps_per_reward=3` in `app/seed.py` and delete the database to test faster.)
6. Open the owner page for the stats.

## Automated tests

```bash
python -m pytest
```

14 tests: join and phone formats, consent, token check, staff login, stamp to reward to redeem, the stamp-limit rule,
owner access, and the Google Wallet payloads and signed save link.

## Demo wallet vs real Google Wallet

`WALLET_MODE=mock` (default) imitates the wallet with our own page. `WALLET_MODE=google` uses the real adapter in
`app/wallet/google.py`. **The real adapter is not yet tested against Google's servers.**

To switch it on:

1. Google Pay & Wallet Console: create an **Issuer account**, copy the **Issuer ID**.
2. Google Cloud: enable the **Google Wallet API**, create a **service account**, download its JSON key.
3. Wallet Console > Users > invite the service account email with the **Developer** access level.
4. New issuers start in demo mode: only Admin/Developer/test accounts can save cards, and cards are marked test-only.
   Add the Google account used on the test phone as a test account.
5. Save the key as `service-account.json` (local run: project root; Docker: the `secrets/` folder). **Never commit it.**
6. In `.env`: `WALLET_MODE=google`, `GOOGLE_ISSUER_ID=...`, `GOOGLE_LOGO_URL=<public https PNG>`, and set
   `GOOGLE_SERVICE_ACCOUNT_FILE` for local runs (Docker sets it for you).
7. Restart, join from an Android phone, tap **Add to Google Wallet**.

Publishing to real customers needs a Business Profile and a publishing-access request (see the proposal / Jira).

## Project structure

```
app/
  main.py          routes: customer (/r, /card, /google), staff (/staff, /api/staff), owner (/owner)
  services.py      business rules: phone check, stamp, redeem, stats (no wallet calls here)
  models.py        Restaurant, StaffUser, Customer, Card, Visit (every row belongs to a restaurant)
  wallet/          WalletProvider interface + mock.py (demo) + google.py (real)
  templates/       pages            static/  CSS
tests/             pytest suite
docs/              proposal PDF
```

## Not in the POC (on purpose)

Apple Wallet, WhatsApp OTP/offers/campaigns, CO-BITE auto-stamp, billing, multi-branch management, Arabic UI,
login rate limiting, staff QR scanner. These wait for the team decisions listed in the proposal.

## Before a real cafe uses it

- Switch SQLite to PostgreSQL (`DATABASE_URL`) and add Alembic migrations.
- Replace demo PIN hashing with bcrypt/argon2 and add login rate limiting.
- Set a strong `SECRET_KEY`, serve over HTTPS, and set `SEED_DEMO=0`.
