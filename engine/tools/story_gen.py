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
MOVES = ["push", "crash", "orbit", "drift", "track", "pull", "truck", "crane_down", "crane_up", "low_push", "whip", "dutch"]
MOVE_HINTS = {"push": "dolly in", "crash": "dolly in with a crash zoom punch", "orbit": "circle around the subject", "drift": "tiny float (use rarely)",
              "track": "follow a walking character (street only)", "pull": "dolly out, reveal", "truck": "slide sideways past the subject (strong parallax)",
              "crane_down": "swoop down from high", "crane_up": "rise up", "low_push": "low angle, looking up, pushing in (power/threat)",
              "whip": "fast whip pan onto the subject", "dutch": "tilted horizon (panic, tension)"}

# what each emotion / gesture means, so the model picks the right one (the names are the kit's own)
EMOTIONS = {"neutral": "calm, blank", "happy": "pleased, open smile", "joy": "laughing out loud", "smile": "gentle smile", "grin": "big mischievous grin",
            "shock": "stunned, grimace", "gasp": "surprised, mouth an O", "terror": "horrified", "scream": "screaming in fear", "worried": "anxious frown",
            "angry": "angry", "furious": "raging, screaming", "smug": "smirking, superior", "bored": "unimpressed, flat", "sleepy": "drowsy",
            "yawn": "yawning", "sus": "suspicious squint", "side_l": "glancing sideways left", "side_r": "glancing sideways right", "wink": "playful wink",
            "cry": "crying", "scared": "frightened", "talk": "mid-sentence", "shout": "shouting angrily", "determined": "resolute, ready",
            "relief": "relieved, eyes closed smile", "confused": "puzzled", "lookup": "looking up", "lookdown": "looking down, sad", "panic": "panicking, screaming"}
GESTURE_HINTS = {"idle": "standing normally", "wave": "waving hello", "cheer": "arms up celebrating", "cross": "arms crossed", "facepalm": "hand on face, disbelief",
                 "fists": "clenched fists, fighting spirit", "hands_face": "hands on cheeks, shocked", "hands_head": "hands on head, stressed", "hold": "holding something in front",
                 "lean": "leaning, relaxed", "phone": "holding a phone", "point": "pointing right", "point_l": "pointing left", "push": "pushing forward",
                 "reach": "reaching out", "recoil": "jumping back in surprise", "shock": "frozen in shock", "shrug": "shrugging, who knows",
                 "slump": "slumped, defeated", "think": "thinking, hand on chin", "brace": "bracing for impact"}
# verified against rbx/acting.py and rbx/chars.py (used only if the source cannot be read)
FACES = list(EMOTIONS)
GESTURES = list(GESTURE_HINTS)
HAIR = ["none", "spiky", "slick", "short", "messy", "cap", "bob", "helmet", "buzz", "bun", "tophat", "pilot", "bald"]
FACE_STYLES = ["hero", "kid", "girl", "plain", "mustache", "villain", "hero_blood"]
EXTRAS = ["glasses", "beard", "collar", "backpack"]
SLEEVES = ["short", "long"]
SHIRT_KINDS = ["plain", "stripes", "checker"]
# words models use that the kit does not have -> the closest real one
FACE_ALIASES = {"sad": "cry", "upset": "worried", "nervous": "worried", "anxious": "worried", "surprised": "gasp", "surprise": "gasp", "amazed": "gasp",
                "laughing": "joy", "laugh": "joy", "excited": "joy", "thrilled": "joy", "delighted": "happy", "cheerful": "happy", "proud": "smug",
                "confident": "smug", "smirk": "smug", "evil": "smug", "mad": "angry", "annoyed": "angry", "rage": "furious", "disgusted": "sus",
                "suspicious": "sus", "skeptical": "sus", "tired": "sleepy", "exhausted": "sleepy", "embarrassed": "worried", "afraid": "scared",
                "fear": "scared", "horrified": "terror", "frightened": "scared", "crying": "cry", "tears": "cry", "love": "smile", "calm": "neutral",
                "serious": "determined", "focused": "determined", "relieved": "relief", "puzzled": "confused", "curious": "confused", "thinking": "confused",
                "speaking": "talk", "shouting": "shout", "yelling": "shout", "winking": "wink", "stunned": "shock", "frown": "worried", "grimace": "shock"}
