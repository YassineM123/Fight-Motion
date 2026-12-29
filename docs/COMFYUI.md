# ComfyUI workflows (optional generative path)

The 3D engine is the production path on this PC (see `BENCHMARKS.md` for why).
ComfyUI stays available for generative shots, and these workflows upgrade your
existing ones. Your original workflows were backed up first and are unchanged:

* originals: `C:\AI-Video\workflows\`
* backup: `C:\AI-Video\backups\2026-12-28_pre-upgrade\`

## Compatibility

Everything in `comfy/workflows` was generated and validated against **your**
installation (ComfyUI 0.50.0, frontend 1.62.3): node types, input names, option
values, link types and model files are checked against its own `/object_info`.

* Custom nodes required: **none**. Only core nodes are used:
  `UNETLoader, CLIPLoader, VAELoader, CLIPTextEncode, ModelSamplingSD3, KSampler,
  VAEDecode, VAEEncode, Wan22ImageToVideoLatent, Wan22FunControlToVideo, LoadImage,
  LoadVideo, GetVideoComponents, ImageFromBatch, ImageScale, ImageBatch,
  CreateVideo, SaveVideo`
* Models required: the three you already have
  (`wan2.2_ti2v_5B_fp16`, `umt5_xxl_fp8_e4m3fn_scaled`, `wan2.2_vae`).
* One workflow needs an additional model that is **not installed** and was
  not downloaded: pose control (see below).

Regenerate / re-validate at any time (ComfyUI running):

```
.venv\Scripts\python.exe comfy\build_workflows.py
```

## The workflows

Open them in ComfyUI with *Workflows > Open* or drag the file onto the canvas.
`install.ps1 -InstallWorkflows` copies them into ComfyUI's workflow browser
(folder *FightMotion*).

| File | Mode | Inputs |
|---|---|---|
| `FM_01_text_to_video_wan22_5B.json` | Text-to-Video | prompt |
| `FM_02_image_to_video_wan22_5B.json` | Image-to-Video, character reference | character image + prompt |
| `FM_03_video_to_video_wan22_5B.json` | Video-to-Video / motion transfer by re-rendering | source video + prompt, `denoise` |
| `FM_04_scene_extension_wan22_5B.json` | Scene extension | previous clip + prompt for the next movement |
| `FM_05_pose_control_wan22_fun_5B.json` | Pose-guided motion control | character image + control video + prompt |
| `FM_06_finish_upscale.json` | Upscale to 1920x1080 / 1080x1920 | clip |
| `FM_07_multi_scene_assembly.json` | Multi-scene | two clips |

`comfy/api/*.json` holds the same graphs in API format; `fm` queues those.

### Character consistency

* The positive prompt always starts with the fixed character / arena
  description (`comfy/prompts.json` -> `character`); change only the action.
* Image-to-Video uses your character image as the first frame, which is the
  strongest identity anchor Wan 2.2 5B offers.
* Seeds are `fixed`, so a clip can be reproduced exactly.
* For guaranteed consistency use the 3D engine: the athlete is one asset.

### Pose control - needs your approval first

`FM_05` uses **Wan 2.2 Fun Control 5B**. Its node (`Wan22FunControlToVideo`) is
part of your ComfyUI, but the model file is not on disk:

```
wan2.2_fun_control_5B_bf16.safetensors   (about 10 GB)  ->  ComfyUI\models\diffusion_models
https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_fun_control_5B_bf16.safetensors
```

It was not downloaded. If you want it, say so (or download it yourself); the
workflow then validates without changes. The control video it needs is made by

```
fm control my_project --kind pose      (OpenPose-style skeleton from the exact 3D motion)
fm control my_project --kind canny     (edge map of the rendered frames)
```

and is also written automatically by the MOTION CONTROL preset
(`projects\NAME\output\control_s01_pose.mp4`).

Other Wan motion-control models that were evaluated and rejected for this PC:

| Model | Why not |
|---|---|
| Wan 2.2 Animate 14B | 14B weights; needs CLIP-vision, face and pose videos; far beyond 4 GB |
| Wan 2.1 VACE 14B / 1.3B | 14B is out of reach; 1.3B is a 480p model from the 2.1 family (different VAE and weights, another download) |
| Wan 2.2 Fun Control 14B (high/low noise pair) | two 14B models |
| Wan 2.2 Fun Control 5B | the only candidate that matches your 5B setup - same speed class as your current test |

## Running diffusion scenes from `fm`

```
fm make gen_test --engine comfy --prompt "throws a jab and a cross" --duration 2 --preset fast
fm make gen_i2v  --engine comfy --image C:\AI-Video\images\my_character.png --prompt "..." --duration 2
fm make gen_v2v  --engine comfy --mode v2v --video projects\NAME\output\NAME_9x16_quality.mp4 --prompt "..."
```

`fm` uploads the inputs, queues the workflow in your running ComfyUI, waits for
the result, then finishes it: deflicker -> motion-compensated interpolation to
exactly 30 fps -> Lanczos upscale to the delivery size -> overlays -> QC.
ComfyUI itself is never restarted or reconfigured, and a job of yours that is
already running is left alone (the new job waits in the queue behind it).

Sizes come from the preset (`config/presets.json` -> `comfy`): FAST 416x256 /
25 frames / 10 steps, QUALITY 640x352 / 41 frames / 20 steps, ULTRA 832x480 /
49 frames / 30 steps.

## Making Wan faster on this PC (optional)

* ComfyUI's log warns that PyTorch is built for CUDA 12.6 and recommends the
  CUDA 13 build. That is a multi-gigabyte download and was not changed.
* Few-step distilled variants of the 5B model have been published (for example
  FastWan 2.2 TI2V-5B). They would cut the step count from 20-30 to roughly
  4-8. That is another multi-gigabyte model download; it was not installed and
  has not been tested here.
* Even with both, 4 GB VRAM keeps every step in "low VRAM" mode with weights
  streamed from RAM; expect minutes per step, not seconds.
