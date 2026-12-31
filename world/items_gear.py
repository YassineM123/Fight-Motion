"""Fight Motion world - personal gear and gym furniture: gloves, head guards, pads, bottles, lockers, timers."""
import math

from kit import Part, arc, item, xf
from mats import M, P


# --------------------------------------------------------------------------- pieces used by several items
def _glove(p, T, color="red"):
    """Boxing glove: wrist at the origin, hand along +Z, palm to -Y, thumb to +X."""
    c = M("leather_" + color)
    p.cyl(0.046, 0.09, mat=c, seg=20, r2=0.051, bevel=0.006, M=T)
    p.cyl(0.0505, 0.034, mat=M("leather_white"), seg=20, bevel=0.003, M=T @ xf((0, 0, 0.012)))
    p.sphere(0.073, (0, 0, 0.180), c, scale=(1.0, 0.86, 1.26), seg=24, rings=14, M=T)
    p.sphere(0.062, (0, -0.014, 0.232), c, scale=(1.08, 0.80, 0.78), seg=20, rings=12, M=T)
    p.sphere(0.033, (0.060, -0.022, 0.158), c, scale=(0.82, 0.9, 1.85), rot=(0, -12, 0), seg=16, rings=10, M=T)
    p.box((0.05, 0.004, 0.07), (0, -0.045, 0.05), mat=M("leather_black"), bevel=0.0015, M=T)


def _headgear(p, T, color="black"):
    """Head guard standing on its base at the origin, face to -Y."""
    c, k = M("leather_" + color), M("foam")
    p.sphere(0.118, (0, 0, 0.122), c, scale=(0.94, 1.04, 1.03), seg=28, rings=16, M=T)
    p.sphere(0.086, (0, -0.066, 0.108), k, scale=(0.84, 0.62, 0.98), seg=20, rings=12, M=T)
    for sx in (-1, 1):
        p.sphere(0.046, (sx * 0.066, -0.088, 0.078), c, scale=(0.62, 0.9, 1.25), seg=16, rings=10, M=T)
        p.cyl(0.02, 0.006, mat=k, seg=14, M=T @ xf((sx * 0.111, 0.0, 0.118), (0, 90 * sx, 0)))
    p.sphere(0.06, (0, -0.094, 0.186), c, scale=(1.3, 0.5, 0.52), seg=18, rings=10, M=T)
    p.sphere(0.03, (0, -0.108, 0.026), c, scale=(1.5, 0.8, 0.75), seg=14, rings=8, M=T)
    p.sign(0.07, 0.035, (0, -0.1245, 0.188), mat=P("patch_red.png" if color != "red" else "patch_black.png"), M=T)
    p.torus(0.05, 0.004, (0, 0.02, 0.238), mat=M("leather_white"), seg=16, sub=5, M=T)


def _mitt(p, T, color="black"):
    """Focus mitt lying on its back, target up, fingers to +Y."""
    c = M("leather_" + color)
    p.sphere(0.1, (0, 0, 0.045), c, scale=(0.94, 1.14, 0.40), seg=26, rings=14, M=T)
    p.sphere(0.07, (0, -0.02, 0.022), M("leather_black"), scale=(0.9, 1.1, 0.34), seg=18, rings=10, M=T)
    p.cyl(0.034, 0.004, mat=M("leather_white"), seg=20, M=T @ xf((0, 0.01, 0.0835)))
    p.torus(0.056, 0.004, (0, 0.01, 0.082), mat=M("leather_red"), seg=24, sub=5, M=T)


def _thai_pad(p, T, color="red"):
    """Thai pad lying flat, 0.20 x 0.40 x 0.09."""
    p.box((0.20, 0.40, 0.09), (0, 0, 0.045), mat=M("leather_" + color), bevel=0.028, seg=3, M=T)
    for y in (-0.10, 0.08):
        p.box((0.206, 0.045, 0.094), (0, y, 0.045), mat=M("leather_black"), bevel=0.028, seg=3, M=T)
    p.sign(0.10, 0.05, (0, 0.165, 0.0915), (90, 0, 0), P("patch_white.png"), M=T)


def _bottle(p, T, cap="red"):
    p.lathe([(0, 0), (0.033, 0), (0.036, 0.004), (0.036, 0.15), (0.034, 0.168), (0.022, 0.19), (0.021, 0.2), (0, 0.2)], M("bottle"), seg=20, M=T,
            bands={3: M("plastic_white")})
    p.cyl(0.023, 0.03, mat=M("plastic_" + cap), seg=20, bevel=0.004, M=T @ xf((0, 0, 0.198)))
    p.cyl(0.009, 0.018, mat=M("plastic_white"), seg=12, bevel=0.003, M=T @ xf((0, 0, 0.226)))


