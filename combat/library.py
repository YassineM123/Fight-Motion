"""Fight Motion Combat - the animation library, authored as key poses (see engine.py for the units).

Orthodox stance. l = left, f = towards the opponent, u = up (metres, 1.80 m athlete); angles in degrees.
yaw + = turn left, pitch + = lean to the opponent, roll + = lean left.
A leg is planted {"pos","yaw","heel","knee"} or free {"air": {"ank": ankle, "k": where the kneecap points,
"flex": + points the toes}}.  Every clip that is not a fall starts and ends on the same guard pose.
"""
import json
import os

from engine import merge, shift, turn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = json.load(open(os.path.join(ROOT, "motions", "techniques.json"), encoding="utf-8-sig"))
_T = _LIB["techniques"]


def full(p):
    base = {"pelvis": {"pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0}, "chest": {"yaw": 0, "pitch": 0, "roll": 0},
            "head": {"yaw": 0, "pitch": 0, "roll": 0}}
    arm = {"elbow": 0, "pron": 0, "shrug": 0, "protract": 0, "wrist": 0, "fist": 1.0}
    leg = {"yaw": 0, "heel": 0, "knee": 0, "toe": 0}
    for s in "lr":
        base["arm_" + s] = dict(arm); base["leg_" + s] = dict(leg)
    return merge(base, p)


# Guard after the reference sheets of the project owner (Dec 2026): upright trunk, both gloves at the chin.
G = merge(full(_LIB["guard"]), {
    "pelvis": {"pos": [0.0, 0.0, -0.062], "yaw": -32, "pitch": 1}, "chest": {"yaw": -6, "pitch": 3}, "head": {"yaw": -5, "pitch": 6},
    "arm_l": {"at": {"space": "head", "pos": [0.105, 0.255, -0.165]}, "elbow": 8, "pron": 8, "shrug": 5, "protract": 3},
    "arm_r": {"at": {"space": "head", "pos": [-0.115, 0.165, -0.165]}, "elbow": 6, "pron": 5, "shrug": 5},
    "leg_l": {"pos": [0.17, 0.25, 0.0], "yaw": -10}, "leg_r": {"pos": [-0.20, -0.25, 0.0], "yaw": -30, "heel": 17}})
RELAX = merge(G, {
    "pelvis": {"pos": [0, 0, -0.012], "yaw": -4, "pitch": 1}, "chest": {"yaw": 0, "pitch": 2}, "head": {"yaw": 0, "pitch": 3},
    "arm_l": {"at": {"space": "chest", "pos": [0.40, 0.10, -0.47]}, "elbow": 40, "pron": 22, "shrug": 0, "protract": 0, "fist": 0.45},
    "arm_r": {"at": {"space": "chest", "pos": [-0.40, 0.10, -0.47]}, "elbow": 40, "pron": 22, "shrug": 0, "protract": 0, "fist": 0.45},
    "leg_l": {"pos": [0.19, 0.12, 0], "yaw": 12, "heel": 0}, "leg_r": {"pos": [-0.19, 0.06, 0], "yaw": -14, "heel": 0}})
HANDS_UP = {"arm_l": {"at": {"space": "head", "pos": [0.12, 0.17, -0.13]}, "elbow": 6, "pron": 4, "shrug": 9},
            "arm_r": {"at": {"space": "head", "pos": [-0.13, 0.10, -0.14]}, "elbow": 4, "pron": 4, "shrug": 9}}
COVER_L = {"at": {"space": "head", "pos": [0.15, 0.10, -0.16]}, "elbow": 6, "pron": 0, "shrug": 6, "protract": 0}
COVER_R = {"at": {"space": "head", "pos": [-0.15, 0.10, -0.16]}, "elbow": 6, "pron": 0, "shrug": 6, "protract": 0}


def J(tid, i):
    return _T[tid]["keys"][i]["pose"]


# --------------------------------------------------------------------------- strikes
# phases: (seconds after the previous phase, pose, ease, hip lead); the phase marked "hit" is the impact
def strike(ph, rec, hit, limb):
    return {"ph": ph, "rec": rec, "hit": hit, "limb": limb}


def upright(key, tid):
    """The video library leans into every punch; the reference keeps the spine tall and the rear glove on the chin."""
    p = merge(key["pose"], {})
    low = tid in ("liver", "body_jab", "body_cross")
    for part, k in (("pelvis", 0.45), ("chest", 0.45)):
        if part in p and "pitch" in p[part]:
            p[part]["pitch"] = p[part]["pitch"] * (0.85 if low else k)
    if "leg_l" in key["pose"] and "pos" in key["pose"]["leg_l"]:
        p["leg_l"].pop("pos")                     # the lead foot stays planted
    if "leg_r" in p and "heel" in p["leg_r"]:
        p["leg_r"]["heel"] = min(p["leg_r"]["heel"], 50)
    return {"pose": p, "t": key["t"]}


def punch(tid, limb, load=0.10, go=0.14, rec=0.27, lead=0.055, pre=None):
    ks = [upright(k, tid) for k in _T[tid]["keys"]]
    if len(ks) == 2:                       # straight punches: a small load through the legs, no telegraph in the hands
        load_pose = pre or {"pelvis": {"pos": [0.0, 0.004, -0.074], "yaw": -29}, "chest": {"yaw": -4}}
        return strike([(load * 0.7, load_pose, "flow", 0.0), (go, ks[0]["pose"], "strike", lead),
                       (0.035, ks[1]["pose"], "flow", 0.0)], rec, 1, limb)
    return strike([(load + 0.03, ks[0]["pose"], "flow", 0.02), (go + 0.01, ks[1]["pose"], "strike", lead),
                   (0.05, ks[2]["pose"], "flow", 0.0)], rec, 1, limb)


HIP_BACK = {"at": {"space": "chest", "pos": [-0.44, -0.12, -0.36]}, "elbow": 35, "pron": 20, "shrug": 0, "protract": -8}


def round_kick(u, f, lean_roll, lean_pitch, hip_roll, sup_yaw=80, go=0.17, drop=0.0, l=0.10):
    """Rear roundhouse: pivot on the lead foot, knee leads, hip turns over, shin whips through, re-chamber, land."""
    arms_load = {"arm_l": COVER_L, "arm_r": {"at": {"space": "head", "pos": [-0.17, 0.20, -0.18]}, "elbow": 14}}
    load = dict(arms_load, pelvis={"pos": [0.05, 0.07, -0.095], "yaw": -30, "pitch": 5}, chest={"yaw": -10, "pitch": 9},
                leg_l={"yaw": 6}, leg_r={"heel": 46})
    knee_u = min(0.92, 0.50 + 0.32 * u)
    chamber = {"pelvis": {"pos": [0.10, 0.14, -0.045 + drop * 0.5], "yaw": 12, "pitch": 2 + lean_pitch * 0.4, "roll": hip_roll * 0.5},
               "chest": {"yaw": -4, "pitch": 5, "roll": lean_roll * 0.4}, "head": {"yaw": 4, "pitch": 8, "roll": 3},
               "arm_l": COVER_L, "arm_r": {"at": {"space": "chest", "pos": [-0.30, 0.24, -0.10]}, "elbow": 36, "pron": 25},
               "leg_l": {"yaw": sup_yaw * 0.62, "heel": 9},
               "leg_r": {"air": {"ank": [-0.27, 0.06, knee_u - 0.12], "k": [0.12, 1.0, 0.30], "flex": 28}}}
    hit = {"pelvis": {"pos": [0.12, 0.20, -0.03 + drop], "yaw": 78, "pitch": lean_pitch, "roll": hip_roll},
           "chest": {"yaw": 4, "pitch": 4, "roll": lean_roll}, "head": {"yaw": 26, "pitch": 8, "roll": 4 + lean_roll * 0.35},
           "arm_l": COVER_L, "arm_r": HIP_BACK, "leg_l": {"yaw": sup_yaw, "heel": 14},
           "leg_r": {"air": {"ank": [l, f, u], "k": [1.0, 0.30, 0.10], "flex": 38}}}
    thru = merge(hit, {})
    thru["pelvis"]["yaw"] += 9; thru["leg_l"]["yaw"] += 6
    thru["leg_r"]["air"] = {"ank": [l + 0.16, f - 0.03, u], "k": [1.0, 0.45, 0.1], "flex": 38}
    thru = {k: thru[k] for k in ("pelvis", "chest", "head", "arm_l", "arm_r", "leg_l", "leg_r")}
    back = {"pelvis": {"pos": [0.09, 0.12, -0.05], "yaw": 14, "pitch": 1, "roll": hip_roll * 0.35}, "chest": {"yaw": -4, "pitch": 7},
            "head": {"yaw": 2, "pitch": 8}, "arm_l": COVER_L, "arm_r": {"at": {"space": "head", "pos": [-0.20, 0.16, -0.24]}, "elbow": 20},
            "leg_l": {"yaw": sup_yaw * 0.5, "heel": 6},
            "leg_r": {"air": {"ank": [-0.20, 0.16, 0.42 + 0.10 * u], "k": [0.25, 1.0, 0.3], "flex": 16}}}
    return strike([(0.15, load, "flow", 0.0), (0.15, chamber, "flow", 0.04), (go, hit, "kick", 0.05), (0.055, thru, "flow", 0.0),
                   (0.21, back, "flow", 0.0)], 0.30, 2, "foot_r")


def lead_round_kick():
    """Switch-free lead roundhouse to the body: weight back, rear foot pivots, lead shin comes up and across."""
    load = {"pelvis": {"pos": [-0.07, -0.09, -0.09], "yaw": -42, "pitch": 3}, "chest": {"yaw": -4, "pitch": 8}, "arm_l": COVER_L, "arm_r": COVER_R,
            "leg_l": {"heel": 26}, "leg_r": {"yaw": -44, "heel": 6}}
    ch = {"pelvis": {"pos": [-0.12, -0.10, -0.045], "yaw": -48, "pitch": -2, "roll": -12}, "chest": {"yaw": 6, "pitch": 6, "roll": -8},
          "head": {"yaw": -6, "pitch": 8, "roll": -3}, "arm_r": COVER_R, "arm_l": {"at": {"space": "chest", "pos": [0.36, 0.20, -0.20]}, "elbow": 40, "pron": 25},
          "leg_r": {"yaw": -68, "heel": 8}, "leg_l": {"air": {"ank": [0.24, 0.12, 0.74], "k": [-0.45, 1.0, 0.3], "flex": 28}}}
    hit = {"pelvis": {"pos": [-0.13, -0.05, -0.03], "yaw": -80, "pitch": -6, "roll": -27}, "chest": {"yaw": 2, "pitch": 5, "roll": -9},
           "head": {"yaw": -34, "pitch": 8, "roll": -7}, "arm_r": COVER_R,
           "arm_l": {"at": {"space": "chest", "pos": [0.36, -0.04, -0.42]}, "elbow": 35, "pron": 20, "protract": -8},
           "leg_r": {"yaw": -108, "heel": 13}, "leg_l": {"air": {"ank": [-0.06, 0.74, 1.10], "k": [-1.0, 0.3, 0.1], "flex": 38}}}
    th = merge(hit, {}); th["pelvis"]["yaw"] -= 8
    th["leg_l"]["air"] = {"ank": [-0.20, 0.71, 1.10], "k": [-1.0, 0.45, 0.1], "flex": 38}
    back = merge(ch, {"pelvis": {"yaw": -58, "roll": -6}, "leg_l": {"air": {"ank": [0.18, 0.28, 0.46], "k": [-0.2, 1.0, 0.3], "flex": 14}}})
    return strike([(0.14, load, "flow", 0.0), (0.15, ch, "flow", 0.04), (0.17, hit, "kick", 0.05), (0.055, th, "flow", 0.0), (0.21, back, "flow", 0.0)],
                  0.30, 2, "foot_l")


def front_kick(s):
    """Push kick: knee up the centre line, hip drives behind the foot, toes pulled back, sole meets the target."""
    if s == "l":
        load = {"pelvis": {"pos": [-0.08, -0.10, -0.075], "yaw": -34, "pitch": 1}, "arm_l": COVER_L, "leg_l": {"heel": 28}, "leg_r": {"yaw": -44, "heel": 6}}
        ch = {"pelvis": {"pos": [-0.10, -0.12, -0.04], "yaw": -24, "pitch": -7}, "chest": {"yaw": -6, "pitch": 12}, "arm_l": COVER_L, "arm_r": COVER_R,
              "leg_r": {"yaw": -54, "heel": 5}, "leg_l": {"air": {"ank": [0.07, 0.30, 0.78], "k": [0.05, 0.5, 1.0], "flex": -10}}}
        hit = {"pelvis": {"pos": [-0.09, -0.02, -0.03], "yaw": -8, "pitch": -19}, "chest": {"yaw": -6, "pitch": 11}, "head": {"yaw": -4, "pitch": 10},
               "arm_r": COVER_R, "arm_l": {"at": {"space": "chest", "pos": [0.33, 0.12, -0.32]}, "elbow": 28, "pron": 20},
               "leg_r": {"yaw": -62, "heel": 13}, "leg_l": {"air": {"ank": [0.03, 0.80, 1.05], "k": [0.0, -0.2, 1.0], "flex": -6}}}
        land, limb = {"leg_l": {"air": {"ank": [0.12, 0.33, 0.50], "k": [0.05, 0.6, 1.0], "flex": 0}}}, "foot_l"
    else:
        load = {"pelvis": {"pos": [0.08, 0.08, -0.075], "yaw": -26, "pitch": 2}, "leg_l": {"yaw": 0}, "leg_r": {"heel": 44}}
        ch = {"pelvis": {"pos": [0.12, 0.17, -0.035], "yaw": -8, "pitch": -3}, "chest": {"yaw": 0, "pitch": 5},
              "leg_l": {"yaw": 14, "heel": 0}, "leg_r": {"air": {"ank": [-0.08, 0.50, 0.55], "k": [0.0, 0.6, 1.0], "flex": -4}}}
        hit = {"pelvis": {"pos": [0.12, 0.22, -0.03], "yaw": 10, "pitch": -9}, "chest": {"yaw": 0, "pitch": 6}, "head": {"yaw": 0, "pitch": 7},
               "leg_l": {"yaw": 26, "heel": 3}, "leg_r": {"air": {"ank": [-0.02, 1.07, 0.98], "k": [0.0, -0.1, 1.0], "flex": -10}}}
        land, limb = {"leg_r": {"air": {"ank": [-0.10, 0.44, 0.50], "k": [0.0, 0.6, 1.0], "flex": 0}}}, "foot_r"
    push = merge(hit, {}); a = push["leg_" + s]["air"]["ank"]; a[1] += 0.03; push["pelvis"]["pos"][1] += 0.03
    return strike([(0.15, load, "flow", 0.0), (0.16, ch, "flow", 0.03), (0.14, hit, "kick", 0.03), (0.07, push, "flow", 0.0),
                   (0.20, merge(ch, land), "flow", 0.0)], 0.30, 2, limb)


CLINCH = {"arm_l": {"at": {"space": "head", "pos": [0.11, 0.43, -0.13]}, "elbow": 24, "pron": 45, "shrug": 6, "protract": 8, "fist": 0.6},
          "arm_r": {"at": {"space": "head", "pos": [-0.11, 0.42, -0.13]}, "elbow": 24, "pron": 45, "shrug": 6, "protract": 8, "fist": 0.6}}
PULL = {"arm_l": {"at": {"space": "head", "pos": [0.13, 0.30, -0.33]}, "elbow": 30, "pron": 45, "fist": 0.7},
        "arm_r": {"at": {"space": "head", "pos": [-0.13, 0.29, -0.33]}, "elbow": 30, "pron": 45, "fist": 0.7}}


def knee(s):
    if s == "r":
        load = dict(CLINCH, pelvis={"pos": [0.06, 0.08, -0.085], "yaw": -26, "pitch": 7}, chest={"yaw": -4, "pitch": 8}, leg_l={"yaw": 2}, leg_r={"heel": 46})
        hit = dict(PULL, pelvis={"pos": [0.11, 0.24, -0.015], "yaw": 14, "pitch": -17}, chest={"yaw": 2, "pitch": 18}, head={"yaw": 0, "pitch": 14},
                   leg_l={"yaw": 26, "heel": 24}, leg_r={"air": {"ank": [-0.05, 0.30, 0.68], "k": [0.12, 1.0, 0.62], "flex": 38}})
        thru = merge(hit, {"pelvis": {"pos": [0.11, 0.27, -0.01], "yaw": 18, "pitch": -19}})
        thru["leg_r"]["air"]["ank"] = [-0.03, 0.34, 0.73]
        back = {"pelvis": {"pos": [0.08, 0.12, -0.05], "yaw": -10, "pitch": 0}, "leg_l": {"yaw": 14, "heel": 6}, "arm_l": COVER_L, "arm_r": COVER_R,
                "leg_r": {"air": {"ank": [-0.13, 0.02, 0.36], "k": [0, 1, 0.3], "flex": 18}}}
    else:
        load = dict(CLINCH, pelvis={"pos": [-0.07, -0.07, -0.085], "yaw": -40, "pitch": 6}, chest={"yaw": -4, "pitch": 8}, leg_l={"heel": 30}, leg_r={"yaw": -40, "heel": 8})
        hit = dict(PULL, pelvis={"pos": [-0.12, 0.02, -0.015], "yaw": -56, "pitch": -16}, chest={"yaw": 0, "pitch": 18}, head={"yaw": -6, "pitch": 14},
                   leg_r={"yaw": -58, "heel": 24}, leg_l={"air": {"ank": [0.05, 0.12, 0.68], "k": [-0.12, 1.0, 0.62], "flex": 38}})
        thru = merge(hit, {"pelvis": {"pos": [-0.12, 0.05, -0.01], "yaw": -59, "pitch": -18}})
        thru["leg_l"]["air"]["ank"] = [0.03, 0.16, 0.73]
        back = {"pelvis": {"pos": [-0.08, -0.04, -0.05], "yaw": -42, "pitch": 0}, "leg_r": {"yaw": -44, "heel": 6}, "arm_l": COVER_L, "arm_r": COVER_R,
                "leg_l": {"air": {"ank": [0.15, 0.22, 0.34], "k": [0, 1, 0.3], "flex": 10}}}
    return strike([(0.18, load, "flow", 0.0), (0.20, hit, "kick", 0.05), (0.05, thru, "flow", 0.0), (0.20, back, "flow", 0.0)], 0.27, 1, "calf_" + s)


def elbow(kind):
    if kind == "rear":
        load = {"pelvis": {"pos": [-0.01, 0.0, -0.10], "yaw": -40, "pitch": 5}, "chest": {"yaw": -9, "pitch": 9},
                "arm_r": {"at": {"space": "chest", "pos": [-0.16, 0.20, 0.03]}, "elbow": 58, "pron": 50, "shrug": 6}}
        hit = {"pelvis": {"pos": [0.05, 0.16, -0.10], "yaw": 26, "pitch": 7}, "chest": {"yaw": 30, "pitch": 8, "roll": 4}, "head": {"yaw": 6, "pitch": 11},
               "arm_r": {"at": {"space": "chest", "pos": [0.02, 0.20, 0.03]}, "elbow": 96, "pron": 80, "shrug": 12, "protract": 16},
               "arm_l": {"at": {"space": "head", "pos": [0.17, 0.15, -0.17]}, "elbow": 8, "shrug": 6},
               "leg_r": {"yaw": -2, "heel": 60, "knee": -4}}
        dy, limb = 8, "lowerarm_r"
    elif kind == "lead":
        load = {"pelvis": {"pos": [0.03, 0.05, -0.105], "yaw": -24, "pitch": 5}, "chest": {"yaw": 0, "pitch": 9},
                "arm_l": {"at": {"space": "chest", "pos": [0.16, 0.20, 0.03]}, "elbow": 58, "pron": 50, "shrug": 6}}
        hit = {"pelvis": {"pos": [0.0, 0.09, -0.09], "yaw": -62, "pitch": 6}, "chest": {"yaw": -24, "pitch": 8, "roll": -3}, "head": {"yaw": -28, "pitch": 10},
               "arm_l": {"at": {"space": "chest", "pos": [0.045, 0.21, 0.03]}, "elbow": 96, "pron": 80, "shrug": 12, "protract": 16}, "arm_r": COVER_R,
               "leg_l": {"yaw": -52, "heel": 30}, "leg_r": {"yaw": -40, "heel": 14}}
        dy, limb = -8, "lowerarm_l"
    else:
        load = {"pelvis": {"pos": [-0.02, 0.02, -0.15], "yaw": -42, "pitch": 8, "roll": -3}, "chest": {"yaw": -10, "pitch": 11, "roll": -5},
                "arm_r": {"at": {"space": "chest", "pos": [-0.15, 0.17, -0.02]}, "elbow": 8, "pron": 10}}
        hit = {"pelvis": {"pos": [0.04, 0.15, -0.04], "yaw": 10, "pitch": 0}, "chest": {"yaw": 20, "pitch": 0, "roll": 3}, "head": {"yaw": 2, "pitch": 8},
               "arm_r": {"at": {"space": "chest", "pos": [-0.17, 0.17, 0.27]}, "elbow": 22, "pron": 10, "shrug": 20, "protract": 18}, "arm_l": COVER_L,
               "leg_r": {"yaw": -10, "heel": 54}}
        dy, limb = 4, "lowerarm_r"
    a = "arm_" + limb[-1]
    sg = 1 if a == "arm_l" else -1
    ret = {"pelvis": {"pos": [0.02, 0.06, -0.085], "yaw": -20 if sg < 0 else -44}, "chest": {"yaw": 4 if sg < 0 else -12, "pitch": 6},
           a: {"at": {"space": "chest", "pos": [0.17 * sg, 0.27, 0.0]}, "elbow": 40, "pron": 40, "shrug": 6, "protract": 6}}
    thru = merge(hit, {}); thru["pelvis"]["yaw"] += dy; thru["chest"]["yaw"] += dy * 0.7
    return strike([(0.14, load, "flow", 0.0), (0.31 if kind == "rear" else 0.25, hit, "kick", 0.05), (0.05, thru, "flow", 0.0),
                   (0.15, ret, "flow", 0.0)], 0.22, 1, limb)


STRIKES = {
    "jab": punch("jab", "hand_l", go=0.13, rec=0.24, lead=0.035), "cross": punch("cross", "hand_r", go=0.15, lead=0.06),
    "lead_hook": punch("lead_hook", "hand_l"), "rear_hook": punch("rear_hook", "hand_r", go=0.19),
    "lead_uppercut": punch("lead_uppercut", "hand_l"), "rear_uppercut": punch("uppercut", "hand_r"),
    "liver": punch("liver", "hand_l", load=0.12), "body_jab": punch("body_jab", "hand_l", load=0.13, go=0.15, rec=0.28, lead=0.04),
    "body_cross": punch("body_cross", "hand_r", load=0.13, go=0.16, rec=0.30, lead=0.06),
    "low_kick": round_kick(0.50, 0.93, 6, 3, 9, sup_yaw=62, drop=-0.045), "body_kick": round_kick(1.12, 0.94, 13, -4, 25, sup_yaw=86),
    "high_kick": round_kick(1.48, 0.80, 14, -10, 38, sup_yaw=94, go=0.215), "lead_body_kick": lead_round_kick(),
    "teep": front_kick("l"), "rear_front_kick": front_kick("r"),
    "rear_knee": knee("r"), "lead_knee": knee("l"),
    "rear_elbow": elbow("rear"), "lead_elbow": elbow("lead"), "up_elbow": elbow("up"),
}


def play(*names, lead_in=0.0, tail=0.12, flow=0.05, speed=1.0):
    """Chains strikes: the recovery of one is the wind-up of the next."""
    keys, t, ev = [{"t": 0.0, "pose": G}], lead_in, []
    if lead_in:
        keys.append({"t": t, "pose": G})
    for i, n in enumerate(names):
        S = STRIKES[n]
        for j, (dt, p, ease, lead) in enumerate(S["ph"]):
            if i and j == 0:
                dt = dt + flow                       # transition straight from the previous follow-through
            t += dt / speed
            keys.append({"t": t, "pose": merge(G, p), "ease": ease, "lead": lead})
            if j == S["hit"]:
                ev.append({"t": round(t, 3), "strike": n, "limb": S["limb"]})
    t += STRIKES[names[-1]]["rec"] / speed
    settle = merge(G, {"pelvis": {"pos": [0.0, 0.004, -0.072], "pitch": 1.5}})
    keys.append({"t": t, "pose": settle})
    keys.append({"t": t + tail + 0.06, "pose": G})
    return keys, ev


def seq(*items, start=None):
    """(dt, pose[, ease[, lead]]) -> absolute keys"""
    keys, t = [{"t": 0.0, "pose": start or G}], 0.0
    for it in items:
        t += it[0]
        keys.append({"t": t, "pose": it[1], "ease": it[2] if len(it) > 2 else "flow", "lead": it[3] if len(it) > 3 else 0.0})
    return keys


ACTIONS = []


def add(name, cat, keys, events=(), note="", **opts):
    ACTIONS.append({"name": name, "cat": cat, "keys": keys, "events": list(events), "note": note, "opts": opts})


def m(over, base=None):
    return merge(base or G, over)


# =========================================================================== idle + guard
add("Idle_Relaxed", "Idle", seq((4.0, RELAX), start=RELAX), loop=True, breath=0.25, sway=0.7, note="standing, slow breathing, loop")


def bounce_keys(n, T, amp, sw):
    out = [{"t": 0.0, "pose": G}]
    for i in range(n):
        side = 1 if i % 2 == 0 else -1
        out.append({"t": T * (i + 0.5), "pose": m({"pelvis": {"pos": [sw * side, 0.010 * side, G["pelvis"]["pos"][2] - amp], "yaw": -36 + 1.5 * side}, "leg_r": {"heel": 19}})})
        out.append({"t": T * (i + 1.0), "pose": G})
    return out


add("Idle_Fight", "Idle", bounce_keys(4, 0.9, 0.012, 0.016), loop=True, breath=0.55, sway=1.0, note="fighting idle: breathing, small weight shifts, loop")
add("Idle_Fight_Bounce", "Idle", bounce_keys(8, 0.44, 0.026, 0.012), loop=True, breath=0.85, sway=0.8, note="light rhythm on the balls of the feet, loop")
LONG = m({"arm_l": {"at": {"space": "head", "pos": [0.10, 0.60, -0.17]}, "elbow": 24, "pron": 60, "protract": 12, "fist": 0.35}, "arm_r": COVER_R})
LOW = m({"arm_l": {"at": {"space": "chest", "pos": [0.25, 0.32, -0.36]}, "elbow": 18, "pron": 30}, "arm_r": COVER_R, "pelvis": {"yaw": -46}, "head": {"yaw": -10}})
HIGH = m(HANDS_UP)
add("Guard_ToHigh", "Guard", seq((0.28, HIGH), (0.5, HIGH), (0.30, G)), note="guard > high guard > guard")
add("Guard_ToLong", "Guard", seq((0.30, LONG), (0.5, LONG), (0.30, G)), note="guard > long guard (frame) > guard")
add("Guard_ToLow", "Guard", seq((0.32, LOW), (0.5, LOW), (0.30, G)), note="guard > low lead hand > guard")

# =========================================================================== boxing
for nm, ids in (("Jab", ["jab"]), ("Cross", ["cross"]), ("Hook_Lead", ["lead_hook"]), ("Hook_Rear", ["rear_hook"]),
                ("Uppercut_Lead", ["lead_uppercut"]), ("Uppercut_Rear", ["rear_uppercut"]), ("Hook_Liver", ["liver"]),
                ("Jab_Body", ["body_jab"]), ("Cross_Body", ["body_cross"]),
                ("Combo_Jab_Cross", ["jab", "cross"]), ("Combo_Jab_Cross_Hook", ["jab", "cross", "lead_hook"]),
                ("Combo_Jab_RearUppercut_Hook", ["jab", "rear_uppercut", "lead_hook"]),
                ("Combo_Cross_Liver_Cross", ["cross", "liver", "cross"])):
    k, e = play(*ids)
    add("Boxing_" + nm, "Boxing", k, e)

# =========================================================================== kickboxing
for nm, ids in (("LowKick_Rear", ["low_kick"]), ("Roundhouse_Rear", ["body_kick"]), ("Roundhouse_Lead", ["lead_body_kick"]),
                ("HighKick_Rear", ["high_kick"]), ("FrontKick_Lead", ["teep"]), ("FrontKick_Rear", ["rear_front_kick"]),
                ("Combo_Jab_Cross_LowKick", ["jab", "cross", "low_kick"])):
    k, e = play(*ids)
    add("Kick_" + nm, "Kickboxing", k, e)

# =========================================================================== MMA
for nm, ids in (("Knee_Rear", ["rear_knee"]), ("Knee_Lead", ["lead_knee"]), ("Elbow_Rear", ["rear_elbow"]), ("Elbow_Lead", ["lead_elbow"]),
                ("Elbow_Up", ["up_elbow"])):
    k, e = play(*ids)
    add("MMA_" + nm, "MMA", k, e)

OPEN = {"fist": 0.3}
lvl = m({"pelvis": {"pos": [0.02, 0.05, -0.34], "yaw": -26, "pitch": 26}, "chest": {"yaw": -4, "pitch": 12}, "head": {"yaw": -4, "pitch": 6},
         "arm_l": {"at": {"space": "chest", "pos": [0.17, 0.34, -0.22]}, "elbow": 14, "pron": 20, "fist": 0.4},
         "arm_r": {"at": {"space": "chest", "pos": [-0.17, 0.32, -0.22]}, "elbow": 14, "pron": 20, "fist": 0.4}, "leg_r": {"heel": 44}})
shot = m({"pelvis": {"pos": [0.0, 0.42, -0.50], "yaw": -10, "pitch": 24}, "chest": {"yaw": 0, "pitch": 10}, "head": {"yaw": 0, "pitch": 2},
          "arm_l": {"at": {"space": "chest", "pos": [0.24, 0.52, -0.20]}, "elbow": 26, "pron": 10, "protract": 14, "fist": 0.25},
          "arm_r": {"at": {"space": "chest", "pos": [-0.24, 0.52, -0.20]}, "elbow": 26, "pron": 10, "protract": 14, "fist": 0.25},
          "leg_l": {"pos": [0.17, 0.72, 0], "yaw": 0}, "leg_r": {"pos": [-0.16, -0.10, 0], "yaw": -8, "heel": 72}})
lock = {"arm_l": {"at": {"space": "chest", "pos": [0.09, 0.42, -0.24]}, "elbow": 34, "pron": 0, "protract": 10, "fist": 0.7},
        "arm_r": {"at": {"space": "chest", "pos": [-0.09, 0.40, -0.24]}, "elbow": 34, "pron": 0, "protract": 10, "fist": 0.7}}
drive1 = m(dict(lock, pelvis={"pos": [0.0, 0.72, -0.40], "yaw": 6, "pitch": 26}, chest={"yaw": 4, "pitch": 6}, head={"yaw": 6, "pitch": -4},
                leg_l={"pos": [0.17, 0.72, 0], "yaw": 0, "heel": 12}, leg_r={"pos": [-0.19, 0.98, 0], "yaw": -4, "heel": 0}))
drive2 = m(dict(lock, pelvis={"pos": [0.02, 1.06, -0.24], "yaw": 14, "pitch": 20}, chest={"yaw": 6, "pitch": 6}, head={"yaw": 12, "pitch": 0},
                leg_l={"pos": [0.19, 1.24, 0], "yaw": 14, "heel": 4}, leg_r={"pos": [-0.19, 0.98, 0], "yaw": -4, "heel": 34}))
fin = m(dict(lock, pelvis={"pos": [0.0, 1.30, -0.44], "yaw": 10, "pitch": 34}, chest={"yaw": 4, "pitch": 14}, head={"yaw": 6, "pitch": 16},
             leg_l={"pos": [0.21, 1.24, 0], "yaw": 14, "heel": 26}, leg_r={"pos": [-0.21, 1.44, 0], "yaw": -8, "heel": 0}))
rise = shift(m({"pelvis": {"pos": [0, -0.04, -0.13], "yaw": -22, "pitch": 8}, "leg_l": {"pos": [0.20, 0.25, 0], "yaw": 0}}), 0, 1.20)
G12 = shift(G, 0, 1.20)
add("MMA_Takedown_DoubleLeg", "MMA", seq((0.22, lvl, "flow", 0.03), (0.26, shot, "flow", 0.03), (0.30, drive1, "flow", 0.02), (0.26, drive2), (0.24, fin), (0.18, fin),
                                          (0.38, rise), (0.30, G12), (0.1, G12)),
    [{"t": 0.48, "strike": "penetration", "limb": "pelvis"}, {"t": 1.28, "strike": "finish", "limb": "pelvis"}], balance=False,
    note="level change, penetration step, rear foot up, drive and finish; travels 1.2 m")
s1 = m(dict(lock, pelvis={"pos": [0.10, 0.34, -0.40], "yaw": -8, "pitch": 26}, chest={"yaw": 6, "pitch": 10}, head={"yaw": 0, "pitch": 0},
            leg_l={"pos": [0.24, 0.62, 0], "yaw": 4}, leg_r={"heel": 60, "yaw": -12}))
s2 = m(dict(lock, pelvis={"pos": [0.14, 0.44, -0.17], "yaw": 2, "pitch": 14}, chest={"yaw": 6, "pitch": 8}, head={"yaw": 4, "pitch": 4},
            leg_l={"pos": [0.24, 0.62, 0], "yaw": 4}, leg_r={"pos": [-0.14, 0.22, 0], "yaw": -20, "heel": 10}))
s3 = m(dict(lock, pelvis={"pos": [0.02, 0.32, -0.30], "yaw": 42, "pitch": 20}, chest={"yaw": 16, "pitch": 16}, head={"yaw": 30, "pitch": 10},
            leg_l={"pos": [0.24, 0.62, 0], "yaw": 38}, leg_r={"pos": [-0.02, 0.06, 0], "yaw": 26, "heel": 16}))
Gs = shift(turn(G, 34), 0.10, 0.36)
add("MMA_Takedown_SingleLeg", "MMA", seq((0.20, lvl, "flow", 0.03), (0.24, s1, "flow", 0.03), (0.34, s2), (0.34, s3), (0.16, s3), (0.42, Gs), (0.1, Gs)),
    [{"t": 0.44, "strike": "catch", "limb": "hand_l"}, {"t": 1.12, "strike": "run the pipe", "limb": "pelvis"}], balance=False,
    note="catch the lead leg, stand, turn the corner")
spr1 = m({"pelvis": {"pos": [0, -0.16, -0.36], "yaw": -20, "pitch": 40}, "chest": {"yaw": 0, "pitch": 14}, "head": {"yaw": 0, "pitch": 20},
          "arm_l": {"at": {"space": "world", "pos": [0.24, 0.46, 0.42]}, "elbow": 24, "pron": 70, "fist": 0.2, "wrist": -20},
          "arm_r": {"at": {"space": "world", "pos": [-0.24, 0.44, 0.42]}, "elbow": 24, "pron": 70, "fist": 0.2, "wrist": -20},
          "leg_l": {"pos": [0.26, -0.30, 0], "yaw": 6, "heel": 50}, "leg_r": {"pos": [-0.26, -0.72, 0], "yaw": -8, "heel": 58}})
spr2 = m({"pelvis": {"pos": [0, -0.40, -0.70], "yaw": 0, "pitch": 72}, "chest": {"yaw": 0, "pitch": -24}, "head": {"yaw": 0, "pitch": 22},
          "arm_l": {"at": {"space": "world", "pos": [0.27, 0.22, 0.10]}, "elbow": 36, "pron": 88, "fist": 0.0, "wrist": -58},
          "arm_r": {"at": {"space": "world", "pos": [-0.27, 0.22, 0.10]}, "elbow": 36, "pron": 88, "fist": 0.0, "wrist": -58},
          "leg_l": {"pos": [0.25, -1.24, 0], "yaw": 6, "heel": 62, "knee": -14}, "leg_r": {"pos": [-0.25, -1.245, 0], "yaw": -6, "heel": 62, "knee": -14}})
spr3 = m({"pelvis": {"pos": [0, -0.12, -0.35], "yaw": -18, "pitch": 30}, "chest": {"yaw": 0, "pitch": 10}, "head": {"yaw": -4, "pitch": 12},
          "arm_l": {"at": {"space": "world", "pos": [0.25, 0.24, 0.14]}, "elbow": 30, "pron": 88, "fist": 0.0, "wrist": -40},
          "arm_r": {"at": {"space": "world", "pos": [-0.25, 0.22, 0.14]}, "elbow": 30, "pron": 88, "fist": 0.0, "wrist": -40},
          "leg_l": {"pos": [0.17, 0.25, 0], "yaw": -10, "heel": 14}, "leg_r": {"pos": [-0.22, -0.50, 0], "yaw": -14, "heel": 52}})
add("MMA_Sprawl", "MMA", seq((0.18, spr1, "flow", 0.03), (0.22, spr2), (0.30, spr2), (0.42, spr3), (0.36, G), (0.1, G)),
    [{"t": 0.40, "strike": "hips down", "limb": "pelvis"}], ground=True, note="takedown defence: hips back and down, back to the feet")

# =========================================================================== defence
slip_l = m({"pelvis": {"pos": [0.035, 0.03, -0.115], "yaw": -26, "pitch": -4, "roll": 7}, "chest": {"yaw": -3, "pitch": -3, "roll": 13}, "head": {"yaw": -4, "pitch": 5, "roll": 9},
            "leg_r": {"heel": 26}})
slip_r = m({"pelvis": {"pos": [-0.035, 0.0, -0.115], "yaw": -42, "pitch": -4, "roll": -7}, "chest": {"yaw": -10, "pitch": -3, "roll": -13}, "head": {"yaw": -7, "pitch": 5, "roll": -9},
            "leg_r": {"heel": 12}})
slip_l0, slip_r0 = (m({"pelvis": {"pos": [d, 0.0, -0.095]}}) for d in (-0.015, 0.015))
add("Defense_Slip_Left", "Defense", seq((0.12, slip_l0), (0.20, slip_l, "flow", 0.03), (0.08, slip_l), (0.30, m({"pelvis": {"pos": [0, 0, -0.075]}})), (0.18, G)))
add("Defense_Slip_Right", "Defense", seq((0.12, slip_r0), (0.20, slip_r, "flow", 0.03), (0.08, slip_r), (0.30, m({"pelvis": {"pos": [0, 0, -0.075]}})), (0.18, G)))
duck = m(dict(J("duck", 0), **HANDS_UP))
add("Defense_Duck", "Defense", seq((0.24, duck, "flow", 0.02), (0.08, duck), (0.30, G), (0.12, G)))
wv = lambda l, u, roll, yaw: m(dict(HANDS_UP, pelvis={"pos": [l, -0.02, u], "yaw": yaw, "pitch": 9, "roll": roll * .5}, chest={"yaw": -6, "pitch": 11, "roll": roll},
                                    head={"yaw": -6, "pitch": 5, "roll": roll * .4}, leg_r={"heel": 34}))
add("Defense_BobAndWeave", "Defense", seq((0.18, wv(-0.01, -0.17, -8, -44)), (0.16, wv(-0.01, -0.33, 0, -38)), (0.17, wv(0.06, -0.19, 10, -26)), (0.28, G), (0.12, G)),
    note="roll under a hook, right to left")
pull = m(dict(HANDS_UP, pelvis={"pos": [-0.05, -0.13, -0.085], "yaw": -40, "pitch": -5}, chest={"yaw": -8, "pitch": -2}, head={"yaw": -6, "pitch": 4}, leg_l={"heel": 0}, leg_r={"heel": 6}))
add("Defense_PullBack", "Defense", seq((0.20, pull, "flow", 0.02), (0.08, pull), (0.27, G), (0.12, G)))
bl = m({"pelvis": {"pos": [0.02, -0.02, -0.10], "yaw": -26, "roll": -2}, "chest": {"yaw": 6, "pitch": 10, "roll": -4}, "head": {"yaw": -12, "pitch": 14, "roll": -3},
        "arm_l": {"at": {"space": "head", "pos": [0.175, 0.05, -0.03]}, "elbow": 34, "pron": -10, "shrug": 16, "protract": 8}, "arm_r": COVER_R})
br = m({"pelvis": {"pos": [-0.02, -0.02, -0.10], "yaw": -28, "roll": 2}, "chest": {"yaw": -2, "pitch": 10, "roll": 4}, "head": {"yaw": -2, "pitch": 14, "roll": 3},
        "arm_r": {"at": {"space": "head", "pos": [-0.165, 0.03, -0.02]}, "elbow": 16, "pron": -10, "shrug": 16, "protract": 8}, "arm_l": COVER_L})


def absorb(p, dl, roll):
    q = merge(p, {}); q["pelvis"]["pos"][0] += dl; q["chest"]["roll"] += roll; q["head"]["roll"] += roll * 0.6
    return q


add("Defense_Block_High_Left", "Defense", seq((0.17, bl), (0.05, absorb(bl, -0.03, -5)), (0.13, bl), (0.26, G), (0.12, G)), [{"t": 0.19, "strike": "blocked", "limb": "lowerarm_l"}])
add("Defense_Block_High_Right", "Defense", seq((0.17, br), (0.05, absorb(br, 0.03, 5)), (0.13, br), (0.26, G), (0.12, G)), [{"t": 0.19, "strike": "blocked", "limb": "lowerarm_r"}])
bb = m(dict(HANDS_UP, pelvis={"pos": [0.03, 0.0, -0.13], "yaw": -32, "pitch": 8, "roll": 4}, chest={"yaw": -4, "pitch": 18, "roll": 10}, head={"yaw": -4, "pitch": 12, "roll": 3}))
bb["arm_l"]["at"] = {"space": "chest", "pos": [0.16, 0.25, -0.02]}
add("Defense_Block_Body", "Defense", seq((0.17, bb), (0.05, absorb(bb, -0.02, 3)), (0.13, bb), (0.28, G), (0.12, G)), [{"t": 0.19, "strike": "blocked", "limb": "lowerarm_l"}])
par = m({"pelvis": {"yaw": -33}, "chest": {"yaw": -2, "pitch": 9}, "arm_r": {"at": {"space": "head", "pos": [0.03, 0.27, -0.13]}, "elbow": 14, "pron": 45, "fist": 0.45, "protract": 10}, "arm_l": COVER_L})
add("Defense_Parry", "Defense", seq((0.13, par), (0.06, m({"arm_r": {"at": {"space": "head", "pos": [0.07, 0.24, -0.18]}}}, par)), (0.22, G), (0.12, G)), [{"t": 0.15, "strike": "parry", "limb": "hand_r"}])
chk0 = m(dict(HANDS_UP, pelvis={"pos": [-0.08, -0.10, -0.06], "yaw": -34, "pitch": 3}, leg_l={"heel": 22}, leg_r={"yaw": -36, "heel": 4}))
chk = m(dict(HANDS_UP, pelvis={"pos": [-0.12, -0.13, -0.035], "yaw": -22, "pitch": 0, "roll": -2}, chest={"yaw": -8, "pitch": 11}, leg_r={"yaw": -44, "heel": 3},
             leg_l={"air": {"ank": [0.24, 0.27, 0.50], "k": [0.55, 0.9, 0.45], "flex": -8}}))
add("Defense_Check_LowKick", "Defense", seq((0.13, chk0), (0.17, chk), (0.10, chk), (0.26, G), (0.12, G)), [{"t": 0.32, "strike": "check", "limb": "calf_l"}])

# =========================================================================== footwork


def step(dl, df, first, T=0.17):
    """Push step: the foot nearest the direction moves first, the stance width never closes."""
    e = shift(G, dl, df)
    o = "r" if first == "l" else "l"
    mid = merge(G, {}); mid["leg_" + first] = merge(e["leg_" + first], {})
    mid["pelvis"]["pos"] = [dl * 0.42, df * 0.42, G["pelvis"]["pos"][2] - 0.022]
    mid["leg_" + o]["heel"] = max(mid["leg_" + o]["heel"], 32)
    low = merge(e, {"pelvis": {"pos": [dl * 0.98, df * 0.98, G["pelvis"]["pos"][2] - 0.018]}})
    return seq((T, mid), (T * 1.05, low), (0.16, e), (0.08, e))


add("Footwork_Step_Forward", "Footwork", step(0, 0.30, "l"), balance=False)
add("Footwork_Step_Back", "Footwork", step(0, -0.30, "r"), balance=False)
add("Footwork_Step_Left", "Footwork", step(0.28, 0, "l"), balance=False)
add("Footwork_Step_Right", "Footwork", step(-0.28, 0, "r"), balance=False)


def pivot(deg):
    e = turn(G, deg)
    e = shift(e, G["leg_l"]["pos"][0] - e["leg_l"]["pos"][0], G["leg_l"]["pos"][1] - e["leg_l"]["pos"][1])
    h = turn(G, deg * 0.5)
    h = shift(h, G["leg_l"]["pos"][0] - h["leg_l"]["pos"][0], G["leg_l"]["pos"][1] - h["leg_l"]["pos"][1])
    h["pelvis"]["pos"][2] -= 0.02; h["leg_r"] = merge(e["leg_r"], {}); h["leg_l"]["heel"] = 10
    for i in (0, 1):                      # weight stays over the lead foot while the rear leg swings round
        h["pelvis"]["pos"][i] += 0.35 * (G["leg_l"]["pos"][i] - h["pelvis"]["pos"][i])
    low = merge(e, {}); low["pelvis"]["pos"][2] -= 0.016
    return seq((0.08, m({"pelvis": {"pos": [0.03, 0.06, -0.09]}})), (0.24, h), (0.14, low), (0.16, e), (0.08, e))


add("Footwork_Pivot_Left", "Footwork", pivot(55), balance=False, note="pivot on the lead foot, 55 degrees")
add("Footwork_Pivot_Right", "Footwork", pivot(-50), balance=False, note="pivot on the lead foot, 50 degrees")
lv = shift(m({"pelvis": {"pos": [0.02, 0, -0.12], "yaw": -38, "roll": 3}, "chest": {"roll": 4}}), 0.30, -0.10)
add("Footwork_LSteps", "Footwork", seq(*[(k["t"] - p["t"], k["pose"]) for p, k in zip(step(0, -0.26, "r"), step(0, -0.26, "r")[1:])][:2]
                                       + [(0.18, merge(shift(G, 0, -0.26), {"leg_l": shift(G, 0.28, -0.26)["leg_l"], "pelvis": {"pos": [0.12, -0.26, -0.10]}})),
                                          (0.18, shift(m({"pelvis": {"pos": [0, 0, -0.092]}}), 0.28, -0.26)), (0.16, shift(G, 0.28, -0.26)), (0.08, shift(G, 0.28, -0.26))]),
    balance=False, note="back, then out to the side")

# =========================================================================== reactions
hf = m({"pelvis": {"pos": [0, -0.05, -0.085], "pitch": -1}, "chest": {"yaw": -10, "pitch": -1}, "head": {"yaw": -8, "pitch": -24, "roll": 2}, "leg_l": {"heel": 0},
        "arm_l": {"at": {"space": "chest", "pos": [0.17, 0.34, -0.02]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.18, 0.26, -0.03]}}})
