"""Stage 7: deliverables.

    blender -b build/s6.blend --python s7_export.py -- blend     -> FM_Athlete.blend  (rig, controls, materials, pose actions)
    blender -b build/s6.blend --python s7_export.py -- fbx       -> FM_Athlete.fbx    (deform skeleton, base meshes, textures by relative path)
    blender -b build/s6.blend --python s7_export.py -- glb       -> FM_Athlete.glb    (packed 4K maps: occlusion, roughness, metallic in one image)"""
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa
import posing

T0 = time.time(); kind = sys.argv[sys.argv.index("--") + 1]
PARTS = ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards"); TEX = os.path.join(OUT, "textures")
rig = bpy.data.objects["FM_Rig"]; OB = {k: bpy.data.objects["FM_" + k] for k in PARTS}; sc = bpy.context.scene
posing.clear(rig)
for b in rig.pose.bones:
    b.rotation_mode = 'XYZ' if b.name.startswith("CTRL_") else 'QUATERNION'


def simple_material(k, packed=None):
    """Plain Principled set-up that exchange formats understand."""
    m = bpy.data.materials.new("M_FM_" + k); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links
    out, bs = N.new("ShaderNodeOutputMaterial"), N.new("ShaderNodeBsdfPrincipled"); L.new(bs.outputs[0], out.inputs[0]); bs.inputs["Specular IOR Level"].default_value = SPECULAR[k]

    def tex(path, srgb_=False):
        t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path, check_existing=True); t.image.colorspace_settings.name = 'sRGB' if srgb_ else 'Non-Color'; return t
    p = lambda n: os.path.join(TEX, "FM_%s_%s.png" % (k, n))              # noqa: E731
    L.new(tex(p("BaseColor"), True).outputs[0], bs.inputs["Base Color"])
    nm = N.new("ShaderNodeNormalMap"); L.new(tex(p("Normal")).outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
    if packed:
        t = tex(packed); sp = N.new("ShaderNodeSeparateColor"); L.new(t.outputs[0], sp.inputs[0]); L.new(sp.outputs[1], bs.inputs["Roughness"]); L.new(sp.outputs[2], bs.inputs["Metallic"])
        g = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        if not g.interface.items_tree:
            g.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
        gn = N.new("ShaderNodeGroup"); gn.node_tree = g; L.new(sp.outputs[0], gn.inputs["Occlusion"])
    else:
        L.new(tex(p("Roughness")).outputs[0], bs.inputs["Roughness"])
    return m


def strip():
    for o in OB.values():
        for md in list(o.modifiers):
            if md.type in ('SUBSURF', 'MASK'):
                o.modifiers.remove(md)
        for n in ("fm_hidden", "fm_covered"):
            if n in o.vertex_groups:
                o.vertex_groups.remove(o.vertex_groups[n])
        for n in [a.name for a in o.data.attributes if a.name in ("fm_ao", "p0", "p1", "base_co", "fkind", "lip", "fm_head")]:
            o.data.attributes.remove(o.data.attributes[n])
    bpy.ops.object.select_all(action='DESELECT')
    for o in [rig] + list(OB.values()):
        o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = rig


if kind == "blend":
    # collections
    main = bpy.data.collections.new("FM_Athlete"); sc.collection.children.link(main)
    for o in [rig] + list(OB.values()):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        main.objects.link(o)
    for c in list(bpy.data.collections):
        if c not in (main, bpy.data.collections.get("FM_Widgets")) and not c.objects and not c.children:
            bpy.data.collections.remove(c)
    # one-frame actions: the stance of the reference sheet and the rest pose
    for name, fn in (("Reference_Stance", lambda: posing.stance(rig)), ("A_Pose", lambda: posing.clear(rig))):
        fn(); rig.animation_data_create(); act = bpy.data.actions.new(name); act.use_fake_user = True; rig.animation_data.action = act
        for b in rig.pose.bones:
            if b.bone.use_deform:
                b.keyframe_insert("rotation_quaternion", frame=1)
                if b.name in ("Root", "pelvis"):
                    b.keyframe_insert("location", frame=1)
    posing.clear(rig); rig.animation_data.action = bpy.data.actions["A_Pose"]
    sc.frame_set(1); sc.frame_start, sc.frame_end = 1, 250
    for o in OB.values():
        o.select_set(False)
    for im in bpy.data.images:
        if im.source == 'FILE':
            im.filepath = bpy.path.abspath(im.filepath)
    bpy.context.preferences.filepaths.save_version = 0                     # no .blend1 copies
    p = os.path.join(OUT, "FM_Athlete.blend"); bpy.ops.wm.save_as_mainfile(filepath=p)
    bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_as_mainfile(filepath=p)
    print("FM_EXPORT blend", [im.filepath for im in bpy.data.images if im.source == 'FILE'][:2])
elif kind == "fbx":
    strip()
    for k, o in OB.items():
        o.data.materials.clear(); o.data.materials.append(simple_material(k))
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "FM_Athlete.fbx"), use_selection=True, object_types={'ARMATURE', 'MESH'}, apply_scale_options='FBX_SCALE_ALL', use_mesh_modifiers=False, mesh_smooth_type='FACE',
                             use_tspace=True, use_armature_deform_only=True, add_leaf_bones=False, bake_anim=False, path_mode='RELATIVE', primary_bone_axis='Y', secondary_bone_axis='X')
elif kind == "glb":
    strip(); tmp = os.path.join(WORK, "orm"); os.makedirs(tmp, exist_ok=True)
    for k, o in OB.items():
        o.data.materials.clear(); o.data.materials.append(simple_material(k, os.path.join(tmp, "FM_%s_ORM.png" % k)))
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "FM_Athlete.glb"), export_format='GLB', use_selection=True, export_apply=False, export_yup=True, export_tangents=True, export_animations=False,
                              export_skins=True, export_def_bones=True, export_image_format='JPEG', export_jpeg_quality=88, export_morph=False, export_all_influences=False)
print("FM_EXPORTED %s %.1fs" % (kind, time.time() - T0))
