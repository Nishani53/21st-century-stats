"""Downloads the numbers from the organizations that publish them, and checks them. No number ever comes from an AI."""
from __future__ import annotations
import csv, io, json, time
from datetime import date
from functools import lru_cache
from pathlib import Path
import requests

HERE = Path(__file__).parent
LANDS = json.loads((HERE / "countries.json").read_text(encoding="utf-8"))
ENERGY = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
FOOTBALL = "https://raw.githubusercontent.com/martj42/international_results/master/results.csv"


class Hold(Exception):
    """This topic is not good enough today. The robot takes another one."""


@lru_cache(None)
def get(url: str) -> str:
    for n in range(4):
        try:
            r = requests.get(url, timeout=120, headers={"User-Agent": "21st-century-stats/1.0 (github.com/Nishani53/21st-century-stats)"})
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r.text
            why = f"answer {r.status_code}"
            if r.status_code == 404:
                break
        except requests.RequestException as e:
            why = type(e).__name__
        time.sleep(8 * (n + 1))
    raise Hold(f"the source does not answer ({why})")


def world_bank(code: str) -> dict:
    out, page = {}, 1
    while True:
        try:
            d = json.loads(get(f"https://api.worldbank.org/v2/country/all/indicator/{code}?format=json&per_page=20000&page={page}"))
            head, rows = d
        except (ValueError, TypeError):
            raise Hold("the World Bank sent something else") from None
        for r in rows or []:
            c = LANDS["iso3"].get(r["countryiso3code"])
            if c and r["value"] is not None:
                out.setdefault(c, {})[int(r["date"])] = float(r["value"])
        if page >= head["pages"]:
            return out
        page += 1


def table(text: str, code: str, year: str, column: str | None, word: str = "") -> dict:
    out, rows = {}, csv.DictReader(io.StringIO(text))
    if column is None:                                     # an Our World in Data chart: name, code, year, one column of numbers
        extra = [c for c in rows.fieldnames or [] if c.lower() not in ("entity", "code", "year", "time") and "region" not in c.lower() and "annotation" not in c.lower()]
        if len(extra) != 1:
            raise Hold(f"the file has {len(extra)} columns of numbers")
        column = extra[0]
        if word not in column.lower():                     # the site may answer with another chart: bananas must be bananas
            raise Hold(f"expected {word}, but the file has '{column[:60]}'")
        code, year = next(c for c in rows.fieldnames if c.lower() == "code"), next(c for c in rows.fieldnames if c.lower() == "year")
    for r in rows:
        c = LANDS["iso3"].get(r[code])
        if c and r[column] not in ("", None):
            out.setdefault(c, {})[int(r[year])] = float(r[column])
    return out


def football(what: str, since: int, today: date) -> dict:
    out, last = {}, today.year - (today.month < 12)        # only years that are (nearly) over
    for r in csv.DictReader(io.StringIO(get(FOOTBALL))):
        y = int(r["date"][:4])
        if y < since or y > last or not r["home_score"].isdigit() or not r["away_score"].isdigit() or what.startswith("wc") and r["tournament"] != "FIFA World Cup":
            continue
        a, b = int(r["home_score"]), int(r["away_score"])
        for team, mine, other in ((r["home_team"], a, b), (r["away_team"], b, a)):
            c = LANDS["football"].get(team)
            if c:
                got = out.setdefault(c, {})
                got[y] = got.get(y, 0) + (mine if what.endswith("goals") else mine > other)
    years = range(since, max(max(v) for v in out.values()) + 1)
    total = {}
    for c, v in out.items():
        n, total[c] = 0, {}
        for y in years:
            n += v.get(y, 0)
            total[c][y] = float(n)
    return total


def load(topic: dict, today: date) -> dict:
    s, code = topic["src"], topic["code"]
    if s == "wb":
        return world_bank(code)
    if s == "energy":
        return table(get(ENERGY), "iso_code", "year", code)
    if s == "owid":
        return table(get(f"https://ourworldindata.org/grapher/{code}.csv?v=1&csvType=full&useColumnShortNames=false{topic.get('more', '')}"), "", "", None, topic["word"])
    return football(code, topic["since"], today)


