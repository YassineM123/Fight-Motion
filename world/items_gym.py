"""Fight Motion world - training equipment: bags, weights, conditioning tools.

Every function builds one object. Floor items stand on z = 0 at the origin; hanging items have their origin at the
ceiling point (they can be swung by turning the object); wall items have their back on y = 0 and face -Y.
"""
import math

from kit import Part, arc, item, xf
from mats import M, P


def _hanger(p, drop, r_ring, z_rings):
    """Ceiling plate, chain to a swivel, four chains out to the rings of a bag. Returns nothing; z = 0 is the ceiling."""
    st = M("steel")
    p.box((0.14, 0.14, 0.012), (0, 0, -0.006), mat=M("steel_dark"), bevel=0.003)
    p.torus(0.02, 0.006, (0, 0, -0.03), (90, 0, 0), st, seg=12, sub=6)
    p.chain((0, 0, -0.045), (0, 0, -drop + 0.03), st)
    p.cyl(0.016, 0.05, (0, 0, -drop - 0.02), mat=M("chrome"), seg=12, bevel=0.004)
    p.torus(0.024, 0.006, (0, 0, -drop - 0.04), (90, 0, 0), st, seg=12, sub=6)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        x, y = r_ring * math.cos(a), r_ring * math.sin(a)
        p.chain((x * 0.08, y * 0.08, -drop - 0.06), (x, y, z_rings + 0.03), st)
        p.torus(0.02, 0.005, (x, y, z_rings + 0.012), (90, 0, math.degrees(a) + 90), st, seg=12, sub=6)
        p.box((0.045, 0.006, 0.11), (x * 1.04, y * 1.04, z_rings - 0.045), (0, 0, math.degrees(a) + 90), M("leather_black"), bevel=0.002)


@item("hang")
def heavy_bag(coll=None, color="black", h=1.25, r=0.18, drop=0.9, band="red", patch="patch_red", name="FM_HeavyBag"):
    p = Part(name)
    zt = -drop - 0.50
    zb = zt - h
    _hanger(p, drop, r * 0.82, zt)
    body, stripe = M("leather_" + color), M("leather_" + band)
    prof = [(0, zb), (r * 0.62, zb), (r * 0.90, zb + 0.016), (r, zb + 0.06), (r, zb + h * 0.20), (r, zb + h * 0.235), (r, zt - 0.33), (r, zt - 0.27),
            (r, zt - 0.06), (r * 0.91, zt - 0.016), (r * 0.64, zt), (0, zt)]
    p.lathe(prof, body, seg=40, bands={4: stripe, 6: stripe})
    p.torus(r + 0.001, 0.004, (0, 0, zt - 0.062), mat=body, seg=40, sub=5)
    p.torus(r + 0.001, 0.004, (0, 0, zb + 0.062), mat=body, seg=40, sub=5)
    p.label(r, 0.26, 0.13, zt - 0.52, P(patch + ".png", rough=0.5))
    p.label(r, 0.26, 0.13, zt - 0.52, P(patch + ".png", rough=0.5), ang=180)
    p.box((0.012, 0.004, h - 0.14), (0, r + 0.001, (zt + zb) / 2), mat=body, bevel=0.0015)        # back seam
    return p.finish(coll)


@item("hang")
def teardrop_bag(coll=None, color="red", drop=1.3, name="FM_TeardropBag"):
    p = Part(name)
    zt = -drop - 0.42
    _hanger(p, drop, 0.085, zt)
    c, k = M("leather_" + color), M("leather_black")
    R, h = 0.27, 0.72
    prof = [(0, zt - h)]
    for i in range(1, 17):
        t = i / 16
        prof.append((R * math.sin(math.pi * t ** 0.62) ** 0.9 * (1 - 0.6 * t ** 3) + 0.10 * t ** 4, zt - h + h * t))
    prof.append((0, zt))
    p.lathe(prof, c, seg=36, bands={13: k, 14: k, 15: k, 16: k})
    p.label(0.262, 0.22, 0.11, zt - h * 0.56, P("patch_black.png"))
    return p.finish(coll)


