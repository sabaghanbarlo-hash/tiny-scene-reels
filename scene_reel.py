#!/usr/bin/env python3
"""Scene Reels: vertical 9:16 animated scene videos for Instagram Reels and YouTube Shorts.

Uses the existing Tiny French (Adrien & Marinette) and Tiny Japanese (Mika & Alex) story engines
(copied into fr/ and jp/, the original repos are untouched): a directed script is played as a full
animated scene (walking, props, eating, gestures, weather), shown as a wide strip in a vertical frame
with big caption cards under it, then a short recap and a call to action.

    python scene_reel.py fr scenes/fr/01-ice-cream.txt -o output
    python scene_reel.py jp scenes/jp/01-convenience-store.txt --dummy-audio --preview previews
"""
import argparse, importlib.util, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.abspath(__file__))
VW, VH = 1080, 1920
STRIP_X, STRIP_Y, STRIP_W = 0, 470, 1080   # the scene fills the full width of the screen
CROP_TOP, CROP_BOTTOM = 166, 1080          # below the engine's own title bar, down to the bottom of the scene
CARD_Y = 1120
TALL_Y, TALL_CARD_Y = 600, 1320            # layout "tall": scene in the middle, soft full-screen extension above and below
THEMES = {   # card colors: Tiny French is blue, Tiny Japanese is pink
    "fr": dict(main=(66, 133, 230), dark=(36, 88, 170), tint=(238, 245, 255), bg_top=(243, 248, 255), bg_bot=(220, 235, 252)),
    "jp": dict(main=(236, 98, 150), dark=(188, 58, 108), tint=(255, 240, 246), bg_top=(255, 245, 249), bg_bot=(252, 227, 238)),
}
BRANDS = {
    "fr": dict(name="Tiny French", cta="Follow Tiny French for a new tiny story every day!"),
    "jp": dict(name="Tiny Japanese", cta="Follow Tiny Japanese for a new tiny story every day!"),
}


