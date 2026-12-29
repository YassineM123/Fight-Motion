# Motion control

Fight Motion does not ask a diffusion model to *guess* what a jab looks like.
Every frame is driven by explicit joint data, so the biomechanics are the same
on every render and the character cannot morph.

There are three ways to supply the motion. All three end in the same analytic
rig solver (`blender/fm_rig.py`), so they share the character, the camera and
the quality checks.

| Source | Command | What happens |
|---|---|---|
| Text prompt | `fm make NAME --prompt "jab, cross, lead hook"` | Technique names are found in the text (aliases included) and played from the technique library |
| Explicit timeline | edit `motion` in `projects\NAME\project.json` (see `examples\custom_timeline_scene.json`) | You script each beat: technique, speed, hold, repeats, rest |
| Reference video | `fm make NAME --motion-video clip.mp4` | Pose tracking -> 3D retargeting -> the same rig |

## 1. The technique library - `motions/techniques.json`

Fourteen techniques ship with the project:

`jab` `cross` `lead_hook` `rear_hook` `uppercut` `lead_uppercut` `liver`
`body_jab` `body_cross` `teep` `knee` `slip_left` `slip_right` `duck`

Each technique is a short list of key poses that override the guard pose.
Units are metres and degrees for a 1.80 m athlete in orthodox stance; southpaw
is mirrored automatically (`--stance southpaw`, or the word "southpaw" in the
prompt).

```json
"jab": {
  "label": "JAB", "aliases": ["lead straight"], "impact": 0.12, "recover": 0.2,
  "keys": [
    {"t": 0.12, "ease": "snap", "chain": 0.06, "pose": {
      "pelvis": {"pos": [0.0, 0.055, -0.08], "yaw": -48, "pitch": 5},
      "chest":  {"yaw": -16, "pitch": 9},
      "arm_l":  {"at": {"space": "punch", "l": 0.03, "u": 1.45, "ext": 0.975}, "elbow": 55, "pron": 88},
      "leg_r":  {"heel": 26}
    }}
  ]
}
```