GESTURE_ALIASES = {"clap": "cheer", "celebrate": "cheer", "jump": "cheer", "dance": "cheer", "laugh": "hands_face", "bow": "lean", "panic": "hands_head",
                   "run": "push", "walk": "idle", "stand": "idle", "sit": "idle", "point_r": "point", "point_right": "point", "point_left": "point_l",
                   "hug": "reach", "grab": "reach", "give": "hold", "carry": "hold", "call": "phone", "text": "phone", "stress": "hands_head",
                   "scared": "recoil", "flinch": "recoil", "faint": "slump", "sad": "slump", "defeated": "slump", "angry": "fists", "fight": "fists",
                   "thinking": "think", "wonder": "think", "disbelief": "facepalm", "shake": "shrug", "relax": "lean", "greet": "wave", "hello": "wave"}


def kit_vocab():
    """The kit's REAL names, read from its own source so the story can never use a word the renderer lacks.
    Returns dict(gestures, faces, hair, face_styles, extras)."""
    v = {"gestures": list(GESTURES), "faces": list(FACES), "hair": list(HAIR), "face_styles": list(FACE_STYLES), "extras": list(EXTRAS)}
    try:
        a = open(os.path.join(ROOT, "rbx", "acting.py"), encoding="utf-8").read().replace("\r", "")
        m = re.search(r"\nEXPR\s*=\s*\{(.*?)\n\}\n", a, re.S)
        if m:
            v["faces"] = sorted(set(re.findall(r'"([a-z_0-9]+)":\s*\(', m.group(1)))) or v["faces"]
        m = re.search(r"\nG\s*=\s*\{(.*?)\n\}\n", a, re.S)
        if m:
            v["gestures"] = sorted(set(re.findall(r'^\s*"([a-z_0-9]+)":', m.group(1), re.M))) or v["gestures"]
    except Exception:
        pass
    try:
        c = open(os.path.join(ROOT, "rbx", "chars.py"), encoding="utf-8").read().replace("\r", "")
        body = c[c.index("def _hair"):c.index("# ----", c.index("def _hair"))]
        hair = set(re.findall(r'kind == "([a-z]+)"', body))
        for grp in re.findall(r'kind in \(([^)]*)\)', body):
            hair |= set(re.findall(r'"([a-z]+)"', grp))
        hair.discard("none")
        if hair:
            v["hair"] = ["none"] + sorted(hair)
        ex = re.findall(r"def _x_([a-z]+)\(", c)
        v["extras"] = [e for e in ex if e != "hold"] or v["extras"]
    except Exception:
        pass
    try:
        fs = sorted({f[:-9] for f in os.listdir(os.path.join(ROOT, "assets", "faces")) if f.endswith("_eyes.png")})
        v["face_styles"] = fs or v["face_styles"]
    except Exception:
        pass
    return v


VOC = kit_vocab()


