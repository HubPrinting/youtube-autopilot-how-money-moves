"""Compact script format (.hmm) -> video spec JSON.

usage: python robot/dsl.py content/scripts/<file>.hmm [...]   (writes content/queue/<id>.json)

Format
------
id: 2026-12-17-long-costco
format: long                      # short | long
publish_date: 2026-12-17
label: Ep. 002
title: Why Costco's Hot Dog Is Still $1.50
tags: costco, how costco makes money, ...
description:
  Free text, several lines, indented by two spaces.
source: Costco annual report (10-K) ...          # repeatable
image hotdog: hot dog with mustard, food product photo | seed=31
image aisle: warehouse store aisle with tall shelves | seed=44 | photo | wide
thumbnail: black left | Why is this / *still* / [$1.50?] | @img hotdog | @circle

== paper left                    # new scene: background + position (+ optional "pause=0.3")
say: This hot dog has cost a dollar fifty since 1985.
show: This hot dog / has cost / !!$1.50!! / since *1985.*
@img hotdog atw=start            # elements; key=value overrides x y w h rot atw lag dir caption color
@circle atw=3

Word marks in "show" (lines split by " / "):
  plain = small   ^word^ = medium   **word** = big   !!word!! = huge   *word* = serif italic
  [word] = red box   {word} = red   #95%# = counting number
Multi-word marks work: *franchise owner*  [the money.]
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = [(r"\^(.+?)\^", "m"), (r"!!(.+?)!!", "x"), (r"\*\*(.+?)\*\*", "b"), (r"\*(.+?)\*", "i"),
         (r"\[(.+?)\]", "r"), (r"\{(.+?)\}", "c"), (r"#(.+?)#", "counter")]

DEFAULTS = {
    "long": {"left": dict(x=1400, y=540, w=700), "right": dict(x=520, y=540, w=700), "top": dict(x=960, y=760, w=520),
             "center": dict(x=1500, y=560, w=520), "split": dict(x=960, y=820, w=360)},
    "short": {"top": dict(x=540, y=1340, w=640), "center": dict(x=540, y=1380, w=420), "split": dict(x=540, y=1450, w=300)},
}


def parse_line(line):
    """'a !!burger!! *company.*' -> ['a|s','burger|x','company.|i']"""
    out, pos = [], 0
    pat = re.compile("|".join(f"(?:{p})" for p, _ in MARKS))
    for m in pat.finditer(line):
        out += [w + "|s" for w in line[pos:m.start()].split()]
        groups = m.groups()
        for gi, g in enumerate(groups):
            if g is not None:
                style = MARKS[gi][1]
                ws = g.split()
                out += [w + "|" + style for w in (ws if style not in ("counter", "r", "c") else [g])]
                break
        pos = m.end()
    out += [w + "|s" for w in line[pos:].split()]
    return out


def parse_show(s):
    return [parse_line(part.strip()) for part in s.split(" / ") if part.strip()]


def num(v):
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def parse_el(text, fmt, pos, last_img):
    parts = text[1:].split()
    typ, args = parts[0], parts[1:]
    e = {"type": typ}
    kv = {}
    rest = []
    KNOWN = {"x", "y", "w", "h", "rot", "atw", "lag", "dir", "caption", "color"}
    for a in args:
        if "=" in a and a.split("=", 1)[0] in KNOWN:
            k, v = a.split("=", 1); kv[k] = num(v)
        else:
            rest.append(a)
    base = dict(DEFAULTS[fmt].get(pos, DEFAULTS[fmt]["top" if fmt == "short" else "left"]))
    if typ in ("img", "photo"):
        e["img"] = rest[0]; e.update(base); e["rot"] = kv.pop("rot", -4 if len(e["img"]) % 2 else 4)
        if typ == "photo": e["w"] = int(base["w"] * 1.05)
    elif typ in ("circle", "xmark"):
        ref = last_img or base
        e.update(x=ref["x"], y=ref["y"], w=int(ref["w"] * (1.25 if typ == "circle" else 0.8)))
        if typ == "circle": e["h"] = int(e["w"] * 0.8)
    elif typ == "arrow":
        e.update(x=base["x"], y=base["y"] + (300 if fmt == "long" else 0), w=300, h=140, dir=rest[0] if rest else "right")
    elif typ == "bars":
        # @bars Label=1.5=$1.50 Label2=4.46=$4.46=hi   (spaces in labels as _)
        items = []
        for r in rest:
            f = r.split("=")
            it = {"label": f[0].replace("_", " "), "value": float(f[1]), "label_value": f[2].replace("_", " ") if len(f) > 2 else f[1]}
            if len(f) > 3 and f[3] == "hi": it["hi"] = True
            items.append(it)
        e.update(x=base["x"], y=base["y"], h=420 if fmt == "long" else 520, items=items)
    elif typ == "follow":
        if fmt == "long" and pos == "center":   # centered text fills the middle: put the button under it
            e.update(x=960, y=900, lag=0.4)
        else:
            e.update(x=base["x"] if fmt == "long" else 540, y=base["y"] if fmt == "long" else 1350, lag=0.4)
    if "caption" in kv: kv["caption"] = str(kv["caption"]).replace("_", " ")
    e.update(kv)
    if typ in ("img", "photo"):
        last_img.clear(); last_img.update(x=e["x"], y=e["y"], w=e["w"])
    e.setdefault("atw", 1 if typ not in ("follow",) else 0)
    return e


def convert(path: Path):
    spec = {"youtube": {}, "images": {}, "scenes": [], "sources": []}
    lines = path.read_text().splitlines()
    i = 0; scene = None; last_img = {}
    fmt = "short"
    while i < len(lines):
        raw = lines[i]; line = raw.split("  #")[0].rstrip() if not raw.startswith("  ") else raw.rstrip()
        i += 1
        if not line.strip():
            continue
        if line.startswith("== "):
            f = line[3:].split()
            scene = {"bg": f[0], "pos": f[1] if len(f) > 1 else ("top" if fmt == "short" else "left"), "els": []}
            for x in f[2:]:
                k, v = x.split("="); scene[k] = num(v)
            spec["scenes"].append(scene); last_img = {}
            continue
        if scene is not None:
            if line.startswith("say:"): scene["say"] = line[4:].strip()
            elif line.startswith("show:"): scene["lines"] = parse_show(line[5:].strip())
            elif line.startswith("chapter:"): scene["chapter"] = line[8:].strip()
            elif line.startswith("@"): scene["els"].append(parse_el(line.strip(), fmt, scene["pos"], last_img))
            else: raise SystemExit(f"{path}:{i}: don't understand: {line}")
            continue
        k, _, v = line.partition(":"); v = v.strip()
        if k in ("id", "format", "publish_date", "label"):
            spec[k] = v
            if k == "format": fmt = v
        elif k == "title": spec["youtube"]["title"] = v
        elif k == "tags": spec["youtube"]["tags"] = [t.strip() for t in v.split(",") if t.strip()]
        elif k == "source": spec["sources"].append(v)
        elif k == "description":
            buf = []
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                buf.append(lines[i][2:]); i += 1
            spec["youtube"]["description"] = "\n".join(buf).strip()
        elif k.startswith("image "):
            name = k[6:].strip(); f = [x.strip() for x in v.split("|")]
            im = {"prompt": f[0]}
            for x in f[1:]:
                if x.startswith("seed="): im["seed"] = int(x[5:])
                elif x == "photo": im["cutout"] = False
                elif x == "wide": im["wide"] = True
            spec["images"][name] = im
        elif k == "thumbnail":
            f = [x.strip() for x in v.split("|")]
            bg, pos = (f[0].split() + ["left"])[:2]
            th = {"bg": bg, "pos": pos, "lines": [parse_line(p.strip()) for p in f[1].split(" / ")], "els": []}
            li = {}
            for x in f[2:]:
                e = parse_el(x, fmt, pos, li); e.pop("atw", None); e.pop("lag", None)
                if e["type"] == "img": e["w"] = int(e["w"] * 1.15)
                if e["type"] == "circle": e["w"] = int(li["w"] * 1.25 * 1.15); e["h"] = int(e["w"] * 0.72)
                th["els"].append(e)
            spec["thumbnail"] = th
        else:
            raise SystemExit(f"{path}:{i}: unknown header '{k}'")
    # checks
    for n, sc in enumerate(spec["scenes"]):
        for need in ("say", "lines"):
            if need not in sc: raise SystemExit(f"{path}: scene {n + 1} has no '{need}'")
        nw = sum(len(l) for l in sc["lines"])
        for e in sc["els"]:
            if e.get("img") and e["img"] not in spec["images"]: raise SystemExit(f"{path}: scene {n + 1} uses unknown image {e['img']}")
            if isinstance(e.get("atw"), int) and e["atw"] >= nw: e["atw"] = nw - 1
    out = ROOT / "content" / "queue" / f"{spec['id']}.json"
    out.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    words = sum(len(s["say"].split()) for s in spec["scenes"])
    print(f"{out.name}: {len(spec['scenes'])} scenes, {words} spoken words (~{words / 2.9:.0f}s), {len(spec['images'])} images")
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        convert(Path(p))
