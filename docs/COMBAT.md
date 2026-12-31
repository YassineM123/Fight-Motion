# Combat animation system

A production rig and a library of 61 named Blender Actions (60 fps) for the existing Fight Motion athlete.
Body, clothing, textures and proportions come unchanged from `assets/fm_base.blend`, which is only read.

| File | Content |
|---|---|
| `assets/combat/FightMotion_Combat.blend` | Editable project: rig, 61 Actions, studio lights |
| `assets/combat/manifest.json` | Every action: category, length, loop flag, travel, impact frames |
| `exports/combat/FightMotion_Combat.fbx` / `.glb` | Game-engine exports: 70 bones, 67 morph targets, all actions |
| `exports/combat/previews/*.mp4` | One 60 fps video per action: front, 3/4, side, back |
| `exports/combat/validation.json` | Measurements of every action |

## Using it in Blender

Open the project, select `FM_Rig`, and pick an Action in the Action Editor or in the Asset Browser
(add `assets/combat` as an asset library; actions are sorted by category). Impact frames are stored as pose
markers. Clips start and end in the same guard, except Idle_Relaxed, the falls (end on the floor) and the recoveries (start there); travelling ones
(footwork, takedowns, stagger) end in it at a new position or angle. So clips can be chained in the NLA editor.

In Pose Mode (bone collections in the armature properties):

* `CTRL_pelvis` moves the body; `FK_*` rings rotate spine, head, arms and legs.
* `CTRL_ik_foot_*` and `CTRL_ik_hand_*` are the IK targets, `CTRL_pole_*` aim knees and elbows.
* Each IK control has `ik_fk` (0 = FK, 1 = IK). Legs are delivered in IK, arms in FK; both sets of controls are
  keyed with the same motion, so switching does not make the pose jump.
* Foot controls have `roll` (heel lift; negative rocks onto the heel) and `toe`.
* Fingers have their own bones. `cloth_*` (shorts) and `breath` (rib cage) can be adjusted by hand.
* Twist bones and the 67 corrective, muscle and cloth-fold shape keys follow the joints automatically.

## Actions (`FM_<name>`)

* **Idle** Relaxed, Fight, Fight_Bounce (loops, with breathing) - **Guard** ToHigh, ToLong, ToLow
* **Boxing** Jab, Cross, Hook_Lead, Hook_Rear, Hook_Liver, Uppercut_Lead, Uppercut_Rear, Jab_Body, Cross_Body, 4 combos
* **Kick** LowKick_Rear, Roundhouse_Rear, Roundhouse_Lead, HighKick_Rear, FrontKick_Lead, FrontKick_Rear, Jab-Cross-LowKick
* **MMA** Knee_Rear, Knee_Lead, Elbow_Rear, Elbow_Lead, Elbow_Up, Takedown_DoubleLeg, Takedown_SingleLeg, Sprawl
* **Defense** Slip_Left/Right, Duck, BobAndWeave, PullBack, Block_High_Left/Right, Block_Body, Parry, Check_LowKick
* **Footwork** Step_Forward/Back/Left/Right, Pivot_Left/Right, LSteps
* **React** Head_Straight, Head_Hook_FromLeft/Right, Body, LegKick, Stagger_Back
* **Fall** Knockdown_Back, Forward_Knees - **Recover** TechnicalStandUp, GetUp_Front

## Engines

Unity and Unreal: import the FBX with animations and blend shapes / morph targets enabled. Web and Godot: use the GLB.
Travel is stored in the `pelvis` bone; `Root` stays at the origin. For root motion, use the pelvis as the root node.
Materials are reduced to one texture each: the procedural fabric detail exists only in Blender.

## Rebuilding

`bash combat/build.sh` runs everything; `rig`, `bake`, `check`, `export` or `video` run one step.
Poses and timing are in `combat/library.py`. `build.sh rig` rebuilds from `fm_base.blend`, and `build.sh bake`
replaces the project file: keep hand-edited animation in a copy.

## How the motion is made, and what is checked

The clips are **keyframed by a motion engine, not retargeted motion capture**. Poses follow the owner's reference
sheets (guard, jab, rear front kick, slip). Speed profiles, hip-shoulder-hand delays and acceleration times were
calibrated on boxing and kicking captures from the CMU database.

`build.sh check` measures the finished file. An action fails when a planted foot slides more than 3 mm in one frame,
a vertex goes more than 15 mm under the floor, a joint leaves its range, equipment and body overlap by more than
15 mm, the balance leaves the supporting feet by more than 16 cm (not applied to travelling and ground clips),
a loop does not close, or the rig differs from the solver by more than 3 mm.

Limits:

* One athlete: takedowns, clinch knees and blocks are animated without an opponent.
* Clothing is bone springs plus fold shapes, not a full cloth simulation. Muscles are shape keys.
* Contacts of up to 14 mm (glove against head, mostly) remain in 12 clips; `validation.json` lists them.
* Peak speeds stay within the measured range (punches up to 8.7 m/s, kicks up to 10.9 m/s) but the straight punches and
  uppercuts are nearer its upper end (7.8-8.7 m/s; the median of the captures is about 6).

Reference data: the data used in this project was obtained from mocap.cs.cmu.edu. The database was created with
funding from NSF EIA-0196217.
