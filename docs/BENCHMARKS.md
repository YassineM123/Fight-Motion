# Benchmarks, hardware and limitations

Measured on this PC on 2026-12-28 and 2026-12-29. This page explains why the 3D engine is the
production path and what the diffusion path can and cannot do here.

## Hardware and software found

| Item | Value |
|---|---|
| GPU | NVIDIA GTX 1650, 4 GB VRAM, driver 560.94 (CUDA 12.6) |
| CPU | Intel i5-9400F, 6 cores / 6 threads, 2.9 GHz |
| RAM | 15.9 GB (+ 15.9 GB page file) |
| Disks | 224 GB SSD, 932 GB HDD; 87 GB free on the work drive |
| OS | Windows 10 Pro for Workstations 19045 |
| ComfyUI | portable 0.50.0, frontend 1.62.3, Python 3.12.10, PyTorch 2.14.1+cu126, started with `--lowvram` |
| Custom nodes | none (1168 core node types) |
| Diffusion model | `wan2.2_ti2v_5B_fp16.safetensors` (9.31 GB) |
| Text encoder | `umt5_xxl_fp8_e4m3fn_scaled.safetensors` (6.27 GB) |
| VAE | `wan2.2_vae.safetensors` (1.31 GB) |

`fm doctor` repeats this inspection at any time.

**Caveat for every timing on this page.** During all measurements another
program on the PC was using the graphics card continuously (40-95 % GPU load
and 2.2-2.4 GB of the 4 GB VRAM). The numbers are therefore pessimistic; with
a free GPU both engines will be faster. See the note at the end.

## Wan 2.2 TI2V 5B benchmark

The benchmark is the job that was already in your ComfyUI queue (your own
image-to-video workflow, unchanged):

| Setting | Value |
|---|---|
| Size / length | 640x352, 41 frames (1.7 s at 24 fps) |
| Sampler | 30 steps, uni_pc, cfg 5, shift 8 |
| Prompt | "The athlete demonstrates an exaggerated incorrect punch, leaning too far forward and briefly losing balance, then resets." |
| Sampling time | 2 h 00 min (240 s per step, range 202-285 s) |
| Total time | 2 h 11 min for 1.7 s of video |

Frame inspection of the result (`ComfyUI\output\boxing_wrong_punch_00001_.webm`):
the body collapses to the floor instead of resetting, the torso anatomy merges
and morphs during the fall, and the prompt's last instruction is ignored. It is
not usable as an instructional clip.

A second, minimal run through the upgraded workflow `FM_01` (text-to-video,
320x192, 9 frames, 3 steps) confirmed the whole chain works on the real server:
228 s in total, 22.9 s per step, H.264 output. About 160 s of every job is fixed
cost (loading the 6 GB text encoder and the 9 GB model through 4 GB of VRAM and
16 GB of RAM).

Cost grows roughly linearly with size x frames x steps:

| Diffusion preset | Size, frames, steps | Estimated time per clip |
|---|---|---|
| FAST | 416x256, 25 frames, 10 steps | about 20 min for 1 s |
| QUALITY | 640x352, 41 frames, 20 steps | about 1.5 h for 1.7 s |
| ULTRA | 832x480, 49 frames, 30 steps | more than 4 h for 2 s |

### What that means for the reference quality

The reference reel is 22 s of 1080x1920 at 30 fps with one stable character and
readable technique. With Wan 2.2 5B on this card:

* 20 s would be about 12 clips of 1.7 s: more than 24 hours of sampling, before
  any retries.
* Each clip is generated independently. Identity, gear and arena drift from
  clip to clip, and anatomy fails inside a clip on fast combat motion (see the
  benchmark result).
* 640x352 has to be upscaled 3x to reach 1080p; an upscaler sharpens what is
  there, it does not restore a consistent body.
* Text is the only motion control in the installed model. Technique-accurate
  biomechanics cannot be prompted reliably.

So the installed diffusion set-up cannot reach the reference on this hardware,
and no additional model changes that: the limit is 4 GB of VRAM, not the choice
of model.

## Decision: 3D engine first

The same result - one consistent athlete, exact technique, fixed arena, 1080p
at 30 fps - is what a real-time 3D renderer does well on a 4 GB card. The
pipeline therefore renders with Blender 4.5 LTS (Eevee) and keeps Wan as an
optional path for short stylised inserts. Motion is joint data (technique
library, explicit timelines, motion capture from video), so it is controlled
and repeatable instead of prompted.

## 3D engine render times

1080x1920, measured on the 20 s test video (600 frames):

| Preset | Settings | Time per frame | 20 s video |
|---|---|---|---|
| `--draft 25` | quarter resolution, 4 samples, no ray tracing | about 5 s | about 50 min |
| QUALITY | full resolution, 32 samples, ray-traced reflections | 9-11 s | 90-107 min |
| QUALITY + motion blur (current default) | as above, character with kit and prints | 16-20 s | 2 h 40 min |

