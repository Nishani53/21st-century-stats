"""Makes the video: voice (Kokoro, runs on this computer), music (made here), and every picture."""
from __future__ import annotations
import io, math, os, subprocess, wave, zipfile
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from story import short

HERE = Path(__file__).parent
VOICE = Path(os.environ.get("VOICE_DIR", HERE / "voice"))
W, H, FPS, SR = 1080, 1920, 30, 24000
PAPER, SUN, INK, BAD = "#F6F5EC", "#FFC83D", "#10201D", "#D7362B"
#           top        bottom     ghost year  quiet text  near scenery  far scenery
LOOK = {"nature": ("#13635A", "#08302C", "#1F7768", "#A9D3BF", "#58C26B", "#1C6B54"), "energy": ("#1B4D8C", "#0A1F45", "#2C64AB", "#B4CDF0", "#F2F6FF", "#3E73B8"),
        "people": ("#7A2E5D", "#331029", "#97437A", "#E6BFD6", "#F08A5D", "#8A3A66"), "tech": ("#3C3A9E", "#141243", "#5553BE", "#C3C2F2", "#6FE3E1", "#3B3990"),
        "money": ("#0F6673", "#062B33", "#1E8291", "#AFDCE2", "#F2C14E", "#14596A"), "food": ("#8A4B1F", "#3A1B08", "#A9632F", "#F0CFAE", "#8CC152", "#6B7A2A"),
        "sport": ("#2B3A63", "#0C1226", "#40548C", "#BFCBEA", "#4CB963", "#26335A")}
rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
clamp = lambda x, a=0., b=1.: max(a, min(b, x))
ease = lambda x: (lambda x: x * x * (3 - 2 * x))(clamp(x))
def pop(x): x = clamp(x); return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


@lru_cache(None)
def font(name, size): return ImageFont.truetype(str(HERE / "fonts" / f"{name}.ttf"), size)

@lru_cache(None)
def fit(txt, name, size, room):
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    while size > 20 and d.textlength(txt, font=font(name, size)) > room: size -= 2
    return font(name, size)

@lru_cache(None)
def flag(code, size):
    if code == "?":
        o = Image.new("RGBA", (size * 2, size * 2)); d = ImageDraw.Draw(o); d.ellipse((0, 0, size * 2 - 1, size * 2 - 1), fill="white"); d.ellipse((8, 8, size * 2 - 8, size * 2 - 8), fill="#7B3FF2")
        d.text((size, size * 1.02), "?", font=font("Big", int(size * 1.4)), fill="white", anchor="mm"); return o.resize((size, size), Image.LANCZOS)
    svg = zipfile.ZipFile(HERE / "flags.zip").read(f"{code}.svg")
    png = subprocess.run(["rsvg-convert", "-w", str(size * 2), "-h", str(size * 2)], input=svg, capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(png)).convert("RGBA"); im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    m = Image.new("L", im.size); ImageDraw.Draw(m).ellipse((8, 8, size * 2 - 8, size * 2 - 8), fill=255)
    o = Image.new("RGBA", im.size); ImageDraw.Draw(o).ellipse((0, 0, size * 2 - 1, size * 2 - 1), fill="white"); o.paste(im, (0, 0), m)
    return o.resize((size, size), Image.LANCZOS)

@lru_cache(None)
def colors(code):
    """bright colors from the flag, light enough for dark letters, the biggest one first"""
    if code == "?": return [(178, 140, 255)]
    a = np.asarray(flag(code, 60).convert("RGB")).reshape(-1, 3).astype(float); mx, mn = a.max(1), a.min(1); k = a[((mx - mn) / np.maximum(mx, 1) > .45) & (mx > 80)]; out = []
    if len(k) >= 40:
        g = (k // 48).astype(int); q, n = np.unique(g, axis=0, return_counts=True)
        for x in n.argsort()[::-1]:
            if n[x] < 60: break
            c = k[(g == q[x]).all(1)].mean(0)
            while c @ (.3, .59, .11) < 132: c = c + (255 - c) * .12
            if all(np.abs(c - o).sum() > 90 for o in out): out.append(c)
    return [tuple(int(v) for v in c) for c in out] + [(205, 214, 220)]

PAINT: dict = {}
def color(code): return PAINT.get(code) or colors(code)[0]

def paint(codes):
    """neighbors in the race should not all be red"""
    PAINT.clear()
    for c in codes:
        near = [PAINT[x] for x in list(PAINT)[-3:]]; far = lambda q: min([sum(abs(p - r) for p, r in zip(q, x)) for x in near] or [999])
        PAINT[c] = next((q for q in colors(c) if far(q) > 110), max(colors(c), key=far))

def paste(im, sp, cx, cy, s=1., a=1.):
    if s <= .02 or a <= .01: return
    if s != 1: sp = sp.resize((max(1, int(sp.width * s)), max(1, int(sp.height * s))), Image.BILINEAR)
    if a < 1: sp = sp.copy(); sp.putalpha(sp.getchannel("A").point(lambda v: int(v * a)))
    im.paste(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)), sp)


