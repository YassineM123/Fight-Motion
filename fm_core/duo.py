"""Fight Motion - "BEGINNER VS PRO": choreography of the two-athlete comparison video.

Pure Python (shared by Blender and the overlay stage).  Both athletes use the
same rig and the same pose format as the technique library (fm_core/motion.py);
the only difference between beginner and pro is the movement.

A script is a list of keys: time, pose, ease, chain, idle (how much breathing /
bounce is layered on top).  Every idle frequency fits a whole number of times
into the 40 s clip, so the last frame runs into the first one without a jump.
"""
import copy
import math

from . import motion

DURATION = 40.0
FPS = 30
SCENES = [
    {"id": "intro", "t0": 0.0, "t1": 4.0},
    {"id": "stance", "t0": 4.0, "t1": 12.0},
    {"id": "jab", "t0": 12.0, "t1": 20.0},
    {"id": "footwork", "t0": 20.0, "t1": 28.0},
    {"id": "defense", "t0": 28.0, "t1": 36.0},
    {"id": "loop", "t0": 36.0, "t1": 40.0},
]
# stage layout (metres): where each athlete stands, and which way both face
LAYOUT = {"facing": 68.0, "beginner": [-1.70, 0.0], "pro": [0.98, 0.0]}
# props: the dummies stand on the floor during the jab scene, the slip balls hang in during the defense scene
DUMMY = {"rise": [12.05, 12.95], "sink": [19.05, 19.95], "head_z": 1.60}
BALL = {"drop": [28.05, 28.95], "lift": [35.05, 35.95], "arrivals": [30.0, 32.2, 34.4], "period": 2.2,
        "far": 1.18, "near": 0.22, "z": 1.60}

# guard of the owner's reference sheets (same numbers as combat/library.py): upright trunk, both gloves at the chin
PRO_GUARD = {
    "pelvis": {"pos": [0.0, 0.0, -0.062], "yaw": -32, "pitch": 1}, "chest": {"yaw": -6, "pitch": 3}, "head": {"yaw": -5, "pitch": 6},
    "arm_l": {"at": {"space": "head", "pos": [0.105, 0.255, -0.165]}, "elbow": 8, "pron": 8, "shrug": 5, "protract": 3},
    "arm_r": {"at": {"space": "head", "pos": [-0.115, 0.175, -0.165]}, "elbow": 28, "pron": 8, "shrug": 5, "protract": 0},
    "leg_l": {"pos": [0.17, 0.25, 0.0], "yaw": -10}, "leg_r": {"pos": [-0.20, -0.25, 0.0], "yaw": -30, "heel": 17},
}
BEGINNER_GUARD = {
    "pelvis": {"pos": [0.0, 0.0, -0.012], "yaw": -12, "pitch": -4, "roll": 0},
    "chest": {"yaw": -4, "pitch": -3, "roll": 0}, "head": {"yaw": 0, "pitch": -9, "roll": 0},
    "arm_l": {"at": {"space": "chest", "pos": [0.19, 0.33, -0.17]}, "elbow": 46, "pron": 28, "shrug": 0, "protract": 0},
    "arm_r": {"at": {"space": "chest", "pos": [-0.20, 0.26, -0.24]}, "elbow": 50, "pron": 28, "shrug": 0, "protract": 0},
    "leg_l": {"pos": [0.085, 0.09, 0.0], "yaw": 8, "heel": 0, "knee": -4},
    "leg_r": {"pos": [-0.085, -0.05, 0.0], "yaw": -12, "heel": 0, "knee": -4},
}
NEUTRAL = {       # standing tall before the stance: feet under the hips, arms hanging
    "pelvis": {"pos": [0.0, -0.02, -0.008], "yaw": -16, "pitch": 0, "roll": 0},
    "chest": {"yaw": -6, "pitch": 2, "roll": 0}, "head": {"yaw": 0, "pitch": 3, "roll": 0},
    "arm_l": {"at": {"space": "chest", "pos": [0.27, 0.13, -0.50]}, "elbow": 40, "pron": 10, "shrug": 0, "protract": 0},
    "arm_r": {"at": {"space": "chest", "pos": [-0.27, 0.13, -0.50]}, "elbow": 40, "pron": 10, "shrug": 0, "protract": 0},
    "leg_l": {"pos": [0.12, 0.05, 0.0], "yaw": 2, "heel": 0, "knee": 0},
    "leg_r": {"pos": [-0.12, -0.05, 0.0], "yaw": -20, "heel": 0, "knee": 0},
}


