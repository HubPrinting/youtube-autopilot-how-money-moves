# How Money Moves: content guide

This is the rulebook for every video spec in `content/queue/`. The robot turns each spec into a finished video.

## Channel
- **Niche:** money and business explained. How companies make money, hidden business models, prices, markets and everyday money psychology.
- **Audience:** USA, UK and Canada. Write in easy English (grade 6–8 reading level), with short sentences and no jargon. Explain any term you have to use.
- **Tone:** confident, curious and fast. Teach one surprising idea per video.
- **Never:** vulgar language, people's faces, famous people's photos, brand logos, politics, investment tips ("buy this stock"), health claims, or anything you can't back up with a public source.

## Daily output
| Slot | Format | Length | Scenes |
|---|---|---|---|
| Short | `"format": "short"` (1080×1920) | 25–45 s | 8–12 |
| Long | `"format": "long"` (1920×1080) | 6–9 min | 70–110 |

Write the files as `YYYY-MM-DD-short-topic.json` and `YYYY-MM-DD-long-topic.json`. `publish_date` controls the order.

## Hooks: the first 2 seconds decide everything
1. The **first scene shows a strong visual and big text on frame 1**: use `"atw": "start"` on its image.
2. Open with a **surprising claim, a number or a contradiction**, not with "Hi guys" or "In this video".
   - "McDonald's isn't a burger company."
   - "This hot dog has cost $1.50 since 1985."
   - "Apple makes more from one app than most countries make in a year."
3. The **second scene opens a loop**: "It's secretly…", "Here's the trick…", "But nobody talks about…"
4. **Pay the loop off late.** Keep the answer for the second half.
5. The **last line is a CTA**: "Follow for more money secrets." (Short) or "Subscribe for a new money story every day." (Long).
6. A long video adds a **mini-hook every 60–90 s** ("But that's not the crazy part.").

## Facts
- Every number must come from a public source (annual reports / 10-K, company press releases, government statistics such as the BLS CPI, or major news outlets). List the sources in `"sources"`; they are added to the description.
- Round numbers and say "about" when you round. If you aren't sure, leave it out.

## Writing scripts (the easy way)
Write a `.hmm` script in `content/scripts/`, then run `python robot/dsl.py content/scripts/<file>.hmm`. It writes the JSON spec into `content/queue/`. The format is documented at the top of `robot/dsl.py`. Quick example:
```
== paper top
say: McDonald's isn't a burger company.
show: ^McDonald's^ / *isn't* / a !!burger!! / **company.**
@img burger atw=start
@xmark atw=1
```
Marks: `^medium^` `**big**` `!!huge!!` `*serif italic*` `[red box]` `{red}` `#95%#` (counting number); plain words are small. Elements get sensible positions automatically; override them with `x= y= w= rot= atw= lag=`.

## Spec format
```jsonc
{
  "id": "2026-12-16-short-mcdonalds-landlord",
  "format": "short",                 // short | long
  "publish_date": "2026-12-16",
  "label": "Ep. 001",                // small text in the top-right corner
  "youtube": {
    "title": "…",                    // max ~60 characters, curiosity + keyword, no clickbait lies
    "description": "…",              // 2–4 informative sentences + 3–6 hashtags (#shorts first for Shorts)
    "tags": ["…"]                    // 10–20 search phrases, broad to specific
  },
  "sources": ["…"],
  "images": {                        // made by the free local AI model
    "burger": {"prompt": "classic cheeseburger, studio product photo", "seed": 5},           // cutout sticker (default)
    "store":  {"prompt": "empty 1950s diner interior", "seed": 3, "cutout": false, "wide": true}  // photo
  },
  "scenes": [
    {"say": "Exact words the voice says.",
     "bg": "paper",                  // paper | white | black | red
     "pos": "top",                   // short: top | center | split    long: left | right | center | top | split
     "lines": [["McDonald's|m"], ["isn't|i"], ["a|s", "burger|x"]],
     "els": [ … ]}
  ],
  "thumbnail": { "bg": "black", "pos": "left", "lines": [...], "els": [...] }   // long videos only
}
```

