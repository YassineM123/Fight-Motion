"""Edit: rendered shots + graphics + subtitles -> finished picture.
  python edit.py still OUT.jpg t1 t2 ...    check frames (uses preview stills where a shot is not rendered yet)
  python edit.py part K N                   encodes part K of N (build/part_K.mp4)       python edit.py join
"""
import glob, json, math, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, ROOT]
import graphics as gx, render, script
from fm_core import brand_assets as ba, video
W, H, FPS = 1920, 1080, 30; NF = int(script.DURATION * FPS)
BR = ba.load_brand(); RED, WHITE, INK = (227, 20, 30), (255, 255, 255), (16, 16, 19)
BLUE = (30, 120, 255)
ease = lambda u: 1 - (1 - min(1, max(0, u))) ** 3
def back(u): u = min(1, max(0, u)) - 1; return 1 + 2.4 * u ** 3 + 1.4 * u ** 2
def fade(t, a, b, i=.18, o=.18): return max(0., min(1., (t - a) / i, (b - t) / o))


# ---------------------------------------------------------------- sprites (RGBA uint8 arrays, cached)
CACHE = {}
def cached(fn):
    def g(*a):
        k = (fn.__name__,) + a
        if k not in CACHE: CACHE[k] = np.array(fn(*a))
        return CACHE[k]
    return g


def _text(s, font, size, fill, max_w=0):
    f = ba.font(BR, font, size); d = ImageDraw.Draw(Image.new("RGBA", (4, 4))); b = d.textbbox((0, 0), s, font=f)
    if max_w and b[2] - b[0] > max_w: return _text(s, font, int(size * max_w / (b[2] - b[0])), fill)
    im = Image.new("RGBA", (b[2] - b[0] + 8, b[3] - b[1] + 8), (0, 0, 0, 0)); ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), s, font=f, fill=fill); return im


def _shadow(im, blur=10, alpha=.75, pad=30):
    o = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0)); a = Image.new("L", o.size, 0); a.paste(im.getchannel("A").point(lambda v: int(v * alpha)), (pad, pad + 4))
    o.putalpha(a.filter(ImageFilter.GaussianBlur(blur))); o.alpha_composite(im, (pad, pad)); return o


