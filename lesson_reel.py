#!/usr/bin/env python3
"""Daily lesson Reels: English explanations, target-language examples, one presenter per video.
    python lesson_reel.py scenes/day/fr/day-01-morning.txt -o output
"""
import argparse, asyncio, math, os, subprocess, sys, tempfile, time, functools
import numpy as np, edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = os.path.dirname(os.path.abspath(__file__))
RS = None          # the character rig of the chosen language, loaded in main()
LANG = "fr"
BRAND = {"fr": "Tiny French", "ja": "Tiny Japanese"}
HOSTS = {"fr": ("Marinette", "Adrien"), "ja": ("Mika", "Alex")}
JP_LOOK = {"Mika": dict(hair=(74, 45, 38), skin=(255, 224, 205), top=(244, 168, 184), accent=(222, 110, 134), long_hair=True),
           "Alex": dict(hair=(139, 98, 64), skin=(250, 214, 190), top=(142, 178, 150), accent=(96, 150, 112), long_hair=False)}

def load_rig(lang):
    global RS, LANG
    d = os.path.join(ROOT, "jp" if lang == "ja" else "fr")
    sys.path[:0] = [d, os.path.join(d, "story")]
    import rigsvg
    RS, LANG = rigsvg, lang

W, H, FPS, FLOOR = 720, 1280, 24, 940
EN_VOICES = {"Marinette": "en-US-AvaNeural", "Adrien": "en-US-AndrewNeural", "Mika": "en-US-AvaNeural", "Alex": "en-US-AndrewNeural"}   # English explanations match the presenter
VOICES = {"Marinette": "fr-FR-DeniseNeural", "Adrien": "fr-FR-HenriNeural", "Mika": "ja-JP-NanamiNeural", "Alex": "ja-JP-KeitaNeural"}
THEMES = {"bed": ("#fbc02d", "#e65100"), "calendar": ("#3fd19a", "#0b8a78"), "mirror": ("#a18cff", "#4a34b0"),
          "wake": ("#ffc93c", "#d35400"), "stand": ("#ff9e7a", "#b0274f"), "shower": ("#4fd0f0", "#0d66b0"),
          "dress": ("#ffb28a", "#c0345c"),
          "cafe": ("#d98c5f", "#7a3f2a"), "kitchen": ("#f6c28b", "#a9552f"), "park": ("#8fd3f4", "#4f9d4a"), "follow": ("#5b4bb7", "#2c1f66")}

def font(n):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"):
        if os.path.exists(p): return ImageFont.truetype(p, n)
    raise SystemExit("font missing")

def parse(path):
    meta, lines = {}, []
    for raw in open(path, encoding="utf-8"):
        s = raw.strip()
        if not s or s.startswith("#"): continue
        if "|" in s:
            sc, chips, say, sub, act = [x.strip() for x in s.split("|")]
            lines.append(dict(scene=sc, beats=[b.strip() for b in act.split(">")], chips=[c.strip() for c in chips.split(";")],
                              say=[tuple(p.strip().split(":", 1)) for p in say.split(" ; ")], sub=sub))
        else:
            k, v = s.split(":", 1); meta[k.strip()] = v.strip()
    return meta, lines

def pcm(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "24000", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16)

def speak(text, voice_name, rate, path):
    for attempt in range(4):
        try:
            return asyncio.run(edge_tts.Communicate(text, voice_name, rate=rate).save(path))
        except Exception:
            if attempt == 3: raise
            time.sleep(3 * (attempt + 1))

def voice(lines, who, tmp):
    audio, t, n = [np.zeros(4800, np.int16)], 0.2, 0
    for ln in lines:
        ln["start"] = t
        for lang, text in ln["say"]:
            p = os.path.join(tmp, f"{n}.mp3"); n += 1
            fr = lang != "en"          # target-language segment
            speak(text, VOICES[who] if fr else EN_VOICES[who], "-15%" if fr else "+0%", p)
            a = pcm(p); gap = np.zeros(int(24000 * .2), np.int16)
            audio += [a, gap]; t += (len(a) + len(gap)) / 24000
        audio.append(np.zeros(7200, np.int16)); t += .3
        ln["end"] = t
    return np.concatenate(audio)

