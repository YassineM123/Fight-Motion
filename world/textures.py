"""Fight Motion world - tileable PBR texture sets, made with numpy and OpenCV (no downloads, no licences).

  .venv/Scripts/python.exe world/textures.py [--size 1024] [name ...]

Every set is two files in assets/world/textures:
  <name>_BC.png   base colour (sRGB)
  <name>_HR.png   R = height (bump), G = roughness, B = metal mask      (linear data)
Both tile in u and v. METERS below is the real size one tile covers; the materials in kit.py map by that.
"""
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.normpath(os.path.join(HERE, "..", "assets", "world", "textures"))
from sizes import METERS  # noqa: E402,F401


# --------------------------------------------------------------------------- periodic building blocks
def noise(n, cx, cy=None, seed=0):
    """Periodic value noise 0..1 with cx x cy cells over the tile."""
    cy = cy or cx
    g = np.random.default_rng(seed).random((cy, cx)).astype(np.float32)
    g = np.pad(g, 2, mode="wrap")
    big = cv2.resize(g, ((cx + 4) * n // cx, (cy + 4) * n // cy), interpolation=cv2.INTER_CUBIC)
    ox, oy = 2 * n // cx, 2 * n // cy
    return np.clip(big[oy:oy + n, ox:ox + n], 0, 1)


def fbm(n, cells, octaves=5, seed=0, gain=0.5, cy=None):
    out, amp, tot = np.zeros((n, n), np.float32), 1.0, 0.0
    for i in range(octaves):
        cx_i = min(n // 2, cells << i); cy_i = min(n // 2, (cy or cells) << i)
        out += amp * noise(n, cx_i, cy_i, seed * 31 + i); tot += amp; amp *= gain
    out /= tot
    lo, hi = np.percentile(out, (0.5, 99.5))
    return np.clip((out - lo) / (hi - lo + 1e-6), 0, 1)


def grid(n):
    v, u = np.mgrid[0:n, 0:n].astype(np.float32)
    return (u + 0.5) / n, (v + 0.5) / n


def smooth(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def blur(a, px):
    k = int(px * 3) * 2 + 1
    p = k // 2
    return cv2.GaussianBlur(np.pad(a, p, mode="wrap"), (k, k), px)[p:-p, p:-p] if px > 0 else a


def cells(n, count, seed):
    """Periodic Worley noise: distance (pixels) to the nearest of `count` points, and the id of that point."""
    r = np.random.default_rng(seed)
    pts = (r.random((count, 2)) * n).astype(np.int32)
    p = n // 4
    img = np.ones((n + 2 * p, n + 2 * p), np.uint8)
    for dx in (-n, 0, n):
        for dy in (-n, 0, n):
            q = pts + (dx + p, dy + p)
            ok = (q[:, 0] >= 0) & (q[:, 0] < n + 2 * p) & (q[:, 1] >= 0) & (q[:, 1] < n + 2 * p)
            img[q[ok, 1], q[ok, 0]] = 0
    d = cv2.distanceTransform(img, cv2.DIST_L2, 5)
    return d[p:-p, p:-p]


def speckle(n, density, size, seed):
    """Sparse soft dots 0..1."""
    r = np.random.default_rng(seed)
    a = (r.random((n, n)) < density).astype(np.float32)
    return np.clip(blur(a, size) * (size * size * 6.0), 0, 1)


def lines(n, count, seed, length=0.5, width=1, wander=0.6):
    """Thin wandering lines (cracks, scratches), periodic. Returns 0..1 mask."""
    r = np.random.default_rng(seed)
    img = np.zeros((3 * n, 3 * n), np.float32)
    for _ in range(count):
        x, y = r.random(2) * n + n
        a = r.random() * 2 * np.pi
        pts = [(x, y)]
        for _ in range(int(length * n / 6 * (0.4 + r.random()))):
            a += (r.random() - 0.5) * wander
            x += np.cos(a) * 6; y += np.sin(a) * 6
            pts.append((x, y))
        cv2.polylines(img, [np.array(pts, np.int32)], False, 1.0, width, cv2.LINE_AA)
    out = np.zeros((n, n), np.float32)
    for i in range(3):
        for j in range(3):
            out = np.maximum(out, img[i * n:(i + 1) * n, j * n:(j + 1) * n])
    return out


def col(rgb, n=None):
    return np.array(rgb, np.float32).reshape(1, 1, 3)


def mix(a, b, t):
    t = t[..., None] if t.ndim == 2 and np.ndim(a) == 3 else t
    return a * (1 - t) + b * t


def save(name, bc, h, r, m=None):
    """bc: linear-ish display colour 0..1 (written as is, read as sRGB); h, r, m: 0..1."""
    os.makedirs(OUT, exist_ok=True)
    n = h.shape[0]
    m = np.zeros((n, n), np.float32) if m is None else m
    cv2.imwrite(os.path.join(OUT, name + "_BC.png"), (np.clip(bc[..., ::-1], 0, 1) * 255 + 0.5).astype(np.uint8))
    hr = np.dstack([np.clip(m, 0, 1), np.clip(r, 0, 1), np.clip(h, 0, 1)])          # BGR order: R = height
    cv2.imwrite(os.path.join(OUT, name + "_HR.png"), (hr * 255 + 0.5).astype(np.uint8))
    print("texture", name, n)


# --------------------------------------------------------------------------- the sets
def brick(n):
    u, v = grid(n)
    nu, nv = 4, 12
    wob = (fbm(n, 8, 3, 3) - 0.5) * 0.006
    row = np.floor(v * nv).astype(int) % nv
    uu = u * nu + (row % 2) * 0.5 + wob * nu
    colm = np.floor(uu).astype(int) % nu
    fu, fv = uu - np.floor(uu), v * nv - np.floor(v * nv)
    d = np.minimum(np.minimum(fu, 1 - fu) / nu, np.minimum(fv, 1 - fv) / nv)         # metres to the brick edge
    d = d + (fbm(n, 32, 3, 5) - 0.5) * 0.006
    face = smooth(d, 0.004, 0.0085)
    r = np.random.default_rng(7)
    tone = r.random((nv, nu)).astype(np.float32)[row, colm]
    hue = r.random((nv, nu)).astype(np.float32)[row, colm]
    burnt = (r.random((nv, nu)) < 0.16).astype(np.float32)[row, colm]
    grain = fbm(n, 64, 4, 9)
    stain = fbm(n, 4, 4, 11)
    base = mix(col((0.30, 0.105, 0.075)), col((0.42, 0.17, 0.11)), hue) * (0.62 + 0.55 * tone)[..., None]
    base = mix(base, col((0.085, 0.07, 0.068)), burnt * 0.85)
    base = base * (0.78 + 0.36 * grain)[..., None] * (0.80 + 0.28 * stain)[..., None]
    mortar = col((0.30, 0.285, 0.27)) * (0.75 + 0.4 * fbm(n, 128, 2, 13))[..., None]
    bc = mix(mortar, base, face)
    pits = speckle(n, 0.004, 1.2, 15)
    h = mix(0.22 + 0.1 * grain, 0.62 + 0.25 * grain + 0.13 * tone - 0.3 * pits, face)
    save("brick", bc, h, mix(np.full_like(h, 0.95), 0.78 + 0.14 * grain, face))


def concrete(n):
    big, mid, fine = fbm(n, 3, 5, 21), fbm(n, 16, 4, 22), fbm(n, 128, 3, 23)
    crack = blur(lines(n, 5, 24, 0.5, 1, 0.9), 0.6)
    pin = speckle(n, 0.0025, 1.0, 25)
    polish = smooth(fbm(n, 5, 3, 26), 0.42, 0.7)
    g = 0.30 + 0.13 * big + 0.06 * mid + 0.035 * fine
    g = g * (1 - 0.55 * crack) * (1 - 0.35 * pin)
    bc = g[..., None] * mix(col((1.0, 0.985, 0.955)), col((0.93, 0.965, 1.0)), big)
    h = 0.55 + 0.12 * mid + 0.08 * fine - 0.5 * crack - 0.35 * pin
    save("concrete", bc, h, 0.72 - 0.34 * polish + 0.10 * fine + 0.15 * crack)


def rubber(n):
    """Black rubber gym tiles, one 1 m tile per repeat, with coloured granulate."""
    u, v = grid(n)
    fine = fbm(n, 256, 2, 31)
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
    seam = 1 - smooth(edge, 0.0015, 0.0045)
    red = speckle(n, 0.0022, 1.1, 32); grey = speckle(n, 0.004, 1.0, 33)
    scuff = smooth(fbm(n, 6, 4, 34), 0.55, 0.85) * fbm(n, 2, 2, 35, cy=64)
    bc = col((0.030, 0.030, 0.033)) * (0.7 + 0.6 * fine)[..., None]
    bc = mix(bc, col((0.42, 0.045, 0.05)), red * 0.9)
    bc = mix(bc, col((0.30, 0.30, 0.31)), grey * 0.8)
    bc = bc + 0.035 * scuff[..., None]
    bc = bc * (1 - 0.7 * seam)[..., None]
    h = 0.5 + 0.22 * (fine - 0.5) + 0.12 * (red + grey) - 0.45 * seam
    save("rubber", bc, h, 0.58 + 0.16 * fine - 0.14 * scuff + 0.2 * seam)


def wood(n):
    """Planks along u, 8 per tile, with end joints."""
    u, v = grid(n)
    rows = 8
    row = np.floor(v * rows).astype(int) % rows
    fv = v * rows - np.floor(v * rows)
    r = np.random.default_rng(41)
    off, tone, warm = (r.random(rows).astype(np.float32)[row] for _ in range(3))
    uu = (u + off) % 1.0
    joint = np.minimum(uu, 1 - uu)
    gap = np.maximum(1 - smooth(np.minimum(fv, 1 - fv) / rows, 0.0008, 0.0026), 1 - smooth(joint, 0.0008, 0.0022))
    warp = fbm(n, 2, 3, 42, cy=16)
    rings = 0.5 + 0.5 * np.sin((v * rows * 9 + warp * 14 + off * 40) * 2 * np.pi * 0.5)
    streak = fbm(n, 2, 5, 43, cy=128)
    pores = fbm(n, 4, 2, 44, cy=512)
    grain = 0.45 * streak + 0.30 * rings + 0.25 * pores
    knot = smooth(fbm(n, 6, 2, 45, cy=12), 0.93, 0.99)
    c0, c1 = col((0.43, 0.27, 0.15)), col((0.66, 0.46, 0.27))
    bc = mix(c0, c1, grain) * (0.74 + 0.4 * tone)[..., None] * mix(col((1, 1, 1)), col((1.06, 0.98, 0.88)), warm)
    bc = mix(bc, col((0.20, 0.12, 0.07)), knot * 0.6)
    bc = bc * (1 - 0.82 * gap)[..., None]
    h = 0.55 + 0.10 * (grain - 0.5) + 0.05 * tone - 0.5 * gap
    save("wood", bc, h, 0.50 + 0.18 * (1 - grain) + 0.25 * gap)


def canvas(n):
    u, v = grid(n)
    t = 128
    warp = 0.5 + 0.5 * np.sin(u * t * 2 * np.pi); weft = 0.5 + 0.5 * np.sin(v * t * 2 * np.pi)
    over = (np.floor(u * t) + np.floor(v * t)) % 2
    weave = mix(warp, weft, over) * 0.75 + 0.25 * warp * weft
    slub = fbm(n, 4, 3, 51, cy=128) * 0.5 + fbm(n, 128, 3, 52, cy=4) * 0.5
    stain = fbm(n, 3, 4, 53)
    g = 0.74 + 0.14 * (weave - 0.5) + 0.09 * (slub - 0.5) + 0.07 * (stain - 0.5)
    bc = g[..., None] * mix(col((1.0, 0.985, 0.95)), col((0.95, 0.96, 0.98)), stain)
    save("canvas", bc, 0.5 + 0.34 * (weave - 0.5) + 0.12 * (slub - 0.5), 0.82 + 0.1 * (slub - 0.5))


def leather(n):
    d = cells(n, 9000, 61)
    peb = 1 - smooth(d, 1.0, 6.5)
    peb = blur(peb, 0.7)
    crease = blur(lines(n, 26, 62, 0.35, 1, 0.5), 0.9)
    wear = smooth(fbm(n, 4, 4, 63), 0.52, 0.86)
    fine = fbm(n, 256, 2, 64)
    g = 0.80 + 0.08 * (peb - 0.5) + 0.06 * wear - 0.20 * crease + 0.04 * (fine - 0.5)
    bc = np.repeat(g[..., None], 3, 2)
    h = 0.35 + 0.42 * peb - 0.35 * crease + 0.05 * fine
    save("leather", bc, h, 0.44 - 0.10 * peb + 0.14 * wear + 0.12 * crease)


def steel(n):
    streak = fbm(n, 2, 6, 71, cy=256)
    fine = fbm(n, 4, 3, 72, cy=512)
    scratch = blur(lines(n, 70, 73, 0.25, 1, 0.08), 0.5)
    smudge = fbm(n, 4, 4, 74)
    g = 0.56 + 0.10 * (streak - 0.5) + 0.05 * (fine - 0.5) + 0.10 * scratch - 0.05 * smudge
    bc = g[..., None] * col((0.98, 0.99, 1.0))
    h = 0.5 + 0.10 * (fine - 0.5) - 0.2 * scratch
    save("steel", bc, h, 0.30 + 0.12 * (streak - 0.5) + 0.16 * smudge + 0.1 * scratch, np.ones_like(g))


def paint(n):
    """Painted metal, chipped down to dark steel and rust. Colour is near white: tinted in the material."""
    big, mid, fine = fbm(n, 4, 5, 81), fbm(n, 24, 4, 82), fbm(n, 256, 2, 83)
    chip = smooth(0.25 * big + 0.45 * mid + 0.30 * fbm(n, 64, 3, 87), 0.745, 0.77)
    rust = smooth(0.5 * fbm(n, 6, 4, 84) + 0.5 * mid, 0.60, 0.72) * chip
    scratch = blur(lines(n, 30, 85, 0.3, 1, 0.15), 0.5)
    run = fbm(n, 64, 3, 86, cy=2)
    g = 0.86 + 0.05 * (fine - 0.5) - 0.07 * smooth(run, 0.6, 0.9) * big
    bc = np.repeat(g[..., None], 3, 2)
    bare = mix(col((0.13, 0.125, 0.12)), col((0.33, 0.13, 0.05)), rust)
    bc = mix(bc, bare * (0.7 + 0.6 * fine)[..., None], np.clip(chip + scratch * 0.3, 0, 1))
    h = 0.6 - 0.25 * chip - 0.1 * scratch + 0.04 * fine + 0.08 * rust
    save("paint", bc, h, 0.42 + 0.08 * mid + 0.28 * rust, np.clip(chip - rust, 0, 1) * 0.9)


def plaster(n):
    big, mid, fine = fbm(n, 3, 5, 91), fbm(n, 20, 4, 92), fbm(n, 200, 2, 93)
    drip = smooth(fbm(n, 48, 4, 94, cy=2), 0.62, 0.95) * smooth(big, 0.3, 0.8)
    crack = blur(lines(n, 3, 95, 0.4, 1, 0.7), 0.5)
    g = 0.80 + 0.08 * (big - 0.5) + 0.05 * (mid - 0.5) + 0.03 * (fine - 0.5) - 0.13 * drip - 0.4 * crack
    bc = g[..., None] * mix(col((1.0, 0.99, 0.965)), col((0.96, 0.975, 1.0)), big)
    save("plaster", bc, 0.5 + 0.2 * (mid - 0.5) + 0.1 * (fine - 0.5) - 0.4 * crack, 0.80 + 0.1 * (mid - 0.5))


def tatami(n):
    """Two mats of 0.91 x 1.82 m per tile, rush lines along u, black cloth borders on the long edges."""
    u, v = grid(n)
    fv = (v * 2) % 1.0
    border = 1 - smooth(np.minimum(fv, 1 - fv), 0.030, 0.034)                     # ~3 cm of 91
    end = 1 - smooth(np.minimum(u, 1 - u), 0.0006, 0.0016)
    rush = 0.5 + 0.5 * np.sin(v * 2 * np.pi * 300)
    stitch = 0.5 + 0.5 * np.sin(u * 2 * np.pi * 64)
    tone = fbm(n, 3, 3, 101, cy=24); fine = fbm(n, 256, 2, 102)
    g = 0.84 + 0.14 * (rush - 0.5) + 0.05 * (stitch - 0.5) * rush + 0.10 * (tone - 0.5)
    bc = g[..., None] * mix(col((0.66, 0.60, 0.36)), col((0.60, 0.61, 0.38)), tone)
    brocade = 0.5 + 0.5 * np.sin(u * 2 * np.pi * 96) * np.sin(v * 2 * np.pi * 96)
    bc = mix(bc, col((0.035, 0.035, 0.04)) * (0.8 + 0.5 * brocade)[..., None], border)
    bc = bc * (1 - 0.6 * end * (1 - border))[..., None]
    h = mix(0.5 + 0.3 * (rush - 0.5) + 0.05 * fine, 0.62 + 0.06 * brocade, border) - 0.3 * end
    save("tatami", bc, h, mix(0.62 + 0.1 * (rush - 0.5), np.full_like(g, 0.7), border))


def roof(n):
    """Bitumen roofing with fine gravel, lap seams and puddles (low roughness)."""
    u, v = grid(n)
    grit = cells(n, 22000, 111)
    peb = 1 - smooth(grit, 0.6, 3.6)
    big, mid = fbm(n, 3, 5, 112), fbm(n, 24, 4, 113)
    seam = 1 - smooth(np.abs(((v * 3) % 1.0) - 0.5) * 2, 0.0, 0.035)
    puddle = smooth(big, 0.60, 0.70)
    tint = np.random.default_rng(114).random((n, n)).astype(np.float32)
    g = 0.095 + 0.055 * peb * (0.5 + tint) + 0.03 * (mid - 0.5) - 0.03 * seam
    bc = g[..., None] * mix(col((1.0, 0.98, 0.95)), col((0.9, 0.95, 1.05)), big)
    bc = bc * (1 - 0.45 * puddle)[..., None]
    h = (0.45 + 0.35 * peb + 0.08 * (mid - 0.5) + 0.15 * seam) * (1 - puddle) + 0.40 * puddle
    save("roof", bc, h, mix(0.86 - 0.1 * peb, np.full_like(g, 0.045), puddle))


def corrugated(n):
    u, v = grid(n)
    wave = 0.5 + 0.5 * np.sin(u * 2 * np.pi * 12)
    big, fine = fbm(n, 4, 4, 121), fbm(n, 128, 3, 122)
    streak = smooth(fbm(n, 96, 4, 123, cy=2), 0.55, 0.95) * smooth(big, 0.35, 0.8)
    spangle = cells(n, 900, 124); spangle = (spangle / spangle.max())
    g = 0.50 + 0.06 * (spangle - 0.3) + 0.04 * (fine - 0.5) + 0.05 * (wave - 0.5)
    bc = g[..., None] * col((0.96, 0.99, 1.02))
    bc = mix(bc, col((0.30, 0.13, 0.055)) * (0.7 + 0.6 * fine)[..., None], streak * 0.85)
    save("corrugated", bc, 0.15 + 0.7 * wave + 0.03 * fine, 0.36 + 0.1 * (fine - 0.5) + 0.4 * streak, 1 - 0.9 * streak)


def asphalt(n):
    """Sealed garage floor: dark, slightly glossy, tyre marks and oil stains."""
    big, mid, fine = fbm(n, 3, 5, 131), fbm(n, 20, 4, 132), fbm(n, 256, 2, 133)
    agg = 1 - smooth(cells(n, 16000, 134), 0.5, 4.0)
    oil = smooth(fbm(n, 12, 4, 135), 0.70, 0.82)
    tyre = smooth(fbm(n, 2, 3, 136, cy=48), 0.60, 0.9) * smooth(fbm(n, 3, 2, 137), 0.45, 0.6)
    crack = blur(lines(n, 4, 138, 0.5, 1, 0.8), 0.6)
    g = 0.115 + 0.05 * (big - 0.5) + 0.03 * (mid - 0.5) + 0.045 * agg * fine - 0.05 * tyre - 0.06 * crack
    bc = g[..., None] * col((1.0, 0.99, 0.97))
    bc = bc * (1 - 0.5 * oil)[..., None]
    h = 0.5 + 0.18 * agg + 0.06 * (mid - 0.5) - 0.5 * crack
    save("asphalt", bc, h, 0.62 - 0.38 * oil - 0.12 * smooth(big, 0.4, 0.8) + 0.1 * fine)


def mat(n):
    """Vinyl training mat, 1 m panels with a fine embossed grip pattern. Near white: tinted in the material."""
    u, v = grid(n)
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
    seam = 1 - smooth(edge, 0.001, 0.004)
    emb = (0.5 + 0.5 * np.sin((u + v) * 2 * np.pi * 90)) * (0.5 + 0.5 * np.sin((u - v) * 2 * np.pi * 90))
    wear = smooth(fbm(n, 4, 4, 141), 0.5, 0.85); fine = fbm(n, 200, 2, 142)
    g = 0.84 + 0.05 * (emb - 0.25) + 0.05 * wear + 0.03 * (fine - 0.5) - 0.5 * seam
    save("mat", np.repeat(g[..., None], 3, 2), 0.5 + 0.3 * (emb - 0.25) - 0.5 * seam, 0.52 - 0.12 * wear + 0.08 * emb + 0.2 * seam)


SETS = {f.__name__: f for f in (brick, concrete, rubber, wood, canvas, leather, steel, paint, plaster, tatami, roof, corrugated, asphalt, mat)}

if __name__ == "__main__":
    a = sys.argv[1:]
    size = int(a[a.index("--size") + 1]) if "--size" in a else 1024
    names = [x for x in a if x in SETS] or list(SETS)
    for k in names:
        SETS[k](size)
