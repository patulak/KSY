"""Procedural (self-made) 3D models for the training examples – Blender only, imported by render_training_examples.py.

These fill the gaps where no public-domain (CC0) model of an item exists. They are our own work and are
released as CC0 together with the renders.

Every builder takes a variant number (0-3), creates the model in the current scene at the origin and returns
one joined mesh object. Units are metres and real-world proportions; the long axis is X and the model lies
flat (thinnest along Z), except buckets which stand upright along Z. render_training_examples.py then rotates
and scales the model to match the pose and size of the item in its test scene.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

# ----------------------------------------------------------------------------------------------- materials
_PALETTE = {
    "steel": ((0.62, 0.63, 0.65), 1.0, 0.25),
    "dark_steel": ((0.25, 0.26, 0.28), 1.0, 0.35),
    "galvanized": ((0.55, 0.57, 0.58), 0.9, 0.45),
    "chrome": ((0.8, 0.8, 0.82), 1.0, 0.1),
    "wood": ((0.45, 0.28, 0.14), 0.0, 0.6),
    "light_wood": ((0.72, 0.55, 0.34), 0.0, 0.55),
    "straw": ((0.78, 0.62, 0.32), 0.0, 0.8),
    "black": ((0.02, 0.02, 0.02), 0.0, 0.5),
    "white": ((0.85, 0.85, 0.83), 0.0, 0.4),
    "red": ((0.6, 0.04, 0.03), 0.0, 0.4),
    "blue": ((0.03, 0.12, 0.5), 0.0, 0.4),
    "light_blue": ((0.35, 0.6, 0.8), 0.0, 0.3),
    "green": ((0.05, 0.35, 0.1), 0.0, 0.45),
    "yellow": ((0.85, 0.7, 0.03), 0.0, 0.4),
    "orange": ((0.85, 0.3, 0.03), 0.0, 0.45),
    "gray_plastic": ((0.35, 0.35, 0.36), 0.0, 0.5),
    "rubber": ((0.04, 0.04, 0.04), 0.0, 0.85),
    "felt": ((0.08, 0.08, 0.1), 0.0, 0.9),
}


def mat(name: str):
    m = bpy.data.materials.get("tm_" + name)
    if m:
        return m
    color, metallic, roughness = _PALETTE[name]
    m = bpy.data.materials.new("tm_" + name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return m


# ----------------------------------------------------------------------------------------------- helpers
def _active():
    return bpy.context.view_layer.objects.active


def _set_mat(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)
    return obj


def _smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def _apply_all(obj):
    """Apply transforms and modifiers so objects can be joined."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.type != "MESH" or obj.modifiers:
        bpy.ops.object.convert(target="MESH")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return _active()


def join(objs, name):
    objs = [_apply_all(o) for o in objs]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    obj = _active()
    obj.name = name
    return obj


def cyl(r, length, material, x0=0.0, y=0.0, z=0.0, r2=None, verts=32, axis="X"):
    """Cylinder (or cone when r2 is given) along X from x0 to x0+length (or along Y/Z)."""
    rot = {"X": (0, math.pi / 2, 0), "Y": (-math.pi / 2, 0, 0), "Z": (0, 0, 0)}[axis]
    mid = x0 + length / 2
    loc = {"X": (mid, y, z), "Y": (y, mid, z), "Z": (y, z, mid)}[axis] if axis != "X" else (mid, y, z)
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r if r2 is None else r2, depth=length,
                                    location=loc, rotation=rot)
    return _smooth(_set_mat(_active(), material))