def base_scene(scene, day):
    top, bot = (Image.new("RGB", (1, 1), c).getpixel((0, 0)) for c in THEMES[scene])
    im = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(im)
    for y in range(H):
        if y < FLOOR:
            col = tuple(int(a + (255 - a) * .45 * (1 - y / FLOOR)) for a in top)
        else:
            k = (y - FLOOR) / (H - FLOOR); col = tuple(int(b * (1 - .35 * k)) for b in bot)
        d.line([(0, y), (W, y)], fill=col)
    d.rectangle((0, FLOOR, W, FLOOR + 6), fill="white")
    def box(b, r, c, o=None): d.rounded_rectangle(b, r, fill=c, outline=o, width=8)
    def plant(x):
        for dx in (-45, 0, 45): d.ellipse((x + dx - 22, FLOOR - 190 + abs(dx), x + dx + 22, FLOOR - 70), fill="#2e9e5b")
        box((x - 40, FLOOR - 80, x + 40, FLOOR), 14, "#7b4fc9")
    def window(x, y):
        box((x, y, x + 150, y + 170), 14, "#bfe9ff", "white")
        d.line((x + 75, y, x + 75, y + 170), fill="white", width=7); d.ellipse((x + 20, y + 25, x + 60, y + 65), fill="#ffe27a")
    if scene in ("bed", "wake"):
        window(60, 440)
        box((380, 700, 420, FLOOR), 14, "#9c5a3c"); box((390, 820, 700, 900), 24, "#fff4e8"); box((470, 810, 700, FLOOR - 30), 30, "#f0568c")
        for x in range(500, 690, 45): d.ellipse((x, 850, x + 12, 862), fill="white")
    elif scene == "mirror":
        d.ellipse((430, 450, 670, FLOOR - 20), fill="#dff6ff", outline="#f2b632", width=14); plant(70)
    elif scene == "stand":
        window(510, 450); plant(620); plant(90)
    elif scene == "shower":
        box((430, 430, 670, FLOOR), 20, "#e8fbff", "white"); box((500, 455, 600, 485), 10, "#8aa4b8")
        for x in range(505, 600, 24):
            for y in range(505, 880, 55): d.line((x, y + x % 30, x, y + 24 + x % 30), fill="#4aa8e8", width=5)
    elif scene == "dress":
        box((450, 470, 690, FLOOR), 18, "#9c5a3c"); d.line((470, 540, 670, 540), fill="#f2d2a0", width=8)
        for i, c in enumerate(("#3b82f6", "#f0568c", "#3fd19a")): box((480 + i * 65, 560, 535 + i * 65, 690), 16, c)
    elif scene == "calendar":
        box((130, 360, 590, 660), 26, "white"); box((130, 360, 590, 430), 26, "#f02f6b")
        for i in range(28):
            x, y = 158 + i % 7 * 60, 445 + i // 7 * 52
            box((x, y, x + 46, y + 42), 8, "#6d28d9" if i + 1 == day else "#eef2f7")
            d.text((x + 23, y + 21), str(i + 1), font=font(20), fill="white" if i + 1 == day else "#334155", anchor="mm")
    return im

def glow(im, x, y, r, color, alpha):
    g = Image.new("RGBA", (r * 4, r * 4))
    ImageDraw.Draw(g).ellipse((r, r, r * 3, r * 3), fill=color + (alpha,))
    im.alpha_composite(g.filter(ImageFilter.GaussianBlur(r * .5)), (x - r * 2, y - r * 2))

