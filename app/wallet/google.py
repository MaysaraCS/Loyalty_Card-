"""Real Google Wallet adapter (loyalty pass).

Not yet verified against Google's live servers: it needs an issuer ID, a service account and (for
production) publishing access. The pure parts (payloads, JWT, error hints) are covered by unit tests,
and `python -m app.tools.google_check` tests the live connection step by step.
Docs: https://developers.google.com/wallet/retail/loyalty-cards
"""
import json
import logging
import time

import jwt  # PyJWT
import requests

from app.config import settings
from app.wallet.base import WalletProvider

log = logging.getLogger("wallet.google")
BASE = "https://walletobjects.googleapis.com/walletobjects/v1"
SCOPE = ["https://www.googleapis.com/auth/wallet_object.issuer"]


class GoogleWalletError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def explain(status: int, text: str, what: str) -> str:
    """Turn a Google error into a sentence a human can act on."""
    hints = {
        401: "Google did not accept the service account key. Check the JSON key file and that this computer's clock is correct.",
        403: "Not allowed. Enable the Google Wallet API on the Cloud project, and in the Wallet Console invite the "
             "service account email as a Developer.",
        404: "Not found. Check GOOGLE_ISSUER_ID (it must be the Issuer ID from the Wallet Console).",
        400: "Google rejected the data. A common cause is a logo/image URL that is not public https.",
        429: "Too many requests or notifications. Google allows about 3 notifications per card per day.",
    }
    hint = hints.get(status, "Unexpected response from Google.")
    return f"{what} failed ({status}). {hint} Google said: {text[:300]}"


# ---------------------------------------------------------------- ids and urls
def class_id(issuer_id: str, restaurant) -> str:
    return f"{issuer_id}.{restaurant.slug.replace('-', '_')}"


def object_id(issuer_id: str, card) -> str:
    return f"{issuer_id}.{card.serial}"


def logo_uri(r) -> str:
    return r.logo_url or f"{settings.BASE_URL}/wallet-assets/{r.slug}/logo.png"


def hero_uri(r) -> str:
    return f"{settings.BASE_URL}/wallet-assets/{r.slug}/hero.png"


def stamps_uri(card) -> str:
    r = card.restaurant
    return f"{settings.BASE_URL}/wallet-assets/{r.slug}/stamps/{card.stamps}-{r.stamps_per_reward}.png"


def callback_uri() -> str:
    return f"{settings.BASE_URL}/google/callback/{settings.callback_secret}"


def _img(uri: str, description: str) -> dict:
    return {"sourceUri": {"uri": uri},
            "contentDescription": {"defaultValue": {"language": "en-US", "value": description}}}


def _loc(en: str, ar: str = "") -> dict:
    out = {"defaultValue": {"language": "en-US", "value": en}}
    if ar:
        out["translatedValues"] = [{"language": "ar", "value": ar}]
    return out


# ---------------------------------------------------------------- payloads (pure functions, unit tested)
def build_class(issuer_id: str, r) -> dict:
    body = {
        "id": class_id(issuer_id, r),
        "issuerName": r.name,
        "programName": f"{r.name} Rewards",
        "programLogo": _img(logo_uri(r), f"{r.name} logo"),
        "heroImage": _img(hero_uri(r), f"{r.name} rewards"),
        "hexBackgroundColor": r.brand_color,
        "countryCode": "EG",
        "reviewStatus": "UNDER_REVIEW",
    }
    if r.name_ar:
        body["localizedIssuerName"] = _loc(r.name, r.name_ar)
        body["localizedProgramName"] = _loc(f"{r.name} Rewards", f"مكافآت {r.name_ar}")
    if r.latitude is not None and r.longitude is not None:
        body["merchantLocations"] = [{"latitude": r.latitude, "longitude": r.longitude}]
    if settings.BASE_URL.startswith("https://"):
        body["callbackOptions"] = {"url": callback_uri()}
    return body


def build_object(issuer_id: str, card) -> dict:
    r = card.restaurant
    obj = {
        "id": object_id(issuer_id, card),
        "classId": class_id(issuer_id, r),
        "state": "ACTIVE",
        "accountId": card.customer.phone,
        "accountName": card.customer.name,
        "loyaltyPoints": {
            "label": "Stamps",
            "localizedLabel": _loc("Stamps", "الأختام"),
            "balance": {"string": f"{card.stamps}/{r.stamps_per_reward}"},
        },
        "secondaryLoyaltyPoints": {
            "label": f"{r.reward_name} ready",
            "localizedLabel": _loc(f"{r.reward_name} ready", "مكافآت جاهزة"),
            "balance": {"int": card.rewards},
        },
        "barcode": {"type": "QR_CODE", "value": card.serial, "alternateText": card.customer.phone},
        "imageModulesData": [{
            "id": "stamps",
            "mainImage": _img(stamps_uri(card), f"{card.stamps} of {r.stamps_per_reward} stamps"),
        }],
        "textModulesData": [{"id": "offer", "header": "Offer", "body": r.offer_text or r.reward_name}],
    }
    if settings.BASE_URL.startswith("https://"):
        obj["linksModuleData"] = {"uris": [{
            "id": "card", "description": "My card page",
            "uri": f"{settings.BASE_URL}/card/{card.serial}?t={card.auth_token}"}]}
    return obj


