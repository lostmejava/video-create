"""v9: render the two rear-panel close-ups straight from the updated CAD model.

New source model (optical_switch.py, build123d) already contains the reworked rear
panel: hex power plate, red switch (static ON), fuse drawer, vertical fuse text,
IEC C14 with 3 pins, punched arc-slot fan grille, LAN shield can + 8 gold fingers +
LEDs, USB Type-B with ivory shell + white tongue + 4 gold contacts, flush Trigger
hole, and rear silk labels. No overlay geometry is built here.
"""
import bpy, math, os, sys
from mathutils import Vector

OUT = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(OUT, "assets", "optical_switch_v9.glb")
MV_ENV = float(os.environ.get("MV_ENV", "0.10"))
MV_LSCALE = float(os.environ.get("MV_LSCALE", "0.10"))
MV_FRONT = float(os.environ.get("MV_FRONT", "1.0"))

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=MODEL)
imported = list(bpy.context.selected_objects)
meshes = [o for o in imported if o.type == "MESH"]
if not meshes:
    raise RuntimeError("No mesh objects imported")
pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
min_v = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
max_v = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
center = (min_v + max_v) / 2
print("MODEL_BOUNDS", tuple(round(x, 4) for x in min_v), tuple(round(x, 4) for x in max_v), flush=True)


def lin(hexstr):
    h = hexstr.lstrip("#")
    ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch) + (1,)


def micro_finish(mat, bsdf, rough):
    nt = mat.node_tree
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 420
    noise.inputs["Detail"].default_value = 2
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.1
    bump.inputs["Distance"].default_value = 0.00005
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = rough


def setbsdf(bsdf, base=None, metallic=None, rough=None, spec=None, coat=None,
            coat_rough=None, emis_col=None, emis_str=None):
    if base is not None:
        bsdf.inputs["Base Color"].default_value = base
    if metallic is not None:
        bsdf.inputs["Metallic"].default_value = metallic
    if rough is not None:
        bsdf.inputs["Roughness"].default_value = rough
    if spec is not None:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    if coat is not None:
        bsdf.inputs["Coat Weight"].default_value = coat
    if coat_rough is not None:
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if emis_col is not None:
        bsdf.inputs["Emission Color"].default_value = emis_col
    if emis_str is not None:
        bsdf.inputs["Emission Strength"].default_value = emis_str


