"""Text deliverables from the single sources (script.py, build/voice.json): python package.py
subtitles (SRT), narration script, YouTube texts, source register."""
import json, os
import script
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "output")
VO = json.load(open(os.path.join(HERE, "build", "voice.json")))["lines"]
mmss = lambda t: "%d:%02d" % (t // 60, t % 60)
def stamp(t): ms = int(round(t * 1000)); return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
def write(name, s): p = os.path.join(OUT, name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8", newline="\n").write(s.strip() + "\n"); return p


def wrap(s, n=42):
    if len(s) <= n: return s
    w = s.split(); k = min(range(1, len(w)), key=lambda k: (max(len(" ".join(w[:k])), len(" ".join(w[k:]))) - (4 if w[k - 1][-1] in ",.?!:" else 0))); return " ".join(w[:k]) + "\n" + " ".join(w[k:])


def cues():
    """phrases joined to readable cues: at most 2 x 42 characters and 5.5 s, a sentence end closes a cue once it lasts 1.2 s"""
    out = []
    for l in VO:
        cur = None
        for p in l["phrases"]:
            if cur and len(cur[2]) + 1 + len(p["text"]) <= 80 and p["t1"] - cur[0] <= 5.5 and not (cur[2][-1] in ".?!" and cur[1] - cur[0] >= 1.2) and p["t0"] - cur[1] < .6: cur[1] = p["t1"]; cur[2] += " " + p["text"]
            else: cur = [p["t0"], p["t1"], p["text"]]; out.append(cur)
    for a, b in zip(out, out[1:] + [[script.DURATION, 0, ""]]): a[1] = min(max(a[1] + .25, a[0] + 1.0, a[0] + len(a[2]) / 20), b[0] - .067)
    return out


def srt():
    c = cues(); write("subtitles/FightMotion_EP01_en.srt", "\n\n".join("%d\n%s --> %s\n%s" % (i + 1, stamp(a), stamp(b), wrap(s)) for i, (a, b, s) in enumerate(c)))
    worst = max(len(s) / (b - a) for a, b, s in c); print("SRT: %d cues, shortest %.2f s, fastest %.1f characters/s, longest row %d" % (len(c), min(b - a for a, b, s in c), worst, max(len(r) for a, b, s in c for r in wrap(s).split("\n"))))
    assert all(a[1] <= b[0] for a, b in zip(c, c[1:])) and all(b > a for a, b, s in c)


def narration():
    s = ["# From Zero to Boxer: narration script", "", "Fight Motion, Episode 01. Running time 5:00. Voice: adult male coach, American English, calm and direct.", ""]
    for c in script.SECTIONS:
        s += ["## %s to %s  %s" % (mmss(c["t0"]), mmss(c["t1"]), c["chapter"]), ""]
        for l in VO:
            if c["t0"] <= l["t0"] < c["t1"]: s += ["**%s**  %s" % (mmss(l["t0"]), " ".join(p["text"] for p in l["phrases"])), ""]
    write("text/Narration_Script.md", "\n".join(s)); print("words:", sum(len(p["words"]) for l in VO for p in l["phrases"]))


YT = """# YouTube package: Episode 01

## Title options

1. Learn Boxing in 5 Minutes: Stance, Footwork, Guard, Jab & Cross
2. Boxing for Beginners: 4 Fundamentals Before You Throw a Punch
3. From Zero to Boxer: The Mistake Most Beginners Make (Episode 01)

Recommended: number 2. It names the audience first and matches the opening line of the video.

## Description

```
Most beginners think boxing starts with throwing punches. It starts with your feet.

In this boxing lesson for beginners you'll learn the four fundamentals: a balanced stance, footwork that never crosses, a guard that protects you, and a clean jab and cross. Every technique is shown in 3D from several angles, with the common mistakes next to the correct version. Then we train together: three guided rounds, no equipment needed.

CHAPTERS
%s

WHAT YOU'LL LEARN
• How to set your feet, weight and knees in a boxing stance
• Which foot moves first in every direction
• Where your hands go before and after each punch
• How the cross gets its power from the floor

NEXT EPISODE
Episode 02: Master Your Defense. Subscribe so you don't miss it.

The stance shown is orthodox (left foot in front). If you're left-handed, mirror everything.
Train in a clear space, start slowly, and stop if something hurts.

Fight Motion teaches combat sports with 3D animation. The coach's voice is computer-generated.

#Boxing #BoxingForBeginners #FightMotion
```

## Hashtags

#Boxing #BoxingForBeginners #FightMotion #LearnBoxing #BoxingTraining #Footwork #JabCross

YouTube shows the first three above the title. Use the rest on Instagram, Facebook and TikTok.

## Tags

```
%s
```

## Chapters

```
%s
```

## Upload settings

- Category: Sports. Language: English (United States). Audience: not made for kids.
- Subtitles: upload `subtitles/FightMotion_EP01_en.srt` as English. The video already carries styled captions, so leave the file off by default; it helps search and automatic translation.
- End screen: from 4:55. Put the subscribe element on the drawn button and the next video on the lower half once Episode 02 is online.
- Pinned comment: "Which round was hardest for you: move, jab, or jab and cross?"

## Posts for the three short clips

**1. Stance**: One small push shows if your stance works. Try it with a partner today. Full 5-minute lesson on our YouTube channel. #Boxing #BoxingForBeginners #FightMotion
**2. Guard**: Same punch, two guards. Where are your hands right now? Full 5-minute lesson on our YouTube channel. #Boxing #BoxingTips #FightMotion
**3. Cross**: Your cross doesn't start in your arm. Foot, hip, shoulder, hand. Full 5-minute lesson on our YouTube channel. #Boxing #JabCross #FightMotion
"""
TAGS = "boxing for beginners, learn boxing, how to box, boxing stance, boxing footwork, boxing guard, jab and cross, how to throw a jab, how to throw a cross, boxing basics, boxing fundamentals, boxing training at home, shadow boxing for beginners, beginner boxing workout, boxing tutorial, boxing technique, 3d boxing animation, fight motion"
SOURCES = """# Source and licence register: Episode 01

Everything in the episode was made for it or comes from the entries below. No stock footage, no sampled music, no paid service, no cloned voice, no real person's likeness.

| Element | Source | Licence | Use in the video |
| --- | --- | --- | --- |
| Athletes (red and blue), clothes, textures, rig | Fight Motion, built in this project (`assets/character`) | Own work; body shape derived from the MakeHuman base mesh, CC0 | All shots |
| Animation, cameras, cage and lights | Fight Motion (`episodes/ep01/shots.py`, `blender/`) | Own work | All shots |
| Logo, wordmark | Fight Motion (`assets/brand`) | Own work | Corner mark, end card |
| Music, sound effects | Synthesised by `episodes/ep01/audio.py`, no samples | Own work | Whole episode |
| Narration text | Written for this episode | Own work | Whole episode |
| Voice | Kokoro-82M v1.0, preset voice `am_michael`, run on this computer (github.com/thewh1teagle/kokoro-onnx, huggingface.co/hexgrad/Kokoro-82M) | Model Apache-2.0, kokoro-onnx MIT; commercial use allowed | Coach voice, promo clips |
| Typeface | Barlow Condensed, Jeremy Tribby | SIL Open Font License 1.1 (`assets/fonts/OFL.txt`) | Titles, captions |
| Blender 4.5 | Blender Foundation | GPL; does not apply to the pictures made with it | Rendering |
| Python, NumPy, Pillow, OpenCV | Their projects | Permissive open source | Graphics, sound |
| FFmpeg | FFmpeg project | LGPL/GPL; does not apply to the encoded video | Encoding |

No credit line is required by any of these licences for the finished video.
"""


def main():
    ch = "\n".join("%s %s" % (mmss(s["t0"]), s["chapter"]) for s in script.SECTIONS); assert len(TAGS) <= 500
    srt(); narration(); write("text/YouTube_Package.md", YT % (ch, TAGS, ch)); write("text/Sources_and_Licences.md", SOURCES)


if __name__ == "__main__": main()
