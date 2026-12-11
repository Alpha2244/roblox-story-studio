"""Story generator: blueprint-driven script + shot plan + SEO.   python tools/story_gen.py <slug> [options]

  --idea "text"     optional theme / premise (otherwise the model picks one that fits the blueprints)
  --seconds 60      target length
  --vault DIR       folder holding the reference vault (needs vault/blueprints, vault/master_script_corpus.json)
  --offline         skip the model, write the built-in sample story (pipeline dry run)

Model order: Gemini (GEMINI_API_KEY; models from GEMINI_MODELS) -> OpenRouter (OPENROUTER_API_KEY, OPENROUTER_MODEL).
Writes videos/<slug>/story.json, script.txt (one line of narration = what the voice reads), meta.json (title, caption,
hashtags, SEO description, keywords, yellow-caption words).  tools/story_to_shots.py then writes shots.py."""
import argparse, glob, json, os, random, re, sys, time, urllib.request, urllib.error

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WPS = 4.26                      # words per second of the reference reels (median of 105)
SETS = {  # world -> stage slots the renderer knows are safe (cameras never end up behind a wall)
    "shop": ["counter_c", "counter_l", "counter_r", "front_l", "front_r"],
    "classroom": ["desk_a", "desk_b"],
    "street": ["road_c", "road_l", "road_r", "school_c", "school_l", "school_r"],
}
MAX_CHARS = {"shop": 3, "classroom": 2, "street": 3}
SPEC_SLOTS = ["center", "left", "right", "far_left", "far_right"]     # stage spots in every recipe-built location
MAX_SECONDS, MIN_SECONDS = 70, 50                                    # hard limits for one video
REGIONS = ["back_wall", "left_wall", "right_wall", "front_left", "front_right", "midback", "corners", "ring", "scatter"]
MOODS = ["day", "warm", "golden", "night", "spooky", "cold"]
FLOORS = ["planks", "checker", "tiles", "grass", "dirt", "sand", "snow", "stone", "asphalt", "mud"]


def prop_kinds():
    """The prop kinds spec_world can build (read from its source so the two never drift apart)."""
    try:
        src = open(os.path.join(ROOT, "rbx", "spec_world.py"), encoding="utf-8").read()
        body = src[src.index("PROPS = {"):src.index("# ----", src.index("PROPS = {"))]
        return sorted(set(re.findall(r'"([a-z]+)":', body)) | {"car"})
    except Exception:
        return ["table", "chair", "shelf", "bed", "sofa", "lamp", "crate", "barrel", "tree", "bush", "fence", "house", "rock", "sign", "counter", "car"]
CAMS = ["ecu", "cu", "mcu", "ms", "ws"]
MOVES = ["push", "crash", "orbit", "drift", "track"]
GESTURES = ["idle", "wave", "hold", "cheer", "reach", "point", "shrug", "panic", "think", "clap", "bow", "laugh"]
FACES = ["happy", "grin", "smile", "joy", "gasp", "shock", "relief", "sad", "angry", "smug", "scared", "neutral"]
HAIR = ["spiky", "slick", "short", "messy", "bun", "bob"]
FACE_STYLES = ["hero", "kid", "girl", "plain", "mustache", "villain"]


def kit_vocab():
    """Use the real gesture/face names from the kit when it can be read, so the model never invents one."""
    g, f = GESTURES, FACES
    try:
        s = open(os.path.join(ROOT, "rbx", "acting.py"), encoding="utf-8").read()
        m = re.search(r"\nG\s*=\s*\{(.*?)\n\}\n", s, re.S)
        if m:
            g = sorted(set(re.findall(r'^\s*"([a-z_0-9]+)":', m.group(1), re.M))) or g
    except Exception:
        pass
    return g, f


def sfx_names():
    d = os.path.join(ROOT, "sfx")
    return sorted(os.path.splitext(x)[0] for x in os.listdir(d)) if os.path.isdir(d) else []


