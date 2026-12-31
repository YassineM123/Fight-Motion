"""Fight Motion - puts the reference-matched athlete (assets/character/FM_Athlete.blend) into a video scene.

The arena, lights and camera stay those of assets/fm_base.blend; only the character is exchanged, in memory.
Object and bone names are the same as in the old asset, so the motion library plays without changes.
AthleteRig closes the fingers through their own bones: the generic solver turns all four about one axis, which
spreads the index and little finger on the new hands.
"""
import math
import os
import sys

import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "athlete"))
import fm_rig  # noqa: E402
import posing  # noqa: E402

ASSET = os.path.join(ROOT, "assets", "character", "FM_Athlete.blend")
TEXTURES = os.path.join(ROOT, "assets", "character", "textures")
PARTS = ("FM_Body", "FM_Shirt", "FM_Shorts", "FM_Gloves", "FM_ShinGuards")
CURL = {"index": 0.9, "middle": 1.0, "ring": 1.05, "pinky": 1.1}         # as in athlete/posing.py


def load(texture_dir=None):
    """Removes the old athlete from the open scene and appends the new one. Returns the rig object."""
    coll = bpy.data.collections["FM_Character"]
    old = set(coll.all_objects) | {o for o in bpy.data.objects if o.name.startswith("FM_Print_")}
    for o in old:
        bpy.data.objects.remove(o, do_unlink=True)
    names = ("FM_Rig",) + PARTS
    with bpy.data.libraries.load(ASSET, link=False) as (src, dst):
        missing = set(names) - set(src.objects)
        if missing:
            raise RuntimeError("FM_Athlete.blend is missing %s" % sorted(missing))
        dst.objects = list(names)
    for name, ob in zip(names, dst.objects):
        ob.name = name
        coll.objects.link(ob)
    rig = bpy.data.objects["FM_Rig"]
    rig.animation_data_clear()
    rig.hide_render = True
    # plain FK skeleton: the poses are solved in closed form, the animator controls would only cost time
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    for b in [b for b in rig.data.edit_bones if b.name.startswith(("CTRL_", "IK_"))]:
        rig.data.edit_bones.remove(b)
    bpy.ops.object.mode_set(mode='OBJECT')
    for name in PARTS:
        for m in bpy.data.objects[name].modifiers:
            if m.type == 'SUBSURF':
                m.show_render = m.show_viewport = False
    for im in bpy.data.images:
        base = os.path.basename(im.filepath.replace("\\", "/"))
        if im.source == 'FILE' and base.startswith("FM_") and os.path.exists(os.path.join(TEXTURES, base)):
            small = os.path.join(texture_dir, base) if texture_dir else ""
            im.filepath = small if os.path.exists(small) else os.path.join(TEXTURES, base)
            im.reload()
    return rig


class AthleteRig(fm_rig.Rig):
    def solve(self, pose):
        Dw, offset, Hd = super().solve(pose)
        for s in ("l", "r"):
            fist = pose["arm_" + s].get("fist", 1.0)
            for f, k in CURL.items():
                for j, deg in ((1, 62), (2, 80), (3, 48)):
                    self._local("%s_0%d_%s" % (f, j, s), Matrix.Rotation(math.radians(deg * fist * k), 3, 'X'), Dw, Hd)
            w = min(1.0, max(0.0, (fist - 0.55) / 0.45))                  # the thumb closes last, over the index finger
            for j, e in posing.THUMB.items():
                self._local("thumb_0%d_%s" % (j, s), posing.thumb_euler(e, s, w).to_matrix(), Dw, Hd)
        return Dw, offset, Hd

    def _local(self, name, turn, Dw, Hd):
        R0 = self.R0[name]
        Dw[name] = Dw[self.parent[name]] @ R0 @ turn @ R0.transposed()
        Hd[name] = self._child_head(name, Dw, Hd)
