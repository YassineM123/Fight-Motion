"""Episode 01: every shot - choreography, placement and camera, tied to the phrases of the narration.

Pure Python. All times are episode seconds. Red = the boxer, blue = the beginner / partner.
sample(shot) gives per-frame poses, facings and cameras; blender/render_episode.py only plays them.
"""
import copy, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
from fm_core import duo, motion
FPS = 30
VO = {l["id"]: l for l in json.load(open(os.path.join(HERE, "build", "voice.json")))["lines"]}


def P(id, k=0): return VO[id]["phrases"][k]["t0"]
def Q(id, k=-1): return VO[id]["phrases"][k]["t1"]


LIB = motion.load_library()
merge, move = duo.merge, duo.move
G = motion.normalize_pose(merge(LIB["guard"], duo.PRO_GUARD))
N = motion.normalize_pose(merge(G, duo.NEUTRAL))
B = motion.normalize_pose(merge(LIB["guard"], duo.BEGINNER_GUARD))
BN = motion.normalize_pose(merge(B, duo.NEUTRAL))
CH = lambda l, f, u: {"space": "chest", "pos": [l, f, u]}
HD = lambda l, f, u: {"space": "head", "pos": [l, f, u]}


def punch(l, u, ext): return {"space": "punch", "l": l, "u": u, "ext": ext}


JAB = merge(G, {"pelvis": {"pos": [0.0, 0.050, -0.072], "yaw": -46, "pitch": 3}, "chest": {"yaw": -18, "pitch": 5}, "head": {"yaw": -7, "pitch": 9},
                "arm_l": {"at": punch(0.03, 1.545, 0.985), "elbow": 52, "pron": 88, "shrug": 16, "protract": 20}, "arm_r": {"elbow": 36}, "leg_r": {"heel": 30}})
CROSS = merge(G, {"pelvis": {"pos": [0.022, 0.065, -0.088], "yaw": 14, "pitch": 4}, "chest": {"yaw": 24, "pitch": 5, "roll": 2}, "head": {"yaw": 1, "pitch": 9, "roll": 2},
                  "arm_r": {"at": punch(0.0, 1.535, 0.985), "elbow": 50, "pron": 88, "shrug": 16, "protract": 20},
                  "arm_l": {"at": HD(0.115, 0.185, -0.165), "elbow": 12}, "leg_r": {"yaw": 0, "heel": 50, "knee": -4}})
HOOK0 = merge(G, {"pelvis": {"pos": [0.03, 0.03, -0.095], "yaw": -24, "pitch": 3}, "chest": {"yaw": 0, "pitch": 5},
                  "arm_l": {"at": CH(0.30, 0.25, 0.0), "elbow": 58, "pron": 45, "shrug": 8, "protract": -6}})
HOOK = merge(G, {"pelvis": {"pos": [-0.02, 0.0, -0.08], "yaw": -58, "pitch": 3}, "chest": {"yaw": -16, "pitch": 5, "roll": -2}, "head": {"yaw": -12, "pitch": 8},
                 "arm_l": {"at": {"space": "world", "pos": [0.03, 0.56, 1.50]}, "elbow": 86, "pron": 85, "shrug": 14, "protract": 10},
                 "leg_l": {"yaw": -54, "heel": 32, "knee": -6}, "leg_r": {"heel": 8, "yaw": -46}})
SLIP_R = merge(G, {"pelvis": {"pos": [-0.080, 0.02, -0.140], "yaw": -42, "pitch": 5, "roll": -8}, "chest": {"yaw": -12, "pitch": 9, "roll": -16}, "head": {"yaw": -2, "pitch": 8, "roll": -8}})
SLIP_L = merge(G, {"pelvis": {"pos": [0.088, 0.03, -0.140], "yaw": -20, "pitch": 6, "roll": 8}, "chest": {"yaw": 4, "pitch": 9, "roll": 16}, "head": {"yaw": -6, "pitch": 8, "roll": 8}})
FWD = merge(G, {"pelvis": {"pos": [0.012, 0.060, -0.078], "pitch": 3}, "leg_r": {"heel": 28}})
BACK = merge(G, {"pelvis": {"pos": [-0.02, -0.060, -0.078], "pitch": 0}, "leg_r": {"heel": 9}})
LOAD = merge(G, {"pelvis": {"pos": [0.0, 0.0, -0.13], "pitch": 4}, "chest": {"pitch": 5}})
LOW = merge(G, {"arm_l": {"at": CH(0.20, 0.30, -0.33), "elbow": 30}, "arm_r": {"at": CH(-0.20, 0.24, -0.36), "elbow": 34}, "head": {"pitch": -2}})


class Act(duo.Script):
    """duo.Script in episode time (no 40 s loop)."""
    def __init__(self, style, t, pose, idle=1.0):
        super().__init__(style); self.key(t, pose, idle=idle)

    @property
    def end(self): return self.keys[-1]["t"]

    def to(self, t, pose, dur=None, ease="smooth", chain=0.0, idle=None):
        """Arrive in `pose` at t; with dur the move starts at t - dur."""
        if dur and t - dur > self.end + 0.02: self.hold(t - dur)
        return self.key(max(t, self.end + 0.04), pose, ease, chain, self.keys[-1]["idle"] if idle is None else idle)

    def pose_at(self, t):
        keys = self.keys
        i = max([k for k in range(len(keys)) if keys[k]["t"] <= t + 1e-9] or [0]); A = keys[i]
        C = keys[i + 1] if i + 1 < len(keys) else A
        if A is C or t < A["t"]:
            pose, idle = motion.lerp_pose(A["pose"], A["pose"], 0, 0, 0), A["idle"]
        else:
            u = (t - A["t"]) / (C["t"] - A["t"]); c, ease, cl = C["chain"], motion.EASES[C["ease"]], motion._clamp
            span = max(1 - 2 * c, 1e-3)
            pose = motion.lerp_pose(A["pose"], C["pose"], ease(cl(u / span)), ease(cl((u - c) / span)), ease(cl((u - 2 * c) / span)))
            idle = A["idle"] + (C["idle"] - A["idle"]) * motion.EASES["smooth"](u); ul = ease(cl(u / span))
            for s in ("l", "r"):
                a, b = A["pose"]["leg_" + s]["pos"], C["pose"]["leg_" + s]["pos"]; d = math.hypot(a[0] - b[0], a[1] - b[1])
                if d > 0.002:
                    pose["leg_" + s]["pos"][2] = a[2] + (b[2] - a[2]) * ul + min(0.07, max(0.014, 0.30 * d)) * math.sqrt(max(0.0, math.sin(math.pi * ul)))
        self._idle(pose, t, idle)
        return pose

    # --- red boxer
    at = (0.0, 0.0)

    def g(self, pose=G): return move(pose, *self.at)

    def strike(self, t, pose, out=0.16, stay=0.05, back=0.26, home=None, idle=0.8):
        self.to(t, self.g(pose), out, "snap", 0.06, 0.15); self.key(t + stay, self.g(pose), "linear", 0, 0.15)
        self.events.append({"type": "punch", "t": t})
        if home is not False: self.key(t + stay + back, self.g(home or G), "smooth", 0.03, idle)
        return self

    def step(self, t, dl, df, first, dur=0.44):
        """t = the moment the first foot leaves the floor."""
        if self.end < t - 0.02: self.hold(t)
        t = max(t, self.end); here = self.g()
        mid = move(here, dl, df, u=-0.012, legs=(first,), pelvis=0.55)
        self.at = (self.at[0] + dl, self.at[1] + df)
        self.key(t + dur * .5, mid, "smooth", 0, 0.3).key(t + dur, self.g(), "smooth", 0, 0.6)
        self.events.append({"type": "step", "t": t + dur * .5}); self.events.append({"type": "step", "t": t + dur})
        return self


