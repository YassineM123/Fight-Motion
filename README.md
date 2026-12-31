# Fight Motion - professional 3D sports animation pipeline

Describe a movement (or give a reference video) and get a finished, branded
MP4: a consistent white faceless athlete in black/red Fight Motion equipment,
in a black MMA arena with red neon, with the instructional graphics on top.

```
fm make jab_cross_hook --prompt "jab, cross, lead hook" --duration 20
```

Output: `projects\jab_cross_hook\output\jab_cross_hook_9x16_quality.mp4`
(1080x1920, exactly 30 fps, H.264, no watermark) plus a QC report and a
contact sheet.

## How it works

```
prompt / technique list / reference video / character image
        |
   plan            scenes, seeds, camera            projects\NAME\project.json
        |
   generate        3D engine (Blender, default)     or Wan 2.2 in ComfyUI (optional)
        |
   quality control motion + image checks            *_qc.json, contact sheet
        |
   finish          upscale / frame interpolation where the source needs it
        |
   brand           overlays drawn separately (never diffused)
        |
   assemble        scenes joined, exact fps         output\NAME_<format>_<preset>.mp4
```

Two engines share the pipeline:

* **3D engine (default).** A rigged character and a procedural arena rendered
  with Blender Eevee. Motion is exact joint data: a technique library, an
  explicit timeline, or motion captured from a video. Identity cannot drift
  because the athlete is one asset.
* **Diffusion engine (optional).** Your ComfyUI with Wan 2.2 TI2V 5B, through
  upgraded workflows. On a 4 GB GTX 1650 one 1.7-second 640x352 clip takes
  about two hours, so it is not the production path - see `docs/BENCHMARKS.md`.

## Install

Already installed on this PC. To reinstall or move it:

```
powershell -ExecutionPolicy Bypass -File install.ps1
```

Then start `launch-fightmotion.bat`, or call `fm.bat` from any console.

The intermediate Blender build `assets/character/build/s2.blend` is stored as
`s2.blend.zip` to keep each Git file below GitHub's size limit. If you need
that build stage, extract the ZIP in `assets/character/build/`.

## Commands

| Command | Purpose |
|---|---|
| `fm doctor` | Inspect GPU, RAM, Blender, ffmpeg, ComfyUI, models |
| `fm list` | Techniques, presets, formats, projects |
| `fm make NAME --prompt "..."` | Plan and render in one step |
| `fm new NAME ...` then `fm render NAME` | Plan first, edit `project.json`, render later |
| `fm regen NAME s02 --seed 123` | Regenerate one scene and reassemble |
| `fm rebrand NAME --title "..."` | Change graphics without re-rendering |
| `fm batch examples\batch_example.json` | Many videos in one run |
| `fm track VIDEO --out track.json` | Motion capture from a video |
| `fm control NAME` | Pose-control video for ComfyUI |
| `fm qc VIDEO [--reference REF.mp4]` | Validate any MP4; with `--reference`, compare its look with a reference clip (frame sheet + numbers) |
| `fm build` | Rebuild character, arena, textures, cards after a brand change |
| `fm sheet` | Four views of the 3D athlete under your character sheet (`assets/reference/character_3d_vs_sheet.jpg`) |
| `fm drive NAME --kaggle` | Driving video (3D motion, no graphics) for the free cloud AI pass - see `kaggle/README.md` |
| `fm adopt NAME --clip CLIP.mp4` | Bring a generated clip back: upscale to the project size, graphics in sync, quality checks |
| `fm duo` | "BEGINNER VS PRO": 40 s, 1920x1080, 60 fps, two athletes with the reference-matched character. Writes a clean version and a version with titles to `projects/beginner_vs_pro_v2/output`; run it again to continue an interrupted render. `--character classic` = first version (old character, 30 fps) |

### Options of `make` / `new`