# ------------------------------------------------------------------ vault context
def vault_context(vault):
    """Blueprint (structure/pacing of a reference reel) + hooks + reference scripts from the user's vault."""
    ctx = {"blueprint": None, "bp_id": "", "hooks": [], "scripts": []}
    if not vault:
        return ctx
    bps = sorted(glob.glob(os.path.join(vault, "vault", "blueprints", "*.json")))
    if bps:
        pick = random.choice(bps)
        ctx["bp_id"] = os.path.splitext(os.path.basename(pick))[0]
        ctx["blueprint"] = open(pick, encoding="utf-8").read()[:9000]
    # hooks (first 3 s) and narration of the reference reels, from the vault transcripts
    trs = sorted(glob.glob(os.path.join(vault, "vault", "transcripts", "*.json")))
    pool = []
    for f in trs:
        try:
            pool.append(json.load(open(f, encoding="utf-8")))
        except Exception:
            pass
    hooks = [t["hook_0_to_3s"] for t in pool if t.get("hook_0_to_3s")]
    ctx["hooks"] = random.sample(hooks, min(15, len(hooks)))
    texts = [t["text"] for t in pool if t.get("text")]
    ctx["scripts"] = random.sample(texts, min(3, len(texts)))
    return ctx


def build_prompt(ctx, idea, seconds, retry_note=""):
    gest, faces = kit_vocab()
    seconds = max(MIN_SECONDS, min(int(seconds), MAX_SECONDS))
    words = int(seconds * WPS)
    shots = max(8, int(seconds * 0.9))
    return f"""You write one viral Roblox-style story short (9:16) as a JSON shot plan.

LENGTH: the finished video must be {seconds - 5}-{seconds} seconds and NEVER longer than {MAX_SECONDS} seconds.
That is about {words - 20} spoken words at most {words} in total, in about {shots} shots (4-6 words of narration per shot).
{retry_note}
The narration across all shots, read in order, must be ONE continuous story told in first person or by a narrator.
STRUCTURE: shot 1 is a hook that makes a stranger stay (result-first, a strange rule, or a conflict); then escalation; a twist or payoff near the end; the last shot is a punchy button.
PREMISE: {idea or "invent one that fits the reference structure below"}

REFERENCE BLUEPRINT (structure/pacing of a reel that performed - borrow the SHAPE, never the plot or wording):
{ctx['blueprint'] or '(none supplied)'}

REFERENCE HOOKS (style only, do not reuse): {json.dumps(ctx['hooks'])}
REFERENCE NARRATION (style only, do not reuse): {json.dumps([x[:500] for x in ctx['scripts']])}

WHAT YOU CAN FILM - the story may happen ANYWHERE; you describe each location and the renderer builds it from blocks:
 1. Ready-made locations (name them in "set"): "shop" (flower shop, slots {SETS['shop']}), "classroom" (2 seated desks {SETS['classroom']}), "street" (school street, slots {SETS['street']}).
 2. YOUR OWN locations: put each one under "sets" with a short CamelCase name, and use that name in a shot's "set". Up to 6 of them. Recipe:
    {{"kind":"room"|"outdoor", "size":[width,depth,height] (room about 26,26,13; outdoor about 70,70),
      "mood":{MOODS}, "floor":{{"style":{FLOORS},"color":"#hex"}}, "walls":{{"color":"#hex"}}, "windows":false,
      "props":[{{"kind":<one of {prop_kinds()} or the name of a custom prop>,"region":{REGIONS},"count":1,"color":"#hex","scale":1.0}}]}}
    Characters in these locations stand on the slots {SPEC_SLOTS} (center is the middle of the stage; keep 'region' props off the middle: use back_wall, left_wall, right_wall, midback, corners, ring, front_left, front_right).
 3. YOUR OWN objects: anything not in the prop list (a jar of dirt, a golden toilet, a rocket...) goes in "custom_props": {{"JarOfDirt": {{"parts":[{{"shape":"cyl","size":[0.8,1.6],"pos":[0,0,0.8],"color":"#7a5a3a"}},{{"shape":"box","size":[1.2,1.2,0.3],"pos":[0,0,1.7],"color":"#cccccc","metal":true}}]}}}}
    shapes: box (size [x,y,z]), cyl (size [radius,height]), sphere (size [radius] or [radius,_,z-stretch]); pos is [x,y,z] with z up from the floor; optional rot [deg,deg,deg], metal, glow. Then use the object's name as a prop "kind".
    Sizes: a character is about 5 tall; a table 3; a door 8; a tree 9.
 cam: {CAMS}   (ecu = extreme close-up on the face ... ws = wide)     move: {MOVES}   (track only for a walking character on the street)
 anim (gesture of the subject): {gest}
 face (expression of the subject): {faces}
 hair: {HAIR}   face_style: {FACE_STYLES}   colors are hex like "#f09a3c"   scale: 1.0 normal, 0.5 tiny, 2.0 giant (optional per character)
 sfx names: {sfx_names()}

RULES
 - 2-5 named characters in the cast; give each a clear look (shirt/pants colors that contrast, hair, face_style).
 - Every shot: set, subject (a cast name), slots (cast name -> slot in that set, subject included, max 3 characters, classroom max 2), cam, move, anim, face, text, sfx (0-2 names).
 - Vary set and cam from shot to shot; never repeat the same cam three times in a row. Use at least 3 different locations in a 60 s video.
 - Street only: optional "walk": ["road_l","road_r"] makes the subject walk between two slots during the shot.
 - text: plain words, no emojis, no stage directions. Numbers as digits.
 - "keys": 6-12 words from the narration that deserve yellow emphasis captions.
 - SEO: title (max 70 chars, curiosity + keyword), 3 title_variants, caption (one hook line + hashtags), 8-12 hashtags (no spaces), description (2 sentences using the main keywords), 12 keywords.

OUTPUT ONLY JSON:
{{"title":"","title_variants":["","",""],"caption":"","hashtags":["#roblox"],"description":"","keywords":[""],"keys":[""],
 "cast":{{"Name":{{"skin":"#f2dbc6","shirt":"#f09a3c","pants":"#3b4a6a","hair":"short","hair_color":"#5a3a22","face_style":"hero","scale":1.0}}}},
 "sets":{{"GoldenRoom":{{"kind":"room","size":[26,26,13],"mood":"golden","floor":{{"style":"checker","color":"#f2c14e","color2":"#c8962a"}},"walls":{{"color":"#e8c870"}},"props":[{{"kind":"safe","region":"back_wall","count":2,"color":"#6a7078"}}]}}}},
 "custom_props":{{}},
 "shots":[{{"set":"shop","subject":"Name","slots":{{"Name":"counter_c"}},"cam":"cu","move":"crash","anim":"wave","face":"happy","text":"I'm Alex, and I own a flower shop.","sfx":["whoosh"]}}]}}"""


