"""Locations and props built from a SPEC (a small JSON recipe) instead of hand-written code.

Why this exists: Blender only draws what code builds. The kit ships a library of hand-made sets; for every other place
or object a story needs, the story generator writes a recipe and this module turns it into geometry made of boxes,
cylinders and spheres (the same Roblox-block look as the kit). Nothing here can fail on an unknown word: unknown prop
kinds become a plain block in the requested color, unknown regions become 'scatter', bad numbers are clamped.

build_set(spec) -> dict(coll, bounds=(x0,x1,y0,y1), zmax, slots={name:(x,y,z,rot)}, avoid=[(x0,x1,y0,y1)], kind)
Units match the kit: a character is about 5 tall, a door 8, the flower shop floor is 24 x 24."""
import math, random
import bpy
from .core import D, mat, hexc, box, cyl, sphere, plane, empty, light, collection, text as _text, world as _world
from .sets import planks, checker_mat, wood, tiles
from .world import sky, sun
from . import asset_lib
import json as _json, os as _os

MOODS = {   # world color, world strength, key color, key power per m2, fill color
    "day":    ((0.90, 0.88, 0.95), 0.50, (1.00, 0.96, 0.90), 5.0, (1.0, 0.92, 0.95)),
    "warm":   ((1.00, 0.84, 0.70), 0.45, (1.00, 0.80, 0.60), 5.0, (1.0, 0.85, 0.7)),
    "golden": ((1.00, 0.80, 0.35), 0.55, (1.00, 0.85, 0.40), 5.5, (1.0, 0.8, 0.4)),
    "night":  ((0.10, 0.13, 0.30), 0.25, (0.55, 0.65, 1.00), 3.2, (0.5, 0.5, 0.9)),
    "spooky": ((0.18, 0.24, 0.20), 0.22, (0.70, 1.00, 0.75), 3.4, (0.6, 0.9, 0.7)),
    "cold":   ((0.75, 0.85, 1.00), 0.50, (0.85, 0.92, 1.00), 5.0, (0.8, 0.9, 1.0)),
}
GROUNDS = {"grass": "#5aa84a", "dirt": "#8a6a46", "sand": "#e3cf93", "snow": "#f2f6fa", "stone": "#9a9aa2", "asphalt": "#4a4c52", "mud": "#5e4630"}


def _c(h, default="#c8a060"):
    return h if isinstance(h, str) and len(h) == 7 and h[0] == "#" else default


def _M(name, col, rough=0.6, **kw):
    return mat(f"sp_{name}_{col}", hexc(col), rough, **kw)