| Option | Values |
|---|---|
| `--prompt` | Free text; technique names and aliases are recognised in order |
| `--techniques` | Explicit list, e.g. `jab,cross,liver` |
| `--duration` | 5, 10, 20, 40, 60 (any number of seconds) |
| `--format` | `9:16` (1080x1920), `16:9` (1920x1080), `1:1`, `4:5` |
| `--preset` | `fast`, `quality`, `motion_control`, `ultra` |
| `--motion-video` | Reference video whose motion is transferred to the athlete |
| `--image` | Character reference image (colours for the 3D engine; first frame for the diffusion engine) |
| `--title`, `--number`, `--main-title` | Texts of the graphics |
| `--disable` | Overlay elements to switch off, e.g. `illustrations,progress` |
| `--outro` | End on the logo card (last 1.8 s) |
| `--seed`, `--stance` | Reproducible seed; `orthodox` / `southpaw` |
| `--engine comfy` | Generate the scene with Wan 2.2 in ComfyUI instead |

## Presets

| Preset | 3D engine | Use |
|---|---|---|
| FAST | half resolution, 8 samples, Lanczos upscale | previews, timing checks |
| QUALITY | native resolution, 32 samples, ray-traced reflections | delivery |
| MOTION CONTROL | as QUALITY (24 samples); motion from a reference video or an explicit timeline; also writes a pose-control video | motion transfer |
| ULTRA QUALITY | 64 samples, full-resolution ray tracing, motion blur, lower compression | hero shots |

Measured render times are in `docs/BENCHMARKS.md`. Everything is in
`config/presets.json`.

## Long videos, scenes, seeds

* Videos longer than 20 s are split into scenes automatically: the first one
  teaches each technique slowly and then repeats the combination; the following
  ones repeat it from other camera angles and tempos (slow motion, push-in,
  orbit). Scenes are joined without re-encoding.
* Every scene has its own seed in `project.json`. The same project file always
  renders the same frames. `fm regen NAME s03` changes one scene only.
* Rendering is resumable: frames already on disk are kept; a scene is only
  re-rendered when its settings change. Each quality level keeps its own frames
  and its own output file, so a `--draft` or `--preset fast` run never touches
  a finished full-quality render (delete `frames_*` folders you no longer need).

```
projects\NAME\
  project.json                 the plan (edit freely)
  motion\track.json            captured motion (if a reference video was used)
  scenes\s01\frames_<key>\     rendered frames (one folder per quality level)
  scenes\s01\motion.json       biomechanics + framing report
  scenes\s01\scene_<key>.mp4   scene with overlays
  output\NAME_9x16_quality.mp4 final video
  output\..._qc.json           QC report      output\..._contact_sheet.jpg
```

## Quality control

`fm render` ends with a PASS / FAIL report. It checks the file (MP4, H.264,
yuv420p, resolution, exact frame rate as a rational number, frame count,
duration), the picture (black or frozen frames, flicker, sharpness, subject
present and stable in every frame) and the motion (feet on the floor, no
sliding, no joint pops, anatomical joint ranges, constant bone lengths, body
inside the frame). The exit code is 0 only on PASS.

## More

* `docs/MOTION.md` - technique library, timelines, motion capture
* `docs/COMBAT.md` - combat rig, 61 Blender Actions, FBX / GLB exports
* `docs/BRANDING.md` - overlay template, logo, colours, character
* `docs/COMFYUI.md` - the upgraded ComfyUI workflows and their requirements
* `docs/BENCHMARKS.md` - hardware inspection, Wan 2.2 benchmark, limitations
* `kaggle/README.md` - free cloud GPU pass (Wan Animate 2) for a photoreal look on top of the exact 3D motion
* `examples/` - prompts, batch file, custom timeline

## Licences of bundled / downloaded components

* Blender 4.5 LTS - GPL; used as an external renderer
* MPFB 2 add-on - GPL code; the MakeHuman base mesh it generates is CC0
* Barlow Condensed fonts - SIL Open Font License
* MediaPipe pose model - Apache 2.0
* Kaggle path only (downloaded on Kaggle, never to this PC): ComfyUI - GPL-3.0; Wan Animate 2 weights -
  see the model card of `Comfy-Org/Wan-Animate-2` on Hugging Face; Real-ESRGAN - BSD-3-Clause
