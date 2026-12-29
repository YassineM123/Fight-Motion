"""Character sheet of the 3D athlete: front / back / left / right on a neutral studio background.

    blender -b assets/fm_base.blend --python blender/character_sheet.py -- --out DIR [--width 460 --height 1000]

Writes view_front.png, view_back.png, view_left.png, view_right.png (rest pose, orthographic camera).
`fm sheet` runs this and puts the four views under the reference sheet."""
import bpy, sys, os, math, argparse
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--width", type=int, default=460)
ap.add_argument("--height", type=int, default=1000)
ap.add_argument("--z0", type=float, default=-0.04)
ap.add_argument("--z1", type=float, default=1.86)
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])

scene = bpy.context.scene
keep = set(bpy.data.collections["FM_Character"].all_objects)
for o in scene.objects:                      # the arena and its lights stay out of the picture
    if o not in keep and o.type != 'CAMERA':
        o.hide_render = True
world = scene.world or bpy.data.worlds.new("FM_SheetWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.022, 0.022, 0.024, 1)
bg.inputs[1].default_value = 1.0
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples = 24
try:
    scene.eevee.use_raytracing = False
except Exception:
    pass
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = a.width, a.height, 100
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
scene.render.image_settings.file_format = 'PNG'
scene.use_nodes = False

cam = scene.camera
cam.animation_data_clear()
cam.data.animation_data_clear()
cam.data.type = 'ORTHO'
cam.data.ortho_scale = a.z1 - a.z0
cam.data.shift_x = cam.data.shift_y = 0.0
zc = (a.z0 + a.z1) / 2
rig = bpy.data.objects.new("FM_SheetLights", None)
scene.collection.objects.link(rig)


def area(name, loc, energy, size):
    d = bpy.data.lights.new(name, 'AREA')
    d.energy, d.size = energy, size
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.parent = rig
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


area("FM_SheetKey", (-2.2, -3.2, 2.6), 260, 2.5)
area("FM_SheetFill", (2.6, -2.6, 1.2), 70, 3.0)
area("FM_SheetRimL", (-2.4, 2.6, 2.2), 160, 1.5)
area("FM_SheetRimR", (2.4, 2.6, 2.2), 160, 1.5)
area("FM_SheetTop", (0, -0.4, 3.6), 90, 2.0)

os.makedirs(a.out, exist_ok=True)
for view, deg in (("front", 0), ("back", 180), ("left", 90), ("right", -90)):
    t = math.radians(deg)
    cam.location = (6 * math.sin(t), -6 * math.cos(t), zc)
    cam.rotation_euler = (Vector((0, 0, zc)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    rig.rotation_euler = (0, 0, t)           # the lights travel with the camera
    scene.render.filepath = os.path.join(a.out, "view_%s.png" % view)
    bpy.ops.render.render(write_still=True)
print("FM_SHEET_DONE", a.out)
