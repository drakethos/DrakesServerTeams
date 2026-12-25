"""The Team Ward kit for DrakesServerTeams: figures (odin, wolf, dragon, raven, stag, bear, serpent) and three base tiers, any figure on any base.

Styled after the game's own guard stone (the hooded old man): a bell-shaped body built from overlapping stone bands, with
narrow even channels between them and a rune panel down the front. Every carved line exists three times:
  stone    the body, with the channel really cut into it
  glow_*   the light, lying on the floor of the channel
  plug_*   the stone that fills the channel while the ward is off, a finger's depth below the surface, so the path still shows
Ward on: the mod takes the plugs out from the ground up and the light beneath shows. Ward off: they come back.

Nothing here is the game's art. Material slots are only NAMED after game materials; the mod puts the game's own materials on them.

Part names (the mod reads these):
  figure_<id>, glow_<id>_NN (NN = bottom to top), plug_<id>
  base:  stone_<group>, glow_<group>, plug_<group>; rune_0..11 + runeplug_0..11 (the capture ring, clockwise from 12 o'clock); halo_N (floating crystals)
Groups rise one after another when a base is built or upgraded.

Blender Z up; figures face -Y (Unity +Z) and stand on z = 0; the mod lifts them to the base's top (TOPS below, WardBases.cs in the mod).

Run:  blender -b --factory-startup -P make_ward_kit.py -- <out_dir> [names, comma separated]
"""
import bpy, bmesh, math, os, random, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = args[0] if args else os.path.dirname(os.path.abspath(__file__))
ONLY = args[1].split(",") if len(args) > 1 else ["odin", "wolf", "dragon", "raven", "stag", "bear", "serpent", "base_1", "base_2", "base_3"]
D = bpy.data
TOPS = {1: 0.20, 2: 0.38, 3: 0.58}      # height of each base's top, where the figure stands

# Shallow on purpose: players look down at a ward, and in a deep narrow channel they would see its wall instead of the light.
DEPTH = 0.024       # how deep a channel is cut
FLAT = 0.013        # the same on a flat top, seen at the lowest angle
GLOW_LIFT = 0.004   # the light, above the channel floor
PLUG_SINK = 0.35    # the plug, below the stone's surface, as a share of the depth

# slot name -> (fallback colour, metres-to-uv, uv window u0 v0 u1 v1 with v up)
MATS = {
    "Guardstone_Oden_mat": ((0.42, 0.29, 0.18), 0.244, None),
    "Guardstone_OdenGlow_mat": ((0.10, 0.10, 0.10), 0.1, None),
    "stone_mat": ((0.36, 0.35, 0.32), 0.18, (0.03, 0.03, 0.68, 0.36)),
    "blackmarble": ((0.07, 0.07, 0.08), 0.176, (-8, -8, 8, 8)),
    "metalwall": ((0.35, 0.33, 0.31), 0.5, (-8, -8, 8, 8)),
    "woodpole2": ((0.25, 0.16, 0.08), 0.6, (-8, -8, 8, 8)),
}
ODEN, GLOW, STONE, MARBLE, METAL, WOOD = MATS
# long strips of carved stone in the guard stone's texture, dark at both long edges (pixels of 512, y down): x0, x1, y0, y1
STRIPS = [(18, 61, 66, 184), (123, 171, 110, 230), (344, 385, 196, 336), (415, 453, 196, 336)]


def reset():
    for coll in (D.objects, D.meshes, D.materials, D.images):
        for x in list(coll):
            coll.remove(x)
    for name, (rgb, _, _) in MATS.items():
        m = D.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = 1.0


def tri(x):
    """0..1..0 zigzag, so a strip repeats without a seam."""
    x = x % 2.0
    return x if x <= 1 else 2 - x


def strip_uv(k, across, along):
    x0, x1, y0, y1 = STRIPS[k % len(STRIPS)]
    return ((x0 + (x1 - x0) * min(1, max(0, across))) / 512, 1 - (y0 + (y1 - y0) * tri(along)) / 512)


class Geo:
    """Polygons with a material and, optionally, their own uvs."""

    def __init__(self):
        self.v, self.f, self.m, self.uv, self.keep = [], [], [], [], []

    def face(self, pts, mat=ODEN, uv=None, keep=False):
        """keep = this face already looks the right way (see turn_out)."""
        i = len(self.v)
        self.v += [Vector(p) for p in pts]
        self.f.append(list(range(i, i + len(pts))))
        self.m.append(mat)
        self.uv.append(uv)
        self.keep.append(keep)

    def add(self, other):
        n = len(self.v)
        self.v += other.v
        self.f += [[i + n for i in f] for f in other.f]
        self.m += other.m
        self.uv += other.uv
        self.keep += other.keep
        return self

    def loft(self, rings, mat=ODEN, caps=(True, True), strip=None, seam=0.55):
        """Closed skin over rings of equal length. strip = guard stone texture strip to wrap (its dark edges at the first and last ring)."""
        n, R = len(rings[0]), len(rings)
        run = [0.0]
        for a, b in zip(rings, rings[1:]):
            run.append(run[-1] + max((Vector(q) - Vector(p)).length for p, q in zip(a, b)))
        for r in range(R - 1):
            for c in range(n):
                d = (c + 1) % n
                uv = None
                if strip is not None:
                    t0, t1 = run[r] / max(run[-1], 1e-6), run[r + 1] / max(run[-1], 1e-6)
                    a0, a1 = c * seam * 6 / n, (c + 1) * seam * 6 / n
                    uv = [strip_uv(strip, t0, a0), strip_uv(strip, t0, a1), strip_uv(strip, t1, a1), strip_uv(strip, t1, a0)]
                self.face([rings[r][c], rings[r][d], rings[r + 1][d], rings[r + 1][c]], mat, uv)
        if caps[0]:
            self.face(list(reversed(rings[0])), mat)
        if caps[1]:
            self.face(rings[-1], mat)
        return self

    def tube(self, path, radii, sides=6, mat=ODEN, flat=1.0, up=(0, 0, 1), strip=1, twist=0.0):
        """A tapering tube along a path; flat < 1 squashes it along the side of `up`."""
        path = [Vector(p) for p in path]
        rings = []
        for i, p in enumerate(path):
            t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            u = Vector(up)
            a = t.cross(u)
            a = a.normalized() if a.length > 1e-4 else t.cross(Vector((1, 0, 0))).normalized()
            b = a.cross(t).normalized()
            rings.append([p + (a * math.cos(twist + k * math.tau / sides) + b * flat * math.sin(twist + k * math.tau / sides)) * radii[i] for k in range(sides)])
        return self.loft(rings, mat, strip=strip)

    def box(self, c, size, mat, taper=1.0, rot=0.0):
        cx, cy, cz = c
        sx, sy, sz = (s / 2 for s in size)
        ca, sa = math.cos(rot), math.sin(rot)

        def ring(z, k):
            return [(cx + (x * ca - y * sa) * k, cy + (x * sa + y * ca) * k, z) for x, y in ((-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy))]
        return self.loft([ring(cz - sz, 1), ring(cz + sz, taper)], mat)

    def object(self, name, smooth=38):
        me = D.meshes.new(name)
        used = [m for m in MATS if m in self.m]
        me.from_pydata([tuple(v) for v in self.v], [], self.f)
        for m in used:
            me.materials.append(D.materials[m])
        layer = me.uv_layers.new(name="UVMap")
        for p, m, uv in zip(me.polygons, self.m, self.uv):
            p.material_index = used.index(m)
            p.use_smooth = True
            if uv:
                for li, co in zip(p.loop_indices, uv):
                    layer.data[li].uv = co
            else:
                box_uv(me, p, m, layer)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0004)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.use_auto_smooth = True
        me.auto_smooth_angle = math.radians(smooth)
        o = D.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        return o


def box_uv(me, p, mat, layer):
    """Project a face along its main axis into the material's part of its texture."""
    _, dens, win = MATS[mat]
    ax = max(range(3), key=lambda i: abs(p.normal[i]))
    pts = []
    for li in p.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        a, b = [(co.y, co.z), (co.x, co.z), (co.x, co.y)][ax]
        pts.append((a * dens, b * dens))
    if mat == WOOD:
        pts = [(b, a) for a, b in pts]              # grain along the post
    if mat == ODEN:                                 # a calm bit of carved stone, inside one strip
        win = (130 / 512, 1 - 226 / 512, 165 / 512, 1 - 114 / 512)
    if mat == GLOW:
        pts, win = [(0.5, 0.5)] * len(pts), (0, 0, 1, 1)
    lo = [min(q[i] for q in pts) for i in (0, 1)]
    hi = [max(q[i] for q in pts) for i in (0, 1)]
    c = p.center
    for i in (0, 1):
        size, room = hi[i] - lo[i], win[i + 2] - win[i]
        k = min(1.0, room / size) if size > 1e-9 else 1.0
        slack = room - size * k
        # keep neighbours continuous where the window allows it
        start = win[i] + (tri((lo[i] - win[i]) / slack) * slack if 1e-6 < slack < 4 else (lo[i] - win[i] if slack >= 4 else 0))
        pts = [tuple((start + (q[j] - lo[j]) * k) if j == i else q[j] for j in (0, 1)) for q in pts]
    for li, q in zip(p.loop_indices, pts):
        layer.data[li].uv = q


# ---- channels ---------------------------------------------------------------------------------------------------------------

def ribbon(path, w, closed=False):
    """Left and right edge of a line of constant width lying on a surface. path = [(point, outward normal)]."""
    n = len(path)
    out = []
    for i, (p, nor) in enumerate(path):
        a = path[(i - 1) % n][0] if closed or i > 0 else p
        b = path[(i + 1) % n][0] if closed or i < n - 1 else p
        d0, d1 = p - a, b - p
        d0 = d0.normalized() if d0.length > 1e-6 else d1.normalized()
        d1 = d1.normalized() if d1.length > 1e-6 else d0
        t = (d0 + d1).normalized()
        side = nor.cross(t).normalized()
        k = 1 / max(0.45, nor.cross(d1).normalized().dot(side))      # mitre
        out.append((p - side * w / 2 * k, p + side * w / 2 * k, nor))
    return out


