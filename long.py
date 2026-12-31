"""The long video, twice a month: one country, its twin in time, and what happened next. Horizontal, about five minutes.
Every number comes from the World Bank file of the Time Twin project (github.com/Nishani53/time-twin). Every sentence is filled in by code.

python long.py preview np      make long.mp4 for Nepal (np), nothing is uploaded
python long.py check           write the scripts of the next 24 videos to long-report.txt
python long.py post            make the next one and upload it to YouTube (LONG = private, on or off; if it is not set: private)
"""
from __future__ import annotations
import io, json, math, os, random, subprocess, sys, wave, zipfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent
TT = Path(os.environ.get("TIME_TWIN", HERE / "time-twin"))
sys.path.append(str(TT))
import twin                                                        # noqa: E402  the matching itself lives in the other project
from story import speech, words                                    # noqa: E402

W, H, FPS, SR = 1920, 1080, 30, 24000
LANDS = json.loads((TT / "countries.json").read_text(encoding="utf-8")); N = {k: v["name"] for k, v in LANDS.items()}
RAW = twin.read(TT / "data" / "worldbank.csv"); WORLD = twin.World(RAW); S = WORLD.series
QUIET = {"kp", "il", "ru", "ua", "ir", "sy", "ye", "af", "sd", "ss", "mm", "iq", "ly", "by", "cu", "ve"}      # no politics: never the subject, never the twin
APART = [{"in", "pk"}, {"cn", "us"}, {"am", "az"}, {"gr", "tr"}, {"tr", "cy"}, {"rs", "hr"}, {"rs", "ba"}, {"hr", "ba"}, {"et", "er"}, {"dz", "ma"}, {"cn", "jp"}, {"kr", "jp"}]      # neighbors with a hard history: never together
FIRST = ["np", "ph", "ke", "id", "et", "mx", "bd", "vn", "gh", "br", "eg", "pl", "tz", "ma", "in", "tr", "pe", "lk", "th", "za", "ng", "co", "ug", "pk", "my", "rw", "ro", "uz", "cl", "sn", "dz", "kh", "us", "jp", "kr", "gb", "de", "fr", "it", "es", "cn"]
THE = {"us", "gb", "ae", "nl", "ph", "do", "cf", "cd", "cg", "gm", "bs", "mv", "km", "sb"}
the = lambda c: ("the " if c in THE else "") + N[c]
The = lambda c: the(c)[0].upper() + the(c)[1:]
LABEL = {"income": "Income per person", "life": "Life expectancy", "children": "Children per woman", "childdeath": "Child deaths before age 5", "farm": "Farming, share of the economy", "young": "People under 15", "old": "People 65 and older"}
SHORT = {"income": "income", "life": "life expectancy", "children": "children per woman", "childdeath": "child deaths", "farm": "farming", "young": "the share of young people", "old": "the share of older people"}
def show(m, v): return {"income": f"${v:,.0f}", "life": f"{v:.1f} years", "children": f"{v:.1f}", "childdeath": f"{v:.0f} in 1,000"}.get(m, f"{v:.1f}%")
def said(m, v): return {"income": words(v, "usd"), "life": f"{v:.0f} years", "children": f"{v:.1f}", "childdeath": f"{v:.0f} in every 1,000 children"}.get(m, f"{v:.0f}%")
def times(r): return f"{r:.1f}".removesuffix(".0") + " times"


# ---------- photos ----------
# photos.txt was chosen by eye: famous and beautiful places, no politics. Only public domain, CC0 and CC BY; the license is checked again before every video.
PICS: dict = {}
for _l in (HERE / "photos.txt").read_text(encoding="utf-8").splitlines():
    if _l.count("|") == 2: _c, _n, _f = _l.split("|"); PICS.setdefault(_c, []).append((_n, _f))
WAITS = (3, 10, 30, 60, 0)
CACHE = Path(os.environ.get("PHOTO_CACHE", HERE / "photo-cache")); READY: dict = {}
has = lambda c: c in PICS
FREE = __import__("re").compile(r"^(CC BY \d(\.\d)?( [a-z]{2})?|CC0.*|Public domain|No restrictions.*)$", __import__("re").I)

def fetch(c: str, i: int):
    """one photo and its credit; None if Wikimedia does not answer or the license is not free enough"""
    import re, time, html, requests
    name, file = PICS[c][i]; jpg, note = CACHE / f"{c}-{i}.jpg", CACHE / f"{c}-{i}.json"; CACHE.mkdir(exist_ok=True)
    if jpg.exists() and note.exists(): return json.loads(note.read_text(encoding="utf-8"))
    ua = {"User-Agent": "21stCenturyStats/1.0 (https://github.com/Nishani53/21st-century-stats) python-requests/2"}
    def get(url, **k):
        for w in WAITS:
            try:
                q = requests.get(url, headers=ua, timeout=90, **k)
                if q.status_code == 200: return q
            except requests.RequestException: pass
            time.sleep(w)
        raise OSError("no answer")
    try:
        j = get("https://commons.wikimedia.org/w/api.php", params=dict(action="query", format="json", titles="File:" + file, prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=2560, iiextmetadatafilter="LicenseShortName|Artist")).json()
        q = next(iter(j["query"]["pages"].values()))["imageinfo"][0]; plain = lambda k: html.unescape(re.sub(r"<[^>]+>", "", str(q["extmetadata"].get(k, {}).get("value", "")))).strip()
        if not FREE.match(plain("LicenseShortName")): print(f"  photo left out, license is {plain('LicenseShortName')}: {file}"); return None
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(get(q["thumburl"]).content))).convert("RGB"); im.thumbnail((2560, 2560)); im.save(jpg, quality=92); time.sleep(1.5)
        by = re.sub(r"\s+", " ", re.sub(r" from .*|\(.*|https?://.*", "", plain("Artist"))).strip()[:40] or "see link"
        d = dict(name=name, by=by, license=plain("LicenseShortName"), page=q["descriptionurl"].split("?")[0]); note.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8"); return d
    except (OSError, KeyError, StopIteration, ValueError) as e: print(f"  photo left out: {file} ({type(e).__name__})"); return None

def collect(ep):
    """download what this video needs"""
    want = {ep["c"]: 4, ep["k"]: 3}
    for _, k, _y in ep["best"]: want.setdefault(k, 1)
    for s in ep["script"]:
        for x in s.get("hops", []) + s.get("like", []): want[x[1]] = max(want.get(x[1], 1), 2 if x[1] in [b[1] for b in ep["best"]] else 1)          # seen before in this video: a second photo
    for c, n in want.items():
        for i in range(len(PICS.get(c, []))):
            if len(READY.setdefault(c, [])) >= n: break
            d = fetch(c, i)
            if d: READY[c].append(dict(d, path=str(CACHE / f"{c}-{i}.jpg")))
    print("photos:", sum(map(len, READY.values())), "for", sum(bool(v) for v in READY.values()), "countries; none for", [c for c in want if not READY.get(c)])


# ---------- the story ----------
@lru_cache(None)
def own(c, m): return sorted((y, v[m]) for y, v in RAW[c].items() if m in v)          # only real numbers, with their real years

def good(c) -> bool:
    if c in QUIET or c not in WORLD.latest: return False
    d, k, y = WORLD.twins(c)[0]
    return d < .25 and k not in QUIET and {c, k} not in APART and max(S[k]["life"]) - y >= 14

def order(done: list) -> list:
    rest = sorted((c for c in WORLD.latest if c not in FIRST), key=lambda c: -WORLD.people[c])
    return [c for c in FIRST + rest if good(c) and c not in done]