def _slab(w, h, fill, edge=None, sl=.2):
    k = 3; s = int(h * sl); im = Image.new("RGBA", ((w + s) * k, h * k), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.polygon([(s * k, 0), ((w + s) * k - 1, 0), (w * k, h * k - 1), (0, h * k - 1)], fill=fill)
    if edge: d.polygon([(s * k, 0), ((s + 9) * k, 0), (9 * k, h * k - 1), (0, h * k - 1)], fill=edge)
    return im.resize((w + s, h), Image.LANCZOS)


def _icon(ok, d, bg, fg):
    k = 4; s = d * k; im = Image.new("RGBA", (s, s), (0, 0, 0, 0)); g = ImageDraw.Draw(im); g.ellipse((0, 0, s - 1, s - 1), fill=bg); w = int(s * .13)
    if ok: g.line([(.26 * s, .52 * s), (.44 * s, .69 * s), (.75 * s, .33 * s)], fill=fg, width=w, joint="curve")
    else:
        g.line([(.31 * s, .31 * s), (.69 * s, .69 * s)], fill=fg, width=w); g.line([(.69 * s, .31 * s), (.31 * s, .69 * s)], fill=fg, width=w)
    return im.resize((d, d), Image.LANCZOS)


@cached
def label(text, kind):
    bg, ink = {"ok": (WHITE, INK), "bad": (RED, WHITE), "info": ((22, 22, 26), WHITE), "num": (RED, WHITE)}[kind]; h = 58
    t = _text(text, "display", 40, ink); ic = 36 if kind in ("ok", "bad") else 0; w = t.width + ic + (74 if ic else 52); im = _slab(w, h, bg + (246,), RED + (255,) if kind == "info" else None)
    x = 30
    if ic: im.alpha_composite(_icon(kind == "ok", ic, (RED if kind == "ok" else WHITE) + (255,), (WHITE if kind == "ok" else RED) + (255,)), (x, (h - ic) // 2)); x += ic + 10
    im.alpha_composite(t, (x, (h - t.height) // 2)); return _shadow(im, 9, .8, 24)


@cached
def big(text, kind, size=128, max_w=640):
    if kind == "plain": return _shadow(_text(text, "heavy", size, WHITE, max_w), 16, .95, 44)
    t = _text(text, "heavy", int(size * .8), INK if kind == "ok" else WHITE, max_w - 170); h = int(size * 1.02); ic = int(h * .56)
    im = _slab(t.width + ic + 96, h, (WHITE if kind == "ok" else RED) + (250,)); im.alpha_composite(_icon(kind == "ok", ic, (RED if kind == "ok" else WHITE) + (255,), (WHITE if kind == "ok" else RED) + (255,)), (42, (h - ic) // 2))
    im.alpha_composite(t, (42 + ic + 18, (h - t.height) // 2)); return _shadow(im, 16, .9, 44)


@cached
def txt(s, font, size, col): return _shadow(_text(s, font, size, col), 9, .9, 26)
@cached
def word(s, on):                                             # common baseline: every word sits in a box of the same height
    f = ba.font(BR, "display", 56); d = ImageDraw.Draw(Image.new("RGBA", (4, 4))); w = int(d.textlength(s, font=f)) + 6
    im = Image.new("RGBA", (w, 64), (0, 0, 0, 0)); ImageDraw.Draw(im).text((2, 51), s, font=f, fill=WHITE, anchor="ls"); return _shadow(im, 7, 1, 20)
@cached
def box(w, h, col, a): return _slab(w, h, col + (a,))
@cached
def tag(s, who):
    t = _text(s, "display", 38, WHITE); im = _slab(t.width + 50, 52, (RED if who == "red" else (0, 84, 230)) + (245,)); im.alpha_composite(t, (30, (52 - t.height) // 2)); return _shadow(im, 9, .8, 24)
@cached
def logo(h):
    im = Image.open(os.path.join(ROOT, BR["logo_wordmark"])).convert("RGBA"); im = im.crop(im.getbbox()); return _shadow(im.resize((int(im.width * h / im.height), h), Image.LANCZOS), 8, .8, 24)
@cached
def card(num, name):
    n = _text(num, "heavy", 210, RED); t = _text(name, "heavy", 168, WHITE, 640); im = Image.new("RGBA", (max(n.width, t.width) + 60, n.height + t.height + 60), (0, 0, 0, 0))
    im.alpha_composite(n, (34, 0)); im.alpha_composite(_slab(150, 10, RED + (255,)), (n.width + 60, n.height - 22)); im.alpha_composite(t, (10, n.height + 26)); return _shadow(im, 20, .95, 60)
@cached
def subscribe(k):
    t = _text("SUBSCRIBE", "heavy", 74, WHITE); h = 116; im = _slab(t.width + 170, h, RED + (255,)); tri = Image.new("RGBA", (180, 180), (0, 0, 0, 0)); ImageDraw.Draw(tri).polygon([(24, 10), (168, 90), (24, 170)], fill=WHITE + (255,))
    im.alpha_composite(tri.resize((56, 56), Image.LANCZOS), (50, 30)); im.alpha_composite(t, (124, (h - t.height) // 2)); return _shadow(im, 20, .9, 50)


def blit(img, sp, cx, cy, a=1., scale=1., anchor="c"):
    if a <= .004: return
    if abs(scale - 1) > .004: sp = cv2.resize(sp, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    h, w = sp.shape[:2]; x = int(round(cx - (w / 2 if anchor == "c" else 0 if anchor == "l" else w))); y = int(round(cy - h / 2)); x0, y0, x1, y1 = max(0, x), max(0, y), min(img.shape[1], x + w), min(img.shape[0], y + h)
    if x0 >= x1 or y0 >= y1: return
    s = sp[y0 - y:y1 - y, x0 - x:x1 - x]; al = s[..., 3:4].astype(np.float32) * (a / 255); r = img[y0:y1, x0:x1]
    img[y0:y1, x0:x1] = (r + (s[..., 2::-1].astype(np.float32) - r) * al + .5).astype(np.uint8)


def shape(img, a, fn, pts=None):
    """vector drawing with transparency"""
    if a <= .01: return
    c = img.copy(); fn(c); cv2.addWeighted(c, a, img, 1 - a, 0, img)
I = lambda p: (int(round(p[0] * 16)), int(round(p[1] * 16)))
def line(c, p, q, col, w): cv2.line(c, I(p), I(q), col[::-1], w, cv2.LINE_AA, 4)
def poly(c, pts, col): cv2.fillPoly(c, [np.array([I(p) for p in pts], np.int32)], col[::-1], cv2.LINE_AA, 4)
def arrow(c, p, q, col, w=16):
    d = np.subtract(q, p).astype(float); L = np.hypot(*d); u = d / max(L, 1e-6); n = np.array((-u[1], u[0])); b = np.array(q) - u * w * 2.6; poly(c, [np.array(p) + n * w / 2, b + n * w / 2, b - n * w / 2, np.array(p) - n * w / 2], col); poly(c, [q, b + n * w * 1.5, b - n * w * 1.5], col)


# ---------------------------------------------------------------- pictures and tracks
SH = {}
def shots_table():
    if not SH:
        for s, d, f in render.folders(): SH[s["id"]] = {"s": s, "dir": f, "prev": f.replace("frames", "preview", 1), "bake": f.replace("frames", "bake", 1), "n": d["n"]}
    return SH


def track(sh):
    if "T" not in sh:
        p = next((x + "/track.json" for x in (sh["dir"], sh["bake"], sh["prev"]) if os.path.exists(x + "/track.json")), None)
        if not p: sh["T"] = None; return None
        T = json.load(open(p)); C = T["cams"]; loc = np.array([c[0] for c in C]); q = np.array([c[1] for c in C]); fl = np.array([c[2] for c in C]) / 36 * W
        w, x, y, z = q.T; R = np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1), np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1), np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], 1)
        A = {w_: {k: np.array([J[k] for J in js]) for k in js[0]} for w_, js in T["actors"].items()}
        for a in A.values():                                 # graphics follow a slightly smoothed joint
            a["_s"] = {k: np.stack([np.convolve(np.pad(v[:, c], 3, mode="edge"), np.hanning(9)[1:-1] / np.hanning(9)[1:-1].sum(), "valid") for c in range(3)], 1) for k, v in a.items()}
        sh["T"] = {"loc": loc, "R": R, "f": fl, "A": A}
    return sh["T"]


class View:
    def __init__(s, sh, i): s.T = track(sh); s.i = min(i, len(s.T["loc"]) - 1)
    def px(s, p): c = s.T["R"][s.i].T @ (np.asarray(p, float) - s.T["loc"][s.i]); k = s.T["f"][s.i] / -c[2]; return np.array((W / 2 + c[0] * k, H / 2 - c[1] * k))
    def j(s, who, name, di=0, smooth=True): a = s.T["A"][who]; a = a["_s"] if smooth else a; v = a[name]; return v[min(len(v) - 1, max(0, s.i + di))]
    def on(s, who, name): return s.px(s.j(who, name))


def source(t):
    """(shot, frame index) shown at episode time t"""
    for (a, sid, src), b in zip(gx.INSERTS, [x[0] for x in gx.INSERTS[1:]] + [15.0]):
        if a <= t < b: sh = SH[sid]; return sh, int(round((src + t - a - sh["s"]["t0"]) * FPS))
    for sh in SH.values():
        if sh["s"]["t0"] - 1e-6 <= t < sh["s"]["t1"] - 1e-6: return sh, int(round((t - sh["s"]["t0"]) * FPS))
    raise ValueError(t)


def picture(sh, i):
    p = "%s/f_%04d.png" % (sh["dir"], i + 1)
    if os.path.exists(p): return cv2.imread(p)
    fs = sorted(glob.glob(sh["prev"] + "/f_*.png") or glob.glob(sh["prev"].rsplit("_", 1)[0] + "_*/f_*.png")); assert STILL and fs, "missing frame " + p
    return cv2.resize(cv2.imread(min(fs, key=lambda f: abs(int(f[-8:-4]) - i - 1))), (W, H), interpolation=cv2.INTER_CUBIC)
STILL = False
yy, xx = np.mgrid[0:H, 0:W]; VIG = 1 - .30 * np.clip(((xx - W / 2) / (W * .62)) ** 2 + ((yy - H / 2) / (H * .74)) ** 2, 0, 1) ** 1.4
LOW = np.clip((yy - 860) / 220, 0, 1) ** 1.2 * .55; VIG = (VIG * (1 - LOW))[..., None].astype(np.float32)
CURVE = np.array([255 * (min(1, max(0, (x / 255) ** .94 * 1.05 - .004))) for x in range(256)], np.float32)


# ---------------------------------------------------------------- body-pinned drawings per shot
def ring(c, v, p, r, col, w=5, phase=1.):
    pts = [v.px((p[0] + r * math.cos(a), p[1] + r * math.sin(a), .004)) for a in np.linspace(0, 2 * math.pi * phase, max(3, int(48 * phase) + 1))]
    for a, b in zip(pts, pts[1:]): line(c, a, b, col, w)
def floor_arrow(c, v, p, d, L, col, wd=.05):
    d = np.array(d, float) / np.hypot(*d); n = np.array((-d[1], d[0])); p = np.array(p[:2], float); q = p + d * L; b = q - d * wd * 2.8; F = lambda x: v.px((x[0], x[1], .003))
    poly(c, [F(p + n * wd / 2), F(b + n * wd / 2), F(b - n * wd / 2), F(p - n * wd / 2)], col); poly(c, [F(q), F(b + n * wd * 1.5), F(b - n * wd * 1.5)], col)
def fwd(facing): a = math.radians(facing); return np.array((math.sin(a), -math.cos(a)))
def ball(v, who, s): p = v.j(who, "ball_" + s); return np.array((p[0], p[1], 0.))


def number(img, v, p, n, a, side):
    q = v.px(p); blit(img, box(58, 62, RED if n == "1" else (30, 30, 34), 245), q[0] + side, q[1] - 34, a); blit(img, txt(n, "heavy", 54, WHITE), q[0] + side, q[1] - 34, a)


def bracket(img, v, p, q, text, a, col=WHITE, off=(0, 0)):
    P, Q = v.px(p) + off, v.px(q) + off
    def f(c):
        line(c, P, Q, col, 5)
        for x in (P, Q): line(c, x - (0, 14), x + (0, 14), col, 5)
    shape(img, a, f); E = max(P, Q, key=lambda z: z[0]); blit(img, label(text, "info"), E[0] + 26, E[1] - 8, a, 1, "l")


def drawings(img, sh, v, t):
    P = gx.P; id = sh["s"]["id"]
    if id == "s_b":
        a = fade(t, P("s2") + .3, 44.2, .3)
        shape(img, .9 * a, lambda c: [ring(c, v, ball(v, "red", s), .15, WHITE, 4, ease((t - P("s2") - .3) / .6)) for s in "lr"])
        bracket(img, v, ball(v, "red", "l"), ball(v, "red", "r"), "SHOULDER WIDTH", fade(t, 38.25, P("s2", 1) + .05, .25))
        a = fade(t, P("s2", 1) + .1, P("s2", 1) + 2.0, .2, .3)
        if a: b = v.T["A"]["red"]["ball_l"][int((P("s2", 1) - .1 - sh["s"]["t0"]) * FPS)]; shape(img, .95 * a, lambda c: floor_arrow(c, v, b + (fwd(38) * .17).tolist().__add__([0]), fwd(38), .30 * ease((t - P("s2", 1)) / .5) + .1, RED, .055))
    if id == "s_d":
        a = fade(t, 50.1, 54.4, .3); l, r = ball(v, "red", "l"), ball(v, "red", "r"); pel = v.j("red", "pelvis"); d = l - r; u = float(((pel - r) * d)[:2].sum() / (d * d)[:2].sum())
        T = v.T["A"]["red"]; i0 = 12; u0 = float((((T["pelvis"] - T["ball_r"]) * (T["ball_l"] - T["ball_r"]))[i0, :2]).sum() / ((T["ball_l"] - T["ball_r"])[i0, :2] ** 2).sum()); share = .5 + (u - u0)
        top, bot = v.px(pel + (0, 0, .75)), v.px((pel[0], pel[1], 0))
        def f(c):
            for k in range(0, 24, 2): line(c, top + (bot - top) * k / 24, top + (bot - top) * (k + 1.1) / 24, RED, 5)
            ring(c, v, l, .13, WHITE, 4); ring(c, v, r, .13, WHITE, 4)
        shape(img, .92 * a, f); x0, y0, w = 1330, 330, 420
        def g(c):
            cv2.rectangle(c, (x0, y0), (x0 + w, y0 + 22), (60, 60, 64), -1); k = int(x0 + w * (1 - share)); cv2.rectangle(c, (k, y0), (x0 + w, y0 + 22), RED[::-1], -1); cv2.rectangle(c, (k - 5, y0 - 16), (k + 5, y0 + 38), (255, 255, 255), -1)
        shape(img, a, g); f_ = int(round(share * 100)); blit(img, txt("BACK  %d%%" % (100 - f_), "display", 46, WHITE), x0 - 26, y0 + 72, a, 1, "l"); blit(img, txt("%d%%  FRONT" % f_, "display", 46, WHITE), x0 + w + 26, y0 + 72, a, 1, "r")
        blit(img, txt("WEIGHT", "heavy", 64, WHITE), x0 - 26, y0 - 62, a, 1, "l")
    if id == "s_e":
        td = P("s5", 3); l, r = ball(v, "red", "l"), ball(v, "red", "r"); bad = td + .5 < t < td + 2.45; a = fade(t, P("s5", 1) + .1, 63.2, .3); col = RED if bad else WHITE
        if a:
            q = [l + (.09, .02, 0), l + (-.09, .02, 0), r + (-.09, -.02, 0), r + (.09, -.02, 0)]
            shape(img, .30 * a, lambda c: poly(c, [v.px(x) for x in q], col)); shape(img, .95 * a, lambda c: [line(c, v.px(x), v.px(y), col, 4) for x, y in zip(q, q[1:] + q[:1])])
        if t < td - .1: bracket(img, v, (l[0], l[1], 0), (r[0], l[1], 0), "YOUR BASE", fade(t, P("s5", 2), td - .1))
    if sh["s"].get("push"):
        tp = sh["s"]["push"]; who = sh["s"]["actors"][0][0]; a = fade(t, tp - .55, tp + .5, .15, .25)
        if a:
            c0 = v.on(who, "spine") if False else (v.on(who, "upperarm_l") + v.on(who, "pelvis")) / 2; k = 150 * (1 - ease((t - tp + .55) / .5)); shape(img, a, lambda c: arrow(c, c0 + (430 + k, 0), c0 + (95 + k, 0), RED, 34)); blit(img, txt("PUSH", "heavy", 64, WHITE), c0[0] + 330 + k, c0[1] - 74, a)
    if id == "f_b":
        for s, k, t0 in (("l", "1", P("f2", 1)), ("r", "2", P("f2", 2))):
            a = fade(t, t0, 90, .2); shape(img, a, lambda c: ring(c, v, ball(v, "red", s), .13, RED if k == "1" else WHITE, 6, ease((t - t0) / .4))); number(img, v, ball(v, "red", s), k, a, 190 if k == "1" else -180)
        a = fade(t, P("f2") + .1, P("f2", 1) - .05); q = v.px(ball(v, "red", "l")); shape(img, a, lambda c: arrow(c, q + (130, -20), q + (420, -20), RED, 26))
    if id in ("f_c", "f_d", "c_b"):
        seq = {"f_c": [(P("f3", 1), P("f3", 3), (1, 0), "l"), (P("f3", 4), 97.2, (-1, 0), "r")], "f_d": [(P("f4", 0), P("f4", 2) - .1, (-1, 0), "l"), (P("f4", 2), 103.7, (1, 0), "r")],
               "c_b": [(a, b, d, s) for (a, b, n), d, s in zip(gx.CUES[:4], ((0, 1), (0, -1), (-1, 0), (1, 0)), "lrlr")]}[id]
        for a0, b0, d, s in seq:
            a = fade(t, a0, b0, .15, .25)
            if a:
                m = (ball(v, "red", "l") + ball(v, "red", "r")) / 2; o = np.array(d, float); st = m[:2] + o * .52; shape(img, .95 * a, lambda c: floor_arrow(c, v, st, o, .15 + .45 * ease((t - a0) / .45), RED, .15)); shape(img, .95 * a, lambda c: ring(c, v, ball(v, "red", s), .14, RED, 6))
                if id != "c_b": o2 = ball(v, "red", "r" if s == "l" else "l"); z = 1 if v.px(ball(v, "red", s))[0] > v.px(o2)[0] else -1; number(img, v, ball(v, "red", s), "1", a, 100 * z); number(img, v, o2, "2", a, -100 * z)
    if id == "f_e":
        a = fade(t, 104.0, 108.7, .3); bracket(img, v, ball(v, "red", "l"), ball(v, "red", "r"), "SAME STANCE, EVERY STEP", a)
    if id == "f_f":
        a = fade(t, 109.6, 116.8, .3); l, r = ball(v, "blue", "l"), ball(v, "blue", "r"); shape(img, .95 * a, lambda c: [ring(c, v, l, .12, RED, 5), ring(c, v, r, .12, RED, 5), line(c, v.px(l), v.px(r), RED, 5)])
    if id == "g_c":
        a = fade(t, P("g3", 1), 144.2, .15); q = (v.on("blue", "head") + v.on("blue", "head_top")) / 2; r = 118 + 7 * math.sin(t * 9)
        def f(c): cv2.circle(c, I(q), int(r * 16), RED[::-1], 7, cv2.LINE_AA, 4); [line(c, q + np.array(d) * (r - 26), q + np.array(d) * (r + 30), RED, 7) for d in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        shape(img, .95 * a, f)
    if sh["s"].get("trail"):
        who = sh["s"]["actors"][0][0]; pts = [v.px(v.j(who, sh["s"]["trail"], d)) for d in range(-26, 1)]
        ln = sum(np.hypot(*(b - a)) for a, b in zip(pts, pts[1:]))
        if ln > 60 and id != "p_g":
            for k, (a, b) in enumerate(zip(pts, pts[1:])):
                if np.hypot(*(b - a)) > .8: shape(img, .75 * (k / 26) ** 1.3, lambda c: line(c, a, b, RED, 4 + k // 4))
    if id == "p_b":
        a = fade(t, P("p2", 1), P("p2", 2) + .2, .3); i0 = int((P("p2", 2) + 1.2 - sh["s"]["t0"]) * FPS); A = v.T["A"]["red"]["fist_l"]; p, q = v.px(A[5]), v.px(A[i0])
        shape(img, .9 * a, lambda c: [line(c, p + (q - p) * k / 22, p + (q - p) * (k + 1.1) / 22, WHITE, 4) for k in range(0, 22, 2)]); blit(img, label("STRAIGHT LINE", "info"), *((p + q) / 2 + (40, -92)), a)
    if id == "p_f":
        chain = [("foot_r", 1), ("calf_r", 1.45), ("thigh_r", 2), ("pelvis", 2.4), ("upperarm_r", 3), ("lowerarm_r", 3.5), ("fist_r", 4)]; ts = [0] + [P("p6", k) for k in (1, 2, 3, 4)] + [P("p6", 4) + .5]
        lv = np.interp(t, ts, [0, 1, 2, 3, 3.6, 4]); pts = [(v.on("red", n), k) for n, k in chain]
        if t > ts[1]:
            def f(c, w, col):
                for (a, ka), (b, kb) in zip(pts, pts[1:]):
                    u = min(1, max(0, (lv - ka) / (kb - ka)))
                    if u > 0: line(c, a, a + (b - a) * u, col, w)
            shape(img, .30, lambda c: f(c, 26, RED)); shape(img, .95, lambda c: f(c, 8, (255, 90, 80)))
    if id == "p_h":
        a = fade(t, gx.P("p7", 3) + .4, 204.8, .2); pel = v.j("red", "pelvis"); top, bot = v.px(pel + (0, 0, .8)), v.px((pel[0], pel[1], 0)); shape(img, .85 * a, lambda c: [line(c, top + (bot - top) * k / 24, top + (bot - top) * (k + 1.1) / 24, WHITE, 5) for k in range(0, 24, 2)])


def subtitles(img, t, a=1.):
    for l in gx.VO.values():
        if not l["t0"] - .05 <= t <= l["t1"] + .5: continue
        ph = l["phrases"]; k = max([i for i, p in enumerate(ph) if p["t0"] - .05 <= t] or [0]); p = ph[k]
        if t > p["t1"] + .45: return
        ws = [(w[0].upper(), w[1]) for w in p["words"]]; rows = [ws]
        if sum(len(w[0]) + 1 for w in ws) > 40:
            tot, c, cut = sum(len(w[0]) + 1 for w in ws), 0, 0
            for i, w in enumerate(ws):
                c += len(w[0]) + 1
                if c >= tot / 2: cut = i + 1; break
            rows = [ws[:cut], ws[cut:]]
        cur = max([i for i, w in enumerate(ws) if w[1] <= t + .02] or [0]); n = 0; u = ease((t - p["t0"] + .05) / .12)
        for r, row in enumerate(rows):
            sp = [word(w[0], False) for w in row]; gap = 15; tw = sum(s.shape[1] - 40 for s in sp) + gap * (len(sp) - 1); x = W / 2 - tw / 2; y = 1014 - 60 * (len(rows) - 1 - r) + 10 * (1 - u)
            for s in sp:
                w = s.shape[1] - 40
                if n == cur: blit(img, box(int(w + 12), 58, RED, 240), x + w / 2, y, u * a)
                blit(img, s, x + w / 2, y, u * a); x += w + gap; n += 1
        return


def pill(img, text, x, y, a): blit(img, label(text, "info"), x, y, a, 1, "l")


def hud(img, t, sh):
    P = gx.P
    # chapter tag, progress bar, logo: always at the same place
    if t < 298.0: blit(img, logo(38), W - 48, 66, .95 * fade(t, 0, 298, .3, .3), 1, "r")
    ch = next((s for s in script.SECTIONS if s["t0"] <= t < s["t1"]), None)
    if ch.get("number"):
        a = fade(t, ch["t0"] + 3.4, ch["t1"], .3, .2); blit(img, box(74, 54, RED, 255), 104, 66, a); blit(img, txt(ch["number"], "display", 42, WHITE), 104, 66, a); blit(img, txt(ch["name"], "display", 46, WHITE), 132, 66, a, 1, "l")
    y = H - 12; main = script.SECTIONS[1:]; x = 48; tw = W - 96 - 6 * (len(main) - 1); a = fade(t, 15, 299, .5)
    if a:
        def f(c):
            xx_ = x
            for s in main:
                w = tw * (s["t1"] - s["t0"]) / 285; cv2.rectangle(c, (int(xx_), y - 5), (int(xx_ + w), y), (92, 92, 98), -1); u = min(1, max(0, (t - s["t0"]) / (s["t1"] - s["t0"])))
                if u > 0: cv2.rectangle(c, (int(xx_), y - 5), (int(xx_ + w * u), y), RED[::-1], -1)
                xx_ += w + 6
        shape(img, a, f)
    # chapter opening
    for t0, n, name in gx.CARDS:
        a = fade(t, t0 + .12, t0 + 3.3, .12, .3); u = ease((t - t0 - .12) / .4); blit(img, card(n, name), 60 - 260 * (1 - u), 430, a, 1, "l")
    # hook
    if P("h1", 1) - .02 < t < 4.6:
        u = (t - P("h1", 1)) / .22; blit(img, big("WRONG", "bad", 190, 980), 1330, 330, min(1, u * 3), 1.6 - .6 * ease(u)); shape(img, .85 * min(1, u * 3), lambda c: cv2.rectangle(c, (0, 0), (W - 1, H - 1), RED[::-1], 22))
    if 8.6 <= t < 11.9:
        a = fade(t, P("h3") + .1, 11.9, .15); blit(img, txt("5 MINUTES", "heavy", 120, WHITE), 92, 330, a, 1, "l"); a = fade(t, P("h3") + .9, 11.9, .15); blit(img, txt("4 FUNDAMENTALS", "heavy", 84, (255, 64, 70)), 94, 440, a, 1, "l")
    for k, (t0, n, name) in enumerate(gx.HOOK4):
        e = gx.HOOK4[k + 1][0] - .06 if k < 3 else 15.0
        if t0 - .06 <= t < e: u = ease((t - t0 + .06) / .16); blit(img, card(n, name), 90 - 120 * (1 - u), 440, u, 1, "l")
    # introduction
    if 15 <= t < 20.2:
        a = fade(t, P("i1", 1) + .1, 20.2, .2, .25); u = ease((t - P("i1", 1) - .1) / .4); blit(img, label("EPISODE 01", "num"), 66, 330, a, 1, "l"); blit(img, txt("FROM ZERO", "heavy", 150, WHITE), 66 - 90 * (1 - u), 445, a, 1, "l"); blit(img, txt("TO BOXER", "heavy", 150, (255, 50, 58)), 66 - 150 * (1 - u), 580, a, 1, "l")
    if 20.2 <= t < 23.0: blit(img, big("EVERY ANGLE", "plain", 120), 80, 420, fade(t, 20.6, 23, .2, .1), 1, "l")
    if 23.0 <= t < 25.5: blit(img, big("COMMON MISTAKES", "bad", 104, 700), 60, 420, fade(t, 23.25, 25.5, .15, .1), 1, "l")
    if 25.5 <= t < 30: blit(img, big("TRAIN WITH ME", "plain", 110, 700), W / 2, 120, fade(t, P("i3", 1), 30, .2, .1))
    # footwork rule
    a = fade(t, P("f1", 1) + .2, 85.0, .2, .1); blit(img, big("ONE RULE", "plain", 120), W - 70, 430, a, 1, "r")
    # big words
    for t0, t1, s, pos, kind in gx.BIG:
        if t0 <= t < t1:
            u = (t - t0) / .22; a = fade(t, t0, t1, .10, .14); k = 1.25 - .25 * ease(u)
            if pos == "right": blit(img, big(s, kind, 128 if len(s) < 12 else 84, 640), W - 60, 330, a, k, "r")
            else: i = int(pos[-1]); blit(img, box(12, 70, RED, 255), 88, 330 + 104 * i, a); blit(img, big(s, kind, 92), 82, 330 + 104 * i, a, 1, "l")
    for t0, t1 in gx.SLOW:
        a = fade(t, t0, t1, .2, .2)
        if a: blit(img, label("SLOW MOTION", "num"), W - 60, 160, a, 1, "r"); shape(img, .55 * a, lambda c: cv2.rectangle(c, (14, 14), (W - 15, H - 15), (255, 255, 255), 3))
    # challenge
    if 220 <= t < 227:
        a = fade(t, 220.15, P("c1", 1) - .05, .12, .15); blit(img, big("YOUR TURN", "plain", 210, 1100), W / 2, 420, a, 1.3 - .3 * ease((t - 220.15) / .3))
        for k in range(3):
            n, d = gx.ROUNDS[k + 1]; a = fade(t, P("c1", 1) + .25 * k, 227, .15, .15); blit(img, label(n + ":  " + d, "info"), W / 2, 215 + 72 * k - 40, a)
    rd = sh["s"].get("round")
    if rd:
        n, r0, r1 = rd; name, d = gx.ROUNDS[n]; a = fade(t, sh["s"]["t0"] + .1, sh["s"]["t1"], .2, .15); left = max(0., r1 - t) if t >= r0 else None; cx, cy = 1660, 400; u = 1. if left is None else left / 12.; hot = left is not None and left <= 3
        def f(c):
            cv2.circle(c, (cx, cy), 142, (20, 18, 18), -1, cv2.LINE_AA); cv2.circle(c, (cx, cy), 128, (70, 70, 74), 16, cv2.LINE_AA); cv2.ellipse(c, (cx, cy), (128, 128), -90, 0, 360 * u, RED[::-1], 16, cv2.LINE_AA)
        shape(img, .93 * a, f); s = "READY" if left is None else "%d" % math.ceil(left) if left > 0 else "TIME"; blit(img, big(s, "plain", 70 if len(s) > 2 else 150), cx, cy, a, 1 + (.16 * (1 - (left % 1 if left else 0)) if False else (.14 * max(0, (left % 1) - .75) * 4 if hot else 0)))
        blit(img, label(name, "num"), cx, cy - 208, a); blit(img, txt(d, "heavy", 62, WHITE), cx, cy + 196, a)
        for a0, b0, w in gx.CUES:
            if a0 <= t < b0: blit(img, big(w, "plain", 112 if n < 3 else 84, 560), *((80, 420, fade(t, a0, b0, .12, .15), 1.2 - .2 * ease((t - a0) / .2), "l") if n < 3 else (W * .40, 120, fade(t, a0, b0, .12, .15), 1.2 - .2 * ease((t - a0) / .2), "c")))
    # recap
    if 275 <= t < 290:
        for k, (t0, n, d) in enumerate(gx.RECAP):
            a = fade(t, 275.5 + .12 * k, 290, .2, .2); on = t >= t0; u = ease((t - t0) / .25); y0 = 300 + 128 * k
            blit(img, box(96, 84, RED if on else (52, 52, 57), 255), 122, y0, a); blit(img, txt("%d" % (k + 1), "heavy", 62, WHITE), 122, y0, a); blit(img, txt(n, "heavy", 76, WHITE if on else (150, 150, 156)), 176, y0 - 14, a, 1, "l")
            if on: blit(img, txt(d, "label", 36, (235, 235, 238)), 180, y0 + 42, a * u, 1, "l")
    # ending
    if t >= 290:
        a = fade(t, P("e1", 1), 293.4, .12, .1); blit(img, subscribe(0), 1440, 380, a, (1.35 - .35 * ease((t - P("e1", 1)) / .2)) * (1 + .03 * math.sin((t - P("e1", 1)) * 9)))
        a = fade(t, P("e1", 2) + .2 if P("e1", 2) > 293.4 else 293.55, 297.95, .2, .3); blit(img, label("NEXT EPISODE  02", "num"), W / 2, 96, a); blit(img, big("MASTER YOUR DEFENSE", "plain", 124, 1300), W / 2, 200, a)


def endcard(img, t):
    a = ease((t - 297.95) / .5)
    if a <= 0: return img
    img = (img * (1 - .80 * a)).astype(np.uint8); blit(img, logo(150), W / 2, 400, a, 1.08 - .08 * a); blit(img, subscribe(0), W / 2, 640, a); blit(img, txt("EPISODE 02:  MASTER YOUR DEFENSE", "display", 56, WHITE), W / 2, 800, a)
    return img


def wipe(img, t):
    """red diagonal blades across every chapter change"""
    for s in script.SECTIONS[1:]:
        u = (t - s["t0"] + .20) / .42
        if 0 < u < 1:
            for k, (col, w, lag) in enumerate((((12, 12, 14), 900, 0), (RED, 620, .10), ((255, 255, 255), 60, .16))):
                x = -1300 + (W + 2600) * min(1, max(0, (u - lag) / (1 - .16))); cv2.fillPoly(img, [np.array([(x, 0), (x + w, 0), (x + w - 420, H), (x - 420, H)], np.int32)], col[::-1], cv2.LINE_AA)


def frame(i, subs=True):
    t = i / FPS; shots_table(); sh, k = source(t); k = min(sh["n"] - 1, max(0, k)); img = picture(sh, k)
    if any(0 <= t - c < .10 for c in (0, 1.9, 4.6, 8.6)) or 11.9 <= t < 15: z = 1.0 + .05 * (1 - ease((t - max(c for c in (0, 1.9, 4.6, 8.6, 11.9, *[x[0] for x in gx.INSERTS]) if c <= t)) / .3)); M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, z); img = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR)
    img = np.minimum(CURVE[img] * VIG, 255).astype(np.uint8)
    if P_BAD <= t < 4.6: g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); img = cv2.addWeighted(img, .45, cv2.merge([g, g, g]), .55, 0)
    ins = 11.9 <= t < 15
    if track(sh) and not ins:
        v = View(sh, k); drawings(img, sh, v, t)
        for sid, who, s in gx.TAGS:
            if sid == sh["s"]["id"]: q = v.on(who, "head_top"); blit(img, tag(s, who), q[0], q[1] - 62, fade(t, sh["s"]["t0"] + .1, sh["s"]["t1"] + 1))
        for t0, t1, who, jn, s, dx, dy, kind in gx.PIN:
            if t0 <= t < t1 and who in v.T["A"]:
                u = ease((t - t0) / .28); a = fade(t, t0, t1, .12, .15); q = v.on(who, jn); c = q + np.array((dx, dy)) * (.75 + .25 * u); sp = label(s, kind); hw = sp.shape[1] / 2 - 30; c[0] = min(W - 40 - hw, max(40 + hw, c[0])); e = np.array((c[0] - np.sign(c[0] - q[0]) * min(hw, abs(c[0] - q[0])), c[1])); col = RED if kind in ("bad", "num") else WHITE
                shape(img, .95 * a, lambda m: (line(m, q, q + (e - q) * u, col, 4), cv2.circle(m, I(q), int(11 * 16), col[::-1], -1, cv2.LINE_AA, 4), cv2.circle(m, I(q), int((17 + 5 * math.sin(t * 7)) * 16), col[::-1], 3, cv2.LINE_AA, 4))); blit(img, sp, *c, a)
    hud(img, t, sh); img = endcard(img, t)
    if subs and t < 297.9: subtitles(img, t)
    wipe(img, t); return img
P_BAD = gx.P("h1", 1)


def main():
    global STILL
    mode = sys.argv[1]; shots_table(); B = render.BUILD
    if mode == "still":
        STILL = True; ts = [float(x) for x in sys.argv[3:]]; cols = 3 if len(ts) > 2 else len(ts); w = 960 if cols < 3 else 700; h = w * 9 // 16; im = np.zeros((h * math.ceil(len(ts) / cols), w * cols, 3), np.uint8)
        for n, t in enumerate(ts): f = cv2.resize(frame(int(round(t * FPS))), (w, h), interpolation=cv2.INTER_AREA); cv2.putText(f, "%.1f" % t, (6, h - 8), 0, .6, (0, 255, 255), 2); r, c = divmod(n, cols); im[r * h:(r + 1) * h, c * w:(c + 1) * w] = f
        cv2.imwrite(sys.argv[2], im, [cv2.IMWRITE_JPEG_QUALITY, 90])
    elif mode == "part":
        k, n = int(sys.argv[2]), int(sys.argv[3]); a, b = NF * k // n, NF * (k + 1) // n; cv2.setNumThreads(2)
        cmd = [video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-framerate", "30", "-i", "pipe:0", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-crf", "17", "-preset", "medium", "-g", "60", "-threads", "3"] + video.X264 + [B + "/part_%d.mp4" % k]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(a, b): p.stdin.write(frame(i).tobytes())
        p.stdin.close(); assert p.wait() == 0; print("part", k, b - a, "frames")
    elif mode == "join":
        n = int(sys.argv[2]); lst = B + "/parts.txt"; open(lst, "w").write("".join("file 'part_%d.mp4'\n" % k for k in range(n))); out = os.path.join(HERE, "output", "FightMotion_EP01_From_Zero_to_Boxer.mp4")
        video.run([video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", os.path.join(HERE, "output", "audio", "mix.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", "300", "-movflags", "+faststart", out]); print(out, video.probe(out))


if __name__ == "__main__": main()
