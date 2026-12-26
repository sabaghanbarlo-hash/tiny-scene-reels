"""Cozy lights for indoor backgrounds: string lights, hanging lamps, warm pools of light, a soft vignette.

One shared module, copied next to each engine that draws backgrounds (tinyvideo.py, small.py, lesson.py,
story/atmos.py, tinyjp/scenes.py, tinyfr/scenes.py). Only rooms get lights; anything outdoors (street, park, beach,
a market ...) is returned untouched.

    import cozy
    cozy.apply_inplace(bg, "cafe", floor_y=800, layout="lesson")   # draw lights onto a background still being built
    img = cozy.apply(bg, "cafe", floor_y=800, tod="night")         # or get a lit copy (e.g. after time-of-day grading)

apply() never fails a render: on any error the original image comes back unchanged.
Set COZY_LIGHTS=0 in the environment to switch the lights off everywhere.
view=(x0, y0, x1, y1) is the part of the canvas that stays visible when the video is cropped (scene reels): lamps and
string lights are then placed inside it. layout="lesson" (1920x1080 lesson/story engines) and layout="reel" (1080x1920 tinyvideo/small engines) tell it where those
engines already hang their lamps, so the glow lands on them; other engines get lamps added by cozy itself.
"""
import functools, math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Indoor places only. Outdoor scenes (street, park, beach, a market stall ...) never get lights.
ROOMS = {"cafe", "restaurant", "store", "bookstore", "classroom", "home", "hospital", "ramen", "onsen", "izakaya",
         "karaoke", "sushi", "bedroom", "kitchen", "apartment", "supermarket", "museum", "library"}
STRENGTH = {None: 0.8, "day": 0.75, "morning": 0.7, "sunset": 0.95, "night": 1.1}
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


_WARNED = False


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


def _swags(w, h, u, seed, view=None):
    """Two sagging strings of lights near the top edge: the cord polylines and the bulb positions."""
    rnd = random.Random(seed)
    vx0, vy0, vx1, vy1 = view or (0, 0, w, h)         # the part of the canvas that stays visible after a crop
    vw, vh = vx1 - vx0, vy1 - vy0
    y0 = vy0 + (0.018 * vh if vh > vw else 0.02 * vh) + (14 * u if view else 0)
    sag = 70 * u
    cords, bulbs = [], []
    for k in range(2):
        xa, xb = vx0 + k * vw / 2 - 20, vx0 + (k + 1) * vw / 2 + 20
        off = 0 if k % 2 == 0 else 6 * u
        cords.append([(xa + (xb - xa) * t / 40.0, y0 + sag * math.sin(math.pi * t / 40.0) + off) for t in range(41)])
        count = max(5, int((xb - xa) / (110 * u)))
        for j in range(count):
            t = (j + 0.5) / count
            bulbs.append((xa + (xb - xa) * t, y0 + sag * math.sin(math.pi * t) + off + 10 * u,
                          WARM[(j + k + rnd.randint(0, 1)) % len(WARM)]))
    return cords, bulbs


def _light_layers(scene, w, h, floor_y, S, seed, layout=None, view=None):
    u = min(w, h) / 1080.0
    portrait = h > w
    vx0, vy0, vx1, vy1 = view or (0, 0, w, h)
    vw, vh = vx1 - vx0, vy1 - vy0
    add = np.zeros((h, w, 3), np.float32)            # additive glow ("screen")
    anchors = None                                    # lamps the engine already draws, known only for its own layouts
    if layout == "lesson" and not portrait:
        anchors = ANCHORS.get(scene)
    elif layout == "reel" and portrait:
        anchors = ANCHORS_PORTRAIT.get(scene)
    fixtures = []                                     # lamps we draw ourselves
    if view:                                          # cropped video: keep every light inside the visible window
        lamps = [(ax * w, ay * h) for ax, ay in (anchors or []) if vx0 + 60 < ax * w < vx1 - 60 and ay * h > vy0 + 30]
        if len(lamps) < 2:
            fixtures = [(vx0 + 0.15 * vw, vy0 + 0.23 * vh), (vx0 + 0.85 * vw, vy0 + 0.23 * vh)]
            lamps = lamps + fixtures
    elif anchors:
        lamps = [(ax * w, ay * h) for ax, ay in anchors]
    else:
        lx = (0.14, 0.86) if not portrait else (0.16, 0.84)
        lamps = [(x * w, (0.215 if not portrait else 0.30) * h) for x in lx]
        fixtures = lamps
    for cx, cy in lamps:
        add += _glow(w, h, cx, cy, 400 * u, (255, 196, 112), 0.62 * S)
        add += _glow(w, h, cx, cy, 150 * u, (255, 232, 170), 0.65 * S)
        add += _cone(w, h, cx, cy, floor_y, 340 * u, (255, 200, 120), 0.38 * S)
    # wide, soft pools of warm light on the wall
    for fx, fy in ((0.28, 0.40), (0.74, 0.42)) if not portrait else ((0.25, 0.36), (0.78, 0.50)):
        add += _glow(w, h, vx0 + fx * vw, vy0 + fy * vh, 0.30 * max(vw, vh), (255, 190, 120), 0.26 * S)
    cords, bulbs = _swags(w, h, u, seed, view)
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for x, y, c in bulbs:
        r = 28 * u
        hd.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * 0.9) for v in c))
    halo = halo.filter(ImageFilter.GaussianBlur(20 * u))
    add += np.asarray(halo, np.float32) / 255.0 * (1.15 * S)
    return add, fixtures, cords, bulbs, u


