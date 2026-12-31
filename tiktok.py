"""Puts the videos on TikTok, through Buffer, after they are public on YouTube.

    python tiktok.py check     is the key good, which TikTok account, what comes next? (posts nothing)
    python tiktok.py post      post the oldest video that is not on TikTok yet (one per run)
    python tiktok.py auto      the same, but only after a first video went up with "post"
    python tiktok.py copy      keep a copy of every public long video in the release "videos" (The Better Nepal takes it from there)
"""
from __future__ import annotations
import base64, io, json, os, shutil, subprocess, sys, time, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests

HERE = Path(__file__).parent
API, UP = "https://api.buffer.com", "https://uploads.buffer.com/uploads"
REPO = os.environ.get("GITHUB_REPOSITORY", "Nishani53/21st-century-stats")
FILES = [("posted.json", "video.yml", "video", "video.mp4"), ("long.json", "long.yml", "long-video", "long.mp4")]
PIECE = 48 * 1024 * 1024
load = lambda n: json.loads((HERE / n).read_text(encoding="utf-8")) if (HERE / n).exists() else []
when = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
key = lambda v: v["video"].rsplit("/", 1)[-1]


def stop(why: str): raise SystemExit(f"::error::{why}")


def save(done: list): (HERE / "tiktok.json").write_text(json.dumps(done, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------- Buffer ----------
def head() -> dict:
    k = os.environ.get("BUFFER_KEY", "").strip()
    if not k: stop("The secret BUFFER_KEY is missing.")
    return {"Authorization": f"Bearer {k}", "User-Agent": "21st-century-stats/1.0"}


def ask(q: str, v: dict | None = None, tries: int = 3) -> dict:
    for n in range(tries):
        try: r = requests.post(API, json={"query": q, "variables": v or {}}, headers=head(), timeout=90)
        except requests.RequestException as e:
            if n == tries - 1: raise
            print(f"  Buffer: {type(e).__name__}"); time.sleep(10 * (n + 1)); continue
        if r.status_code in (429, 500, 502, 503, 504) and n < tries - 1: time.sleep(15 * (n + 1)); continue
        break
    if r.status_code in (401, 403): stop(f"Buffer did not accept the key ({r.status_code}). Make a new one and save it as BUFFER_KEY.")
    try: d = r.json()
    except ValueError: stop(f"Buffer answered {r.status_code} without data.")
    if d.get("errors"): stop("Buffer: " + "; ".join(str(e.get("message", e)) for e in d["errors"])[:600])
    if r.status_code != 200 or not d.get("data"): stop(f"Buffer answered {r.status_code}.")
    return d["data"]


def channel() -> tuple[str, dict]:
    for o in ask("{ account { organizations { id } } }")["account"]["organizations"]:
        for c in ask("{ channels(input: {organizationId: %s}) { id name service isDisconnected } }" % json.dumps(o["id"]))["channels"]:
            if c["service"] == "tiktok":
                if c["isDisconnected"]: stop("TikTok is disconnected in Buffer. Open Buffer and connect it again.")
                return o["id"], c
    stop("There is no TikTok channel in this Buffer account.")


def send(mp4: Path, org: str) -> str:
    """The file goes up in pieces. Nothing is posted here, so it is safe to start again."""
    b = lambda s: base64.b64encode(s.encode()).decode(); size = mp4.stat().st_size; data = mp4.read_bytes(); part = {"Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream"}; r = None
    for n in range(3):
        try:
            r = requests.post(UP, data=data[:PIECE], timeout=600, headers={**head(), **part, "Upload-Length": str(size), "Upload-Metadata": f"filename {b(mp4.name)},organizationId {b(org)}"}); at = min(PIECE, size)
            while r.status_code in (200, 201, 204) and at < size:
                where = requests.compat.urljoin(UP, where if at > PIECE else r.headers["Location"])
                r = requests.patch(where, data=data[at:at + PIECE], timeout=600, headers={**head(), **part, "Upload-Offset": str(at)}); at = min(at + PIECE, size)
            if r.status_code in (200, 201): break
            if r.status_code in (400, 401, 403, 413, 415): break
        except (requests.RequestException, KeyError) as e: print(f"  upload: {type(e).__name__}")
        time.sleep(20 * (n + 1))
    if r is None or r.status_code not in (200, 201): stop(f"Buffer did not take the file: {r.status_code if r is not None else 'no answer'} {r.text[:300] if r is not None else ''}")
    a = r.json(); a = a.get("asset", a); wait = 5
    for _ in range(20):
        if a.get("status") == "ready": return a["id"]
        if a.get("status") == "failed": stop("Buffer could not read the video file.")
        time.sleep(wait); wait = min(60, wait * 2)
        for e in ask("{ assets(input: {organizationId: %s, ids: [%s]}) { edges { node { id status } } } }" % (json.dumps(org), json.dumps(a["id"])))["assets"]["edges"]:
            if e["node"]["id"] == a["id"]: a = e["node"]
    stop("Buffer needed too long to prepare the video.")


def find(org: str, ch: str, me: dict) -> dict | None:
    """Did Buffer make this post, even if its answer never came?"""
    q = "{ posts(input: {organizationId: %s, sort: [{ field: createdAt, direction: desc }], filter: {channelIds: [%s]}}) { edges { node { id text status createdAt externalLink } } } }" % (json.dumps(org), json.dumps(ch))
    for e in ask(q)["posts"]["edges"]:
        p = e["node"]
        if (p.get("text") or "").startswith(me["title"]) and when(p["createdAt"]) >= when(me["time"]) - timedelta(minutes=1): return p
    return None


def recheck(done: list, org: str, ch: str):
    """Put right what was not clear in an earlier run."""
    for d in done:
        if d["status"] == "sent": continue
        try: p = find(org, ch, d)
        except (SystemExit, requests.RequestException) as e: print("  could not look:", e); return
        if p and p["status"] in ("sent", "error"):
            d["status"], d["buffer"], d["link"] = p["status"], p["id"], p.get("externalLink") or ""; save(done)
            if p["status"] == "sent": d.pop("problem", None); save(done); print("already on TikTok:", d["title"], d["link"])


def publish(ch: str, asset: str, text: str) -> tuple[str, str]:
    """(id, problem). Asked once only: a second try could make a second post. It goes out 3 minutes later, so Buffer can answer at once."""
    q = "mutation P($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"
    # The voice is made by a computer, so TikTok's label for AI is switched on.
    r = ask(q, {"input": {"text": text, "channelId": ch, "schedulingType": "automatic", "mode": "customScheduled", "dueAt": (datetime.now(timezone.utc) + timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "assets": [{"video": {"id": asset}}], "metadata": {"tiktok": {"isAiGenerated": True}}}}, tries=1)["createPost"]
    return (r["post"]["id"], "") if r.get("post") else ("", r.get("message") or r["__typename"])


def follow(pid: str) -> tuple[str, str, str]:
    p = {}
    for _ in range(40):
        time.sleep(15)
        try: p = ask("{ post(input: {id: %s}) { status externalLink error { message } } }" % json.dumps(pid))["post"]
        except (SystemExit, requests.RequestException) as e: print("  still asking:", e); continue
        if p["status"] in ("sent", "error"): break
    return p.get("status") or "unknown", p.get("externalLink") or "", (p.get("error") or {}).get("message", "")


# ---------- which video ----------
def public(v: dict) -> bool:
    """YouTube shows a small card for public videos only."""
    try: return requests.get("https://www.youtube.com/oembed", params={"url": f"https://www.youtube.com/watch?v={key(v)}", "format": "json"}, timeout=30).status_code == 200
    except requests.RequestException: return False


def waiting(done: list, now: datetime) -> list:
    """Not on TikTok yet, oldest first. After two problems a video is left alone."""
    shut = {d["video"] for d in done if d["status"] != "error" or d.get("tries", 1) >= 2}
    out = [(v, f) for f in FILES for v in load(f[0]) if key(v) not in shut and now - when(v["time"]) < timedelta(days=14)]
    return sorted(out, key=lambda x: x[0]["time"])


def fetch(v: dict, f: tuple) -> Path | None:
    """The finished file that GitHub kept from the run that made this video."""
    h = {"Authorization": f"Bearer {os.environ.get('GH_TOKEN', '')}", "Accept": "application/vnd.github+json"}; base = f"https://api.github.com/repos/{REPO}/actions"; t = when(v["time"])
    r = requests.get(f"{base}/workflows/{f[1]}/runs", params={"per_page": 50}, headers=h, timeout=60); r.raise_for_status()
    for run in r.json()["workflow_runs"]:
        if not when(run["run_started_at"]) - timedelta(minutes=1) <= t <= when(run["updated_at"]): continue
        q = requests.get(f"{base}/runs/{run['id']}/artifacts", headers=h, timeout=60); q.raise_for_status()
        for a in q.json()["artifacts"]:
            if a["name"] != f[2] or a["expired"]: continue
            z = requests.get(a["archive_download_url"], headers=h, timeout=600); z.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(z.content)) as box:
                if "long-cover.jpg" in box.namelist(): (HERE / "for-cover.jpg").write_bytes(box.read("long-cover.jpg"))
                if f[3] in box.namelist(): p = HERE / "for-tiktok.mp4"; p.write_bytes(box.read(f[3])); return p
    return None


def copy() -> int:
    gh = lambda *a: subprocess.run(["gh", "release", *a, "-R", REPO], capture_output=True, text=True); r = gh("view", "videos", "--json", "assets"); now = datetime.now(timezone.utc)
    if r.returncode and gh("create", "videos", "--title", "Videos", "--notes", "A copy of every public video.").returncode: stop("The release \"videos\" could not be made.")
    there = {a["name"] for a in json.loads(r.stdout)["assets"]} if r.returncode == 0 else set()
    for v in load("long.json"):
        if f"{key(v)}.mp4" in there or now - when(v["time"]) > timedelta(days=14) or not public(v): continue
        (HERE / "for-cover.jpg").unlink(missing_ok=True); mp4 = fetch(v, FILES[1])
        if not mp4: print("the file is not here any more:", v["title"]); continue
        for a, b in ((HERE / "for-cover.jpg", f"{key(v)}.jpg"), (mp4, f"{key(v)}.mp4")):          # the video last: when it is there, all is there
            if not a.exists(): continue
            shutil.copy(a, HERE / b); q = gh("upload", "videos", str(HERE / b), "--clobber"); (HERE / b).unlink()
            if q.returncode: stop(f"The copy was not saved: {q.stderr[:200]}")
        print("copied:", v["title"])
    return 0


def words(v: dict) -> str:
    if "twin" in v: return f"{v['title']}\n\nWhich country should be next? Tell me 👇\n\nSources and photo credits: youtu.be/{key(v)}\n\n#data #geography #history #learnontiktok"
    return (v.get("x") or f"{v['title']} 📊\n\nMake your guess before the end.\n\n#Data #world") + " #geography #learnontiktok"


def main(what: str) -> int:
    now = datetime.now(timezone.utc); done = load("tiktok.json")
    if what == "auto" and (os.environ.get("TIKTOK", "").strip().lower() == "off" or not done):
        print("The automatic posts start after a first video went up with \"post\"."); return 0
    if what == "auto" and not waiting(done, now) and all(d["status"] == "sent" for d in done): print("Everything is on TikTok already."); return 0
    org, ch = channel(); print("TikTok account:", ch["name"]); recheck(done, org, ch["id"]); line = waiting(done, now)
    for v, f in line:
        if not public(v): print("waiting until it is public on YouTube:", v["title"]); continue
        mp4 = fetch(v, f)
        if not mp4: print("the file is not here any more:", v["title"]); continue
        print(f"next: {v['title']} ({mp4.stat().st_size / 1e6:.0f} MB)\n\n{words(v)}\n")
        if what == "check": return 0
        asset = send(mp4, org); print("the file is at Buffer")
        old = next((d for d in done if d["video"] == key(v)), None); me = {"video": key(v), "title": v["title"], "time": now.isoformat(timespec="seconds"), "status": "unknown", "tries": (old or {}).get("tries", 0) + 1}
        done = [d for d in done if d is not old] + [me]; save(done)            # written down first: never the same video twice
        try: pid, bad = publish(ch["id"], asset, words(v))
        except (SystemExit, requests.RequestException) as e:
            print("no clear answer, looking for the post:", e); pid, bad = "", str(e).replace("::error::", "")
            for _ in range(6):
                time.sleep(20); p = find(org, ch["id"], me)
                if p: pid, bad = p["id"], ""; break
        if pid: me["buffer"] = pid; save(done); me["status"], me["link"], bad = follow(pid)
        else: me["status"] = "error"
        if bad: me["problem"] = bad[:300]
        save(done)
        if me["status"] == "error": stop(f"TikTok did not take it: {bad}")
        print("On TikTok:" if me["status"] == "sent" else "Buffer is still working on it:", me.get("link") or v["title"]); return 0
    print("Nothing to post now."); return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "copy": sys.exit(copy())
    if a not in ("check", "post", "auto"): print(__doc__); sys.exit(1)
    sys.exit(main(a))
