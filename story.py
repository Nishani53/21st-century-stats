"""Turns checked numbers into a short script. Every sentence is filled in by code from the data, so no number can be invented."""
from __future__ import annotations
import random, re
from data import LANDS

N = LANDS["names"]
QUIET = {"kp", "il", "ru", "ua", "ir", "sy", "ye", "af", "sd", "ss", "mm"}          # never in a duel: that would start a political fight
APART = [{"in", "pk"}, {"cn", "in"}, {"cn", "us"}, {"am", "az"}, {"kr", "jp"}, {"cn", "jp"}, {"gr", "tr"}, {"rs", "hr"}, {"et", "er"}, {"dz", "ma"}]


def short(v: float, f: str) -> str:
    """for the picture"""
    if f == "pct": return f"{v:.0f}%" if v >= 10 or v == 0 else f"{v:.1f}%"
    if f == "pts": return f"{v:+.1f}%".replace("-", "−")
    if f == "add1": return f"{v:+.1f}".replace("-", "−")
    if f == "times": return f"×{v:.1f}"
    if f == "num1": return f"{v:,.0f}" if v >= 100 else f"{v:.1f}"
    d = "$" if f in ("usd", "busd") else ""
    for size, mark in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if v >= size: return f"{d}{v / size:.{0 if v / size >= 100 else 1}f}{mark}"
    return f"{d}{v:,.0f}"


def words(v: float, f: str) -> str:
    """for the voice and the captions"""
    if f in ("pct", "pts"): return f"{abs(v):.0f}%" if abs(v) >= 2 else f"{abs(v):.1f}%"
    if 0 < v < .05: return "almost zero"
    if f == "num" and v < 10: return f"{v:.1f}".removesuffix(".0")
    if f in ("num1", "add1"): return f"{v:,.0f}" if v >= 100 else f"{v:.1f}".removesuffix(".0")
    if f == "times": return f"{v:.1f}".removesuffix(".0") + " times"
    d = "$" if f in ("usd", "busd") else ""
    for size, mark in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if v >= size * .9995: return d + (f"{v / size:.0f}" if v / size >= 20 else f"{v / size:.1f}".removesuffix(".0")) + " " + mark
    return f"{d}{v:,.0f}"


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
two = lambda n: ONES[n] if n < 20 else TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])


