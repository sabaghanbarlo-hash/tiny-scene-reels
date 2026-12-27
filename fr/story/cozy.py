"""Cozy lights for every background: hanging lamps with visible cones of light, string lights, light pools on the floor.

Indoors (rooms): hanging lamps whose light falls to the floor in a visible cone, two strings of small bulbs along the top,
soft wall glows, a slightly dimmer room so the light shows. Outdoors (streets, parks, ...): street lamps with cones of light
falling to the ground, pools of light where they land, soft out-of-focus city lights in the distance.

One shared module, copied next to each engine that draws backgrounds (tinyvideo.py, small.py, lesson.py, story/atmos.py,
tinyjp/scenes.py, tinyfr/scenes.py).

    import cozy
    cozy.apply_inplace(bg, "cafe", floor_y=800, layout="lesson")   # draw lights onto a background still being built
    img = cozy.apply(bg, "cafe", floor_y=800, tod="night")         # or get a lit copy (e.g. after time-of-day grading)

apply() never fails a render: on any error the original image comes back unchanged (one warning line is printed; set
COZY_DEBUG=1 to raise instead). Set COZY_LIGHTS=0 to switch the lights off everywhere.
view=(x0, y0, x1, y1) is the part of the canvas that stays visible when the video is cropped (scene reels): lamps and string
lights are then placed inside it. layout="lesson" (1920x1080 lesson/story engines) and layout="reel" (1080x1920 tinyvideo/small
engines) tell it where those engines already hang their lamps; other engines get lamps added by cozy itself.
"""
import functools, math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Indoor places get hanging lamps; every other scene is treated as outdoors (street lamps). NOLIGHT scenes already glow.
ROOMS = {"cafe", "restaurant", "store", "bookstore", "classroom", "home", "hospital", "ramen", "onsen", "izakaya",
         "karaoke", "sushi", "bedroom", "kitchen", "apartment", "supermarket", "museum", "library", "train", "commute"}
NOLIGHT = {"arcade", "aquarium"}
STRENGTH = {None: 0.8, "day": 0.75, "morning": 0.7, "sunset": 0.95, "night": 1.1}
OUT_STRENGTH = {None: 0.8, "day": 0.5, "morning": 0.45, "sunset": 0.95, "night": 1.1}
WARM = [(255, 214, 130), (255, 192, 112), (255, 228, 172), (255, 172, 120)]
BEAM = (255, 228, 172)
# lamps the engines already draw (1920x1080 layouts): (x, y) as a fraction of the canvas; they get a cone of light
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


def kind_of(scene, outdoor=()):
    """'room', 'outdoor' or None (no lights)."""
    if not enabled() or scene in NOLIGHT:
        return None
    return "room" if (scene in ROOMS and scene not in outdoor) else "outdoor"


def is_room(scene, outdoor=()):
    return kind_of(scene, outdoor) == "room"


@functools.lru_cache(maxsize=8)
def _grid(w, h):
    return np.mgrid[0:h, 0:w].astype(np.float32)


def _tint(color, f):
    return f[:, :, None] * (np.array(color, np.float32) / 255.0)[None, None, :]


def _glow(w, h, cx, cy, r, color, alpha):
    yy, xx = _grid(w, h)
    f = np.clip(1.0 - np.hypot(xx - cx, yy - cy) / float(r), 0.0, 1.0) ** 2.2 * alpha
    return _tint(color, f)


def _pool(w, h, cx, cy, rx, ry, color, alpha):
    """Light landing on the floor / ground: a soft ellipse."""
    yy, xx = _grid(w, h)
    f = np.clip(1.0 - np.hypot((xx - cx) / float(rx), (yy - cy) / float(ry)), 0.0, 1.0) ** 1.4 * alpha
    return _tint(color, f)


def _beam(w, h, cx, top, bottom, a, b, color, alpha, u):
    """A visible cone of light from a lamp to the floor: a soft-edged trapezoid, brightest at the lamp."""
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).polygon([(cx - a, top), (cx + a, top), (cx + b, bottom), (cx - b, bottom)], fill=255)
    f = np.asarray(m.filter(ImageFilter.GaussianBlur(max(2.0, 5 * u))), np.float32) / 255.0
    yy = _grid(w, h)[0]
    f = f * np.clip(1.0 - 0.5 * (yy - top) / max(1.0, bottom - top), 0.0, 1.0) * alpha
    return _tint(color, f)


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


