import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models import Card, Customer, Restaurant
from app.wallet import google as g


def make_card():
    r = Restaurant(id=1, slug="demo-cafe", name="Demo Cafe", brand_color="#6F4E37", stamps_per_reward=10,
                   reward_name="Free coffee", offer_text="Buy 10, get 1 free")
    cust = Customer(id=1, restaurant_id=1, name="Sara", phone="+201012345678")
    card = Card(serial="abc123", restaurant_id=1, customer_id=1, stamps=3, rewards=1)
    card.restaurant, card.customer = r, cust
    return card


def test_object_payload():
    obj = g.build_object("3388", make_card())
    assert obj["id"] == "3388.abc123"
    assert obj["classId"] == "3388.demo_cafe"
    assert obj["loyaltyPoints"]["balance"]["string"] == "3/10"
    assert obj["barcode"]["value"] == "abc123"
    assert obj["state"] == "ACTIVE"


def test_class_payload():
    cls = g.build_class("3388", make_card().restaurant)
    assert cls["id"] == "3388.demo_cafe" and cls["hexBackgroundColor"] == "#6F4E37"


def test_save_jwt_roundtrip():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    pub = key.public_key()
    token = g.sign_save_jwt("3388", "svc@proj.iam.gserviceaccount.com", pem, make_card())
    claims = jwt.decode(token, pub, algorithms=["RS256"], audience="google")
    assert claims["typ"] == "savetowallet"
    assert claims["iss"] == "svc@proj.iam.gserviceaccount.com"
    assert claims["payload"]["loyaltyObjects"] == [{"id": "3388.abc123"}]
