"""Fight Motion world - modelling and material helpers (run inside Blender 4.5).

Part collects primitives into one mesh object: bevelled boxes, lathes, swept tubes, chains, printed quads.
Tiling materials are box-projected in object space at real scale, so nothing needs unwrapping; only printed
graphics (posters, banners, logos) use the UV map. Units are metres, +Z up, the camera side is -Y.
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sizes import METERS  # noqa: E402

TEX = os.path.join(ROOT, "assets", "world", "textures")
GFX = os.path.join(ROOT, "assets", "world", "graphics")
RED, RED_DARK, WHITE, BLACK, BLUE = (0.76, 0.012, 0.018), (0.27, 0.004, 0.008), (0.86, 0.86, 0.87), (0.012, 0.012, 0.014), (0.02, 0.09, 0.55)


ITEMS, KIND = {}, {}


def item(kind="floor"):
    """Registers an item builder. kind: floor (stands on z = 0), hang (origin at the ceiling), wall (back on y = 0)."""
    def reg(fn):
        ITEMS[fn.__name__], KIND[fn.__name__] = fn, kind
        return fn
    return reg


# --------------------------------------------------------------------------- materials
def _image(path, colorspace):
    im = bpy.data.images.load(path, check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def _new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes["Principled BSDF"]


def pbr(name, tex, tint=(1, 1, 1), rough=1.0, metal=None, depth=0.006, scale=1.0, uv=False, vary=0.22, coat=0.0, sheen=0.0, turn=0.0):
    """Tiling material from a texture set. tint multiplies the colour, rough the roughness map; metal None = map."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, N, L, b = _new(name)
    tc, mp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeMapping")
    k = scale / METERS[tex]
    mp.inputs["Scale"].default_value = (k, k, k)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(turn))
    L.new(tc.outputs["UV" if uv else "Object"], mp.inputs["Vector"])

    def tex_node(suffix, cs):
        t = N.new("ShaderNodeTexImage")
        t.image = _image(os.path.join(TEX, tex + suffix), cs)
        if not uv:
            t.projection, t.projection_blend = 'BOX', 0.12
        L.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    bc, hr = tex_node("_BC.png", "sRGB"), tex_node("_HR.png", "Non-Color")
    mul = N.new("ShaderNodeMix"); mul.data_type, mul.blend_type = 'RGBA', 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    L.new(bc.outputs["Color"], mul.inputs[6]); mul.inputs[7].default_value = (*tint, 1)
    colour = mul.outputs[2]
    if vary > 0:                                             # slow change over metres: hides the repeat of the tile
        nz, mr, m2 = N.new("ShaderNodeTexNoise"), N.new("ShaderNodeMapRange"), N.new("ShaderNodeMix")
        nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 0.55, 2.0
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.3, 0.7
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0 - vary, 1.0 + 0.3 * vary
        L.new(nz.outputs["Fac"], mr.inputs["Value"])
        m2.data_type, m2.blend_type = 'RGBA', 'MULTIPLY'; m2.inputs[0].default_value = 1.0
        L.new(colour, m2.inputs[6]); L.new(mr.outputs["Result"], m2.inputs[7])
        colour = m2.outputs[2]
    L.new(colour, b.inputs["Base Color"])
    sep = N.new("ShaderNodeSeparateColor"); L.new(hr.outputs["Color"], sep.inputs["Color"])
    rm = N.new("ShaderNodeMath"); rm.operation, rm.use_clamp = 'MULTIPLY', True
    rm.inputs[1].default_value = rough
    L.new(sep.outputs["Green"], rm.inputs[0]); L.new(rm.outputs[0], b.inputs["Roughness"])
    if metal is None:
        L.new(sep.outputs["Blue"], b.inputs["Metallic"])
    else:
        b.inputs["Metallic"].default_value = metal
    if depth > 0:
        bp = N.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 1.0, depth
        L.new(sep.outputs["Red"], bp.inputs["Height"]); L.new(bp.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Coat Weight"].default_value, b.inputs["Sheen Weight"].default_value = coat, sheen
    return m


def flat(name, color, rough=0.5, metal=0.0, emission=None, strength=0.0, coat=0.0, sheen=0.0, alpha=1.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, N, L, b = _new(name)
    b.inputs["Base Color"].default_value = (*color[:3], 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    b.inputs["Coat Weight"].default_value, b.inputs["Sheen Weight"].default_value = coat, sheen
    if emission:
        b.inputs["Emission Color"].default_value = (*emission[:3], 1)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def glow(name, color, strength):
    return flat(name, (0, 0, 0), rough=0.4, emission=color, strength=strength)


def printed(name, file, rough=0.5, emission=0.0, alpha=False, tint=(1, 1, 1), folder=None, repeat=False, metal=0.0):
    """Graphic on the UV map (assets/world/graphics). emission > 0 lights it with its own picture (screens, neon)."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m, N, L, b = _new(name)
    t = N.new("ShaderNodeTexImage")
    t.image = _image(os.path.join(folder or GFX, file), "sRGB")
    t.extension = 'REPEAT' if repeat else 'EXTEND'
    mul = N.new("ShaderNodeMix"); mul.data_type, mul.blend_type = 'RGBA', 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    L.new(t.outputs["Color"], mul.inputs[6]); mul.inputs[7].default_value = (*tint, 1)
    L.new(mul.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    if emission > 0:
        L.new(mul.outputs[2], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = emission
    if alpha:
        L.new(t.outputs["Alpha"], b.inputs["Alpha"])
    return m


# --------------------------------------------------------------------------- geometry
def xf(loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    """Matrix from a position, XYZ angles in degrees and a scale."""
    s = Matrix.Diagonal((*scale, 1))
    return Matrix.Translation(loc) @ Euler([math.radians(a) for a in rot], 'XYZ').to_matrix().to_4x4() @ s


def along(p0, p1):
    """Matrix that puts local +Z on the line p0 -> p1, origin at p0. Returns (matrix, length)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    return Matrix.Translation(p0) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4(), d.length


def arc(c, r, a0, a1, n, axis='Z'):
    """n + 1 points on a circle arc (degrees) around c, in the plane normal to axis."""
    out = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        x, y = r * math.cos(a), r * math.sin(a)
        out.append(Vector(c) + (Vector((x, y, 0)) if axis == 'Z' else Vector((x, 0, y)) if axis == 'Y' else Vector((0, x, y))))
    return out


def sag(p0, p1, drop, n=16):
    """Hanging line between two points."""
    p0, p1 = Vector(p0), Vector(p1)
    return [p0.lerp(p1, i / n) - Vector((0, 0, drop * 4 * (i / n) * (1 - i / n))) for i in range(n + 1)]


class Part:
    """One mesh object made of many primitives and materials."""

    def __init__(self, name, sharp=50.0):
        self.name, self.sharp = name, sharp
        self.bm = bmesh.new()
        self.bm.loops.layers.uv.new("UVMap")
        self.mats = []
        self._tmp = bpy.data.meshes.new("_fm_tmp")

    def slot(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def _merge(self, bm, mat=None, M=None, smooth=True):
        if mat is not None:
            i = self.slot(mat)
            for f in bm.faces:
                f.material_index = i
        for f in bm.faces:
            f.smooth = smooth
        if M is not None:
            bm.transform(M)
        bm.to_mesh(self._tmp)
        bm.free()
        self.bm.from_mesh(self._tmp)

    # boxes ---------------------------------------------------------------
    def box(self, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, bevel=0.006, seg=2, M=None, base=False):
        """Bevelled box centred on loc; base=True puts loc in the middle of the bottom face."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        if base:
            bmesh.ops.translate(bm, vec=(0, 0, size[2] / 2), verts=bm.verts)
        bv = min(bevel, 0.45 * min(size))
        if bv > 1e-5:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bv, segments=seg, affect='EDGES', profile=0.5, clamp_overlap=True)
        T = xf(loc, rot)
        self._merge(bm, mat, M @ T if M is not None else T)

    # round things --------------------------------------------------------
    def cyl(self, r, h, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, seg=24, r2=None, bevel=0.0, M=None, centre=False):
        """Cylinder or cone standing on loc (local +Z); bevel rounds both rims."""
        r2 = r if r2 is None else r2
        if bevel > 0:
            b = min(bevel, 0.45 * h, 0.9 * min(r, r2))
            k = 0.2929 * b
            prof = [(0, 0), (r - b, 0), (r - k, k), (r, b), (r2, h - b), (r2 - k, h - k), (r2 - b, h), (0, h)]
        else:
            prof = [(0, 0), (r, 0), (r2, h), (0, h)]
        if centre:
            prof = [(a, z - h / 2) for a, z in prof]
        self.lathe(prof, mat, seg=seg, loc=loc, rot=rot, M=M)

    def rod(self, p0, p1, r, mat, seg=12, bevel=0.0):
        M, length = along(p0, p1)
        self.cyl(r, length, mat=mat, seg=seg, bevel=bevel, M=M)

    def lathe(self, prof, mat, seg=32, loc=(0, 0, 0), rot=(0, 0, 0), bands=None, M=None, scale=(1, 1, 1)):
        """Spins (radius, z) points about Z. bands = {segment index: material} for stripes."""
        bm = bmesh.new()
        ang = [2 * math.pi * j / seg for j in range(seg)]
        rings = []
        for r, z in prof:
            rings.append([bm.verts.new((0, 0, z))] if r < 1e-6 else [bm.verts.new((r * math.cos(a), r * math.sin(a), z)) for a in ang])
        for k in range(len(prof) - 1):
            A, B = rings[k], rings[k + 1]
            idx = self.slot((bands or {}).get(k, mat))
            for j in range(seg):
                j2 = (j + 1) % seg
                if len(A) == 1 and len(B) == 1:
                    continue
                f = bm.faces.new((A[0], B[j], B[j2]) if len(A) == 1 else (A[j], A[j2], B[0]) if len(B) == 1 else (A[j], A[j2], B[j2], B[j]))
                f.material_index = idx
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        T = xf(loc, rot, scale)
        self._merge(bm, None, M @ T if M is not None else T)

    def sphere(self, r, loc=(0, 0, 0), mat=None, scale=(1, 1, 1), rot=(0, 0, 0), seg=24, rings=14, M=None):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
        T = xf(loc, rot, scale)
        self._merge(bm, mat, M @ T if M is not None else T)

    def tube(self, pts, r, mat, seg=10, closed=False, M=None, caps=True):
        """Round section swept along points; r may be a list (one radius per point)."""
        pts = [Vector(p) for p in pts]
        n = len(pts)
        bm = bmesh.new()
        ang = [2 * math.pi * j / seg for j in range(seg)]
        tang = []
        for i in range(n):
            a = pts[i - 1] if (i > 0 or closed) else pts[i]
            b = pts[(i + 1) % n] if (i < n - 1 or closed) else pts[i]
            tang.append((b - a).normalized())
        ref = tang[0].orthogonal().normalized()
        rings = []
        for i in range(n):
            t = tang[i]
            ref = (ref - t * ref.dot(t)).normalized()
            bi = t.cross(ref)
            rr = r[i] if isinstance(r, (list, tuple)) else r
            rings.append([bm.verts.new(pts[i] + (ref * math.cos(a) + bi * math.sin(a)) * rr) for a in ang])
        for i in range(n if closed else n - 1):
            A, B = rings[i], rings[(i + 1) % n]
            for j in range(seg):
                j2 = (j + 1) % seg
                bm.faces.new((A[j], A[j2], B[j2], B[j]))
        if not closed and caps:
            bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self._merge(bm, mat, M)

    def strip(self, pts, width, thick, mat, side=(1, 0, 0), M=None):
        """Flat band (strap, towel, belt, hanging cloth) along points; its width runs along `side`."""
        pts = [Vector(p) for p in pts]
        side = Vector(side).normalized()
        n = len(pts)
        bm = bmesh.new()
        rings = []
        for i, pt in enumerate(pts):
            t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            nrm = t.cross(side).normalized()
            a, b = side * width / 2, nrm * thick / 2
            rings.append([bm.verts.new(pt + s) for s in (-a - b, a - b, a + b, -a + b)])
        for i in range(n - 1):
            A, B = rings[i], rings[i + 1]
            for j in range(4):
                bm.faces.new((A[j], A[(j + 1) % 4], B[(j + 1) % 4], B[j]))
        bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self._merge(bm, mat, M)

    def torus(self, R, r, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, seg=24, sub=8, scale=(1, 1, 1), M=None):
        T = xf(loc, rot, scale)
        self.tube(arc((0, 0, 0), R, 0, 360 - 360 / seg, seg - 1), r, mat, seg=sub, closed=True, M=M @ T if M is not None else T)

    def chain(self, p0, p1, mat, pitch=0.042, wire=0.0055):
        """Oval links, every second one turned a quarter."""
        M, length = along(p0, p1)
        n = max(1, round(length / pitch))
        for i in range(n):
            T = M @ xf((0, 0, (i + 0.5) * length / n), (90, 0, 90 * (i % 2)), (0.62, 1.0, 1.0))
            self.torus(pitch * 0.72, wire, mat=mat, seg=10, sub=5, M=T)

    # flat printed things ---------------------------------------------------
    def sign(self, w, h, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, uv=(0, 0, 1, 1), M=None, double=False):
        """Upright rectangle in the local XZ plane, printed side towards -Y, centred on loc."""
        bm = bmesh.new()
        layer = bm.loops.layers.uv.new("UVMap")
        vs = [bm.verts.new(p) for p in ((-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2))]
        f = bm.faces.new(vs)
        u0, v0, u1, v1 = uv
        for lp, c in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
            lp[layer].uv = c
        if double:
            vs2 = [bm.verts.new(v.co + Vector((0, 0.002, 0))) for v in vs]
            f2 = bm.faces.new(vs2[::-1])
            for lp, c in zip(f2.loops, ((u0, v1), (u1, v1), (u1, v0), (u0, v0))):
                lp[layer].uv = c
        T = xf(loc, rot)
        self._merge(bm, mat, M @ T if M is not None else T, smooth=False)

    def label(self, r, w, h, z, mat, ang=0.0, n=10, M=None, lift=0.0015):
        """Printed patch bent round a cylinder of radius r about Z; ang 0 faces -Y, positive turns towards +X."""
        bm = bmesh.new()
        layer = bm.loops.layers.uv.new("UVMap")
        rr = r + lift
        half = w / (2 * r)
        cols = []
        for i in range(n + 1):
            a = math.radians(ang) - half + 2 * half * i / n
            cols.append((bm.verts.new((rr * math.sin(a), -rr * math.cos(a), z - h / 2)), bm.verts.new((rr * math.sin(a), -rr * math.cos(a), z + h / 2))))
        for i in range(n):
            f = bm.faces.new((cols[i][0], cols[i + 1][0], cols[i + 1][1], cols[i][1]))
            for lp, c in zip(f.loops, ((i / n, 0), ((i + 1) / n, 0), ((i + 1) / n, 1), (i / n, 1))):
                lp[layer].uv = c
        self._merge(bm, mat, M)

    def floor(self, w, d, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, uv=(0, 0, 1, 1)):
        """Flat rectangle in XY, printed side up (top of the picture towards +Y)."""
        self.sign(w, d, loc=loc, rot=(rot[0] - 90, rot[1], rot[2]), mat=mat, uv=uv)

    def grid(self, w, h, nx, ny, bar, depth, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, frame=None):
        """Lattice in the local XZ plane: nx x ny openings (windows, shoji, shelves)."""
        frame = frame or bar
        T = xf(loc, rot)
        for i in range(nx + 1):
            t = frame if i in (0, nx) else bar
            self.box((t, depth, h), (-w / 2 + i * w / nx, 0, 0), mat=mat, bevel=0.002, M=T)
        for j in range(ny + 1):
            t = frame if j in (0, ny) else bar
            self.box((w + frame, depth, t), (0, 0, -h / 2 + j * h / ny), mat=mat, bevel=0.002, M=T)

    # result ----------------------------------------------------------------
    def finish(self, coll=None, loc=(0, 0, 0), rot_z=0.0, weighted=True):
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        bpy.data.meshes.remove(self._tmp)
        for m in self.mats:
            me.materials.append(m)
        me.set_sharp_from_angle(angle=math.radians(self.sharp))
        ob = bpy.data.objects.new(self.name, me)
        (coll or bpy.context.scene.collection).objects.link(ob)
        if weighted:
            mod = ob.modifiers.new("Normals", 'WEIGHTED_NORMAL')
            mod.keep_sharp, mod.weight = True, 50
        ob.location, ob.rotation_euler = loc, (0, 0, math.radians(rot_z))
        return ob


def copy(ob, loc, rot_z=0.0, coll=None, scale=1.0, rot=None):
    """Instance sharing the mesh."""
    o = ob.copy()
    for c in (coll,) if coll else ob.users_collection:
        c.objects.link(o)
    o.location = loc
    o.rotation_euler = [math.radians(a) for a in rot] if rot else (0, 0, math.radians(rot_z))
    o.scale = (scale,) * 3
    return o


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    par = parent or bpy.context.scene.collection
    if c.name not in par.children:
        par.children.link(c)
    return c


def area(name, loc, target, watts, color=(1, 1, 1), size=1.0, size_y=None, coll=None, shadow=True, spec=1.0):
    li = bpy.data.lights.new(name, 'AREA')
    li.energy, li.color, li.size = watts, color, size
    if size_y:
        li.shape, li.size_y = 'RECTANGLE', size_y
    li.use_shadow, li.specular_factor = shadow, spec
    return _lamp(name, li, loc, target, coll)


def spot(name, loc, target, watts, color=(1, 1, 1), angle=50.0, blend=0.6, coll=None, shadow=True, soft=0.15, spec=1.0):
    li = bpy.data.lights.new(name, 'SPOT')
    li.energy, li.color, li.spot_size, li.spot_blend, li.shadow_soft_size = watts, color, math.radians(angle), blend, soft
    li.use_shadow, li.specular_factor = shadow, spec
    return _lamp(name, li, loc, target, coll)


def point(name, loc, watts, color=(1, 1, 1), coll=None, shadow=False, soft=0.1, spec=1.0):
    li = bpy.data.lights.new(name, 'POINT')
    li.energy, li.color, li.shadow_soft_size, li.use_shadow, li.specular_factor = watts, color, soft, shadow, spec
    return _lamp(name, li, loc, None, coll)


def _lamp(name, li, loc, target, coll):
    ob = bpy.data.objects.new(name, li)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    if target is not None:
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob
