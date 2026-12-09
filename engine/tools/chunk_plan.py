"""Plan the parallel render. python tools/chunk_plan.py <slug> <workers>
Reads videos/<slug>/audio/words.json, works out the total frame count (30 fps) and prints a GitHub matrix:
{"include":[{"k":"00","a":1,"b":13}, ...]} with equal slices so every worker finishes at about the same time."""
import json, math, os, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
slug, workers = sys.argv[1], int(sys.argv[2])
w = json.load(open(os.path.join(ROOT, "videos", slug, "audio", "words.json"), encoding="utf-8"))
total = int(round((w[-1]["end"] + 0.25) * 30))
workers = max(1, min(workers, total))
size = math.ceil(total / workers)
inc = []
for k in range(workers):
    a, b = k * size + 1, min(total, (k + 1) * size)
    if a <= b:
        inc.append({"k": f"{k:02d}", "a": a, "b": b})
print(json.dumps({"include": inc}))
print(f"total frames {total}, {len(inc)} workers x ~{size} frames", file=sys.stderr)
