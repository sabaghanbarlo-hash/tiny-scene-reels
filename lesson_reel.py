#!/usr/bin/env python3
"""Daily lesson Reels: English explanations, target-language examples, one presenter per video.
    python lesson_reel.py scenes/day/fr/day-01-morning.txt -o output
"""
import argparse, asyncio, math, os, subprocess, sys, tempfile, functools
import numpy as np, edge_tts
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "fr"), os.path.join(ROOT, "fr", "story")]
import rigsvg as RS

W, H, FPS, FLOOR = 720, 1280, 24, 940
VOICES = {"en": "en-US-AvaNeural", "Marinette": "fr-FR-DeniseNeural", "Adrien": "fr-FR-HenriNeural"}
THEMES = {"bed": ("#fbc02d", "#e65100"), "calendar": ("#3fd19a", "#0b8a78"), "mirror": ("#a18cff", "#4a34b0"),
          "wake": ("#ffc93c", "#d35400"), "stand": ("#ff9e7a", "#b0274f"), "shower": ("#4fd0f0", "#0d66b0"),
          "dress": ("#ffb28a", "#c0345c")}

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

def voice(lines, who, tmp):
    audio, t, n = [np.zeros(4800, np.int16)], 0.2, 0
    for ln in lines:
        ln["start"] = t
        for lang, text in ln["say"]:
            p = os.path.join(tmp, f"{n}.mp3"); n += 1
            fr = lang == "fr"
            asyncio.run(edge_tts.Communicate(text, VOICES[who if fr else "en"], rate="-15%" if fr else "+0%").save(p))
            a = pcm(p); gap = np.zeros(int(24000 * .2), np.int16)
            audio += [a, gap]; t += (len(a) + len(gap)) / 24000
        audio.append(np.zeros(7200, np.int16)); t += .3
        ln["end"] = t
    return np.concatenate(audio)

@functools.lru_cache(maxsize=None)
def background(scene, day):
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

@functools.lru_cache(maxsize=900)
def sprite(who, mouth, blink, expr, pose, pk, arm, walk, tick):
    cfg = dict(fr=True, hair=(50, 68, 122), skin=(253, 227, 203), top=(88, 130, 182), accent=(228, 140, 152),
               long_hair=False, trouser=(236, 228, 212), shoe=(214, 64, 70))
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

def chips(im, items, age):
    d = ImageDraw.Draw(im); size = 52
    while size > 24:
        f = font(size); ws = [f.getlength(c.lstrip("*")) + 36 for c in items]
        if sum(ws) + 12 * (len(ws) - 1) <= W - 40: break
        size -= 2
    x = (W - sum(ws) - 12 * (len(ws) - 1)) / 2
    for i, (c, w) in enumerate(zip(items, ws)):
        k = min(1, max(0, (age - i * .12) / .2))
        if k > 0:
            y = 230 + (1 - k) * 40
            col = "#f02f6b" if c.startswith("*") else ("#2563eb" if i == 0 else "#6d28d9")
            d.rounded_rectangle((x, y, x + w, y + size + 34), 20, fill=col, outline="white", width=4)
            d.text((x + w / 2, y + (size + 34) / 2), c.lstrip("*"), font=f, fill="white", anchor="mm")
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
    ap = argparse.ArgumentParser(); ap.add_argument("script"); ap.add_argument("-o", "--out", default="output")
    a = ap.parse_args()
    meta, lines = parse(a.script); who, day = meta["presenter"], int(meta["day"])
    if who not in ("Marinette", "Adrien"): raise SystemExit("presenter must be Marinette or Adrien")
    os.makedirs(a.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.script))[0]; out = os.path.join(a.out, stem + ".mp4")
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
            n = len(ln["beats"]); span = (ln["end"] - ln["start"]) / n
            j = min(n - 1, int(max(0, t - ln["start"]) / span))
            act(im, who, ln["beats"][j], max(0, t - ln["start"] - j * span), t, mouth, sc)
            chips(im, ln["chips"], t - ln["start"]); subtitle(im, ln["sub"])
            ff.stdin.write(im.convert("RGB").tobytes())
        ff.stdin.close()
        if ff.wait(): raise SystemExit("ffmpeg failed")
    print(out)

if __name__ == "__main__": main()