def _towels(p, T, n=3, color="white"):
    for i in range(n):
        p.box((0.34, 0.24, 0.045), (0.004 * (i % 2), 0.003 * i, 0.0225 + i * 0.046), mat=M("canvas_" + color), bevel=0.016, seg=3, M=T)
        p.box((0.342, 0.03, 0.046), (0.004 * (i % 2), -0.06 + 0.003 * i, 0.0225 + i * 0.046), mat=M("canvas_red"), bevel=0.016, seg=3, M=T)


# --------------------------------------------------------------------------- gear
@item()
def gloves_pair(coll=None, color="red", name=None):
    """Two gloves lying on a surface."""
    p = Part(name or "FM_Gloves_%s" % color)
    _glove(p, xf((-0.085, 0.10, 0.062), (96, 0, 12)), color)
    _glove(p, xf((0.09, 0.13, 0.062), (96, 180, -20)) @ xf(scale=(-1, 1, 1)), color)
    return p.finish(coll)


@item("wall")
def gloves_hanging(coll=None, color="red", name=None):
    """Pair hung by the laces on a wall hook at the origin."""
    p = Part(name or "FM_GlovesHanging_%s" % color)
    p.rod((0, 0, 0), (0, -0.07, 0.015), 0.006, M("chrome"), seg=8)
    p.sphere(0.011, (0, -0.07, 0.015), M("chrome"), seg=10, rings=6)
    for sx, tilt in ((-1, 9), (1, -13)):
        T = xf((sx * 0.066, -0.075, -0.20), (180, 0, 0)) @ xf(rot=(6, tilt, 0)) @ xf(scale=(sx, 1, 1))
        _glove(p, T, color)
        p.tube([(0, -0.062, 0.012), (sx * 0.03, -0.068, -0.09), (sx * 0.064, -0.073, -0.2)], 0.003, M("rope_white"), seg=6)
    return p.finish(coll)


@item()
def headgear(coll=None, color="black", name=None):
    p = Part(name or "FM_Headgear_%s" % color)
    _headgear(p, xf(), color)
    return p.finish(coll)


@item()
def focus_mitts(coll=None, name="FM_FocusMitts"):
    p = Part(name)
    _mitt(p, xf((-0.12, 0, 0), (0, 0, 14)))
    _mitt(p, xf((0.11, 0.03, 0.03), (14, 0, -20)))
    return p.finish(coll)


@item()
def thai_pads(coll=None, name="FM_ThaiPads"):
    p = Part(name)
    _thai_pad(p, xf((0, 0, 0), (0, 0, 8)))
    _thai_pad(p, xf((0.03, 0.02, 0.092), (0, 0, -38)), "black")
    return p.finish(coll)


@item()
def kick_shield(coll=None, name="FM_KickShield"):
    """Standing upright (lean it against something)."""
    p = Part(name)
    p.box((0.46, 0.15, 0.70), (0, 0, 0), mat=M("leather_black"), bevel=0.05, seg=4, base=True)
    p.box((0.20, 0.156, 0.704), (0, 0, -0.002), mat=M("leather_red"), bevel=0.05, seg=4, base=True)
    p.sign(0.16, 0.08, (0, -0.0795, 0.52), mat=P("patch_black.png"))
    for z in (0.22, 0.48):
        p.strip([(-0.10, 0.078, z), (-0.06, 0.115, z), (0.06, 0.115, z), (0.10, 0.078, z)], 0.035, 0.006, M("canvas_black"), side=(0, 0, 1))
    p.strip([(-0.08, 0, 0.70), (-0.05, 0, 0.745), (0.05, 0, 0.745), (0.08, 0, 0.70)], 0.035, 0.006, M("canvas_black"), side=(0, 1, 0))
    return p.finish(coll)


@item()
def water_bottle(coll=None, cap="red", name="FM_Bottle"):
    p = Part(name)
    _bottle(p, xf(), cap)
    return p.finish(coll)


@item()
def towel_stack(coll=None, n=3, name="FM_Towels"):
    p = Part(name)
    _towels(p, xf(), n)
    return p.finish(coll)