# ------------------------------------------------------------------ model calls
def http_json(url, payload, headers=None, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    a, b = text.find("{"), text.rfind("}")
    return json.loads(text[a:b + 1])


def call_gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, None
    for model in [m.strip() for m in os.environ.get("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-2.5-flash,gemini-2.0-flash").split(",") if m.strip()]:
        for attempt in range(2):
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                r = http_json(url, {"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json"}})
                return parse_json(r["candidates"][0]["content"]["parts"][0]["text"]), f"gemini:{model}"
            except urllib.error.HTTPError as e:
                print(f"gemini {model} HTTP {e.code}", e.read().decode()[:200])
                if e.code in (400, 404):
                    break                       # bad model name / request: try the next model
                time.sleep(4)
            except Exception as e:
                print(f"gemini {model} failed:", str(e)[:200]); time.sleep(3)
    return None, None


def call_openrouter(prompt):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None, None
    model = os.environ.get("OPENROUTER_MODEL", "google/gemini-2.5-flash")
    try:
        r = http_json("https://openrouter.ai/api/v1/chat/completions",
                      {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.95,
                       "response_format": {"type": "json_object"}}, {"Authorization": f"Bearer {key}"})
        return parse_json(r["choices"][0]["message"]["content"]), f"openrouter:{model}"
    except Exception as e:
        print("openrouter failed:", str(e)[:200])
        return None, None


# ------------------------------------------------------------------ validation / repair
def hexc(v, default):
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else default


def num(v, lo, hi, default):
    try:
        return max(lo, min(float(v), hi))
    except Exception:
        return default


def _d(v):
    return v if isinstance(v, dict) else {}