### Word styles (`"word|style"`)
| Style | Look | Use for |
|---|---|---|
| `s` | small medium | filler words |
| `m` | medium bold | names |
| `b` | big black | key words |
| `x` | huge black | the one word of the scene |
| `i` | big serif italic | emotion and contrast words |
| `r` | white on a red box | the punchline word |
| `c` | big red | numbers and money |
| `counter` | giant red number that counts up | `95%`, `$4.2B`, `1,000,000` |

Display words should follow the spoken words in the same order: the robot syncs each word to the voice. Keep 2–5 lines per scene and 1–4 words per line, and use only one `x` or `r` per scene.

### Elements (`els`)
`atw` is the index of the display word that triggers the element (0 = first word). `"start"` means frame 0. `lag` is an extra delay in seconds.
- `{"type":"img","img":"name","x":540,"y":1330,"w":640,"rot":-4,"atw":2}`: sticker cutout (white border, pops in, floats)
- `{"type":"photo","img":"name","x":540,"y":1330,"w":700,"rot":-3,"atw":1,"caption":"1955"}`: Polaroid photo (B&W; add `"color":true` for colour)
- `{"type":"circle","x":..,"y":..,"w":400,"h":560,"atw":3,"lag":0.25}`: hand-drawn red circle
- `{"type":"xmark","x":..,"y":..,"w":520,"atw":1}`: red X slash
- `{"type":"arrow","x":..,"y":..,"w":300,"h":140,"dir":"right|up|down","atw":1}`
- `{"type":"bars","x":..,"y":..,"h":480,"atw":2,"items":[{"label":"A","value":1.5,"label_value":"$1.50"},{"label":"B","value":4.46,"label_value":"$4.46","hi":true}]}`
- `{"type":"follow","x":540,"y":1350,"atw":0,"lag":0.5}`: Follow / Subscribe button

### Safe layout zones
- **Short (1080×1920):** text block from y≈280 down (`top`). Put images at x 300–780, y 1200–1450. Keep everything above y 1600 (the YouTube UI covers the bottom) and away from the right edge between y 1000 and 1600 (the like buttons).
- **Long (1920×1080):** `left` puts the text on the left half, so put images at x≈1400, y≈540, w 600–800. `right` is the mirror (images at x≈500). `center` for statements with no images.
- Vary the backgrounds: never use the same `bg` more than twice in a row. Use `red` sparingly, for the single biggest moment.

### Image prompts
- Objects, buildings, money, food, tools, places. **No people, no faces, no logos, no readable text** (the model scrambles text, so avoid signs, screens, cards and calendars when you can).
- Cutout stickers: describe one object, e.g. "…, studio product photo". The robot adds the white background and removes it.
- Photos: `"cutout": false` (add `"wide": true` for long videos), e.g. "vintage 1960s photograph of an empty supermarket aisle".
- Objects the model draws badly: briefcases, hands, phones with screens, logos, anything with words. It also adds fake text to ink cartridges, calculators, batteries and boxes (use an ink bottle, coins or a piggy bank instead), turns magnets into random red shapes, and white paper on a white background cuts out as nothing (use colorful notebooks). Objects it draws well: food, coins, cash, piggy banks, houses, buildings, globes, keys, furniture, cars, planes, plants, tools.
- Reuse an image in several scenes instead of making near-duplicates. Aim for 5–8 images in a Short and 25–40 in a long video.

## Title, description and tags
- **Title:** under 60 characters. Lead with the subject + the surprise: "Why Costco's Hot Dog Is Still $1.50". Use at most one emoji, and only in Shorts.
- **Description:** start with the most searchable sentence, then explain the idea in 2–4 plain sentences, then add hashtags. Shorts start the hashtags with `#shorts`.
- **Tags:** the company name, the "how X makes money" phrase, the business model, and broad terms ("business explained", "money facts").

## No AI label: keep the content in YouTube's "no disclosure needed" zone
The channel does not turn on YouTube's "altered or synthetic content" label (`ai_disclosure: false`).
That is allowed only while every video stays clearly non-realistic or plain explanation:
- Cutout stickers, kinetic text, charts and simple objects are fine.
- `photo` images must be generic objects or places (a burger, a warehouse shelf, a city street). Never a realistic
  picture of a real, named person, a real event, or a specific real place, and never a fake "news photo".
- Never imitate a real person's voice or face.
If a script needs one of those, leave it out of the visuals.
