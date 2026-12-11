"""Frame QA: finds shots where the camera is blocked (flat / empty frames).  python tools/qa_frames.py <frames_dir> [out.json]
A frame is 'flat' when its pixel spread is tiny (bare wall / floor). Runs of flat frames longer than 0.2 s fail the check."""
import glob, json, os, sys
import numpy as np
from PIL import Image

d = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else None
fs = sorted(glob.glob(os.path.join(d, "*.png")))
flat, runs, cur = [], [], []
for i, f in enumerate(fs):
    im = np.asarray(Image.open(f).convert("L").resize((90, 160)), dtype=np.float32)
    # a bare wall has almost no variation; characters/props add edges and brightness spread
    is_flat = im.std() < 9.0 and np.abs(np.diff(im, axis=1)).mean() < 1.2
    if is_flat:
        flat.append(i + 1); cur.append(i + 1)
    elif cur:
        runs.append(cur); cur = []
if cur:
    runs.append(cur)
bad = [r for r in runs if len(r) >= 6]
rep = {"frames": len(fs), "flat_frames": len(flat), "bad_runs": [{"from": r[0], "to": r[-1], "seconds": round(len(r) / 30, 2)} for r in bad], "ok": not bad}
print(json.dumps(rep))
if out:
    json.dump(rep, open(out, "w"), indent=1)
sys.exit(0)
