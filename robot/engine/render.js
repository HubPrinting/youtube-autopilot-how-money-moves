// Renders a timeline.json through engine.html with headless Chromium.
// usage: node render.js <timeline.json> <out.mp4> [workers]
//        node render.js <timeline.json> --stills <dir> <t1,t2,...>
//        node render.js <timeline.json> --thumb <out.jpg>      (renders TL.thumb_at, 1280x720 for long)
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'), path = require('path'), os = require('os');

async function openPage(browser, TL) {
  const page = await browser.newPage({ viewport: { width: TL.w, height: TL.h }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.join(__dirname, 'engine.html'));
  await page.evaluate(async tl => { window.TL = tl; await build(); }, TL);
  return page;
}
function ffmpeg(args) {
  const p = spawn('ffmpeg', ['-y', '-loglevel', 'error', ...args], { stdio: ['pipe', 'inherit', 'inherit'] });
  p.done = new Promise((res, rej) => p.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg exit ' + c))));
  return p;
}
async function renderChunk(browser, TL, f0, f1, out) {
  const page = await openPage(browser, TL);
  const ff = ffmpeg(['-f', 'image2pipe', '-framerate', String(TL.fps), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', String(TL.fps), out]);
  for (let f = f0; f < f1; f++) {
    await page.evaluate(t => renderAt(t), f / TL.fps);
    const buf = await page.screenshot({ type: 'jpeg', quality: 94 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end(); await ff.done; await page.close();
}
(async () => {
  const [tlPath, a1, a2, a3] = process.argv.slice(2);
  const TL = JSON.parse(fs.readFileSync(tlPath));
  const browser = await chromium.launch();
  try {
    if (a1 === '--stills') {
      const page = await openPage(browser, TL);
      fs.mkdirSync(a2, { recursive: true });
      for (const s of a3.split(',')) {
        await page.evaluate(t => renderAt(t), +s);
        await page.screenshot({ path: path.join(a2, `still_${s}.jpg`), type: 'jpeg', quality: 88 });
      }
      return;
    }
    if (a1 === '--thumb') {
      const page = await openPage(browser, TL);
      await page.evaluate(() => { document.getElementById('prog').style.display = 'none'; });
      await page.evaluate(t => renderAt(t), TL.thumb_at || 5);
      await page.screenshot({ path: a2, type: 'jpeg', quality: 92 });
      return;
    }
    const out = a1, workers = Math.max(1, +(a2 || Math.min(3, os.cpus().length)));
    const N = Math.ceil(TL.total * TL.fps), per = Math.ceil(N / workers);
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'hmm-'));
    const parts = [];
    const jobs = [];
    for (let w = 0; w < workers; w++) {
      const f0 = w * per, f1 = Math.min(N, f0 + per);
      if (f0 >= f1) break;
      const p = path.join(tmp, `part${w}.mp4`); parts.push(p);
      jobs.push(renderChunk(browser, TL, f0, f1, p));
    }
    await Promise.all(jobs);
    fs.writeFileSync(path.join(tmp, 'list.txt'), parts.map(p => `file '${p}'`).join('\n'));
    const ff = ffmpeg(['-f', 'concat', '-safe', '0', '-i', path.join(tmp, 'list.txt'), '-i', TL.audio,
      '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', out]);
    ff.stdin.end(); await ff.done;
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log('rendered', out, N, 'frames');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exit(1); });