def merge(base, over):
    return motion.deep_merge(base, over)


def move(pose, l=0.0, f=0.0, u=0.0, legs=("l", "r"), pelvis=1.0):
    """The same pose, standing somewhere else on the floor."""
    p = copy.deepcopy(pose)
    p["pelvis"]["pos"] = [p["pelvis"]["pos"][0] + l * pelvis, p["pelvis"]["pos"][1] + f * pelvis, p["pelvis"]["pos"][2] + u]
    for s in legs:
        q = p["leg_" + s]["pos"]
        p["leg_" + s]["pos"] = [q[0] + l, q[1] + f, q[2]]
    for s in ("l", "r"):
        at = p["arm_" + s]["at"]
        if at.get("space") == "punch":
            at["l"] = at.get("l", 0.0) + l * pelvis
    return p


class Script:
    """Timed key poses with a loop-safe idle layer. Same interface as motion.Timeline."""

    def __init__(self, style):
        self.style = style
        self.keys, self.events = [], []
        self.total = DURATION

    def key(self, t, pose, ease="smooth", chain=0.0, idle=1.0):
        if self.keys and t <= self.keys[-1]["t"]:
            raise ValueError("%s: key at %.2f s is not after %.2f s" % (self.style, t, self.keys[-1]["t"]))
        self.keys.append({"t": float(t), "pose": motion.normalize_pose(pose), "ease": ease, "chain": chain, "idle": idle})
        return self

    def hold(self, t, idle=None):
        last = self.keys[-1]
        return self.key(t, last["pose"], "linear", 0.0, last["idle"] if idle is None else idle)

    def pose_at(self, t):
        t = t % DURATION
        keys = self.keys
        i = max(k for k in range(len(keys)) if keys[k]["t"] <= t + 1e-9)
        A = keys[i]
        B = keys[i + 1] if i + 1 < len(keys) else A
        if A is B:
            pose, idle = motion.lerp_pose(A["pose"], A["pose"], 0, 0, 0), A["idle"]
        else:
            u = (t - A["t"]) / (B["t"] - A["t"])
            c, ease = B["chain"], motion.EASES[B["ease"]]
            span = max(1.0 - 2 * c, 1e-3)
            cl = motion._clamp
            pose = motion.lerp_pose(A["pose"], B["pose"], ease(cl(u / span)), ease(cl((u - c) / span)), ease(cl((u - 2 * c) / span)))
            idle = A["idle"] + (B["idle"] - A["idle"]) * motion.EASES["smooth"](u)
            ul = ease(cl(u / span))
            for side in ("l", "r"):                  # every foot that changes place is lifted, however short the step
                a, b = A["pose"]["leg_" + side]["pos"], B["pose"]["leg_" + side]["pos"]
                d = math.hypot(a[0] - b[0], a[1] - b[1])
                if d > 0.002:
                    lift = min(0.07, max(0.014, 0.30 * d)) * math.sqrt(max(0.0, math.sin(math.pi * ul)))
                    pose["leg_" + side]["pos"][2] = a[2] + (b[2] - a[2]) * ul + lift
        self._idle(pose, t, idle)
        return pose

    def _idle(self, pose, t, w):
        def s(cycles, ph=0.0):                       # whole cycles per clip = seamless loop
            return math.sin(2 * math.pi * cycles * t / DURATION + ph)
        P, C, H = pose["pelvis"], pose["chest"], pose["head"]
        if self.style == "pro":                      # small, rhythmic, controlled
            P["pos"][2] += 0.011 * w * s(50)
            P["pos"][0] += 0.008 * w * s(17, 0.4)
            P["pos"][1] += 0.007 * w * s(25, 0.2)
            C["pitch"] += 0.8 * w * s(12, 1.3); C["yaw"] += 1.2 * w * s(17, 0.2)
            H["pitch"] += 0.5 * w * s(20)
            amp = (0.005, 0.008, 0.009)
        else:                                        # restless: weight wanders, the trunk sways
            P["pos"][0] += w * (0.016 * s(19, 0.7) + 0.009 * s(31, 2.1))
            P["pos"][1] += w * (0.014 * s(23, 1.9) + 0.006 * s(37))
            P["pos"][2] += 0.005 * w * s(29)
            P["roll"] += 1.3 * w * s(19, 0.9)
            C["roll"] += 1.8 * w * s(19, 2.6); C["yaw"] += 2.4 * w * s(23, 0.3); C["pitch"] += 1.4 * w * s(13, 1.0)
            H["yaw"] += 3.0 * w * s(17, 1.4); H["roll"] += 1.6 * w * s(23, 0.4)
            amp = (0.012, 0.015, 0.018)
        for side, ph in (("l", 1.0), ("r", -1.0)):
            pose["arm_" + side]["jitter"] = [amp[0] * w * s(36, ph), amp[1] * w * s(47, 0.6 * ph), amp[2] * w * s(47, 1.1 + ph)]


