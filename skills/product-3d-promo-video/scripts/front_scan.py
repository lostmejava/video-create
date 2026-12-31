import bpy
import math
import os
import sys
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

# Portable bundle: all assets resolve relative to this script, so the folder can be
# copied to a GPU machine and run unchanged. Falls back to the original absolute path.
OUT = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(OUT, "assets", "optical_switch_v9.glb")
if not os.path.exists(MODEL):
    MODEL = r"E:\wzs\cad-test\product_model\out\optical_switch.glb"
UI_TEX = os.path.join(OUT, "ui", "screen_ui_scan.png")
PREVIEW = "--preview" in sys.argv
FRAME = int(sys.argv[sys.argv.index("--frame") + 1]) if "--frame" in sys.argv else 0
USE_GPU = "--gpu" in sys.argv
# --orbit: prepend a full 360° hero turntable before the detail shots (end shot list follows).
ORBIT = "--orbit" in sys.argv

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=MODEL)
imported = list(bpy.context.selected_objects)
mesh_objects = [o for o in imported if o.type == "MESH"]
if not mesh_objects:
    raise RuntimeError("No mesh objects imported")

# Preserve the supplied geometry and object names. The GLB root already converts mm to m.
points = [o.matrix_world @ Vector(c) for o in mesh_objects for c in o.bound_box]
min_v = Vector(tuple(min(p[i] for p in points) for i in range(3)))
max_v = Vector(tuple(max(p[i] for p in points) for i in range(3)))
size = max_v - min_v
center = (min_v + max_v) / 2
print("MODEL_BOUNDS", tuple(min_v), tuple(max_v), "SIZE", tuple(size), flush=True)

ui_image = bpy.data.images.load(UI_TEX) if os.path.exists(UI_TEX) else None
print("UI_TEX", UI_TEX, "loaded" if ui_image else "MISSING", flush=True)

# Material refinement only: no mesh or dimensions are changed.
def linear_hex(value):
    value = value.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels) + (1,)

def micro_finish(mat, bsdf, roughness):
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    noise = nodes.new("ShaderNodeTexNoise")
    noise.name = "Fine powder-coat grain"
    noise.inputs["Scale"].default_value = 420
    noise.inputs["Detail"].default_value = 2
    bump = nodes.new("ShaderNodeBump")
    bump.name = "Microscopic sprayed-metal texture"
    bump.inputs["Strength"].default_value = 0.1
    bump.inputs["Distance"].default_value = 0.00005
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = roughness

import os as _mv
MV_ENV = float(_mv.environ.get("MV_ENV", "0.10"))
MV_LSCALE = float(_mv.environ.get("MV_LSCALE", "0.20"))
MV_FRONT = float(_mv.environ.get("MV_FRONT", "1.0"))
MV_KEEPGLB = _mv.environ.get("MV_KEEPGLB", "0") == "1"
MV_NOBLUR = _mv.environ.get("MV_NOBLUR", "1") == "1"   # motion blur OFF by default now
SEGMENT = _mv.environ.get("SEGMENT", "all")