hf2 = m({"pelvis": {"pos": [0, -0.11, -0.10], "pitch": -2}, "chest": {"pitch": 6}, "head": {"pitch": -4}, "arm_l": {"at": {"space": "chest", "pos": [0.18, 0.33, -0.06]}}, "leg_r": {"heel": 12}})
add("React_Head_Straight", "Reactions", seq((0.07, hf, "flow"), (0.14, hf2), (0.30, m({"pelvis": {"pos": [0, -0.02, -0.095]}, "head": {"pitch": 11}})), (0.22, G)), [{"t": 0.02, "strike": "impact", "limb": "head"}])


def head_side(s):
    a = m({"pelvis": {"pos": [0.03 * s, -0.03, -0.09], "yaw": -36 + 6 * s, "roll": 2 * s}, "chest": {"yaw": -8 + 9 * s, "pitch": 6, "roll": 7 * s},
           "head": {"yaw": -6 + 36 * s, "pitch": 4, "roll": 20 * s}, "arm_l": {"at": {"space": "chest", "pos": [0.19, 0.33, -0.06]}}, "arm_r": {"at": {"space": "chest", "pos": [-0.19, 0.25, -0.06]}}})
    b = m({"pelvis": {"pos": [0.06 * s, -0.05, -0.115], "yaw": -36 + 9 * s, "roll": 3 * s}, "chest": {"yaw": -8 + 8 * s, "pitch": 13, "roll": 9 * s},
           "head": {"yaw": -6 + 14 * s, "pitch": 14, "roll": 9 * s}, "arm_l": {"at": {"space": "chest", "pos": [0.18, 0.32, -0.08]}}})
    return seq((0.07, a), (0.16, b), (0.32, m({"pelvis": {"pos": [0, 0, -0.095]}, "head": {"pitch": 12}})), (0.22, G))


