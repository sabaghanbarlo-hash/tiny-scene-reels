#!/usr/bin/env python3
"""Scene Reels: vertical 9:16 animated scene videos for Instagram Reels and YouTube Shorts.

Uses the existing Tiny French (Adrien & Marinette) and Tiny Japanese (Mika & Alex) story engines
(copied into fr/ and jp/, the original repos are untouched): a directed script is played as a full
animated scene (walking, props, eating, gestures, weather), shown as a wide strip in a vertical frame
with big caption cards under it, then a short recap and a call to action.

    python scene_reel.py fr scenes/fr/01-ice-cream.txt -o output
    python scene_reel.py jp scenes/jp/01-convenience-store.txt --dummy-audio --preview previews
"""
import argparse, importlib.util, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
VW, VH = 1080, 1920
STRIP_X, STRIP_Y, STRIP_W = 40, 560, 1000
CROP = (0, 170, 1920, 950)            # the wide scene, without the engine's own title bar and the floor edge
CARD_Y = 1040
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


def reel_build(L, path, rate, dummy, tmp, cta_say):
    """Timeline: story (directed, acted) -> recap of the key phrases -> call to action. No long intro."""
    A = L.A
    meta, story, vocab, _g, _q = L.parse_script(path)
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


class ReelRenderer:
    def __init__(self, L, B, brand, cta_text):
        self.L, self.B, self.brand, self.cta = L, B, brand, cta_text
        L.story_card = lambda ln: Image.new("RGBA", (2, 2), (0, 0, 0, 0))   # captions are drawn by this wrapper, bigger
        self.R = L.Renderer(B)
        self.cache = {}
        self.bg = self._background(B["meta"]["title"])

    def _background(self, title):
        L = self.L
        top, bot = (255, 248, 240), (251, 233, 224)
        bg = Image.new("RGB", (VW, VH))
        d = ImageDraw.Draw(bg)
        for y in range(VH):
            t = y / (VH - 1)
            d.line([(0, y), (VW, y)], fill=tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3)))
        bg = bg.convert("RGBA")
        p = L.pill(self.brand, L.BRAND, size=40)
        bg.paste(p, ((VW - p.width) // 2, 150), p)
        d = ImageDraw.Draw(bg)
        f = L.font(78, True)
        y = 270
        for ln in L.wrap(title, f, 940)[:3]:
            d.text((VW / 2, y), ln, font=f, fill=L.INK, anchor="ma")
            y += 100
        d.text((VW / 2, 1800), self.brand + "  \u00b7  a new tiny story every day", font=L.font(36, False), fill=L.SOFT, anchor="ma")
        return bg

    def _strip(self, land):
        h = round((CROP[3] - CROP[1]) * STRIP_W / (CROP[2] - CROP[0]))
        s = land.convert("RGB").crop(CROP).resize((STRIP_W, h), Image.LANCZOS)
        m = Image.new("L", s.size, 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, s.width - 1, s.height - 1), radius=36, fill=255)
        out = Image.new("RGBA", s.size, (0, 0, 0, 0))
        out.paste(s, (0, 0), m)
        return out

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
            blocks.append((ln["romaji"], 40, False, L.ROMA, 8))
        if ln.get("en"):
            blocks.append((ln["en"], 50, False, L.SOFT, 0))
        return L.card(ln.get("tag", ln["speaker"]), L.CHARS[ln["speaker"]]["accent"], blocks, cw=960, min_h=420, vpad=96)

    def _recap(self, fr, seg, tt):
        L = self.L
        shown = max(1, sum(1 for t in seg["times"] if tt >= t - 0.05))
        key = ("recap", id(seg), shown)
        if key not in self.cache:
            b = []
            for v in seg["items"][:shown]:
                b.append((v["jp"], 58, True, L.INK, 4))
                if v.get("romaji"):
                    b.append((v["romaji"], 34, False, L.ROMA, 4))
                b.append((v["en"], 40, False, L.SOFT, 22))
            self.cache[key] = L.card("Remember", L.BRAND, b, cw=960, min_h=700, vpad=110)
        c = self.cache[key]
        self._paste(fr, c, (VW - c.width) // 2, 600, min(1, (tt - seg["start"]) / 0.3))

    def _cta(self, fr, seg, tt, who, mouth, i):
        L = self.L
        if "cta" not in self.cache:
            self.cache["cta"] = L.card("Follow us", L.BRAND, [(self.cta, 64, True, L.INK, 24),
                                       (self.brand + "  \u00b7  Small steps. Big dreams.", 38, False, L.SOFT, 0)], cw=960, min_h=520)
        c = self.cache["cta"]
        self._paste(fr, c, (VW - c.width) // 2, 560, min(1, (tt - seg["start"]) / 0.3))
        try:
            names = [n for n, ch in L.CHARS.items() if not ch.get("extra")][:2]
            for k, nm in enumerate(names):
                s = L.sprite(nm, int(mouth) if who == nm else 0, ((i + 40 * k) % 72) < 3, 0.62, True)
                x = VW // 2 - s.width - 20 if k == 0 else VW // 2 + 20
                fr.paste(s, (x, 1210), s)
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
            strip = self._strip(land)
            fr.paste(strip, (STRIP_X, STRIP_Y), strip)
            if kind == "story":
                ln = seg["line"]
                key = ("line", id(ln))
                if key not in self.cache:
                    self.cache[key] = self._line_card(ln)
                c = self.cache[key]
                self._paste(fr, c, (VW - c.width) // 2, CARD_Y, min(1, (tt - seg["start"]) / 0.2))
        return fr.convert("RGB")


def main():
    ap = argparse.ArgumentParser(description="Tiny scene reels: vertical animated scene videos")
    ap.add_argument("engine", choices=["fr", "jp"])
    ap.add_argument("script")
    ap.add_argument("-o", "--out", default="output")
    ap.add_argument("--rate", default="-12%", help="speech speed of the characters, e.g. -12%% (slower)")
    ap.add_argument("--dummy-audio", action="store_true", help="skip the voices (for quick checks)")
    ap.add_argument("--preview", metavar="DIR", help="save a few PNG frames and exit (no video)")
    ap.add_argument("--cta", help="call-to-action text on the last screen (also spoken)")
    ap.add_argument("--brand", help="brand name shown at the top")
    a = ap.parse_args()
    script, out_dir = os.path.abspath(a.script), os.path.abspath(a.out)
    prev_dir = os.path.abspath(a.preview) if a.preview else None
    brand = a.brand or BRANDS[a.engine]["name"]
    cta = a.cta or BRANDS[a.engine]["cta"]
    L = load_engine(a.engine)
    stem = os.path.splitext(os.path.basename(script))[0]
    with tempfile.TemporaryDirectory() as tmp:
        B = reel_build(L, script, a.rate, a.dummy_audio, tmp, cta)
        R = ReelRenderer(L, B, brand, cta)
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
        R.frame(min(int(1.5 * L.FPS), B["n"] - 1)).save(os.path.join(out_dir, stem + ".cover.png"))
        print(f"Wrote {mp4} ({B['total']:.1f} s, {VW}x{VH})")


if __name__ == "__main__":
    main()