@item()
def hand_wraps(coll=None, name="FM_HandWraps"):
    """Three rolled wraps."""
    p = Part(name)
    for (x, y, rz), c in zip(((0, 0, 0), (0.075, 0.012, 30), (0.03, 0.07, -50)), ("red", "white", "black")):
        T = xf((x, y, 0.026), (90, 0, rz))
        p.cyl(0.026, 0.052, mat=M("canvas_" + c), seg=20, bevel=0.004, M=T @ xf((0, 0, -0.026)))
        p.cyl(0.0265, 0.012, mat=M("canvas_black" if c != "black" else "canvas_red"), seg=20, M=T @ xf((0, 0, -0.006)))
    return p.finish(coll)


@item()
def gym_bag(coll=None, name="FM_GymBag"):
    p = Part(name)
    c = M("canvas_black")
    T = xf((-0.29, 0, 0.15), (0, 90, 0))
    p.cyl(0.15, 0.58, mat=c, seg=28, bevel=0.05, M=T @ xf(scale=(1.0, 1.08, 1.0)))
    for x in (-0.23, 0.23):
        p.cyl(0.151, 0.03, mat=M("canvas_red"), seg=28, M=T @ xf(scale=(1.0, 1.08, 1.0)) @ xf((0, 0, 0.29 + x - 0.015)))
    p.box((0.44, 0.012, 0.008), (0, 0, 0.301), mat=M("plastic_grey"), bevel=0.002)
    for sy in (-1, 1):
        pts = [(-0.14, sy * 0.08, 0.28)] + [(v.x, sy * (0.08 - 0.05 * math.sin(math.radians(a))), v.z) for a, v in zip(range(180, -1, -20), arc((0, 0, 0.30), 0.14, 180, 0, 9, 'Y'))] + [(0.14, sy * 0.08, 0.28)]
        p.strip(pts, 0.035, 0.005, M("canvas_red"), side=(0, 1, 0))
    p.sign(0.2, 0.1, (0, -0.1635, 0.16), mat=P("patch_red.png"))
    return p.finish(coll)


@item()
def corner_stool(coll=None, color="red", name=None):
    p = Part(name or "FM_Stool_%s" % color)
    p.cyl(0.17, 0.05, (0, 0, 0.43), mat=M("leather_" + color), seg=32, bevel=0.016)
    p.cyl(0.165, 0.012, (0, 0, 0.42), mat=M("steel_dark"), seg=32)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        p.rod((0.10 * math.cos(a), 0.10 * math.sin(a), 0.42), (0.21 * math.cos(a), 0.21 * math.sin(a), 0.0), 0.012, M("chrome"), seg=10)
        p.cyl(0.016, 0.018, (0.21 * math.cos(a), 0.21 * math.sin(a), 0), mat=M("rubber"), seg=10)
    p.torus(0.165, 0.008, (0, 0, 0.16), mat=M("chrome"), seg=28, sub=6)
    return p.finish(coll)


@item()
def bucket(coll=None, name="FM_Bucket"):
    p = Part(name)
    p.lathe([(0, 0.004), (0.118, 0.004), (0.122, 0.0), (0.126, 0.004), (0.152, 0.262), (0.158, 0.27), (0.152, 0.272), (0.146, 0.262), (0.119, 0.012), (0, 0.012)], M("galvanised"), seg=32)
    p.tube([(v.x, 0, v.z) for v in arc((0, 0, 0.24), 0.16, 180, 0, 14, 'Y')], 0.004, M("steel"), seg=6, M=xf(rot=(24, 0, 0)) @ xf((0, 0.1, 0.02)))
    p.cyl(0.14, 0.004, (0, 0, 0.19), mat=M("bottle"), seg=28)
    return p.finish(coll)


@item("wall")
def round_timer(coll=None, name="FM_RoundTimer"):
    p = Part(name)
    p.box((0.40, 0.07, 0.24), (0, -0.035, 0), mat=M("plastic_black"), bevel=0.012)
    p.sign(0.33, 0.165, (0, -0.0712, -0.012), mat=P("timer.png", rough=0.2, emission=4.0))
    for x, m in ((-0.10, "led_green"), (0, "led_off"), (0.10, "led_off")):
        p.sphere(0.03, (x, -0.035, 0.125), M(m), scale=(1, 1, 0.8), seg=16, rings=10)
        p.cyl(0.034, 0.012, (x, -0.035, 0.112), mat=M("plastic_black"), seg=16)
    return p.finish(coll)


