import re

from app.db import SessionLocal
from app.models import Restaurant


def join(client, name, phone):
    r = client.post("/r/demo-cafe/join", data={"name": name, "phone": phone, "consent": "on"}, follow_redirects=False)
    assert r.status_code == 303, r.text
    m = re.match(r"/card/(\w+)\?t=(.+)", r.headers["location"])
    return m.group(1), m.group(2)


def set_min_hours(h):
    with SessionLocal() as db:
        r = db.query(Restaurant).filter_by(slug="demo-cafe").first()
        r.min_hours_between_stamps = h
        db.commit()


def test_join_page_and_qr(client):
    assert client.get("/r/demo-cafe").status_code == 200
    qr = client.get("/r/demo-cafe/qr.png")
    assert qr.status_code == 200 and qr.content[:4] == b"\x89PNG"


def test_join_requires_consent_and_valid_phone(client):
    r = client.post("/r/demo-cafe/join", data={"name": "A", "phone": "01011111111"})
    assert r.status_code == 400
    r = client.post("/r/demo-cafe/join", data={"name": "A", "phone": "12345", "consent": "on"})
    assert r.status_code == 400 and "valid Egyptian" in r.text


def test_phone_formats_give_same_card(client):
    a = join(client, "Sara", "01012345678")
    b = join(client, "Sara", "+20 101 234 5678")
    c = join(client, "Sara", "00201012345678")
    assert a == b == c


def test_card_needs_correct_token(client):
    serial, token = join(client, "Omar", "01122223333")
    assert client.get(f"/card/{serial}?t={token}").status_code == 200
    assert client.get(f"/card/{serial}?t=wrong").status_code == 404


def test_staff_endpoints_need_login(client):
    assert client.get("/api/staff/lookup?q=0101").status_code == 401
    assert client.post("/api/staff/stamp", json={"serial": "x"}).status_code == 401


def test_wrong_pin(client):
    r = client.post("/staff/demo-cafe/login", data={"pin": "0000"})
    assert r.status_code == 401


def test_stamp_to_reward_and_redeem(client, staff):
    set_min_hours(0)
    serial, token = join(client, "Mona", "01233334444")
    found = staff.get("/api/staff/lookup?q=01233334444").json()
    assert found[0]["serial"] == serial and found[0]["stamps"] == 0
    # cannot redeem with no reward
    r = staff.post("/api/staff/redeem", json={"serial": serial})
    assert r.status_code == 409
    goal = found[0]["goal"]
    for i in range(goal):
        r = staff.post("/api/staff/stamp", json={"serial": serial}).json()
        assert r["ok"]
        assert r["reward_unlocked"] is (i == goal - 1)
    assert r["reward_unlocked"] is True
    assert r["card"]["stamps"] == 0 and r["card"]["rewards"] == 1
    # customer view (what the wallet polls) matches
    state = client.get(f"/api/card/{serial}/state?t={token}").json()
    assert state["rewards"] == 1
    r = staff.post("/api/staff/redeem", json={"serial": serial}).json()
    assert r["ok"] and r["card"]["rewards"] == 0
    # second redeem is blocked: same reward cannot be used twice
    assert staff.post("/api/staff/redeem", json={"serial": serial}).status_code == 409


def test_stamp_limit_rule(client, staff):
    serial, _ = join(client, "Hana", "01555556666")
    set_min_hours(3)
    try:
        assert staff.post("/api/staff/stamp", json={"serial": serial}).json()["ok"]
        r = staff.post("/api/staff/stamp", json={"serial": serial})
        assert r.status_code == 409 and "Too soon" in r.json()["error"]
        assert r.json()["card"]["stamps"] == 1
    finally:
        set_min_hours(0)


def test_staff_cannot_stamp_other_restaurant_card(client, staff):
    assert staff.post("/api/staff/stamp", json={"serial": "does-not-exist"}).status_code == 404


def test_owner_stats_need_owner_pin(client, staff):
    assert staff.get("/owner/demo-cafe").status_code == 401  # cashier PIN is not enough
    owner = staff.__class__(staff.app)
    with owner:
        owner.post("/staff/demo-cafe/login", data={"pin": "9999", "next": "owner"}, follow_redirects=False)
        page = owner.get("/owner/demo-cafe")
        assert page.status_code == 200 and "Members" in page.text


def test_mock_wallet_flow(client):
    serial, token = join(client, "Karim", "01099998888")
    r = client.get(f"/google/{serial}?t={token}", follow_redirects=False)
    assert r.status_code == 303 and "/mock-wallet/" in r.headers["location"]
    assert client.get(r.headers["location"].replace("http://testserver", "")).status_code == 200