def clean(topic: dict, raw: dict, people: dict | None, today: date) -> dict:
    """Which years, which countries, no strange numbers. Returns years, data (country: value for every year), gaps, all checked."""
    if topic.get("min_pop"):
        raw = {c: v for c, v in raw.items() if people and people.get(c) and people[c][max(people[c])] >= topic["min_pop"] * 1e6}
    raw = {c: {y: x for y, x in v.items() if y >= topic["since"]} for c, v in raw.items()}
    raw = {c: v for c, v in raw.items() if len(v) >= 2}
    if len(raw) < 12:
        raise Hold(f"only {len(raw)} countries have numbers")
    newest = max(max(v) for v in raw.values())
    have = lambda y: sum(1 for v in raw.values() if max(v) >= y)
    end = next((y for y in range(newest, newest - 6, -1) if have(y) >= .85 * have(newest - 5)), None)
    if not end or end < today.year - 6:
        raise Hold(f"the numbers are too old ({newest})")
    start = next((y for y in range(topic["since"], end) if sum(1 for v in raw.values() if min(v) <= y) >= .5 * len(raw)), None)
    fixed = topic.get("change") or topic.get("ratio") or topic.get("count")
    while start is not None and not fixed:                 # a big country that joins later (such as Russia in 1992) means that the first years were not complete
        late = [min(v) for v in raw.values() if start < min(v) < end and v[min(v)] >= sorted((x.get(min(v), 0) for x in raw.values()), reverse=True)[4]]
        if not late: break
        start = max(late)
    if start is None or end - start < 12:
        raise Hold("too few years")
    if (topic.get("change") or topic.get("ratio")) and start != topic["since"]:
        raise Hold(f"the numbers start in {start}, but the text says {topic['since']}")

    # a big country without a new number must not quietly disappear
    for v in ([] if topic.get("count") else [end]):
        level = sorted((x[max(y for y in x if y <= end)] for x in raw.values() if max(x) >= end and min(x) <= end), reverse=True)[9]
        gone = [c for c, x in raw.items() if end - 5 <= max(x) < end and x[max(x)] > level]
        if gone and not (topic.get("change") or topic.get("ratio")):
            raise Hold(f"no {end} number for {', '.join(LANDS['names'][c] for c in gone)}, which may belong in the top ten")
    data, gaps = {}, set()
    for c, v in raw.items():
        ys = sorted(v)
        if ys[-1] < end or (ys[0] > start and (topic.get("change") or topic.get("ratio"))):
            continue
        if any(b - a > 6 for a, b in zip(ys, ys[1:]) if b > start):
            continue
        row = []
        for y in range(start, end + 1):
            if y in v:
                row.append(v[y])
            elif y < ys[0]:
                row.append(None)                          # it joins the race when its numbers start
            else:
                a, b = max(q for q in ys if q < y), min(q for q in ys if q > y)
                row.append(v[a] + (v[b] - v[a]) * (y - a) / (b - a))
                gaps.add(c)
        data[c] = row
    if topic["fmt"] == "pct" and any(x is not None and not -.01 <= x <= 100.5 for v in data.values() for x in v):
        raise Hold("a share is under 0 or over 100")
    if any(x is not None and x < 0 for v in data.values() for x in v):
        raise Hold("a number is under zero")
    base = {c: list(v) for c, v in data.items()}
    if topic.get("change"):
        data = {c: [x - v[0] for x in v] for c, v in data.items()}
    if topic.get("ratio"):
        data = {c: [x / v[0] for x in v] for c, v in data.items() if v[0]}
    top = sorted(data, key=lambda c: -(data[c][-1] or 0))[:10]

    # sudden jumps in the countries people will see
    show = 10
    for place, c in enumerate(top):
        v = base[c]
        for i in range(1, len(v)):
            a, b = v[i - 1], v[i]
            if a is None or topic.get("count"):
                continue
            big = max(x for x in v if x is not None)
            if max(a, b) > .15 * big and (b > 6 * a or a > 6 * b):
                show = min(show, place); why = f"{LANDS['names'][c]} jumps from {a:g} to {b:g} in {start + i}"
            if not topic.get("wild") and topic["fmt"] in ("pct", "pts") and abs(b - a) > 5:
                show = min(show, place); why = f"{LANDS['names'][c]} jumps from {a:.1f}% to {b:.1f}% in {start + i}"
    if show < 7:                                           # a strange number near the top: hold it. Lower down: show only the places above it.
        raise Hold(why)
    return {"years": list(range(start, end + 1)), "data": data, "base": base, "gaps": bool(gaps & set(top[:show])), "top": top[:show], "show": show}
