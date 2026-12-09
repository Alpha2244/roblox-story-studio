"""Phase 1 gate. Run:  blender -b --factory-startup -P scripts/gpu_check.py
Lists the Cycles devices Blender can see, then renders a tiny cube on the GPU and prints the time."""
import time, sys, os
import bpy
os.environ.setdefault("RBX_ENGINE", "CYCLES")
prefs = bpy.context.preferences.addons["cycles"].preferences
print("=== Blender", bpy.app.version_string)
found = {}
for kind in ("CUDA", "OPTIX", "HIP", "METAL"):
    try:
        prefs.compute_device_type = kind
        try:
            prefs.refresh_devices()
        except Exception:
            prefs.get_devices()
        names = [d.name for d in prefs.devices if d.type == kind]
        if names:
            found[kind] = names
    except Exception:
        pass
print("GPU devices:", found or "NONE")

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.mesh.primitive_cube_add()
bpy.ops.object.light_add(type="SUN", location=(3, -3, 5))
bpy.ops.object.camera_add(location=(4, -4, 3), rotation=(1.1, 0, 0.8)); sc.camera = bpy.context.object
sc.render.engine = "CYCLES"
sc.cycles.samples = 24; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
if found:
    kind = next(iter(found)); prefs.compute_device_type = kind
    for d in prefs.devices: d.use = d.type == kind
    sc.cycles.device = "GPU"
else:
    sc.cycles.device = "CPU"
sc.render.filepath = "/tmp/gpu_check.png"
t = time.time(); bpy.ops.render.render(write_still=True)
print(f"RESULT device={sc.cycles.device} 1080x1920 frame in {time.time()-t:.1f}s -> /tmp/gpu_check.png")
print("PASS" if found else "FAIL: no GPU visible to Blender (Kaggle: turn on GPU T4/P100 in Settings > Accelerator)")
