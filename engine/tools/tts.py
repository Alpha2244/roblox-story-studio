"""Voice generation with automatic fallback.
    python tools/tts.py <slug> [--engine auto|eleven|kokoro] [--kokoro-voice af_heart]
auto   = ElevenLabs first, then the free Adam voice (Kokoro, local), then Edge TTS as a last resort
(old note) ElevenLabs first (key + voice_id from .env / config.json); if it fails for ANY reason
         (no key, no credits, voice not found, network) it falls back to Kokoro (free, local).
Output: videos/<slug>/audio/raw.mp3 (ElevenLabs) or raw.wav (Kokoro). Then run voice_run.py on it.
Kokoro needs:  pip install kokoro-onnx soundfile   (model files download on first use, ~350 MB)"""
import argparse, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit

ap = argparse.ArgumentParser()
ap.add_argument("slug"); ap.add_argument("--engine", default="auto", choices=["auto", "eleven", "edge", "kokoro"])
ap.add_argument("--kokoro-voice", default=os.environ.get("KOKORO_VOICE", "am_adam"))
ap.add_argument("--edge-voice", default=os.environ.get("EDGE_VOICE", "en-US-AndrewNeural"))
o = ap.parse_args()
adir = os.path.join(kit.STUDIO, "videos", o.slug, "audio"); os.makedirs(adir, exist_ok=True)


def script_text():
    p = os.path.join(kit.STUDIO, "videos", o.slug, "script.txt")
    return " ".join(l.strip() for l in open(p, encoding="utf-8") if l.strip() and not l.lstrip().startswith("#"))


def eleven():
    if not kit.api_key():
        print("ElevenLabs: no API key, skipping"); return None
    r = subprocess.run([sys.executable, os.path.join(HERE, "eleven.py"), "tts", o.slug], capture_output=True, text=True)
    print((r.stdout + r.stderr).strip()[-400:])
    out = os.path.join(adir, "raw.mp3")
    return out if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 2000 else None


def edge():
    import asyncio, edge_tts
    out = os.path.join(adir, "raw.mp3")
    asyncio.run(edge_tts.Communicate(script_text(), o.edge_voice).save(out))
    return out if os.path.exists(out) and os.path.getsize(out) > 2000 else None


def kokoro():
    """Free local voice (Kokoro-82M, onnx build: pip install kokoro-onnx soundfile). Default voice = am_adam."""
    import urllib.request, soundfile as sf
    from kokoro_onnx import Kokoro
    cache = os.path.join(os.path.expanduser("~"), ".cache", "kokoro"); os.makedirs(cache, exist_ok=True)
    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if not os.path.exists(os.path.join(cache, f)):
            print("downloading", f); urllib.request.urlretrieve(base + f, os.path.join(cache, f))
    k = Kokoro(os.path.join(cache, "kokoro-v1.0.onnx"), os.path.join(cache, "voices-v1.0.bin"))
    samples, sr = k.create(script_text(), voice=o.kokoro_voice, speed=1.0, lang="en-us")
    out = os.path.join(adir, "raw.wav")
    sf.write(out, samples, sr)
    return out


res = None
order = {"auto": ["eleven", "kokoro", "edge"], "eleven": ["eleven"], "kokoro": ["kokoro"], "edge": ["edge"]}[o.engine]
for name in order:
    try:
        res = {"eleven": eleven, "kokoro": kokoro, "edge": edge}[name]()
    except Exception as e:
        print(f"{name} failed: {e}")
        res = None
    if res:
        print("voice engine used:", name)
        break
    print(f"{name} gave no voice" + (", trying the next one" if name != order[-1] else ""))
if res is None:
    sys.exit("voice failed")
for old in ("raw.mp3", "raw.wav"):                      # keep only the file just made so the next step picks it
    p = os.path.join(adir, old)
    if os.path.exists(p) and os.path.abspath(p) != os.path.abspath(res):
        os.remove(p)
print("RAW =", res)
