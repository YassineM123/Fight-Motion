"""Fight Motion Combat - motion engine (runs inside Blender).

Key poses -> continuous motion:
  1. every channel (hips, spine, head, hands, joint rotations of a free leg) is a C1 spline through the keys;
     body groups are shifted in time so the hips lead the shoulders and the shoulders lead the hand
  2. strikes accelerate late and brake hard, as measured on the reference captures (docs/COMBAT.md)
  3. a planted foot is a constant, not an animation curve: it cannot slide
  4. relaxation passes move the hips / elbows / hands until balance, reach and body-collision rules hold;
     each correction is spread in time, so it reads as weight transfer and not as a pop
"""
import copy
import math
import os
import sys

import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "blender"))
import fm_rig  # noqa: E402
from fm_rig import FINGERS, X, Y, Z, blend_rot, frame, lean, lfu, rot  # noqa: E402

FPS = 60
SIDES = ("l", "r")
ARM_NUM = ("elbow", "pron", "shrug", "protract", "wrist", "fist")
LEG_NUM = ("yaw", "heel", "knee", "toe")
# segment masses (de Leva 1996, male), as fractions of body mass, with the joints that span the segment
SEGMENTS = [("pelvis", "spine_02", .1117 + .08), ("spine_02", "neck_01", .1633 + .0796), ("head", "head", .0694)] + [
    (a + "_" + s, b + "_" + s, m) for s in SIDES for a, b, m in
    (("upperarm", "lowerarm", .0271), ("lowerarm", "hand", .0162), ("hand", "middle_01", .0061),
     ("thigh", "calf", .1416), ("calf", "foot", .0433), ("foot", "ball", .0137))]


# --------------------------------------------------------------------------- poses
def merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("at", "air"):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    for s in SIDES:                      # a leg is either planted or in the air: the last word wins
        o = over.get("leg_" + s)
        if o and "air" not in o and any(k in o for k in ("pos", "plant")):
            out["leg_" + s].pop("air", None)
    return out


def shift(pose, dl=0.0, df=0.0):
    p = copy.deepcopy(pose)
    p["pelvis"]["pos"][0] += dl; p["pelvis"]["pos"][1] += df
    for s in SIDES:
        leg = p["leg_" + s]
        leg["pos"][0] += dl; leg["pos"][1] += df
        if "air" in leg:
            leg["air"]["ank"][0] += dl; leg["air"]["ank"][1] += df
        at = p["arm_" + s]["at"]
        if at["space"] == "world":
            at["pos"][0] += dl; at["pos"][1] += df
        elif at["space"] == "punch":
            at["l"] = at.get("l", 0.0) + dl
    return p


def turn(pose, deg):
    """Turns a whole pose about the stance origin (pivots)."""
    p = copy.deepcopy(pose)
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def r(v):      # (left, forward): + = towards the left
        l, f = v[0], v[1]
        v[0], v[1] = l * c + f * s_, f * c - l * s_
    r(p["pelvis"]["pos"])
    for part in ("pelvis", "head"):
        p[part]["yaw"] += deg
    for s in SIDES:
        r(p["leg_" + s]["pos"]); p["leg_" + s]["yaw"] += deg
        if "air" in p["leg_" + s]:
            r(p["leg_" + s]["air"]["ank"]); r(p["leg_" + s]["air"]["k"])
        if p["arm_" + s]["at"]["space"] == "world":
            r(p["arm_" + s]["at"]["pos"])
    # lean stays relative to the opponent, who is now at `deg`
    for part in ("pelvis", "chest", "head"):
        a, b = p[part]["pitch"], p[part]["roll"]
        p[part]["pitch"], p[part]["roll"] = a * c - b * s_, b * c + a * s_
    return p


def mirror(p):
    q = copy.deepcopy(p)
    q["arm_l"], q["arm_r"] = q["arm_r"], q["arm_l"]
    q["leg_l"], q["leg_r"] = q["leg_r"], q["leg_l"]
    q["pelvis"]["pos"][0] *= -1
    for part in ("pelvis", "chest", "head"):
        q[part]["yaw"] *= -1; q[part]["roll"] *= -1
    for s in SIDES:
        at = q["arm_" + s]["at"]
        if "pos" in at:
            at["pos"][0] *= -1
        if "l" in at:
            at["l"] *= -1
        leg = q["leg_" + s]
        leg["pos"][0] *= -1; leg["yaw"] *= -1
        if "air" in leg:
            leg["air"]["ank"][0] *= -1; leg["air"]["k"][0] *= -1
    return q