def tell(c: str, seed: int = 1) -> dict:
    rnd = random.Random(seed * 1000 + sum(map(ord, c))); pick = rnd.choice
    now = WORLD.latest[c]; best = WORLD.twins(c); d, k, y = best[0]; me = {m: S[c][m][now] for m in twin.NAMES}; it = {m: S[k][m][y] for m in twin.NAMES}
    A, B, out, full = the(c), the(k), [], len(WORLD.keys)
    def add(scene, say, **x): out.append(dict(scene=scene, say=say, speak=speech(say), **x))
    old = int((WORLD.usable & (WORLD.year <= now - twin.GAP) & (WORLD.land != c)).sum())
    # 1. the question
    add("hook", pick([f"If you looked for {A} of today somewhere in the past, where would you find it?", f"Somewhere in the past, there was a country that looked very much like {A} today.", f"What if {A} of today already existed once, in another country, many years ago?"]))
    add("hook", f"Not in its own past. In the past of another country." if out[0]["say"].startswith("If you looked") else "Not the same people, and not the same culture. But the same numbers.")
    add("hook", f"We compared {A} with almost every country, in every year since 1960. That is more than {old // 100 * 100:,} snapshots of the world.")
    add("hook", "One of them is a very close match. And we know what happened there next.", gap=.6)
    add("title", f"This is the story of {A} and its twin in time.", gap=.9, hit=True)
    if has(c): add("tour", pick([f"First, meet {A} as it is today.", f"This is {A} today."]), who=c, gap=4.4, first=1)
    # 2. its own journey
    L = own(c, "life"); a, b = L[0], L[-1]; span = b[0] - a[0]
    add("journey", pick([f"But how did {A} get here?", f"But {A} did not always look like this."]) , m="life", chapter=f"How {A} got here", part="life")
    if b[1] - a[1] >= 3:
        add("journey", f"In {a[0]}, a child born in {A} could expect to live {a[1]:.0f} years. Now it is {b[1]:.0f}.", m="life", part="life")
        g = (b[1] - a[1]) / span
        add("journey", f"That is {b[1] - a[1]:.0f} more years of life. " + ("In other words, almost half a year of extra life for every year that passed." if .43 <= g < .5 else "In other words, about half a year of extra life for every year that passed." if .5 <= g < .58 else f"In other words, about {g * 12:.0f} extra months of life for every year that passed."), m="life", part="life")
    else: add("journey", f"In {a[0]}, a child born in {A} could expect to live {a[1]:.0f} years. The newest number is {b[1]:.0f}.", m="life", part="life")
    D = own(c, "childdeath"); p, q = 100 - D[0][1] / 10, 100 - D[-1][1] / 10
    if q - p >= 3: add("journey", f"In {D[0][0]}, about {p:.0f} of every 100 children lived to see their fifth birthday. " + (f"Today it is more than {math.floor(q)}." if q - math.floor(q) > .05 else f"Today it is {q:.0f}."), m="childdeath", part="childdeath")
    F = own(c, "children")
    add("journey", f"Families changed too. In {F[0][0]}, women had {F[0][1]:.1f} children on average. Now it is {F[-1][1]:.1f}." if F[0][1] - F[-1][1] > .5 else f"Family size is close to where it was: {F[0][1]:.1f} children per woman in {F[0][0]}, and {F[-1][1]:.1f} now.", m="children", part="children")
    I = own(c, "income"); r = I[-1][1] / I[0][1]
    add("journey", f"And income? With inflation taken out, the average was {words(I[0][1], 'usd')} per person in {I[0][0]}. In {I[-1][0]}, it was {words(I[-1][1], 'usd')}.", m="income", part="income")
    add("journey", f"That is {times(r)} as much." if r >= 1.5 else f"That is {100 * (r - 1):.0f}% more." if r > 1.05 else "So on average, income has hardly grown." if r > .95 else "So on average, income is lower than it was then.", m="income", part="income", gap=.7)
    # 3. the search
    add("seven", f"So how do you find a twin? You describe every country with the same seven numbers.", chapter="How to find a twin")
    add("seven", "Income. Life expectancy. Children per woman. Child deaths. Farming. And the shares of young and older people.")
    add("seven", pick(["We left out phones and the internet, because nobody had them in 1970.", "Phones and the internet do not count, because in 1970 nobody had them."]), gap=.6)
    add("cloud", f"Now put every country, in every year, on one picture. Each dot is one country in one year.", phase=0, chapter="The search")
    add("cloud", f"Further right means richer. Higher up means longer lives. And this is {A} today.", phase=1)
    add("cloud", f"We only want the past, so everything from the last {twin.GAP} years goes away.", phase=2)
    add("cloud", f"Now we throw away the dots that are too different, using all seven numbers. Until only a few countries are left.", phase=3, gap=.7)
    names = [the(x[1]) for x in best]
    def gaps(kk, yy): z = np.abs(WORLD.points[WORLD.place[(c, now)]] - WORLD.points[WORLD.place[(kk, yy)]]); o = np.argsort(z); return SHORT[twin.NAMES[o[0]]], SHORT[twin.NAMES[o[-1]]]
    for n, w in ((4, "five"), (3, "four"), (2, "three"), (1, "two")):
        g1, g2 = gaps(*best[n][1:]); add("count", f"Number {w}: {names[n]}, in {best[n][2]}. " + [f"Very close in {g1}, less close in {g2}.", f"The best fit is {g1}. The weakest is {g2}.", f"Almost the same {g1}, but not the same {g2}.", f"Strong in {g1}, weaker in {g2}."][n - 1].replace("same the", "same"), n=n)
    add("count", "And the closest match of all...", n=1, gap=.8)
    add("reveal", f"{The(k)}, in {y}.", hit=True, gap=1.2)
    if has(k): add("tour", f"This is {B}.", who=k, gap=3.4, first=1)
    # 4. side by side
    z = np.abs((WORLD.scale([list(me.values())]) - WORLD.scale([list(it.values())]))[0] / WORLD.sd); near = [twin.NAMES[i] for i in np.argsort(z)]; far = near[-1]
    add("table", f"Look at them next to each other. {A[0].upper() + A[1:]} today, and {B} in {y}.", mark=None, chapter="Side by side")
    both = lambda m: f"about {said(m, me[m])} in both" if said(m, me[m]) == said(m, it[m]) else f"{said(m, me[m])}, and {said(m, it[m])}"
    m = near[0]; add("table", f"The closest number is {SHORT[m]}: {both(m)}.", mark=m)
    m = near[1]; add("table", f"Then {SHORT[m]}: {both(m)}.", mark=m)
    add("table", f"The biggest difference is {SHORT[far]}. In {A} it is {said(far, me[far])}. In {B} it was {said(far, it[far])}.", mark=far, gap=.7)
    # 5. what happened next
    I = [(p, v) for p, v in own(k, "income") if p >= y]; r = I[-1][1] / I[0][1]; n = I[-1][0] - y; down = [q[0] for p, q in zip(I, I[1:]) if q[1] < p[1]]
    add("next", f"Now the interesting part. We know the future of {B} in {y}, because it already happened.", m="income", chapter=f"What happened next in {B}")
    add("next", f"In {n} years, income per person went from {words(I[0][1], 'usd')} to {words(I[-1][1], 'usd')}. " + (f"That is {times(r)} as much." if r >= 1.5 else f"That is {100 * (r - 1):.0f}% more." if r > 1.05 else "So it hardly changed." if r > .95 else "So it went down."), m="income", hit=r >= 2)
    add("next", "And it did not fall in a single year." if not down else f"It was not a straight line. Income fell in {len(down)} of those {n} years." if len(down) > 1 else f"It fell in only one of those years: {down[0]}.", m="income")
    L = [(p, v) for p, v in own(k, "life") if p >= y]; dl = L[-1][1] - L[0][1]
    add("next", f"Life expectancy moved from {L[0][1]:.0f} to {L[-1][1]:.0f} years." if abs(dl) >= 1 else f"Life expectancy hardly moved. It was {L[0][1]:.0f} years, and it is {L[-1][1]:.0f} now.", m="life")
    Q = [(p, 100 - v / 10) for p, v in own(k, "childdeath") if p >= y]
    if Q[-1][1] - Q[0][1] > .4: add("next", f"In {y}, {Q[0][1]:.1f} of every 100 children lived to their fifth birthday. By {Q[-1][0]}, it was {Q[-1][1]:.1f}.", m="childdeath")
    F = [(p, v) for p, v in own(k, "children") if p >= y]; df = F[-1][1] - F[0][1]
    add("next", f"And families " + (f"became smaller, from {F[0][1]:.1f} to {F[-1][1]:.1f} children per woman." if df < -.15 else f"stayed about the same size, close to {F[-1][1]:.1f} children per woman." if df <= .15 else f"became a little larger, from {F[0][1]:.1f} to {F[-1][1]:.1f} children per woman."), m="children", gap=.7)
    add("care", f"So will {A} follow the same road? Nobody knows, and this video cannot tell you.", part=0, chapter="A mirror, not a crystal ball")
    add("care", "We tested the idea on the past. For life expectancy and family size, twins were a better guess than the world average.", part=1)
    add("care", "For income, they were worse. A similar past does not promise a similar future.", part=2, gap=.7)
    # 6. other years
    hops = [(q, *WORLD.twins(c, q, n=1)[0][1:]) for q in (1980, 1990, 2000, 2010) if (c, q) in WORLD.place]; hops = [h for h in hops if h[1] not in QUIET]
    if len(hops) >= 3:
        add("hops", f"There is one more surprise. {A[0].upper() + A[1:]} did not always have the same twin.", n=-1, chapter="A different twin every decade", hops=hops)
        for i, (q, kk, yy) in enumerate(hops): add("hops", (f"In {q}, it looked most like {the(kk)} of {yy}." if i == 0 else f"In {q}, like {the(kk)} of {yy}."), n=i, hops=hops, gap=1.7 if has(kk) else 0)
    # 7. the other side
    like = sorted((x[0], o, x[2]) for o in WORLD.latest if o != c and o not in QUIET for x in WORLD.twins(o) if x[1] == c and x[0] < twin.CLOSE)[:3]
    if like:
        add("flip", f"And it works in the other direction. Which countries today look like {A} did in the past?", n=-1, like=like, chapter=f"Who looks like {A} did?")
        for i, (_, o, yy) in enumerate(like): add("flip", f"{The(o)} today looks like {A} in {yy}." if i == 0 else f"{The(o)}, like {A} in {yy}.", n=i, like=like, gap=1.5 if has(o) else 0)
        add("flip", pick([f"For them, the story of {A} is what happened next.", f"So somewhere, {A} is the future that already happened."]), n=len(like) - 1, like=like, gap=.6)
    add("end", "Every country has a twin in time. You can find yours for free, with the link in the description.")
    add("end", "Tell me in the comments: which country should we do next?")
    title = pick([f"{N[c]} Today Looks Like {N[k]} in {y}. What Happened Next?", f"We Found {N[c]}'s Twin in Time: {N[k]}, {y}", f"If {N[c]} Were {N[k]} in {y}, This Is What Came Next"]) if seed > 1 else f"{N[c]} Today Looks Like {N[k]} in {y}. What Happened Next?"
    return dict(c=c, k=k, y=y, now=now, d=d, best=best, me=me, it=it, script=out, title=title, old=old, full=full)


