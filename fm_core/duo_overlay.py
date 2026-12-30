"""Fight Motion - titles of the "BEGINNER VS PRO" video (Pillow; added after the 3D render).

Everything fades in after the first frame and is gone before the last one,
except the two name plates, so the clip loops without a jump.
All wording is in TEXT; colours and fonts come from config/brand.json.
"""
from PIL import Image, ImageDraw, ImageFilter

from . import brand_assets as ba
from .overlays import OverlayRenderer, ease_out, smooth

TEXT = {
    "title": ("BEGINNER", "VS", "PRO"),
    "left": "BEGINNER", "right": "PRO",
    "scenes": [
        {"t0": 4.0, "t1": 12.0, "number": "01", "name": "STANCE",
         "left": ["Feet too narrow", "Hands low, chin up"], "right": ["Wide, balanced base", "Hands high, chin down"]},
        {"t0": 12.0, "t1": 20.0, "number": "02", "name": "JAB",
         "left": ["Falls into the punch", "Rear hand drops"], "right": ["Hip, shoulder, hand", "Straight back to guard"]},
        {"t0": 20.0, "t1": 28.0, "number": "03", "name": "FOOTWORK",
         "left": ["Feet cross and meet", "Weight off balance"], "right": ["Nearest foot moves first", "Stance never closes"]},
        {"t0": 28.0, "t1": 36.0, "number": "04", "name": "DEFENSE",
         "left": ["Looks away, leans back", "Loses position"], "right": ["Eyes on the target", "Small slips, ready to counter"]},
    ],
}