# --------------------------------------------------------------------------- solver
class CombatRig(fm_rig.Rig):
    """The closed-form solver of the video pipeline, extended with free legs, posted hands,
    shoulder-girdle rhythm, joint limits and per-frame corrections."""

    def limb(self, S, W, L1, L2, hint, max_flex):
        lo = math.sqrt(L1 * L1 + L2 * L2 - 2 * L1 * L2 * math.cos(math.radians(180 - max_flex)))
        v = W - S
        if v.length < lo:
            W = S + (v.normalized() if v.length > 1e-6 else Vector((0, -1, 0))) * lo
        return self._two_bone(S, W, L1, L2, hint)

    def trunk(self, p):
        H0 = self.H0
        Dw, Hd = {"Root": fm_rig.I3.copy()}, {"Root": H0["Root"].copy()}
        pv, ch, hd = p["pelvis"], p["chest"], p["head"]
        Dp = lean(pv["yaw"], pv["pitch"], pv["roll"])
        Dc = lean(pv["yaw"] + ch["yaw"], pv["pitch"] + ch["pitch"], pv["roll"] + ch["roll"])
        Dw["pelvis"], Hd["pelvis"] = Dp, H0["pelvis"] + lfu(pv["pos"])
        for n, k in (("spine_01", 0.28), ("spine_02", 0.62), ("spine_03", 1.0)):
            Dw[n] = blend_rot(Dp, Dc, k); Hd[n] = self._child_head(n, Dw, Hd)
        Dh = lean(hd["yaw"], hd["pitch"], hd["roll"])
        Dw["neck_01"] = blend_rot(Dc, Dh, 0.45); Hd["neck_01"] = self._child_head("neck_01", Dw, Hd)
        Dw["head"] = Dh; Hd["head"] = self._child_head("head", Dw, Hd)
        return Dw, Hd, {"chest_R": Dc, "chest_o": Hd["spine_03"] + Dc @ (self.chest_origin0 - H0["spine_03"]),
                        "head_R": Dh, "head_o": Hd["head"] + Dh @ (self.head_origin0 - H0["head"])}

    def girdle(self, s, arm, ctx, Dw, Hd, W):
        """Clavicle: authored shrug / protraction + scapulo-humeral rhythm (it rises with the arm)."""
        si, sg, Dc, c = self.side[s], self.side[s]["sign"], ctx["chest_R"], "clavicle_" + s
        up = 0.0
        if W is not None:
            d = Dc.transposed() @ (W - ctx["chest_o"])
            elev = math.degrees(math.atan2(d.z, math.hypot(d.x, d.y) + 0.05))
            up = 0.16 * max(0.0, elev + 25.0)
        up = min(24.0, arm.get("shrug", 0.0) + up)
        Dw[c] = Dc @ rot(Y, -sg * up) @ rot(Z, -sg * max(-15.0, min(26.0, arm.get("protract", 0.0))))
        Hd[c] = self._child_head(c, Dw, Hd)
        ctx["shoulder_" + s] = Hd[c] + Dw[c] @ (self.H0["upperarm_" + s] - self.H0[c])

    def solve_arm(self, s, arm, W, ctx, Dw, Hd):
        si, Dc = self.side[s], ctx["chest_R"]
        sg = si["sign"]
        self.girdle(s, arm, ctx, Dw, Hd, W)
        S = ctx["shoulder_" + s]
        n = W - S
        n = n.normalized() if n.length > 1e-6 else Vector((0, -1, 0))
        # 'down' is carried along by the arm direction (forward -> n), so it never flips: elbow under a forward
        # hand, in front of a raised hand, behind a lowered one
        R = Vector((0.0, -1.0, 0.0)).rotation_difference(Dc.transposed() @ n).to_matrix()
        down, out = Dc @ (R @ Vector((0.0, 0.0, -1.0))), Dc @ (R @ Vector((sg, 0.0, 0.0)))
        a = math.radians(arm.get("elbow", 0.0))
        E, W = self.limb(S, W, si["L1"], si["L2"], down * math.cos(a) + out * math.sin(a), 146.0)
        u, w_ = (E - S).normalized(), (W - E).normalized()
        h = u.cross(w_).normalized()
        ua, la, hand = "upperarm_" + s, "lowerarm_" + s, "hand_" + s
        Dw[ua] = frame(u, h) @ frame(si["u0"], si["h0"]).transposed()
        Dw[la] = frame(w_, h) @ frame(si["w0"], si["h0"]).transposed()
        Hd[ua], Hd[la], Hd[hand] = S, E, W
        p = math.radians(max(-92.0, min(95.0, arm.get("pron", 0.0))))
        nn = h * sg
        pal = nn * math.cos(p) + w_.cross(nn) * (sg * math.sin(p))
        k, wr = w_, max(-65.0, min(65.0, arm.get("wrist", 0.0)))
        if self.floor:                    # a posted hand bends back until the fingertips lie on the floor
            ln = 0.09 + 0.095 * (1.0 - min(1.0, arm.get("fist", 1.0)))
            ax = k.cross(pal)
            low = lambda a_: (W + (Matrix.Rotation(math.radians(a_), 3, ax) @ k) * ln).z - 0.022
            if low(wr) < 0 and wr > -76.0:
                lo, hi = -76.0, wr
                if low(lo) > 0:
                    for _ in range(12):
                        mid = 0.5 * (lo + hi)
                        lo, hi = (mid, hi) if low(mid) > 0 else (lo, mid)
                wr = lo
        if abs(wr) > 1e-3:
            k = Matrix.Rotation(math.radians(wr), 3, k.cross(pal)) @ k
        Dw[hand] = frame(k, pal) @ si["hand_frame0"].transposed()
        self.fingers(s, arm.get("fist", 1.0), Dw, Hd)
        return E, W, k

    def fingers(self, s, fist, Dw, Hd):
        si, hand = self.side[s], "hand_" + s
        axis = si["k0"].cross(si["n0"]).normalized()
        for i, f in enumerate(FINGERS):
            cum = 0.0
            for j, ang in enumerate((72.0, 96.0, 62.0)):
                cum += ang * min(1.0, fist * (1.0 + 0.05 * i))
                n = "%s_0%d_%s" % (f, j + 1, s)
                Dw[n] = Dw[hand] @ Matrix.Rotation(math.radians(cum), 3, axis)
                Hd[n] = self._child_head(n, Dw, Hd)
        for j in range(3):
            n = "thumb_0%d_%s" % (j + 1, s)
            Dw[n] = Dw[hand] @ Quaternion().slerp(si["thumb_q"][j], fist).to_matrix()
            Hd[n] = self._child_head(n, Dw, Hd)
        if self.floor:                    # the thumb of a posted hand lies on the floor, not under it
            n1, n3 = "thumb_01_" + s, "thumb_03_" + s
            tip = Hd[n3] + (Hd[n3] - Hd["thumb_02_" + s]) * 0.9
            d = tip - Hd[n1]; ln, need = d.length, 0.013 - tip.z
            if need > 0:
                now = math.asin(max(-1, min(1, d.z / ln))); to = math.asin(max(-1, min(1, (d.z + need) / ln)))
                R = Matrix.Rotation(min(math.radians(45), to - now), 3, d.cross(Z).normalized())
                for j in range(3):
                    n = "thumb_0%d_%s" % (j + 1, s)
                    Dw[n] = R @ Dw[n]
                    Hd[n] = self._child_head(n, Dw, Hd)

    def hip(self, s, Dw, Hd):
        return Hd["pelvis"] + Dw["pelvis"] @ (self.H0["thigh_" + s] - self.H0["pelvis"])

    def planted(self, s, lg, pelvis_yaw, Dp):
        si = self.side[s]
        Df = rot(Z, lg["yaw"]) @ rot(X, lg["heel"])
        ball = Vector((lg["pos"][0], -lg["pos"][1], si["ball0"].z + lg["pos"][2]))
        # a tilted pelvis turns the knees with it: towards the floor when prone, up when lying on the back
        fwd = Dp @ Vector((si["sign"] * 0.10, -1.0, 0.0))
        k = max(0.0, min(1.0, (abs(fwd.normalized().z) - 0.45) / 0.35)); k = 1.6 * k * k * (3 - 2 * k)
        kyaw = 0.5 * (lg["yaw"] + pelvis_yaw) + si["sign"] * (8.0 + lg.get("knee", 0.0))
        if lg["heel"] < 0:               # rocking back on the heel: the heel is the pivot, not the ball
            flat, o, q = rot(Z, lg["yaw"]), self.H0["foot_" + s], self.sole[s][0]
            heel = ball - flat @ si["ankle_to_ball0"] + flat @ (q - o)
            return heel - Df @ (q - o), Df, rot(Z, kyaw) @ Vector((0.0, -1.0, 0.12)) + fwd * k
        return ball - Df @ si["ankle_to_ball0"], Df, rot(Z, kyaw) @ Vector((0.0, -1.0, 0.12)) + fwd * k

    floor = False

    def knee_on_floor(self, hip, A, K, sg, Dp, rad=0.066):
        """Turns the knee about the hip-ankle line until it rests on the floor instead of below it."""
        n = (A - hip).normalized(); C = hip + n * (K - hip).dot(n)
        r = K - C; q = n.cross(r)
        amp = math.hypot(r.z, q.z)
        if amp < 1e-5:
            return K
        ph = math.atan2(q.z, r.z); c = (rad - C.z) / amp
        d = math.acos(max(-1.0, min(1.0, c)))
        out = Dp @ Vector((sg, 0.0, 0.0))
        best = None
        for th in (ph + d, ph - d):
            th = math.atan2(math.sin(th), math.cos(th))
            P = C + r * math.cos(th) + q * math.sin(th)
            cost = abs(th) - 6.0 * (P - C).dot(out)
            if best is None or cost < best[0]:
                best = (cost, P)
        return best[1]

    def solve_leg(self, s, ankle, Df, hint, Dw, Hd):
        si = self.side[s]
        hip = self.hip(s, Dw, Hd)
        K, A = self.limb(hip, ankle, si["T1"], si["T2"], hint, 150.0)
        if self.floor:
            rad = 0.066 + 0.030 * (1.0 - min(1.0, abs(K.z - hip.z) / si["T1"] / 0.5))     # a flat thigh rests on its muscles
            if K.z < rad:
                K = self.knee_on_floor(hip, A, K, si["sign"], Dw["pelvis"], rad)
        u, w_ = (K - hip).normalized(), (A - K).normalized()
        h = u.cross(w_); h.normalize()
        th, ca = "thigh_" + s, "calf_" + s
        Dw[th] = frame(u, h) @ frame(si["tu0"], si["th0"]).transposed()
        Dw[ca] = frame(w_, h) @ frame(si["tw0"], si["th0"]).transposed()
        Hd[th], Hd[ca], Hd["foot_" + s] = hip, K, A
        if Df is None:
            return h
        Dw["foot_" + s] = Df
        Hd["ball_" + s] = A + Df @ si["ankle_to_ball0"]
        return h

    def air_leg(self, s, air, Dw, Hd):
        a = Vector((air["ank"][0], -air["ank"][1], air["ank"][2]))
        k = Vector((air["k"][0], -air["k"][1], air["k"][2]))
        h = self.solve_leg(s, a, None, k, Dw, Hd)
        Df = Matrix.Rotation(math.radians(air.get("flex", 0.0)), 3, h) @ Dw["calf_" + s]
        if air.get("tw"):
            Df = Matrix.Rotation(math.radians(air["tw"]), 3, (Hd["foot_" + s] - Hd["calf_" + s]).normalized()) @ Df
        Dw["foot_" + s] = Df
        Hd["ball_" + s] = Hd["foot_" + s] + Df @ self.side[s]["ankle_to_ball0"]

    def lowest(self, s, ankle, Df, toe):
        heel, ball, tip = self.sole[s]
        o = self.H0["foot_" + s]; b0 = self.side[s]["ball0"]
        pb = ankle + Df @ (b0 - o)
        return min((ankle + Df @ (heel - o)).z, (ankle + Df @ (ball - o)).z, (pb + Df @ rot(X, -toe) @ (tip - b0)).z)

    def static(self, pose):
        """Solve one key pose."""
        Dw, Hd, ctx = self.trunk(pose)
        for s in SIDES:
            arm = pose["arm_" + s]
            self.girdle(s, arm, ctx, Dw, Hd, None)
            W = self._resolve_target(arm["at"], ctx, s)
            for _ in range(2):
                self.girdle(s, arm, ctx, Dw, Hd, W)
                W = self._resolve_target(arm["at"], ctx, s)
            self.solve_arm(s, arm, W, ctx, Dw, Hd)
            ctx["W_" + s] = Hd["hand_" + s].copy()
            lg = pose["leg_" + s]
            if "air" in lg:
                self.air_leg(s, lg["air"], Dw, Hd)
            else:
                ankle, Df, hint = self.planted(s, lg, pose["pelvis"]["yaw"], Dw["pelvis"])
                self.solve_leg(s, ankle, Df, hint, Dw, Hd)
        return Dw, Hd, ctx