def pick(value, valid, aliases=None, default=None):
    """Map whatever the model wrote to a real kit name: exact, alias, or the closest spelling; else the default."""
    import difflib
    if isinstance(value, str):
        v = value.strip().lower().replace(" ", "_").replace("-", "_")
        if v in valid:
            return v
        if aliases and v in aliases and aliases[v] in valid:
            return aliases[v]
        close = difflib.get_close_matches(v, valid, n=1, cutoff=0.75)
        if close:
            return close[0]
    return default if default in valid else valid[0]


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
    emo = "; ".join(f"{k} = {EMOTIONS.get(k, k)}" for k in VOC["faces"])
    ges = "; ".join(f"{k} = {GESTURE_HINTS.get(k, k)}" for k in VOC["gestures"])
    return f"""WHAT YOU CAN FILM - the story may happen ANYWHERE; you describe each location and the renderer builds it from blocks:
 1. Ready-made locations (name them in "set"): "shop" (flower shop, slots {SETS['shop']}), "classroom" (2 seated desks {SETS['classroom']}), "street" (school street, slots {SETS['street']}).
 2. YOUR OWN locations: put each one under "sets" with a short CamelCase name, and use that name in a shot's "set". Up to 6 of them. Recipe:
    {{"kind":"room"|"outdoor", "size":[width,depth,height] (room about 26,26,13; outdoor about 70,70),
      "mood":{MOODS}, "floor":{{"style":{FLOORS},"color":"#hex"}}, "walls":{{"color":"#hex"}}, "windows":false,
      "sign":"<shop or place name in capitals, max 18 letters, optional>", "backdrop":"city"|"suburb"|"park"|"none" (outdoor only: the scenery behind the characters; give EVERY outdoor place a backdrop),
      "props":[{{"kind":<one of {prop_kinds()} or the name of a custom prop>,"region":{REGIONS},"count":1,"color":"#hex","scale":1.0,"label":"<text on a sign, optional>"}}]}}
    Characters in these locations stand on the slots {SPEC_SLOTS} (center is the middle of the stage; keep props off the middle: use back_wall, left_wall, right_wall, midback, corners, ring, front_left, front_right).
 2b. READY-MADE OBJECTS you can use by their exact name as a prop kind (saved designs and 3D models): {ready_made_names() or '(none yet)'}
 3. YOUR OWN objects: anything not in the prop list or the ready-made list (a jar of dirt, a golden toilet, a rocket...) goes in "custom_props": {{"ObjectName": {{"parts":[{{"shape":"cyl","size":[radius,height],"pos":[x,y,z],"color":"#hex"}},{{"shape":"box","size":[x,y,z],"pos":[x,y,z],"color":"#hex","metal":true}}]}}}}
    shapes: box (size [x,y,z]), cyl (size [radius,height]), sphere (size [radius] or [radius,_,z-stretch]); pos is [x,y,z] with z up from the floor; optional rot [deg,deg,deg], metal, glow. Then use the object's name as a prop "kind".
    Sizes: a character is about 5 tall; a table 3; a door 8; a tree 9.
 cam: {CAMS}   (ecu = extreme close-up on the face, cu, mcu, ms = medium shot with the people and the place, ws = wide shot of the whole place)     move (camera motion, use ONLY these exact words): {"; ".join(f"{k} = {MOVE_HINTS[k]}" for k in MOVES)}   (track only for a walking character on the street)
 face (the subject's emotion, use ONLY these exact words): {emo}
 anim (the subject's body gesture, use ONLY these exact words): {ges}
 face2 (optional): the emotion the face changes TO near the end of the shot (e.g. face "happy" then face2 "gasp" for a reaction beat).
 reactions (optional): {{"<other cast name>": "<emotion>"}} - what the other people in the shot feel (default: smile).
 cast look: hair {VOC['hair']}; face_style {VOC['face_styles']}; extras (list, optional) {VOC['extras']}; sleeves {SLEEVES}; shirt_kind {SHIRT_KINDS} (stripes/checker use shirt_c2 as the second color);
   colors are hex like "#f09a3c"; scale 1.0 normal, 0.5 tiny, 2.0 giant (optional per character)
 sfx names: {sfx_names()}"""


def shot_rules():
    return f"""SHOT RULES
 - Every shot: set, subject (a cast name), slots (cast name -> slot in that set, subject included, max 3 characters, classroom max 2), cam, move, anim, face, text, sfx (0-2 names).
 - 4-6 words of narration per shot, so each shot lasts about one second. Cut often.
 - CAMERA VARIETY IS REQUIRED: at least one third of the shots must be "ms" or "ws" (show the place and several characters), never more than two close shots (ecu/cu/mcu) in a row, use all five cam types, and use at least 8 different camera moves; every shot MOVES (never use drift twice in a row; prefer truck, orbit, crane, low_push, whip, dutch, pull, push).
 - Put 2-3 characters in a shot whenever the story has them together (use ms/ws for those).
 - EMOTION AND ACTING: the face and gesture must match the narration of that shot. Use at least 10 different emotions and 8 different gestures across the video, change the emotion when the story turns (use face2 for reaction beats), and give the other characters their own reactions.
 - Change location often: at least 2 different locations in this act, and never more than 5 shots in a row in the same place; cut to a different place for reactions and inserts. Every location named in the plan must appear in the story.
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
 - 3-5 named characters in the cast, each with a clear look; and 5-7 DIFFERENT locations (ready-made and/or your own recipes) that fit the story: a mix of rooms and outdoor places, each visually different (different mood, colors, props, backdrop and sign).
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
DEAD = set()                  # models that answered "quota used up" or "does not exist": never ask again this run
GOOD = [None]                 # the model that last worked: asked first next time
LAST_ERRORS = []
START = [time.time()]


class StoryStop(Exception):
    """Out of time, or the key/quota cannot work: stop with a clear message instead of waiting for the job timeout."""


def budget():
    return float(os.environ.get("STORY_BUDGET_SEC", "1000"))


def check_deadline():
    if time.time() - START[0] > budget():
        raise StoryStop(f"the story step used its {budget():.0f}s time budget")


def note(msg):
    LAST_ERRORS.append(msg); print(f"[{time.time() - START[0]:5.0f}s] {msg}", flush=True)


def error_info(body):
    """(message, retry delay in seconds or None) from a Gemini error body."""
    try:
        e = json.loads(body).get("error", {})
        delay = None
        for d in e.get("details", []) or []:
            if isinstance(d, dict) and d.get("retryDelay"):
                delay = float(str(d["retryDelay"]).rstrip("s"))
        return e.get("message", "")[:200], delay
    except Exception:
        return body[:200], None


def gemini_models(key):
    """Models to try, best first: GEMINI_MODELS if set, then every current flash model the API lists (newest first).
    Google retires model names often, so the list is read from the API. A bad key is reported right here."""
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
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            raise StoryStop(f"GEMINI_API_KEY was refused when listing models (HTTP {e.code}): the key is wrong, expired or the Generative Language API is not enabled for it")
        note(f"could not list Gemini models (HTTP {e.code})")
    except Exception as e:
        note("could not list Gemini models: " + str(e)[:100])
    found.sort(key=lambda t: (-t[0], t[1]))               # newest version first; the full flash before its lite sibling
    lst = order + [n for _, _, n in found if n not in order]
    lst = lst or ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    note(f"Gemini models to try: {lst[:6]}")
    _MODEL_CACHE["list"] = lst
    return lst


def call_gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, None
    models = gemini_models(key)
    order = ([GOOD[0]] if GOOD[0] in models else []) + [m for m in models if m != GOOD[0]]
    for model in order[:6]:
        if model in DEAD:
            continue
        wait = 5
        for attempt in range(3):                           # a busy model (503) or a rate limit (429): a few short waits, then the next model
            check_deadline()
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                r = http_json(url, {"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json", "maxOutputTokens": 8192}})
                GOOD[0] = model
                return parse_json(r["candidates"][0]["content"]["parts"][0]["text"]), f"gemini:{model}"
            except urllib.error.HTTPError as e:
                body = e.read().decode()
                msg, delay = error_info(body)
                note(f"gemini {model} HTTP {e.code}: {msg}")
                if e.code in (400, 401, 403) and "API key" in body:
                    raise StoryStop("GEMINI_API_KEY was refused: " + msg)
                if e.code in (400, 401, 403, 404):
                    DEAD.add(model); break                 # bad request / not allowed / retired name
                if e.code == 429 and any(t in body for t in ("PerDay", "per day", "limit: 0", "daily")):
                    DEAD.add(model); note(f"{model}: daily quota used up -> skipping it for this run"); break
                time.sleep(min((delay or wait) + 1, 40)); wait = min(wait * 2, 30)
            except StoryStop:
                raise
            except Exception as e:
                note(f"gemini {model} failed: {str(e)[:120]}"); time.sleep(wait); wait = min(wait * 2, 30)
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
           "walls": {"color": hexc(wl.get("color"), "#e9e4d8")}, "windows": bool(sp.get("windows")), "ceiling": sp.get("ceiling", True) is not False, "props": [],
           "backdrop": sp.get("backdrop") if sp.get("backdrop") in ("city", "suburb", "park", "none") else None,
           "sign": re.sub(r"[^A-Za-z0-9 !&'-]", "", str(sp.get("sign") or ""))[:18] or None, "sign_color": hexc(sp.get("sign_color"), "#d9453a")}
    props = sp.get("props") if isinstance(sp.get("props"), list) else []
    for e in props[:30]:
        if isinstance(e, dict) and e.get("kind"):
            out["props"].append({"kind": str(e["kind"])[:40], "region": e.get("region") if e.get("region") in REGIONS else "scatter",
                                 "count": int(num(e.get("count", 1), 1, 12, 1)), "color": hexc(e.get("color"), "#c8a060"), "scale": num(e.get("scale", 1.0), 0.4, 3.0, 1.0),
                                 "height": num(e.get("height"), 0.4, 30.0, 0.0) or None,
                                 "label": re.sub(r"[^A-Za-z0-9 !&'-]", "", str(e.get("label") or ""))[:18]})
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
    gest, faces = VOC["gestures"], VOC["faces"]
    sfx_ok = set(sfx_names())
    cast = {}
    for name, c in (story.get("cast") if isinstance(story.get("cast"), dict) else {}).items():
        c = _d(c)
        ex = c.get("extras") if isinstance(c.get("extras"), list) else []
        cast[str(name)] = {"skin": hexc(c.get("skin"), "#f2dbc6"), "shirt": hexc(c.get("shirt"), "#4a7fd9"),
                           "pants": hexc(c.get("pants"), "#2a2d36"), "hair": pick(c.get("hair"), VOC["hair"], {"bald": "bald", "spikey": "spiky", "hat": "tophat", "ponytail": "bun", "long": "bob"}, "short"),
                           "hair_color": hexc(c.get("hair_color"), "#3a2a1c"),
                           "face_style": pick(c.get("face_style"), VOC["face_styles"], {"boy": "kid", "man": "hero", "woman": "girl", "female": "girl", "male": "hero", "bad": "villain", "evil": "villain"}, "kid"),
                           "extras": [e for e in dict.fromkeys(pick(x, VOC["extras"], None, "") for x in ex[:3] if isinstance(x, str)) if e in VOC["extras"] and e != "backpack"],
                           "sleeves": pick(c.get("sleeves"), SLEEVES, None, "short"),
                           "shirt_kind": pick(c.get("shirt_kind"), SHIRT_KINDS, None, "plain"), "shirt_c2": hexc(c.get("shirt_c2"), "#ffffff"),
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
                      "anim": pick(raw.get("anim"), gest, GESTURE_ALIASES, "idle"),
                      "face": pick(raw.get("face"), faces, FACE_ALIASES, "happy"),
                      "face2": pick(raw.get("face2"), faces, FACE_ALIASES, "") if raw.get("face2") else None,
                      "reactions": {k: pick(v, faces, FACE_ALIASES, "smile") for k, v in _d(raw.get("reactions")).items() if k in cast and k != subj},
                      "text": text, "walk": walk,
                      "sfx": [x for x in (raw.get("sfx") or [])[:2] if x in sfx_ok]})
    if len(shots) < 4:
        raise ValueError("model returned too few usable shots")
    shots = merge_short(split_long(shots))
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
    story["sets"] = dict(sets)                    # keep every planned location: the location spreader below may cut to them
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


def spread_locations(story, max_run=5, min_sets=5):
    """Guarantee location changes: no more than `max_run` shots in a row in one place, and at least `min_sets` different places overall.
    A shot moved to another place keeps its subject and narration (it becomes a cutaway)."""
    shots = story["shots"]
    names = list(story["sets"]) + [x for x in {s_["set"] for s_ in shots} if x not in story["sets"]]
    if len(names) < 2 or not shots:
        return 0
    moved = 0

    def reassign(sh, new):
        subj = sh["subject"]
        first = (SETS.get(new) or SPEC_SLOTS)[0]
        sh["set"] = new; sh["slots"] = {subj: first}; sh["walk"] = None
        if sh["move"] == "track":
            sh["move"] = "push"

    run = 1
    for i in range(1, len(shots)):
        run = run + 1 if shots[i]["set"] == shots[i - 1]["set"] else 1
        if run > max_run:
            alts = [n for n in names if n != shots[i]["set"]]
            reassign(shots[i], alts[i % len(alts)]); moved += 1; run = 1
    used = {s_["set"] for s_ in shots}
    unused = [n for n in names if n not in used]
    if len(used) < min_sets and unused:
        step = max(3, len(shots) // (len(unused[: min_sets - len(used)]) + 1))
        for k, n in enumerate(unused[: min_sets - len(used)]):
            idx = min(len(shots) - 2, (k + 1) * step)
            reassign(shots[idx], n); moved += 1
    return moved


def merge_short(shots, minw=3):
    """A shot of 1-2 words lasts under half a second (sometimes zero frames after the voice timing): fold it into its neighbour."""
    out = []
    for sh in shots:
        if len(sh["text"].split()) < minw and out:
            out[-1] = dict(out[-1], text=out[-1]["text"] + " " + sh["text"])
        else:
            out.append(sh)
    if len(out) > 1 and len(out[0]["text"].split()) < minw:
        out[1] = dict(out[1], text=out[0]["text"] + " " + out[1]["text"]); out.pop(0)
    return out


def diversify(shots):
    """Guarantee the camera work the references have: a real mix of shot sizes and of moves, never a wall of close-ups."""
    n = len(shots)
    cam_quota = {"ecu": 0.12, "cu": 0.20, "mcu": 0.20, "ms": 0.26, "ws": 0.22}
    cyc = ["ws", "mcu", "ms", "ecu", "cu", "ms", "ws", "mcu"]
    counts = {c: 0 for c in CAMS}
    k = 0
    for i, sh in enumerate(shots):
        c = sh["cam"]; counts[c] += 1
        if i > 0 and counts[c] > max(2, int(cam_quota[c] * n) + 1):
            counts[c] -= 1
            for _ in range(len(cyc)):                        # the shot size that is still under its share
                cand = cyc[k % len(cyc)]; k += 1
                if counts[cand] < max(2, int(cam_quota[cand] * n)):
                    sh["cam"] = cand; counts[cand] += 1; break
            else:
                counts[c] += 1
    for i in range(2, n):                                    # never three of the same size in a row
        if shots[i]["cam"] == shots[i - 1]["cam"] == shots[i - 2]["cam"]:
            shots[i]["cam"] = cyc[i % len(cyc)]
    moves = ["push", "orbit", "drift", "crash"]
    quota = {"push": 0.22, "drift": 0.06, "orbit": 0.16, "crash": 0.10}       # anything else may fill the rest
    cycle = ["truck", "push", "crane_down", "orbit", "low_push", "pull", "whip", "dutch", "crane_up", "crash"]
    counts = {}
    k = 0
    for i, sh in enumerate(shots):
        m = sh["move"]
        if m == "track":
            continue
        counts[m] = counts.get(m, 0) + 1
        if m in quota and counts[m] > max(1, int(quota[m] * n)):
            counts[m] -= 1
            for _ in range(len(cycle)):                      # give the shot the next move that is still under its share
                cand = cycle[k % len(cycle)]; k += 1
                if counts.get(cand, 0) < max(2, int((quota.get(cand, 0.12)) * n)):
                    sh["move"] = cand; counts[cand] = counts.get(cand, 0) + 1; break
        if i and shots[i - 1]["move"] == sh["move"] and sh["move"] in ("drift", "push"):
            sh["move"] = cycle[(i + 2) % len(cycle)]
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


# ------------------------------------------------------------------ objects: library, ready-made models, auto-design
LIB_DIR = os.path.join(ROOT, "library", "props")


def _asset_index():
    import importlib.util
    sp = importlib.util.spec_from_file_location("asset_index", os.path.join(ROOT, "rbx", "asset_index.py"))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def norm(name):
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def library_names():
    try:
        return sorted(f[:-5] for f in os.listdir(LIB_DIR) if f.endswith(".json"))
    except Exception:
        return []


def ready_made_names():
    """Objects that already exist as a saved design or a CC0 model: the story writer may use these exact names."""
    try:
        models = _asset_index().names(150)
    except Exception:
        models = []
    return library_names() + [m for m in models if norm(m) not in {norm(x) for x in library_names()}]


def recipe_ok(rec):
    """Sanity check of a designed object: enough parts, a believable size (character = 5 tall)."""
    parts = (rec or {}).get("parts") or []
    if not (4 <= len(parts) <= 24):
        return False
    top = 0.0; width = 0.0
    for p in parts:
        sz = p.get("size") or [1]; pos = p.get("pos") or [0, 0, 0]
        z = pos[2] if len(pos) > 2 else 0
        if p.get("shape") == "cyl":
            half = (sz[1] if len(sz) > 1 else sz[0] * 2) / 2; width = max(width, 2 * sz[0])
        elif p.get("shape") == "sphere":
            half = sz[0] * ((sz[2] / sz[0]) if len(sz) > 2 and sz[0] else 1); width = max(width, 2 * sz[0])
        else:
            half = (sz[2] if len(sz) > 2 else sz[-1]) / 2; width = max(width, sz[0])
        top = max(top, z + half)
    return 0.5 <= top <= 18 and width <= 16


def resolvable(kind, custom):
    k = norm(kind)
    if k in {norm(x) for x in prop_kinds()}:
        return True
    if k in {norm(x) for x in library_names()}:
        return True
    if k in {norm(n) for n, rec in (custom or {}).items() if recipe_ok(rec)}:
        return True
    try:
        if _asset_index().find(kind):
            return True
    except Exception:
        pass
    return False


def design_prompt(name, context):
    ex = {}
    for n in ("GoldenToilet", "RocketShip", "JarOfDirt"):
        try:
            ex[n] = json.load(open(os.path.join(LIB_DIR, n + ".json"), encoding="utf-8"))
        except Exception:
            pass
    return f"""You design ONE object for a Roblox-style (blocky, toy-like) 3D scene by listing primitive parts. Return JSON only.