# ---------- voice and music ----------
def voice(ep):
    from kokoro_onnx import Kokoro
    from video import VOICE
    v, t, parts = Kokoro(str(VOICE / "kokoro-v1.0.onnx"), str(VOICE / "voices-v1.0.bin")), .6, []
    for i, s in enumerate(ep["script"]):
        x, r = v.create(s["speak"], voice="af_heart", speed=1.0, lang="en-us"); on = np.flatnonzero(np.abs(x) > .01)
        if len(on) < SR * .2: raise RuntimeError("the voice stayed silent")
        x = x[max(0, on[0] - 400):on[-1] + 1500]; s["t0"], s["talk"] = t, len(x) / r; parts.append((t, x)); t += len(x) / r + .42 + s.get("gap", 0)
        if s.get("chapter"): s["t0"] -= .15
    ep["total"] = t + 4.5; a = np.zeros(int((ep["total"] + .1) * SR))
    for t, x in parts: i = int(t * SR); a[i:i + len(x)] += x
    return a

def group(ep):
    """sentences that share a scene"""
    G = []
    for s in ep["script"]:
        if not G or G[-1]["scene"] != s["scene"]: G.append(dict(scene=s["scene"], t0=s["t0"], items=[]))
        G[-1]["items"].append(s); s["g"] = len(G) - 1
    for a, b in zip(G, G[1:] + [dict(t0=ep["total"])]): a["t1"] = b["t0"]
    for a in G:
        for s, q in zip(a["items"], a["items"][1:] + [dict(t0=a["t1"])]): s["t1"] = q["t0"]
    return G

def music(ep, seed):
    import video
    a = np.zeros(int((ep["total"] + .1) * SR)); cuts = [0.] + [s["t0"] for s in ep["script"] if s.get("chapter")] + [ep["total"]]; blocks = [cuts[0]]
    for t in cuts[1:-1]:
        if t - blocks[-1] > 38: blocks.append(t)
    blocks.append(ep["total"])
    for i, (p, q) in enumerate(zip(blocks, blocks[1:])):                     # a new tune for every part of the story
        x = video.music(dict(total=q - p + 1.2, script=[dict(s, t0=s["t0"] - p, scene="") for s in ep["script"] if s.get("hit") and p <= s["t0"] < q]), seed + i); j = int(p * SR); x = x[:len(a) - j]; a[j:j + len(x)] += x
    return a

def chunks(s):
    ws, out, cur = s["say"].split(), [], []
    for i, w in enumerate(ws):
        cur.append(w); n = len(" ".join(cur)); left = len(" ".join(ws[i + 1:]))
        if (w[-1] in ".?!" and w != "...") or (n > 30 and w[-1] in ",:") or (n > 46 and left > 12): out.append(" ".join(cur)); cur = []
    if cur: out.append(" ".join(cur))
    n = [len(c) + 5 * sum(ch.isdigit() for ch in c) + (6 if c[-1] in ".?!" else 2) for c in out]; t, r = s["t0"], []
    for c, k in zip(out, n): r.append((t, c)); t += s["talk"] * k / sum(n)
    return r


# ---------- pictures ----------
import skia                                                        # noqa: E402
PAPER, INK, NOW, THEN, SOFT = 0xFFF6F5EC, 0xFF0D1F1B, 0xFFFFC145, 0xFF86D3F7, 0xFFB5CBC3
SKIN = [("#0F4A40", "#071F1C"), ("#1C3F7C", "#0A1836"), ("#5A2450", "#240C22"), ("#3A3A8C", "#131236"), ("#0E5563", "#05222A"), ("#6B3A1C", "#2A1408")]
clamp = lambda x, a=0., b=1.: max(a, min(b, x))
ease = lambda x: (lambda x: x * x * (3 - 2 * x))(clamp(x))
def out3(x): return 1 - (1 - clamp(x)) ** 3
def pop(x): x = clamp(x); return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2
def fade(c, a): return (int(clamp(a) * (c >> 24)) << 24) | (c & 0xFFFFFF)
hexa = lambda h: 0xFF000000 | int(h[1:], 16)

@lru_cache(None)
def face(name): return skia.Typeface.MakeFromFile(str(HERE / "fonts" / f"{name}.ttf"))
@lru_cache(None)
def font(name, size): f = skia.Font(face(name), size); f.setSubpixel(True); f.setEdging(skia.Font.Edging.kAntiAlias); return f
@lru_cache(20000)
def width(t, name, size): return font(name, size).measureText(t)
def fill(c, a=1.): return skia.Paint(AntiAlias=True, Color=fade(c, a))
def line(c, w, a=1.): return skia.Paint(AntiAlias=True, Color=fade(c, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)
def text(cv, t, x, y, size, c=PAPER, name="Text", at="l", room=9999, a=1.):
    while width(t, name, size) > room and size > 14: size -= 1
    w = width(t, name, size); cv.drawString(t, x - (0 if at == "l" else w / 2 if at == "m" else w), y, font(name, size), fill(c, a)); return w
def box(cv, x, y, w, h, r, c, a=1.): cv.drawRoundRect(skia.Rect.MakeXYWH(x, y, w, h), r, r, fill(c, a))

@lru_cache(None)
def flag(c):
    svg = zipfile.ZipFile(TT / "flags.zip").read(f"{c}.svg"); png = subprocess.run(["rsvg-convert", "-w", "420", "-h", "420"], input=svg, capture_output=True, check=True).stdout
    from PIL import Image
    return skia.Image.fromarray(np.array(Image.open(io.BytesIO(png)).convert("RGBA")), colorType=skia.kRGBA_8888_ColorType).withDefaultMipmaps()
def draw_flag(cv, c, x, y, r, a=1.):
    if r < 1 or a <= .01: return
    cv.drawCircle(x, y, r * 1.09, fill(0xFFFFFFFF, a)); cv.drawImageRect(flag(c), skia.Rect.MakeXYWH(x - r, y - r, 2 * r, 2 * r), skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear), skia.Paint(AntiAlias=True, Alphaf=clamp(a)))

@lru_cache(None)
def geo():
    M = json.loads((TT / "map.json").read_text()); import re
    def path(d):
        p = skia.Path()
        for op, x, y in re.findall(r"([MLZ])(?:(-?[\d.]+),(-?[\d.]+))?", d): p.moveTo(float(x), float(y)) if op == "M" else p.lineTo(float(x), float(y)) if op == "L" else p.close()
        return p
    return {k: path(v) for k, v in M["land"].items()}, path(M["other"]), M["spot"]
def atlas(cv, x, y, w, lit=(), a=1., land=0x33FFFFFF):
    P, rest, spot = geo(); cv.save(); cv.translate(x, y); cv.scale(w / 1000, w / 1000); cv.drawPath(rest, fill(land, a)); edge = line(0x66000000, .7, a)
    for k, p in P.items(): cv.drawPath(p, fill(land, a)); cv.drawPath(p, edge)
    for k, c, al in lit:
        if k in P: cv.drawPath(P[k], fill(c, al))
    cv.restore(); return lambda k: (x + spot[k][0] * w / 1000, y + spot[k][1] * w / 1000)
def arc(cv, p, q, u, c=0xFFFFFFFF, w=5.):
    far = math.hypot(q[0] - p[0], q[1] - p[1]); mid = ((p[0] + q[0]) / 2, min(p[1], q[1]) - min(260, 30 + far * .3)); pa = skia.Path(); pa.moveTo(*p); n = 60
    for i in range(1, int(n * clamp(u)) + 1): t = i / n; pa.lineTo(*((1 - t) ** 2 * p[j] + 2 * t * (1 - t) * mid[j] + t * t * q[j] for j in (0, 1)))
    cv.drawPath(pa, line(c, w))

def curve(pts):
    p = skia.Path(); p.moveTo(*pts[0])
    for q in pts[1:]: p.lineTo(*q)
    return p
def cutline(pts, x):
    """the part of a line up to x, with a clean end"""
    o = [p for p in pts if p[0] <= x]
    if not o: return []
    r = [p for p in pts if p[0] > x]
    if r: a, b = o[-1], r[0]; k = (x - a[0]) / (b[0] - a[0]); o.append((x, a[1] + (b[1] - a[1]) * k))
    return o
