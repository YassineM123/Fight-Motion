"""Fight Motion world - the material palette. M("leather_red") makes the material on first use."""
import os

from kit import BLACK, BLUE, RED, RED_DARK, ROOT, WHITE, flat, glow, pbr, printed

OLD_TEX = os.path.join(ROOT, "assets", "textures")
WARM, COOL = (1.0, 0.72, 0.42), (0.72, 0.85, 1.0)


def _leather(c, coat=0.12):
    return lambda n: pbr(n, "leather", tint=c, rough=1.0, metal=0.0, depth=0.0006, coat=coat, vary=0.12)


def _paint(c, rough=1.0):
    return lambda n: pbr(n, "paint", tint=c, rough=rough, depth=0.0006, vary=0.15)


def _canvas(c, scale=1.0):
    return lambda n: pbr(n, "canvas", tint=c, metal=0.0, depth=0.0008, scale=scale, sheen=0.25, vary=0.15)


def _wood(c, scale=1.0, rough=1.0, turn=0.0):
    return lambda n: pbr(n, "wood", tint=c, rough=rough, metal=0.0, depth=0.0015, scale=scale, turn=turn)


DEFS = {
    # leather and vinyl
    "leather_black": _leather((0.022, 0.022, 0.025)), "leather_red": _leather(RED), "leather_white": _leather((0.8, 0.8, 0.78)),
    "leather_blue": _leather(BLUE), "leather_brown": _leather((0.23, 0.10, 0.045), 0.05), "leather_dark_red": _leather(RED_DARK),
    "leather_gold": _leather((0.75, 0.50, 0.12)),
    # metal
    "steel": lambda n: pbr(n, "steel", rough=1.0, metal=1.0, depth=0.0003, vary=0.1),
    "steel_dark": lambda n: pbr(n, "steel", tint=(0.22, 0.22, 0.24), rough=1.25, metal=1.0, depth=0.0003, vary=0.1),
    "chrome": lambda n: flat(n, (0.82, 0.82, 0.84), rough=0.14, metal=1.0),
    "gold": lambda n: flat(n, (1.0, 0.70, 0.22), rough=0.22, metal=1.0),
    "brass": lambda n: flat(n, (0.80, 0.56, 0.20), rough=0.32, metal=1.0),
    "iron": lambda n: pbr(n, "concrete", tint=(0.10, 0.10, 0.11), rough=0.9, metal=0.6, depth=0.0006, scale=6.0, vary=0.1),
    "paint_black": _paint((0.035, 0.035, 0.04)), "paint_red": _paint(RED), "paint_grey": _paint((0.22, 0.23, 0.25)),
    "paint_blue": _paint(BLUE), "paint_white": _paint((0.78, 0.78, 0.76)), "paint_yellow": _paint((0.85, 0.55, 0.03)),
    "paint_green": _paint((0.05, 0.16, 0.10)),
    "corrugated": lambda n: pbr(n, "corrugated", depth=0.02, vary=0.15),
    "galvanised": lambda n: pbr(n, "steel", tint=(0.75, 0.78, 0.8), rough=1.5, metal=1.0, depth=0.0003, scale=0.5),
    # rubber and plastic
    "rubber": lambda n: flat(n, (0.018, 0.018, 0.02), rough=0.78),
    "rubber_red": lambda n: flat(n, RED, rough=0.7),
    "plastic_black": lambda n: flat(n, (0.02, 0.02, 0.022), rough=0.36),
    "plastic_red": lambda n: flat(n, RED, rough=0.33), "plastic_white": lambda n: flat(n, (0.82, 0.82, 0.82), rough=0.36),
    "plastic_blue": lambda n: flat(n, BLUE, rough=0.33), "plastic_yellow": lambda n: flat(n, (0.85, 0.55, 0.03), rough=0.4),
    "plastic_green": lambda n: flat(n, (0.03, 0.30, 0.10), rough=0.4), "plastic_grey": lambda n: flat(n, (0.2, 0.2, 0.21), rough=0.45),
    "bottle": lambda n: flat(n, (0.03, 0.05, 0.07), rough=0.1, coat=0.6),
    "glass_dark": lambda n: flat(n, (0.012, 0.014, 0.018), rough=0.04, coat=1.0),
    "foam": lambda n: flat(n, (0.05, 0.05, 0.055), rough=0.92),
    # floors and walls
    "rubber_floor": lambda n: pbr(n, "rubber", depth=0.002, metal=0.0, vary=0.3),
    "concrete": lambda n: pbr(n, "concrete", depth=0.003, metal=0.0),
    "concrete_dark": lambda n: pbr(n, "concrete", tint=(0.42, 0.42, 0.44), depth=0.003, metal=0.0),
    "concrete_polished": lambda n: pbr(n, "concrete", tint=(0.5, 0.5, 0.52), rough=0.55, depth=0.0015, metal=0.0),
    "asphalt": lambda n: pbr(n, "asphalt", depth=0.003, metal=0.0, vary=0.3),
    "roof": lambda n: pbr(n, "roof", depth=0.004, metal=0.0, vary=0.3),
    "brick": lambda n: pbr(n, "brick", depth=0.012, metal=0.0),
    "brick_dark": lambda n: pbr(n, "brick", tint=(0.36, 0.34, 0.34), depth=0.012, metal=0.0),
    "brick_white": lambda n: pbr(n, "brick", tint=(1.6, 2.6, 2.8), rough=0.9, depth=0.012, metal=0.0),
    "plaster": lambda n: pbr(n, "plaster", depth=0.002, metal=0.0), "plaster_dark": lambda n: pbr(n, "plaster", tint=(0.10, 0.10, 0.11), depth=0.002, metal=0.0),
    "plaster_red": lambda n: pbr(n, "plaster", tint=RED_DARK, depth=0.002, metal=0.0),
    "tatami": lambda n: pbr(n, "tatami", depth=0.002, metal=0.0, vary=0.15),
    "mat_red": lambda n: pbr(n, "mat", tint=RED, depth=0.0012, metal=0.0), "mat_black": lambda n: pbr(n, "mat", tint=(0.03, 0.03, 0.034), depth=0.0012, metal=0.0),
    "mat_blue": lambda n: pbr(n, "mat", tint=BLUE, depth=0.0012, metal=0.0), "mat_grey": lambda n: pbr(n, "mat", tint=(0.2, 0.2, 0.22), depth=0.0012, metal=0.0),
    # wood
    "wood": _wood((1, 1, 1)), "wood_dark": _wood((0.30, 0.22, 0.18)), "wood_black": _wood((0.07, 0.06, 0.06), rough=0.8),
    "wood_light": _wood((1.35, 1.25, 1.05)), "wood_red": _wood((0.55, 0.12, 0.08)), "wood_grey": _wood((0.55, 0.60, 0.62), rough=1.2),
    "wood_fine": _wood((1.0, 0.95, 0.9), scale=3.0), "wood_up": _wood((0.30, 0.22, 0.18), turn=90.0),
    # cloth and rope
    "canvas": _canvas((0.9, 0.9, 0.88)), "canvas_dark": _canvas((0.085, 0.092, 0.11)), "canvas_black": _canvas((0.02, 0.02, 0.022)),
    "canvas_red": _canvas(RED), "canvas_blue": _canvas(BLUE), "canvas_white": _canvas((0.85, 0.85, 0.83)),
    "rope_red": _canvas(RED, 6.0), "rope_white": _canvas((0.8, 0.8, 0.78), 6.0), "rope_blue": _canvas(BLUE, 6.0), "rope_black": _canvas((0.03, 0.03, 0.03), 6.0),
    "rope_hemp": _canvas((0.55, 0.42, 0.25), 6.0), "paper": lambda n: flat(n, (0.9, 0.84, 0.7), rough=0.9, emission=(1.0, 0.78, 0.5), strength=1.6),
    # light sources
    "bulb": lambda n: glow(n, WARM, 30.0), "tube": lambda n: glow(n, (0.9, 0.96, 1.0), 14.0), "tube_warm": lambda n: glow(n, WARM, 12.0),
    "neon_red": lambda n: glow(n, (1.0, 0.03, 0.045), 11.0), "neon_blue": lambda n: glow(n, (0.05, 0.25, 1.0), 11.0), "neon_white": lambda n: glow(n, (1, 1, 1), 9.0),
    "led_green": lambda n: glow(n, (0.1, 1.0, 0.2), 8.0), "led_red": lambda n: glow(n, (1.0, 0.05, 0.03), 8.0), "led_off": lambda n: flat(n, (0.05, 0.04, 0.02), rough=0.3),
    "lens": lambda n: glow(n, (1.0, 0.95, 0.88), 40.0), "lens_red": lambda n: glow(n, (1.0, 0.06, 0.05), 30.0), "lens_blue": lambda n: glow(n, (0.1, 0.3, 1.0), 30.0),
    "enamel": lambda n: flat(n, (0.85, 0.85, 0.82), rough=0.3, emission=WARM, strength=1.2),
    "screen_off": lambda n: flat(n, (0.005, 0.005, 0.006), rough=0.08, coat=1.0),
    "neon_sign": lambda n: printed(n, "fm_neon.png", emission=6.0, alpha=True, folder=OLD_TEX),
}
CACHE = {}


def M(key):
    if key not in CACHE:
        CACHE[key] = DEFS[key]("FMW_" + key)
    return CACHE[key]


def P(file, rough=0.55, emission=0.0, alpha=False, tint=(1, 1, 1), repeat=False, metal=0.0, tag=""):
    """Printed graphic from assets/world/graphics."""
    name = "FMW_print_%s%s%s" % (file.split(".")[0], "_e" if emission else "", tag)
    return printed(name, file, rough=rough, emission=emission, alpha=alpha, tint=tint, repeat=repeat, metal=metal)


__all__ = ["M", "P", "RED", "WHITE", "BLACK", "BLUE", "WARM", "COOL"]
