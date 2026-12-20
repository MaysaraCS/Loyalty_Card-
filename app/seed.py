from app.db import Base, SessionLocal, engine
from app.models import Restaurant, StaffUser
from app.services import hash_pin


def seed_demo(db):
    if db.query(Restaurant).first():
        return
    r = Restaurant(slug="demo-cafe", name="Demo Cafe", brand_color="#6F4E37",
                   stamps_per_reward=10, reward_name="Free coffee",
                   offer_text="Buy 10 coffees, get the 11th free",
                   min_hours_between_stamps=0)  # 0 so the demo can stamp repeatedly
    db.add(r)
    db.flush()
    db.add(StaffUser(restaurant_id=r.id, name="Cashier", pin_hash=hash_pin("1234"), role="staff"))
    db.add(StaffUser(restaurant_id=r.id, name="Owner", pin_hash=hash_pin("9999"), role="owner"))
    db.commit()


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_demo(db)
    print("Seeded demo-cafe (staff PIN 1234, owner PIN 9999)")
