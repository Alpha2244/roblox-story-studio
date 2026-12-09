"""Voice generation with automatic fallback.
    python tools/tts.py <slug> [--engine auto|eleven|kokoro] [--kokoro-voice af_heart]
auto   = ElevenLabs first, then Edge TTS (free online voices, pure pip), then Kokoro (local)
(old note) ElevenLabs first (key + voice_id from .env / config.json); if it fails for ANY reason
         (no key, no credits, voice not found, network) it falls back to Kokoro (free, local).
Output: videos/<slug>/audio/raw.mp3 (ElevenLabs) or raw.wav (Kokoro). Then run voice_run.py on it.
Kokoro needs:  pip install kokoro soundfile   and   apt-get install espeak-ng"""
import argparse, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit

ap = argparse.ArgumentParser()
ap.add_argument("slug"); ap.add_argument("--engine", default="auto", choices=["auto", "eleven", "edge", "kokoro"])
ap.add_argument("--kokoro-voice", default="af_heart")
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
    import numpy as np, soundfile as sf
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="a")
    chunks = [np.asarray(a) for _, _, a in pipe(script_text(), voice=o.kokoro_voice, speed=1.0)]
    out = os.path.join(adir, "raw.wav")
    sf.write(out, np.concatenate(chunks), 24000)
    return out


res = None
if o.engine in ("auto", "eleven"):
    res = eleven()
    if res is None and o.engine == "auto":
        print("-> falling back to Kokoro")
if res is None and o.engine in ("auto", "edge"):
    try:
        res = edge()
    except Exception as e:
        print("Edge TTS failed:", e)
    if res is None and o.engine == "auto":
        print("-> falling back to Kokoro")
if res is None and o.engine in ("auto", "kokoro"):
    res = kokoro()
if res is None:
    sys.exit("voice failed")
for old in ("raw.mp3", "raw.wav"):                      # keep only the file just made so the next step picks it
    p = os.path.join(adir, old)
    if os.path.exists(p) and os.path.abspath(p) != os.path.abspath(res):
        os.remove(p)
print("RAW =", res)
