# How Money Moves: video robot

This robot makes and uploads **2 videos a day** to the How Money Moves YouTube channel: **1 Short and 1 long video**. Everything runs for free on GitHub Actions.

```
content/queue/*.json  ──►  AI images (SDXL-Turbo, local) + cutouts
                      ──►  male AI voice (Kokoro) + word sync (Whisper)
                      ──►  editorial motion graphics (HTML engine + Chromium)
                      ──►  music, sfx, thumbnail
                      ──►  YouTube upload  ──►  content/published/LOG.md
```

| When (UTC) | What |
|---|---|
| 15:05 | Short (about 10 minutes to make) |
| 20:10 | Long video (60–120 minutes to make) |

## One-time setup
1. Make this repository **public**. Public repos get unlimited free Actions minutes and bigger machines (16 GB RAM), which the image model needs. No secret is ever stored in the code.
2. Go to **Settings → Secrets and variables → Actions** and add these three repository secrets:
   - `YT_CLIENT_ID`
   - `YT_CLIENT_SECRET`
   - `YT_REFRESH_TOKEN`
3. Go to **Settings → Actions → General → Workflow permissions** and choose **Read and write permissions**.
4. Test it: open **Actions → Publish video → Run workflow**, choose `short`, untick *Upload*, and run. The finished video appears under the run's **Artifacts**. You can also edit `.github/test-run` (write `short` or `long` in it): every change to that file starts a test run that never uploads. Every run first checks the YouTube login and prints the connected channel name.
5. Verify the channel's phone number at youtube.com/verify so custom thumbnails work.
6. Apply for the YouTube API audit. Until Google approves it, YouTube locks API uploads as **private**. Ready-made answers are in [`docs/YOUTUBE_API_AUDIT.md`](docs/YOUTUBE_API_AUDIT.md).

## Content
A scheduled Claude task ("How Money Moves: daily content writer") runs every day at 02:17 UTC. It researches topics, writes scripts in `content/scripts/*.hmm`, and keeps 5 days of videos queued.

New video specs go into `content/queue/`. See [`content/GUIDE.md`](content/GUIDE.md) for the format, the hook rules and the layout zones. If the queue runs empty, the robot skips that day and shows a warning.

Make one video locally:
```bash
pip install -r requirements.txt && npm install && npx playwright install chromium
python robot/make_video.py content/queue/<spec>.json            # → output/<spec>/video.mp4
python robot/make_video.py content/queue/<spec>.json --stills   # quick preview frames
```

## Licences
- Fonts: Inter and Instrument Serif (SIL Open Font License, files in `assets/fonts/`).
- Voice: Kokoro-82M (Apache 2.0).
- Images: SDXL-Turbo, under the Stability AI Community License, which is free for commercial use while revenue is under US$1M a year. Register for that licence once at stability.ai/community-license.
- Music and sound effects are generated in code by the robot itself, so there are no copyright claims.
