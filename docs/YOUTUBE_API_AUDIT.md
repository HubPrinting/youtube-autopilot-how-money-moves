# YouTube API audit: ready-made answers

Until Google approves the audit, YouTube locks videos uploaded through the API as **private**. Fill in the form at
**support.google.com/youtube/contact/yt_api_form** and choose *"I would like to request an API audit / quota extension"* (or the closest option).

Copy and paste the answers below. Replace the parts in [brackets].

| Question | Answer |
|---|---|
| Organization / developer name | How Money Moves |
| Contact email | [the Gmail that owns the channel] |
| Google Cloud project name / number | yt-autopilot / [project number: Google Cloud console → Dashboard → "Project number"] |
| API client name | yt-autopilot |
| Website / home page | https://hubprinting.github.io/how-money-moves.github.io/ |
| Privacy policy | https://hubprinting.github.io/how-money-moves.github.io/privacy.html |
| Terms of service | https://hubprinting.github.io/how-money-moves.github.io/terms.html |
| Which YouTube channel uses the client? | How Money Moves: [channel URL, e.g. https://www.youtube.com/@howmoney_moves] |
| Who are the users? | Only me, the owner of this one channel. The tool is private and has no other users. |
| Which API services/methods? | videos.insert (upload my own videos), thumbnails.set (set thumbnails on my own videos), channels.list (mine=true, to confirm the connected channel) |
| Describe your use case | I run an educational channel that explains money and business topics in simple English. I write the scripts and prepare the videos myself, then a private script uploads each finished video to my own channel with its title, description, tags and thumbnail. It uploads 2 videos per day. It does not read, collect or store data from any other user or channel. |
| How do you store YouTube data? | The script stores no YouTube data except the IDs of my own uploaded videos, which it saves in a private log. |
| Expected daily quota | About 2 uploads + 1 thumbnail + 2 channel checks per day. The default 10,000 units is enough. |
| Is the client available to the public? | No. It is a private tool for my own channel only. |
| Screenshots / video (if asked) | A screenshot of the OAuth consent screen with the app name, and of a finished upload in YouTube Studio. |

After you send it, Google usually answers by email within a few days or weeks. Reply quickly if they ask for more details.
