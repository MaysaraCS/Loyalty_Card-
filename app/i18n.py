"""English + Arabic strings. Customer, staff and owner pages all use t(key)."""
from fastapi import Request

LANGS = ("en", "ar")

S = {
    # ---- customer
    "join_title": {"en": "{name} Rewards", "ar": "مكافآت {name}"},
    "join_offer": {"en": "Collect {goal} stamps, get: {reward}", "ar": "اجمع {goal} أختام واحصل على: {reward}"},
    "your_name": {"en": "Your name", "ar": "اسمك"},
    "mobile": {"en": "Mobile number", "ar": "رقم الموبايل"},
    "consent": {"en": "I agree to receive offers from {name} on WhatsApp and my wallet card.",
                "ar": "أوافق على استلام عروض {name} عبر واتساب وبطاقتي في المحفظة."},
    "get_card": {"en": "Get my card", "ar": "احصل على بطاقتي"},
    "no_app": {"en": "No app to download. Takes 30 seconds.", "ar": "بدون تحميل أي تطبيق. تستغرق ٣٠ ثانية."},
    "hi": {"en": "Hi {name}", "ar": "أهلاً {name}"},
    "stamps_word": {"en": "stamps", "ar": "أختام"},
    "rewards_ready": {"en": "{n} × {reward} ready", "ar": "جاهزة للاستلام: {n} × {reward}"},
    "more_to_go": {"en": "{n} more stamps to get: {reward}", "ar": "باقي {n} أختام لتحصل على: {reward}"},
    "more_to_go_one": {"en": "1 more stamp to get: {reward}", "ar": "باقي ختم واحد لتحصل على: {reward}"},
    "reward_banner": {"en": "Reward unlocked! Show this card to the cashier.", "ar": "تم فتح المكافأة! اعرض البطاقة للكاشير."},
    "add_wallet": {"en": "Add to Google Wallet", "ar": "إضافة إلى Google Wallet"},
    "demo_suffix": {"en": " (demo)", "ar": " (تجريبي)"},
    "saved_chip": {"en": "Saved in your wallet", "ar": "محفوظة في محفظتك"},
    "show_code": {"en": "Show this code to the cashier, or just say your phone number.",
                  "ar": "اعرض هذا الكود للكاشير، أو اذكر رقم موبايلك فقط."},
    "demo_banner": {"en": "Demo wallet. In production this is the real Google Wallet card. It refreshes by itself.",
                    "ar": "محفظة تجريبية. في النسخة الحقيقية تكون بطاقة Google Wallet الأصلية. تتحدث تلقائياً."},
    "poster_scan": {"en": "Scan to join our rewards", "ar": "امسح الكود وانضم لمكافآتنا"},
    "poster_sub": {"en": "Collect stamps. Get {reward}.", "ar": "اجمع الأختام واحصل على {reward}."},
    "poster_print": {"en": "Print", "ar": "طباعة"},
    "lang_label": {"en": "العربية", "ar": "English"},
    # ---- errors (codes raised by services)
    "invalid_phone": {"en": "Please enter a valid Egyptian mobile number", "ar": "من فضلك أدخل رقم موبايل مصري صحيح"},
    "name_required": {"en": "Please enter your name", "ar": "من فضلك أدخل اسمك"},
    "consent_required": {"en": "Please tick the consent box to join", "ar": "من فضلك وافق على الشروط للانضمام"},
    "too_soon": {"en": "Too soon: this card was stamped recently. Try again in about {mins} min.",
                 "ar": "بدري: تم ختم هذه البطاقة مؤخراً. حاول بعد حوالي {mins} دقيقة."},
    "no_reward": {"en": "No reward available on this card yet.", "ar": "لا توجد مكافأة متاحة على هذه البطاقة بعد."},
    # ---- staff
    "staff_login": {"en": "Staff login", "ar": "دخول الموظفين"},
    "owner_login": {"en": "Owner login", "ar": "دخول المالك"},
    "pin": {"en": "PIN", "ar": "الرقم السري"},
    "login": {"en": "Log in", "ar": "دخول"},
    "logout": {"en": "Log out", "ar": "خروج"},
    "wrong_pin": {"en": "Wrong PIN", "ar": "الرقم السري غير صحيح"},
    "owner_pin_required": {"en": "Owner PIN required", "ar": "مطلوب الرقم السري للمالك"},
    "cashier": {"en": "Cashier: {name}", "ar": "الكاشير: {name}"},
    "find_label": {"en": "Customer phone or card code", "ar": "رقم موبايل العميل أو كود البطاقة"},
    "find_btn": {"en": "Find customer", "ar": "بحث"},
    "scan_btn": {"en": "Scan card with camera", "ar": "مسح البطاقة بالكاميرا"},
    "stop_scan": {"en": "Stop scanning", "ar": "إيقاف المسح"},
    "plus_stamp": {"en": "+1 Stamp", "ar": "+1 ختم"},
    "redeem": {"en": "Redeem", "ar": "استلام المكافأة"},
    "stamp_added": {"en": "Stamp added", "ar": "تمت إضافة ختم"},
    "stamp_reward": {"en": "Stamp added. Reward unlocked!", "ar": "تمت إضافة ختم. تم فتح المكافأة!"},
    "redeemed": {"en": "Reward redeemed", "ar": "تم استلام المكافأة"},
    "no_customer": {"en": "No customer found", "ar": "لم يتم العثور على العميل"},
    "redeem_hint": {"en": "Redeem unlocks at {goal} stamps", "ar": "الاستلام يتاح عند {goal} أختام"},
    "scan_error": {"en": "Camera not available. Camera scanning needs https (or localhost). Type the phone number instead.",
                   "ar": "الكاميرا غير متاحة. المسح بالكاميرا يحتاج https. اكتب رقم الموبايل بدلاً من ذلك."},
    "something_wrong": {"en": "Something went wrong", "ar": "حدث خطأ ما"},
    # ---- owner
    "owner_title": {"en": "Is the program bringing people back?", "ar": "هل البرنامج يعيد العملاء؟"},
    "st_members": {"en": "Members", "ar": "الأعضاء"},
    "st_returning": {"en": "Came back (2+ visits)", "ar": "عادوا (زيارتان أو أكثر)"},
    "st_stamps7": {"en": "Stamps, last 7 days", "ar": "أختام آخر ٧ أيام"},
    "st_redeemed": {"en": "Rewards redeemed", "ar": "مكافآت تم استلامها"},
    "st_wallet": {"en": "Cards saved in wallet", "ar": "بطاقات محفوظة في المحفظة"},
    "st_tapped": {"en": "Tapped Add: {n}", "ar": "ضغطوا إضافة: {n}"},
    "st_total": {"en": "Stamps in total", "ar": "إجمالي الأختام"},
    "st_perday": {"en": "Stamps per day", "ar": "الأختام يومياً"},
    "st_none": {"en": "No stamps yet.", "ar": "لا توجد أختام بعد."},
}


def t(key: str, lang: str = "en", **kw) -> str:
    entry = S.get(key)
    if not entry:
        return key
    text = entry.get(lang) or entry["en"]
    return text.format(**kw) if kw else text


def direction(lang: str) -> str:
    return "rtl" if lang == "ar" else "ltr"


def get_lang(request: Request) -> str:
    q = request.query_params.get("lang")
    if q in LANGS:
        return q
    c = request.cookies.get("lang")
    if c in LANGS:
        return c
    accept = (request.headers.get("accept-language") or "").lower()
    return "ar" if accept.startswith("ar") else "en"
