"""Fight Motion - brand artwork generator (Pillow).

Produces the textures used inside the 3D arena (cage banner, wall neon sign,
post pads, apparel prints) and the logo files used by the 2D overlays.
All artwork is drawn from config/brand.json, so the brand is editable in one
place.  If brand.json points logo_mark / logo_wordmark at real PNG files,
those are used instead of the generated marks.
"""
import json
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_brand(overrides=None):
    with open(os.path.join(ROOT, "config", "brand.json"), "r", encoding="utf-8-sig") as fh:
        brand = json.load(fh)
    if overrides:
        brand = _merge(brand, overrides)
    return brand


def _merge(a, b):
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def rgb(hexstr, alpha=255):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def font(brand, key, size):
    path = brand["fonts"].get(key, "")
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    for cand in (full, r"C:\Windows\Fonts\impact.ttf", r"C:\Windows\Fonts\arialbd.ttf"):
        if os.path.exists(cand):
            return ImageFont.truetype(cand, int(size))
    return ImageFont.load_default()


def _brand_file(brand, key):
    """Path of an artwork file named in the brand (absolute, or relative to the project folder), if it exists."""
    path = brand.get(key)
    if not path:
        return None
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    return full if os.path.exists(full) else None


def tint(im, color):
    """The same artwork in one flat colour (keeps the transparency)."""
    flat = Image.new("RGBA", im.size, tuple(color[:3]) + (255,))
    flat.putalpha(im.getchannel("A"))
    return flat


def text_size(draw, text, fnt, spacing=0):
    if spacing:
        w = sum(draw.textlength(ch, font=fnt) + spacing for ch in text) - spacing
        box = draw.textbbox((0, 0), text, font=fnt)
        return int(w), box[3] - box[1], box[1]
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0], box[3] - box[1], box[1]


def draw_text(draw, xy, text, fnt, fill, spacing=0):
    if not spacing:
        draw.text(xy, text, font=fnt, fill=fill)
        return
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing


def wordmark(brand, height=200, stacked=False, pad=20, white=None, red=None):
    """FIGHT (white) MOTION (red) italic wordmark on transparency."""
    art = _brand_file(brand, "logo_wordmark")
    if art:
        im = Image.open(art).convert("RGBA")
        return im.resize((int(im.width * height / im.height), height), Image.LANCZOS)
    white = white or rgb(brand["colors"]["white"])
    red = red or rgb(brand["colors"]["red"])
    fnt = font(brand, "heavy", height)
    a, b = brand["name_primary"], brand["name_secondary"]
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    wa, ha, oa = text_size(probe, a, fnt)
    wb, hb, ob = text_size(probe, b, fnt)
    gap = int(height * 0.04)
    im = Image.new("RGBA", (wa + wb + gap + pad * 2 + int(height * 0.2), max(ha, hb) + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((pad, pad - oa), a, font=fnt, fill=white)
    d.text((pad + wa + gap, pad - ob), b, font=fnt, fill=red)
    return im.crop(im.getbbox())


def logo_mark(brand, size=512, glow=False):
    """Italic 'FM' monogram with speed slashes."""
    art = _brand_file(brand, "logo_mark")
    if art:
        im = Image.open(art).convert("RGBA")
        k = size / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        if glow:
            pad = int(size * 0.12)
            canvas = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
            canvas.alpha_composite(im, (pad, pad))
            im = Image.alpha_composite(canvas.filter(ImageFilter.GaussianBlur(size * 0.03)), canvas)
        return im
    red, white = rgb(brand["colors"]["red"]), rgb(brand["colors"]["white"])
    letters = (brand["name_primary"][:1] + brand["name_secondary"][:1]) or "FM"
    fnt = font(brand, "heavy", int(size * 0.92))
    W, Hh = int(size * 1.45), size
    layer = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w0 = d.textlength(letters[0], font=fnt)
    box = d.textbbox((0, 0), letters, font=fnt)
    x = (W - (box[2] - box[0])) // 2 - box[0]
    y = (Hh - (box[3] - box[1])) // 2 - box[1]
    d.text((x, y), letters[0], font=fnt, fill=white)
    d.text((x + w0 - int(size * 0.02), y), letters[1:], font=fnt, fill=red)
    # speed slashes cut through the letters
    cut = Image.new("L", (W, Hh), 255)
    cd = ImageDraw.Draw(cut)
    for i, yy in enumerate((0.36, 0.56)):
        y0 = int(Hh * yy)
        th = int(size * (0.022 if i == 0 else 0.016))
        cd.polygon([(0, y0 + int(size * 0.11)), (W, y0 - int(size * 0.11)), (W, y0 - int(size * 0.11) + th),
                    (0, y0 + int(size * 0.11) + th)], fill=0)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), cut))
    # trailing brush streaks on the left
    streak = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(streak)
    for i, (yy, ln) in enumerate(((0.30, 0.20), (0.47, 0.28), (0.66, 0.17))):
        y0 = int(Hh * yy)
        x1 = x + int(size * 0.03)
        sd.polygon([(x1 - int(size * ln), y0 + int(size * 0.035)), (x1, y0), (x1, y0 + int(size * 0.03)),
                    (x1 - int(size * ln) + 6, y0 + int(size * 0.05))], fill=red)
    out = Image.alpha_composite(streak, layer)
    if glow:
        g = out.filter(ImageFilter.GaussianBlur(size * 0.03))
        out = Image.alpha_composite(g, out)
    return out.crop(out.getbbox())