# ---------- voice and music ----------
def voice(ep):
    from kokoro_onnx import Kokoro
    k, t, parts = Kokoro(str(VOICE / "kokoro-v1.0.onnx"), str(VOICE / "voices-v1.0.bin")), .25, []
    for s in ep["script"]:
        x, r = k.create(s["speak"], voice="af_heart", speed=1.04, lang="en-us")
        on = np.flatnonzero(np.abs(x) > .01)
        if len(on) < SR * .2: raise RuntimeError("the voice stayed silent")
        x = x[max(0, on[0] - 400):on[-1] + 1500]
        s["t0"], s["talk"] = t, len(x) / r; parts.append((t, x))
        t += len(x) / r + (.8 if s.get("scene") in ("tiles", "stat", "reveal") or s.get("hit") else .35) + (.7 if s.get("scene") == "hook" else 0) + (.5 if s.get("card") else 0)
        s["t1"] = t
    ep["total"] = t + 1.2; ep["script"][-1]["t1"] = ep["total"]
    a = np.zeros(int((ep["total"] + .1) * SR))
    for t, x in parts: i = int(t * SR); a[i:i + len(x)] += x
    return a

def chunks(s):
    out = []
    def cut(ws):                                           # a phrase in even pieces, never one lonely word
        full = " ".join(ws); n = max(1, math.ceil(len(full) / 23)); cur, made = [], 0
        for w in ws:
            if cur and made < n - 1 and len(" ".join(cur + [w])) > len(full) / n + 3: out.append(" ".join(cur)); cur = []; made += 1
            cur.append(w)
        out.append(" ".join(cur))
    part = []
    for w in s["say"].split():
        part.append(w)
        if w[-1] in ".?!,:" and w not in ("Rep.",): cut(part); part = []
    if part: cut(part)
    n = [len(c) + 5 * sum(ch.isdigit() for ch in c) + (5 if c[-1] in ".?!" else 2 if c[-1] == "," else 0) for c in out]; t, r = s["t0"], []
    for c, k in zip(out, n): r.append((t, c)); t += s["talk"] * k / sum(n)
    return r

def music(ep, seed):
    n = int((ep["total"] + .1) * SR); a = np.zeros(n); rng = np.random.default_rng(seed)
    def add(t, x, v): i = int(t * SR); x = x[:max(0, n - i)]; a[i:i + len(x)] += x * v
    def pluck(f, d=.9): t = np.arange(int(d * SR)) / SR; return (np.sin(2 * np.pi * f * t) * np.exp(-6 * t) + .35 * np.sin(8 * np.pi * f * t) * np.exp(-18 * t)) * np.minimum(1, t * 400)
    def pad(f, d): t = np.arange(int(d * SR)) / SR; return sum(np.sin(2 * np.pi * f * k * t + p) / k for k, p in ((1, 0), (1.004, 1), (2, 2))) * np.minimum(1, t / .6) * np.minimum(1, (d - t) / .6)
    kick = lambda: (lambda t: np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-22 * t)))) * np.exp(-9 * t))(np.arange(int(.35 * SR)) / SR)
    shake = lambda: np.diff(rng.standard_normal(int(.07 * SR) + 1)) * np.exp(-60 * np.arange(int(.07 * SR)) / SR)
    beat = 60 / int(rng.integers(98, 112)); up = 2 ** (int(rng.integers(-3, 4)) / 12)
    sets = [[(220, 261.6, 329.6), (174.6, 220, 261.6), (261.6, 329.6, 392), (196, 246.9, 293.7)], [(261.6, 329.6, 392), (196, 246.9, 293.7), (220, 261.6, 329.6), (174.6, 220, 261.6)], [(174.6, 220, 261.6), (196, 246.9, 293.7), (164.8, 196, 246.9), (220, 261.6, 329.6)]]
    chords = [tuple(f * up for f in c) for c in sets[seed % 3]]; b = 0
    while b * beat < ep["total"] - .5:
        c, t = chords[b // 4 % 4], b * beat
        if b % 4 == 0:
            for f in c: add(t, pad(f / 2, 4 * beat + .5), .035)
        for h, i in ((0, 0), (.5, 1 + b % 2)): add(t + h * beat, pluck(c[i] * 2), .1)
        if b >= 12: add(t, kick(), .32 if b % 2 == 0 else .16); add(t + beat / 2, shake(), .035)
        b += 1
    for s in ep["script"]:
        if s.get("hit"):
            for i, f in enumerate((523.25, 659.25, 783.99, 1046.5)): add(s["t0"] + s["talk"] * (.78 if s.get("scene") == "reveal" else .6) + i * .08, pluck(f * up, 1.2), .22)
    a[-int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR))
    return a


