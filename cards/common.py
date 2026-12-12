"""Shared helpers for the card engines: card_reel.py (videos) and card_post.py (Instagram carousels).

Cards reuse the story engine of the channel (fonts, pills, Mika/Alex/Camille/... sprites, voices), so the
characters and voices are always the real ones. Nothing here needs an API key or a paid service.
"""
import functools, glob, math, os, random, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (HERE, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

VW, VH = 1080, 1920

THEMES = {   # card colors: Tiny French is blue, Tiny Japanese is pink (same as scene_reel.py), Tiny Spanish is orange
    "fr": dict(main=(66, 133, 230), dark=(36, 88, 170), tint=(238, 245, 255), bg_top=(243, 248, 255), bg_bot=(220, 235, 252)),
    "jp": dict(main=(236, 98, 150), dark=(188, 58, 108), tint=(255, 240, 246), bg_top=(255, 245, 249), bg_bot=(252, 227, 238)),
    "es": dict(main=(240, 150, 60), dark=(196, 104, 20), tint=(255, 247, 236), bg_top=(255, 249, 240), bg_bot=(253, 232, 208)),
}
BRANDS = {
    "fr": dict(name="Tiny French", lang="French", cta="Follow Tiny French for a new tiny lesson every day!"),
    "jp": dict(name="Tiny Japanese", lang="Japanese", cta="Follow Tiny Japanese for a new tiny lesson every day!"),
    "es": dict(name="Tiny Spanish", lang="Spanish", cta="Follow Tiny Spanish for a new tiny lesson every day!"),
}
GOOD, BAD, GOLD = (52, 168, 110), (226, 84, 90), (244, 176, 40)


class ScriptError(Exception):
    pass


# ------------------------------------------------------------------ engine
def load_engine(key, mock=False):
    if mock:
        import mock_engine
        return mock_engine
    import scene_reel                      # lives at the repo root; loads jp/ or fr/ (the real story engine)
    return scene_reel.load_engine(key)


def hosts_of(L):
    return [n for n, c in L.CHARS.items() if not c.get("extra")][:2]


# ------------------------------------------------------------------ script files
def read_pairs(path):
    """A card script is 'key: value' lines. Returns [(key, value), ...] in order; '#' lines and blanks are skipped."""
    out = []
    for raw in open(path, encoding="utf-8").read().splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", s)
        if not m:
            raise ScriptError(f"line not understood (expected 'key: value'): {s[:60]}")
        out.append((m.group(1).lower(), m.group(2).strip()))
    return out


def first(pairs, key, default=None):
    for k, v in pairs:
        if k == key:
            return v
    return default


def all_of(pairs, key):
    return [v for k, v in pairs if k == key]


def fields(v):
    return [x.strip() for x in v.split("|")]


def is_latin(s):
    return bool(s) and re.fullmatch(r"[A-Za-z0-9 '’?!.,\-ōūāīēÀ-ÿ]+", s) is not None


def word(v, L=None, jp=True):
    """'text | reading | romaji | meaning'. Shorter forms: 'text | meaning', 'text | romaji | meaning'
    (a Latin middle field is the romaji/respelling, anything else is the reading)."""
    f = fields(v)
    if not f or not f[0]:
        raise ScriptError(f"empty word: {v!r}")
    text, reading, romaji, meaning = f[0], "", "", ""
    if len(f) == 2:
        meaning = f[1]
    elif len(f) == 3:
        if is_latin(f[1]) and not is_latin(f[0]):
            romaji = f[1]
        else:
            reading = f[1]
        meaning = f[2]
    elif len(f) >= 4:
        reading, romaji, meaning = f[1], f[2], f[3]
    if jp and not romaji and L is not None and hasattr(L, "to_romaji"):
        src = reading or text
        if re.search(r"[぀-ヿ㐀-鿿]", src):
            romaji = (L.to_romaji(src) or "").lower()
    return dict(text=text, reading=reading, romaji=romaji, meaning=meaning,
                say=(reading or text))                     # what a voice reads (kana reads better than lone kanji)


# ------------------------------------------------------------------ animation
def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp01(x)
    return 3 * x * x - 2 * x ** 3


def pop(x):
    """Overshoot: 0 -> 1.08 -> 1."""
    x = clamp01(x)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, t0, dur):
    return clamp01((t - t0) / dur)


