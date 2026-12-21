import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db import Base


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Restaurant(Base):
    """The tenant. Every other table points back to a restaurant."""
    __tablename__ = "restaurants"
    id = Column(Integer, primary_key=True)
    slug = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    brand_color = Column(String, default="#6F4E37")
    logo_url = Column(String, default="")
    stamps_per_reward = Column(Integer, default=10)
    reward_name = Column(String, default="Free coffee")
    offer_text = Column(String, default="")
    # Rule: minimum hours between two stamps on the same card (0 = off). Decision 11, open.
    min_hours_between_stamps = Column(Float, default=0.0)
    name_ar = Column(String, default="")          # Arabic display name (optional)
    latitude = Column(Float, nullable=True)        # for Google's nearby notification
    longitude = Column(Float, nullable=True)


class StaffUser(Base):
    __tablename__ = "staff"
    id = Column(Integer, primary_key=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String, nullable=False)
    pin_hash = Column(String, nullable=False)
    role = Column(String, default="staff")  # staff | owner


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("restaurant_id", "phone"),)
    id = Column(Integer, primary_key=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=False)  # normalized +20...
    consent_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=now)


class Card(Base):
    __tablename__ = "cards"
    serial = Column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    auth_token = Column(String, nullable=False, default=lambda: secrets.token_urlsafe(24))
    stamps = Column(Integer, default=0)
    rewards = Column(Integer, default=0)
    wallet_type = Column(String, nullable=True)  # google | mock | None
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now)
    last_stamp_at = Column(DateTime, nullable=True)
    wallet_saved_at = Column(DateTime, nullable=True)  # confirmed save (Google callback) or mock page
    customer = relationship("Customer")
    restaurant = relationship("Restaurant")


class Visit(Base):
    __tablename__ = "visits"
    id = Column(Integer, primary_key=True)
    card_serial = Column(String, ForeignKey("cards.serial"), nullable=False)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    kind = Column(String, nullable=False)  # stamp | redeem
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    at = Column(DateTime, default=now)


class WalletEvent(Base):
    """Save / delete events reported by Google (or by the demo wallet)."""
    __tablename__ = "wallet_events"
    id = Column(Integer, primary_key=True)
    card_serial = Column(String, ForeignKey("cards.serial"), nullable=False)
    event = Column(String, nullable=False)  # save | del
    at = Column(DateTime, default=now)
