"""Fight Motion Combat - facts about the rig shared by the builder, the animation bake and the export."""
import math

import bpy
from mathutils import Vector

FINGER_PREFIX = ("index_", "middle_", "ring_", "pinky_", "thumb_")
# (bone, next joint, ((twist bone, position along the bone), ...))
TWIST_SEGMENTS = (
    ("upperarm", "lowerarm", (("upperarm_twist_01", 0.02),)),
    ("lowerarm", "hand", (("lowerarm_twist_01", 0.45), ("lowerarm_twist_02", 0.85))),
    ("thigh", "calf", (("thigh_twist_01", 0.02),)),
    ("calf", "foot", (("calf_twist_01", 0.65),)),
)
# cloth bones of the shorts: outward direction for the left leg (x is mirrored for the right one)
CLOTH_DIRS = {"f": (0.0, -1.0), "b": (0.0, 1.0), "o": (1.0, 0.0)}
ROLL_SIGN = "-1"
SIDE_REST = TRUNK_REST = 150.0       # measured on the rest pose by init_readers()

# joint angle readers: the angle at the middle joint, from three joint positions.
# Distances do not see twist, so the shape keys cannot be fooled by a rotating limb, and the same
# drivers work on the exported skeleton (every joint named here is a deform bone).
READERS = {
    "elbow": ("upperarm_%s", "lowerarm_%s", "hand_%s"),
    "knee": ("thigh_%s", "calf_%s", "foot_%s"),
    "ankle": ("calf_%s", "foot_%s", "ball_%s"),
    "hip": ("calf_%s", "thigh_%s", "spine_03"),
    "arm_down": ("lowerarm_%s", "upperarm_%s", "pelvis"),
    "arm_across": ("lowerarm_%s", "upperarm_%s", "upperarm_%o"),
    "side_bend": ("upperarm_%s", "spine_02", "thigh_%s"),
    "trunk": ("breath", "spine_01", "thigh_%s"),
}
# shape keys that need two conditions: (main reader, gate reader, gate ramp)
GATED = {
    "shoulder_up": ("arm_down", "arm_across", (85.0, 125.0)),        # arm raised to the side
    "shoulder_across": ("arm_across", "arm_down", (45.0, 78.0)),     # arm raised to the front / across
}


def joints(reader, s):
    o = "r" if s == "l" else "l"
    return [n.replace("%s", s).replace("%o", o) for n in READERS[reader]]


def read_angle(arm, reader, s):
    reader = GATED[reader][0] if reader in GATED else reader
    a, b, c = (arm.pose.bones[n].head for n in joints(reader, s))
    return math.degrees((a - b).angle(c - b))


def init_readers(arm):
    global SIDE_REST, TRUNK_REST
    SIDE_REST, TRUNK_REST = read_angle(arm, "side_bend", "l"), read_angle(arm, "trunk", "l")


def add_reader_driver(kb, arm, reader, ramp):
    name, s = reader
    parts = [(GATED[name][0], ramp), (GATED[name][1], GATED[name][2])] if name in GATED else [(name, ramp)]
    d = kb.driver_add("value").driver
    d.type = 'SCRIPTED'
    expr, letters = [], iter("abcdef")
    for rd, (lo, hi) in parts:
        A, B, C = joints(rd, s)
        v = []
        for p, q in ((A, B), (C, B), (A, C)):
            ch = next(letters); v.append(ch)
            var = d.variables.new(); var.name = ch; var.type = 'LOC_DIFF'
            for t, bone in zip(var.targets, (p, q)):
                t.id = arm; t.bone_target = bone; t.transform_space = 'WORLD_SPACE'
        x, y, z = v
        expr.append("smoothstep(0,1,(degrees(acos(clamp((%s*%s+%s*%s-%s*%s)/(2*%s*%s),-1,1)))-%.1f)/%.1f)"
                    % (x, x, y, y, z, z, x, y, lo, hi - lo))
    d.expression = "*".join(expr)


def pole_offset(a, b, c):
    n = (c - a).normalized()
    d = (b - a) - n * (b - a).dot(n)
    return d.normalized() * 0.45


def pole_angle(bones, limb, s):
    b1, b2, pole = bones["MCH_ik1_%s_%s" % (limb, s)], bones["MCH_ik2_%s_%s" % (limb, s)], bones["CTRL_pole_%s_%s" % (limb, s)]
    y = b1.tail_local - b1.head_local
    n = (b2.tail_local - b1.head_local).cross(pole.head_local - b1.head_local)
    proj = n.cross(y)
    x = b1.matrix_local.to_3x3().col[0]
    ang = x.angle(proj)
    return -ang if x.cross(proj).angle(y) < math.pi / 2 else ang
