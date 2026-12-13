"""Ready-made 3D models (CC0 packs you put in engine/models/) and how a story's object name finds one.

Put model files (.glb .gltf .obj .fbx) anywhere under engine/models/ - e.g. the free CC0 packs from Kenney.nl and
Quaternius. The file name is the object name: "Sofa_Long.glb", "tree-fat.glb", "carPolice.fbx". find() matches a
requested object ("couch", "police car") to the best file; import_model() brings it in, scales it to a height,
stands it on the floor and centres it, so it behaves like any other prop in spec_world.

Only use packs whose license allows it (CC0 = no restrictions). Keep each pack's license file next to its models."""
import difflib, math, os, re
import bpy

from .asset_index import ROOT, MODEL_DIR, EXTS, tokens, index, names, find   # re-exported


def _import_file(path):
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def _bbox(objs):
    pts = []
    for o in objs:
        if o.type == "MESH":
            pts += [o.matrix_world @ v.co for v in o.data.vertices] if len(o.data.vertices) < 4000 else [o.matrix_world @ __import__("mathutils").Vector(c) for c in o.bound_box]
    if not pts:
        return None
    xs, ys, zs = zip(*[(p.x, p.y, p.z) for p in pts])
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def import_model(path, name, loc, rot_deg, height, coll=None, color=None):
    """Import, strip cameras/lights, scale to `height`, stand on the floor, centre, place at loc. Returns footprint (w, d, h)."""
    from .core import empty
    objs = _import_file(path)
    for o in list(objs):                                    # imported cameras / lights would fight the kit's own
        if o.type in ("CAMERA", "LIGHT"):
            bpy.data.objects.remove(o, do_unlink=True); objs.remove(o)
    meshes = [o for o in objs if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("model has no mesh")
    bpy.context.view_layer.update()
    bb = _bbox(meshes)
    w, d, h = bb[1] - bb[0], bb[3] - bb[2], bb[5] - bb[4]
    k = height / h if h > 1e-6 else 1.0
    k = max(0.01, min(k, 200.0))
    root = empty(name, loc, coll=coll, rot=(0, 0, math.radians(rot_deg)))
    cx, cy = (bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2
    for o in objs:
        if o.parent is None or o.parent not in objs:        # top-level imported objects hang under our root, shifted so the model stands centred on the floor
            o.parent = root
            o.location = ((o.location.x - cx) * k, (o.location.y - cy) * k, (o.location.z - bb[4]) * k)
            o.scale = (o.scale.x * k, o.scale.y * k, o.scale.z * k)
        if coll is not None and o.name not in coll.objects:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
    if color:
        from .core import mat, hexc
        m = mat(f"asset_{name}", hexc(color), 0.55)
        for o in meshes:
            o.data.materials.clear(); o.data.materials.append(m)
    return (w * k, d * k, h * k)