# ---------- the scene at the bottom: it grows with the years ----------
@lru_cache(None)
def backdrop(cat):
    y = np.linspace(0, 1, H)[:, None]; c = np.array(rgb(LOOK[cat][0])) * (1 - y) + np.array(rgb(LOOK[cat][1])) * y
    return Image.fromarray(np.repeat(c[:, None, :], W, 1).astype("uint8"))

SPOTS = (lambda r: sorted((r.random() ** .8, r.uniform(-20, W + 20), r.random(), r.random(), int(r.integers(0, 3))) for _ in range(120)))(np.random.default_rng(11))
def blend(a, b, k): return tuple(int(p + (q - p) * k) for p, q in zip(rgb(a), rgb(b)))

@lru_cache(None)
def thing(cat, kind, h, shade):
    n, f = LOOK[cat][4], LOOK[cat][5]; g = blend(f, n, shade / 8); g2 = tuple(int(v * .78) for v in g); w = int(h * .72); im = Image.new("RGBA", (w * 2, h * 2)); d = ImageDraw.Draw(im)
    if cat == "people":                                    # houses with lights
        d.rectangle((w * .35, h * .9, w * 1.65, h * 2), fill=g); d.polygon([(w * .2, h * .92), (w, h * .25), (w * 1.8, h * .92)], fill=g2)
        for x in (.55, 1.1): d.rectangle((w * x, h * 1.15, w * (x + .32), h * 1.45), fill=SUN)
    elif cat in ("tech", "money"):                         # towers
        top = (.05, .5, .9)[kind] * h; d.rectangle((w * .4, top, w * 1.6, h * 2), fill=g); d.rectangle((w * 1.2, top, w * 1.6, h * 2), fill=g2)
        for r in range(int((h * 2 - top) / (h * .22))):
            for x in (.52, .86): d.rectangle((w * x, top + h * (.1 + .22 * r), w * (x + .2), top + h * (.2 + .22 * r)), fill=SUN if (r * 3 + kind + int(x * 10)) % 4 else g2)
    elif cat == "food":                                    # plants with fruit
        d.line((w, h * 2, w, h * .5), fill="#4F6B1E", width=max(2, int(h * .08)))
        for k in range(4):
            y = h * (.6 + .32 * k); d.ellipse((w * .3, y, w, y + h * .3), fill=g); d.ellipse((w, y - h * .1, w * 1.7, y + h * .2), fill=g2)
        d.ellipse((w * .72, h * .2, w * 1.28, h * .62), fill=("#E8503A", "#FFC83D", "#D9772B")[kind])
    elif cat == "nature":
        d.rectangle((w - h * .05, h * 1.4, w + h * .05, h * 2), fill="#3E2C20")
        if kind:
            for k in range(3):
                y0, hw = h * (.02 + .42 * k), h * (.3 + .13 * k); d.polygon([(w, y0), (w - hw, y0 + h * .82), (w + hw, y0 + h * .82)], fill=g); d.polygon([(w, y0), (w, y0 + h * .82), (w + hw, y0 + h * .82)], fill=g2)
        else: d.ellipse((w - h * .55, h * .1, w + h * .55, h * 1.6), fill=g2); d.ellipse((w - h * .55, h * .1, w + h * .35, h * 1.35), fill=g)
    return im.resize((w, h), Image.LANCZOS)

