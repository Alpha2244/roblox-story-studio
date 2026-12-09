"""test10: 10-second technical test. Alex (flower shop) -> Elina (classroom) -> Max (street).
9 shots keyed to script word indices (36 words). Locations: W2.flower_shop, W.classroom_day, W.town."""
from shotkit import *
from rbx import story
from rbx.story import *
import math, os, random
from mathutils import Vector

V = Video(__file__)
story.bind(V)
SHOP_POS = (0.0, 6.0, 1.0)          # behind the counter, flowers in the buckets behind him
STREET = (0.0, -30.0, 0.0)          # open road in front of the school (cameras stay x -40..40, y -55..10)


# ------------------------------------------------------------------ cast
def alex(t0, t1, expr="happy"):
    return story._live(chars.Char("Alex", skin="#f2dbc6", shirt="#f09a3c", pants="#3b4a6a", hair="short",
                                  hair_color="#5a3a22", face="hero"), t0, t1, expr)


def elina(t0, t1, expr="happy"):
    return story._live(chars.Char("Elina", skin="#f2dbc6", shirt="#f09ac2", pants="#5a4a7a", hair="bob",
                                  hair_color="#c87a3a", face="girl"), t0, t1, expr)


def max_(t0, t1, expr="happy"):
    return story._live(chars.Char("Max", skin="#d9b48f", shirt="#3f7fd9", pants="#2a2d36", hair="messy",
                                  hair_color="#1d1714", face="kid"), t0, t1, expr)


def bouquet(ch, tag, local=(0.5, -1.1, 3.2), cols=("#e8574a", "#f2c14e", "#f09ac2")):
    """Small wrapped bouquet held in front of the chest (parented to the root like the clipboard prop)."""
    root = empty(f"{ch.name}_{tag}", local, parent=ch.root)
    box(f"{tag}_wrap", (0.9, 0.9, 1.0), (0, 0, 0.4), mat("bq_wrap", hexc("#fff3c9"), 0.7), 0.1, parent=root)
    cyl(f"{tag}_stem", 0.1, 1.4, (0, 0, 1.1), mat("leaf", hexc("#5fae4a"), 0.5), 8, parent=root)
    for i, (dx, dy, dz) in enumerate(((0, 0, 1.9), (0.45, 0.1, 1.6), (-0.45, -0.1, 1.6), (0.1, 0.4, 1.5), (-0.1, -0.4, 1.5))):
        col = cols[i % len(cols)]
        sphere(f"{tag}_f{i}", 0.36, (dx, dy, dz), mat("fl" + col, hexc(col), 0.5), (1, 1, 0.75), parent=root, seg=12)
    return root


def shop(t0, t1):
    world((0.9, 0.85, 0.9), 0.5)
    return W2.flower_shop()


# ================================================================== SHOP: HOOK
@S(1, 0, 5, "HOOK: Alex at his flower shop, crash zoom on his face")
def s01(t0, t1):
    shop(t0, t1)
    A = alex(t0, t1, "happy")
    A.pose(t0, loc=SHOP_POS, rot=0)
    A.act(t0 + 0.1, "wave", 0.9)
    lips(A, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (0, 6.0, 1.0 + FH), 7.0, 4.4, yaw=-8, pitch=4, lens=26, yaw1=4, fstop=4)
    cam.crash(t0 + 0.12, 26, 38, 0.1)
    cam.handheld(1.0)
    sfx(t0 + 0.03, "whoosh", 0.8)


@S(2, 5, 8, "Wide of the shop, Alex holds a bouquet, camera orbits")
def s02(t0, t1):
    shop(t0, t1)
    A = alex(t0, t1, "grin")
    A.pose(t0, loc=SHOP_POS, rot=0)
    A.act(t0, "hold", 0.8)
    bouquet(A, "bq1")
    cam = Cam()
    cam.orbit(t0, t1, (0, 6.0, 5.4), 8.5, -28, 22, pitch=5, lens=24, fstop=4)
    cam.handheld(0.8)
    sfx(t0 + 0.05, "sparkle", 0.6)


# ================================================================== CLASSROOM
@S(3, 8, 11, "Close-up: sister Elina waves from her desk")
def s03(t0, t1):
    R, ks = class_scene(t0, t1, kids=6)
    E = elina(t0, t1, "happy")
    W.sit(E, t0, E_DESK)
    E.act(t0 + 0.15, "wave", 0.9)
    cam = Cam()
    cam.push(t0, t1, up(E_SEAT, 4.4), 6.0, 4.4, yaw=196, pitch=4, lens=26, yaw1=184)
    cam.handheld(0.9)
    sfx(t0, "whoosh", 0.7)