def clean_spec(name, sp):
    sp = _d(sp)
    kind = "outdoor" if sp.get("kind") == "outdoor" else "room"
    size = sp.get("size") if isinstance(sp.get("size"), list) else []
    size = [num(v, 8, 120, 26) for v in size[:3]] + [26, 26, 13][len(size[:3]):]
    fl, wl = _d(sp.get("floor")), _d(sp.get("walls"))
    out = {"name": name, "kind": kind, "size": size, "mood": sp.get("mood") if sp.get("mood") in MOODS else "day",
           "floor": {"style": fl.get("style") if fl.get("style") in FLOORS else ("planks" if kind == "room" else "grass"),
                     "color": hexc(fl.get("color"), "#b58a5a" if kind == "room" else "#5aa84a"),
                     "color2": hexc(fl.get("color2"), "#444444")},
           "walls": {"color": hexc(wl.get("color"), "#e9e4d8")}, "windows": bool(sp.get("windows")), "ceiling": sp.get("ceiling", True) is not False, "props": []}
    props = sp.get("props") if isinstance(sp.get("props"), list) else []
    for e in props[:30]:
        if isinstance(e, dict) and e.get("kind"):
            out["props"].append({"kind": str(e["kind"])[:40], "region": e.get("region") if e.get("region") in REGIONS else "scatter",
                                 "count": int(num(e.get("count", 1), 1, 12, 1)), "color": hexc(e.get("color"), "#c8a060"), "scale": num(e.get("scale", 1.0), 0.4, 3.0, 1.0)})
    return out


def clean_custom_props(cp):
    out = {}
    for name, rec in (cp.items() if isinstance(cp, dict) else []):
        parts = []
        plist = _d(rec).get("parts")
        for p in (plist if isinstance(plist, list) else [])[:24]:
            if not isinstance(p, dict):
                continue
            def L(key, dflt):
                v = p.get(key)
                return v[:3] if isinstance(v, list) and v else dflt
            parts.append({"shape": p.get("shape") if p.get("shape") in ("box", "cyl", "sphere") else "box",
                          "size": [num(v, 0.05, 20, 1.0) for v in L("size", [1, 1, 1])],
                          "pos": [num(v, -20, 20, 0.0) for v in L("pos", [0, 0, 0.5])],
                          "rot": [num(v, -360, 360, 0.0) for v in L("rot", [0, 0, 0])],
                          "color": hexc(p.get("color"), "#c8a060"), "metal": bool(p.get("metal")), "glow": bool(p.get("glow"))})
        if parts:
            out[str(name)[:30]] = {"parts": parts}
    return out


