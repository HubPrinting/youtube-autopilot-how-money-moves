"""Upload a finished video (and thumbnail) to YouTube with the Data API v3.

Needs env: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
"""
import json, os, sys
from pathlib import Path
import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"


def access_token():
    missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if missing:
        sys.exit("Missing GitHub secrets: " + ", ".join(missing))
    r = requests.post(TOKEN_URL, data=dict(client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                                           refresh_token=os.environ["YT_REFRESH_TOKEN"], grant_type="refresh_token"), timeout=30)
    if r.status_code != 200:
        sys.exit(f"Could not get a YouTube access token ({r.status_code}): {r.text[:300]}\n"
                 "Check YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN, and that the OAuth app is 'In production'.")
    return r.json()["access_token"]


def chapters_text(chapters):
    def ts(t):
        t = int(t); return f"{t // 60}:{t % 60:02d}"
    ok = [c for i, c in enumerate(chapters) if i == 0 or c["t"] - chapters[i - 1]["t"] >= 10]
    return "\n\nChapters:\n" + "\n".join(f"{ts(c['t'])} {c['title']}" for c in ok) if len(ok) >= 3 else ""


def description(spec, chan):
    d = spec["youtube"]["description"].rstrip()
    d += chapters_text(spec.get("_chapters", []))
    if spec.get("sources"):
        d += "\n\nSources:\n" + "\n".join("• " + s for s in spec["sources"])
    return (d + chan.get("footer", ""))[:4900]