# --------------------------------------------------------------------------- curves
def pchip_slopes(t, y):
    """Monotone cubic tangents (Fritsch-Butland): no overshoot, flat at extremes and holds."""
    n = len(t)
    m = np.zeros_like(y)
    if n < 3:
        return m
    h = np.diff(t)[:, None]
    d = np.diff(y, axis=0) / h
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    same = d[:-1] * d[1:] > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        hm = (w1 + w2) / (w1 / d[:-1] + w2 / d[1:])
    m[1:-1] = np.where(same, hm, 0.0)
    return m


def minjerk(u):
    return u * u * u * (u * (6 * u - 15) + 10)


STRIKE_P = 1.75        # peak speed at 67 % of the way: median of the reference punches (rise 0.13 s, fall 0.06 s)


def spline(t, y, eases, T):
    m = pchip_slopes(t, y)
    i = np.clip(np.searchsorted(t, T, side="right") - 1, 0, len(t) - 2)
    h = (t[i + 1] - t[i])
    u = np.clip((T - t[i]) / h, 0, 1)[:, None]
    h = h[:, None]
    out = ((1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h * m[i] + u * u * (3 - 2 * u) * y[i + 1]
           + u * u * (u - 1) * h * m[i + 1])
    for k, e in enumerate(eases[1:]):
        sel = i == k
        if e in ("strike", "kick") and sel.any():
            p = STRIKE_P if e == "strike" else 1.5
            g = minjerk(u[sel] ** p)
            b = np.clip(u[sel] / 0.35, 0, 1); b = b * b * (3 - 2 * b)       # leaves the wind-up with its own speed
            out[sel] = out[sel] * (1 - b) + (y[k] + (y[k + 1] - y[k]) * g) * b
    return out


def gauss(x, sigma, loop=False):
    if sigma <= 0:
        return x
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    if loop:
        idx = np.arange(-r, len(x) + r) % len(x)
        pad = x[idx]
    else:
        pad = np.concatenate([np.repeat(x[:1], r, 0), x, np.repeat(x[-1:], r, 0)])
    return np.stack([np.convolve(pad[:, c], k, "valid") for c in range(x.shape[1])], 1)


def spread(x, r, sigma, loop=False):
    """Signed max-filter then blur: a correction starts before it is needed and never falls short."""
    n = len(x)
    out = np.zeros_like(x)
    for d in range(-r, r + 1):
        idx = (np.arange(n) + d) % n if loop else np.clip(np.arange(n) + d, 0, n - 1)
        y = x[idx]
        out = np.where(np.abs(y) > np.abs(out), y, out)
    return gauss(out, sigma, loop)


# --------------------------------------------------------------------------- motion
GROUPS = ("hips", "chest", "head", "arm_l", "arm_r", "leg_l", "leg_r")


def closest(p1, q1, p2, q2):
    """Closest points of two segments."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1.dot(d1), d2.dot(d2), d2.dot(r)
    c, b = d1.dot(r), d1.dot(d2)
    den = a * e - b * b
    s = max(0.0, min(1.0, (b * f - c * e) / den)) if den > 1e-9 else 0.0
    t = (b * s + f) / e
    if t < 0:
        t, s = 0.0, max(0.0, min(1.0, -c / a))
    elif t > 1:
        t, s = 1.0, max(0.0, min(1.0, (b - c) / a))
    return p1 + d1 * s, p2 + d2 * t


class Motion:
    """keys: list of {"t", "pose", "ease", "lead"}; opts: loop, breath (cycles), sway, balance, ..."""

    def __init__(self, rig, keys, loop=False, breath=0.5, sway=1.0, balance=True, seed=0, tense=None, ground=False):
        self.rig, self.loop, self.ground = rig, loop, ground
        self.keys = sorted(keys, key=lambda k: k["t"])
        self.dur = self.keys[-1]["t"]
        self.n = int(round(self.dur * FPS)) + 1
        self.T = np.arange(self.n) / FPS
        self.balance, self.sway, self.breath, self.seed = balance, sway, breath, seed
        rig.floor = ground
        self.compile()
        self.sample()
        self.layers()
        self.relax()

    # ---- keys -> channels
    def compile(self):
        rows = {g: [] for g in GROUPS}
        self.air = {s: [] for s in SIDES}
        prevq = {}
        for key in self.keys:
            p = key["pose"]
            Dw, Hd, ctx = self.rig.static(p)
            rows["hips"].append(p["pelvis"]["pos"] + [p["pelvis"][k] for k in ("yaw", "pitch", "roll")])
            rows["chest"].append([p["chest"][k] for k in ("yaw", "pitch", "roll")])
            rows["head"].append([p["head"][k] for k in ("yaw", "pitch", "roll")])
            for s in SIDES:
                a = p["arm_" + s]; W = ctx["W_" + s]; sp = a["at"]["space"]
                pc = ctx["chest_R"].transposed() @ (W - ctx["chest_o"])
                ph = ctx["head_R"].transposed() @ (W - ctx["head_o"])
                rows["arm_" + s].append(list(pc) + list(ph) + list(W) + [1.0 if sp == "head" else 0.0,
                                        1.0 if sp in ("world", "punch") else 0.0] + [a.get(k, 1.0 if k == "fist" else 0.0) for k in ARM_NUM])
                lg = p["leg_" + s]
                self.air[s].append("air" in lg)
                rel = (Dw["pelvis"].transposed() @ Dw["thigh_" + s], Dw["thigh_" + s].transposed() @ Dw["calf_" + s],
                       Dw["calf_" + s].transposed() @ Dw["foot_" + s])
                q = []
                for j, m in enumerate(rel):
                    m = m.to_quaternion()
                    if (s, j) in prevq and prevq[s, j].dot(m) < 0:
                        m.negate()
                    prevq[s, j] = m; q += list(m)
                rows["leg_" + s].append(q + list(lg["pos"]) + [lg.get(k, 0.0) for k in LEG_NUM])
        self.rows = {g: np.array(r, dtype=float) for g, r in rows.items()}

    def sample(self):
        t = np.array([k["t"] for k in self.keys])
        ease = [k.get("ease", "flow") for k in self.keys]
        self.ch = {}
        for g in GROUPS:
            tg = t.copy()
            for i, k in enumerate(self.keys[1:-1], 1):         # kinetic chain: hips first, then chest, then the hand
                c = k.get("lead", 0.0)
                tg[i] -= {"hips": c, "chest": 0.45 * c, "head": 0.3 * c}.get(g, 0.0)
            tg = np.maximum.accumulate(tg + np.arange(len(tg)) * 1e-6)
            self.ch[g] = spline(tg, self.rows[g], ease, self.T)
        # planted feet: eased steps between constants
        self.wair = {}
        i = np.clip(np.searchsorted(t, self.T, side="right") - 1, 0, len(t) - 2)
        u = np.clip((self.T - t[i]) / (t[i + 1] - t[i]), 0, 1)
        for s in SIDES:
            y = self.rows["leg_" + s][:, 12:]
            air = np.array(self.air[s], dtype=float)
            g = minjerk(u)[:, None]
            P = y[i] * (1 - g) + y[i + 1] * g
            w = np.zeros(self.n)
            for f in range(self.n):
                a, b, v = air[i[f]], air[i[f] + 1], u[f]
                if a and b:
                    w[f] = 1
                elif b:
                    w[f] = minjerk(min(1.0, v / 0.40))
                elif a:
                    w[f] = 1 - minjerk(max(0.0, (v - 0.60) / 0.40))
                    P[f] = y[i[f] + 1]                         # lands where it will stand
                if b and not a:
                    P[f] = y[i[f]]
                if not a and not b:
                    d = np.linalg.norm(y[i[f] + 1, :2] - y[i[f], :2])
                    if d > 0.02:                               # a real step: up, over and down; skims the floor
                        P[f, 2] += min(0.075, 0.03 + 0.12 * d) * (4 * g[f, 0] * (1 - g[f, 0])) ** 0.6
                        P[f, 4] += min(24.0, 60 * d) * math.sin(math.pi * v) * (1 if v < 0.75 else (1 - v) / 0.25)
                        P[f, 4] = min(P[f, 4], 74.0)
            self.ch["leg_" + s] = np.concatenate([self.ch["leg_" + s][:, :12], P], 1)
            self.wair[s] = w
        for g in ("hips", "chest", "head", "arm_l", "arm_r"):
            self.ch[g] = gauss(self.ch[g], 0.7, self.loop)
        if self.loop:
            for g in self.ch:
                self.ch[g][-1] = self.ch[g][0]

    # ---- life: breathing, sway, soft tissue lag
    def layers(self):
        T, D = self.T, self.dur
        nb = max(1, round(self.breath * D)) if self.breath else 0
        env = np.ones(self.n) if self.loop else np.minimum(1, np.minimum(T, D - T) / 0.18)
        env = env * env * (3 - 2 * env)
        ph = 2 * np.pi * T / D
        b = 0.5 - 0.5 * np.cos(ph * nb) if nb else np.zeros(self.n)
        self.rib = b                                             # 0..1, drives the breathing bone
        c = self.ch
        c["chest"][:, 1] -= 1.1 * b
        for s in SIDES:
            c["arm_" + s][:, 11 + 2] += 1.6 * b
        rng = np.random.default_rng(self.seed + 7)

        def wander(amp, lo, hi):
            out = np.zeros(self.n)
            for f in rng.uniform(lo, hi, 3):
                k = max(1, round(f * D))
                out += np.sin(ph * k + (0 if not self.loop else rng.uniform(0, 6.28))) * rng.uniform(.5, 1) / 3
            return amp * out * env * self.sway
        c["hips"][:, 0] += wander(0.010, .3, .8); c["hips"][:, 1] += wander(0.008, .3, .9)
        c["chest"][:, 0] += wander(1.6, .3, 1.0); c["chest"][:, 2] += wander(0.8, .3, .8)
        c["head"][:, 0] += wander(1.2, .3, .9); c["head"][:, 1] += wander(1.0, .3, 1.1)
        for s in SIDES:
            for k in range(3):
                d = wander(0.008, .4, 1.4)
                c["arm_" + s][:, k] += d; c["arm_" + s][:, 3 + k] += d
            c["arm_" + s][:, 11] += wander(2.0, .3, 1.0)
        # guard hands trail the accelerating trunk a little (inertia); striking / posted hands do not
        hip = c["hips"][:, :3] * np.array([1, -1, 1])
        v = np.gradient(gauss(hip, 2.0, self.loop), 1 / FPS, axis=0)
        acc = np.gradient(gauss(v, 2.0, self.loop), 1 / FPS, axis=0)
        lag = np.clip(gauss(-acc * 0.0016, 2.5, self.loop), -0.02, 0.02)
        for s in SIDES:
            free = (1 - c["arm_" + s][:, 10:11]) * env[:, None]
            c["arm_" + s][:, 0:3] += lag * free; c["arm_" + s][:, 3:6] += lag * free
        self.fix = {"pelvis": np.zeros((self.n, 3)), "elbow_l": np.zeros((self.n, 1)), "elbow_r": np.zeros((self.n, 1)),
                    "hand_l": np.zeros((self.n, 3)), "hand_r": np.zeros((self.n, 3))}

    # ---- one frame
    def pose(self, f):
        c, rig, fx = self.ch, self.rig, self.fix
        h, ch, hd = c["hips"][f], c["chest"][f], c["head"][f]
        d = fx["pelvis"][f]
        p = {"pelvis": {"pos": [h[0] + d[0], h[1] - d[1], h[2] + d[2]], "yaw": h[3], "pitch": h[4], "roll": h[5]},
             "chest": dict(zip(("yaw", "pitch", "roll"), ch)), "head": dict(zip(("yaw", "pitch", "roll"), hd))}
        rig.floor = self.ground
        Dw, Hd, ctx = rig.trunk(p)
        info = {}
        for s in SIDES:
            a = c["arm_" + s][f]
            wh, ww = a[9], a[10]
            W = (ctx["chest_o"] + ctx["chest_R"] @ Vector(a[0:3])) * (1 - wh - ww) + \
                (ctx["head_o"] + ctx["head_R"] @ Vector(a[3:6])) * wh + Vector(a[6:9]) * ww + Vector(fx["hand_" + s][f])
            arm = dict(zip(ARM_NUM, a[11:]))
            arm["elbow"] += fx["elbow_" + s][f, 0]
            _, _, info["k_" + s] = rig.solve_arm(s, arm, W, ctx, Dw, Hd)
            g = c["leg_" + s][f]
            lg = {"pos": g[12:15], **dict(zip(LEG_NUM, g[15:]))}
            w = self.wair[s][f]
            toe = max(0.0, g[16]) * (1 - w)
            ankle, Df, hint = rig.planted(s, lg, h[3], Dw["pelvis"])
            if w > 0:
                D = Dw["pelvis"].copy(); H = rig.hip(s, Dw, Hd); si = rig.side[s]
                Dt = D @ Quaternion(g[0:4]).normalized().to_matrix()
                K = H + Dt @ (si["tu0"] * si["T1"])
                Dca = Dt @ Quaternion(g[4:8]).normalized().to_matrix()
                A = K + Dca @ (si["tw0"] * si["T2"])
                Da = Dca @ Quaternion(g[8:12]).normalized().to_matrix()
                n = (A - H).normalized(); hk = (K - H) - n * (K - H).dot(n)
                if hk.length < 0.02:
                    hk = Dt.col[1] * -1.0
                hk.normalize()
                if w < 1:
                    ankle = ankle.lerp(A, w); Df = blend_rot(Df, Da, w); hint = hint.normalized().lerp(hk, w)
                else:
                    ankle, Df, hint = A, Da, hk
                toe = max(0.0, g[16]) * (1 - w)
                low = rig.lowest(s, ankle, Df, toe)
                b = ankle + Df @ si["ankle_to_ball0"]               # leaves the floor upwards, lands downwards
                away = math.hypot(b.x - g[12], b.y + g[13])
                clear = min(0.025 if self.ground else 0.07, 2.5 * away)
                if low < clear:
                    ankle.z += clear - low
            rig.solve_leg(s, ankle, Df, hint, Dw, Hd)
            info["over_" + s] = (ankle - Hd["thigh_" + s]).length - 0.984 * rig.leg_len
            Dw["ball_" + s] = Df @ rot(X, -toe)                     # the toes stay flat while the heel is up
            info["toe_" + s] = toe
            info["foot_" + s] = (lg, w, Df)
        return Dw, Hd, ctx, info

    # ---- corrections
    def com(self, Hd):
        c, m = Vector(), 0.0
        for a, b, w in SEGMENTS:
            q = Hd[a].lerp(Hd[b], 0.45) if a != "head" else Hd["head"] + Vector((0, 0, 0.07))
            c += q * w; m += w
        return c / m

    def support(self, f, Hd):
        """Centre of support in the floor plane: the planted feet, weighted."""
        pts = [(Hd["foot_" + s].lerp(Hd["ball_" + s], 0.55), 1 - self.wair[s][f]) for s in SIDES]
        return pts

    def relax(self, passes=5):
        r = self.rig
        for it in range(passes):
            dp = np.zeros((self.n, 3)); el = {s: np.zeros((self.n, 1)) for s in SIDES}; hn = {s: np.zeros((self.n, 3)) for s in SIDES}
            worst = 0
            for f in range(self.n):
                Dw, Hd, ctx, info = self.pose(f)
                over = max((info["over_" + s] for s in SIDES if self.wair[s][f] < 0.5), default=0)
                if over > 0:
                    dp[f, 2] -= min(0.05, over * 1.15)
                if self.balance and not self.ground:
                    pts = self.support(f, Hd); tot = pts[0][1] + pts[1][1]
                    if tot > 0.3 and min(pts[0][1], pts[1][1]) < 0.5:       # single support: bring the mass over the foot
                        c = self.com(Hd); q = max(pts, key=lambda x: x[1])[0]
                        e = Vector((q.x - c.x, q.y - c.y, 0)); lim = 0.085
                        if e.length > lim:
                            e *= (e.length - lim) / e.length * 0.6
                            dp[f, 0] += e.x; dp[f, 1] += e.y
                            worst = max(worst, e.length)
                Rc, Rh = ctx["chest_R"], ctx["head_R"]
                kn = {}
                for s in SIDES:
                    kn[s] = Hd["hand_" + s] + info["k_" + s] * 0.055
                    q = Rh.transposed() @ (kn[s] - ctx["head_o"])
                    v = Vector((q.x / 0.158, q.y / 0.186, q.z / 0.192)); ln = v.length
                    if ln < 1:                                  # glove inside the head
                        hn[s][f] += np.array(Rh @ (q * (1 / max(ln, .3) - 1))) * 0.9
                    e = Rc.transposed() @ (Hd["lowerarm_" + s] - ctx["chest_o"])
                    if e.z < 0.02:                              # elbow inside the ribs: flare it
                        rr = math.hypot(e.x / 0.235, (e.y - 0.02) / 0.185)
                        if rr < 1:
                            el[s][f, 0] += min(12.0, (1 - rr) * 60)
                fa = {s: (Hd["lowerarm_" + s].lerp(Hd["hand_" + s], 0.35), Hd["hand_" + s]) for s in SIDES}
                for s in SIDES:                                 # forearm against the head
                    for k in (0.4, 0.8):
                        e = fa[s][0].lerp(fa[s][1], k); q = Rh.transposed() @ (e - ctx["head_o"])
                        v = Vector((q.x / 0.135, q.y / 0.16, q.z / 0.17)); ln = v.length
                        if ln < 1:
                            hn[s][f] += np.array(Rh @ (q * (1 / max(ln, .3) - 1))) * 0.6
                p1, p2 = closest(fa["l"][0], kn["l"], fa["r"][0], kn["r"])
                d = p1 - p2
                if d.length < 0.112:                            # forearms crossing through each other
                    d = (d.normalized() if d.length > 1e-4 else X) * (0.112 - d.length)
                    wl, wr = self.ch["arm_l"][f, 10], self.ch["arm_r"][f, 10]
                    k = 0.5 if abs(wl - wr) < 0.1 else (0.0 if wl > wr else 1.0)
                    hn["l"][f] += np.array(d) * k; hn["r"][f] -= np.array(d) * (1 - k)
                if self.ground:                                 # body against the floor: flesh radius per joint
                    up = 0.0
                    for b, rad in (("pelvis", .118), ("spine_02", .115), ("spine_03", .125), ("neck_01", .10), ("calf_l", .062), ("calf_r", .062),
                                   ("upperarm_l", .085), ("upperarm_r", .085)):
                        up = max(up, rad - Hd[b].z)
                    face = max(0.0, -(Dw["pelvis"] @ Vector((0.0, -1.0, 0.0))).z)          # belly down: front of the thighs
                    up = max(up, 0.105 - ctx["head_o"].z, (0.150 * face - min(Hd["thigh_l"].z, Hd["thigh_r"].z)) if face > 0.5 else 0.0)
                    dp[f, 2] = max(dp[f, 2], up * 0.9) if up > 0.002 else dp[f, 2]
                    for s in SIDES:
                        low = max(0.055 - Hd["lowerarm_" + s].z, 0.062 - Hd["hand_" + s].z, 0.045 - kn[s].z, 0.02 - (Hd["hand_" + s] + info["k_" + s] * (0.185 - 0.095 * min(1.0, self.ch["arm_" + s][f, 16]))).z)
                        if low > 0:
                            hn[s][f, 2] += low
                d = kn["l"] - kn["r"]
                if d.length < 0.125:                            # gloves inside each other: the guard hand gives way
                    d = (d.normalized() if d.length > 1e-4 else X) * (0.125 - d.length)
                    wl, wr = self.ch["arm_l"][f, 10], self.ch["arm_r"][f, 10]
                    k = 0.5 if abs(wl - wr) < 0.1 else (0.0 if wl > wr else 1.0)
                    hn["l"][f] += np.array(d) * k; hn["r"][f] -= np.array(d) * (1 - k)
                for s in SIDES:                                 # forearm / glove against the thighs
                    for t in SIDES:
                        a, b = Hd["thigh_" + t], Hd["calf_" + t]; ab = b - a
                        for q, rad in ((kn[s], 0.135), (Hd["lowerarm_" + s], 0.135)):
                            x = max(0.25, min(1.0, (q - a).dot(ab) / ab.length_squared)); v = q - (a + ab * x)
                            if v.length < rad:
                                hn[s][f] += np.array(v.normalized() * (rad - v.length)) * 0.8
            if not self.loop:                                  # clips start and end on the exact stance pose
                env = np.minimum(1, np.minimum(np.arange(self.n), self.n - 1 - np.arange(self.n)) / 6.0)[:, None]
            else:
                env = 1.0
            self.fix["pelvis"] += np.concatenate([gauss(spread(dp[:, :2], 5, 6.0, self.loop), 3, self.loop), spread(dp[:, 2:], 4, 2.5, self.loop)], 1) * env
            for s in SIDES:
                self.fix["elbow_" + s] += spread(el[s], 3, 2.5, self.loop)
                self.fix["hand_" + s] += spread(hn[s], 2, 2.0, self.loop)
            if max(np.abs(dp).max(), max(np.abs(hn[s]).max() for s in SIDES), max(el[s].max() for s in SIDES) / 100) < 0.004:
                break

    def frames(self):
        return [self.pose(f) for f in range(self.n)]


def make_rig(arm):
    r = CombatRig(arm)
    r.sole = {}
    for s in SIDES:
        a, b = r.H0["foot_" + s], r.H0["ball_" + s]
        r.sole[s] = [Vector((a.x, a.y + 0.05, 0.0)), Vector((b.x, b.y, 0.0)), Vector((b.x, b.y - 0.085, 0.004))]
    return r