@item("wall")
def speed_bag(coll=None, color="red", z=2.02, name="FM_SpeedBag"):
    """Wall platform with swivel and bag. Wall on y = 0, z is the underside of the drum."""
    p = Part(name)
    st, wd = M("paint_black"), M("wood")
    cy = -0.42
    p.box((0.62, 0.014, 0.46), (0, -0.008, z + 0.20), mat=st, bevel=0.003)
    for sx in (-0.26, 0.26):
        p.box((0.045, 0.62, 0.045), (sx, -0.31, z + 0.065), mat=st, bevel=0.004)
        p.rod((sx, -0.02, z + 0.40), (sx, -0.52, z + 0.09), 0.012, st)
    p.cyl(0.34, 0.04, (0, cy, z), mat=wd, seg=48, bevel=0.008)
    p.cyl(0.345, 0.012, (0, cy, z + 0.014), mat=M("steel"), seg=48)
    p.cyl(0.03, 0.035, (0, cy, z - 0.035), mat=M("chrome"), seg=16, bevel=0.004)
    p.sphere(0.017, (0, cy, z - 0.05), M("chrome"), seg=12, rings=8)
    c, k = M("leather_" + color), M("leather_black")
    h, R = 0.26, 0.088
    zt = z - 0.065
    prof = [(0, zt - h)]
    for i in range(1, 15):
        t = i / 14
        prof.append((R * math.sin(math.pi * t ** 0.58) ** 0.85 * (1 - 0.55 * t ** 3) + 0.022 * t ** 4, zt - h + h * t))
    prof.append((0, zt))
    p.lathe(prof, c, seg=28, loc=(0, cy, 0), bands={11: k, 12: k, 13: k, 14: k})
    return p.finish(coll)


@item()
def double_end_bag(coll=None, height=3.4, z=1.5, color="red", name="FM_DoubleEndBag"):
    p = Part(name)
    c = M("leather_" + color)
    p.sphere(0.105, (0, 0, z), c, scale=(1, 1, 1.18), seg=28, rings=16)
    p.torus(0.106, 0.003, (0, 0, z), mat=M("leather_black"), seg=28, sub=5)
    for z0, z1 in ((0.02, z - 0.125), (z + 0.125, height)):
        p.rod((0, 0, z0), (0, 0, z1), 0.0045, M("rubber"), seg=8)
    for zz in (z - 0.128, z + 0.128):
        p.torus(0.012, 0.003, (0, 0, zz), (90, 0, 0), M("steel"), seg=10, sub=5)
    p.cyl(0.05, 0.012, (0, 0, 0), mat=M("steel_dark"), seg=16, bevel=0.003)
    p.box((0.1, 0.1, 0.01), (0, 0, height - 0.005), mat=M("steel_dark"), bevel=0.002)
    return p.finish(coll)


@item("wall")
def wall_pad(coll=None, name="FM_WallPad"):
    """Uppercut / hook pad bolted to the wall."""
    p = Part(name)
    p.box((0.62, 0.03, 0.9), (0, -0.015, 1.35), mat=M("wood_black"), bevel=0.005)
    p.box((0.52, 0.14, 0.46), (0, -0.10, 1.52), mat=M("leather_black"), bevel=0.05, seg=4)
    p.box((0.44, 0.24, 0.26), (0, -0.14, 1.12), (-24, 0, 0), M("leather_red"), bevel=0.07, seg=4)
    p.sign(0.22, 0.11, (0, -0.172, 1.56), mat=P("patch_red.png"))
    return p.finish(coll)


