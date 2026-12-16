"""Media helpers: textures, AI images + cutouts, voice + word timings, music + sfx."""
import hashlib, os, re, subprocess, urllib.request
from pathlib import Path
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFilter

CACHE = Path(os.environ.get("HMM_CACHE", Path.home() / ".cache" / "how-money-moves"))
CACHE.mkdir(parents=True, exist_ok=True)
SR = 24000


def log(*a):
    print("[robot]", *a, flush=True)


# ---------------------------------------------------------------- textures
def make_textures(out: Path, w: int, h: int):
    r = np.random.default_rng(7)
    base = np.ones((h, w, 3), np.float32) * np.array([236, 230, 218], np.float32)
    noise = r.normal(0, 1, (h // 2, w // 2)).astype(np.float32)
    noise = np.array(Image.fromarray(((noise * 40) + 128).clip(0, 255).astype(np.uint8)).resize((w, h))
                     .filter(ImageFilter.GaussianBlur(1.2)), np.float32) - 128
    base += noise[..., None] * 0.18
    yy, xx = np.mgrid[0:h, 0:w]
    base *= (1 - 0.10 * (((xx - w / 2) / (w * 0.65)) ** 2 + ((yy - h / 2) / (h * 0.57)) ** 2))[..., None]
    paper = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(paper)
    for _ in range(int(500 * w * h / (1080 * 1920))):
        x0, y0 = r.integers(0, w), r.integers(0, h); L = r.integers(6, 30); a = r.uniform(0, 6.28)
        d.line((x0, y0, x0 + L * np.cos(a), y0 + L * np.sin(a)), fill=(214, 206, 192), width=1)
    paper.save(out / "paper.jpg", quality=92)
    grains = []
    for gi in range(4):
        g = r.normal(128, 38, (h // 2, w // 2)).clip(0, 255).astype(np.uint8)
        gim = Image.fromarray(g).resize((w, h), Image.NEAREST)
        Image.merge("RGBA", (gim, gim, gim, Image.new("L", (w, h), 22))).save(out / f"grain{gi}.png")
        grains.append(out / f"grain{gi}.png")
    return out / "paper.jpg", grains


# ---------------------------------------------------------------- images
_pipe = None
CUT_SUFFIX = ", isolated on a plain white background, studio lighting, sharp focus, high detail, no text, no logo"
PHOTO_SUFFIX = ", professional photograph, high detail, no text, no logo, no people"


def _sdxl():
    global _pipe
    if _pipe is None:
        import torch
        from diffusers import AutoPipelineForText2Image
        torch.set_num_threads(os.cpu_count() or 4)
        _pipe = AutoPipelineForText2Image.from_pretrained("stabilityai/sdxl-turbo", torch_dtype=torch.bfloat16, variant="fp16")
        if not _fast_bf16():
            # CPUs without native bfloat16 (e.g. AMD EPYC runners) run bf16 math hundreds of times slower.
            # Keep the weights stored in bf16 (memory stays ~7 GB) but compute every layer in float32.
            from diffusers.hooks import apply_layerwise_casting
            for part in (_pipe.unet, _pipe.text_encoder, _pipe.text_encoder_2):
                apply_layerwise_casting(part, storage_dtype=torch.bfloat16, compute_dtype=torch.float32,
                                        skip_modules_pattern=(), skip_modules_classes=())
                for m in part.modules():  # norm layers are not cast by the hooks: keep them in float32 (tiny)
                    if isinstance(m, (torch.nn.GroupNorm, torch.nn.LayerNorm)):
                        m.float()
            _pipe.vae.float()

            def to_fp32(x):
                if torch.is_tensor(x) and x.is_floating_point():
                    return x.float()
                if isinstance(x, dict):
                    return {k: to_fp32(v) for k, v in x.items()}
                if isinstance(x, (list, tuple)):
                    return type(x)(to_fp32(v) for v in x)
                return x
            # the pipeline passes bf16 latents and text embeddings: give the UNet float32 inputs
            _pipe.unet.register_forward_pre_hook(lambda mod, args, kwargs: (to_fp32(args), to_fp32(kwargs)), with_kwargs=True)
        print(f"[robot] image model ready ({'bf16' if _fast_bf16() else 'float32 compute: this CPU has no fast bf16'})", flush=True)
    return _pipe


def _fast_bf16():
    if os.environ.get("HMM_FORCE_FP32"):
        return False
    try:
        flags = Path("/proc/cpuinfo").read_text()
    except OSError:
        return False
    return "avx512_bf16" in flags or "amx_bf16" in flags


_rembg = None


def _trim():
    import ctypes
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)   # hand freed memory back to the system
    except OSError:
        pass


def free_models():
    """Drop the image, cutout, voice and speech models so their memory is free for rendering."""
    global _pipe, _rembg, _tts, _asr
    _pipe = _rembg = None
    g = globals()
    if "_tts" in g: _tts = None
    if "_asr" in g: _asr = None
    import gc
    gc.collect()
    _trim()


def _cutout(im):
    global _rembg
    from rembg import remove, new_session
    if _rembg is None:
        _rembg = new_session("isnet-general-use")
    from scipy import ndimage
    cut = remove(im, session=_rembg).convert("RGBA")
    a = np.array(cut.getchannel("A").point(lambda v: 0 if v < 140 else min(255, int((v - 140) * 255 / 80))))
    # keep only the main object (largest connected piece) and drop stray fragments
    lab, n = ndimage.label(a > 40)
    score = 0.0
    if n:
        sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
        keep = 1 + int(np.argmax(sizes))
        main = lab == keep
        main = ndimage.binary_dilation(main, iterations=3)
        a = np.where(main, a, 0).astype(np.uint8)
        area = sizes.max() / a.size
        solidity = sizes.max() / max(1, (a > 40).sum() + 1)
        ys, xs = np.where(a > 200)
        fill = sizes.max() / max(1, (np.ptp(ys) + 1) * (np.ptp(xs) + 1)) if len(ys) else 0
        score = area * min(1.0, fill / 0.35)  # big, compact objects score high
    cut.putalpha(Image.fromarray(a))
    bb = Image.fromarray(a).point(lambda v: 255 if v > 200 else 0).getbbox()
    return (cut.crop(bb) if bb else cut), score


def make_image(name: str, spec: dict, out: Path) -> Path:
    import torch
    cut = spec.get("cutout", True)
    wide = spec.get("wide", False)
    prompt = spec["prompt"] + (CUT_SUFFIX if cut else PHOTO_SUFFIX)
    seed = int(spec.get("seed", 1))
    key = hashlib.sha1(f"{prompt}|{seed}|{wide}|{cut}".encode()).hexdigest()[:16]
    dst = out / f"{name}.{'png' if cut else 'jpg'}"
    cached = CACHE / "img" / f"{key}.{'png' if cut else 'jpg'}"
    cached.parent.mkdir(parents=True, exist_ok=True)
    if not cached.exists():
        w, h = (768, 512) if wide else (512, 512)

        def gen(sd):
            with torch.no_grad():
                im = _sdxl()(prompt=prompt, num_inference_steps=2, guidance_scale=0.0, width=w, height=h,
                             generator=torch.manual_seed(sd)).images[0]
            _trim()
            return im.convert("RGB").resize((w * 2, h * 2), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2, 80, 2))
        if cut:
            best = None
            for k in range(4):  # retry with new seeds until the cutout is a clean, solid object
                c, score = _cutout(gen(seed + 1000 * k))
                if best is None or score > best[1]:
                    best = (c, score)
                if score >= 0.12:
                    break
                log(f"image {name}: weak cutout (score {score:.2f}), trying another seed")
            best[0].save(cached)
        else:
            gen(seed).save(cached, quality=93)
    dst.write_bytes(cached.read_bytes())
    return dst


# ---------------------------------------------------------------- voice
KOKORO = {"kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
          "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"}
_tts = _asr = None


def _models():
    global _tts, _asr
    if _tts is None:
        for f, u in KOKORO.items():
            p = CACHE / f
            if not p.exists():
                log("downloading", f); urllib.request.urlretrieve(u, p)
        from kokoro_onnx import Kokoro
        _tts = Kokoro(str(CACHE / "kokoro-v1.0.onnx"), str(CACHE / "voices-v1.0.bin"))
        from faster_whisper import WhisperModel
        _asr = WhisperModel("base.en", device="cpu", compute_type="int8")
    return _tts, _asr


def speak(text: str, voice: str, speed: float):
    """Return (audio float32 @24k, [(word, start, end), ...])."""
    tts, asr = _models()
    a, _ = tts.create(text, voice=voice, speed=speed, lang="en-us")
    a = np.asarray(a, np.float32)
    idx = np.where(np.abs(a) > 0.01)[0]
    if len(idx):
        a = a[max(0, idx[0] - 500): idx[-1] + 1500]
    x16 = np.interp(np.arange(0, len(a), SR / 16000), np.arange(len(a)), a).astype(np.float32)
    segs, _ = asr.transcribe(x16, word_timestamps=True, language="en")
    words = [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in s.words]
    return a, words


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def align(display, words, dur):
    """Start time for each display word, using whisper words when they match, else interpolation."""
    times, j = [], 0
    for d in display:
        nd, found = _norm(d), None
        for k in range(j, min(j + 4, len(words))):
            nw = _norm(words[k][0])
            if nd and (nw == nd or (len(nd) >= 4 and (nw.startswith(nd[:4]) or nd.startswith(nw[:4]) and len(nw) >= 4))):
                found = k; break
        if found is not None:
            times.append(words[found][1]); j = found + 1
        else:
            times.append(None)
    lens = np.cumsum([0] + [len(d) + 1 for d in display])
    frac = lens[:-1] / max(1, lens[-1])
    for i, t in enumerate(times):
        if t is None:
            prev = next(((frac[k], times[k]) for k in range(i - 1, -1, -1) if times[k] is not None), (0.0, 0.0))
            nxt = next(((frac[k], times[k]) for k in range(i + 1, len(times)) if times[k] is not None), (1.0, dur))
            span = max(1e-6, nxt[0] - prev[0])
            times[i] = prev[1] + (frac[i] - prev[0]) / span * (nxt[1] - prev[1])
    for i in range(1, len(times)):
        times[i] = max(times[i], times[i - 1] + 0.04)
    return times


def energize(path_in: Path, path_out: Path):
    """Punchier, louder narration: low cut, warmth, presence, compression."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path_in), "-af",
                    "highpass=f=75,equalizer=f=160:t=q:w=1:g=2,equalizer=f=3300:t=q:w=1.2:g=3.5,"
                    "equalizer=f=9000:t=q:w=1:g=1.5,acompressor=threshold=-21dB:ratio=3.5:attack=4:release=70:makeup=3",
                    "-ar", str(SR), str(path_out)], check=True)


# ---------------------------------------------------------------- music + sfx
def env(L, a=0.005, d=0.2):
    x = np.arange(L) / SR
    return np.minimum(1, x / a) * np.exp(-x / d)


def music_bed(total, seed=0, bpm=104):
    n = int(total * SR); out = np.zeros(n, np.float32); rng = np.random.default_rng(seed)
    beat = 60 / bpm

    def add(at, sig, g):
        s = int(at * SR); L = min(len(sig), n - s)
        if L > 0 and s >= 0: out[s:s + L] += sig[:L] * g
    kickL = int(0.4 * SR); x = np.arange(kickL) / SR
    kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-x * 40)) * x) * env(kickL, 0.002, 0.12)
    hat = rng.standard_normal(int(0.06 * SR)).astype(np.float32); hat = np.diff(hat, prepend=0) * env(len(hat), 0.001, 0.015)
    keys = [[220.0, 261.63, 329.63, 392.0], [174.61, 220.0, 261.63, 329.63], [130.81, 196.0, 261.63, 329.63], [196.0, 246.94, 293.66, 392.0]]
    rot = int(rng.integers(0, 4)); keys = keys[rot:] + keys[:rot]
    bass = [k[0] / 4 for k in keys]
    i = 0; b = 0.0
    while b < total:
        bar = int(b / (beat * 4)); ch = keys[bar % 4]
        if i % 4 in (0, 2): add(b, kick, 0.55)
        add(b + beat / 2, hat, 0.12)
        L = int(beat * 0.9 * SR); xx = np.arange(L) / SR; f = ch[[0, 1, 2, 3, 2, 1, 2, 3][i % 8]]
        add(b, (np.sin(2 * np.pi * f * xx) + 0.4 * np.sin(2 * np.pi * 2 * f * xx)) * env(L, 0.004, 0.18), 0.10)
        if i % 4 == 0:
            L2 = int(beat * 4 * SR); x2 = np.arange(L2) / SR
            add(b, np.sin(2 * np.pi * bass[bar % 4] * x2) * np.minimum(1, x2 / 0.05) * np.exp(-x2 / 1.6), 0.22)
        b += beat; i += 1
    return out


def pop():
    L = int(0.09 * SR); x = np.arange(L) / SR
    return np.sin(2 * np.pi * (900 - 5000 * x) * x) * env(L, 0.001, 0.025)


def tick():
    L = int(0.03 * SR); x = np.arange(L) / SR
    return np.sin(2 * np.pi * 2400 * x) * env(L, 0.0005, 0.006)


def mix_audio(voice, total, pops, ticks, seed, out: Path):
    n = int(total * SR)
    voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    music = music_bed(total, seed)
    # duck music under the voice
    envv = np.convolve(np.abs(voice), np.ones(2400) / 2400, "same")
    duck = 1 - 0.55 * np.clip(envv / (envv.max() * 0.25 + 1e-6), 0, 1)
    sfx = np.zeros(n, np.float32)

    def put(at, sig, g):
        s = int(at * SR); L = min(len(sig), n - s)
        if L > 0 and s >= 0: sfx[s:s + L] += sig[:L] * g
    P, T = pop(), tick()
    for t in pops: put(t, P, 0.45)
    for t in ticks: put(t + 0.05, T, 0.10)
    mix = voice + music * 0.20 * duck + sfx * 0.6
    mix /= max(1e-6, np.abs(mix).max()) / 0.95
    sf.write(out, mix.astype(np.float32), SR)