def load_engine(key):
    d = os.path.join(ROOT, key)
    for p in (os.path.join(d, "story"), d):          # the engine root must come first (shared modules)
        sys.path.insert(0, p)
    os.chdir(d)
    spec = importlib.util.spec_from_file_location("storylesson", os.path.join(d, "story", "lesson.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["storylesson"] = mod
    spec.loader.exec_module(mod)
    return mod


def tighten(L):
    """Layout 'tall': the two hosts stand closer to the middle so the crop can be tighter (bigger characters)."""
    hosts = sorted([c for c in L.CHARS.values() if not c.get("extra")], key=lambda c: c["x"])
    if len(hosts) == 2:
        hosts[0]["x"] = 510 - L.SPRITE_W // 2
        hosts[1]["x"] = 1410 - L.SPRITE_W // 2


def reel_build(L, path, rate, dummy, tmp, cta_say):
    """Timeline: story (directed, acted) -> recap of the key phrases -> call to action. No long intro."""
    A = L.A
    text = open(path, encoding="utf-8").read()       # the same script files as the existing Story Reels: ignore their routing headers
    clean = os.path.join(tmp, "script.txt")
    with open(clean, "w", encoding="utf-8") as fh:
        fh.write("\n".join(l for l in text.splitlines() if not re.match(r"^(format|episode|cover)\s*:", l, re.I)) + "\n")
    meta, story, vocab, _g, _q = L.parse_script(clean)
    ending = meta.get("ending") or []
    tr = L.Track(tmp, rate, dummy)
    segs = []
    stage = A.Stage()
    stage.prescan(story + ending)
    stage.setup(meta, story + ending)

    def mark(kind, start, **kw):
        segs.append(dict(kind=kind, start=start, **kw))

    tr.gap(0.5)
    prev = story[0]["scene"]
    for ln in story + ending:
        prev = A.story_line(tr, stage, mark, ln, prev)
    tr.gap(0.5)
    host = [n for n, c in L.CHARS.items() if not c.get("extra")][0]
    items = vocab[:4]
    if items:
        times = []
        mark("recap", tr.t, items=items, times=times)
        for v in items:
            times.append(tr.t)
            tr.say(v["jp"], host, "-20%")
            tr.gap(0.7)
        tr.gap(0.4)
    mark("cta", tr.t, scene=story[-1]["scene"])
    tr.say(cta_say, "Narrator")
    total = tr.t + 1.2
    audio = tr.audio(total)
    n = int(total * L.FPS)
    mouth = L.mouth_levels(audio, n)
    spk = [None] * n
    for who, a, b in tr.talk:
        for i in range(max(0, int(a * L.FPS) - 1), min(n, int(b * L.FPS) + 2)):
            spk[i] = who
    return dict(meta=meta, story=story, vocab=vocab, grammar=[], quiz=[], segs=segs, chapters=[],
                audio=audio, n=n, total=total, mouth=mouth, spk=spk, stage=stage)


def youtube_files(L, B, engine, out_dir, stem, frame):
    """Title/description in the format upload.py of the YouTube repos reads (first line = title), plus a thumbnail."""
    lang, tags = ("French", "#Shorts #learnfrench #french #frenchlessons #DELF") if engine == "fr" else \
                 ("Japanese", "#Shorts #learnjapanese #japanese #nihongo #JLPT")
    title = B["meta"]["title"]
    hosts = " and ".join(n for n, c in L.CHARS.items() if not c.get("extra"))
    lines = [f"{title} | Learn {lang} in 1 minute #Shorts", "",
             f"{title} \U0001F338 A tiny animated scene with {hosts}: learn {lang} the way people really say it.", ""]
    for v in B["vocab"][:4]:
        r = v.get("romaji")
        lines.append(f"{v['jp']} ({r}) - {v['en']}" if r else f"{v['jp']} - {v['en']}")
    lines += ["", tags]
    with open(os.path.join(out_dir, stem + ".description.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    frame.save(os.path.join(out_dir, stem + ".thumbnail.png"), optimize=True)


class ReelRenderer:
    def __init__(self, L, B, brand, cta_text, theme, tall=False):
        self.L, self.B, self.brand, self.cta, self.th, self.tall = L, B, brand, cta_text, theme, tall
        hosts = [c for c in L.CHARS.values() if not c.get("extra")]
        centers = [c["x"] + L.SPRITE_W // 2 for c in hosts]
        pad = int(L.SPRITE_W * 0.42)                      # half a character plus some air
        x0 = max(0, min(centers) - pad)
        x1 = min(1920, max(centers) + pad)
        self.crop = (x0, CROP_TOP, x1, CROP_BOTTOM)
        L.COZY_VIEW = self.crop                           # cozy lights stay inside the visible window (see cozy.py)
        L.story_card = lambda ln: Image.new("RGBA", (2, 2), (0, 0, 0, 0))   # captions are drawn by this wrapper, bigger
        self.R = L.Renderer(B)
        self.cache = {}
        self.bg = self._background(B["meta"]["title"])
        self.overlay = self._overlay(B["meta"]["title"]) if tall else None

    def _background(self, title):
        L = self.L
        top, bot = self.th["bg_top"], self.th["bg_bot"]
        bg = Image.new("RGB", (VW, VH))
        d = ImageDraw.Draw(bg)
        for y in range(VH):
            t = y / (VH - 1)
            d.line([(0, y), (VW, y)], fill=tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3)))
        bg = bg.convert("RGBA")
        p = L.pill(self.brand, self.th["main"], size=40)
        bg.paste(p, ((VW - p.width) // 2, 120), p)
        d = ImageDraw.Draw(bg)
        for size in (78, 68, 58, 50):                     # the hook title always fits in two lines
            f = L.font(size, True)
            lines = L.wrap(title, f, 960)
            if len(lines) <= 2:
                break
        y = 215
        for ln in lines[:2]:
            d.text((VW / 2, y), ln, font=f, fill=L.INK, anchor="ma")
            y += int(size * 1.28)
        d.text((VW / 2, 1800), self.brand + "  \u00b7  a new tiny story every day", font=L.font(36, False), fill=self.th["dark"], anchor="ma")
        return bg

    def _strip(self, land, edges=True):
        c = self.crop
        h = round((c[3] - c[1]) * STRIP_W / (c[2] - c[0]))
        s = land.convert("RGB").crop(c).resize((STRIP_W, h), Image.LANCZOS)
        if edges:
            d = ImageDraw.Draw(s)
            d.rectangle((0, 0, s.width, 5), fill=self.th["main"])         # thin colored edges top and bottom
            d.rectangle((0, s.height - 6, s.width, s.height), fill=self.th["main"])
        return s.convert("RGBA")

    def _overlay(self, title):
        """Tall layout: brand pill and hook title on soft plates, drawn over the extended scene."""
        L = self.L
        ov = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        p = L.pill(self.brand, self.th["main"], size=40)
        ov.paste(p, ((VW - p.width) // 2, 120), p)
        for size in (78, 68, 58, 50):
            f = L.font(size, True)
            lines = L.wrap(title, f, 900)
            if len(lines) <= 2:
                break
        lines = lines[:2]
        lh = int(size * 1.28)
        tw = max(int(f.getlength(ln)) for ln in lines)
        plate = (VW // 2 - tw // 2 - 50, 215 - 26, VW // 2 + tw // 2 + 50, 215 + lh * len(lines) + 14)
        d = ImageDraw.Draw(ov)
        d.rounded_rectangle(plate, radius=48, fill=self.th["tint"] + (235,), outline=self.th["main"], width=6)
        y = 215
        for ln in lines:
            d.text((VW / 2, y), ln, font=f, fill=L.INK, anchor="ma")
            y += lh
        return ov

    def _tall_canvas(self, strip):
        """Full-screen 9:16 frame: the scene in the middle; above and below it the scene's own edge color, flat and clean."""
        s = strip.convert("RGB")
        h = s.height

        def edge(y0, y1):
            return s.crop((0, y0, s.width, y1)).resize((1, 1), Image.BOX).getpixel((0, 0))

        cv = Image.new("RGB", (VW, VH), edge(h - 12, h))
        ImageDraw.Draw(cv).rectangle((0, 0, VW, TALL_Y + 1), fill=edge(0, 12))
        mask = self.cache.get(("mask", h))
        if mask is None:                                   # short soft fade so the seam cannot be seen
            mask = Image.new("L", (VW, h), 255)
            md = ImageDraw.Draw(mask)
            for k in range(70):
                a = int(255 * (k + 1) / 70)
                md.line([(0, k), (VW, k)], fill=a)
                md.line([(0, h - 1 - k), (VW, h - 1 - k)], fill=a)
            self.cache[("mask", h)] = mask
        cv.paste(s, (0, TALL_Y), mask)
        return cv.convert("RGBA")

    def _card(self, tag, blocks, cw=960, min_h=0, vpad=110):
        """Same card as the engine's, in this brand's color (blue for French, pink for Japanese)."""
        L, th = self.L, self.th
        pad = 52
        rows = []
        for text, size, bold, color, gap in blocks:
            f = L.font(size, bold)
            ls = L.wrap(text, f, cw - 2 * pad)
            for k, ln in enumerate(ls):
                rows.append((ln, f, color, int(size * 1.3) + (gap if k == len(ls) - 1 else 0)))
        body = sum(r[3] for r in rows)
        h = max(min_h, body + vpad)
        size = (cw + 80, h + 80)
        m = Image.new("L", size, 0)
        ImageDraw.Draw(m).rounded_rectangle((40, 52, 40 + cw, 52 + h), radius=56, fill=90)
        sh = Image.new("RGBA", size, (60, 70, 110, 0))
        sh.putalpha(m.filter(ImageFilter.GaussianBlur(16)))
        img = Image.alpha_composite(Image.new("RGBA", size, (0, 0, 0, 0)), sh)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((40, 40, 40 + cw, 40 + h), radius=56, fill=th["tint"] + (250,), outline=th["main"], width=7)
        y = 40 + 58 + (h - 58 - 30 - body) / 2
        for text, f, color, adv in rows:
            d.text((40 + cw / 2, y), text, font=f, fill=color, anchor="ma")
            y += adv
        p = L.pill(tag, th["main"])
        img.paste(p, (84, 40 - p.height // 2), p)
        return img

    @staticmethod
    def _paste(fr, img, x, y, f=1.0):
        if f < 1:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v: int(v * f)))
        fr.paste(img, (x, y), img)

    def _line_card(self, ln):
        L = self.L
        blocks = [(ln["jp"], 70, True, L.INK, 10)]
        if ln.get("romaji"):
            blocks.append((ln["romaji"], 40, False, self.th["dark"], 8))
        if ln.get("en"):
            blocks.append((ln["en"], 50, False, L.SOFT, 0))
        return self._card(ln.get("tag", ln["speaker"]), blocks, cw=960, min_h=400, vpad=96)

    def _recap(self, fr, seg, tt):
        L = self.L
        shown = max(1, sum(1 for t in seg["times"] if tt >= t - 0.05))
        key = ("recap", id(seg), shown)
        if key not in self.cache:
            b = []
            for v in seg["items"][:shown]:
                b.append((v["jp"], 58, True, L.INK, 4))
                if v.get("romaji"):
                    b.append((v["romaji"], 34, False, self.th["dark"], 4))
                b.append((v["en"], 40, False, L.SOFT, 22))
            self.cache[key] = self._card("Remember", b, cw=960, min_h=700, vpad=110)
        c = self.cache[key]
        self._paste(fr, c, (VW - c.width) // 2, 560, min(1, (tt - seg["start"]) / 0.3))

    def _cta(self, fr, seg, tt, who, mouth, i):
        L = self.L
        if "cta" not in self.cache:
            self.cache["cta"] = self._card("Follow us", [(self.cta, 64, True, L.INK, 24),
                                       (self.brand + "  \u00b7  Small steps. Big dreams.", 38, False, self.th["dark"], 0)], cw=960, min_h=520)
        c = self.cache["cta"]
        self._paste(fr, c, (VW - c.width) // 2, 500, min(1, (tt - seg["start"]) / 0.3))
        try:
            names = [n for n, ch in L.CHARS.items() if not ch.get("extra")][:2]
            for k, nm in enumerate(names):
                s = L.sprite(nm, int(mouth) if who == nm else 0, ((i + 40 * k) % 72) < 3, 0.62, True)
                x = VW // 2 - s.width - 20 if k == 0 else VW // 2 + 20
                fr.paste(s, (x, 1190), s)
        except Exception as e:                 # never break a render because of the decoration
            print("cta characters skipped:", e, file=sys.stderr)

    def frame(self, i):
        L, B, R = self.L, self.B, self.R
        tt = i / L.FPS
        seg = R.seg_at(tt)
        k = min(i, B["n"] - 1)
        who, mouth = B["spk"][k], B["mouth"][k]
        fr = self.bg.copy()
        kind = seg["kind"]
        if kind == "recap":
            self._recap(fr, seg, tt)
        elif kind == "cta":
            self._cta(fr, seg, tt, who, mouth, i)
        else:
            land = R.stage(seg, i, tt, who, mouth)
            if self.tall:
                fr = self._tall_canvas(self._strip(land, edges=False))
                fr.alpha_composite(self.overlay)
            else:
                strip = self._strip(land)
                fr.paste(strip, (STRIP_X, STRIP_Y), strip)
            if kind == "story":
                ln = seg["line"]
                key = ("line", id(ln))
                if key not in self.cache:
                    self.cache[key] = self._line_card(ln)
                c = self.cache[key]
                self._paste(fr, c, (VW - c.width) // 2, TALL_CARD_Y if self.tall else CARD_Y, min(1, (tt - seg["start"]) / 0.2))
        return fr.convert("RGB")


def main():
    ap = argparse.ArgumentParser(description="Tiny scene reels: vertical animated scene videos")
    ap.add_argument("engine", choices=["fr", "jp"])
    ap.add_argument("script")
    ap.add_argument("-o", "--out", default="output")
    ap.add_argument("--rate", default="-12%", help="speech speed of the characters, e.g. -12%% (slower)")
    ap.add_argument("--dummy-audio", action="store_true", help="skip the voices (for quick checks)")
    ap.add_argument("--preview", metavar="DIR", help="save a few PNG frames and exit (no video)")
    ap.add_argument("--check", action="store_true", help="only check that the script plays (silent, one frame); exit 1 with an error if not")
    ap.add_argument("--youtube", action="store_true", help="also write <name>.description.txt and <name>.thumbnail.png for upload.py")
    ap.add_argument("--cta", help="call-to-action text on the last screen (also spoken)")
    ap.add_argument("--brand", help="brand name shown at the top")
    ap.add_argument("--layout", choices=["wide", "tall"], default="tall",
                    help="wide = scene strip with cream space (version 1); tall = full-screen look, bigger characters (version 2)")
    a = ap.parse_args()
    script, out_dir = os.path.abspath(a.script), os.path.abspath(a.out)
    prev_dir = os.path.abspath(a.preview) if a.preview else None
    brand = a.brand or BRANDS[a.engine]["name"]
    cta = a.cta or BRANDS[a.engine]["cta"]
    L = load_engine(a.engine)
    if a.layout == "tall":
        tighten(L)
    stem = os.path.splitext(os.path.basename(script))[0]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            B = reel_build(L, script, a.rate, a.dummy_audio or a.check, tmp, cta)
            R = ReelRenderer(L, B, brand, cta, THEMES[a.engine], tall=(a.layout == "tall"))
            if a.check:
                first = next((x["start"] for x in B["segs"] if x["kind"] == "story"), 0.5)
                R.frame(min(int((first + 0.9) * L.FPS), B["n"] - 1))
                print(f"Script OK: {B['meta']['title']} ({B['total']:.0f} s, {len(B['segs'])} beats)")
                return
        except Exception as e:
            msg = f"{os.path.basename(script)}: {type(e).__name__}: {e}".replace("%", "%25").replace("\r", "").replace("\n", "%0A")
            print("::error title=Scene script problem::" + msg)
            sys.exit(1)
        print(f"Timeline ready: {B['total']:.1f} s, {B['n']} frames, {len(B['segs'])} beats")
        if prev_dir:
            os.makedirs(prev_dir, exist_ok=True)
            picks, nstory = [], 0
            for seg in B["segs"]:
                if seg["kind"] == "story":
                    nstory += 1
                    if nstory % 3 == 1:
                        picks.append((f"story{nstory:02d}", seg["start"] + 0.9))
                elif seg["kind"] == "act" and not any(p[0].startswith("act") for p in picks):
                    picks.append(("act", seg["start"] + 0.6))
                elif seg["kind"] == "recap":
                    picks.append(("recap", seg["times"][-1] + 0.5))
                elif seg["kind"] == "cta":
                    picks.append(("cta", seg["start"] + 1.0))
            for name, t in picks:
                R.frame(min(int(t * L.FPS), B["n"] - 1)).save(os.path.join(prev_dir, f"{stem}-{name}.png"))
            print(f"Wrote {len(picks)} preview frames to {prev_dir}")
            return
        os.makedirs(out_dir, exist_ok=True)
        wav = os.path.join(tmp, "final.wav")
        L.write_wav(wav, B["audio"])
        mp4 = os.path.join(out_dir, stem + ".mp4")
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW}x{VH}",
                              "-r", str(L.FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                              "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", mp4],
                             stdin=subprocess.PIPE)
        for i in range(B["n"]):
            p.stdin.write(R.frame(i).tobytes())
        p.stdin.close()
        p.wait()
        cover = R.frame(min(int(1.5 * L.FPS), B["n"] - 1))
        cover.save(os.path.join(out_dir, stem + ".cover.png"))
        cover.save(os.path.join(out_dir, stem + ".jpg"), quality=92)
        if a.youtube:
            youtube_files(L, B, a.engine, out_dir, stem, cover)
        print(f"Wrote {mp4} ({B['total']:.1f} s, {VW}x{VH})")


if __name__ == "__main__":
    main()