def scenery(im, cat, grow, t):
    d = ImageDraw.Draw(im); far, near = LOOK[cat][5], LOOK[cat][4]
    d.ellipse((-300, 1640, W + 300, 2300), fill=blend(LOOK[cat][1], far, .45))
    if cat == "sport":                                     # a crowd that fills up, and a ball
        for dep, x, r1, when, kind in SPOTS:
            for q in range(3):
                g = pop((grow * 1.25 - (when + q * .31) % 1) / .16)
                if g > .05:
                    xx, y = (x + q * 377) % (W + 40) - 20, 1625 + dep * 190 - 14 * abs(math.sin(t * 5 + x + q)); s = (13 + 13 * dep) * g; c = ("#F6F5EC", "#FFC83D", "#F08A5D")[(kind + q) % 3]
                    d.rounded_rectangle((xx - s, y + s * .8, xx + s, y + s * 3), int(s * .7), fill=blend(far, c, .35 + .5 * dep)); d.ellipse((xx - s * .7, y - s * .7, xx + s * .7, y + s * .7), fill=blend(far, "#E9B58B", .5 + .5 * dep))
        d.rectangle((0, 1868, W, H), fill=near); x, y = (t * 190) % (W + 200) - 100, 1846 - 120 * abs(math.sin(t * 2.6)); d.ellipse((x - 34, y - 34, x + 34, y + 34), fill="white")
        for k in range(5): an = t * 3 + k * 1.257; d.ellipse((x + 20 * math.cos(an) - 8, y + 20 * math.sin(an) - 8, x + 20 * math.cos(an) + 8, y + 20 * math.sin(an) + 8), fill=INK)
        return
    if cat == "energy":                                    # wind turbines, a sun, solar panels
        s = 74; y = 1730 - 75 * grow; d.ellipse((880 - s, y - s, 880 + s, y + s), fill=SUN); d.ellipse((-300, 1690, W + 300, 2300), fill=blend(LOOK[cat][1], far, .6))
        for dep, x, r1, when, kind in SPOTS[::5]:
            g = pop((grow * 1.25 - when) / .16)
            if g <= .05: continue
            y, h, c = 1700 + dep * 200, (90 + 130 * dep) * g, blend(far, near, .35 + .65 * dep)
            if kind == 2 and dep > .4: d.polygon([(x - h * .6, y), (x + h * .3, y), (x + h * .6, y - h * .4), (x - h * .3, y - h * .4)], fill="#16305E", outline=c); d.line((x, y, x + h * .15, y - h * .4), fill=c, width=2); continue
            d.line((x, y, x, y - h), fill=c, width=max(2, int(h * .05)))
            for k in range(3): an = t * (1.6 + r1) + x + k * 2.094; d.line((x, y - h, x + h * .5 * math.cos(an), y - h + h * .5 * math.sin(an)), fill=c, width=max(2, int(h * .045)))
        return
    for dep, x, r1, when, kind in SPOTS:
        g = pop((grow * 1.25 - when) / .16)
        if g > .05:
            hh = int((.5 + .8 * dep) * (.8 + .4 * r1) * 120 * g / 4) * 4 + 4; sp = thing(cat, kind, hh, int(dep * 8)); sway = 2.5 * math.sin(t * 1.3 + x) if cat in ("nature", "food") else 0
            im.paste(sp, (int(x - sp.width / 2 + sway), int(1580 + dep * 330 - hh)), sp)


# ---------- pictures ----------
def caption(im, txt, age):
    f = fit(txt, "Big", 74, 900); d = ImageDraw.Draw(im); y = 1392 - 12 * (1 - pop(age / .16)); w = d.textlength(txt, font=f)
    d.rounded_rectangle((W / 2 - w / 2 - 34, y - 62, W / 2 + w / 2 + 34, y + 62), 34, fill=PAPER); d.text((W / 2, y + 2), txt, font=f, fill=INK, anchor="mm")