add("React_Head_Hook_FromRight", "Reactions", head_side(1), [{"t": 0.02, "strike": "impact", "limb": "head"}], note="head turned to the athlete's left")
add("React_Head_Hook_FromLeft", "Reactions", head_side(-1), [{"t": 0.02, "strike": "impact", "limb": "head"}], note="head turned to the athlete's right")
bd = m({"pelvis": {"pos": [0, -0.12, -0.13], "pitch": 12}, "chest": {"pitch": 28}, "head": {"pitch": 26},
        "arm_l": {"at": {"space": "chest", "pos": [0.14, 0.27, -0.12]}, "elbow": 4}, "arm_r": {"at": {"space": "chest", "pos": [-0.13, 0.24, -0.14]}, "elbow": 2}, "leg_l": {"heel": 0}, "leg_r": {"heel": 16}})
add("React_Body", "Reactions", seq((0.10, bd), (0.18, m({"pelvis": {"pos": [0, -0.13, -0.15]}, "chest": {"pitch": 24}}, bd)), (0.40, m({"pelvis": {"pos": [0, -0.03, -0.10], "pitch": 6}, "chest": {"pitch": 13}})), (0.24, G)),
    [{"t": 0.03, "strike": "impact", "limb": "spine_02"}])
lk = m({"pelvis": {"pos": [-0.03, -0.03, -0.15], "yaw": -44, "pitch": 9, "roll": -5}, "chest": {"pitch": 14, "roll": 7}, "head": {"pitch": 14}, "leg_l": {"knee": -26, "heel": 16, "yaw": -26}})
add("React_LegKick", "Reactions", seq((0.09, lk), (0.16, m({"pelvis": {"pos": [-0.06, -0.07, -0.13]}}, lk)), (0.36, m({"pelvis": {"pos": [-0.02, -0.02, -0.09]}})), (0.22, G)), [{"t": 0.03, "strike": "impact", "limb": "calf_l"}])
Gb = shift(G, 0, -0.62)
st1 = m({"pelvis": {"pos": [0, -0.24, -0.11], "pitch": -7}, "chest": {"pitch": 2, "roll": 3}, "head": {"pitch": -16, "roll": 4},
         "arm_l": {"at": {"space": "chest", "pos": [0.30, 0.36, -0.14]}, "elbow": 32}, "arm_r": {"at": {"space": "chest", "pos": [-0.32, 0.24, -0.18]}, "elbow": 36},
         "leg_l": {"heel": -8}, "leg_r": {"pos": [-0.23, -0.72, 0], "heel": 8}})
