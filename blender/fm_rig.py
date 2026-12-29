"""Fight Motion - analytic rig solver (runs inside Blender).

Converts a pose dict (see fm_core/motion.py) into bone rotations for the
MPFB "game_engine" skeleton.  Everything is solved in closed form in armature
space (two-bone IK for arms and legs, distributed spine twist), so the result
is deterministic and identical on every machine: no solver drift, no flicker.

Armature space: +X = athlete's left, -Y = forward, +Z = up.
"""
import math

from mathutils import Matrix, Quaternion, Vector

X = Vector((1.0, 0.0, 0.0))
Y = Vector((0.0, 1.0, 0.0))
Z = Vector((0.0, 0.0, 1.0))
I3 = Matrix.Identity(3)

FINGERS = ("index", "middle", "ring", "pinky")


def lfu(v):
    """(left, forward, up) -> armature space."""
    return Vector((v[0], -v[1], v[2]))


def rot(axis, deg):
    return Matrix.Rotation(math.radians(deg), 3, axis)


def ypr(yaw, pitch, roll):
    return rot(Z, yaw) @ rot(X, pitch) @ rot(Y, roll)


def lean(yaw, pitch, roll):
    """Turn (yaw) first, then lean in opponent-relative axes: pitch = towards
    the opponent, roll = to the athlete's left as seen from the stance line."""
    return rot(X, pitch) @ rot(Y, roll) @ rot(Z, yaw)


def frame(a, b):
    """Orthonormal 3x3 with columns (a, b_perp, a x b_perp)."""
    a = a.normalized()
    b = b - a * b.dot(a)
    if b.length < 1e-8:
        b = a.orthogonal()
    b.normalize()
    c = a.cross(b)
    m = Matrix((a, b, c))
    m.transpose()
    return m


def power(m, k):
    return Quaternion().slerp(m.to_quaternion(), k).to_matrix()


def blend_rot(a, b, k):
    return a.to_quaternion().slerp(b.to_quaternion(), k).to_matrix()