def _shade(col, f):
    """Lighten (f>1) or darken (f<1) a #rrggbb color."""
    r, g, b = (int(col[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (max(0, min(255, int(v * f))) for v in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


# ------------------------------------------------------------------ prop builders: local coords around a root empty
# each returns the footprint (w, d, h) so the layout can keep cameras and characters clear of them

def p_table(n, root, col, s, c):
    top, leg = _M("wood", col, 0.5), _M("woodd", _shade(col, 0.7), 0.5)
    box(n + "_top", (4.2 * s, 2.6 * s, 0.35 * s), (0, 0, 3.0 * s), top, 0.05, parent=root, coll=c)
    for i, (x, y) in enumerate(((-1.8, -1.0), (1.8, -1.0), (-1.8, 1.0), (1.8, 1.0))):
        cyl(f"{n}_l{i}", 0.17 * s, 3.0 * s, (x * s, y * s, 1.5 * s), leg, 8, parent=root, coll=c)
    return (4.2 * s, 2.6 * s, 3.4 * s)


def p_chair(n, root, col, s, c):
    m = _M("wood", col, 0.5)
    box(n + "_seat", (1.7 * s, 1.7 * s, 0.25 * s), (0, 0, 1.7 * s), m, 0.04, parent=root, coll=c)
    box(n + "_back", (1.7 * s, 0.25 * s, 2.0 * s), (0, 0.75 * s, 2.8 * s), m, 0.04, parent=root, coll=c)
    for i, (x, y) in enumerate(((-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7))):
        cyl(f"{n}_l{i}", 0.11 * s, 1.7 * s, (x * s, y * s, 0.85 * s), m, 8, parent=root, coll=c)
    return (1.7 * s, 1.7 * s, 4.0 * s)


def p_shelf(n, root, col, s, c):
    m = _M("wood", col, 0.5)
    box(n + "_side0", (0.25 * s, 1.5 * s, 7.0 * s), (-2.4 * s, 0, 3.5 * s), m, 0.03, parent=root, coll=c)
    box(n + "_side1", (0.25 * s, 1.5 * s, 7.0 * s), (2.4 * s, 0, 3.5 * s), m, 0.03, parent=root, coll=c)
    rnd = random.Random(n); cols = ["#d9453a", "#3f7fd9", "#f2c14e", "#5fae4a", "#9b6ad6", "#ffffff"]
    for k in range(4):
        z = (0.2 + k * 2.2) * s
        box(f"{n}_b{k}", (5.0 * s, 1.5 * s, 0.2 * s), (0, 0, z), m, 0.02, parent=root, coll=c)
        for j in range(5):
            h = rnd.uniform(0.9, 1.6) * s
            box(f"{n}_it{k}{j}", (0.7 * s, 0.9 * s, h), (-1.8 * s + j * 0.9 * s, 0, z + 0.1 * s + h / 2), _M("it", cols[(j + k) % 6], 0.5), 0.03, parent=root, coll=c)
    return (5.0 * s, 1.5 * s, 7.0 * s)


def p_bed(n, root, col, s, c):
    box(n + "_base", (5.0 * s, 7.0 * s, 1.3 * s), (0, 0, 0.65 * s), _M("wood", "#8a5a36", 0.5), 0.05, parent=root, coll=c)
    box(n + "_mat", (4.7 * s, 6.7 * s, 0.7 * s), (0, 0, 1.6 * s), _M("sheet", "#f4f4f4", 0.8), 0.15, parent=root, coll=c)
    box(n + "_blanket", (4.8 * s, 4.2 * s, 0.4 * s), (0, -1.2 * s, 2.1 * s), _M("blanket", col, 0.8), 0.15, parent=root, coll=c)
    box(n + "_pillow", (3.0 * s, 1.3 * s, 0.6 * s), (0, 2.6 * s, 2.1 * s), _M("sheet", "#ffffff", 0.8), 0.25, parent=root, coll=c)
    box(n + "_head", (5.0 * s, 0.4 * s, 3.2 * s), (0, 3.6 * s, 1.6 * s), _M("wood", "#8a5a36", 0.5), 0.05, parent=root, coll=c)
    return (5.0 * s, 7.0 * s, 3.2 * s)


def p_sofa(n, root, col, s, c):
    m = _M("fabric", col, 0.85)
    box(n + "_base", (7.0 * s, 2.8 * s, 1.5 * s), (0, 0, 0.75 * s), m, 0.2, parent=root, coll=c)
    box(n + "_back", (7.0 * s, 0.8 * s, 2.6 * s), (0, 1.2 * s, 2.4 * s), m, 0.2, parent=root, coll=c)
    for sx in (-1, 1):
        box(f"{n}_arm{sx}", (0.9 * s, 2.8 * s, 2.2 * s), (sx * 3.3 * s, 0, 1.6 * s), m, 0.2, parent=root, coll=c)
    return (7.0 * s, 2.8 * s, 3.7 * s)


def p_lamp(n, root, col, s, c):
    cyl(n + "_pole", 0.1 * s, 5.5 * s, (0, 0, 2.75 * s), _M("metal", "#555a60", 0.3, metal=0.7), 8, parent=root, coll=c)
    cyl(n + "_base", 0.6 * s, 0.2 * s, (0, 0, 0.1 * s), _M("metal", "#555a60", 0.3, metal=0.7), 16, parent=root, coll=c)
    sphere(n + "_shade", 0.9 * s, (0, 0, 5.8 * s), _M("lampglow", col, 0.4, emit=hexc(col), estr=3.0), (1, 1, 0.8), parent=root, seg=14, coll=c)
    return (1.4 * s, 1.4 * s, 6.7 * s)


def p_crate(n, root, col, s, c):
    m = _M("wood", col, 0.55); t = _M("woodd", _shade(col, 0.65), 0.55)
    box(n + "_b", (2.2 * s, 2.2 * s, 2.2 * s), (0, 0, 1.1 * s), m, 0.05, parent=root, coll=c)
    for z in (0.35, 1.1, 1.85):
        box(f"{n}_s{int(z * 10)}", (2.3 * s, 2.3 * s, 0.14 * s), (0, 0, z * s), t, 0.02, parent=root, coll=c)
    return (2.2 * s, 2.2 * s, 2.2 * s)


def p_barrel(n, root, col, s, c):
    cyl(n + "_b", 0.95 * s, 2.3 * s, (0, 0, 1.15 * s), _M("wood", col, 0.55), 18, 0.1, parent=root, coll=c)
    for z in (0.5, 1.8):
        cyl(f"{n}_band{int(z * 10)}", 1.0 * s, 0.15 * s, (0, 0, z * s), _M("metal", "#444a52", 0.3, metal=0.8), 18, parent=root, coll=c)
    return (1.9 * s, 1.9 * s, 2.3 * s)


def p_tree(n, root, col, s, c):
    cyl(n + "_trunk", 0.55 * s, 4.5 * s, (0, 0, 2.25 * s), _M("bark", "#6e4a2e", 0.8), 10, parent=root, coll=c)
    leaf = _M("leaf", col if col != "#c8a060" else "#3f9a3f", 0.7)
    for i, (x, y, z, r) in enumerate(((0, 0, 6.2, 2.6), (1.2, 0.5, 5.2, 2.0), (-1.2, -0.4, 5.4, 2.1), (0.2, 0.9, 7.6, 1.8))):
        sphere(f"{n}_l{i}", r * s, (x * s, y * s, z * s), leaf, parent=root, seg=14, coll=c)
    return (4.6 * s, 4.6 * s, 9.5 * s)


def p_bush(n, root, col, s, c):
    leaf = _M("leaf", col if col != "#c8a060" else "#4aa84a", 0.7)
    for i, (x, y, r) in enumerate(((0, 0, 1.2), (1.0, 0.3, 0.9), (-0.9, -0.2, 0.95))):
        sphere(f"{n}_s{i}", r * s, (x * s, y * s, r * 0.8 * s), leaf, parent=root, seg=12, coll=c)
    return (3.0 * s, 2.4 * s, 2.0 * s)


def p_fence(n, root, col, s, c):
    m = _M("wood", col, 0.6)
    for i in range(6):
        box(f"{n}_p{i}", (0.35 * s, 0.35 * s, 2.6 * s), ((-5.0 + i * 2.0) * s, 0, 1.3 * s), m, 0.03, parent=root, coll=c)
    for z in (0.9, 2.0):
        box(f"{n}_r{int(z * 10)}", (10.4 * s, 0.22 * s, 0.35 * s), (0, 0, z * s), m, 0.02, parent=root, coll=c)
    return (10.4 * s, 0.5 * s, 2.6 * s)


def p_house(n, root, col, s, c):
    wallc = col if col != "#c8a060" else "#e8d8b8"
    box(n + "_wall", (9.0 * s, 7.0 * s, 6.0 * s), (0, 0, 3.0 * s), _M("wall", wallc, 0.8), 0.05, parent=root, coll=c)
    rf = _M("roof", "#a8452e", 0.7)
    for sx in (-1, 1):
        box(f"{n}_roof{sx}", (5.6 * s, 7.6 * s, 0.5 * s), (sx * 2.3 * s, 0, 6.6 * s), rf, 0.03, rot=(0, sx * 38, 0), parent=root, coll=c)
    box(n + "_door", (1.8 * s, 0.3 * s, 3.8 * s), (0, -3.6 * s, 1.9 * s), _M("wood", "#7a4a2a", 0.5), 0.03, parent=root, coll=c)
    for sx in (-1, 1):
        box(f"{n}_win{sx}", (1.8 * s, 0.3 * s, 1.8 * s), (sx * 2.8 * s, -3.6 * s, 3.6 * s), _M("glass", "#a8d8f0", 0.2, emit=hexc("#a8d8f0"), estr=0.6), 0.03, parent=root, coll=c)
    return (9.0 * s, 7.0 * s, 9.5 * s)


def p_rock(n, root, col, s, c):
    g = col if col != "#c8a060" else "#8a8a92"
    sphere(n + "_a", 1.5 * s, (0, 0, 0.9 * s), _M("rock", g, 0.9), (1.2, 1.0, 0.7), parent=root, seg=10, coll=c)
    sphere(n + "_b", 0.9 * s, (1.4 * s, 0.4 * s, 0.5 * s), _M("rock", _shade(g, 0.85), 0.9), (1, 1, 0.7), parent=root, seg=8, coll=c)
    return (3.6 * s, 3.0 * s, 2.0 * s)


_FONT = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "assets", "fonts", "LilitaOne-Regular.ttf"))
_LABEL = {"text": ""}          # the label of the prop being built (set by build_set before it calls a builder)


def put_text(n, root, body, width, loc, col="#ffffff", c=None, rot=(90, 0, 0)):
    """Lettering that fits `width`. Uses the kit's own rounded font when present."""
    body = str(body).upper().strip()[:18]
    if not body:
        return
    size = max(0.35, min(1.4, width * 0.92 / (0.58 * len(body))))
    try:
        _text(n, body, loc, size=size, m=_M("txt", col, 0.5), rot=rot, extrude=0.06, coll=c, font=_FONT if _os.path.exists(_FONT) else None, parent=root)
    except Exception as e:
        print("text failed:", e)


def p_sign(n, root, col, s, c):
    cyl(n + "_post", 0.18 * s, 5.0 * s, (0, 0, 2.5 * s), _M("wood", "#6e4a2e", 0.7), 8, parent=root, coll=c)
    box(n + "_board", (4.0 * s, 0.3 * s, 2.0 * s), (0, -0.1 * s, 5.0 * s), _M("sign", col, 0.5), 0.05, parent=root, coll=c)
    put_text(n + "_t", root, _LABEL["text"], 3.6 * s, (0, -0.35 * s, 5.0 * s), "#ffffff" if col != "#ffffff" else "#222222", c)
    return (4.0 * s, 0.6 * s, 6.0 * s)


def p_counter(n, root, col, s, c):
    box(n + "_b", (8.0 * s, 2.4 * s, 3.4 * s), (0, 0, 1.7 * s), _M("wood", col, 0.5), 0.06, parent=root, coll=c)
    box(n + "_top", (8.4 * s, 2.8 * s, 0.3 * s), (0, 0, 3.55 * s), _M("woodd", _shade(col, 1.25), 0.4), 0.04, parent=root, coll=c)
    return (8.4 * s, 2.8 * s, 3.7 * s)


def p_rug(n, root, col, s, c):
    box(n + "_r", (6.0 * s, 4.0 * s, 0.1 * s), (0, 0, 0.05 * s), _M("rug", col, 0.95), 0.02, parent=root, coll=c)
    box(n + "_r2", (4.6 * s, 2.6 * s, 0.12 * s), (0, 0, 0.06 * s), _M("rug", _shade(col, 1.3), 0.95), 0.02, parent=root, coll=c)
    return (6.0 * s, 4.0 * s, 0.1)


def p_pillar(n, root, col, s, c):
    cyl(n + "_p", 0.9 * s, 11.0 * s, (0, 0, 5.5 * s), _M("stone", col if col != "#c8a060" else "#d8d4cc", 0.7), 20, 0.05, parent=root, coll=c)
    box(n + "_cap", (2.4 * s, 2.4 * s, 0.5 * s), (0, 0, 11.2 * s), _M("stone", "#c4c0b8", 0.7), 0.04, parent=root, coll=c)
    return (2.0 * s, 2.0 * s, 11.5 * s)


def p_picture(n, root, col, s, c):
    box(n + "_f", (3.4 * s, 0.25 * s, 2.6 * s), (0, 0, 6.5 * s), _M("wood", "#5a3a22", 0.5), 0.03, parent=root, coll=c)
    box(n + "_i", (2.9 * s, 0.3 * s, 2.1 * s), (0, -0.05 * s, 6.5 * s), _M("art", col, 0.8), 0.02, parent=root, coll=c)
    return (3.4 * s, 0.3 * s, 8.0 * s)


def p_door(n, root, col, s, c):
    box(n + "_fr", (3.8 * s, 0.3 * s, 7.6 * s), (0, 0, 3.8 * s), _M("woodd", "#5a3a22", 0.5), 0.03, parent=root, coll=c)
    box(n + "_d", (3.2 * s, 0.35 * s, 7.0 * s), (0, -0.05 * s, 3.5 * s), _M("wood", col, 0.5), 0.03, parent=root, coll=c)
    sphere(n + "_k", 0.18 * s, (1.1 * s, -0.3 * s, 3.5 * s), _M("brass", "#d4a83a", 0.3, metal=0.8), seg=8, parent=root, coll=c)
    return (3.8 * s, 0.4 * s, 7.6 * s)


def p_plant(n, root, col, s, c):
    cyl(n + "_pot", 0.8 * s, 1.4 * s, (0, 0, 0.7 * s), _M("pot", "#b5653c", 0.7), 14, parent=root, coll=c)
    leaf = _M("leaf", col if col != "#c8a060" else "#3f9a3f", 0.6)
    for i, (x, y, z) in enumerate(((0, 0, 2.4), (0.5, 0.2, 2.0), (-0.5, -0.2, 2.1), (0.1, 0.5, 2.8))):
        sphere(f"{n}_l{i}", 0.75 * s, (x * s, y * s, z * s), leaf, (1, 1, 1.3), parent=root, seg=10, coll=c)
    return (1.8 * s, 1.8 * s, 3.8 * s)


def p_bench(n, root, col, s, c):
    m = _M("wood", col, 0.6)
    box(n + "_seat", (5.0 * s, 1.5 * s, 0.3 * s), (0, 0, 1.8 * s), m, 0.03, parent=root, coll=c)
    box(n + "_back", (5.0 * s, 0.3 * s, 1.6 * s), (0, 0.65 * s, 2.8 * s), m, 0.03, parent=root, coll=c)
    for sx in (-1, 1):
        box(f"{n}_leg{sx}", (0.3 * s, 1.4 * s, 1.8 * s), (sx * 2.2 * s, 0, 0.9 * s), m, 0.03, parent=root, coll=c)
    return (5.0 * s, 1.6 * s, 3.6 * s)


def p_chest(n, root, col, s, c):
    wd, gold = _M("wood", col if col != "#c8a060" else "#8a5a2a", 0.5), _M("gold", "#f2c14e", 0.25, metal=0.9)
    box(n + "_b", (3.2 * s, 2.0 * s, 1.6 * s), (0, 0, 0.8 * s), wd, 0.06, parent=root, coll=c)
    cyl(n + "_lid", 1.0 * s, 3.2 * s, (0, 0, 1.6 * s), wd, 16, parent=root, coll=c).rotation_euler = (0, math.radians(90), 0)
    box(n + "_lock", (0.5 * s, 0.25 * s, 0.7 * s), (0, -1.05 * s, 1.5 * s), gold, 0.03, parent=root, coll=c)
    for sx in (-1, 1):
        box(f"{n}_band{sx}", (0.25 * s, 2.1 * s, 1.7 * s), (sx * 1.2 * s, 0, 0.85 * s), gold, 0.02, parent=root, coll=c)
    return (3.2 * s, 2.0 * s, 2.8 * s)


def p_safe(n, root, col, s, c):
    box(n + "_b", (3.6 * s, 3.0 * s, 4.2 * s), (0, 0, 2.1 * s), _M("steel", col if col != "#c8a060" else "#6a7078", 0.3, metal=0.8), 0.08, parent=root, coll=c)
    box(n + "_door", (3.0 * s, 0.25 * s, 3.5 * s), (0, -1.55 * s, 2.1 * s), _M("steel", "#7c838c", 0.3, metal=0.8), 0.05, parent=root, coll=c)
    cyl(n + "_dial", 0.5 * s, 0.25 * s, (0, -1.75 * s, 2.3 * s), _M("brass", "#d4a83a", 0.3, metal=0.8), 20, parent=root, coll=c).rotation_euler = (math.radians(90), 0, 0)
    return (3.6 * s, 3.0 * s, 4.2 * s)


def p_pit(n, root, col, s, c):
    cyl(n + "_hole", 3.0 * s, 0.12 * s, (0, 0, 0.06 * s), _M("pit", "#1c1410", 1.0), 28, parent=root, coll=c)
    rnd = random.Random(n)
    for i in range(10):
        a = i / 10 * 2 * math.pi
        sphere(f"{n}_rim{i}", rnd.uniform(0.5, 0.8) * s, (math.cos(a) * 3.3 * s, math.sin(a) * 3.3 * s, 0.25 * s), _M("dirt", col if col != "#c8a060" else "#7a5a3a", 1.0), (1, 1, 0.6), parent=root, seg=8, coll=c)
    return (7.0 * s, 7.0 * s, 0.5 * s)


def p_mound(n, root, col, s, c):
    sphere(n + "_m", 2.2 * s, (0, 0, 0.3 * s), _M("dirt", col if col != "#c8a060" else "#7a5a3a", 1.0), (1.3, 1.1, 0.55), parent=root, seg=14, coll=c)
    return (5.6 * s, 4.8 * s, 1.6 * s)


def p_pool(n, root, col, s, c):
    box(n + "_edge", (9.0 * s, 6.0 * s, 0.5 * s), (0, 0, 0.1 * s), _M("stone", "#cfcfd6", 0.6), 0.04, parent=root, coll=c)
    box(n + "_water", (8.2 * s, 5.2 * s, 0.4 * s), (0, 0, 0.3 * s), _M("water", col if col != "#c8a060" else "#3fa9d8", 0.1, emit=hexc("#2a8fc0"), estr=0.4), 0.02, parent=root, coll=c)
    return (9.0 * s, 6.0 * s, 0.5 * s)


def p_campfire(n, root, col, s, c):
    for i in range(5):
        a = i / 5 * 2 * math.pi
        cyl(f"{n}_log{i}", 0.2 * s, 2.0 * s, (math.cos(a) * 0.5 * s, math.sin(a) * 0.5 * s, 0.35 * s), _M("bark", "#5a3a22", 0.9), 8, rot=(70, 0, math.degrees(a)), parent=root, coll=c)
    sphere(n + "_fire", 0.7 * s, (0, 0, 1.0 * s), _M("fire", "#ff8a1c", 0.4, emit=hexc("#ff8a1c"), estr=8.0), (0.8, 0.8, 1.5), parent=root, seg=10, coll=c)
    light(n + "_glow", "POINT", (0, 0, 2.0 * s), 400 * s, (1.0, 0.6, 0.3), 0.5, coll=c).parent = root
    return (3.0 * s, 3.0 * s, 2.5 * s)


def p_tent(n, root, col, s, c):
    for sx in (-1, 1):
        box(f"{n}_side{sx}", (3.6 * s, 5.0 * s, 0.2 * s), (sx * 1.5 * s, 0, 1.9 * s), _M("tent", col if col != "#c8a060" else "#e8743a", 0.8), 0.01, rot=(0, sx * 52, 0), parent=root, coll=c)
    return (5.0 * s, 5.0 * s, 3.6 * s)


def p_stage(n, root, col, s, c):
    box(n + "_p", (10.0 * s, 5.0 * s, 1.1 * s), (0, 0, 0.55 * s), _M("wood", col, 0.6), 0.05, parent=root, coll=c)
    return (10.0 * s, 5.0 * s, 1.1 * s)


def p_podium(n, root, col, s, c):
    box(n + "_b", (2.0 * s, 1.5 * s, 3.4 * s), (0, 0, 1.7 * s), _M("wood", col, 0.5), 0.05, parent=root, coll=c)
    box(n + "_t", (2.4 * s, 1.9 * s, 0.25 * s), (0, 0, 3.5 * s), _M("woodd", _shade(col, 1.2), 0.5), 0.04, rot=(-12, 0, 0), parent=root, coll=c)
    return (2.4 * s, 1.9 * s, 3.8 * s)


def p_mailbox(n, root, col, s, c):
    cyl(n + "_post", 0.15 * s, 3.2 * s, (0, 0, 1.6 * s), _M("wood", "#6e4a2e", 0.7), 8, parent=root, coll=c)
    box(n + "_box", (1.4 * s, 2.0 * s, 1.1 * s), (0, 0, 3.4 * s), _M("mail", col if col != "#c8a060" else "#3f7fd9", 0.4), 0.15, parent=root, coll=c)
    return (1.4 * s, 2.0 * s, 4.0 * s)


def p_streetlamp(n, root, col, s, c):
    cyl(n + "_pole", 0.18 * s, 9.0 * s, (0, 0, 4.5 * s), _M("metal", "#3a3e44", 0.4, metal=0.6), 10, parent=root, coll=c)
    box(n + "_arm", (1.8 * s, 0.25 * s, 0.25 * s), (0.9 * s, 0, 9.0 * s), _M("metal", "#3a3e44", 0.4, metal=0.6), 0.02, parent=root, coll=c)
    sphere(n + "_bulb", 0.55 * s, (1.8 * s, 0, 8.8 * s), _M("bulb", "#fff2c0", 0.3, emit=hexc("#fff2c0"), estr=5.0), parent=root, seg=10, coll=c)
    return (2.4 * s, 0.6 * s, 9.4 * s)


def p_gold(n, root, col, s, c):
    gold = _M("gold", "#f2c14e", 0.25, metal=0.9)
    k = 0
    for z in range(3):
        for i in range(3 - z):
            box(f"{n}_g{k}", (1.5 * s, 0.8 * s, 0.5 * s), ((i - (2 - z) / 2) * 1.6 * s, 0, (0.25 + z * 0.5) * s), gold, 0.05, parent=root, coll=c); k += 1
    return (4.8 * s, 0.9 * s, 1.5 * s)


def p_cake(n, root, col, s, c):
    for i, (r, h, z) in enumerate(((1.6, 0.9, 0.45), (1.2, 0.8, 1.3), (0.8, 0.7, 2.05))):
        cyl(f"{n}_t{i}", r * s, h * s, (0, 0, z * s), _M("cake", _shade(col, 1.0 + 0.15 * i), 0.5), 20, 0.05, parent=root, coll=c)
    sphere(n + "_cherry", 0.22 * s, (0, 0, 2.6 * s), _M("cherry", "#d9253a", 0.3), seg=8, parent=root, coll=c)
    return (3.2 * s, 3.2 * s, 2.8 * s)


def p_balloon(n, root, col, s, c):
    sphere(n + "_b", 0.9 * s, (0, 0, 5.0 * s), _M("balloon", col, 0.25), (1, 1, 1.2), parent=root, seg=12, coll=c)
    cyl(n + "_str", 0.03 * s, 4.0 * s, (0, 0, 2.0 * s), _M("string", "#dddddd", 0.8), 4, parent=root, coll=c)
    return (1.8 * s, 1.8 * s, 6.2 * s)


def p_block(n, root, col, s, c):          # fallback: any unknown kind becomes a plain block of the asked color
    box(n + "_b", (2.4 * s, 2.4 * s, 2.4 * s), (0, 0, 1.2 * s), _M("block", col, 0.5), 0.1, parent=root, coll=c)
    return (2.4 * s, 2.4 * s, 2.4 * s)


PROPS = {"table": p_table, "chair": p_chair, "shelf": p_shelf, "bookshelf": p_shelf, "bed": p_bed, "sofa": p_sofa, "couch": p_sofa,
         "lamp": p_lamp, "crate": p_crate, "box": p_crate, "barrel": p_barrel, "tree": p_tree, "bush": p_bush, "fence": p_fence,
         "house": p_house, "shed": p_house, "rock": p_rock, "sign": p_sign, "counter": p_counter, "desk": p_counter, "rug": p_rug,
         "pillar": p_pillar, "column": p_pillar, "picture": p_picture, "painting": p_picture, "door": p_door, "plant": p_plant,
         "bench": p_bench, "chest": p_chest, "safe": p_safe, "pit": p_pit, "hole": p_pit, "mound": p_mound, "pool": p_pool,
         "campfire": p_campfire, "tent": p_tent, "stage": p_stage, "podium": p_podium, "mailbox": p_mailbox,
         "streetlamp": p_streetlamp, "gold": p_gold, "goldbars": p_gold, "cake": p_cake, "balloon": p_balloon}


# ------------------------------------------------------------------ custom props: a list of primitive parts
def build_custom(name, recipe, root, col_default, s, c):
    """recipe = {"parts":[{"shape":"box|cyl|sphere","size":[..],"pos":[x,y,z],"color":"#..","rot":[deg,deg,deg],"metal":false,"glow":false}]}"""
    fw = fd = 0.5; fh = 0.5
    for i, p in enumerate((recipe.get("parts") or [])[:24]):
        col = _c(p.get("color"), col_default)
        sz = [max(0.05, float(v)) for v in (p.get("size") or [1, 1, 1])]
        pos = [float(v) * s for v in (p.get("pos") or [0, 0, sz[-1] / 2])][:3]
        pos += [0.0] * (3 - len(pos))
        rot = tuple(float(v) for v in (p.get("rot") or [0, 0, 0]))[:3]          # degrees, like the kit's primitives
        kw = {}
        if p.get("metal"): kw["metal"] = 0.9
        if p.get("glow"): kw["emit"] = hexc(col); kw["estr"] = 3.0
        m = _M(f"{name}{i}", col, 0.35 if p.get("metal") else 0.6, **kw)
        shape = p.get("shape", "box")
        if shape == "cyl":
            r, h = sz[0] * s, (sz[1] if len(sz) > 1 else sz[0] * 2) * s
            cyl(f"{name}_p{i}", r, h, tuple(pos), m, 20, 0.02, rot=rot, parent=root, coll=c); w = d = 2 * r; hh = h
        elif shape == "sphere":
            r = sz[0] * s; sc = (1, 1, (sz[2] / sz[0]) if len(sz) > 2 else 1)
            sphere(f"{name}_p{i}", r, tuple(pos), m, sc, parent=root, seg=14, rot=rot, coll=c); w = d = 2 * r; hh = 2 * r * sc[2]
        else:
            sx, sy, sz_ = (sz + [sz[-1]] * 3)[:3]
            box(f"{name}_p{i}", (sx * s, sy * s, sz_ * s), tuple(pos), m, 0.04, rot=rot, parent=root, coll=c); w, d, hh = sx * s, sy * s, sz_ * s
        fw, fd, fh = max(fw, abs(pos[0]) * 2 + w), max(fd, abs(pos[1]) * 2 + d), max(fh, pos[2] + hh / 2)
    return (fw, fd, fh)


# ------------------------------------------------------------------ library: objects designed earlier, and imported models
LIB_DIR = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "library", "props"))
DEFAULT_H = {"tree": 9, "car": 3.5, "sofa": 3.7, "table": 3.4, "chair": 4.0, "light": 6.0, "house": 9, "door": 7.6, "rocket": 8, "flower": 2.0, "crate": 2.2,
             "barrel": 2.3, "plant": 3.8, "bench": 3.6, "toilet": 3.0, "bed": 3.2, "boat": 4.0, "bicycle": 3.4, "television": 3.0, "pistol": 1.0, "sword": 4.5,
             "hat": 1.2, "coin": 0.4, "diamond": 1.2, "trash": 2.6, "statue": 7.0, "dog": 2.6, "cat": 1.8, "fountain": 5.0, "tent": 3.6, "cake": 2.8}