@item("wall")
def ring_bell(coll=None, name="FM_RingBell"):
    p = Part(name)
    p.box((0.30, 0.025, 0.34), (0, -0.0125, 0), mat=M("wood_dark"), bevel=0.006)
    T = xf((0, -0.025, 0.03), (90, 0, 0))
    p.lathe([(0, 0), (0.02, 0), (0.022, 0.012), (0.06, 0.02), (0.095, 0.045), (0.108, 0.075), (0.112, 0.082), (0.104, 0.082), (0.09, 0.05), (0, 0.03)], M("brass"), seg=32, M=T)
    p.rod((0.10, -0.03, -0.13), (0.085, -0.075, -0.01), 0.006, M("steel"), seg=8)
    p.sphere(0.016, (0.085, -0.08, -0.005), M("steel"), seg=12, rings=8)
    p.box((0.05, 0.03, 0.04), (0.10, -0.035, -0.13), mat=M("steel_dark"), bevel=0.004)
    return p.finish(coll)


@item("wall")
def wall_clock(coll=None, name="FM_Clock"):
    p = Part(name)
    T = xf((0, 0, 0), (90, 0, 0))
    p.lathe([(0, 0), (0.185, 0), (0.19, 0.005), (0.19, 0.04), (0.18, 0.048), (0.172, 0.04), (0.172, 0.03), (0, 0.03)], M("plastic_black"), seg=40, M=T)
    p.sign(0.34, 0.34, (0, -0.031, 0), mat=P("clock.png", rough=0.25))
    return p.finish(coll)


@item()
def lockers(coll=None, n=4, color="red", name="FM_Lockers"):
    """Row of n lockers with its back on y = 0.25 (0.5 deep), standing on the floor."""
    p = Part(name)
    w, d, h = 0.38, 0.5, 1.9
    body, door = M("paint_grey"), M("paint_" + color)
    p.box((n * w + 0.02, d, 0.08), (0, 0, 0.04), mat=M("paint_black"), bevel=0.004)
    p.box((n * w + 0.02, d, h), (0, 0, 0.08 + h / 2), mat=body, bevel=0.005)
    for i in range(n):
        x = -n * w / 2 + (i + 0.5) * w
        ajar = 26 if i == n - 2 else 0
        T = xf((x - w / 2 + 0.012, -d / 2, 0.08 + h / 2), (0, 0, -ajar)) @ xf((w / 2 - 0.012, 0, 0))
        p.box((w - 0.024, 0.018, h - 0.03), (0, -0.006, 0), mat=door, bevel=0.004, M=T)
        for z in (0.62, 0.66, 0.70, 0.74, -0.62, -0.66, -0.70, -0.74):
            p.box((w * 0.55, 0.006, 0.012), (0, -0.0145, z), mat=M("plastic_black"), bevel=0.001, M=T)
        p.box((0.03, 0.02, 0.11), (w / 2 - 0.05, -0.022, 0.05), mat=M("chrome"), bevel=0.004, M=T)
        p.box((0.09, 0.004, 0.045), (0, -0.0165, 0.50), mat=M("plastic_white"), bevel=0.001, M=T)
        if ajar:
            p.box((w - 0.03, d - 0.03, h - 0.04), (x, 0.012, 0.08 + h / 2), mat=M("foam"), bevel=0)
    return p.finish(coll)


@item()
def bench_wood(coll=None, length=1.6, name="FM_WoodBench"):
    p = Part(name)
    for y in (-0.12, 0, 0.12):
        p.box((length, 0.105, 0.035), (0, y, 0.45), mat=M("wood"), bevel=0.006)
    for sx in (-length / 2 + 0.18, length / 2 - 0.18):
        p.box((0.04, 0.34, 0.04), (sx, 0, 0.412), mat=M("paint_black"), bevel=0.004)
        for sy in (-0.15, 0.15):
            p.box((0.04, 0.04, 0.41), (sx, sy, 0.205), mat=M("paint_black"), bevel=0.004)
        p.box((0.04, 0.34, 0.03), (sx, 0, 0.015), mat=M("paint_black"), bevel=0.004)
    return p.finish(coll)


