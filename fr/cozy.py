"""Cozy lights for indoor backgrounds: string lights, hanging lamps, warm pools of light, a soft vignette.

One shared module, copied next to each engine that draws backgrounds (tinyvideo.py, small.py, lesson.py,
story/atmos.py, tinyjp/scenes.py, tinyfr/scenes.py). Only rooms get lights; anything outdoors (street, park, beach,
a market ...) is returned untouched.

    import cozy
    cozy.apply_inplace(bg, "cafe", floor_y=800, layout="lesson")   # draw lights onto a background still being built
    img = cozy.apply(bg, "cafe", floor_y=800, tod="night")         # or get a lit copy (e.g. after time-of-day grading)

apply() never fails a render: on any error the original image comes back unchanged.
Set COZY_LIGHTS=0 in the environment to switch the lights off everywhere.
layout="lesson" (1920x1080 lesson/story engines) and layout="reel" (1080x1920 tinyvideo/small engines) tell it where those
engines already hang their lamps, so the glow lands on them; other engines get lamps added by cozy itself.
"""
import functools, math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Indoor places only. Outdoor scenes (street, park, beach, a market stall ...) never get lights.
ROOMS = {"cafe", "restaurant", "store", "bookstore", "classroom", "home", "hospital", "ramen", "onsen", "izakaya",
         "karaoke", "sushi", "bedroom", "kitchen", "apartment", "supermarket", "museum", "library"}
STRENGTH = {None: 0.62, "day": 0.55, "morning": 0.5, "sunset": 0.85, "night": 1.0}
WARM = [(255, 214, 130), (255, 192, 112), (255, 228, 172), (255, 172, 120)]
# lamps the engines already draw (1920x1080 layouts): (x, y) as a fraction of the canvas; they get a strong glow
ANCHORS = {
    "cafe": [(330 / 1920, 262 / 1080), (1590 / 1920, 262 / 1080)],
    "restaurant": [(330 / 1920, 240 / 1080), (960 / 1920, 240 / 1080), (1590 / 1920, 240 / 1080)],
    "bedroom": [(1386 / 1920, 495 / 1080)],
    "apartment": [(960 / 1920, 70 / 1080)],
    "kitchen": [(350 / 1920, 335 / 1080), (670 / 1920, 335 / 1080), (990 / 1920, 335 / 1080)],
}
ANCHORS_PORTRAIT = {"restaurant": [(150 / 1080, 265 / 1920), (540 / 1080, 265 / 1920), (930 / 1080, 265 / 1920)]}


def enabled():
    return os.environ.get("COZY_LIGHTS", "1") not in ("0", "false", "off", "no")


def is_room(scene, outdoor=()):
    return enabled() and scene in ROOMS and scene not in outdoor


@functools.lru_cache(maxsize=8)
def _grid(w, h):
    return np.mgrid[0:h, 0:w].astype(np.float32)


def _glow(w, h, cx, cy, r, color, alpha):
    yy, xx = _grid(w, h)
    d = np.hypot(xx - cx, yy - cy) / float(r)
    f = np.clip(1.0 - d, 0.0, 1.0) ** 2.2 * alpha
    return f[:, :, None] * (np.array(color, np.float32) / 255.0)[None, None, :]


def _cone(w, h, cx, top, bottom, spread, color, alpha):
    yy, xx = _grid(w, h)
    v = np.clip((yy - top) / max(1.0, bottom - top), 0.0, 1.0)
    half = 40.0 + spread * v
    f = np.clip(1.0 - np.abs(xx - cx) / half, 0.0, 1.0) ** 1.6 * (1.0 - v) ** 0.9 * (yy >= top) * alpha
    return f[:, :, None] * (np.array(color, np.float32) / 255.0)[None, None, :]


def _swags(w, h, u, seed):
    """Two sagging strings of lights near the top edge: the cord polylines and the bulb positions."""
    rnd = random.Random(seed)
    y0 = 0.018 * h if h > w else 0.02 * h
    sag = 62 * u
    cords, bulbs = [], []
    for k in range(2):
        xa, xb = k * w / 2 - 20, (k + 1) * w / 2 + 20
        off = 0 if k % 2 == 0 else 6 * u
        cords.append([(xa + (xb - xa) * t / 40.0, y0 + sag * math.sin(math.pi * t / 40.0) + off) for t in range(41)])
        count = max(5, int((xb - xa) / (120 * u)))
        for j in range(count):
            t = (j + 0.5) / count
            bulbs.append((xa + (xb - xa) * t, y0 + sag * math.sin(math.pi * t) + off + 10 * u,
                          WARM[(j + k + rnd.randint(0, 1)) % len(WARM)]))
    return cords, bulbs