st2 = m({"pelvis": {"pos": [0.02, -0.56, -0.13], "pitch": 1, "roll": 3}, "chest": {"pitch": 13, "roll": -4}, "head": {"pitch": 8, "roll": -3},
         "arm_l": {"at": {"space": "chest", "pos": [0.27, 0.32, -0.22]}, "elbow": 28}, "arm_r": {"at": {"space": "chest", "pos": [-0.28, 0.26, -0.16]}, "elbow": 28},
         "leg_l": {"pos": [0.20, -0.34, 0], "yaw": -8}, "leg_r": {"pos": [-0.23, -0.72, 0], "heel": 10}})
st3 = shift(m({"pelvis": {"pos": [0, 0, -0.105], "pitch": 6}}), 0, -0.62)
st3["leg_r"]["pos"][:2] = [-0.23, -0.72]
add("React_Stagger_Back", "Reactions", seq((0.20, st1), (0.26, st2), (0.34, st3), (0.26, Gb), (0.10, Gb)), [{"t": 0.02, "strike": "impact", "limb": "head"}], balance=False, note="two steps back, regains the guard")

# =========================================================================== falls + recovery
SIT = m({"pelvis": {"pos": [0.0, -0.62, -0.80], "yaw": -12, "pitch": -34}, "chest": {"yaw": 0, "pitch": 18}, "head": {"yaw": -4, "pitch": 20},
         "arm_l": {"at": {"space": "chest", "pos": [0.30, 0.34, -0.10]}, "elbow": 34, "fist": 0.5}, "arm_r": {"at": {"space": "world", "pos": [-0.42, -0.86, 0.10]}, "elbow": 14, "pron": 80, "wrist": -50, "fist": 0.0},
         "leg_l": {"pos": [0.20, 0.02, 0], "yaw": 0, "heel": 0}, "leg_r": {"pos": [-0.22, -0.10, 0], "yaw": -8, "heel": 0}})
