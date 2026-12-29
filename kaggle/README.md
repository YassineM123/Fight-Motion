# Free AI look for Fight Motion videos (Kaggle + Wan Animate 2)

Your PC (GTX 1650, 4 GB) renders the **motion** exactly, but it cannot run the diffusion models that
give the photoreal "TikTok" look. This folder moves only that step to a **free Kaggle GPU**:

```
fm make / fm render      ->  exact technique in 3D on your PC (free, deterministic)
fm drive PROJECT --kaggle ->  driving video = the 3D motion without graphics
Kaggle notebook           ->  Wan Animate 2 redraws it with the look of your character picture
fm adopt PROJECT --clip   ->  upscale to 1080p, Fight Motion graphics in sync, quality checks
```

The model receives two things: **one picture of the character** (who) and **the driving video** (what
motion). The background comes from the text prompt. Nothing here costs money and nothing is watermarked.

## What is in this folder

| File | Purpose |
|---|---|
| `FightMotion_WanAnimate2.ipynb` | the notebook you upload to Kaggle |
| `inputs/reference_character.png` | character picture: the front view of your character sheet (834x1484) |
| `inputs/reference_character_3d.png` | alternative: the same character as rendered by this pipeline, in the arena |
| `inputs/reference_character_reel.png` | alternative: a frame of your Fight Motion reel (752x1328) |
| `inputs/*_drive_*.mp4` | driving video(s) made by `fm drive ... --kaggle` |
| `make_notebook.py` | source of the notebook (edit this, then run it to rebuild the `.ipynb`) |
| `dry_run.py` | developer check without a GPU (see "What was tested") |

## One-time setup (about 5 minutes)

1. Create a free account on kaggle.com and **verify your phone number** (Settings -> Phone
   verification). Without it Kaggle gives neither a GPU nor Internet access to notebooks.
2. *Create* -> *New Notebook* -> *File* -> *Import Notebook* -> upload `FightMotion_WanAnimate2.ipynb`.
3. In the right panel, *Input* -> *Upload* -> *New Dataset*: drop in every file of `kaggle/inputs`.
   Any name works (for example `fightmotion-inputs`); keep it **private**.
4. Right panel -> *Session options*: **Accelerator: GPU T4 x2**, **Internet: On**.

## Every video

1. On your PC: `fm drive PROJECT --kaggle`, then add the new `..._drive_s01.mp4` to your Kaggle
   dataset (*Input* -> your dataset -> *New Version*).
2. In the first code cell set `DRIVING_VIDEO` to that file name. For a first look keep `SEGMENTS = 2`
   (5.4 s). Press **Run All**.
3. When the last cell prints `Download this file`, take that MP4 **and the `.json` next to it** from the
   *Output* panel (`/kaggle/working`) and put both in the same folder on your PC.
4. On your PC: `fm adopt PROJECT --clip path\to\fm_ai_....mp4`
   -> `projects\PROJECT\output\PROJECT_9x16_ai....mp4` with the graphics in sync.
5. Happy with the look? Set `START_SECOND = 0` and `SEGMENTS = 0` (whole video) and use
   **Save Version -> Save & Run All (Commit)**. It runs in the background for up to 12 hours with the
   browser closed; the files appear in the *Output* tab of that version.

## Settings (first code cell)

| Setting | Meaning |
|---|---|
| `REFERENCE_IMAGE` | picture of the character. Full body, similar size in the frame as in the driving video |
| `DRIVING_VIDEO` | the motion. Any MP4 works, also a filmed technique you have the rights to |
| `START_SECOND`, `SEGMENTS` | which part to generate. One segment = 81 frames = 2.7 s at 30 fps; `0` = to the end |
| `WIDTH`, `HEIGHT` | 480x848 (9:16). Use 848x480 for 16:9. Larger sizes may not fit a 16 GB T4 |
| `CHARACTER_PROMPT` | the look only: character first, then `Background description: ...` |
| `MOTION_PROMPT` | one sentence about what happens in the driving video |
| `SEED` | same seed + same inputs = same video; change it for another variation |
| `UPSCALE` | also writes a 2x version (960x1696) with Real-ESRGAN - this is the file to download |
| `CACHE_DEVICE` | `"off"` is the safe default. `"cpu"` roughly halves the time but needs about 6 GB more RAM |

## Time and quota

Kaggle currently gives about 30 GPU hours per week (the exact number is shown under your profile ->
*Settings* -> *Quotas*). Each session first downloads about 25 GB of models (a few minutes). The time per
segment on a T4 has **not been measured yet** - the notebook prints it after the first segment together
with an estimate for the rest. Start with 2 segments before you commit a long run.

## What was tested, and what was not

Tested on this PC (`dry_run.py`, ComfyUI 0.50.0 in CPU mode with empty placeholder model files):

- ComfyUI accepts the workflow for the first and for continued segments, with the pose cache on and off;
  the jobs run until the first model loader. The node names and inputs match ComfyUI `v0.50.0`, the
  version the notebook installs.
- The four model files and the upscale model exist at the URLs the notebook downloads from.
- Preparing the inputs, cutting the driving video into segments, resuming after an interruption,
  joining segments without a repeated or missing frame, the final MP4 and the comparison video.
- The Real-ESRGAN upscale step really ran (on the CPU, 30 frames).
- `fm drive` and `fm adopt`, end to end, with a stand-in clip: 1080x1920, 30 fps, graphics in sync, QC pass.

**Not tested: the generation itself.** It needs the real 17 GB model and a 16 GB GPU, and a Kaggle
account that only you can verify. So the first run on Kaggle is the real test. Things that can still go
wrong there, and what to do:

| Message | Fix |
|---|---|
| `No GPU` | Session options -> Accelerator -> GPU T4 x2 |
| download or `git clone` fails | Session options -> Internet -> On (needs the verified phone number) |
| `... was not found in your uploaded dataset` | the file name in the first cell must match the uploaded file exactly |
| `ComfyUI stopped answering ... out of memory` | keep `CACHE_DEVICE = "off"`; add `"--lowvram"` to `EXTRA_COMFY_ARGS`; or use `WIDTH, HEIGHT = 416, 736` |
| `This ComfyUI does not match the workflow` | set `COMFY_REF = "master"`; if it still fails, paste the message to Claude |
| very slow first segment | normal: the first segment also loads the models |
| anything else | download `comfyui_server.log` from the Output panel and paste its last 50 lines to Claude |

## Honest expectations

- The motion follows the 3D render closely, so techniques stay correct - that is the point of this path.
- 480p generation upscaled to 1080p is softer than a native 1080p render. Small text and logos on the
  clothes can smear or change between segments; the Fight Motion graphics are added afterwards and stay
  perfectly sharp.
- Every 2.7 s a new segment starts from the last frame of the previous one. A small jump in background
  detail at these seams is possible. If it is visible, try another `SEED` or `fm adopt ... --deflicker`.
- Two-person scenes (clinch, kimura, knockouts) are outside what the 3D engine animates today.