# --------------------------------------------------------------------------- the pro
def pro_script(lib):
    G = motion.normalize_pose(merge(lib["guard"], PRO_GUARD))
    N = motion.normalize_pose(merge(G, NEUTRAL))
    S = Script("pro")
    # 1 - from guard back to neutral, then a crisp step into the stance
    S.key(0.0, G).hold(0.35)
    S.key(1.15, N, "smooth", 0.02, 0.4).hold(1.55)
    load = merge(G, {"pelvis": {"pos": [-0.02, -0.03, -0.045], "yaw": -30}, "leg_l": {"pos": [0.15, 0.15, 0.0]},
                     "arm_l": {"at": {"space": "chest", "pos": [0.16, 0.30, -0.18]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.15, 0.22, -0.18]}}})
    S.key(1.95, load, "smooth", 0.03, 0.3)
    S.key(2.35, merge(G, {"pelvis": {"pos": [0.0, 0.01, -0.095]}}), "snap", 0.03, 0.4)
    S.key(2.75, G, "smooth").hold(4.2)
    # 2 - the stance is loaded evenly: weight forward, back, level change, always over the base
    fwd = merge(G, {"pelvis": {"pos": [0.012, 0.055, -0.078], "pitch": 3}, "leg_r": {"heel": 28}})
    back = merge(G, {"pelvis": {"pos": [-0.02, -0.055, -0.078], "pitch": 0}, "leg_r": {"heel": 9}})
    low = merge(G, {"pelvis": {"pos": [0.0, 0.0, -0.165], "pitch": 5}, "chest": {"pitch": 7}, "head": {"pitch": 4}})
    S.key(5.0, fwd, idle=0.6).hold(5.5).key(6.2, back, idle=0.6).hold(6.7).key(7.4, G).hold(8.2)
    S.key(8.8, low, idle=0.4).hold(9.4).key(10.0, G).hold(10.6)
    S.key(11.0, merge(G, {"chest": {"yaw": -14}, "pelvis": {"yaw": -38}}), idle=0.8).key(11.4, G).hold(13.0)
    # 3 - jab: hip, shoulder, hand; chin behind the shoulder, the rear hand stays home, back on the same line
    J = merge(G, {"pelvis": {"pos": [0.0, 0.050, -0.072], "yaw": -46, "pitch": 3}, "chest": {"yaw": -18, "pitch": 5},
                  "head": {"yaw": -7, "pitch": 9},
                  "arm_l": {"at": {"space": "punch", "l": 0.03, "u": DUMMY["head_z"] - 0.055, "ext": 0.985}, "elbow": 52,
                            "pron": 88, "shrug": 16, "protract": 20},
                  "arm_r": {"elbow": 36}, "leg_r": {"heel": 30}})                    # the feet stay planted
    J["arm_l"]["at"] = {"space": "punch", "l": 0.03, "u": DUMMY["head_z"] - 0.055, "ext": 0.985}
    for t in (13.55, 15.05, 16.55, 16.98, 18.35):
        S.hold(t - 0.17) if S.keys[-1]["t"] < t - 0.20 else None
        S.key(t, J, "snap", 0.06, 0.15).key(t + 0.05, J, "linear", 0.0, 0.15)
        S.key(t + 0.25, G, "smooth", 0.03, 0.8)
        S.events.append({"type": "jab", "t": t, "power": 1.0})
    S.hold(20.5)
    # 4 - footwork: the foot nearest to the direction moves first, the other follows, the base never closes
    pos = [0.0, 0.0]

    def step(t, dl, df, first, dur=0.40):
        S.hold(t) if S.keys[-1]["t"] < t - 1e-6 else None
        here = move(G, *pos)
        mid = move(here, dl, df, u=-0.012, legs=(first,), pelvis=0.55)
        pos[0] += dl; pos[1] += df
        S.key(t + dur * 0.5, mid, "smooth", 0.0, 0.3)
        S.key(t + dur, move(G, *pos), "smooth", 0.0, 0.6)

    step(20.60, 0.0, 0.20, "l"); step(21.12, 0.0, 0.20, "l")
    step(21.95, 0.0, -0.20, "r"); step(22.47, 0.0, -0.20, "r")
    step(23.30, 0.18, 0.0, "l"); step(23.82, 0.18, 0.0, "l")
    step(24.65, -0.18, 0.0, "r"); step(25.17, -0.18, 0.0, "r")
    step(25.95, 0.0, 0.22, "l", 0.34); step(26.42, 0.0, -0.22, "r", 0.34)
    step(26.98, 0.0, 0.22, "l", 0.34); step(27.45, 0.0, -0.22, "r", 0.34)
    S.hold(29.32)
    # 5 - defense: slip outside, slip inside, roll under; eyes on the ball, hands up, weight between the feet
    a1, a2, a3 = BALL["arrivals"]
    slip_r = merge(G, {"pelvis": {"pos": [-0.080, 0.02, -0.140], "yaw": -42, "pitch": 5, "roll": -8},
                       "chest": {"yaw": -12, "pitch": 9, "roll": -16}, "head": {"yaw": -2, "pitch": 8, "roll": -8}})
    slip_l = merge(G, {"pelvis": {"pos": [0.088, 0.03, -0.140], "yaw": -20, "pitch": 6, "roll": 8},
                       "chest": {"yaw": 4, "pitch": 9, "roll": 16}, "head": {"yaw": -6, "pitch": 8, "roll": 8}})
    duck = merge(G, {"pelvis": {"pos": [0.0, -0.01, -0.36], "yaw": -34, "pitch": 11}, "chest": {"yaw": -7, "pitch": 15},
                     "head": {"yaw": -6, "pitch": 0}, "leg_r": {"heel": 38},
                     "arm_r": {"at": {"space": "head", "pos": [-0.125, 0.22, -0.155]}, "elbow": 40}})
    S.key(a1 - 0.24, slip_r, "smooth", 0.03, 0.15).hold(a1 + 0.26).key(a1 + 0.72, G, "smooth", 0.02).hold(a2 - 0.68)
    S.key(a2 - 0.24, slip_l, "smooth", 0.03, 0.15).hold(a2 + 0.26).key(a2 + 0.72, G, "smooth", 0.02).hold(a3 - 0.74)
    S.key(a3 - 0.26, duck, "smooth", 0.02, 0.1).hold(a3 + 0.28).key(a3 + 0.70, G, "smooth", 0.02)
    # 6 - guard, ready to loop
    S.hold(DURATION)
    return S