# ------------------------------------------------------------------ camera
def cam(H, cz, lens=45, az=0.0, x=0.0, y=0.0, up=0.25):
    """H = visible height (m) at the subject, cz = height in the picture centre, az = camera swing in degrees, up = camera above centre."""
    d = H * lens / 20.25; a = math.radians(az)
    return {"pos": [x + math.sin(a) * d, y - math.cos(a) * d, max(0.12, cz + up)], "target": [x, y, cz], "lens": lens}


FULL = lambda az=0.0, x=0.0, H=2.75, **k: cam(H, 0.34 * H, 45, az, x, **k)
SHOTS = []


def shot(id, t0, t1, actors, cams, **k):
    """cams: [(time, camera)] keys, eased. actors: [(who, act, x, y, facing)]; facing = degrees or function of time."""
    t0, t1 = round(t0 * FPS) / FPS, round(t1 * FPS) / FPS
    if isinstance(cams, dict): cams = [(t0, cams)]
    SHOTS.append(dict(id=id, t0=t0, t1=t1, actors=actors, cams=cams, **k))


def beginner_swings(t0, n=3, gap=0.95):
    """arm punches, falling in, hands dropping"""
    wind = merge(B, {"pelvis": {"pos": [0.0, -0.05, -0.012], "yaw": 4, "pitch": -6}, "chest": {"yaw": 12, "pitch": -6}, "arm_l": {"at": CH(0.31, 0.12, -0.20), "elbow": 62}})
    a = Act("beginner", t0 - 1, wind)
    hitl = merge(B, {"pelvis": {"pos": [0.03, 0.13, -0.035], "yaw": -34, "pitch": 9, "roll": 2}, "chest": {"yaw": -20, "pitch": 9, "roll": 4}, "head": {"yaw": 4, "pitch": -6, "roll": 4},
                     "arm_l": {"at": punch(0.10, 1.50, 0.985), "elbow": 82, "pron": 60, "shrug": 4, "protract": 12}, "arm_r": {"at": CH(-0.36, -0.02, -0.40), "elbow": 45},
                     "leg_l": {"heel": 12}, "leg_r": {"heel": 44}})
    hitr = merge(B, {"pelvis": {"pos": [0.02, 0.15, -0.045], "yaw": 26, "pitch": 11, "roll": -3}, "chest": {"yaw": 26, "pitch": 11, "roll": -5}, "head": {"yaw": -4, "pitch": -4, "roll": -5},
                     "arm_r": {"at": punch(-0.12, 1.42, 0.985), "elbow": 84, "pron": 62, "shrug": 4, "protract": 12}, "arm_l": {"at": CH(0.34, 0.06, -0.38), "elbow": 45},
                     "leg_l": {"heel": 6}, "leg_r": {"heel": 52}})
    for i in range(n):
        t = t0 + i * gap; h = hitr if i % 2 else hitl
        a.to(t, h, 0.26, "whip", 0.02, 0.2).key(t + .12, h, "linear", 0, .2); a.events.append({"type": "punch", "t": t})
        a.key(t + gap * .5, merge(wind, {"arm_r": {"at": CH(-0.33, 0.10, -0.22), "elbow": 60}, "chest": {"roll": 5 * (-1) ** i}}), "smooth", 0, .7)
    return a


def beginner_stumble(a, t):
    """a push at time t: no base, so the feet have to run after the body"""
    tip = merge(B, {"pelvis": {"pos": [-0.02, -0.20, -0.03], "pitch": -13, "roll": 5}, "chest": {"pitch": -13, "roll": 7}, "head": {"pitch": -2, "roll": 4},
                    "arm_l": {"at": CH(0.44, 0.30, -0.10), "elbow": 66}, "arm_r": {"at": CH(-0.43, 0.22, 0.02), "elbow": 70}, "leg_l": {"heel": 0}})
    s1 = merge(tip, {"pelvis": {"pos": [0.0, -0.36, -0.07], "pitch": -9, "roll": -4}, "chest": {"roll": -6, "pitch": -7}, "leg_r": {"pos": [-0.12, -0.52, 0.0], "yaw": -24}})
    s2 = merge(s1, {"pelvis": {"pos": [0.02, -0.47, -0.10], "pitch": 7, "roll": 2}, "chest": {"pitch": 11, "roll": 3}, "leg_l": {"pos": [0.13, -0.36, 0.0]},
                    "arm_l": {"at": CH(0.36, 0.30, -0.28)}, "arm_r": {"at": CH(-0.36, 0.24, -0.30)}})
    a.hold(t); a.key(t + .24, tip, "smooth", 0, .2).key(t + .55, s1, "smooth", 0, .2).key(t + .95, s2, "smooth", 0, .4)
    a.key(t + 1.7, move(B, 0.0, -0.44), "smooth", 0, .9); a.events += [{"type": "push", "t": t}, {"type": "step", "t": t + .55}, {"type": "step", "t": t + .95}]
    return a