The fixed cost per frame (scene update, compositor, PNG write) is about 4 s, so
low-quality settings save less than their pixel count suggests. When the other
GPU program left Blender less than about 1 GB of VRAM, QUALITY frames took
20-40 s each (38 s with motion blur); if a render is that slow, check the GPU with `fm doctor` first.
Two renders at the same time do not fit in 4 GB - run one at a time.

Motion capture from a reference video runs on the CPU: 672 frames (22 s) were
tracked in about 70 s. Overlays and encoding of a 20 s video take 1-2 minutes.

## What matches the reference, and what does not

Checked by playing the output and inspecting frames next to the reference
(`fm qc VIDEO --reference REF.mp4` writes the side-by-side sheet and numbers).

Matches or exceeds: resolution, exact 30 fps, sharpness, temporal stability (no
flicker, no morphing, no frozen or black frames), character consistency, the
black and red arena look, and the complete instructional overlay layout.

Numbers of the 20 s test video (`fm_test_5punch`, sheet character, render of 2026-12-29 evening)
next to the reference reel:

| Measure | Reference | Test video |
|---|---|---|
| Sharpness (Laplacian variance on the athlete) | 76.6 | 362.7 |
| Luminance flicker (p99 jump, 0-255) | 5.77 | 2.02 |
| Frozen / black frames | 73 / 2 | 0 / 0 |
| Athlete size stability (area variation) | 0.278 | 0.077 |
| Mean brightness (0-255) | 42.0 | 42.3 |
| Red dominance of the grade | 1.49 | 1.40 |
| Mean saturation | 141 | 140 |
| Athlete size in frame (median area) | 0.0189 | 0.0199 |
| Motion energy (median frame difference) | 1.95 | 0.86 |

The lower motion energy is real: the reference camera moves more and its
athlete travels further between techniques. All 24 automatic checks pass.

Three rounds of look development were needed to get there, each compared
frame by frame with the reference: (1) a muscle sculpt, because the smooth base
body looked flat; (2) a room with grey walls, neutral light and a milder grade,
because the first arena was a red void (saturation 202 against 141); (3) a
head-high camera, slimmer legs, a fuller waist and a rear foot that points
forward, because a hip-high camera and heavy thighs turned the fighting stance
into a squat.

A fourth round rebuilt the athlete after the character sheet in
`assets/reference/character_sheet.png`: loose shorts, printed kit, gloves, shin
guards and proportions fitted to the sheet's silhouette (`fm sheet` renders the
comparison).

Still behind the reference:

* **Body detail.** The athlete is the free MakeHuman base mesh with a
  procedural muscle sculpt on top (see `BRANDING.md`). The main muscle groups
  are defined and shaded, but it is still simpler than the hand-sculpted body of
  the reference: no fine striations or veins, smooth legs, a plain egg-shaped head, and
  the shorts have no cloth folds. In punch frames the rear shoulder reads as a
  round black ball under the sleeve. The free Kaggle path (`kaggle/README.md`) exists to close
  this gap by redrawing the render with a video model; it has not been run on
  Kaggle yet. A professionally sculpted
  character rigged to the same skeleton would close this gap (it would replace
  the character in `assets/fm_base.blend`; that swap is manual work in Blender).
* **A character from a photo.** Turning a reference image into a rigged 3D
  character needs an image-to-3D model that does not fit in 4 GB. The 3D engine
  takes the colours from a character image; the image itself is only used as
  the first frame by the diffusion engine.
* **Camera work and edit.** The reference uses hand-made camera moves and cuts.
  The engine offers a drift (orbit / push) per scene and cuts between scenes.
* **Technique coverage.** Boxing strikes, head movement, a front kick and a knee
  are in the library. Round kicks and grappling are not (see `MOTION.md`).

## Optional downloads (not installed - they need your approval)

| Model | Size | What it would add | Expected cost here |
|---|---|---|---|
| `wan2.2_fun_control_5B_bf16.safetensors` | about 10 GB | Pose-guided diffusion: workflow `FM_05` follows the control video exported by `fm control` | Same class as the benchmark: about 2 h per 1.7 s clip |

It would make diffusion clips follow the planned motion, but it would not make
them faster or more consistent between clips, so it is not required for the
production path. With a graphics card of 12 GB or more the diffusion path
becomes practical (the same workflows run unchanged; not measured here).

## Note on the GPU load found during the benchmark

`nvidia-smi` showed a process that is not part of ComfyUI, Blender or this
project holding a little over half of the VRAM and most of the GPU time for the
whole session. It was left untouched. Until it is identified and stopped, every
GPU job on this PC - Wan and the 3D engine alike - runs with roughly half of the
card. Re-run the benchmark afterwards: the timings above should improve.
