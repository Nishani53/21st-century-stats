"""Puts the Bhagavad Gita series on Instagram (@divinee_dharma), through Buffer. The reels and pictures are in the folder gita/.

    python gita.py check     is the Instagram account connected, and what comes next? (posts nothing)
    python gita.py post      post the next one now (never more than one a day)
    python gita.py auto      the same, but only on or after its date, and only after a first one went up with "post"
"""
from __future__ import annotations
import json, os, re, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from tiktok import ask, follow, send, stop, when

HERE = Path(__file__).parent; BOX = HERE / "gita"; BOOK = HERE / "gita.json"; NAME = "divinee_dharma"
REPO = os.environ.get("GITHUB_REPOSITORY", "Nishani53/21st-century-stats"); SHA = os.environ.get("GITHUB_SHA", "main")
ET = ZoneInfo("America/New_York")


def now() -> datetime: return datetime.now(timezone.utc)
def load() -> list: return json.loads(BOOK.read_text(encoding="utf-8")) if BOOK.exists() else []
def save(done: list): BOOK.write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def five(words: str) -> str:
    """Instagram takes 5 hashtags at most. #gita goes first, because #bhagavadgita says the same."""
    tags = re.findall(r"#\w+", words); extra = len(tags) - 5
    for t in (["#gita"] if "#bhagavadgita" in tags and "#gita" in tags else []) + tags[::-1]:
        if extra <= 0: break
        words, n = re.subn(rf" ?{t}\b", "", words, count=1); extra -= n
    return words.strip()


def plan() -> list[dict]:
    """Every folder is one post and starts with its date: 2027-01-05-week-1-post. Inside: caption.txt, and reel.mp4 or 1.jpg, 2.jpg, ..."""
    out = []
    for d in sorted(p for p in BOX.iterdir() if p.is_dir()):
        words = five((d / "caption.txt").read_text(encoding="utf-8").strip()); reel = d / "reel.mp4"
        pics = sorted(d.glob("*.jpg"), key=lambda p: int(p.stem))
        if not words or len(words) > 2200 or reel.exists() == bool(pics) or len(pics) > 10: stop(f"Something is wrong in the folder {d.name}.")
        out.append({"id": d.name, "date": d.name[:10], "text": words, "reel": reel if reel.exists() else None, "pics": pics})
    return out


def channel() -> tuple[str, dict]:
    seen = []
    for o in ask("{ account { organizations { id } } }")["account"]["organizations"]:
        for c in ask("{ channels(input: {organizationId: %s}) { id name service isDisconnected } }" % json.dumps(o["id"]))["channels"]:
            if c["service"] != "instagram": continue
            seen.append(c["name"])
            if c["name"].lower().lstrip("@") == NAME:
                if c["isDisconnected"]: stop("Instagram is disconnected in Buffer. Open Buffer and connect it again.")
                return o["id"], c
    stop(f"@{NAME} is not connected in Buffer yet." + (f" I only see: {', '.join(seen)}." if seen else ""))


def find(org: str, ch: str, me: dict) -> dict | None:
    """Did Buffer make this post, even if its answer never came?"""
    q = "{ posts(input: {organizationId: %s, sort: [{ field: createdAt, direction: desc }], filter: {channelIds: [%s]}}) { edges { node { id text status createdAt externalLink } } } }" % (json.dumps(org), json.dumps(ch))
    for e in ask(q)["posts"]["edges"]:
        p = e["node"]
        if (p.get("text") or "").strip()[:40] == me["start"] and when(p["createdAt"]) >= when(me["time"]) - timedelta(minutes=1): return p
    return None


def recheck(done: list, org: str, ch: str):
    for d in done:
        if d["status"] == "sent": continue
        try: p = find(org, ch, d)
        except (SystemExit, requests.RequestException) as e: print("  could not look:", e); return
        if p and p["status"] in ("sent", "error"):
            d["status"], d["link"] = p["status"], p.get("externalLink") or ""
            if p["status"] == "sent": d.pop("problem", None); print("already on Instagram:", d["id"])
            save(done)


