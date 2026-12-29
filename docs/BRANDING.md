# Branding template

All graphics are drawn by `fm_core/overlays.py` (vector-style artwork on a
transparent layer) and composited over the rendered scene by ffmpeg. They are
never produced by diffusion, so text is always sharp and spelled correctly, and
changing a title does not require re-rendering the animation.

## Elements

| Key in `config/brand.json` -> `overlay` | Element |
|---|---|
| `main_title` | Slanted red banner at the top (`text`) |
| `technique_names` | One label per technique |
| `illustrations` | Instructional pose cards, rendered from the same 3D rig |
| `highlight` | Red marker + impact flash on the technique being performed |
| `progress` | Progress bar per technique and a clip progress bar |
| `repeat_badge` | "REPEAT" badge with rotating icon during the combo phase (`text`) |
| `exercise_number` | Number badge ("01") |
| `exercise_title` | Exercise title with underline |
| `logo` | Fight Motion wordmark |
| `vignette` | Dark gradients behind the graphics for legibility (`strength`); in 9:16 `header` (0-1) is the opacity of the dark band behind the title and the technique cards |
| `outro` | Closing logo card over the last `seconds` (default 1.8) of the video. Off by default; switch it on with `--outro` on `fm new` / `fm make` / `fm rebrand`, or `"outro": {"enabled": true}` |

The current technique is highlighted automatically: the overlay reads the same
timeline that drives the animation.

Layouts exist for 9:16 (labels and cards across the top, title at the bottom,
vertical wordmark on the left) and 16:9 (technique list on the left, wordmark
top right, title bottom right).

## Switching elements on and off

Globally - edit `config/brand.json`:

```json
"illustrations": {"enabled": false}
```

For one project, without re-rendering the 3D frames:

```
fm rebrand my_project --disable illustrations,progress
fm rebrand my_project --title "POWER JAB DRILL" --number 07
fm rebrand my_project --main-title "FIX YOUR GUARD"
fm rebrand my_project --brand my_overrides.json
fm rebrand my_project --no-overlays          (clean video without graphics)
```

A project keeps its own overrides in `project.json` under `"brand"`; a scene can
carry its own `title`, `number` and `badge`.

## Colours, fonts, logo

`config/brand.json`:

* `colors` - `red`, `red_dark`, `white`, `black`, `card`, `ink`
* `fonts` - four roles (`display`, `heavy`, `label`, `small`). Barlow Condensed
  (SIL Open Font License, in `assets/fonts`) is the default.
* `logo_mark`, `logo_wordmark` - PNG files with a transparent background, used
  everywhere: overlays, arena sign, cage banners, apparel and the prints on the
  kit. They point at `assets/brand/logo_mark.png` (the brush "FM") and
  `assets/brand/logo_wordmark.png` ("FIGHTMOTION", FIGHT white, MOTION red),
  both traced from the logo panel of the character sheet. Replace the two files
  with the original artwork when you have it (same proportions work best).
  `null` falls back to a built-in drawn mark.
* `name_primary`, `name_secondary`, `tagline` - texts used on the arena
  banners and apparel.

## Colour grade

`config/brand.json` -> `grade` is applied to the 3D picture when a scene is
encoded (never to the graphics, and not to diffusion clips):

```json
"grade": {"enabled": true, "contrast": 1.08, "saturation": 1.02, "gamma": 0.95, "red": 0.02}
```

`gamma` below 1 darkens the midtones, `red` pushes shadows and midtones towards
red. The default is deliberately mild: the reference reel is a dark, mostly
neutral gym with red accents (mean saturation 117 of 255 in the picture area),
and a strong red grade (the first version measured 226) makes the scene look
like a game. `fm qc video.mp4 --reference reference.mp4` prints the comparison. Changing
the grade does not re-render the 3D frames: `fm rebrand my_project` is enough.

### Exposure of the athlete

A white character under studio lights clips easily: the skin turns into a flat
glowing shape without muscle shading. Each preset in `config/presets.json`
therefore scales the lights of the arena by name:

```json
"lights": {"FM_Key": 0.27, "FM_Top": 0.7, "FM_Fill": 0.15, "FM_RimL": 0.75, "FM_RimR": 0.75, "FM_CageGlow": 0.3},
"bloom_strength": 0.12
```

`1.0` is the unscaled set-up. `FM_Key` / `FM_Top` / `FM_Fill` are the neutral
lights on the athlete (top-heavy on purpose: that is what makes the sculpted
muscles readable), `FM_RimL` / `FM_RimR` / `FM_CageGlow` are the red accent
lights, `FM_Ambient` is the soft room light. `bloom_strength` is the glow
around the neon. Changing these values re-renders the scene.

### The room

`config/brand.json` -> `arena` (needs `fm build`):

| Setting | Default | Effect |
|---|---|---|
| `wall`, `ceiling` | 0.03, 0.015 | Grey level of the walls and ceiling. Near 0 the room becomes a black void |
| `ambient` | 1500 | Soft neutral light from above that makes the room readable. `0` switches it off |
| `neon` | 9.0 | Brightness of the red neon strips |
| `canvas_glow` | 0.1 | Self-glow of the red cage canvas |

After changing colours, logo or the `character` block, rebuild the 3D assets:

```
fm build
```

## Character