def _norm(name):
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def library_recipe(name):
    """A recipe saved in engine/library/props/<Name>.json by an earlier video, or None."""
    try:
        want = _norm(name)
        for f in _os.listdir(LIB_DIR):
            if f.endswith(".json") and _norm(f[:-5]) == want:
                return _json.load(open(_os.path.join(LIB_DIR, f), encoding="utf-8"))
    except Exception:
        pass
    return None


def model_height(kindname, given=None):
    if given:
        return max(0.4, min(float(given), 30.0))
    for t in asset_lib.tokens(kindname):
        if t in DEFAULT_H:
            return float(DEFAULT_H[t])
    return 4.0


# ------------------------------------------------------------------ backdrops (outdoor) and decor (rooms)
PALETTE = ["#e8b4a0", "#a8c8e8", "#f2d98a", "#b8d8b0", "#d8a8c8", "#c8c0b0", "#e89a6a", "#9ab0d8"]


def _facade_mat(name, col, rnd):
    try:
        return tiles(f"sp_fac_{name}", _shade(col, 0.55), _shade(col, 1.15), 1.0, 2.2, 2.6, 0.3)
    except Exception:
        return _M("fac", col, 0.7)


def backdrop(kind, c, rnd, stage_y, sign=None):
    """Scenery behind the stage so an outdoor shot is never an empty field."""
    road_y = stage_y + 13
    asphalt = _M("asphalt", "#3d3f45", 0.9)
    if kind == "city":
        box("bd_road", (300, 12, 0.3), (0, road_y, -0.1), asphalt, 0, coll=c)
        for i in range(-14, 15):
            box(f"bd_dash{i}", (2.6, 0.35, 0.06), (i * 6.0, road_y, 0.08), _M("dash", "#f2e6a0", 0.6), 0, coll=c)
        box("bd_walk_f", (300, 4, 0.5), (0, road_y - 8, 0.0), _M("walk", "#b9b9bd", 0.9), 0, coll=c)
        box("bd_walk_b", (300, 5, 0.5), (0, road_y + 8.5, 0.0), _M("walk", "#b9b9bd", 0.9), 0, coll=c)
        x = -62.0; k = 0
        while x < 62:
            w, h = rnd.uniform(9, 14), rnd.uniform(14, 40)
            col = PALETTE[k % len(PALETTE)]
            bx = x + w / 2
            box(f"bd_b{k}", (w, 11, h), (bx, road_y + 17, h / 2), _facade_mat(k, col, rnd), 0.1, coll=c)
            box(f"bd_b{k}_base", (w + 0.4, 11.4, 4.2), (bx, road_y + 16.8, 2.1), _M("base", _shade(col, 0.85), 0.7), 0.05, coll=c)
            box(f"bd_b{k}_door", (2.2, 0.3, 3.4), (bx, road_y + 11.1, 1.7), _M("door", "#40322a", 0.5), 0.03, coll=c)
            box(f"bd_b{k}_awn", (w * 0.8, 2.2, 0.35), (bx, road_y + 10.2, 4.0), _M("awn", ["#d9453a", "#3f7fd9", "#f2c14e", "#5fae4a"][k % 4], 0.7), 0.04, coll=c)
            x += w + rnd.uniform(0.3, 1.2); k += 1
        if sign:
            sx = 0.0
            box("bd_sign_board", (11, 0.5, 3.0), (sx, road_y + 10.7, 7.4), _M("sign", "#d9453a", 0.5), 0.05, coll=c)
            put_text("bd_sign_t", None, sign, 10, (sx, road_y + 10.3, 7.4), "#ffffff", c)
        for i in range(-3, 4):
            root = empty(f"bd_lamp{i}", (i * 22.0, road_y - 9.5, 0), coll=c); p_streetlamp(f"bd_lamp{i}", root, "#444", 1.0, c)
        from .world import car
        for i, cx in enumerate((-18, 4, 26)):
            car(f"bd_car{i}", (cx, road_y + (2.6 if i % 2 else -2.6), 0), PALETTE[(i * 3) % len(PALETTE)], c, 90 if i % 2 else -90)
    elif kind == "suburb":
        box("bd_road", (300, 9, 0.3), (0, road_y - 2, -0.1), asphalt, 0, coll=c)
        for i in range(-14, 15):
            box(f"bd_dash{i}", (2.6, 0.3, 0.06), (i * 6.0, road_y - 2, 0.08), _M("dash", "#f2e6a0", 0.6), 0, coll=c)
        for k, x in enumerate(range(-60, 70, 20)):
            root = empty(f"bd_h{k}", (x + rnd.uniform(-2, 2), road_y + 12, 0), coll=c, rot=(0, 0, 0))
            p_house(f"bd_h{k}", root, PALETTE[k % len(PALETTE)], 1.15, c)
            t = empty(f"bd_t{k}", (x + 9, road_y + 8, 0), coll=c); p_tree(f"bd_t{k}", t, "#3f9a3f", 1.0, c)
            f = empty(f"bd_f{k}", (x, road_y + 6.5, 0), coll=c); p_fence(f"bd_f{k}", f, "#f4f0e8", 1.0, c)
    elif kind == "park":
        box("bd_path", (300, 5, 0.12), (0, stage_y + 10, 0.04), _M("path", "#cdb892", 0.95), 0, coll=c)
        for k in range(18):
            a = (0.05 + 0.9 * k / 17) * math.pi
            t = empty(f"bd_t{k}", (math.cos(a) * 46, stage_y + 8 + math.sin(a) * 34 + rnd.uniform(-3, 3), 0), coll=c); p_tree(f"bd_t{k}", t, "#3f9a3f", rnd.uniform(1.1, 1.8), c)
        for k, x in enumerate((-16, 14)):
            b = empty(f"bd_bench{k}", (x, stage_y + 7.5, 0), coll=c); p_bench(f"bd_bench{k}", b, "#8a5a36", 1.0, c)
            l = empty(f"bd_lamp{k}", (x + 6, stage_y + 12.5, 0), coll=c); p_streetlamp(f"bd_lamp{k}", l, "#444", 1.0, c)
        pool = empty("bd_pond", (-24, stage_y + 24, 0), coll=c); p_pool("bd_pond", pool, "#3fa9d8", 2.0, c)


