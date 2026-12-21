# Google Wallet setup guide

Goal: save a real card to your Android phone from this app, and watch it update when the cashier stamps.
You do the account steps (we cannot log in for you); the code is already in the repo.

> Everything below is free as far as we know. If any step asks for a credit card or billing details, stop and ask the team.

## Phase 1: Google accounts (about 20 minutes)

| # | Step | Done when |
|---|---|---|
| 1 | Open the **Google Pay & Wallet Console** and create an **Issuer account** (use the Admin Google account) | You can see your **Issuer ID** (long number) |
| 2 | **Google Cloud Console**: create a project, then enable the **Google Wallet API** | The API shows "Enabled" |
| 3 | In that project create a **service account** and download its **JSON key** | You have the JSON file |
| 4 | Wallet Console > **Users** > invite the service account's email with access level **Developer** | It appears in the users list |
| 5 | Wallet Console: add the Google account used on your Android phone as a **test account** (the Admin account also works) | Your phone account is listed |

New issuer accounts start in **demo mode**: only Admins, Developers and test accounts can save cards, and cards are marked as test.
That is enough for the POC. Real customers need publishing access (see "Production" below).

## Phase 2: make the server reachable by Google (free tunnel)

Google downloads the card images from our server, so it needs a public **https** address.

1. Install Cloudflare's tunnel tool: Windows `winget install --id Cloudflare.cloudflared`, Mac `brew install cloudflared`.
2. Start the app (`python -m uvicorn app.main:app --port 8000`), then in a second terminal:
   `cloudflared tunnel --url http://localhost:8000`
3. It prints an address like `https://random-words.trycloudflare.com`. Put it in `.env` as `BASE_URL=...` and restart the app.

The address changes every time you restart the tunnel. After a change, create **new** demo cards (old cards keep images
pointing at the old address). A fixed domain on real hosting solves this at MVP.
If the command differs, check Cloudflare's "quick tunnels" documentation.

## Phase 3: configure the app

1. Save the JSON key as `service-account.json` in the project folder (Docker: in `secrets/`). **Never commit it.**
2. Edit `.env`:
   ```
   WALLET_MODE=google
   GOOGLE_ISSUER_ID=<your issuer id>
   GOOGLE_SERVICE_ACCOUNT_FILE=./service-account.json
   BASE_URL=https://random-words.trycloudflare.com
   ```
3. Optional, for the nearby notification: set `DEMO_LATITUDE` and `DEMO_LONGITUDE` to your location, and delete `poc.db` once
   so the demo café is created again with them.

## Phase 4: run the check tool

```
python -m app.tools.google_check
```

It prints PASS / WARN / FAIL for each step with a plain-language fix, and ends with a **Save link**.
Open that link on your Android phone to test the Google side before using the whole app.

| If it says | Do this |
|---|---|
| Service account key: FAIL | Download the JSON key again and check the file path |
| Google API access: 403 | Enable the Wallet API on the project and invite the service account as Developer (step 4) |
| Google API access: 404 | The Issuer ID is wrong |
| Logo reachable: FAIL | The tunnel or the app is not running, or BASE_URL is not the tunnel address |

## Phase 5: test the full flow on your phone

1. Open `BASE_URL/r/demo-cafe` on the phone (or scan the QR from the home page), join, tap **Add to Google Wallet**, save.
2. Cashier page (`/staff/demo-cafe`, PIN 1234): scan the card QR with the camera (needs https, so use the tunnel address) or type the phone number. Tap **+1 Stamp**.
3. The wallet card updates, including the stamp picture. At 6 stamps the reward unlocks and the phone gets a notification.
4. Redeem, then check the owner page (PIN 9999): "Cards saved in wallet" counts real saves.
5. Edge cases: tap Add twice, delete the card from Wallet and add it again.

## Official Google button

Google requires its own "Add to Google Wallet" button artwork. Download the English and Arabic buttons from Google's
brand guidelines page and save them as `app/static/wallet-buttons/en.svg` and `ar.svg`. Until then the app shows a plain button.

## Save / delete callback (accurate "cards in wallet" count)

When `BASE_URL` is https, the app tells Google to call `BASE_URL/google/callback/<secret>` on every save or delete.
The POC protects it with the secret in the URL. Before production, also verify Google's signature on these messages.

## Nearby notification

Google uses the phone's location (not WiFi or Bluetooth) and decides the radius and timing. The customer must allow Wallet
location access and notifications. It is a bonus, not something we can trigger on demand.

## Production (MVP, not needed for the POC)

1. Complete your Business Profile in the Wallet Console (confirm Egypt works for the issuer).
2. Make sure a pass class exists (the first card creates it), then request **publishing access**. Google reviews it.
3. Move to real hosting with a fixed domain, PostgreSQL, and a verified callback.