def clean(story, max_words=None):
    """Force the model output into values the renderer supports; never raise on small mistakes."""
    gest, faces = kit_vocab()
    sfx_ok = set(sfx_names())
    cast = {}
    for name, c in (story.get("cast") if isinstance(story.get("cast"), dict) else {}).items():
        c = _d(c)
        cast[str(name)] = {"skin": hexc(c.get("skin"), "#f2dbc6"), "shirt": hexc(c.get("shirt"), "#4a7fd9"),
                           "pants": hexc(c.get("pants"), "#2a2d36"), "hair": c.get("hair") if c.get("hair") in HAIR else "short",
                           "hair_color": hexc(c.get("hair_color"), "#3a2a1c"),
                           "face_style": c.get("face_style") if c.get("face_style") in FACE_STYLES else "kid",
                           "scale": num(c.get("scale", 1.0), 0.4, 2.5, 1.0)}
    if not cast:
        raise ValueError("model returned no cast")
    names = list(cast)
    # recipe-built locations (never collide with the ready-made names)
    sets = {}
    for nm, sp in list((story.get("sets") or {}).items())[:6] if isinstance(story.get("sets"), dict) else []:
        key = re.sub(r"[^A-Za-z0-9]", "", str(nm))[:24] or "Place"
        if key.lower() in SETS:
            key += "2"
        sets[key] = clean_spec(key, sp)
    cprops = clean_custom_props(story.get("custom_props"))
    for sp in sets.values():                       # props that name a custom object use the recipe, others a catalog kind
        for e in sp["props"]:
            if e["kind"] not in cprops and e["kind"].lower().replace(" ", "").replace("_", "") not in prop_kinds():
                pass                                # unknown kinds become a plain block of that color in the renderer
    all_sets = {**{k: v for k, v in SETS.items()}, **{k: SPEC_SLOTS for k in sets}}
    default_set = next(iter(sets), "street")
    shots, prev_cam = [], []
    for raw in [x for x in (story.get("shots") if isinstance(story.get("shots"), list) else []) if isinstance(x, dict)]:
        text = " ".join(str(raw.get("text", "")).split())
        if not text:
            continue
        sname = raw.get("set")
        if sname not in all_sets:                  # tolerate "Golden Room" / case differences
            m = {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in all_sets}
            sname = m.get(re.sub(r"[^a-z0-9]", "", str(sname).lower()), default_set)
        st = sname
        subj = raw.get("subject") if raw.get("subject") in cast else names[0]
        slots = {k: v for k, v in _d(raw.get("slots")).items() if k in cast and v in all_sets[st]}
        slots.setdefault(subj, None)
        free = [x for x in all_sets[st]]
        used = set()
        ordered = [subj] + [n for n in slots if n != subj]
        final = {}
        limit = MAX_CHARS.get(st, 3)
        for n in ordered[:limit]:
            want = slots.get(n)
            if want in used or want is None:
                want = next((x for x in free if x not in used), None)
            if want is None:
                continue
            used.add(want); final[n] = want
        if st == "classroom" and final.get(subj) not in ("desk_a", "desk_b"):
            final[subj] = "desk_a"
        cam = raw.get("cam") if raw.get("cam") in CAMS else "cu"
        if len(prev_cam) >= 2 and prev_cam[-1] == prev_cam[-2] == cam:
            cam = {"ecu": "mcu", "cu": "ms", "mcu": "cu", "ms": "cu", "ws": "mcu"}[cam]
        prev_cam.append(cam)
        move = raw.get("move") if raw.get("move") in MOVES else "push"
        walk = raw.get("walk") if st == "street" and isinstance(raw.get("walk"), list) and len(raw["walk"]) == 2 and all(x in SETS["street"] for x in raw["walk"]) else None
        if move == "track" and not walk:
            move = "push"
        shots.append({"set": st, "subject": subj, "slots": final, "cam": cam, "move": move,
                      "anim": raw.get("anim") if raw.get("anim") in gest else "idle",
                      "face": raw.get("face") if raw.get("face") in faces else "happy",
                      "text": text, "walk": walk,
                      "sfx": [x for x in (raw.get("sfx") or [])[:2] if x in sfx_ok]})
    if len(shots) < 4:
        raise ValueError("model returned too few usable shots")
    if max_words:                                  # hard length cap: too long -> ask again (caller), last resort trims the middle
        total = sum(len(x["text"].split()) for x in shots)
        if total > max_words:
            raise TooLong(total, max_words, shots)
    # word index of each shot inside the single narration line (voice timing works on whitespace words)
    i = 0
    for sh in shots:
        sh["w0"] = i; i += len(sh["text"].split()); sh["w1"] = i
    shots[-1]["w1"] = None
    used_sets = {x["set"] for x in shots}
    story = dict(story); story["cast"] = cast; story["shots"] = shots
    story["sets"] = {k: v for k, v in sets.items() if k in used_sets}
    story["custom_props"] = cprops
    for sp in story["sets"].values():              # embed the recipes of the custom objects each location uses
        sp["custom_props"] = {k: cprops[k] for k in {e["kind"] for e in sp["props"]} if k in cprops}
    return story


class TooLong(Exception):
    def __init__(self, total, limit, shots):
        super().__init__(f"{total} words, limit {limit}"); self.total, self.limit, self.shots = total, limit, shots


def offline_story():
    return {"title": "Alex Delivers Flowers To The Whole Town", "title_variants": ["Why Alex Delivers Flowers Himself", "He Owns A Flower Shop But Look What He Does", "The Flower Shop Secret"],
            "caption": "He owns a flower shop and does this for family #roblox #story #flowers #viral", "hashtags": ["#roblox", "#story", "#flowers", "#viral", "#robloxstory"],
            "description": "A Roblox story about Alex, his flower shop, and the two people he loves most.", "keywords": ["roblox story", "flower shop", "roblox animation"],
            "keys": ["love", "flowers", "Alex"],
            "cast": {"Alex": {"skin": "#f2dbc6", "shirt": "#f09a3c", "pants": "#3b4a6a", "hair": "short", "hair_color": "#5a3a22", "face_style": "hero"},
                     "Elina": {"skin": "#f2dbc6", "shirt": "#f09ac2", "pants": "#5a4a7a", "hair": "bob", "hair_color": "#c87a3a", "face_style": "girl"},
                     "Max": {"skin": "#d9b48f", "shirt": "#3f7fd9", "pants": "#2a2d36", "hair": "messy", "hair_color": "#1d1714", "face_style": "kid"}},
            "shots": [
                {"set": "shop", "subject": "Alex", "slots": {"Alex": "counter_c"}, "cam": "cu", "move": "crash", "anim": "wave", "face": "happy", "text": "I'm Alex, and I own a flower shop.", "sfx": ["whoosh"]},
                {"set": "classroom", "subject": "Elina", "slots": {"Elina": "desk_a"}, "cam": "cu", "move": "push", "anim": "wave", "face": "happy", "text": "My sister Elina is in class,", "sfx": []},
                {"set": "street", "subject": "Max", "slots": {"Max": "road_c"}, "cam": "mcu", "move": "track", "anim": "idle", "face": "happy", "text": "and my brother Max is out in the street.", "walk": ["road_l", "road_r"], "sfx": ["footsteps"]},
                {"set": "shop", "subject": "Alex", "slots": {"Alex": "counter_c"}, "cam": "mcu", "move": "orbit", "anim": "cheer", "face": "grin", "text": "Today, I'm delivering flowers to both of them.", "sfx": ["pop"]},
                {"set": "street", "subject": "Max", "slots": {"Max": "road_c", "Alex": "road_l"}, "cam": "ms", "move": "push", "anim": "idle", "face": "joy", "text": "Why? Because I love them.", "sfx": ["aww"]}]}