def nice(lo, hi, n=4):
    raw = (hi - lo) / n; p = 10 ** math.floor(math.log10(raw)); st = next(p * k for k in (1, 2, 2.5, 5, 10) if p * k >= raw); a = math.ceil(lo / st - 1e-9) * st; r = []
    while a <= hi + 1e-9: r.append(round(a, 6)); a += st
    return r

@lru_cache(None)
def photo(path):
    from PIL import Image
    return skia.Image.fromarray(np.array(Image.open(path).convert("RGBA")), colorType=skia.kRGBA_8888_ColorType).withDefaultMipmaps()
def shot(c, i=0): L = READY.get(c) or []; return L[i % len(L)] if L else None
def picture(cv, q, x, y, w, h, u, long=6., r=0, a=1., dim=0., name=True, small=False):
    """a photo that slowly moves, comes from grey to full color, and gets one sweep of light"""
    if not q or a <= .01: return
    im = photo(q["path"]); seed = sum(map(ord, q["path"])); k = clamp(u / long, 0, 1.6); z = 1.05 + .11 * (k if seed % 2 else 1 - min(k, 1)); sc = max(w / im.width(), h / im.height()) * z; iw, ih = im.width() * sc, im.height() * sc; dx, dy = [(1, 0), (-1, 0), (.7, .5), (-.7, .5)][seed % 4]
    px = x - (iw - w) * (.5 + .45 * dx * (k - .5)); py = y - (ih - h) * (.42 + .3 * dy * (k - .5)); px, py = min(x, max(px, x + w - iw)), min(y, max(py, y + h - ih)); cv.save(); cv.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r), True)
    g = ease(u / 1.1); s0 = .15 + .95 * g; b = 1 + .28 * (1 - g); R, G, B = .213 * (1 - s0), .715 * (1 - s0), .072 * (1 - s0); m = [(R + s0) * b, G * b, B * b, 0, 0, R * b, (G + s0) * b, B * b, 0, 0, R * b, G * b, (B + s0) * b, 0, 0, 0, 0, 0, 1, 0]
    pt = skia.Paint(AntiAlias=True, Alphaf=clamp(a)); pt.setColorFilter(skia.ColorFilters.Matrix(m)) if g < 1 else None; cv.drawImageRect(im, skia.Rect.MakeXYWH(px, py, iw, ih), skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear), pt)
    v = (u - .35) / .9
    if 0 < v < 1: c0 = x - w * .4 + w * 1.8 * v; cv.drawRect(skia.Rect.MakeXYWH(x, y, w, h), skia.Paint(Shader=skia.GradientShader.MakeLinear([(c0 - w * .16, y), (c0 + w * .16, y + h * .35)], [0x00FFFFFF, 0x4DFFFFFF, 0x00FFFFFF])))
    if dim: cv.drawRect(skia.Rect.MakeXYWH(x, y, w, h), fill(0xFF06120F, dim * a))
    if name:
        f = 34 if small else 56; cv.drawRect(skia.Rect.MakeXYWH(x, y + h - (150 if small else 420), w, 150 if small else 420), skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, y + h - (150 if small else 420)), (0, y + h)], [0x00000000, fade(0xD0000000, a)]))); o = out3((u - .5) / .5); base = y + h - (54 if small else 210)
        text(cv, q["name"], x + (28 if small else 110) - 30 * (1 - o), base, f, PAPER, "Big", room=w - 56, a=o * a); text(cv, "Photo: " + q["by"], x + (28 if small else 112), base + (30 if small else 44), 19 if small else 26, 0xFFD5DED9, room=w - 56, a=o * a)
    cv.restore()
def lens(cv, p, k, R=2300):
    """everything drawn after this is seen through a circle that opens at p"""
    q = skia.Path(); q.addCircle(p[0], p[1], max(1, R * ease(k))); cv.clipPath(q, True)
def ring(cv, p, k, R): cv.drawCircle(p[0], p[1], max(1, R * ease(k)), line(0xFFFFFFFF, 7)) if 0 < k < 1 else None

def s_tour(cv, ep, g, s, u, t):
    c = s["who"]; L = (READY.get(c) or [])[s.get("first", 0):] or READY.get(c) or []; dur = g["t1"] - g["t0"]
    if not L: atlas(cv, -100, 10, 2120, [(c, NOW if c == ep["c"] else THEN, 1)], a=.5); draw_flag(cv, c, W / 2, 380, 170); text(cv, N[c], W / 2, 720, 150, PAPER, "Big", "m"); return
    n = min(3, len(L)); each = dur / n; i = min(n - 1, int(u / each)); v = u - i * each; ctr = [(W / 2, H / 2), (W * .22, H * .7), (W * .8, H * .3)]
    picture(cv, L[i - 1], 0, 0, W, H, each + v, each) if i else atlas(cv, -100, 10, 2120, [(c, NOW if c == ep["c"] else THEN, 1)], a=.5)
    cv.save(); lens(cv, ctr[i], v / .8); picture(cv, L[i], 0, 0, W, H, v, each); cv.restore(); ring(cv, ctr[i], v / .8, 2300)
    cv.drawRect(skia.Rect.MakeXYWH(0, 0, W, 260), skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 0), (0, 260)], [0xB0000000, 0x00000000])))
    draw_flag(cv, c, W - 150, 130, 62); text(cv, N[c], W - 240, 152, 60, PAPER, "Big", "r")

def head(cv, t, u, sub=""):
    text(cv, t, 110, 128 - 14 * (1 - out3(u / .5)), 68, PAPER, "Big", room=1700, a=out3(u / .4))
    if sub: text(cv, sub, 112, 178, 32, SOFT, a=out3((u - .15) / .4), room=1700)
def source(cv, t="Source: World Bank, World Development Indicators"): text(cv, t, W - 60, H - 34, 24, SOFT, at="r")

def chart(cv, R, X, Y, ticks, fmt, years=(), a=1.):
    for v in ticks: yy = Y(v); cv.drawLine(R[0], yy, R[2], yy, line(0x26FFFFFF, 2, a)); text(cv, fmt(v), R[0] - 22, yy + 9, 26, SOFT, at="r", a=a)
    for v, t in years: text(cv, t, X(v), R[3] + 44, 26, SOFT, at="m", a=a)

@lru_cache(None)
def crowd(m, lo, hi, y0, y1, R):
    """every other country, as quiet lines behind"""
    rec = skia.PictureRecorder(); cv = rec.beginRecording(skia.Rect.MakeWH(W, H)); cv.clipRect(skia.Rect.MakeLTRB(R[0], R[1] - 4, R[2], R[3] + 4))
    for c in S:
        p = [(R[0] + (y - y0) / (y1 - y0) * (R[2] - R[0]), R[3] - (v - lo) / (hi - lo) * (R[3] - R[1])) for y, v in own(c, m) if y0 <= y <= y1]
        if len(p) > 5: cv.drawPath(curve(p), line(0xFFFFFFFF, 1.6, .075))
    return rec.finishRecordingAsPicture()


