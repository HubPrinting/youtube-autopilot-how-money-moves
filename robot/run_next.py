"""Daily job: take the next queued spec of a format, make the video, upload it, move the spec to published/.

usage: python robot/run_next.py short|long [--no-upload]
"""
import datetime as dt, json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "robot"))


def pick(fmt):
    today = dt.date.today().isoformat()
    for p in sorted((ROOT / "content" / "queue").glob("*.json")):
        s = json.loads(p.read_text())
        if s.get("format", "short") == fmt and s.get("publish_date", "0000") <= today:
            return p
    # nothing due today: take the oldest of this format anyway so the channel never misses a day
    for p in sorted((ROOT / "content" / "queue").glob("*.json")):
        if json.loads(p.read_text()).get("format", "short") == fmt:
            return p
    return None


def main():
    fmt = sys.argv[1] if len(sys.argv) > 1 else "short"
    spec_path = pick(fmt)
    if not spec_path:
        print(f"::warning::No {fmt} video left in content/queue. Add new specs.")
        return
    print(f"[robot] making {spec_path.name}", flush=True)
    out = ROOT / "output" / spec_path.stem
    subprocess.run([sys.executable, str(ROOT / "robot" / "make_video.py"), str(spec_path), str(out)], check=True)
    video, thumb = out / "video.mp4", out / "thumbnail.jpg"
    spec = json.loads(spec_path.read_text())
    if (out / "chapters.json").exists():
        spec["_chapters"] = json.loads((out / "chapters.json").read_text())
    if "--no-upload" in sys.argv:
        print("[robot] --no-upload: video kept at", video)
        return
    from upload import upload
    chan = json.loads((ROOT / "channel.json").read_text())
    vid, privacy = upload(video, spec, chan, thumb if thumb.exists() else None)
    spec["published"] = dict(video_id=vid, url=f"https://youtu.be/{vid}", privacy=privacy,
                             at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    dst = ROOT / "content" / "published" / spec_path.name
    dst.write_text(json.dumps(spec, indent=2, ensure_ascii=False))
    spec_path.unlink()
    with open(ROOT / "content" / "published" / "LOG.md", "a") as f:
        f.write(f"- {spec['published']['at'][:16]} · {fmt} · [{spec['youtube']['title']}](https://youtu.be/{vid}) · {privacy}\n")
    print("[robot] published", vid)


if __name__ == "__main__":
    main()
