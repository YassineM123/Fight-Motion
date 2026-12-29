"""Fight Motion - branding overlay renderer (Pillow, no diffusion involved).

Every graphic element is drawn as crisp vector-style artwork on a transparent
layer and composited over the rendered scene by ffmpeg, so text is always
sharp and spelled correctly.  Elements (each can be disabled / customised in
config/brand.json or per project):

  main_title        slanted red banner
  technique_names   one label per technique, current one highlighted
  illustrations     pose cards rendered from the same 3D rig
  highlight         pulsing marker on the current technique + impact flash
  progress          animated progress indicator (per technique + whole clip)
  repeat_badge      REPEAT badge with rotating icon during the combo phase
  exercise_number   numbered badge
  exercise_title    title with underline
  logo              Fight Motion wordmark
"""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import brand_assets as ba

ROOT = ba.ROOT


def ease_out(u):
    u = min(1.0, max(0.0, u))
    return 1 - (1 - u) ** 3


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


class OverlayRenderer:
    def __init__(self, brand, width, height, fps, duration, events, techniques, texts,
                 repeat_start=None, cards_dir=None, t_offset=0.0, total_duration=None, list_in_repeat=None):
        """events: timeline events of this scene; techniques: [(id, label)] in display order."""
        self.b = brand
        self.o = brand["overlay"]
        self.W, self.H = width, height
        self.fps, self.duration = fps, duration
        self.events = events
        self.techniques = techniques
        self.texts = texts
        self.repeat_start = repeat_start if repeat_start is not None else duration + 1
        self.cards_dir = cards_dir or os.path.join(ROOT, "assets", "cards")
        self.t_offset = t_offset
        self.total = total_duration or duration
        self.portrait = height > width
        # a scene without a teaching phase keeps the technique list on screen while the combo repeats
        self.list_in_repeat = (not any(e.get("phase") == "breakdown" for e in events)) if list_in_repeat is None else list_in_repeat
        self.u = (width / 1080.0) if self.portrait else (height / 1080.0)
        self.red = ba.rgb(brand["colors"]["red"])
        self.red_dark = ba.rgb(brand["colors"]["red_dark"])
        self.white = ba.rgb(brand["colors"]["white"])
        self.ink = ba.rgb(brand["colors"]["ink"])
        self.card_bg = ba.rgb(brand["colors"]["card"])
        self._cache = {}
        self._layout()
        self._build_sprites()

    def on(self, key):
        return bool(self.o.get(key, {}).get("enabled", True))

    def px(self, v):
        return int(round(v * self.u))

    # ------------------------------------------------------------------ layout
    def _layout(self):
        n = max(1, len(self.techniques))
        W, H, px = self.W, self.H, self.px
        L = {}
        if self.portrait:
            L["title_c"] = (W // 2, px(116)); L["title_h"] = px(92)
            margin = px(96)
            gap = px(16)
            cw = min(px(168), (W - 2 * margin - gap * (n - 1)) // n)
            total = cw * n + gap * (n - 1)
            x0 = (W - total) // 2
            L["cells"] = [(x0 + i * (cw + gap), cw) for i in range(n)]
            L["label_y"], L["label_h"] = px(206), px(52)
            L["card_y"], L["card"] = px(300), cw
            L["progress_y"] = L["card_y"] + cw + px(26)
            L["repeat_c"] = (W // 2, px(368))
            L["logo_c"] = (px(60), int(H * 0.49)); L["logo_vertical"] = True; L["logo_h"] = px(40)
            L["num_c"] = (W // 2, int(H * 0.805)); L["title2_c"] = (W // 2, int(H * 0.848))
            L["title2_size"] = px(84); L["title2_max"] = W - px(150)
            L["clipbar"] = (0, H - px(8), W, px(8))
            L["vertical_list"] = False
        else:
            L["title_c"] = (px(330), px(92)); L["title_h"] = px(76)
            card = min(px(118), (H - px(330)) // n - px(14))
            L["card"] = card
            L["rows"] = [px(176) + i * (card + px(14)) for i in range(n)]
            L["list_x"] = px(70)
            L["label_h"] = px(46)
            L["repeat_c"] = (px(330), px(176) + (card + px(14)) * n + px(46))
            L["logo_c"] = (W - px(250), px(84)); L["logo_vertical"] = False; L["logo_h"] = px(44)
            L["num_c"] = (W - px(470), H - px(166)); L["title2_c"] = (W - px(470), H - px(96)); L["right_edge"] = W - px(64)
            L["title2_size"] = px(72); L["title2_max"] = px(820)
            L["clipbar"] = (0, H - px(8), W, px(8))
            L["vertical_list"] = True
        self.L = L

    # ------------------------------------------------------------------ sprites
    def _slanted_box(self, w, h, fill, slant=0.22, radius=0):
        im = Image.new("RGBA", (w + int(h * slant) + 4, h + 4), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        s = int(h * slant)
        d.polygon([(s, 0), (w + s, 0), (w, h), (0, h)], fill=fill)
        return im

    def _text_sprite(self, text, font_key, size, fill, max_w=None, spacing=0):
        fnt = ba.font(self.b, font_key, size)
        probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        w, h, off = ba.text_size(probe, text, fnt, spacing)
        while max_w and w > max_w and size > 10:
            size = int(size * 0.94)
            fnt = ba.font(self.b, font_key, size)
            w, h, off = ba.text_size(probe, text, fnt, spacing)
        pad = int(size * 0.3)
        im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
        ba.draw_text(ImageDraw.Draw(im), (pad, pad - off), text, fnt, fill, spacing)
        box = im.getbbox()
        return im.crop(box) if box else im

    def _shadowed(self, sprite, blur=6, opacity=150, offset=(0, 3)):
        pad = blur * 3
        base = Image.new("RGBA", (sprite.width + pad * 2, sprite.height + pad * 2), (0, 0, 0, 0))
        sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
        a = sprite.getchannel("A").point(lambda v: v * opacity // 255)
        black = Image.new("RGBA", sprite.size, (0, 0, 0, 255)); black.putalpha(a)
        sh.alpha_composite(black, (pad + offset[0], pad + offset[1]))
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        sh.alpha_composite(sprite, (pad, pad))
        return sh

    def _card(self, tech_id, size, active):
        r = int(size * 0.12)
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, size - 1, size - 1], r, fill=self.card_bg)
        path = os.path.join(self.cards_dir, "card_%s.png" % tech_id)
        if os.path.exists(path):
            art = Image.open(path).convert("RGBA")
            # pencil-sketch treatment of the 3D pose render
            g = art.convert("L")
            edges = g.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(0.6))
            edges = edges.point(lambda v: 255 - min(255, int(v * 3.2)))
            tone = g.point(lambda v: min(255, int(120 + v * 0.62)))
            sketch = ImageChops.multiply(tone, edges)
            sk = Image.merge("RGBA", (sketch, sketch, sketch, art.getchannel("A")))
            inner = int(size * 0.94)
            sk = sk.resize((inner, inner), Image.LANCZOS)
            mask = Image.new("L", (size, size), 0)
            ImageDraw.Draw(mask).rounded_rectangle([2, 2, size - 3, size - 3], r, fill=255)
            layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            layer.alpha_composite(sk, ((size - inner) // 2, size - inner - 2))
            layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
            im.alpha_composite(layer)
        else:
            lab = self._text_sprite(tech_id.replace("_", " ").upper(), "label", size * 0.16, self.ink, size * 0.86)
            im.alpha_composite(lab, ((size - lab.width) // 2, (size - lab.height) // 2))
        if active:
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([1, 1, size - 2, size - 2], r, outline=self.red, width=max(3, size // 26))
        return im

    def _label(self, text, w, h, active):
        im = Image.new("RGBA", (w, h + self.px(14)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, w - 1, h - 1], int(h * 0.12), fill=self.red if active else self.card_bg)
        t = self._text_sprite(text, "label", h * 0.74, self.white if active else self.ink, w - self.px(12))
        im.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
        uw = int(w * 0.72)
        y = h + self.px(6)
        d.polygon([((w - uw) // 2 + 6, y), ((w + uw) // 2, y - 2), ((w + uw) // 2 - 6, y + self.px(5)),
                   ((w - uw) // 2, y + self.px(6))], fill=self.white if active else self.red)
        return im

    def _repeat_icon(self, size):
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([0, 0, size - 1, size - 1], fill=self.red)
        c, r = size / 2, size * 0.27
        w = max(3, size // 11)
        for start in (20, 200):
            d.arc([c - r, c - r, c + r, c + r], start, start + 130, fill=self.white, width=w)
            a = math.radians(start + 130)
            tip = (c + r * math.cos(a), c + r * math.sin(a))
            ta = a + math.pi / 2
            hd = size * 0.13
            d.polygon([(tip[0] + hd * math.cos(ta), tip[1] + hd * math.sin(ta)),
                       (tip[0] + hd * 0.8 * math.cos(a + math.pi), tip[1] + hd * 0.8 * math.sin(a + math.pi)),
                       (tip[0] + hd * 0.8 * math.cos(a), tip[1] + hd * 0.8 * math.sin(a))], fill=self.white)
        return im

    def _outro_card(self, oc):
        """Full-frame closing card: logo mark, wordmark and tagline on a dark red-lit plate."""
        W, H, px = self.W, self.H, self.px
        m = min(W, H)
        g = Image.new("L", (64, 64), 0)
        gd = ImageDraw.Draw(g)
        for r in range(30, 0, -1):
            gd.ellipse([32 - r, 32 - r * 0.8, 32 + r, 32 + r * 0.8], fill=int(105 * (1 - r / 30.0) ** 1.6))
        glow = g.resize((W, H), Image.BICUBIC)
        card = Image.new("RGBA", (W, H), (7, 6, 8, 255))
        red = Image.new("RGBA", (W, H), self.red_dark[:3] + (255,))
        card = Image.composite(red, card, glow)
        cy = int(H * 0.47)
        mark = ba.logo_mark(self.b, size=int(m * 0.42), glow=True)
        card.alpha_composite(mark, ((W - mark.width) // 2, cy - int(mark.height * 0.86)))
        wm = ba.wordmark(self.b, 200)
        k = min((W * (0.74 if self.portrait else 0.42)) / wm.width, 1.0)
        wm = wm.resize((max(1, int(wm.width * k)), max(1, int(wm.height * k))), Image.LANCZOS)
        wy = cy + int(m * 0.10)
        card.alpha_composite(wm, ((W - wm.width) // 2, wy))
        tag = oc.get("text") or self.b.get("tagline") or ""
        if isinstance(tag, (list, tuple)):
            tag = "   /   ".join(tag)
        if tag:
            t = self._text_sprite(tag.upper(), "small", px(34), (215, 215, 220, 255), max_w=int(W * 0.8), spacing=px(7))
            card.alpha_composite(t, ((W - t.width) // 2, wy + wm.height + px(34)))
        return card

    def _build_sprites(self):
        px, L, S = self.px, self.L, {}
        if self.on("main_title"):
            txt = self._text_sprite(self.o["main_title"].get("text", ""), "display", L["title_h"] * 0.78, self.white,
                                    (self.W - px(200)) if self.portrait else px(520))
            box = self._slanted_box(txt.width + px(84), L["title_h"], self.red)
            box.alpha_composite(txt, ((box.width - txt.width) // 2, (L["title_h"] - txt.height) // 2 + px(1)))
            S["title"] = self._shadowed(box, blur=px(8) or 1)
        S["labels"], S["cards"] = [], []
        for i, (tid, label) in enumerate(self.techniques):
            if L["vertical_list"]:
                lw = px(250)
            else:
                lw = L["cells"][i][1]
            S["labels"].append((self._label(label, lw, L["label_h"], False), self._label(label, lw, L["label_h"], True)))
            S["cards"].append((self._card(tid, L["card"], False), self._card(tid, L["card"], True)))
        if self.on("repeat_badge"):
            txt = self._text_sprite(self.texts.get("badge") or self.o["repeat_badge"].get("text", "REPEAT"), "heavy", px(86), self.white, spacing=px(4))
            S["repeat_text"] = self._shadowed(txt, blur=px(7) or 1, opacity=200)
            S["repeat_icon"] = self._repeat_icon(px(84))
        if self.on("logo"):
            wm = ba.wordmark(self.b, 160)
            k = L["logo_h"] / wm.height
            wm = wm.resize((max(1, int(wm.width * k)), L["logo_h"]), Image.LANCZOS)
            if L["logo_vertical"]:
                wm = wm.rotate(90, expand=True)
            S["logo"] = self._shadowed(wm, blur=px(5) or 1, opacity=170)
        if self.on("exercise_number") and self.texts.get("exercise_number"):
            t = self._text_sprite(str(self.texts["exercise_number"]), "display", px(40), self.white)
            box = Image.new("RGBA", (t.width + px(34), px(54)), (0, 0, 0, 0))
            ImageDraw.Draw(box).rounded_rectangle([0, 0, box.width - 1, box.height - 1], px(9), fill=self.red)
            box.alpha_composite(t, ((box.width - t.width) // 2, (box.height - t.height) // 2))
            S["number"] = self._shadowed(box, blur=px(5) or 1)
        if self.on("exercise_title") and self.texts.get("exercise_title"):
            t = self._text_sprite(self.texts["exercise_title"].upper(), "display", L["title2_size"], self.white, L["title2_max"])
            S["title2"] = self._shadowed(t, blur=px(8) or 1, opacity=220)
        self.S = S
        oc = self.o.get("outro", {})
        self.outro_secs = float(oc.get("seconds", 1.8)) if oc.get("enabled", False) else 0.0
        if self.outro_secs > 0:
            S["outro"] = self._outro_card(oc)
        # static dark gradients behind the graphics for legibility
        if self.on("vignette"):
            k = float(self.o["vignette"].get("strength", 0.55))
            # header plate (9:16): near-opaque dark band behind the title and technique cards, so bright
            # set pieces (ceiling lights, neon) never fight with the graphics
            head = float(self.o["vignette"].get("header", 0.0)) if self.portrait else 0.0
            h0 = (self.L["card_y"] + self.L["card"]) / float(self.H) if self.portrait else 0.0
            grad = Image.new("L", (1, self.H), 0)
            for y in range(self.H):
                v = y / (self.H - 1)
                top = max(0.0, 1 - v / (0.30 if self.portrait else 0.22))
                bot = max(0.0, (v - (0.74 if self.portrait else 0.80)) / (0.26 if self.portrait else 0.20))
                a = k * max(top ** 1.4, bot ** 1.3 * 0.9)
                if head > 0:
                    a = max(a, head * (1.0 - smooth((v - (h0 - 0.02)) / 0.10)))
                grad.putpixel((0, y), int(255 * min(1.0, a)))
            grad = grad.resize((self.W, self.H))
            vg = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 255))
            vg.putalpha(grad)
            if not self.portrait:
                side = Image.new("L", (self.W, 1), 0)
                for x in range(self.W):
                    side.putpixel((x, 0), int(255 * k * 0.8 * max(0.0, 1 - x / (self.W * 0.30)) ** 1.5))
                sv = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 255)); sv.putalpha(side.resize((self.W, self.H)))
                vg = Image.alpha_composite(vg, sv)
            self.S["vignette"] = vg

    # ------------------------------------------------------------------ state
    def state_at(self, t):
        """Which technique is active at local time t, and how far through it."""
        active, prog, flash, done = None, 0.0, 0.0, set()
        for ev in self.events:
            if ev["index"] is None:
                continue
            if ev["t0"] - 0.08 <= t <= ev["t1"]:
                active = ev["index"]
                prog = min(1.0, max(0.0, (t - ev["t0"]) / max(ev["t1"] - ev["t0"], 1e-3)))
                dt = t - ev["t_impact"]
                if 0.0 <= dt < 0.28:
                    flash = 1.0 - dt / 0.28
            if t > ev["t1"] and ev["phase"] == "breakdown":
                done.add(ev["index"])
        in_repeat = t >= self.repeat_start - 0.05
        return active, prog, flash, done, in_repeat

    @staticmethod
    def _paste(layer, sprite, center=None, topleft=None, opacity=1.0, scale=1.0):
        if opacity <= 0.003:
            return
        sp = sprite
        if abs(scale - 1.0) > 0.004:
            sp = sprite.resize((max(1, int(sprite.width * scale)), max(1, int(sprite.height * scale))), Image.BILINEAR)
        if opacity < 0.997:
            sp = sp.copy()
            sp.putalpha(sp.getchannel("A").point(lambda v: int(v * opacity)))
        if center is not None:
            topleft = (int(center[0] - sp.width / 2), int(center[1] - sp.height / 2))
        x, y = int(topleft[0]), int(topleft[1])
        sx, sy = max(0, -x), max(0, -y)
        if sx >= sp.width or sy >= sp.height or x >= layer.width or y >= layer.height:
            return
        layer.alpha_composite(sp, (max(0, x), max(0, y)), (sx, sy))

    # ------------------------------------------------------------------ frame
    def frame(self, i):
        t = i / float(self.fps)
        active, prog, flash, done, in_repeat = self.state_at(t)
        intro = ease_out(t / 0.55) if self.t_offset == 0 else 1.0
        rep = smooth((t - (self.repeat_start - 0.05)) / 0.35) if in_repeat else 0.0
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * 2.0 * t)
        spin = (t * 150.0) % 360.0 if in_repeat else 0.0
        clip_u = (self.t_offset + t) / max(self.total, 1e-6)
        key = (active, round(prog, 2), round(flash, 2), tuple(sorted(done)), round(intro, 2), round(rep, 2),
               round(pulse, 1) if active is not None else 0, int(spin // 6), int(clip_u * self.W))
        outro = smooth((self.t_offset + t - (self.total - self.outro_secs)) / 0.45) if self.outro_secs > 0 else 0.0
        key = key + (round(outro, 3),)
        if key in self._cache:
            return self._cache[key]
        px, L, S = self.px, self.L, self.S
        layer = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        if "vignette" in S:
            layer.alpha_composite(S["vignette"])
        d = ImageDraw.Draw(layer)
        if "title" in S:
            c = L["title_c"]
            self._paste(layer, S["title"], center=(c[0], c[1] - (1 - intro) * px(90)), opacity=intro)
        keep = self.list_in_repeat or not self.portrait
        show_list = 1.0 if keep else (1.0 - rep)
        if self.portrait:
            for i_t in range(len(self.techniques)):
                x, cw = L["cells"][i_t]
                appear = ease_out((t - 0.12 - 0.07 * i_t) / 0.4) if self.t_offset == 0 else 1.0
                op = appear * show_list
                is_act = active == i_t and (keep or not in_repeat)
                if self.on("technique_names"):
                    self._paste(layer, S["labels"][i_t][1 if is_act else 0], topleft=(x, L["label_y"]), opacity=op)
                if self.on("illustrations"):
                    sc = 1.0 + (0.05 * flash if is_act else 0.0)
                    cy = L["card_y"] + cw / 2 + (1 - appear) * px(24)
                    self._paste(layer, S["cards"][i_t][1 if is_act else 0], center=(x + cw / 2, cy), opacity=op, scale=sc)
                    if is_act and self.on("highlight") and op > 0.5:
                        r = px(21) * (0.88 + 0.16 * pulse)
                        mx, my = x + cw * 0.27, L["card_y"] + cw * 0.84
                        if flash > 0:
                            rr = r + px(30) * (1 - flash)
                            d.ellipse([mx - rr, my - rr, mx + rr, my + rr], outline=self.red[:3] + (int(200 * flash),), width=px(5))
                        d.ellipse([mx - r, my - r, mx + r, my + r], fill=self.red)
                if self.on("progress") and op > 0.5:
                    y = L["progress_y"]
                    h = px(7)
                    d.rounded_rectangle([x, y, x + cw, y + h], h // 2, fill=(255, 255, 255, int(70 * op)))
                    fill = 1.0 if (i_t in done and not in_repeat) else (prog if is_act else 0.0)
                    if fill > 0.01:
                        d.rounded_rectangle([x, y, x + max(h, cw * fill), y + h], h // 2, fill=self.red)
        else:
            for i_t in range(len(self.techniques)):
                y = L["rows"][i_t]
                card = L["card"]
                appear = ease_out((t - 0.12 - 0.07 * i_t) / 0.4) if self.t_offset == 0 else 1.0
                x = L["list_x"] - (1 - appear) * px(60)
                is_act = active == i_t
                if self.on("illustrations"):
                    sc = 1.0 + (0.05 * flash if is_act else 0.0)
                    self._paste(layer, S["cards"][i_t][1 if is_act else 0], center=(x + card / 2, y + card / 2), opacity=appear, scale=sc)
                lx = x + (card + px(18) if self.on("illustrations") else 0)
                if self.on("technique_names"):
                    self._paste(layer, S["labels"][i_t][1 if is_act else 0], topleft=(lx, y + card * 0.14), opacity=appear)
                if self.on("progress") and appear > 0.5:
                    by = y + card * 0.14 + L["label_h"] + px(22)
                    h, bw = px(7), px(250)
                    d.rounded_rectangle([lx, by, lx + bw, by + h], h // 2, fill=(255, 255, 255, 70))
                    fill = 1.0 if (i_t in done and not in_repeat) else (prog if is_act else 0.0)
                    if fill > 0.01:
                        d.rounded_rectangle([lx, by, lx + max(h, bw * fill), by + h], h // 2, fill=self.red)
                if is_act and self.on("highlight") and appear > 0.5:
                    r = px(13) * (0.88 + 0.16 * pulse)
                    mx, my = lx + px(250) + px(26), y + card * 0.14 + L["label_h"] / 2
                    if flash > 0:
                        rr = r + px(22) * (1 - flash)
                        d.ellipse([mx - rr, my - rr, mx + rr, my + rr], outline=self.red[:3] + (int(200 * flash),), width=px(4))
                    d.ellipse([mx - r, my - r, mx + r, my + r], fill=self.red)
        if rep > 0 and "repeat_text" in S:
            c = L["repeat_c"]
            k = 1.0
            if self.portrait and keep and self.techniques:      # list stays: compact badge under it
                c, k = (self.W // 2, L["progress_y"] + px(76)), 0.62
            txt, icon = S["repeat_text"], S["repeat_icon"]
            total = (txt.width + px(10) + icon.width) * k
            x0 = c[0] - total / 2
            self._paste(layer, txt, topleft=(x0, c[1] - txt.height * k / 2 + (1 - rep) * px(20)), opacity=rep, scale=k)
            ic = icon.rotate(-spin, resample=Image.BICUBIC)
            self._paste(layer, ic, center=(x0 + (txt.width + px(10) + icon.width / 2) * k, c[1] + (1 - rep) * px(20)), opacity=rep, scale=k)
        if "logo" in S:
            self._paste(layer, S["logo"], center=L["logo_c"], opacity=intro)
        if "number" in S:
            c = L["num_c"]
            if "right_edge" in L:
                c = (L["right_edge"] - S["number"].width / 2, c[1])
            self._paste(layer, S["number"], center=(c[0], c[1] + (1 - intro) * px(40)), opacity=intro)
        if "title2" in S:
            c = L["title2_c"]
            sp = S["title2"]
            if "right_edge" in L:
                c = (int(L["right_edge"] - sp.width / 2), c[1])
            self._paste(layer, sp, center=(c[0], c[1] + (1 - intro) * px(60)), opacity=intro)
            uw = int(sp.width * 0.9 * intro)
            y = c[1] + sp.height // 2 - px(8)
            if uw > 4:
                d.rectangle([c[0] - uw // 2, y, c[0] + uw // 2, y + px(5)], fill=self.red)
        if self.on("progress"):
            x, y, w, h = L["clipbar"]
            d.rectangle([x, y, x + w, y + h], fill=(255, 255, 255, 40))
            d.rectangle([x, y, x + int(w * min(1.0, clip_u)), y + h], fill=self.red)
        if outro > 0:
            self._paste(layer, S["outro"], topleft=(0, 0), opacity=outro)
        if len(self._cache) > 400:
            self._cache.clear()
        self._cache[key] = layer
        return layer
