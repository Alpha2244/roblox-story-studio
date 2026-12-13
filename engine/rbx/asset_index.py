"""Pure-Python part of the model library (no Blender): index of the model files and name matching. Used by the story
generator (to tell the story writer which ready-made objects exist) and by asset_lib (to import them)."""
import difflib, os, re

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MODEL_DIR = os.path.join(ROOT, "models")
EXTS = (".glb", ".gltf", ".obj", ".fbx")
STOP = {"model", "models", "kit", "lowpoly", "low", "poly", "mesh", "asset", "obj", "fbx", "glb", "gltf", "large", "small", "big", "a", "the", "of"}
SYN = {"couch": "sofa", "settee": "sofa", "automobile": "car", "vehicle": "car", "bin": "trash", "garbage": "trash", "table": "table", "desk": "table",
       "plant": "plant", "flower": "flower", "bike": "bicycle", "tv": "television", "lamp": "light", "chest": "chest", "box": "crate", "coin": "coin",
       "money": "coin", "cash": "coin", "gem": "diamond", "jewel": "diamond", "gun": "pistol", "sword": "sword", "hat": "hat", "ship": "boat", "yacht": "boat"}
_INDEX = []


def tokens(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text))
    toks = [t for t in re.split(r"[^A-Za-z]+", text.lower()) if t and t not in STOP]
    return [SYN.get(t, t.rstrip("s") if len(t) > 3 else t) for t in toks]


def index(force=False):
    """[{name, tokens, path, pack}] for every model file under engine/models (cached)."""
    global _INDEX
    if _INDEX and not force:
        return _INDEX
    out = []
    for dp, _, files in os.walk(MODEL_DIR):
        for f in files:
            if f.lower().endswith(EXTS):
                stem = os.path.splitext(f)[0]
                out.append({"name": stem, "tokens": tokens(stem), "path": os.path.join(dp, f), "pack": os.path.relpath(dp, MODEL_DIR).split(os.sep)[0]})
    _INDEX = out
    return out


def names(limit=300):
    """Object names the story writer may use (one per distinct token set)."""
    seen, res = set(), []
    for m in index():
        key = " ".join(m["tokens"])
        if key and key not in seen:
            seen.add(key); res.append(m["name"])
    return sorted(res)[:limit]


def find(request, min_score=0.62):
    """Best matching model for a requested object name, or None."""
    want = tokens(request)
    if not want:
        return None
    best, best_s = None, 0.0
    for m in index():
        have = m["tokens"]
        if not have:
            continue
        inter = len(set(want) & set(have))
        jac = inter / len(set(want) | set(have))
        ratio = difflib.SequenceMatcher(None, " ".join(want), " ".join(have)).ratio()
        s = 0.65 * jac + 0.35 * ratio + (0.15 if want[0] in have or want[-1] in have else 0.0)
        if s > best_s:
            best, best_s = m, s
    return best if best_s >= min_score else None