class DuoOverlay(OverlayRenderer):
    def __init__(self, brand, width, height, fps, duration, text=None):
        self.b, self.W, self.H, self.fps, self.duration = brand, width, height, fps, duration
        self.u = height / 1080.0
        c = brand["colors"]
        self.red, self.white, self.ink, self.card = (ba.rgb(c[k]) for k in ("red", "white", "ink", "card"))
        self.T = text or TEXT
        self._last = (None, None)
        self._sprites()

    # ------------------------------------------------------------------ artwork
    def _shadow(self, im, blur=9, alpha=170, pad=26):
        out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
        a = Image.new("L", out.size, 0)
        a.paste(im.getchannel("A").point(lambda v: v * alpha // 255), (pad, pad + 3))
        out.putalpha(a.filter(ImageFilter.GaussianBlur(blur)))
        out.alpha_composite(im, (pad, pad))
        return out

    def _plate(self, text, fill, ink, h, font="display", padx=34):
        t = self._text_sprite(text, font, int(h * 0.74), ink)
        box = self._slanted_box(t.width + 2 * self.px(padx), h, fill)
        box.alpha_composite(t, ((box.width - t.width) // 2, (h - t.height) // 2))
        return box

    def _icon(self, ok, d):
        k = 4
        im = Image.new("RGBA", (d * k, d * k), (0, 0, 0, 0)); g = ImageDraw.Draw(im); s = d * k
        g.ellipse((0, 0, s - 1, s - 1), fill=self.red if ok else (58, 58, 64, 255))
        w = int(s * 0.115)
        if ok:
            pts = [(0.27, 0.52), (0.44, 0.68), (0.74, 0.34)]
            g.line([(x * s, y * s) for x, y in pts], fill=self.white, width=w, joint="curve")
        else:
            for a, b in (((0.32, 0.32), (0.68, 0.68)), ((0.68, 0.32), (0.32, 0.68))):
                g.line([(a[0] * s, a[1] * s), (b[0] * s, b[1] * s)], fill=self.white, width=w)
        return im.resize((d, d), Image.LANCZOS)

    def _bullet(self, text, ok):
        d = self.px(40)
        t = self._text_sprite(text.upper(), "label", self.px(43), self.white)
        im = Image.new("RGBA", (d + self.px(16) + t.width, max(d, t.height)), (0, 0, 0, 0))
        im.alpha_composite(self._icon(ok, d), (0, (im.height - d) // 2))
        im.alpha_composite(t, (d + self.px(16), (im.height - t.height) // 2))
        return self._shadow(im)

    def _sprites(self):
        px, T = self.px, self.T
        # permanent layer: soft darkening behind the titles, name plates
        shade = Image.new("L", (1, self.H), 0)
        for y in range(self.H):
            top, bottom = max(0.0, 1 - y / px(190)), max(0.0, 1 - (self.H - y) / px(270))
            shade.putpixel((0, y), int(150 * smooth(top) + 185 * smooth(bottom)))
        base = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        base.putalpha(shade.resize((self.W, self.H)))
        self.cx = (int(self.W * 0.25), int(self.W * 0.75))
        for cx, name, fill, ink in ((self.cx[0], T["left"], self.card, self.ink), (self.cx[1], T["right"], self.red, self.white)):
            p = self._shadow(self._plate(name, fill, ink, px(66)))
            base.alpha_composite(p, (cx - p.width // 2, px(74) - p.height // 2))
        self.base = base
        # opening title
        a, vs, b = T["title"]
        parts = [self._text_sprite(a, "heavy", px(150), self.white), self._plate(vs, self.red, self.white, px(90), "heavy", 24),
                 self._text_sprite(b, "heavy", px(150), self.white)]
        gap = px(34)
        w, h = sum(p.width for p in parts) + 2 * gap, max(p.height for p in parts)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); x = 0
        for p in parts:
            im.alpha_composite(p, (x, (h - p.height) // 2)); x += p.width + gap
        self.title = self._shadow(im, blur=16, alpha=225, pad=44)
        logo = Image.open(ba_path(self.b["logo_wordmark"])).convert("RGBA")
        lh = px(40)
        self.logo = self._shadow(logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS), 7, 200, 20)
        # one card per scene
        self.cards = []
        for s in T["scenes"]:
            num = self._plate(s["number"], self.red, self.white, px(50), "display", 14)
            name = self._text_sprite(s["name"], "heavy", px(80), self.white)
            head = Image.new("RGBA", (num.width + px(18) + name.width, max(num.height, name.height)), (0, 0, 0, 0))
            head.alpha_composite(num, (0, (head.height - num.height) // 2))
            head.alpha_composite(name, (num.width + px(18), (head.height - name.height) // 2))
            self.cards.append({"t0": s["t0"], "t1": s["t1"], "head": self._shadow(head),
                               "left": [self._bullet(t, False) for t in s["left"]], "right": [self._bullet(t, True) for t in s["right"]]})

    # ------------------------------------------------------------------ timing
    @staticmethod
    def _env(t, t0, t1, fade_in=0.35, fade_out=0.30):
        return max(0.0, min(1.0, (t - t0) / fade_in, (t1 - t) / fade_out))

    def _put(self, im, sprite, cx, cy, a, left=False):
        if a <= 0.004:
            return
        if a < 0.996:
            sprite = sprite.copy()
            sprite.putalpha(sprite.getchannel("A").point(lambda v: int(v * a)))
        im.alpha_composite(sprite, (int(cx) if left else int(cx - sprite.width / 2), int(cy - sprite.height / 2)))

    def frame(self, i):
        t = i / float(self.fps)
        px = self.px
        # static stretches (everything fully shown, nothing moving) are drawn once
        card = next((c for c in self.cards if c["t0"] <= t < c["t1"]), None)
        key = (id(card), "still") if card and card["t0"] + 1.75 < t < card["t1"] - 0.35 else None
        if key and self._last[0] == key:
            im = self._last[1].copy()
        else:
            im = self.base.copy()
            a = self._env(t, 0.30, 3.75, 0.40, 0.35)
            if a > 0:
                u = ease_out((t - 0.30) / 0.55)
                sp = self.title
                if u < 0.999:
                    k = 1.18 - 0.18 * u
                    sp = sp.resize((int(sp.width * k), int(sp.height * k)), Image.BILINEAR)
                self._put(im, sp, self.W / 2, self.H * 0.895, a)
            if card:
                a = self._env(t, card["t0"] + 0.05, card["t1"])
                self._put(im, card["head"], self.W / 2, px(74) + px(14) * (1 - ease_out((t - card["t0"]) / 0.45)), a)
                for side, cx in (("left", self.cx[0]), ("right", self.cx[1])):
                    w = max(s.width for s in card[side])
                    for n, s in enumerate(card[side]):
                        t0 = card["t0"] + 0.45 + 0.45 * n
                        a = self._env(t, t0, card["t1"])
                        self._put(im, s, cx - w / 2 - px(26) * (1 - ease_out((t - t0) / 0.45)), self.H - px(142) + px(60) * n, a, left=True)
            a = self._env(t, 36.4, 39.6, 0.5, 0.4)
            self._put(im, self.logo, self.W / 2, self.H - px(96), a)
            if key:
                self._last = (key, im.copy())
        d = ImageDraw.Draw(im)
        fade = self._env(t, 0.2, self.duration - 0.15, 0.4, 0.4)
        if fade > 0:
            d.rectangle((0, self.H - px(6), self.W, self.H), fill=(255, 255, 255, int(38 * fade)))
            d.rectangle((0, self.H - px(6), int(self.W * t / self.duration), self.H), fill=self.red[:3] + (int(255 * fade),))
        return im


def ba_path(p):
    import os
    return p if os.path.isabs(p) else os.path.join(ba.ROOT, p)