# --------------------------------------------------------------------------- the beginner
def beginner_script(lib):
    B = motion.normalize_pose(merge(lib["guard"], BEGINNER_GUARD))
    N = motion.normalize_pose(merge(B, NEUTRAL))
    S = Script("beginner")
    # 1 - hands come up late, the feet shuffle and end up almost side by side
    S.key(0.0, B).hold(0.45)
    S.key(1.35, N, "smooth", 0.0, 0.7).hold(1.75)
    S.key(2.25, merge(N, {"pelvis": {"pos": [0.03, 0.03, -0.02], "roll": 3}, "leg_l": {"pos": [0.13, 0.20, 0.0], "yaw": 14},
                          "arm_l": {"at": {"space": "chest", "pos": [0.24, 0.24, -0.36]}}}), "smooth", 0.0, 0.7)
    S.key(2.80, merge(B, {"pelvis": {"pos": [0.03, 0.03, -0.015], "roll": 4, "pitch": -6}, "chest": {"roll": 4, "pitch": -5},
                          "leg_l": {"pos": [0.085, 0.09, 0.0]}}), "smooth", 0.05, 0.8)
    S.key(3.45, B).hold(4.6)
    # 2 - upright and narrow: weight on the heels, a wobble, a catching step, the hands fall
    heels = merge(B, {"pelvis": {"pos": [-0.01, -0.075, -0.012], "pitch": -7}, "chest": {"pitch": -6}, "head": {"pitch": -12},
                      "arm_l": {"at": {"space": "chest", "pos": [0.27, 0.40, -0.16]}},
                      "arm_r": {"at": {"space": "chest", "pos": [-0.33, 0.27, -0.20]}}})
    tip = merge(B, {"pelvis": {"pos": [0.075, 0.02, -0.02], "roll": 8, "pitch": 1}, "chest": {"roll": 10, "pitch": 4}, "head": {"roll": -4},
                    "arm_l": {"at": {"space": "chest", "pos": [0.42, 0.22, -0.16]}},
                    "arm_r": {"at": {"space": "chest", "pos": [-0.40, 0.20, -0.10]}}})
    catch = merge(B, {"pelvis": {"pos": [0.09, 0.03, -0.045], "roll": 2, "pitch": 5}, "chest": {"roll": -3, "pitch": 8}, "head": {"pitch": 6},
                      "leg_l": {"pos": [0.235, 0.12, 0.0], "yaw": 20}, "arm_l": {"at": {"space": "chest", "pos": [0.33, 0.28, -0.32]}},
                      "arm_r": {"at": {"space": "chest", "pos": [-0.32, 0.26, -0.34]}}})
    drop = merge(B, {"pelvis": {"pos": [0.0, 0.01, -0.010], "roll": -3}, "chest": {"roll": -3, "pitch": 1},
                     "arm_l": {"at": {"space": "chest", "pos": [0.24, 0.28, -0.40]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.26, 0.20, -0.44]}}})
    S.key(5.3, heels, "smooth", 0.05, 0.9).hold(5.7).key(6.15, tip, "smooth", 0.06, 0.6)
    S.key(6.50, catch, "smooth", 0.04, 0.6).hold(7.1).key(7.8, B)
    S.key(8.7, drop, "smooth", 0.04, 1.2).hold(9.5)
    S.key(10.0, merge(heels, {"pelvis": {"roll": -5}, "chest": {"roll": -6}}), "smooth", 0.05, 0.9).key(10.7, B).hold(13.0)
    # 3 - jab: arm only, falling in behind it, chin up, the other hand drops, slow and low on the way back
    wind = merge(B, {"pelvis": {"pos": [0.0, -0.05, -0.012], "yaw": 4, "pitch": -6}, "chest": {"yaw": 12, "pitch": -6},
                     "arm_l": {"at": {"space": "chest", "pos": [0.31, 0.12, -0.20]}, "elbow": 62}})
    hit = merge(B, {"pelvis": {"pos": [0.03, 0.13, -0.035], "yaw": -34, "pitch": 9, "roll": 2},
                    "chest": {"yaw": -20, "pitch": 9, "roll": 4}, "head": {"yaw": 4, "pitch": -6, "roll": 4},
                    "arm_l": {"elbow": 82, "pron": 60, "shrug": 4, "protract": 12},
                    "arm_r": {"at": {"space": "chest", "pos": [-0.36, -0.02, -0.46]}, "elbow": 45},
                    "leg_l": {"pos": [0.085, 0.15, 0.0], "heel": 14}, "leg_r": {"heel": 46}})
    stumble = merge(B, {"pelvis": {"pos": [0.03, 0.17, -0.06], "yaw": -8, "pitch": 9, "roll": 5}, "chest": {"pitch": 11, "roll": 7},
                        "arm_l": {"at": {"space": "chest", "pos": [0.28, 0.33, -0.34]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.36, 0.16, -0.34]}},
                        "leg_l": {"pos": [0.085, 0.15, 0.0]}, "leg_r": {"pos": [-0.06, 0.13, 0.0], "yaw": -4}})
    for t, lat, up in ((13.75, 0.10, -0.07), (15.85, 0.05, -0.11), (17.75, 0.12, -0.05)):
        S.hold(t - 0.62) if S.keys[-1]["t"] < t - 0.63 else None
        h = copy.deepcopy(hit)
        h["arm_l"]["at"] = {"space": "punch", "l": lat, "u": DUMMY["head_z"] + up, "ext": 0.985}
        S.key(t - 0.24, wind, "smooth", 0.0, 0.4)
        S.key(t, h, "whip", 0.02, 0.2).key(t + 0.14, h, "linear", 0.0, 0.2)
        S.key(t + 0.55, stumble, "smooth", 0.05, 0.6)
        S.key(t + 1.15, B, "smooth", 0.0, 1.0)
        S.events.append({"type": "jab", "t": t, "power": 0.55, "side": 1.0 if lat > 0.05 else -0.4})
    S.hold(20.5)
    # 4 - footwork: feet close and cross, the body bobs, the weight arrives before the feet do
    cross = merge(B, {"pelvis": {"pos": [0.0, 0.17, -0.03], "pitch": 7, "roll": -5}, "chest": {"pitch": 6, "roll": -6},
                      "leg_l": {"pos": [0.095, 0.09, 0.0]}, "leg_r": {"pos": [-0.03, 0.36, 0.0], "yaw": -4},
                      "arm_l": {"at": {"space": "chest", "pos": [0.34, 0.28, -0.22]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.38, 0.16, -0.22]}}})
    over = merge(cross, {"pelvis": {"pos": [0.03, 0.31, -0.03], "pitch": 9, "roll": 6}, "chest": {"pitch": 9, "roll": 8},
                         "leg_l": {"pos": [0.19, 0.43, 0.0]}, "leg_r": {"pos": [-0.03, 0.35, 0.0], "yaw": -6, "heel": 20}})
    S.key(21.05, cross, "smooth", 0.0, 0.5).key(21.55, over, "smooth", 0.0, 0.4)
    S.key(22.10, move(B, 0.02, 0.33), "smooth", 0.0, 0.9).hold(22.5)
    backx = merge(move(B, 0.02, 0.18), {"pelvis": {"pitch": -8, "roll": 5}, "chest": {"pitch": -8, "roll": 7}, "head": {"pitch": -12}})
    backx["leg_l"]["pos"] = [0.05, 0.02, 0.0]; backx["leg_r"]["pos"] = [-0.10, 0.27, 0.0]; backx["pelvis"]["pos"] = [0.0, 0.12, -0.035]
    backx["arm_l"]["at"] = {"space": "chest", "pos": [0.42, 0.24, -0.08]}; backx["arm_r"]["at"] = {"space": "chest", "pos": [-0.42, 0.18, -0.05]}
    S.key(22.95, backx, "smooth", 0.0, 0.5)
    S.key(23.45, merge(move(B, 0.0, -0.03), {"pelvis": {"pitch": 6}, "chest": {"pitch": 9}}), "smooth", 0.0, 0.6)
    S.key(23.95, B, idle=0.9)
    # sideways: the feet meet, then cross
    together = move(B, 0.10, 0.0)
    together["leg_l"]["pos"] = [0.12, 0.06, 0.0]; together["leg_r"]["pos"] = [-0.02, 0.0, 0.0]; together["pelvis"]["roll"] = 5; together["chest"]["roll"] = 6
    crossed = merge(move(B, 0.17, 0.0), {"pelvis": {"roll": -7, "pitch": 3}, "chest": {"roll": -9, "pitch": 5}})
    crossed["leg_l"]["pos"] = [0.12, -0.08, 0.0]; crossed["leg_r"]["pos"] = [0.25, 0.25, 0.0]
    crossed["arm_l"]["at"] = {"space": "chest", "pos": [0.40, 0.26, -0.12]}; crossed["arm_r"]["at"] = {"space": "chest", "pos": [-0.40, 0.20, -0.18]}
    reach_over = merge(crossed, {"pelvis": {"pos": [0.09, 0.02, -0.03], "roll": -2}, "chest": {"roll": -3}})      # the rear foot goes round the front one
    reach_over["leg_l"]["pos"] = [0.12, 0.0, 0.0]; reach_over["leg_r"]["pos"] = [0.02, 0.25, 0.0]
    untangle = merge(crossed, {"pelvis": {"pos": [0.27, 0.03, -0.03], "roll": 5}, "chest": {"roll": 7}})
    untangle["leg_l"]["pos"] = [0.38, -0.05, 0.0]
    S.key(24.42, together, "smooth", 0.0, 0.5).key(24.74, reach_over, "smooth", 0.0, 0.4).key(25.06, crossed, "smooth", 0.0, 0.4)
    S.key(25.40, untangle, "smooth", 0.0, 0.5).key(25.75, move(B, 0.24, 0.02), "smooth", 0.0, 0.8)
    S.key(26.15, together, "smooth", 0.0, 0.5).key(26.70, move(B, -0.02, 0.0), "smooth", 0.0, 0.8)
    # flat-footed bounce on the spot
    t = 26.95
    for i in range(2):
        S.key(t + 0.18, merge(B, {"pelvis": {"pos": [0.0, 0.0, 0.0]}, "leg_l": {"heel": 22}, "leg_r": {"heel": 22}}), "smooth", 0.0, 0.5)
        S.key(t + 0.40, merge(B, {"pelvis": {"pos": [0.0, 0.0, -0.07], "pitch": 4}, "chest": {"pitch": 5}}), "smooth", 0.0, 0.5)
        t += 0.44
    S.key(28.2, B).hold(29.35)
    # 5 - defense: turns the face away, closes up blind, leans back over the heels and gets lost
    flinch = merge(B, {"pelvis": {"pos": [-0.02, -0.14, -0.04], "yaw": -34, "pitch": -12, "roll": -4},
                       "chest": {"yaw": -26, "pitch": -12, "roll": -6}, "head": {"yaw": -48, "pitch": 4, "roll": -10},
                       "arm_l": {"at": {"space": "head", "pos": [0.11, 0.27, 0.00]}, "elbow": 66, "pron": 80},
                       "arm_r": {"at": {"space": "head", "pos": [-0.12, 0.19, 0.04]}, "elbow": 70, "pron": 80},
                       "leg_r": {"pos": [-0.10, -0.30, 0.0], "yaw": -34}})
    lost = merge(B, {"pelvis": {"pos": [-0.02, -0.17, -0.03], "pitch": -4, "yaw": -24}, "chest": {"pitch": 0}, "head": {"yaw": 14, "pitch": -4},
                     "leg_l": {"pos": [0.085, -0.05, 0.0]}, "leg_r": {"pos": [-0.085, -0.24, 0.0]}})
    windmill = merge(lost, {"pelvis": {"pos": [0.03, -0.27, -0.04], "pitch": -13, "roll": 6}, "chest": {"pitch": -12, "roll": 9}, "head": {"yaw": 24, "pitch": -10},
                            "arm_l": {"at": {"space": "chest", "pos": [0.44, 0.30, -0.20]}, "elbow": 66, "pron": 60},
                            "arm_r": {"at": {"space": "chest", "pos": [-0.42, 0.20, 0.10]}, "elbow": 72, "pron": 70},
                            "leg_l": {"heel": 0}, "leg_r": {"pos": [-0.11, -0.43, 0.0]}})
    crouch = merge(lost, {"pelvis": {"pos": [-0.03, -0.30, -0.17], "pitch": 17, "yaw": -30}, "chest": {"pitch": 26, "yaw": -14}, "head": {"yaw": -20, "pitch": 34},
                          "arm_l": {"at": {"space": "head", "pos": [0.14, 0.18, 0.05]}, "elbow": 60, "pron": 60},
                          "arm_r": {"at": {"space": "head", "pos": [-0.13, 0.14, 0.08]}, "elbow": 60, "pron": 60},
                          "leg_l": {"pos": [0.10, -0.12, 0.0]}, "leg_r": {"pos": [-0.11, -0.40, 0.0]}})
    S.key(a1_ := BALL["arrivals"][0] - 0.22, flinch, "smooth", 0.0, 0.3).hold(a1_ + 0.55).key(a1_ + 1.15, lost, "smooth", 0.0, 0.9)
    a2 = BALL["arrivals"][1]
    S.hold(a2 - 0.62).key(a2 - 0.14, windmill, "smooth", 0.04, 0.3).hold(a2 + 0.16).key(a2 + 0.85, lost, "smooth", 0.0, 0.9)
    a3 = BALL["arrivals"][2]
    S.hold(a3 - 0.66).key(a3 - 0.16, crouch, "smooth", 0.0, 0.2).hold(a3 + 0.45)
    S.key(a3 + 1.15, merge(lost, {"head": {"yaw": 10}}), "smooth", 0.0, 0.8)
    # 6 - back to where it started
    S.hold(36.3).key(37.1, B, "smooth", 0.0, 1.0)
    S.hold(DURATION)
    return S