def _room_plan(scene, w, h, floor_y, S, seed, layout, view):
    u = min(w, h) / 1080.0
    portrait = h > w
    vx0, vy0, vx1, vy1 = view or (0, 0, w, h)
    vw, vh = vx1 - vx0, vy1 - vy0
    add = np.zeros((h, w, 3), np.float32)
    anchors = None                                    # lamps the engine already draws, known only for its own layouts
    if layout == "lesson" and not portrait:
        anchors = ANCHORS.get(scene)
    elif layout == "reel" and portrait:
        anchors = ANCHORS_PORTRAIT.get(scene)
    hang = []                                         # lamps we draw ourselves
    if view:                                          # cropped video: keep every light inside the visible window
        lamps = [(ax * w, ay * h) for ax, ay in (anchors or []) if vx0 + 60 < ax * w < vx1 - 60 and ay * h > vy0 + 30]
        if len(lamps) < 2:
            hang = [(vx0 + 0.17 * vw, vy0 + 0.24 * vh), (vx0 + 0.83 * vw, vy0 + 0.24 * vh)]
            lamps = lamps + hang
    elif anchors:
        lamps = [(ax * w, ay * h) for ax, ay in anchors]
    else:
        lx = (0.16, 0.5, 0.84) if not portrait else (0.2, 0.8)
        lamps = [(x * w, (0.2 if not portrait else 0.26) * h) for x in lx]
        hang = lamps
    k = 1.5 * u
    bottom = max(floor_y, max(cy for _, cy in lamps) + 200 * u)
    for cx, cy in lamps:
        top = cy + 16 * k
        a = 40 * k
        add += _glow(w, h, cx, cy, 330 * u, (255, 196, 112), 0.50 * S)
        add += _beam(w, h, cx, top, bottom, a, a + 0.36 * (bottom - top), BEAM, 0.40 * S, u)
        add += _pool(w, h, cx, bottom, a + 0.40 * (bottom - top), max(26 * u, 0.035 * vh), (255, 214, 150), 0.45 * S)
    for fx, fy in ((0.28, 0.40), (0.74, 0.42)) if not portrait else ((0.25, 0.36), (0.78, 0.50)):
        add += _glow(w, h, vx0 + fx * vw, vy0 + fy * vh, 0.30 * max(vw, vh), (255, 190, 120), 0.20 * S)
    cords, bulbs = _swags(w, h, u, seed, view)
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for x, y, c in bulbs:
        r = 26 * u
        hd.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * 0.9) for v in c))
    add += np.asarray(halo.filter(ImageFilter.GaussianBlur(20 * u)), np.float32) / 255.0 * (1.1 * S)
    return dict(add=add, hang=hang, posts=[], cords=cords, bulbs=bulbs, u=u, k=k, dots=[])


def _outdoor_plan(scene, w, h, floor_y, S, seed, tod, view):
    u = min(w, h) / 1080.0
    portrait = h > w
    rnd = random.Random(seed)
    vx0, vy0, vx1, vy1 = view or (0, 0, w, h)
    vw, vh = vx1 - vx0, vy1 - vy0
    add = np.zeros((h, w, 3), np.float32)
    ground = min(h - 6, floor_y + 0.045 * vh)         # where the lamp posts stand
    head_y = max(ground - 0.46 * vh, vy0 + 0.20 * vh)
    xs = (0.09, 0.91) if not portrait else (0.12, 0.88)
    posts = [(vx0 + fx * vw, ground, head_y) for fx in xs]
    k = 1.6 * u
    for x, base, hy in posts:
        top = hy + 16 * k
        bottom = base + 0.02 * vh
        a = 40 * k
        add += _glow(w, h, x, hy, 360 * u, (255, 196, 112), 0.55 * S)
        add += _beam(w, h, x, top, bottom, a, a + 0.40 * (bottom - top), BEAM, 0.42 * S, u)
        add += _pool(w, h, x, bottom, a + 0.46 * (bottom - top), max(30 * u, 0.04 * vh), (255, 214, 150), 0.50 * S)
    dots = []
    if tod not in ("day", "morning"):                 # soft out-of-focus city lights in the distance
        halo = Image.new("RGB", (w, h), (0, 0, 0))
        hd = ImageDraw.Draw(halo)
        for i in range(14):
            x = vx0 + rnd.uniform(0.06, 0.94) * vw
            y = vy0 + rnd.uniform(0.14, 0.50) * vh
            r = rnd.uniform(14, 34) * u
            c = WARM[i % len(WARM)]
            hd.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * 0.8) for v in c))
        add += np.asarray(halo.filter(ImageFilter.GaussianBlur(7 * u)), np.float32) / 255.0 * (0.75 * S)
    return dict(add=add, hang=[], posts=posts, cords=[], bulbs=[], u=u, k=k, dots=dots)