def beginner_reel(a, t, frm):
    """the long version: four running steps backwards, arms out, never back in balance"""
    P_ = lambda y, z, p, roll, cp, cr, l, r_, al, ar: merge(B, {"pelvis": {"pos": [.02 * (1 if roll > 0 else -1), y, z], "pitch": p, "roll": roll}, "chest": {"pitch": cp, "roll": cr}, "head": {"pitch": -2, "roll": -cr * .5},
        "arm_l": {"at": CH(*al), "elbow": 66}, "arm_r": {"at": CH(*ar), "elbow": 70}, "leg_l": {"pos": [l[0], l[1], 0], "heel": l[2]}, "leg_r": {"pos": [r_[0], r_[1], 0], "yaw": -24, "heel": r_[2]}})
    k = [(.26, P_(-.17, -.03, -13, 4, -12, 6, (.07, .02, 0), (-.07, -.02, 0), (.44, .30, -.06), (-.43, .24, .02))),
         (.62, P_(-.36, -.07, -11, -5, -9, -7, (.07, .02, 0), (-.13, -.50, 14), (.48, .16, .06), (-.42, .20, -.12))),
         (1.08, P_(-.62, -.08, -9, 5, -8, 8, (.14, -.78, 12), (-.13, -.50, 0), (.42, .24, -.12), (-.50, .10, .10))),
         (1.58, P_(-.80, -.12, -3, -5, 2, -8, (.14, -.78, 0), (-.17, -1.04, 16), (.50, .10, .08), (-.40, .28, -.16))),
         (2.15, P_(-.86, -.17, 12, 4, 20, 7, (.20, -.70, 0), (-.17, -1.04, 10), (.38, .30, -.30), (-.42, .20, -.20))),
         (2.95, P_(-.86, -.13, 14, 2, 22, 2, (.20, -.70, 0), (-.17, -1.04, 8), (.30, .24, -.46), (-.30, .20, -.46)))]
    a.hold(t)
    for dt, p in k: a.key(t + dt, p, "smooth", 0, .3 if dt < 2 else .9)
    a.events += [{"type": "push", "t": t}] + [{"type": "step", "t": t + x} for x in (.62, 1.08, 1.58, 2.1)]
    return a


def combo(a, t, seq="12", gap=0.31):
    for i, c in enumerate(seq):
        last = i == len(seq) - 1
        a.strike(t + i * gap, {"1": JAB, "2": CROSS, "3": HOOK}[c], out=min(.17, gap - .1), back=.28, home=None if last else False)
    return a