def _trophy(p, T, s=1.0):
    g = M("gold")
    p.box((0.11 * s, 0.11 * s, 0.05 * s), (0, 0, 0), mat=M("wood_black"), bevel=0.004, M=T, base=True)
    prof = [(0, 0.05), (0.04, 0.05), (0.042, 0.06), (0.014, 0.075), (0.011, 0.13), (0.02, 0.145), (0.05, 0.17), (0.068, 0.22), (0.074, 0.28), (0.078, 0.285), (0.07, 0.28), (0.06, 0.2), (0, 0.17)]
    p.lathe([(r * s, z * s) for r, z in prof], g, seg=28, M=T)
    for sx in (-1, 1):
        p.tube([(sx * v.x * s, 0, v.z * s) for v in arc((0.068, 0, 0.225), 0.038, 100, -100, 8, 'Y')], 0.005 * s, g, seg=6, M=T)


def _belt(p, T):
    """Championship belt standing open on its edge."""
    pts = [(v.x, v.y, 0.055) for v in arc((0, 0, 0), 0.19, -200, 20, 30)]
    p.strip(pts, 0.10, 0.006, M("leather_black"), side=(0, 0, 1), M=T)
    g = M("gold")
    for a, r in ((-90, 0.07), (-135, 0.042), (-45, 0.042)):
        c = (0.193 * math.cos(math.radians(a)), 0.193 * math.sin(math.radians(a)), 0.055)
        R = T @ xf(c, (0, 0, a + 90)) @ xf(rot=(90, 0, 0))
        p.lathe([(0, 0), (r, 0), (r, 0.004), (r * 0.9, 0.009), (r * 0.6, 0.011), (r * 0.5, 0.016), (0, 0.018)], g, seg=28, M=R)
    p.sphere(0.016, (0, -0.212, 0.055), M("leather_red"), scale=(1, 0.5, 1), seg=14, rings=8, M=T)


@item()
def trophy(coll=None, name="FM_Trophy"):
    p = Part(name)
    _trophy(p, xf())
    return p.finish(coll)


@item()
def title_belt(coll=None, name="FM_TitleBelt"):
    p = Part(name)
    _belt(p, xf())
    return p.finish(coll)


@item("wall")
def trophy_shelf(coll=None, name="FM_TrophyShelf"):
    """Wall shelf with trophies and a belt; wall on y = 0, origin at the shelf top."""
    p = Part(name)
    p.box((1.5, 0.28, 0.04), (0, -0.14, -0.02), mat=M("wood_dark"), bevel=0.006)
    for sx in (-0.6, 0.6):
        p.box((0.03, 0.22, 0.16), (sx, -0.11, -0.12), mat=M("paint_black"), bevel=0.004)
    _trophy(p, xf((-0.55, -0.14, 0)), 1.0); _trophy(p, xf((-0.33, -0.15, 0), (0, 0, 20)), 0.72); _trophy(p, xf((0.58, -0.14, 0)), 0.85)
    _belt(p, xf((0.12, -0.03, 0)))
    return p.finish(coll)


@item()
def gear_shelf(coll=None, name="FM_GearShelf"):
    """Steel shelving full of gloves, head guards, pads, bottles and towels. Back on y = 0.22."""
    p = Part(name)
    W, D, H = 1.3, 0.44, 1.85
    fr = M("paint_black")
    for sx in (-W / 2, W / 2):
        for sy in (-D / 2, D / 2):
            p.box((0.04, 0.04, H), (sx, sy, H / 2), mat=fr, bevel=0.004)
    zs = (0.16, 0.60, 1.04, 1.48)
    for z in zs:
        p.box((W, D, 0.03), (0, 0, z - 0.015), mat=M("wood_grey"), bevel=0.004)
    z = zs[0]
    p.sphere(0.17, (-0.40, 0, z + 0.17), M("leather_red"), seg=28, rings=16)
    p.sphere(0.15, (-0.04, 0.02, z + 0.15), M("leather_black"), seg=28, rings=16)
    _thai_pad(p, xf((0.42, 0, z), (0, 0, 80))); _thai_pad(p, xf((0.42, 0.0, z + 0.092), (0, 0, 96)), "black")
    z = zs[1]
    _glove(p, xf((-0.50, 0.05, z + 0.062), (96, 0, 10)), "red"); _glove(p, xf((-0.34, 0.07, z + 0.062), (96, 180, -8)) @ xf(scale=(-1, 1, 1)), "red")
    _glove(p, xf((-0.10, 0.05, z + 0.062), (96, 0, 4)), "blue"); _glove(p, xf((0.07, 0.06, z + 0.062), (96, 180, -14)) @ xf(scale=(-1, 1, 1)), "blue")
    _glove(p, xf((0.32, 0.05, z + 0.062), (96, 0, 16)), "black"); _glove(p, xf((0.49, 0.07, z + 0.062), (96, 180, -6)) @ xf(scale=(-1, 1, 1)), "black")
    z = zs[2]
    _headgear(p, xf((-0.44, 0, z), (0, 0, 12)), "black"); _headgear(p, xf((-0.16, 0, z), (0, 0, -8)), "red"); _headgear(p, xf((0.12, 0, z), (0, 0, 5)), "blue")
    _mitt(p, xf((0.44, -0.02, z), (0, 0, 20)))
    z = zs[3]
    _towels(p, xf((-0.40, 0, z)), 4); _towels(p, xf((-0.02, 0, z)), 2)
    for i, c in enumerate(("red", "blue", "white", "red")):
        _bottle(p, xf((0.26 + i * 0.09, -0.03 + 0.05 * (i % 2), z)), c)
    return p.finish(coll)