def apply(img, scene, floor_y=None, tod=None, outdoor=(), protect=None, seed=3, layout=None, view=None):
    """A copy of `img` with cozy lights, or `img` itself when the scene is not a room (or on any problem)."""
    try:
        if not is_room(scene, outdoor):
            return img
        src = img.convert("RGB")
        w, h = src.size
        floor_y = floor_y or int(0.74 * h)
        S = STRENGTH.get(tod, STRENGTH[None])
        add, fixtures, cords, bulbs, u = _light_layers(scene, w, h, floor_y, S, seed, layout, view)
        a = np.asarray(src, np.float32)
        a = a * (1.0 + S * np.array([0.045, 0.0, -0.07], np.float32))          # warm tint
        a = a * (1.0 - 0.27 * min(S, 1.0))                                      # a slightly dimmer room, so the lamps and bulbs glow
        yy, xx = _grid(w, h)
        vig = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414
        a = a * (1.0 - (0.10 + 0.10 * S) * np.clip(vig, 0, 1) ** 2.2)[:, :, None]    # soft vignette
        a = 255.0 - (255.0 - a) * (1.0 - np.clip(add, 0, 0.92))                     # screen blend
        out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(out, "RGBA")
        vy0 = view[1] if view else 0
        for pts in cords:
            d.line(pts, fill=(70, 54, 48, 210), width=max(2, int(3 * u)))
        for x, y, c in bulbs:
            r = 11 * u
            d.ellipse((x - r * 1.9, y - r * 1.9, x + r * 1.9, y + r * 1.9), fill=c + (100,))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 244, 214, 255))
        for fx, fy in fixtures:                        # a simple hanging lamp: cord, shade, bulb
            k = 1.35 * u
            d.line([(fx, vy0), (fx, fy - 46 * k)], fill=(60, 48, 44, 230), width=max(2, int(4 * u)))
            d.polygon([(fx - 30 * k, fy - 16 * k), (fx + 30 * k, fy - 16 * k), (fx + 44 * k, fy + 14 * k), (fx - 44 * k, fy + 14 * k)],
                      fill=(246, 178, 96, 255))
            d.polygon([(fx - 30 * k, fy - 16 * k), (fx + 30 * k, fy - 16 * k), (fx + 22 * k, fy - 4 * k), (fx - 22 * k, fy - 4 * k)],
                      fill=(255, 214, 140, 255))
            d.ellipse((fx - 15 * k, fy + 8 * k, fx + 15 * k, fy + 24 * k), fill=(255, 246, 214, 255))
        if protect:                                    # keep e.g. the title pill untouched
            x0, y0, x1, y1 = protect
            m = Image.new("L", (w, h), 255)
            ImageDraw.Draw(m).rectangle((x0, y0, x1, y1), fill=0)
            m = m.filter(ImageFilter.GaussianBlur(10))
            out = Image.composite(out, src, m)
        if img.mode == "RGBA":
            out = out.convert("RGBA")
        return out
    except Exception as e:                             # lights must never break a render ...
        if os.environ.get("COZY_DEBUG"):
            raise
        global _WARNED
        if not _WARNED:                                # ... but say so once, so a silent failure shows in the log
            _WARNED = True
            import sys
            print(f"cozy: lights skipped ({scene}): {e!r}", file=sys.stderr)
        return img


def apply_inplace(img, scene, **kw):
    """Draw the lights onto `img` itself (keeps any ImageDraw already bound to it)."""
    out = apply(img, scene, **kw)
    if out is not img:
        img.paste(out)
    return img
