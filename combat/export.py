"""Fight Motion Combat - game-engine exports (run inside Blender).

  blender -b assets/combat/FightMotion_Combat.blend --python combat/export.py -- --fmt glb|fbx --out FILE [--only A,B]

The control rig is sampled at 60 fps onto a clean skeleton (Root + deform bones, no constraints), hidden skin is
removed, materials become one texture each.  Correctives, muscles and folds stay as morph targets and are baked.
"""
import os
import sys
import time

import bmesh
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bake as BK  # noqa: E402
import preview as PV  # noqa: E402


def sample(arm, acts, bones):
    """Parent-space pose of every exported bone on every frame."""
    sc = bpy.context.scene
    par = {b: arm.data.bones[b].parent.name if arm.data.bones[b].parent else None for b in bones}
    for b, p in par.items():
        assert p is None or p in par, "%s hangs on the control bone %s" % (b, p)
    rest = {b: arm.data.bones[b].matrix_local.copy() for b in bones}
    loc = {b: ((rest[par[b]].inverted() @ rest[b]) if par[b] else rest[b]).inverted() for b in bones}
    out = {}
    for act in acts:
        PV.use_action(arm, act)
        n, prev = int(act.frame_end), {}
        Q, L = {b: np.zeros((n, 4)) for b in bones}, {b: np.zeros((n, 3)) for b in bones}
        for f in range(n):
            sc.frame_set(f + 1)
            M = {b: arm.pose.bones[b].matrix.copy() for b in bones}
            for b in bones:
                m = loc[b] @ (M[par[b]].inverted() @ M[b] if par[b] else M[b])
                q = m.to_quaternion()
                if f and q.dot(prev[b]) < 0:
                    q.negate()
                prev[b] = q
                Q[b][f] = q; L[b][f] = m.translation
        out[act.name] = (n, Q, L, bool(act.use_cyclic), [(m.name, m.frame) for m in act.pose_markers])
    return out


def strip_rig(arm, bones):
    arm.animation_data_clear()
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        pb.custom_shape = None
        pb.rotation_mode = 'QUATERNION'
        pb.matrix_basis.identity()
    if arm.data.animation_data:
        arm.data.animation_data_clear()
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for b in list(arm.data.edit_bones):
        if b.name not in bones:
            arm.data.edit_bones.remove(b)
    bpy.ops.object.mode_set(mode='OBJECT')
    for c in arm.data.collections_all:
        c.is_visible = True


def write(arm, name, data):
    n, Q, L, cyc, marks = data
    act = bpy.data.actions.new(name); act.use_fake_user = True
    arm.animation_data_create(); arm.animation_data.action = act
    arm.pose.bones["pelvis"].keyframe_insert("location", frame=1)
    for fc in list(act.fcurves):
        act.fcurves.remove(fc)
    for b in Q:
        for path, v, tol, rest in (("rotation_quaternion", Q[b], 0.0003, (1, 0, 0, 0)), ("location", L[b], 0.0001, (0, 0, 0))):
            if path == "location" and np.abs(v).max() < 2e-4:
                continue
            idx = BK.reduce_keys(v, tol)
            for k in range(v.shape[1]):
                fc = act.fcurves.new('pose.bones["%s"].%s' % (b, path), index=k, action_group=b)
                fc.keyframe_points.add(len(idx))
                co = np.empty(len(idx) * 2); co[0::2] = idx + 1; co[1::2] = v[idx, k]
                fc.keyframe_points.foreach_set("co", co)
                fc.keyframe_points.foreach_set("interpolation", np.ones(len(idx), dtype=np.int32))
                fc.update()
    act.frame_start, act.frame_end, act.use_frame_range, act.use_cyclic = 1, n, True, cyc
    for nm, f in marks:
        act.pose_markers.new(nm).frame = f