BACK = m({"pelvis": {"pos": [0.0, -0.66, -0.86], "yaw": -4, "pitch": -84}, "chest": {"yaw": 0, "pitch": 4}, "head": {"yaw": 0, "pitch": -70},
          "arm_l": {"at": {"space": "chest", "pos": [0.46, 0.05, -0.24]}, "elbow": 40, "pron": 20, "fist": 0.45}, "arm_r": {"at": {"space": "chest", "pos": [-0.48, 0.05, -0.18]}, "elbow": 40, "pron": 20, "fist": 0.45},
          "leg_l": {"pos": [0.22, -0.06, 0], "yaw": 6, "heel": 0}, "leg_r": {"pos": [-0.24, -0.14, 0], "yaw": -12, "heel": 0, "knee": 14}})
kd1 = m({"pelvis": {"pos": [0, -0.20, -0.14], "pitch": -12}, "chest": {"pitch": -2, "roll": 3}, "head": {"pitch": -30, "roll": 4},
         "arm_l": {"at": {"space": "chest", "pos": [0.36, 0.36, -0.10]}, "elbow": 36, "fist": 0.6}, "arm_r": {"at": {"space": "chest", "pos": [-0.38, 0.22, -0.14]}, "elbow": 38, "fist": 0.6},
         "leg_l": {"heel": -6}, "leg_r": {"heel": 4, "pos": [-0.21, -0.30, 0]}})