# ------------------------------------------------------------------ drawing
def vgrad(w, h, a, b):
    ys = np.linspace(0, 1, h)[:, None, None]
    arr = (np.array(a)[None, None, :] * (1 - ys) + np.array(b)[None, None, :] * ys)
    return Image.fromarray(np.repeat(arr, w, axis=1).astype("uint8"), "RGB")


def background(L, th, w=VW, h=VH, dots=True):
    """Soft gradient with a faint screentone (manga dots). Brand-colored, never busy behind text."""
    bg = vgrad(w, h, th["bg_top"], th["bg_bot"]).convert("RGBA")
    if dots:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        col = th["main"] + (26,)
        for row, y in enumerate(range(20, h, 40)):
            for x in range(20 + (20 if row % 2 else 0), w, 40):
                d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=col)
        bg = Image.alpha_composite(bg, layer)
    return bg


def panel(w, h, fill, outline=None, ow=6, radius=48, shadow=True):
    """Rounded card with a soft shadow. The image has a 40px margin, so its centre is the panel's centre.
    Returns a fresh copy every time (the caller draws on it), the expensive shadow is cached."""
    return _panel(w, h, fill, outline, ow, radius, shadow).copy()


@functools.lru_cache(maxsize=512)
def _panel(w, h, fill, outline, ow, radius, shadow):
    m = 40
    im = Image.new("RGBA", (w + 2 * m, h + 2 * m), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("L", im.size, 0)
        ImageDraw.Draw(sh).rounded_rectangle((m, m + 10, m + w, m + 10 + h), radius=radius, fill=78)
        sh = sh.filter(ImageFilter.GaussianBlur(14))
        col = Image.new("RGBA", im.size, (70, 60, 100, 0))
        col.putalpha(sh)
        im = Image.alpha_composite(im, col)
    ImageDraw.Draw(im).rounded_rectangle((m, m, m + w, m + h), radius=radius, fill=fill, outline=outline, width=ow if outline else 0)
    return im


def put(fr, img, cx, cy, scale=1.0, alpha=1.0):
    """Paste img centred on (cx, cy), optionally scaled and faded."""
    if alpha <= 0 or scale <= 0:
        return
    if scale != 1.0:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    if alpha < 1.0:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    x, y = int(cx - img.width / 2), int(cy - img.height / 2)
    sx, sy = max(0, -x), max(0, -y)                       # alpha_composite cannot take negative offsets: crop instead
    ex, ey = min(img.width, fr.width - x), min(img.height, fr.height - y)
    if ex <= sx or ey <= sy:
        return
    fr.alpha_composite(img.crop((sx, sy, ex, ey)), (x + sx, y + sy))


def fit(L, s, size, bold, maxw, minsize=22):
    while size > minsize:
        f = L.font(size, bold)
        if f.getlength(s) <= maxw:
            return f
        size -= 2
    return L.font(minsize, bold)


def text_img(L, s, size, color, bold=True, maxw=None, stroke=0, stroke_fill=(255, 255, 255)):
    f = fit(L, s, size, bold, maxw) if maxw else L.font(size, bold)
    bb = f.getbbox(s, stroke_width=stroke)
    im = Image.new("RGBA", (bb[2] - bb[0] + 8 + 2 * stroke, bb[3] - bb[1] + 8 + 2 * stroke), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 + stroke - bb[0], 4 + stroke - bb[1]), s, font=f, fill=color, stroke_width=stroke, stroke_fill=stroke_fill)
    return im