@item()
def free_dummy(coll=None, name="FM_Dummy"):
    """Free-standing torso dummy on a weighted base."""
    p = Part(name)
    p.lathe([(0, 0), (0.29, 0), (0.31, 0.03), (0.31, 0.36), (0.27, 0.44), (0.09, 0.50), (0.07, 0.52), (0.07, 0.95), (0, 0.95)], M("plastic_black"), seg=36)
    skin = M("leather_brown")
    torso = [(0, 0.93), (0.13, 0.93), (0.15, 0.98), (0.155, 1.10), (0.165, 1.24), (0.19, 1.36), (0.195, 1.43), (0.17, 1.50), (0.10, 1.54), (0.062, 1.56),
             (0.058, 1.61), (0.072, 1.64), (0.092, 1.70), (0.098, 1.76), (0.09, 1.82), (0.065, 1.86), (0, 1.875)]
    p.lathe(torso, skin, seg=32, scale=(1.0, 0.62, 1.0))
    for sx in (-1, 1):
        p.sphere(0.075, (sx * 0.185, 0, 1.44), skin, scale=(1.0, 0.85, 0.8))
    return p.finish(coll)


# --------------------------------------------------------------------------- weights
def _dumbbell(p, kg, loc=(0, 0, 0), M_=None):
    """Hex dumbbell lying along X, resting on z = 0 of its own frame."""
    r = 0.043 + 0.0021 * kg
    w = 0.036 + 0.0022 * kg
    z = r * math.cos(math.pi / 6)
    T = (M_ if M_ is not None else xf()) @ xf(loc)
    p.cyl(0.0155, 0.132, mat=M("chrome"), seg=14, M=T @ xf((-0.066, 0, z), (0, 90, 0)))
    for sx in (-1, 1):
        p.cyl(r, w, mat=M("rubber"), seg=6, bevel=0.006, M=T @ xf((sx * 0.066 + (0 if sx > 0 else -w), 0, z), (0, 90, 0)))
        p.cyl(0.021, 0.008, mat=M("chrome"), seg=14, M=T @ xf((sx * 0.062 - (0.008 if sx < 0 else 0), 0, z), (0, 90, 0)))
    return 2 * (0.066 + w), r


@item()
def dumbbell(coll=None, kg=10, name=None):
    p = Part(name or "FM_Dumbbell%d" % kg)
    _dumbbell(p, kg)
    return p.finish(coll)


@item()
def dumbbell_rack(coll=None, name="FM_DumbbellRack"):
    """Two angled tiers with pairs from 4 to 30 kg."""
    p = Part(name)
    fr = M("paint_black")
    W, D = 2.3, 0.56
    for sx in (-W / 2, W / 2):
        p.box((0.06, D, 0.06), (sx, 0, 0.03), mat=fr, bevel=0.006)
        p.box((0.06, 0.06, 0.86), (sx, 0.18, 0.46), (8, 0, 0), fr, bevel=0.006)
    tiers = ((0.74, -0.02, (4, 6, 8, 10, 12)), (0.36, -0.15, (14, 18, 22, 26, 30)))
    for z, y, kgs in tiers:
        T = xf((0, y, z), (-14, 0, 0))
        p.box((W, 0.30, 0.012), (0, 0, 0), mat=fr, bevel=0.003, M=T)
        p.box((W, 0.012, 0.045), (0, -0.15, 0.02), mat=fr, bevel=0.003, M=T)
        p.box((W, 0.012, 0.045), (0, 0.15, 0.02), mat=M("paint_red"), bevel=0.003, M=T)
        x = -W / 2 + 0.10
        for kg in kgs:
            for _ in range(2):
                r = 0.043 + 0.0021 * kg
                _dumbbell(p, kg, M_=T @ xf((x + r, 0, 0.006), (0, 0, 90)))
                x += 2 * r + 0.018
            x += 0.03
    return p.finish(coll)