kd2 = m({"pelvis": {"pos": [0, -0.50, -0.48], "yaw": -20, "pitch": -26}, "chest": {"pitch": 10, "roll": 2}, "head": {"pitch": 4},
         "arm_l": {"at": {"space": "chest", "pos": [0.38, 0.32, -0.12]}, "elbow": 36, "fist": 0.4}, "arm_r": {"at": {"space": "chest", "pos": [-0.42, -0.04, -0.34]}, "elbow": 36, "fist": 0.2},
         "leg_l": {"pos": [0.17, 0.16, 0], "heel": 0}, "leg_r": {"pos": [-0.21, -0.20, 0], "heel": 6}})
add("Fall_Knockdown_Back", "Falls", seq((0.12, kd1), (0.32, kd2), (0.20, SIT), (0.26, m({"head": {"pitch": -58}}, BACK)), (0.16, m({"head": {"pitch": -76}}, BACK)), (0.5, BACK), start=G),
    [{"t": 0.02, "strike": "impact", "limb": "head"}, {"t": 0.64, "strike": "floor", "limb": "pelvis"}], ground=True, balance=False, note="sits through the fall, chin tucked, ends on the back")
TRI = m({"pelvis": {"pos": [-0.04, -0.52, -0.46], "yaw": -34, "pitch": 6, "roll": -22}, "chest": {"yaw": -4, "pitch": 14, "roll": -8}, "head": {"yaw": -6, "pitch": 6},
         "arm_l": {"at": {"space": "head", "pos": [0.12, 0.30, -0.10]}, "elbow": 18}, "arm_r": {"at": {"space": "world", "pos": [-0.50, -0.72, 0.10]}, "elbow": 10, "pron": 80, "wrist": -50, "fist": 0.0},
         "leg_l": {"pos": [0.17, 0.02, 0], "yaw": -6, "heel": 0}, "leg_r": {"air": {"ank": [-0.14, -0.38, 0.17], "k": [-0.35, 0.9, 0.5], "flex": 10}}})