@S(4, 11, 14, "Wide classroom: Elina among the kids, slow push")
def s04(t0, t1):
    R, ks = class_scene(t0, t1, kids=6)
    E = elina(t0, t1, "smile")
    W.sit(E, t0, E_DESK)
    for k in ks:
        k.face(t0, "happy")
    cam = Cam()
    cam.push(t0, t1, up(E_SEAT, 3.5), 8.0, 6.0, yaw=200, pitch=10, lens=22, yaw1=190)   # stays inside the room (14 m was behind the wall)
    cam.handheld(0.8)
    sfx(t0 + 0.1, "chat", 0.5)


# ================================================================== STREET
@S(5, 14, 18, "Brother Max walks toward the camera on the street")
def s05(t0, t1):
    town_scene()
    M = max_(t0, t1, "happy")
    M.walk(t0, t1, (2.0, -18.0, 0), (1.0, -27.0, 0), rate=2.4)
    cam = Cam()
    cam.track(M, t0, t1, offset=(1.5, -7.0, 1.5), look_up=4.0, lens=28)
    cam.handheld(0.8)
    sfx(t0 - 0.02, "whoosh", 0.8)
    sfx(t0 + 0.2, "footsteps", 0.5)


@S(6, 18, 23, "Wide street: Max walks along the road, townies pass")
def s06(t0, t1):
    town_scene()
    M = max_(t0, t1, "happy")
    M.walk(t0, t1, (-12.0, -30.0, 0), (10.0, -30.0, 0), rate=2.4)
    for i in range(2):
        k = townie(60 + i, t0, t1, "happy")
        k.walk(t0, t1, (12.0 - i * 3, -33.5, 0), (-10.0 - i * 3, -33.5, 0), rate=2.2)
    cam = Cam()
    cam.key(t0, (14, -46, 6), (-6, -30, 3), lens=22, focus=16.0, fstop=8)
    cam.key(t1, (6, -48, 6), (6, -30, 3), lens=22, focus=18.0, fstop=8)
    cam.handheld(0.8)


# ================================================================== SHOP: DELIVERY
@S(7, 23, 28, "Alex grabs two bouquets, cheers, crash zoom")
def s07(t0, t1):
    shop(t0, t1)
    A = alex(t0, t1, "grin")
    A.pose(t0, loc=SHOP_POS, rot=0)
    A.act(t0 + 0.1, "cheer", 1.0)
    bouquet(A, "bqA", local=(1.1, -1.1, 1.3))
    bouquet(A, "bqB", local=(-1.1, -1.1, 1.3), cols=("#9b6ad6", "#ffffff", "#ff9a3c"))
    cam = Cam()
    cam.orbit(t0, t1, (0, 6.0, 5.4), 6.5, 18, -14, pitch=4, lens=26, fstop=4)
    cam.crash(t0 + 0.25, 26, 36, 0.1)
    cam.handheld(1.0)
    sfx(t0 + 0.2, "pop", 0.7)


@S(8, 28, 31, "Street: Alex hands the bouquet to Max, Max gasps then beams")
def s08(t0, t1):
    town_scene()
    M = max_(t0, t1, "gasp")
    M.pose(t0, loc=(1.8, -30.0, 0), rot=facing((1.8, -30.0), (-1.5, -30.0)))
    A = alex(t0, t1, "happy")
    ta = t0 + 0.7
    A.walk(t0, ta, (-7.0, -30.0, 0), (-1.8, -30.0, 0), rate=2.6)
    A.act(ta + 0.05, "reach", 0.9)
    bouquet(A, "bqM")
    M.face(ta + 0.1, "joy")
    cam = Cam()
    cam.push(t0, t1, (0, -30.0, 4.2), 10.0, 7.0, yaw=20, pitch=6, lens=26, yaw1=8)
    cam.handheld(0.9)
    sfx(ta, "sparkle", 0.7)


# ================================================================== SHOP: BUTTON
@S(9, 31, None, "Button: Alex close-up, warm smile, confetti, 'Because I love them.'")
def s09(t0, t1):
    shop(t0, t1)
    A = alex(t0, t1, "happy")
    A.pose(t0, loc=SHOP_POS, rot=0)
    A.face(t0 + 0.9, "relief")
    lips(A, t0, w(35))
    confetti("cf", (0, 6, 12), (5, 3, 3), t0 + 0.9, 1.2, n=60)
    cam = Cam()
    cam.push(t0, t1, (0, 6.0, 1.0 + FH), 6.5, 3.6, yaw=-6, pitch=3, lens=30, yaw1=4, fstop=4)
    cam.handheld(0.7)
    sfx(t0 + 0.9, "aww", 0.8)
