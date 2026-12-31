"""Poses by bone direction: {bone: (direction, twist in degrees)}, armature space, +X = athlete's left, -Y = forward."""
import math

from mathutils import Euler, Matrix, Vector


def order(rig):
    out, todo = [], [b for b in rig.data.bones if b.parent is None]
    while todo:
        b = todo.pop(0); out.append(b); todo.extend(b.children)
    return out


def clear(rig):
    for p in rig.pose.bones:
        p.matrix_basis = Matrix.Identity(4)


def apply(rig, dirs, offset=(0, 0, 0)):
    """dirs[bone] = (dir or None, twist) sets the armature-space direction; bones not listed follow their parent."""
    D = {}
    for b in order(rig):
        Dp = D[b.parent.name] if b.parent else Matrix.Identity(3); R0 = b.matrix_local.to_3x3(); cur = Dp
        if b.name in dirs:
            d, tw = dirs[b.name]; d0 = Dp @ (b.tail_local - b.head_local).normalized()
            if b.name.startswith("hand"):                                # the hand bone is a stub: aim along the middle knuckle
                d0 = Dp @ (rig.data.bones["middle_01" + b.name[-2:]].head_local - b.head_local).normalized()
            d = Vector(d).normalized() if d is not None else d0
            cur = Matrix.Rotation(math.radians(tw), 3, d) @ d0.rotation_difference(d).to_matrix() @ Dp
        D[b.name] = cur
        p = rig.pose.bones[b.name]; m = (R0.inverted() @ Dp.inverted() @ cur @ R0).to_4x4()
        if b.parent is None:
            m.translation = R0.inverted() @ Vector(offset)
        p.matrix_basis = m
    return D


def both(d):
    """Mirrors every *_l entry to the right side."""
    out = dict(d)
    for k, (v, t) in d.items():
        if k.endswith("_l"):
            out[k[:-2] + "_r"] = ((-v[0], v[1], v[2]) if v is not None else None, -t)
    return out


def neutral(rig):
    """A-pose: arms about 45 degrees down in the frontal plane, elbows 10 degrees soft, hands in line, palms down and in."""
    a, e = math.radians(47), math.radians(10)
    up = Vector((math.cos(a), 0.0, -math.sin(a))); lo = up * math.cos(e) + Vector((0, -1, 0)) * math.sin(e)
    apply(rig, both({"upperarm_l": (up, 0), "lowerarm_l": (lo, 0), "hand_l": (lo + Vector((0, -0.03, 0)), 0)}))


# relaxed stance of the character sheet
STANCE = {
    "clavicle_l": ((0.180, 0.030, -0.046), 0),
    "upperarm_l": ((0.31, 0.13, -0.95), 8),
    "lowerarm_l": ((0.06, -0.40, -0.91), 16),
    "hand_l": ((-0.06, -0.20, -0.97), 0),
    "thigh_l": ((0.125, -0.085, -0.985), 0),
    "calf_l": ((0.085, 0.095, -0.99), -2),
    "foot_l": ((0.36, -0.82, -0.44), 0),
}


def fist(rig, amount=0.5, sides="lr"):
    """Curls the fingers through their own bones (degrees per joint scale with amount)."""
    for s in sides:
        for f, k in (("index", 0.9), ("middle", 1.0), ("ring", 1.05), ("pinky", 1.1)):
            for j, deg in ((1, 62), (2, 80), (3, 48)):
                p = rig.pose.bones["%s_0%d_%s" % (f, j, s)]; p.matrix_basis = Matrix.Rotation(math.radians(deg * amount * k) * CURL, 4, 'X')
        w = min(1.0, max(0.0, (amount - 0.55) / 0.45))                   # the thumb closes last, over the index finger
        for j, e in THUMB.items():
            rig.pose.bones["thumb_0%d_%s" % (j, s)].matrix_basis = thumb_euler(e, s, w).to_matrix().to_4x4()


# joint angles (degrees, left hand) that lay the thumb on the middle segment of the index finger of a closed fist
THUMB = {1: (39.1, -13.8, -40.7), 2: (-2.2, 0.0, 13.2), 3: (16.0, 0.0, 0.0)}


def thumb_euler(e, side, w=1.0):
    m = 1 if side == "l" else -1
    return Euler([math.radians(v * w) for v in (e[0], e[1] * m, e[2] * m)])


CURL = 1.0


def stance(rig, curl=0.40):
    apply(rig, both(STANCE)); fist(rig, curl)
    for s in "lr":                                                       # the thumb hangs down beside the fingers
        for j, e in {1: (22, -6, -16), 2: (12, 0, 5), 3: (16, 0, 0)}.items():
            rig.pose.bones["thumb_0%d_%s" % (j, s)].matrix_basis = thumb_euler(e, s).to_matrix().to_4x4()
