import io
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import qrcode
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app import assets, i18n, services
from app.config import settings
from app.db import SessionLocal, get_db, migrate
from app.models import Card, Restaurant, StaffUser, now
from app.seed import seed_demo
from app.wallet import get_provider

log = logging.getLogger("app")
BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate()
    if settings.SEED_DEMO:
        with SessionLocal() as db:
            seed_demo(db)
    yield


app = FastAPI(title="Loyalty Card POC", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY, same_site="lax", https_only=False)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ----------------------------------------------------------------- helpers
def wallet_button_url(lang: str):
    """Official 'Add to Google Wallet' button, if the team dropped the files in static/wallet-buttons/."""
    for ext in ("svg", "png"):
        if (BASE_DIR / "static" / "wallet-buttons" / f"{lang}.{ext}").exists():
            return f"/static/wallet-buttons/{lang}.{ext}"
    return None


def render(request: Request, name: str, ctx: dict | None = None, status_code: int = 200):
    lang = i18n.get_lang(request)
    other = "ar" if lang == "en" else "en"
    ctx = dict(ctx or {})
    r = ctx.get("r")
    rn = ""
    if isinstance(r, Restaurant):
        rn = r.name_ar if (lang == "ar" and r.name_ar) else r.name
    ctx.update(
        lang=lang, dir=i18n.direction(lang), other_lang=other, rn=rn,
        t=lambda key, **kw: i18n.t(key, lang, **kw),
        lang_url=str(request.url.include_query_params(lang=other)),
        wallet_button=wallet_button_url(lang),
    )
    resp = templates.TemplateResponse(request, name, ctx, status_code=status_code)
    if request.query_params.get("lang") in i18n.LANGS:
        resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="lax")
    return resp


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


def wallet_safely(action: str, card: Card, *args):
    """Wallet calls never block the cashier. Failures are logged and ignored."""
    try:
        getattr(get_provider(), action)(card, *args)
    except Exception:  # noqa: BLE001
        log.exception("wallet %s failed", action)


def png(data: bytes, cache=True) -> Response:
    headers = {"Cache-Control": "public, max-age=86400"} if cache else {}
    return Response(data, media_type="image/png", headers=headers)


def qr_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    qrcode.make(text, box_size=8, border=2).save(buf, format="PNG")
    return buf.getvalue()


@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    return render(request, "home.html", {"restaurants": db.query(Restaurant).all(), "mode": settings.WALLET_MODE})


# ----------------------------------------------------------------- customer
@app.get("/r/{slug}", response_class=HTMLResponse)
def join_page(slug: str, request: Request, db: Session = Depends(get_db)):
    return render(request, "join.html", {"r": get_restaurant(db, slug), "error": None, "form": {}})