metal_tokens = ("screw", "metal", "steel", "flange", "barrel", "pin", "shell", "contact")
for obj in mesh_objects:
    obj.pass_index = 100 if obj.name.startswith("SCREEN_UI") else 1
    lower = obj.name.lower()
    if MV_KEEPGLB and not obj.name.startswith("SCREEN_UI"):
        continue
    for slot in obj.material_slots:
        if not slot.material:
            continue
        # Imported materials are shared; copy before per-part tuning to avoid colour bleed.
        mat = slot.material.copy()
        slot.material = mat
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if not bsdf:
            continue
        bsdf.inputs["Coat Weight"].default_value = 0
        if obj.name.startswith("SCREEN_UI"):
            # Real instrument UI on an emissive screen; falls back to pure blue if texture missing.
            if ui_image is not None:
                tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
                # Animated UI via a MOVIE texture (image-sequence load yields 0x0 in headless
                # Blender 4.5, so we encode the frames to ui_anim.mp4 and play it). Fall back
                # to the still if the movie is missing.
                mov = os.path.join(OUT, "ui_seq", "no_such_movie.mp4")
                if os.path.exists(mov):
                    _movimg = bpy.data.images.load(mov, check_existing=False)
                    _movimg.source = "MOVIE"
                    _movimg.filepath = mov
                    tex.image = _movimg
                    tex.image_user.frame_duration = 10000
                    tex.image_user.frame_start = 1
                    tex.image_user.frame_offset = 0
                    tex.image_user.use_auto_refresh = True
                    tex.image_user.use_cyclic = True
                    print("UI_MOVIE enabled", tuple(_movimg.size), flush=True)
                elif False:
                    tex.image = bpy.data.images.load(os.path.join(OUT, "ui_seq", "ui_0001.png"))
                    print("UI_SEQ fallback still", flush=True)
                else:
                    tex.image = ui_image
                    print("UI still", flush=True)
                tex.interpolation = "Cubic"
                tex.extension = "EXTEND"
                uv = mat.node_tree.nodes.new("ShaderNodeUVMap")
                try:
                    uv.uv_map = "GLB_UV"
                except Exception:
                    pass
                mat.node_tree.links.new(uv.outputs["UV"], tex.inputs["Vector"])
                mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
                # black boot screen reads as dark glass: low roughness + clear coat for soft
                # reflections of the studio lights, emission still driven by the boot movie
                bsdf.inputs["Base Color"].default_value = (0.0035, 0.004, 0.0045, 1)
                bsdf.inputs["Metallic"].default_value = 0
                bsdf.inputs["Roughness"].default_value = 0.07
                bsdf.inputs["Specular IOR Level"].default_value = 0.5
                bsdf.inputs["Coat Weight"].default_value = 0.6
                bsdf.inputs["Coat Roughness"].default_value = 0.03
                bsdf.inputs["Emission Strength"].default_value = float(os.environ.get("UI_EMIT", "3.8"))
            else:
                bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
                bsdf.inputs["Metallic"].default_value = 0
                bsdf.inputs["Roughness"].default_value = 1
                bsdf.inputs["Specular IOR Level"].default_value = 0
                bsdf.inputs["Emission Color"].default_value = (0, 0, 1, 1)
                bsdf.inputs["Emission Strength"].default_value = 1
        elif obj.name.startswith(("lbl_", "logo_")):
            # Silk-screen text + NOXCOM logo: pure white, tiny self-illumination for legibility.
            bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.55
            bsdf.inputs["Specular IOR Level"].default_value = 0.2
            bsdf.inputs["Emission Color"].default_value = (1, 1, 1, 1)
            bsdf.inputs["Emission Strength"].default_value = 0.35
            bsdf.inputs["Coat Weight"].default_value = 0.0
        elif obj.name == "rear_power_switch":
            bsdf.inputs["Base Color"].default_value = linear_hex("#c62828")
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.33
            bsdf.inputs["Specular IOR Level"].default_value = 0.42
            bsdf.inputs["Coat Weight"].default_value = 0.15
        elif obj.name in ("rear_lan_led_green", "rear_lan_led_yellow"):
            g = obj.name.endswith("green")
            bsdf.inputs["Base Color"].default_value = (0.02, 0.20, 0.05, 1) if g else (0.22, 0.12, 0.0, 1)
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.45
            bsdf.inputs["Emission Color"].default_value = (0.05, 0.62, 0.12, 1) if g else (0.95, 0.50, 0.05, 1)
            bsdf.inputs["Emission Strength"].default_value = 1.1
        elif obj.name in ("rear_usb_shell", "rear_usb_tongue"):
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.42
            bsdf.inputs["Specular IOR Level"].default_value = 0.35
        elif obj.name.startswith("rear_iec_pin_"):
            bsdf.inputs["Base Color"].default_value = (0.70, 0.73, 0.76, 1)
            bsdf.inputs["Metallic"].default_value = 0.95
            bsdf.inputs["Roughness"].default_value = 0.22
            bsdf.inputs["Emission Color"].default_value = (0.72, 0.75, 0.78, 1)
            bsdf.inputs["Emission Strength"].default_value = 0.10
        elif "contact" in lower:
            bsdf.inputs["Base Color"].default_value = (0.76, 0.54, 0.15, 1)
            bsdf.inputs["Metallic"].default_value = 0.9
            bsdf.inputs["Roughness"].default_value = 0.27
        elif obj.name in ("rear_lan_jack", "rear_trigger_rim"):
            bsdf.inputs["Base Color"].default_value = (0.40, 0.42, 0.45, 1)
            bsdf.inputs["Metallic"].default_value = 0.88
            bsdf.inputs["Roughness"].default_value = 0.30
        elif obj.name in ("rear_usb_port", "rear_lan_pocket", "rear_lan_key_pocket", "rear_iec_socket",
                          "rear_iec_frame", "rear_iec_cavity_wall", "rear_trigger"):
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.55
            bsdf.inputs["Specular IOR Level"].default_value = 0.25
        elif obj.name.startswith(("rear_power_plate", "fuse_drawer", "rear_switch_bezel")):
            bsdf.inputs["Metallic"].default_value = 0.75
            bsdf.inputs["Roughness"].default_value = 0.40
        elif "cap" in lower or "int_button" in lower or "int_collar" in lower:
            # Green anodised dust caps / buttons: dielectric-ish painted aluminium (metallic 0),
            # keep the original GLB green so every cap reads green, satin not plastic.
            green = tuple(bsdf.inputs["Base Color"].default_value[:3])
            if max(green) < 0.02:      # GLB source lost its colour -> fall back to brand green
                green = (0.072, 0.32, 0.08)
            bsdf.inputs["Base Color"].default_value = (green[0], green[1], green[2], 1)
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.42
            bsdf.inputs["Specular IOR Level"].default_value = 0.35
            bsdf.inputs["Coat Weight"].default_value = 0.10
            bsdf.inputs["Coat Roughness"].default_value = 0.30
        elif any(t in lower for t in ("screw", "flange", "barrel", "pin", "contact", "tongue", "tip")):
            # Steel / stainless hardware:真金属 — metallic 1.0 + low roughness = crisp specular,
            # so flanges/screws catch bright highlights and stop looking like dull plastic.
            bsdf.inputs["Base Color"].default_value = linear_hex("#aeb4bc")  # bright steel
            bsdf.inputs["Metallic"].default_value = 1.0
            bsdf.inputs["Roughness"].default_value = 0.18
            bsdf.inputs["Specular IOR Level"].default_value = 0.5
            bsdf.inputs["Coat Weight"].default_value = 0.0
        elif any(t in lower for t in ("enclosure", "top_lid", "front_bezel", "panel", "handle",
                                       "heat_fin", "bumper", "guard", "eave", "lid")):
            # Glossy black coated chassis: deep black dielectric base with restrained specular.
            # It reads as premium gloss, while low specular and low world strength prevent mirror-like
            # reflections of the studio; the fine directional bump only appears in grazing highlights.
            bsdf.inputs["Base Color"].default_value = linear_hex("#050607")
            bsdf.inputs["Metallic"].default_value = 0.0
            bsdf.inputs["Roughness"].default_value = 0.24
            bsdf.inputs["Specular IOR Level"].default_value = 0.16
            bsdf.inputs["Coat Weight"].default_value = 0.08
            bsdf.inputs["Coat Roughness"].default_value = 0.20
            micro_finish(mat, bsdf, 0.24)
            if "Anisotropic IOR Level" in bsdf.inputs:
                bsdf.inputs["Anisotropic IOR Level"].default_value = 0.15
        else:
            # Rear plates / IEC / LAN pockets / small dark parts: dark satin aluminium.
            bsdf.inputs["Base Color"].default_value = linear_hex("#2a2b2d")
            bsdf.inputs["Metallic"].default_value = 0.85
            bsdf.inputs["Roughness"].default_value = 0.45
            bsdf.inputs["Specular IOR Level"].default_value = 0.5
            bsdf.inputs["Coat Weight"].default_value = 0.0

