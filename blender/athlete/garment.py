"""Fight Motion athlete - helpers shared by the garment builders (runs inside Blender)."""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from common import *  # noqa


class Skin:
    """The finished body: arrays, joints, weights, ray casts."""

    def __init__(self):
        self.ob, self.arm = bpy.data.objects["FM_Body"], bpy.data.objects["FM_Rig"]
        me = self.ob.data
        n = len(me.vertices)
        co = np.empty(n * 3); me.vertices.foreach_get("co", co); self.co = co.reshape(-1, 3)
        self.H = {b.name: np.array(b.head_local) for b in self.arm.data.bones}
        self.T = {b.name: np.array(b.tail_local) for b in self.arm.data.bones}
        self.polys = [p.vertices[:] for p in me.polygons]
        self.names = [g.name for g in self.ob.vertex_groups if g.name in self.H]
        col = {g.index: self.names.index(g.name) for g in self.ob.vertex_groups if g.name in self.H}
        self.W = np.zeros((n, len(self.names)))
        for v in me.vertices:
            for g in v.groups:
                if g.group in col:
                    self.W[v.index, col[g.group]] = g.weight
        self.W /= np.maximum(self.W.sum(1), 1e-9)[:, None]
        self.bvh = BVHTree.FromPolygons([Vector(c) for c in self.co], self.polys)
        nr = np.empty(n * 3); me.vertices.foreach_get("normal", nr); self.nr = nr.reshape(-1, 3)

    def w(self, *names):
        return self.W[:, [self.names.index(k) for k in names]].sum(1)

    def cast(self, o, d, far=1.0):
        h = self.bvh.ray_cast(Vector(o), Vector(d), far)
        return None if h[0] is None else np.array(h[0])

    def nearest(self, p):
        loc, nrm, idx, dist = self.bvh.find_nearest(Vector(p))
        return np.array(loc), np.array(nrm), idx, dist

    def weights_at(self, P):
        out = np.zeros((len(P), len(self.names)))
        for i, p in enumerate(P):
            loc, _, idx, _ = self.nearest(p)
            vi = list(self.polys[idx])
            d = np.linalg.norm(self.co[vi] - loc, axis=1)
            k = 1.0 / np.maximum(d, 1e-5) ** 2
            out[i] = (self.W[vi] * k[:, None]).sum(0) / k.sum()
        return out


def edge_ring(bm, start_edge, v0, limit=400):
    """Closed quad edge loop through start_edge beginning at v0 (list of vertices) or None."""
    loop, cur = [v0, start_edge.other_vert(v0)], start_edge
    while loop[-1] is not v0 and len(loop) < limit:
        x = loop[-1]
        if len(x.link_edges) != 4:
            return None
        nxt = [f for f in x.link_edges if not (set(f.link_faces) & set(cur.link_faces))]
        if len(nxt) != 1:
            return None
        cur = nxt[0]; loop.append(cur.other_vert(x))
    return loop[:-1] if loop[-1] is v0 else None


def rings_around(bm, sel, size=None, maxn=400):
    """All closed edge loops through the vertices that satisfy sel(v)."""
    found, seen = [], set()
    for v in bm.verts:
        if not sel(v):
            continue
        for e in v.link_edges:
            if e in seen:
                continue
            r = edge_ring(bm, e, v, maxn)
            if r is None:
                continue
            es = {bm.edges.get((r[i], r[(i + 1) % len(r)])) for i in range(len(r))}
            seen |= es
            if size is None or size[0] <= len(r) <= size[1]:
                found.append(r)
    return found


def flood(bm, seed, rings):
    """Faces reachable from the seed face without crossing the given vertex rings."""
    stop = {frozenset((r[i], r[(i + 1) % len(r)])) for r in rings for i in range(len(r))}
    todo, out = [seed], {seed}
    while todo:
        f = todo.pop()
        for e in f.edges:
            if frozenset(e.verts) in stop:
                continue
            for g in e.link_faces:
                if g not in out:
                    out.add(g); todo.append(g)
    return out


def set_weights(ob, W, names, limit=4):
    ob.vertex_groups.clear()
    gs = [ob.vertex_groups.new(name=k) for k in names]
    top = np.argsort(-W, axis=1)[:, :limit]
    for i in range(len(W)):
        s = W[i, top[i]].sum()
        for j in top[i]:
            if W[i, j] / s > 0.004:
                gs[j].add([i], float(W[i, j] / s), 'REPLACE')


def smooth_weights(W, ed, n, iters=4, mask=None):
    deg = degrees_of(ed, n)
    for _ in range(iters):
        q = 0.5 * W + 0.5 * neighbours_mean(W, ed, deg)
        W = q if mask is None else W + (q - W) * mask[:, None]
    return W / np.maximum(W.sum(1), 1e-9)[:, None]


def make_object(name, verts, faces, W=None, names=None, arm=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if W is not None:
        set_weights(ob, W, names)
    if arm is not None:
        bind(ob, arm)
    return ob


def bind(ob, arm):
    ob.parent = arm
    m = ob.modifiers.new("Armature", 'ARMATURE'); m.object = arm


def fix_normals(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free(); ob.data.update()


def mesh_stats(ob):
    """Topology report: quads, triangles, boundary and non-manifold edges, zero-area faces."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    r = dict(verts=len(bm.verts), faces=len(bm.faces), quads=sum(len(f.verts) == 4 for f in bm.faces), tris=sum(len(f.verts) == 3 for f in bm.faces),
             ngons=sum(len(f.verts) > 4 for f in bm.faces), boundary=sum(e.is_boundary for e in bm.edges),
             nonmanifold=sum(len(e.link_faces) > 2 for e in bm.edges), loose=sum(not v.link_faces for v in bm.verts),
             degenerate=sum(f.calc_area() < 1e-9 for f in bm.faces))
    bm.free()
    return r


def finish(objs, filename):
    for o in objs:
        print("FM_TOPO", o.name, mesh_stats(o))
    keep = set(objs)
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    for o in objs:
        o.parent = None; o.modifiers.clear()
    for blk in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials):
        for d in list(blk):
            if d.users == 0:
                blk.remove(d)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, filename))
    print("FM_SAVED", filename)