class Rig:
    def __init__(self, arm_obj):
        self.arm = arm_obj
        bones = arm_obj.data.bones
        self.R0 = {b.name: b.matrix_local.to_3x3() for b in bones}
        self.H0 = {b.name: b.matrix_local.translation.copy() for b in bones}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in bones}
        self.order = []
        todo = [b for b in bones if b.parent is None]
        while todo:
            b = todo.pop(0)
            self.order.append(b.name)
            todo.extend(b.children)
        H = self.H0
        self.side = {}
        for s, sign in (("l", 1.0), ("r", -1.0)):
            d = {"sign": sign}
            sh, el, wr = H["upperarm_" + s], H["lowerarm_" + s], H["hand_" + s]
            d["L1"], d["L2"] = (el - sh).length, (wr - el).length
            d["u0"], d["w0"] = (el - sh).normalized(), (wr - el).normalized()
            d["h0"] = d["u0"].cross(d["w0"]).normalized()
            k0 = (H["middle_01_" + s] - wr).normalized()
            n0 = (H["index_01_" + s] - wr).cross(H["pinky_01_" + s] - wr)
            n0 = (n0 - k0 * n0.dot(k0)).normalized()
            bones_m1 = arm_obj.data.bones["middle_01_" + s]
            bones_m3 = arm_obj.data.bones["middle_03_" + s]
            d1 = (bones_m1.tail_local - bones_m1.head_local).normalized()
            d3 = (bones_m3.tail_local - bones_m3.head_local).normalized()
            if n0.dot(d3 - d1) < 0:
                n0 = -n0
            d["k0"], d["n0"] = k0, n0
            d["hand_frame0"] = frame(k0, n0)
            # thumb fold targets, expressed in the rest hand frame
            radial = H["thumb_01_" + s] - wr
            radial = (radial - k0 * radial.dot(k0) - n0 * radial.dot(n0)).normalized()
            targets = ((k0 * 0.75 + n0 * 0.55 + radial * 0.35).normalized(),
                       (k0 * 0.45 + n0 * 0.5 - radial * 0.75).normalized(),
                       (k0 * 0.2 + n0 * 0.35 - radial * 0.95).normalized())
            d["thumb_q"] = []
            for j in range(3):
                tb = arm_obj.data.bones["thumb_0%d_%s" % (j + 1, s)]
                d["thumb_q"].append((tb.tail_local - tb.head_local).normalized().rotation_difference(targets[j]))
            hip, kn, an, ball = H["thigh_" + s], H["calf_" + s], H["foot_" + s], H["ball_" + s]
            d["T1"], d["T2"] = (kn - hip).length, (an - kn).length
            d["tu0"], d["tw0"] = (kn - hip).normalized(), (an - kn).normalized()
            th0 = d["tu0"].cross(d["tw0"])
            d["th0"] = th0.normalized() if th0.length > 0.02 else X.copy()
            d["ankle_to_ball0"] = ball - an
            d["ball0"] = ball.copy()
            self.side[s] = d
        self.chest_origin0 = (H["upperarm_l"] + H["upperarm_r"]) * 0.5
        self.head_origin0 = (arm_obj.data.bones["head"].head_local + arm_obj.data.bones["head"].tail_local) * 0.5
        self.leg_len = self.side["l"]["T1"] + self.side["l"]["T2"]
        self.arm_len = self.side["l"]["L1"] + self.side["l"]["L2"]
        self.scale = 1.0  # pose library is authored for this rig's size (1.80 m)

    # ------------------------------------------------------------------ helpers
    def _child_head(self, name, Dw, Hd):
        p = self.parent[name]
        return Hd[p] + Dw[p] @ (self.H0[name] - self.H0[p])

    def _resolve_target(self, spec, ctx, s):
        space = spec.get("space", "chest")
        if space == "chest":
            return ctx["chest_o"] + ctx["chest_R"] @ lfu(spec["pos"])
        if space == "head":
            return ctx["head_o"] + ctx["head_R"] @ lfu(spec["pos"])
        if space == "world":
            return lfu(spec["pos"])
        if space == "arm":   # explicit armature-space point
            return Vector(spec["pos"])
        if space == "shoulder":   # offset from the shoulder joint (motion capture retargeting)
            return ctx["shoulder_" + s] + lfu(spec["pos"])
        if space == "punch":
            S = ctx["shoulder_" + s]
            reach = spec.get("ext", 0.97) * (self.side[s]["L1"] + self.side[s]["L2"])
            dx, dz = spec.get("l", 0.0) - S.x, spec.get("u", 1.45) - S.z
            lat = math.hypot(dx, dz)
            if lat > reach * 0.9:
                k = reach * 0.9 / lat
                dx, dz = dx * k, dz * k
            fwd = math.sqrt(max(reach * reach - dx * dx - dz * dz, 1e-6))
            return Vector((S.x + dx, S.y - fwd, S.z + dz))
        raise ValueError("unknown hand space: %s" % space)

    @staticmethod
    def _two_bone(S, W, L1, L2, hint):
        d_vec = W - S
        d = d_vec.length
        max_d = (L1 + L2) * 0.992
        min_d = abs(L1 - L2) + 0.02
        if d > max_d:
            d_vec *= max_d / d
            d = max_d
        elif d < min_d:
            d_vec = (d_vec.normalized() if d > 1e-6 else Vector((0, -1, 0))) * min_d
            d = min_d
        n = d_vec / d
        a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
        h = math.sqrt(max(L1 * L1 - a * a, 1e-9))
        e = hint - n * hint.dot(n)
        if e.length < 1e-6:
            e = n.orthogonal()
        e.normalize()
        mid = S + n * a + e * h
        return mid, S + d_vec

    # ------------------------------------------------------------------ solve
    def solve(self, pose):
        """Returns (Dw, pelvis_offset): world-space delta rotation per bone."""
        H0, sideinfo = self.H0, self.side
        Dw, Hd = {"Root": I3.copy()}, {"Root": H0["Root"].copy()}

        pv = pose["pelvis"]
        offset = lfu(pv["pos"])
        Dp = lean(pv["yaw"], pv["pitch"], pv["roll"])

        # legs first: if a foot target is out of reach the hips drop to meet it
        legs = {}
        for s in ("l", "r"):
            si, lg = sideinfo[s], pose["leg_" + s]
            Df = rot(Z, lg["yaw"]) @ rot(X, lg["heel"])
            ball = Vector((lg["pos"][0], -lg["pos"][1], si["ball0"].z + lg["pos"][2]))
            ankle = ball - Df @ si["ankle_to_ball0"]
            legs[s] = (Df, ankle)
        for _ in range(3):
            worst = 0.0
            for s in ("l", "r"):
                hip = H0["pelvis"] + offset + Dp @ (H0["thigh_" + s] - H0["pelvis"])
                over = (legs[s][1] - hip).length - self.leg_len * 0.985
                worst = max(worst, over)
            if worst <= 1e-5:
                break
            offset.z -= worst * 1.05

        Dw["pelvis"], Hd["pelvis"] = Dp, H0["pelvis"] + offset

        ch = pose["chest"]
        Dc_total = lean(pv["yaw"] + ch["yaw"], pv["pitch"] + ch["pitch"], pv["roll"] + ch["roll"])
        Dw["spine_01"] = blend_rot(Dp, Dc_total, 0.30)
        Dw["spine_02"] = blend_rot(Dp, Dc_total, 0.65)
        Dw["spine_03"] = Dc_total
        for name in ("spine_01", "spine_02", "spine_03"):
            Hd[name] = self._child_head(name, Dw, Hd)
        Dc = Dw["spine_03"]

        hd = pose["head"]
        Dh = lean(hd["yaw"], hd["pitch"], hd["roll"])
        Dw["neck_01"] = blend_rot(Dc, Dh, 0.45)
        Hd["neck_01"] = self._child_head("neck_01", Dw, Hd)
        Dw["head"] = Dh
        Hd["head"] = self._child_head("head", Dw, Hd)

        ctx = {"chest_R": Dc,
               "chest_o": Hd["spine_03"] + Dc @ (self.chest_origin0 - H0["spine_03"]),
               "head_R": Dh,
               "head_o": Hd["head"] + Dh @ (self.head_origin0 - H0["head"])}

        for s in ("l", "r"):
            si, arm = sideinfo[s], pose["arm_" + s]
            sg = si["sign"]
            clav = "clavicle_" + s
            Dw[clav] = Dc @ rot(Y, -sg * arm.get("shrug", 0.0)) @ rot(Z, -sg * arm.get("protract", 0.0))
            Hd[clav] = self._child_head(clav, Dw, Hd)
            S = Hd[clav] + Dw[clav] @ (H0["upperarm_" + s] - H0[clav])
            ctx["shoulder_" + s] = S
            W = Vector((0.0, 0.0, 0.0))
            wsum = 0.0
            for w, spec in arm["targets"]:
                W += self._resolve_target(spec, ctx, s) * w
                wsum += w
            W /= max(wsum, 1e-6)
            if "jitter" in arm:
                W += Dc @ lfu(arm["jitter"])
            # elbow hint: 'down' swung outwards by the swivel angle
            if "elbow_dir" in arm:
                hint = Vector(arm["elbow_dir"])
            else:
                n = (W - S)
                n = n.normalized() if n.length > 1e-6 else Vector((0, -1, 0))
                down = Dc @ Vector((0.0, 0.35, -1.0))
                down = down - n * down.dot(n)
                if down.length < 1e-4:
                    down = Dc @ Vector((0.0, 1.0, 0.0))
                    down = down - n * down.dot(n)
                down.normalize()
                out = n.cross(down)
                if out.dot(Dc @ (X * sg) + X * (sg * 1.2)) < 0:   # away from the midline
                    out = -out
                a = math.radians(arm.get("elbow", 0.0))
                hint = down * math.cos(a) + out * math.sin(a)
            E, W = self._two_bone(S, W, si["L1"], si["L2"], hint)
            u, w_ = (E - S).normalized(), (W - E).normalized()
            h = u.cross(w_)
            h = h.normalized() if h.length > 1e-5 else frame(u, hint).col[2].copy()
            ua, la, hand = "upperarm_" + s, "lowerarm_" + s, "hand_" + s
            Dw[ua] = frame(u, h) @ frame(si["u0"], si["h0"]).transposed()
            Dw[la] = frame(w_, h) @ frame(si["w0"], si["h0"]).transposed()
            Hd[ua], Hd[la], Hd[hand] = S, E, W
            # hand: knuckles follow the forearm, palm set by pronation
            n_neutral = h * sg
            p = math.radians(arm.get("pron", 0.0))
            n = n_neutral * math.cos(p) + w_.cross(n_neutral) * (sg * math.sin(p))
            k = w_
            wrist = arm.get("wrist", 0.0)
            if abs(wrist) > 1e-3:
                k = (Matrix.Rotation(math.radians(wrist), 3, k.cross(n)) @ k)
            Dw[hand] = frame(k, n) @ si["hand_frame0"].transposed()
            # fist
            curl_axis = si["k0"].cross(si["n0"]).normalized()
            fist = arm.get("fist", 1.0)
            for f in FINGERS:
                cum = 0.0
                for j, ang in enumerate((72.0, 96.0, 62.0)):
                    cum += ang * fist
                    name = "%s_0%d_%s" % (f, j + 1, s)
                    Dw[name] = Dw[hand] @ Matrix.Rotation(math.radians(cum), 3, curl_axis)
                    Hd[name] = self._child_head(name, Dw, Hd)
            # thumb wraps across the front of the curled fingers
            for j in range(3):
                name = "thumb_0%d_%s" % (j + 1, s)
                q = Quaternion().slerp(si["thumb_q"][j], fist)
                Dw[name] = Dw[hand] @ q.to_matrix()
                Hd[name] = self._child_head(name, Dw, Hd)

        for s in ("l", "r"):
            si, lg = sideinfo[s], pose["leg_" + s]
            sg = si["sign"]
            Df, ankle = legs[s]
            th, ca, ft, bl = "thigh_" + s, "calf_" + s, "foot_" + s, "ball_" + s
            hip = Hd["pelvis"] + Dp @ (H0[th] - H0["pelvis"])
            if "knee_dir" in lg:
                hint = Vector(lg["knee_dir"])
            else:
                yaw_mid = 0.5 * (lg["yaw"] + pv["yaw"]) + sg * (8.0 + lg.get("knee", 0.0))
                hint = rot(Z, yaw_mid) @ Vector((0.0, -1.0, 0.12))
            K, A = self._two_bone(hip, ankle, si["T1"], si["T2"], hint)
            u, w_ = (K - hip).normalized(), (A - K).normalized()
            h = u.cross(w_)
            if h.length > 1e-5:
                h.normalize()
            else:
                h = (Dp @ si["th0"]).normalized()
            Dw[th] = frame(u, h) @ frame(si["tu0"], si["th0"]).transposed()
            Dw[ca] = frame(w_, h) @ frame(si["tw0"], si["th0"]).transposed()
            Hd[th], Hd[ca], Hd[ft] = hip, K, A
            Dw[ft] = Df
            Dw[bl] = rot(Z, lg["yaw"]) @ rot(X, min(0.0, lg["heel"]))
            Hd[bl] = self._child_head(bl, Dw, Hd)
        return Dw, offset, Hd

    # ------------------------------------------------------------------ apply
    def local_rotations(self, Dw):
        """World deltas -> per-bone local quaternions (pose_bone basis)."""
        full, out = {}, {}
        for name in self.order:
            p = self.parent[name]
            Db = Dw.get(name)
            if Db is None:
                Db = full[p] if p else I3
            full[name] = Db
            Dpar = full[p] if p else I3
            R0 = self.R0[name]
            out[name] = (R0.transposed() @ Dpar.transposed() @ Db @ R0).to_quaternion()
        return out

    def apply(self, pose, frame_no=None, prev=None, keyed=None):
        """Pose the armature. If frame_no is given, insert keyframes.
        `prev` (dict) keeps quaternion continuity between frames."""
        Dw, offset, Hd = self.solve(pose)
        self.last_Dw = Dw
        quats = self.local_rotations(Dw)
        pb = self.arm.pose.bones
        for name, q in quats.items():
            if name == "Root":
                continue
            bone = pb[name]
            if prev is not None:
                last = prev.get(name)
                if last is not None and last.dot(q) < 0.0:
                    q.negate()
                prev[name] = q.copy()
            bone.rotation_mode = 'QUATERNION'
            bone.rotation_quaternion = q
            if frame_no is not None and (keyed is None or name in keyed):
                bone.keyframe_insert("rotation_quaternion", frame=frame_no)
        pelvis = pb["pelvis"]
        pelvis.location = self.R0["pelvis"].transposed() @ offset
        if frame_no is not None:
            pelvis.keyframe_insert("location", frame=frame_no)
        return Hd

    def animated_bones(self):
        skip = ("index_", "middle_", "ring_", "pinky_", "thumb_")
        return {n for n in self.order if n != "Root" and not n.startswith(skip)}
