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


def build_prompt(ctx, idea, seconds):
    gest, faces = kit_vocab()
    words = int(seconds * WPS)
    shots = max(8, int(seconds * 0.9))
    return f"""You write one viral Roblox-style story short (9:16) as a JSON shot plan.

TARGET: about {seconds} seconds = about {words} spoken words in {shots} shots (about 4-6 words per shot, one short phrase of narration per shot).
The narration across all shots, read in order, must be ONE continuous story told in first person or by a narrator.
STRUCTURE: shot 1 is a hook that makes a stranger stay (result-first, a strange rule, or a conflict); then escalation; a twist or payoff near the end; the last shot is a punchy button.
PREMISE: {idea or "invent one that fits the reference structure below"}

REFERENCE BLUEPRINT (structure/pacing of a reel that performed - borrow the SHAPE, never the plot or wording):
{ctx['blueprint'] or '(none supplied)'}

REFERENCE HOOKS (style only, do not reuse): {json.dumps(ctx['hooks'])}
REFERENCE SCRIPTS (style only, do not reuse): {json.dumps([s[:500] for s in ctx['scripts']])}

WORLD YOU CAN FILM (nothing else exists):
 sets and the stage slots in them: {json.dumps(SETS)}
 max characters in one shot: {json.dumps(MAX_CHARS)}   (classroom characters are seated at desks)
 cam: {CAMS}   (ecu = extreme close-up on the face ... ws = wide)     move: {MOVES}   (track only for a walking character on the street)
 anim (gesture of the subject): {gest}
 face (expression of the subject): {faces}
 hair: {HAIR}   face_style: {FACE_STYLES}   colors are hex like "#f09a3c"
 sfx names: {sfx_names()}

RULES
 - 2-4 named characters in the cast; give each a clear look (shirt/pants colors that contrast, hair, face_style).
 - Every shot: set, subject (a cast name), slots (cast name -> slot in that set, subject included), cam, move, anim, face, text, sfx (0-2 names).
 - Vary set and cam from shot to shot; never repeat the same cam three times in a row.
 - Street only: optional "walk": ["road_l","road_r"] makes the subject walk between two slots during the shot.
 - text: plain words, no emojis, no stage directions. Numbers as digits.
 - "keys": 6-12 words from the narration that deserve yellow emphasis captions.
 - SEO: title (max 70 chars, curiosity + keyword), 3 title_variants, caption (one hook line + hashtags), 8-12 hashtags (no spaces), description (2 sentences using the main keywords), 12 keywords.

OUTPUT ONLY JSON:
{{"title":"","title_variants":["","",""],"caption":"","hashtags":["#roblox"],"description":"","keywords":[""],"keys":[""],
 "cast":{{"Name":{{"skin":"#f2dbc6","shirt":"#f09a3c","pants":"#3b4a6a","hair":"short","hair_color":"#5a3a22","face_style":"hero"}}}},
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


def clean(story):
    """Force the model output into values the renderer supports; never raise on small mistakes."""
    gest, faces = kit_vocab()
    sfx_ok = set(sfx_names())
    cast = {}
    for name, c in (story.get("cast") or {}).items():
        c = c or {}
        cast[str(name)] = {"skin": hexc(c.get("skin"), "#f2dbc6"), "shirt": hexc(c.get("shirt"), "#4a7fd9"),
                           "pants": hexc(c.get("pants"), "#2a2d36"), "hair": c.get("hair") if c.get("hair") in HAIR else "short",
                           "hair_color": hexc(c.get("hair_color"), "#3a2a1c"),
                           "face_style": c.get("face_style") if c.get("face_style") in FACE_STYLES else "kid"}
    if not cast:
        raise ValueError("model returned no cast")
    names = list(cast)
    shots, prev_cam = [], []
    for raw in story.get("shots") or []:
        text = " ".join(str(raw.get("text", "")).split())
        if not text:
            continue
        st = raw.get("set") if raw.get("set") in SETS else "street"
        subj = raw.get("subject") if raw.get("subject") in cast else names[0]
        slots = {k: v for k, v in (raw.get("slots") or {}).items() if k in cast and v in SETS[st]}
        slots.setdefault(subj, None)
        free = [s for s in SETS[st]]
        used = set()
        ordered = [subj] + [n for n in slots if n != subj]
        final = {}
        for n in ordered[:MAX_CHARS[st]]:
            want = slots.get(n)
            if want in used or want is None:
                want = next((s for s in free if s not in used), None)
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
    # word index of each shot inside the single narration line (voice timing works on whitespace words)
    i = 0
    for sh in shots:
        sh["w0"] = i; i += len(sh["text"].split()); sh["w1"] = i
    shots[-1]["w1"] = None
    story = dict(story); story["cast"] = cast; story["shots"] = shots
    return story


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug"); ap.add_argument("--idea", default=""); ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--vault", default=os.environ.get("VAULT_DIR", "")); ap.add_argument("--offline", action="store_true")
    o = ap.parse_args()
    vdir = os.path.join(ROOT, "videos", o.slug); os.makedirs(os.path.join(vdir, "audio"), exist_ok=True)
    ctx = vault_context(o.vault)
    story, used = (None, None)
    if not o.offline:
        prompt = build_prompt(ctx, o.idea, o.seconds)
        for attempt in range(3):
            for fn in (call_gemini, call_openrouter):
                raw, used = fn(prompt)
                if raw:
                    try:
                        story = clean(raw); break
                    except Exception as e:
                        print("story rejected:", e); story = None
            if story:
                break
    if not story:
        print("!! no model output -> using the built-in sample story" if not o.offline else "offline sample story")
        story, used = clean(offline_story()), "offline-sample"
    texts = [s["text"] for s in story["shots"]]
    script = " ".join(texts)
    n = len(script.split())
    print(f"story: {len(story['shots'])} shots, {n} words, about {n / WPS:.0f}s at {WPS} words/s  (model: {used}, blueprint: {ctx['bp_id'] or '-'})")
    json.dump(story, open(os.path.join(vdir, "story.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    open(os.path.join(vdir, "script.txt"), "w", encoding="utf-8").write(f"# generated by story_gen ({used}); blueprint {ctx['bp_id'] or '-'}\n{script}\n")
    meta = {k: story.get(k) for k in ("title", "title_variants", "caption", "hashtags", "description", "keywords", "keys")}
    meta.update({"slug": o.slug, "model": used, "reference_blueprint": ctx["bp_id"], "cast": list(story["cast"]), "seconds_estimate": round(n / WPS, 1)})
    json.dump(meta, open(os.path.join(vdir, "meta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