@app.post("/r/{slug}/join")
def join(slug: str, request: Request, name: str = Form(""), phone: str = Form(""),
         consent: str = Form(""), db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    try:
        card = services.create_or_get_card(db, r, name, phone, consent == "on")
    except ValueError as e:
        lang = i18n.get_lang(request)
        return render(request, "join.html", {"r": r, "error": i18n.t(str(e), lang), "form": {"name": name, "phone": phone}},
                      status_code=400)
    return RedirectResponse(f"/card/{card.serial}?t={card.auth_token}", status_code=303)


@app.get("/r/{slug}/qr.png")
def qr_png(slug: str, db: Session = Depends(get_db)):
    get_restaurant(db, slug)
    return png(qr_bytes(f"{settings.BASE_URL}/r/{slug}"))


@app.get("/r/{slug}/poster", response_class=HTMLResponse)
def poster(slug: str, request: Request, db: Session = Depends(get_db)):
    return render(request, "poster.html", {"r": get_restaurant(db, slug)})


@app.get("/card/{serial}", response_class=HTMLResponse)
def card_page(serial: str, t: str, request: Request, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    return render(request, "card.html", {"c": services.card_state(card), "r": card.restaurant, "tok": t, "mode": settings.WALLET_MODE})


@app.get("/card/{serial}/qr.png")
def card_qr(serial: str, t: str, db: Session = Depends(get_db)):
    get_card_checked(db, serial, t)
    return png(qr_bytes(serial), cache=False)


@app.get("/api/card/{serial}/state")
def card_state_api(serial: str, t: str, db: Session = Depends(get_db)):
    return services.card_state(get_card_checked(db, serial, t))


@app.get("/google/{serial}")
def add_to_google(serial: str, t: str, request: Request, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    provider = get_provider()
    try:
        url = provider.add_link(card)
    except Exception as e:  # noqa: BLE001
        log.exception("could not create wallet link")
        return render(request, "error.html", {"r": card.restaurant, "detail": str(e), "back": f"/card/{serial}?t={t}"}, status_code=502)
    card.wallet_type = provider.name if provider.name == "google" else "mock"
    if provider.name == "mock":
        card.wallet_saved_at = now()
    db.commit()
    return RedirectResponse(url, status_code=303)


@app.get("/mock-wallet/{serial}", response_class=HTMLResponse)
def mock_wallet(serial: str, t: str, request: Request, db: Session = Depends(get_db)):
    card = get_card_checked(db, serial, t)
    return render(request, "mock_wallet.html", {"c": services.card_state(card), "r": card.restaurant, "tok": t})


@app.post("/google/callback/{secret}")
async def google_callback(secret: str, request: Request, db: Session = Depends(get_db)):
    """Google calls this when a customer saves or removes a card.
    POC security: the secret in the URL. Production should also verify Google's signature."""
    if secret != settings.callback_secret:
        raise HTTPException(403, "bad secret")
    try:
        body = await request.json()
        signed = body["signedMessage"]
        msg = json.loads(signed) if isinstance(signed, str) else signed
        services.record_wallet_event(db, msg["objectId"], msg["eventType"])
    except (ValueError, KeyError, TypeError):
        log.warning("unreadable Google callback")
    return {"ok": True}


# ----------------------------------------------------------------- generated wallet images (public, no personal data)
@app.get("/wallet-assets/{slug}/logo.png")
def asset_logo(slug: str, db: Session = Depends(get_db)):
    return png(assets.logo_png(get_restaurant(db, slug).brand_color))


@app.get("/wallet-assets/{slug}/hero.png")
def asset_hero(slug: str, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    return png(assets.hero_png(r.brand_color, r.name))


@app.get("/wallet-assets/{slug}/stamps/{stamps}-{goal}.png")
def asset_stamps(slug: str, stamps: int, goal: int, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    return png(assets.stamps_png(r.brand_color, stamps, goal))


# ----------------------------------------------------------------- staff
@app.get("/staff/{slug}", response_class=HTMLResponse)
def staff_page(slug: str, request: Request, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    sid = request.session.get("staff_id")
    staff = db.get(StaffUser, sid) if sid else None
    if not staff or staff.restaurant_id != r.id:
        return render(request, "staff_login.html", {"r": r, "error": None})
    return render(request, "staff.html", {"r": r, "staff": staff})


@app.post("/staff/{slug}/login")
def staff_login(slug: str, request: Request, pin: str = Form(""), next: str = Form(""), db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    staff = db.query(StaffUser).filter_by(restaurant_id=r.id, pin_hash=services.hash_pin(pin.strip())).first()
    if not staff:
        return render(request, "staff_login.html", {"r": r, "error": i18n.t("wrong_pin", i18n.get_lang(request)),
                                                    "owner": next == "owner"}, status_code=401)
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


def _rule_error(request: Request, e: services.RuleError, card: Card):
    msg = i18n.t(e.code, i18n.get_lang(request), **e.params)
    return JSONResponse({"ok": False, "error": msg, "card": services.card_state(card)}, status_code=409)


@app.get("/api/staff/lookup")
def staff_lookup(q: str, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    r = db.get(Restaurant, staff.restaurant_id)
    return [services.card_state(c) for c in services.find_cards(db, r, q)]


@app.post("/api/staff/stamp")
def staff_stamp(payload: dict, request: Request, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    card = _staff_card(db, staff, payload.get("serial", ""))
    try:
        result = services.add_stamp(db, card, staff)
    except services.RuleError as e:
        return _rule_error(request, e, card)
    wallet_safely("update", card)
    if result["reward_unlocked"]:
        r = card.restaurant
        wallet_safely("notify", card, f"{r.reward_name} unlocked",
                      f"Show this card at {r.name} to redeem. / اعرض بطاقتك في {r.name_ar or r.name} للاستلام.")
    return {"ok": True, "reward_unlocked": result["reward_unlocked"], "card": services.card_state(card)}


@app.post("/api/staff/redeem")
def staff_redeem(payload: dict, request: Request, staff: StaffUser = Depends(current_staff), db: Session = Depends(get_db)):
    card = _staff_card(db, staff, payload.get("serial", ""))
    try:
        services.redeem(db, card, staff)
    except services.RuleError as e:
        return _rule_error(request, e, card)
    wallet_safely("update", card)
    return {"ok": True, "card": services.card_state(card)}


# ----------------------------------------------------------------- owner
@app.get("/owner/{slug}", response_class=HTMLResponse)
def owner_page(slug: str, request: Request, db: Session = Depends(get_db)):
    r = get_restaurant(db, slug)
    sid = request.session.get("staff_id")
    staff = db.get(StaffUser, sid) if sid else None
    if not staff or staff.restaurant_id != r.id or staff.role != "owner":
        return render(request, "staff_login.html",
                      {"r": r, "error": i18n.t("owner_pin_required", i18n.get_lang(request)), "owner": True}, status_code=401)
    return render(request, "owner.html", {"r": r, "s": services.stats(db, r)})