for obj in meshes:
    name = obj.name
    lower = name.lower()
    for slot in obj.material_slots:
        src = slot.material
        if not src:
            continue
        mat = src.copy()
        slot.material = mat
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if not bsdf:
            continue
        setbsdf(bsdf, coat=0.0)
        if name.startswith("SCREEN_UI"):
            continue
        if name.startswith("lbl_") or name.startswith("logo_"):
            setbsdf(bsdf, base=(1, 1, 1, 1), metallic=0, rough=0.55, spec=0.2,
                    coat=0, emis_col=(1, 1, 1, 1), emis_str=0.35)
        elif name == "rear_power_switch":
            setbsdf(bsdf, base=lin("#c62828"), metallic=0.0, rough=0.33, spec=0.42, coat=0.15, coat_rough=0.25)
        elif name == "rear_lan_led_green":
            setbsdf(bsdf, base=(0.02, 0.26, 0.05, 1), metallic=0, rough=0.45, spec=0.15,
                    emis_col=(0.05, 0.62, 0.12, 1), emis_str=1.5)
        elif name == "rear_lan_led_yellow":
            setbsdf(bsdf, base=(0.24, 0.13, 0.0, 1), metallic=0, rough=0.45, spec=0.15,
                    emis_col=(0.95, 0.50, 0.05, 1), emis_str=1.4)
        elif "contact" in lower:
            setbsdf(bsdf, base=(0.76, 0.54, 0.15, 1), metallic=0.9, rough=0.27, spec=0.5, coat=0)
        elif name.startswith("rear_iec_pin_"):
            # silver blades: brighter + a touch glossier so they read clearly in the dark inlet
            setbsdf(bsdf, base=(0.70, 0.73, 0.76, 1), metallic=0.95, rough=0.22, spec=0.5, coat=0)
            bsdf.inputs["Emission Color"].default_value = (0.72, 0.75, 0.78, 1)
            bsdf.inputs["Emission Strength"].default_value = 0.10
        elif name == "rear_lan_jack" or name == "rear_trigger_rim":
            setbsdf(bsdf, base=(0.40, 0.42, 0.45, 1), metallic=0.88, rough=0.30, spec=0.45, coat=0)
        elif name.startswith("power_plate_screw_"):
            # two screws above/below the hex plate: readable cross slot, keep highlights from clipping
            setbsdf(bsdf, base=(0.32, 0.34, 0.36, 1), metallic=0.70, rough=0.42, spec=0.38, coat=0)
        elif "screw" in lower:
            # original (unchanged) screw material from the v7/v8 renders: brushed nickel
            setbsdf(bsdf, base=(0.52, 0.54, 0.57, 1), metallic=0.88, rough=0.26, coat=0)
        elif name in ("rear_usb_shell", "rear_usb_tongue"):
            base = tuple(bsdf.inputs["Base Color"].default_value)
            setbsdf(bsdf, base=base, metallic=0.0, rough=0.42, spec=0.35, coat=0.05, coat_rough=0.3)
        elif name in ("rear_usb_port", "rear_lan_pocket", "rear_lan_key_pocket", "rear_iec_socket",
                      "rear_iec_frame", "rear_iec_cavity_wall", "rear_trigger", "rear_fan_opening"):
            base = tuple(bsdf.inputs["Base Color"].default_value)
            if max(base[:3]) < 0.01:
                base = (0.006, 0.006, 0.007, 1)
            setbsdf(bsdf, base=base, metallic=0.0, rough=0.55, spec=0.25, coat=0)
        elif name.startswith("rear_power_plate") or name.startswith("fuse_drawer") or name == "rear_switch_bezel":
            base = tuple(bsdf.inputs["Base Color"].default_value)
            setbsdf(bsdf, base=base, metallic=0.75, rough=0.40, spec=0.45, coat=0)
        elif any(t in lower for t in ("enclosure", "top_lid", "front_bezel", "panel", "handle",
                                      "heat_fin", "bumper", "guard", "eave", "lid", "rear_frame",
                                      "rear_fan_grille", "rear_fan_opening")):
            setbsdf(bsdf, base=lin("#050607"), metallic=0.0, rough=0.24, spec=0.16,
                    coat=0.08, coat_rough=0.20)
            micro_finish(mat, bsdf, 0.24)
            if "Anisotropic IOR Level" in bsdf.inputs:
                bsdf.inputs["Anisotropic IOR Level"].default_value = 0.15
        else:
            setbsdf(bsdf, base=lin("#2a2b2d"), metallic=0.85, rough=0.45, spec=0.5, coat=0)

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
setbsdf(_b, base=lin("#050607"), metallic=0.0, rough=0.24, spec=0.16, coat=0.08, coat_rough=0.20)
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
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
gpu = False
for d in prefs.devices:
    d.use = d.type == "OPTIX"
    gpu = gpu or d.use
assert gpu, "no OPTIX GPU device"
scene.cycles.device = "GPU"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.max_bounces = 7
scene.cycles.diffuse_bounces = 3
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 2
scene.render.use_motion_blur = False
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = 60
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.film_transparent = False
scene.render.use_persistent_data = True
scene.render.filter_size = 0.8
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -0.30
scene.view_settings.gamma = 1.0

world = bpy.data.worlds.new("Studio HDRI reflections")
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
wn.clear()
env = wn.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.join(OUT, "assets", "studio_small_09_1k.hdr"))
reflected = wn.new("ShaderNodeBackground")
reflected.inputs["Strength"].default_value = MV_ENV
wl.new(env.outputs["Color"], reflected.inputs["Color"])
camera_bg = wn.new("ShaderNodeBackground")
camera_bg.inputs["Color"].default_value = (0.019, 0.019, 0.021, 1)
camera_bg.inputs["Strength"].default_value = 1.0
lp = wn.new("ShaderNodeLightPath")
mix_world = wn.new("ShaderNodeMixShader")
wl.new(lp.outputs["Is Camera Ray"], mix_world.inputs[0])
wl.new(reflected.outputs[0], mix_world.inputs[1])
wl.new(camera_bg.outputs[0], mix_world.inputs[2])
wo = wn.new("ShaderNodeOutputWorld")
wl.new(mix_world.outputs[0], wo.inputs["Surface"])
scene.world = world

