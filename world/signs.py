"""Fight Motion world - printed graphics for the sets: posters, banners, screens, labels (Pillow + numpy).

  .venv/Scripts/python.exe world/signs.py

Writes assets/world/graphics/*.png. Fonts: Barlow Condensed (OFL, assets/fonts). Logos: assets/brand.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "world", "graphics")
FONTS = os.path.join(ROOT, "assets", "fonts")
RED, DARK, WHITE, BLACK, BLUE = (227, 20, 30), (142, 10, 18), (244, 242, 238), (10, 10, 12), (24, 70, 200)
R = np.random.default_rng(5)


def font(size, kind="BlackItalic"):
    return ImageFont.truetype(os.path.join(FONTS, "BarlowCondensed-%s.ttf" % kind), size)


def logo(name, width, tint=None):
    im = Image.open(os.path.join(ROOT, "assets", "brand", name)).convert("RGBA")
    im = im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)
    if tint:                                                  # recolour the light part (the red stays)
        a = np.array(im).astype(np.float32)
        light = (a[..., 1] > 140)[..., None]
        a[..., :3] = np.where(light, np.array(tint, np.float32), a[..., :3])
        im = Image.fromarray(a.astype(np.uint8), "RGBA")
    return im


def paste(im, lg, cx, cy):
    im.alpha_composite(lg, (int(cx - lg.width / 2), int(cy - lg.height / 2)))


def text(d, xy, s, f, fill, anchor="mm", spacing=0):
    if spacing:
        x, y = xy
        w = sum(d.textlength(c, font=f) + spacing for c in s) - spacing
        x -= w / 2 if anchor[0] == "m" else 0
        for c in s:
            d.text((x, y), c, font=f, fill=fill, anchor="l" + anchor[1]); x += d.textlength(c, font=f) + spacing
    else:
        d.text(xy, s, font=f, fill=fill, anchor=anchor)


def fit(d, s, width, kind="BlackItalic", top=400):
    size = top
    while size > 8 and d.textlength(s, font=font(size, kind)) > width:
        size -= 2
    return font(size, kind)


def grain(im, amount=10, fold=True):
    """Paper / print wear: noise, soft dirt, optional fold lines."""
    a = np.array(im.convert("RGBA")).astype(np.float32)
    h, w = a.shape[:2]
    a[..., :3] += R.normal(0, amount, (h, w, 1))
    dirt = np.array(Image.fromarray((R.random((h // 32 + 2, w // 32 + 2)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32) / 255
    a[..., :3] *= (0.93 + 0.1 * dirt)[..., None]
    if fold:
        for x in (w // 2,):
            a[:, x - 1:x + 1, :3] *= 0.9
        for y in (h // 2,):
            a[y - 1:y + 1, :, :3] *= 0.9
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


def save(im, name, rgb=True):
    os.makedirs(OUT, exist_ok=True)
    (im.convert("RGB") if rgb else im).save(os.path.join(OUT, name + ".png"))
    print("graphic", name, im.size)


def canvas(w, h, color=BLACK):
    im = Image.new("RGBA", (w, h), color + (255,))
    return im, ImageDraw.Draw(im)


def stripes(d, w, h, x0, color, n=3, gap=26, lean=0.35, thick=14):
    for i in range(n):
        x = x0 + i * gap
        d.polygon([(x, h), (x + thick, h), (x + thick + h * lean, 0), (x + h * lean, 0)], fill=color)


# --------------------------------------------------------------------------- posters (2 : 3)
def posters():
    W, H = 640, 960
    # 1 - NO SHORTCUTS
    im, d = canvas(W, H)
    d.polygon([(0, 640), (W, 470), (W, 560), (0, 730)], fill=RED)
    for i, s in enumerate(("NO", "SHORT", "CUTS")):
        text(d, (W / 2, 150 + i * 165), s, fit(d, s, W - 90, top=230), WHITE)
    text(d, (W / 2, 790), "TRAIN  /  ANALYZE  /  IMPROVE", font(40, "Bold"), WHITE, spacing=3)
    paste(im, logo("logo_wordmark.png", 380), W / 2, 880)
    save(grain(im), "poster_1")
    # 2 - ROUND 01
    im, d = canvas(W, H, (16, 16, 18))
    text(d, (W / 2, 330), "01", font(620), RED)
    text(d, (W / 2, 110), "ROUND", font(150), WHITE, spacing=18)
    d.rectangle([60, 640, W - 60, 646], fill=WHITE)
    for i, s in enumerate(("EVERY CHAMPION", "WAS ONCE A BEGINNER")):
        text(d, (W / 2, 705 + i * 62), s, font(62, "ExtraBoldItalic"), WHITE)
    paste(im, logo("logo_mark.png", 130), W / 2, 880)
    save(grain(im), "poster_2")
    # 3 - RED VS BLUE fight card
    im, d = canvas(W, H, RED)
    d.polygon([(0, H), (W, 300), (W, H)], fill=BLUE)
    d.polygon([(0, H - 10), (W, 290), (W, 330), (0, H + 30)], fill=BLACK)
    text(d, (W / 2, 80), "FIGHT NIGHT", fit(d, "FIGHT NIGHT", W - 80, top=150), WHITE)
    text(d, (190, 330), "RED", font(190), WHITE)
    text(d, (W - 190, 700), "BLUE", font(190), WHITE)
    d.ellipse([W / 2 - 78, 440, W / 2 + 78, 596], fill=BLACK, outline=WHITE, width=6)
    text(d, (W / 2, 516), "VS", font(100), WHITE)
    d.rectangle([0, H - 92, W, H], fill=BLACK)
    text(d, (W / 2, H - 48), "MAIN EVENT  -  12 ROUNDS", font(46, "Bold"), WHITE, spacing=2)
    save(grain(im), "poster_3")
    # 4 - values
    im, d = canvas(W, H, WHITE)
    d.rectangle([0, 0, 46, H], fill=RED)
    for i, s in enumerate(("DISCIPLINE", "RESPECT", "WORK", "REPEAT")):
        text(d, (80, 120 + i * 172), s, fit(d, s, W - 120, top=170), BLACK if i != 2 else RED, anchor="lm")
    d.rectangle([80, 760, W - 40, 766], fill=BLACK)
    paste(im, logo("logo_wordmark.png", 420, tint=BLACK), 80 + 210, 850)
    save(grain(im), "poster_4")
    # 5 - lesson card
    im, d = canvas(W, H, (14, 14, 16))
    text(d, (50, 70), "LESSON 01", font(60, "Bold"), RED, anchor="lm", spacing=6)
    text(d, (50, 180), "THE JAB", fit(d, "THE JAB", W - 100, top=230), WHITE, anchor="lm")
    cx, cy = W / 2, 500
    for r, wd in ((170, 3), (115, 3), (60, 3)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(90, 90, 96), width=wd)
    d.line([(cx - 200, cy), (cx + 200, cy)], fill=(90, 90, 96), width=2); d.line([(cx, cy - 200), (cx, cy + 200)], fill=(90, 90, 96), width=2)
    d.line([(80, 650), (cx, cy)], fill=RED, width=10); d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=RED)
    for i, s in enumerate(("CHIN DOWN", "ELBOW IN", "SNAP IT BACK")):
        d.rectangle([50, 728 + i * 62, 74, 752 + i * 62], fill=RED)
        text(d, (96, 740 + i * 62), s, font(52, "ExtraBoldItalic"), WHITE, anchor="lm")
    save(grain(im), "poster_5")
    # 6 - mark on red
    im, d = canvas(W, H, RED)
    stripes(d, W, H, -260, DARK, n=5, gap=120, thick=60)
    paste(im, logo("logo_mark.png", 470, tint=WHITE), W / 2, 400)
    d.rectangle([0, 700, W, 860], fill=BLACK)
    text(d, (W / 2, 780), "FIGHT MOTION", fit(d, "FIGHT MOTION", W - 80, top=140), WHITE)
    text(d, (W / 2, 905), "EST. 2026", font(44, "Bold"), WHITE, spacing=8)
    save(grain(im), "poster_6")


# --------------------------------------------------------------------------- banners, flags, patches
def banners():
    im, d = canvas(2048, 512)
    stripes(d, 2048, 512, 40, RED, n=3, gap=70, thick=40); stripes(d, 2048, 512, 1640, RED, n=3, gap=70, thick=40)
    paste(im, logo("logo_wordmark.png", 1180), 1024, 256)
    save(grain(im, 6, False), "banner_wide")
    im, d = canvas(2048, 512, RED)
    stripes(d, 2048, 512, -40, DARK, n=6, gap=380, thick=150)
    text(d, (1024, 250), "TRAIN  ANALYZE  IMPROVE", fit(d, "TRAIN  ANALYZE  IMPROVE", 1850, top=300), WHITE)
    save(grain(im, 6, False), "banner_red")
    for name, bg, fg in (("flag_black", BLACK, WHITE), ("flag_red", RED, WHITE)):
        im, d = canvas(512, 1536, bg)
        d.rectangle([0, 0, 512, 26], fill=RED if bg == BLACK else BLACK); d.rectangle([0, 1510, 512, 1536], fill=RED if bg == BLACK else BLACK)
        paste(im, logo("logo_mark.png", 400, tint=None if bg == BLACK else WHITE), 256, 300)
        for i, s in enumerate(("TRAIN", "ANALYZE", "IMPROVE")):
            text(d, (256, 760 + i * 200), s, fit(d, s, 430, top=230), fg if i != 1 or bg != BLACK else RED)
        save(grain(im, 6, False), name)
    for name, bg in (("patch_red", RED), ("patch_black", (14, 14, 16)), ("patch_white", WHITE), ("patch_blue", BLUE)):
        im, d = canvas(512, 256, bg)
        d.rectangle([8, 8, 503, 247], outline=WHITE if bg != WHITE else BLACK, width=5)
        paste(im, logo("logo_mark.png", 250, tint=WHITE if bg in (RED, BLUE) else None if bg != WHITE else BLACK), 256, 128)
        save(im, name)
    # ring floor logo and apron, with transparency
    im = Image.new("RGBA", (2048, 2048), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([124, 124, 1924, 1924], outline=WHITE + (235,), width=22)
    d.ellipse([190, 190, 1858, 1858], outline=RED + (235,), width=10)
    paste(im, logo("logo_mark.png", 900), 1024, 900)
    paste(im, logo("logo_wordmark.png", 1150), 1024, 1420)
    a = np.array(im).astype(np.float32); wear = np.array(Image.fromarray((R.random((66, 66)) * 255).astype(np.uint8)).resize((2048, 2048), Image.BICUBIC)).astype(np.float32) / 255
    a[..., 3] *= 0.72 + 0.28 * wear
    save(Image.fromarray(a.astype(np.uint8), "RGBA"), "ring_logo", rgb=False)
    im, d = canvas(2048, 256, BLACK)
    for x in (300, 1024, 1748):
        paste(im, logo("logo_wordmark.png", 560), x, 128)
    d.rectangle([0, 0, 2048, 14], fill=RED); d.rectangle([0, 242, 2048, 256], fill=RED)
    save(im, "apron")
    for name, bg, s in (("corner_red", RED, "RED"), ("corner_blue", BLUE, "BLUE"), ("corner_white", WHITE, "")):
        im, d = canvas(256, 1024, bg)
        paste(im, logo("logo_mark.png", 200, tint=WHITE if bg != WHITE else BLACK), 128, 190)
        if s:
            for i, c in enumerate(s):
                text(d, (128, 420 + i * 150), c, font(170), WHITE)
        save(im, name)


# --------------------------------------------------------------------------- screens and instruments
def dots(im, pitch=4):
    """LED wall look: a dark grid over the picture."""
    a = np.array(im.convert("RGB")).astype(np.float32)
    a[::pitch, :, :] *= 0.45; a[:, ::pitch, :] *= 0.45
    return Image.fromarray(a.astype(np.uint8))


def screens():
    im, d = canvas(1280, 720, (8, 8, 10))
    stripes(d, 1280, 720, -120, DARK, n=4, gap=420, thick=120, lean=0.5)
    paste(im, logo("logo_wordmark.png", 900), 640, 250)
    d.rectangle([0, 430, 1280, 436], fill=RED)
    text(d, (640, 530), "ROUND 1", font(170), WHITE, spacing=10)
    text(d, (640, 655), "TRAIN  /  ANALYZE  /  IMPROVE", font(50, "Bold"), (200, 200, 205), spacing=4)
    save(dots(im), "led_main")
    im, d = canvas(1280, 720, (8, 8, 10))
    d.polygon([(0, 0), (700, 0), (560, 720), (0, 720)], fill=RED); d.polygon([(1280, 0), (720, 0), (580, 720), (1280, 720)], fill=BLUE)
    text(d, (300, 300), "RED", font(260), WHITE); text(d, (980, 300), "BLUE", font(260), WHITE)
    text(d, (300, 520), "BOXER", font(90, "Bold"), WHITE, spacing=8); text(d, (980, 520), "BEGINNER", font(90, "Bold"), WHITE, spacing=8)
    d.ellipse([640 - 95, 360 - 95, 640 + 95, 360 + 95], fill=BLACK, outline=WHITE, width=8); text(d, (640, 360), "VS", font(120), WHITE)
    save(dots(im), "led_versus")
    im, d = canvas(512, 256, (4, 4, 5))
    text(d, (30, 60), "ROUND", font(46, "Bold"), (190, 30, 30), anchor="lm", spacing=4); text(d, (300, 60), "03", font(80, "Bold"), (255, 60, 40), anchor="lm")
    text(d, (256, 170), "2:47", font(170, "Bold"), (255, 60, 40), spacing=10)
    save(im.filter(ImageFilter.GaussianBlur(0.6)), "timer")
    im, d = canvas(512, 512, WHITE)
    d.ellipse([6, 6, 506, 506], outline=BLACK, width=14)
    for k in range(60):
        a = np.radians(k * 6); r0 = 205 if k % 5 == 0 else 225
        d.line([(256 + r0 * np.sin(a), 256 - r0 * np.cos(a)), (256 + 240 * np.sin(a), 256 - 240 * np.cos(a))], fill=BLACK, width=8 if k % 5 == 0 else 3)
    for k, s in enumerate(("12", "3", "6", "9")):
        a = np.radians(k * 90); text(d, (256 + 165 * np.sin(a), 256 - 165 * np.cos(a)), s, font(70, "Bold"), BLACK)
    for ang, ln, wd, c in ((305, 120, 12, BLACK), (60, 185, 8, BLACK), (190, 200, 3, RED)):
        a = np.radians(ang); d.line([(256, 256), (256 + ln * np.sin(a), 256 - ln * np.cos(a))], fill=c, width=wd)
    d.ellipse([242, 242, 270, 270], fill=RED)
    save(im, "clock")
    im, d = canvas(640, 960, (22, 34, 28))
    text(d, (320, 80), "GYM RULES", font(110), WHITE)
    d.rectangle([40, 150, 600, 156], fill=RED)
    for i, s in enumerate(("WRAP YOUR HANDS", "RESPECT YOUR PARTNER", "CONTROL YOUR POWER", "CLEAN YOUR GEAR", "NO EGO IN THE RING", "FINISH EVERY ROUND", "TECHNIQUE FIRST")):
        text(d, (60, 230 + i * 96), "%d" % (i + 1), font(70), RED, anchor="lm")
        text(d, (130, 230 + i * 96), s, fit(d, s, 460, "Bold", top=58), WHITE, anchor="lm")
    paste(im, logo("logo_mark.png", 110), 320, 900)
    save(grain(im, 8, False), "rules")
    im, d = canvas(1024, 640, (20, 22, 22))
    text(d, (512, 70), "WORKOUT OF THE DAY", font(84, "Bold"), (235, 235, 230), spacing=3)
    d.line([(60, 125), (964, 125)], fill=(235, 235, 230), width=4)
    for i, s in enumerate(("3 x 3:00   SHADOW BOXING", "6 x 3:00   HEAVY BAG", "4 x 3:00   PAD WORK", "3 x 2:00   JUMP ROPE", "100   PUSH UPS  /  200   SIT UPS")):
        text(d, (80, 200 + i * 86), s, font(62, "SemiBold"), (235, 235, 230) if i != 1 else (255, 120, 110), anchor="lm")
    save(grain(im.filter(ImageFilter.GaussianBlur(0.7)), 9, False), "chalkboard")
    im, d = canvas(1024, 512, (10, 10, 12))
    stripes(d, 1024, 512, 30, RED, n=3, gap=50, thick=26)
    paste(im, logo("logo_mark.png", 250), 290, 256)
    text(d, (720, 190), "FIGHT MOTION", fit(d, "FIGHT MOTION", 480, top=130), WHITE)
    text(d, (720, 330), "BOXING CLUB", fit(d, "BOXING CLUB", 420, "Bold", top=110), RED, spacing=4)
    save(im, "billboard")
    im, d = canvas(512, 256, (8, 60, 20))
    text(d, (256, 128), "EXIT", font(190, "Bold"), (210, 255, 220), spacing=12)
    save(im, "exit")


# --------------------------------------------------------------------------- patterns for the sets
def patterns():
    n = 512                                                    # chain link, 4 diamonds per tile, alpha
    a = np.zeros((n, n), np.float32); y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    p = n / 4
    for s in (1, -1):
        w = np.abs(((x + s * y) / p) % 1.0 - 0.5) * p
        a = np.maximum(a, np.clip(1.6 - w / 2.4, 0, 1))
    shade = 0.55 + 0.45 * np.sin((x - y) / p * np.pi * 2) ** 2
    rgba = np.dstack([np.full((n, n), 150) * shade, np.full((n, n), 152) * shade, np.full((n, n), 158) * shade, a * 255]).astype(np.uint8)
    save(Image.fromarray(rgba, "RGBA"), "chainlink", rgb=False)
    # night window: cool glow, brighter at the bottom, dirty glass
    h, w = 512, 512
    g = np.linspace(1, 0, h)[:, None] ** 1.6
    base = np.dstack([40 + 70 * (1 - g), 70 + 95 * (1 - g), 130 + 110 * (1 - g)]) * np.ones((1, w, 1))
    dirt = np.array(Image.fromarray((R.random((7, 7)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32) / 255
    save(Image.fromarray(np.clip(base * (0.8 + 0.25 * dirt)[..., None], 0, 255).astype(np.uint8)), "window_night")
    # skyline windows (emissive), 16 x 32 cells
    cw, ch, nx, ny = 32, 32, 16, 32
    a = np.zeros((ny * ch, nx * cw, 3), np.float32) + 5
    lit = R.random((ny, nx)); warm = R.random((ny, nx)); level = R.random((ny, nx))
    for j in range(ny):
        for i in range(nx):
            if lit[j, i] < 0.34:
                c = np.array((255, 190, 110) if warm[j, i] < 0.7 else (170, 205, 255), np.float32) * (0.35 + 0.65 * level[j, i])
                a[j * ch + 7:j * ch + 25, i * cw + 6:i * cw + 26] = c
    save(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), "skyline")
    # studio floor grid and height chart
    im, d = canvas(1024, 1024, (26, 27, 30))
    for k in range(0, 1025, 128):
        d.line([(k, 0), (k, 1024)], fill=(70, 72, 78), width=3 if k % 512 else 5); d.line([(0, k), (1024, k)], fill=(70, 72, 78), width=3 if k % 512 else 5)
    for k in range(0, 1025, 32):
        d.line([(k, 0), (k, 1024)], fill=(40, 41, 45), width=1); d.line([(0, k), (1024, k)], fill=(40, 41, 45), width=1)
    save(im, "grid_floor")
    im, d = canvas(512, 2048, (30, 31, 34))                   # 0.6 m x 2.4 m
    for cm in range(0, 241, 5):
        yy = 2048 - cm * 2048 / 240
        big = cm % 50 == 0; mid = cm % 10 == 0
        d.line([(0, yy), (190 if big else 110 if mid else 60, yy)], fill=WHITE if not big else RED, width=6 if big else 3)
        if mid and cm and cm < 240:
            text(d, (210 if big else 130, yy), "%d" % cm, font(70 if big else 40, "Bold"), WHITE if not big else RED, anchor="lm")
    paste(im, logo("logo_mark.png", 150), 400, 120)
    save(im, "height_chart")
    im, d = canvas(512, 512, (236, 190, 20))                   # hazard stripes
    for k in range(-512, 1024, 128):
        d.polygon([(k, 512), (k + 64, 512), (k + 576, 0), (k + 512, 0)], fill=(14, 14, 16))
    save(grain(im, 10, False), "hazard")
    for s in ("B2", "07"):
        im, d = canvas(512, 512, (0, 0, 0)); im.putalpha(0); d = ImageDraw.Draw(im)
        d.ellipse([20, 20, 492, 492], outline=WHITE + (235,), width=26)
        text(d, (256, 250), s, font(300, "Bold"), WHITE + (235,))
        a = np.array(im).astype(np.float32); wear = np.array(Image.fromarray((R.random((40, 40)) * 255).astype(np.uint8)).resize((512, 512), Image.BICUBIC)).astype(np.float32) / 255
        a[..., 3] *= np.clip(0.35 + 0.9 * wear, 0, 1)
        save(Image.fromarray(a.astype(np.uint8), "RGBA"), "mark_" + s, rgb=False)
    # sprayed logo
    lg = logo("logo_mark.png", 820)
    im = Image.new("RGBA", (1024, 768), (0, 0, 0, 0)); paste(im, lg, 512, 384)
    a = np.array(im).astype(np.float32)
    soft = np.array(Image.fromarray(a[..., 3].astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))).astype(np.float32)
    drip = np.zeros((768, 1024), np.float32)
    for _ in range(26):
        x = int(R.integers(120, 900)); y0 = int(R.integers(250, 600)); ln = int(R.integers(40, 170))
        if a[y0, x, 3] > 100:
            drip[y0:y0 + ln, x - 2:x + 3] = 255
    spray = (R.random((768, 1024)) < 0.5) * soft * 0.6
    a[..., 3] = np.clip(np.maximum(np.maximum(a[..., 3], drip), spray), 0, 255) * 0.92
    a[..., :3] = np.where((a[..., 3:4] > 0) & (a[..., :3].sum(-1, keepdims=True) < 10), np.array(RED, np.float32), a[..., :3])
    save(Image.fromarray(a.astype(np.uint8), "RGBA"), "graffiti", rgb=False)


def scrolls():
    for name, s in (("scroll_1", "\u5fc3\u6280\u4f53"), ("scroll_2", "\u6b66\u9053")):      # shin-gi-tai, budo
        im, d = canvas(384, 1280, (232, 222, 196))
        d.rectangle([0, 0, 384, 70], fill=(60, 20, 22)); d.rectangle([0, 1210, 384, 1280], fill=(60, 20, 22))
        try:
            f = ImageFont.truetype(r"C:\Windows\Fonts\YuGothB.ttc", 250)
            for i, c in enumerate(s):
                d.text((192, 260 + i * (300 if len(s) == 3 else 380)), c, font=f, fill=(16, 14, 14), anchor="mm")
        except OSError:
            paste(im, logo("logo_mark.png", 300, tint=BLACK), 192, 520)
        d.rectangle([150, 1090, 234, 1174], fill=RED); paste(im, logo("logo_mark.png", 70, tint=WHITE), 192, 1132)
        save(grain(im, 7, False), name)
    im, d = canvas(384, 1280, (16, 16, 18))
    d.rectangle([0, 0, 384, 70], fill=RED); d.rectangle([0, 1210, 384, 1280], fill=RED)
    paste(im, logo("logo_mark.png", 320), 192, 330)
    for i, c in enumerate("FIGHT"):
        text(d, (192, 600 + i * 118), c, font(130), WHITE)
    save(grain(im, 7, False), "scroll_3")


if __name__ == "__main__":
    posters(); banners(); screens(); patterns(); scrolls()