def room_decor(c, rnd, W, Dp, H, wallc, has_pictures):
    """Ceiling lights, a wainscot band, pictures and a door so a room is never four blank walls."""
    for i, x in enumerate((-W / 4, W / 4)):
        for j, y in enumerate((-Dp / 5, Dp / 5)):
            box(f"sp_cl{i}{j}", (3.2, 3.2, 0.2), (x, y, H - 0.1), _M("cl", "#fff6d8", 0.3, emit=hexc("#fff6d8"), estr=3.0), 0.03, coll=c)
    wm = _M("wains", _shade(wallc, 0.82), 0.7)
    box("sp_wain_b", (W - 0.7, 0.2, 2.6), (0, Dp / 2 - 0.4, 1.3), wm, 0.02, coll=c)
    for sx in (-1, 1):
        box(f"sp_wain_s{sx}", (0.2, Dp - 0.7, 2.6), (sx * (W / 2 - 0.4), 0, 1.3), wm, 0.02, coll=c)
    if not has_pictures:
        for k, x in enumerate((-W * 0.3, W * 0.3)):
            r = empty(f"sp_pic{k}", (x, Dp / 2 - 0.7, 0), coll=c)
            p_picture(f"sp_pic{k}", r, PALETTE[(k * 3 + 1) % len(PALETTE)], 1.2, c)
    r = empty("sp_door", (W / 2 - 0.9, -Dp * 0.25, 0), coll=c, rot=(0, 0, -90))
    p_door("sp_door", r, "#8a5a36", 1.0, c)


