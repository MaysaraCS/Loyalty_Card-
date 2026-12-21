from app.config import settings
from app.db import SessionLocal, migrate
from app.models import Restaurant, StaffUser
from app.services import hash_pin


def seed_demo(db):
    if db.query(Restaurant).first():
        return
    lat = float(settings.DEMO_LATITUDE) if settings.DEMO_LATITUDE else None
    lng = float(settings.DEMO_LONGITUDE) if settings.DEMO_LONGITUDE else None
    r = Restaurant(slug="demo-cafe", name="Demo Cafe", name_ar="مقهى تجريبي", brand_color="#6F4E37",
                   stamps_per_reward=6, reward_name="Free coffee",
                   offer_text="Collect 6 stamps, get a free coffee",
                   min_hours_between_stamps=0,  # 0 so the demo can stamp repeatedly
                   latitude=lat, longitude=lng)
    db.add(r)
    db.flush()
    db.add(StaffUser(restaurant_id=r.id, name="Cashier", pin_hash=hash_pin("1234"), role="staff"))
    db.add(StaffUser(restaurant_id=r.id, name="Owner", pin_hash=hash_pin("9999"), role="owner"))
    db.commit()


if __name__ == "__main__":
    migrate()
    with SessionLocal() as db:
        seed_demo(db)
    print("Seeded demo-cafe (staff PIN 1234, owner PIN 9999)")