def _fit(im, max_w, max_h):
    k = min(max_w / im.width, max_h / im.height)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)


def banner_main(brand, size=(2048, 720)):
    """Cage banner: wordmark + tagline on black vinyl."""
    W, Hh = size
    im = Image.new("RGBA", size, (7, 7, 9, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 10], fill=rgb(brand["colors"]["red"]))
    d.rectangle([0, Hh - 10, W, Hh], fill=rgb(brand["colors"]["red"]))
    wm = _fit(wordmark(brand, 400), W * 0.74, Hh * 0.42)
    im.alpha_composite(wm, ((W - wm.width) // 2, int(Hh * 0.2)))
    fnt = font(brand, "small", Hh * 0.085)
    parts = brand.get("tagline", [])
    sp = int(Hh * 0.03)
    widths = [text_size(d, p, fnt, sp)[0] for p in parts]
    gap = int(W * 0.06)
    total = sum(widths) + gap * (len(parts) - 1)
    x = (W - total) // 2
    y = int(Hh * 0.72)
    for i, p in enumerate(parts):
        draw_text(d, (x, y), p, fnt, (230, 230, 232, 255), sp)
        x += widths[i]
        if i < len(parts) - 1:
            d.line([(x + gap * 0.42, y + Hh * 0.085), (x + gap * 0.62, y + Hh * 0.015)],
                   fill=rgb(brand["colors"]["red"]), width=5)
        x += gap
    return im


def banner_post(brand, size=(256, 1536)):
    """Vertical post pad print."""
    W, Hh = size
    im = Image.new("RGBA", size, (8, 8, 10, 255))
    wm = wordmark(brand, 150)
    wm = _fit(wm, Hh * 0.62, W * 0.5).rotate(90, expand=True)
    im.alpha_composite(wm, ((W - wm.width) // 2, int(Hh * 0.3)))
    mark = _fit(logo_mark(brand, 256), W * 0.62, W * 0.62)
    im.alpha_composite(mark, ((W - mark.width) // 2, int(Hh * 0.1)))
    return im


def _sleeve_bands(d, s, brand, red):
    """Red bands at the outer edge of the projection = the shoulders and sleeves.
    character.sleeve_bands in the brand file: 1.0 = wide bands, 0 = plain black sleeves."""
    k = float(brand["character"].get("sleeve_bands", 1.0))
    if k > 0:
        d.rectangle([0, 0, s * 0.045 * k, s], fill=red)
        d.rectangle([s * (1 - 0.045 * k), 0, s, s], fill=red)


def _slash(d, s, x0, y0, x1, y1, w, fill):
    """Brush slash: a thin blade from (x0, y0) to (x1, y1), widest in the middle (all in 0-1 texture units)."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1e-6
    nx, ny = -dy / ln * w * 0.5, dx / ln * w * 0.5
    mx, my = x0 + dx * 0.42, y0 + dy * 0.42
    d.polygon([(x0 * s, y0 * s), ((mx + nx) * s, (my + ny) * s), (x1 * s, y1 * s), ((mx - nx) * s, (my - ny) * s)], fill=fill)


def _slashes(d, s, items, red, mirror=False):
    dark = (int(red[0] * 0.55), int(red[1] * 0.5), int(red[2] * 0.5), 255)
    for i, (x0, y0, x1, y1, w) in enumerate(items):
        if mirror:
            x0, x1 = 1 - x0, 1 - x1
        _slash(d, s, x0, y0, x1, y1, w, dark if i % 3 == 2 else red)


def _cloth(brand, size):
    return Image.new("RGBA", (size, size), rgb(brand["character"]["gear_primary"]))


SHIRT_ART = {"mark_y": 0.27, "word_y": 0.40, "word_w": 0.40, "mark_w": 0.085}


def apparel_front(brand, size=2048):
    """Shirt artwork, projected front-on (u = left-right across the sleeves, v = top-bottom).
    character.shirt_art in the brand file places the prints: chest centre height and width as fractions."""
    c = brand["character"]
    art = dict(SHIRT_ART, **c.get("shirt_art", {}))
    red = rgb(c["gear_accent"])
    im = _cloth(brand, size)
    d = ImageDraw.Draw(im)
    s = size
    # rib slashes (both sides, not symmetric), a short one on the wearer's left chest, sleeve hems
    _slashes(d, s, [(0.60, 0.80, 0.69, 0.52, 0.012), (0.63, 0.88, 0.70, 0.64, 0.009), (0.585, 0.93, 0.64, 0.76, 0.007),
                    (0.57, 0.66, 0.66, 0.54, 0.006), (0.62, 0.30, 0.68, 0.275, 0.006),
                    (0.40, 0.83, 0.335, 0.60, 0.011), (0.37, 0.90, 0.315, 0.70, 0.008), (0.415, 0.94, 0.37, 0.80, 0.006),
                    (0.16, 0.55, 0.10, 0.40, 0.012), (0.84, 0.55, 0.90, 0.40, 0.012),
                    (0.20, 0.56, 0.15, 0.45, 0.007), (0.80, 0.56, 0.85, 0.45, 0.007)], red)
    mark = _fit(logo_mark(brand, 512), s * art["mark_w"], s * art["mark_w"])
    im.alpha_composite(mark, (int(s * 0.5 - mark.width / 2), int(s * art["mark_y"] - mark.height / 2)))
    wm = _fit(wordmark(brand, 260), s * art["word_w"], s * 0.08)
    im.alpha_composite(wm, (int(s * 0.5 - wm.width / 2), int(s * art["word_y"] - wm.height / 2)))
    _sleeve_bands(d, s, brand, red)
    return im


def apparel_back(brand, size=2048):
    c = brand["character"]
    art = dict(SHIRT_ART, **c.get("shirt_art", {}))
    red = rgb(c["gear_accent"])
    im = _cloth(brand, size)
    d = ImageDraw.Draw(im)
    s = size
    _slashes(d, s, [(0.56, 0.78, 0.66, 0.56, 0.012), (0.60, 0.86, 0.68, 0.66, 0.009), (0.55, 0.64, 0.62, 0.53, 0.006),
                    (0.42, 0.88, 0.36, 0.70, 0.009), (0.44, 0.94, 0.40, 0.82, 0.006),
                    (0.16, 0.55, 0.10, 0.40, 0.012), (0.84, 0.55, 0.90, 0.40, 0.012)], red)
    wm = _fit(tint(wordmark(brand, 260), rgb(brand["colors"]["white"])), s * art["word_w"] * 1.05, s * 0.08)
    im.alpha_composite(wm, (int(s * 0.5 - wm.width / 2), int(s * (art["word_y"] - 0.03) - wm.height / 2)))
    mark = _fit(logo_mark(brand, 512), s * art["mark_w"] * 0.8, s * art["mark_w"])
    im.alpha_composite(mark, (int(s * 0.5 - mark.width / 2), int(s * (art["mark_y"] - 0.085) - mark.height / 2)))
    _sleeve_bands(d, s, brand, red)
    return im


def shorts_art(brand, size=2048, back=False):
    """Shorts artwork, projected front-on or from behind (u = left-right, v = waistband at the top)."""
    c = brand["character"]
    band = float(c.get("waistband_art", 0.17))        # waistband share of the garment height
    red = rgb(c["gear_accent"])
    im = _cloth(brand, size)
    d = ImageDraw.Draw(im)
    s = size
    d.rectangle([0, 0, s, s * band], fill=(17, 17, 20, 255))
    d.rectangle([0, s * band, s, s * (band + 0.006)], fill=(4, 4, 5, 255))
    hem = [(0.035, 0.99, 0.13, 0.45, 0.022), (0.085, 0.99, 0.165, 0.58, 0.016), (0.135, 0.99, 0.195, 0.72, 0.011),
           (0.02, 0.80, 0.075, 0.38, 0.010), (0.20, 0.50, 0.235, 0.36, 0.006)]
    _slashes(d, s, hem, red)
    _slashes(d, s, hem[:4], red, mirror=True)
    if not back:
        mark = _fit(logo_mark(brand, 512), s * 0.115, s * band * 0.62)
        im.alpha_composite(mark, (int(s * 0.5 - mark.width / 2), int(s * band * 0.5 - mark.height / 2)))
    return im


def generate_all(brand=None, out_dir=None):
    brand = brand or load_brand()
    out_dir = out_dir or os.path.join(ROOT, "assets", "textures")
    os.makedirs(out_dir, exist_ok=True)
    files = {
        "banner_main.png": banner_main(brand),
        "banner_post.png": banner_post(brand),
        "fm_neon.png": logo_mark(brand, 900),
        "wordmark.png": wordmark(brand, 300),
        "logo_mark.png": logo_mark(brand, 512),
        "apparel_front.png": apparel_front(brand),
        "apparel_back.png": apparel_back(brand),
        "shorts.png": shorts_art(brand),
        "shorts_back.png": shorts_art(brand, back=True),
        "wordmark_white.png": tint(wordmark(brand, 300), rgb(brand["colors"]["white"])),
    }
    for name, im in files.items():
        im.save(os.path.join(out_dir, name))
    return {k: os.path.join(out_dir, k) for k in files}


if __name__ == "__main__":
    for k, v in generate_all().items():
        print(k, "->", v)