def footer(im, ep):
    d = ImageDraw.Draw(im); c = LOOK[ep["cat"]][3]; d.text((W / 2, 1492), f"Source: {ep['source']}", font=fit(f"Source: {ep['source']}", "Text", 32, 980), fill=PAPER, anchor="mm")
    s = (ep["note"] + ". " if ep["note"] else "") + ep["small"]; d.text((W / 2, 1534), s, font=fit(s, "Text", 27, 1000), fill=c, anchor="mm")

def smooth(a, s=5):
    k = np.exp(-.5 * (np.arange(-14, 15) / s) ** 2); return np.convolve(np.pad(a, 14, mode="edge"), k / k.sum(), "valid")

def timeline(ep):
    Y, n = np.array(ep["years"]), int(ep["total"] * FPS) + 2; pos, prev = np.zeros(n), 0.
    for s in ep["script"]:
        a, b, to = int(s["t0"] * FPS), int(s["t1"] * FPS), s.get("to", prev); m = len(pos[a:b + 1])
        pos[a:b + 1] = prev + (to - prev) * np.clip(np.linspace(0, 1.04, b - a + 1)[:m], 0, 1); prev = to
    pos[b:] = prev; C = list(ep["data"]); M = []
    for c in C:
        v = ep["data"][c]; ok = [i for i, x in enumerate(v) if x is not None]
        M.append(np.where(pos < ok[0], -1e15, np.interp(pos, ok, [v[i] for i in ok])))
    first = np.array([next((x for x in ep["data"][c][1:] if x is not None), 0) for c in C]); M = np.array(M); big = max(1e-9, float(M.max()))
    R = (-(M + (first.argsort().argsort() * 1e-9 * big)[:, None])).argsort(0).argsort(0).astype(float)
    return dict(pos=pos, C=C, M=M, P=np.array([smooth(r) for r in R]), top=smooth(M.max(0)), year=np.array([int(Y[0] + p + 1e-6) for p in pos]))

def heading(im, ep):
    d = ImageDraw.Draw(im); d.text((60, 178), ep["head"], font=fit(ep["head"], "Big", 84, W - 120), fill=PAPER, anchor="ls"); d.text((62, 232), ep["unit"], font=fit(ep["unit"], "Text", 35, W - 120), fill=LOOK[ep["cat"]][3], anchor="ls")

def race(im, ep, S, i, s, t):
    heading(im, ep); d = ImageDraw.Draw(im); L_ = LOOK[ep["cat"]]; C, M, P, top = S["C"], S["M"], S["P"], S["top"]
    d.text((W - 48, 1262), str(S["year"][i]), font=font("Big", 250), fill=L_[2], anchor="rs")
    x0, x1, y0, step = 60, 930, 318, 97; light = s.get("light"); k = clamp((t - s["t0"]) / .3) if light else 0; low = blend(L_[0], L_[1], .4)
    for j in sorted(range(len(C)), key=lambda j: -P[j][i]):
        c, p, v = C[j], P[j][i], M[j][i]
        last = ep["show"] - .3
        if p > last or v < -1e14: continue
        v = max(0, v); y = y0 + p * step; a = clamp((last - p) / .5); dim = 1 - .62 * k * (c not in (light or [])); show = "?" if c == ep["hidden"] else c
        mix = lambda q: tuple(int(b + (x - b) * dim * a) for x, b in zip(q, low))
        L = x0 + 84 + (x1 - x0 - 84 - 170) * v / max(top[i], ep.get("floor", 1e-9)); d.rounded_rectangle((x0 + 40, y - 37, max(L, x0 + 100), y + 37), 18, fill=mix(color(show))); L = max(L, x0 + 100)
        paste(im, flag(show, 88), x0 + 42, y, 1, max(.35, dim) * a); n = "???" if show == "?" else ep["names"][c]; g = font("Big", 43); nw = d.textlength(n, font=g); inside = L - x0 - 112 > nw; tx = x0 + 100 if inside else L + 18
        d.text((tx, y + 1), n, font=g, fill=INK if inside else mix(rgb(PAPER)), anchor="lm"); d.text(((L if inside else tx + nw) + 18, y + 1), short(v, ep["fmt"]), font=g, fill=mix(rgb(SUN)), anchor="lm")
    if s.get("card"):
        c, at = s["card"], s["at"]; q = pop((t - s["t0"] - .5) / .3)
        if q > .05:
            v = ep["data"][c][at]; o = Image.new("RGBA", (900, 360)); e = ImageDraw.Draw(o); e.rounded_rectangle((0, 0, 899, 359), 48, fill=PAPER); f = flag(c, 190); o.paste(f, (50, 85), f)
            e.text((280, 124), ep["names"][c], font=fit(ep["names"][c], "Big", 84, 580), fill=INK, anchor="lm"); r = 1 + sum(1 for x in ep["data"].values() if x[at] is not None and x[at] > v)
            e.text((280, 236), f"number {r}", font=font("Big", 80), fill=BAD, anchor="lm"); e.text((300 + e.textlength(f"number {r}", font=font("Big", 80)), 244), f"in {ep['years'][at]}", font=font("Text", 42), fill="#4A625B", anchor="lm"); paste(im, o, W / 2, 800, q)