# ------------------------------------------------------------------ layout
def _regions(kind, W, Dp, stage_y=0.0):
    """Where each named region puts props. Returns fn(region, i, count, rnd) -> (x, y, rot_deg).
    Rooms use the room walls; outdoor sets lay everything out around the stage so it is close enough to see."""
    room = kind == "room"
    x0, x1, y0, y1 = -W / 2, W / 2, -Dp / 2, Dp / 2

    def fn(region, i, count, rnd):
        t = (i + 0.5) / max(1, count)
        if room:
            if region == "back_wall":      return (x0 + 3 + t * (W - 6), y1 - 1.7, 0)
            if region == "left_wall":      return (x0 + 1.8, y0 + 5 + t * (Dp - 10), 90)
            if region == "right_wall":     return (x1 - 1.8, y0 + 5 + t * (Dp - 10), -90)
            if region == "front_left":     return (x0 + 4 + rnd.uniform(0, 3), y0 + 3 + rnd.uniform(0, 3), rnd.uniform(-30, 30))
            if region == "front_right":    return (x1 - 4 - rnd.uniform(0, 3), y0 + 3 + rnd.uniform(0, 3), rnd.uniform(-30, 30))
            if region == "midback":        return (x0 + 4 + t * (W - 8), y1 - 5.5, 0)
            if region == "corners":        return ((x0 + 2.2, x1 - 2.2)[i % 2], y1 - 2.2, 45 if i % 2 else -45)
            if region == "ring":           a = (0.08 + 0.84 * t) * math.pi; return (math.cos(a) * W * 0.42, 4 + math.sin(a) * Dp * 0.32, rnd.uniform(0, 360))   # back half only: the camera side stays open
            return (rnd.uniform(x0 + 3, x1 - 3), rnd.uniform(y0 + 4, y1 - 3), rnd.uniform(0, 360))
        cy = stage_y
        if region == "back_wall":      return (-20 + t * 40, cy + 17 + rnd.uniform(-1, 2), 0)
        if region == "left_wall":      return (-17 - rnd.uniform(0, 3), cy + 2 + t * 16, 90)
        if region == "right_wall":     return (17 + rnd.uniform(0, 3), cy + 2 + t * 16, -90)
        if region == "front_left":     return (-9 - rnd.uniform(0, 5), cy - 5 - rnd.uniform(0, 3), rnd.uniform(-30, 30))
        if region == "front_right":    return (9 + rnd.uniform(0, 5), cy - 5 - rnd.uniform(0, 3), rnd.uniform(-30, 30))
        if region == "midback":        return (-14 + t * 28, cy + 10, 0)
        if region == "corners":        return ((-18, 18)[i % 2], cy + 15, 0)
        if region == "ring":           a = (0.08 + 0.84 * t) * math.pi; return (math.cos(a) * 23, cy + 5 + math.sin(a) * 13, rnd.uniform(0, 360))    # an arc behind the stage, never in front of the camera
        return (rnd.uniform(-22, 22), rnd.uniform(cy - 6, cy + 18), rnd.uniform(0, 360))
    return fn


def build_set(spec, coll=None):
    """Build a location from its spec. Always returns a usable set, whatever the spec contains."""
    spec = spec or {}
    c = coll or collection("SP_" + str(spec.get("name", "set"))[:20])
    kind = "outdoor" if spec.get("kind") == "outdoor" else "room"
    sz = [float(v) for v in (spec.get("size") or ([26, 26, 13] if kind == "room" else [70, 70, 40]))] + [13, 13, 13]
    W, Dp, H = max(14, min(sz[0], 60)), max(14, min(sz[1], 60)), max(9, min(sz[2], 22)) if kind == "room" else 40
    if kind == "outdoor":
        W, Dp = max(40, min(sz[0], 120)), max(40, min(sz[1], 120))
    mood = MOODS.get(spec.get("mood"), MOODS["day"])
    rnd = random.Random(str(spec.get("name", "set")))
    wallc, floorc = _c((spec.get("walls") or {}).get("color"), "#e9e4d8"), _c((spec.get("floor") or {}).get("color"), "#b58a5a")
    style = (spec.get("floor") or {}).get("style", "planks" if kind == "room" else "grass")
    avoid = []
    cy = 0.0     # set centre y
    stage_y = -Dp * 0.05 if kind == "room" else -8.0
    if kind == "room":
        floor_m = {"checker": lambda: checker_mat("sp_floor", floorc, _c((spec.get("floor") or {}).get("color2"), "#444444"), 3.0, 0.4),
                   "tiles": lambda: tiles("sp_floor", floorc, "#9aa0a8", 1.0, 2.0, 2.0, 0.35)}.get(style, lambda: planks("sp_floor", floorc, _shade(floorc, 0.92), _shade(floorc, 0.4)))()
        box("sp_floor", (W, Dp, 0.4), (0, 0, -0.2), floor_m, 0, coll=c)
        wm = mat("sp_wall", hexc(wallc), 0.85)
        box("sp_back", (W, 0.5, H), (0, Dp / 2, H / 2), wm, 0, coll=c)
        for sx in (-1, 1):
            box(f"sp_side{sx}", (0.5, Dp, H), (sx * W / 2, 0, H / 2), wm, 0, coll=c)
        box("sp_base", (W - 0.6, 0.3, 0.9), (0, Dp / 2 - 0.4, 0.45), mat("sp_trim", hexc(_shade(wallc, 0.75)), 0.6), 0.02, coll=c)
        if spec.get("ceiling", True):
            box("sp_ceil", (W, Dp, 0.4), (0, 0, H + 0.2), mat("sp_ceil", hexc(_shade(wallc, 1.05)), 0.9), 0, coll=c)
        if spec.get("windows"):
            for i in range(3):
                box(f"sp_win{i}", (3.4, 0.2, 4.4), (-W / 4 + i * W / 4, Dp / 2 - 0.3, H * 0.6), mat("sp_glass", hexc("#bfe3ff"), 0.2, emit=hexc("#bfe3ff"), estr=2.5), 0.03, coll=c)
        _world(mood[0], mood[1])
        if spec.get("sign"):                                   # shop / room name over the back wall
            box("sp_signboard", (min(W * 0.42, 12), 0.5, 3.0), (0, Dp / 2 - 0.45, H - 2.4), _M("sign", _c(spec.get("sign_color"), "#d9453a"), 0.5), 0.05, coll=c)
            put_text("sp_sign_t", None, spec["sign"], min(W * 0.4, 11.4), (0, Dp / 2 - 0.85, H - 2.4), "#ffffff", c)
        k = W * Dp / 576.0
        light("sp_key", "AREA", (0, -Dp * 0.55, H * 0.95), 2800 * k, mood[2], max(6, W / 2), coll=c, target=(0, stage_y + 4, 3))
        light("sp_fill", "AREA", (-W * 0.33, -Dp * 0.2, H * 0.5), 750 * k, mood[4], 6, coll=c, target=(0, stage_y + 4, 3))
        bounds = (-W / 2 + 1.2, W / 2 - 1.2, -Dp / 2 + 0.6, Dp / 2 - 1.5); zmax = H - 0.8
    else:
        g = GROUNDS.get(style, None) or _c(floorc, GROUNDS["grass"])
        box("sp_ground", (400, 400, 0.4), (0, 0, -0.2), mat("sp_ground", hexc(g), 0.95), 0, coll=c)
        night = spec.get("mood") in ("night", "spooky")
        sky(0.6 if night else 1.0, (0.02, 0.04, 0.2) if night else (0.03, 0.14, 0.72), (0.10, 0.14, 0.42) if night else (0.18, 0.42, 0.95))
        sn = sun(2.6 if night else 4.0, coll=c)
        if night:
            sn.data.color = (0.62, 0.72, 1.0)
        for i in range(8):                       # soft hills far away so the horizon is not a flat line
            a = i / 8 * 2 * math.pi
            sphere(f"sp_hill{i}", rnd.uniform(14, 24), (math.cos(a) * 110, math.sin(a) * 110 + 10, 0), mat("sp_hill", hexc(_shade(g, 0.8)), 1.0), (1.8, 1.4, 0.45), seg=12, coll=c)
        bounds = (-W / 2 + 4, W / 2 - 4, stage_y - 22, stage_y + 30); zmax = 36
    if kind == "outdoor":
        bd = spec.get("backdrop")
        if bd not in ("city", "suburb", "park", "none"):
            bd = {"asphalt": "city", "stone": "city", "grass": "park", "snow": "suburb", "dirt": "suburb"}.get(style, "none")
        if bd != "none":
            backdrop(bd, c, rnd, stage_y, spec.get("sign"))
    # ---- stage slots: five spots in a row, facing the camera (-Y)
    sx = 4.0 if W >= 22 else 3.0
    slots = {"center": (0.0, stage_y, 0.0, 0), "left": (-sx, stage_y, 0.0, 0), "right": (sx, stage_y, 0.0, 0),
             "far_left": (-2 * sx, stage_y, 0.0, 0), "far_right": (2 * sx, stage_y, 0.0, 0)}
    zone = (-2 * sx - 3.5, 2 * sx + 3.5, stage_y - 3.5, stage_y + 3.5)
    place = _regions(kind, W, Dp, stage_y)
    customs = spec.get("custom_props") or {}
    n_props = 0
    for entry in (spec.get("props") or [])[:30]:
        kindname = str(entry.get("kind", "block"))
        key = kindname.lower().replace(" ", "").replace("_", "")
        count = max(1, min(int(entry.get("count", 1) or 1), 12)); s = max(0.4, min(float(entry.get("scale", 1.0) or 1.0), 3.0))
        col = _c(entry.get("color"), "#c8a060"); region = entry.get("region", "scatter")
        for i in range(count):
            for attempt in range(12):
                x, y, rot = place(region, i, count, rnd)
                if attempt >= 3 and region != "scatter":
                    region = "scatter"
                if not (zone[0] - 1 < x < zone[1] + 1 and zone[2] - 1 < y < zone[3] + 1):
                    break
            else:
                continue
            n_props += 1; nm = f"sp_{key[:10]}{n_props}"; _LABEL["text"] = entry.get("label", "")
            root = empty(nm, (x, y, 0), coll=c, rot=(0, 0, rot))
            if kindname in customs:
                fw, fd, fh = build_custom(nm, customs[kindname], root, col, s, c)
            elif key == "car":
                from .world import car; car(nm, (x, y, 0), col, c, rot); fw, fd, fh = 8, 4, 3.5
            elif key in PROPS:
                fw, fd, fh = PROPS[key](nm, root, col, s, c)
            else:
                rec = library_recipe(kindname)
                mdl = None if rec else asset_lib.find(kindname)
                if rec:
                    fw, fd, fh = build_custom(nm, rec, root, col, s, c)
                elif mdl:
                    try:
                        fw, fd, fh = asset_lib.import_model(mdl["path"], nm + "_m", (x, y, 0), rot, model_height(kindname, entry.get("height")) * s, coll=c)
                    except Exception as e:
                        print(f"model {mdl['name']} could not be imported ({e}); using a block")
                        fw, fd, fh = p_block(nm, root, col, s, c)
                else:
                    fw, fd, fh = p_block(nm, root, col, s, c)
            q = max(fw, fd) / 2 if abs(abs(rot) % 180 - 90) < 20 else None
            hx, hy = (fw / 2, fd / 2) if q is None else (fd / 2, fw / 2)
            if fh > 2.0 or fw * fd > 6:
                avoid.append((x - hx - 0.4, x + hx + 0.4, y - hy - 0.4, y + hy + 0.4))
    if kind == "room":
        has_pic = any(str(e.get("kind", "")).lower() in ("picture", "painting") for e in (spec.get("props") or []) if isinstance(e, dict))
        room_decor(c, rnd, W, Dp, H, wallc, has_pic)
    return dict(coll=c, bounds=bounds, zmax=zmax, slots=slots, avoid=avoid, kind=kind)