@item()
def kettlebell(coll=None, kg=16, color="black", name=None):
    p = Part(name or "FM_Kettlebell%d" % kg)
    r = 0.076 + 0.0023 * kg
    body = M("iron") if color == "black" else M("paint_" + color)
    prof = [(0, 0)] + [(r * math.cos(math.radians(a)), r * 0.9 + r * math.sin(math.radians(a))) for a in range(-64, 90, 11)] + [(0, r * 1.9)]
    p.lathe(prof, body, seg=32)
    hw, top, cr = r * 0.78, r * 2.52, r * 0.32
    pts = [(-hw, 0, r * 1.42), (-hw, 0, top - cr - 0.02)] + [(v.x, 0, v.z) for v in arc((-hw + cr, 0, top - cr), cr, 180, 90, 6, 'Y')]
    pts += [(v.x, 0, v.z) for v in arc((hw - cr, 0, top - cr), cr, 90, 0, 6, 'Y')] + [(hw, 0, top - cr - 0.02), (hw, 0, r * 1.42)]
    p.tube(pts, 0.0175, body, seg=12)
    for sx in (-hw, hw):
        p.torus(0.022, 0.0045, (sx, 0, r * 1.62), mat=M("paint_red"), seg=16, sub=5)
    return p.finish(coll)


def _plate(p, d, t, color, T):
    """Bumper plate lying flat (axis Z) on z = 0 of its frame."""
    R, rin = d / 2, 0.026
    col = M("rubber") if color == "black" else M("rubber_red") if color == "red" else M("plastic_" + color)
    prof = [(rin, 0.012), (0.085, 0.012), (0.095, 0.004), (R * 0.62, 0.004), (R * 0.66, 0.0), (R - 0.008, 0.0), (R, 0.008), (R, t - 0.008), (R - 0.008, t),
            (R * 0.66, t), (R * 0.62, t - 0.004), (0.095, t - 0.004), (0.085, t - 0.012), (rin, t - 0.012), (rin, 0.012)]
    p.lathe(prof, col, seg=40, M=T, bands={0: M("steel"), 12: M("steel"), 13: M("steel"), 2: M("rubber"), 10: M("rubber")})


@item()
def weight_plate(coll=None, d=0.45, t=0.05, color="red", name=None):
    p = Part(name or "FM_Plate_%s" % color)
    _plate(p, d, t, color, xf())
    return p.finish(coll)


def _barbell(p, T, plates=(("red", 0.45, 0.055), ("black", 0.45, 0.04))):
    """Olympic bar along X centred on the frame origin, with plates."""
    ch = M("chrome")
    p.cyl(0.014, 1.31, mat=M("steel"), seg=16, M=T @ xf((-0.655, 0, 0), (0, 90, 0)))
    for sx in (-1, 1):
        R = T @ xf((sx * 0.655, 0, 0), (0, 90 * sx, 0))
        p.cyl(0.036, 0.035, mat=ch, seg=20, bevel=0.004, M=R)
        p.cyl(0.025, 0.415, mat=ch, seg=20, bevel=0.003, M=R @ xf((0, 0, 0.035)))
        z = 0.037
        for color, d, t in plates:
            _plate(p, d, t, color, R @ xf((0, 0, z)))
            z += t + 0.002
        if plates:
            p.cyl(0.04, 0.045, mat=M("plastic_red"), seg=20, bevel=0.004, M=R @ xf((0, 0, z)))


@item()
def barbell(coll=None, name="FM_Barbell"):
    """Loaded bar resting on the floor."""
    p = Part(name)
    _barbell(p, xf((0, 0, 0.225)))
    return p.finish(coll)