Gt = shift(G, 0, -0.30)
tri2 = shift(m({"pelvis": {"pos": [0.0, 0.0, -0.30], "yaw": -36, "pitch": 18}, "chest": {"pitch": 12}, "head": {"pitch": 4}, "leg_l": {"heel": 4}, "leg_r": {"heel": 40, "pos": [-0.21, -0.34, 0]}, "arm_l": COVER_L}), 0, -0.30)
tri2["leg_l"]["pos"][:2] = [0.17, 0.02]
sit2 = m({"pelvis": {"pos": [-0.02, -0.62, -0.78], "yaw": -26, "pitch": -26, "roll": -10}, "arm_l": {"at": {"space": "chest", "pos": [0.16, 0.42, 0.02]}, "elbow": 20, "fist": 0.8}, "leg_r": {"pos": [-0.24, -0.14, 0]}}, SIT)
add("Recover_TechnicalStandUp", "Recovery", seq((0.12, BACK), (0.46, sit2), (0.12, sit2), (0.38, TRI), (0.36, tri2), (0.34, Gt), (0.1, Gt), start=BACK), ground=True, balance=False,
    note="post the hand, lift the hips, leg back under, stand in guard")
KNEEL = m({"pelvis": {"pos": [0, -0.02, -0.52], "yaw": -8, "pitch": 6}, "chest": {"yaw": 0, "pitch": 14}, "head": {"yaw": 0, "pitch": 26},
           "arm_l": {"at": {"space": "chest", "pos": [0.32, 0.16, -0.40]}, "elbow": 26, "fist": 0.4}, "arm_r": {"at": {"space": "chest", "pos": [-0.32, 0.16, -0.40]}, "elbow": 26, "fist": 0.4},
           "leg_l": {"pos": [0.16, -0.40, 0], "yaw": 4, "heel": 72}, "leg_r": {"pos": [-0.18, -0.42, 0], "yaw": -4, "heel": 72}})