* `pelvis`, `chest`, `head` - `yaw` (+ = turn left), `pitch` (+ = lean towards
  the opponent), `roll` (+ = lean to the athlete's left). Chest values are added
  to the pelvis values, which is what produces hip-then-shoulder rotation.
* `arm_l` / `arm_r` - where the fist goes (`at`), plus `elbow` swivel
  (0 = down, 90 = out to the side), `pron` (0 = thumb up, 90 = palm down,
  -90 = palm up), `shrug`, `protract`.
* Hand target spaces: `head` (glued to the face: guards), `chest` (turns with
  the torso: loaded positions), `world` (fixed point above the stance: impact
  of hooks and uppercuts), `punch` (straight punches: lateral offset `l`,
  height `u`, extension `ext`; the forward reach is solved from the arm length).
* `leg_l` / `leg_r` - `pos` of the ball of the foot on the floor, `yaw` of the
  foot, `heel` lift, `knee` flare. If a foot target is out of reach the hips
  drop automatically instead of stretching the leg.
* `t` - time of the key at fight speed; `ease` - `snap`, `whip`, `smooth`,
  `linear`; `chain` - delay hips -> shoulders -> hand (the kinetic chain).

Elbows and knees are solved in closed form (two-bone IK), so limbs keep their
length exactly. The solver was checked against Blender's own evaluation of the
baked animation: the worst joint position error is below one micrometre.

### Adding or tuning a technique

1. Copy an existing entry, give it a new id, label and aliases.
2. Review the impact pose from the front and the side:
   `powershell tools\devloop.ps1 -Ids "my_technique" -Views "front,side"`
3. `fm build --cards-only` renders its illustration card.
4. It is now available to prompts, timelines and batches.

The library covers boxing strikes, head movement, a front kick (`teep`) and a
knee strike. Round kicks need a foot-roll parameter the leg solver does not
have yet, and grappling is out of scope for a single-athlete rig.

## 2. Explicit timelines

A scene's `motion` block can use the `segments` builder:

```json
"motion": {"builder": "segments", "segments": [
  {"type": "idle", "duration": 0.6},
  {"type": "technique", "id": "jab",   "speed": 0.5, "hold": 0.5},
  {"type": "combo", "ids": ["jab", "cross", "lead_hook"], "speed": 1.0, "repeat": 3, "rest": 0.5}
]}
```

The overlay timing (highlighted technique, progress bars, impact flash) is
computed from the same timeline, so graphics and motion can never drift apart
(the renderer stores the timeline it actually used in `motion.json`, and the
overlays read it from there).

Transitions are planned, not just concatenated. Before a technique is laid
down, the planner predicts how far the head and hips travel per frame from the
end of the previous move to the new impact pose (forward kinematics of the
trunk). If that would exceed 10 cm per frame - for example a cross thrown
straight out of a deep slip to the other side - the wind-up is lengthened by
exactly the amount needed. A legal, readable movement is the result; the
athlete never teleports to keep a tempo.

A scene's `camera` block moves the camera: `{"orbit": 8.0, "push": 0.05}`
drifts 8 degrees around the athlete and pushes in 5 % over the scene. The
framing check uses the moving camera, so a camera move that would cut off a
hand or foot fails QC.

Other keys of the `camera` block, with their defaults (portrait / landscape):

| Key | Default | Meaning |
|---|---|---|
| `height` | 1.75 / 1.65 m | Camera height. Head-high and looking down: the feet sit at different heights in the picture, so the stance reads in depth. A hip-high camera (1.0) flattens it |
| `distance` | 3.0 / 3.3 m | Distance to the athlete |
| `target_z` | 1.15 / 0.95 m | Height the camera aims at; raise it to move the athlete down in the frame |
| `lens` | 26 mm | Focal length (36 mm sensor) |
| `shift_x` | 0.075 / -0.075 | Slides the picture sideways without changing the perspective: re-centres the action in portrait, leaves room for the technique list in landscape |
| `azimuth` | 0 | Camera angle around the athlete, degrees |

A scene's `facing` (default 70) turns the athlete instead of the camera:
at 70 the camera sees the chest and the lead side in a three-quarter view,
between 45 and 62 the chest faces the camera squarely, and from about 78 the
back shows during the rotation of hooks and crosses.

## 3. Motion transfer from a reference video

```
fm track clip.mp4 --out track.json --preview tracking_preview.mp4
fm make my_transfer --motion-video clip.mp4 --duration 10
```

Pipeline (`fm_core/mocap.py`):

1. **Pose extraction / skeleton tracking** - MediaPipe Pose Landmarker (heavy
   model, CPU). It returns 33 landmarks with metric 3D coordinates per frame.
2. **Cleaning** - frames where the skeleton jumps implausibly (cuts, fades,
   occlusions) are rejected and re-filled; a median + low-pass filter removes
   jitter (7 Hz for the upper body so punches stay sharp, 4.5 Hz for the legs).
3. **Depth calibration** - monocular depth is the weakest axis. The depth
   scale is fitted so that every limb keeps a constant length whatever
   direction it points in.
4. **Retargeting** - the performer is normalised to the character's
   proportions; hips, spine, head, wrists, elbows and feet become the same pose
   description the library uses.
5. **Foot locking** - the tracker reports hip-centred coordinates, so the root
   motion is rebuilt from the planted foot. Planted feet are pinned exactly
   (zero sliding) and steps are blended.
6. **Cut healing** - a discontinuity in the source is bridged with a short eased
   transition instead of a pop.

The reference video is used for its motion only. Its soundtrack is never read
or copied.

What works well: one person, full body visible, camera roughly still.
What does not: several people, heavy occlusion, extreme close-ups, grappling
on the ground. Fingers are not tracked (fists are closed by the rig).

### Why MediaPipe and not DWPose here

| Tool | Output | Use in this project |
|---|---|---|
| MediaPipe Pose | 2D **and 3D** landmarks, CPU | Drives the 3D rig (needs depth). Installed in `.venv`. |
| DWPose / OpenPose | 2D keypoints only (more accurate in 2D), needs a custom node pack + ONNX models | Would only be needed to *estimate* a pose-control video from pixels. Not installed. |
| Ground-truth skeleton | Exact 2D skeleton from the 3D scene | `fm control NAME` draws the OpenPose-style control video directly - no estimator, no flicker |

So for pose-guided diffusion (`comfy/workflows/FM_05_pose_control_wan22_fun_5B.json`)
the control video comes from the 3D motion itself, and DWPose is not required.

## 4. Quality checks on the motion

Every 3D scene writes `motion.json`, and `fm render` fails the QC stage if any
of these is violated:

* feet below the floor, or a planted foot sliding
* a hip / head / knee / ankle moving more than 12 cm between two frames (a pop)
* elbow or knee angle outside the anatomical range
* any bone changing length (morphing)
* the body leaving the frame
* the baked animation deviating from the planned motion
