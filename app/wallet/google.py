"""Real Google Wallet adapter (generic loyalty pass).

NOT yet tested against Google's servers: it needs an issuer ID, a service account
and publishing access. The pure parts (payloads, JWT) are covered by unit tests.
Docs: https://developers.google.com/wallet/retail/loyalty-cards
"""
import logging
import time

import jwt  # PyJWT
import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from app.config import settings
from app.wallet.base import WalletProvider

log = logging.getLogger("wallet.google")
BASE = "https://walletobjects.googleapis.com/walletobjects/v1"
SCOPE = ["https://www.googleapis.com/auth/wallet_object.issuer"]


def class_id(issuer_id: str, restaurant) -> str:
    return f"{issuer_id}.{restaurant.slug.replace('-', '_')}"


def object_id(issuer_id: str, card) -> str:
    return f"{issuer_id}.{card.serial}"


def build_class(issuer_id: str, restaurant) -> dict:
    return {
        "id": class_id(issuer_id, restaurant),
        "issuerName": restaurant.name,
        "programName": f"{restaurant.name} Rewards",
        "programLogo": {"sourceUri": {"uri": restaurant.logo_url or settings.GOOGLE_LOGO_URL}},
        "hexBackgroundColor": restaurant.brand_color,
        "reviewStatus": "UNDER_REVIEW",
    }


def build_object(issuer_id: str, card) -> dict:
    r = card.restaurant
    return {
        "id": object_id(issuer_id, card),
        "classId": class_id(issuer_id, r),
        "state": "ACTIVE",
        "accountId": card.customer.phone,
        "accountName": card.customer.name,
        "loyaltyPoints": {
            "label": "Stamps",
            "balance": {"string": f"{card.stamps}/{r.stamps_per_reward}"},
        },
        "secondaryLoyaltyPoints": {
            "label": r.reward_name + " ready",
            "balance": {"int": card.rewards},
        },
        "barcode": {"type": "QR_CODE", "value": card.serial, "alternateText": card.customer.phone},
        "textModulesData": [{"header": "Offer", "body": r.offer_text or r.reward_name, "id": "offer"}],
    }


def sign_save_jwt(issuer_id: str, sa_email: str, private_key: str, card, origins=None) -> str:
    claims = {
        "iss": sa_email,
        "aud": "google",
        "typ": "savetowallet",
        "iat": int(time.time()),
        "origins": origins or [settings.BASE_URL],
        "payload": {"loyaltyObjects": [{"id": object_id(issuer_id, card)}]},
    }
    return jwt.encode(claims, private_key, algorithm="RS256")


class GoogleWalletProvider(WalletProvider):
    name = "google"

    def __init__(self):
        if not settings.GOOGLE_ISSUER_ID:
            raise RuntimeError("GOOGLE_ISSUER_ID is not set")
        self.issuer = settings.GOOGLE_ISSUER_ID
        self.creds = service_account.Credentials.from_service_account_file(
            settings.GOOGLE_SERVICE_ACCOUNT_FILE, scopes=SCOPE)
        self.session = AuthorizedSession(self.creds)
        self.sa_email = self.creds.service_account_email
        # PyJWT needs the PEM text; read it from the key file directly.
        import json
        with open(settings.GOOGLE_SERVICE_ACCOUNT_FILE, encoding="utf-8") as f:
            self.private_key = json.load(f)["private_key"]

    def _ensure_class(self, restaurant):
        r = self.session.post(f"{BASE}/loyaltyClass", json=build_class(self.issuer, restaurant))
        if r.status_code not in (200, 409):  # 409 = already exists
            raise RuntimeError(f"Google class error {r.status_code}: {r.text[:300]}")

    def _ensure_object(self, card):
        r = self.session.post(f"{BASE}/loyaltyObject", json=build_object(self.issuer, card))
        if r.status_code not in (200, 409):
            raise RuntimeError(f"Google object error {r.status_code}: {r.text[:300]}")

    def add_link(self, card) -> str:
        self._ensure_class(card.restaurant)
        self._ensure_object(card)
        token = sign_save_jwt(self.issuer, self.sa_email, self.private_key, card)
        return f"https://pay.google.com/gp/v/save/{token}"

    def update(self, card) -> None:
        if card.wallet_type != "google":
            return
        try:
            body = {k: v for k, v in build_object(self.issuer, card).items()
                    if k in ("loyaltyPoints", "secondaryLoyaltyPoints")}
            r = self.session.patch(f"{BASE}/loyaltyObject/{object_id(self.issuer, card)}", json=body)
            if r.status_code != 200:
                log.error("Google patch failed %s: %s", r.status_code, r.text[:300])
        except requests.RequestException as e:  # never break the stamp flow
            log.error("Google patch error: %s", e)