def s_hook(cv, ep, g, s, u, t):
    k = g["items"].index(s); v = t - s["t0"]; c = ep["c"]; w = 2050 + 60 * u; look = {}
    if k == 2:                                                      # the whole world lights up, country by country
        r = random.Random(4); ks = list(geo()[0]); r.shuffle(ks); n = int(len(ks) * clamp(v / max(1, s["talk"] - .4))); look = {x: 1 for x in ks[:n]}
    spot = atlas(cv, W / 2 - w / 2, 40 - 12 * u, w, [(x, 0xFF6FA595, .55) for x in look] + [(c, NOW, out3(u / .8) * (1 if k != 2 else .9))], a=.75)
    p = spot(c)
    if k == 2:
        n = int(ep["old"] // 100 * 100 * out3((v - .6) / 3)); box(cv, W / 2 - 480, 350, 960, 300, 40, INK, .82 * out3(v / .4)); text(cv, f"{n:,}+", W / 2, 520, 170, NOW, "Big", "m", a=out3(v / .4)); text(cv, "snapshots of the world, 1960 to today", W / 2, 598, 40, PAPER, at="m", a=out3((v - .3) / .4))
    elif k == 3: text(cv, "?", W / 2, 700, 560 * pop(v / .5), THEN, "Big", "m", a=out3(v / .3))
    else:
        cv.drawCircle(*p, 60 + 26 * ((u * .7) % 1), line(NOW, 5, 1 - (u * .7) % 1)); draw_flag(cv, c, *p, 58 * pop(u / .5))
        text(cv, N[c], p[0], p[1] + 142, 74, PAPER, "Big", "m", a=out3((u - .3) / .4))

def s_title(cv, ep, g, s, u, t):
    atlas(cv, -100, 10, 2120, a=.35)
    if shot(ep["c"]): cv.save(); lens(cv, (W / 2, 330), u / 1.0); picture(cv, shot(ep["c"]), 0, 0, W, H, u, 6, dim=.42, name=False); cv.restore(); ring(cv, (W / 2, 330), u / 1.0, 2300)
    draw_flag(cv, ep["c"], W / 2, 330, 150 * pop(u / .6))
    text(cv, N[ep["c"]], W / 2, 640, 180, NOW, "Big", "m", 1600, out3((u - .2) / .4)); text(cv, "and its twin in time", W / 2, 750, 76, PAPER, "Big", "m", a=out3((u - .5) / .5))

def s_journey(cv, ep, g, s, u, t):
    c, m = ep["c"], s["m"]; same = [x for x in g["items"] if x["part"] == s["part"]]; a, b = same[0]["t0"], same[-1]["t1"]; v = t - a
    pts = own(c, m); y0, y1 = 1960, max(p[0] for p in pts); vals = [p[1] for p in pts]; R = (250, 270, 1330, 850); lo, hi = {"life": (20, 90), "children": (0, 8.5), "childdeath": (0, 360)}.get(m, (0, max(vals) * 1.12))
    if m == "childdeath": hi = max(200, max(vals) * 1.1)
    X = lambda y: R[0] + (y - y0) / (y1 - y0) * (R[2] - R[0]); Y = lambda q: R[3] - (q - lo) / (hi - lo) * (R[3] - R[1])
    head(cv, g["items"][0]["chapter"], u, ""); text(cv, {"childdeath": "Children who die before age 5, of every 1,000", "income": "Income per person, inflation taken out (2015 US$)"}.get(m, LABEL[m]), 112, 184, 36, NOW, a=out3(v / .4), room=1500)
    chart(cv, R, X, Y, nice(lo, hi), lambda q: f"${q:,.0f}" if m == "income" else f"{q:g}", [(q, str(q)) for q in range(1960, y1 + 1, 10)], out3(v / .4)); cv.drawPicture(crowd(m, lo, hi, y0, y1, R))
    x = R[0] + (R[2] - R[0]) * ease((v - .5) / max(2.5, (b - a) * .72)); L = cutline([(X(p), Y(q)) for p, q in pts], x)
    if L:
        cv.drawPath(curve(L), line(NOW, 9)); draw_flag(cv, c, *L[-1], 34); yr = y0 + (L[-1][0] - R[0]) / (R[2] - R[0]) * (y1 - y0); val = np.interp(yr, [p[0] for p in pts], vals)
        text(cv, str(int(yr + .01)), 1630, 420, 110, 0x88FFFFFF, "Big", "m"); big = f"${val:,.0f}" if m == "income" else f"{val:.0f}" if m != "children" else f"{val:.1f}"
        text(cv, big, 1630, 600, 170, NOW, "Big", "m", 410); text(cv, {"life": "years of life", "children": "children per woman", "childdeath": "of every 1,000 children", "income": "per person, per year"}[m], 1630, 662, 36, PAPER, at="m", room=430)
    text(cv, "Quiet lines: all other countries", R[2], R[1] - 14, 24, SOFT, at="r", a=out3((v - 1) / .5)); source(cv)

ICON = {"income": "$", "life": "♥", "children": "1", "childdeath": "5", "farm": "%", "young": "15", "old": "65"}
def s_seven(cv, ep, g, s, u, t):
    head(cv, "How to find a twin", u, "Seven numbers describe every country in every year"); k = g["items"].index(s); v = t - g["items"][1]["t0"]; talk = g["items"][1]["talk"]
    at = [0, .1, .25, .42, .56, .68, .8]; off = k == 2
    for i, m in enumerate(twin.NAMES):
        a = pop((v - at[i] * talk) / .4) if v > at[i] * talk else 0; row, col = divmod(i, 4); w = 390; x = 110 + col * (w + 46) + (row * (w + 46) / 2); y = 270 + row * 290
        if a <= 0: box(cv, x, y, w, 240, 28, 0x16FFFFFF, out3(u)); continue
        cv.save(); cv.translate(x + w / 2, y + 120); cv.scale(a, a); box(cv, -w / 2, -120, w, 240, 28, 0x2EFFFFFF); lab = LABEL[m].split(", ")[0].replace(" before age 5", "")
        text(cv, show(m, ep["me"][m]), 0, 10, 70, NOW, "Big", "m", w - 40); text(cv, lab, 0, 72, 34, PAPER, at="m", room=w - 40); cv.restore()
    if off:
        z = t - s["t0"]
        for j, w in enumerate(("phones", "internet")): x = 665 + j * 310; box(cv, x, 830, 280, 78, 39, 0x33FFFFFF, out3((z - .3) / .3)); text(cv, w, x + 140, 883, 40, SOFT, at="m", a=out3((z - .3) / .3)); q = out3((z - .9 - j * .25) / .3); cv.drawLine(x + 40, 871, x + 40 + 200 * q, 871, line(0xFFFF7A6B, 6)) if q > 0 else None
    text(cv, f"{N[ep['c']]} today", 1810, 128, 40, NOW, "Big", "r", a=out3(u))

@lru_cache(None)
def dots(c, now):
    I = WORLD.rows; R = (230, 230, 1800, 880); x = np.log(I[:, 0]); y = I[:, 1]; X = R[0] + (x - math.log(130)) / (math.log(120000) - math.log(130)) * (R[2] - R[0]); Y = R[3] - (y - 25) / (88 - 25) * (R[3] - R[1])
    P = WORLD.points; d = np.sqrt((((P - P[WORLD.place[(c, now)]]) ** 2) * twin.WEIGHTS).sum(1) / twin.WEIGHTS.sum()); past = WORLD.usable & (WORLD.year <= now - twin.GAP) & (WORLD.land != c); ok = np.flatnonzero(past); o = ok[np.argsort(d[ok])]; rank = np.full(len(d), 10 ** 6); rank[o] = np.arange(len(o))
    return R, X, Y, past, rank, [skia.Point(float(a), float(b)) for a, b in zip(X, Y)]
def s_cloud(cv, ep, g, s, u, t):
    c = ep["c"]; R, X, Y, past, rank, P = dots(c, ep["now"]); T = [x["t0"] for x in g["items"]]; ph = s["phase"]; v = t - s["t0"]
    head(cv, "The search", u); text(cv, "longer lives  ↑", 112, 200, 30, SOFT, a=out3(u)) if ph else None
    for q, lab in ((200, "$200"), (1000, "$1,000"), (5000, "$5,000"), (20000, "$20,000"), (80000, "$80,000")): x = R[0] + (math.log(q) - math.log(130)) / (math.log(120000) - math.log(130)) * (R[2] - R[0]); text(cv, lab, x, R[3] + 46, 26, SOFT, at="m"); cv.drawLine(x, R[1], x, R[3], line(0x14FFFFFF, 2))
    for q in (30, 40, 50, 60, 70, 80): y = R[3] - (q - 25) / 63 * (R[3] - R[1]); text(cv, f"{q}", R[0] - 26, y + 9, 26, SOFT, at="r"); cv.drawLine(R[0], y, R[2], y, line(0x14FFFFFF, 2))
    al = np.full(len(X), .5); yr = 2100; low = Y > R[3]
    if ph == 0: yr = 1960 + (ep["now"] - 1960) * ease((v - .4) / max(2, s["talk"] - .6)); al = np.where(WORLD.year <= yr, .5, 0)
    if ph == 2: k = ease((v - .6) / 1.6); al = np.where(past, .5, .5 * (1 - k))
    keep = None
    if ph == 3: n0 = int(past.sum()); k = clamp((v - .8) / max(3, s["talk"] + .3)); keep = max(24, n0 * (24 / n0) ** ease(k)); al = np.where(past, np.clip((keep * 1.25 - rank) / (keep * .25 + 1), 0, 1) * (.5 + .5 * k), 0)
    al = np.where(low, 0, al); b = np.round(al * 10).astype(int); size = 7 + (9 * clamp((v - .8) / 6) if ph == 3 else 0)
    for q in range(1, 11):
        i = np.flatnonzero(b == q)
        if len(i): cv.drawPoints(skia.Canvas.kPoints_PointMode, [P[j] for j in i], line(THEN if ph == 3 else 0xFFE8F1ED, size, q / 10))
    if ph == 0: text(cv, str(int(yr)), 1790, 840, 150, 0x55FFFFFF, "Big", "r")
    if ph >= 1 or v > s["talk"]:
        i = WORLD.place[(c, ep["now"])]; z = out3((t - T[1] - g["items"][1]["talk"] * .62) / .5) if ph == 1 else 1 if ph > 1 else 0
        if z > 0: cv.drawCircle(float(X[i]), float(Y[i]), 44 + 30 * ((t * .8) % 1), line(NOW, 4, (1 - (t * .8) % 1) * z)); draw_flag(cv, c, float(X[i]), float(Y[i]), 34 * pop(z)); nm = f"{N[c]} today"; box(cv, float(X[i]) + 52, float(Y[i]) + 34, width(nm, "Big", 44) + 36, 62, 31, INK, .85 * z); text(cv, nm, float(X[i]) + 70, float(Y[i]) + 80, 44, NOW, "Big", a=z)
    if ph >= 1: text(cv, "richer  →", R[2], R[3] - 18, 30, SOFT, at="r")
    n = f"{len(X):,} dots" if ph < 2 else f"{int(len(X) - (len(X) - past.sum()) * ease((v - .6) / 1.6)):,} dots" if ph == 2 else f"{int(keep):,} left"
    if ph or v > s["talk"] * .6: text(cv, n, 1810, 128, 58, PAPER, "Big", "r")
    source(cv)

def s_count(cv, ep, g, s, u, t):
    head(cv, "The five closest matches", u, f"Out of {ep['old']:,} snapshots of the past"); worst = ep["best"][4][0]; wide = 1010; now = s["n"]; first = {n: next((x["t0"] for x in g["items"] if x["n"] == n), None) for n in range(5)}
    for n in range(4, -1, -1):
        y = 236 + n * 138; t0 = first[n]; hot = n == now and not s["say"].endswith("...")
        if n == 0 or t0 is None or t < t0: box(cv, 110, y, wide, 116, 24, 0x12FFFFFF if n else 0x22FFFFFF); text(cv, str(n + 1), 180, y + 80, 62, 0x66FFFFFF, "Big", "m"); text(cv, "?", 330, y + 84, 70, THEN, "Big", "m", a=.5 + .5 * math.sin(t * 5)) if n == 0 else None; continue
        v = t - t0; d, k, yy = ep["best"][n]; a = out3(v / .45); cv.save(); cv.translate(-80 * (1 - a), 0); box(cv, 110, y, wide, 116, 24, 0x4AFFFFFF if hot else 0x26FFFFFF, a); text(cv, str(n + 1), 180, y + 80, 62, PAPER, "Big", "m", a=a); draw_flag(cv, k, 320, y + 58, 42, a)
        text(cv, f"{N[k]}, {yy}", 392, y + 76, 52, PAPER, "Big", room=440, a=a); L = 230 * (1 - d / (worst * 1.35)) * out3((v - .2) / .8); box(cv, 856, y + 44, 230, 28, 14, 0x22FFFFFF, a); box(cv, 856, y + 44, max(28, L), 28, 14, THEN, a); cv.restore()
    text(cv, "how alike", 1086, 216, 28, SOFT, at="r"); X, Y, w, h = 1160, 236, 650, 668
    if s["say"].endswith("..."): box(cv, X, Y, w, h, 28, 0x22FFFFFF); text(cv, "?", X + w / 2, Y + 480, 420 * (1 + .04 * math.sin(t * 6)), THEN, "Big", "m")
    else:
        v = t - s["t0"]; q = shot(ep["best"][now][1]); prev = shot(ep["best"][now + 1][1]) if now < 4 else None
        if q:
            picture(cv, prev, X, Y, w, h, 9, 6, 28, small=True); cv.save(); cv.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(X, Y, w, h), 28, 28), True); lens(cv, (X, Y + now * 138 + 58), (v - .25) / .8, 1000); picture(cv, q, X, Y, w, h, v - .25, 6, 28, small=True); cv.restore()
        else: box(cv, X, Y, w, h, 28, 0x22FFFFFF); draw_flag(cv, ep["best"][now][1], X + w / 2, Y + h / 2, 190 * pop(v / .5))
    source(cv)