def build():
    SHOTS.clear()
    # ============================================================ HOOK
    r = Act("pro", -1, G); combo(r, 0.42, "123", .33); r.strike(1.60, CROSS)
    shot("h_a", 0, 1.9, [("red", r, 0, 0, 38)], [(0, cam(1.75, 1.22, 40, -14, .25, up=-.35)), (1.9, cam(1.45, 1.30, 40, 4, .28, up=-.30))])
    b = beginner_swings(2.2, 2, .95); tw = P("h1", 1)
    beginner_stumble(b, max(b.end + .05, tw - .15))
    shot("h_b", 1.9, 4.6, [("blue", b, 0, 0, 62)], [(1.9, cam(2.3, 1.02, 45, 8, .25)), (4.6, cam(2.15, 1.02, 45, 0, .1))])
    r = Act("pro", 3.6, G); r.step(4.9, 0, .16, "l"); combo(r, 5.95, "12"); r.step(6.75, 0, -.16, "r"); r.strike(7.75, JAB)
    b = Act("beginner", 3.6, B, 1.3); b2 = beginner_swings(5.5, 3, 1.05); b.keys += [k for k in b2.keys if k["t"] > 4.9]; b.events = b2.events
    shot("h_c", 4.6, 8.6, [("blue", b, -1.45, 0, 62), ("red", r, .85, 0, 62)], [(4.6, cam(2.95, 1.02, 45, -5, -.12)), (8.6, cam(2.75, 1.02, 45, 5, -.12))], divider=True)
    r = Act("pro", 7.6, G); r.step(8.8, 0, .16, "l", .36); combo(r, 9.62, "12"); r.to(10.50, r.g(SLIP_R), .40); r.strike(10.98, CROSS, out=.34, home=False); r.strike(11.32, HOOK)
    shot("h_d", 8.6, 11.9, [("red", r, 0, 0, 50)], [(8.6, cam(2.6, .98, 38, -22, -.3, up=-.55)), (11.9, cam(2.0, 1.17, 38, 16, -.2, up=-.55))])
    # 11.9 - 15: the four fundamentals, taken from their chapters (edit.py)
    r = Act("pro", 13, G, .5); r.to(14.55, r.g(CROSS), .5, "smooth", .08, .1).hold(16)
    # ============================================================ INTRO
    r = Act("pro", 14, N, .5); tg = P("i1", 1); r.to(tg + .55, LOAD, .7, idle=.3).key(tg + .95, G, "smooth", 0, .6).hold(21)
    shot("i_a", 15, 20.2, [("red", r, 0, 0, 22)], [(15, cam(2.75, .98, 40, -12, -.35, up=-.5)), (20.2, cam(2.1, 1.12, 40, 10, -.35, up=-.4))])
    r = Act("pro", 19, G, .5)
    shot("i_b", 20.2, 23.0, [("red", r, 0, 0, lambda t: 30 + 360 * motion.EASES["smooth"](min(1, max(0, (t - 20.25) / 2.7))))], FULL(H=2.6, x=-.3))
    b = Act("beginner", 22, B, 1.2)
    b.to(24.2, merge(B, {"pelvis": {"pos": [0.075, 0.02, -0.02], "roll": 8}, "chest": {"roll": 9}, "arm_l": {"at": CH(.38, .24, -.2)}, "arm_r": {"at": CH(-.38, .2, -.16)}}), .5).to(25.0, B, .5).hold(27)
    shot("i_c", 23.0, 25.5, [("blue", b, 0, 0, 30)], [(23, cam(2.5, .95, 45, 10, -.6)), (25.5, cam(2.4, .96, 45, 4, -.6))])
    r = Act("pro", 24, N, .5); b = Act("beginner", 24, BN, .6); tt = P("i3", 1)
    r.to(tt + .6, G, .6, idle=.7).hold(31); b.to(tt + .9, G, .7, idle=.45).hold(31)
    shot("i_d", 25.5, 30.0, [("blue", b, -.80, 0, 14), ("red", r, .80, 0, -2)], [(25.5, cam(2.85, 1.05, 45, -6)), (30, cam(2.65, 1.08, 45, 3))])
    # ============================================================ STANCE
    r = Act("pro", 29, N, .5); r.to(33.3, LOAD, .7, idle=.3).key(33.7, G, "smooth", 0, .6).hold(37)
    shot("s_a", 30, 36.1, [("red", r, 0, 0, 40)], [(30, cam(2.9, 1.0, 42, 16, -.35)), (36.1, cam(2.55, .95, 42, 0, -.35))])
    wide = merge(N, {"pelvis": {"yaw": 0, "pos": [0, 0, -.012]}, "chest": {"yaw": 0}, "leg_l": {"pos": [.20, 0, 0], "yaw": 8}, "leg_r": {"pos": [-.20, 0, 0], "yaw": -8}})
    feet = merge(N, {"pelvis": {"yaw": 0}, "chest": {"yaw": 0}, "leg_l": {"pos": [.08, 0, 0], "yaw": 4}, "leg_r": {"pos": [-.08, 0, 0], "yaw": -4}})
    half = merge(wide, {"leg_l": {"pos": [.08, 0, 0], "yaw": 4}, "pelvis": {"pos": [-.05, 0, -.012]}})
    stepd = merge(wide, {"pelvis": {"pos": [.0, .17, -.05], "yaw": -10}, "leg_l": {"pos": [.185, .34, 0], "yaw": 2}, "leg_r": {"yaw": -14}})
    s0 = P("s2", 1)
    r = Act("pro", 35, feet, .35); r.to(37.4, merge(half, {"leg_r": {"pos": [-.2, 0, 0]}}), .6).to(38.2, wide, .6); r.events += [{"type": "step", "t": 37.4}, {"type": "step", "t": 38.2}]
    r.to(s0 + 1.35, stepd, 1.0).hold(46); r.events.append({"type": "step", "t": s0 + 1.3})
    shot("s_b", 36.1, 44.2, [("red", r, 0, 0, 38)], [(36.1, cam(2.9, .88, 45, -14, .1, up=.55)), (44.2, cam(2.7, .86, 45, 6, .1, up=.45))])
    # feet, heel, knees
    base = merge(stepd, {"pelvis": {"pos": [0, .02, -.02]}, "leg_l": {"pos": [.17, .25, 0], "yaw": 4}, "leg_r": {"pos": [-.20, -.25, 0], "yaw": 0}})
    k1 = merge(base, {"leg_l": {"yaw": -10}, "leg_r": {"yaw": -30}, "pelvis": {"yaw": -26}})
    k2 = merge(k1, {"leg_r": {"heel": 17}, "pelvis": {"pos": [0, .03, -.02]}})
    k3 = merge(G, {"arm_l": N["arm_l"], "arm_r": N["arm_r"], "chest": N["chest"]}); k3["pelvis"]["pos"] = [0, 0, -.085]
    r = Act("pro", 43, base, .25); r.to(P("s3") + 1.5, k1, .9).to(P("s3", 1) + .8, k2, .6).to(P("s3", 2) + .9, k3, .7).hold(52)
    shot("s_c", 44.2, 49.8, [("red", r, 0, 0, 62)], [(44.2, cam(1.35, .42, 55, -10, .02)), (49.8, cam(1.2, .47, 55, 8, .02))], dof=True)
    r = Act("pro", 48, G, .4); r.to(50.75, FWD, .5).to(51.55, BACK, .7).to(52.25, G, .6).hold(56)
    shot("s_d", 49.8, 54.4, [("red", r, 0, 0, 84)], [(49.8, FULL(0, -.1)), (54.4, FULL(4, -.1, 2.6))])
    line = merge(G, {"leg_l": {"pos": [-.015, .27, 0]}, "leg_r": {"pos": [-.03, -.25, 0]}, "pelvis": {"pos": [-.02, 0, -.055]}})
    wob = merge(line, {"pelvis": {"roll": 7, "pos": [.03, 0, -.055]}, "chest": {"roll": 9}, "arm_l": {"at": CH(.34, .26, -.10), "elbow": 50}, "arm_r": {"at": CH(-.32, .22, -.14), "elbow": 50}})
    wob2 = merge(line, {"pelvis": {"roll": -7, "pos": [-.07, 0, -.055]}, "chest": {"roll": -8}, "arm_l": {"at": CH(.32, .26, -.14), "elbow": 50}, "arm_r": {"at": CH(-.36, .22, -.06), "elbow": 50}})
    td = P("s5", 3); r = Act("pro", 53, G, .6); r.to(td + .45, line, .5, idle=.3).to(td + 1.25, wob, .5).to(td + 2.0, wob2, .6).to(td + 2.75, G, .5, idle=.6).hold(65)
    r.events += [{"type": "step", "t": td + .4}, {"type": "step", "t": td + 2.7}]
    shot("s_e", 54.4, 63.2, [("red", r, 0, 0, 2)], [(54.4, cam(2.75, .82, 45, -4, up=.55)), (63.2, cam(2.6, .78, 45, 4, up=.45))])
    b = Act("beginner", 62, BN, .7); stiff = merge(B, {"pelvis": {"pos": [0, -.01, .022], "pitch": -3}, "leg_l": {"pos": [.07, .02, 0]}, "leg_r": {"pos": [-.07, -.02, 0]}, "head": {"pitch": -14}})
    b.to(P("s6", 1) + .3, stiff, .8, idle=.7); tp = P("s6", 4) + .45; b.hold(tp - .1); beginner_reel(b, tp, stiff); b.hold(73)
    shot("s_f", 63.2, 71.1, [("blue", b, .15, 0, 76)], [(63.2, FULL(-6, 0)), (tp, FULL(-3, 0, 2.7)), (71.1, FULL(2, -.42, 2.6))], push=tp)
    r = Act("pro", 70, G, .6); tp2 = P("s7", 1) + .55
    r.hold(tp2); r.key(tp2 + .16, merge(G, {"pelvis": {"pos": [0, -.035, -.10], "pitch": -1}, "chest": {"pitch": 0}, "leg_r": {"heel": 10}}), "smooth", 0, .2)
    r.key(tp2 + .55, G, "smooth", 0, .5).hold(77); r.events.append({"type": "push", "t": tp2})
    shot("s_g", 71.1, 74.7, [("red", r, 0, 0, 76)], [(71.1, FULL(-4, 0, 2.65)), (74.7, FULL(2, 0, 2.5))], push=tp2)
    r = Act("pro", 73, G, .8)
    for i in range(3): r.to(76.35 + i * .72, LOAD, .34, idle=.4).key(76.71 + i * .72, merge(G, {"pelvis": {"pos": [0, 0, -.045]}}), "smooth", 0, .4)
    r.to(78.9, G, .4, idle=.8).hold(82)
    shot("s_h", 74.7, 80, [("red", r, 0, 0, 30)], [(74.7, cam(2.5, .95, 38, -20, up=-.6)), (80, cam(2.1, 1.02, 38, 14, up=-.5))])
    # ============================================================ FOOTWORK
    r = Act("pro", 79, G); r.at = (0, -.25); r.keys[0]["pose"] = r.g(); r.step(80.7, 0, .2, "l").step(81.4, 0, .2, "l").step(82.4, .18, 0, "l").step(83.1, -.18, 0, "r").step(84.0, 0, -.2, "r"); r.hold(86)
    shot("f_a", 80, 85.0, [("red", r, 0, 0, 48)], [(80, cam(3.0, 1.0, 38, -16, 0, up=-.55)), (85, cam(2.6, .95, 38, 12, .1, up=-.5))])
    t1, t2 = P("f2") + .8, P("f2", 2) + .15
    r = Act("pro", 84, G, .3); r.at = (0, -.12); r.keys[0]["pose"] = r.g(); here = r.g(); mid = move(here, 0, .24, legs=("l",), pelvis=.55); r.at = (0, .12)
    r.to(P("f2", 1) + .55, mid, .7).to(t2 + .75, r.g(), .65).hold(92); r.events += [{"type": "step", "t": P("f2", 1) + .5}, {"type": "step", "t": t2 + .7}]
    shot("f_b", 85.0, 90.0, [("red", r, 0, 0, 90)], [(85, cam(1.3, .44, 55, 0, .02)), (90, cam(1.3, .44, 55, 5, .06))], dof=True)
    r = Act("pro", 89, G, .6); r.at = (0, -.22); r.keys[0]["pose"] = r.g()

    def split(a, ta, tb, dl, df, first, d=.42):
        """a step whose two feet move on two spoken cues"""
        h = a.g(); m = move(h, dl, df, legs=(first,), pelvis=.55); a.at = (a.at[0] + dl, a.at[1] + df)
        a.to(ta + d, m, d, idle=.3).to(max(tb + d, ta + 2 * d), a.g(), d, idle=.6); a.events += [{"type": "step", "t": ta + d}, {"type": "step", "t": max(tb + d, ta + 2 * d)}]
    split(r, P("f3", 1), P("f3", 2), 0, .24, "l"); r.step(P("f3", 2) + .95, 0, .2, "l", .4)
    split(r, P("f3", 4), P("f3", 5), 0, -.24, "r"); r.hold(99)
    shot("f_c", 90.0, 97.3, [("red", r, 0, 0, 86)], [(90, FULL(0, -.05)), (97.3, FULL(0, -.05))])
    r = Act("pro", 96, G, .6)
    split(r, P("f4", 1), P("f4", 1) + .5, .22, 0, "l"); r.step(P("f4", 1) + 1.15, .16, 0, "l", .4)
    split(r, P("f4", 3), P("f4", 3) + .5, -.22, 0, "r"); r.step(P("f4", 3) + 1.15, -.16, 0, "r", .4); r.hold(105)
    shot("f_d", 97.3, 103.8, [("red", r, 0, 0, 180)], cam(2.85, .97, 45, 0, up=.5))
    r = Act("pro", 102, G, .6); r.at = (0, -.25); r.keys[0]["pose"] = r.g()
    for i, t in enumerate((104.0, 104.65, 105.9, 106.55, 107.6)): r.step(t, 0, .15 if i < 3 else -.15, "l" if i < 3 else "r", .42)
    r.hold(110)
    shot("f_e", 103.8, 108.7, [("red", r, 0, 0, 58)], [(103.8, cam(1.75, .50, 45, -14, 0, up=.25)), (108.7, cam(1.65, .47, 45, 8, .05, up=.2))])
    # beginner crossing feet
    b = Act("beginner", 107, move(B, 0, -.25), .8); tc = P("f6", 1)
    cr = merge(B, {"pelvis": {"pos": [0, .0, -.03], "pitch": 7, "roll": -5}, "chest": {"pitch": 6, "roll": -6}, "leg_l": {"pos": [.095, -.10, 0]}, "leg_r": {"pos": [-.03, .19, 0], "yaw": -4},
                   "arm_l": {"at": CH(.34, .28, -.22)}, "arm_r": {"at": CH(-.38, .16, -.22)}})
    ov = merge(cr, {"pelvis": {"pos": [.03, .14, -.03], "pitch": 9, "roll": 6}, "chest": {"pitch": 9, "roll": 8}, "leg_l": {"pos": [.19, .26, 0]}, "leg_r": {"pos": [-.03, .19, 0], "yaw": -6, "heel": 16}})
    tog = move(B, 0, .14); tog["leg_l"]["pos"] = [.055, .17, 0]; tog["leg_r"]["pos"] = [-.055, .13, 0]
    tip = merge(tog, {"pelvis": {"roll": 7}, "chest": {"roll": 9}, "arm_l": {"at": CH(.42, .24, -.12)}, "arm_r": {"at": CH(-.40, .2, -.06)}})
    b.to(tc + .5, cr, .55, idle=.4).to(tc + 1.05, ov, .5).to(P("f6", 2) + .6, tog, .5, idle=.6)
    b.to(P("f6", 3) + .4, merge(cr, {"pelvis": {"roll": -7}}), .5, idle=.3).to(P("f6", 4) + .9, merge(cr, {"pelvis": {"roll": -9, "pos": [-.02, 0, -.035]}, "chest": {"roll": -11}, "arm_l": {"at": CH(.43, .26, -.02)}, "arm_r": {"at": CH(-.42, .16, -.2)}}), .8)
    b.to(P("f6", 4) + 1.7, ov, .5).key(P("f6", 4) + 2.2, move(B, .05, .2), "smooth", 0, .8).hold(119)
    b.events += [{"type": "step", "t": x} for x in (tc + .5, tc + 1.05, P("f6", 2) + .6, P("f6", 3) + .4)]
    shot("f_f", 108.7, 116.8, [("blue", b, 0, 0, 64)], [(108.7, cam(2.7, .90, 45, -10, up=.5)), (116.8, cam(2.45, .84, 45, 6, up=.45))])
    r = Act("pro", 115, G); r.at = (0, -.2); r.keys[0]["pose"] = r.g()
    r.step(117.2, 0, .18, "l").step(118.0, .16, 0, "l").step(118.9, -.16, 0, "r").step(119.8, 0, .18, "l").step(120.8, 0, -.18, "r"); r.strike(122.6, JAB); r.step(123.2, 0, -.18, "r"); r.hold(127)
    shot("f_g", 116.8, 125, [("red", r, 0, 0, 40)], [(116.8, cam(2.7, .95, 40, 18, up=-.3)), (125, cam(2.4, 1.0, 40, -14, up=-.45))])
    # ============================================================ GUARD
    r = Act("pro", 124, LOW, .6); r.to(P("g1", 2) + .7, G, .6, idle=.6).hold(134)
    shot("g_a", 125, 132.1, [("red", r, 0, 0, 22)], [(125, cam(1.95, 1.2, 50, -12, -.35)), (129, cam(1.8, 1.24, 50, -3, -.05)), (132.1, cam(1.65, 1.28, 50, 5, .16))])
    r = Act("pro", 131, G, .45)
    shot("g_b", 132.1, 138.8, [("red", r, 0, 0, 34)], [(132.1, cam(1.12, 1.42, 65, -8, .16)), (138.8, cam(1.05, 1.42, 65, 8, .16))], dof=True)
    # partner drill: the jab stops short of an open head, then lands on a closed guard
    tz = P("g3") + 2.2
    low = merge(B, {"arm_l": {"at": CH(.22, .30, -.36)}, "arm_r": {"at": CH(-.24, .24, -.38)}, "head": {"pitch": -4}, "pelvis": {"pos": [0, 0, -.03]}})
    r = Act("pro", 138, G, .4); r.to(tz, JAB, .30, "snap", .06, .08).hold(P("g3", 1) + 1.5).key(P("g3", 1) + 1.95, G, "smooth", 0, .5).hold(146); r.events.append({"type": "whoosh", "t": tz})
    b = Act("beginner", 138, low, .6); b.to(tz + .1, merge(low, {"head": {"pitch": -9}, "pelvis": {"pitch": -5}, "chest": {"pitch": -4}}), .25, idle=.12).hold(146)
    shot("g_c", 138.8, 144.2, [("red", r, -.62, 0, 90), ("blue", b, .47, 0, -90)], [(138.8, cam(1.75, 1.32, 50, 0, 0)), (144.2, cam(1.48, 1.42, 50, 3, -.03))], contact="open")
    ty = P("g4", 1) + .55; hi = merge(G, {"arm_l": {"at": HD(.075, .235, -.09), "elbow": 10, "pron": 20}, "arm_r": {"at": HD(-.075, .215, -.09), "elbow": 14, "pron": 20}, "head": {"pitch": 12}})
    r = Act("pro", 143, G, .4); r.to(ty, JAB, .22, "snap", .06, .08).hold(ty + 1.7).key(ty + 2.1, G, "smooth", 0, .5).hold(151); r.events.append({"type": "hit", "t": ty})
    b = Act("pro", 143, low, .4); b.to(P("g4") + .5, hi, .5, idle=.15).hold(ty).key(ty + .1, merge(hi, {"pelvis": {"pos": [0, -.025, -.075]}}), "smooth", 0, .1).hold(ty + 1.7).key(ty + 2.1, hi, idle=.3).hold(151)
    shot("g_d", 144.2, 148.8, [("red", r, -.66, 0, 90), ("blue", b, .60, 0, -90)], [(144.2, cam(1.75, 1.32, 50, 0, 0)), (148.8, cam(1.48, 1.42, 50, 3, -.03))], contact="guard")
    r = Act("pro", 148, G, .5); ta = P("g5", 2) + .25; r.to(ta + .3, JAB, .35, "smooth", .05, .1).hold(P("g5", 3) + .25).to(P("g5", 3) + 1.25, G, 1.0, idle=.4).hold(157)
    r.events.append({"type": "punch", "t": ta + .25})
    shot("g_e", 148.8, 155.8, [("red", r, 0, 0, 80)], [(148.8, cam(1.85, 1.22, 50, -6, .3)), (155.8, cam(1.6, 1.32, 50, 6, .34))], trail="fist_l")
    r = Act("pro", 155, G, .6)
    for k, pose in ((0, JAB), (2, CROSS)): r.to(P("g6", k) + .22, pose, .20, "snap", .06, .1).hold(P("g6", k + 1) + .1).to(P("g6", k + 1) + .5, G, .38, idle=.5); r.events.append({"type": "punch", "t": P("g6", k) + .2})
    combo(r, 161.0, "12"); combo(r, 162.9, "123"); r.hold(167)
    shot("g_f", 155.8, 165, [("red", r, 0, 0, 42)], [(155.8, cam(2.2, 1.1, 45, 12, .25, up=-.1)), (165, cam(1.8, 1.2, 45, -12, .28, up=-.25))])
    # ============================================================ JAB + CROSS
    r = Act("pro", 164, G, .7); combo(r, P("p1", 1) + .25, "12"); r.strike(P("p1", 2) + .7, JAB, stay=.5); r.hold(172)
    shot("p_a", 165, 170.6, [("red", r, 0, 0, 34)], [(165, cam(2.5, 1.0, 38, -18, -.4, up=-.55)), (170.6, cam(2.0, 1.15, 38, 6, -.05, up=-.45))])
    pre = merge(JAB, {"arm_l": {"at": punch(.03, 1.545, .86), "pron": 20, "elbow": 14, "protract": 12, "shrug": 10}, "pelvis": {"yaw": -40}, "chest": {"yaw": -12}})
    r = Act("pro", 169, G, .4); r.to(P("p2", 1) + 1.15, pre, 1.5, "smooth", .06, .1).to(P("p2", 2) + .95, JAB, .7, idle=.08).hold(P("p2", 2) + 1.75).key(P("p2", 2) + 2.25, G, "smooth", 0, .5).hold(178)
    shot("p_b", 170.6, 176.1, [("red", r, 0, 0, 88)], [(170.6, cam(1.7, 1.32, 50, 0, .30)), (176.1, cam(1.45, 1.38, 50, 4, .36))], trail="fist_l")
    r = Act("pro", 175, G, .4); r.to(P("p3") + .75, JAB, .5, "smooth", .06, .1).hold(180.4).key(180.8, G, "smooth", 0, .4).hold(183)
    shot("p_c", 176.1, 181.1, [("red", r, 0, 0, 40)], [(176.1, cam(1.3, 1.42, 60, 22, .2)), (181.1, cam(1.15, 1.44, 60, 6, .2))])
    r = Act("pro", 180, G, .3); r.to(P("p4", 1) + .95, pre, 1.0, "smooth", .06, .06).to(P("p4", 2) + .75, JAB, .75, idle=.05).hold(P("p4", 3) + .02).key(P("p4", 3) + 1.0, G, "smooth", .02, .3).hold(189)
    r.events.append({"type": "slow", "t": P("p4", 1)})
    shot("p_d", 181.1, 186.8, [("red", r, 0, 0, 66)], [(181.1, cam(1.6, 1.30, 45, -20, .32, up=-.15)), (186.8, cam(1.35, 1.38, 45, 0, .42, up=-.1))], trail="fist_l")
    r = Act("pro", 185, G, .6); r.strike(P("p5") + .95, CROSS, stay=.35); r.strike(P("p5", 1) + 1.05, CROSS, stay=.45); r.hold(193)
    shot("p_e", 186.8, 191.0, [("red", r, 0, 0, 50)], [(186.8, FULL(12, .15, 2.6)), (191, FULL(2, .15, 2.45))])
    c1 = merge(G, {"leg_r": {"yaw": -4, "heel": 46, "knee": -4}, "pelvis": {"yaw": -26, "pos": [.01, .02, -.08]}})
    c2 = merge(c1, {"pelvis": {"yaw": 12, "pos": [.02, .055, -.088], "pitch": 4}, "chest": {"yaw": -14}, "leg_r": {"yaw": 0, "heel": 50}})
    c3 = merge(c2, {"chest": {"yaw": 22, "pitch": 5, "roll": 2}, "arm_r": {"at": CH(-.10, .36, .04), "elbow": 34, "shrug": 12, "protract": 14, "pron": 30}, "arm_l": {"at": HD(.115, .185, -.165), "elbow": 12}})
    r = Act("pro", 190, G, .3)
    for k, c in ((1, c1), (2, c2), (3, c3), (4, CROSS)): r.to(P("p6", k) + .60, c, .60, idle=.06)
    r.hold(P("p6", 4) + 1.5).key(P("p6", 4) + 2.1, G, "smooth", 0, .4).hold(199)
    shot("p_f", 191.0, 197.4, [("red", r, 0, 0, 74)], [(191, FULL(-8, .15, 2.55)), (197.4, FULL(4, .2, 2.35))], trail="fist_r")
    tb = P("p7", 1); b = beginner_swings(tb + .35, 1, .9); t3 = P("p7", 2) + .55
    fall = merge(B, {"pelvis": {"pos": [.03, .20, -.06], "yaw": 22, "pitch": 14, "roll": -3}, "chest": {"yaw": 26, "pitch": 15, "roll": -5}, "head": {"pitch": -4}, "arm_r": {"at": punch(-.10, 1.36, .985), "elbow": 82, "pron": 60},
                     "arm_l": {"at": CH(.36, .02, -.40), "elbow": 45}, "leg_l": {"heel": 14}, "leg_r": {"heel": 54}})
    b.to(t3, fall, .3, "whip", .02, .15).hold(t3 + .35).key(t3 + .85, merge(B, {"pelvis": {"pos": [.02, .27, -.07], "pitch": 11, "roll": 5}, "chest": {"pitch": 13, "roll": 7}, "leg_l": {"pos": [.085, .42, 0]}, "leg_r": {"heel": 34}, "arm_l": {"at": CH(.3, .32, -.32)}, "arm_r": {"at": CH(-.34, .2, -.3)}}), "smooth", 0, .5)
    b.hold(205); b.events += [{"type": "punch", "t": t3}, {"type": "step", "t": t3 + .8}]
    tk = P("p7", 3) - .12
    shot("p_g", 197.4, tk, [("blue", b, -.15, 0, 78)], [(197.4, FULL(6, .05, 2.6)), (tk, FULL(-2, .15, 2.4))], trail="fist_r")
    r = Act("pro", 200, G, .5); r.strike(tk + .75, CROSS, stay=.9, back=.4); r.hold(207)
    shot("p_h", tk, 204.8, [("red", r, 0, 0, 78)], [(tk, FULL(6, .15, 2.45)), (204.8, FULL(-2, .15, 2.35))])
    r = Act("pro", 203, G, .7)
    for a_, c_ in ((1, 2), (3, 4)): r.strike(P("p8", a_) + .2, JAB, home=False, stay=.08); r.strike(max(P("p8", c_) + .22, P("p8", a_) + .55), CROSS, stay=.12)
    r.hold(212)
    shot("p_i", 204.8, 210.8, [("red", r, 0, 0, 44)], [(204.8, cam(2.2, 1.1, 42, -16, .25, up=-.2)), (210.8, cam(1.8, 1.22, 42, 8, .3, up=-.25))])
    r = Act("pro", 210, G, .9); combo(r, 213.0, "12", .36); r.step(214.4, 0, .16, "l"); combo(r, 215.9, "12"); r.step(216.8, 0, -.16, "r"); combo(r, 218.35, "12"); r.hold(222)
    shot("p_j", 210.8, 220, [("red", r, 0, 0, 58)], [(210.8, cam(2.7, .98, 38, 20, .1, up=-.5)), (220, cam(2.1, 1.1, 38, -14, .25, up=-.5))])
    # ============================================================ CHALLENGE (the beginner now trains with good form)
    r = Act("pro", 219, N, .5); b = Act("pro", 219, N, .5); tm = P("c1", 2)
    for a, d in ((r, 0), (b, .22)): a.to(tm + .7 + d, LOAD, .7, idle=.3).key(tm + 1.1 + d, G, "smooth", 0, .7).hold(230)
    shot("c_a", 220, 227.0, [("blue", b, -.85, 0, 20), ("red", r, .75, 0, 8)], [(220, cam(2.85, .98, 45, 8)), (227, cam(2.6, .98, 45, -4))])
    r = Act("pro", 226, G, .9); r.at = (0, -.1); r.keys[0]["pose"] = r.g()
    for cue, dl, df, f in (("c2a", 0, .2, "l"), ("c2b", 0, -.2, "r"), ("c2c", .2, 0, "l"), ("c2d", -.2, 0, "r")): r.step(P(cue) + .1, dl, df, f, .5).step(P(cue) + 1.0, dl, df, f, .5)
    r.hold(243)
    shot("c_b", 227.0, 241.3, [("red", r, 0, 0, 180)], cam(2.95, 1.0, 45, 0, up=.45), round=(1, 229.3, 241.3))
    t = 244.75; r = Act("pro", 240, G, .9); jabs = [244.95 + 1.62 * i for i in range(7)]
    for x in jabs: r.strike(x, JAB, stay=.06)
    r.hold(259)
    shot("c_c", 241.3, 256.8, [("red", r, 0, 0, 40)], [(241.3, FULL(-8, .1, 2.7)), (256.8, FULL(8, .1, 2.5))], round=(2, 244.7, 256.7))
    r = Act("pro", 255, G, .9); b = Act("pro", 255, G, .9)
    for i in range(6): combo(r, 260.35 + 1.92 * i, "12", .36); combo(b, 260.47 + 1.92 * i, "12", .38)
    r.hold(273); b.hold(273)
    shot("c_d", 256.8, 271.8, [("blue", b, -1.35, .1, 58), ("red", r, .70, 0, 58)], [(256.8, cam(2.95, 1.0, 45, -5)), (271.8, cam(2.7, 1.0, 45, 5))], round=(3, 259.75, 271.75))
    r = Act("pro", 270, G, .8); b = Act("pro", 270, G, .8); r.to(273.4, N, .8, idle=.8).hold(277); b.to(273.6, N, .8, idle=.8).hold(277)
    shot("c_e", 271.8, 275, [("blue", b, -.80, 0, 16), ("red", r, .80, 0, -6)], [(271.8, cam(2.5, 1.0, 45, 4)), (275, cam(2.3, 1.02, 45, -2))])
    # ============================================================ RECAP: one continuous take
    r = Act("pro", 274, G, .7); r.at = (0, -.1); r.keys[0]["pose"] = r.g(); r.to(277.3, r.g(LOAD), .4).key(277.75, r.g(), "smooth", 0, .7)
    t = P("r1", 2); r.step(t + .1, 0, .18, "l").step(t + .75, .16, 0, "l").step(t + 1.4, -.16, 0, "r")
    t = P("r1", 3); r.strike(max(r.end + .3, t + .7), JAB); t = P("r1", 4); combo(r, max(t + .7, r.end + .35), "12"); combo(r, r.end + .55, "123"); r.to(r.end + .45, r.g(SLIP_L), .25).strike(r.end + .32, CROSS); r.hold(292)
    shot("r_a", 275, 290, [("red", r, 0, 0, 44)], [(275, cam(3.0, 1.0, 40, -22, -.45, up=-.35)), (282.5, cam(2.6, 1.0, 40, 2, -.35, up=-.35)), (290, cam(2.25, 1.08, 40, 20, -.25, up=-.45))])
    # ============================================================ ENDING
    r = Act("pro", 289, G, .5)
    shot("e_a", 290, 293.4, [("red", r, 0, 0, 12)], [(290, cam(1.9, 1.2, 40, -10, up=-.45)), (293.4, cam(1.45, 1.36, 40, 3, up=-.4))])
    te = P("e1", 3) + .55
    b = Act("pro", 292, G, .6); b.to(te, JAB, .20, "snap", .06, .1).hold(te + .15).key(te + .5, G, "smooth", 0, .6).hold(303); b.events.append({"type": "whoosh", "t": te})
    r = Act("pro", 292, G, .6); r.to(te - .02, SLIP_R, .26, idle=.1).hold(te + .1).strike(te + .5, merge(CROSS, {"arm_r": {"at": punch(0, 1.5, .80)}}), out=.2, stay=.12, back=.4).hold(303)
    shot("e_b", 293.4, 300, [("red", r, -.66, 0, 90), ("blue", b, .66, 0, -90)], [(293.4, cam(3.0, 1.17, 42, -10)), (300, cam(3.1, 1.2, 42, 6))])
    return SHOTS


