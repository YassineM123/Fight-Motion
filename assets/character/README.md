# FightMotion athlete

| File | Use |
| --- | --- |
| `FM_Athlete.blend` | Editable master (Blender 4.5): five meshes, rig with IK/FK and finger controls, materials |
| `FM_Athlete.fbx` | Rigged, all quads, deform skeleton only; reads the maps from `textures/` |
| `FM_Athlete.glb` | Rigged, everything in one file (glTF stores triangles) |
| `FM_Athlete_Blue.blend` | The same athlete in blue (partner / second fighter); reads its colour maps from `textures_blue/`. Rebuild with `blender/athlete/blue_kit.py` |
| `textures/` | `FM_<Part>_<BaseColor, Normal, Roughness, AO>.png`, 4096 x 4096, OpenGL normals (+Y) |
| `renders/` | Previews from every side, comparison sheets |

Meshes: `FM_Body`, `FM_Shirt`, `FM_Shorts`, `FM_Gloves`, `FM_ShinGuards`. Units are metres, the feet stand on z = 0, the character faces -Y in Blender.

## Animating in Blender

Select `FM_Rig` and go to Pose Mode.

- **FK:** rotate the bones directly. Bone names match the existing motion library (`upperarm_l`, `calf_r`, ...).
- **IK:** Object properties > Custom Properties > `IK_arm_l`, `IK_arm_r`, `IK_leg_l`, `IK_leg_r`: 0 = FK, 1 = IK. Then move `IK_hand_*`, `IK_foot_*`; `IK_elbow_*` and `IK_knee_*` aim the joint.
- **Hands:** rotate `CTRL_fist_*` around X. 70 degrees is a closed fist, and the thumb folds over last. `CTRL_index_*`, `CTRL_thumb_*` and so on move one finger.
- **Actions:** `A_Pose` (rest) and `Reference_Stance` (the stance of the character sheet).

The body mesh is complete under the clothes. The modifier `Hide covered skin` leaves the covered part out of renders so that no skin shows through in extreme poses; delete it if you need the bare body (the covered skin sits a few millimetres deeper than the bare skin).

## Rebuilding

From the `fightmotion` folder:

    .venv/Scripts/python.exe blender/athlete/build.py                 # everything, 4K, about 5 minutes
    .venv/Scripts/python.exe blender/athlete/pack_orm.py              # packed maps for the GLB
    blender -b assets/character/build/s6.blend --python blender/athlete/s7_export.py -- blend    # then fbx, glb
    blender -b assets/character/FM_Athlete.blend --python blender/athlete/s8_render.py -- assets/character/renders 1080x1720 front,back

`check_uv.py`, `check_pose.py` and `check_export.py` in `blender/athlete/` test the UVs, the deformation and the exported files.
