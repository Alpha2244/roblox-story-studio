"""Placeholder word timings so shots can be PREVIEWED before the voice exists.
    python tools/fake_timing.py <slug> [--wps 4.26]
Writes videos/<slug>/audio/words.json from script.txt at a constant speed. Replaced by the real
timestamps when voice_run.py runs (it overwrites words.json)."""
import json, os, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
slug = sys.argv[1]
wps = float(sys.argv[sys.argv.index("--wps") + 1]) if "--wps" in sys.argv else 4.26
vdir = os.path.join(ROOT, "videos", slug)
text = " ".join(l.strip() for l in open(os.path.join(vdir, "script.txt"), encoding="utf-8")
                if l.strip() and not l.lstrip().startswith("#"))
words = text.split()
d = 1.0 / wps
out = [{"word": w, "start": round(i * d, 3), "end": round((i + 1) * d - 0.02, 3)} for i, w in enumerate(words)]
os.makedirs(os.path.join(vdir, "audio"), exist_ok=True)
json.dump(out, open(os.path.join(vdir, "audio", "words.json"), "w"), indent=1)
print(f"{len(words)} words, {len(words) * d:.1f}s (placeholder timing) -> audio/words.json")
