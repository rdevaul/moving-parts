"""STL parsing and mesh analytics shared by the scorers.

Pure stdlib. ASCII and binary STL are both supported. STL has no shared
vertex table, so "welding" is done by quantising vertex coordinates to a
tolerance grid (see weld_eps); everything downstream operates on the welded
index space.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field


@dataclass
class Tri:
    a: int
    b: int
    c: int


@dataclass
class Mesh:
    name: str
    verts: list = field(default_factory=list)  # list of (x, y, z) tuples
    tris: list = field(default_factory=list)   # list of Tri (welded indices)
    weld_eps: float = 1e-6


# ---------------------------------------------------------------- parsing

def _read_ascii(path: str) -> list:
    tris = []  # raw triangles as (v0, v1, v2) coordinate tuples
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            toks = line.split()
            if len(toks) == 4 and toks[0] == "vertex":
                try:
                    v = tuple(float(t) for t in toks[1:4])
                except ValueError:
                    continue
                tris.append(v)
    if len(tris) % 3 != 0:
        raise ValueError(f"{path}: ASCII STL has {len(tris)} vertices, not a multiple of 3")
    return [(tris[i], tris[i + 1], tris[i + 2]) for i in range(0, len(tris), 3)]


def _read_binary(path: str) -> list:
    with open(path, "rb") as fh:
        fh.read(80)
        (count,) = struct.unpack("<I", fh.read(4))
        raw = fh.read(50 * count)
    if len(raw) < 50 * count:
        raise ValueError(f"{path}: truncated binary STL (expected {count} triangles)")
    tris = []
    for i in range(count):
        vals = struct.unpack("<12fH", raw[50 * i: 50 * i + 50])
        x0, y0, z0, x1, y1, z1, x2, y2, z2 = vals[3:12]
        tris.append(((x0, y0, z0), (x1, y1, z1), (x2, y2, z2)))
    return tris


def load_stl(path: str, weld_eps: float = 1e-6) -> Mesh:
    with open(path, "rb") as fh:
        head = fh.read(80)
    ascii_stl = head[:5].lower() == b"solid" and not _looks_binary(path)
    raw = _read_ascii(path) if ascii_stl else _read_binary(path)
    if not raw:
        raise ValueError(f"{path}: mesh has no triangles")

    mesh = Mesh(name=path, weld_eps=weld_eps)
    key_to_idx = {}
    for tri in raw:
        idx = []
        for v in tri:
            key = tuple(round(c / weld_eps) for c in v)
            if key not in key_to_idx:
                key_to_idx[key] = len(mesh.verts)
                mesh.verts.append(v)
            idx.append(key_to_idx[key])
        mesh.tris.append(Tri(*idx))
    return mesh


def _looks_binary(path: str) -> bool:
    """Heuristic: a binary STL's declared triangle count matches the file size."""
    import os
    size = os.path.getsize(path)
    if size < 84:
        return False
    with open(path, "rb") as fh:
        fh.read(80)
        (count,) = struct.unpack("<I", fh.read(4))
    return size == 84 + 50 * count


# ---------------------------------------------------------------- analytics

def bounds(mesh: Mesh) -> tuple:
    """Global AABB as ((xmin, ymin, zmin), (xmax, ymax, zmax))."""
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for v in mesh.verts:
        for i in range(3):
            lo[i] = min(lo[i], v[i])
            hi[i] = max(hi[i], v[i])
    return (lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2])


def components(mesh: Mesh) -> list:
    """Edge-connected components as lists of triangle indices.

    Two triangles are in the same component only if they share an edge
    (welded vertices at both ends). Sharing a single vertex is not enough:
    two solids that touch at one point -- a "bowtie" -- are two islands, and
    each is a closed manifold shell, so a vertex-connectivity grouping would
    report one watertight island and pass a part that prints as two pieces.
    Solids that touch along an edge are one component, and the edge shows
    up as non-manifold in edge_defects.
    """
    parent = list(range(len(mesh.tris)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    first_user = {}  # undirected edge -> first triangle that used it
    for idx, t in enumerate(mesh.tris):
        for u, v in ((t.a, t.b), (t.b, t.c), (t.c, t.a)):
            key = (u, v) if u < v else (v, u)
            other = first_user.setdefault(key, idx)
            if other != idx:
                union(other, idx)

    groups = {}
    for idx in range(len(mesh.tris)):
        groups.setdefault(find(idx), []).append(idx)
    return list(groups.values())


def tri_area(p0, p1, p2) -> float:
    ux, uy, uz = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    vx, vy, vz = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)


def signed_volume(mesh: Mesh, tri_ids) -> float:
    """Signed volume via the divergence theorem; positive for outward normals."""
    vol = 0.0
    for i in tri_ids:
        t = mesh.tris[i]
        p0, p1, p2 = mesh.verts[t.a], mesh.verts[t.b], mesh.verts[t.c]
        vol += (
            p0[0] * (p1[1] * p2[2] - p1[2] * p2[1])
            - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
            + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])
        )
    return vol / 6.0