def simple_material(m):
    """One Principled shader with one texture: what FBX and glTF can carry."""
    img = bpy.data.images[m["fm_export_texture"]]
    old = next((x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'), None)
    val = {k: old.inputs[k].default_value for k in ("Roughness", "Metallic")} if old else {}
    t = m.node_tree; t.nodes.clear()
    p, o, i = (t.nodes.new(k) for k in ("ShaderNodeBsdfPrincipled", "ShaderNodeOutputMaterial", "ShaderNodeTexImage"))
    i.image = img
    t.links.new(i.outputs["Color"], p.inputs["Base Color"]); t.links.new(p.outputs["BSDF"], o.inputs["Surface"])
    for k, v in val.items():
        p.inputs[k].default_value = v
    if m.get("fm_print"):
        t.links.new(i.outputs["Alpha"], p.inputs["Alpha"])
        m.surface_render_method = 'BLENDED'


def clean_mesh(ob, bones):
    for m in list(ob.modifiers):
        if m.type != 'ARMATURE':
            ob.modifiers.remove(m)
    g = ob.vertex_groups.get("fm_hidden") if ob.name == "FM_Body" else None      # the kit carries the group too, but only skin is masked
    if g:
        bm = bmesh.new(); bm.from_mesh(ob.data)
        dl = bm.verts.layers.deform.active
        gone = [v for v in bm.verts if g.index in v[dl]]
        bmesh.ops.delete(bm, geom=gone, context='VERTS')
        bm.to_mesh(ob.data); bm.free()
        ob.vertex_groups.remove(g)
    for g in list(ob.vertex_groups):
        if g.name not in bones:
            ob.vertex_groups.remove(g)
    for u in [u.name for u in ob.data.uv_layers if not u.active_render]:
        ob.data.uv_layers.remove(ob.data.uv_layers[u])
    for a in [a.name for a in ob.data.color_attributes]:
        ob.data.color_attributes.remove(ob.data.color_attributes[a])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    fmt, out, only = arg("--fmt"), os.path.abspath(arg("--out")), arg("--only")
    t0 = time.time()
    arm = bpy.data.objects["FM_Rig"]
    meshes = [o for o in bpy.data.collections["FM_Character"].all_objects if o.type == 'MESH']
    acts = sorted((a for a in bpy.data.actions if a.name.startswith("FM_") and (not only or any(w in a.name for w in only.split(",")))), key=lambda a: a.name)
    names = {a.name for a in acts}
    bones = ["Root"] + [b.name for b in arm.data.bones if b.use_deform]
    for o in meshes:
        o.hide_viewport = True                      # the skeleton alone samples much faster
    data = sample(arm, acts, bones)
    print("FM_EXPORT sampled %d actions %.0f s" % (len(data), time.time() - t0), flush=True)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    strip_rig(arm, set(bones))
    for o in meshes:
        o.hide_viewport = False
        for m in o.data.materials:
            if o.name.startswith("FM_Print_"):
                m["fm_print"] = 1
        clean_mesh(o, set(bones))
        o.data.name = o.name
        if o.data.shape_keys:
            o.data.shape_keys.name = o.name
    for m in {m for o in meshes for m in o.data.materials}:
        simple_material(m)
    tex = os.path.join(os.path.dirname(out), "textures")
    os.makedirs(tex, exist_ok=True)
    for im in {bpy.data.images[m["fm_export_texture"]] for o in meshes for m in o.data.materials}:
        p = os.path.join(tex, os.path.splitext(im.name)[0] + ".png")          # FBX only carries images that exist as files
        if fmt == "fbx":
            im.file_format = 'PNG'; im.save(filepath=p)
            if im.packed_file:
                im.unpack(method='REMOVE')
            im.source = 'FILE'; im.filepath = p; im.reload()
    keep = {arm, *meshes}
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    for n in sorted(names):
        write(arm, n, data[n])
    print("FM_EXPORT rebuilt %.0f s" % (time.time() - t0), flush=True)
    first = "FM_Idle_Fight" if "FM_Idle_Fight" in names else sorted(names)[0]
    PV.use_action(arm, bpy.data.actions[first])
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, int(bpy.data.actions[first].frame_end); sc.frame_set(1)
    arm.name = "FightMotion"
    for o in bpy.context.view_layer.objects:
        o.select_set(o in keep)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if fmt == "glb":
        bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_animations=True, export_animation_mode='ACTIONS',
                                  export_force_sampling=True, export_frame_range=False, export_anim_slide_to_zero=True, export_optimize_animation_size=True, export_def_bones=False, export_skins=True,
                                  export_morph=True, export_morph_normal=False, export_morph_animation=True, export_extras=False,
                                  export_image_format='AUTO', export_yup=True, export_apply=False)
    else:
        bpy.ops.export_scene.fbx(filepath=out, use_selection=True, object_types={'ARMATURE', 'MESH'}, use_mesh_modifiers=False, mesh_smooth_type='FACE',
                                 add_leaf_bones=False, use_armature_deform_only=False, apply_scale_options='FBX_SCALE_ALL', bake_anim=True,
                                 bake_anim_use_all_actions=True, bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                                 bake_anim_simplify_factor=0.0, path_mode='COPY', embed_textures=True)
    print("FM_EXPORTED %s %.1f MB %.0f s" % (out, os.path.getsize(out) / 1e6, time.time() - t0))


if __name__ == "__main__":
    main()
