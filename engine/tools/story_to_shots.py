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


def mkchar(name, t0, t1, expr):
    c = CAST[name]
    return story._live(chars.Char(name, skin=c["skin"], shirt=c["shirt"], pants=c["pants"], hair=c["hair"],
                                  hair_color=c["hair_color"], face=c["face_style"], scale=float(c.get("scale", 1.0))), t0, t1, expr)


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


def make_shot(i, sh):
    def fn(t0, t1):
        st, subj = sh["set"], sh["subject"]
        info = None
        if st == "shop":
            world((0.9, 0.85, 0.9), 0.5); W2.flower_shop()
        elif st == "classroom":
            class_scene(t0, t1, kids=6)
        elif st == "street":
            town_scene()
        else:
            info = spec_world.build_set(SETS[st])          # any other location: built from its recipe
        actors = {}
        for name, slot in sh["slots"].items():
            expr = sh["face"] if name == subj else "smile"
            ch = mkchar(name, t0, t1, expr)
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
        walking = sh.get("walk") and st == "street"
        if walking:
            f, t = sh["walk"]
            (fx, fy, fz), (tx, ty, tz) = STREET[f], STREET[t]
            A.walk(t0, t1, (fx, fy, 0), (tx, ty, 0), rate=2.4)
        if sh["anim"] != "idle" and not walking:
            A.act(t0 + 0.1, sh["anim"], 0.9)
        if not walking:
            lips(A, t0, t1)
        # ---- camera
        cam, kind, move = Cam(), sh["cam"], sh["move"]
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
        d, yaw = solve_cam(bounds, tgt, yaw, DIST[kind] * max(1.0, sc_) * 1.2, avoid)   # the push starts at 1.15x and the orbit swings +-24 deg: keep the farthest point inside
        d = d / 1.2
        if walking and move == "track":
            cam.track(A, t0, t1, offset=(1.5, -max(5.0, min(d, 9.0)), 1.5), look_up=4.0, lens=lens)
        elif move == "orbit":
            cam.orbit(t0, t1, tgt, d, yaw - 24, yaw + 24, pitch=5, lens=lens, fstop=4)
        elif move == "drift":
            cam.push(t0, t1, tgt, d, d * 1.05, yaw=yaw - 5, pitch=4, lens=lens, yaw1=yaw + 5, fstop=4)
        else:
            cam.push(t0, t1, tgt, d * 1.15, d * 0.85, yaw=yaw, pitch=4, lens=lens, yaw1=yaw + 10, fstop=4)
            if move == "crash":
                cam.crash(t0 + 0.12, lens, lens + 12, 0.1)
        cam.handheld(0.9)
        for k, name in enumerate(sh.get("sfx", [])):
            sfx(t0 + 0.04 + 0.35 * k, name, 0.7)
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