def scripts(lib=None):
    lib = lib or motion.load_library()
    return {"beginner": beginner_script(lib), "pro": pro_script(lib)}


# --------------------------------------------------------------------------- props
def _ramp(t, a, b):
    u = motion._clamp((t - a) / (b - a))
    return motion.EASES["smoother"](u)


def dummy_height(t):
    """0 = standing on the floor, 1 = below the floor."""
    return 1.0 - _ramp(t, *DUMMY["rise"]) * (1.0 - _ramp(t, *DUMMY["sink"]))


def dummy_tilt(t, events):
    """(backwards, sideways) tilt in degrees: a damped spring kicked by every punch."""
    b = s = 0.0
    for e in events:
        if e["type"] == "jab" and t > e["t"]:
            x = t - e["t"]
            w = e["power"] * math.exp(-3.4 * x) * math.sin(2 * math.pi * 2.3 * x)
            b += 9.5 * w
            s += 7.0 * w * e.get("side", 0.0)
    return b, s


def ball_state(t):
    """(distance in front of the stance, height offset, visible) of the slip ball."""
    d0, d1 = BALL["drop"]; l0, l1 = BALL["lift"]
    up = 1.0 - _ramp(t, d0, d1) * (1.0 - _ramp(t, l0, l1))
    mid, amp = 0.5 * (BALL["far"] + BALL["near"]), 0.5 * (BALL["far"] - BALL["near"])
    x = mid - amp * math.cos(2 * math.pi * (t - BALL["arrivals"][0]) / BALL["period"])
    return x, 1.6 * up, d0 - 0.05 < t < l1 + 0.05