floor_mat = bpy.data.materials.new("Charcoal studio floor")
floor_mat.use_nodes = True
fb = floor_mat.node_tree.nodes.get("Principled BSDF")
fb.inputs["Base Color"].default_value = (0.006, 0.007, 0.009, 1)
fb.inputs["Roughness"].default_value = 0.7
fb.inputs["Specular IOR Level"].default_value = 0.1
bpy.ops.mesh.primitive_plane_add(size=200, location=(center.x, center.y, min_v.z - 0.003))
bpy.context.object.data.materials.append(floor_mat)


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def area(name, location, target, energy, color, sx, sy, scale=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy * (MV_LSCALE if scale is None else scale)
    data.color = color
    data.shape = "RECTANGLE"
    data.size = sx
    data.size_y = sy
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

cd = bpy.data.cameras.new("Rear close-up camera")
cam = bpy.data.objects.new("Rear close-up camera", cd)
scene.collection.objects.link(cam)
scene.camera = cam
cd.sensor_width = 36
cd.clip_start = 0.005
cd.clip_end = 100
cd.dof.use_dof = False

# v10: slower, longer rear close-ups, rendered at 30 fps (converted to 60 fps on encode).
#   shot1 power cluster (far -> near, shows bottom-right exterior corner edge) : frames 1-105  (3.5 s)
#   shot2 LAN+USB+Trigger (near -> far, reveals bottom-left exterior corner edge): frames 106-240 (4.5 s)
SHOT1_POS0, SHOT1_POS1 = Vector((-0.170, 0.800, 0.130)), Vector((-0.150, 0.600, 0.120))
SHOT1_TGT0, SHOT1_TGT1 = Vector((-0.070, 0.180, 0.050)), Vector((-0.060, 0.180, 0.060))
SHOT1_LENS = 62
SHOT2_POS0, SHOT2_POS1 = Vector((0.0905, 0.4535, 0.066)), Vector((0.105, 0.860, 0.095))
SHOT2_TGT0, SHOT2_TGT1 = Vector((0.0585, 0.1775, 0.0395)), Vector((0.082, 0.1775, 0.030))
SHOT2_LENS = 80
N1, N2 = 105, 135          # shot1: frames 1-105 (3.5 s @30fps), shot2: frames 106-240 (4.5 s @30fps)
_r = os.environ.get("ONLY_RANGE")
if _r:
    _f0, _f1 = (int(x) for x in _r.split("-"))
else:
    _f0, _f1 = 1, N1 + N2
scene.frame_start = 1
scene.frame_end = N1 + N2
for f in range(1, N1 + N2 + 1):
    if f <= N1:
        u = 0.5 - 0.5 * math.cos(math.pi * (f - 1) / (N1 - 1))
        pos = SHOT1_POS0.lerp(SHOT1_POS1, u)
        tgt = SHOT1_TGT0.lerp(SHOT1_TGT1, u)
        lens = SHOT1_LENS
    else:
        u = 0.5 - 0.5 * math.cos(math.pi * (f - 1 - N1) / (N2 - 1))
        pos = SHOT2_POS0.lerp(SHOT2_POS1, u)
        tgt = SHOT2_TGT0.lerp(SHOT2_TGT1, u)
        lens = SHOT2_LENS
    cam.location = pos
    cam.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
    cd.lens = lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
    cd.keyframe_insert("lens", frame=f)
if cam.animation_data and cam.animation_data.action:
    for fc in cam.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
scene.frame_start, scene.frame_end = _f0, _f1

OUTD = os.path.join(OUT, "v10")
os.makedirs(OUTD, exist_ok=True)
if "--check" in sys.argv:
    scene.render.resolution_percentage = 50
    scene.cycles.samples = 24
    for f in (1, 53, 105, 106, 170, 240):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(OUTD, "test%04d.png" % f)
        bpy.ops.render.render(write_still=True)
else:
    scene.render.filepath = os.path.join(OUTD, "shot_")
    bpy.ops.render.render(animation=True)
print("RENDER_DONE", flush=True)
