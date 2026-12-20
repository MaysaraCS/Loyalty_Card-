import io
from contextlib import asynccontextmanager
from pathlib import Path

import qrcode
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app import services
from app.config import settings
from app.db import Base, SessionLocal, engine, get_db
from app.models import Card, Restaurant, StaffUser
from app.seed import seed_demo
from app.wallet import get_provider

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    if settings.SEED_DEMO:
        with SessionLocal() as db:
            seed_demo(db)
    yield


app = FastAPI(title="Loyalty Card POC", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY, same_site="lax", https_only=False)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ----------------------------------------------------------------- helpers
def get_restaurant(db: Session, slug: str) -> Restaurant:
    r = db.query(Restaurant).filter_by(slug=slug).first()
    if not r:
        raise HTTPException(404, "Cafe not found")
    return r


def get_card_checked(db: Session, serial: str, token: str) -> Card:
    card = db.query(Card).filter_by(serial=serial).first()
    if not card or not token or card.auth_token != token:
        raise HTTPException(404, "Card not found")
    return card


def current_staff(request: Request, db: Session = Depends(get_db)) -> StaffUser:
    sid = request.session.get("staff_id")
    staff = db.get(StaffUser, sid) if sid else None
    if not staff:
        raise HTTPException(401, "Please log in")
    return staff


def push_update(card: Card):
    """Tell the wallet about the new numbers. A wallet failure never blocks the cashier."""
    try:
        get_provider().update(card)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger("wallet").exception("wallet update failed")


@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "home.html", {"restaurants": db.query(Restaurant).all(), "mode": settings.WALLET_MODE})


# ----------------------------------------------------------------- customer
@app.get("/r/{slug}", response_class=HTMLResponse)
def join_page(slug: str, request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, "join.html", {"r": get_restaurant(db, slug), "error": None, "form": {}})


@app.post("/r/{slug}/join")
def join(slug: str, request: Request, name: str = Form(""), phone: str = Form(""),
         consent: str = Form(""), db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    try:
        card = services.create_or_get_card(db, r, name, phone, consent == "on")
    except ValueError as e:
        return templates.TemplateResponse(request, "join.html",
                                          {"r": r, "error": str(e), "form": {"name": name, "phone": phone}},
                                          status_code=400)
    return RedirectResponse(f"/card/{card.serial}?t={card.auth_token}", status_code=303)


@app.get("/r/{slug}/qr.png")
def qr_png(slug: str, db: Session = Depends(get_db)):
    get_restaurant(db, slug)
    img = qrcode.make(f"{settings.BASE_URL}/r/{slug}")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")


@app.get("/card/{serial}", response_class=HTMLResponse)
def card_page(serial: str, t: str, request: Request, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    return templates.TemplateResponse(request, "card.html", {"c": services.card_state(card), "r": card.restaurant, "t": t, "mode": settings.WALLET_MODE})


@app.get("/api/card/{serial}/state")
def card_state_api(serial: str, t: str, db: Session = Depends(get_db)):
    return services.card_state(get_card_checked(db, serial, t))


@app.get("/google/{serial}")
def add_to_google(serial: str, t: str, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    provider = get_provider()
    try:
        url = provider.add_link(card)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Could not create the wallet card: {e}")
    card.wallet_type = "google" if provider.name == "google" else "mock"
    db.commit()
    return RedirectResponse(url, status_code=303)


@app.get("/mock-wallet/{serial}", response_class=HTMLResponse)
def mock_wallet(serial: str, t: str, request: Request, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    return templates.TemplateResponse(request, "mock_wallet.html", {"c": services.card_state(card), "r": card.restaurant, "t": t})


# ----------------------------------------------------------------- staff
@app.get("/staff/{slug}", response_class=HTMLResponse)
def staff_page(slug: str, request: Request, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    sid = request.session.get("staff_id")
    staff = db.get(StaffUser, sid) if sid else None
    if not staff or staff.restaurant_id != r.id:
        return templates.TemplateResponse(request, "staff_login.html", {"r": r, "error": None})
    return templates.TemplateResponse(request, "staff.html", {"r": r, "staff": staff})


@app.post("/staff/{slug}/login")
def staff_login(slug: str, request: Request, pin: str = Form(""), next: str = Form(""), db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    staff = db.query(StaffUser).filter_by(restaurant_id=r.id, pin_hash=services.hash_pin(pin.strip())).first()
    if not staff:
        return templates.TemplateResponse(request, "staff_login.html", {"r": r, "error": "Wrong PIN"}, status_code=401)
    request.session["staff_id"] = staff.id
    return RedirectResponse(f"/owner/{slug}" if next == "owner" else f"/staff/{slug}", status_code=303)


@app.post("/staff/{slug}/logout")
def staff_logout(slug: str, request: Request):
    request.session.clear()
    return RedirectResponse(f"/staff/{slug}", status_code=303)


def _staff_card(db: Session, staff: StaffUser, serial: str) -> Card:
    card = db.query(Card).filter_by(serial=serial, restaurant_id=staff.restaurant_id).first()
    if not card:
        raise HTTPException(404, "Card not found")
    return card


@app.get("/api/staff/lookup")
def staff_lookup(q: str, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    r = db.get(Restaurant, staff.restaurant_id)
    return [services.card_state(c) for c in services.find_cards(db, r, q)]


@app.post("/api/staff/stamp")
def staff_stamp(payload: dict, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    card = _staff_card(db, staff, payload.get("serial", ""))
    try:
        result = services.add_stamp(db, card, staff)
    except services.RuleError as e:
        return JSONResponse({"ok": False, "error": str(e), "card": services.card_state(card)}, status_code=409)
    push_update(card)
    return {"ok": True, "reward_unlocked": result["reward_unlocked"], "card": services.card_state(card)}


@app.post("/api/staff/redeem")
def staff_redeem(payload: dict, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    card = _staff_card(db, staff, payload.get("serial", ""))
    try:
        services.redeem(db, card, staff)
    except services.RuleError as e:
        return JSONResponse({"ok": False, "error": str(e), "card": services.card_state(card)}, status_code=409)
    push_update(card)
    return {"ok": True, "card": services.card_state(card)}


# ----------------------------------------------------------------- owner
@app.get("/owner/{slug}", response_class=HTMLResponse)
def owner_page(slug: str, request: Request, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    sid = request.session.get("staff_id")
    staff = db.get(StaffUser, sid) if sid else None
    if not staff or staff.restaurant_id != r.id or staff.role != "owner":
        return templates.TemplateResponse(request, "staff_login.html", {"r": r, "error": "Owner PIN required", "owner": True}, status_code=401)
    return templates.TemplateResponse(request, "owner.html", {"r": r, "s": services.stats(db, r)})