The athlete follows the character sheet in `assets/reference/character_sheet.png`
(front, back, left, right, top and bottom views plus detail panels): a white
faceless muscular mannequin in the black and red Fight Motion kit. It is one
fixed 3D asset (`assets/fm_base.blend`), so identity, proportions and equipment
are identical in every frame of every video.
`assets/reference/character_3d_vs_sheet.jpg` shows the sheet (top row) above
the 3D athlete in its rest pose (bottom row); `fm sheet` renders it again after
every `fm build`.

The widths of head, neck, waist, shorts and legs were measured on the sheet's
front and side views and the body was fitted to them. What the 3D athlete does
not reach is the sheet's hand-sculpted muscle detail: its surface is simpler.

`config/brand.json` -> `character` holds `height`, `muscle`, `weight`, the
colours `skin`, `gear_primary`, `gear_accent`, the switches `shirt`, `shorts`,
`gloves`, `shin_guards`, `prints`, and the settings below. Every change needs
`fm build`.

### Body

The base body (MakeHuman) is athletic but smooth. `fm build` sculpts it:

| Setting | Default | Effect |
|---|---|---|
| `definition` | 0.35 | Pushes the body's own muscle shape beyond its normal maximum (bulk of chest, shoulders, arms, legs) |
| `bulk` | 0.5 | Extra muscle mass on shoulders, upper back and arms. `1.0` gives a comic-book V shape |
| `leg_bulk` | 0.2 | Same for thighs and calves, relative to `bulk`. Negative slims the legs |
| `waist_bulk` | -2.0 | Fills (positive) or narrows (negative) waist and hips, relative to `bulk`. The sheet has a narrow waist under wide shoulders |
| `neck_bulk` | 1.2 | Thickness of the neck. Above about 1.5 a notch appears at the nape |
| `head_scale` | 0.94 | Size of the whole head. The sheet's head is small for the body (heroic proportions) |
| `head_width` | 1.16 | Width of the smooth head (1.0 = the base head, which looks narrow on wide shoulders) |
| `head_height` | 1.0 | Below 1 shortens the head from the chin; the crown stays where it is |
| `head_taper` | 0.15 | Narrows the lower half of the head towards the chin (egg shape) |
| `chin` | 0.12 | Grows the lower front of the head into a jaw line. `0` = a plain ovoid |
| `subdivide` | 1 | Denser surface so muscle forms have geometry to live on |
| `sculpt` | 2.3 | Strength of the anatomical sculpt: deltoids, biceps, triceps, forearms, quadriceps, hamstrings, calves, pectorals, abdominals, lats. `0` switches it off, `1.0` is subtle |
| `relief_sharpen` | 0.5 | Deepens the grooves between muscles |
| `relief_shading` | 0.9 | Darkens those grooves in the skin colour, so the definition stays readable when the athlete is small in the frame |
| `skin` | `#B8B8BD` | Light grey. Pure white clips under the lights and hides the shading |

### Kit

| Piece | 3D object | What the sheet shows, and how it is built |
|---|---|---|
| Compression tee | `FM_Shirt` | Tight black shirt with the FM mark and FIGHTMOTION on the chest, red slashes, FM at the nape and FIGHTMOTION across the back. The artwork is drawn by `fm_core/brand_assets.py` (`apparel_front`, `apparel_back`) |
| Shorts | `FM_Shorts` | Loose black MMA shorts that hang from the hips instead of following the thighs, with a waistband carrying the FM mark and red slashes at the hem (`shorts_art`) |
| Gloves | `FM_Gloves` | Black open-finger gloves with padded knuckles and red trim |
| Shin guards | `FM_Shin`, `FM_Strap`, `FM_Instep` | Padded shin plate with thin red piping, two straps behind the calf, a padded instep, bare toes and heel |
| Prints | `FM_Print_*` | The logo on both shin guards, both gloves and both sleeves, the vertical FIGHTMOTION down both sides of the shorts and the FM on the wearer's right leg |

| Setting | Default | Effect |
|---|---|---|
| `sleeve` | 0.5 | How far down the upper arm the sleeve reaches (0-1) |
| `collar` | 0.55 | Height of the neckline; higher closes the collar |
| `shorts_length` | 0.62 | How far the shorts reach from hip (0) to knee (1) |
| `shorts_flare` | 0.004 | How much the leg openings widen towards the hem, in metres |
| `shorts_hang` | 0.6 | `1` = the cloth hangs straight down from the hips (wide, loose), `0` = it follows the thigh |
| `shin_pad`, `glove_pad` | 0.013, 0.015 | Thickness of the shin guard and glove padding, in metres |
| `waistband`, `waistband_top` | 0.048, 0.105 | Height of the waistband and how far above the hip joint the shorts start, in metres |
| `prints` | true | `false` removes all `FM_Print_*` logos from the kit |
| `sleeve_bands` | 0.0 | Width of red bands on shoulders and sleeves (1.0 = wide, 0 = the sheet's plain black sleeves) |

The skin under the kit is hidden (modifier `FM_Hide` on the body) so it can
never poke through the cloth in a deep pose. Switching a garment off for one
project or scene (`"character": {"shirt": false}` in the project file) turns
that mask off again.

The muscle map itself (position, size and height of every muscle) is the
`MUSCLES` and `TORSO` tables at the top of `blender/build_base.py`. The kit is
cut from the sculpted body, so the shirt shows chest and abdominals too.