def card(cv, ep, u, y=0):
    for x, k, c, when, dl, sd in ((W / 4, ep["c"], NOW, "today", 0, -1), (3 * W / 4, ep["k"], THEN, f"in {ep['y']}", .25, 1)):
        a = out3((u - dl) / .6); dx = sd * 260 * (1 - a); draw_flag(cv, k, x + dx, 330 + y, 170, a); text(cv, N[k], x + dx, 640 + y, 130, c, "Big", "m", 820, a); text(cv, when, x + dx, 730 + y, 64, PAPER, at="m", a=a)
def s_reveal(cv, ep, g, s, u, t):
    cv.drawRect(skia.Rect.MakeXYWH(W / 2, 0, W / 2, H), fill(0xFFFFFFFF, .07))
    for x, k, i, d in ((0, ep["c"], 1, 0), (W / 2, ep["k"], 0, .25)):
        if shot(k, i): o = out3((u - d) / .7); cv.save(); cv.clipRect(skia.Rect.MakeXYWH(x, 0, W / 2, H)); picture(cv, shot(k, i), x + (-1 if x == 0 else 1) * W / 2 * (1 - o), 0, W / 2, H, u - d, 5, dim=.38, name=False); cv.restore()
    cv.drawRect(skia.Rect.MakeXYWH(W / 2 - 3, 0, 6, H), fill(PAPER, out3((u - .6) / .4))); card(cv, ep, u); r = pop((u - .7) / .4)
    if u > .7: cv.save(); cv.translate(W / 2, 330); cv.scale(r, r); box(cv, -150, -48, 300, 96, 48, PAPER); text(cv, "looks like", 0, 16, 48, INK, "Big", "m"); cv.restore()
    rnd = random.Random(3)
    for i in range(90):                                              # paper confetti
        v = u - .5 - rnd.random() * .3; x = rnd.random() * W; sp = 260 + rnd.random() * 380
        if 0 < v < 3.5: cv.save(); cv.translate(x + 40 * math.sin(v * 3 + i), -40 + v * sp); cv.rotate(v * 200 + i * 40); cv.drawRect(skia.Rect.MakeXYWH(-9, -14, 18, 28), fill((NOW, THEN, PAPER, 0xFFF08A5D)[i % 4], clamp(3.5 - v))); cv.restore()

def s_table(cv, ep, g, s, u, t):
    head(cv, "Side by side", u); y0 = 172
    for x, k, c, w in ((1130, ep["c"], NOW, "today"), (1580, ep["k"], THEN, str(ep["y"]))): draw_flag(cv, k, x, y0 + 26, 44, out3(u / .4)); text(cv, f"{N[k]} {w}", x, y0 + 116, 38, c, "Big", "m", 420, out3(u / .4))
    for i, m in enumerate(twin.NAMES):
        a = out3((u - .3 - i * .22) / .4); y = 316 + i * 84; hot = s["mark"] == m; dim = s["mark"] and not hot
        if hot: box(cv, 90, y, 1740, 80, 18, 0x38FFFFFF, out3((t - s["t0"]) / .3))
        q = a * (.45 if dim else 1); text(cv, LABEL[m], 120, y + 54, 40, PAPER, a=q, room=760); text(cv, show(m, ep["me"][m]), 1130, y + 56, 46, NOW, "Big", "m", 400, q); text(cv, show(m, ep["it"][m]), 1580, y + 56, 46, THEN, "Big", "m", 400, q); cv.drawLine(110, y + 83, 1810, y + 83, line(0x1CFFFFFF, 2, a))
    source(cv)

