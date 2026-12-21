import types

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.config import settings
from app.models import Card, Customer, Restaurant
from app.tools import google_check
from app.wallet import google as g


def make_card(lat=None, lng=None):
    r = Restaurant(id=1, slug="demo-cafe", name="Demo Cafe", name_ar="مقهى تجريبي", brand_color="#6F4E37",
                   stamps_per_reward=6, reward_name="Free coffee", offer_text="Buy 6, get 1 free", latitude=lat, longitude=lng)
    cust = Customer(id=1, restaurant_id=1, name="Sara", phone="+201012345678")
    card = Card(serial="abc123", auth_token="tok", restaurant_id=1, customer_id=1, stamps=3, rewards=1, wallet_type="google")
    card.restaurant, card.customer = r, cust
    return card


@pytest.fixture()
def https(monkeypatch):
    monkeypatch.setattr(settings, "BASE_URL", "https://cafe.example.com")


class FakeSession:
    def __init__(self, responses=None):
        self.responses, self.calls = responses or {}, []

    def request(self, method, url, **kw):
        path = url.split("/walletobjects/v1")[1].split("?")[0]
        self.calls.append((method, path, kw.get("json")))
        status, text = self.responses.get((method, path), (200, "{}"))
        return types.SimpleNamespace(status_code=status, text=text)


def make_pem():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    return pem, key.public_key()


def provider(responses=None):
    pem, _ = make_pem()
    return g.GoogleWalletProvider(session=FakeSession(responses), issuer="3388", sa_email="svc@p.iam.gserviceaccount.com", private_key=pem)


# ---------------------------------------------------------------- payloads
def test_object_payload():
    obj = g.build_object("3388", make_card())
    assert obj["id"] == "3388.abc123" and obj["classId"] == "3388.demo_cafe"
    assert obj["loyaltyPoints"]["balance"]["string"] == "3/6"
    assert obj["secondaryLoyaltyPoints"]["balance"]["int"] == 1
    assert obj["barcode"]["value"] == "abc123"
    assert obj["imageModulesData"][0]["mainImage"]["sourceUri"]["uri"].endswith("/wallet-assets/demo-cafe/stamps/3-6.png")
    assert obj["loyaltyPoints"]["localizedLabel"]["translatedValues"][0]["language"] == "ar"


def test_class_payload_plain_and_with_location(https):
    cls = g.build_class("3388", make_card().restaurant)
    assert cls["id"] == "3388.demo_cafe" and cls["hexBackgroundColor"] == "#6F4E37"
    assert cls["programLogo"]["sourceUri"]["uri"] == "https://cafe.example.com/wallet-assets/demo-cafe/logo.png"
    assert cls["heroImage"]["sourceUri"]["uri"].endswith("/hero.png")
    assert cls["callbackOptions"]["url"].startswith("https://cafe.example.com/google/callback/")
    assert "merchantLocations" not in cls
    cls = g.build_class("3388", make_card(30.03, 31.47).restaurant)
    assert cls["merchantLocations"] == [{"latitude": 30.03, "longitude": 31.47}]
    assert cls["localizedProgramName"]["translatedValues"][0]["value"] == "مكافآت مقهى تجريبي"


def test_no_callback_or_links_without_https():
    assert "callbackOptions" not in g.build_class("3388", make_card().restaurant)
    assert "linksModuleData" not in g.build_object("3388", make_card())


def test_update_only_sends_changing_fields():
    assert set(g.build_update("3388", make_card())) == {"loyaltyPoints", "secondaryLoyaltyPoints", "imageModulesData"}


def test_message_payload():
    m = g.build_message("Free coffee unlocked", "Show this card", True)["message"]
    assert m["messageType"] == "TEXT_AND_NOTIFY"
    assert g.build_message("a", "b", False)["message"]["messageType"] == "TEXT"


def test_save_jwt_roundtrip():
    pem, pub = make_pem()
    token = g.sign_save_jwt("3388", "svc@proj.iam.gserviceaccount.com", pem, make_card())
    claims = jwt.decode(token, pub, algorithms=["RS256"], audience="google")
    assert claims["typ"] == "savetowallet" and claims["iss"] == "svc@proj.iam.gserviceaccount.com"
    assert claims["payload"]["loyaltyObjects"] == [{"id": "3388.abc123"}]