def wrapped(L, s, size, color, bold, maxw, line=1.25, align="center"):
    f = L.font(size, bold)
    lines = L.wrap(s, f, maxw)
    h = int(size * line)
    im = Image.new("RGBA", (maxw + 8, h * len(lines) + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k, ln in enumerate(lines):
        x = (maxw + 8) / 2 if align == "center" else 4
        d.text((x, 4 + k * h), ln, font=f, fill=color, anchor="ma" if align == "center" else "la")
    return im


_EMOJI_PATHS = ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "/usr/share/fonts/**/NotoColorEmoji*.ttf")


@functools.lru_cache(maxsize=256)
def emoji_img(ch, px):
    """A colour emoji as an RGBA image whose longest side is px. Needs the fonts-noto-color-emoji package."""
    path = next((p for pat in _EMOJI_PATHS for p in sorted(glob.glob(pat, recursive=True))), None)
    if not path:
        raise ScriptError("colour emoji font missing (apt install fonts-noto-color-emoji)")
    f = ImageFont.truetype(path, 109)
    im = Image.new("RGBA", (200, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
    bb = im.getbbox()
    if not bb:
        raise ScriptError(f"this emoji cannot be drawn: {ch!r}")
    im = im.crop(bb)
    s = px / max(im.size)
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)


def impact(d, cx, cy, r, color, n=3, spread=26, length=34, width=9):
    """Anime-style 'ping' marks (short dashes fanning out) around a point, like the yellow marks over a surprised head."""
    for k in range(n):
        a = math.radians(-90 - spread + k * (2 * spread / max(1, n - 1)))
        x0, y0 = cx + math.cos(a) * r, cy + math.sin(a) * r
        x1, y1 = cx + math.cos(a) * (r + length), cy + math.sin(a) * (r + length)
        d.line([(x0, y0), (x1, y1)], fill=color, width=width)
        d.ellipse((x0 - width / 2, y0 - width / 2, x0 + width / 2, y0 + width / 2), fill=color)
        d.ellipse((x1 - width / 2, y1 - width / 2, x1 + width / 2, y1 + width / 2), fill=color)


def confetti(fr, cx, cy, age, colors, n=34, seed=3, life=1.5):
    """A short burst of confetti; age in seconds since the burst."""
    if age < 0 or age > life:
        return
    rng = random.Random(seed)
    d = ImageDraw.Draw(fr)
    for k in range(n):
        a = rng.uniform(0, 2 * math.pi)
        v = rng.uniform(260, 620)
        x = cx + math.cos(a) * v * age
        y = cy + math.sin(a) * v * age + 900 * age * age * 0.5
        r = rng.choice((8, 10, 13))
        col = colors[k % len(colors)]
        fade = int(255 * (1 - clamp01((age - life * 0.55) / (life * 0.45))))
        if rng.random() < 0.5:
            d.ellipse((x - r, y - r, x + r, y + r), fill=col + (fade,))
        else:
            d.rounded_rectangle((x - r, y - r / 2, x + r, y + r / 2), radius=3, fill=col + (fade,))


# ------------------------------------------------------------------ sound effects (numpy, no files)
def _env(n, sr, decay):
    return np.exp(-decay * np.arange(n) / sr)


def sfx(kind, sr):
    t = lambda d: np.arange(int(d * sr)) / sr
    if kind == "ding":
        a, b = t(0.55), t(0.55)
        x = 0.5 * np.sin(2 * np.pi * 988 * a) * _env(len(a), sr, 6)
        y = np.concatenate([np.zeros(int(0.09 * sr)), 0.5 * np.sin(2 * np.pi * 1319 * b) * _env(len(b), sr, 5)])
        out = np.zeros(max(len(x), len(y)))
        out[:len(x)] += x; out[:len(y)] += y
        return (out * 0.55).astype(np.float32)
    if kind == "pop":
        a = t(0.16)
        f = 500 + 900 * (a / 0.16)
        return (0.45 * np.sin(2 * np.pi * np.cumsum(f) / sr) * _env(len(a), sr, 24)).astype(np.float32)
    if kind == "tick":
        a = t(0.05)
        return (0.35 * np.sin(2 * np.pi * 1900 * a) * _env(len(a), sr, 70)).astype(np.float32)
    if kind == "buzz":
        a = t(0.38)
        saw = 2 * ((a * 150) % 1) - 1
        return (0.22 * saw * _env(len(a), sr, 5)).astype(np.float32)
    if kind == "whoosh":
        a = t(0.28)
        rng = np.random.default_rng(1)
        noise = rng.standard_normal(len(a))
        k = np.ones(40) / 40
        sm = np.convolve(noise, k, mode="same")
        return (0.5 * sm * np.sin(np.pi * a / 0.28) ** 2).astype(np.float32)
    raise ValueError(kind)


def mix_sfx(audio, sr, events):
    """events: [(time_sec, kind), ...]; returns the audio with the sound effects added (kept below the voices)."""
    out = audio.copy()
    for tsec, kind in events:
        s = sfx(kind, sr)
        i = int(tsec * sr)
        if i >= len(out):
            continue
        j = min(len(out), i + len(s))
        out[i:j] += s[:j - i] * 0.8
    peak = float(np.abs(out).max())
    return out / peak * 0.92 if peak > 0.95 else out


# ------------------------------------------------------------------ misc
def gh_error(title, msg):
    """One line the GitHub Actions log shows as a red error annotation."""
    msg = msg.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::error title={title}::{msg}")