def s_next(cv, ep, g, s, u, t):
    c, k, m, y = ep["c"], ep["k"], s["m"], ep["y"]; same = [x for x in g["items"] if x["m"] == m]; a, b = same[0]["t0"], same[-1]["t1"]; v = t - a; first = m == "income"
    A = [(p - ep["now"], q) for p, q in own(c, m) if p >= ep["now"] - 20]; B = [(p - y, q) for p, q in own(k, m) if p >= y - 20]; end = B[-1][0]; R = (260, 280, 1480, 850)
    vals = [q for _, q in A + B]; lo, hi = min(vals), max(vals); pad = (hi - lo) * .12; lo, hi = (0 if m == "income" else lo - pad), hi + pad; x0 = min(A[0][0], B[0][0]); X = lambda q: R[0] + (q - x0) / (end - x0) * (R[2] - R[0]); Y = lambda q: R[3] - (q - lo) / (hi - lo) * (R[3] - R[1])
    head(cv, g["items"][0]["chapter"], u); text(cv, "Income per person, inflation taken out (2015 US$)" if first else LABEL[m], 112, 184, 36, THEN, a=out3(v / .4)); chart(cv, R, X, Y, nice(lo, hi), lambda q: f"${q:,.0f}" if first else f"{q:g}", a=out3(v / .4))
    z = X(0); cv.drawLine(z, R[1] - 10, z, R[3], skia.Paint(AntiAlias=True, Color=0x88FFFFFF, StrokeWidth=3, Style=skia.Paint.kStroke_Style, PathEffect=skia.DashPathEffect.Make([6, 12], 0))); text(cv, "today", z, R[3] + 40, 30, NOW, "Big", "m"); text(cv, str(y), z, R[3] + 76, 30, THEN, "Big", "m"); text(cv, str(y + end), X(end), R[3] + 76, 30, THEN, "Big", "m"); text(cv, str(int(y + x0)), X(x0), R[3] + 76, 30, THEN, "Big", "m")
    P = [(X(p), Y(q)) for p, q in B]; past = cutline(P, X(x0) + (z - X(x0)) * ease(v / 1.2)); cv.drawPath(curve(past), line(THEN, 8)) if len(past) > 1 else None; mine = cutline([(X(p), Y(q)) for p, q in A], X(x0) + (z - X(x0)) * ease(v / 1.2)); cv.drawPath(curve(mine), line(NOW, 8)) if len(mine) > 1 else None
    wait = same[1]["t0"] - a if len(same) > 1 else .9; k2 = ease((v - wait) / max(2.2, (same[1]["talk"] if len(same) > 1 else s["talk"]) * .85)); xx = z + (X(end) - z) * k2; f = cutline(P, xx)
    if k2 > 0:
        cv.drawPath(curve([p for p in f if p[0] >= z - 1]), line(THEN, 11)) if len(f) > 1 else None; yr = (f[-1][0] - R[0]) / (R[2] - R[0]) * (end - x0) + x0; val = float(np.interp(yr, [p[0] for p in B], [p[1] for p in B])); draw_flag(cv, k, *f[-1], 36)
        text(cv, str(int(y + yr + .01)), 1705, 420, 86, 0x88FFFFFF, "Big", "m"); text(cv, f"${val:,.0f}" if first else f"{val:.1f}", 1705, 560, 112, THEN, "Big", "m", 370)
        if first and k2 > .97 and val / ep["it"]["income"] >= 1.5: q = pop((v - wait - max(2.2, same[1]["talk"] * .85)) / .4); cv.save(); cv.translate(1705, 660); cv.scale(max(.01, q), max(.01, q)); box(cv, -140, -46, 280, 92, 46, PAPER); text(cv, f"× {val / ep['it']['income']:.1f}", 0, 20, 58, INK, "Big", "m"); cv.restore()
    if v > 1: draw_flag(cv, c, z, float(Y(A[-1][1])), 32, out3((v - 1) / .3))
    if first and len(same) > 2 and t > same[2]["t0"]:
        for (p, q), (p2, q2) in zip(B, B[1:]):
            if p >= 0 and q2 < q: cv.drawPath(curve([(X(p), Y(q)), (X(p2), Y(q2))]), line(0xFFFF7A6B, 13, out3((t - same[2]["t0"]) / .4)))
    source(cv)

def s_care(cv, ep, g, s, u, t):
    head(cv, "A mirror, not a crystal ball", u, "We tested twins on the past: stand in 1990 to 2003, guess the next 20 years"); k = s["part"]
    if k == 0: text(cv, "?", W / 2, 720, 470 * pop(u / .5), NOW, "Big", "m"); return
    E = ep["test"]; v = t - g["items"][1]["t0"]
    for i, (m, lab) in enumerate((("life", "Life expectancy"), ("children", "Family size"), ("income", "Income"))):
        x = 120 + i * 580; dim = (k == 1 and m == "income"); a = out3((v - i * .3) / .5) * (.35 if dim else 1); text(cv, lab, x, 300, 52, PAPER, "Big", a=a); top = max(E[m].values()) * 1.1
        for j, (w, c, q) in enumerate((("world average", 0xFFB5CBC3, E[m]["avg"]), ("five twins", THEN, E[m]["twins"]))):
            y = 350 + j * 170; L = 500 * q / top * out3((v - .3 - i * .3 - j * .2) / .8); text(cv, w, x, y + 34, 34, SOFT, a=a); box(cv, x, y + 54, max(20, L), 64, 16, c, a)
        better = E[m]["twins"] < E[m]["avg"]; q = out3((v - 1.2 - i * .3) / .4); box(cv, x, 730, 330, 74, 37, 0xFF58C26B if better else 0xFFFF7A6B, a * q); text(cv, "twins do better" if better else "twins do worse", x + 165, 779, 36, INK, "Big", "m", 300, a * q)
    text(cv, "Shorter bar = smaller mistake", 120, 880, 30, SOFT, a=out3(v)); source(cv)

def opened(cv, c, p, v, s):
    """the famous place opens like a lens where the flag stands on the map, and closes again before the next sentence"""
    q = shot(c, int(c in [b[1] for b in EP["best"]])); left = s["t1"] - s["t0"] - 1.35 - v; k = min(v / .75, left / .4)
    if not q or k <= 0: return
    X, Y, w, h = 110, 190, 1350, 720; cv.save(); cv.clipRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(X, Y, w, h), 30, 30), True); lens(cv, p, k, 1600); picture(cv, q, X, Y, w, h, v, 5, 30, name=False)
    o = out3((v - .5) / .4); cv.drawRect(skia.Rect.MakeXYWH(X, Y, w, 190), skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, Y), (0, Y + 190)], [0xC0000000, 0x00000000]))); draw_flag(cv, c, X + 78, Y + 78, 40, o); text(cv, q["name"], X + 144, Y + 78, 50, PAPER, "Big", room=1150, a=o); text(cv, "Photo: " + q["by"], X + 146, Y + 116, 24, 0xFFD5DED9, room=1100, a=o); cv.restore()

def s_hops(cv, ep, g, s, u, t):
    c, hops, n = ep["c"], s["hops"], s["n"]; v = t - s["t0"]; h = hops[n] if n >= 0 else None; head(cv, "A different twin every decade", u)
    spot = atlas(cv, 90, 170, 1500, [(c, NOW, 1)] + ([(h[1], THEN, out3((v - .5) / .5))] if h else []), a=.9); p = spot(c)
    for i, (q, kk, yy) in enumerate(hops[:max(0, n)]): arc(cv, p, spot(kk), 1, 0x44FFFFFF, 3)
    if h:
        q = spot(h[1]); L = math.hypot(q[0] - p[0], q[1] - p[1])
        if L < 115: q = (p[0] + (q[0] - p[0]) / max(L, 1) * 115, p[1] + (q[1] - p[1]) / max(L, 1) * 115)       # a neighbor: move its flag a little away
        arc(cv, p, q, ease(v / .9)); draw_flag(cv, h[1], *q, 44 * pop((v - .7) / .4) if v > .7 else 0)
    draw_flag(cv, c, *p, 40); opened(cv, h[1], q, v - 1.35, s) if h else None
    for i, (q, kk, yy) in enumerate(hops):
        y = 240 + i * 158; on = i <= n; a = out3(v / .4) if i == n else 1; box(cv, 1500, y, 350, 138, 22, 0x44FFFFFF if i == n else 0x1EFFFFFF)
        text(cv, str(q), 1526, y + 52, 40, NOW, "Big")
        if on: draw_flag(cv, kk, 1552, y + 96, 24, a); text(cv, f"{N[kk]} {yy}", 1592, y + 108, 34, THEN, "Big", room=245, a=a)
    source(cv)

def s_flip(cv, ep, g, s, u, t):
    c, like, n = ep["c"], s["like"], s["n"]; v = t - s["t0"]; head(cv, f"Who looks like {the(c)} did?", u); cur = like[n] if n >= 0 else None; new = g["items"].index(s) == n + 1
    spot = atlas(cv, 90, 170, 1500, [(c, NOW, 1)] + [(o, THEN, 1) for _, o, _ in like[:max(0, n)]] + ([(cur[1], THEN, out3(v / .4) if new else 1)] if cur else []), a=.9); p = spot(c)
    for i, (_, o, yy) in enumerate(like[:n + 1]): k = ease(v / .9) if i == n and new else 1; q = spot(o); arc(cv, q, p, k, 0xFFFFFFFF if i == n else 0x66FFFFFF, 5 if i == n else 3); draw_flag(cv, o, *q, 40)
    draw_flag(cv, c, *p, 46); opened(cv, cur[1], spot(cur[1]), v - 1.3, s) if cur and new else None
    for i, (_, o, yy) in enumerate(like):
        if i > n: continue
        y = 300 + i * 170; a = out3(v / .4) if i == n and new else 1; box(cv, 1470, y, 390, 146, 22, 0x38FFFFFF, a); draw_flag(cv, o, 1526, y + 50, 30, a); text(cv, N[o], 1572, y + 64, 40, THEN, "Big", room=270, a=a); text(cv, f"like {N[c]} in {yy}", 1496, y + 120, 32, PAPER, room=340, a=a)
    source(cv)

def s_end(cv, ep, g, s, u, t):
    atlas(cv, -100, 10, 2120, a=.35); picture(cv, shot(ep["c"], 2), 0, 0, W, H, u + 1.2, 12, dim=.62, name=False, a=out3(u / .8)); draw_flag(cv, ep["c"], 700, 250, 110 * pop(u / .5)); draw_flag(cv, ep["k"], 1220, 250, 110 * pop((u - .15) / .5) if u > .15 else 0); arc(cv, (820, 230), (1100, 230), ease((u - .4) / .6))
    text(cv, "Find your country's twin", W / 2, 520, 120, PAPER, "Big", "m", a=out3((u - .3) / .4)); a = out3((u - .7) / .4); L = width("nareshkhanal.com.np/time-twin", "Big", 60) + 100; box(cv, W / 2 - L / 2, 580, L, 118, 59, NOW, a); text(cv, "nareshkhanal.com.np/time-twin", W / 2, 660, 60, INK, "Big", "m", a=a)
    text(cv, "Which country next? Write it in the comments", W / 2, 800, 50, SOFT, at="m", a=out3((t - g["items"][-1]["t0"]) / .5))

