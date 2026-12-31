"""Dark studio of the character sheet: seamless charcoal backdrop, soft key, two rim lights. Lights follow the camera."""
import math

import bpy
from mathutils import Vector

VIEWS = {"front": (0, 0), "back": (180, 0), "left": (90, 0), "right": (-90, 0), "front_left": (45, 0), "front_right": (-45, 0),
         "ref_front_left": (32, 6), "ref_front_right": (-32, 6), "ref_back_left": (148, 6), "ref_back_right": (-148, 6),
         "back_left": (135, 0), "back_right": (-135, 0), "top": (0, 89.9), "bottom": (0, -89.9), "flu": (35, 30), "top_front": (0, 62), "bottom_front": (0, -52), "topfront": (0, 62)}


def setup(width, height, samples=32, floor=True, cycles=False):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'; sc.eevee.taa_render_samples = samples; sc.eevee.use_raytracing = True; sc.eevee.use_shadows = True
    if cycles:
        sc.render.engine = 'CYCLES'; c = sc.cycles; c.samples = samples; c.use_adaptive_sampling = True; c.adaptive_threshold = 0.02; c.use_denoising = True; c.denoiser = 'OPENIMAGEDENOISE'
        c.max_bounces = 5; c.diffuse_bounces = 3; c.glossy_bounces = 3; c.device = 'CPU'; sc.render.use_persistent_data = True
        pr = bpy.context.preferences.addons['cycles'].preferences
        for t in ('OPTIX', 'CUDA'):
            try:
                pr.compute_device_type = t; pr.get_devices()
            except TypeError:
                continue
            g = [d for d in pr.devices if d.type == t]
            if g:
                for d in pr.devices:
                    d.use = d.type == t
                c.device = 'GPU'; break
    w = bpy.data.worlds.new("FM_Studio"); sc.world = w; w.use_nodes = True; bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.56, 0.54, 0.52, 1); bg.inputs[1].default_value = 0.10
    # the camera sees plain charcoal, the character is lit by the soft grey world
    nt = w.node_tree; lp = nt.nodes.new("ShaderNodeLightPath"); b2 = nt.nodes.new("ShaderNodeBackground"); b2.inputs[0].default_value = (0.0203, 0.0203, 0.0203, 1); b2.inputs[1].default_value = 1
    mx = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(bg.outputs[0], mx.inputs[1]); nt.links.new(b2.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["World Output"].inputs[0])
    piv = bpy.data.objects.new("FM_LightPivot", None); sc.collection.objects.link(piv)

    def area(loc, e, size, t=(0, 0, 1.05), col=(1.0, 0.965, 0.93)):
        l = bpy.data.lights.new("FM_Light", 'AREA'); l.energy = e; l.shape = 'RECTANGLE'; l.size, l.size_y = size; l.color = col
        o = bpy.data.objects.new("FM_Light", l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(t) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); o.parent = piv
    area((-1.8, -2.9, 3.1), 104, (1.3, 1.6)); area((1.9, -3.4, 0.9), 40, (1.4, 1.4), (0, 0, 0.55))
    area((2.3, 2.2, 2.6), 52, (0.5, 2.0)); area((-2.5, 1.9, 2.4), 46, (0.5, 2.0)); area((0.0, 0.3, 4.4), 40, (1.8, 1.0))
    if floor:                                                            # seamless backdrop that turns with the camera
        prof = [(-7.0, 0.0), (3.0, 0.0)] + [(3.0 + 3.0 * math.sin(math.radians(t)), 3.0 - 3.0 * math.cos(math.radians(t))) for t in range(6, 91, 6)] + [(6.0, 11.0)]
        me = bpy.data.meshes.new("FM_Floor"); me.from_pydata([(x, y, z) for y, z in prof for x in (-14, 14)], [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
        for p in me.polygons:
            p.use_smooth = True
        o = bpy.data.objects.new("FM_Floor", me); sc.collection.objects.link(o); o.parent = piv
        m = bpy.data.materials.new("FM_Floor"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.064, 0.0665, 0.069, 1); b.inputs["Roughness"].default_value = 0.75; b.inputs["Specular IOR Level"].default_value = 0.2; me.materials.append(m)
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0; sc.use_nodes = False; sc.render.film_transparent = False
    cam = bpy.data.objects.new("FM_Cam", bpy.data.cameras.new("FM_Cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 85
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = width, height, 100
    for o in bpy.data.objects:
        if o.type == 'ARMATURE' or o.name.startswith("WGT_"):
            o.hide_render = True
    return cam, piv


def aim(cam, piv, view, center=(0, 0, 0.93), height=2.02, ortho=True):
    d, e = (math.radians(v) for v in VIEWS[view]); c = Vector(center); piv.rotation_euler = (math.radians(-62) if view == "bottom_front" else math.radians(-100) if view == "bottom" else 0, 0, d)
    r = 7.5; cam.location = c + Vector((r * math.sin(d) * math.cos(e), -r * math.cos(d) * math.cos(e), r * math.sin(e)))
    cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc = bpy.context.scene; W, H = sc.render.resolution_x, sc.render.resolution_y
    fl = bpy.data.objects.get("FM_Floor")
    if fl:
        fl.hide_render = view.startswith("bottom")
    if ortho:
        cam.data.type = 'ORTHO'; cam.data.ortho_scale = height * max(1.0, W / H)
    else:
        cam.data.type = 'PERSP'; cam.data.sensor_fit = 'VERTICAL'; cam.data.angle = 2 * math.atan(0.5 * height / r)