def _draw_lamp(d, x, y, k):
    """A lamp head like a warm shade with a glowing underside; (x, y) is the middle of the shade."""
    d.polygon([(x - 30 * k, y - 16 * k), (x + 30 * k, y - 16 * k), (x + 44 * k, y + 14 * k), (x - 44 * k, y + 14 * k)], fill=(246, 178, 96, 255))
    d.polygon([(x - 30 * k, y - 16 * k), (x + 30 * k, y - 16 * k), (x + 22 * k, y - 4 * k), (x - 22 * k, y - 4 * k)], fill=(255, 214, 140, 255))
    d.ellipse((x - 26 * k, y + 8 * k, x + 26 * k, y + 22 * k), fill=(255, 244, 205, 255))


def apply(img, scene, floor_y=None, tod=None, outdoor=(), protect=None, seed=3, layout=None, view=None):
    """A copy of `img` with cozy lights, or `img` itself when there is nothing to light (or on any problem)."""
    try:
        kind = kind_of(scene, outdoor)
        if kind is None:
            return img
        src = img.convert("RGB")
        w, h = src.size
        floor_y = floor_y or int(0.74 * h)
        S = (STRENGTH if kind == "room" else OUT_STRENGTH).get(tod, STRENGTH[None])
        plan = _room_plan(scene, w, h, floor_y, S, seed, layout, view) if kind == "room" else _outdoor_plan(scene, w, h, floor_y, S, seed, tod, view)
        add, u, k = plan["add"], plan["u"], plan["k"]
        a = np.asarray(src, np.float32)
        a = a * (1.0 + S * np.array([0.045, 0.0, -0.07], np.float32))          # warm tint
        a = a * (1.0 - (0.27 if kind == "room" else 0.12) * min(S, 1.0))        # a slightly dimmer scene, so the lamps glow
        yy, xx = _grid(w, h)
        vig = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414
        a = a * (1.0 - (0.10 + 0.10 * S) * np.clip(vig, 0, 1) ** 2.2)[:, :, None]    # soft vignette
        a = 255.0 - (255.0 - a) * (1.0 - np.clip(add, 0, 0.92))                     # screen blend
        out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(out, "RGBA")
        vy0 = view[1] if view else 0
        for pts in plan["cords"]:
            d.line(pts, fill=(70, 54, 48, 210), width=max(2, int(3 * u)))
        for x, y, c in plan["bulbs"]:
            r = 11 * u
            d.ellipse((x - r * 1.9, y - r * 1.9, x + r * 1.9, y + r * 1.9), fill=c + (100,))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 244, 214, 255))
        for fx, fy in plan["hang"]:                    # hanging lamps: a cord from the top and a shade
            d.line([(fx, vy0), (fx, fy - 16 * k)], fill=(60, 48, 44, 230), width=max(2, int(4 * u)))
            _draw_lamp(d, fx, fy, k)
        for x, base, hy in plan["posts"]:              # street lamps: a pole, a foot and a shade
            pw = 7 * u
            d.rectangle((x - pw, hy + 14 * k, x + pw, base), fill=(58, 50, 66, 255))
            d.rectangle((x - 18 * u, base - 12 * u, x + 18 * u, base + 4 * u), fill=(58, 50, 66, 255))
            _draw_lamp(d, x, hy, k)
        if protect:                                    # keep e.g. the title pill untouched
            x0, y0, x1, y1 = protect
            m = Image.new("L", (w, h), 255)
            ImageDraw.Draw(m).rectangle((x0, y0, x1, y1), fill=0)
            out = Image.composite(out, src, m.filter(ImageFilter.GaussianBlur(10)))
        return out.convert("RGBA") if img.mode == "RGBA" else out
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