class Carving:
    """Lines cut into a finished stone object; hands back the light and the plugs that go in them."""

    def __init__(self):
        self.cut, self.glow, self.plug = Geo(), Geo(), Geo()

    def line(self, path, w, closed=False, depth=DEPTH, mat=ODEN):
        rib = ribbon([(Vector(p), Vector(n).normalized()) for p, n in path], w, closed)
        seq = list(zip(rib, rib[1:] + ([rib[0]] if closed else [])))
        rings = [[l + n * 0.05, r + n * 0.05, r - n * depth, l - n * depth] for l, r, n in rib]
        for a, b in zip(rings, rings[1:] + ([rings[0]] if closed else [])):
            for i in range(4):
                j = (i + 1) % 4
                self.cut.face([a[i], a[j], b[j], b[i]], mat)
        if not closed:
            self.cut.face(list(reversed(rings[0])), mat)
            self.cut.face(rings[-1], mat)
        grow = 0.003                                                 # tuck the edges into the walls
        for (l0, r0, n0), (l1, r1, n1) in seq:
            s0, s1 = (r0 - l0).normalized() * grow, (r1 - l1).normalized() * grow
            for geo, d, m in ((self.glow, depth - GLOW_LIFT, GLOW), (self.plug, depth * PLUG_SINK, mat)):
                geo.face([l0 - s0 - n0 * d, r0 + s0 - n0 * d, r1 + s1 - n1 * d, l1 - s1 - n1 * d], m)
        return self

    def apply(self, ob):
        """Cut the lines out of ob (exact boolean)."""
        if not self.cut.f:
            return
        c = self.cut.object("cutter")
        bm = bmesh.new()
        bm.from_mesh(c.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(c.data)
        bm.free()
        mod = ob.modifiers.new("cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object, mod.use_self = "DIFFERENCE", "EXACT", c, True
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="cut")
        D.objects.remove(c)


def fix_facing(ob, out_from=None):
    """Glow and plug sheets are single sided: turn every face away from the axis (or upwards)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        c = f.calc_center_median()
        want = out_from(c) if out_from else Vector((c.x, c.y, 0))
        if f.normal.dot(want) < 0:
            f.normal_flip()
    bm.to_mesh(ob.data)
    bm.free()


def turn_out(geo, out_from):
    """Glow and plug sheets are single sided: turn every face the way out_from says, except those marked keep."""
    for i, f in enumerate(geo.f):
        if geo.keep[i]:
            continue
        pts = [geo.v[k] for k in f]
        nor = sum(((a.cross(b)) for a, b in zip(pts, pts[1:] + pts[:1])), Vector())
        if nor.dot(out_from(sum(pts, Vector()) / len(pts))) < 0:
            geo.f[i] = f[::-1]
            if geo.uv[i]:
                geo.uv[i] = geo.uv[i][::-1]


def sheet(geo, name, out_from=None):
    """Object for a glow or plug sheet: faces keep the winding they were given (normals along the channel's own outward side)."""
    me = D.meshes.new(name)
    me.from_pydata([tuple(v) for v in geo.v], [], geo.f)
    used = [m for m in MATS if m in geo.m]
    for m in used:
        me.materials.append(D.materials[m])
    layer = me.uv_layers.new(name="UVMap")
    for p, m, uv in zip(me.polygons, geo.m, geo.uv):
        p.material_index = used.index(m)
        if uv:
            for li, co in zip(p.loop_indices, uv):
                layer.data[li].uv = co
        else:
            box_uv(me, p, m, layer)
    o = D.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


# rune glyphs as strokes in a unit cell: x -0.5..0.5, y 0..1
RUNES = {
    # a wolf's rune: ansuz-like branches on a stave with a fang below
    "wolf": [((0, 0), (0, 1)), ((0, 1), (0.42, 0.80)), ((0, 1), (-0.42, 0.80)), ((0, 0.74), (0.42, 0.54)), ((0, 0.74), (-0.42, 0.54)), ((-0.40, 0.36), (0, 0.14)), ((0.40, 0.36), (0, 0.14))],
    # a dragon's rune: two wings over a diamond
    "dragon": [((0, 0), (0, 0.32)), ((0, 0.72), (0, 1)), ((0, 0.72), (0.27, 0.52)), ((0.27, 0.52), (0, 0.32)), ((0, 0.32), (-0.27, 0.52)), ((-0.27, 0.52), (0, 0.72)), ((0, 0.86), (0.46, 1.0)), ((0, 0.86), (-0.46, 1.0)), ((0, 0.18), (0.36, 0.0)), ((0, 0.18), (-0.36, 0.0))],
    "odin": [((-0.18, 0), (-0.18, 1)), ((-0.18, 1), (0.36, 0.72)), ((-0.18, 0.66), (0.36, 0.38))],
    "raven": [((0, 0), (0, 1)), ((0, 0.62), (0.46, 0.92)), ((0, 0.62), (-0.46, 0.92)), ((0, 0.40), (0.40, 0.62)), ((0, 0.40), (-0.40, 0.62)), ((0, 0.16), (0.24, 0)), ((0, 0.16), (-0.24, 0))],
    "stag": [((0, 0), (0, 0.55)), ((0, 0.55), (0.42, 0.78)), ((0, 0.55), (-0.42, 0.78)), ((0.42, 0.78), (0.42, 1)), ((-0.42, 0.78), (-0.42, 1)), ((0.21, 0.665), (0.14, 1)), ((-0.21, 0.665), (-0.14, 1)), ((-0.3, 0.22), (0.3, 0.22))],
    "bear": [((-0.44, 0.10), (-0.16, 0.90)), ((-0.12, 0), (0.17, 1)), ((0.18, 0.10), (0.44, 0.90))],
    "serpent": [((0.26, 0), (-0.26, 0.20)), ((-0.26, 0.20), (0.26, 0.40)), ((0.26, 0.40), (-0.26, 0.60)), ((-0.26, 0.60), (0, 0.72)), ((0, 0.72), (0.2, 0.86)), ((0.2, 0.86), (0, 1)), ((0, 1), (-0.2, 0.86)), ((-0.2, 0.86), (0, 0.72))],
    "tiwaz": [((0, 0), (0, 1)), ((0, 1), (0.42, 0.66)), ((0, 1), (-0.42, 0.66))],
    "algiz": [((0, 0), (0, 1)), ((0, 0.52), (0.42, 0.95)), ((0, 0.52), (-0.42, 0.95))],
    "othala": [((-0.4, 0), (0.28, 0.66)), ((0.4, 0), (-0.28, 0.66)), ((0.28, 0.66), (0, 1)), ((-0.28, 0.66), (0, 1))],
    "sowilo": [((0.28, 1), (-0.28, 0.66)), ((-0.28, 0.66), (0.28, 0.34)), ((0.28, 0.34), (-0.28, 0))],
}
FUTHARK = [
    [((-.2, 0), (-.2, 1)), ((-.2, .55), (.3, .85)), ((-.2, .25), (.3, .55))], [((-.25, 0), (-.25, 1)), ((-.25, 1), (.25, .7)), ((.25, .7), (.25, 0))],
    [((-.1, 0), (-.1, 1)), ((-.1, .75), (.3, .5)), ((.3, .5), (-.1, .25))], [((0, 0), (0, 1)), ((0, 1), (.35, .7)), ((0, 1), (-.35, .7))],
    [((-.2, 0), (-.2, 1)), ((-.2, 1), (.25, .75)), ((-.2, .7), (.25, .45))], [((-.3, 0), (.3, 1)), ((.3, 0), (-.3, 1))],
    [((-.25, 0), (-.25, 1)), ((.25, 0), (.25, 1)), ((-.25, .65), (.25, .35))], [((0, 0), (0, 1)), ((-.3, .35), (.3, .65))],
    [((.25, 1), (-.25, .66)), ((-.25, .66), (.25, .34)), ((.25, .34), (-.25, 0))], [((0, 0), (0, 1)), ((0, .5), (.38, .95)), ((0, .5), (-.38, .95))],
    [((-.3, .1), (0, .5)), ((0, .5), (.3, .1)), ((.3, .9), (0, .5)), ((-.3, .9), (0, .5))], [((-.2, 0), (-.2, 1)), ((-.2, 1), (.25, .72))],
]


def glyph(carving, strokes, origin, right, up, size, w, mat, depth=DEPTH):
    """Cut a rune into a flat face: origin = bottom middle, size = (width, height)."""
    o, r, u = Vector(origin), Vector(right).normalized(), Vector(up).normalized()
    n = r.cross(u).normalized()
    for (x0, y0), (x1, y1) in strokes:
        a, b = o + r * x0 * size[0] + u * y0 * size[1], o + r * x1 * size[0] + u * y1 * size[1]
        d = (b - a).normalized() * w * 0.3
        carving.line([(a - d, n), (b + d, n)], w, depth=depth, mat=mat)


# ---- figures ----------------------------------------------------------------------------------------------------------------

def lerp_table(table, z):
    for (z0, *a), (z1, *b) in zip(table, table[1:]):
        if z <= z1:
            t = max(0.0, (z - z0) / (z1 - z0))
            return [x + (y - x) * t for x, y in zip(a, b)]
    return list(table[-1][1:])


class Figure:
    def __init__(self, name, body):
        self.name, self.body = name, body           # body: z -> half width, half depth, centre y
        self.stone, self.glow, self.plug = Geo(), Geo(), Geo()

    def at(self, th, z, off=0.0):
        """A point on the body's skin. th = 0 front, 90 the +X side, 180 back (degrees)."""
        a, b, cy = lerp_table(self.body, z)
        s, c = math.sin(math.radians(th)), -math.cos(math.radians(th))
        k = (abs(s) ** 2.4 + abs(c) ** 2.4) ** (-1 / 2.4)            # a little squarer than an ellipse
        return Vector((s * k * (a + off), cy + c * k * (b + off), z))

    def band(self, lo, hi, cols, k, lip=0.026, w=0.050, channel=True):
        """One overlapping band of the cloak between two edge lines (functions of the angle). The channel runs along its top,
        in the shadow of the next band's lip."""
        ths = [c * 360 / cols for c in range(cols)]
        ring = lambda f: [f(t) for t in ths]
        top = w if channel else 0.0
        rows = [ring(lambda t: self.at(t, lo(t), lip - 0.05)),                                      # underside of the lip
                ring(lambda t: self.at(t, lo(t), lip)),
                ring(lambda t: self.at(t, lo(t) + (hi(t) - lo(t)) * 0.22, lip * 0.80)),
                ring(lambda t: self.at(t, lo(t) + (hi(t) - lo(t)) * 0.62, lip * 0.35)),
                ring(lambda t: self.at(t, hi(t) - top, 0.0))]
        self.stone.loft(rows, strip=k, caps=(False, not channel))
        if not channel:
            return
        # the floor leans back under the lip above, so the light is seen from above as well as from the front
        low, high = -0.010, -0.034
        floor = [ring(lambda t: self.at(t, hi(t) - top, low)), ring(lambda t: self.at(t, hi(t) + 0.02, high))]
        self.stone.loft([rows[-1], *floor], caps=(False, False))
        n = len(ths)
        for geo, o0, o1, m in ((self.glow, low + 0.004, high + 0.004, GLOW), (self.plug, -0.004, -0.010, ODEN)):
            a, b = ring(lambda t: self.at(t, hi(t) - top - 0.002, o0)), ring(lambda t: self.at(t, hi(t) + 0.012, o1))
            for c in range(n):
                d = (c + 1) % n
                uv = None if m == GLOW else [strip_uv(k, 0.5, x * 3.3 / n) for x in (c, c + 1, c + 1, c)]
                geo.face([a[c], a[d], b[d], b[c]], m, uv)

    def carve(self, geo, carving, smooth=38):
        """Finish a stone piece with lines cut in it and take its light and plugs."""
        ob = geo.object("piece", smooth)
        carving.apply(ob)
        self.pieces = getattr(self, "pieces", []) + [ob]
        self.glow.add(carving.glow)
        self.plug.add(carving.plug)

    def eye(self, head, x, z, pts, lift=0.004, sides=(1, -1)):
        """A glowing eye lying on the head: pts = outline in (x, z) offsets, dropped onto the face from the front."""
        ob = head.object("probe")
        bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
        D.objects.remove(ob)
        for s in sides:
            hit = []
            for dx, dz in pts:
                p, nrm, _, _ = bvh.ray_cast(Vector((s * (x + dx), -3, z + dz)), Vector((0, 1, 0)))
                if p is None:
                    raise RuntimeError(f"{self.name}: eye misses the head")
                hit.append(p + Vector((0, -lift, 0)))
            self.glow.face(hit if s < 0 else hit[::-1], GLOW)
            self.plug.face([p + Vector((0, -0.006, 0)) for p in (hit if s < 0 else hit[::-1])], ODEN)       # the closed lid

    def export(self, slices=8):
        ob = self.stone.object("figure_" + self.name)
        parts = [ob] + getattr(self, "pieces", [])
        for o in D.objects:
            o.select_set(o in parts)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.join()
        zs = [v.z for v in self.glow.v]
        lo, hi = min(zs), max(zs) + 1e-4
        out = [ob]
        axis = lambda c: Vector((c.x, c.y - 0.02, 0)) if c.y > -0.12 or abs(c.x) > 0.3 else Vector((c.x * 0.3, -1, 0))
        for s in range(slices):
            g = Geo()
            for f, m, uv, keep in zip(self.glow.f, self.glow.m, self.glow.uv, self.glow.keep):
                if int((sum(self.glow.v[i].z for i in f) / len(f) - lo) / (hi - lo) * slices) == s:
                    g.face([self.glow.v[i] for i in f], m, uv, keep)
            if g.f:
                turn_out(g, axis)
                out.append(sheet(g, f"glow_{self.name}_{s:02d}"))
        turn_out(self.plug, axis)
        out.append(sheet(self.plug, "plug_" + self.name))
        write(out, "figure_" + self.name)


def front_panel(fig, x_leg, w_leg, bulge, paw, rune, z_top=0.95, foot="paw"):
    """The guard stone's front: a flat rune panel between two uprights (here the forelegs), a channel down each side of it."""
    zs = [0.0, 0.05, 0.10, 0.13, 0.22, 0.45, 0.68, 0.82, z_top]
    plane = lambda z: -(0.455 - 0.115 * z / 0.95)                    # the panel leans back a little
    x_ch = x_leg - w_leg / 2 - 0.020
    xs = [0.0, x_ch - 0.018, x_ch + 0.018, x_leg - w_leg * 0.26, x_leg + w_leg * 0.26, x_leg + w_leg / 2, x_leg + w_leg / 2 + 0.02]
    hs = [0, 0, 0.0, 1, 1, 0.45, -1.2]
    g = Geo()
    cols = [(-x, h) for x, h in reversed(list(zip(xs, hs)))][:-1] + list(zip(xs, hs))
    rows = []
    for z in zs:
        fr = []
        grow = bulge * (1 - 0.95 * (z / z_top) ** 3) + (paw * max(0, 1 - (z / 0.12) ** 2) if z < 0.12 else 0)
        for x, h in cols:
            k = (1 - 0.16 * z / z_top)
            fr.append(Vector((x * k, plane(z) + (0.10 if z == z_top else 0.02 if z == 0.82 else 0) - (h * grow if h > 0 else h * 0.10), z)))
        back = [Vector((fr[-1].x, -0.10, z)), Vector((fr[0].x, -0.10, z))]
        rows.append(fr + back)
    g.loft(rows, strip=None)
    c = Carving()
    n = Vector((0, -1, 0.12)).normalized()
    for s in (1, -1):
        c.line([(Vector((s * x_ch * (1 - 0.16 * z / z_top), plane(z), z)), n) for z in (-0.04, 0.3, 0.6, 0.80)], 0.034)
    strokes, (rw, rh), z0 = rune
    up = Vector((0, 0.115 / 0.95, 1)).normalized()
    glyph(c, strokes, (0, plane(z0), z0), (1, 0, 0), up, (rw, rh), 0.026, ODEN)
    # toes: grooves without light
    dark = Carving()
    for s in (1, -1) if foot in ("paw", "claw") else ():
        for dx in (-0.024, 0.024):
            x = s * x_leg + dx
            dark.cut.add(Geo().box((x, plane(0) - bulge - paw + 0.01, 0.04), (0.012, 0.09, 0.14), ODEN))
    c.cut.add(dark.cut)
    fig.carve(g, c)
    if foot == "claw":
        for s in (1, -1):
            for dx in (-0.048, 0.0, 0.048):
                y = plane(0) - bulge - paw
                fig.stone.tube([(s * x_leg + dx, y + 0.03, 0.055), (s * x_leg + dx, y - 0.035, 0.04), (s * x_leg + dx, y - 0.075, 0.004)], [0.022, 0.016, 0.003], 4)


def head_loft(sections, tip=True):
    """Skin over head sections: (y, z_top, z_bottom, half width top, middle, bottom, z of the widest point)."""
    rings = []
    for y, zt, zb, wt, wm, wb, zm in sections:
        r = [(wt * 0.45, zt), (wt, zt - (zt - zm) * 0.22), (wm, zm), (wb, zb + (zm - zb) * 0.15), (wb * 0.5, zb)]
        rings.append([Vector((x, y, z)) for x, z in r] + [Vector((-x, y, z)) for x, z in reversed(r)])
    return Geo().loft(rings, strip=1, seam=0.3)


def wolf():
    f = Figure("wolf", [(0.0, 0.50, 0.40, 0.02), (0.10, 0.51, 0.41, 0.02), (0.40, 0.465, 0.375, 0.02), (0.70, 0.415, 0.335, 0.02),
                        (0.98, 0.345, 0.285, 0.01), (1.20, 0.265, 0.250, 0.0), (1.40, 0.225, 0.225, 0.0), (1.52, 0.165, 0.175, 0.0), (1.60, 0.075, 0.09, 0.005), (1.625, 0.012, 0.02, 0.0)])
    cols = 40

    def edge(z, sweep=0.09, tooth=0.055, phase=0):
        # chevrons like the old man's cloak, broken into tufts of fur that point down
        def fn(th):
            c = int(round(th / 360 * cols)) + phase
            return z + sweep * abs(math.sin(math.radians(th))) - tooth * (0, 0.45, 1, 0.45)[c % 4]
        return fn
    flat = lambda z: (lambda th: z)
    e1, e2, e3, e4 = edge(0.34), edge(0.62, phase=2), edge(0.90), edge(1.10, 0.06, 0.05, 2)
    f.band(flat(0.0), e1, cols, 0, lip=0.02)
    f.band(e1, e2, cols, 1)
    f.band(e2, e3, cols, 2)
    f.band(e3, e4, cols, 3, lip=0.036)
    # the hood: neck ruff and back of the head in one, like the old man's
    ths = [c * 360 / cols for c in range(cols)]
    rows = [[f.at(t, e4(t), -0.01) for t in ths], [f.at(t, e4(t), 0.045) for t in ths], [f.at(t, 1.22, 0.035) for t in ths], [f.at(t, 1.38, 0.012) for t in ths],
            [f.at(t, 1.50, 0.004) for t in ths], [f.at(t, 1.575, 0) for t in ths], [f.at(t, 1.60, 0) for t in ths], [f.at(t, 1.625, 0) for t in ths]]
    f.stone.loft(rows, strip=0)
    front_panel(f, 0.225, 0.125, 0.075, 0.075, (RUNES["wolf"], (0.20, 0.44), 0.20))

    # chest fur hanging over the panel, where the old man has his beard
    for x, z0, z1, w, y in ((0.0, 1.22, 0.70, 0.105, -0.40), (0.10, 1.22, 0.78, 0.090, -0.385), (-0.10, 1.22, 0.78, 0.090, -0.385),
                            (0.19, 1.22, 0.87, 0.085, -0.345), (-0.19, 1.22, 0.87, 0.085, -0.345)):
        f.stone.tube([(x * 0.7, y + 0.15, z0), (x * 0.95, y + 0.02, z0 - (z0 - z1) * 0.35), (x, y - 0.005, z0 - (z0 - z1) * 0.65), (x * 1.02, y + 0.02, z1)],
                     [w * 0.8, w, w * 0.72, 0.006], 6, flat=0.55, up=(0, 1, 0.2), strip=2)

    upper = head_loft([(0.02, 1.575, 1.20, 0.12, 0.205, 0.11, 1.38), (-0.16, 1.575, 1.18, 0.12, 0.215, 0.11, 1.37), (-0.265, 1.545, 1.19, 0.115, 0.185, 0.09, 1.38),
                       (-0.315, 1.480, 1.225, 0.075, 0.135, 0.075, 1.345), (-0.36, 1.420, 1.240, 0.055, 0.100, 0.068, 1.315), (-0.48, 1.378, 1.242, 0.046, 0.076, 0.056, 1.300),
                       (-0.575, 1.355, 1.246, 0.040, 0.062, 0.044, 1.295), (-0.60, 1.330, 1.262, 0.026, 0.042, 0.030, 1.295)])
    f.stone.add(upper)
    f.stone.add(head_loft([(-0.12, 1.235, 1.10, 0.09, 0.115, 0.07, 1.17), (-0.34, 1.228, 1.135, 0.058, 0.074, 0.045, 1.18), (-0.50, 1.226, 1.165, 0.040, 0.048, 0.030, 1.195), (-0.545, 1.222, 1.185, 0.022, 0.028, 0.018, 1.205)]))
    f.stone.loft([[Vector((x * k, y, 1.335 + z * k)) for x, z in ((-0.034, 0.018), (-0.026, -0.022), (0, -0.034), (0.026, -0.022), (0.034, 0.018), (0, 0.026))] for y, k in ((-0.57, 0.9), (-0.615, 1.0), (-0.628, 0.6))])   # nose
    for s in (1, -1):
        # ears: tall, cupped to the front
        b = [Vector((s * x, y, z)) for x, y, z in ((0.055, -0.13, 1.55), (0.205, -0.10, 1.47), (0.19, 0.04, 1.46), (0.07, 0.04, 1.54))]
        tip = Vector((s * 0.165, -0.035, 1.80))
        cup = (b[0] + b[1] + tip) / 3 + Vector((0, 0.045, -0.01))
        for a, c in ((b[1], b[2]), (b[2], b[3]), (b[3], b[0])):
            f.stone.face([a, c, tip])
        ia, ib, it = (p.lerp((b[0] + b[1] + tip) / 3, 0.16) for p in (b[0], b[1], tip))
        for quad in ((b[0], b[1], ib, ia), (b[1], tip, it, ib), (tip, b[0], ia, it)):
            f.stone.face(list(quad))
        for a, c in ((ia, ib), (ib, it), (it, ia)):
            f.stone.face([a, c, cup])
        # brows run down to the muzzle: the scowl
        f.stone.tube([(s * 0.175, -0.235, 1.475), (s * 0.105, -0.325, 1.462), (s * 0.038, -0.375, 1.418)], [0.022, 0.032, 0.014], 5, flat=0.7)
        # cheek fur
        for z, y, l in ((1.36, -0.20, 0.10), (1.27, -0.21, 0.115), (1.19, -0.20, 0.10)):
            f.stone.tube([(s * 0.13, y, z + 0.02), (s * 0.205, y + 0.03, z - 0.01), (s * (0.185 + l * 0.7), y + 0.09, z - 0.075)], [0.055, 0.046, 0.004], 5, flat=0.6, strip=2)
    f.eye(upper, 0.088, 1.408, [(-0.036, -0.012), (0.004, -0.016), (0.040, 0.016), (0.004, 0.014)])
    # tail lying round the right side
    tail = [f.at(t, 0.07, 0.055) for t in (168, 140, 112, 84, 60)]
    f.stone.tube([Vector((p.x, p.y, z)) for p, z in zip(tail, (0.10, 0.085, 0.08, 0.075, 0.05))], [0.055, 0.080, 0.085, 0.065, 0.006], 7, strip=3)
    f.export()


def dragon():
    f = Figure("dragon", [(0.0, 0.47, 0.38, 0.02), (0.40, 0.44, 0.35, 0.02), (0.75, 0.39, 0.32, 0.02), (1.0, 0.31, 0.26, 0.01), (1.12, 0.235, 0.215, 0.0),
                          (1.30, 0.175, 0.180, -0.02), (1.46, 0.150, 0.160, -0.05), (1.56, 0.12, 0.13, -0.07)])
    cols = 32
    # the body, seen down the back between the wings
    scale = lambda z: (lambda th: z - 0.07 * (0.5 - 0.5 * math.cos(math.radians(th))) - 0.022 * (0, 1)[int(round(th / 360 * cols)) % 2])
    b1, b2, b3 = scale(0.36), scale(0.62), scale(0.86)
    f.band(lambda th: 0.0, b1, cols, 0, lip=-0.03)
    f.band(b1, b2, cols, 1, lip=0.004)
    f.band(b2, b3, cols, 2, lip=0.004)
    f.band(b3, lambda th: 1.02, cols, 3, lip=0.004, channel=False)

    # neck: scale rings with light between them
    def edge(z, dip):
        return lambda th: z - dip * (0.5 + 0.5 * math.cos(math.radians(2 * th))) - 0.018 * (0, 1)[int(round(th / 360 * cols)) % 2]
    e0, e1, e2, e3 = edge(0.93, 0.0), edge(1.17, 0.06), edge(1.31, 0.06), edge(1.44, 0.05)
    f.band(e0, e1, cols, 0, lip=0.03, w=0.042)
    f.band(e1, e2, cols, 1, lip=0.032, w=0.040)
    f.band(e2, e3, cols, 2, lip=0.030, w=0.038)
    f.band(e3, lambda th: 1.555, cols, 3, lip=0.026, channel=False)

    front_panel(f, 0.215, 0.105, 0.070, 0.060, (RUNES["dragon"], (0.21, 0.38), 0.15), foot="claw")
    # belly plates over the panel
    for k, (z0, z1, w) in enumerate(((0.62, 0.77, 0.150), (0.74, 0.89, 0.165), (0.86, 1.01, 0.165), (0.98, 1.13, 0.150))):
        y = -0.395 + 0.035 * k
        sec = lambda z, off, kx: [Vector((x * w * kx, y - off + abs(x) ** 2 * 0.05, z - (1 - abs(x)) * 0.035)) for x in (-1, -0.5, 0, 0.5, 1)]
        front, back = [sec(z0, 0.03, 0.92), sec(z0 + 0.03, 0.045, 1.0), sec(z1, 0.0, 0.92)], 0.16
        f.stone.loft([r + [Vector((r[-1].x, r[-1].y + back, r[-1].z)), Vector((r[0].x, r[0].y + back, r[0].z))] for r in front], strip=k + 1, seam=0.3)

    # wings folded round the body like the old man's cloak: finger bones fan out from the shoulder, light runs down beside each
    WD = 0.018
    fingers = [34, 64, 92, 120, 146, 168]
    ts = [0.0, 0.12, 0.34, 0.58, 0.80, 0.94, 1.0]
    for s in (1, -1):
        def skin(ph, t, off, scallop):
            a = 82 + (ph - 82) * (1 - 0.40 * t ** 1.5)               # the fingers gather at the shoulder
            z = 0.02 + scallop * (1 - t) ** 2 + (1.09 - 0.02) * t
            sh = 0.05 * math.sin(math.pi * min(1, t * 1.05)) + (0.02 if t < 0.95 else -0.03)
            return f.at(s * a, z, off + sh + 0.025)
        for i, (p0, p1) in enumerate(zip(fingers, fingers[1:])):
            span = p1 - p0
            half = span / 32
            rows, glow, plug = [], [], []
            for t in ts:
                w = 7.0 * half * (1 - 0.40 * t)                      # channel width in degrees of the fan
                a0 = p0 + 3.4 * half
                cols_ = [(p0, 0.024), (p0 + 2.4 * half, 0.018), (a0, 0.010), (a0, 0.010 - WD), (a0 + w, 0.010 - WD), (a0 + w, 0.010),
                         (p0 + span * 0.60, -0.004), (p0 + span * 0.82, 0.004), (p1, 0.024)]
                sc = lambda ph: 0.085 * math.sin(math.pi * (ph - p0) / span)
                rows.append([skin(ph, t, off, sc(ph)) for ph, off in cols_])
                glow.append([skin(ph, t, 0.010 - WD + GLOW_LIFT, sc(ph)) for ph in (a0 - 0.2, a0 + w + 0.2)])
                plug.append([skin(ph, t, 0.010 - WD * PLUG_SINK, sc(ph)) for ph in (a0 - 0.2, a0 + w + 0.2)])
            inner = [[skin(ph, t, -0.05, 0.085 * math.sin(math.pi * (ph - p0) / span)) for ph in (p1, p0)] for t in ts]
            nc = len(rows[0])
            for r in range(len(ts) - 1):
                for c in range(nc - 1):
                    uv = [strip_uv(i, 0.06 + 0.88 * x / (nc - 1), 1.1 * ts[q]) for x, q in ((c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1))]
                    f.stone.face([rows[r][c], rows[r][c + 1], rows[r + 1][c + 1], rows[r + 1][c]], ODEN, uv)
                if 0 < r < len(ts) - 2:
                    f.glow.face([glow[r][0], glow[r][1], glow[r + 1][1], glow[r + 1][0]], GLOW)
                if r < len(ts) - 1:
                    f.plug.face([plug[r][0], plug[r][1], plug[r + 1][1], plug[r + 1][0]], ODEN,
                                [strip_uv(i, 0.5, 1.1 * ts[q]) for q in (r, r, r + 1, r + 1)])
            f.glow.face([glow[0][0], glow[0][1], glow[1][1], glow[1][0]], GLOW)
            f.glow.face([glow[-2][0], glow[-2][1], glow[-1][1], glow[-1][0]], GLOW)
            f.stone.face(rows[0] + inner[0])                         # the thick hem
            f.stone.face(rows[-1] + inner[-1])
            for edge_, c, q in ((0, 0, 1), (len(fingers) - 2, -1, 0)):         # close the first and last edge
                if i == edge_:
                    for r in range(len(ts) - 1):
                        f.stone.face([rows[r][c], rows[r + 1][c], inner[r + 1][q], inner[r][q]])
            # the finger bone and its claw at the hem
            if True:
                path = [skin(p0, t, 0.014, 0) for t in (0.0, 0.2, 0.45, 0.7, 0.92, 1.0)]
                tip = path[0] + (path[0] - path[1]).normalized() * 0.01 + Vector((path[0].x, path[0].y, 0)).normalized() * 0.045
                f.stone.tube([Vector((tip.x, tip.y, 0.0))] + path, [0.004, 0.018, 0.021, 0.023, 0.027, 0.034, 0.03], 5)
        # shoulder and thumb claw
        sh = f.at(s * 62, 1.08, 0.055)
        f.stone.tube([f.at(s * 100, 1.05, 0.02), f.at(s * 78, 1.10, 0.05), sh, f.at(s * 46, 1.02, 0.07)], [0.035, 0.062, 0.062, 0.03], 7, strip=1)
        f.stone.tube([sh + Vector((0, 0, 0.02)), sh + Vector((s * 0.035, -0.03, 0.11)), sh + Vector((s * 0.03, -0.085, 0.20))], [0.036, 0.024, 0.003], 5)

    upper = head_loft([(0.06, 1.62, 1.42, 0.06, 0.110, 0.08, 1.53), (-0.10, 1.655, 1.39, 0.085, 0.160, 0.10, 1.53), (-0.225, 1.640, 1.385, 0.090, 0.160, 0.085, 1.53),
                       (-0.285, 1.570, 1.395, 0.062, 0.120, 0.075, 1.49), (-0.40, 1.520, 1.400, 0.045, 0.088, 0.062, 1.455), (-0.52, 1.500, 1.400, 0.045, 0.080, 0.060, 1.450),
                       (-0.60, 1.488, 1.388, 0.042, 0.070, 0.052, 1.435), (-0.655, 1.440, 1.372, 0.022, 0.036, 0.024, 1.400)])
    f.stone.add(upper)
    f.stone.add(head_loft([(-0.04, 1.385, 1.27, 0.08, 0.105, 0.05, 1.335), (-0.26, 1.378, 1.295, 0.066, 0.080, 0.045, 1.340), (-0.48, 1.372, 1.315, 0.050, 0.060, 0.036, 1.345), (-0.60, 1.368, 1.330, 0.030, 0.036, 0.022, 1.350)]))
    for s in (1, -1):
        f.stone.tube([(s * 0.150, -0.150, 1.600), (s * 0.110, -0.265, 1.603), (s * 0.045, -0.350, 1.553)], [0.024, 0.032, 0.012], 5, flat=0.7)              # brow
        f.stone.tube([(s * 0.095, -0.11, 1.625), (s * 0.150, 0.02, 1.700), (s * 0.185, 0.16, 1.735), (s * 0.170, 0.27, 1.800)], [0.050, 0.040, 0.026, 0.003], 6, strip=0)   # horns
        f.stone.tube([(s * 0.120, -0.06, 1.520), (s * 0.195, 0.03, 1.525), (s * 0.235, 0.12, 1.560)], [0.040, 0.026, 0.003], 5)                             # cheek horns
        f.stone.tube([(s * 0.100, -0.05, 1.420), (s * 0.165, 0.04, 1.400), (s * 0.190, 0.11, 1.410)], [0.034, 0.022, 0.003], 5)
        f.stone.tube([(s * 0.040, -0.540, 1.490), (s * 0.046, -0.585, 1.500), (s * 0.034, -0.625, 1.470)], [0.008, 0.015, 0.006], 5)                          # nostril
        f.stone.tube([(s * 0.050, -0.590, 1.400), (s * 0.052, -0.600, 1.335)], [0.013, 0.002], 4)                                                              # fangs
    for k, (y, z, h) in enumerate(((-0.02, 1.62, 0.075), (0.085, 1.51, 0.085), (0.150, 1.37, 0.09), (0.195, 1.23, 0.09), (0.255, 1.08, 0.085), (0.315, 0.90, 0.08), (0.350, 0.70, 0.075), (0.375, 0.48, 0.07))):                  # crest
        f.stone.tube([(0, y - 0.01, z), (0, y + 0.045, z + h * 0.55), (0, y + 0.105, z + h)], [0.042, 0.028, 0.003], 4, flat=1.0, up=(1, 0, 0))
    f.eye(upper, 0.088, 1.535, [(-0.034, -0.010), (0.006, -0.018), (0.036, 0.016), (0.004, 0.014)])
    # tail curled round the front of the feet
    path = [f.at(t, 0.07, 0.10) for t in (190, 165, 140, 115, 90, 65, 45)]
    zs = (0.10, 0.075, 0.07, 0.065, 0.055, 0.045, 0.035)
    f.stone.tube([Vector((p.x, p.y, z)) for p, z in zip(path, zs)], [0.085, 0.080, 0.072, 0.062, 0.050, 0.036, 0.022], 7, strip=3)
    p, q = path[-1], path[-1] + (path[-1] - path[-2]).normalized() * 0.13
    side = (q - p).cross(Vector((0, 0, 1))).normalized() * 0.05
    m = p.lerp(q, 0.35)
    for z in (0.012, 0.055):
        f.stone.face([Vector((v.x, v.y, z)) for v in (p, m + side, q, m - side)])
    ringp = [p, m + side, q, m - side]
    for a, b in zip(ringp, ringp[1:] + ringp[:1]):
        f.stone.face([(a.x, a.y, 0.012), (b.x, b.y, 0.012), (b.x, b.y, 0.055), (a.x, a.y, 0.055)])
    f.export()


# ---- shared by the later figures --------------------------------------------------------------------------------------------

def spline(pts, n):
    """n points on a smooth curve through pts."""
    P = [Vector(p) for p in pts]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(n):
        t = i / (n - 1) * (len(P) - 3)
        k = min(int(t), len(P) - 4)
        t -= k
        a, b, c, d = P[k:k + 4]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out


def facing(pts, want):
    nor = sum((a.cross(b) for a, b in zip(pts, pts[1:] + pts[:1])), Vector())
    return pts if nor.dot(want) >= 0 else pts[::-1]


def grooved(fig, path, radii, face=(0, -1, 0), strip=1):
    """A round bar with a channel along the side that looks towards `face`: antlers, a spear shaft."""
    path, rows, mid = [Vector(p) for p in path], [], []
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        n = Vector(face) - t * t.dot(Vector(face))
        n.normalize()
        a, q = t.cross(n), radii[i]
        rows.append([p + a * x * q + n * y * q for x, y in ((0.46, 0.90), (1, 0.15), (0.72, -0.70), (-0.72, -0.70), (-1, 0.15), (-0.46, 0.90), (-0.46, 0.35), (0.46, 0.35))])
        mid.append((p, a, n, q))
    fig.stone.loft(rows, strip=strip)
    for (p, a, n, q), (p1, a1, n1, q1) in zip(mid, mid[1:]):
        for geo, h, m in ((fig.glow, 0.42, GLOW), (fig.plug, 0.72, ODEN)):
            geo.face(facing([p + a * 0.48 * q + n * h * q, p - a * 0.48 * q + n * h * q, p1 - a1 * 0.48 * q1 + n1 * h * q1, p1 + a1 * 0.48 * q1 + n1 * h * q1], n), m, None, True)


def bead(fig, c, r, out):
    """A dot of light set in the skin; a stone stud covers it while the ward is off."""
    c, out = Vector(c), Vector(out).normalized()
    a = out.cross(Vector((0, 0, 1))).normalized()
    b = a.cross(out)
    for geo, k, m in ((fig.glow, 1.0, GLOW), (fig.plug, 1.15, ODEN)):
        ring = [c + (a * math.cos(q * math.tau / 6) + b * math.sin(q * math.tau / 6)) * r * k for q in range(6)]
        for u, v in zip(ring, ring[1:] + ring[:1]):
            geo.face(facing([u, v, c + out * r * 0.8 * k], out), m, None, True)


def web_fin(fig, spines, reach=0.86, dip=0.20, h=0.009, r=0.017):
    """A fin of skin stretched between spines, with a window of light in every web. spines = curved paths, root first."""
    cols, rows = (0, 0.24, 0.5, 0.76, 1), (0, 0.26, 0.76, 1)
    along = [spline(p, 13) for p in spines]
    pick = lambda path, t: path[min(12, int(t * 12))].lerp(path[min(12, int(t * 12) + 1)], t * 12 - int(t * 12))
    for A, B in zip(along, along[1:]):
        grid = [[pick(A, reach * v * (1 - dip * math.sin(math.pi * u))).lerp(pick(B, reach * v * (1 - dip * math.sin(math.pi * u))), u) for u in cols] for v in rows]
        n = (grid[0][-1] - grid[-1][0]).cross(grid[-1][-1] - grid[0][0]).normalized()
        solid = lambda c, q: 0 <= c < 4 and 0 <= q < 3 and not (q == 1 and c in (1, 2))
        for q in range(3):
            for c in range(4):
                quad = [grid[q][c], grid[q][c + 1], grid[q + 1][c + 1], grid[q + 1][c]]
                if not solid(c, q):
                    for sgn in (1, -1):
                        fig.glow.face(facing([p + n * sgn * 0.001 for p in quad], n * sgn), GLOW, None, True)
                        fig.plug.face(facing([p + n * sgn * h * 0.5 for p in quad], n * sgn), ODEN, None, True)
                    continue
                uv = [strip_uv(2, 0.1 + 0.8 * cols[x], rows[y]) for x, y in ((c, q), (c + 1, q), (c + 1, q + 1), (c, q + 1))]
                fig.stone.face([p + n * h for p in quad], ODEN, uv)
                fig.stone.face([p - n * h for p in quad][::-1], ODEN, uv[::-1])
                for i, (dc, dq) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
                    if not solid(c + dc, q + dq):
                        a, b = quad[i], quad[(i + 1) % 4]
                        fig.stone.face([a - n * h, b - n * h, b + n * h, a + n * h])
    for path in along:
        fig.stone.tube(path[::3], [r * 1.5, r * 1.25, r, r * 0.8, r * 0.15], 5)


def tufts(z, cols, sweep=0.09, tooth=0.055, phase=0):
    """The ragged lower edge of a band of fur or feathers."""
    return lambda th: z + sweep * abs(math.sin(math.radians(th))) - tooth * (0, 0.45, 1, 0.45)[(int(round(th / 360 * cols)) + phase) % 4]


def lock(fig, path, w, flat=0.55, up=(0, 1, 0.2), strip=2, sides=6):
    """A hanging lock of hair, fur or feather: full in the middle, ending in a point."""
    pts = spline(path, 5)
    fig.stone.tube(pts, [w * 0.75, w, w * 0.92, w * 0.62, 0.005], sides, flat=flat, up=up, strip=strip)


def feathers(fig, s, edges, top=1.10, bottom=0.03, gather=0.40, centre=84, out=0.025, point=0.09):
    """A folded wing: long feathers hanging from the shoulder, each lapping over the next, with light in the gap between them."""
    WD, ts = 0.020, [0.0, 0.10, 0.30, 0.55, 0.80, 1.0]
    for i, (p0, p1) in enumerate(zip(edges, edges[1:])):
        span = p1 - p0
        low = bottom + 0.035 * i

        def skin(k, t, off):
            a = centre + (p0 + span * k - centre) * (1 - gather * t ** 1.4)
            hem = point * abs(2 * min(1, max(0, k)) - 1) ** 1.5
            return fig.at(s * a, low + hem * (1 - t) ** 3 + (top - low) * t, out + off + 0.05 * math.sin(math.pi * min(1, t * 1.05)))
        prof = [(0.0, 0.006), (0.0, 0.034), (0.30, 0.040), (0.42, 0.046), (0.54, 0.038), (0.80, 0.014), (0.80, 0.014 - WD), (1.0, 0.014 - WD)]
        rows = [[skin(k, t, o) for k, o in prof] for t in ts]
        inner = [[skin(k, t, -0.05) for k in (1.0, 0.0)] for t in ts]
        fig.stone.loft([r + b for r, b in zip(rows, inner)], strip=None)
        for q in range(len(ts) - 1):
            for geo, o, m in ((fig.glow, 0.014 - WD + GLOW_LIFT, GLOW), (fig.plug, 0.014 - WD * PLUG_SINK, ODEN)):
                geo.face([skin(0.79, ts[q], o), skin(1.01, ts[q], o), skin(1.01, ts[q + 1], o), skin(0.79, ts[q + 1], o)], m)


ODIN_EXTRAS = False      # True = the version with his spear and a raven on the shoulder


def odin_extras(f):
    # Gungnir in his right hand, light running up the shaft
    sx, sy = -0.415, -0.335
    grooved(f, [(sx, sy, z) for z in (0.0, 0.3, 0.6, 0.9, 1.2, 1.5)], [0.030] * 6)
    f.stone.tube([(sx, sy, 1.47), (sx, sy, 1.50), (sx, sy, 1.54), (sx, sy, 1.56)], [0.034, 0.048, 0.048, 0.030], 8)
    blade = [(1.54, 0.022, 0.020), (1.60, 0.050, 0.024), (1.67, 0.088, 0.024), (1.78, 0.056, 0.020), (1.93, 0.003, 0.003)]
    f.stone.loft([[Vector((sx + x * w, sy + y * d, z)) for x, y in ((1, 0), (0.35, 1), (-0.35, 1), (-1, 0), (-0.35, -1), (0.35, -1))] for z, w, d in blade], strip=0)
    dia = [Vector((sx + x, sy - 0.0275, z)) for x, z in ((0, 1.60), (0.026, 1.68), (0, 1.80), (-0.026, 1.68))]
    f.glow.face(facing(dia, Vector((0, -1, 0))), GLOW, None, True)
    f.plug.face(facing([p + Vector((0, -0.002, 0)) for p in dia], Vector((0, -1, 0))), ODEN, None, True)
    f.stone.tube([(-0.30, -0.10, 1.05), (-0.42, -0.20, 0.96), (-0.420, -0.300, 0.93)], [0.085, 0.080, 0.058], 7, strip=1)                                       # sleeve
    f.stone.tube([(-0.420, -0.275, 0.925), (-0.418, -0.335, 0.925), (-0.405, -0.390, 0.930)], [0.046, 0.058, 0.034], 6)                                        # fist
    for k in range(3):
        f.stone.tube([(sx - 0.052, sy + 0.01, 0.895 + 0.032 * k), (sx - 0.030, sy - 0.048, 0.895 + 0.032 * k), (sx + 0.035, sy - 0.048, 0.895 + 0.032 * k)], [0.014, 0.018, 0.013], 5)

    # a raven on the other shoulder, looking where he looks
    c = Vector((0.335, -0.035, 1.235))
    at = lambda x, y, z: c + Vector((x, y, z))
    f.stone.tube([at(0, 0.215, -0.085), at(0, 0.125, -0.005), at(0, 0.045, 0.055), at(0, -0.035, 0.115), at(0, -0.075, 0.180), at(0, -0.090, 0.225), at(0, -0.085, 0.258)],
                 [0.016, 0.044, 0.070, 0.076, 0.056, 0.052, 0.018], 8, up=(1, 0, 0), strip=3)
    f.stone.tube([at(0, -0.125, 0.218), at(0, -0.180, 0.215), at(0, -0.228, 0.186)], [0.029, 0.021, 0.003], 5)
    for s in (1, -1):
        lock(f, [at(s * 0.055, -0.05, 0.135), at(s * 0.078, 0.02, 0.085), at(s * 0.060, 0.12, 0.010), at(s * 0.018, 0.225, -0.060)], 0.044, 0.45, (s, 0, 0.3), 1)
        f.stone.tube([at(s * 0.03, -0.01, 0.04), at(s * 0.032, -0.035, -0.045)], [0.018, 0.012], 5)
        bead(f, at(s * 0.036, -0.118, 0.228), 0.011, (s * 0.8, -0.6, 0.1))


def odin():
    f = Figure("odin", [(0.0, 0.50, 0.40, 0.02), (0.10, 0.50, 0.40, 0.02), (0.40, 0.455, 0.365, 0.02), (0.72, 0.41, 0.325, 0.02), (0.98, 0.365, 0.285, 0.02),
                        (1.12, 0.300, 0.255, 0.02), (1.26, 0.215, 0.225, 0.02), (1.42, 0.205, 0.225, 0.02), (1.56, 0.170, 0.195, 0.03), (1.68, 0.095, 0.115, 0.05), (1.76, 0.02, 0.03, 0.08)])
    cols = 40
    # the cloak: deep chevrons like the old man's, with a fur mantle over the shoulders
    hem = lambda z, sweep=0.12: (lambda th: z + sweep * abs(math.sin(math.radians(th))) - 0.014 * (0, 1)[int(round(th / 360 * cols)) % 2])
    e1, e2, e3, e4 = hem(0.24), hem(0.48), hem(0.72), tufts(0.93, cols, 0.07, 0.085)
    f.band(lambda th: 0.0, e1, cols, 0, lip=0.02)
    f.band(e1, e2, cols, 1)
    f.band(e2, e3, cols, 2)
    f.band(e3, e4, cols, 3)
    m2 = tufts(1.08, cols, 0.04, 0.07, 2)
    f.band(e4, m2, cols, 1, lip=0.050, channel=False)
    f.band(m2, lambda th: 1.24, cols, 2, lip=0.045, channel=False)
    front_panel(f, 0.235, 0.120, 0.070, 0.0, (RUNES["odin"], (0.30, 0.40), 0.13), foot="hem")

    # the hood, open in front: the face sits back in its shadow
    ths = [c * 360 / cols for c in range(cols)]
    def hood(z, off, deep):
        ring = []
        for t in ths:
            a = min(t, 360 - t)
            q = f.at(t, z, off)
            if a < 50:
                q.y += deep * (1 - (a / 50) ** 4)
            ring.append(q)
        return ring
    f.stone.loft([hood(1.16, 0.02, 0.0), hood(1.24, 0.035, 0.10), hood(1.34, 0.035, 0.13), hood(1.46, 0.030, 0.13), hood(1.535, 0.022, 0.10), hood(1.60, 0.014, 0.0), hood(1.68, 0.006, 0), hood(1.76, 0, 0)], strip=0)
    rim = [f.at(t, z, 0.03) + Vector((0, -0.015, 0)) for t, z in ((-46, 1.17), (-49, 1.30), (-47, 1.44), (-34, 1.555), (0, 1.625), (34, 1.555), (47, 1.44), (49, 1.30), (46, 1.17))]
    rim = spline(rim, 17)
    grooved(f, rim, [0.034] * 17)
    brim = []                                                        # the cloth between the rim and the hood behind it
    for q in rim:
        o = Vector((q.x, 0, q.z - 1.33)).normalized()
        brim.append([q + o * 0.022, q + o * 0.004 + Vector((0, 0.150, 0)), q - o * 0.022 + Vector((0, 0.150, 0)), q - o * 0.016])
    f.stone.loft(brim, strip=2)

    # the face
    face = Geo()
    sec = lambda z, w, y, nose: [Vector((x * w, y + d, z)) for x, d in ((1, 0.12), (0.92, 0.035), (0.5, 0.0), (0.16, -nose), (-0.16, -nose), (-0.5, 0.0), (-0.92, 0.035), (-1, 0.12))]
    face.loft([sec(1.16, 0.10, -0.12, 0), sec(1.24, 0.135, -0.155, 0.0), sec(1.315, 0.145, -0.165, 0.012), sec(1.38, 0.140, -0.150, 0.0), sec(1.43, 0.145, -0.165, 0.004), sec(1.56, 0.12, -0.13, 0)], strip=1)
    f.stone.add(face)
    f.stone.tube([(0, -0.150, 1.445), (0, -0.195, 1.385), (0, -0.232, 1.325), (0, -0.180, 1.300)], [0.022, 0.026, 0.036, 0.022], 6, up=(0, 1, 0.3))                      # nose
    for s in (1, -1):
        f.stone.tube([(s * 0.012, -0.190, 1.432), (s * 0.065, -0.200, 1.450), (s * 0.125, -0.150, 1.442)], [0.020, 0.027, 0.012], 5, flat=0.8)              # brow
        f.stone.tube([(s * 0.050, -0.170, 1.350), (s * 0.095, -0.165, 1.350), (s * 0.130, -0.12, 1.36)], [0.014, 0.022, 0.012], 5)                         # cheekbone
        lock(f, [(s * 0.012, -0.205, 1.292), (s * 0.075, -0.225, 1.262), (s * 0.125, -0.240, 1.170), (s * 0.120, -0.285, 1.060)], 0.040, 0.8)               # moustache
    f.eye(face, 0.066, 1.398, [(-0.034, -0.008), (0.002, -0.017), (0.034, 0.004), (0.004, 0.015)], sides=(-1,))
    # the eye he gave away: a closed lid under a scar
    f.stone.tube([(0.032, -0.160, 1.396), (0.066, -0.176, 1.388), (0.102, -0.150, 1.398)], [0.007, 0.012, 0.006], 5)
    f.stone.tube([(0.094, -0.206, 1.482), (0.074, -0.226, 1.448), (0.062, -0.186, 1.392), (0.050, -0.186, 1.330)], [0.003, 0.008, 0.009, 0.003], 4)

    # the beard: two side locks and a long braid down to the rune
    for x, w, z1 in ((0.075, 0.062, 0.86), (-0.075, 0.062, 0.86), (0.140, 0.050, 0.95), (-0.140, 0.050, 0.95)):
        lock(f, [(x * 0.9, -0.150, 1.270), (x * 1.05, -0.235, 1.170), (x * 1.1, -0.330, 1.040), (x * 0.95, -0.385, z1)], w, 0.7)
    braid = spline([(0, -0.175, 1.255), (0, -0.265, 1.160), (0, -0.375, 1.020), (0, -0.425, 0.86), (0, -0.440, 0.70), (0, -0.450, 0.60)], 17)
    f.stone.tube(braid[:15], [0.055] + [0.070 - 0.0022 * i if i % 2 else 0.050 - 0.0018 * i for i in range(1, 14)] + [0.024], 7, flat=0.8, up=(0, 1, 0.1), strip=2)
    f.stone.tube(braid[13:15], [0.036, 0.036], 8, strip=0)
    lock(f, [braid[14], braid[15], braid[16]], 0.036, 0.8)
    if ODIN_EXTRAS:
        odin_extras(f)
    f.export()


def raven():
    f = Figure("raven", [(0.0, 0.43, 0.36, 0.03), (0.35, 0.435, 0.36, 0.03), (0.70, 0.405, 0.335, 0.02), (0.98, 0.335, 0.285, 0.01), (1.16, 0.255, 0.235, 0.0),
                         (1.34, 0.205, 0.215, -0.02), (1.50, 0.185, 0.205, -0.05), (1.60, 0.145, 0.165, -0.06), (1.68, 0.085, 0.10, -0.05), (1.715, 0.015, 0.02, -0.04)])
    cols = 40
    b1, b2, b3 = tufts(0.40, cols, 0, 0.07), tufts(0.68, cols, 0, 0.07, 2), tufts(0.94, cols, 0.02, 0.07)
    f.band(lambda th: 0.0, b1, cols, 0, lip=-0.02)
    f.band(b1, b2, cols, 1, lip=0.0)
    f.band(b2, b3, cols, 2, lip=0.0)
    n1, n2, n3 = tufts(1.12, cols, 0.02, 0.06, 2), tufts(1.27, cols, 0.02, 0.055), tufts(1.40, cols, 0.02, 0.045, 2)
    f.band(b3, n1, cols, 3, lip=0.034)
    f.band(n1, n2, cols, 0, lip=0.036, w=0.042)
    f.band(n2, n3, cols, 1, lip=0.034, w=0.038)
    ths = [c * 360 / cols for c in range(cols)]
    f.stone.loft([[f.at(t, n3(t), -0.01) for t in ths], [f.at(t, n3(t), 0.030) for t in ths]] + [[f.at(t, z, o) for t in ths] for z, o in ((1.47, 0.012), (1.54, 0.004), (1.60, 0), (1.65, 0), (1.69, 0), (1.715, 0))], strip=0)
    front_panel(f, 0.205, 0.090, 0.060, 0.050, (RUNES["raven"], (0.24, 0.42), 0.15), foot="claw")
    for s in (1, -1):
        feathers(f, s, [36, 58, 79, 99, 118, 136, 154], top=1.08)
        # small feathers over the shoulder, two rows, shingled
        for row, (z, l, w, edges) in enumerate(((0.80, 0.20, 0.062, (42, 62, 82, 102, 122, 142)), (0.95, 0.20, 0.064, (34, 52, 72, 92, 112, 132)), (1.08, 0.18, 0.062, (44, 64, 84, 104, 124)))):
            for a in edges:
                lock(f, [f.at(s * a, z + 0.03, 0.0), f.at(s * a, z - l * 0.35, 0.085), f.at(s * (a + 1), z - l * 0.75, 0.095), f.at(s * (a + 2), z - l, 0.088)], w, 0.34, Vector((math.sin(math.radians(s * a)), -math.cos(math.radians(a)), 0.15)), row)
    # tail feathers down the back
    for a, k in ((180, 0), (169, 1), (191, 1)):
        f.stone.tube([f.at(a, 0.62, 0.02), f.at(a, 0.42, 0.075), f.at(a, 0.18, 0.115), f.at(a, 0.02, 0.150)], [0.035, 0.062, 0.070, 0.045], 6, flat=0.35, up=(0, 1, 0.1), strip=k)
    # throat hackles over the panel
    for x, z0, z1, w, y in ((0.0, 1.30, 0.70, 0.080, -0.395), (0.085, 1.28, 0.77, 0.074, -0.385), (-0.085, 1.28, 0.77, 0.074, -0.385), (0.165, 1.25, 0.86, 0.070, -0.350), (-0.165, 1.25, 0.86, 0.070, -0.350)):
        lock(f, [(x * 0.6, y + 0.16, z0), (x * 0.9, y + 0.03, z0 - (z0 - z1) * 0.38), (x, y - 0.012, z0 - (z0 - z1) * 0.72), (x * 1.05, y + 0.010, z1)], w)
    # the head: flat crown, heavy beak with a hooked tip
    head = head_loft([(0.06, 1.68, 1.40, 0.09, 0.165, 0.10, 1.54), (-0.10, 1.715, 1.38, 0.105, 0.190, 0.11, 1.54), (-0.21, 1.695, 1.39, 0.095, 0.165, 0.09, 1.53), (-0.265, 1.640, 1.415, 0.065, 0.110, 0.065, 1.515)])
    f.stone.add(head)
    f.stone.add(head_loft([(-0.20, 1.655, 1.478, 0.060, 0.095, 0.085, 1.52), (-0.30, 1.645, 1.470, 0.050, 0.078, 0.068, 1.515), (-0.42, 1.610, 1.452, 0.036, 0.058, 0.050, 1.49), (-0.52, 1.545, 1.420, 0.022, 0.036, 0.030, 1.455), (-0.575, 1.465, 1.375, 0.007, 0.012, 0.008, 1.41)]))
    f.stone.add(head_loft([(-0.18, 1.462, 1.385, 0.060, 0.080, 0.050, 1.43), (-0.32, 1.452, 1.388, 0.046, 0.058, 0.036, 1.425), (-0.45, 1.432, 1.392, 0.028, 0.034, 0.020, 1.415), (-0.51, 1.420, 1.402, 0.008, 0.010, 0.007, 1.411)]))
    for s in (1, -1):
        f.stone.tube([(s * 0.165, -0.150, 1.630), (s * 0.120, -0.255, 1.628), (s * 0.055, -0.320, 1.600)], [0.022, 0.030, 0.010], 5, flat=0.7)
        lock(f, [(s * 0.045, -0.250, 1.650), (s * 0.052, -0.320, 1.632), (s * 0.050, -0.400, 1.590)], 0.020, 0.7)          # bristles over the beak
        for z, l in ((1.45, 0.10), (1.38, 0.10)):
            lock(f, [(s * 0.13, -0.12, z + 0.05), (s * 0.19, -0.06, z), (s * 0.205, 0.02, z - l)], 0.05, 0.5, (s, 0, 0))
        lock(f, [(s * 0.06, -0.04, 1.675), (s * 0.070, 0.06, 1.672), (s * 0.075, 0.17, 1.630)], 0.040, 0.6, (0, 0, 1))          # ruffled crown
    lock(f, [(0, -0.06, 1.690), (0, 0.06, 1.695), (0, 0.19, 1.665)], 0.045, 0.6, (0, 0, 1))
    f.eye(head, 0.104, 1.572, [(-0.028, -0.014), (0.004, -0.022), (0.032, 0.002), (0.022, 0.022), (-0.006, 0.020)])
    f.export()


def stag():
    f = Figure("stag", [(0.0, 0.46, 0.38, 0.03), (0.12, 0.47, 0.385, 0.03), (0.40, 0.435, 0.355, 0.03), (0.72, 0.395, 0.325, 0.02), (0.96, 0.330, 0.290, 0.02), (1.14, 0.240, 0.235, 0.0),
                        (1.30, 0.180, 0.195, -0.03), (1.44, 0.145, 0.165, -0.05), (1.54, 0.105, 0.120, -0.05), (1.575, 0.02, 0.03, -0.05)])
    cols = 40
    e1, e2, e3, e4, e5 = tufts(0.32, cols, 0.08, 0.035), tufts(0.58, cols, 0.08, 0.045, 2), tufts(0.82, cols, 0.07, 0.065), tufts(1.02, cols, 0.05, 0.075, 2), tufts(1.20, cols, 0.03, 0.06)
    f.band(lambda th: 0.0, e1, cols, 0, lip=0.02)
    f.band(e1, e2, cols, 1)
    f.band(e2, e3, cols, 2, lip=0.030)
    f.band(e3, e4, cols, 3, lip=0.042)
    f.band(e4, e5, cols, 0, lip=0.044, w=0.042)
    f.band(e5, lambda th: 1.44, cols, 1, lip=0.036, channel=False)
    front_panel(f, 0.215, 0.105, 0.080, 0.030, (RUNES["stag"], (0.32, 0.42), 0.17), foot="hoof")
    for s in (1, -1):                                                # cloven hooves
        for dx in (-0.031, 0.031):
            f.stone.loft([[Vector((s * 0.215 + dx + x * w, -0.545 + y * d - (0.17 - z) * 0.18, z)) for x, y in ((-1, 1), (-1, -0.5), (-0.4, -1), (0.4, -1), (1, -0.5), (1, 1))] for z, w, d in ((0.0, 0.030, 0.060), (0.11, 0.025, 0.045), (0.15, 0.022, 0.035))], strip=0)
    # the mane, hanging over the panel like a beard
    for x, z0, z1, w, y in ((0.0, 1.24, 0.66, 0.092, -0.415), (0.095, 1.22, 0.74, 0.084, -0.400), (-0.095, 1.22, 0.74, 0.084, -0.400), (0.185, 1.18, 0.83, 0.078, -0.355), (-0.185, 1.18, 0.83, 0.078, -0.355),
                            (0.05, 1.27, 0.92, 0.075, -0.440), (-0.05, 1.27, 0.92, 0.075, -0.440)):
        lock(f, [(x * 0.6, y + 0.18, z0), (x * 0.9, y + 0.03, z0 - (z0 - z1) * 0.36), (x, y - 0.012, z0 - (z0 - z1) * 0.70), (x * 1.05, y + 0.012, z1)], w)
    # a long narrow head, chin tucked in
    head = head_loft([(0.04, 1.565, 1.32, 0.075, 0.125, 0.08, 1.45), (-0.11, 1.590, 1.28, 0.085, 0.145, 0.085, 1.44), (-0.21, 1.560, 1.245, 0.080, 0.130, 0.070, 1.42), (-0.30, 1.490, 1.205, 0.056, 0.092, 0.052, 1.37),
                      (-0.40, 1.405, 1.155, 0.044, 0.066, 0.042, 1.28), (-0.485, 1.325, 1.115, 0.042, 0.060, 0.042, 1.21), (-0.535, 1.265, 1.110, 0.032, 0.048, 0.032, 1.18), (-0.550, 1.225, 1.130, 0.018, 0.028, 0.018, 1.175)])
    f.stone.add(head)
    for s in (1, -1):
        f.stone.tube([(s * 0.130, -0.155, 1.515), (s * 0.098, -0.250, 1.512), (s * 0.050, -0.315, 1.465)], [0.018, 0.025, 0.010], 5, flat=0.7)       # brow
        f.stone.tube([(s * 0.026, -0.520, 1.255), (s * 0.034, -0.552, 1.235), (s * 0.030, -0.553, 1.195)], [0.008, 0.015, 0.006], 5)             # nostril
        lock(f, [(s * 0.110, -0.030, 1.500), (s * 0.215, -0.010, 1.515), (s * 0.310, 0.005, 1.485), (s * 0.375, 0.015, 1.430)], 0.052, 0.45, (0, 1, 0.3), 1)      # ears
        lock(f, [(s * 0.10, -0.12, 1.36), (s * 0.165, -0.06, 1.28), (s * 0.185, -0.02, 1.16)], 0.055, 0.55, (s, 0, 0))
        # antlers: a broad beam with light running up it, and tines
        root = Vector((s * 0.062, -0.075, 1.560))
        f.stone.tube([root + Vector((0, 0, -0.02)), root + Vector((s * 0.010, 0, 0.018)), root + Vector((s * 0.018, 0, 0.040))], [0.050, 0.056, 0.040], 7)     # burr
        beam = spline([root, (s * 0.165, -0.020, 1.655), (s * 0.325, 0.030, 1.715), (s * 0.455, 0.000, 1.815), (s * 0.490, -0.055, 1.960)], 11)
        grooved(f, beam, [0.040, 0.039, 0.038, 0.037, 0.036, 0.034, 0.032, 0.029, 0.025, 0.019, 0.008], (0, -1, 0.25))
        for i, tip, bend in ((1, (0.130, -0.260, 1.700), (0.110, -0.190, 1.615)), (4, (0.250, -0.090, 1.930), (0.225, -0.030, 1.810)), (6, (0.365, -0.060, 1.985), (0.350, 0.000, 1.880)), (8, (0.585, 0.030, 1.920), (0.530, 0.030, 1.850))):
            b, t = Vector((s * bend[0], *bend[1:])), Vector((s * tip[0], *tip[1:]))
            f.stone.tube(spline([beam[i], b, t], 5), [0.030, 0.028, 0.023, 0.015, 0.003], 6)
    f.eye(head, 0.088, 1.462, [(-0.030, -0.014), (0.004, -0.016), (0.030, 0.008), (0.006, 0.016), (-0.018, 0.008)])
    f.export()


def bear():
    f = Figure("bear", [(0.0, 0.52, 0.41, 0.04), (0.12, 0.535, 0.42, 0.04), (0.42, 0.52, 0.40, 0.04), (0.72, 0.505, 0.385, 0.04), (0.98, 0.480, 0.355, 0.03), (1.14, 0.415, 0.320, 0.02),
                        (1.26, 0.320, 0.285, 0.0), (1.42, 0.245, 0.250, 0.0), (1.56, 0.190, 0.200, 0.0), (1.64, 0.10, 0.11, 0.0), (1.665, 0.02, 0.03, 0.0)])
    cols = 40
    e1, e2, e3, e4 = tufts(0.34, cols, 0.07, 0.075), tufts(0.62, cols, 0.07, 0.085, 2), tufts(0.90, cols, 0.06, 0.09), tufts(1.13, cols, 0.03, 0.09, 2)
    f.band(lambda th: 0.0, e1, cols, 0, lip=0.02)
    f.band(e1, e2, cols, 1, lip=0.030)
    f.band(e2, e3, cols, 2, lip=0.034)
    f.band(e3, e4, cols, 3, lip=0.040)
    ths = [c * 360 / cols for c in range(cols)]
    f.stone.loft([[f.at(t, e4(t), -0.01) for t in ths], [f.at(t, e4(t), 0.060) for t in ths]] + [[f.at(t, z, o) for t in ths] for z, o in ((1.26, 0.045), (1.40, 0.018), (1.52, 0.006), (1.60, 0), (1.64, 0), (1.665, 0))], strip=0)
    front_panel(f, 0.265, 0.155, 0.080, 0.090, (RUNES["bear"], (0.24, 0.35), 0.135))
    for s in (1, -1):
        for dx in (-0.052, -0.017, 0.018, 0.053):                    # hind claws
            f.stone.tube([(s * 0.265 + dx, -0.590, 0.050), (s * 0.265 + dx, -0.635, 0.040), (s * 0.265 + dx, -0.660, 0.006)], [0.018, 0.014, 0.003], 4)
        # the arms come round and the paws lie on top of the rune panel
        arm = spline([(s * 0.300, 0.060, 1.120), (s * 0.455, -0.110, 1.020), (s * 0.425, -0.330, 0.860), (s * 0.270, -0.450, 0.790), (s * 0.155, -0.485, 0.755)], 9)
        f.stone.tube(arm, [0.090, 0.135, 0.152, 0.145, 0.133, 0.120, 0.107, 0.098, 0.080], 9, strip=3)
        for k, (i, dz) in enumerate(((2, -0.20), (3, -0.21), (4, -0.20), (5, -0.17))):   # shaggy fur under the arm
            p = arm[i]
            o = Vector((p.x, p.y, 0)).normalized()
            lock(f, [p + o * 0.10 + Vector((0, 0, 0.04)), p + o * 0.135 + Vector((0, 0, -0.07)), p + o * 0.09 + Vector((0, 0, dz))], 0.070, 0.5, o, k)
        for k in range(4):                                           # toes and long claws
            x = 0.085 + 0.047 * k
            y = -0.560 + 0.012 * k
            f.stone.tube([(s * x, y + 0.08, 0.775), (s * x, y, 0.752), (s * x, y + 0.004, 0.705)], [0.030, 0.034, 0.022], 6)
            f.stone.tube([(s * x, y - 0.012, 0.722), (s * (x - 0.004), y - 0.034, 0.670), (s * (x - 0.010), y - 0.012, 0.595)], [0.017, 0.013, 0.002], 5, strip=0)
    # chest fur between the arms
    for x, z0, z1, w, y in ((0.0, 1.22, 0.80, 0.105, -0.425), (0.115, 1.22, 0.86, 0.095, -0.410), (-0.115, 1.22, 0.86, 0.095, -0.410), (0.225, 1.20, 0.93, 0.085, -0.365), (-0.225, 1.20, 0.93, 0.085, -0.365)):
        lock(f, [(x * 0.75, y + 0.18, z0), (x * 0.95, y + 0.03, z0 - (z0 - z1) * 0.4), (x, y - 0.005, z0 - (z0 - z1) * 0.72), (x * 1.02, y + 0.010, z1)], w)
    # a broad flat head, short deep muzzle, jaws apart
    head = head_loft([(0.05, 1.640, 1.26, 0.135, 0.215, 0.12, 1.42), (-0.14, 1.665, 1.23, 0.145, 0.240, 0.125, 1.41), (-0.265, 1.625, 1.255, 0.130, 0.205, 0.105, 1.41), (-0.325, 1.530, 1.290, 0.085, 0.140, 0.090, 1.385),
                      (-0.40, 1.485, 1.290, 0.084, 0.128, 0.100, 1.375), (-0.485, 1.470, 1.292, 0.078, 0.118, 0.092, 1.370), (-0.530, 1.435, 1.310, 0.056, 0.088, 0.066, 1.365)])
    f.stone.add(head)
    f.stone.add(head_loft([(-0.14, 1.262, 1.13, 0.11, 0.135, 0.08, 1.20), (-0.32, 1.240, 1.125, 0.088, 0.112, 0.070, 1.185), (-0.42, 1.222, 1.130, 0.074, 0.094, 0.060, 1.180), (-0.48, 1.212, 1.150, 0.048, 0.064, 0.040, 1.185)]))
    f.stone.loft([[Vector((x * k, y, 1.420 + z * k)) for x, z in ((-0.050, 0.022), (-0.036, -0.028), (0, -0.044), (0.036, -0.028), (0.050, 0.022), (0, 0.030))] for y, k in ((-0.490, 1.0), (-0.550, 1.15), (-0.566, 0.8))])
    for s in (1, -1):
        for x, y, z0, z1, r_ in ((0.058, -0.505, 1.325, 1.232, 0.017), (0.076, -0.430, 1.310, 1.262, 0.012), (0.024, -0.525, 1.320, 1.285, 0.010)):
            f.stone.tube([(s * x, y, z0), (s * x, y - 0.004, z1)], [r_, 0.002], 5, strip=0)
        f.stone.tube([(s * 0.044, -0.465, 1.205), (s * 0.046, -0.475, 1.292)], [0.015, 0.002], 5, strip=0)
        # round ears, hollow in front
        c = Vector((s * 0.178, -0.030, 1.600))
        o = Vector((s * 0.35, -1, 0.15)).normalized()
        a, b = o.cross(Vector((0, 0, 1))).normalized(), Vector((s * 0.22, 0, 1)).normalized()
        ring = lambda q, d: [c + (a * math.cos(k * math.tau / 10) + b * math.sin(k * math.tau / 10)) * q + o * d for k in range(10)]
        f.stone.loft([ring(0.058, -0.050), ring(0.070, -0.012), ring(0.071, 0.012), ring(0.050, 0.018), ring(0.038, -0.002)], strip=1)
        f.stone.tube([(s * 0.185, -0.215, 1.560), (s * 0.115, -0.315, 1.552), (s * 0.045, -0.360, 1.505)], [0.026, 0.036, 0.014], 5, flat=0.7)
        for z, y, l in ((1.42, -0.17, 0.13), (1.31, -0.18, 0.14), (1.21, -0.17, 0.13)):
            lock(f, [(s * 0.15, y, z + 0.04), (s * 0.240, y + 0.02, z), (s * 0.275, y + 0.08, z - l)], 0.065, 0.55, (s, 0, 0))
    f.eye(head, 0.098, 1.487, [(-0.030, -0.010), (0.002, -0.017), (0.032, 0.006), (0.006, 0.016)])
    f.export()


def serpent():
    """The sea serpent of the game's oceans: webbed fins on long spines, a mouth full of needles, pale dots down its sides. Coiled round a rune stone."""
    f = Figure("serpent", [(0.0, 0.40, 0.38, 0.10), (0.5, 0.33, 0.31, 0.10), (0.92, 0.22, 0.20, 0.10)])
    CY, z0, z1, a0, turns = 0.095, 0.06, 0.96, 40, 4.31
    last = a0 + 360 * turns                                          # ends behind, moving across the back
    pitch = (z1 - z0) / turns
    u_of = lambda a: (a - a0) / (360 * turns)
    girth = lambda a: 0.146 - 0.018 * u_of(a)
    bow = lambda a: 0.375 - 0.165 * u_of(a) ** 1.2
    out = lambda a: Vector((math.sin(math.radians(a)), -math.cos(math.radians(a)), 0))
    mid = lambda a: Vector((0, CY, z0 + (z1 - z0) * u_of(a))) + out(a) * bow(a)

    coil = [mid(a0 + 18 * i) for i in range(int(360 * turns / 18) + 1)]
    neck = spline([coil[-1], (0.0, 0.235, 1.085), (-0.012, 0.175, 1.235), (0, 0.085, 1.370), (0, 0.0, 1.470)], 14)
    path, rad = [], []
    for i, p in enumerate(coil):
        k = min(1.0, 0.10 + 0.90 * (i / 18) ** 0.8)                  # the tail tapers in from the front
        q = Vector((p.x, p.y, p.z - 0.0))
        path.append(q)
        rad.append(girth(a0 + 18 * i) * k)
    for i, p in enumerate(neck[1:]):
        path.append(p)
        rad.append(0.130 - 0.012 * math.sin(math.pi * i / 12) + 0.012 * (i / 12))
    # overlapping rings of scale: every ring starts wide and ends under the next
    pts, rr = [], []
    for i in range(len(path) - 1):
        d = path[i + 1] - path[i]
        pts += [path[i], path[i] + d * 0.90]
        rr += [rad[i] * 0.955, rad[i] * 1.045]
    f.stone.tube(pts, rr, 10, strip=1)
    f.stone.loft([[f.at(t, z, -0.02) for t in range(0, 360, 30)] for z in (0.0, 0.5, 0.92)])
    # light in the valley between one coil and the next
    full = lambda i: (path[i], rad[i])
    for geo, lift, m in ((f.glow, 0.020, GLOW), (f.plug, 0.031, ODEN)):
        rail = []
        for i in range(4, len(coil) - 20):
            (p, g0), (q, g1) = full(i), full(i + 20)                 # the coil here and the one above it
            half, g = (q.z - p.z) / 2, min(g0, g1)
            if g <= half + 0.004:
                continue
            o = out(a0 + 18 * i)
            c = (p + q) / 2 + o * (math.sqrt(g * g - half * half) + lift)
            up = max(0.004, half - math.sqrt(max(0, g * g - (math.sqrt(g * g - half * half) + lift) ** 2)) + 0.006) * min(1, 0.25 + len(rail) / 6)
            rail.append((c - Vector((0, 0, up)), c + Vector((0, 0, up))))
        for (l0, h0), (l1, h1) in zip(rail, rail[1:]):
            geo.face([l0, l1, h1, h0], m)
    # pale dots along the upper flank and spikes on the ridge
    for i in range(20, len(coil) - 2, 2):
        a = a0 + 18 * i
        d = (out(a) + Vector((0, 0, 0.42))).normalized()
        bead(f, mid(a) + d * girth(a) * 1.02, 0.017, d)
    front_panel(f, 0.175, 0.085, 0.050, 0.0, (RUNES["serpent"], (0.26, 0.46), 0.12), z_top=0.80, foot="stone")
    f.stone.loft([[Vector((x, y, z)) for x, y in ((-0.21 * k, -0.36), (0.21 * k, -0.36), (0.21 * k, -0.10), (-0.21 * k, -0.10))] for z, k in ((0.78, 1.0), (0.86, 0.62), (0.90, 0.15))], strip=0)

    # neck: dots, belly plates and the tall webbed fin down its back
    side = Vector((1, 0, 0))
    spine = []
    for i in range(2, 14):
        p = neck[i]
        t = (neck[min(i + 1, 13)] - neck[i - 1]).normalized()
        front = side.cross(t).normalized()
        front = front if front.y < 0 else -front
        q = rad[len(coil) - 1 + i]
        if i % 2 == 0:
            for s in (1, -1):
                d = (side * s - front * 0.15).normalized()
                bead(f, p + d * q * 1.03, 0.018, d)
        if i in (3, 5, 7, 9, 11, 13):
            h = {3: 0.10, 5: 0.16, 7: 0.21, 9: 0.23, 11: 0.21, 13: 0.17}[i]
            b = -front
            spine.append([p + b * q * 0.75, p + b * (q + h * 0.55) + Vector((0, 0, 0.02)), p + b * (q + h) + Vector((0, 0, 0.07))])
        if i < 12:
            w = q * 0.62
            f.stone.loft([[p + front * (q * o) + side * x * w * k + t * dz for x in (-1, -0.4, 0.4, 1)] + [p + front * q * 0.6 + side * x * w * k + t * dz for x in (1, -1)] for dz, o, k in ((-0.026, 1.13, 0.96), (-0.008, 1.16, 1.0), (0.030, 1.04, 0.92))], strip=i, seam=0.3)
    web_fin(f, spine)

    # the head: deep and blunt, mouth wide open
    upper = head_loft([(0.10, 1.600, 1.390, 0.075, 0.125, 0.09, 1.49), (-0.03, 1.660, 1.420, 0.095, 0.165, 0.125, 1.52), (-0.16, 1.690, 1.465, 0.095, 0.172, 0.130, 1.555), (-0.29, 1.695, 1.510, 0.080, 0.150, 0.115, 1.585),
                       (-0.40, 1.685, 1.548, 0.064, 0.120, 0.095, 1.605), (-0.485, 1.660, 1.575, 0.045, 0.082, 0.062, 1.612), (-0.515, 1.635, 1.590, 0.020, 0.040, 0.030, 1.612)])
    f.stone.add(upper)
    f.stone.add(head_loft([(0.06, 1.480, 1.330, 0.09, 0.125, 0.08, 1.41), (-0.08, 1.420, 1.260, 0.125, 0.150, 0.090, 1.345), (-0.20, 1.350, 1.195, 0.118, 0.138, 0.080, 1.280), (-0.31, 1.280, 1.145, 0.092, 0.108, 0.062, 1.215), (-0.385, 1.235, 1.130, 0.050, 0.062, 0.036, 1.185)]))
    f.stone.tube([(0, -0.02, 1.425), (0, -0.14, 1.415), (0, -0.25, 1.375), (0, -0.330, 1.370)], [0.045, 0.045, 0.034, 0.006], 6, flat=0.5)                                  # tongue
    for s in (1, -1):
        for k, (y, z, x, l) in enumerate(((-0.475, 1.590, 0.050, 0.150), (-0.420, 1.562, 0.088, 0.175), (-0.345, 1.540, 0.108, 0.135), (-0.270, 1.515, 0.122, 0.110), (-0.195, 1.492, 0.130, 0.085))):
            f.stone.tube([(s * x, y, z), (s * (x + 0.012), y - 0.022, z - l * 0.55), (s * (x + 0.004), y - 0.012, z - l)], [0.014, 0.010, 0.0015], 5, strip=0)
        for k, (y, z, x, l) in enumerate(((-0.370, 1.225, 0.038, 0.165), (-0.310, 1.268, 0.080, 0.150), (-0.240, 1.312, 0.104, 0.115), (-0.170, 1.355, 0.118, 0.085))):
            f.stone.tube([(s * x, y, z), (s * (x + 0.016), y - 0.030, z + l * 0.5), (s * (x + 0.008), y - 0.026, z + l)], [0.014, 0.010, 0.0015], 5, strip=0)
        f.stone.tube([(s * 0.150, -0.120, 1.655), (s * 0.120, -0.265, 1.690), (s * 0.055, -0.390, 1.690)], [0.024, 0.030, 0.012], 5, flat=0.7)                             # brow
        # the fan of fin behind the jaw
        root = Vector((s * 0.125, 0.045, 1.440))
        tips = [(0.330, 0.050, 1.755), (0.445, 0.090, 1.600), (0.470, 0.110, 1.410), (0.390, 0.110, 1.235)]
        fan = []
        for k, t in enumerate(tips):
            tip = Vector((s * t[0], t[1], t[2]))
            r0 = root + Vector((s * 0.012 * (1 - abs(k - 1.5)), 0, 0.055 - 0.036 * k))
            fan.append([r0, r0.lerp(tip, 0.55) + Vector((0, 0.035, 0.015)), tip])
        web_fin(f, fan, dip=0.24, r=0.016)
        for y, z, l in ((-0.02, 1.330, 0.13), (-0.13, 1.250, 0.11)):          # barbels with a drop of light
            b = spline([(s * 0.10, y, z), (s * 0.165, y - 0.01, z - l * 0.6), (s * 0.190, y - 0.03, z - l)], 5)
            f.stone.tube(b, [0.013, 0.011, 0.009, 0.007, 0.006], 5)
            bead(f, b[-1] + Vector((0, -0.004, 0)), 0.018, (s * 0.5, -1, 0.1))
    for s in (1, -1):
        bead(f, (s * 0.128, -0.255, 1.612), 0.030, (s * 0.72, -0.60, 0.30))
    web_fin(f, [[(0, -0.24, 1.665), (0, -0.215, 1.765), (0, -0.175, 1.825)], [(0, -0.10, 1.665), (0, -0.045, 1.795), (0, 0.010, 1.870)], [(0, 0.03, 1.610), (0, 0.110, 1.720), (0, 0.185, 1.780)], spine[-1]], dip=0.24)
    f.export()


# ---- bases ------------------------------------------------------------------------------------------------------------------

def ngon(r, z, n=8, turn=22.5):
    """Corner points; r = distance to the flat sides."""
    k = r / math.cos(math.pi / n)
    return [Vector((k * math.sin(math.radians(turn + i * 360 / n)), -k * math.cos(math.radians(turn + i * 360 / n)), z)) for i in range(n)]


class Base:
    def __init__(self, tier):
        self.tier, self.parts = tier, []

    def add(self, group, geo, carving=None, out=None, smooth=30):
        ob = geo.object("stone_" + group, smooth)
        self.parts.append(ob)
        if carving:
            carving.apply(ob)
            for kind, g in (("glow", carving.glow), ("plug", carving.plug)):
                o = sheet(g, f"{kind}_{group}")
                fix_facing(o, out)
                self.parts.append(o)

    def step(self, group, r, z0, z1, mat, groove=None, bevel=0.03, ring=False, spokes=None):
        """One octagonal step. groove = width of the lit line round its side; ring = the capture ring on top."""
        g = Geo().loft([ngon(r, z0), ngon(r - 0.004, z1 - bevel), ngon(r - bevel, z1)], mat)
        c = Carving()
        if groove:
            zc = (z0 + z1 - bevel) / 2
            pts = ngon(r - 0.002, zc)
            c.line([(p, Vector((p.x, p.y, 0)).normalized()) for p in pts], groove, closed=True, mat=mat)
        up = Vector((0, 0, 1))
        for a, r0, r1 in spokes or ():
            d = Vector((math.sin(math.radians(a)), -math.cos(math.radians(a)), 0))
            c.line([(d * r0 + up * z1, up), (d * r1 + up * z1, up)], 0.036, mat=mat, depth=FLAT)
        if ring:
            self.ring(g, c, z1, mat, group)
        else:
            self.add(group, g, c if c.cut.f else None, lambda p: up if p.z > z1 - bevel * 0.9 and Vector((p.x, p.y, 0)).length < r - bevel * 1.5 else Vector((p.x, p.y, 0)))

    def ring(self, geo, c, z, mat, group, r0=0.635, r1=0.785):
        """Twelve rune segments between two lines, each its own part, so a capture can sweep round. Segment 0 at 12 o'clock (-Y), clockwise from above."""
        up = Vector((0, 0, 1))
        cut = Carving()
        cut.cut.add(c.cut)
        for k in range(12):
            seg = Carving()
            # Unity x = -Blender x: clockwise in the game is towards -X here
            at = lambda r, deg: Vector((-r * math.sin(math.radians(k * 30 + deg)), -r * math.cos(math.radians(k * 30 + deg)), z))
            for r, w in ((r0, 0.034), (r1, 0.034)):
                seg.line([(at(r, a), up) for a in (-13.2, -6.6, 0, 6.6, 13.2)], w, mat=mat, depth=FLAT)
            d = at(1, 0) - Vector((0, 0, z))
            glyph(seg, FUTHARK[k], at(r0 + 0.028, 0), up.cross(d) * -1, d, (0.13, r1 - r0 - 0.056), 0.024, mat, depth=FLAT)
            for kind, gg in (("rune", seg.glow), ("runeplug", seg.plug)):
                o = sheet(gg, f"{kind}_{k}")
                fix_facing(o, lambda p: up)
                self.parts.append(o)
            cut.cut.add(seg.cut)
        cut.glow, cut.plug = c.glow, c.plug
        self.add(group, geo, cut if cut.glow.f else None, lambda p: up if Vector((p.x, p.y, 0)).length < 1.0 - 0.1 * (self.tier == 1) and p.z > z - 0.05 else Vector((p.x, p.y, 0)))
        if not cut.glow.f:
            cut.apply(self.parts[-1])

    def export(self):
        write(self.parts, f"base_{self.tier}")


def rock(g, rng, x, y, z, r, mat):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    sq = Vector((rng.uniform(0.85, 1.25), rng.uniform(0.85, 1.25), rng.uniform(0.65, 0.95)))
    for v in bm.verts:
        v.co = Vector([v.co[i] * sq[i] * rng.uniform(0.82, 1.12) for i in range(3)]) + Vector((x, y, z))
    for f in bm.faces:
        g.face([v.co.copy() for v in f.verts], mat)
    bm.free()


def polar(a, r, z=0.0):
    return Vector((r * math.sin(math.radians(a)), -r * math.cos(math.radians(a)), z))


def base_1():
    """Tier 1, a fresh claim: a rough stone slab in a ring of fieldstones, four sharpened stakes."""
    b, rng = Base(1), random.Random(7)
    b.step("step0", 0.90, 0.0, TOPS[1], STONE, bevel=0.04, ring=True, spokes=[(a, 0.80, 0.98) for a in (45, 135, 225, 315)])
    g = Geo()
    for i in range(26):
        a = i * 360 / 26 + rng.uniform(-4, 4)
        if min(abs((a - q + 180) % 360 - 180) for q in (45, 135, 225, 315)) < 7:
            continue
        rock(g, rng, *polar(a, 1.02 + rng.uniform(-0.02, 0.04), rng.uniform(0.03, 0.07)), rng.uniform(0.09, 0.145), STONE)
    b.add("rocks", g, smooth=20)
    for k, a in enumerate((45, 135, 225, 315)):
        d = polar(a, 1)
        side = Vector((0, 0, 1)).cross(d)
        lean = d * 0.05
        base = d * 1.03
        ring = lambda z, r: [base + lean * z / 0.6 + Vector((0, 0, z)) + (d * math.cos(t) + side * math.sin(t)) * r for t in [math.radians(22.5 + 45 * i) for i in range(8)]]
        s = Geo().loft([ring(-0.02, 0.080), ring(0.50, 0.072), ring(0.66, 0.008)], WOOD)
        c = Carving()
        face = 0.076 * math.cos(math.radians(22.5))
        c.line([(base + lean * z / 0.6 + Vector((0, 0, z)) + d * face, d) for z in (0.10, 0.27, 0.44)], 0.032, mat=WOOD)
        b.add(f"post{k}", s, c, lambda p, d=d: d)
        w = Geo().loft([ring(0.475, 0.081), ring(0.515, 0.081)], METAL)
        b.add(f"cap{k}", w)
    b.export()


def base_2():
    """Tier 2, a stronghold: two dressed stone steps bound in iron, four rune stones."""
    b = Base(2)
    b.step("step0", 1.26, 0.0, 0.19, STONE, groove=0.036)
    b.step("step1", 0.94, 0.17, TOPS[2], STONE, bevel=0.03, ring=True)
    g = Geo()
    for i in range(8):                                               # iron straps over the corners of both steps
        a = 22.5 + i * 45
        for r, z0, z1 in ((1.26, -0.0, 0.19), (0.94, 0.17, TOPS[2])):
            k = r / math.cos(math.pi / 8)
            e = polar(a, k)
            for s in (1, -1):
                t = (polar(a + s * 45, k) - e).normalized()
                n = polar(a + s * 22.5, 1)
                p = [e + n * 0.012, e + t * 0.10 + n * 0.012]
                q = [e - n * 0.03, e + t * 0.10 - n * 0.03]
                g.loft([[Vector((v.x, v.y, z)) for v in (p[0], p[1], q[1], q[0])] for z in (z0, z1 + 0.008)], METAL)
    b.add("cap4", g)
    for k, a in enumerate((45, 135, 225, 315)):
        d, up = polar(a, 1), Vector((0, 0, 1))
        side = up.cross(d)
        base = d * 1.09
        sq = lambda z, h: [base + Vector((0, 0, z)) + d * x * h + side * y * h for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        s = Geo().loft([sq(0.12, 0.150), sq(0.30, 0.150), sq(0.33, 0.122), sq(1.02, 0.098), sq(1.13, 0.05)], STONE)
        c = Carving()
        for sgn, name in ((1, ("tiwaz", "algiz", "othala", "sowilo")[k]),):
            lean = (up * 0.69 - d * sgn * 0.024).normalized()
            o = base + d * sgn * (0.122 - 0.024 * 0.11 / 0.69) + up * 0.44
            glyph(c, RUNES[name], o, side * sgn, lean, (0.13, 0.34), 0.026, STONE)
            c.line([(o + side * sgn * x + lean * -0.055, d * sgn) for x in (-0.07, 0.07)], 0.022, mat=STONE)
            c.line([(o + side * sgn * x + lean * 0.405, d * sgn) for x in (-0.06, 0.06)], 0.022, mat=STONE)
        b.add(f"post{k}", s, c, lambda p, d=d: d)
        i = Geo().loft([sq(0.955, 0.113), sq(1.015, 0.111)], METAL)
        i.loft([sq(0.285, 0.160), sq(0.325, 0.160)], METAL)
        b.add(f"cap{k}", i)
    b.export()


def base_3():
    """Tier 3, a seat of power: three black marble steps, four great tusks curving over the figure, crystals floating between their tips."""
    b = Base(3)
    b.step("step0", 1.56, 0.0, 0.20, MARBLE, groove=0.040)
    b.step("step1", 1.26, 0.18, 0.39, MARBLE, groove=0.040)
    b.step("step2", 0.96, 0.37, TOPS[3], MARBLE, bevel=0.03, ring=True)
    g = Geo()
    for r, z in ((1.56, 0.20), (1.26, 0.39)):                        # metal edging on the lower steps
        o, i = ngon(r + 0.012, z - 0.035), ngon(r + 0.012, z + 0.006)
        ii, oo = ngon(r - 0.06, z + 0.006), ngon(r - 0.06, z - 0.035)
        for q in range(8):
            n = (q + 1) % 8
            for a, c in ((o, i), (i, ii), (ii, oo)):
                g.face([a[q], a[n], c[n], c[q]], METAL)
    b.add("cap4", g)
    for k, a in enumerate((45, 135, 225, 315)):
        d, up = polar(a, 1), Vector((0, 0, 1))
        side = up.cross(d)
        curve = [(1.38, 0.16, 0.150), (1.47, 0.48, 0.140), (1.51, 0.85, 0.122), (1.46, 1.25, 0.102), (1.33, 1.62, 0.078), (1.13, 1.93, 0.050), (0.94, 2.12, 0.010)]
        pts = [(d * r + up * z, w) for r, z, w in curve]
        rings, outs = [], []
        for i, (p, w) in enumerate(pts):
            t = (pts[min(i + 1, len(pts) - 1)][0] - pts[max(i - 1, 0)][0]).normalized()
            n = side.cross(t).normalized()
            n = n if n.dot(d) > 0 or i > 4 else -n
            outs.append(n)
            rings.append([p + side * x * w * 0.8 + n * y * w for x, y in ((-1, -0.55), (-0.62, -1), (0.62, -1), (1, -0.55), (1, 0.55), (0.62, 1), (-0.62, 1), (-1, 0.55))])
        s = Geo().loft(rings, MARBLE)
        c = Carving()
        c.line([(pts[i][0] + outs[i] * pts[i][1], outs[i]) for i in range(1, 6)], 0.034, mat=MARBLE)               # a line up the back
        c.line([(pts[i][0] - outs[i] * pts[i][1], -outs[i]) for i in range(1, 6)], 0.034, mat=MARBLE)              # and one facing the figure
        for i in (2, 3):                                                                                            # branches, like rune strokes
            p, w = pts[i]
            t = (pts[i + 1][0] - p).normalized()
            for sg in (1, -1):
                q0, q1 = p + outs[i] * w, p + outs[i] * w + side * sg * w * 0.52 + t * w * 0.9
                c.line([(q0, outs[i]), (q1, outs[i])], 0.026, mat=MARBLE)
        ctr = [q[0] for q in pts]
        out = lambda p, ctr=ctr: p - min(((a.lerp(b_, u / 6)) for a, b_ in zip(ctr, ctr[1:]) for u in range(7)), key=lambda m: (m - p).length)
        b.add(f"post{k}", s, c, out)
        col = Geo()
        for i, f0, f1, grow in ((0, 0.10, 0.55, 1.16), (4, -0.12, 0.12, 1.20)):
            mk = lambda f_: [rings[i][q].lerp(rings[i + 1][q], f_) if f_ >= 0 else rings[i][q].lerp(rings[i - 1][q], -f_) for q in range(8)]
            band = []
            for f_ in (f0, f1):
                r = mk(f_)
                m = sum(r, Vector()) / 8
                band.append([m + (v - m) * grow for v in r])
            col.loft(band, METAL)
        b.add(f"cap{k}", col)
    for k in range(4):
        p = polar(90 * k, 0.95, 2.62)
        g = Geo()
        r = [Vector((0.075 * math.cos(q * math.pi / 2), 0.075 * math.sin(q * math.pi / 2), 0)) for q in range(4)]
        for q in range(4):
            g.face([r[q], r[(q + 1) % 4], (0, 0, 0.17)], GLOW)
            g.face([r[(q + 1) % 4], r[q], (0, 0, -0.17)], GLOW)
        o = g.object(f"halo_{k}", 10)
        o.location = p
        b.parts.append(o)
    b.export()


def write(parts, name):
    for o in D.objects:
        o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
                              export_materials="EXPORT", export_image_format="NONE", export_cameras=False, export_lights=False)
    tris = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in parts}
    pts = [o.location + v.co for o in parts for v in o.data.vertices]
    print(f"KIT {name}: {os.path.getsize(path) // 1024} KB, {sum(tris.values())} tris, {len(parts)} parts, height {max(p.z for p in pts):.2f}, "
          f"x {min(p.x for p in pts):.2f}..{max(p.x for p in pts):.2f}, y {min(p.y for p in pts):.2f}..{max(p.y for p in pts):.2f}")


for what in ONLY:
    reset()
    globals()[what]()
