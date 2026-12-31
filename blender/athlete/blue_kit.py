"""Blue-kit twin of the athlete: every red print, seam and edge becomes blue; mesh, rig and logos stay identical.

    .venv python blue_kit.py textures                              -> assets/character/textures_blue/*_BaseColor.png
    blender -b assets/character/FM_Athlete.blend --python blue_kit.py -- blend   -> FM_Athlete_Blue.blend"""
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "character")
OUT = os.path.normpath(OUT)
RED, BLUE = 213.0, (0, 92, 255)          # brand red #D50016 -> #005CFF

if "textures" in sys.argv:
    import numpy as np
    from PIL import Image
    os.makedirs(os.path.join(OUT, "textures_blue"), exist_ok=True)
    for k in ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards"):
        f = "FM_%s_BaseColor.png" % k
        a = np.asarray(Image.open(os.path.join(OUT, "textures", f)).convert("RGB")).astype(np.float32)
        rest = a[..., 1:].max(-1)
        amount = np.clip(a[..., 0] - rest, 0, None)
        amount[amount < 6] = 0                              # neutral greys and skin keep their exact value
        out = a.copy()
        on = amount > 0
        for c in range(3):
            out[..., c][on] = (rest + amount / RED * BLUE[c])[on]
        Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(OUT, "textures_blue", f))
        print(f, "recoloured %.1f %%" % (100 * on.mean()))
else:
    import bpy
    bpy.context.preferences.filepaths.use_relative_paths = False
    for im in list(bpy.data.images):
        base = im.filepath.replace("\\", "/").split("/")[-1]       # not os.path: it reads "//textures/x" as a network share
        if base.endswith("_BaseColor.png"):
            blue = bpy.data.images.load(os.path.join(OUT, "textures_blue", base))
            blue.colorspace_settings.name = im.colorspace_settings.name
            im.user_remap(blue)
            bpy.data.images.remove(im)
    for m in bpy.data.materials:
        if m.name.startswith("FM_"):
            m.name = m.name + "_Blue"
    bpy.context.preferences.filepaths.save_version = 0
    p = os.path.join(OUT, "FM_Athlete_Blue.blend")
    bpy.ops.wm.save_as_mainfile(filepath=p, relative_remap=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    bpy.ops.wm.open_mainfile(filepath=p)                     # report what is really on disk
    print("FM_BLUE", [im.filepath for im in bpy.data.images if im.source == 'FILE' and "BaseColor" in im.filepath])
