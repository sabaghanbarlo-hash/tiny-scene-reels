"""Stand-in for the real story engine (jp/story/lesson.py), for local layout tests and CI checks.

It has the same names the card renderers use (font, wrap, pill, sprite, CHARS, INK, SOFT, FPS, SR, Track,
mouth_levels, write_wav, to_romaji). The characters are drawn by the SAME sprite() code as the real engine,
so a layout that looks right here looks right in the real render. Voices are test tones only.
"""
import functools, glob, os, re, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1920, 1080, 24, 24000
CHAR_SCALE = 0.9
SPRITE_W, SPRITE_H = int(560 * CHAR_SCALE), int(760 * CHAR_SCALE)
INK, SOFT, ROMA = (52, 40, 44), (90, 78, 80), (176, 110, 128)

_JP = {
    "Mika": dict(voice="ja-JP-NanamiNeural", hair=(74, 45, 38), skin=(255, 224, 205), top=(244, 168, 184),
                 accent=(222, 110, 134), long_hair=True),
    "Alex": dict(voice="ja-JP-KeitaNeural", hair=(139, 98, 64), skin=(250, 214, 190), top=(142, 178, 150),
                 accent=(96, 150, 112), long_hair=False),
    "Hana": dict(voice="ja-JP-NanamiNeural", hair=(118, 72, 52), skin=(250, 218, 196), top=(150, 190, 214),
                 accent=(96, 150, 190), long_hair=False, extra=True),
}
CHARS = dict(_JP)


@functools.lru_cache(None)
def font(size, bold=True):
    w = "Bold" if bold else "Regular"
    for pat in (f"/usr/share/fonts/**/NotoSansCJK-{w}.ttc", "/usr/share/fonts/**/*CJK*.tt*", "/usr/share/fonts/**/DejaVuSans.ttf"):
        g = sorted(glob.glob(pat, recursive=True))
        if g:
            try:
                return ImageFont.truetype(g[0], size)
            except Exception:
                pass
    return ImageFont.load_default()


def wrap(text, f, maxw):
    if not text:
        return []
    sep = " " if " " in text else ""
    toks = text.split(" ") if sep else list(text)
    out, cur = [], ""
    for t in toks:
        trial = cur + sep + t if cur else t
        if f.getlength(trial) > maxw and cur:
            out.append(cur)
            cur = t
        else:
            cur = trial
    out.append(cur)
    return out


def to_romaji(t):
    return ""


