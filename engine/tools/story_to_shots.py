"""story.json -> videos/<slug>/shots.py        python tools/story_to_shots.py <slug>
The generated file is plain Python (readable, editable): the story data plus a generic builder that uses only
layouts and cameras that were verified by renders (flower shop counter, classroom desks, street)."""
import json, os, pprint, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

TEMPLATE = r'''
from shotkit import *
from rbx import story
from rbx.story import *
import math, os, random
from mathutils import Vector
from rbx import spec_world

V = Video(__file__)
story.bind(V)

# ---- stage: where a character can stand, per set. (x, y, z, rot). Cameras are solved from these and clamped inside the set.
SHOP = {"counter_c": (0.0, 6.0, 1.0), "counter_l": (-3.4, 6.0, 1.0), "counter_r": (3.4, 6.0, 1.0),
        "front_l": (-3.0, 1.5, 0.0), "front_r": (3.0, 1.5, 0.0)}
STREET = {"road_c": (0.0, -30.0, 0.0), "road_l": (-5.0, -30.0, 0.0), "road_r": (5.0, -30.0, 0.0),
          "school_c": (0.0, -14.0, 0.0), "school_l": (-5.0, -14.0, 0.0), "school_r": (5.0, -14.0, 0.0)}
BOUNDS = {"shop": (-10.5, 10.5, -7.0, 7.5), "classroom": (-11.0, 11.0, -9.0, 13.0), "street": (-38.0, 38.0, -52.0, 6.0)}
DIST = {"ecu": 3.4, "cu": 4.6, "mcu": 6.4, "ms": 8.6, "ws": 13.0}
LENS = {"ecu": 30, "cu": 28, "mcu": 26, "ms": 24, "ws": 22}
YAW_JITTER = (-16, 14, 0, 24, -24)


import bpy
from rbx import acting as _acting

OK_FACES, OK_GESTURES = set(_acting.EXPR), set(_acting.G)
# emotions whose mouth must stay visible: no talking animation over a scream, a yawn, a cry...
TALKY = {"neutral", "happy", "smile", "grin", "joy", "talk", "shout", "smug", "determined", "confused", "worried", "angry", "furious", "bored", "side_l", "side_r", "wink"}
OK_HAIR = {"none", "spiky", "slick", "short", "messy", "cap", "bob", "helmet", "buzz", "bun", "tophat", "pilot", "bald"}


def safe_face(x, default="happy"):
    return x if x in OK_FACES else default


def mkchar(name, t0, t1, expr, plain=False):
    """Build a character from its look. Anything the kit cannot build falls back to a plain default look."""
    c = CAST[name]
    expr = safe_face(expr)
    try:
        if plain:
            raise RuntimeError("plain look requested")
        ch = chars.Char(name, skin=c["skin"], shirt=c["shirt"], pants=c["pants"], hair=c["hair"] if c["hair"] in OK_HAIR else "short",
                        hair_color=c["hair_color"], face=c["face_style"], sleeves=c.get("sleeves", "short"),
                        shirt_kind=(None if c.get("shirt_kind", "plain") == "plain" else c["shirt_kind"]), shirt_c2=c.get("shirt_c2"),
                        extras=tuple(c.get("extras") or ()), scale=float(c.get("scale", 1.0)))
    except Exception as e:
        if not plain:
            print(f"!! look of {name} failed ({e!r}); using a plain look")
        for ob in [o for o in bpy.data.objects if o.name.startswith(name + "_")]:
            bpy.data.objects.remove(ob, do_unlink=True)
        ch = chars.Char(name, skin=c["skin"], shirt=c["shirt"], pants=c["pants"], hair="short", hair_color=c["hair_color"], face="kid",
                        scale=float(c.get("scale", 1.0)))
    return story._live(ch, t0, t1, expr)


def shop_z(slot, sc):
    """Behind the counter the body is hidden, so stand the head at counter height whatever the character's scale."""
    return max(0.0, 5.62 - FH * sc) if slot.startswith("counter") else 0.0


def stage_pos(setname, slot, sc=1.0):
    if setname == "shop":
        x, y, z = SHOP[slot]
        return (x, y, shop_z(slot, sc))
    if setname == "street":
        return STREET[slot]
    return None


def _clear(cx, cy, tgt, avoid):
    """True when the camera is not inside a prop footprint and no prop stands between it and the subject."""
    for (a0, a1, b0, b1) in avoid:
        if a0 <= cx <= a1 and b0 <= cy <= b1:
            return False
    for k in range(1, 19):                                   # sample the line of sight up to 90% of the way
        px, py = cx + (tgt[0] - cx) * k / 20.0, cy + (tgt[1] - cy) * k / 20.0
        for (a0, a1, b0, b1) in avoid:
            if a0 <= px <= a1 and b0 <= py <= b1:
                return False
    return True


def solve_cam(bounds, target, yaw, dist, avoid=()):
    """Pick a camera for (target, yaw, dist): inside the set, clear of props, with a clear line of sight.
    Tries the wanted angle first, then other angles up to 50 degrees away; shrinks the distance if needed.
    Returns (distance, yaw)."""
    x0, x1, y0, y1 = bounds
    for dy in (0, 25, -25, 50, -50):
        d = dist
        while d > 2.4:
            cx = target[0] + d * math.sin(math.radians(yaw + dy)); cy = target[1] - d * math.cos(math.radians(yaw + dy))
            if x0 <= cx <= x1 and y0 <= cy <= y1 and _clear(cx, cy, target, avoid):
                return d, yaw + dy
            d *= 0.92
    for dy in (0, 25, -25, 50, -50):                         # no clear line of sight anywhere: at least stay outside the props
        d = dist
        while d > 2.4:
            cx = target[0] + d * math.sin(math.radians(yaw + dy)); cy = target[1] - d * math.cos(math.radians(yaw + dy))
            if x0 <= cx <= x1 and y0 <= cy <= y1 and not any(a0 <= cx <= a1 and b0 <= cy <= b1 for (a0, a1, b0, b1) in avoid):
                return d, yaw + dy
            d *= 0.92
    return 2.6, yaw


def build_shot(i, sh, t0, t1, safe=False):
    """Build one shot. safe=True builds the simplest version (subject only, plain look, no gesture) - used if the full one fails."""
    st, subj = sh["set"], sh["subject"]
    t1 = max(t1, t0 + 0.2)                                   # a shot only a frame or two long still gets valid camera keys
    info = None
    if st == "shop":
        world((0.9, 0.85, 0.9), 0.5); W2.flower_shop()
    elif st == "classroom":
        class_scene(t0, t1, kids=6)
    elif st == "street":
        town_scene()
    else:
        info = spec_world.build_set(SETS[st])                # any other location: built from its recipe
    slots = {subj: sh["slots"][subj]} if safe else sh["slots"]
    reactions = {} if safe else (sh.get("reactions") or {})
    actors = {}
    for name, slot in slots.items():
        expr = sh["face"] if name == subj else reactions.get(name, "smile")
        ch = mkchar(name, t0, t1, expr, plain=safe)
        if st == "classroom":
            W.sit(ch, t0, E_DESK if slot == "desk_a" else L_DESK)
        elif info:
            x, y, z, rot = info["slots"][slot]
            ch.pose(t0, loc=(x, y, z), rot=rot)
        else:
            x, y, z = stage_pos(st, slot, float(CAST[name].get("scale", 1.0)))
            ch.pose(t0, loc=(x, y, z), rot=0)
        actors[name] = (ch, slot)
    A, slot = actors[subj]
    walking = sh.get("walk") and st == "street" and not safe
    if walking:
        f, t = sh["walk"]
        (fx, fy, fz), (tx, ty, tz) = STREET[f], STREET[t]
        A.walk(t0, t1, (fx, fy, 0), (tx, ty, 0), rate=2.4)
    anim = sh["anim"] if sh["anim"] in OK_GESTURES else "idle"
    if anim != "idle" and not walking and not safe:
        A.act(t0 + 0.1, anim, 0.9)
    if not walking and sh["face"] in TALKY:
        lips(A, t0, t1)
    f2 = sh.get("face2")
    if f2 and not safe and f2 in OK_FACES and t1 - t0 > 0.5:     # the face changes near the end of the shot: a reaction beat
        A.face(t0 + 0.55 * (t1 - t0), f2)
    # ---- camera
    cam, kind, move = Cam(), sh["cam"], ("push" if safe else sh["move"])
    lens = LENS[kind]
    sc_ = float(CAST[subj].get("scale", 1.0))
    bounds, avoid = (info["bounds"], info["avoid"]) if info else (BOUNDS[st], ())
    if st == "classroom":
        seat = E_SEAT if slot == "desk_a" else L_SEAT
        tgt = up(seat, 4.4 if kind != "ws" else 3.2); yaw = 196
    elif info:
        x, y, z, rot = info["slots"][slot]; tgt = (x, y, z + (FH if kind != "ws" else 3.2) * sc_); yaw = YAW_JITTER[i % 5]
    elif st == "shop":
        x, y, z = stage_pos("shop", slot, sc_); tgt = (x, y, z + (FH if kind != "ws" else 3.2) * sc_); yaw = YAW_JITTER[i % 5]
    else:
        x, y, z = STREET[slot] if not walking else STREET[sh["walk"][0]]
        tgt = (x, y, z + (FH if kind != "ws" else 3.2)); yaw = YAW_JITTER[i % 5]
    d, yaw = solve_cam(bounds, tgt, yaw, DIST[kind] * max(1.0, sc_) * 1.3, avoid)   # the push starts at 1.15x and the orbit swings +-24 deg: keep the farthest point inside
    d = d / 1.3
    zmax = info["zmax"] if info else (40.0 if st == "street" else 11.0)
    done = False
    if walking and move == "track":
        cam.track(A, t0, t1, offset=(1.5, -max(5.0, min(d, 9.0)), 1.5), look_up=4.0, lens=lens); done = True
    elif move in CUSTOM_MOVES:
        done = custom_move(cam, move, t0, t1, tgt, yaw, d, lens, bounds, avoid, zmax, i)
    elif move == "orbit":
        cam.orbit(t0, t1, tgt, d, yaw - 34, yaw + 34, pitch=5, lens=lens, fstop=4); done = True
    elif move == "drift":
        cam.push(t0, t1, tgt, d, d * 1.08, yaw=yaw - 6, pitch=4, lens=lens, yaw1=yaw + 6, fstop=4); done = True
    if not done:                                              # push (also the fallback for any move that does not fit the room)
        cam.push(t0, t1, tgt, d * 1.3, d * 0.75, yaw=yaw, pitch=4, lens=lens, yaw1=yaw + 10, fstop=4)
        if move == "crash":
            cam.crash(t0 + 0.12, lens, lens + 12, 0.1)
    energetic = sh["face"] in ("panic", "scream", "terror", "furious", "shout", "scared", "shock", "gasp")
    cam.handheld(1.8 if energetic else (1.2 if i % 3 == 0 else 0.9))
    if not safe:
        for k, name in enumerate(sh.get("sfx", [])):
            sfx(t0 + 0.04 + 0.35 * k, name, 0.7)


CUSTOM_MOVES = {"pull", "truck", "crane_down", "crane_up", "low_push", "whip", "dutch"}
from rbx.core import orbit_pos


def plan_move(move, tgt, yaw, d, i):
    """Camera keys for the stronger moves: [(u, location, aim point, lens factor, roll degrees)], u = 0..1 through the shot."""
    P = lambda dd, yy, pp: orbit_pos(tgt, dd, yy, pp)
    ly = math.radians(yaw); lat = (math.cos(ly), math.sin(ly), 0.0)
    sgn = 1 if i % 2 else -1
    if move == "pull":
        return [(0, P(d * 0.8, yaw, 4), tgt, 1.0, 0), (1, P(d * 1.35, yaw + sgn * 8, 5), tgt, 1.0, 0)]
    if move == "truck":
        a = d * 0.62
        b = P(d, yaw, 4)
        return [(0, (b[0] - sgn * lat[0] * a, b[1] - sgn * lat[1] * a, b[2]), tgt, 1.0, 0), (1, (b[0] + sgn * lat[0] * a, b[1] + sgn * lat[1] * a, b[2]), tgt, 1.0, 0)]
    if move == "crane_down":
        return [(0, P(d, yaw, 38), tgt, 1.0, 0), (1, P(d * 0.92, yaw, 3), tgt, 1.0, 0)]
    if move == "crane_up":
        return [(0, P(d * 0.9, yaw, 3), tgt, 1.0, 0), (1, P(d, yaw, 34), tgt, 1.0, 0)]
    if move == "low_push":
        return [(0, P(d * 1.25, yaw, -14), tgt, 1.0, 0), (1, P(d * 0.85, yaw + sgn * 6, -22), tgt, 1.0, 0)]
    if move == "whip":
        b = P(d, yaw, 4); away = (tgt[0] + lat[0] * d * 1.5 * sgn, tgt[1] + lat[1] * d * 1.5 * sgn, tgt[2])
        return [(0, b, away, 0.7, 0), (0.3, b, tgt, 1.0, 0), (1, P(d * 0.88, yaw, 4), tgt, 1.0, 0)]
    if move == "dutch":
        return [(0, P(d * 1.15, yaw, 4), tgt, 1.0, -9 * sgn), (1, P(d * 0.82, yaw + 8, 4), tgt, 1.0, 9 * sgn)]
    return None


def custom_move(cam, move, t0, t1, tgt, yaw, d, lens, bounds, avoid, zmax, i):
    """Try the move at full size, then smaller, until every key is inside the set and in the clear. False = use a plain push."""
    x0, x1, y0, y1 = bounds
    for f in (1.0, 0.85, 0.7, 0.55):
        keys = plan_move(move, tgt, yaw, d * f, i)
        ok = bool(keys)
        for (_, loc, aimp, _, _) in keys or []:
            if not (x0 <= loc[0] <= x1 and y0 <= loc[1] <= y1 and 0.8 <= loc[2] <= zmax and _clear(loc[0], loc[1], tgt, avoid)):
                ok = False; break
        if ok:
            for (u, loc, aimp, lf, roll) in keys:
                cam.key(t0 + u * (t1 - t0), loc, aimp, lens=lens * lf, roll=roll, focus=tgt, fstop=4, ease="EASE_IN_OUT" if u == 1 else None)
            return True
    return False


def make_shot(i, sh):
    def fn(t0, t1):
        before = set(bpy.data.objects)
        try:
            build_shot(i, sh, t0, t1)
        except Exception as e:                               # never lose a shot: clear what was built and draw the simple version
            import traceback
            print(f"!! shot {i} failed ({e!r}); drawing a simple version instead\n" + traceback.format_exc())
            for ob in [o for o in bpy.data.objects if o not in before]:
                bpy.data.objects.remove(ob, do_unlink=True)
            for coll in [c for c in bpy.data.collections if not c.objects and not c.children]:
                bpy.data.collections.remove(coll)
            build_shot(i, sh, t0, t1, safe=True)
    fn.__name__ = f"s{i:02d}"
    return fn


for _i, _sh in enumerate(STORY["shots"], start=1):
    S(_i, _sh["w0"], _sh["w1"], f'{_sh["set"]}/{_sh["cam"]}/{_sh["move"]}: {_sh["text"][:40]}')(make_shot(_i, _sh))
'''


def build(slug):
    vdir = os.path.join(ROOT, "videos", slug)
    story = json.load(open(os.path.join(vdir, "story.json"), encoding="utf-8"))
    head = '"""AUTO-GENERATED by tools/story_to_shots.py from story.json. Edit story.json and regenerate, or edit this file by hand."""\n'
    body = head + "STORY = " + pprint.pformat({"shots": story["shots"]}, width=150, sort_dicts=False) + "\nCAST = " + \
        pprint.pformat(story["cast"], width=150, sort_dicts=False) + "\nSETS = " + \
        pprint.pformat(story.get("sets") or {}, width=150, sort_dicts=False) + "\n" + TEMPLATE   # repr, not JSON: null/true would be invalid Python
    open(os.path.join(vdir, "shots.py"), "w", encoding="utf-8").write(body)
    print(f"wrote videos/{slug}/shots.py ({len(story['shots'])} shots)")


if __name__ == "__main__":
    build(sys.argv[1])
