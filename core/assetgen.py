# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Generates the default logo, banner and the gradient purple emoji icons with Pillow.
Replace assets/logo.png, assets/banner.png or assets/emojis/*.png with your own art any time.
(Delete the matching emoji under Developer Portal > Emojis to re-upload a changed icon.)"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ASSETS = Path(__file__).resolve().parent.parent / "assets"
N, S = 128, 4  # emoji size, supersampling


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def P(*pts):
    return [(x * S, y * S) for x, y in pts]


def B(x0, y0, x1, y1):
    return [x0 * S, y0 * S, x1 * S, y1 * S]


def _grad(w, h, top=(200, 130, 255), bottom=(124, 58, 237)):
    g = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), bottom), Image.new("RGB", (w, h), top), g)


def _icon(draw_fn) -> Image.Image:
    mask = Image.new("L", (N * S, N * S), 0)
    draw_fn(ImageDraw.Draw(mask))
    img = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0))
    img.paste(_grad(N * S, N * S), (0, 0), mask)
    return img.resize((N, N), Image.LANCZOS)


def home(d):
    d.polygon(P((64, 10), (6, 64), (24, 64), (24, 116), (104, 116), (104, 64), (122, 64)), fill=255)
    d.rounded_rectangle(B(52, 78, 76, 116), radius=5 * S, fill=0)


def music(d):
    d.ellipse(B(14, 84, 52, 114), fill=255)
    d.ellipse(B(72, 70, 110, 100), fill=255)
    d.rectangle(B(44, 28, 53, 100), fill=255)
    d.rectangle(B(101, 14, 110, 86), fill=255)
    d.polygon(P((44, 28), (110, 12), (110, 36), (44, 52)), fill=255)


def ai(d):
    d.rounded_rectangle(B(14, 36, 114, 114), radius=28 * S, fill=255)
    d.rectangle(B(60, 16, 68, 36), fill=255)
    d.ellipse(B(52, 6, 76, 28), fill=255)
    d.rounded_rectangle(B(2, 60, 14, 90), radius=5 * S, fill=255)
    d.rounded_rectangle(B(114, 60, 126, 90), radius=5 * S, fill=255)
    d.rounded_rectangle(B(28, 56, 100, 94), radius=16 * S, fill=0)
    d.ellipse(B(40, 68, 56, 84), fill=255)
    d.ellipse(B(72, 68, 88, 84), fill=255)


def utility(d):
    d.line(P((28, 102), (82, 48)), fill=255, width=22 * S)
    d.ellipse(B(16, 90, 44, 118), fill=255)
    d.ellipse(B(62, 8, 118, 64), fill=255)
    d.ellipse(B(86, 14, 112, 40), fill=0)
    d.polygon(P((98, 27), (130, 6), (130, 48)), fill=0)


def moderation(d):
    d.polygon(P((64, 8), (114, 26), (114, 64), (64, 120), (14, 64), (14, 26)), fill=255)
    d.line(P((40, 62), (58, 80), (90, 44)), fill=0, width=11 * S, joint="curve")


def giveaway(d):
    d.polygon(P((8, 120), (34, 46), (84, 96)), fill=255)
    d.line(P((60, 40), (76, 18)), fill=255, width=7 * S)
    d.line(P((82, 60), (112, 50)), fill=255, width=7 * S)
    d.line(P((84, 34), (104, 12)), fill=255, width=7 * S)
    d.ellipse(B(96, 72, 110, 86), fill=255)
    d.ellipse(B(46, 12, 60, 26), fill=255)
    d.line(P((24, 80), (44, 100)), fill=0, width=5 * S)


def tracker(d):
    d.ellipse(B(12, 22, 116, 126), fill=255)
    d.ellipse(B(28, 38, 100, 110), fill=0)
    d.rounded_rectangle(B(52, 4, 76, 22), radius=4 * S, fill=255)
    d.line(P((64, 76), (64, 52)), fill=255, width=9 * S)
    d.line(P((64, 76), (82, 86)), fill=255, width=9 * S)
    d.ellipse(B(54, 66, 74, 86), fill=255)


def prefix(d):
    d.line(P((34, 94), (92, 36)), fill=255, width=16 * S)
    d.polygon(P((82, 22), (106, 8), (122, 24), (106, 46), (94, 40)), fill=255)
    d.ellipse(B(6, 80, 52, 124), fill=255)


def counting(d):
    d.polygon(P((30, 12), (98, 12), (92, 66), (78, 84), (50, 84), (36, 66)), fill=255)
    d.arc(B(4, 20, 40, 62), 90, 270, fill=255, width=9 * S)
    d.arc(B(88, 20, 124, 62), 270, 90, fill=255, width=9 * S)
    d.rectangle(B(57, 84, 71, 102), fill=255)
    d.rounded_rectangle(B(34, 102, 94, 118), radius=5 * S, fill=255)


def backup(d):
    d.ellipse(B(18, 8, 110, 40), fill=255)
    d.rectangle(B(18, 24, 110, 104), fill=255)
    d.ellipse(B(18, 88, 110, 120), fill=255)
    for y in (46, 74):
        d.arc(B(18, y - 16, 110, y + 16), 0, 180, fill=0, width=6 * S)


def template(d):
    d.rounded_rectangle(B(8, 14, 120, 114), radius=14 * S, fill=255)
    d.rectangle(B(8, 40, 120, 46), fill=0)
    d.rectangle(B(22, 58, 52, 100), fill=0)
    d.rounded_rectangle(B(64, 58, 106, 76), radius=4 * S, fill=0)
    d.rounded_rectangle(B(64, 86, 106, 100), radius=4 * S, fill=0)


def restore(d):
    d.arc(B(16, 16, 112, 112), 30, 320, fill=255, width=16 * S)
    d.polygon(P((84, 4), (124, 34), (82, 52)), fill=255)
    d.polygon(P((50, 52), (50, 76), (76, 64)), fill=255)


def listing(d):
    for y in (22, 54, 86):
        d.ellipse(B(8, y, 32, y + 24), fill=255)
        d.rounded_rectangle(B(44, y + 3, 120, y + 21), radius=8 * S, fill=255)


def link(d):
    d.rounded_rectangle(B(4, 36, 76, 92), radius=28 * S, outline=255, width=14 * S)
    d.rounded_rectangle(B(52, 36, 124, 92), radius=28 * S, outline=255, width=14 * S)


def success(d):
    d.ellipse(B(6, 6, 122, 122), fill=255)
    d.line(P((34, 66), (56, 88), (96, 42)), fill=0, width=13 * S, joint="curve")


def error(d):
    d.ellipse(B(6, 6, 122, 122), fill=255)
    d.line(P((42, 42), (86, 86)), fill=0, width=13 * S)
    d.line(P((86, 42), (42, 86)), fill=0, width=13 * S)


def warn(d):
    d.polygon(P((64, 6), (124, 114), (4, 114)), fill=255)
    d.rounded_rectangle(B(57, 44, 71, 80), radius=6 * S, fill=0)
    d.ellipse(B(56, 88, 72, 104), fill=0)


def antinuke(d):
    d.polygon(P((64, 8), (114, 26), (114, 64), (64, 120), (14, 64), (14, 26)), fill=255)
    cx, cy, R, r = 64, 60, 30, 12
    import math
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        rad = R if i % 2 == 0 else r
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(P(*pts), fill=0)


def ticket(d):
    d.rounded_rectangle(B(6, 30, 122, 98), radius=12 * S, fill=255)
    d.ellipse(B(-8, 52, 20, 76), fill=0)
    d.ellipse(B(108, 52, 136, 76), fill=0)
    d.rounded_rectangle(B(30, 46, 98, 82), radius=6 * S, fill=0)
    d.rounded_rectangle(B(38, 54, 90, 74), radius=4 * S, fill=255)


def actions(d):
    d.ellipse(B(6, 14, 70, 78), fill=255)
    d.ellipse(B(58, 14, 122, 78), fill=255)
    d.polygon(P((10, 56), (118, 56), (64, 120)), fill=255)


ICONS = dict(home=home, music=music, ai=ai, utility=utility, moderation=moderation,
             giveaway=giveaway, tracker=tracker, prefix=prefix, counting=counting,
             antinuke=antinuke, ticket=ticket, actions=actions,
             backup=backup, template=template, restore=restore, list=listing, link=link,
             success=success, error=error, warn=warn)


def _badge(text: str, color) -> Image.Image:
    img = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(B(0, 30, 128, 98), radius=34 * S, fill=color)
    d.text((64 * S, 64 * S), text, font=_font(40 * S), fill="white", anchor="mm")
    return img.resize((N, N), Image.LANCZOS)


def _logo() -> Image.Image:
    size = 256
    mask = Image.new("L", (size * S, size * S), 0)
    d = ImageDraw.Draw(mask)
    k = S
    d.ellipse([24 * k, 24 * k, 232 * k, 232 * k], outline=255, width=16 * k)
    d.text((128 * k, 132 * k), "Z", font=_font(150 * k), fill=255, anchor="mm")
    img = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    img.paste(_grad(size * S, size * S, (216, 180, 254), (124, 58, 237)), (0, 0), mask)
    glow = img.filter(ImageFilter.GaussianBlur(10 * k))
    out = Image.alpha_composite(glow, img)
    return out.resize((size, size), Image.LANCZOS)


def _banner() -> Image.Image:
    w, h = 1000, 260
    base = Image.new("RGB", (w, h))
    px = base.load()
    for x in range(w):
        t = x / w
        for y in range(h):
            v = y / h
            px[x, y] = (int(28 + 115 * t * (1 - 0.4 * v)), int(10 + 42 * t * (1 - v)), int(55 + 175 * t * (1 - 0.3 * v)))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([380, 20, 800, 330], fill=(168, 85, 247))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    base = Image.blend(base, Image.composite(glow, base, glow.convert("L")), 0.7)
    d = ImageDraw.Draw(base)
    d.text((w - 70, h - 80), "ZarKs", font=_font(90), fill=(216, 180, 254), anchor="rd")
    d.text((w - 74, h - 28), "Ultimate", font=_font(34), fill=(192, 132, 252), anchor="rd")
    return base


def ensure() -> None:
    (ASSETS / "emojis").mkdir(parents=True, exist_ok=True)
    for name, fn in ICONS.items():
        p = ASSETS / "emojis" / f"{name}.png"
        if not p.exists():
            _icon(fn).save(p)
    for name, text, col in (("new", "NEW", (147, 51, 234)), ("soon", "SOON", (168, 85, 247))):
        p = ASSETS / "emojis" / f"{name}.png"
        if not p.exists():
            _badge(text, col).save(p)
    if not (ASSETS / "logo.png").exists():
        _logo().save(ASSETS / "logo.png")
    if not (ASSETS / "banner.png").exists():
        _banner().save(ASSETS / "banner.png")


if __name__ == "__main__":
    ensure()
    print("assets generated in", ASSETS)

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */
