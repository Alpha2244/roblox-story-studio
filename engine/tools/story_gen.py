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


def vocab_block():
    gest, faces = kit_vocab()
    return f"""WHAT YOU CAN FILM - the story may happen ANYWHERE; you describe each location and the renderer builds it from blocks:
 1. Ready-made locations (name them in "set"): "shop" (flower shop, slots {SETS['shop']}), "classroom" (2 seated desks {SETS['classroom']}), "street" (school street, slots {SETS['street']}).
 2. YOUR OWN locations: put each one under "sets" with a short CamelCase name, and use that name in a shot's "set". Up to 6 of them. Recipe:
    {{"kind":"room"|"outdoor", "size":[width,depth,height] (room about 26,26,13; outdoor about 70,70),
      "mood":{MOODS}, "floor":{{"style":{FLOORS},"color":"#hex"}}, "walls":{{"color":"#hex"}}, "windows":false,
      "props":[{{"kind":<one of {prop_kinds()} or the name of a custom prop>,"region":{REGIONS},"count":1,"color":"#hex","scale":1.0}}]}}
    Characters in these locations stand on the slots {SPEC_SLOTS} (center is the middle of the stage; keep props off the middle: use back_wall, left_wall, right_wall, midback, corners, ring, front_left, front_right).
 3. YOUR OWN objects: anything not in the prop list (a jar of dirt, a golden toilet, a rocket...) goes in "custom_props": {{"ObjectName": {{"parts":[{{"shape":"cyl","size":[radius,height],"pos":[x,y,z],"color":"#hex"}},{{"shape":"box","size":[x,y,z],"pos":[x,y,z],"color":"#hex","metal":true}}]}}}}
    shapes: box (size [x,y,z]), cyl (size [radius,height]), sphere (size [radius] or [radius,_,z-stretch]); pos is [x,y,z] with z up from the floor; optional rot [deg,deg,deg], metal, glow. Then use the object's name as a prop "kind".
    Sizes: a character is about 5 tall; a table 3; a door 8; a tree 9.
 cam: {CAMS}   (ecu = extreme close-up on the face, cu, mcu, ms = medium shot with the people and the place, ws = wide shot of the whole place)     move: {MOVES}   (track only for a walking character on the street)
 anim (gesture of the subject): {gest}
 face (expression of the subject): {faces}
 hair: {HAIR}   face_style: {FACE_STYLES}   colors are hex like "#f09a3c"   scale: 1.0 normal, 0.5 tiny, 2.0 giant (optional per character)
 sfx names: {sfx_names()}"""


def shot_rules():
    return f"""SHOT RULES
 - Every shot: set, subject (a cast name), slots (cast name -> slot in that set, subject included, max 3 characters, classroom max 2), cam, move, anim, face, text, sfx (0-2 names).
 - 4-6 words of narration per shot, so each shot lasts about one second. Cut often.
 - CAMERA VARIETY IS REQUIRED: at least one third of the shots must be "ms" or "ws" (show the place and several characters), never more than two close shots (ecu/cu/mcu) in a row, use all five cam types, and mix all moves (push, crash, orbit, drift).
 - Put 2-3 characters in a shot whenever the story has them together (use ms/ws for those).
 - Change location often; every location named in the plan must appear.
 - text: plain words, no emojis, no stage directions. Numbers as digits."""


def build_plan_prompt(ctx, idea, seconds, n_acts):
    seconds = max(MIN_SECONDS, min(int(seconds), MAX_SECONDS))
    words = int(seconds * WPS * 0.97)
    per = words // n_acts
    return f"""You plan one viral Roblox-style story short (9:16, {seconds} seconds, about {words} spoken words) as a JSON plan. Do NOT write the shots yet.

The finished video is {seconds - 5}-{seconds} seconds and NEVER longer than {MAX_SECONDS}. The narration is ONE continuous story told by a narrator or in first person.
STRUCTURE: act 1 is a hook that makes a stranger stay (result-first, a strange rule, or a conflict); then escalation; a twist or payoff near the end; the last act ends with a punchy button.
PREMISE: {idea or "invent one that fits the reference structure below"}

REFERENCE BLUEPRINT (structure/pacing of a reel that performed - borrow the SHAPE, never the plot or wording):
{ctx['blueprint'] or '(none supplied)'}
REFERENCE HOOKS (style only, do not reuse): {json.dumps(ctx['hooks'])}
REFERENCE NARRATION (style only, do not reuse): {json.dumps([x[:500] for x in ctx['scripts']])}

{vocab_block()}

PLAN RULES
 - 3-5 named characters in the cast, each with a clear look; and 3-5 locations (ready-made and/or your own recipes) that fit the story. A mix of rooms and outdoor places.
 - Exactly {n_acts} acts. Each act has: "name", "summary" (what happens, 2 sentences), "words" (about {per}; all acts together about {words}), "locations" (names of the places used).
 - "keys": 8-12 words from the story that deserve yellow emphasis captions.
 - SEO: title (max 70 chars, curiosity + keyword), 3 title_variants, caption (one hook line + hashtags), 8-12 hashtags (no spaces), description (2 sentences using the main keywords), 12 keywords.

OUTPUT ONLY JSON:
{{"title":"","title_variants":["","",""],"caption":"","hashtags":["#roblox"],"description":"","keywords":[""],"keys":[""],
 "cast":{{"<Name>":{{"skin":"#f2dbc6","shirt":"#hex","pants":"#hex","hair":"short","hair_color":"#hex","face_style":"hero","scale":1.0}}}},
 "sets":{{"<CamelCaseName>":{{"kind":"room","size":[26,26,13],"mood":"day","floor":{{"style":"planks","color":"#hex"}},"walls":{{"color":"#hex"}},"props":[{{"kind":"table","region":"back_wall","count":1,"color":"#hex"}}]}}}},
 "custom_props":{{}},
 "acts":[{{"name":"Hook","summary":"","words":{per},"locations":["<place>"]}}]}}"""


def build_act_prompt(plan, i, n_acts, words, prev_tail, shots_n, retry_note=""):
    act = plan["acts"][i]
    sets_desc = {k: {"kind": v["kind"], "mood": v["mood"], "props": sorted({e["kind"] for e in v["props"]})} for k, v in plan["sets"].items()}
    nxt = plan["acts"][i + 1]["summary"] if i + 1 < n_acts else "(this is the last act: end with a punchy button)"
    return f"""You write the shots for ONE act of a Roblox-style story short. Return JSON only.

STORY: {plan.get('title')}
CAST: {json.dumps(plan['cast'])}
LOCATIONS: ready-made: shop {SETS['shop']}, classroom {SETS['classroom']}, street {SETS['street']}; recipe-built: {json.dumps(sets_desc)} (their slots: {SPEC_SLOTS})
ACT {i + 1} of {n_acts} - {act.get('name')}: {act.get('summary')}
PLACES FOR THIS ACT: {act.get('locations')}
WHAT CAME JUST BEFORE (continue the narration smoothly): {json.dumps(prev_tail) if prev_tail else '(this is the opening: shot 1 is the hook)'}
WHAT COMES NEXT: {nxt}

WRITE EXACTLY {shots_n} shots with about {words} words of narration in total ({words - 6}-{words + 6}). {retry_note}
{shot_rules()}
{vocab_block()}

OUTPUT ONLY JSON: {{"shots":[{{"set":"<a location name>","subject":"<cast name>","slots":{{"<cast name>":"<slot>"}},"cam":"ms","move":"push","anim":"idle","face":"happy","text":"<4-6 words>","sfx":[]}}]}}"""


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


_MODEL_CACHE = {}


def gemini_models(key):
    """Models to try, best first: GEMINI_MODELS if set, then every current flash model the API lists (newest first).
    Google retires model names often (2.0 and 2.5 flash already answer 404), so the list is read from the API."""
    if "list" in _MODEL_CACHE:
        return _MODEL_CACHE["list"]
    order = [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()]
    found = []
    try:
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}&pageSize=200")
        with urllib.request.urlopen(req, timeout=30) as r:
            for m in json.loads(r.read().decode()).get("models", []):
                name = m.get("name", "").replace("models/", "")
                if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                    continue
                if not name.startswith("gemini-") or any(x in name for x in ("image", "tts", "live", "embed", "audio", "vision", "robotics", "computer", "thinking-exp")):
                    continue
                if "flash" not in name:
                    continue
                v = re.match(r"gemini-(\d+(?:\.\d+)?)", name)
                found.append((float(v.group(1)) if v else 0.0, "lite" in name, name))
    except Exception as e:
        print("could not list Gemini models:", str(e)[:120])
    found.sort(key=lambda t: (-t[0], t[1]))               # newest version first; the full flash before its lite sibling
    lst = order + [n for _, _, n in found if n not in order]
    lst = lst or ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    print("Gemini models to try:", lst[:6])
    _MODEL_CACHE["list"] = lst
    return lst


def call_gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, None
    for model in gemini_models(key)[:6]:
        wait = 5
        for attempt in range(6):                           # 503/429 = busy: wait and retry the SAME model before giving up on it
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                r = http_json(url, {"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json", "maxOutputTokens": 8192}})
                return parse_json(r["candidates"][0]["content"]["parts"][0]["text"]), f"gemini:{model}"
            except urllib.error.HTTPError as e:
                body = e.read().decode()[:160].replace("\n", " ")
                print(f"gemini {model} HTTP {e.code} {body}")
                if e.code in (400, 401, 403, 404):
                    break                                  # bad key / retired or unknown model: next model
                time.sleep(wait); wait = min(wait * 2, 60)  # 429, 500, 503: busy
            except Exception as e:
                print(f"gemini {model} failed:", str(e)[:160]); time.sleep(wait); wait = min(wait * 2, 60)
    return None, None


def call_openrouter(prompt):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None, None
    model = os.environ.get("OPENROUTER_MODEL", "google/gemini-2.5-flash")
    try:
        r = http_json("https://openrouter.ai/api/v1/chat/completions",
                      {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.95,
                       "max_tokens": 8192, "response_format": {"type": "json_object"}}, {"Authorization": f"Bearer {key}"})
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
    shots = split_long(shots)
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


