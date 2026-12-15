"""Headless shot renderer for a studio video.
blender -b --factory-startup -P tools/render.py -- <slug> <mode> [ids] [samples]
  mode: preview  middle frame of each shot, 25% res  -> videos/<slug>/preview/shot_XX.png
        still:T   one frame at time T, 50% res       -> videos/<slug>/preview/still_XX_T.png
        final     every frame, full res              -> videos/<slug>/frames/####.png (+ blend/shot_XX.blend)
        cues      build every shot, collect sfx() cues -> videos/<slug>/audio/cues.json (no rendering)
        heal:A-B  re-render / hold-fill any frame of A..B that is missing (used right after range:A-B)
        range:A-B frames A..B (global, 1-based) of whichever shots they fall in -> videos/<slug>/frames/####.png
                  (used by the parallel GitHub workers; samples default 8, resolution from RBX_PCT)
  ids : "all" (default), "1-20", "3,5,9-12"."""
import importlib.util, json, os, sys, time, traceback
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shotkit
from rbx.core import F, CUES

argv = sys.argv[sys.argv.index("--") + 1:]
slug, mode = argv[0], argv[1]
sel = argv[2] if len(argv) > 2 else "all"
samples = int(argv[3]) if len(argv) > 3 else None
vdir = os.path.join(shotkit.STUDIO, "videos", slug)
spec = importlib.util.spec_from_file_location("video_shots", os.path.join(vdir, "shots.py"))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
V = mod.V
ids = sorted(V.shots)
if sel != "all":
    ids = []
    for part in sel.split(","):
        if "-" in part:
            a, b = part.split("-"); ids += [i for i in range(int(a), int(b) + 1) if i in V.shots]
        else:
            ids.append(int(part))
for d in ("preview", "frames", "blend", "audio"):
    os.makedirs(os.path.join(vdir, d), exist_ok=True)
log = open(os.path.join(vdir, f"render_log_{mode.split(':')[0]}.txt"), "a", encoding="utf-8")


def say(*a):
    m = " ".join(str(x) for x in a); print(m, flush=True); log.write(m + "\n"); log.flush()


probs = V.check()
for p in probs:
    say("TIMELINE:", p)
all_cues = []
RA = RB = None
if mode.startswith("range") or mode.startswith("heal"):
    RA, RB = (int(x) for x in mode.split(":")[1].split("-"))
for i in ids:
    t0 = time.time()
    if RA is not None:
        f0, f1 = F(V.shots[i]["t0"]), F(V.shots[i]["t1"]) - 1
        if f1 < RA or f0 > RB or mode.startswith("heal"):
            continue
        say(f"plan: shot {i:02d} frames {f0}-{f1} ({max(f0, RA)}-{min(f1, RB)} here)")
        if os.environ.get("RBX_TEST_FAIL_SHOT") == str(i):
            say(f"shot {i:02d} FAILED (test)"); continue
    try:
        if mode == "preview":
            S = V.build(i, samples=samples or 8, pct=25)
            sc = bpy.context.scene; sc.render.use_motion_blur = False
            sc.frame_set((F(S["t0"]) + F(S["t1"]) - 1) // 2)
            sc.render.filepath = os.path.join(vdir, "preview", f"shot_{i:02d}.png")
            bpy.ops.render.render(write_still=True)
        elif mode.startswith("still"):
            t = float(mode.split(":")[1])
            S = V.build(i, samples=samples or 16, pct=50)
            sc = bpy.context.scene; sc.frame_set(F(t))
            sc.render.filepath = os.path.join(vdir, "preview", f"still_{i:02d}_{t:.2f}.png")
            bpy.ops.render.render(write_still=True)
        elif mode == "final":
            S = V.build(i, samples=samples or 24, pct=100)
            sc = bpy.context.scene
            sc.render.filepath = os.path.join(vdir, "frames", "")
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(vdir, "blend", f"shot_{i:02d}.blend"), copy=True)
            bpy.ops.render.render(animation=True)
        elif RA is not None:
            S = V.build(i, samples=samples or 8, pct=100)
            sc = bpy.context.scene
            sc.frame_start = max(RA, F(S["t0"])); sc.frame_end = min(RB, F(S["t1"]) - 1)
            sc.render.filepath = os.path.join(vdir, "frames", "")
            bpy.ops.render.render(animation=True)
        elif mode == "cues":
            S = V.build(i, samples=1, pct=10)
            all_cues += [dict(c, shot=i) for c in CUES]
        say(f"shot {i:02d} ok {time.time() - t0:.1f}s")
    except Exception:
        say(f"shot {i:02d} FAILED\n" + traceback.format_exc())

def frame_path(n):
    return os.path.join(vdir, "frames", f"{n:04d}.png")


def heal(ra, rb):
    """Every frame of ra..rb must exist. Missing ones are rendered again one by one (the shot that covers them is rebuilt);
    a frame no shot covers, or one that still fails, repeats the nearest existing frame. Returns how many were filled."""
    missing = [n for n in range(ra, rb + 1) if not os.path.exists(frame_path(n))]
    only = os.environ.get("RBX_HEAL_ONLY")                      # diagnostics: render just these frames, e.g. "1,18,36"
    if only:
        keep = {int(x) for x in only.split(",") if x.strip()}
        missing = [n for n in missing if n in keep]
        rb = max(keep) if keep else rb
        ra = min(keep) if keep else ra
    if not missing:
        say(f"heal: all {rb - ra + 1} frames present")
        return 0
    say(f"heal: MISSING {len(missing)} frames: {missing}")
    by_shot = {}
    for n in missing:
        for i in ids:
            if F(V.shots[i]["t0"]) <= n <= F(V.shots[i]["t1"]) - 1:
                by_shot.setdefault(i, []).append(n); break
    for i, ns in by_shot.items():
        try:
            if os.environ.get("RBX_TEST_FAIL_HEAL"):
                raise RuntimeError("test: re-render disabled")
            S = V.build(i, samples=samples or 8, pct=100)
            sc = bpy.context.scene
            for n in ns:
                sc.frame_set(n); sc.render.filepath = frame_path(n)
                bpy.ops.render.render(write_still=True)
            say(f"heal: shot {i:02d} re-rendered frames {ns}")
        except Exception:
            say(f"heal: shot {i:02d} could not be re-rendered\n" + traceback.format_exc())
    filled = []
    for n in range(ra, rb + 1):
        if os.path.exists(frame_path(n)):
            continue
        src = next((m for m in list(range(n - 1, ra - 1, -1)) + list(range(n + 1, rb + 1)) if os.path.exists(frame_path(m))), None)
        if src is None:
            continue
        import shutil
        shutil.copyfile(frame_path(src), frame_path(n)); filled.append(n)
    if filled:
        say(f"heal: HOLD-FILLED {len(filled)} frames {filled} (nothing could draw them)")
        open(os.path.join(vdir, "frames", "_filled.txt"), "w").write(json.dumps(filled))
    return len(filled)


if RA is not None:
    heal(RA, RB)

if mode == "cues":
    all_cues.sort(key=lambda c: c["t"])
    json.dump(all_cues, open(os.path.join(vdir, "audio", "cues.json"), "w"), indent=1)
    say(f"cues: {len(all_cues)} -> audio/cues.json")
log.close()