@item()
def power_rack(coll=None, name="FM_PowerRack"):
    p = Part(name)
    fr, rd = M("paint_black"), M("paint_red")
    W, D, H, t = 1.24, 1.3, 2.3, 0.075
    for sx in (-W / 2, W / 2):
        for sy in (-D / 2, D / 2):
            p.box((t, t, H), (sx, sy, H / 2), mat=fr, bevel=0.006)
        p.box((t, D + t, t), (sx, 0, t / 2), mat=fr, bevel=0.006)
        p.box((t, D + t, t), (sx, 0, H - t / 2), mat=fr, bevel=0.006)
        p.box((0.02, D - t, 0.05), (sx, 0, 0.62), mat=rd, bevel=0.003)                    # safety bar
        p.box((0.09, 0.07, 0.09), (sx, -D / 2 - 0.06, 1.42), mat=rd, bevel=0.008)             # hook
        p.box((0.09, 0.015, 0.14), (sx, -D / 2 - 0.10, 1.47), mat=rd, bevel=0.004)
        for k, z in enumerate((0.55, 1.05)):                                                  # plate storage
            p.rod((sx, D / 2, z), (sx * 1.0 + (0.26 if sx > 0 else -0.26), D / 2, z + 0.015), 0.024, M("chrome"), seg=14)
            R = xf((sx + (0.045 if sx > 0 else -0.045), D / 2, z + 0.004), (0, 90 if sx > 0 else -90, 0))
            zz = 0.0
            for color, tt in ((("red", 0.055), ("black", 0.04), ("black", 0.04)) if k == 0 else (("blue", 0.045), ("yellow", 0.035))):
                _plate(p, 0.45, tt, color, R @ xf((0, 0, zz))); zz += tt + 0.003
    p.box((W + t, t, t), (0, D / 2, H - t / 2), mat=fr, bevel=0.006)
    p.box((W + t, 0.1, 0.16), (0, -D / 2, H - 0.08), mat=rd, bevel=0.006)
    p.sign(0.5, 0.11, (0, -D / 2 - 0.052, H - 0.08), mat=P("banner_wide.png", rough=0.4), uv=(0.22, 0.2, 0.78, 0.8))
    p.rod((-W / 2, D / 2 - 0.2, H - 0.04), (W / 2, D / 2 - 0.2, H - 0.04), 0.016, M("chrome"), seg=14)
    _barbell(p, xf((0, -D / 2 - 0.062, 1.50)))
    return p.finish(coll)


@item()
def bench(coll=None, name="FM_Bench"):
    p = Part(name)
    fr = M("paint_black")
    p.box((0.30, 1.22, 0.075), (0, 0, 0.455), mat=M("leather_black"), bevel=0.022, seg=3)
    p.box((0.30, 0.10, 0.076), (0, -0.4, 0.455), mat=M("leather_red"), bevel=0.022, seg=3)
    p.box((0.06, 1.0, 0.06), (0, 0, 0.385), mat=fr, bevel=0.006)
    for sy, w in ((-0.46, 0.42), (0.46, 0.5)):
        p.box((0.06, 0.06, 0.36), (0, sy, 0.2), mat=fr, bevel=0.006)
        p.box((w, 0.06, 0.05), (0, sy, 0.025), mat=fr, bevel=0.006)
        for sx in (-w / 2, w / 2):
            p.box((0.03, 0.07, 0.055), (sx, sy, 0.027), mat=M("rubber"), bevel=0.006)
    return p.finish(coll)


@item()
def plate_tree(coll=None, name="FM_PlateTree"):
    p = Part(name)
    fr = M("paint_black")
    p.box((0.62, 0.07, 0.05), (0, 0, 0.025), mat=fr, bevel=0.006); p.box((0.07, 0.62, 0.05), (0, 0, 0.025), mat=fr, bevel=0.006)
    p.box((0.07, 0.07, 1.25), (0, 0, 0.65), mat=fr, bevel=0.006)
    sets = ((0.32, (("red", 0.055), ("red", 0.055))), (0.66, (("blue", 0.045), ("black", 0.04))), (1.0, (("yellow", 0.035), ("green", 0.03))))
    for z, pl in sets:
        for sx in (-1, 1):
            p.rod((sx * 0.035, 0, z), (sx * 0.27, 0, z + 0.01), 0.024, M("chrome"), seg=14)
            zz = 0.0
            for color, tt in pl:
                _plate(p, 0.45 if z < 0.9 else 0.36, tt, color, xf((sx * 0.045, 0, z + 0.004), (0, 90 * sx, 0)) @ xf((0, 0, zz))); zz += tt + 0.003
    return p.finish(coll)