# UV for SCREEN_UI: planar map over its own world bbox so the UI texture fills the screen.
for obj in mesh_objects:
    if not obj.name.startswith("SCREEN_UI"):
        continue
    wc = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    smin = Vector(tuple(min(p[i] for p in wc) for i in range(3)))
    smax = Vector(tuple(max(p[i] for p in wc) for i in range(3)))
    me = obj.data
    uvlay = me.uv_layers.get("GLB_UV") or me.uv_layers.new(name="GLB_UV")
    dx = max(smax.x - smin.x, 1e-6)
    dz = max(smax.z - smin.z, 1e-6)
    for poly in me.polygons:
        for li in poly.loop_indices:
            vco = obj.matrix_world @ me.vertices[me.loops[li].vertex_index].co
            uvlay.data[li].uv = ((vco.x - smin.x) / dx, (vco.z - smin.z) / dz)
    print("SCREEN_UV_DONE", len(me.uv_layers), flush=True)


# ===== original (unchanged) fan grille + screws + USB overlay, same as rear_v9.py =====
# ---- fan grille + 4 screws: the user did NOT change these in the CAD model, so keep the
# original (v7/v8) treatment: staggered round-hole array with torus rims and real Phillips screws ----
import bmesh


def _mat(name, col, metallic, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    return m


orig_steel = _mat("orig brushed nickel", (0.52, 0.54, 0.57), 0.88, 0.26)
orig_wire = _mat("orig gunmetal", (0.10, 0.112, 0.13), 0.70, 0.34)
orig_dark = _mat("orig inner", (0.001,) * 3, 0.0, 0.96)


def _finish(o, m, b=0):
    o.data.materials.append(m)
    if b:
        a = o.modifiers.new("edge", "BEVEL")
        a.width = b * 0.001
        a.segments = 4
        a.harden_normals = True
        o.modifiers.new("normals", "WEIGHTED_NORMAL")
    return o


def _disk(x, y, z, r, h, m, b=0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r * 0.001, depth=h * 0.001,
                                        rotation=(math.pi / 2, 0, 0), location=(x * 0.001, y * 0.001, z * 0.001))
    return _finish(bpy.context.object, m, b)


def _ring(x, y, z, r, t, m):
    bpy.ops.mesh.primitive_torus_add(major_segments=112, minor_segments=16, major_radius=r * 0.001,
                                     minor_radius=t * 0.001, rotation=(math.pi / 2, 0, 0),
                                     location=(x * 0.001, y * 0.001, z * 0.001))
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = True
    return _finish(o, m)


def _box(pos, size, m, b=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(pos[0] * 0.001, pos[1] * 0.001, pos[2] * 0.001))
    o = bpy.context.object
    for a in o.data.vertices:
        for i in range(3):
            a.co[i] *= size[i] * 0.001
    return _finish(o, m, b)


for o in list(bpy.data.objects):
    if o.name.startswith(("rear_fan_grille", "rear_fan_screw_")):
        o.hide_render = True

_disk(-58, 180.15, 105, 21.8, 0.45, orig_dark)
_disk(-58, 180.55, 105, 5, 0.4, orig_wire, 0.16)
for iz in range(-5, 6):
    for ix in range(-5, 6):
        x = -58 + ix * 3.55 + (iz % 2) * 1.775
        z = 105 + iz * 3.55
        if (x + 58) ** 2 + (z - 105) ** 2 <= 20.8 ** 2:
            _disk(x, 181.05, z, 1.38, 0.25, orig_dark)
            _ring(x, 181.3, z, 1.53, 0.20, orig_wire)
for i, (x, z) in enumerate([(-77.5, 124.5), (-38.5, 124.5), (-77.5, 85.5), (-38.5, 85.5)]):
    _disk(x, 180.3, z, 4.3, 0.7, orig_wire, 0.22)
    o = _disk(x, 181.45, z, 3.6, 2, orig_steel, 0.82)
    for angle in (0, 90):
        q = _box((x, 182.25, z), (4.3, 0.16, 0.78), orig_dark, 0.06)
        q.rotation_euler.y = math.radians(angle)
    for angle in (17 + i * 24, 107 + i * 24):
        cut = _box((x, 182.3, z), (4.25, 1.85, 0.94), orig_dark)
        cut.rotation_euler.y = math.radians(angle)
        cut.hide_render = True
        cut.display_type = "WIRE"
        a = o.modifiers.new("recess", "BOOLEAN")
        a.operation = "DIFFERENCE"
        a.object = cut
        _box((x, 181.39, z), (4.2, 0.04, 0.9), orig_dark).rotation_euler.y = math.radians(angle)
    a = o.modifiers.new("lip", "BEVEL")
    a.width = 0.000075
    a.segments = 3

# dark floors inside the cross grooves of the two hex-plate screws (top/bottom) so the
# Phillips cross reads clearly instead of washing out into a flat bright disc
slot_mat = _mat("screw slot shadow", (0.010, 0.010, 0.012), 0.0, 0.75)
for _sz in (72.0, 24.0):
    for _size in ((2.5, 0.06, 1.15), (1.15, 0.06, 2.5)):
        _box((-58.0, 180.72, _sz), _size, slot_mat)


# ---- USB Type-B: user wants the ORIGINAL (v7/v8) look back: silver chamfered metal shell,
# dark cavity, grey plastic tongue, 3 side spring tabs, 4 flat gold contacts, bottom latch ----
def _mesh_obj(name, verts, faces, m, b=0):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o.data.materials.append(m)
    if b:
        a = o.modifiers.new("edge", "BEVEL")
        a.width = b * 0.001
        a.segments = 4
        a.harden_normals = True
        o.modifiers.new("normals", "WEIGHTED_NORMAL")
    return o


def _ring_profile(name, cx, yf, cz, outer, inner, depth, m, b):
    n = len(outer)
    verts = []
    for px, pz in outer:
        verts.append(((cx + px) * 0.001, yf * 0.001, (cz + pz) * 0.001))
    for px, pz in outer:
        verts.append(((cx + px) * 0.001, (yf - depth) * 0.001, (cz + pz) * 0.001))
    for px, pz in inner:
        verts.append(((cx + px) * 0.001, yf * 0.001, (cz + pz) * 0.001))
    for px, pz in inner:
        verts.append(((cx + px) * 0.001, (yf - depth) * 0.001, (cz + pz) * 0.001))
    faces = []
    OF, OB, IF, IB = 0, n, 2 * n, 3 * n
    for i in range(n):
        j = (i + 1) % n
        faces.append((OF + i, OF + j, IF + j, IF + i))
        faces.append((OB + j, OB + i, IB + i, IB + j))
        faces.append((OF + j, OF + i, OB + i, OB + j))
        faces.append((IF + i, IF + j, IB + j, IB + i))
    return _mesh_obj(name, verts, faces, m, b)


for o in list(bpy.data.objects):
    if o.name.startswith(("rear_usb_shell", "rear_usb_port", "rear_usb_tongue", "rear_usb_contact_")):
        o.hide_render = True

usb_plastic = _mat("orig socket plastic", (0.035, 0.038, 0.042), 0.25, 0.50)
usb_gold = _mat("orig gold contacts", (0.88, 0.62, 0.17), 0.95, 0.22)
# small dressing panel fill flush with the rear panel so the new-model cutout (larger than
# the original shell) does not show as a dark rectangle around the USB connector
usb_back = _mat("usb surround dressing", (0.0, 0.0, 0.0), 0.0, 0.24)
_b = usb_back.node_tree.nodes.get("Principled BSDF")
_b.inputs["Base Color"].default_value = (0.00152, 0.00182, 0.00213, 1)
_b.inputs["Metallic"].default_value = 0.0
_b.inputs["Roughness"].default_value = 0.24
_b.inputs["Specular IOR Level"].default_value = 0.16
_b.inputs["Coat Weight"].default_value = 0.08
_b.inputs["Coat Roughness"].default_value = 0.20
micro_finish(usb_back, _b, 0.24)
_box((62.5, 177.18, 39), (13.6, 0.60, 12.2), usb_back)
UO = [(-4.9, -4.6), (4.9, -4.6), (5.7, -3.8), (5.7, 2.3), (3.5, 4.6), (-3.5, 4.6), (-5.7, 2.3), (-5.7, -3.8)]
UI = [(-3.8, -3.45), (3.8, -3.45), (4.5, -2.75), (4.5, 1.75), (2.85, 3.45), (-2.85, 3.45), (-4.5, 1.75), (-4.5, -2.75)]
_ring_profile("USB-B shell (orig)", 62.5, 181.2, 39, UO, UI, 3.8, orig_steel, 0.4)
_box((62.5, 177.5, 39), (8.6, 0.6, 6.6), orig_dark, 0.3)
_box((62.5, 179.0, 39), (5.4, 3.6, 3.4), usb_plastic, 0.55)
for sx in (58.55, 66.45):
    for sz in (37.1, 39.0, 40.9):
        _box((sx, 179.5, sz), (0.40, 2.7, 0.95), orig_steel, 0.14)
for x in (60.6, 64.4):
    _box((x, 180.0, 41.95), (1.55, 1.9, 0.46), usb_gold, 0.12)
    _box((x, 180.0, 36.05), (1.55, 1.9, 0.46), usb_gold, 0.12)
_box((62.5, 178.4, 34.1), (2.4, 1.8, 1.1), orig_steel, 0.16)

scene = bpy.context.scene
scene.render.engine = "CYCLES"
# Prefer OptiX GPU (NVIDIA RTX) when available / requested; fall back to CPU.
_gpu = False
if USE_GPU:
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = (dev.type == "OPTIX")
            if dev.type == "OPTIX":
                _gpu = True
    except Exception as ex:
        print("GPU_SETUP_FAIL", ex, flush=True)
scene.cycles.device = "GPU" if _gpu else "CPU"
print("RENDER_DEVICE", scene.cycles.device, flush=True)
scene.cycles.samples = 144 if _gpu else 96
bpy.context.scene.render.use_motion_blur = (not MV_NOBLUR)
bpy.context.scene.render.motion_blur_shutter = 0.15
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.04 if PREVIEW else 0.02
scene.cycles.max_bounces = 7
scene.cycles.diffuse_bounces = 3
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 2
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 50 if PREVIEW else 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 288
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.film_transparent = False
scene.render.use_file_extension = True
scene.render.threads_mode = "FIXED"
scene.render.threads = min(16, os.cpu_count() or 8)
if hasattr(scene, "eevee"):
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 24 if PREVIEW else 32
    if hasattr(scene.eevee, "use_fast_gi"):
        scene.eevee.use_fast_gi = True
    scene.eevee.use_gtao = True
    scene.eevee.gtao_distance = 0.08
    scene.eevee.gtao_quality = 1.0
    scene.eevee.use_raytracing = True
    scene.eevee.ray_tracing_options.resolution_scale = "2"
    scene.eevee.ray_tracing_options.screen_trace_quality = 0.75
    scene.eevee.ray_tracing_options.trace_max_roughness = 0.75
    scene.eevee.ray_tracing_options.use_denoise = True
LOOK = "standard"
if "--look" in sys.argv:
    LOOK = sys.argv[sys.argv.index("--look") + 1]
if LOOK == "agx":
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.3
else:
    # Standard transform keeps metal highlights and fine print crisp (no filmic haze).
    # Exposure pulled down so the matte charcoal body reads dark instead of blowing out silver.
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.30
    scene.view_settings.gamma = 1.0
scene.render.filter_size = 0.8

world = bpy.data.worlds.new("Studio HDRI reflections")
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
env = wn.new("ShaderNodeTexEnvironment")
# Prefer 4K HDRI for sharp reflections on polished metal; fall back to 1K.
_hdr = None
for _cand in ("studio_small_09_4k.hdr", "assets/studio_small_09_4k.hdr",
              "studio_small_09_1k.hdr", "assets/studio_small_09_1k.hdr"):
    _p = os.path.join(OUT, _cand)
    if os.path.exists(_p):
        _hdr = _p
        break
if _hdr is None:
    _hdr = os.path.join(OUT, "assets", "studio_small_09_1k.hdr")
print("HDRI", _hdr, flush=True)
env.image = bpy.data.images.load(_hdr)
env.location = (-600, 160)
reflected = wn.new("ShaderNodeBackground")
reflected.inputs["Strength"].default_value = MV_ENV
reflected.location = (-350, 160)
wl.new(env.outputs["Color"], reflected.inputs["Color"])
camera_bg = wn.new("ShaderNodeBackground")
camera_bg.inputs["Color"].default_value = (0.019, 0.019, 0.021, 1)
camera_bg.inputs["Strength"].default_value = 1.0
camera_bg.location = (-350, -60)
light_path = wn.new("ShaderNodeLightPath")
light_path.location = (-600, -160)
mix_world = wn.new("ShaderNodeMixShader")
mix_world.location = (-80, 100)
wl.new(light_path.outputs["Is Camera Ray"], mix_world.inputs[0])
wl.new(reflected.outputs[0], mix_world.inputs[1])
wl.new(camera_bg.outputs[0], mix_world.inputs[2])
world_out = wn.new("ShaderNodeOutputWorld")
world_out.location = (150, 100)
wl.new(mix_world.outputs[0], world_out.inputs["Surface"])
scene.world = world

floor_mat = bpy.data.materials.new("Charcoal studio floor")
floor_mat.use_nodes = True
floor_bsdf = floor_mat.node_tree.nodes.get("Principled BSDF")
floor_bsdf.inputs["Base Color"].default_value = (0.006, 0.007, 0.009, 1)
floor_bsdf.inputs["Metallic"].default_value = 0.0
floor_bsdf.inputs["Roughness"].default_value = 0.7
floor_bsdf.inputs["Specular IOR Level"].default_value = 0.1
bpy.ops.mesh.primitive_plane_add(size=200, location=(center.x, center.y, min_v.z - 0.003))
floor = bpy.context.object
floor.name = "Studio floor"
floor.data.materials.append(floor_mat)

def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()

def area(name, location, target, energy, color, size_x, size_y, scale=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy * (MV_LSCALE if scale is None else scale)
    data.color = color
    data.shape = "RECTANGLE"
    data.size = size_x
    data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    aim(obj, target)
    return obj

area("Key softbox", (center.x - 0.48, min_v.y - 0.48, max_v.z + 0.62), center, 8, (1.0, 0.99, 0.97), 0.82, 0.6, scale=MV_FRONT)
area("Front fill", (center.x + 0.5, min_v.y - 0.26, max_v.z + 0.24), center, 7, (1.0, 1.0, 1.0), 0.64, 0.48, scale=MV_FRONT)
area("Rear rim", (center.x + 0.12, max_v.y + 0.40, max_v.z + 0.60), center, 24, (1.0, 1.0, 1.0), 0.30, 0.9)
area("Rear back-fill", (center.x, max_v.y + 0.55, center.z + 0.10), center, 48, (1.0, 1.0, 1.0), 0.60, 0.45)
area("Left strip", (center.x - 0.52, center.y + 0.15, max_v.z + 0.24), center, 34, (1.0, 1.0, 1.0), 0.16, 0.65)
area("Right strip", (center.x + 0.55, center.y + 0.12, max_v.z + 0.28), center, 34, (1.0, 1.0, 1.0), 0.14, 0.65)
area("Top strip", (center.x - 0.1, center.y, max_v.z + 0.85), center, 22, (1.0, 1.0, 1.0), 0.85, 0.18)

# Rebuild rear connectors/ports (v7 geometry: IEC C14, RJ45 with gold fingers, USB Type-B, fan holes).
sys.path.insert(0, OUT)
# rear geometry now comes straight from the updated CAD model (optical_switch_v9.glb)

camera_data = bpy.data.cameras.new("Product close-up camera")
camera = bpy.data.objects.new("Product close-up camera", camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
camera_data.sensor_width = 36
camera_data.clip_start = 0.005
camera_data.clip_end = 100
camera_data.dof.use_dof = False

def V(x, y, z):
    return Vector((x, y, z))

# ---- ONE continuous camera move (single take, NO cuts) --------------------
# The whole product tour is a single bezier path: establishing hero -> push in to
# the screen -> ease UP to the logo serigraphy -> glide LEFT & descend over the OUT
# ports -> pull back and settle into the 360° turntable. No hard cuts anywhere.
# Planned as independent editorial beats: detail first, then reveal, then orbit.
# The cuts are intentional between beats; every beat itself has a smooth camera move.
# Rear-panel editorial beats are inserted before the turntable.
# The orbit starts from the same rear-facing camera pose as the pull-back endpoint.
ORBIT_START = 433
ORBIT_TOTAL = 168          # 7 s @ 24 fps, slow rear-to-front half orbit
ORBIT_R = 1.08
ORBIT_LENS = 52
ORBIT_A0 = 180.0           # rear-facing handoff: camera is behind the product (+Y)
ORBIT_SWEEP = 180.0       # finish at 360° = front-facing screen panel

def orbit_pos(ang_deg):
    a = math.radians(ang_deg)
    return V(center.x + ORBIT_R * math.sin(a),
             center.y - ORBIT_R * math.cos(a),
             max_v.z + 0.14)

# Pull-back lands exactly on the orbit ring at ORBIT_A0, so the hand-off is seamless
# (same framing, only the distance grows) -> no whip/rotation at the join.
pull_end = orbit_pos(ORBIT_A0)

# Each beat has a smooth move; boundaries are cut points, but rear pull-back -> orbit
# is one shared continuous camera path with no hold or duplicate frame.
CAM_KEYS = [
    # shot 3 (6.0 s @ 24 fps = 144 f): ONLY the right OUT1-8 top->bottom scan.
    # camera close to the right port block so the frame is filled by the product front
    # (no studio background), slow downward pan from the upper rows to the lower rows;
    # the old left-glide screen reveal is removed.
    (1,   V(-0.0520, -0.7200, 0.1850), V(-0.0560, -0.1810, 0.1220), 82),
    (144, V(-0.0560, -0.7250, 0.1000), V(-0.0600, -0.1810, 0.0360), 82),
]
for fr, loc, tgt, lens in CAM_KEYS:
    scene.frame_set(fr)
    camera.location = loc
    aim(camera, tgt)
    camera_data.lens = lens
    camera.keyframe_insert(data_path="location", frame=fr)
    camera.keyframe_insert(data_path="rotation_euler", frame=fr)
    camera_data.keyframe_insert(data_path="lens", frame=fr)

# Silky interpolation across the whole continuous move.
for obj in (camera, camera_data):
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"

# ---- Hero turntable: full 360° orbit, constant angular speed ----
if ORBIT:
    orbit_end = ORBIT_START + ORBIT_TOTAL
    n_keys = ORBIT_TOTAL + 1   # keyframe EVERY frame -> silky smooth
    for i in range(n_keys):
        fr = ORBIT_START + i
        scene.frame_set(fr)
        camera.location = orbit_pos(ORBIT_A0 + ORBIT_SWEEP * i / (n_keys - 1))
        aim(camera, V(center.x, center.y, center.z))
        camera_data.lens = ORBIT_LENS
        camera.keyframe_insert(data_path="location", frame=fr)
        camera.keyframe_insert(data_path="rotation_euler", frame=fr)
        camera_data.keyframe_insert(data_path="lens", frame=fr)
    # Constant speed: linear interpolation on all orbit keys.
    for obj in (camera, camera_data):
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    if kp.co.x >= ORBIT_START - 0.5:
                        kp.interpolation = "LINEAR"
    scene.frame_end = orbit_end
    print("SEGMENTED+ORBIT end_frame", orbit_end, flush=True)

# Optional short-clip render range, e.g. SEGMENT=1-60 or SEGMENT=62-110.
if SEGMENT != "all":
    try:
        _seg0, _seg1 = (int(x) for x in SEGMENT.split("-", 1))
        scene.frame_start, scene.frame_end = _seg0, _seg1
        print("SEGMENT_RANGE", _seg0, _seg1, flush=True)
    except Exception as _e:
        raise ValueError("SEGMENT must be all or START-END") from _e

# ---- Framing self-check: projected coverage of each shot's subject ----
def coverage(names, frame):
    objs = [bpy.data.objects.get(n) for n in names if bpy.data.objects.get(n)]
    if not objs:
        return None
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    xs, ys = [], []
    for o in objs:
        for c in o.bound_box:
            p = world_to_camera_view(scene, camera, o.matrix_world @ Vector(c))
            xs.append(p.x); ys.append(p.y)
    cw = (max(xs) - min(xs)); ch = (max(ys) - min(ys))
    inside = (min(xs) >= -0.02 and max(xs) <= 1.02 and min(ys) >= -0.02 and max(ys) <= 1.02)
    return round(cw * 100, 1), round(ch * 100, 1), inside

if os.environ.get("FRAMING_CHECK"):
    probes = [
        ("establishing", ["enclosure_body"], 30),
        ("screen", ["SCREEN_UI"], 108),
        ("logo", ["logo_noxcom/part74", "logo_noxcom/part82", "logo_noxcom/part84"], 165),
        ("front ports", ["out5_flange", "out5_barrel"], 136),
        ("rear IEC", ["rear_iec_frame", "rear_power_switch"], 330),
        ("rear grille", ["rear_fan_grille"], 370),
    ]
    if ORBIT:
        for fr in (480, 530, 580):
            probes.append(("orbit", ["enclosure_body"], fr))
    for label, names, fr in probes:
        print("FRAMING", label, fr, coverage(names, fr), flush=True)

# Object-index pass preserves an exact matte for SCREEN_UI without chroma-keying green controls.
scene.view_layers[0].use_pass_object_index = True
scene.use_nodes = True
nodes = scene.node_tree.nodes
nodes.clear()
rl = nodes.new("CompositorNodeRLayers")
rl.location = (-300, 100)
comp = nodes.new("CompositorNodeComposite")
comp.location = (200, 100)
scene.node_tree.links.new(rl.outputs["Image"], comp.inputs["Image"])

# ---- per-frame projected coordinates (ports + screen) for the 2D beam overlay ----
import json as _json
_probe = {"frames": {}}
_ports = [(0.026, -0.196, 0.122), (0.026, -0.196, 0.093), (0.026, -0.196, 0.065), (0.026, -0.196, 0.038),
          (0.048, -0.196, 0.122), (0.048, -0.196, 0.093), (0.048, -0.196, 0.065), (0.048, -0.196, 0.038)]
_screen = [(-0.123, -0.181, 0.0655), (-0.015, -0.181, 0.0655), (-0.123, -0.181, 0.1265), (-0.015, -0.181, 0.1265)]
for _f in range(1, 145):
    scene.frame_set(_f)
    bpy.context.view_layer.update()
    _pts = {}
    for _i, _p in enumerate(_ports):
        _c = world_to_camera_view(scene, camera, Vector(_p))
        _pts[str(_i)] = [round(_c.x * 1920, 2), round((1 - _c.y) * 1080, 2), round(_c.z, 4)]
    _sc = []
    for _p in _screen:
        _c = world_to_camera_view(scene, camera, Vector(_p))
        _sc.append([round(_c.x * 1920, 2), round((1 - _c.y) * 1080, 2)])
    _probe["frames"][str(_f)] = {"ports": _pts, "screen": _sc}
with open(os.path.join(OUT, "scan_probe.json"), "w") as _fh:
    _json.dump(_probe, _fh)
print("PROBE_WRITTEN", len(_probe["frames"]), flush=True)

# --- front status LEDs: STANDBY amber, RUN green (lit while running), FAULT red ---
_LED = {"led_standby": ((0.23, 0.105, 0.012), 0.0), "led_run": ((0.008, 1.0, 0.035), 8.0), "led_fault": ((0.23, 0.012, 0.010), 0.0)}
for _on, (_col, _st) in _LED.items():
    _o = bpy.data.objects.get(_on)
    if not _o:
        continue
    for _slot in _o.material_slots:
        _m = _slot.material
        if not _m:
            continue
        _m.use_nodes = True
        _b = _m.node_tree.nodes.get("Principled BSDF")
        if not _b:
            continue
        _base = 0.35 if _st > 0.01 else 1.0
        _b.inputs["Base Color"].default_value = (_col[0] * _base, _col[1] * _base, _col[2] * _base, 1.0)
        _b.inputs["Emission Color"].default_value = (_col[0], _col[1], _col[2], 1.0)
        _b.inputs["Emission Strength"].default_value = _st
        _b.inputs["Roughness"].default_value = 0.22

scene.frame_set(scene.frame_start)
_frame_prefix = "closeup_" if SEGMENT == "all" else "segment_" + SEGMENT.replace("-", "_") + "_"
scene.render.filepath = os.path.join(OUT, "frames_scan", _frame_prefix)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "optical_switch_scan.blend"))

if os.environ.get("MASK") == "1":
    # Fast product-silhouette pass (alpha only) so the 2D beam overlay stays on the product.
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 0
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.transmission_bounces = 0
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    floor.hide_render = True
    os.makedirs(os.path.join(OUT, "frames_scan_mask"), exist_ok=True)
    scene.render.filepath = os.path.join(OUT, "frames_scan_mask", "mask_")
    bpy.ops.render.render(animation=True)
    print("MASK_DONE", flush=True)
    sys.exit(0)

if FRAME:
    scene.frame_set(FRAME)
    scene.render.filepath = os.path.join(OUT, "preview", f"preview_{FRAME:04d}.png")
    bpy.ops.render.render(write_still=True)
elif PREVIEW:
    for f in (30, 86, 136, 210, 250, 290, 330, 370, 410, 432, 500, 580):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(OUT, "preview", f"preview_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
print("RENDER_DONE", flush=True)
# segment range already set above; frame prefix keeps independently rendered clips separate.
