# Episode 01: From Zero to Boxer

Everything is generated from the files in this folder; nothing is edited by hand. Run from the `fightmotion` folder.

| Step | Command | Result |
| --- | --- | --- |
| Narration text and timing | edit `script.py` | |
| Voice | `.venv-tts/Scripts/python.exe episodes/ep01/voice.py` | `build/voice`, `build/voice.json` |
| Choreography and cameras | edit `shots.py`; `check_motion.py` tests feet, jumps and framing | |
| Render | `.venv/Scripts/python.exe episodes/ep01/render.py` | `build/frames`; resumable, only changed shots are rendered again |
| Labels and titles | edit `graphics.py` | |
| Music, effects, mix | `.venv-tts/Scripts/python.exe episodes/ep01/audio.py` | `output/audio` |
| Video | `edit.py part 0 3`, `part 1 3`, `part 2 3`, then `edit.py join 3` | `output/*.mp4` |
| Check | `.venv/Scripts/python.exe episodes/ep01/qc.py` | duration, frames, black and frozen pictures, loudness, contact sheets |
| Subtitles, script, YouTube texts, licences | `package.py` | `output/subtitles`, `output/text` |
| Vertical clips | `promo.py voice`, `promo.py audio` (both `.venv-tts`), `promo.py make 1` to `3` | `output/promos` |
| Thumbnail | `thumb.py render`, `thumb.py compose A` | `output/thumbnail` |
| Editable Blender project | `project_file.py` | `output/blender/FightMotion_EP01.blend` |

In the Blender project every shot is an action per athlete and camera (`EP01_s_a_red`, `EP01_s_a_camera`), placed as NLA strips with a marker at each cut. Textures are linked from `assets/character`.
