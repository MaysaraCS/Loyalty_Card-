"""Business rules. Routes call these; they never touch wallet APIs directly."""
import hashlib
import re
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import Card, Customer, Restaurant, StaffUser, Visit, WalletEvent, now

_PHONE_RE = re.compile(r"^\+201[0125]\d{8}$")


class RuleError(Exception):
    """A business rule stopped the action. `code` + `params` are translated by the route."""

    def __init__(self, code: str, **params):
        from app.i18n import t
        super().__init__(t(code, "en", **params))
        self.code, self.params = code, params


def normalize_phone(raw: str) -> str:
    """Egyptian mobile numbers -> +201XXXXXXXXX. Raises ValueError if invalid."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("20") and len(digits) == 12:
        phone = "+" + digits
    elif digits.startswith("0") and len(digits) == 11:
        phone = "+20" + digits[1:]
    elif digits.startswith("1") and len(digits) == 10:
        phone = "+20" + digits
    else:
        raise ValueError("invalid_phone")
    if not _PHONE_RE.match(phone):
        raise ValueError("invalid_phone")
    return phone


def hash_pin(pin: str) -> str:
    return hashlib.sha256(("poc-salt:" + pin).encode()).hexdigest()


def create_or_get_card(db: Session, restaurant: Restaurant, name: str, phone_raw: str, consent: bool) -> Card:
    if not consent:
        raise ValueError("consent_required")
    name = (name or "").strip()
    if not name:
        raise ValueError("name_required")
    phone = normalize_phone(phone_raw)
    customer = db.query(Customer).filter_by(restaurant_id=restaurant.id, phone=phone).first()
    if customer:
        card = db.query(Card).filter_by(customer_id=customer.id).first()
        if card:
            return card  # same phone joining twice gets the same card
    else:
        customer = Customer(restaurant_id=restaurant.id, name=name, phone=phone, consent_at=now())
        db.add(customer)
        db.flush()
    card = Card(restaurant_id=restaurant.id, customer_id=customer.id)
    db.add(card)
    db.commit()
    return card


def find_cards(db: Session, restaurant: Restaurant, q: str):
    q = (q or "").strip()
    if not q:
        return []
    cards = []
    by_serial = db.query(Card).filter_by(serial=q, restaurant_id=restaurant.id).first()
    if by_serial:
        return [by_serial]
    try:
        phone = normalize_phone(q)
        customer = db.query(Customer).filter_by(restaurant_id=restaurant.id, phone=phone).first()
        if customer:
            cards = db.query(Card).filter_by(customer_id=customer.id).all()
    except ValueError:
        # partial phone / name search
        like = f"%{q}%"
        customers = (db.query(Customer)
                     .filter(Customer.restaurant_id == restaurant.id)
                     .filter((Customer.phone.like(like)) | (Customer.name.ilike(like)))
                     .limit(10).all())
        for c in customers:
            cards += db.query(Card).filter_by(customer_id=c.id).all()
    return cards


def add_stamp(db: Session, card: Card, staff: StaffUser) -> dict:
    r = card.restaurant
    if r.min_hours_between_stamps and card.last_stamp_at:
        next_ok = card.last_stamp_at + timedelta(hours=r.min_hours_between_stamps)
        if now() < next_ok:
            mins = int((next_ok - now()).total_seconds() // 60) + 1
            raise RuleError("too_soon", mins=mins)
    card.stamps += 1
    unlocked = False
    if card.stamps >= r.stamps_per_reward:
        card.stamps -= r.stamps_per_reward
        card.rewards += 1
        unlocked = True
    card.last_stamp_at = now()
    card.updated_at = now()
    db.add(Visit(card_serial=card.serial, restaurant_id=r.id, kind="stamp", staff_id=staff.id))
    db.commit()
    return {"reward_unlocked": unlocked}


def redeem(db: Session, card: Card, staff: StaffUser) -> None:
    if card.rewards < 1:
        raise RuleError("no_reward")
    card.rewards -= 1
    card.updated_at = now()
    db.add(Visit(card_serial=card.serial, restaurant_id=card.restaurant_id, kind="redeem", staff_id=staff.id))
    db.commit()


def card_state(card: Card) -> dict:
    r = card.restaurant
    return {
        "serial": card.serial,
        "name": card.customer.name,
        "phone": card.customer.phone,
        "stamps": card.stamps,
        "goal": r.stamps_per_reward,
        "rewards": card.rewards,
        "reward_name": r.reward_name,
        "saved": card.wallet_saved_at is not None,
    }


def stats(db: Session, restaurant: Restaurant) -> dict:
    since = now() - timedelta(days=7)
    cards = db.query(Card).filter_by(restaurant_id=restaurant.id).all()
    visits = db.query(Visit).filter_by(restaurant_id=restaurant.id).all()
    stamp_counts = {}
    for v in visits:
        if v.kind == "stamp":
            stamp_counts[v.card_serial] = stamp_counts.get(v.card_serial, 0) + 1
    returning = sum(1 for n in stamp_counts.values() if n >= 2)
    per_day = {}
    for v in visits:
        if v.kind == "stamp" and v.at >= since:
            per_day[v.at.date().isoformat()] = per_day.get(v.at.date().isoformat(), 0) + 1
    return {
        "members": len(cards),
        "wallet_saved": sum(1 for c in cards if c.wallet_saved_at),
        "wallet_tapped": sum(1 for c in cards if c.wallet_type),
        "stamps_total": sum(1 for v in visits if v.kind == "stamp"),
        "stamps_7d": sum(per_day.values()),
        "rewards_redeemed": sum(1 for v in visits if v.kind == "redeem"),
        "returning_customers": returning,
        "returning_pct": round(100 * returning / len(cards)) if cards else 0,
        "per_day": sorted(per_day.items()),
    }


def record_wallet_event(db: Session, object_id: str, event: str) -> bool:
    """Google tells us a card was saved ("save") or removed ("del"). object_id = issuerId.serial"""
    if event not in ("save", "del") or "." not in object_id:
        return False
    serial = object_id.split(".", 1)[1]
    card = db.query(Card).filter_by(serial=serial).first()
    if not card:
        return False
    card.wallet_saved_at = now() if event == "save" else None
    db.add(WalletEvent(card_serial=serial, event=event))
    db.commit()
    return True
