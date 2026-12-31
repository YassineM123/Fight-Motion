"""Stage 6: puts the five parts on the skeleton and gives them their PBR materials.

    blender -b build/s2_low.blend --python s6_build.py                  -> build/s6.blend"""
import os
import sys
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa

T0 = time.time()
PARTS = ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards")
rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); rig.name = "FM_Rig"; rig.data.name = "FM_Rig"
for o in list(bpy.data.objects):
    if o is not rig:
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)
OB = {}
for k in PARTS:
    with bpy.data.libraries.load(os.path.join(WORK, "s4_%s.blend" % k)) as (a, b):
        b.objects = [n for n in a.objects if n.startswith("FM_" + k)]
    o = b.objects[0]; o.name = "FM_" + k; o.data.name = "FM_" + k
    rig.users_collection[0].objects.link(o); OB[k] = o


def material(k):
    m = bpy.data.materials.new("FM_%s_Mat" % k); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N, L = nt.nodes, nt.links
    out = N.new("ShaderNodeOutputMaterial"); bs = N.new("ShaderNodeBsdfPrincipled"); L.new(bs.outputs[0], out.inputs[0])
    out.location = (700, 0); bs.location = (400, 0)

    def tex(name, y, srgb_):
        t = N.new("ShaderNodeTexImage"); t.location = (-500, y); t.label = name
        t.image = bpy.data.images.load(os.path.join(OUT, "textures", "FM_%s_%s.png" % (k, name)), check_existing=True)
        t.image.colorspace_settings.name = 'sRGB' if srgb_ else 'Non-Color'; return t
    col, ao, rou, nor = tex("BaseColor", 300, True), tex("AO", 0, False), tex("Roughness", -300, False), tex("Normal", -600, False)
    nm = N.new("ShaderNodeNormalMap"); nm.location = (0, -600); nm.uv_map = OB[k].data.uv_layers.active.name
    # occlusion is multiplied into the colour only partly: the renderer adds its own contact shadows
    mx = N.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.location = (0, 200); mx.inputs[0].default_value = 0.6
    L.new(col.outputs[0], mx.inputs[6]); L.new(ao.outputs[0], mx.inputs[7]); L.new(mx.outputs[2], bs.inputs["Base Color"])
    L.new(rou.outputs[0], bs.inputs["Roughness"]); L.new(nor.outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
    bs.inputs["Specular IOR Level"].default_value = SPECULAR[k]
    if k in ("Shirt", "Shorts"):
        bs.inputs["Sheen Weight"].default_value = 0.012; bs.inputs["Sheen Roughness"].default_value = 0.5
    N.active = col
    return m


def clean_weights(o, most=4):
    """At most four bones per vertex, adding up to exactly one: every engine then deforms the mesh alike."""
    for g in list(o.vertex_groups):
        if g.name not in rig.data.bones and not g.name.startswith("fm_"):
            o.vertex_groups.remove(g)                                    # helper groups of the base mesh
    bones = {g.index: g for g in o.vertex_groups if g.name in rig.data.bones}
    for v in o.data.vertices:
        w = sorted(((g.weight, g.group) for g in v.groups if g.group in bones), reverse=True); s = sum(x for x, _ in w[:most])
        for x, i in w[most:]:
            bones[i].remove([v.index])
        for x, i in w[:most]:
            bones[i].add([v.index], x / s, 'REPLACE')


for k, o in OB.items():
    o.data.materials.clear(); o.data.materials.append(material(k)); clean_weights(o)
    o.parent = rig
    md = o.modifiers.new("Armature", 'ARMATURE'); md.object = rig; md.use_deform_preserve_volume = False
    for p in o.data.polygons:
        p.use_smooth = True; p.material_index = 0
md = OB["Body"].modifiers.new("Hide covered skin", 'MASK'); md.vertex_group = "fm_covered"; md.invert_vertex_group = True; md.show_viewport = False
for k in ("Body", "Shirt", "Shorts"):                                     # rounder outlines in renders; exports use the base mesh
    md = OB[k].modifiers.new("Render smooth", 'SUBSURF'); md.levels = 0; md.render_levels = 1; md.boundary_smooth = 'PRESERVE_CORNERS'; md.show_viewport = False

import posing                                                            # noqa: E402
import controls                                                          # noqa: E402

# ---------------------------------------------------------------- neutral A-pose becomes the rest pose
posing.neutral(rig)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
for k, o in OB.items():
    ev = o.evaluated_get(dg); me = ev.to_mesh(); co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    o["_co"] = 0; o.data["_n"] = len(co) // 3; OB[k] = (o, co)
for k, (o, co) in OB.items():
    o.data.vertices.foreach_set("co", co); o.data.update(); del o["_co"], o.data["_n"]; OB[k] = o
bpy.context.view_layer.objects.active = rig; rig.select_set(True)
bpy.ops.object.mode_set(mode='POSE'); bpy.ops.pose.armature_apply(selected=False); bpy.ops.object.mode_set(mode='OBJECT')
low = min(float(np.array([v.co.z for v in o.data.vertices]).min()) for o in OB.values())
print("FM_GROUND lowest point %.4f m" % low)
controls.build(rig)

bpy.context.scene.unit_settings.system = 'METRIC'; bpy.context.scene.unit_settings.scale_length = 1.0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "s6.blend"))
print("FM_S6 %.1fs" % (time.time() - T0), {k: (len(o.data.polygons), [u.name for u in o.data.uv_layers]) for k, o in OB.items()})
