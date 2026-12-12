#!/usr/bin/env python3
"""Card Posts: Instagram carousel images (1080x1350 JPEG, 4:5) for Tiny Japanese / Tiny French / ...

A carousel is: a cover, 2 words per slide (the word, its reading, a picture and one of the channel's own
characters reacting), and a "save this" slide. The look is anime-inspired (screentone dots, speed lines, "ping"
marks, genre themes like adventure / sports / school / ninja) but the characters are always the channel's OWN cast.

    python cards/card_post.py jp cards/posts/jp/adventure-words.txt -o post-out
    python cards/card_post.py jp cards/posts/jp/adventure-words.txt --check
    python cards/card_post.py jp cards/posts/jp/adventure-words.txt --mock --preview previews

Script (key: value lines):
    title: Japanese words from adventure anime
    format: post
    cast: ninja               # optional costume on the two hosts: ninja | pirate
    theme: adventure          # adventure sports school ninja cooking magic detective mecha | bakery fairytale seaside daily
    kicker: Japanese words from
    heading: Adventure anime
    word: 旅 | たび | tabi | journey | 🧭        (text | reading | romaji | meaning | picture)
"""
import argparse, math, os, re, sys
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *          # noqa: E402,F401,F403

PW, PH = 1080, 1350

MOTIFS = {      # theme name -> (motif, accent colour override or None, decoration emoji for the cover)
    "adventure": ("burst", None, "🧭🗺️⛰️"),
    "sports": ("burst", (240, 150, 60), "⚽🏆🔥"),
    "school": ("grid", None, "📚✏️🌸"),
    "ninja": ("stars", (96, 110, 170), "🥷⭐🌙"),
    "cooking": ("dots", (236, 130, 80), "🍳🍙🍜"),
    "magic": ("stars", (160, 110, 210), "✨🔮🌟"),
    "detective": ("grid", (96, 110, 150), "🔍🕵️🗝️"),
    "mecha": ("burst", (90, 140, 200), "🤖🚀⚡"),
    "bakery": ("dots", (226, 150, 90), "🥐🥖🧁"),
    "fairytale": ("stars", (170, 120, 200), "🏰👑🐉"),
    "seaside": ("waves", (70, 160, 200), "🌊🐚⛵"),
    "daily": ("dots", None, "🌸☕📚"),
}