@functools.lru_cache(maxsize=None)
def background(scene, day):
    """Base scene plus room detail and warm light."""
    plain = base_scene(scene, day)
    im = plain.copy(); d = ImageDraw.Draw(im)
    if scene == "park":
        for x, y in ((90, 470), (420, 420), (600, 520)):
            for dx, dy, r in ((0, 0, 34), (36, -16, 44), (78, 0, 32)): d.ellipse((x + dx - r, y + dy - r, x + dx + r, y + dy + r), fill="white")
        for x, r in ((0, 190), (260, 140), (520, 210), (720, 150)): d.ellipse((x - r, FLOOR - r, x + r, FLOOR + r // 3), fill="#63b557")
        d.rectangle((0, FLOOR, W, H), fill="#4f9d4a")
        for x in (90, 640):
            d.rectangle((x - 16, 700, x + 16, FLOOR), fill="#8a5a3b"); d.ellipse((x - 90, 560, x + 90, 750), fill="#2f8a4c"); d.ellipse((x - 55, 590, x + 20, 660), fill="#45a861")
        for i in range(40):
            x, y = (i * 97) % W, FLOOR + 30 + (i * 53) % 300
            d.ellipse((x, y, x + 10, y + 10), fill=("#ffe27a", "#ff8fb1", "#ffffff")[i % 3])
        return im
    # wallpaper dots and floor boards
    for j, y in enumerate(range(190, FLOOR - 30, 64)):
        for x in range(30 + 32 * (j % 2), W, 64): d.ellipse((x, y, x + 6, y + 6), fill=(255, 255, 255, 255))
    for j, y in enumerate(range(FLOOR + 40, H, 60)):
        d.line((0, y, W, y), fill=(60, 30, 20, 255), width=3)
        for x in range(90 + 160 * (j % 2), W, 320): d.line((x, y - 56, x, y), fill=(60, 30, 20, 255), width=3)
    # paste the scene furniture back over the wallpaper
    mask = Image.new("L", (W, H)); md = ImageDraw.Draw(mask)
    for b in FURNITURE.get(scene, []): md.rounded_rectangle(b, 24, fill=255)
    im.paste(plain, (0, 0), mask); d = ImageDraw.Draw(im)
    d.ellipse((60, FLOOR + 6, 480, FLOOR + 80), fill="#c94f6d"); d.ellipse((100, FLOOR + 17, 440, FLOOR + 69), fill="#f4a6b8")
    # shelf with books and a framed Eiffel Tower
    d.rounded_rectangle((40, 395, 250, 410), 6, fill="#8a5a3b")
    for i, c in enumerate(("#3b82f6", "#f02f6b", "#3fd19a", "#fbbf24", "#6d28d9")):
        d.rounded_rectangle((56 + i * 27, 345 + (i % 2) * 10, 78 + i * 27, 395), 4, fill=c)
    d.rounded_rectangle((560, 330, 675, 420), 8, fill="#fff7e6", outline="#8a5a3b", width=8)
    if LANG == "ja":          # Mount Fuji instead of the Eiffel Tower
        d.polygon([(575, 405), (617, 350), (660, 405)], fill="#4a6fa5"); d.polygon([(601, 371), (617, 350), (634, 372), (617, 366)], fill="white")
    else:
        d.polygon([(617, 345), (598, 408), (608, 408), (617, 385), (627, 408), (637, 408)], fill="#475569"); d.line((603, 390, 632, 390), fill="#475569", width=4)
    if scene == "cafe":
        for i in range(12): d.pieslice((i * 60, 130, i * 60 + 60, 200), 0, 180, fill="#b4232f" if i % 2 else "#fff7e6")
        d.rounded_rectangle((400, 790, 700, 815), 10, fill="#8a5a3b"); d.rectangle((535, 815, 565, FLOOR), fill="#6b4128")
        for x in (450, 590):
            d.rounded_rectangle((x, 742, x + 58, 790), 10, fill="white"); d.arc((x + 46, 752, x + 78, 780), 270, 90, fill="white", width=8)
            for k in (14, 34): d.arc((x + k, 700, x + k + 16, 736), 90, 270, fill="white", width=4)
    if scene == "kitchen":
        d.rounded_rectangle((390, 780, 710, FLOOR), 14, fill="#fff1dc", outline="#8a5a3b", width=6); d.rectangle((380, 765, 720, 790), fill="#8a5a3b")
        d.rounded_rectangle((440, 700, 540, 765), 16, fill="#e0525f"); d.rounded_rectangle((428, 690, 552, 708), 8, fill="#b4232f")
        for i, c in enumerate(("#ef4444", "#f59e0b", "#84cc16")): d.ellipse((580 + i * 36, 728, 620 + i * 36, 765), fill=c)
    # hanging lamp, warm pools of light, soft evening shading at the edges
    d.line((360, 0, 360, 120), fill="#4a2c20", width=4); d.pieslice((315, 105, 405, 185), 180, 360, fill="#f2b632")
    glow(im, 360, 170, 130, (255, 214, 120), 120); glow(im, 120, 640, 110, (255, 196, 110), 70)
    shade = Image.new("L", (W, H), 90); ImageDraw.Draw(shade).ellipse((-180, 40, W + 180, H - 60), fill=0)
    dark = Image.new("RGBA", (W, H), (40, 15, 45, 255)); dark.putalpha(shade.filter(ImageFilter.GaussianBlur(120)))
    im.alpha_composite(dark)
    return im

@functools.lru_cache(maxsize=None)
def bulb(c):
    g = Image.new("RGBA", (64, 64))
    glow(g, 32, 32, 12, c, 190)
    ImageDraw.Draw(g).ellipse((26, 26, 38, 40), fill=(255, 248, 214, 255))
    return g

def fairy_lights(im, t):
    d = ImageDraw.Draw(im)
    pts = [(x, int(165 + 34 * abs(math.sin(x / 180 * math.pi)))) for x in range(0, W + 1, 12)]
    d.line(pts, fill="#4a2c20", width=3)
    for i, x in enumerate(range(36, W, 72)):
        y = int(165 + 34 * abs(math.sin(x / 180 * math.pi)))
        if math.sin(t * 3 + i * 1.7) > -.6: im.alpha_composite(bulb(((255, 190, 90), (255, 120, 150), (120, 210, 255))[i % 3]), (x - 32, y - 26))

def follow_card(im, t, age):
    d = ImageDraw.Draw(im)
    k = min(1, age / .35); y = int(235 + (1 - k) * 60)
    d.rounded_rectangle((60, y, 660, y + 230), 44, fill="#fff7fb", outline="#f02f6b", width=8)
    d.text((360, y + 62), "Follow", font=font(50), fill="#1e1b4b", anchor="mm")
    d.text((360, y + 132), BRAND[LANG], font=font(70 if LANG == "fr" else 62), fill="#2563eb", anchor="mm")
    d.text((360, y + 192), "A new tiny lesson every day", font=font(28), fill="#64748b", anchor="mm")
    for i in range(10):
        q = (t * .35 + i / 10) % 1; x, hy, r = 50 + (i * 137) % 620, 930 - 480 * q, 11 + i % 3 * 4
        d.ellipse((x - r, hy - r, x, hy), fill="#ff6b96"); d.ellipse((x, hy - r, x + r, hy), fill="#ff6b96")
        d.polygon([(x - r, hy - r / 2), (x + r, hy - r / 2), (x, hy + r)], fill="#ff6b96")

FURNITURE = {
    "bed": [(55, 435, 215, 615), (375, 695, 712, FLOOR)], "wake": [(55, 435, 215, 615), (375, 695, 712, FLOOR)],
    "mirror": [(425, 445, 675, FLOOR), (0, 745, 140, FLOOR)], "stand": [(505, 445, 665, 625), (20, 745, 160, FLOOR), (550, 745, 690, FLOOR)],
    "shower": [(425, 425, 675, FLOOR)], "dress": [(445, 465, 695, FLOOR)], "calendar": [(125, 355, 595, 665)],
}

@functools.lru_cache(maxsize=150)
def sprite(who, mouth, blink, expr, pose, pk, arm, walk, tick):
    cfg = dict(fr=True, hair=(50, 68, 122), skin=(253, 227, 203), top=(88, 130, 182), accent=(228, 140, 152),
               long_hair=False, trouser=(236, 228, 212), shoe=(214, 64, 70))
    cfg = JP_LOOK.get(who, cfg)
    im = RS.render(who, cfg, mouth, blink, expr, walk, arm, False, tick / 8, 350, 600, pose, pk)
    if im is None: raise SystemExit(f"cannot draw {who}")
    return im

def act(im, who, beat, age, t, mouth, scene):
    """A beat is expression/pose/move, e.g. joy/cheer/jump. Poses: rigsvg.POSES or wave. Moves: jump, walk, sway, lie."""
    expr, pose, move = (beat.split("/") + ["", ""])[:3]
    k = min(1, age / .3); pk = round(k * k * (3 - 2 * k) * 6) / 6
    arm = 1 + int(t * 4) % 2 if pose == "wave" else 0
    walk = int(t * 8) % 4 if move == "walk" else 0
    asleep = expr == "sleep"
    s = sprite(who, mouth, asleep or t % 3.1 < .12, "calm" if asleep else expr, pose if pose in RS.POSES else None, pk, arm, walk, int(t * 8))
    d = ImageDraw.Draw(im)
    if move == "lie":
        r = s.crop(s.getbbox()); r = r.resize((int(r.width * .6), int(r.height * .6)), Image.LANCZOS).rotate(90, expand=True)
        im.alpha_composite(r, (370, 830 - r.height // 2 + int(3 * math.sin(t * 2))))
        d.rounded_rectangle((520, 780, 712, 915), 34, fill="#f0568c", outline="white", width=5)
        for i in range(3):
            q = (t * .6 + i / 3) % 1
            d.text((430 + 70 * q, 730 - 130 * q), "Z", font=font(int(24 + 30 * q)), fill="white", stroke_width=2, stroke_fill="#1e1b4b")
        return
    x, y = (340 if scene == "shower" else 40), FLOOR - 585 + 3 * math.sin(t * 3)
    x = 390 if scene == "shower" else x
    if move == "jump" and age < .9: y -= 70 * abs(math.sin(age / .9 * math.pi * 2))
    if move == "sway": x += 24 * math.sin(t * 5)
    if move == "walk": x = -250 + (x + 250) * min(1, age / 1.2)
    pop = 1 + .05 * math.sin(min(1, age / .25) * math.pi)          # small bounce on every new beat
    if scene == "calendar":
        s = s.resize((158, 270), Image.LANCZOS); x, y = 281, FLOOR - 263 - (FLOOR - 585 - y)
    else:
        s = s.resize((int(350 * pop), int(600 * pop)), Image.LANCZOS); x -= (s.width - 350) / 2; y -= s.height - 600
    im.alpha_composite(s, (int(x), int(y)))
    if scene == "shower":
        for i in range(9):
            d.ellipse((x + 95 + i * 18, y + 85 + 20 * math.sin(i * 2 + t * 6), x + 135 + i * 18, y + 125 + 20 * math.sin(i * 2 + t * 6)), fill="white", outline="#bfe9ff", width=3)
        glass = Image.new("RGBA", (W, H)); ImageDraw.Draw(glass).rounded_rectangle((385, 720, 710, FLOOR), 20, fill=(200, 240, 255, 215), outline="white", width=8)
        im.alpha_composite(glass)
    if expr == "surprised": d.text((x + 300, y + 60), "!", font=font(90), fill="#f02f6b", stroke_width=5, stroke_fill="white")
    if expr == "thinking": d.text((x + 310, y + 50), "?", font=font(90), fill="#6d28d9", stroke_width=5, stroke_fill="white")

def jfont(n):
    for p in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"):
        if os.path.exists(p): return ImageFont.truetype(p, n)
    raise SystemExit("Japanese font missing (install fonts-noto-cjk)")

def chips(im, items, age):
    """Chip syntax: word or word~romaji; a leading * highlights it."""
    d = ImageDraw.Draw(im); size = 52
    make = jfont if LANG == "ja" else font
    parts = [(c.lstrip("*").split("~") + [""])[:2] for c in items]
    while size > 22:
        f, small = make(size), font(int(size * .5))
        ws = [max(f.getlength(w), small.getlength(r)) + 36 for w, r in parts]
        if sum(ws) + 12 * (len(ws) - 1) <= W - 40: break
        size -= 2
    x = (W - sum(ws) - 12 * (len(ws) - 1)) / 2
    for i, (c, (word, roma), w) in enumerate(zip(items, parts, ws)):
        k = min(1, max(0, (age - i * .12) / .2))
        if k > 0:
            y = 230 + (1 - k) * 40
            tall = size + 34 + (int(size * .6) if any(r for _, r in parts) else 0)
            col = "#f02f6b" if c.startswith("*") else ("#2563eb" if i == 0 else "#6d28d9")
            d.rounded_rectangle((x, y, x + w, y + tall), 20, fill=col, outline="white", width=4)
            d.text((x + w / 2, y + (size + 34) / 2), word, font=f, fill="white", anchor="mm")
            if roma: d.text((x + w / 2, y + tall - size * .4), roma, font=small, fill="white", anchor="mm")
        x += w + 12

def subtitle(im, text):
    d, f, rows = ImageDraw.Draw(im), font(32), [""]
    for word in text.split():
        t = (rows[-1] + " " + word).strip()
        if f.getlength(t) > W - 80: rows.append(word)
        else: rows[-1] = t
    for i, r in enumerate(rows):
        d.text((W / 2, 1030 + i * 44), r, font=f, fill="white", anchor="mm", stroke_width=3, stroke_fill="#1e1b4b")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("script"); ap.add_argument("-o", "--out", default="output"); ap.add_argument("--cover-only", action="store_true")
    a = ap.parse_args()
    meta, lines = parse(a.script); who, day = meta["presenter"], int(meta["day"])
    lang = meta.get("language", "fr")
    if who not in HOSTS.get(lang, ()): raise SystemExit(f"presenter for {lang} must be one of {HOSTS.get(lang)}")
    load_rig(lang)
    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.script))[0]; out = os.path.join(a.out, stem + ".mp4")
    make_cover(meta, lines, who, os.path.join(a.out, stem + ".jpg"))
    if a.cover_only: return
    with tempfile.TemporaryDirectory() as tmp:
        audio = voice(lines, who, tmp); wav = os.path.join(tmp, "a.raw"); audio.tofile(wav)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                               "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", wav, "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-pix_fmt", "yuv420p",
                               "-c:a", "aac", "-shortest", out], stdin=subprocess.PIPE)
        for i in range(int(len(audio) / 24000 * FPS)):
            t = i / FPS
            ln = next((l for l in lines if t < l["end"]), lines[-1])
            chunk = audio[int(t * 24000):int((t + 1 / FPS) * 24000)].astype(float)
            level = np.sqrt((chunk ** 2).mean()) if len(chunk) else 0
            mouth = 2 if level > 2500 else 1 if level > 600 else 0
            sc = ln["scene"]
            im = background(sc, day).copy()
            if sc != "park": fairy_lights(im, t)
            n = len(ln["beats"]); span = (ln["end"] - ln["start"]) / n
            j = min(n - 1, int(max(0, t - ln["start"]) / span))
            act(im, who, ln["beats"][j], max(0, t - ln["start"] - j * span), t, mouth, sc)
            if sc == "follow": follow_card(im, t, t - ln["start"])
            else: chips(im, ln["chips"], t - ln["start"])
            subtitle(im, ln["sub"])
            ff.stdin.write(im.convert("RGB").tobytes())
        ff.stdin.close()
        if ff.wait(): raise SystemExit("ffmpeg failed")
    write_text(meta, lines, a.out, stem)
    print(out)

