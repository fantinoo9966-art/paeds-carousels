"""Collect the posts the robot made into the Desktop, ready to upload by hand (manual mode, user 19 Dec 2026).

Run by double-clicking "Get today's posts.bat" on the Desktop. It:
  1. updates this folder from GitHub,
  2. copies every new carousel (made from START_DATE on) into  Desktop\\Insta reels\\Ready to post\\<date> Carousel - <topic>\\
     (slide images in order + CAPTION.txt),
  3. hands out ONE Reel per day (Parents and PG on alternate days, the other if one side is empty):
     downloads the video into  Ready to post\\<date> Reel - <title>.mp4  with its CAPTION.txt, and marks it
     "delivered" on GitHub so the nightly Reel maker makes the next one.
Running it twice on the same day doesn't hand out a second Reel. Nothing is ever uploaded to Instagram.
"""
import datetime
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = Path.home() / "OneDrive" / "Desktop" / "Insta reels" / "Ready to post"
LOG = OUT / ".collected.json"  # what was already copied (local record)
START_DATE = "2026-12-19"
RAW = "https://raw.githubusercontent.com/{repo}/reel-files/{name}"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r


def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "", name).strip()[:70]


def caption_file(path: Path, kind: str, cover: str, caption: str) -> None:
    path.write_text(f"{kind}\nCOVER:   {cover}\n\n----- COPY EVERYTHING BELOW THIS LINE -----\n\n{caption.strip()}\n", encoding="utf-8")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {"carousels": [], "reel_days": {}}
    print("Getting the latest from GitHub...")
    git("pull", "-q", "--ff-only", "origin", "main")
    today = datetime.datetime.now(IST).date()
    got = []

    # ---- carousels
    for sj in sorted((REPO / "posts").glob("*/slides.json")):
        d = sj.parent
        try:
            data = json.loads(sj.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("slot") == "drug" or str(data.get("ist_date", d.name[:10])) < START_DATE or d.name in log["carousels"]:
            continue
        slides = sorted(d.glob("slide*.jpg"))
        if not slides:
            continue
        kind = "MBBS" if data.get("slot") == "morning" else "PG"
        folder = OUT / safe(f"{data.get('ist_date', d.name[:10])} Carousel ({kind}) - {data.get('topic', d.name)}")
        folder.mkdir(exist_ok=True)
        for i, s in enumerate(slides, 1):
            shutil.copy2(s, folder / f"{i:02d}.jpg")
        cap = (d / "caption.txt").read_text(encoding="utf-8") if (d / "caption.txt").exists() else data.get("caption", "")
        caption_file(folder / "CAPTION.txt", f"CAROUSEL ({kind}) - upload the images in order 01, 02, 03...", "slide 01", cap)
        log["carousels"].append(d.name)
        got.append(f"Carousel ({kind}): {data.get('topic', d.name)}  ({len(slides)} slides)")

    # ---- one Reel per day
    key = today.isoformat()
    if key not in log["reel_days"]:
        sys.path.insert(0, str(REPO / "agent"))
        import publish_reel  # noqa: E402
        first = "reel_morning" if today.toordinal() % 2 == 1 else "reel_evening"
        order = [first, "reel_evening" if first == "reel_morning" else "reel_morning"]
        reel = next((publish_reel.pending(s) for s in order if publish_reel.pending(s)), None)
        if reel is None:
            got.append("Reel: none ready yet (GitHub makes more every night)")
        else:
            meta = json.loads((reel / "reel.json").read_text(encoding="utf-8"))
            title = meta.get("source", reel.name).replace(".mp4", "")
            title = re.sub(r"^\d{4}-\d\d-\d\d-\d+-", "", title)
            aud = "Parents" if meta.get("slot") == "reel_morning" else "PG"
            repo = re.search(r"github\.com[:/](.+?)(\.git)?$", git("remote", "get-url", "origin").stdout.strip()).group(1)
            mp4 = OUT / safe(f"{key} Reel ({aud}) - {title}.mp4")
            print(f"Downloading the {aud} Reel...")
            urllib.request.urlretrieve(RAW.format(repo=repo, name=f"{reel.name}.mp4"), mp4)
            cover = f"about {meta.get('thumb_ms', 2000) // 1000} seconds"
            caption_file(mp4.with_name(mp4.stem + " - CAPTION.txt"), f"REEL ({aud})", cover, (reel / "caption.txt").read_text(encoding="utf-8"))
            (reel / "delivered.json").write_text(json.dumps({"delivered_on": key, "to": "Desktop, posted by hand"}, indent=2), encoding="utf-8")
            git("add", str((reel / "delivered.json").relative_to(REPO)))
            git("commit", "-q", "-m", f"Reel {reel.name} collected for manual posting")
            if git("push", "-q", "origin", "main", check=False).returncode:
                git("pull", "-q", "--rebase", "origin", "main")
                git("push", "-q", "origin", "main")
            log["reel_days"][key] = reel.name
            got.append(f"Reel ({aud}): {title}")
    else:
        got.append("Reel: today's Reel was already collected")

    LOG.write_text(json.dumps(log, indent=2), encoding="utf-8")
    print("\nReady to post, in Desktop > Insta reels > Ready to post:")
    for g in got or ["Nothing new yet. The carousel is made after 10:30 AM."]:
        print("  -", g)
    subprocess.run(["explorer", str(OUT)])


if __name__ == "__main__":
    main()
