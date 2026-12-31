"""Dark studio of the character sheet: seamless charcoal backdrop, soft key, two rim lights. Lights follow the camera."""
import math

import bpy
from mathutils import Vector

VIEWS = {"front": (0, 0), "back": (180, 0), "left": (90, 0), "right": (-90, 0), "front_left": (45, 0), "front_right": (-45, 0),
         "back_left": (135, 0), "back_right": (-135, 0), "top": (0, 89.9), "bottom": (0, -89.9), "flu": (35, 30), "topfront": (0, 62)}


def setup(width, height, samples=32, floor=True):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'; sc.eevee.taa_render_samples = samples; sc.eevee.use_raytracing = True; sc.eevee.use_shadows = True
    w = bpy.data.worlds.new("FM_Studio"); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.52, 0.54, 0.58, 1); bg.inputs[1].default_value = 0.34
    # the camera sees plain charcoal, the character is lit by the soft grey world
    nt = w.node_tree; lp = nt.nodes.new("ShaderNodeLightPath"); b2 = nt.nodes.new("ShaderNodeBackground"); b2.inputs[0].default_value = (0.0185, 0.0185, 0.0185, 1); b2.inputs[1].default_value = 1
    mx = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(bg.outputs[0], mx.inputs[1]); nt.links.new(b2.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["World Output"].inputs[0])
    piv = bpy.data.objects.new("FM_LightPivot", None); sc.collection.objects.link(piv)

    def area(loc, e, size, t=(0, 0, 1.05), col=(1, 1, 1)):
        l = bpy.data.lights.new("FM_Light", 'AREA'); l.energy = e; l.shape = 'RECTANGLE'; l.size, l.size_y = size; l.color = col
        o = bpy.data.objects.new("FM_Light", l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(t) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); o.parent = piv
    area((-1.9, -2.6, 3.6), 82, (1.2, 1.2)); area((2.9, -2.2, 1.9), 16, (1.6, 2.2))
    area((2.3, 2.2, 2.6), 95, (0.5, 2.0)); area((-2.5, 1.9, 2.4), 80, (0.5, 2.0)); area((0.0, 0.3, 4.4), 40, (1.8, 1.0))
    if floor:
        me = bpy.data.meshes.new("FM_Floor"); me.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)]); o = bpy.data.objects.new("FM_Floor", me); sc.collection.objects.link(o)
        m = bpy.data.materials.new("FM_Floor"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.018, 0.018, 0.018, 1); b.inputs["Roughness"].default_value = 0.75; b.inputs["Specular IOR Level"].default_value = 0.2; me.materials.append(m)
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0; sc.use_nodes = False; sc.render.film_transparent = False
    cam = bpy.data.objects.new("FM_Cam", bpy.data.cameras.new("FM_Cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 85
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = width, height, 100
    for o in bpy.data.objects:
        if o.type == 'ARMATURE' or o.name.startswith("WGT_"):
            o.hide_render = True
    return cam, piv


def aim(cam, piv, view, center=(0, 0, 0.93), height=2.02, ortho=True):
    d, e = (math.radians(v) for v in VIEWS[view]); c = Vector(center); piv.rotation_euler = (0, 0, d)
    r = 7.5; cam.location = c + Vector((r * math.sin(d) * math.cos(e), -r * math.cos(d) * math.cos(e), r * math.sin(e)))
    cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc = bpy.context.scene; W, H = sc.render.resolution_x, sc.render.resolution_y
    fl = bpy.data.objects.get("FM_Floor")
    if fl:
        fl.hide_render = view == "bottom"
    if ortho:
        cam.data.type = 'ORTHO'; cam.data.ortho_scale = height * max(1.0, W / H)
    else:
        cam.data.type = 'PERSP'; cam.data.sensor_fit = 'VERTICAL'; cam.data.angle = 2 * math.atan(0.5 * height / r)