# ---------------------------------------------------------------- provider behaviour (fake Google)
def test_add_link_creates_class_and_object_once():
    p = provider()
    link = p.add_link(make_card())
    assert link.startswith("https://pay.google.com/gp/v/save/")
    p.add_link(make_card())
    methods = [(m, path) for m, path, _ in p.session.calls]
    assert methods.count(("POST", "/loyaltyClass")) == 1       # class creation is cached
    assert methods.count(("POST", "/loyaltyObject")) == 2


def test_existing_class_and_card_are_updated_not_failed():
    p = provider({("POST", "/loyaltyClass"): (409, "exists"), ("POST", "/loyaltyObject"): (409, "exists")})
    p.add_link(make_card())
    sent = {(m, path): body for m, path, body in p.session.calls}
    assert ("PATCH", "/loyaltyClass/3388.demo_cafe") in sent
    assert "reviewStatus" not in sent[("PATCH", "/loyaltyClass/3388.demo_cafe")]   # never resend review status
    assert ("PATCH", "/loyaltyObject/3388.abc123") in sent


def test_update_patches_google_cards_only():
    p = provider()
    p.update(make_card())
    assert p.session.calls[-1][:2] == ("PATCH", "/loyaltyObject/3388.abc123")
    mock_card = make_card(); mock_card.wallet_type = "mock"
    n = len(p.session.calls); p.update(mock_card)
    assert len(p.session.calls) == n


def test_update_never_raises_on_google_error():
    p = provider({("PATCH", "/loyaltyObject/3388.abc123"): (500, "boom")})
    p.update(make_card())  # must not raise


def test_notify_falls_back_to_silent_message_when_over_quota():
    p = provider({("POST", "/loyaltyObject/3388.abc123/addMessage"): (429, "QuotaExceeded")})
    p.notify(make_card(), "Free coffee unlocked", "body")
    types_sent = [b["message"]["messageType"] for _, path, b in p.session.calls if path.endswith("addMessage")]
    assert types_sent == ["TEXT_AND_NOTIFY", "TEXT"]


@pytest.mark.parametrize("status,word", [(401, "key"), (403, "Developer"), (404, "Issuer ID"), (400, "https")])
def test_error_hints_are_actionable(status, word):
    assert word in g.explain(status, "x", "Something")


# ---------------------------------------------------------------- setup-check tool
def test_check_config_flags_problems(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "WALLET_MODE", "mock")
    monkeypatch.setattr(settings, "GOOGLE_ISSUER_ID", "")
    monkeypatch.setattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", str(tmp_path / "missing.json"))
    monkeypatch.setattr(settings, "BASE_URL", "http://localhost:8000")
    res = {name: status for status, name, _ in google_check.check_config()}
    assert res["WALLET_MODE"] == "WARN" and res["GOOGLE_ISSUER_ID"] == "FAIL"
    assert res["Service account key"] == "FAIL" and res["BASE_URL"] == "WARN"


def test_check_config_passes_with_good_setup(monkeypatch, tmp_path):
    key = tmp_path / "sa.json"
    key.write_text('{"type":"service_account","client_email":"a@b.iam.gserviceaccount.com","private_key":"x"}')
    monkeypatch.setattr(settings, "WALLET_MODE", "google")
    monkeypatch.setattr(settings, "GOOGLE_ISSUER_ID", "3388000000000000001")
    monkeypatch.setattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", str(key))
    monkeypatch.setattr(settings, "BASE_URL", "https://cafe.example.com")
    assert all(s == "PASS" for s, _, _ in google_check.check_config())


def test_check_api_explains_missing_permission():
    p = provider({("GET", "/loyaltyClass"): (403, "forbidden")})
    card = make_card()
    res = google_check.check_api(p, card.restaurant, card)
    assert res[0][0] == "FAIL" and "Developer" in res[0][2]


def test_check_api_happy_path_returns_save_link():
    p = provider()
    card = make_card()
    res = google_check.check_api(p, card.restaurant, card)
    assert [s for s, _, _ in res] == ["PASS"] * 4
    assert res[-1][2].startswith("https://pay.google.com/gp/v/save/")