def trim_to_budget(raw, limit):
    """Last resort when the model keeps writing too long: drop shots from the middle (hook and ending stay)."""
    shots = list(raw.get("shots") or [])
    def total(sh):
        return sum(len(" ".join(str(x.get("text", "")).split()).split()) for x in sh)
    while len(shots) > 6 and total(shots) > limit:
        shots.pop(len(shots) // 2)
    raw = dict(raw); raw["shots"] = shots
    return raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug"); ap.add_argument("--idea", default=""); ap.add_argument("--seconds", type=int, default=65)
    ap.add_argument("--vault", default=os.environ.get("VAULT_DIR", "")); ap.add_argument("--offline", action="store_true")
    o = ap.parse_args()
    seconds = max(MIN_SECONDS, min(o.seconds, MAX_SECONDS))
    max_words = int((MAX_SECONDS - 2) * WPS)                 # about 68 s of narration: leaves room for the ending beat
    vdir = os.path.join(ROOT, "videos", o.slug); os.makedirs(os.path.join(vdir, "audio"), exist_ok=True)
    ctx = vault_context(o.vault)
    story, used, note, last_raw = None, None, "", None
    if not o.offline:
        for attempt in range(3):
            prompt = build_prompt(ctx, o.idea, seconds, note)
            for fn in (call_gemini, call_openrouter):
                raw, used = fn(prompt)
                if not raw:
                    continue
                last_raw = raw
                try:
                    story = clean(raw, max_words); break
                except TooLong as e:
                    print(f"too long ({e}) -> asking again"); note = f"YOUR LAST ATTEMPT HAD {e.total} WORDS. THE LIMIT IS {max_words}. WRITE FEWER, SHORTER SHOTS."; story = None
                except Exception as e:
                    print("story rejected:", e); story = None
            if story:
                break
        if not story and last_raw:                           # model works but will not stay short: trim instead of failing
            try:
                story = clean(trim_to_budget(last_raw, max_words), max_words); print("trimmed the story to fit the length limit")
            except Exception as e:
                print("trim failed:", e)
    if not story:
        print("!! no model output -> using the built-in sample story" if not o.offline else "offline sample story")
        story, used = clean(offline_story()), "offline-sample"
    texts = [s_["text"] for s_ in story["shots"]]
    script = " ".join(texts)
    n = len(script.split())
    est = n / WPS
    print(f"story: {len(story['shots'])} shots, {n} words, about {est:.0f}s at {WPS} words/s (limit {MAX_SECONDS}s)  "
          f"sets: {sorted({s_['set'] for s_ in story['shots']})}  (model: {used}, blueprint: {ctx['bp_id'] or '-'})")
    json.dump(story, open(os.path.join(vdir, "story.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    open(os.path.join(vdir, "script.txt"), "w", encoding="utf-8").write(f"# generated by story_gen ({used}); blueprint {ctx['bp_id'] or '-'}\n{script}\n")
    meta = {k: story.get(k) for k in ("title", "title_variants", "caption", "hashtags", "description", "keywords", "keys")}
    meta.update({"slug": o.slug, "model": used, "reference_blueprint": ctx["bp_id"], "cast": list(story["cast"]), "seconds_estimate": round(est, 1)})
    json.dump(meta, open(os.path.join(vdir, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