def surface_area(mesh: Mesh, tri_ids) -> float:
    return sum(
        tri_area(mesh.verts[mesh.tris[i].a], mesh.verts[mesh.tris[i].b], mesh.verts[mesh.tris[i].c])
        for i in tri_ids
    )


def island_bounds(mesh: Mesh, tri_ids) -> tuple:
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for i in tri_ids:
        t = mesh.tris[i]
        for vid in (t.a, t.b, t.c):
            v = mesh.verts[vid]
            for axis in range(3):
                lo[axis] = min(lo[axis], v[axis])
                hi[axis] = max(hi[axis], v[axis])
    return (lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2])


def edge_defects(mesh: Mesh, tri_ids) -> dict:
    """Watertightness proxies, measured on the mesh.

    boundary_edges: edges belonging to exactly one triangle (open shell).
    nonmanifold_edges: edges belonging to more than two triangles.
    mixed_orientation: closed edges whose two uses run in opposite winding
        order relative to each other (flip normals) — a shell can be
        topologically closed but geometrically inconsistent.
    """
    # canonical (undirected) edge -> (uses, directions seen)
    edges = {}
    for i in tri_ids:
        t = mesh.tris[i]
        for u, v in ((t.a, t.b), (t.b, t.c), (t.c, t.a)):
            key = (u, v) if u < v else (v, u)
            uses, dirs = edges.setdefault(key, (0, set()))
            edges[key] = (uses + 1, dirs | {(u, v)})

    boundary = 0
    nonmanifold = 0
    mixed = 0
    for uses, dirs in edges.values():
        if uses == 1:
            boundary += 1
        elif uses > 2:
            nonmanifold += 1
        elif len(dirs) != 2:
            # closed edge but both triangles wind it the same way
            mixed += 1

    return {
        "boundary_edges": boundary,
        "nonmanifold_edges": nonmanifold,
        "mixed_orientation_edges": mixed,
    }


# A fixed, deliberately irrational-looking direction: rays along it are very
# unlikely to graze an edge or vertex of axis-aligned CAD geometry.
_RAY_DIR = (0.5773502691896258, 0.5345224838248488, 0.6172133998483676)


def point_inside(mesh: Mesh, tri_ids, point, bbox=None) -> bool:
    """Ray-parity point-in-solid test against the closed shell `tri_ids`.

    Counts crossings of a ray from `point` (Moller-Trumbore). Orientation of
    the shell does not matter. Assumes the shell is closed.
    """
    if bbox is not None:
        lo, hi = bbox
        if any(point[k] < lo[k] or point[k] > hi[k] for k in range(3)):
            return False
    dx, dy, dz = _RAY_DIR
    ox, oy, oz = point
    crossings = 0
    for i in tri_ids:
        t = mesh.tris[i]
        p0, p1, p2 = mesh.verts[t.a], mesh.verts[t.b], mesh.verts[t.c]
        e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
        hx, hy, hz = dy * e2[2] - dz * e2[1], dz * e2[0] - dx * e2[2], dx * e2[1] - dy * e2[0]
        a = e1[0] * hx + e1[1] * hy + e1[2] * hz
        if abs(a) < 1e-15:
            continue  # ray parallel to the triangle
        f = 1.0 / a
        sx, sy, sz = ox - p0[0], oy - p0[1], oz - p0[2]
        u = f * (sx * hx + sy * hy + sz * hz)
        if u < 0.0 or u > 1.0:
            continue
        qx, qy, qz = sy * e1[2] - sz * e1[1], sz * e1[0] - sx * e1[2], sx * e1[1] - sy * e1[0]
        v = f * (dx * qx + dy * qy + dz * qz)
        if v < 0.0 or u + v > 1.0:
            continue
        if f * (e2[0] * qx + e2[1] * qy + e2[2] * qz) > 0.0:
            crossings += 1
    return crossings % 2 == 1