def split_long(shots, maxw=9, target=5):
    """A shot with more than `maxw` words becomes several shots of about `target` words (same place/people, other camera)."""
    out = []
    for sh in shots:
        words = sh["text"].split()
        if len(words) <= maxw:
            out.append(sh); continue
        k = max(2, round(len(words) / target)); size = -(-len(words) // k)
        for j in range(k):
            part = dict(sh, text=" ".join(words[j * size:(j + 1) * size]))
            if not part["text"]:
                continue
            if j:
                part["sfx"] = []
                part["cam"] = {"ecu": "mcu", "cu": "ms", "mcu": "ms", "ms": "cu", "ws": "mcu"}[sh["cam"]] if j % 2 else sh["cam"]
                part["move"] = "drift" if sh["move"] == "push" else "push"
            out.append(part)
    return out


def diversify(shots):
    """Guarantee the camera work the references have: mixed shot sizes and moves, never a wall of close-ups."""
    close, n = {"ecu", "cu", "mcu"}, len(shots)
    order = ["ms", "ws", "cu", "mcu", "ms", "ecu", "ws", "cu"]
    moves = ["push", "orbit", "drift", "crash"]
    k = 0
    for i, sh in enumerate(shots):
        prev = shots[max(0, i - 2):i]
        if len(prev) == 2 and all(p["cam"] in close for p in prev) and sh["cam"] in close:
            sh["cam"] = "ms" if k % 2 == 0 else "ws"; k += 1
        if i > 0 and shots[i - 1]["cam"] == sh["cam"] == (shots[i - 2]["cam"] if i > 1 else None):
            sh["cam"] = order[i % len(order)]
    # at least a third of the shots show the place: convert evenly spaced close shots
    need = n // 3 - sum(1 for x in shots if x["cam"] in ("ms", "ws"))
    j = 3
    while need > 0 and j < n - 1:
        if shots[j]["cam"] in close and shots[j]["move"] != "track":
            shots[j]["cam"] = "ws" if (j // 3) % 2 else "ms"; need -= 1
        j += 3
    for i, sh in enumerate(shots):
        if sh["move"] != "track" and i >= 2 and shots[i - 1]["move"] == shots[i - 2]["move"] == sh["move"]:
            sh["move"] = moves[(i + 1) % len(moves)]
    pushes = [i for i, sh in enumerate(shots) if sh["move"] == "push"]
    if len(pushes) > 0.4 * n:                                # models love "push": spread the other moves through the video
        cycle = ["push", "orbit", "drift", "push", "drift", "crash"]
        for r, i in enumerate(pushes):
            shots[i]["move"] = cycle[r % len(cycle)]
    if shots and shots[0]["move"] != "track":
        shots[0]["move"] = "crash"                           # the hook always punches in
        if shots[0]["cam"] in ("ws", "ms"):
            shots[0]["cam"] = "cu"
    return shots


def trim_to_budget(raw, limit):
    """Last resort when the model keeps writing too long: drop shots from the middle (hook and ending stay)."""
    shots = list(raw.get("shots") or [])
    def total(sh):
        return sum(len(" ".join(str(x.get("text", "")).split()).split()) for x in sh)
    while len(shots) > 6 and total(shots) > limit:
        shots.pop(len(shots) // 2)
    raw = dict(raw); raw["shots"] = shots
    return raw


def call_llm(prompt):
    for fn in (call_gemini, call_openrouter):
        raw, used = fn(prompt)
        if raw:
            return raw, used
    return None, None


def generate_staged(ctx, idea, seconds, max_words):
    """Plan first (cast, places, objects, acts, SEO), then write each act separately with its own word budget.
    One long call makes small models stop after a few shots; many short calls reach the length reliably."""
    n_acts = 6 if seconds >= 58 else 5
    plan, used = None, None
    for attempt in range(3):
        raw, used = call_llm(build_plan_prompt(ctx, idea, seconds, n_acts))
        if not raw:
            continue
        try:
            probe = dict(raw); probe["shots"] = [{"set": "street", "subject": next(iter(raw.get("cast") or {"A": {}})), "text": "x x x x"}] * 4
            cleaned = clean(probe)                              # reuses the cleaner for the cast, sets and custom props
            acts = [a for a in (raw.get("acts") or []) if isinstance(a, dict)]
            if len(acts) >= 3 and cleaned["cast"]:
                plan = {**{k: raw.get(k) for k in ("title", "title_variants", "caption", "hashtags", "description", "keywords", "keys")},
                        "cast": cleaned["cast"], "sets": clean_all_sets(raw), "custom_props": cleaned["custom_props"], "acts": acts[:n_acts]}
                break
        except Exception as e:
            print("plan rejected:", e)
    if not plan:
        return None, None
    n_acts = len(plan["acts"])
    total_words = min(int(seconds * WPS * 0.97), max_words)
    ws = [num(a.get("words"), 30, 80, total_words / n_acts) for a in plan["acts"]]
    scale = total_words / sum(ws)
    budgets = [int(w * scale) for w in ws]
    shots, tail = [], []
    for i in range(n_acts):
        words, got = budgets[i], None
        note = ""
        for attempt in range(3):
            shots_n = max(6, round(words / 4.8))
            raw, used2 = call_llm(build_act_prompt(plan, i, n_acts, words, tail, shots_n, note))
            if not raw or not isinstance(raw.get("shots"), list):
                note = "RETURN THE JSON WITH A 'shots' LIST."; continue
            n = sum(len(" ".join(str(x.get("text", "")).split()).split()) for x in raw["shots"] if isinstance(x, dict))
            got = raw["shots"]
            print(f"  act {i + 1}/{n_acts}: {len(got)} shots, {n} words (wanted {words})")
            longest = max([len(str(x.get("text", "")).split()) for x in got if isinstance(x, dict)] or [0])
            if 0.82 * words <= n <= 1.18 * words and len(got) >= 0.7 * shots_n and longest <= 9:
                break
            note = f"YOUR LAST TRY HAD {n} WORDS, {len(got)} SHOTS AND A SHOT OF {longest} WORDS. WRITE EXACTLY {shots_n} SHOTS, {words} WORDS, NO SHOT OVER 8 WORDS."
        if not got:
            return None, None
        shots += [x for x in got if isinstance(x, dict)]
        tail = [str(x.get("text", "")) for x in got[-2:] if isinstance(x, dict)]
    story = {**plan, "shots": shots}
    return story, used


def clean_all_sets(raw):
    out = {}
    for nm, sp in list((raw.get("sets") or {}).items())[:6] if isinstance(raw.get("sets"), dict) else []:
        key = re.sub(r"[^A-Za-z0-9]", "", str(nm))[:24] or "Place"
        if key.lower() in SETS:
            key += "2"
        out[key] = clean_spec(key, sp)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug"); ap.add_argument("--idea", default=""); ap.add_argument("--seconds", type=int, default=65)
    ap.add_argument("--vault", default=os.environ.get("VAULT_DIR", "")); ap.add_argument("--offline", action="store_true")
    ap.add_argument("--no-fallback", action="store_true", help="fail instead of using the built-in sample story")
    o = ap.parse_args()
    seconds = max(MIN_SECONDS, min(o.seconds, MAX_SECONDS))
    max_words = int((MAX_SECONDS - 2) * WPS)                 # about 68 s of narration: leaves room for the ending beat
    vdir = os.path.join(ROOT, "videos", o.slug); os.makedirs(os.path.join(vdir, "audio"), exist_ok=True)
    ctx = vault_context(o.vault)
    story, used = None, None
    if not o.offline:
        raw, used = generate_staged(ctx, o.idea, seconds, max_words)
        if raw:
            try:
                story = clean(raw, max_words)
            except TooLong as e:
                print(f"too long ({e}) -> trimming"); story = clean(trim_to_budget(raw, max_words), max_words)
            except Exception as e:
                print("story rejected:", e)
    if not story:
        if o.no_fallback and not o.offline:
            sys.exit("STORY GENERATION FAILED: the model returned no usable story (check GEMINI_API_KEY / OPENROUTER_API_KEY and the model names). Not falling back to the sample story.")
        print("!! no model output -> using the built-in sample story" if not o.offline else "offline sample story")
        story, used = clean(offline_story()), "offline-sample"
    diversify(story["shots"])
    texts = [s_["text"] for s_ in story["shots"]]
    script = " ".join(texts)
    n = len(script.split())
    est = n / WPS
    cams = {c: sum(1 for s_ in story["shots"] if s_["cam"] == c) for c in CAMS}
    print(f"story: {len(story['shots'])} shots, {n} words, about {est:.0f}s at {WPS} words/s (limit {MAX_SECONDS}s)\n"
          f"  sets: {sorted({s_['set'] for s_ in story['shots']})}  cams: {cams}  cast: {list(story['cast'])}\n  (model: {used}, blueprint: {ctx['bp_id'] or '-'})")
    if used != "offline-sample" and est < 0.75 * seconds:
        sys.exit(f"STORY TOO SHORT: {est:.0f}s estimated, wanted about {seconds}s. Stopping instead of rendering a short video.")
    json.dump(story, open(os.path.join(vdir, "story.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    open(os.path.join(vdir, "script.txt"), "w", encoding="utf-8").write(f"# generated by story_gen ({used}); blueprint {ctx['bp_id'] or '-'}\n{script}\n")
    meta = {k: story.get(k) for k in ("title", "title_variants", "caption", "hashtags", "description", "keywords", "keys")}
    meta.update({"slug": o.slug, "model": used, "reference_blueprint": ctx["bp_id"], "cast": list(story["cast"]), "seconds_estimate": round(est, 1),
                 "shots": len(story["shots"]), "locations": sorted({s_["set"] for s_ in story["shots"]})})
    json.dump(meta, open(os.path.join(vdir, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