def publish(ch: str, x: dict, assets: list) -> tuple[str, str]:
    """(id, problem). Asked once only: a second try could make a second post."""
    q = "mutation P($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"
    ig = {"type": "reel" if x["reel"] else "post", "shouldShareToFeed": True}
    if x["reel"]: ig["isAiGenerated"] = True                      # the voice is made by a computer, and Instagram asks to say so
    r = ask(q, {"input": {"text": x["text"], "channelId": ch, "schedulingType": "automatic", "mode": "customScheduled", "dueAt": (now() + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "assets": assets, "metadata": {"instagram": ig}}}, tries=1)["createPost"]
    return (r["post"]["id"], "") if r.get("post") else ("", r.get("message") or r["__typename"])


def links(x: dict) -> list:
    out = []
    for i, p in enumerate(x["pics"], 1):
        u = f"https://raw.githubusercontent.com/{REPO}/{SHA}/gita/{x['id']}/{p.name}"
        if requests.head(u, timeout=60, allow_redirects=True).status_code != 200: stop(f"The picture is not online: {u}")
        out.append({"image": {"url": u, "metadata": {"altText": f"{x['text'].splitlines()[0]} Picture {i} of {len(x['pics'])}."[:400]}}})
    return out


def main(what: str) -> int:
    done, today = load(), now().astimezone(ET).date().isoformat()
    shut = {d["id"] for d in done if d["status"] != "error" or d["tries"] >= 2}
    line = [x for x in plan() if x["id"] not in shut]
    if what == "auto":
        if os.environ.get("GITA", "").strip().lower() == "off" or not done: print("The automatic posts start after the first one went up with \"post\"."); return 0
        line = [x for x in line if x["date"] <= today]
        if not line and all(d["status"] == "sent" for d in done): print("Nothing to post today."); return 0
    org, ch = channel(); print("Instagram account:", ch["name"]); recheck(done, org, ch["id"])
    if not line: print("Nothing to post now."); return 0
    x = line[0]; print(f"next: {x['id']} ({'reel' if x['reel'] else str(len(x['pics'])) + ' pictures'})\n\n{x['text']}\n")
    if what == "check": return 0
    if any(d["status"] != "error" and when(d["time"]).astimezone(ET).date().isoformat() == today for d in done): print("One is up today already. The next one comes another day."); return 0
    assets = [{"video": {"id": send(x["reel"], org)}}] if x["reel"] else links(x)
    old = next((d for d in done if d["id"] == x["id"]), None)
    me = {"id": x["id"], "start": x["text"][:40], "time": now().isoformat(timespec="seconds"), "status": "unknown", "tries": (old or {}).get("tries", 0) + 1}
    done = [d for d in done if d is not old] + [me]; save(done)     # written down first: never the same post twice
    try: pid, bad = publish(ch["id"], x, assets)
    except (SystemExit, requests.RequestException) as e:
        print("no clear answer, looking for the post:", e); pid, bad = "", str(e).replace("::error::", "")
        for _ in range(6):
            time.sleep(20); p = find(org, ch["id"], me)
            if p: pid, bad = p["id"], ""; break
    if pid: me["status"], me["link"], bad = follow(pid)
    else: me["status"] = "error"
    if bad: me["problem"] = bad[:300]
    save(done)
    if me["status"] == "error": stop(f"Instagram did not take it: {bad}")
    print("On Instagram:" if me["status"] == "sent" else "Buffer is still working on it:", me.get("link") or x["id"])
    left = len([z for z in plan() if z["id"] not in {d["id"] for d in done}]); print("still waiting in the folder:", left)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"left={left}\n")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a not in ("check", "post", "auto"): print(__doc__); sys.exit(1)
    sys.exit(main(a))
