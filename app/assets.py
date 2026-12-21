"""Generated images for the wallet card: logo, banner and the stamp-progress strip.
Pure Pillow, no fonts required for the logo and stamps (shapes only)."""
import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

WHITE = (255, 255, 255)


def _rgb(hexcolor: str):
    h = (hexcolor or "#6F4E37").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (111, 78, 55)


def _darker(rgb, f=0.82):
    return tuple(int(c * f) for c in rgb)


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _cup(d: ImageDraw.ImageDraw, cx, cy, s, color, bg):
    """Coffee cup made of shapes. (cx, cy) = centre, s = overall width."""
    w = s
    x0, x1 = cx - w * 0.38, cx + w * 0.22
    y0, y1 = cy - w * 0.12, cy + w * 0.30
    d.rounded_rectangle((x0, y0, x1, y1), radius=w * 0.10, fill=color)
    d.ellipse((x1 - w * 0.10, cy - w * 0.04, x1 + w * 0.26, cy + w * 0.22), outline=color, width=int(w * 0.06))
    d.rounded_rectangle((cx - w * 0.50, y1 + w * 0.05, cx + w * 0.36, y1 + w * 0.10), radius=w * 0.03, fill=color)
    for dx in (-0.22, -0.08, 0.06):  # steam
        bx = cx + w * dx
        d.arc((bx - w * 0.04, y0 - w * 0.30, bx + w * 0.04, y0 - w * 0.12), 90, 270, fill=color, width=int(w * 0.035))
        d.arc((bx - w * 0.04, y0 - w * 0.20, bx + w * 0.04, y0 - w * 0.04), -90, 90, fill=color, width=int(w * 0.035))


@lru_cache(maxsize=32)
def logo_png(color: str) -> bytes:
    """660x660 square, full bleed brand color, cup inside the 15% safe margin (Google masks it to a circle)."""
    rgb = _rgb(color)
    img = Image.new("RGB", (660, 660), rgb)
    d = ImageDraw.Draw(img)
    _cup(d, 330, 340, 330, WHITE, rgb)
    return _png(img)


@lru_cache(maxsize=32)
def hero_png(color: str, name: str) -> bytes:
    """1032x336 banner (3:1)."""
    rgb = _rgb(color)
    img = Image.new("RGBA", (1032, 336), rgb + (255,))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    dark = _darker(rgb, 0.8) + (255,)
    od.ellipse((700, -140, 1180, 340), fill=dark)
    od.ellipse((820, 120, 1100, 400), fill=_darker(rgb, 0.7) + (255,))
    img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)
    _cup(d, 880, 190, 200, (255, 255, 255, 235), rgb)
    d.text((60, 120), (name or "Rewards")[:22], font=_font(84), fill=WHITE, anchor="lm")
    d.text((62, 205), "Rewards", font=_font(46), fill=(255, 255, 255, 200), anchor="lm")
    return _png(img.convert("RGB"))


def _star(d, cx, cy, r, fill):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=fill)


@lru_cache(maxsize=256)
def stamps_png(color: str, stamps: int, goal: int) -> bytes:
    """Stamp-progress strip: filled circles = stamps collected. Last circle shows a star (the reward)."""
    goal = max(1, min(goal, 20))
    stamps = max(0, min(stamps, goal))
    rgb = _rgb(color)
    rows = 1 if goal <= 6 else 2
    cols = math.ceil(goal / rows)
    W, dia = 1860, 190
    dia = min(dia, int(W / (cols + (cols + 1) * 0.25)))
    gap = (W - cols * dia) / (cols + 1)
    vgap = 56
    H = int(rows * dia + (rows + 1) * vgap)
    img = Image.new("RGBA", (W, H), rgb + (255,))
    d = ImageDraw.Draw(img)
    for i in range(goal):
        r, c = divmod(i, cols)
        cx = gap + c * (dia + gap) + dia / 2
        cy = vgap + r * (dia + vgap) + dia / 2
        box = (cx - dia / 2, cy - dia / 2, cx + dia / 2, cy + dia / 2)
        last = i == goal - 1
        if i < stamps:
            d.ellipse(box, fill=WHITE)
            if last:
                _star(d, cx, cy, dia * 0.34, rgb)
            else:
                k = dia * 0.22
                d.line([(cx - k, cy + k * 0.05), (cx - k * 0.25, cy + k * 0.8), (cx + k * 1.05, cy - k * 0.75)],
                       fill=rgb, width=int(dia * 0.11), joint="curve")
        else:
            d.ellipse(box, outline=(255, 255, 255, 170), width=int(dia * 0.06))
            if last:
                _star(d, cx, cy, dia * 0.30, (255, 255, 255, 190))
    return _png(img.convert("RGB"))
