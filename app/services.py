"""Business rules. Routes call these; they never touch wallet APIs directly."""
import hashlib
import re
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import Card, Customer, Restaurant, StaffUser, Visit, now

_PHONE_RE = re.compile(r"^\+201[0125]\d{8}$")


class RuleError(Exception):
    """A business rule stopped the action. The message is safe to show to staff."""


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
        raise ValueError("Please enter a valid Egyptian mobile number")
    if not _PHONE_RE.match(phone):
        raise ValueError("Please enter a valid Egyptian mobile number")
    return phone


def hash_pin(pin: str) -> str:
    return hashlib.sha256(("poc-salt:" + pin).encode()).hexdigest()


def create_or_get_card(db: Session, restaurant: Restaurant, name: str, phone_raw: str, consent: bool) -> Card:
    if not consent:
        raise ValueError("Consent is required to join")
    name = (name or "").strip()
    if not name:
        raise ValueError("Please enter your name")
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
            raise RuleError(f"Too soon: this card was stamped recently. Try again in about {mins} min.")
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
        raise RuleError("No reward available on this card yet.")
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
        "wallet_adds": sum(1 for c in cards if c.wallet_type),
        "stamps_total": sum(1 for v in visits if v.kind == "stamp"),
        "stamps_7d": sum(per_day.values()),
        "rewards_redeemed": sum(1 for v in visits if v.kind == "redeem"),
        "returning_customers": returning,
        "returning_pct": round(100 * returning / len(cards)) if cards else 0,
        "per_day": sorted(per_day.items()),
    }