def upload(video: Path, spec: dict, chan: dict, thumb: Path = None):
    tok = access_token()
    yt = spec["youtube"]
    body = {
        "snippet": {"title": yt["title"][:100], "description": description(spec, chan), "tags": yt.get("tags", [])[:30],
                    "categoryId": chan.get("category_id", "27"), "defaultLanguage": chan.get("default_language", "en"),
                    "defaultAudioLanguage": chan.get("default_language", "en")},
        "status": {"privacyStatus": chan.get("privacy", "public"), "selfDeclaredMadeForKids": chan.get("made_for_kids", False),
                   "embeddable": True, "containsSyntheticMedia": chan.get("ai_disclosure", False)},
    }
    size = video.stat().st_size
    r = requests.post(UPLOAD_URL, params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                               "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)},
                      data=json.dumps(body), timeout=60)
    if r.status_code not in (200, 201):
        sys.exit(f"YouTube refused the upload ({r.status_code}): {r.text[:500]}")
    loc = r.headers["Location"]
    with open(video, "rb") as f:
        r = requests.put(loc, headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"}, data=f, timeout=1800)
    if r.status_code not in (200, 201):
        sys.exit(f"Video upload failed ({r.status_code}): {r.text[:500]}")
    vid = r.json()["id"]
    status = r.json().get("status", {})
    print(f"[upload] video id {vid}  privacy={status.get('privacyStatus')}  https://youtu.be/{vid}", flush=True)
    check(vid, spec, chan, tok)
    if thumb and thumb.exists():
        t = requests.post(THUMB_URL, params={"videoId": vid}, headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"},
                          data=thumb.read_bytes(), timeout=120)
        if t.status_code != 200:
            print(f"[upload] thumbnail not set ({t.status_code}). Custom thumbnails need a phone-verified channel: "
                  f"youtube.com/verify. {t.text[:200]}", flush=True)
        else:
            print("[upload] thumbnail set", flush=True)
    return vid, status.get("privacyStatus")


VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def check(vid, spec=None, chan=None, tok=None):
    """Read back what YouTube stored for a video. If a spec is given and the tags or
    description did not stick, write them again (needs the .../auth/youtube scope)."""
    tok = tok or access_token()
    h = {"Authorization": f"Bearer {tok}"}
    r = requests.get(VIDEOS_URL, params={"part": "snippet,status", "id": vid}, headers=h, timeout=30)
    if r.status_code != 200 or not r.json().get("items"):
        print(f"[check] could not read video {vid} ({r.status_code}): {r.text[:200]}", flush=True)
        return
    v = r.json()["items"][0]
    sn = v["snippet"]
    print(f"[check] {vid}  privacy={v['status'].get('privacyStatus')}  upload={v['status'].get('uploadStatus')}", flush=True)
    print(f"[check] title: {sn.get('title')}", flush=True)
    print(f"[check] tags stored ({len(sn.get('tags', []))}): {', '.join(sn.get('tags', [])) or 'NONE'}", flush=True)
    print("[check] description starts: " + sn.get("description", "")[:160].replace("\n", " / "), flush=True)
    sync_settings(v, chan or {}, h)
    if not spec:
        return
    want_tags = spec["youtube"].get("tags", [])[:30]
    want_desc = description(spec, chan or {})
    if sn.get("tags") and sn.get("description", "").strip():
        return
    body = {"id": vid, "snippet": {"title": sn["title"], "categoryId": sn["categoryId"],
                                   "description": (sn.get("description") or want_desc).replace(OLD_AI_LINE, ""), "tags": sn.get("tags") or want_tags,
                                   "defaultLanguage": sn.get("defaultLanguage", "en"),
                                   "defaultAudioLanguage": sn.get("defaultAudioLanguage", "en")}}
    u = requests.put(VIDEOS_URL, params={"part": "snippet"}, json=body, headers=h, timeout=60)
    if u.status_code == 200:
        print(f"[check] fixed: tags now {len(u.json()['snippet'].get('tags', []))}, description {len(u.json()['snippet'].get('description', ''))} chars", flush=True)
    else:
        print(f"[check] could not fix tags/description ({u.status_code}): {u.text[:300]}", flush=True)


OLD_AI_LINE = "Visuals and narration are AI-assisted. "


def sync_settings(v, chan, h):
    """Make an already published video follow channel.json: the AI label setting and the footer text."""
    sn, st = v["snippet"], v["status"]
    want_ai = bool(chan.get("ai_disclosure", False))
    desc = sn.get("description", "")
    new_desc = desc.replace(OLD_AI_LINE, "")
    if st.get("containsSyntheticMedia", False) == want_ai and new_desc == desc:
        print(f"[check] AI label = {want_ai}, description footer up to date", flush=True)
        return
    keep = ("privacyStatus", "publishAt", "license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids")
    status = {k: st[k] for k in keep if k in st}
    status["containsSyntheticMedia"] = want_ai
    snippet = {k: sn[k] for k in ("title", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}
    snippet["description"] = new_desc
    u = requests.put(VIDEOS_URL, params={"part": "snippet,status"}, json={"id": v["id"], "snippet": snippet, "status": status},
                     headers=h, timeout=60)
    if u.status_code == 200:
        print(f"[check] updated: AI label = {u.json()['status'].get('containsSyntheticMedia')}, footer line removed: {new_desc != desc}", flush=True)
    else:
        print(f"[check] could not update AI label/description ({u.status_code}): {u.text[:300]}", flush=True)


def whoami():
    """Check the secrets work and show which channel they point at (uploads nothing)."""
    tok = access_token()
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet,status", "mine": "true"},
                     headers={"Authorization": f"Bearer {tok}"}, timeout=30)
    if r.status_code != 200:
        sys.exit(f"Login worked, but reading the channel failed ({r.status_code}): {r.text[:300]}")
    items = r.json().get("items", [])
    if not items:
        sys.exit("Login worked, but this Google account has no YouTube channel. Create the channel, then make a new refresh token.")
    for c in items:
        print(f"[upload] connected to channel: {c['snippet']['title']} (id {c['id']})", flush=True)


if __name__ == "__main__" and sys.argv[1:] == ["--whoami"]:
    whoami()
elif __name__ == "__main__" and sys.argv[1:2] == ["--check"]:
    # python robot/upload.py --check VIDEO_ID [spec.json]
    chan = json.loads((Path(__file__).resolve().parent.parent / "channel.json").read_text())
    check(sys.argv[2], json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv) > 3 else None, chan)
elif __name__ == "__main__":
    spec = json.loads(Path(sys.argv[1]).read_text())
    chan = json.loads((Path(__file__).resolve().parent.parent / "channel.json").read_text())
    upload(Path(sys.argv[2]), spec, chan, Path(sys.argv[3]) if len(sys.argv) > 3 else None)
