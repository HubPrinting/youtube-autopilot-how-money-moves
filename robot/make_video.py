"""Turn one content spec (content/queue/*.json) into a finished video (+ thumbnail for long videos).

usage: python robot/make_video.py content/queue/<spec>.json [out_dir] [--stills]
"""
import hashlib, json, subprocess, sys, time
from pathlib import Path
import numpy as np, soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
import media
from media import SR, log

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "robot" / "engine"
SIZES = {"short": (1080, 1920), "long": (1920, 1080)}


def words_of(lines):
    return [w[: w.rfind("|")] if "|" in w else w for line in lines for w in line]


def build(spec_path: Path, out: Path):
    spec = json.loads(spec_path.read_text())
    chan = json.loads((ROOT / "channel.json").read_text())
    fmt = spec.get("format", "short")
    W, H = SIZES[fmt]
    work = out / "work"; work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    paper, grains = media.make_textures(work, W, H)

    # images
    files = {}
    for name, im in spec.get("images", {}).items():
        files[name] = media.make_image(name, im, work)
        log("image", name)
    log(f"images done in {time.time() - t0:.0f}s")
    media.free_models()

    # voice, scene by scene
    voice = [np.zeros(int(0.12 * SR), np.float32)]
    t = 0.12; segs = []; pops = []; ticks = []
    for i, sc in enumerate(spec["scenes"]):
        a, ww = media.speak(sc["say"], sc.get("voice", chan["voice"]), sc.get("speed", chan["voice_speed"]))
        dur = len(a) / SR
        disp = words_of(sc["lines"])
        rel = media.align(disp, ww, dur)
        wt = [round(t + r - 0.05, 3) for r in rel]
        if i == 0:
            wt = [max(0.0, x) for x in wt]
        gap = sc.get("pause", 0.12)
        els = []
        for e in sc.get("els", []):
            e = dict(e)
            if "img" in e:
                e["file"] = files[e.pop("img")].as_uri()
            at = 0.0 if e.get("atw", 0) == "start" else wt[min(int(e.get("atw", 0)), len(wt) - 1)]
            e["at"] = round(max(0.0, at + e.get("lag", 0)), 3)
            if i == 0 and e.get("atw", 0) in (0, "start"):
                e["at"] = 0.0  # hook visuals on the very first frame
            els.append(e)
            if e["type"] in ("img", "photo", "follow"):
                pops.append(e["at"])
        segs.append(dict(start=0.0 if i == 0 else round(t - 0.06, 3), end=round(t + dur + gap, 3), bg=sc.get("bg", "paper"),
                         pos=sc.get("pos", "top" if fmt == "short" else "left"), split=sc.get("split"), block=sc.get("block"),
                         lines=sc["lines"], wt=wt, els=els))
        ticks += wt
        voice += [a, np.zeros(int(gap * SR), np.float32)]
        t += dur + gap
    chapters = [dict(t=segs[i]["start"], title=sc["chapter"]) for i, sc in enumerate(spec["scenes"]) if sc.get("chapter")]
    if chapters:
        chapters[0]["t"] = 0.0
        (out / "chapters.json").write_text(json.dumps(chapters))
    total = t + (0.9 if fmt == "short" else 1.5)
    segs[-1]["end"] = total
    log(f"voice done: {total:.1f}s of video, {time.time() - t0:.0f}s elapsed")
    media.free_models()

    raw = work / "voice_raw.wav"; sf.write(raw, np.concatenate(voice), SR)
    proc = work / "voice.wav"; media.energize(raw, proc)
    v, _ = sf.read(proc, dtype="float32")
    audio = work / "audio.wav"
    media.mix_audio(v, total, pops, ticks, seed=int(hashlib.sha1(spec["id"].encode()).hexdigest(), 16) % 1000, out=audio)

    TL = dict(w=W, h=H, fps=30, format=fmt, total=round(total, 3), segs=segs, audio=str(audio),
              paper=paper.as_uri(), grain=[g.as_uri() for g in grains],
              channel=dict(name=chan["name"], handle=chan["handle"], tagline=chan["tagline"], accent=chan["accent"]),
              label=spec.get("label", ""))
    tl_path = work / "timeline.json"; tl_path.write_text(json.dumps(TL))
    return spec, TL, tl_path, files, paper, grains, chan


def render(tl_path, mp4):
    subprocess.run(["node", str(ENGINE / "render.js"), str(tl_path), str(mp4)], check=True)


def thumbnail(spec, TL, files, out: Path):
    th = spec.get("thumbnail")
    if not th:
        return None
    els = []
    for e in th.get("els", []):
        e = dict(e)
        if "img" in e:
            e["file"] = files[e.pop("img")].as_uri()
        e["at"] = 0.0; els.append(e)
    n = len(words_of(th["lines"]))
    seg = dict(start=0.0, end=10.0, bg=th.get("bg", "black"), pos=th.get("pos", "left"), split=th.get("split"),
               block=th.get("block"), lines=th["lines"], wt=[0.0] * n, els=els)
    T2 = dict(TL, segs=[seg], total=10.0, thumb_at=4.0)
    p = out / "work" / "thumb_tl.json"; p.write_text(json.dumps(T2))
    big = out / "work" / "thumb_big.jpg"
    subprocess.run(["node", str(ENGINE / "render.js"), str(p), "--thumb", str(big)], check=True)
    jpg = out / "thumbnail.jpg"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(big), "-vf", "scale=1280:720", "-q:v", "3", str(jpg)], check=True)
    return jpg


def main():
    spec_path = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else ROOT / "output" / spec_path.stem
    out.mkdir(parents=True, exist_ok=True)
    spec, TL, tl_path, files, *_ = build(spec_path, out)
    if "--stills" in sys.argv:
        times = [round(min(s["end"] - 0.1, s["wt"][-1] + 0.7), 2) for s in TL["segs"]]
        subprocess.run(["node", str(ENGINE / "render.js"), str(tl_path), "--stills", str(out / "stills"), ",".join(map(str, times))], check=True)
    else:
        render(tl_path, out / "video.mp4")
    th = thumbnail(spec, TL, files, out)
    log("done", out, "thumbnail" if th else "")


if __name__ == "__main__":
    main()