@lru_cache(None)
def skin(i):
    p = skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 0), (W * .5, H)], [hexa(x) for x in SKIN[i % len(SKIN)]])); s = skia.Surface(W, H); s.getCanvas().drawPaint(p); return s.makeImageSnapshot()

def frame(ep, t):
    sf = skia.Surface(W, H); cv = sf.getCanvas(); cv.drawImage(skin(ep["skin"]), 0, 0); s = ([x for x in ep["script"] if x["t0"] <= t] or ep["script"][:1])[-1]; g = ep["G"][s["g"]]; u = t - g["t0"]
    globals()["s_" + g["scene"]](cv, ep, g, s, max(0, u), t)
    if u < .22 and s["g"]: cv.drawPaint(skia.Paint(Color=fade(hexa(SKIN[ep["skin"] % len(SKIN)][1]), 1 - u / .22)))
    ch = [x for x in s["ch"] if x[0] <= t + .02]
    if ch and t < s["t0"] + s["talk"] + .3 and g["scene"] not in ("title", "reveal"):
        q = ch[-1][1]; z = 46; w = min(1500, width(q, "Big", z)); box(cv, W / 2 - w / 2 - 34, 940, w + 68, 84, 42, PAPER, .97); text(cv, q, W / 2, 997, z, INK, "Big", "m", 1500)
    p = t / ep["total"]; cv.drawRect(skia.Rect.MakeXYWH(0, H - 8, W * p, 8), fill(NOW)); return sf

def cover(ep) -> "skia.Surface":
    sf = skia.Surface(1280, 720); cv = sf.getCanvas(); cv.scale(1280 / W, 720 / H); cv.drawImage(skin(ep["skin"]), 0, 0); atlas(cv, -100, 10, 2120, a=.4); cv.drawRect(skia.Rect.MakeXYWH(W / 2, 0, W / 2, H), fill(0xFFFFFFFF, .08))
    for x, k, i in ((0, ep["c"], 0), (W / 2, ep["k"], 0)): picture(cv, shot(k, i), x, 0, W / 2, H, 3, 6, name=False, dim=.28)
    cv.drawRect(skia.Rect.MakeXYWH(W / 2 - 5, 0, 10, H), fill(PAPER))
    for x, k, c, w in ((W / 4, ep["c"], NOW, "TODAY"), (3 * W / 4, ep["k"], THEN, str(ep["y"]))): draw_flag(cv, k, x, 270, 165); box(cv, x - 440, 560, 880, 420, 40, INK, .72); text(cv, N[k], x, 755, 190, c, "Big", "m", 820); text(cv, w, x, 925, 140, PAPER, "Big", "m")
    cv.drawCircle(W / 2, 270, 110, fill(PAPER)); text(cv, "=", W / 2, 338, 200, INK, "Big", "m"); return sf


# ---------- making it ----------
EP: dict = {}
def one(i): return frame(EP, i / FPS).toarray(colorType=skia.kRGBA_8888_ColorType).tobytes()

def prepare(c, seed):
    ep = tell(c, seed); ep["skin"] = seed - 1; collect(ep); v = voice(ep); ep["G"] = group(ep)
    for s in ep["script"]: s["ch"] = chunks(s)
    ep["test"] = {}
    for m in ("life", "children", "income"): e = twin.back_test(WORLD, m); ep["test"][m] = {"avg": e["everyone changes the same"], "twins": e["five nearest twins"]}
    if not (ep["test"]["life"]["twins"] < ep["test"]["life"]["avg"] and ep["test"]["children"]["twins"] < ep["test"]["children"]["avg"] and ep["test"]["income"]["twins"] > ep["test"]["income"]["avg"]):
        raise SystemExit("::error::The test on the past gives another answer with the new numbers. The words of the video must be changed first.")
    m = music(ep, seed); m = m[:len(v)] * (.8 - .45 * np.clip(np.convolve(np.abs(v), np.ones(4800) / 4800, "same") * 14, 0, 1)); return ep, np.tanh((v * .95 / np.abs(v).max() + m) * 1.05) * .93

def make(c, seed, out="long.mp4", looks=None):
    global EP
    EP, x = prepare(c, seed)
    if looks:
        for i, q in enumerate(looks): frame(EP, q if q > 1 else q * EP["total"]).makeImageSnapshot().save(f"{out}-{i:02d}.png")
        return EP
    with wave.open(out + ".wav", "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32000).astype("<i2").tobytes())
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", out + ".wav", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    import multiprocessing as mp
    with mp.get_context("fork").Pool(os.cpu_count() or 2) as pool:
        for b in pool.imap(one, range(int(EP["total"] * FPS)), 8): p.stdin.write(b)
    p.stdin.close()
    if p.wait(): raise RuntimeError("ffmpeg failed")
    os.remove(out + ".wav"); cover(EP).makeImageSnapshot().save(str(Path(out).with_name("long-cover.jpg")), skia.kJPEG, 92); return EP

def describe(ep) -> str:
    stamp = lambda t: f"{int(t) // 60}:{int(t) % 60:02d}"; mark = [(0, "The question")] + [(s["t0"], s["chapter"]) for s in ep["script"] if s.get("chapter")]; keep = [mark[0]]
    for t, n in mark[1:]:
        if t - keep[-1][0] >= 10: keep.append((t, n))
    slug = __import__("re").sub(r"[^a-z0-9]+", "-", __import__("unicodedata").normalize("NFKD", N[ep["c"]]).encode("ascii", "ignore").decode().lower()).strip("-")
    return "\n".join([f"We compared {the(ep['c'])} with almost every country, in every year since 1960. The closest match: {the(ep['k'])} in {ep['y']}.", "", f"Find your own country's twin, free: https://nareshkhanal.com.np/time-twin/{slug}/", "", *(f"{stamp(t)} {n}" for t, n in keep), "",
        "Source: World Bank, World Development Indicators (CC BY 4.0). Income is GDP per person in US dollars of 2015, so inflation is taken out. If the newest number is missing, the last one is used, at most two years old.",
        "Method and code: https://github.com/Nishani53/time-twin", "A twin has similar numbers. It does not have the same culture, history or future, and no country is ahead or behind.", "Map borders are simplified. The voice is made by a computer. The photos show the places in recent years, not in the year of the match.", "",
        "Photos (cropped, with moving effects):" if any(READY.values()) else "", *(f"{q['name']}, {N[c]}: {q['by']}, {q['license']}, {q['page']}" for c, L in READY.items() for q in L), "", f"#{N[ep['c']].replace(' ', '')} #{N[ep['k']].replace(' ', '')} #data"])


def load(): p = HERE / "long.json"; return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

def main(a) -> int:
    done = load(); past = [d["country"] for d in done]
    if a[0] == "check":
        o = []
        for i, c in enumerate(order(past)[:24]): e = tell(c, len(done) + i + 1); o += [f"{i + 1}. {e['title']}", *("   " + s["say"] for s in e["script"]), ""]
        (HERE / "long-report.txt").write_text("\n".join(o), encoding="utf-8"); print(f"{len(order(past))} countries in the line"); return 0
    if a[0] == "preview":
        ep = make(a[1] or order(past)[0], len(done) + 1, str(HERE / "long.mp4")); (HERE / "long.txt").write_text(ep["title"] + "\n\n" + describe(ep) + "\n", encoding="utf-8"); print(f"{ep['title']}: {ep['total'] / 60:.1f} minutes"); return 0
    if a[0] == "post":
        import run
        mode = os.environ.get("LONG", "").strip().lower() or "private"; mode = "public" if mode == "on" else mode; now = datetime.now(timezone.utc)
        if mode not in ("public", "private", "unlisted"): print("LONG is off. Nothing to do."); return 0
        if not a[1] and done and now - datetime.fromisoformat(done[-1]["time"]) < timedelta(days=10): print("The long video of this half month is already up."); return 0
        run.token(); ep = make(a[1] or order(past)[0], len(done) + 1, str(HERE / "long.mp4")); vid = run.upload(HERE / "long.mp4", ep["title"], describe(ep), ["statistics", "data", "history", N[ep["c"]], N[ep["k"]], "time twin", "world bank"], mode, HERE / "long-cover.jpg")
        (HERE / "long.json").write_text(json.dumps(done + [dict(time=now.isoformat(timespec="seconds"), country=ep["c"], twin=ep["k"], year=ep["y"], title=ep["title"], video=f"https://youtu.be/{vid}", privacy=mode, seconds=round(ep["total"]))], indent=1, ensure_ascii=False) + "\n", encoding="utf-8"); print(f"Uploaded ({mode}): {ep['title']} https://youtu.be/{vid}"); return 0
    print(__doc__); return 1


if __name__ == "__main__": sys.exit(main(sys.argv[1:] + ["", ""]))