FOURS = m({"pelvis": {"pos": [0, 0.02, -0.52], "yaw": 0, "pitch": 62}, "chest": {"yaw": 0, "pitch": 8}, "head": {"yaw": 0, "pitch": 52},
           "arm_l": {"at": {"space": "world", "pos": [0.26, 0.68, 0.075]}, "elbow": 24, "pron": 88, "wrist": -62, "fist": 0.0}, "arm_r": {"at": {"space": "world", "pos": [-0.26, 0.67, 0.075]}, "elbow": 24, "pron": 88, "wrist": -62, "fist": 0.0},
           "leg_l": {"pos": [0.16, -0.40, 0], "yaw": 4, "heel": 74}, "leg_r": {"pos": [-0.18, -0.42, 0], "yaw": -4, "heel": 74}})
PRONE = m({"pelvis": {"pos": [0, 0.45, -0.826], "yaw": 0, "pitch": 86}, "chest": {"yaw": 0, "pitch": -2}, "head": {"yaw": 0, "pitch": 74, "roll": 0},
           "arm_l": {"at": {"space": "world", "pos": [0.33, 0.86, 0.07]}, "elbow": 60, "pron": 88, "wrist": -66, "fist": 0.0}, "arm_r": {"at": {"space": "world", "pos": [-0.34, 0.84, 0.07]}, "elbow": 60, "pron": 88, "wrist": -66, "fist": 0.0},
           "leg_l": {"pos": [0.16, -0.40, 0], "yaw": 4, "heel": 66}, "leg_r": {"pos": [-0.18, -0.42, 0], "yaw": -4, "heel": 66}})
ff0 = m({"pelvis": {"pos": [0, 0.02, -0.17], "yaw": -26, "pitch": 7}, "chest": {"pitch": 14}, "head": {"pitch": 24, "roll": 6},
         "arm_l": {"at": {"space": "chest", "pos": [0.30, 0.22, -0.32]}, "elbow": 24, "fist": 0.6}, "arm_r": {"at": {"space": "chest", "pos": [-0.31, 0.18, -0.34]}, "elbow": 24, "fist": 0.6}, "leg_l": {"pos": [0.15, 0.29, 0], "heel": 14}, "leg_r": {"heel": 40}})
KN1 = m({"leg_l": {"pos": [0.16, 0.20, 0], "heel": 30, "yaw": -4}, "leg_r": {"pos": [-0.19, -0.30, 0], "heel": 70, "yaw": -10}, "pelvis": {"pos": [0, 0.08, -0.46], "yaw": -14}}, KNEEL)
add("Fall_Forward_Knees", "Falls", seq((0.22, ff0), (0.30, KN1), (0.30, shift(KNEEL, 0, 0.10)), (0.34, shift(FOURS, 0, 0.10)), (0.36, shift(PRONE, 0, 0.10)), (0.4, shift(PRONE, 0, 0.10)), start=G),
    [{"t": 0.52, "strike": "knee", "limb": "calf_r"}, {"t": 1.16, "strike": "hands", "limb": "hand_l"}], ground=True, balance=False, note="legs give way, knees, hands, chest")
half = m({"pelvis": {"pos": [0.02, 0.10, -0.42], "yaw": -20, "pitch": 26}, "chest": {"pitch": 12}, "head": {"pitch": 10},
          "arm_l": {"at": {"space": "chest", "pos": [0.16, 0.36, -0.16]}, "elbow": 18, "fist": 0.8}, "arm_r": {"at": {"space": "chest", "pos": [-0.24, 0.28, -0.22]}, "elbow": 18, "fist": 0.6},
          "leg_l": {"pos": [0.17, 0.39, 0], "yaw": -6, "heel": 0}, "leg_r": {"pos": [-0.19, -0.32, 0], "yaw": -12, "heel": 70}})
Gp = shift(G, 0, 0.10)
four2 = shift(FOURS, 0, 0.10)
four3 = merge(four2, {"pelvis": {"pos": [0, 0.12, -0.42], "pitch": 38}, "leg_l": {"pos": [0.17, 0.39, 0], "yaw": -6, "heel": 0}, "leg_r": {"pos": [-0.19, -0.32, 0], "heel": 72}})
add("Recover_GetUp_Front", "Recovery", seq((0.10, shift(PRONE, 0, 0.10)), (0.50, four2), (0.10, four2), (0.38, four3), (0.32, half), (0.42, m({"pelvis": {"pos": [0, 0.10, -0.11]}}, Gp)), (0.22, Gp),
                                             start=shift(PRONE, 0, 0.10)), ground=True, balance=False, note="push up, foot under, stand in guard")
