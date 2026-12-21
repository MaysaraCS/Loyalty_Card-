"""Step-by-step check of the Google Wallet setup.

    python -m app.tools.google_check

Prints PASS / WARN / FAIL for each step with a plain-language fix, and finishes with a test save link
to open on your Android phone.
"""
import json
import os
import sys

import requests

from app.config import settings

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


def check_config():
    res = []
    if settings.WALLET_MODE != "google":
        res.append((WARN, "WALLET_MODE", f"Currently '{settings.WALLET_MODE}'. Set WALLET_MODE=google in .env to use the real wallet."))
    else:
        res.append((PASS, "WALLET_MODE", "google"))
    iid = settings.GOOGLE_ISSUER_ID.strip()
    if not iid:
        res.append((FAIL, "GOOGLE_ISSUER_ID", "Empty. Copy the Issuer ID from the Google Pay & Wallet Console into .env."))
    elif not iid.isdigit():
        res.append((WARN, "GOOGLE_ISSUER_ID", f"'{iid}' is not all digits. Issuer IDs are usually a long number."))
    else:
        res.append((PASS, "GOOGLE_ISSUER_ID", iid))
    path = settings.GOOGLE_SERVICE_ACCOUNT_FILE
    if not os.path.exists(path):
        res.append((FAIL, "Service account key", f"File not found: {path}. Download the JSON key from Google Cloud and save it there."))
    else:
        try:
            data = json.load(open(path, encoding="utf-8"))
            missing = [k for k in ("type", "client_email", "private_key") if k not in data]
            if data.get("type") != "service_account" or missing:
                res.append((FAIL, "Service account key", f"Not a service-account key (missing {missing or 'type'})."))
            else:
                res.append((PASS, "Service account key", data["client_email"]))
        except ValueError:
            res.append((FAIL, "Service account key", "The file is not valid JSON. Download the key again."))
    if settings.BASE_URL.startswith("https://"):
        res.append((PASS, "BASE_URL", settings.BASE_URL))
    else:
        res.append((WARN, "BASE_URL", f"{settings.BASE_URL} is not https. Google cannot download the logo and stamp images from it. "
                                      "Start a tunnel (see README) and put its https address in BASE_URL."))
    return res


def check_assets(get=requests.get):
    from app.wallet.google import logo_uri
    from app.models import Restaurant
    r = Restaurant(slug="demo-cafe", name="Demo Cafe", logo_url="")
    url = logo_uri(r)
    if not url.startswith("https://"):
        return [(WARN, "Logo reachable", "Skipped (BASE_URL is not https).")]
    try:
        resp = get(url, timeout=15)
        ok = resp.status_code == 200 and "image" in resp.headers.get("content-type", "")
        return [(PASS if ok else FAIL, "Logo reachable",
                 url if ok else f"{url} returned {resp.status_code}. Is the server and tunnel running?")]
    except requests.RequestException as e:
        return [(FAIL, "Logo reachable", f"Could not open {url}: {e}")]


def check_api(provider, restaurant, card):
    """Talks to Google. `provider` is a GoogleWalletProvider."""
    from app.wallet.google import BASE, GoogleWalletError
    res = []
    try:
        provider._send("GET", f"/loyaltyClass?issuerId={provider.issuer}", "Listing your loyalty classes")
        res.append((PASS, "Google API access", "Key accepted, API enabled, service account allowed."))
    except GoogleWalletError as e:
        res.append((FAIL, "Google API access", str(e)))
        return res
    try:
        provider.ensure_class(restaurant)
        res.append((PASS, "Create loyalty class", "Class created or updated."))
        provider.ensure_object(card)
        res.append((PASS, "Create test card", f"Card {card.serial[:8]}... created."))
    except GoogleWalletError as e:
        res.append((FAIL, "Create class / card", str(e)))
        return res
    link = provider.add_link(card)
    res.append((PASS, "Save link", link))
    return res


def main():
    from app.db import SessionLocal, migrate
    from app.models import Card, Customer, Restaurant
    from app.seed import seed_demo
    from app.services import create_or_get_card

    results = check_config() + check_assets()
    if all(s != FAIL for s, _, _ in results) and settings.WALLET_MODE == "google":
        from app.wallet.google import GoogleWalletProvider, callback_uri
        migrate()
        with SessionLocal() as db:
            seed_demo(db)
            r = db.query(Restaurant).filter_by(slug="demo-cafe").first()
            card = create_or_get_card(db, r, "Wallet Test", "01000000000", True)
            card.wallet_type = "google"
            db.commit()
            results += check_api(GoogleWalletProvider(), r, card)
        if settings.BASE_URL.startswith("https://"):
            results.append((PASS, "Save/delete callback URL", callback_uri()))
    print()
    for status, name, msg in results:
        print(f"[{status}] {name}: {msg}")
    fails = sum(1 for s, _, _ in results if s == FAIL)
    print("\n" + ("All checks passed. Open the 'Save link' above on your Android phone." if not fails and
                  settings.WALLET_MODE == "google" else f"{fails} problem(s) to fix. See the lines marked FAIL."))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