@item()
def medicine_ball(coll=None, r=0.17, color="red", name=None):
    p = Part(name or "FM_MedBall_%s" % color)
    c, k = M("leather_" + color), M("leather_black")
    p.sphere(r, (0, 0, r), c, seg=32, rings=18)
    for rot in ((0, 0, 0), (90, 0, 0), (0, 90, 0)):
        p.torus(r + 0.0005, 0.0035, (0, 0, r), rot, k, seg=32, sub=5)
    return p.finish(coll)


@item()
def plyo_box(coll=None, name="FM_PlyoBox"):
    p = Part(name)
    w = M("wood_light")
    p.box((0.61, 0.51, 0.76), (0, 0, 0), mat=w, bevel=0.004, base=True)
    for z in (0.012, 0.748):
        p.box((0.616, 0.516, 0.018), (0, 0, z), mat=M("wood"), bevel=0.002)
    p.box((0.16, 0.012, 0.05), (0, -0.252, 0.6), mat=M("plastic_black"), bevel=0.02, seg=3)
    p.sign(0.26, 0.26, (0, -0.2565, 0.32), mat=P("mark_07.png", alpha=True, tint=(0.02, 0.02, 0.02)))
    return p.finish(coll)


@item()
def tire(coll=None, R=0.78, w=0.40, lugs=30, name="FM_Tire"):
    """Tractor tyre lying flat on the floor."""
    p = Part(name)
    rb = M("rubber")
    rin = R * 0.56
    prof = [(rin, 0.05), (rin + 0.03, 0.01), (R * 0.80, 0.0), (R - 0.06, 0.015), (R - 0.01, 0.07), (R, 0.11), (R, w - 0.11), (R - 0.01, w - 0.07), (R - 0.06, w - 0.015),
            (R * 0.80, w), (rin + 0.03, w - 0.01), (rin, w - 0.05), (rin - 0.012, w / 2), (rin, 0.05)]
    p.lathe(prof, rb, seg=48)
    for i in range(lugs):
        a = 360 * i / lugs
        for sgn in (-1, 1):
            T = xf(rot=(0, 0, a + (0 if sgn > 0 else 180 / lugs))) @ xf((R + 0.004, 0, w / 2 + sgn * w * 0.2), (sgn * 28, 0, 0))
            p.box((0.05, 0.065, w * 0.46), mat=rb, bevel=0.008, M=T)
    return p.finish(coll)


@item()
def battle_rope(coll=None, length=5.0, name="FM_BattleRope"):
    """Anchored at the origin, both ends run out along -Y in waves."""
    p = Part(name)
    p.cyl(0.035, 0.22, mat=M("steel_dark"), seg=14, bevel=0.005)
    p.torus(0.05, 0.012, (0, 0, 0.14), (90, 0, 0), M("steel"), seg=14, sub=6)
    for sx in (-1, 1):
        pts = [(sx * 0.03, -0.04, 0.14)]
        for i in range(1, 41):
            t = i / 40
            pts.append((sx * (0.05 + 0.33 * t + 0.07 * math.sin(t * 9 + sx)), -length * t, 0.024 + 0.10 * (1 - t) ** 5 + 0.012 * max(0, math.sin(t * 22))))
        p.tube(pts, 0.021, M("rope_black"), seg=10)
        p.cyl(0.024, 0.24, mat=M("rubber_red"), seg=12, bevel=0.004, M=xf(pts[-1], (90, 0, 0)))
    return p.finish(coll)