OBJECT: {name}
WHERE IT APPEARS: {context}

RULES
 - 6 to 16 parts. Shapes: "box" size [x,y,z]; "cyl" size [radius,height]; "sphere" size [radius] or [radius,_,z-stretch].
 - pos is [x,y,z] from the object's centre on the floor: z is UP, z=0 is the floor, the FRONT of the object faces -y (toward the camera). Put every part where it belongs; parts must touch or overlap so nothing floats.
 - Units: a character is 5 tall, a door 8, a table 3, a car 3.5 tall and 9 long. Make the object a believable size for that.
 - Silhouette first (the big shapes that make it recognisable), then 3-6 small details (handles, buttons, windows, legs, labels).
 - 2-4 colors as "#hex"; "metal": true for shiny metal parts; "glow": true for lights, screens, fire. Optional "rot": [deg,deg,deg].
 - Keep it simple and chunky: toy bricks, not realism.

EXAMPLES (same format):
{json.dumps(ex)}

OUTPUT ONLY JSON: {{"parts":[{{"shape":"box","size":[1,1,1],"pos":[0,0,0.5],"color":"#cccccc"}}]}}"""


def design_object(name, context):
    for attempt in range(3):
        raw, _ = call_llm(design_prompt(name, context))
        if not raw:
            continue
        rec = clean_custom_props({name: raw}).get(name)
        if rec and recipe_ok(rec):
            return rec
        print(f"  design of {name!r} rejected (attempt {attempt + 1})")
    return None


def ensure_objects(story, max_new=8):
    """Every object the story names must exist: built-in, saved, a ready-made model, or a freshly designed recipe.
    New designs are saved in engine/library/props so the next video reuses them (the library grows over time)."""
    report = {"builtin_or_saved_or_model": 0, "designed": [], "block": []}
    custom = story.get("custom_props") or {}
    os.makedirs(LIB_DIR, exist_ok=True)
    seen, todo = set(), []
    for nm, sp in story["sets"].items():
        for e in sp["props"]:
            k = norm(e["kind"])
            if k in seen:
                continue
            seen.add(k)
            if resolvable(e["kind"], custom):
                report["builtin_or_saved_or_model"] += 1
            else:
                todo.append((e["kind"], nm))
    for kind, setname in todo[:max_new]:
        ctx = f"in the location '{setname}' of the story '{story.get('title')}'. Narration near it: " + \
              " / ".join(s_["text"] for s_ in story["shots"] if s_["set"] == setname)[:240]
        rec = design_object(kind, ctx)
        if rec:
            custom[kind] = rec
            safe = re.sub(r"[^A-Za-z0-9]", "", kind)[:40] or "Object"
            json.dump(rec, open(os.path.join(LIB_DIR, safe + ".json"), "w", encoding="utf-8"), indent=1)
            report["designed"].append(kind)
        else:
            report["block"].append(kind)
    report["block"] += [k for k, _ in todo[max_new:]]
    story["custom_props"] = custom
    for sp in story["sets"].values():
        sp["custom_props"] = {k: custom[k] for k in {e["kind"] for e in sp["props"]} if k in custom}
    return report


def call_llm(prompt):
    check_deadline()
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
            places = set(clean_all_sets(raw)) | {x for a_ in acts for x in (a_.get("locations") or []) if x in SETS}
            if len(places) < 4 and attempt < 2:                 # a one- or two-room story never changes location: ask again
                print(f"plan has only {len(places)} locations -> asking again")
                idea = (idea + " ").strip() + f" (YOUR LAST PLAN HAD ONLY {len(places)} LOCATIONS: GIVE 5 TO 7 DIFFERENT ONES)"
                continue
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
        for attempt in range(2):
            shots_n = max(6, round(words / 4.8))
            raw, used2 = call_llm(build_act_prompt(plan, i, n_acts, words, tail, shots_n, note))
            if not raw or not isinstance(raw.get("shots"), list):
                note = "RETURN THE JSON WITH A 'shots' LIST."; continue
            n = sum(len(" ".join(str(x.get("text", "")).split()).split()) for x in raw["shots"] if isinstance(x, dict))
            got = raw["shots"]
            print(f"  act {i + 1}/{n_acts}: {len(got)} shots, {n} words (wanted {words})")
            longest = max([len(str(x.get("text", "")).split()) for x in got if isinstance(x, dict)] or [0])
            places = [str(x.get("set")) for x in got if isinstance(x, dict)]
            run = best = 1
            for a_, b_ in zip(places, places[1:]):
                run = run + 1 if a_ == b_ else 1; best = max(best, run)
            varied = len(got) < 8 or (len(set(places)) >= 2 and best <= 6)
            if 0.82 * words <= n <= 1.18 * words and len(got) >= 0.7 * shots_n and longest <= 9 and varied:
                break
            note = f"YOUR LAST TRY HAD {n} WORDS, {len(got)} SHOTS, A SHOT OF {longest} WORDS AND {len(set(places))} LOCATION(S) WITH A RUN OF {best}. WRITE EXACTLY {shots_n} SHOTS, {words} WORDS, NO SHOT OVER 8 WORDS, AT LEAST 2 DIFFERENT LOCATIONS, NEVER MORE THAN 5 SHOTS IN A ROW IN ONE PLACE."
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
    START[0] = time.time()
    if not o.offline:
        try:
            raw, used = generate_staged(ctx, o.idea, seconds, max_words)
        except StoryStop as e:
            sys.exit("STORY STOPPED: " + str(e) + ".\nLast errors:\n  " + "\n  ".join(LAST_ERRORS[-6:] or ["(none)"]) +
                     "\nWhat to do: wait a few minutes and run again; if it says 'daily quota', use another GEMINI_API_KEY or add OPENROUTER_API_KEY as a backup.")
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
    if used != "offline-sample" and not o.offline:
        rep = ensure_objects(story)
        print(f"  objects: {rep['builtin_or_saved_or_model']} ready (built-in / saved / model), designed now: {rep['designed']}, plain blocks: {rep['block']}")
    moved = spread_locations(story)
    if moved:
        print(f"  location spread: moved {moved} shots to other places so the video keeps changing location")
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
