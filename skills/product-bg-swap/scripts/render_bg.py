"""Blender Cycles (OptiX) background renderer for tracked or virtual cameras.

Run on the render host:
  blender -b --python render_bg.py -- --config config.json --cams /path/virtual_cams.json [--preview]

Output: <work_dir>/bg_v/bg_XXXX.png (or bg_v_prev for preview).
Default: single process, 20 samples + denoising. (3 parallel shards showed no total throughput gain on RTX 5070 Ti.)
"""
import bpy, json, math, os, sys
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def argval(flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config  # pure python + numpy, works inside Blender's python

cfg_path = argval("--config")
if not cfg_path:
    raise SystemExit("render_bg.py requires --config <config.json> after '--'")
cfg = load_config(cfg_path)

ROOT = cfg["work_dir"]
cams_path = argval("--cams", os.path.join(ROOT, "virtual_cams.json"))
with open(cams_path) as f:
    vdata = json.load(f)

W_m = vdata["W_m"]
H_m = vdata["H_m"]
Y_desk = vdata["Y_desk"]
virt = vdata["frames"]
bcfg = cfg.get("backdrop", {})
Z_bg = float(bcfg.get("z_bg", -0.42))
W_bg = float(bcfg.get("width", 3.2))
f_top = float(bcfg.get("top_frac", 0.6875))
samples = int(bcfg.get("samples", 20))
bg_img_path = bcfg["image"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "OPTIX")
    scene.cycles.device = "GPU"
except Exception as e:
    print("OptiX setup failed, falling back to CPU:", e, flush=True)
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 5
scene.cycles.glossy_bounces = 3
scene.render.use_persistent_data = True
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0

world = bpy.data.worlds.new("LabWorld")
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
bg_node.inputs["Color"].default_value = (0.012, 0.025, 0.05, 1.0)
bg_node.inputs["Strength"].default_value = 0.35


def make_quad(name, x0, x1, y0, y1, z, mat):
    mesh = bpy.data.meshes.new(name + "_mesh")
    verts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, uvco in zip(mesh.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[loop.index].uv = uvco
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


# 3D glossy dark slate bench: top surface exactly at Y_desk
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, Y_desk - 0.03, (2.0 + Z_bg) * 0.5))
table = bpy.context.object
table.name = "TechBench"
table.scale = (8.0, 0.06, 2.0 - Z_bg)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
mat_t = bpy.data.materials.new("BenchMat")
mat_t.use_nodes = True
bsdf = mat_t.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.048, 0.075, 0.112, 1.0)
bsdf.inputs["Metallic"].default_value = 0.52
bsdf.inputs["Roughness"].default_value = 0.24
table.data.materials.append(mat_t)

# Backdrop card at Z_bg, positioned so its bench horizon sits at Y_desk
img = bpy.data.images.load(bg_img_path)
aspect = img.size[1] / img.size[0]
H_bg = W_bg * aspect
Y_top = Y_desk + f_top * H_bg
Y_bot = Y_desk - (1.0 - f_top) * H_bg
mat_bg = bpy.data.materials.new("BackdropMat")
mat_bg.use_nodes = True
nt = mat_bg.node_tree
nt.nodes.clear()
out_n = nt.nodes.new("ShaderNodeOutputMaterial")
em_n = nt.nodes.new("ShaderNodeEmission")
tex_n = nt.nodes.new("ShaderNodeTexImage")
tex_n.image = img
tex_n.interpolation = "Linear"
em_n.inputs["Strength"].default_value = 1.0
nt.links.new(tex_n.outputs["Color"], em_n.inputs["Color"])
nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
backdrop = make_quad("LabBackdrop", -W_bg / 2, W_bg / 2, Y_bot, Y_top, Z_bg, mat_bg)
backdrop.visible_shadow = False
backdrop.visible_glossy = True

# Invisible proxy blocks back-wall spill ONLY. Must NOT cast shadow/glossy/diffuse (causes big black trapezoid artifact).
pd = bcfg.get("proxy_depth", 0.27)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, Y_desk + H_m * 0.5, -pd * 0.5))
proxy = bpy.context.object
proxy.name = "ProductProxy"
proxy.scale = (W_m - 0.006, H_m, pd)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
m_p = bpy.data.materials.new("ProxyMat")
m_p.use_nodes = True
m_p.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.015, 0.018, 0.025, 1.0)
proxy.data.materials.append(m_p)
proxy.visible_camera = False
proxy.visible_diffuse = False
proxy.visible_glossy = False
proxy.visible_shadow = False


def add_area(name, loc, target, energy, size, color):
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.shape = "DISK"
    ld.size = size
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo


add_area("KeySoft", (-0.45, 0.95, 0.55), (0.0, 0.0, -0.05), 11.0, 1.0, (0.86, 0.94, 1.0))
add_area("FillRight", (0.85, 0.55, 0.35), (0.0, 0.0, -0.05), 5.0, 0.8, (0.55, 0.82, 1.0))
add_area("RimCyan", (0.0, 0.45, -0.38), (0.0, 0.0, 0.05), 6.0, 0.8, (0.25, 0.85, 1.0))

cam_d = bpy.data.cameras.new("TrackCam")
cam_d.type = "PERSP"
cam_d.sensor_fit = "HORIZONTAL"
cam_d.sensor_width = 36.0
cam_d.shift_x = 0.0
cam_d.shift_y = 0.0
cam_d.clip_start = 0.02
cam_d.clip_end = 50.0
cam = bpy.data.objects.new("TrackCam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam


def set_cam(v):
    cam_d.lens = v["f_px"] * 36.0 / 1920.0
    M = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            M[i][j] = v["R_cam_obj"][i][j]
    M.translation = Vector(v["C_obj"])
    cam.matrix_world = M
    bpy.context.view_layer.update()


set_cam(virt[len(virt) // 4])
corners = [Vector((-W_m / 2, H_m, 0)), Vector((W_m / 2, H_m, 0)), Vector((W_m / 2, 0, 0)), Vector((-W_m / 2, 0, 0))]
ref_v = virt[len(virt) // 4]
max_err = 0.0
for co, exp_px in zip(corners, ref_v["corners_px"]):
    pr = world_to_camera_view(scene, cam, co)
    px = (pr.x * 1920.0, (1.0 - pr.y) * 1080.0)
    max_err = max(max_err, math.hypot(px[0] - exp_px[0], px[1] - exp_px[1]))
print(f"Blender cross-check max err: {max_err:.4f}px", flush=True)
assert max_err < 0.5, f"camera projection mismatch {max_err}"

is_preview = "--preview" in argv
if is_preview:
    n = len(virt)
    fis = sorted(set(int(round(x)) for x in [0.08 * n, 0.25 * n, 0.42 * n, 0.58 * n, 0.75 * n, 0.93 * n]))
else:
    fis = list(range(len(virt)))
if "--shard" in argv:
    si = argv.index("--shard")
    sid, snum = int(argv[si + 1]), int(argv[si + 2])
    fis = [f for f in fis if f % snum == sid]

out_dir = os.path.join(ROOT, "bg_v_prev" if is_preview else "bg_v")
os.makedirs(out_dir, exist_ok=True)
for fi in fis:
    fp = os.path.join(out_dir, f"bg_{fi:04d}.png")
    if os.path.exists(fp):
        continue
    set_cam(virt[fi])
    scene.render.filepath = fp
    bpy.ops.render.render(write_still=True)
print("done rendering", len(fis), "to", out_dir, flush=True)