@item()
def fan(coll=None, name="FM_Fan"):
    """Industrial pedestal fan facing -Y."""
    p = Part(name)
    k, st = M("paint_black"), M("steel")
    p.cyl(0.27, 0.035, mat=k, seg=32, bevel=0.01)
    p.cyl(0.022, 1.25, (0, 0, 0.03), mat=M("chrome"), seg=14)
    c = (0, 0, 1.42)
    p.cyl(0.075, 0.2, mat=k, seg=20, bevel=0.02, M=xf((0, 0.2, 1.42), (90, 0, 0)))
    for y in (-0.07, 0.06):
        p.torus(0.30, 0.006, (0, y, 1.42), (90, 0, 0), st, seg=36, sub=5)
    for r in (0.10, 0.2):
        p.torus(r, 0.003, (0, -0.085, 1.42), (90, 0, 0), st, seg=28, sub=4)
    for i in range(16):
        a = math.radians(i * 22.5)
        p.rod((0.05 * math.cos(a), -0.09, c[2] + 0.05 * math.sin(a)), (0.30 * math.cos(a), -0.07, c[2] + 0.30 * math.sin(a)), 0.002, st, seg=4)
        p.rod((0.30 * math.cos(a), -0.07, c[2] + 0.30 * math.sin(a)), (0.30 * math.cos(a), 0.06, c[2] + 0.30 * math.sin(a)), 0.002, st, seg=4)
    for i in range(3):
        p.box((0.13, 0.008, 0.25), (0, 0, 0.14), mat=M("galvanised"), bevel=0.003, M=xf((0, -0.01, 1.42), (0, 120 * i + 15, 0)) @ xf(rot=(0, 0, 24)))
    p.cyl(0.04, 0.05, mat=k, seg=16, bevel=0.01, M=xf((0, 0.0, 1.42), (90, 0, 0)))
    return p.finish(coll)


@item("wall")
def chalkboard(coll=None, name="FM_Chalkboard"):
    p = Part(name)
    p.box((1.66, 0.03, 1.06), (0, -0.015, 0), mat=M("wood_dark"), bevel=0.006)
    p.sign(1.56, 0.975, (0, -0.031, 0), mat=P("chalkboard.png", rough=0.8))
    p.box((1.5, 0.06, 0.02), (0, -0.045, -0.52), mat=M("wood_dark"), bevel=0.004)
    return p.finish(coll)


@item()
def speaker(coll=None, name="FM_Speaker"):
    """PA speaker on a tripod."""
    p = Part(name)
    k = M("plastic_black")
    p.box((0.36, 0.32, 0.6), (0, 0, 1.75), mat=k, bevel=0.03, seg=3)
    p.cyl(0.13, 0.012, mat=M("foam"), seg=28, M=xf((0, -0.161, 1.66), (90, 0, 0)))
    p.torus(0.132, 0.008, (0, -0.164, 1.66), (90, 0, 0), M("plastic_grey"), seg=28, sub=5)
    p.box((0.2, 0.01, 0.09), (0, -0.162, 1.94), mat=M("foam"), bevel=0.02)
    p.sphere(0.008, (0.13, -0.162, 2.0), M("led_green"), seg=8, rings=6)
    p.cyl(0.018, 1.45, mat=M("chrome"), seg=12)
    for k_ in range(3):
        a = math.radians(90 + 120 * k_)
        p.rod((0, 0, 0.62), (0.5 * math.cos(a), 0.5 * math.sin(a), 0.0), 0.012, M("paint_black"), seg=8)
    return p.finish(coll)