def _cam_at(keys, t):
    if t <= keys[0][0] or len(keys) == 1: return keys[0][1]
    for (a, A), (b, Bc) in zip(keys, keys[1:]):
        if t <= b:
            u = (t - a) / (b - a); u = .55 * u + .45 * u * u * (3 - 2 * u)
            f = lambda p, q: p + (q - p) * u
            return {"pos": [f(*z) for z in zip(A["pos"], Bc["pos"])], "target": [f(*z) for z in zip(A["target"], Bc["target"])], "lens": f(A["lens"], Bc["lens"])}
    return keys[-1][1]


def _round(o):
    if isinstance(o, float): return round(o, 5)
    if isinstance(o, dict): return {k: _round(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [_round(v) for v in o]
    return o


def sample(s):
    ts = [s["t0"] + i / FPS for i in range(int(round((s["t1"] - s["t0"]) * FPS)))]
    return {"id": s["id"], "t0": s["t0"], "n": len(ts), "dof": bool(s.get("dof")), "divider": bool(s.get("divider")),
            "cams": _round([_cam_at(s["cams"], t) for t in ts]),
            "actors": [{"who": w, "place": [x, y], "facing": _round([f(t) if callable(f) else float(f) for t in ts]),
                        "poses": _round([a.pose_at(t) for t in ts])} for w, a, x, y, f in s["actors"]]}


if __name__ == "__main__":
    ss = build(); t = 0
    for s in ss: print("%-5s %7.2f %7.2f  %4d" % (s["id"], s["t0"], s["t1"], round((s["t1"] - s["t0"]) * FPS)), "" if abs(s["t0"] - t) < .04 else "<< gap from %.2f" % t); t = s["t1"]
    print(sum(round((s["t1"] - s["t0"]) * FPS) for s in ss), "frames")