def year(y: int) -> str:
    if 2000 <= y < 2010: return "two thousand" + ("" if y == 2000 else " " + ONES[y - 2000])
    return two(y // 100) + (" hundred" if y % 100 == 0 else " oh " + ONES[y % 100] if y % 100 < 10 else " " + two(y % 100))


def speech(s: str) -> str:
    s = re.sub(r"\$(\d+(?:,\d{3})*(?:\.\d+)?)( trillion| billion| million)?", lambda m: f"{m[1]}{m[2] or ''} dollars", s)
    s = re.sub(r"(?<![\d.,$])(1[89]\d\d|20\d\d)(?!\d|%|,\d|\.\d)", lambda m: year(int(m[1])), s)
    s = re.sub(r"(\d),(?=\d{3})", r"\1", s).replace("%", " percent")
    return s.replace("Türkiye", "Turkiye").replace("UAE", "U A E").replace("DR Congo", "D R Congo").replace("Rep.", "Republic").replace("...", ",")


def ranks(d: dict, i: int) -> dict:
    row = sorted((c for c in d["data"] if d["data"][c][i] is not None), key=lambda c: -d["data"][c][i])
    out, n = {}, 0
    for k, c in enumerate(row):                            # equal numbers share a place
        n = n if k and d["data"][c][i] == d["data"][row[k - 1]][i] else k + 1; out[c] = n
    return out


def the(c): return ("the " if N[c].split()[0] in ("United", "UAE", "Netherlands", "Philippines", "Maldives", "Bahamas", "Central", "Dominican", "Marshall", "Solomon", "Gambia", "Seychelles", "Comoros") else "") + N[c]
def The(c): return the(c)[0].upper() + the(c)[1:]


def level(t): return "pct" if t["fmt"] == "pts" else "num1" if t["fmt"] == "add1" else "usd" if t["fmt"] == "times" else t["fmt"]


def then_now(t, d, c, lead=""):
    Y, b = d["years"], d["base"][c]
    i = next(k for k, v in enumerate(b) if v is not None)
    f, of = level(t), (" " + t["of"]) if t["of"] else ""
    a, z = words(b[i], f), words(b[-1], f)
    if a == z: return None
    if t.get("count"):
        say = f"{lead}{The(c)} {t['had']} {z}{of} by {Y[-1]}."
    else:
        say = f"{lead}In {Y[i]}, {the(c)} {t['had']} {a}{of}. In {Y[-1]}, it {t['had']} {z}."
    return dict(scene="tiles" if f == "pct" else "stat", who=c, i=i, say=say)


def nepal(t, d):
    if "np" not in d["data"] or d["top"][0] == "np": return []
    b = [v for v in d["base"]["np"] if v is not None]; f = level(t); a, z = words(b[0], f), words(b[-1], f)
    if a == z or b[-1] <= 0 or z in ("0", "0%", "0.1", "0.1%", "almost zero"): return []
    r = ranks(d, -1)
    place = f" That is number {r['np']} of {len(r)} countries." if r["np"] <= 60 else ""
    i = next(k for k, v in enumerate(d["base"]["np"]) if v is not None)
    of = f" {t['of']}" if t["of"] else ""
    say = f"And Nepal? {z}{of}.{place}" if t.get("count") else f"And Nepal? From {a} to {z}.{place}"
    return [dict(scene="tiles" if f == "pct" else "stat", who="np", i=i, say=say)]


def lead_changes(t, d):
    """(place in years, old leader, new leader): only leads that last three years or more"""
    first = [min(ranks(d, i), key=ranks(d, i).get) for i in range(len(d["years"]))]
    out, now = [], first[min(3, len(first) - 1)] if t.get("change") or t.get("ratio") else first[0]
    for i in range(3 if t.get("change") or t.get("ratio") else 1, len(first)):
        clear = lambda j: d["data"][first[i]][j] - (d["data"][now][j] or 0) > .005 * abs(d["data"][first[i]][j])      # a tie is not a lead
        if first[i] != now and all(x == first[i] for x in first[i:i + 3]) and any(clear(j) for j in range(i, min(i + 3, len(first)))) and not (t.get("count") and i < 4):
            out.append((i, now, first[i])); now = first[i]
    return out, now


def race(t, d, rnd, hidden=False):
    Y, n = d["years"], len(d["years"]); same = t.get("change") or t.get("ratio")
    a, b = (d["data"][c][-1] for c in d["top"][:2])
    if a - b <= .003 * abs(a): return None                 # nobody clearly won: this is not a race
    r1, W = ranks(d, -1), d["top"][0]; changes, last = lead_changes(t, d)
    if last != W: changes = [c for c in changes if c[2] == W]
    who = lambda c: "our mystery country" if hidden and c == W else the(c)
    Who = lambda c: who(c)[0].upper() + who(c)[1:]
    start = min(ranks(d, 3 if same else 0), key=ranks(d, 3 if same else 0).get)
    s = [dict(scene="hook", say=t["ask"] + (" One country is hidden. Can you find it?" if hidden else rnd.choice([" Can you guess?", " The answer may surprise you.", " Let's race!", " Make your guess now."])))]
    f, of = t["fmt"], (" " + t["of"]) if t["of"] else ""
    plan = []                                              # (year it must reach, sentence, extras)
    if same:
        plan.append((.5, f"We start in {Y[0]}. " + ("Everyone begins at zero." if t.get("change") else "Everyone begins at one."), {}))
    elif t.get("count"):
        plan.append((max(1, n * .06), f"The count starts in {Y[0]}.", {}))
    else:
        plan.append((max(.5, n * .03), f"In {Y[0]}, {who(start)} is on top, with {words(d['data'][start][0], f)}{of}.", dict(light=[start])))
    mid = int(n * .4); rm = ranks(d, mid)
    climb = sorted((c for c in d["top"][1:] if c in rm and rm[c] - r1[c] >= 3 and 5 < rm[c] <= 40), key=lambda c: r1[c] - rm[c])
    X = climb[0] if climb else None
    if hidden:
        where = LANDS["where"].get(W, "").replace("North America", "North or Central America")
        plan.append((n * .22, f"First clue: our mystery country is in {where}." if where else "First clue: watch the question mark.", dict(light=[W])))
    if X:
        plan.append((mid, f"Keep an eye on {the(X)}. In {Y[mid]}, it is only number {rm[X]}.", dict(card=X, at=mid)))
    elif not hidden and not changes and len(d["top"]) > 3:
        plan.append((mid, f"Behind the leader, {the(d['top'][1])} and {the(d['top'][2])} are fighting for second place.", dict(light=d["top"][1:3])))
    if hidden:
        plan.append((n * .6, f"Last clue: its name starts with the letter {N[W][0]}.", dict(light=[W])))
    for k, (i, a, b) in enumerate(changes[-2:]):
        final = k == len(changes[-2:]) - 1
        text = f"Now watch the top. Closer... closer... {who(b)} passes {who(a)}!" if final else f"In {Y[i]}, {who(b)} takes first place from {who(a)}."
        plan.append((min(n - 1, i + max(.6, n * .05)), text, dict(light=[a, b], hit=final)))
    if not changes and not hidden:
        plan.append((n * .75, rnd.choice([f"Can anyone catch {the(W)}? Not yet.", f"{The(W)} stays in front, year after year."]), dict(light=[W])))
    if X:
        plan.append((n - 1, f"And {the(X)}? It climbs all the way to number {r1[X]}!", dict(light=[X], hit=True)))
    plan.sort(key=lambda p: p[0])
    for k in range(1, len(plan)):                          # every sentence needs a little time on the clock
        plan[k] = (min(n - 1, max(plan[k][0], plan[k - 1][0] + n * .02)),) + plan[k][1:]
    if plan[-1][0] < n - 1:
        plan.append((n - 1, f"This is the top {ONES[d['show']]} in {Y[-1]}.", {}))
    s += [dict(to=float(p[0]), say=p[1], **p[2]) for p in plan]
    if hidden:
        s.append(dict(scene="reveal", who=W, say=f"Did you guess it? It is... {the(W)}!", hit=True))
    return s + [x for x in [then_now(t, d, W)] if x] + nepal(t, d)


def pair(t, d, people):
    """two well-known countries with the same start and very different ends; both of them grew"""
    if t.get("count") or t.get("change") or t.get("ratio") or t["id"] in ("babies", "economy", "population"): return None
    ok = [c for c, v in d["base"].items() if c not in QUIET and v[0] and v[-1] > v[0] * (1.15 if t["fmt"] == "pct" else 1.5) and people.get(c) and people[c][max(people[c])] > 15e6]
    best = None
    for a in ok:
        for b in ok:
            x, y = d["base"][a], d["base"][b]
            if a == b or {a, b} in APART or not .93 <= x[0] / y[0] <= 1.07: continue
            gap = (x[-1] - y[-1]) / 30 if t["fmt"] == "pct" else min(x[-1] / y[-1], 6) - 1
            pop = min(people[a][max(people[a])], people[b][max(people[b])]) ** .35
            if gap > .5 and x[0] > .02 * max(x) and (best is None or gap * pop > best[0]): best = (gap * pop, a, b)
    return best and best[1:]


def duel(t, d, people, rnd):
    p = pair(t, d, people)
    if not p: return None
    a, b = p; Y, n, x, y = d["years"], len(d["years"]), d["base"][a], d["base"][b]; f, of = t["fmt"], (" " + t["of"]) if t["of"] else ""
    away = next((i for i in range(n) if all(x[j] > y[j] * 1.2 for j in range(i, n))), n // 2)
    s = [dict(scene="hook", duo=[a, b], say=f"{The(a)} and {the(b)}. The same start, and a very different ending."),
         dict(to=n * .04, say=f"In {Y[0]}, they were almost equal: {words(x[0], f)} and {words(y[0], f)}{of.replace(" its ", " their ")}."),
         dict(to=float(max(n * .3, min(away, n * .7))), say="Which one do you think will win? Keep watching."),
         dict(to=n * .85, say=f"{The(a)} pulls away.", hit=True, light=[a]),
         dict(to=n - 1., say=f"In {Y[-1]}, {the(a)} {t['had']} {words(x[-1], f)}. {The(b)} {t['had']} {words(y[-1], f)}."),
         dict(to=n - 1., say="Both of them grew. One just ran faster.")]
    return s + nepal(t, d)


def tell(t: dict, d: dict, kind: str, people: dict, seed: int) -> dict | None:
    rnd = random.Random(seed)
    s = duel(t, d, people, rnd) if kind == "duel" else race(t, d, rnd, kind == "mystery")
    if not s: return None
    s.append(dict(scene="end", say=f"{t['next']} Tell us in the comments!"))
    for x in s: x["speak"] = speech(x["say"])
    Y = d["years"]
    small = f"Data: {Y[0]} to {Y[-1]}." + (" Years without a number are bridged with a straight line." if d["gaps"] else "")
    title = {"race": t["ask"], "mystery": f"Guess the country! {t['ask']}", "duel": ""}[kind]
    if kind == "duel": a, b = s[0]["duo"]; title = f"{N[a]} vs {N[b]}: {t['head'].rstrip('?')}"
    return {"id": t["id"], "kind": kind, "cat": t["cat"], "big": t["big"], "head": t["head"], "unit": t["unit"], "fmt": t["fmt"], "level": level(t), "source": t["by"], "note": t.get("note", ""), "small": small,
            "title": title, "names": N, "years": Y, "data": d["data"], "base": d["base"], "top": d["top"], "show": d["show"], "hidden": d["top"][0] if kind == "mystery" else None, "script": s}