UPDATE_FIELDS = ("loyaltyPoints", "secondaryLoyaltyPoints", "imageModulesData")


def build_update(issuer_id: str, card) -> dict:
    full = build_object(issuer_id, card)
    return {k: full[k] for k in UPDATE_FIELDS}


def build_message(header: str, body: str, notify=True) -> dict:
    return {"message": {"header": header[:60], "body": body[:300],
                        "messageType": "TEXT_AND_NOTIFY" if notify else "TEXT"}}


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


# ---------------------------------------------------------------- the provider
class GoogleWalletProvider(WalletProvider):
    name = "google"

    def __init__(self, session=None, issuer=None, sa_email=None, private_key=None):
        self.issuer = issuer or settings.GOOGLE_ISSUER_ID
        if not self.issuer:
            raise RuntimeError("GOOGLE_ISSUER_ID is not set")
        if session is None:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2 import service_account
            path = settings.GOOGLE_SERVICE_ACCOUNT_FILE
            creds = service_account.Credentials.from_service_account_file(path, scopes=SCOPE)
            session = AuthorizedSession(creds)
            sa_email = creds.service_account_email
            with open(path, encoding="utf-8") as f:
                private_key = json.load(f)["private_key"]
        self.session, self.sa_email, self.private_key = session, sa_email, private_key
        self._classes_ok = set()

    # -- low level
    def _send(self, method, path, what, ok=(200,), **kw):
        try:
            r = self.session.request(method, f"{BASE}{path}", timeout=20, **kw)
        except requests.RequestException as e:
            raise GoogleWalletError(f"{what} failed: could not reach Google ({e}).") from e
        if r.status_code not in ok:
            raise GoogleWalletError(explain(r.status_code, r.text, what), r.status_code)
        return r

    def ensure_class(self, restaurant):
        cid = class_id(self.issuer, restaurant)
        if cid in self._classes_ok:
            return
        body = build_class(self.issuer, restaurant)
        r = self._send("POST", "/loyaltyClass", "Creating the loyalty class", ok=(200, 409), json=body)
        if r.status_code == 409:  # exists already: keep its design in sync (never resend reviewStatus)
            body.pop("id")
            body.pop("reviewStatus", None)
            self._send("PATCH", f"/loyaltyClass/{cid}", "Updating the loyalty class", json=body)
        self._classes_ok.add(cid)

    def ensure_object(self, card):
        body = build_object(self.issuer, card)
        r = self._send("POST", "/loyaltyObject", "Creating the customer's card", ok=(200, 409), json=body)
        if r.status_code == 409:  # tapped Add twice: refresh numbers instead of failing
            self._send("PATCH", f"/loyaltyObject/{object_id(self.issuer, card)}", "Refreshing the customer's card",
                       json=build_update(self.issuer, card))

    # -- interface
    def add_link(self, card) -> str:
        self.ensure_class(card.restaurant)
        self.ensure_object(card)
        token = sign_save_jwt(self.issuer, self.sa_email, self.private_key, card)
        return f"https://pay.google.com/gp/v/save/{token}"

    def update(self, card) -> None:
        if card.wallet_type != "google":
            return
        try:
            self._send("PATCH", f"/loyaltyObject/{object_id(self.issuer, card)}", "Updating the card",
                       json=build_update(self.issuer, card))
        except GoogleWalletError as e:  # never break the stamp flow
            log.error("%s", e)

    def notify(self, card, header: str, body: str) -> None:
        if card.wallet_type != "google":
            return
        path = f"/loyaltyObject/{object_id(self.issuer, card)}/addMessage"
        try:
            self._send("POST", path, "Sending the notification", json=build_message(header, body, True))
        except GoogleWalletError as e:
            if e.status == 429 or "quota" in str(e).lower():  # over 3/day: add the message without a buzz
                try:
                    self._send("POST", path, "Adding the message", json=build_message(header, body, False))
                except GoogleWalletError as e2:
                    log.error("%s", e2)
            else:
                log.error("%s", e)