def make_cover(meta, lines, who, path):
    """Designed cover: day badge, big title, the lesson's first words and the presenter."""
    day, name = int(meta["day"]), "FRENCH" if LANG == "fr" else "JAPANESE"
    im = background(lines[0]["scene"], day).copy().convert("RGBA")
    im.alpha_composite(Image.new("RGBA", (W, H), (30, 20, 60, 70)))
    s = sprite(who, 1, False, "joy", "show" if "show" in RS.POSES else None, 1.0, 0, 0, 0)
    s = s.resize((455, 780), Image.LANCZOS)
    im.alpha_composite(s, ((W - 455) // 2, 540))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((180, 185, 540, 250), 32, fill="#ffd65c")
    d.text((360, 217), f"{name}  \u00b7  DAY {day}", font=font(28), fill="#1e1b4b", anchor="mm")
    d.rounded_rectangle((40, 275, 680, 520), 40, fill="#fffaf2")
    rows = [""]
    for word in meta["title"].split():
        t = (rows[-1] + " " + word).strip()
        if rows[-1] and font(76).getlength(t) > 590: rows.append(word)
        else: rows[-1] = t
    size = 76
    while size > 34 and (max(font(size).getlength(r) for r in rows) > 590 or len(rows) * size * 1.2 > 215): size -= 4
    for i, r in enumerate(rows):
        d.text((360, 397 + (i - (len(rows) - 1) / 2) * size * 1.2), r, font=font(size), fill="#2c1f66", anchor="mm")
    im.convert("RGB").resize((1080, 1920), Image.LANCZOS).save(path, quality=92)

def write_text(meta, lines, out, stem):
    """Title/description for YouTube and caption for Instagram."""
    lang = meta.get("language", "fr"); name = "French" if lang == "fr" else "Japanese"
    title = f'{meta["title"]} in {name} | Day {meta["day"]} #Shorts'
    body = (f'{BRAND[lang]} - day {meta["day"]}: {meta["title"].lower()}, explained in English for beginners.\n'
            f'Write your sentence in the comments, and follow {BRAND[lang]} for the next one!\n\n'
            f'#Learn{name} #{name}ForBeginners #{name}')
    for ext, text in (("description.txt", title + "\n" + body), ("caption.txt", title.replace(" #Shorts", "") + "\n\n" + body)):
        with open(os.path.join(out, f"{stem}.{ext}"), "w", encoding="utf-8") as f: f.write(text + "\n")

if __name__ == "__main__": main()
