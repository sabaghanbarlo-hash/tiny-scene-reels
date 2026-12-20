#!/usr/bin/env python3
"""Card Reels: vertical 9:16 learning cards for Instagram Reels and YouTube Shorts (Tiny Japanese, Tiny French, ...).

Five lesson types, one short script file each (see cards/README.md and cards/DIRECTOR_PROMPT.md):

  type: compound   parts that join into a new word  (kanji: 山 + 石 = 岩,  French: gratte + ciel = gratte-ciel)
  type: quiz       "How do you say ...?" with 3 choices, a think pause and the answer
  type: thisis     "What's this?" with a picture (emoji), the question is asked, then the word appears
  type: twist      the logical guess vs the real reading/word, then more words that work the same way
  type: glue       a two-character dialogue: the learner joins two words (Christmas + tree), the teacher says no and gives the real word

The channel's own characters (Mika & Alex / the French cast) stand under the card and talk with their real voices.
Everything is drawn in code (Pillow) and encoded with ffmpeg: no API keys, no paid services.

    python cards/card_reel.py jp cards/samples/jp/kanji-iwa.txt -o output
    python cards/card_reel.py jp cards/samples/jp/kanji-iwa.txt --dummy-audio --preview previews
    python cards/card_reel.py jp cards/samples/jp/kanji-iwa.txt --check
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *          # noqa: E402,F401,F403

HOST_OUT = 0.46               # size of the two characters under the card
HOST_FEET = 1565              # Instagram covers the bottom ~375px of a Reel: the characters stand just above that
STAGE_TOP = 430


# ------------------------------------------------------------------ context
class Ctx:
    def __init__(self, L, key, brand, cta, mock=False):
        self.L, self.key, self.brand, self.cta, self.mock = L, key, brand, cta, mock
        self.th = THEMES.get(key, THEMES["jp"])
        self.jp = key == "jp"
        self.lang = BRANDS.get(key, BRANDS["jp"])["lang"]
        self.hosts = hosts_of(L)
        self._sp = {}
        self.base = None

    def sprite(self, name, mouth, blink):
        k = (name, mouth, blink)
        if k not in self._sp:
            self._sp[k] = self.L.sprite(name, mouth, blink, HOST_OUT, True)
        return self._sp[k]

    def make_base(self, hook):
        L, th = self.L, self.th
        bg = background(L, th)
        p = L.pill(self.brand, th["main"], size=40)
        bg.alpha_composite(p, ((VW - p.width) // 2, 120))
        d = ImageDraw.Draw(bg)
        for size in (80, 70, 60, 52, 46):                  # the hook always fits in two lines
            f = L.font(size, True)
            lines = L.wrap(hook, f, 940)
            if len(lines) <= 2:
                break
        y = 215
        for ln in lines[:2]:
            d.text((VW / 2, y), ln, font=f, fill=L.INK, anchor="ma")
            y += int(size * 1.25)
        d.text((VW / 2, 1800), self.brand + "  ·  a tiny lesson every day", font=L.font(36, False), fill=th["dark"], anchor="ma")
        self.base = bg


def speech(s):
    """On-screen symbols the voice should read as words."""
    return (s.replace("+", " plus ").replace("=", " equals ").replace("→", " ").replace("✓", "").replace("✗", "")
             .replace("  ", " ").strip())


def sfx_at(ev, t, kind):
    ev.append((t, kind))


# ------------------------------------------------------------------ shared timeline pieces
def start(tr, ev, T, hook_say):
    tr.gap(0.4)
    T["hook"] = tr.t
    sfx_at(ev, tr.t, "whoosh")
    tr.say(speech(hook_say), "Narrator")
    tr.gap(0.35)


def finish(ctx, tr, T, ev, cta_text):
    T["cta"] = tr.t
    sfx_at(ev, tr.t, "pop")
    tr.say(cta_text, "Narrator")
    T["end"] = tr.t + 0.6


def cta_card(ctx, t, T):
    if "cta_img" not in ctx.__dict__:
        L, th = ctx.L, ctx.th
        pn = panel(920, 560, th["tint"] + (252,), th["main"], 7, 60)
        d = ImageDraw.Draw(pn)
        c = pn.width // 2
        d.text((c, 150), "Save it", font=L.font(104, True), fill=L.INK, anchor="mm")
        d.text((c, 270), "Practice it tomorrow", font=L.font(54, False), fill=th["dark"], anchor="mm")
        d.line([(c - 260, 345), (c + 260, 345)], fill=th["main"], width=5)
        d.text((c, 430), ctx.brand, font=L.font(64, True), fill=th["main"], anchor="mm")
        d.text((c, 505), "Follow for a tiny lesson every day", font=L.font(36, False), fill=L.SOFT, anchor="mm")
        ctx.cta_img = pn
    return ctx.cta_img


def label(ctx, s, size=34, color=None, fill=None):
    """A little pill label ('The logical guess', 'Question 2/4')."""
    return ctx.L.pill(s, fill or ctx.th["main"], size=size)


def word_tile(ctx, w, tw, th_, accent=None, dim=False, show_meaning=True):
    """Card with a word: big text, then reading/romaji, then meaning."""
    L, th = ctx.L, ctx.th
    key = ("tile", w["text"], w["reading"], w["meaning"], tw, th_, accent, dim, show_meaning)
    if key in ctx.__dict__.setdefault("tc", {}):
        return ctx.tc[key]
    ink = (150, 150, 160) if dim else L.INK
    pn = panel(tw, th_, (255, 255, 255, 250), accent or th["main"], 6, 44)
    d = ImageDraw.Draw(pn)
    cx, cy0 = pn.width // 2, 40
    sub = w["reading"] if (w["reading"] and w["reading"] != w["text"]) else ""
    rom = w["romaji"]
    big = fit(L, w["text"], 150 if len(w["text"]) <= 2 else 104, True, tw - 36, 40)
    has_sub = bool(sub or rom)
    d.text((cx, cy0 + th_ * (0.33 if has_sub else 0.40)), w["text"], font=big, fill=ink, anchor="mm")
    y = cy0 + th_ * 0.64
    if sub:
        d.text((cx, y), sub, font=fit(L, sub, 46, True, tw - 30), fill=(120, 120, 130) if dim else th["dark"], anchor="mm")
        y += 48
    if rom:
        d.text((cx, y), rom, font=fit(L, rom, 38, False, tw - 30), fill=(150, 150, 160) if dim else L.SOFT, anchor="mm")
        y += 44
    if show_meaning and w["meaning"]:
        d.text((cx, cy0 + th_ * 0.90), w["meaning"], font=fit(L, w["meaning"], 40, True, tw - 30), fill=(150, 150, 160) if dim else th["main"], anchor="mm")
    ctx.tc[key] = pn
    return pn


# ------------------------------------------------------------------ type: compound
class Compound:
    key_times = ("think", "res", "tip")

    def __init__(self, ctx, pairs, tr, ev, hook):
        L, jp = ctx.L, ctx.jp
        self.ctx = ctx
        self.parts = [word(v, L, jp) for v in all_of(pairs, "part")]
        if not 2 <= len(self.parts) <= 3:
            raise ScriptError("compound needs 2 or 3 'part:' lines")
        rv = first(pairs, "result")
        if not rv:
            raise ScriptError("compound needs a 'result:' line")
        self.res = word(rv, L, jp)
        self.tip = first(pairs, "tip", "")
        T = self.T = {}
        h = ctx.hosts
        start(tr, ev, T, first(pairs, "hook_say") or hook)
        T["part"] = []
        for k, p in enumerate(self.parts):
            T["part"].append(tr.t)
            sfx_at(ev, tr.t, "pop")
            tr.say(p["say"], h[k % 2], "-25%")
            tr.gap(0.12)
            if p["meaning"]:
                tr.say(p["meaning"], "Narrator")
            tr.gap(0.3)
        T["think"] = tr.t
        sfx_at(ev, tr.t, "whoosh")
        tr.say(first(pairs, "guess_say", "Can you guess it?"), "Narrator")
        T["bar"] = tr.t
        T["bar_len"] = 2.6
        for s in range(int(T["bar_len"])):
            sfx_at(ev, tr.t + s + 0.5, "tick")
        tr.gap(T["bar_len"])
        T["res"] = tr.t
        sfx_at(ev, tr.t, "ding")
        tr.say(self.res["say"], h[0], "-25%")
        tr.gap(0.12)
        if self.res["meaning"]:
            tr.say(self.res["meaning"], "Narrator")
        tr.gap(0.6)
        T["tip"] = tr.t if self.tip else None
        if self.tip:
            tr.say("One way to remember it. " + self.tip, "Narrator")
            tr.gap(0.5)
        finish(ctx, tr, T, ev, first(pairs, "cta_say") or "Save this, and follow " + ctx.brand + " for more!")

    # layout: parts row in the middle, the answer slot under it; after the answer they move up to make room for the tip
    def _pos(self, k, n, kk):
        tw = 270 if n == 2 else 235
        gap = 74
        total = n * tw + (n - 1) * gap
        x = (VW - total) / 2 + tw / 2 + k * (tw + gap)
        x = lerp(x, VW / 2 + (x - VW / 2) * 0.5, kk)
        return x, lerp(615, 508, kk), lerp(1.0, 0.5, kk)

    def draw(self, fr, t, ctx):
        L, th, T = ctx.L, ctx.th, self.T
        if t >= T["cta"]:
            return
        n = len(self.parts)
        kk = ease_io(prog(t, T["tip"] - 0.1, 0.5)) if T["tip"] else 0.0
        tw = 270 if n == 2 else 235
        d = ImageDraw.Draw(fr)
        for k, p in enumerate(self.parts):
            a = prog(t, T["part"][k], 0.35)
            if a <= 0:
                continue
            x, y, sc = self._pos(k, n, kk)
            speaking = T["part"][k] <= t < T["part"][k] + 1.6 and kk == 0
            tile = word_tile(ctx, p, tw, 330, accent=GOLD if speaking else None)
            put(fr, tile, x, y, sc * pop(a), ease_out(a * 2))
            if k < n - 1:                                   # plus sign between this tile and the next
                a2 = prog(t, T["part"][k + 1], 0.3)
                if a2 > 0:
                    x2, _, _ = self._pos(k + 1, n, kk)
                    put(fr, text_img(L, "+", 96, th["main"]), (x + x2) / 2, y - 10 * sc, sc * pop(a2), ease_out(a2 * 2))
        ap = prog(t, T["part"][-1] + 0.4, 0.4)
        if ap > 0:
            put(fr, text_img(L, "=", 100 if kk < 0.5 else 70, th["main"]), VW / 2, lerp(826, 618, kk), 1.0, ease_out(ap))
        sy = lerp(1008, 790, kk)
        ar = prog(t, T["res"], 0.45)
        if t < T["res"]:                                    # the question mark slot, with the guessing bar
            ah = prog(t, T["part"][-1] + 0.5, 0.4)
            if ah > 0:
                slot = panel(880, 300, (255, 255, 255, 235), th["main"], 6, 56)
                put(fr, slot, VW / 2, sy, pop(ah), ease_out(ah * 2))
                bob = 10 * np.sin(t * 7)
                put(fr, text_img(L, "?", 210, th["main"]), VW / 2, sy - 18 + bob, 1.0, ease_out(ah * 2))
                if t >= T["bar"]:
                    frac = 1 - prog(t, T["bar"], T["bar_len"])
                    d.rounded_rectangle((VW / 2 - 300, sy + 112, VW / 2 + 300, sy + 128), radius=8, fill=(220, 220, 230))
                    if frac > 0:
                        d.rounded_rectangle((VW / 2 - 300, sy + 112, VW / 2 - 300 + 600 * frac, sy + 128), radius=8, fill=th["main"])
        else:
            key = ("res",)
            if key not in ctx.__dict__.setdefault("rc", {}):
                r = self.res
                pn = panel(880, 300, (255, 255, 255, 250), GOOD, 9, 56)
                dd = ImageDraw.Draw(pn)
                cx0 = 40 + 200
                dd.text((cx0, 40 + 150), r["text"], font=fit(L, r["text"], 230 if len(r["text"]) <= 2 else 110, True, 380, 40), fill=L.INK, anchor="mm")
                x0 = 40 + 440
                y0 = 40 + 62
                sub = r["reading"] if (r["reading"] and r["reading"] != r["text"]) else ""
                if sub:
                    dd.text((x0, y0), sub, font=fit(L, sub, 62, True, 400), fill=L.INK, anchor="lm")
                    y0 += 66
                if r["romaji"]:
                    dd.text((x0, y0), r["romaji"], font=fit(L, r["romaji"], 44, False, 400), fill=th["dark"], anchor="lm")
                    y0 += 56
                if sub == "" and not r["romaji"]:
                    y0 += 40
                dd.text((x0, y0 + 24), r["meaning"], font=fit(L, r["meaning"], 62, True, 400), fill=GOOD, anchor="lm")
                ctx.rc[key] = pn
            put(fr, ctx.rc[key], VW / 2, sy, pop(ar), ease_out(ar * 2.5))
            confetti(fr, VW / 2, sy, t - T["res"], [th["main"], GOLD, GOOD, (120, 170, 255)])
        if self.tip and t >= T["tip"]:
            at = prog(t, T["tip"] + 0.15, 0.4)
            key = ("tip",)
            if key not in ctx.__dict__.setdefault("rc", {}):
                pn = panel(920, 190, th["tint"] + (252,), th["main"], 6, 50)
                dd = ImageDraw.Draw(pn)
                dd.text((pn.width // 2, 40 + 38), "One way to remember it", font=L.font(32, True), fill=th["dark"], anchor="mm")
                im = wrapped(L, self.tip, 48, L.INK, True, 840, 1.2)
                pn.alpha_composite(im, ((pn.width - im.width) // 2, 40 + 70))
                ctx.rc[key] = pn
            put(fr, ctx.rc[key], VW / 2, 1062 + 24 * (1 - ease_out(at)), 1.0, ease_out(at))


# ------------------------------------------------------------------ type: quiz
class Quiz:
    key_times = ("q0_choices", "q0_reveal")

    def __init__(self, ctx, pairs, tr, ev, hook):
        L, jp = ctx.L, ctx.jp
        self.ctx = ctx
        qs, cur = [], None
        for k, v in pairs:
            if k == "q":
                f = fields(v)
                cur = dict(meaning=f[0], emoji=f[1] if len(f) > 1 else "", choices=[], answer=None)
                qs.append(cur)
            elif k in ("choice", "answer"):
                if cur is None:
                    raise ScriptError(f"'{k}:' before the first 'q:'")
                w = word(v, L, jp)
                if k == "answer":
                    if cur["answer"] is not None:
                        raise ScriptError(f"question {len(qs)} has two answers")
                    cur["answer"] = w
                else:
                    cur["choices"].append(w)
        if not 1 <= len(qs) <= 6:
            raise ScriptError("quiz needs 1 to 6 questions ('q:' lines)")
        for i, q in enumerate(qs, 1):
            if q["answer"] is None:
                raise ScriptError(f"question {i} ('{q['meaning']}') has no 'answer:' line")
            if len(q["choices"]) != 2:
                raise ScriptError(f"question {i} needs exactly 2 wrong 'choice:' lines plus the 'answer:' (3 options)")
            pos = (i * 2 + 1) % 3                           # the right answer moves around: 1st, 3rd, 2nd, ...
            q["opts"] = q["choices"][:pos] + [q["answer"]] + q["choices"][pos:]
            q["right"] = pos
        self.qs = qs
        ask = first(pairs, "ask") or ("How do you say {q} in " + ctx.lang + "?")
        T = self.T = {}
        h = ctx.hosts
        start(tr, ev, T, first(pairs, "hook_say") or hook)
        T["q"] = []
        for i, q in enumerate(qs):
            tq = dict(start=tr.t)
            sfx_at(ev, tr.t, "whoosh")
            tr.say(ask.format(q=q["meaning"][:1].lower() + q["meaning"][1:] if q["meaning"][:2].upper() != q["meaning"][:2] else q["meaning"]), "Narrator")
            tr.gap(0.3)
            tq["c"] = []
            for j, o in enumerate(q["opts"]):
                tq["c"].append(tr.t)
                sfx_at(ev, tr.t, "pop")
                tr.say(o["say"], h[(i + j) % 2], "-25%")
                tr.gap(0.3)
            tq["think"] = tr.t
            tq["think_len"] = 2.0
            for s in range(2):
                sfx_at(ev, tr.t + s + 0.5, "tick")
            tr.gap(tq["think_len"])
            tq["reveal"] = tr.t
            sfx_at(ev, tr.t, "ding")
            tr.say(q["answer"]["say"], h[i % 2], "-25%")
            tr.gap(0.12)
            if q["answer"]["meaning"]:
                tr.say(q["answer"]["meaning"], "Narrator")
            tr.gap(0.9)
            tq["end"] = tr.t
            T["q"].append(tq)
        T["q0_choices"] = T["q"][0]["c"][-1] + 0.5
        T["q0_reveal"] = T["q"][0]["reveal"] + 1.0
        finish(ctx, tr, T, ev, first(pairs, "cta_say") or "Did you get them all? Follow " + ctx.brand + " for more!")

    def draw(self, fr, t, ctx):
        L, th, T = ctx.L, ctx.th, self.T
        qi = 0
        for i, tq in enumerate(T["q"]):
            if t >= tq["start"]:
                qi = i
        q, tq = self.qs[qi], T["q"][qi]
        if t >= T["cta"]:
            return
        n = len(self.qs)
        a0 = prog(t, tq["start"], 0.35)
        if n > 1:
            put(fr, label(ctx, f"Question {qi + 1} / {n}", 32), VW / 2, 462, 1.0, ease_out(a0 * 2))
        pn = panel(920, 220, (255, 255, 255, 245), th["main"], 6, 54)
        dd = ImageDraw.Draw(pn)
        tx = pn.width // 2
        if q["emoji"]:
            em = emoji_img(q["emoji"], 150)
            pn.alpha_composite(em, (40 + 56, 40 + (220 - em.height) // 2))
            tx = 40 + 230 + (920 - 230) // 2
        mw = 920 - (250 if q["emoji"] else 80)
        dd.text((tx, 40 + 110), q["meaning"], font=fit(L, q["meaning"], 84, True, mw, 36), fill=L.INK, anchor="mm")
        put(fr, pn, VW / 2, 622, pop(a0), ease_out(a0 * 2))
        revealed = t >= tq["reveal"]
        ar = prog(t, tq["reveal"], 0.45)
        rows_alpha = 1 - prog(t, tq["reveal"] + 0.1, 0.25)
        if rows_alpha > 0:
            for j, o in enumerate(q["opts"]):
                a = prog(t, tq["c"][j], 0.3)
                if a <= 0:
                    continue
                good = revealed and j == q["right"]
                row = self._row(ctx, j, o, good)
                speaking = tq["c"][j] <= t < tq["c"][j] + 1.3 and not revealed
                x = VW / 2 + 70 * (1 - ease_out(a))
                put(fr, row, x, 830 + j * 116, 1.0 + (0.02 if speaking else 0), ease_out(a * 2) * (rows_alpha if revealed else 1))
        if revealed:
            put(fr, self._reveal(ctx, qi), VW / 2, 950, pop(ar), ease_out(ar * 2.5))
            confetti(fr, VW / 2, 950, t - tq["reveal"], [th["main"], GOLD, GOOD], n=22, seed=qi + 5, life=1.2)

    def _row(self, ctx, j, o, good):
        L, th = ctx.L, ctx.th
        key = ("row", j, o["text"], good)
        c = ctx.__dict__.setdefault("rc", {})
        if key in c:
            return c[key]
        pn = panel(880, 98, (226, 247, 236, 255) if good else (255, 255, 255, 250), GOOD if good else th["main"], 5, 49)
        d = ImageDraw.Draw(pn)
        d.ellipse((40 + 18, 40 + 17, 40 + 80, 40 + 79), fill=GOOD if good else th["main"])
        if good:
            d.line([(40 + 32, 40 + 50), (40 + 44, 40 + 62), (40 + 68, 40 + 36)], fill=(255, 255, 255), width=8, joint="curve")
        else:
            d.text((40 + 49, 40 + 49), str(j + 1), font=L.font(36, True), fill=(255, 255, 255), anchor="mm")
        main = o["text"]
        sub = o["romaji"] or (o["reading"] if o["reading"] != o["text"] else "")
        f1 = fit(L, main, 54, True, 520, 30)
        d.text((40 + 110, 40 + 49), main, font=f1, fill=L.INK, anchor="lm")
        if sub:
            d.text((40 + 110 + int(f1.getlength(main)) + 22, 40 + 53), "(" + sub + ")", font=fit(L, sub, 34, False, 260), fill=L.SOFT, anchor="lm")
        c[key] = pn
        return pn

    def _reveal(self, ctx, qi):
        L, th = ctx.L, ctx.th
        c = ctx.__dict__.setdefault("rc", {})
        key = ("reveal", qi)
        if key in c:
            return c[key]
        q = self.qs[qi]
        a = q["answer"]
        pn = panel(920, 380, (255, 255, 255, 252), GOOD, 8, 56)
        d = ImageDraw.Draw(pn)
        cx = pn.width // 2
        y = 40 + 74
        d.text((cx, y), a["text"], font=fit(L, a["text"], 108, True, 820, 44), fill=L.INK, anchor="mm")
        y += 88
        sub = " · ".join(x for x in ((a["reading"] if a["reading"] != a["text"] else ""), a["romaji"]) if x)
        if sub:
            d.text((cx, y), sub, font=fit(L, sub, 46, True, 820, 26), fill=th["dark"], anchor="mm")
            y += 52
        if a["meaning"]:
            d.text((cx, y), "= " + a["meaning"], font=fit(L, a["meaning"], 54, True, 820, 28), fill=GOOD, anchor="mm")
            y += 46
        others = [f"{w['text']} = {w['meaning']}" if w["meaning"] else w["text"] for w in q["choices"]]
        d.line([(cx - 330, y + 4), (cx + 330, y + 4)], fill=(225, 225, 232), width=3)
        d.text((cx, y + 30), "THE OTHER WORDS", font=L.font(24, True), fill=(150, 150, 160), anchor="mm")
        d.text((cx, y + 64), "   ·   ".join(others), font=fit(L, "   ·   ".join(others), 30, False, 840, 18), fill=L.SOFT, anchor="mm")
        c[key] = pn
        return pn


# ------------------------------------------------------------------ type: thisis
class ThisIs:
    key_times = ("i0", "i0_ans")

    def __init__(self, ctx, pairs, tr, ev, hook):
        L, jp = ctx.L, ctx.jp
        self.ctx = ctx
        pv = first(pairs, "prompt")
        if not pv:
            raise ScriptError("thisis needs a 'prompt:' line, e.g.  prompt: これは なに？ | kore wa nani? | What's this?")
        self.prompt = word(pv, L, jp)
        self.items = []
        for v in all_of(pairs, "item"):
            f = fields(v)
            if len(f) < 2:
                raise ScriptError(f"item needs an emoji and a word: {v!r}")
            w = word(" | ".join(f[1:]), L, jp)
            w["emoji"] = f[0]
            self.items.append(w)
        if not 3 <= len(self.items) <= 10:
            raise ScriptError("thisis needs 3 to 10 'item:' lines")
        T = self.T = {}
        h = ctx.hosts
        start(tr, ev, T, first(pairs, "hook_say") or hook)
        T["i"], T["ans"] = [], []
        for k, it in enumerate(self.items):
            T["i"].append(tr.t)
            sfx_at(ev, tr.t, "whoosh")
            tr.say(self.prompt["say"], h[k % 2], "-18%")
            tr.gap(0.9)
            sfx_at(ev, tr.t - 0.4, "tick")
            T["ans"].append(tr.t)
            sfx_at(ev, tr.t, "ding")
            tr.say(it["say"], h[(k + 1) % 2], "-25%")
            tr.gap(0.1)
            if it["meaning"]:
                tr.say(it["meaning"], "Narrator")
            tr.gap(0.55)
        T["i0"], T["i0_ans"] = T["i"][0] + 0.6, T["ans"][0] + 0.8
        finish(ctx, tr, T, ev, first(pairs, "cta_say") or "Save this and say them out loud. Follow " + ctx.brand + " for more!")

    def draw(self, fr, t, ctx):
        L, th, T = ctx.L, ctx.th, self.T
        if t >= T["cta"]:
            return
        k = 0
        for i, ti in enumerate(T["i"]):
            if t >= ti:
                k = i
        it = self.items[k]
        c = ctx.__dict__.setdefault("rc", {})
        key = ("prompt",)
        if key not in c:
            pn = panel(920, 190, (255, 255, 255, 245), th["main"], 6, 54)
            d = ImageDraw.Draw(pn)
            p = self.prompt
            d.text((pn.width // 2, 40 + 68), p["text"], font=fit(L, p["text"], 92, True, 840, 40), fill=L.INK, anchor="mm")
            sub = " · ".join(x for x in (p["romaji"], p["meaning"]) if x)
            if sub:
                d.text((pn.width // 2, 40 + 142), sub, font=fit(L, sub, 38, False, 840, 22), fill=th["dark"], anchor="mm")
            c[key] = pn
        put(fr, c[key], VW / 2, 610, 1.0, 1.0)
        a = prog(t, T["i"][k], 0.4)
        ans = t >= T["ans"][k]
        ar = prog(t, T["ans"][k], 0.4)
        key = ("emoji", k)
        if key not in c:
            pn = panel(320, 320, (255, 255, 255, 250), th["main"], 6, 70)
            em = emoji_img(it["emoji"], 220)
            pn.alpha_composite(em, ((pn.width - em.width) // 2, (pn.height - em.height) // 2))
            c[key] = pn
        slide = 60 * (1 - ease_out(a))
        put(fr, c[key], VW / 2 + slide, 860, pop(a), ease_out(a * 2))
        key = ("ans", k)
        if key not in c:
            pn = panel(900, 160, (226, 247, 236, 252), GOOD, 7, 50)
            d = ImageDraw.Draw(pn)
            tx = it["text"]
            sub = " · ".join(x for x in ((it["reading"] if it["reading"] != it["text"] else ""), it["romaji"]) if x)
            d.text((pn.width // 2, 40 + (56 if sub else 80)), tx, font=fit(L, tx, 72, True, 820, 36), fill=L.INK, anchor="mm")
            if sub:
                d.text((pn.width // 2, 40 + 122), sub + ("   =   " + it["meaning"] if it["meaning"] else ""), font=fit(L, sub + "   =   " + it["meaning"], 40, True, 820, 22), fill=th["dark"], anchor="mm")
            c[key] = pn
        if ans:
            put(fr, c[key], VW / 2, 1100, pop(ar), ease_out(ar * 2.5))
        else:
            put(fr, text_img(L, "?", 110, th["main"]), VW / 2, 1118 + 6 * np.sin(t * 7), 1.0, ease_out(a * 2) * 0.9)
        put(fr, label(ctx, f"{k + 1} / {len(self.items)}", 32), VW / 2, 462, 1.0, 1.0)


# ------------------------------------------------------------------ type: twist
class Twist:
    key_times = ("guess", "real", "why", "list")

    def __init__(self, ctx, pairs, tr, ev, hook):
        L, jp = ctx.L, ctx.jp
        self.ctx = ctx
        gv, rv = first(pairs, "guess"), first(pairs, "real")
        if not gv or not rv:
            raise ScriptError("twist needs a 'guess:' line and a 'real:' line")
        self.guess, self.real = word(gv, L, jp), word(rv, L, jp)
        self.why = first(pairs, "why", "")
        self.also = [word(v, L, jp) for v in all_of(pairs, "also")][:4]
        T = self.T = {}
        h = ctx.hosts
        start(tr, ev, T, first(pairs, "hook_say") or hook)
        T["guess"] = tr.t
        sfx_at(ev, tr.t, "pop")
        tr.say(first(pairs, "guess_say", "The logical guess is this."), "Narrator")
        tr.gap(0.2)
        tr.say(self.guess["say"], h[0], "-25%")
        tr.gap(0.5)
        T["x"] = tr.t
        sfx_at(ev, tr.t, "buzz")
        tr.gap(0.8)
        T["real"] = tr.t
        sfx_at(ev, tr.t, "ding")
        tr.say(first(pairs, "real_say", "But the real one is this."), "Narrator")
        tr.gap(0.2)
        tr.say(self.real["say"], h[1], "-25%")
        tr.gap(0.7)
        T["why"] = tr.t if self.why else None
        if self.why:
            tr.say(self.why, "Narrator")
            tr.gap(0.6)
        T["list"] = None
        T["row"] = []
        if self.also:
            T["list"] = tr.t
            sfx_at(ev, tr.t, "whoosh")
            tr.say(first(pairs, "also_say", "Same trick here."), "Narrator")
            tr.gap(0.25)
            for k, w in enumerate(self.also):
                T["row"].append(tr.t)
                sfx_at(ev, tr.t, "pop")
                tr.say(w["say"], h[k % 2], "-25%")
                tr.gap(0.1)
                if w["meaning"]:
                    tr.say(w["meaning"], "Narrator")
                tr.gap(0.4)
        finish(ctx, tr, T, ev, first(pairs, "cta_say") or "Save this. Follow " + ctx.brand + " for more!")

    def _wide(self, ctx, w, fill, outline, ow, dim, mark):
        L, th = ctx.L, ctx.th
        c = ctx.__dict__.setdefault("rc", {})
        key = ("wide", w["text"], w["reading"], fill, dim, mark)
        if key in c:
            return c[key]
        pn = panel(900, 250, fill, outline, ow, 56)
        d = ImageDraw.Draw(pn)
        ink = (140, 140, 150) if dim else L.INK
        d.text((40 + 210, 40 + 125), w["text"], font=fit(L, w["text"], 150 if len(w["text"]) <= 3 else 100, True, 360, 36), fill=ink, anchor="mm")
        x0, y0 = 40 + 440, 40 + 78
        sub = w["reading"] if (w["reading"] and w["reading"] != w["text"]) else ""
        if sub:
            d.text((x0, y0), sub, font=fit(L, sub, 64, True, 400), fill=ink, anchor="lm")
            y0 += 66
        if w["romaji"]:
            d.text((x0, y0), w["romaji"], font=fit(L, w["romaji"], 48, True, 400), fill=(140, 140, 150) if dim else th["dark"], anchor="lm")
            y0 += 54
        if w["meaning"]:
            d.text((x0, y0 + 8), w["meaning"], font=fit(L, w["meaning"], 38, False, 400), fill=(150, 150, 160) if dim else L.SOFT, anchor="lm")
        if mark:
            d.ellipse((40 + 770, 40 + 20, 40 + 860, 40 + 110), fill=mark[0])
            mx, my = 40 + 815, 40 + 65
            if mark[1] == "x":                                  # drawn, so it never depends on a font glyph
                d.line([(mx - 20, my - 20), (mx + 20, my + 20)], fill=(255, 255, 255), width=10)
                d.line([(mx - 20, my + 20), (mx + 20, my - 20)], fill=(255, 255, 255), width=10)
            else:
                d.line([(mx - 24, my + 2), (mx - 7, my + 19), (mx + 25, my - 18)], fill=(255, 255, 255), width=10, joint="curve")
        c[key] = pn
        return pn

    def draw(self, fr, t, ctx):
        L, th, T = ctx.L, ctx.th, self.T
        if t >= T["cta"]:
            return
        d = ImageDraw.Draw(fr)
        showlist = T["list"] is not None and t >= T["list"]
        if not showlist:
            ag = prog(t, T["guess"], 0.4)
            gy, ry = 610, 880
            crossed = t >= T["x"]
            if ag > 0:
                put(fr, label(ctx, "THE LOGICAL GUESS", 30, fill=(150, 150, 165)), VW / 2, gy - 146, 1.0, ease_out(ag * 2))
                g = self._wide(ctx, self.guess, (244, 244, 247, 248), (200, 200, 210), 5, crossed, (BAD, "x") if crossed else None)
                put(fr, g, VW / 2, gy, pop(ag), ease_out(ag * 2))
                if crossed:
                    ax = prog(t, T["x"], 0.25)
                    x1, x2 = VW / 2 - 400, VW / 2 - 400 + 800 * ax
                    d.line([(x1, gy + 70), (x2, gy - 70)], fill=BAD + (255,), width=12)
            ar = prog(t, T["real"], 0.45)
            if ar > 0:
                put(fr, label(ctx, "THE REAL READING" if ctx.jp else "THE REAL ONE", 30, fill=GOOD), VW / 2, ry - 146, 1.0, ease_out(ar * 2))
                r = self._wide(ctx, self.real, (226, 247, 236, 252), GOOD, 8, False, (GOOD, "ok"))
                put(fr, r, VW / 2, ry, pop(ar), ease_out(ar * 2.5))
                confetti(fr, VW / 2, ry, t - T["real"], [th["main"], GOLD, GOOD], n=24, seed=8, life=1.2)
            if T["why"] and t >= T["why"]:
                aw = prog(t, T["why"], 0.4)
                c = ctx.__dict__.setdefault("rc", {})
                if ("why",) not in c:
                    pn = panel(920, 170, th["tint"] + (252,), th["main"], 6, 50)
                    im = wrapped(L, self.why, 46, L.INK, True, 840, 1.22)
                    pn.alpha_composite(im, ((pn.width - im.width) // 2, 40 + (170 - im.height) // 2 - 4))
                    c[("why",)] = pn
                put(fr, c[("why",)], VW / 2, 1090 + 24 * (1 - ease_out(aw)), 1.0, ease_out(aw))
        else:
            al = prog(t, T["list"], 0.4)
            put(fr, label(ctx, "SAME TRICK" if ctx.jp else "MORE LIKE THIS", 32), VW / 2, 480, 1.0, ease_out(al * 2))
            n = len(self.also)
            for k, w in enumerate(self.also):
                if k >= len(T["row"]):
                    break
                a = prog(t, T["row"][k], 0.35)
                if a <= 0:
                    continue
                y = 600 + k * 135 if n > 3 else 620 + k * 160
                put(fr, self._row(ctx, w), VW / 2 + 80 * (1 - ease_out(a)), y, 1.0, ease_out(a * 2))

    def _row(self, ctx, w):
        L, th = ctx.L, ctx.th
        c = ctx.__dict__.setdefault("rc", {})
        key = ("trow", w["text"], w["reading"])
        if key in c:
            return c[key]
        pn = panel(900, 112, (255, 255, 255, 250), th["main"], 5, 56)
        d = ImageDraw.Draw(pn)
        d.text((40 + 36, 40 + 56), w["text"], font=fit(L, w["text"], 66, True, 260, 30), fill=L.INK, anchor="lm")
        x = 40 + 330
        sub = w["reading"] if (w["reading"] and w["reading"] != w["text"]) else ""
        if sub:
            d.text((x, 40 + 56), sub, font=fit(L, sub, 52, True, 260, 26), fill=L.INK, anchor="lm")
            x += int(fit(L, sub, 52, True, 260, 26).getlength(sub)) + 26
        if w["romaji"]:
            d.text((x, 40 + 58), w["romaji"], font=fit(L, w["romaji"], 40, True, 260, 24), fill=th["dark"], anchor="lm")
        if w["meaning"]:
            d.text((40 + 880 - 28, 40 + 90), w["meaning"], font=fit(L, w["meaning"], 26, False, 400, 16), fill=L.SOFT, anchor="rm")
        c[key] = pn
        return pn


class Glue:
    """type: glue  -  "A + B = ?": the learner joins two words, the teacher says "No!" and gives the real word.

    A two-character dialogue in English with the foreign words dropped in (the format of the 'Christmas in
    Japanese?' reference video). The beats play in file order, one line each:

      ask:   <English>      the learner says it (caption + talking character; foreign words inside are spoken in the
                            foreign voice: Japanese script as is, French between «guillemets»)
      say:   <English>      the teacher says it
      shock: <English>      the learner reacts (surprise marks)
      word:  text | reading | romaji | meaning     the teacher says a word, its card appears
      guess: text | reading | romaji | meaning     the learner says the joined guess; it is crossed out at the next beat
      real:  text | reading | romaji | meaning     the teacher gives the real word (green card, confetti)

    Optional header 'asker: <name>' picks the learner (default: the second character asks, the first answers).
    """
    key_times = ("real", "guess", "first")
    BEATS = ("ask", "say", "shock", "word", "guess", "real")
    VISIBLE = 4                                            # cards on screen at once (older ones scroll away)

    def __init__(self, ctx, pairs, tr, ev, hook):
        L, jp = ctx.L, ctx.jp
        self.ctx = ctx
        h = ctx.hosts
        asker = first(pairs, "asker")
        self.teacher, self.learner = h[0], h[1]
        if asker:
            m = [n for n in h if n.lower() == asker.lower()]
            if m:
                self.learner, self.teacher = m[0], [n for n in h if n != m[0]][0]
            elif not ctx.mock:                              # the stand-in engine only has the Japanese cast
                raise ScriptError(f"'asker:' must be one of {', '.join(h)} (got {asker!r})")
        T = self.T = {"first": None, "guess": None, "real": None}
        self.lines, self.cards = [], []
        start(tr, ev, T, first(pairs, "hook_say") or hook)
        pending = None
        for k, v in pairs:
            if k not in self.BEATS:
                continue
            t0 = tr.t
            if not v:
                raise ScriptError(f"'{k}:' line is empty")
            if T["first"] is None:
                T["first"] = t0
            if pending is not None:                         # the beat after a guess is the answer: cross the guess out
                pending["x"] = t0
                sfx_at(ev, t0, "buzz")
                pending = None
            if k in ("ask", "say", "shock"):
                who = self.teacher if k == "say" else self.learner
                if k == "shock":
                    sfx_at(ev, t0, "pop")
                if hasattr(tr, "mixed"):                    # real engine: English by the narrator, foreign words by the character
                    tr.mixed(speech(v), jp_who=who)
                else:
                    tr.say(speech(v), "Narrator")
                tr.talk.append((who, t0, tr.t))
                self.lines.append(dict(t=t0, end=tr.t, who=who, text=v))
                tr.gap(0.3)
            else:
                w = word(v, L, jp)
                who = self.learner if k == "guess" else self.teacher
                sfx_at(ev, t0, "ding" if k == "real" else "pop")
                tr.say(w["say"], who, "-25%")
                card = dict(w=w, kind=k, t=t0, x=None, who=who)
                self.cards.append(card)
                if k == "guess":
                    pending = card
                    if T["guess"] is None:
                        T["guess"] = t0
                if k == "real" and T["real"] is None:
                    T["real"] = t0
                tr.gap(0.55 if k != "real" else 0.8)
        if T["first"] is None:
            raise ScriptError("glue needs ask:/say:/word:/guess:/real: lines")
        if T["real"] is None:
            raise ScriptError("glue needs at least one 'real:' line (the word that is the answer)")
        if pending is not None:
            pending["x"] = tr.t
            sfx_at(ev, tr.t, "buzz")
        tr.gap(0.4)
        finish(ctx, tr, T, ev, first(pairs, "cta_say") or "Save this. Follow " + ctx.brand + " for more!")

    def _caption(self, ctx, text):
        L, th = ctx.L, ctx.th
        c = ctx.__dict__.setdefault("rc", {})
        key = ("gcap", text)
        if key not in c:
            pn = panel(920, 170, th["tint"] + (252,), th["main"], 6, 50)
            for size in (54, 48, 42, 36, 32):
                if len(L.wrap(text, L.font(size, True), 840)) <= 2:
                    break
            im = wrapped(L, text, size, L.INK, True, 840, 1.22)
            pn.alpha_composite(im, ((pn.width - im.width) // 2, 40 + (170 - im.height) // 2 - 4))
            c[key] = pn
        return c[key]

    def _row(self, ctx, w, kind, crossed):
        L, th = ctx.L, ctx.th
        c = ctx.__dict__.setdefault("rc", {})
        key = ("grow", w["text"], w["reading"], w["romaji"], w["meaning"], kind, crossed)
        if key in c:
            return c[key]
        if kind == "real":
            fill, outline, ow = (226, 247, 236, 252), GOOD, 8
        elif kind == "guess":
            fill, outline, ow = (244, 244, 247, 248), (BAD if crossed else (200, 200, 210)), 5
        else:
            fill, outline, ow = (255, 255, 255, 250), th["main"], 5
        pn = panel(900, 100, fill, outline, ow, 50)
        d = ImageDraw.Draw(pn)
        ink = (140, 140, 150) if crossed else L.INK
        cy = 40 + 50
        marked = kind == "real" or crossed
        x0 = 40 + (84 if marked else 36)
        sub = w["reading"] if (w["reading"] and w["reading"] != w["text"]) else ""
        rom = w["romaji"]
        mid = bool(sub or rom)
        d.text((x0, cy), w["text"], font=fit(L, w["text"], 64, True, 300 if mid else 520, 26), fill=ink, anchor="lm")
        if mid:
            mx = 40 + 420
            if sub and rom:
                d.text((mx, cy - 20), sub, font=fit(L, sub, 38, True, 270, 22), fill=ink, anchor="lm")
                d.text((mx, cy + 22), rom, font=fit(L, rom, 34, True, 270, 20), fill=(150, 150, 160) if crossed else th["dark"], anchor="lm")
            else:
                s = rom or sub
                d.text((mx, cy), s, font=fit(L, s, 44, True, 270, 22), fill=(150, 150, 160) if crossed else th["dark"], anchor="lm")
        if w["meaning"]:
            d.text((40 + 900 - 28, cy), w["meaning"], font=fit(L, w["meaning"], 32, False, 230 if mid else 300, 18),
                   fill=(150, 150, 160) if crossed else L.SOFT, anchor="rm")
        if marked:                                           # drawn, so it never depends on a font glyph
            col = GOOD if kind == "real" else BAD
            mx, my = 40 + 46, cy
            d.ellipse((mx - 26, my - 26, mx + 26, my + 26), fill=col)
            if kind == "real":
                d.line([(mx - 14, my + 1), (mx - 4, my + 11), (mx + 15, my - 10)], fill=(255, 255, 255), width=7, joint="curve")
            else:
                d.line([(mx - 11, my - 11), (mx + 11, my + 11)], fill=(255, 255, 255), width=7)
                d.line([(mx - 11, my + 11), (mx + 11, my - 11)], fill=(255, 255, 255), width=7)
        c[key] = pn
        return pn

    def draw(self, fr, t, ctx):
        L, th, T = ctx.L, ctx.th, self.T
        if t >= T["cta"]:
            return
        d = ImageDraw.Draw(fr)
        shown = [c for c in self.cards if c["t"] <= t]
        last_card = shown[-1]["t"] if shown else -1.0
        cur = None
        for ln in self.lines:
            if ln["t"] <= t:
                cur = ln
        if cur and cur["t"] >= last_card:                    # a new card clears the caption
            a = prog(t, cur["t"], 0.25)
            col = th["main"] if cur["who"] == self.learner else th["dark"]
            put(fr, label(ctx, cur["who"].upper(), 30, fill=col), VW / 2, 462, 1.0, ease_out(a * 2))
            put(fr, self._caption(ctx, cur["text"]), VW / 2, 585 + 14 * (1 - ease_out(a)), 1.0, ease_out(a * 2))
        for idx, c in enumerate(shown[-self.VISIBLE:]):
            a = prog(t, c["t"], 0.35)
            y = 735 + idx * 112
            crossed = c["x"] is not None and t >= c["x"]
            img = self._row(ctx, c["w"], c["kind"], crossed)
            if c["kind"] == "real":
                put(fr, img, VW / 2, y, pop(a), ease_out(a * 2))
                confetti(fr, VW / 2, y, t - c["t"], [th["main"], GOLD, GOOD], n=24, seed=8, life=1.2)
            else:
                put(fr, img, VW / 2 + 80 * (1 - ease_out(a)), y, 1.0, ease_out(a * 2))
            if crossed and c["kind"] == "guess":
                ax = prog(t, c["x"], 0.25)
                x1 = VW / 2 - 430
                d.line([(x1, y + 32), (x1 + 860 * ax, y - 32)], fill=BAD + (255,), width=10)


TYPES = {"compound": Compound, "quiz": Quiz, "thisis": ThisIs, "twist": Twist, "glue": Glue}


# ------------------------------------------------------------------ build + render
def build(ctx, path, rate, dummy, tmp, cta_text):
    L = ctx.L
    pairs = read_pairs(path)
    typ = (first(pairs, "type") or "").lower()
    if typ not in TYPES:
        raise ScriptError(f"'type:' must be one of {', '.join(TYPES)} (got {typ!r})")
    title = first(pairs, "title") or os.path.splitext(os.path.basename(path))[0]
    hook = first(pairs, "hook") or title
    ctx.make_base(hook)
    tr = L.Track(tmp, rate, dummy)
    ev = []
    scene = TYPES[typ](ctx, pairs, tr, ev, hook)
    T = scene.T
    total = T["end"] + 0.4
    audio = tr.audio(total)
    voice = audio.copy()
    audio = mix_sfx(audio, L.SR, ev)
    n = int(total * L.FPS)
    mouth = L.mouth_levels(voice, n)
    spk = [None] * n
    for who, a, b in tr.talk:
        for i in range(max(0, int(a * L.FPS) - 1), min(n, int(b * L.FPS) + 2)):
            spk[i] = who
    hops = [t for t, kind in ev if kind == "ding"]
    return dict(title=title, type=typ, scene=scene, T=T, audio=audio, n=n, total=total, mouth=mouth, spk=spk, pairs=pairs, hops=hops)


def frame(ctx, B, i):
    L, T = ctx.L, B["T"]
    t = i / L.FPS
    fr = ctx.base.copy()
    B["scene"].draw(fr, t, ctx)
    if t >= T["cta"]:
        ac = prog(t, T["cta"], 0.35)
        put(fr, cta_card(ctx, t, T), VW / 2, 820, pop(ac), ease_out(ac * 2))
    k = min(i, B["n"] - 1)
    who, mouth = B["spk"][k], B["mouth"][k]
    for idx, nm in enumerate(ctx.hosts):
        talking = who == nm
        blink = ((i + 37 * idx) % 84) < 3
        s = ctx.sprite(nm, int(mouth) if talking else 0, blink)
        bob = int(5 * abs(np.sin(i / 5.0)) * (1 if talking else 0.35))
        hop = max([int(34 * np.sin(np.pi * prog(t, h0, 0.42))) for h0 in B["hops"] if h0 <= t < h0 + 0.42] or [0])
        x = 34 if idx == 0 else VW - 34 - s.width
        fr.alpha_composite(s, (x, HOST_FEET - s.height - bob - hop))
        if any(h0 <= t < h0 + 0.9 for h0 in B["hops"]):
            impact(ImageDraw.Draw(fr), x + s.width // 2, HOST_FEET - s.height - bob - hop + 6, 34, GOLD)
    return fr.convert("RGB")


def preview_times(B):
    T = B["T"]
    ts = [T["hook"] + 1.2]
    for k in B["scene"].key_times:
        v = T.get(k)
        if v is not None:
            ts.append(v + 0.9)
    ts.append(T["cta"] + 0.9)
    return sorted(set(round(x, 2) for x in ts))


def cover_time(B):
    ks = B["scene"].key_times
    T = B["T"]
    return (T.get(ks[0]) or T["hook"]) + 0.9


def youtube_files(B, engine, out_dir, stem, img):
    """<stem>.description.txt (first line = title) and <stem>.thumbnail.png: the files upload.py of the YouTube repos reads."""
    lang, tags = (("French", "#Shorts #learnfrench #french #frenchlessons #frenchvocabulary") if engine == "fr"
                  else ("Japanese", "#Shorts #learnjapanese #japanese #nihongo #JLPT"))
    kinds = {"compound": ("part", "result"), "quiz": ("answer",), "thisis": ("item",), "twist": ("real", "also"), "glue": ("word", "real")}[B["type"]]
    words = []
    for k, v in B["pairs"]:
        if k not in kinds:
            continue
        f = [x.strip() for x in v.split("|")]
        if k == "item" and len(f) >= 4:
            f = f[1:]                                  # drop the emoji
        f += [""] * (4 - len(f))
        text, reading, romaji, meaning = f[:4]
        if not text or not meaning:
            continue
        words.append(f"{text} ({romaji}) - {meaning}" if romaji else f"{text} - {meaning}")
    words = list(dict.fromkeys(words))[:6]
    blurb = {"compound": "Two words join into a new one. Can you guess it?",
             "quiz": "A quick quiz. Pick the right answer before the characters tell you!",
             "thisis": "What's this? Learn the word for each picture.",
             "twist": "The logical guess is wrong. Learn the real one!",
             "glue": "Join the two words and... surprise! The real word is different."}[B["type"]]
    title = B["title"]
    lines = [f"{title} | Learn {lang} in 1 minute #Shorts", "", f"{title} \U0001F338 {blurb}", ""] + words + ["", tags]
    with open(os.path.join(out_dir, stem + ".description.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    img.save(os.path.join(out_dir, stem + ".thumbnail.png"), optimize=True)


def main():
    ap = argparse.ArgumentParser(description="Tiny card reels: vertical learning cards (kanji/word combos, quizzes, what's this, twists)")
    ap.add_argument("engine", choices=["jp", "fr", "es"])
    ap.add_argument("script")
    ap.add_argument("-o", "--out", default="output")
    ap.add_argument("--rate", default="-12%", help="speech speed of the characters")
    ap.add_argument("--dummy-audio", action="store_true", help="skip the voices (quick checks)")
    ap.add_argument("--preview", metavar="DIR", help="save a few PNG frames and exit")
    ap.add_argument("--check", action="store_true", help="only check that the script plays (silent, one frame); exit 1 with an error if not")
    ap.add_argument("--mock", action="store_true", help="use the built-in stand-in engine (layout tests, no real voices)")
    ap.add_argument("--cta", help="call-to-action text spoken at the end")
    ap.add_argument("--brand", help="brand name shown at the top")
    ap.add_argument("--cover-png", action="store_true", help="also write NAME.cover.png (the French queue expects it)")
    ap.add_argument("--youtube", action="store_true", help="also write NAME.description.txt and NAME.thumbnail.png for the YouTube upload.py")
    a = ap.parse_args()
    script, out_dir = os.path.abspath(a.script), os.path.abspath(a.out)
    prev_dir = os.path.abspath(a.preview) if a.preview else None
    L = load_engine(a.engine, a.mock)
    ctx = Ctx(L, a.engine, a.brand or BRANDS[a.engine]["name"], a.cta, a.mock)
    stem = os.path.splitext(os.path.basename(script))[0]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            B = build(ctx, script, a.rate, a.dummy_audio or a.check or a.mock, tmp, a.cta or "")
            if a.check:
                frame(ctx, B, min(int(cover_time(B) * L.FPS), B["n"] - 1))
                frame(ctx, B, min(int((B["T"]["cta"] + 0.8) * L.FPS), B["n"] - 1))
                print(f"Script OK: {B['title']} ({B['type']}, {B['total']:.0f} s)")
                return
        except ScriptError as e:
            gh_error("Card script problem", f"{os.path.basename(script)}: {e}")
            sys.exit(1)
        except Exception as e:                                # never hide a real bug behind a vague message
            gh_error("Card renderer problem", f"{os.path.basename(script)}: {type(e).__name__}: {e}")
            raise
        print(f"Timeline ready: {B['total']:.1f} s, {B['n']} frames, type {B['type']}")
        if prev_dir:
            os.makedirs(prev_dir, exist_ok=True)
            for tt in preview_times(B):
                frame(ctx, B, min(int(tt * L.FPS), B["n"] - 1)).save(os.path.join(prev_dir, f"{stem}-{tt:05.1f}.png"))
            print(f"Wrote {len(preview_times(B))} preview frames to {prev_dir}")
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
            p.stdin.write(frame(ctx, B, i).tobytes())
        p.stdin.close()
        if p.wait() != 0:
            gh_error("Card renderer problem", f"ffmpeg failed for {stem}")
            sys.exit(1)
        cover = frame(ctx, B, min(int(cover_time(B) * L.FPS), B["n"] - 1))
        cover.save(os.path.join(out_dir, stem + ".jpg"), quality=92)
        if a.cover_png:
            cover.save(os.path.join(out_dir, stem + ".cover.png"))
        if a.youtube:
            youtube_files(B, a.engine, out_dir, stem, cover)
        print(f"Wrote {mp4} ({B['total']:.1f} s, {VW}x{VH})")


if __name__ == "__main__":
    main()
