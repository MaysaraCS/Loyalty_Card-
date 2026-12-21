import json
import re
import sqlite3
import tempfile
from io import BytesIO

from PIL import Image
from sqlalchemy import create_engine, inspect

from app.config import settings
from app.db import migrate
from app.wallet import get_provider
from tests.test_flow import join


def png_size(content):
    return Image.open(BytesIO(content)).size


# ---------------------------------------------------------------- languages
def test_arabic_page_is_rtl_and_remembered(client):
    r = client.get("/r/demo-cafe?lang=ar")
    assert 'dir="rtl"' in r.text and "احصل على بطاقتي" in r.text
    assert client.cookies.get("lang") == "ar"
    assert "احصل على بطاقتي" in client.get("/r/demo-cafe").text  # remembered by cookie
    r = client.get("/r/demo-cafe?lang=en")
    assert 'dir="ltr"' in r.text and "Get my card" in r.text


def test_join_error_is_translated(client):
    r = client.post("/r/demo-cafe/join?lang=ar", data={"name": "A", "phone": "123", "consent": "on"})
    assert r.status_code == 400 and "رقم موبايل مصري صحيح" in r.text
    client.get("/r/demo-cafe?lang=en")


# ---------------------------------------------------------------- generated images and poster
def test_wallet_images_have_google_sizes(client):
    assert png_size(client.get("/wallet-assets/demo-cafe/logo.png").content) == (660, 660)
    assert png_size(client.get("/wallet-assets/demo-cafe/hero.png").content) == (1032, 336)
    w, h = png_size(client.get("/wallet-assets/demo-cafe/stamps/3-6.png").content)
    assert w == 1860 and h > 100
    assert client.get("/wallet-assets/nope/logo.png").status_code == 404


def test_card_qr_needs_token_and_poster_works(client):
    serial, token = join(client, "Nour", "01044445555")
    assert client.get(f"/card/{serial}/qr.png?t={token}").content[:4] == b"\x89PNG"
    assert client.get(f"/card/{serial}/qr.png?t=bad").status_code == 404
    page = client.get("/r/demo-cafe/poster")
    assert page.status_code == 200 and "امسح الكود" in page.text


# ---------------------------------------------------------------- wallet events and stats
def test_google_callback_updates_saved_count(client, staff):
    serial, _ = join(client, "Dina", "01166667777")
    path = f"/google/callback/{settings.callback_secret}"
    ev = lambda kind: {"signedMessage": json.dumps({"objectId": f"123.{serial}", "eventType": kind})}
    assert client.post("/google/callback/wrong", json=ev("save")).status_code == 403
    assert client.post(path, json=ev("save")).status_code == 200
    state = staff.get("/api/staff/lookup?q=01166667777").json()[0]
    assert state["saved"] is True
    client.post(path, json=ev("del"))
    assert staff.get("/api/staff/lookup?q=01166667777").json()[0]["saved"] is False
    assert client.post(path, content=b"garbage").status_code == 200  # never crashes on bad input


def test_reward_triggers_notification(client, staff):
    serial, _ = join(client, "Yara", "01277778888")
    goal = staff.get("/api/staff/lookup?q=01277778888").json()[0]["goal"]
    provider = get_provider()
    before = len(provider.notices)
    for _ in range(goal):
        staff.post("/api/staff/stamp", json={"serial": serial})
    assert len(provider.notices) == before + 1
    assert "unlocked" in provider.notices[-1][1]


def test_stamp_error_is_translated_for_staff(client, staff):
    from tests.test_flow import set_min_hours
    serial, _ = join(client, "Sama", "01588889999")
    set_min_hours(2)
    try:
        staff.post("/api/staff/stamp", json={"serial": serial})
        r = staff.post("/api/staff/stamp?lang=ar", json={"serial": serial})
        assert r.status_code == 409 and "بدري" in r.json()["error"]
    finally:
        set_min_hours(0)


# ---------------------------------------------------------------- migration of an old database
def test_migrate_adds_new_columns_to_old_db():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    con = sqlite3.connect(f.name)
    con.execute("CREATE TABLE restaurants (id INTEGER PRIMARY KEY, slug TEXT, name TEXT, brand_color TEXT, logo_url TEXT, "
                "stamps_per_reward INTEGER, reward_name TEXT, offer_text TEXT, min_hours_between_stamps FLOAT)")
    con.execute("CREATE TABLE cards (serial TEXT PRIMARY KEY, restaurant_id INTEGER, customer_id INTEGER, auth_token TEXT, "
                "stamps INTEGER, rewards INTEGER, wallet_type TEXT, created_at DATETIME, updated_at DATETIME, last_stamp_at DATETIME)")
    con.execute("INSERT INTO restaurants (id, slug, name) VALUES (1, 'old', 'Old Cafe')")
    con.commit(); con.close()
    eng = create_engine(f"sqlite:///{f.name}")
    migrate(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("restaurants")}
    assert {"name_ar", "latitude", "longitude"} <= cols
    assert "wallet_saved_at" in {c["name"] for c in inspect(eng).get_columns("cards")}
    assert inspect(eng).has_table("wallet_events")
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT name FROM restaurants").scalar() == "Old Cafe"  # data survived