def box(sx, sy, sz, loc, material, bevel=0.0, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = _active()
    o.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        m = o.modifiers.new("bevel", "BEVEL")
        m.width, m.segments = bevel, 3
    return _set_mat(o, material)


def sphere(r, loc, material, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=32, ring_count=16)
    o = _active()
    o.scale = scale
    return _smooth(_set_mat(o, material))


def tube(points, r, material, closed=False, r_end=None):
    """Round wire / rod along a polyline of 3D points (optionally tapering to r_end)."""
    cu = bpy.data.curves.new("tube", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = r, 4, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for i, p in enumerate(points):
        sp.points[i].co = (*p, 1)
        if r_end is not None:
            sp.points[i].radius = 1 + (r_end / r - 1) * i / (len(points) - 1)
    sp.use_cyclic_u = closed
    o = bpy.data.objects.new("tube", cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(material)
    return o


def flat(points2d, thickness, material, z=0.0, bevel=0.0, holes=()):
    """Flat solid plate from a closed 2D outline (XY) with optional holes, thickness along Z, centred on z."""
    cu = bpy.data.curves.new("flat", "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    cu.extrude = thickness / 2
    if bevel:
        cu.bevel_depth, cu.bevel_resolution = bevel, 2
    for outline in (points2d, *holes):
        sp = cu.splines.new("POLY")
        sp.points.add(len(outline) - 1)
        for i, (x, y) in enumerate(outline):
            sp.points[i].co = (x, y, 0, 1)
        sp.use_cyclic_u = True
    o = bpy.data.objects.new("flat", cu)
    o.location.z = z
    bpy.context.collection.objects.link(o)
    o.data.materials.append(material)
    return o


def lathe(profile, material, axis="Z", segments=48, thickness=0.0, cap_start=True):
    """Surface of revolution: profile = [(position along axis, radius), ...]; open shell + optional solidify."""
    bm = bmesh.new()
    rings = []
    for h, r in profile:
        ring = []
        for k in range(segments):
            a = 2 * math.pi * k / segments
            c, s = r * math.cos(a), r * math.sin(a)
            ring.append(bm.verts.new((c, s, h) if axis == "Z" else (h, c, s)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(segments):
            bm.faces.new((r0[k], r0[(k + 1) % segments], r1[(k + 1) % segments], r1[k]))
    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    me = bpy.data.meshes.new("lathe")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("lathe", me)
    bpy.context.collection.objects.link(o)
    _smooth(_set_mat(o, material))
    if thickness:
        m = o.modifiers.new("solid", "SOLIDIFY")
        m.thickness = thickness
    return o


def boolean_cut(target, cutter):
    m = target.modifiers.new("cut", "BOOLEAN")
    m.operation, m.object, m.solver = "DIFFERENCE", cutter, "EXACT"
    target = _apply_all(target)
    bpy.data.objects.remove(cutter)
    return target


def rounded_rect(lx, ly, r, x0=0.0, n=6):
    """Outline of a rectangle [x0, x0+lx] x [-ly/2, ly/2] with corner radius r."""
    pts = []
    corners = [(x0 + lx - r, ly / 2 - r, 0), (x0 + r, ly / 2 - r, 90), (x0 + r, -ly / 2 + r, 180), (x0 + lx - r, -ly / 2 + r, 270)]
    for cx, cy, a0 in corners:
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _mesh_object(bm, material, name="mesh"):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    return _set_mat(o, material)


def loft(sections, material, smooth=True):
    """Closed solid through a list of rings (each a list of 3D points, all of the same length), capped at both ends."""
    bm = bmesh.new()
    rings = [[bm.verts.new(p) for p in ring] for ring in sections]
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = _mesh_object(bm, material, "loft")
    return _smooth(o) if smooth else o


def section(x, w, h, yc=0.0, zc=0.0, r=None, n=3):
    """Rounded-rectangle ring (width w along Y, height h along Z) at position x."""
    r = min(w, h) * 0.3 if r is None else min(r, min(w, h) * 0.49)
    return [(x, yc + a, zc + b) for a, b in rounded_rect(w, h, r, x0=-w / 2, n=n)]


def surface(fn, nu, nv, material, thickness, closed_v=False):
    """Curved sheet: fn(u, v) -> (x, y, z) for u, v in [0, 1], given a thickness (solidify)."""
    bm = bmesh.new()
    cols = nv if closed_v else nv + 1
    grid = [[bm.verts.new(fn(i / nu, j / nv)) for j in range(cols)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(cols if closed_v else nv):
            j2 = (j + 1) % cols
            bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j2], grid[i][j2]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-7)
    o = _smooth(_mesh_object(bm, material, "surface"))
    m = o.modifiers.new("solid", "SOLIDIFY")
    m.thickness = thickness
    return o


def marks(ticks, z, material, width=0.0004, height=0.0002):
    """Printed tick marks: ticks = [(x, y, ux, uy, length)], each a thin box from (x, y) along (ux, uy)."""
    bm = bmesh.new()
    for x, y, ux, uy, length in ticks:
        px, py = -uy, ux
        cx, cy = x + ux * length / 2, y + uy * length / 2
        bmesh.ops.create_cube(bm, size=1, matrix=Matrix(((px * width, ux * length, 0, cx), (py * width, uy * length, 0, cy),
                                                         (0, 0, height, z), (0, 0, 0, 1))))
    return _mesh_object(bm, material, "ticks")


def numbers(labels, size, z, material):
    """Printed numbers: labels = [(text, x, y, rotation_z)]."""
    objs = []
    for text, x, y, rot in labels:
        bpy.ops.object.text_add(location=(x, y, z), rotation=(0, 0, rot))
        t = _active()
        t.data.body, t.data.size, t.data.align_x, t.data.align_y = text, size, "CENTER", "CENTER"
        t.data.materials.append(material)
        objs.append(t)
    return objs


def _mm_ticks(x0, y0, ux, uy, nx, ny, count, lens=(0.003, 0.0045, 0.006)):
    """mm ticks along a ruler edge starting at (x0, y0), going along (ux, uy), pointing inwards along (nx, ny)."""
    return [(x0 + ux * i / 1000, y0 + uy * i / 1000, nx, ny, lens[2] if i % 10 == 0 else lens[1] if i % 5 == 0 else lens[0])
            for i in range(count + 1)]


def bowl(a_tip, a_back, b, depth, material, thickness):
    """Spoon bowl: egg-shaped paraboloid shell, bottom at z=0, rim at z=depth, tip towards +X."""
    def fn(u, v):
        t = 2 * math.pi * v
        a = a_tip if math.cos(t) >= 0 else a_back
        return (a * u * math.cos(t), b * u * math.sin(t), depth * u ** 2)
    return surface(fn, 12, 48, material, thickness, closed_v=True)


def pencil(v):
    """Flat carpenter's pencil, knife-sharpened to a chisel point."""
    length, w, h = 0.175, 0.0125, 0.0068
    parts = [box(length, w, h, (length / 2, 0, 0), mat("red"), bevel=0.0012),
             loft([section(length, w * 0.94, h * 0.92), section(length + 0.012, w * 0.86, h * 0.55),
                   section(length + 0.022, w * 0.62, 0.0022, r=0.0005)], mat("light_wood")),
             box(0.012, 0.0052, 0.0019, (length + 0.02, 0, 0), mat("black"), bevel=0.0003),
             box(0.0006, w * 0.9, h * 0.85, (-0.0002, 0, 0), mat("light_wood")),
             box(0.0008, 0.0052, 0.0019, (-0.0004, 0, 0), mat("black"))]
    return join(parts, f"pencil_carpenter_{v}")


def _spoon_handle(x0, length, w_neck, w_end, h, z0, rise, material, oval_end=True):
    secs = []
    for i in range(17):
        t = i / 16
        w = w_neck + (w_end - w_neck) * t ** 1.5
        if oval_end and t > 0.8:
            w *= max(0.35, math.sqrt(1 - ((t - 0.8) / 0.2) ** 2))
        z = z0 + rise * math.sin(min(t / 0.35, 1) * math.pi / 2)
        secs.append(section(x0 - length * t, w, h, zc=z, r=h * 0.45))
    return loft(secs, material)


def _tong_arm(side, length, gap, spread, ty, hz, material, bend=0.0, x0=0.0, s0=0.0, s1=1.0, n=16):
    """One arm of tongs from the hinge (x0) to the tip: rounded strip (thickness ty along Y, height hz along Z)
    spreading apart and bent inwards at the tip. s0..s1 = which part of the arm (e.g. only the grip)."""
    secs = []
    for i in range(n + 1):
        s = s0 + (s1 - s0) * i / n
        y = gap + spread * s - (bend * ((s - 0.82) / 0.18) ** 2 if s > 0.82 else 0.0)
        secs.append(section(x0 + length * s, ty, hz, yc=side * y, r=min(ty, hz) * 0.45))
    return loft(secs, material)


def _tong_tip_y(gap, spread, bend):
    return gap + spread - bend


# ----------------------------------------------------------------------------------------------- items
def marker(v):
    if v == 0:      # whiteboard marker
        parts = [cyl(0.0085, 0.105, mat("white")), cyl(0.0095, 0.045, mat("black"), x0=0.1),
                 cyl(0.007, 0.006, mat("black"), x0=-0.006)]
    elif v == 1:    # thin permanent marker with clip on the cap
        parts = [cyl(0.0062, 0.1, mat("gray_plastic")), cyl(0.0068, 0.042, mat("blue"), x0=0.096),
                 box(0.03, 0.003, 0.002, (0.118, 0.0, 0.0078), mat("blue"), bevel=0.0007)]
    elif v == 2:    # flat highlighter
        parts = [box(0.095, 0.022, 0.012, (0.0475, 0, 0), mat("yellow"), bevel=0.004),
                 box(0.032, 0.024, 0.014, (0.105, 0, 0), mat("gray_plastic"), bevel=0.004)]
    else:           # uncapped marker with chisel felt tip
        parts = [cyl(0.008, 0.11, mat("green")), cyl(0.008, 0.012, mat("green"), x0=0.11, r2=0.0045),
                 box(0.009, 0.005, 0.006, (0.126, 0, 0), mat("felt"), bevel=0.0008),
                 cyl(0.0084, 0.01, mat("black"), x0=0.0)]
    return join(parts, f"marker_{v}")


def pen(v):
    if v == 0:      # retractable ballpoint pen
        parts = [cyl(0.0045, 0.105, mat("blue")), cyl(0.0052, 0.028, mat("rubber"), x0=0.075),
                 cyl(0.0045, 0.016, mat("chrome"), x0=0.105, r2=0.0012), sphere(0.0007, (0.1215, 0, 0), mat("steel")),
                 cyl(0.0028, 0.01, mat("chrome"), x0=-0.01),
                 box(0.038, 0.0025, 0.0016, (0.02, 0, 0.0052), mat("chrome"), bevel=0.0006)]
    else:           # hexagonal stick ballpoint, cap posted on the back end
        parts = [cyl(0.0042, 0.12, mat("white"), verts=6), cyl(0.0042, 0.016, mat("white"), x0=0.12, r2=0.0013, verts=6),
                 cyl(0.0011, 0.004, mat("chrome"), x0=0.136, r2=0.0005), sphere(0.0006, (0.1402, 0, 0), mat("steel")),
                 cyl(0.0051, 0.032, mat("blue"), x0=-0.012, r2=0.0047), sphere(0.0047, (-0.012, 0, 0), mat("blue"), scale=(0.5, 1, 1)),
                 box(0.026, 0.0022, 0.0014, (0.006, 0, 0.0058), mat("blue"), bevel=0.0006)]
    return join(parts, f"pen_{v}")


def ruler(v):
    ink = mat("black")
    if v == 0:      # straight wooden ruler, 20 cm
        length, width, thick = 0.2, 0.03, 0.004
        parts = [box(length + 0.01, width, thick, (length / 2, 0, 0), mat("light_wood"), bevel=0.001),
                 marks(_mm_ticks(0, width / 2, 1, 0, 0, -1, 200), thick / 2 + 0.0001, ink),
                 *numbers([(str(c), c / 100, width / 2 - 0.0095, 0) for c in range(21)], 0.0045, thick / 2 + 0.0001, ink)]
    elif v == 1:    # 45 degree set square with a cut-out
        leg, thick = 0.16, 0.002
        parts = [flat([(-0.005, -0.005), (leg, -0.005), (-0.005, leg)], thick, mat("light_blue"),
                      holes=[[(0.025, 0.022), (0.095, 0.022), (0.025, 0.092)]]),
                 marks(_mm_ticks(0, -0.005, 1, 0, 0, 1, 140) + _mm_ticks(-0.005, 0, 0, 1, 1, 0, 140), thick / 2 + 0.0001, ink),
                 *numbers([(str(c), c / 100, 0.007, 0) for c in range(15)], 0.004, thick / 2 + 0.0001, ink)]
    elif v == 2:    # 180 degree protractor
        r, thick = 0.065, 0.002
        outline = [(r * math.cos(math.pi * i / 60), r * math.sin(math.pi * i / 60)) for i in range(61)] + [(-r, -0.009), (r, -0.009)]
        hole = [(0.033 * math.cos(math.pi * i / 40), 0.012 + 0.03 * math.sin(math.pi * i / 40)) for i in range(41)]
        ticks = [(r * math.cos(math.radians(d)), r * math.sin(math.radians(d)), -math.cos(math.radians(d)), -math.sin(math.radians(d)),
                  0.007 if d % 10 == 0 else 0.005 if d % 5 == 0 else 0.003) for d in range(181)]
        ticks += [(-0.004, 0, 1, 0, 0.008), (0, -0.004, 0, 1, 0.008)]  # centre cross
        labels = [(str(d), (r - 0.0115) * math.cos(math.radians(d)), (r - 0.0115) * math.sin(math.radians(d)), math.radians(d - 90))
                  for d in range(0, 181, 10)]
        parts = [flat(outline, thick, mat("white"), holes=[hole]), marks(ticks, thick / 2 + 0.0001, ink),
                 *numbers(labels, 0.0032, thick / 2 + 0.0001, ink)]
    else:           # steel carpenter's square (L)
        thick, arm = 0.002, 0.025
        outline = [(0, 0), (0.2, 0), (0.2, arm), (arm, arm), (arm, 0.13), (0, 0.13)]
        parts = [flat(outline, thick, mat("steel")),
                 marks(_mm_ticks(0, 0, 1, 0, 0, 1, 200) + _mm_ticks(0, 0, 0, 1, 1, 0, 130), thick / 2 + 0.0001, ink),
                 *numbers([(str(c), c / 100, 0.012, 0) for c in range(1, 20)], 0.004, thick / 2 + 0.0001, ink)]
    return join(parts, f"ruler_{v}")


def spatula(v):
    if v == 0:      # classic silicone scraper, round white handle
        blade = flat(rounded_rect(0.095, 0.058, 0.016, x0=0.0), 0.006, mat("red"), bevel=0.0015)
        handle = loft([section(0.03, 0.013, 0.009, r=0.004), section(0.0, 0.012, 0.009, r=0.004),
                       section(-0.08, 0.014, 0.011, r=0.0055), section(-0.17, 0.018, 0.012, r=0.0059),
                       section(-0.18, 0.012, 0.008, r=0.0039)], mat("white"))
        parts = [blade, handle]
    elif v == 1:    # offset palette knife: long round-ended steel blade, cranked neck, wooden handle
        blade = flat(rounded_rect(0.19, 0.03, 0.0148, x0=0.032), 0.0012, mat("steel"), z=-0.013)
        neck = loft([section(-0.005, 0.01, 0.002), section(0.012, 0.011, 0.0018), section(0.026, 0.016, 0.0014, zc=-0.012),
                     section(0.04, 0.022, 0.0012, zc=-0.013)], mat("steel"))
        handle = loft([section(0.0, 0.018, 0.013, r=0.006), section(-0.06, 0.022, 0.016, r=0.0075),
                       section(-0.115, 0.02, 0.015, r=0.007), section(-0.12, 0.014, 0.01, r=0.0049)], mat("wood"))
        parts = [blade, neck, handle]
    elif v == 2:    # handle-less dough / bowl scraper (D shape) with a finger slot
        outline = [(0.065 + 0.065 * math.cos(math.pi * i / 40), 0.08 * math.sin(math.pi * i / 40)) for i in range(41)]
        slot = [(0.065 + 0.028 * math.cos(2 * math.pi * i / 32), 0.055 + 0.008 * math.sin(2 * math.pi * i / 32)) for i in range(32)]
        parts = [flat(outline, 0.0035, mat("orange"), bevel=0.0008, holes=[slot])]
    else:           # spoonula: shallow silicone spoon head, one piece
        m = mat("green")
        parts = [bowl(0.045, 0.035, 0.03, 0.009, m, 0.004),
                 loft([section(-0.03, 0.02, 0.006, zc=0.009), section(-0.08, 0.016, 0.009, zc=0.012),
                       section(-0.22, 0.018, 0.01, zc=0.014), section(-0.23, 0.012, 0.007, zc=0.014)], m)]
    return join(parts, f"spatula_{v}")


def whisk(v):
    """Balloon whisks: wire loops narrow at the handle, widest at ~2/3 and closing in a round dome."""
    n, radius, length, wire, handle_mat, handle_r, handle_len = [(8, 0.042, 0.17, 0.0009, "steel", 0.012, 0.13),
                                                                  (6, 0.03, 0.15, 0.0011, "black", 0.011, 0.12),
                                                                  (11, 0.052, 0.2, 0.0008, "wood", 0.014, 0.14),
                                                                  (6, 0.027, 0.14, 0.0009, "steel", 0.0065, 0.15)][v]
    parts = [cyl(handle_r, handle_len, mat(handle_mat), x0=-handle_len, r2=handle_r * 0.8),
             cyl(handle_r * 0.8, 0.014, mat("steel"), x0=-0.006, r2=handle_r * 0.5)]
    if v == 3:      # sauce whisk with a hanging ring
        bpy.ops.mesh.primitive_torus_add(major_radius=0.011, minor_radius=0.0018, location=(-handle_len - 0.011, 0, 0),
                                         rotation=(math.pi / 2, 0, 0))
        parts.append(_smooth(_set_mat(_active(), mat("steel"))))
    c, r0 = 0.6, handle_r * 0.45
    half = [(0.006 + length * c * i / 24, r0 + (radius - r0) * math.sin(math.pi / 2 * i / 24) ** 1.3) for i in range(25)]
    half += [(0.006 + length * (c + (1 - c) * math.sin(math.pi / 2 * k / 16)), radius * math.cos(math.pi / 2 * k / 16))
             for k in range(1, 17)]
    loop = half + [(x, -r) for x, r in reversed(half[:-1])]
    for k in range(n):
        theta = math.pi * k / n
        parts.append(tube([(x, r * math.cos(theta), r * math.sin(theta)) for x, r in loop], wire, mat("steel")))
    return join(parts, f"whisk_{v}")


def tongs(v):
    parts = []
    if v == 0:      # kitchen tongs: round steel hinge, red silicone heads
        length, gap, spread, bend = 0.24, 0.012, 0.016, 0.01
        parts.append(cyl(gap + 0.003, 0.022, mat("steel"), x0=-0.011, axis="Z"))
        for side in (1, -1):
            parts.append(_tong_arm(side, length, gap, spread, 0.0016, 0.018, mat("steel"), bend))
            y = side * _tong_tip_y(gap, spread, bend)
            parts.append(sphere(1, (length - 0.012, y - side * 0.002, 0), mat("red"), scale=(0.035, 0.006, 0.016)))
        bpy.ops.mesh.primitive_torus_add(major_radius=gap + 0.008, minor_radius=0.0025, location=(0.05, 0, 0),
                                         rotation=(0, math.pi / 2, 0))
        parts.append(_smooth(_set_mat(_active(), mat("chrome"))))
    elif v == 1:    # wooden toast tongs joined by a steel band
        length, gap, spread, bend = 0.2, 0.004, 0.014, 0.004
        for side in (1, -1):
            parts.append(_tong_arm(side, length, gap, spread, 0.004, 0.016, mat("light_wood"), bend))
        parts.append(loft([section(-0.004, 0.017, 0.018, r=0.006), section(0.02, 0.018, 0.018, r=0.006)], mat("steel")))
    elif v == 2:    # plastic salad tongs: one spoon head, one fork head
        length, gap, spread, bend = 0.25, 0.006, 0.02, 0.008
        parts.append(cyl(gap + 0.004, 0.02, mat("green"), x0=-0.01, axis="Z"))
        for side in (1, -1):
            parts.append(_tong_arm(side, length * 0.7, gap, spread * 0.7, 0.004, 0.014, mat("green"), 0.0))
            y = side * (gap + spread * 0.7 - 0.002)
            oval = [(length * 0.68 + 0.04 * (1 - math.cos(2 * math.pi * i / 40)), 0.025 * math.sin(2 * math.pi * i / 40))
                    for i in range(40)]
            slots = []
            if side < 0:   # fork head: 3 slots
                slots = [[(length * 0.72, yy - 0.002), (length * 0.78, yy - 0.002), (length * 0.78, yy + 0.002), (length * 0.72, yy + 0.002)]
                         for yy in (-0.0105, 0.0, 0.0105)]
            head = flat(oval, 0.004, mat("green"), holes=slots, bevel=0.001)
            head.rotation_euler = (math.pi / 2, 0, 0)
            head.location = (0, y, 0)
            parts.append(head)
    else:           # long BBQ tongs: steel arms, black wooden grips, rounded steel heads
        length, gap, spread, bend = 0.4, 0.01, 0.018, 0.008
        parts.append(cyl(gap + 0.003, 0.02, mat("steel"), x0=-0.01, axis="Z"))
        for side in (1, -1):
            parts.append(_tong_arm(side, length, gap, spread, 0.0018, 0.016, mat("steel"), bend))
            parts.append(_tong_arm(side, length, gap + 0.0035, spread, 0.009, 0.02, mat("black"), 0.0, s0=0.08, s1=0.42, n=6))
            y = side * _tong_tip_y(gap, spread, bend)
            parts.append(sphere(1, (length - 0.016, y - side * 0.0015, 0), mat("steel"), scale=(0.03, 0.0025, 0.014)))
    return join(parts, f"tongs_{v}")


def rake(v):
    if v == 0:      # steel garden rake, wooden handle
        parts = [cyl(0.014, 1.35, mat("wood"), x0=-1.35), cyl(0.012, 0.06, mat("green"), x0=-0.02, r2=0.01),
                 box(0.022, 0.36, 0.014, (0.045, 0, 0), mat("green"), bevel=0.003)]
        parts += [_tooth(0.045, y, 0.075, 0.0035, "green") for y in [-0.165 + 0.33 * i / 13 for i in range(14)]]
    elif v == 1:    # wooden hay rake, long wooden teeth
        parts = [cyl(0.016, 1.4, mat("light_wood"), x0=-1.4), box(0.035, 0.6, 0.03, (0.02, 0, 0), mat("light_wood"), bevel=0.004)]
        parts += [_tooth(0.02, y, 0.11, 0.006, "light_wood") for y in [-0.28 + 0.56 * i / 11 for i in range(12)]]
    elif v == 2:    # fan-shaped leaf rake
        parts = [cyl(0.014, 1.2, mat("wood"), x0=-1.2), cyl(0.016, 0.08, mat("green"), x0=-0.02)]
        for i in range(18):
            a = math.radians(-32 + 64 * i / 17)
            end = (0.06 + 0.5 * math.cos(a), 0.5 * math.sin(a))
            pts = [(0.06, 0.0, 0.0), (end[0], end[1], 0.0), (end[0] + 0.03 * math.cos(a), end[1] + 0.03 * math.sin(a), -0.035)]
            parts.append(tube(pts, 0.004, mat("steel")))
        parts.append(box(0.016, 0.42, 0.008, (0.34, 0, 0), mat("steel"), bevel=0.002))
    else:           # small hand rake with 5 curved tines
        parts = [cyl(0.013, 0.13, mat("red"), x0=-0.13, r2=0.011), cyl(0.008, 0.05, mat("steel"), x0=0.0)]
        for i in range(5):
            y = -0.04 + 0.02 * i
            pts = [(0.05, 0, 0), (0.08, y * 0.8, 0), (0.12, y, -0.004), (0.15, y, -0.02), (0.16, y, -0.045)]
            parts.append(tube(pts, 0.0035, mat("steel"), r_end=0.0015))
    return join(parts, f"rake_{v}")


def _tooth(x, y, length, r, material):
    return cyl(r, length, mat(material), x0=-length, y=x, z=y, axis="Z", r2=r * 0.6)


def spoon(v):
    if v == 0:      # classic steel teaspoon
        a_tip, a_back, b, depth, m = 0.026, 0.02, 0.0155, 0.007, mat("steel")
        handle = _spoon_handle(-a_back * 0.85, 0.1, 0.005, 0.014, 0.0018, depth, 0.007, m)
    elif v == 1:    # children's plastic spoon with chunky handle
        a_tip, a_back, b, depth, m = 0.022, 0.018, 0.015, 0.005, mat("light_blue")
        handle = _spoon_handle(-a_back * 0.8, 0.085, 0.008, 0.018, 0.007, depth, 0.004, mat("orange"))
    elif v == 2:    # round measuring spoon, flat straight handle
        a_tip, a_back, b, depth, m = 0.018, 0.018, 0.018, 0.012, mat("green")
        handle = _spoon_handle(-a_back * 0.9, 0.1, 0.011, 0.012, 0.0025, depth, 0.0, m, oval_end=False)
    else:           # long latte spoon
        a_tip, a_back, b, depth, m = 0.017, 0.013, 0.01, 0.005, mat("chrome")
        handle = _spoon_handle(-a_back * 0.85, 0.18, 0.004, 0.005, 0.0028, depth, 0.004, m, oval_end=False)
    return join([bowl(a_tip, a_back, b, depth, m, 0.0012), handle], f"spoon_{v}")


def _blade(width, length, rise, tilt_deg, thickness, material, edge_pow=2.0):
    """Shovel blade along +X from the socket: width(u) for u in [0, 1]; edges rise by `rise` (dished, concave up).
    The blade is bent towards its concave (front) side by tilt_deg relative to the handle line – the 'lift' that
    keeps the blade upright in the soil while the handle leans back towards the user."""
    tilt = math.tan(math.radians(tilt_deg))

    def fn(u, v):
        x = length * u
        y = (2 * v - 1) * width(u) / 2
        dish = rise * abs(2 * v - 1) ** edge_pow * (0.6 + 0.4 * math.sin(math.pi * min(u * 1.3, 1) / 2))
        return (x, y, dish + x * tilt)
    return surface(fn, 24, 20, material, thickness)


def shovel(v):
    if v == 0:      # pointed digging shovel
        def width(u):
            return 0.23 if u < 0.55 else 0.23 * math.sqrt(max(0.0, 1 - ((u - 0.55) / 0.45) ** 2))
        parts = [_blade(width, 0.31, 0.04, 20, 0.003, mat("dark_steel")), cyl(0.017, 1.05, mat("wood"), x0=-1.05),
                 cyl(0.016, 0.14, mat("dark_steel"), x0=-0.13, r2=0.026)]
    elif v == 1:    # square shovel with raised sides
        parts = [_blade(lambda u: 0.25, 0.28, 0.055, 15, 0.003, mat("galvanized"), edge_pow=5),
                 cyl(0.017, 1.0, mat("light_wood"), x0=-1.0), cyl(0.016, 0.12, mat("galvanized"), x0=-0.11, r2=0.026)]
    elif v == 2:    # snow shovel, wide plastic blade
        parts = [_blade(lambda u: 0.46, 0.38, 0.07, 10, 0.006, mat("blue"), edge_pow=6),
                 cyl(0.016, 1.0, mat("gray_plastic"), x0=-1.0), cyl(0.02, 0.1, mat("blue"), x0=-0.09, r2=0.04)]
    else:           # garden spade with D-grip
        grip = [(-0.78, 0.0, 0.0), (-0.84, 0.05, 0.0), (-0.92, 0.05, 0.0), (-0.92, -0.05, 0.0), (-0.84, -0.05, 0.0)]
        parts = [_blade(lambda u: 0.19 - 0.012 * u, 0.29, 0.014, 8, 0.0035, mat("steel")), cyl(0.017, 0.78, mat("wood"), x0=-0.78),
                 cyl(0.017, 0.14, mat("steel"), x0=-0.13, r2=0.024), tube(grip, 0.009, mat("black"), closed=True),
                 cyl(0.014, 0.1, mat("black"), x0=-0.05, y=-0.92, axis="Y")]
    return join(parts, f"shovel_{v}")


def bucket(v):
    """Upright bucket (kbelík) along Z: tapered open shell, rim and a wire handle."""
    r_bottom, r_top, height, material, handle_mat = [(0.12, 0.15, 0.27, "galvanized", "steel"),
                                                     (0.11, 0.145, 0.25, "red", "black"),
                                                     (0.07, 0.09, 0.12, "light_blue", "light_blue")][v]
    profile = [(0.0, r_bottom), (height, r_top)]
    parts = [lathe(profile, mat(material), thickness=-0.003)]
    bpy.ops.mesh.primitive_torus_add(major_radius=r_top, minor_radius=0.005, location=(0, 0, height))
    parts.append(_smooth(_set_mat(_active(), mat(material))))
    if v in (0, 1):   # galvanized ribs
        for h in (0.25, 0.6):
            bpy.ops.mesh.primitive_torus_add(major_radius=r_bottom + (r_top - r_bottom) * h + 0.002, minor_radius=0.003,
                                             location=(0, 0, height * h))
            parts.append(_smooth(_set_mat(_active(), mat(material))))
    arc = [(r_top * math.cos(math.pi * i / 24), 0.0, height * 0.92 + r_top * 0.95 * math.sin(math.pi * i / 24)) for i in range(25)]
    parts.append(tube(arc, 0.003, mat(handle_mat)))
    if v == 1:
        parts.append(cyl(0.009, 0.1, mat("black"), x0=-0.05, z=height * 0.92 + r_top * 0.95))
    return join(parts, f"bucket_{v}")


def broom(v):
    if v == 0:      # classic straw broom
        outline = [(0, 0.05), (0.38, 0.17), (0.4, 0.0), (0.38, -0.17), (0, -0.05)]
        parts = [flat(outline, 0.035, mat("straw"), bevel=0.004), cyl(0.014, 1.0, mat("light_wood"), x0=-0.98),
                 *[box(0.012, 0.11 + 0.1 * t, 0.04, (0.05 + 0.1 * t, 0, 0), mat("red"), bevel=0.002) for t in (0.0, 0.4)]]
    else:           # indoor angle broom
        head = box(0.06, 0.26, 0.035, (0.0, 0, 0), mat("gray_plastic"), bevel=0.005)
        outline = [(0.02, 0.13), (0.17, 0.15), (0.15, -0.15), (0.02, -0.13)]
        parts = [head, flat(outline, 0.025, mat("black"), bevel=0.003), cyl(0.012, 1.05, mat("light_blue"), x0=-1.05)]
    return join(parts, f"broom_{v}")


def pliers(v):
    """Two halves crossing at a pivot: thick tapered jaws, pivot boss, handles with rubber grips.
    v0 combination pliers, v1 needle-nose pliers."""
    jaw_len, w_base, w_tip, t_base, t_tip, grip, handle_len, spread = [
        (0.042, 0.013, 0.0075, 0.011, 0.008, "red", 0.13, 0.026),
        (0.068, 0.0095, 0.0016, 0.0095, 0.0035, "yellow", 0.13, 0.024)][v]
    steel = mat("dark_steel")
    parts = [cyl(0.0125, t_base * 1.05, steel, x0=-t_base * 0.525, axis="Z"),
             cyl(0.0045, t_base * 1.2, mat("chrome"), x0=-t_base * 0.6, axis="Z")]
    for side in (1, -1):
        secs = []
        for i in range(10):
            s = i / 9
            w = w_base + (w_tip - w_base) * s ** 1.2
            t = t_base + (t_tip - t_base) * s
            secs.append(section(0.004 + jaw_len * s, w - 0.0003, t, yc=side * (0.0003 + w) / 2, r=min(w, t) * 0.25))
        parts.append(loft(secs, steel))
        handle = [(-0.004 - handle_len * s, -side * (0.0045 + spread * s ** 1.3), 0.0) for s in (i / 12 for i in range(13))]
        parts.append(tube(handle, 0.0045, steel))
        parts.append(tube(handle[3:], 0.0068, mat(grip), r_end=0.0085))
    return join(parts, f"pliers_{v}")


def wrench(v):
    """v0 double open-end spanner, v1 double ring (box-end) spanner."""
    parts = [box(0.15, 0.015, 0.005, (0, 0, 0), mat("chrome"), bevel=0.0015)]
    for sign, r in ((1, 0.017), (-1, 0.014)):
        head = cyl(r, 0.006, mat("chrome"), x0=-0.003, axis="Z")
        head.location.x += sign * 0.085
        head = _apply_all(head)
        if v == 0:   # open jaw slot, angled 15 degrees
            cutter = box(0.05, r * 0.95, 0.03, (sign * (0.085 + 0.02), 0, 0), mat("chrome"), rot=(0, 0, math.radians(15 * sign)))
        else:        # 12-point ring
            cutter = cyl(r * 0.6, 0.03, mat("chrome"), x0=-0.015, axis="Z", verts=12)
            cutter.location.x += sign * 0.085
        parts.append(boolean_cut(head, _apply_all(cutter)))
    return join(parts, f"wrench_{v}")


def hammer(v):
    """Claw hammer with rubber grip."""
    parts = [box(0.31, 0.022, 0.016, (-0.155, 0, 0), mat("dark_steel"), bevel=0.005),
             box(0.12, 0.028, 0.022, (-0.24, 0, 0), mat("rubber"), bevel=0.008),
             cyl(0.016, 0.055, mat("steel"), x0=0.0, y=0.0, axis="Y"),
             box(0.03, 0.03, 0.026, (0.0, 0, 0), mat("steel"), bevel=0.004)]
    for dz in (-0.006, 0.006):
        claw = [(0.0, -0.01, dz), (0.0, -0.035, dz), (-0.008, -0.06, dz), (-0.022, -0.08, dz * 0.6)]
        parts.append(tube(claw, 0.007, mat("steel"), r_end=0.0025))
    return join(parts, f"hammer_{v}")


BUILDERS = {"pencil": pencil, "marker": marker, "pen": pen, "ruler": ruler, "spatula": spatula, "whisk": whisk, "tongs": tongs,
            "rake": rake, "spoon": spoon, "shovel": shovel, "bucket": bucket, "broom": broom, "pliers": pliers,
            "wrench": wrench, "hammer": hammer}