def motif_layer(kind, color, w, h):
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = color + (34,)
    if kind == "burst":                                  # manga speed rays from the middle
        cx, cy = w / 2, h * 0.42
        for k in range(36):
            a0 = math.radians(k * 10)
            a1 = a0 + math.radians(4)
            d.polygon([(cx, cy), (cx + math.cos(a0) * 1500, cy + math.sin(a0) * 1500), (cx + math.cos(a1) * 1500, cy + math.sin(a1) * 1500)], fill=c)
    elif kind == "grid":                                 # notebook paper
        for y in range(90, h, 60):
            d.line([(0, y), (w, y)], fill=color + (40,), width=3)
        d.line([(110, 0), (110, h)], fill=(226, 84, 90, 70), width=4)
    elif kind == "stars":
        rng = random.Random(11)
        for _ in range(46):
            x, y, r = rng.randint(20, w - 20), rng.randint(20, h - 20), rng.choice((7, 10, 14))
            d.polygon([(x, y - r * 2), (x + r * .6, y - r * .6), (x + r * 2, y), (x + r * .6, y + r * .6), (x, y + r * 2), (x - r * .6, y + r * .6), (x - r * 2, y), (x - r * .6, y - r * .6)], fill=color + (60,))
    elif kind == "waves":                                # seigaiha rings
        for row in range(0, h // 70 + 2):
            for col in range(-1, w // 120 + 2):
                cx, cy = col * 120 + (60 if row % 2 else 0), row * 70
                for r in (56, 40, 24):
                    d.arc((cx - r, cy - r, cx + r, cy + r), 180, 360, fill=color + (60,), width=4)
    return lay


def dress(im, cast):
    """Genre costume drawn on top of a host sprite (a plain cloth headband / a bandana): original, no real character's look."""
    if not cast:
        return im
    im = im.copy()
    d = ImageDraw.Draw(im)
    k = im.width / 560.0
    if cast == "ninja":
        d.rounded_rectangle((118 * k, 200 * k, 442 * k, 246 * k), radius=int(16 * k), fill=(48, 66, 128))
        d.line([(130 * k, 223 * k), (430 * k, 223 * k)], fill=(120, 140, 200), width=max(1, int(3 * k)))
        d.polygon([(440 * k, 212 * k), (505 * k, 190 * k), (490 * k, 232 * k)], fill=(48, 66, 128))
        d.polygon([(440 * k, 226 * k), (500 * k, 262 * k), (470 * k, 240 * k)], fill=(38, 54, 108))
    elif cast == "pirate":
        d.rounded_rectangle((118 * k, 168 * k, 442 * k, 232 * k), radius=int(22 * k), fill=(204, 52, 62))
        for x in (170, 235, 300, 365):
            d.ellipse(((x - 7) * k, 192 * k, (x + 7) * k, 206 * k), fill=(255, 255, 255))
        d.ellipse((412 * k, 190 * k, 468 * k, 246 * k), fill=(204, 52, 62))
        d.polygon([(450 * k, 236 * k), (484 * k, 292 * k), (440 * k, 262 * k)], fill=(170, 40, 50))
    return im


class Post:
    def __init__(self, L, key, pairs, brand):
        self.L, self.key, self.brand = L, key, brand
        self.th = dict(THEMES.get(key, THEMES["jp"]))
        self.jp = key == "jp"
        self.hosts = hosts_of(L)
        theme = (first(pairs, "theme") or "daily").lower()
        if theme not in MOTIFS:
            raise ScriptError(f"theme '{theme}' is not one of: {', '.join(MOTIFS)}")
        self.motif, accent, self.deco = MOTIFS[theme]
        self.theme = theme
        if accent:
            self.th["main"] = accent
            self.th["dark"] = tuple(int(x * 0.72) for x in accent)
        self.cast = (first(pairs, "cast") or "").lower()
        if self.cast not in ("", "ninja", "pirate"):
            raise ScriptError("cast must be empty, ninja or pirate")
        self.title = first(pairs, "title") or "Words"
        self.kicker = first(pairs, "kicker") or (BRANDS.get(key, BRANDS["jp"])["lang"] + " words from")
        self.heading = first(pairs, "heading") or self.title
        self.words = []
        for v in all_of(pairs, "word"):
            f = fields(v)
            pic = ""
            if len(f) >= 3 and f[-1] and not re.search(r"[A-Za-z0-9぀-ヿ㐀-鿿]", f[-1]):
                pic = f.pop()
            w = word(" | ".join(f), L, self.jp)
            w["emoji"] = pic
            if not w["meaning"]:
                raise ScriptError(f"word needs a meaning: {v!r}")
            self.words.append(w)
        if not 2 <= len(self.words) <= 16:
            raise ScriptError("a post needs 2 to 16 'word:' lines")
        self.caption_override = first(pairs, "caption")
        self._bg = None

    # ---- pieces
    def bg(self):
        if self._bg is None:
            L, th = self.L, self.th
            b = background(L, th, PW, PH, dots=self.motif == "dots")
            if self.motif != "dots":
                b.alpha_composite(motif_layer(self.motif, th["main"], PW, PH))
            self._bg = b
        return self._bg.copy()

    def chrome(self, im, n, total):
        L, th = self.L, self.th
        p = L.pill(self.brand, th["main"], size=34)
        im.alpha_composite(p, ((PW - p.width) // 2, 34))
        if total > 1:
            q = L.pill(f"{n} / {total}", th["dark"], size=26)
            im.alpha_composite(q, ((PW - q.width) // 2, PH - 78))

    def host(self, idx, out, mouth=2):
        nm = self.hosts[idx % len(self.hosts)]
        return dress(self.L.sprite(nm, mouth, False, out, True), self.cast)

    def deco_row(self, im, y, size=84):
        em = [c for c in re.findall(r"[\U0001F300-\U0001FAFF☀-➿][️]?", self.deco)]
        gap = size + 34
        x0 = PW / 2 - gap * (len(em) - 1) / 2
        for k, e in enumerate(em):
            try:
                put(im, emoji_img(e, size), x0 + k * gap, y, 1.0, 1.0)
            except ScriptError:
                pass

    # ---- slides
    def cover(self, total):
        L, th = self.L, self.th
        im = self.bg()
        self.chrome(im, 1, total)
        d = ImageDraw.Draw(im)
        d.text((PW / 2, 190), self.kicker, font=fit(L, self.kicker, 58, True, 940, 30), fill=th["dark"], anchor="mm")
        f = fit(L, self.heading, 150, True, 960, 56)
        lines = L.wrap(self.heading, f, 960)[:2]
        y = 330 if len(lines) == 1 else 290
        for ln in lines:
            d.text((PW / 2, y), ln, font=f, fill=th["main"], anchor="mm", stroke_width=10, stroke_fill=(255, 255, 255))
            y += int(f.size * 1.12)
        self.deco_row(im, 560)
        a, b = self.host(0, 0.72), self.host(1, 0.72)
        xa, xb = PW // 2 - a.width - 10, PW // 2 + 10
        for s, x in ((a, xa), (b, xb)):
            im.alpha_composite(s, (x, PH - 92 - s.height))
        dd = ImageDraw.Draw(im)
        impact(dd, xb + b.width // 2, PH - 92 - b.height + 4, 40, GOLD, n=3, spread=30, length=40, width=10)
        impact(dd, xa + a.width // 2, PH - 92 - a.height + 4, 40, GOLD, n=3, spread=30, length=40, width=10)
        return im.convert("RGB")

    def half(self, im, w, k, y0):
        """One word block (about 590px tall): text on one side, a scene card with picture and character on the other."""
        L, th = self.L, self.th
        left_text = (k % 2 == 0)
        d = ImageDraw.Draw(im)
        tx0, tw = (50, 520) if left_text else (510, 520)
        ax = 790 if left_text else 290
        # the word
        d.text((tx0 + tw / 2, y0 + 70), w["meaning"], font=fit(L, w["meaning"], 80, True, tw, 36), fill=th["dark"], anchor="mm")
        big = fit(L, w["text"], 230 if len(w["text"]) <= 2 else 150, True, tw, 60)
        d.text((tx0 + tw / 2, y0 + 270), w["text"], font=big, fill=L.INK, anchor="mm", stroke_width=8, stroke_fill=(255, 255, 255))
        yy = y0 + 430
        sub = w["reading"] if (w["reading"] and w["reading"] != w["text"]) else ""
        if sub:
            d.text((tx0 + tw / 2, yy), sub, font=fit(L, sub, 70, True, tw, 36), fill=th["main"], anchor="mm")
            yy += 74
        if w["romaji"]:
            d.text((tx0 + tw / 2, yy), "(" + w["romaji"] + ")", font=fit(L, w["romaji"], 54, True, tw, 28), fill=L.SOFT, anchor="mm")
        # the art card
        card = panel(440, 520, (255, 255, 255, 235), th["main"], 6, 60)
        put(im, card, ax, y0 + 290, 1.0, 1.0)
        if w["emoji"]:
            try:
                put(im, emoji_img(w["emoji"], 180), ax, y0 + 110, 1.0, 1.0)
            except ScriptError:
                pass
        s = self.host(k, 0.36)
        im.alpha_composite(s, (int(ax - s.width / 2), int(y0 + 290 + 260 - s.height - 16)))
        dd = ImageDraw.Draw(im)
        impact(dd, ax + (s.width * 0.55), y0 + 290 + 260 - s.height - 12, 30, GOLD, n=3, spread=28, length=30, width=8)

    def word_slide(self, pair, n, total, first_k):
        im = self.bg()
        self.chrome(im, n, total)
        for j, w in enumerate(pair):
            self.half(im, w, first_k + j, 92 + j * 590)
        return im.convert("RGB")

    def last(self, n, total):
        L, th = self.L, self.th
        im = self.bg()
        self.chrome(im, n, total)
        d = ImageDraw.Draw(im)
        pn = panel(900, 560, th["tint"] + (250,), th["main"], 7, 70)
        put(im, pn, PW / 2, 560, 1.0, 1.0)
        d = ImageDraw.Draw(im)
        d.text((PW / 2, 400), "Save this for later", font=fit(L, "Save this for later", 84, True, 820, 40), fill=L.INK, anchor="mm")
        d.text((PW / 2, 500), f"{len(self.words)} words to practice today", font=fit(L, "x", 48, False, 820, 28), fill=th["dark"], anchor="mm")
        d.text((PW / 2, 600), "Say each one out loud", font=L.font(46, False), fill=L.SOFT, anchor="mm")
        d.line([(PW / 2 - 260, 665), (PW / 2 + 260, 665)], fill=th["main"], width=5)
        d.text((PW / 2, 735), self.brand, font=L.font(70, True), fill=th["main"], anchor="mm")
        a, b = self.host(0, 0.62), self.host(1, 0.62)
        im.alpha_composite(a, (PW // 2 - a.width - 10, PH - 92 - a.height))
        im.alpha_composite(b, (PW // 2 + 10, PH - 92 - b.height))
        return im.convert("RGB")

    def slides(self):
        pairs = [self.words[i:i + 2] for i in range(0, len(self.words), 2)]
        total = len(pairs) + 2
        if total > 10:
            raise ScriptError("too many words: a carousel holds 10 slides (cover + 8 word slides + last)")
        out = [self.cover(total)]
        k = 0
        for n, pr in enumerate(pairs, 2):
            out.append(self.word_slide(pr, n, total, k))
            k += len(pr)
        out.append(self.last(total, total))
        return out

    def caption(self):
        if self.caption_override:
            return self.caption_override.replace("\\n", "\n")
        lang = BRANDS.get(self.key, BRANDS["jp"])["lang"]
        tags = {"jp": "#learnjapanese #japaneseforbeginners #nihongo #japanesewords #anime",
                "fr": "#learnfrench #frenchforbeginners #frenchwords #francais #frenchlanguage"}.get(self.key, "#languagelearning")
        lines = [f"{self.heading}: {len(self.words)} {lang} words to learn today", ""]
        for w in self.words:
            r = w["romaji"] or (w["reading"] if w["reading"] != w["text"] else "")
            lines.append(f"{w['text']}" + (f" ({r})" if r else "") + f" = {w['meaning']}")
        lines += ["", "Save this and say them out loud!", "Send it to a friend who is learning " + lang, "", tags]
        return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Tiny card posts: Instagram carousel images")
    ap.add_argument("engine", choices=["jp", "fr", "es"])
    ap.add_argument("script")
    ap.add_argument("-o", "--out", default="post-out")
    ap.add_argument("--check", action="store_true", help="only check that the script renders; exit 1 with an error if not")
    ap.add_argument("--mock", action="store_true", help="use the built-in stand-in engine (layout tests)")
    ap.add_argument("--preview", metavar="DIR", help="write the slides there and exit (same as a normal run, different folder)")
    ap.add_argument("--brand", help="brand name shown at the top")
    a = ap.parse_args()
    script = os.path.abspath(a.script)
    out_dir = os.path.abspath(a.preview or a.out)
    stem = os.path.splitext(os.path.basename(script))[0]
    try:
        L = load_engine(a.engine, a.mock)
        P = Post(L, a.engine, read_pairs(script), a.brand or BRANDS[a.engine]["name"])
        slides = P.slides()
    except ScriptError as e:
        gh_error("Post script problem", f"{os.path.basename(script)}: {e}")
        sys.exit(1)
    except Exception as e:
        gh_error("Post renderer problem", f"{os.path.basename(script)}: {type(e).__name__}: {e}")
        raise
    if a.check:
        print(f"Script OK: {P.title} ({len(slides)} slides)")
        return
    d = os.path.join(out_dir, stem)
    os.makedirs(d, exist_ok=True)
    for i, im in enumerate(slides, 1):
        im.save(os.path.join(d, f"{i:02d}.jpg"), quality=92, optimize=True)
    open(os.path.join(d, "caption.txt"), "w", encoding="utf-8").write(P.caption() + "\n")
    print(f"Wrote {len(slides)} slides to {d}")


if __name__ == "__main__":
    main()
