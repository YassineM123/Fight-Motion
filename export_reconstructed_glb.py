"""Export the reconstructed character mesh and packed material for re-rigging."""

import bpy
import sys


output = sys.argv[sys.argv.index("--") + 1]
source = bpy.data.objects["FightMotion | multi-view reconstructed character"]
copy = source.copy()
copy.data = source.data.copy()
bpy.context.scene.collection.objects.link(copy)
copy.name = "FightMotion_Reconstructed_Prepared"
for mod in list(copy.modifiers):
    copy.modifiers.remove(mod)
copy.parent = None
copy.matrix_world.identity()
for ob in bpy.context.scene.objects:
    ob.select_set(ob == copy)
bpy.context.view_layer.objects.active = copy
bpy.ops.export_scene.gltf(filepath=output, export_format='GLB', use_selection=True,
                          export_apply=True, export_yup=True)
print("FM_EXPORTED_GLB", output)
