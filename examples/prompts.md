# Example prompts

## 3D engine (default)

The prompt is read for technique names, in order. Everything else in the
sentence is ignored, so write naturally.

```
fm make ex_5_punch --prompt "jab, uppercut, lead hook, cross, then a liver shot" --duration 20 --number 01
fm make ex_one_two --prompt "jab then cross" --duration 10 --title "THE 1-2" --number 02
fm make ex_body --prompt "body jab, body cross, come up with a left hook" --duration 10 --number 03
fm make ex_counter --prompt "slip right, cross, lead hook, duck, right hook" --duration 20 --format 16:9
fm make ex_mma --prompt "jab, cross, teep, then a rear knee" --duration 20 --title "STRIKE AND KNEE" --number 06
fm make ex_southpaw --prompt "southpaw: jab, cross, lead uppercut" --duration 10
fm make ex_long --prompt "jab, cross, lead hook, liver shot" --duration 60 --preset quality
fm make ex_preview --prompt "jab, cross" --duration 5 --preset fast
fm make ex_hero --prompt "cross" --duration 5 --preset ultra --title "POWER CROSS"
```

Recognised names and aliases: `fm list`.

Motion transfer from a video (motion only - its audio is never used):

```
fm make ex_transfer --motion-video C:\videos\my_drill.mp4 --duration 10 --title "FOLLOW THE COACH"
```

Character colours from an image:

```
fm make ex_my_colours --prompt "jab, cross" --image C:\AI-Video\images\my_character.png --duration 10
```

## Diffusion engine (ComfyUI, Wan 2.2 TI2V 5B)

Keep the character block identical in every prompt; change only the action.
It is stored in `comfy/prompts.json` and pre-filled in the workflows.

**Character + arena (fixed)**

> A muscular white faceless 3D humanoid athlete, smooth blank featureless head
> with no face and no hair, matte white skin, wearing black and red Fight
> Motion MMA training equipment: black compression shirt with red accents,
> black shorts with red side stripes, black MMA gloves, black and red shin
> guards. Premium black MMA arena, black octagon cage, red neon light strips,
> glossy dark floor with soft reflections, realistic shadows. Full body in
> frame, static camera at hip height, professional 3D sports animation, clean
> studio render, sharp focus.

**Actions (append one)**

* In an orthodox boxing stance he throws a fast jab and a straight cross, hips
  and shoulders rotating, rear heel lifting, hands returning to the guard.
* He slips his head to the right and counters with a short lead hook, elbow at
  shoulder height, pivoting on the lead foot.
* He bends his knees, dips to his left and drives a lead hook to the body,
  rear hand guarding the chin.
* He bounces lightly in his stance, guard high, chin tucked, breathing
  steadily, ready to strike.

**Image-to-Video**: describe only the movement; the image defines the athlete.

**Video-to-Video** (`denoise` 0.35-0.5 over a Fight Motion 3D render):

> Same scene, photorealistic studio lighting, subtle cloth wrinkles on the
> compression shirt, soft contact shadows, cinematic depth of field.

**Negative** (appended to the standard Wan negative prompt):

> face, eyes, mouth, hair, beard, text, subtitles, watermark, extra limbs,
> extra fingers, deformed hands, morphing body, flickering, jitter, blurry,
> static image, crowd, second person, camera shake
