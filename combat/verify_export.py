"""Re-imports an exported FBX / GLB into an empty scene and compares it with the Blender project (joint positions, actions, morphs, textures).

  blender -b assets/combat/FightMotion_Combat.blend --python combat/verify_export.py -- --file F [--shot PNG]
"""
import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import preview as PV  # noqa: E402


def joints(arm, bones):
    return np.array([arm.matrix_world @ arm.pose.bones[b].head for b in bones])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    f = os.path.abspath(argv[argv.index("--file") + 1])
    sc = bpy.context.scene
    arm = bpy.data.objects["FM_Rig"]
    chars = [o for o in bpy.data.collections["FM_Character"].all_objects if o.type == 'MESH']
    bones = [b.name for b in arm.data.bones if b.use_deform]
    have = {a.name: a for a in bpy.data.actions if a.name.startswith("FM_")}
    keyref = {o.name: len(o.data.shape_keys.key_blocks) - 1 for o in chars if o.data.shape_keys}
    for o in chars:
        o.hide_viewport = True
    old_a, old_o, old_im = set(bpy.data.actions), set(bpy.data.objects), set(bpy.data.images)
    (bpy.ops.import_scene.gltf if f.endswith("glb") else bpy.ops.import_scene.fbx)(filepath=f)
    new = [o for o in bpy.data.objects if o not in old_o]
    na = next(o for o in new if o.type == 'ARMATURE')
    ms = [o for o in new if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)]
    got = {}
    for a in bpy.data.actions:
        if a not in old_a and any(s.target_id_type == 'OBJECT' for s in a.slots):
            n = a.name.split("|")[-1]
            n = next((k for k in sorted(have, key=len, reverse=True) if n == k or n.startswith(k + ".") or n.startswith(k + "_FightMotion")), n)
            got[n] = a
    miss_b = [b for b in bones if b not in na.data.bones]
    worst, wa, lens = 0.0, "", []
    use = [b for b in bones if b not in miss_b]
    for n, a in sorted(got.items()):
        if n not in have:
            continue
        lo, hi = a.frame_range
        end = int(have[n].frame_end)
        lens.append(abs((hi - lo) - (end - 1)))
        PV.use_action(arm, have[n]); na.animation_data_create()
        na.animation_data.action = a
        if na.animation_data.action_slot is None:
            na.animation_data.action_slot = next(s for s in a.slots if s.target_id_type == 'OBJECT')
        for k in np.linspace(1, end, 5).astype(int):
            sc.frame_set(int(k)); A = joints(arm, use)
            sc.frame_set(int(round(lo)) + int(k) - 1); e = float(np.abs(joints(na, use) - A).max())
            if e > worst:
                worst, wa = e, "%s f%d" % (n, k)
    mk = {o.name: len(o.data.shape_keys.key_blocks) - 1 for o in ms if o.data.shape_keys}
    anim_keys = sum(1 for a in bpy.data.actions if a not in old_a and any(s.target_id_type == 'KEY' for s in a.slots))
    rep = {"file": os.path.basename(f), "mb": round(os.path.getsize(f) / 1e6, 1), "actions": len(set(got) & set(have)), "missing_actions": sorted(set(have) - set(got)), "bones": len(na.data.bones),
           "missing_bones": miss_b, "max_joint_error_mm": round(worst * 1000, 2), "at": wa, "length_error_frames": round(max(lens, default=0), 2), "meshes": sorted(o.name for o in ms),
           "missing_meshes": len(chars) - len(ms), "morphs": sum(mk.values()), "morphs_project": sum(keyref.values()), "actions_with_morph_animation": anim_keys,
           "textures": len([i for i in bpy.data.images if i not in old_im and i.size[0]]), "height_m": round(max((o.matrix_world @ v.co).z for o in ms for v in o.data.vertices), 3)}
    print("FM_VERIFY", json.dumps(rep))
    if "--report" in argv:
        json.dump(rep, open(argv[argv.index("--report") + 1], "w"), indent=1)
    if "--shot" in argv:
        n = next(k for k in ("FM_Kick_HighKick_Rear", *sorted(got)) if k in got)
        act = got[n]; na.animation_data.action = act
        for o in ms:                                   # morph curves of the same clip
            if o.data.shape_keys:
                for a in bpy.data.actions:
                    if a not in old_a and n in a.name:
                        s = next((s for s in a.slots if s.target_id_type == 'KEY' and (s.name_display in (o.data.shape_keys.name, o.name, o.data.name) or a.name.startswith(o.data.shape_keys.name + "|"))), None)
                        if s:
                            o.data.shape_keys.animation_data_create(); o.data.shape_keys.animation_data.action = a; o.data.shape_keys.animation_data.action_slot = s
        sc.frame_set(int(act.frame_range[0]) + have[n].pose_markers[0].frame - 1)
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 700, 700, 100
        sc.render.image_settings.file_format = 'JPEG'; sc.render.filepath = argv[argv.index("--shot") + 1]
        arm.hide_render = True
        for o in chars:
            o.hide_render = True
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