def sprite(name, mouth, blink, out=1.0, full=False):          # identical to the real engine's sprite()
    c, S = CHARS[name], 2 * CHAR_SCALE
    w, h = int(560 * S), int(960 * S)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    P = lambda *v: [int(x * S) for x in v]
    ell = lambda box, fill: d.ellipse(P(*box), fill=fill)
    ink, hair, skin, top, acc = (70, 45, 48), c["hair"], c["skin"], c["top"], c["accent"]
    if c["long_hair"]:
        d.rounded_rectangle(P(110, 170, 450, 590), radius=int(110 * S), fill=hair)
    shoe = (96, 66, 60)
    if c["long_hair"]:
        for x0 in (214, 306):
            d.rounded_rectangle(P(x0, 780, x0 + 42, 905), radius=int(16 * S), fill=skin)
            d.rounded_rectangle(P(x0 - 2, 862, x0 + 44, 912), radius=int(14 * S), fill=(250, 248, 246))
            ell((x0 - 14, 896, x0 + 62, 940), shoe)
        d.polygon(P(178, 640, 382, 640, 414, 805, 146, 805), fill=(122, 132, 196))
        for x in range(170, 400, 46):
            d.line(P(x, 700, x - (280 - x) * 0.08, 800), fill=(104, 114, 178), width=int(5 * S))
    else:
        for x0 in (198, 292):
            d.rounded_rectangle(P(x0, 640, x0 + 72, 890), radius=int(26 * S), fill=(96, 112, 150))
            ell((x0 - 10, 876, x0 + 84, 926), shoe)
        d.rounded_rectangle(P(190, 628, 370, 700), radius=int(26 * S), fill=(96, 112, 150))
    d.rounded_rectangle(P(185, 450, 375, 690), radius=int(60 * S), fill=top)
    d.polygon(P(245, 452, 280, 505, 315, 452), fill=skin)
    ell((140, 500, 210, 650), top); ell((350, 500, 420, 650), top)
    ell((148, 625, 205, 675), skin); ell((355, 625, 412, 675), skin)
    ell((125, 145, 435, 455), skin)
    d.pieslice(P(118, 136, 442, 460), 180, 360, fill=hair)
    if c["long_hair"]:
        for x in range(150, 420, 48):
            ell((x - 34, 225, x + 34, 300 + (12 if (x // 48) % 2 else 0)), hair)
        ell((112, 280, 168, 520), hair); ell((392, 280, 448, 520), hair)
        ell((340, 165, 392, 215), acc); ell((355, 180, 377, 200), (255, 240, 200))
    else:
        for x in range(135, 420, 58):
            d.polygon(P(x, 225, x + 58, 225, x + 29, 305), fill=hair)
        d.polygon(P(262, 120, 300, 120, 282, 165), fill=hair)
    for ex in (222, 338):
        if blink:
            d.arc(P(ex - 26, 335, ex + 26, 375), 200, 340, fill=ink, width=int(6 * S))
        else:
            ell((ex - 24, 318, ex + 24, 382), (55, 35, 42))
            ell((ex - 15, 330, ex + 3, 350), (255, 255, 255)); ell((ex + 6, 358, ex + 16, 368), (255, 255, 255))
    ell((168, 388, 215, 412), (250, 172, 170)); ell((345, 388, 392, 412), (250, 172, 170))
    if mouth == 0:
        d.arc(P(262, 400, 298, 430), 20, 160, fill=ink, width=int(5 * S))
    elif mouth == 1:
        ell((268, 408, 292, 430), (120, 40, 52))
    else:
        ell((258, 405, 302, 442), (120, 40, 52)); ell((266, 424, 294, 440), (236, 120, 132))
    if not full:
        im = im.crop((0, 0, w, int(760 * S)))
        return im.resize((int(SPRITE_W * out), int(SPRITE_H * out)), Image.LANCZOS)
    return im.resize((int(SPRITE_W * out), int(SPRITE_H * out * 960 / 760)), Image.LANCZOS)


@functools.lru_cache(None)
def pill(text, fill, fg=(255, 255, 255), size=32):
    f = font(size); tw = int(f.getlength(text)) + 56; h = int(size * 1.8)
    im = Image.new("RGBA", (tw, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, tw - 1, h - 1), radius=h // 2, fill=fill)
    d.text((tw / 2, h / 2), text, font=f, fill=fg, anchor="mm")
    return im


def write_wav(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


class Track:
    """Same interface as the real Track; every voice is a test tone."""

    def __init__(self, tmp, rate, dummy):
        self.tmp, self.rate, self.dummy = tmp, rate, dummy
        self.chunks, self.t, self.talk, self.k = [], 0.0, [], 0

    def gap(self, sec):
        self.chunks.append(np.zeros(int(sec * SR), np.float32)); self.t += int(sec * SR) / SR

    def say(self, text, who, rate=None):
        text = text.strip()
        if not text:
            return self.t, self.t
        n = int(max(0.8, len(text) * 0.09) * SR); t = np.arange(n) / SR
        x = (0.4 * np.sin(2 * np.pi * (220 if who != "Narrator" else 170) * t) * np.abs(np.sin(2 * np.pi * 3.5 * t)) ** 0.7).astype(np.float32)
        a = self.t
        self.chunks.append(x); self.t += len(x) / SR
        if who in CHARS:
            self.talk.append((who, a, self.t))
        return a, self.t

    def audio(self, total):
        self.chunks.append(np.zeros(int((total - self.t) * SR) + SR, np.float32))
        x = np.concatenate(self.chunks)
        return x / max(0.01, np.abs(x).max()) * 0.9


def mouth_levels(audio, n):
    spf = SR / FPS
    rms = np.array([np.sqrt(np.mean(audio[int(i * spf):int((i + 1) * spf)] ** 2) + 1e-12)
                    if int(i * spf) < len(audio) else 0 for i in range(n)])
    ref = np.percentile(rms[rms > 1e-3], 90) if (rms > 1e-3).any() else 1
    lv = np.clip(rms / ref, 0, 1.2)
    sm = lv.copy(); sm[1:-1] = 0.5 * lv[1:-1] + 0.25 * (lv[:-2] + lv[2:])
    return np.where(sm < 0.15, 0, np.where(sm < 0.55, 1, 2))


def build(key):
    import sys
    return sys.modules[__name__]