def duel(im, ep, S, i, s, t):
    heading(im, ep); d = ImageDraw.Draw(im); L_ = LOOK[ep["cat"]]; a, b = ep["script"][0]["duo"]; Y, pos = ep["years"], S["pos"][i]; X0, X1, T, B = 90, 800, 340, 1180
    d.text((W - 48, 1300), str(S["year"][i]), font=font("Big", 200), fill=L_[2], anchor="rs"); D = {c: ep["base"][c] for c in (a, b)}
    now = max(np.interp(pos, range(len(Y)), D[c]) for c in D); hi = max(now, max(D[a][0], D[b][0])) * 1.12; at = lambda p, v: (X0 + (X1 - X0) * (p / max(pos, 2.)), B - (B - T) * v / hi)
    for k in range(5): y = B - (B - T) * k / 4; d.line((X0, y, W - 60, y), fill=L_[2], width=2)
    cols = {a: color(a), b: color(b)}
    if sum(abs(p - q) for p, q in zip(cols[a], cols[b])) < 130: cols[b] = rgb(SUN) if sum(abs(p - q) for p, q in zip(cols[a], rgb(SUN))) > 130 else rgb("#7FD6FF")
    ends = {}
    for c in (b, a):
        pts = [at(k, D[c][k]) for k in range(int(pos) + 1)] + [at(pos, np.interp(pos, range(len(Y)), D[c]))]
        if len(pts) > 1: d.line(pts, fill=cols[c], width=16, joint="curve")
        ends[c] = pts[-1]
    ya, yb = ends[a][1], ends[b][1]
    if abs(ya - yb) < 128: m = (ya + yb) / 2; ya, yb = (m - 64, m + 64) if ya <= yb else (m + 64, m - 64)
    for c, y in ((b, yb), (a, ya)):
        x = ends[c][0]; paste(im, flag(c, 120), x, y); f = fit(short(np.interp(pos, range(len(Y)), D[c]), ep["level"]), "Big", 58, W - x - 80); d.text((x + 72, y - 14), short(np.interp(pos, range(len(Y)), D[c]), ep["level"]), font=f, fill=SUN, anchor="lm"); d.text((x + 72, y + 34), ep["names"][c], font=fit(ep["names"][c], "Text", 34, W - x - 84), fill=PAPER, anchor="lm")

def hook(im, ep, S, t):
    d = ImageDraw.Draw(im); s = ep["script"][0]
    if s.get("duo"):
        a, b = s["duo"]; d.text((W / 2, 230), "Same start.", font=font("Big", 140), fill=PAPER, anchor="mm"); d.text((W / 2, 385), "Who wins?", font=font("Big", 160), fill=SUN, anchor="mm")
        for k, c in enumerate((a, b)):
            x = W / 2 + (k * 2 - 1) * 265; paste(im, flag(c, 420), x, 800, pop((t + .3) / .35) * (1 + .03 * math.sin(t * 5 + k * 3))); d.text((x, 1070), ep["names"][c], font=fit(ep["names"][c], "Big", 74, 480), fill=PAPER, anchor="mm")
        d.ellipse((W / 2 - 74, 726, W / 2 + 74, 874), fill=SUN); d.text((W / 2, 802), "VS", font=font("Big", 78), fill=INK, anchor="mm"); return
    a, b = ("Guess the", "country!") if ep["hidden"] else ep["big"]
    d.text((W / 2, 230), a, font=fit(a, "Big", 140, 960), fill=PAPER, anchor="mm"); d.text((W / 2, 385), b, font=fit(b, "Big", 160, 980), fill=SUN, anchor="mm")
    C = [c for c in ep["top"] if c != ep["hidden"]][:8 if ep["hidden"] else 9]; C = sorted(C, key=lambda c: ep["names"][c])      # in ABC order, so the answer is not given away
    if ep["hidden"]: C.insert(4, "?")
    lit = 4 if ep["hidden"] else int(t * 5) % 9
    for i, c in enumerate(C):
        x, y = W / 2 + (i % 3 - 1) * 270, 640 + i // 3 * 250; s = pop((t + .25 - i * .035) / .3) * (1 + .06 * math.sin(t * 7) if c == "?" else 1)
        if i == lit: d.ellipse((x - 122 * s, y - 122 * s, x + 122 * s, y + 122 * s), fill=SUN)
        paste(im, flag(c, 212), x, y, s)