def _light_layers(scene, w, h, floor_y, S, seed, layout=None):
    u = min(w, h) / 1080.0
    portrait = h > w
    add = np.zeros((h, w, 3), np.float32)            # additive glow ("screen")
    anchors = None                                    # lamps the engine already draws, known only for its own layouts
    if layout == "lesson" and not portrait:
        anchors = ANCHORS.get(scene)
    elif layout == "reel" and portrait:
        anchors = ANCHORS_PORTRAIT.get(scene)
    fixtures = []                                     # lamps we draw ourselves
    if anchors:
        lamps = [(ax * w, ay * h) for ax, ay in anchors]
    else:
        lx = (0.14, 0.86) if not portrait else (0.16, 0.84)
        lamps = [(x * w, (0.215 if not portrait else 0.30) * h) for x in lx]
        fixtures = lamps
    for cx, cy in lamps:
        add += _glow(w, h, cx, cy, 330 * u, (255, 196, 112), 0.52 * S)
        add += _glow(w, h, cx, cy, 120 * u, (255, 232, 170), 0.55 * S)
        add += _cone(w, h, cx, cy, floor_y, 300 * u, (255, 200, 120), 0.30 * S)
    # wide, soft pools of warm light on the wall
    for fx, fy in ((0.28, 0.40), (0.74, 0.42)) if not portrait else ((0.25, 0.36), (0.78, 0.50)):
        add += _glow(w, h, fx * w, fy * h, 0.30 * max(w, h), (255, 190, 120), 0.20 * S)
    cords, bulbs = _swags(w, h, u, seed)
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for x, y, c in bulbs:
        r = 20 * u
        hd.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * 0.85) for v in c))
    halo = halo.filter(ImageFilter.GaussianBlur(16 * u))
    add += np.asarray(halo, np.float32) / 255.0 * (0.9 * S)
    return add, fixtures, cords, bulbs, u


def apply(img, scene, floor_y=None, tod=None, outdoor=(), protect=None, seed=3, layout=None):
    """A copy of `img` with cozy lights, or `img` itself when the scene is not a room (or on any problem)."""
    try:
        if not is_room(scene, outdoor):
            return img
        src = img.convert("RGB")
        w, h = src.size
        floor_y = floor_y or int(0.74 * h)
        S = STRENGTH.get(tod, STRENGTH[None])
        add, fixtures, cords, bulbs, u = _light_layers(scene, w, h, floor_y, S, seed, layout)
        a = np.asarray(src, np.float32)
        a = a * (1.0 + S * np.array([0.045, 0.0, -0.07], np.float32))          # warm tint
        yy, xx = _grid(w, h)
        vig = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414
        a = a * (1.0 - (0.10 + 0.10 * S) * np.clip(vig, 0, 1) ** 2.2)[:, :, None]    # soft vignette
        a = 255.0 - (255.0 - a) * (1.0 - np.clip(add, 0, 0.92))                     # screen blend
        out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(out, "RGBA")
        for pts in cords:
            d.line(pts, fill=(70, 54, 48, 210), width=max(2, int(3 * u)))
        for x, y, c in bulbs:
            r = 8 * u
            d.ellipse((x - r * 1.9, y - r * 1.9, x + r * 1.9, y + r * 1.9), fill=c + (90,))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 244, 214, 255))
        for fx, fy in fixtures:                        # a simple hanging lamp: cord, shade, bulb
            d.line([(fx, 0), (fx, fy - 46 * u)], fill=(60, 48, 44, 230), width=max(2, int(4 * u)))
            d.polygon([(fx - 30 * u, fy - 16 * u), (fx + 30 * u, fy - 16 * u), (fx + 44 * u, fy + 14 * u), (fx - 44 * u, fy + 14 * u)],
                      fill=(246, 178, 96, 255))
            d.polygon([(fx - 30 * u, fy - 16 * u), (fx + 30 * u, fy - 16 * u), (fx + 22 * u, fy - 4 * u), (fx - 22 * u, fy - 4 * u)],
                      fill=(255, 214, 140, 255))
            d.ellipse((fx - 15 * u, fy + 8 * u, fx + 15 * u, fy + 24 * u), fill=(255, 246, 214, 255))
        if protect:                                    # keep e.g. the title pill untouched
            x0, y0, x1, y1 = protect
            m = Image.new("L", (w, h), 255)
            ImageDraw.Draw(m).rectangle((x0, y0, x1, y1), fill=0)
            m = m.filter(ImageFilter.GaussianBlur(10))
            out = Image.composite(out, src, m)
        if img.mode == "RGBA":
            out = out.convert("RGBA")
        return out
    except Exception:                                  # lights must never break a render
        return img


def apply_inplace(img, scene, **kw):
    """Draw the lights onto `img` itself (keeps any ImageDraw already bound to it)."""
    out = apply(img, scene, **kw)
    if out is not img:
        img.paste(out)
    return img
