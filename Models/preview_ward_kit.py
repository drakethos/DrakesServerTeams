"""Preview pictures of the ward kit with the game's textures (read from a local folder; never shipped).

blender -b --factory-startup -P preview_ward_kit.py -- <out.png> <models_dir> <textures_dir> <shot>[;<shot>...] [height px] [samples] [dark]
A shot is figure:tier:state:yaw[:glow hex], e.g. wolf:2:on:30:2f7bff. Tier 0 = the figure alone, figure - = the base alone; state on, off or 0..1.
Textures: <textures_dir>/{oden,stone_mat,blackmarble,metalwall,woodpole2}.png
"""
import bpy, math, os, sys
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out, models, tex, shots = a[0], a[1], a[2], a[3].split(";")
H = int(a[4]) if len(a) > 4 else 700
SAMPLES = int(a[5]) if len(a) > 5 else 40
DARK = "dark" in a[6:]
TOPS = {0: 0.0, 1: 0.20, 2: 0.38, 3: 0.58}
FILES = {"Guardstone_Oden_mat": "oden", "stone_mat": "stone_mat", "blackmarble": "blackmarble", "metalwall": "metalwall", "woodpole2": "woodpole2"}
D = bpy.data
for o in list(D.objects):
    D.objects.remove(o)
mats = {}


def material(name, glow, level):
    key = (name, glow if "Glow" in name else "", round(level, 2) if "Glow" in name else 0)
    if key in mats:
        return mats[key]
    m = D.materials.new("p_" + name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.35 if name == "blackmarble" else 0.9
    if "Glow" in name:
        rgb = [(int(glow[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)]
        b.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
        b.inputs["Emission Color"].default_value = (*rgb, 1)
        b.inputs["Emission Strength"].default_value = 5.0 * level
    else:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = D.images.load(os.path.join(tex, FILES[name] + ".png"), check_existing=True)
        t.interpolation = "Linear"
        m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
    mats[key] = m
    return m


x, step = 0.0, 0.0
big = max(int(s.split(":")[1]) for s in shots)
width = {0: 1.35, 1: 2.5, 2: 3.1, 3: 3.7}[big]
for s in shots:
    fig, tier, state, yaw, *rest = s.split(":")
    glow = rest[0] if rest else "ff5a1e"
    on = {"on": 1.0, "off": 0.0}.get(state)
    on = float(state) if on is None else on
    hold = D.objects.new("hold", None)
    bpy.context.scene.collection.objects.link(hold)
    todo = ([("base_" + tier, 0.0)] if tier != "0" else []) + ([("figure_" + fig, TOPS[int(tier)])] if fig != "-" else [])
    for name, z in todo:
        before = set(D.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(models, name + ".glb"))
        for o in [o for o in D.objects if o not in before]:
            if o.type != "MESH":
                continue
            o.location.z += z
            o.parent = hold
            for slot in o.material_slots:
                slot.material = material(slot.material.name.split(".0")[0], glow, on)
            if o.name.startswith(("plug_", "runeplug_")):
                o.hide_render = on > 0.5
            if o.name.startswith("halo_"):
                o.hide_render = on < 0.5
    hold.rotation_euler[2] = math.radians(float(yaw))
    hold.location.x = x
    if on > 0.5:
        l = D.lights.new("g", "POINT")
        l.energy, l.color = 18 if not DARK else 40, [(int(glow[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)]
        lo = D.objects.new("g", l)
        lo.location = (x, -1.3, 1.5)
        l.shadow_soft_size = 0.4
        bpy.context.scene.collection.objects.link(lo)
    x += width
bpy.ops.mesh.primitive_plane_add(size=60)
gm = D.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.10, 0.12, 0.06, 1)
bpy.context.object.data.materials.append(gm)

sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.max_bounces = SAMPLES, False, 3
tall = {0: 2.0, 1: 2.35, 2: 2.6, 3: 3.0}[big]
total = width * len(shots)
sc.render.resolution_x, sc.render.resolution_y = int(H * total / tall), H
cam = D.cameras.new("c")
cam.type, cam.ortho_scale = "ORTHO", max(total, tall)
co = D.objects.new("c", cam)
mid = Vector(((x - width) / 2, 0, tall / 2 - 0.12))
co.location = mid + Vector((0, -9, 2.6))
co.rotation_euler = (mid - co.location).to_track_quat("-Z", "Y").to_euler()
sc.collection.objects.link(co)
sc.camera = co
sun = D.lights.new("s", "SUN")
sun.energy, sun.angle = (0.25 if DARK else 3.6), 0.05
so = D.objects.new("s", sun)
so.rotation_euler = (0.85, 0.15, -0.65)
sc.collection.objects.link(so)
sc.world = D.worlds.new("w")
sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"].inputs
bg[0].default_value = (0.03, 0.04, 0.07, 1) if DARK else (0.42, 0.50, 0.62, 1)
bg[1].default_value = 0.8
sc.view_settings.view_transform = "Standard"
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