def values(ep, s): b = ep["base"][s["who"]]; return b[s["i"]], b[-1], ep["years"][s["i"]], ep["years"][-1]

def tiles(im, ep, s, t):
    d = ImageDraw.Draw(im); L_ = LOOK[ep["cat"]]; a, b, ya, yb = values(ep, s); u = t - s["t0"]; go = ease((u - s["talk"] * .5) / 1.1); v = a + (b - a) * go; c = s["who"]
    paste(im, flag(c, 150), 150, 190, pop(u / .3)); d.text((250, 190), ep["names"][c], font=fit(ep["names"][c], "Big", 116, 760), fill=PAPER, anchor="lm")
    d.text((70, 372), str(ya if go < .5 else yb), font=font("Big", 92), fill=L_[3], anchor="lm"); d.text((W - 70, 372), short(v, "pct"), font=font("Big", 120), fill=SUN, anchor="rm"); dark = blend(L_[0], L_[1], .85)
    for k in range(100):
        n = (99 - k) // 10 * 10 + k % 10; x, y = 82 + n % 10 * 92, 462 + n // 10 * 84; q = clamp(v - k) if clamp(u * 160 - k) > 0 else 0; old = k < a; d.rounded_rectangle((x, y, x + 84, y + 76), 14, fill=dark)
        if q > .02:
            z = pop(q); d.rounded_rectangle((x + 42 * (1 - z), y + 38 * (1 - z), x + 42 + 42 * z, y + 38 + 38 * z), 14, fill=blend(L_[4], "#FFFFFF", .25) if old else SUN)
            if ep["cat"] in ("nature", "people", "food"): paste(im, thing(ep["cat"], (n * 7 + n // 10) % 3, 64, 2), x + 42, y + 40, z)

def stat(im, ep, s, t):
    d = ImageDraw.Draw(im); L_ = LOOK[ep["cat"]]; a, b, ya, yb = values(ep, s); u = t - s["t0"]; c = s["who"]; f = ep["level"]
    paste(im, flag(c, 150), 150, 190, pop(u / .3)); d.text((250, 190), ep["names"][c], font=fit(ep["names"][c], "Big", 116, 760), fill=PAPER, anchor="lm"); d.text((W / 2, 330), ep["unit"] if ep["level"] == ep["fmt"] else ep["note"].split(".")[0] or ep["unit"], font=fit(ep["unit"], "Text", 36, 940), fill=L_[3], anchor="mm")
    base, room, top = 1190, 640, max(a, b, 1e-9)
    for x, v, y, g, col in ((300, a, ya, ease(u / .7), blend(L_[4], "#FFFFFF", .2)), (780, b, yb, ease((u - s["talk"] * .45) / 1.1), rgb(SUN))):
        h = max(10, room * v / top * g); d.rounded_rectangle((x - 150, base - h, x + 150, base), 26 if h > 60 else 5, fill=col); d.text((x, base + 58), str(y), font=font("Big", 72), fill=PAPER, anchor="mm")
        if g > .02: d.text((x, base - h - 66), short(v * g if g < 1 else v, f), font=fit(short(v, f), "Big", 104, 440), fill=PAPER if x < 500 else SUN, anchor="mm")

def reveal(im, ep, s, t):
    d = ImageDraw.Draw(im); u = t - s["t0"]; when = s["talk"] * .74; c = s["who"]
    if u < when:
        d.text((W / 2, 260), "It is...", font=font("Big", 170), fill=PAPER, anchor="mm"); paste(im, flag("?", 520), W / 2, 760, 1 + .05 * math.sin(u * 14)); return
    q = pop((u - when) / .35); r = np.random.default_rng(3)
    for k in range(90):
        an, sp, z = r.uniform(0, 6.28), r.uniform(300, 1100), r.uniform(10, 24); v = u - when; x, y = W / 2 + math.cos(an) * sp * v ** .6, 760 + math.sin(an) * sp * v ** .6 + 260 * v * v
        if y < 1300: d.rectangle((x - z, y - z / 2, x + z, y + z / 2), fill=(SUN, PAPER, LOOK[ep["cat"]][4], "#F08A5D")[k % 4])
    paste(im, flag(c, 560), W / 2, 760, q); d.text((W / 2, 280), ep["names"][c], font=fit(ep["names"][c], "Big", 180, 980), fill=SUN, anchor="mm")

def end(im, ep, t):
    d = ImageDraw.Draw(im); d.text((W / 2, 500), "What do you think?", font=fit("What do you think?", "Big", 130, 980), fill=PAPER, anchor="mm"); o = Image.new("RGBA", (900, 250)); e = ImageDraw.Draw(o); e.rounded_rectangle((0, 0, 899, 249), 64, fill=SUN)
    e.text((450, 92), "21st Century Stats", font=font("Big", 88), fill=INK, anchor="mm"); e.text((450, 184), "New stories from real data, twice a week", font=font("Text", 41), fill=INK, anchor="mm"); paste(im, o, W / 2, 800, pop(t / .4))

def frame(ep, S, i):
    t = i / FPS; s = ([x for x in ep["script"] if x["t0"] <= t + .02] or ep["script"][:1])[-1]; im = backdrop(ep["cat"]).copy(); sc = s.get("scene")
    scenery(im, ep["cat"], .8 if sc == "hook" else .12 + .88 * S["pos"][i] / (len(ep["years"]) - 1), t)
    if sc == "hook": hook(im, ep, S, t)
    elif sc in ("tiles", "stat", "reveal"): globals()[sc](im, ep, s, t)
    elif sc == "end": end(im, ep, t - s["t0"])
    elif ep["kind"] == "duel": duel(im, ep, S, i, s, t)
    else: race(im, ep, S, i, s, t)
    if sc not in ("hook", "end", "reveal"): footer(im, ep)
    c = [x for x in s["ch"] if x[0] <= t]
    if c and t < s["t0"] + s["talk"] + .35 and not (sc == "reveal" and t - s["t0"] > s["talk"] * .7): caption(im, c[-1][1], t - c[-1][0])
    return im

def prepare(ep, seed=1):
    v = voice(ep)
    for s in ep["script"]: s["ch"] = chunks(s)
    if ep["fmt"] in ("pts", "add1"): ep["floor"] = max(ep["data"][ep["top"][0]][-1] * .08, 1e-9)
    paint(ep["top"] + [c for c in ep["data"] if c not in ep["top"]])
    m = music(ep, seed); m *= 1 - .6 * np.clip(np.convolve(np.abs(v), np.ones(4800) / 4800, "same") * 14, 0, 1)
    return timeline(ep), np.tanh((v * .95 / np.abs(v).max() + m) * 1.05) * .93

JOB: tuple = ()
def one(i): return frame(*JOB, i).tobytes()

def make(ep: dict, out: str, seed: int = 1, looks: list | None = None) -> float:
    global JOB
    S, x = prepare(ep, seed); JOB = (ep, S)
    if looks:
        for q in looks: frame(ep, S, min(int(q * ep["total"] * FPS), len(S["pos"]) - 2)).save(f"{out}-{q:.2f}.png")
        return ep["total"]
    wav = out + ".wav"
    with wave.open(wav, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32000).astype("<i2").tobytes())
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    with mp.get_context("fork").Pool(os.cpu_count() or 2) as pool:
        for b in pool.imap(one, range(int(ep["total"] * FPS)), 8): p.stdin.write(b)
    p.stdin.close()
    if p.wait(): raise RuntimeError("ffmpeg failed")
    os.remove(wav)
    return ep["total"]