@item("wall")
def jump_rope(coll=None, name="FM_JumpRope"):
    """Hanging from a wall hook at the origin (wall on y = 0)."""
    p = Part(name)
    p.rod((0, 0, 0), (0, -0.06, 0.012), 0.006, M("chrome"), seg=8)
    p.sphere(0.01, (0, -0.06, 0.012), M("chrome"), seg=10, rings=6)
    for sx in (-1, 1):
        pts = [(0, -0.045, 0.012)] + [(sx * (0.012 + 0.03 * t), -0.045 + 0.012 * math.sin(t * 5), 0.012 - 1.05 * t) for t in [i / 12 for i in range(1, 13)]]
        p.tube(pts, 0.0035, M("rubber"), seg=6)
        p.cyl(0.013, 0.15, mat=M("plastic_red"), seg=12, bevel=0.004, M=xf((pts[-1][0], pts[-1][1], pts[-1][2] - 0.15)))
    return p.finish(coll)


@item()
def agility_ladder(coll=None, rungs=9, name="FM_AgilityLadder"):
    p = Part(name)
    L = rungs * 0.42
    for sx in (-0.21, 0.21):
        p.box((0.025, L, 0.004), (sx, L / 2, 0.002), mat=M("canvas_black"), bevel=0.001)
    for i in range(rungs + 1):
        p.box((0.445, 0.035, 0.006), (0, i * 0.42, 0.003), mat=M("plastic_red"), bevel=0.002)
    return p.finish(coll)


@item()
def cone(coll=None, name="FM_Cone"):
    p = Part(name)
    p.box((0.27, 0.27, 0.025), (0, 0, 0), mat=M("rubber"), bevel=0.008, base=True)
    k = M("plastic_red")
    p.lathe([(0.105, 0.02), (0.075, 0.18), (0.062, 0.26), (0.043, 0.38), (0.024, 0.50), (0.0, 0.50)], k, seg=24, bands={1: M("plastic_white")})
    return p.finish(coll)


@item("wall")
def pullup_bar(coll=None, width=1.3, name="FM_PullupBar"):
    """Wall-mounted bar, wall on y = 0, origin at the height of the bar."""
    p = Part(name)
    fr = M("paint_black")
    for sx in (-width / 2 + 0.1, width / 2 - 0.1):
        p.box((0.06, 0.012, 0.5), (sx, -0.006, -0.15), mat=fr, bevel=0.003)
        p.rod((sx, -0.01, 0.05), (sx, -0.6, 0.0), 0.02, fr, seg=12)
        p.rod((sx, -0.01, -0.36), (sx, -0.56, 0.0), 0.016, fr, seg=12)
    p.rod((-width / 2, -0.6, 0), (width / 2, -0.6, 0), 0.016, M("chrome"), seg=16, bevel=0.003)
    return p.finish(coll)


@item()
def sled(coll=None, name="FM_Sled"):
    """Push sled with two plates."""
    p = Part(name)
    fr = M("paint_red")
    for sx in (-0.3, 0.3):
        p.box((0.07, 1.0, 0.03), (sx, 0, 0.015), mat=M("steel"), bevel=0.006)
        p.box((0.05, 0.05, 0.95), (sx, 0.42, 0.5), (-6, 0, 0), fr, bevel=0.006)
        p.cyl(0.022, 0.13, mat=M("rubber"), seg=12, M=xf((sx, 0.47, 0.95), (-6, 0, 0)))
    p.box((0.66, 0.05, 0.05), (0, 0.42, 0.08), mat=fr, bevel=0.006); p.box((0.66, 0.05, 0.05), (0, -0.3, 0.06), mat=fr, bevel=0.006)
    p.box((0.05, 0.8, 0.05), (0, 0.05, 0.06), mat=fr, bevel=0.006)
    p.cyl(0.024, 0.34, (0, -0.05, 0.08), mat=M("chrome"), seg=14)
    _plate(p, 0.45, 0.055, "red", xf((0, -0.05, 0.09))); _plate(p, 0.45, 0.04, "black", xf((0, -0.05, 0.148)))
    return p.finish(coll)
