"""Fight Motion world - preview pictures of items and maps, rendered with Cycles on the CPU (the GPU stays free).

  blender -b --factory-startup --python world/shoot.py -- --items all            one picture per item
  blender -b --factory-startup --python world/shoot.py -- --items heavy_bag,tire
  blender -b assets/fm_base.blend --python world/shoot.py -- --map gym [--cams wide,close] [--engine eevee]

Pictures go to assets/world/renders/items and assets/world/renders/maps.
"""
import math
import os
import sys
import time

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "blender"), ROOT]
import kit  # noqa: E402
import items  # noqa: E402,F401
from mats import M  # noqa: E402

OUT = os.path.join(ROOT, "assets", "world", "renders")


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return {a[i][2:]: (a[i + 1] if i + 1 < len(a) and not a[i + 1].startswith("--") else "1") for i in range(len(a)) if a[i].startswith("--")}


def cycles(scene, w, h, samples, threads=4):
    scene.render.engine = 'CYCLES'
    c = scene.cycles
    c.device, c.samples, c.use_denoising, c.use_adaptive_sampling = 'CPU', samples, True, True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 5, 2, 3
    scene.render.threads_mode, scene.render.threads = 'FIXED', threads
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGB'
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass


def bounds(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = [ob.matrix_world @ Vector(c) for c in ob.evaluated_get(dg).bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def shoot_items(names, size=640, samples=40):
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    cycles(sc, size, size, samples)
    world = bpy.data.worlds.new("W"); world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.022, 0.026, 1)
    sc.world = world
    st = kit.Part("Studio")
    st.box((40, 40, 0.2), (0, 0, -0.1), mat=kit.flat("FMW_studio_floor", (0.11, 0.115, 0.125), rough=0.42), bevel=0)
    floor = st.finish()
    wl = kit.Part("StudioWall")
    wl.box((40, 0.2, 12), (0, 0.1, 5), mat=M("plaster_dark"), bevel=0)
    wall = wl.finish()
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 60
    lamps = [kit.area("Key", (0, 0, 0), (0, 0, 0), 1, (1, 0.97, 0.93), 1), kit.area("Fill", (0, 0, 0), (0, 0, 0), 1, (0.8, 0.88, 1), 1), kit.area("Rim", (0, 0, 0), (0, 0, 0), 1, (1, 0.9, 0.84), 1)]
    os.makedirs(os.path.join(OUT, "items"), exist_ok=True)
    for n in names:
        t0 = time.time()
        ob = kit.ITEMS[n]()
        kind = kit.KIND[n]
        bpy.context.view_layer.update()
        lo, hi = bounds(ob)
        if kind == "hang":
            ob.location.z = -lo.z + 0.5
        elif kind == "wall" and lo.z < 0.3:
            ob.location.z = 1.5 - (lo.z + hi.z) / 2
        wall.hide_render = kind != "wall"
        bpy.context.view_layer.update()
        lo, hi = bounds(ob)
        c = (lo + hi) / 2
        rad = max((hi - lo).length / 2, 0.12)
        d = Vector((-0.55, -1.0, 0.42)).normalized() if kind != "wall" else Vector((-0.45, -1.0, 0.25)).normalized()
        cam.location = c + d * rad * 3.9
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        for li, off, watts in zip(lamps, ((-1.6, -1.8, 2.0), (2.2, -1.5, 0.6), (1.2, 1.2 if kind != "wall" else -0.4, 2.2)), (55, 16, 26)):
            li.location = c + Vector(off) * rad * 1.6
            li.rotation_euler = (c - li.location).to_track_quat('-Z', 'Y').to_euler()
            li.data.energy, li.data.size = watts * (rad * 1.6) ** 2 * 4, rad * 1.5
        sc.render.filepath = os.path.join(OUT, "items", n + ".png")
        bpy.ops.render.render(write_still=True)
        me = ob.data
        print("FM_ITEM %s %.1fs tris=%d size=%.2f x %.2f x %.2f" % (n, time.time() - t0, sum(len(p.vertices) - 2 for p in me.polygons), *(hi - lo)), flush=True)
        bpy.data.objects.remove(ob)


if __name__ == "__main__":
    A = args()
    if "items" in A:
        names = sorted(kit.ITEMS) if A["items"] == "all" else A["items"].split(",")
        shoot_items(names, int(A.get("size", 640)), int(A.get("samples", 40)))
    if "map" in A:
        import maps  # noqa: E402
        maps.shoot(A["map"], A.get("cams", "wide"), A.get("engine", "cycles"), int(A.get("samples", 64)), A.get("size", "1280x720"))
