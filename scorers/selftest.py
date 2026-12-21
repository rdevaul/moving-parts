#!/usr/bin/env python3
"""Selftest for the scorers layer: builds synthetic meshes/sources in memory
(or tmpfiles where a path is required) and asserts the expected verdicts.

Run:  python3 scorers/selftest.py
Exit 0 = toolchain healthy.
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bed_fit
import dsl_unused_bindings
import kinematics_check
import mesh_bore_probe
import mesh_face_probe
import mesh_islands

FAILURES = []


def expect(name: str, cond: bool, detail: str = ""):
    status = "ok" if cond else "FAIL"
    print(f"[{status}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------- builders

def box_tris(x0, y0, z0, x1, y1, z1):
    """12 triangles, outward normals, for an axis-aligned box."""
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [  # (a, b, c, d) quads, wound CCW seen from outside
        (0, 3, 2, 1),  # z0 bottom
        (4, 5, 6, 7),  # z1 top
        (0, 1, 5, 4),  # y0
        (2, 3, 7, 6),  # y1
        (1, 2, 6, 5),  # x1
        (0, 4, 7, 3),  # x0
    ]
    tris = []
    for a, b, c, d in faces:
        tris.append((v[a], v[b], v[c]))
        tris.append((v[a], v[c], v[d]))
    return tris


def cylinder_tris(r, h, segs=32, z0=0.0, blocked_cap=False):
    """Open-ended tube (side wall + ring caps) if blocked_cap is False;
    a cap spanning r=0 (blocked bore) if True."""
    z1 = z0 + h
    side, caps = [], []
    for i in range(segs):
        a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * ((i + 1) % segs) / segs
        p00 = (r * math.cos(a0), r * math.sin(a0), z0)
        p01 = (r * math.cos(a1), r * math.sin(a1), z0)
        p10 = (r * math.cos(a0), r * math.sin(a0), z1)
        p11 = (r * math.cos(a1), r * math.sin(a1), z1)
        side += [(p00, p01, p11), (p00, p11, p10)]
        if blocked_cap:
            caps += [(p00, (0, 0, z0), p01), (p11, (0, 0, z1), p10)]
        else:
            rm = r * 0.5
            q00 = (rm * math.cos(a0), rm * math.sin(a0), z0)
            q01 = (rm * math.cos(a1), rm * math.sin(a1), z0)
            q10 = (rm * math.cos(a0), rm * math.sin(a0), z1)
            q11 = (rm * math.cos(a1), rm * math.sin(a1), z1)
            caps += [(p01, p00, q00), (p01, q00, q01),  # bottom ring (down)
                     (p10, p11, q11), (p10, q11, q10)]  # top ring (up)
    return side + caps


def flip(tris):
    """Reverse the winding of every triangle (turns a shell inside-out)."""
    return [(a, c, b) for (a, b, c) in tris]


def fan_capped_cylinder_tris(r, h, segs=32):
    """Solid cylinder whose end caps are fans of rim vertices only -- no
    vertex on the axis. This is how many CAD exporters triangulate a disc."""
    def ring(z):
        return [(r * math.cos(2 * math.pi * i / segs),
                 r * math.sin(2 * math.pi * i / segs), z) for i in range(segs)]
    b, t = ring(0.0), ring(h)
    tris = []
    for i in range(segs):
        j = (i + 1) % segs
        tris += [(b[i], b[j], t[j]), (b[i], t[j], t[i])]
    for i in range(1, segs - 1):
        tris += [(b[0], b[i + 1], b[i]), (t[0], t[i], t[i + 1])]
    return tris


def revolve_tris(profile, segs=64, z_shift=0.0):
    """Closed solid of revolution about Z from a closed (radius, z) profile.

    Points on the axis (radius 0) are allowed; collapsed triangles are
    dropped. Winding is fixed up afterwards so normals point outward."""
    tris = []
    n = len(profile)
    for k in range(n):
        (r0, z0), (r1, z1) = profile[k], profile[(k + 1) % n]
        for i in range(segs):
            a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * ((i + 1) % segs) / segs
            p00 = (r0 * math.cos(a0), r0 * math.sin(a0), z0 + z_shift)
            p01 = (r0 * math.cos(a1), r0 * math.sin(a1), z0 + z_shift)
            p10 = (r1 * math.cos(a0), r1 * math.sin(a0), z1 + z_shift)
            p11 = (r1 * math.cos(a1), r1 * math.sin(a1), z1 + z_shift)
            for t in ((p00, p10, p11), (p00, p11, p01)):
                if len({t[0], t[1], t[2]}) == 3:
                    tris.append(t)
    vol = sum(a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
              + a[2] * (b[0] * c[1] - b[1] * c[0]) for a, b, c in tris)
    return tris if vol > 0 else flip(tris)


def washer_tris(r, R, t, segs=64, z0=0.0):
    """Disc of radius R and thickness t with a through-hole of radius r on Z."""
    return revolve_tris([(r, 0.0), (R, 0.0), (R, t), (r, t)], segs, z0)


def write_stl(path: str, tris):
    with open(path, "w") as fh:
        fh.write("solid test\n")
        for t in tris:
            fh.write("  facet normal 0 0 0\n    outer loop\n")
            for v in t:
                fh.write(f"      vertex {v[0]!r} {v[1]!r} {v[2]!r}\n")
            fh.write("    endloop\n  endfacet\n")
        fh.write("endsolid test\n")


# ---------------------------------------------------------------- tests

def test_islands():
    with tempfile.TemporaryDirectory() as td:
        p1 = os.path.join(td, "single.stl")
        write_stl(p1, box_tris(0, 0, 0, 10, 20, 30))
        r = mesh_islands.analyze(p1)
        expect("islands: single box -> 1 island", r["island_count"] == 1)
        expect("islands: single box watertight", r["watertight"])
        expect("islands: signed volume positive (outward normals)",
               abs(r["islands"][0]["signed_volume_mm3"] - 6000.0) < 1e-6,
               f"got {r['islands'][0]['signed_volume_mm3']}")
        expect("islands: surface area 2*(10*20+10*30+20*30)=2200",
               abs(r["islands"][0]["surface_area_mm2"] - 2200.0) < 1e-6)
        expect("islands: gate pass", r["gate_pass"])

        p2 = os.path.join(td, "double.stl")
        write_stl(p2, box_tris(0, 0, 0, 10, 10, 10) + box_tris(50, 0, 0, 60, 10, 10))
        r = mesh_islands.analyze(p2)
        expect("islands: two boxes -> 2 islands", r["island_count"] == 2)
        expect("islands: two-box gate fails (single-island)", not r["gate_pass"])

        # open shell: drop one face of the box -> boundary edges
        p3 = os.path.join(td, "open.stl")
        full = box_tris(0, 0, 0, 10, 10, 10)
        write_stl(p3, full[:8])  # keep 4 quads, drop 2 -> open shell
        r = mesh_islands.analyze(p3)
        expect("islands: open shell detected as not watertight",
               not r["watertight"] and r["islands"][0]["defects"]["boundary_edges"] > 0)

        # closed shell with one triangle's winding flipped: zero boundary edges,
        # so boundary-edge counting alone would pass it. mixed_orientation catches it.
        p4 = os.path.join(td, "flipped.stl")
        tris = box_tris(0, 0, 0, 10, 10, 10)
        tris[0] = (tris[0][0], tris[0][2], tris[0][1])
        write_stl(p4, tris)
        r = mesh_islands.analyze(p4)
        d = r["islands"][0]["defects"]
        expect("islands: flipped triangle is topologically closed",
               d["boundary_edges"] == 0 and d["nonmanifold_edges"] == 0)
        expect("islands: flipped triangle caught by mixed_orientation",
               d["mixed_orientation_edges"] > 0 and not r["watertight"],
               f"mixed={d['mixed_orientation_edges']}")

        # every triangle flipped: closed, consistently wound, but inside-out
        p5 = os.path.join(td, "inverted.stl")
        write_stl(p5, flip(box_tris(0, 0, 0, 10, 10, 10)))
        r = mesh_islands.analyze(p5)
        expect("islands: inside-out shell is watertight but fails on orientation",
               r["watertight"] and r["inverted_count"] == 1 and not r["gate_pass"],
               f"roles={[i['role'] for i in r['islands']]}")

        # sealed internal void: one printed part, two shells
        p6 = os.path.join(td, "void.stl")
        write_stl(p6, box_tris(0, 0, 0, 20, 20, 20) + flip(box_tris(5, 5, 5, 15, 15, 15)))
        r = mesh_islands.analyze(p6)
        expect("islands: sealed cavity is not a second island",
               r["island_count"] == 1 and r["cavity_count"] == 1 and r["gate_pass"],
               f"islands={r['island_count']} cavities={r['cavity_count']}")
        expect("islands: cavity subtracts from net volume (8000 - 1000)",
               abs(r["net_volume_mm3"] - 7000.0) < 1e-6, f"got {r['net_volume_mm3']}")

        # a solid nested inside a solid (outward inner shell) is two islands
        p7 = os.path.join(td, "nested.stl")
        write_stl(p7, box_tris(0, 0, 0, 20, 20, 20) + box_tris(5, 5, 5, 15, 15, 15))
        r = mesh_islands.analyze(p7)
        expect("islands: outward shell inside a solid is a second island",
               r["island_count"] == 2 and not r["gate_pass"])

        # an inside-out shell beside (not inside) a solid is inverted, not a cavity
        p8 = os.path.join(td, "beside.stl")
        write_stl(p8, box_tris(0, 0, 0, 20, 20, 20) + flip(box_tris(50, 0, 0, 55, 5, 5)))
        r = mesh_islands.analyze(p8)
        expect("islands: inward shell outside every solid is inverted",
               r["inverted_count"] == 1 and r["cavity_count"] == 0 and not r["gate_pass"])

        # two closed boxes touching at a single corner vertex: each shell is
        # manifold, so vertex connectivity saw one watertight island and
        # passed it. It prints as two pieces: two islands, gate fails.
        p9 = os.path.join(td, "bowtie.stl")
        write_stl(p9, box_tris(0, 0, 0, 10, 10, 10) + box_tris(10, 10, 10, 20, 20, 20))
        r = mesh_islands.analyze(p9)
        expect("islands: solids touching at one vertex are two islands",
               r["island_count"] == 2 and not r["gate_pass"],
               f"islands={r['island_count']} gate_pass={r['gate_pass']}")

        # two boxes sharing one edge: one component, and the edge is used by
        # four triangles -> non-manifold -> not watertight
        p10 = os.path.join(td, "edge_touch.stl")
        write_stl(p10, box_tris(0, 0, 0, 10, 10, 10) + box_tris(10, 10, 0, 20, 20, 10))
        r = mesh_islands.analyze(p10)
        expect("islands: solids sharing an edge -> non-manifold, gate fails",
               not r["watertight"] and not r["gate_pass"]
               and any(i["defects"]["nonmanifold_edges"] > 0 for i in r["islands"]),
               f"watertight={r['watertight']}")

        # a vertex 40 nm from a corner of the top face, the gap yapCAD's dual
        # contouring leaves (yapCAD#121): closed as written, and collapsed
        # onto the corner (float32 far from the origin) it leaves two
        # zero-area triangles and non-manifold edges
        def short_edge_box(gap):
            v = box_tris(0, 0, 0, 10, 10, 10)
            a, b, c, d = (0, 0, 10), (10, 0, 10), (10, 10, 10), (0, 10, 10)
            q = (gap, gap, 10)
            top = [t for t in v if all(p[2] == 10 for p in t)]
            return [t for t in v if t not in top] + [(q, a, b), (q, b, c), (q, c, d), (q, d, a)]
        p11 = os.path.join(td, "short_edge.stl")
        write_stl(p11, short_edge_box(2.8e-5))
        r = mesh_islands.analyze(p11)
        expect("islands: a 40 nm edge welds apart at 1e-6, mesh closed",
               r["gate_pass"] and r["degenerate_triangles"] == 0
               and r["closed_without_degenerate"] is None, f"gate_pass={r['gate_pass']}")
        write_stl(p11, short_edge_box(0.0))
        r = mesh_islands.analyze(p11)
        expect("islands: collapsed short edge fails, diagnosed as zero-area triangles only",
               not r["gate_pass"] and r["degenerate_triangles"] == 2 and r["closed_without_degenerate"],
               f"degenerate={r['degenerate_triangles']} closed_without={r['closed_without_degenerate']}")
        expect("islands: a real hole is not diagnosed as collapsed edges",
               mesh_islands.analyze(p3)["closed_without_degenerate"] is None)


def test_bed_fit():
    with tempfile.TemporaryDirectory() as td:
        # the 316 mm lesson, as a slender bar: too long for X or Y, but a
        # slicer turns it onto the diagonal (316 cos45 + 10 sin45 = 230.5)
        p = os.path.join(td, "big.stl")
        write_stl(p, box_tris(0, 0, 0, 316, 10, 10))
        r = bed_fit.check(p, (256.0, 256.0, 260.0))
        expect("bed_fit: 316 x 10 bar fails axis-aligned, overhang 60 mm",
               not r["fits_fixed_orientation"] and abs(r["overhang_mm"][0] - 60.0) < 1e-9)
        expect("bed_fit: 316 x 10 bar fits turned about Z (near 45 deg)",
               r["gate_pass"] and r["fits_z_rotation"] and 30 < r["z_rotation_deg"] < 60
               and max(r["z_rotated_dims_mm"][:2]) <= 256.05,
               f"angle={r['z_rotation_deg']} dims={r['z_rotated_dims_mm']}")
        r = bed_fit.check(p, (256.0, 256.0, 260.0), z_rotate=False)
        expect("bed_fit: --no-z-rotate keeps the axis-aligned verdict", not r["gate_pass"])

        # 316 x 100: at 45 deg the footprint is 294 x 294, and every other
        # angle makes one side longer -> no turn fits
        pw = os.path.join(td, "wide.stl")
        write_stl(pw, box_tris(0, 0, 0, 316, 100, 10))
        r = bed_fit.check(pw, (256.0, 256.0, 260.0))
        expect("bed_fit: 316 x 100 plate fits no rotation about Z",
               not r["gate_pass"] and r["fits_z_rotation"] is False,
               f"best dims={r['z_rotated_dims_mm']}")

        # longer than the bed diagonal (362 mm) -> fails
        pd = os.path.join(td, "diag.stl")
        write_stl(pd, box_tris(0, 0, 0, 370, 4, 4))
        expect("bed_fit: 370 mm bar (longer than the diagonal) fails",
               not bed_fit.check(pd, (256.0, 256.0, 260.0))["gate_pass"])

        # a part exported already turned 30 deg: its axis-aligned bbox is
        # 266 x 211, too wide; some turn about Z fits it (the search returns
        # the turn with the most margin, not necessarily the original one)
        pr = os.path.join(td, "turned.stl")
        c30, s30 = math.cos(math.radians(30)), math.sin(math.radians(30))
        turned = [tuple((c30 * x - s30 * y, s30 * x + c30 * y, z) for (x, y, z) in t)
                  for t in box_tris(-125, -50, 0, 125, 50, 10)]
        write_stl(pr, turned)
        r = bed_fit.check(pr, (256.0, 256.0, 260.0))
        expect("bed_fit: part exported at 30 deg fits when turned back",
               not r["fits_fixed_orientation"] and r["gate_pass"]
               and max(r["z_rotated_dims_mm"][:2]) <= 256.05,
               f"angle={r['z_rotation_deg']} dims={r['z_rotated_dims_mm']}")

        # too tall: turning about Z cannot help; laying it on another face
        # would, but that changes the declared print orientation (advice only).
        # Bed 256 x 256 x 200, so a 230 mm tall part fits lying down.
        pt = os.path.join(td, "tall.stl")
        write_stl(pt, box_tris(0, 0, 0, 10, 10, 230))
        r = bed_fit.check(pt, (256.0, 256.0, 200.0), allow_rotate=True)
        expect("bed_fit: too-tall part fails; laying it down is advice only",
               not r["gate_pass"] and r["fits_z_rotation"] is False and r["fits_any_rotation"],
               f"rotations={len(r['fit_rotations'])}")

        ps = os.path.join(td, "small.stl")
        write_stl(ps, box_tris(0, 0, 0, 200, 200, 200))
        expect("bed_fit: 200^3 part passes", bed_fit.check(ps, (256.0, 256.0, 260.0))["gate_pass"])

        # placement is not fit: slicers re-place parts, and parts are often
        # exported centred on the origin or in assembly coordinates
        p3 = os.path.join(td, "centred.stl")
        write_stl(p3, box_tris(-5, -5, -5, 5, 5, 5))
        r = bed_fit.check(p3, (256.0, 256.0, 260.0))
        expect("bed_fit: origin-centred part passes, with a placement warning",
               r["gate_pass"] and r["z_below_floor"] and r["warnings"])

        p4 = os.path.join(td, "two_parts.stl")
        write_stl(p4, box_tris(0, 0, 0, 10, 10, 10) + box_tris(50, 0, 0, 60, 10, 10))
        r = bed_fit.check(p4, (256.0, 256.0, 260.0))
        expect("bed_fit: multi-island file is warned about",
               r["islands"] == 2 and any("islands" in w for w in r["warnings"]))

        p5 = os.path.join(td, "void.stl")
        write_stl(p5, box_tris(0, 0, 0, 20, 20, 20) + flip(box_tris(5, 5, 5, 15, 15, 15)))
        r = bed_fit.check(p5, (256.0, 256.0, 260.0))
        expect("bed_fit: a sealed cavity is not a second part",
               r["islands"] == 1 and not r["warnings"], f"warnings={r['warnings']}")


def test_bore_probe():
    with tempfile.TemporaryDirectory() as td:
        open_p = os.path.join(td, "open.stl")
        write_stl(open_p, cylinder_tris(5.0, 10.0))
        r = mesh_bore_probe.probe(open_p, (0, 0, 0), (0, 0, 1), max_radius=20.0)
        expect("bore: open tube -> open (ring closure faces, inner edge 2.5 mm)",
               r["open"] and abs(r["min_radius_mm"] - 2.5) < 1e-9,
               f"min r = {r['min_radius_mm']}")
        chord = 2.5 * math.cos(math.pi / 32)  # inner edge of a 32-gon ring
        expect("bore: open tube clearance is the inner polygon's chord distance",
               abs(r["clearance_radius_mm"] - chord) < 1e-9, f"got {r['clearance_radius_mm']}")

        blocked_p = os.path.join(td, "blocked.stl")
        write_stl(blocked_p, cylinder_tris(5.0, 10.0, blocked_cap=True))
        r = mesh_bore_probe.probe(blocked_p, (0, 0, 0), (0, 0, 1))
        expect("bore: blocked cap -> blocked", not r["open"] and r["min_radius_mm"] < 1e-9,
               f"min r = {r['min_radius_mm']}")

        # the cap has no vertex on the axis; the axis still pierces it
        fan_p = os.path.join(td, "fan.stl")
        write_stl(fan_p, fan_capped_cylinder_tris(5.0, 10.0))
        r = mesh_bore_probe.probe(fan_p, (0, 0, 0), (0, 0, 1))
        expect("bore: fan-triangulated cap (no axis vertex) -> blocked",
               not r["open"] and r["blocked_at_mm"] == [0.0, 10.0],
               f"open={r['open']} blocked_at={r.get('blocked_at_mm')}")

        # same solid probed along X through its side: no closure face near
        # the axis, but the line runs through the solid's wall -> blocked
        r = mesh_bore_probe.probe(fan_p, (0, 0, 5), (1, 0, 0), max_radius=1.0)
        expect("bore: probe through a solid side wall -> no closure faces, blocked",
               r["bore_faces"] == 0 and not r["open"] and r["blocked_at_mm"] == [-5.0, 5.0],
               f"faces={r['bore_faces']} open={r['open']} blocked_at={r.get('blocked_at_mm')}")

        # real through-hole r 2.75 in a 6 mm disc; probe axis tilted 0.3 deg
        # (inside T3's +/-0.5 deg): still found with the default 1 deg window,
        # lost with the old ~0.08 deg one
        washer_p = os.path.join(td, "washer.stl")
        write_stl(washer_p, washer_tris(2.75, 10.0, 6.0))
        tilt = math.radians(0.3)
        tdir = (math.sin(tilt), 0.0, math.cos(tilt))
        r = mesh_bore_probe.probe(washer_p, (0, 0, 0), tdir, max_radius=20.0)
        expect("bore: hole 0.3 deg off the probe axis is found (angle tol 1 deg)",
               r["open"] and abs(r["clearance_radius_mm"] - 2.75 * math.cos(math.pi / 64)) < 0.05,
               f"open={r['open']} clearance={r.get('clearance_radius_mm')}")
        r = mesh_bore_probe.probe(washer_p, (0, 0, 0), tdir, max_radius=20.0, angle_tol_deg=0.05)
        expect("bore: same hole with a 0.05 deg window -> not found", r["bore_faces"] == 0)

        # an unrelated body further along the same line blocks the infinite
        # axis, not the bore: --span confines the probe to the bore
        assy_p = os.path.join(td, "assy.stl")
        write_stl(assy_p, washer_tris(2.75, 10.0, 6.0) + box_tris(-5, -5, 50, 5, 5, 60))
        r = mesh_bore_probe.probe(assy_p, (0, 0, 0), (0, 0, 1), max_radius=20.0)
        expect("bore: whole line through an assembly reads the far body as blocked",
               not r["open"] and r["blocked_at_mm"] == [50.0, 60.0], f"blocked_at={r['blocked_at_mm']}")
        r = mesh_bore_probe.probe(assy_p, (0, 0, 0), (0, 0, 1), max_radius=20.0, span=(-1, 7))
        expect("bore: span confined to the bore -> open", r["open"], f"blocked_at={r['blocked_at_mm']}")

        # blind bore closed only by an oblique face (drill-point style cone
        # roof): no axis-perpendicular face crosses the axis, but it is shut
        cone_p = os.path.join(td, "cone_roof.stl")
        write_stl(cone_p, revolve_tris([(2.75, 0.0), (10.0, 0.0), (10.0, 6.0), (0.0, 12.0),
                                        (0.0, 8.0), (2.75, 6.0)]))
        r = mesh_bore_probe.probe(cone_p, (0, 0, 0), (0, 0, 1), max_radius=20.0)
        expect("bore: bore shut by an oblique (cone) face -> blocked",
               not r["open"] and r["blocked_at_mm"] == [8.0, 12.0],
               f"open={r['open']} blocked_at={r.get('blocked_at_mm')}")

        # the CLI must take negative vectors without "=": "--span -16,16"
        import subprocess
        cli = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh_bore_probe.py")
        moved = os.path.join(td, "washer_neg.stl")
        write_stl(moved, washer_tris(2.75, 10.0, 6.0, z0=-6.0))
        out = subprocess.run([sys.executable, cli, moved, "--axis-origin", "-0,0,-6",
                              "--axis-dir", "0,0,-1", "--span", "-1,0", "--max-radius", "20"],
                             capture_output=True, text=True)
        expect("bore: CLI accepts negative --axis-origin/--span values", out.returncode == 0
               and "OPEN" in out.stdout, (out.stdout + out.stderr).strip()[-120:])

        none_p = os.path.join(td, "box.stl")
        write_stl(none_p, box_tris(0, 0, 0, 10, 10, 10))
        r = mesh_bore_probe.probe(none_p, (50, 50, 0), (0, 0, 1), max_radius=20.0)
        expect("bore: axis off the mesh -> not present", r["bore_faces"] == 0 and not r["open"])


def test_face_probe():
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "box.stl")
        write_stl(p, box_tris(0, 0, 0, 10, 20, 30))
        r = mesh_face_probe.probe(p, 30.0)
        expect("face probe: top face found", r["hit"] and r["triangles"] == 2)
        expect("face probe: top face area 200 mm^2",
               abs(r["total_area_mm2"] - 200.0) < 1e-6, f"got {r['total_area_mm2']}")
        expect("face probe: top face faces up",
               abs(r["up_area_mm2"] - 200.0) < 1e-6 and r["down_area_mm2"] == 0.0)
        r = mesh_face_probe.probe(p, 42.0)
        expect("face probe: miss reported", not r["hit"])

        # box 0..60: side-wall triangle centroids sit at z = 20 and z = 40
        p2 = os.path.join(td, "tall.stl")
        write_stl(p2, box_tris(0, 0, 0, 10, 10, 60))
        r = mesh_face_probe.probe(p2, 40.0)
        expect("face probe: wall triangles whose centroid hits z are not faces",
               not r["hit"], f"triangles={r['triangles']}")
        r = mesh_face_probe.probe(p2, 0.0)
        expect("face probe: bottom face faces down",
               r["hit"] and abs(r["down_area_mm2"] - 100.0) < 1e-6 and r["up_area_mm2"] == 0.0)

        # T0's plate top is z = 6 +/-0.2. A top at 6.1 is in tolerance: the
        # default 1e-4 window misses it; the brief's window finds it and
        # reports where it actually is.
        p3 = os.path.join(td, "plate61.stl")
        write_stl(p3, box_tris(0, 0, 0, 60, 40, 6.1))
        r = mesh_face_probe.probe(p3, 6.0)
        expect("face probe: in-tolerance face missed by the default window", not r["hit"])
        r = mesh_face_probe.probe(p3, 6.0, z_tol=0.2)
        expect("face probe: brief tolerance window finds it at its real z",
               r["hit"] and len(r["levels"]) == 1 and abs(r["levels"][0]["z"] - 6.1) < 1e-9
               and abs(r["levels"][0]["up_area_mm2"] - 2400.0) < 1e-6,
               f"levels={r['levels']}")


YAPCAD_DEAD = """\
module arm_base

command BASE(width: float = 40.0) -> solid:
    let xm_pocket: solid = box(10.0, 10.0, 5.0)
    let xm_thru: solid = cylinder(4.0, 20.0)
    let top_thru: solid = cylinder(2.0, 20.0)
    let base: solid = box(width, width, 10.0)
    emit base

command PLATE() -> solid:
    let plate: solid = box(30.0, 30.0, 3.0)
    let xm_pocket: solid = box(5.0, 5.0, 2.0)
    emit difference(plate, xm_pocket)
"""

YAPCAD_CLEAN = """\
module arm_base

command BASE(width: float = 40.0) -> solid:
    let xm_pocket: solid = box(10.0, 10.0, 5.0)
    let base: solid = box(width, width, 10.0)
    base = difference(base, xm_pocket)
    emit base
"""

YAPCAD_REASSIGN_ONLY = """\
module arm_base

command BASE() -> solid:
    let spare: solid = box(1.0, 1.0, 1.0)
    spare = box(2.0, 2.0, 2.0)
    let base: solid = box(4.0, 4.0, 4.0)
    emit base
"""


def _yapcad_available() -> bool:
    try:
        dsl_unused_bindings._import_yapcad_dsl()
        return True
    except ImportError:
        return False


def test_unused_bindings():
    with tempfile.TemporaryDirectory() as td:
        def src(name, text):
            p = os.path.join(td, name)
            with open(p, "w") as fh:
                fh.write(text)
            return p

        # yapCAD DSL, parsed by yapCAD's own parser
        if not _yapcad_available():
            expect("unused[yapcad]: yapcad.dsl importable (install yapCAD or set YAPCAD_SRC)", False)
        else:
            r = dsl_unused_bindings.check(src("robot_arm.dsl", YAPCAD_DEAD))
            expect("unused[yapcad]: catches the robot_arm dead locals",
                   r["grammar"] == "yapcad"
                   and set(r["unused"]) == {"BASE.xm_pocket", "BASE.xm_thru", "BASE.top_thru"},
                   f"got {r['unused']}")
            expect("unused[yapcad]: same name applied in another command does not mask it",
                   "PLATE.xm_pocket" not in r["unused"] and "BASE.xm_pocket" in r["unused"])
            r = dsl_unused_bindings.check(src("clean.dsl", YAPCAD_CLEAN))
            expect("unused[yapcad]: applied cut passes", r["pass"], f"unused={r['unused']}")
            r = dsl_unused_bindings.check(src("reassign.dsl", YAPCAD_REASSIGN_ONLY))
            expect("unused[yapcad]: rebinding is not a use",
                   set(r["unused"]) == {"BASE.spare"}, f"got {r['unused']}")
            bad = src("broken.dsl", "module m\ncommand X( -> solid:\n")
            try:
                dsl_unused_bindings.check(bad)
                failed_closed = False
            except Exception:
                failed_closed = True
            expect("unused[yapcad]: unparseable source raises (fails closed)", failed_closed)

        # Python build scripts: scoped
        r = dsl_unused_bindings.check(src("build.py",
            "import cad\n"
            "def base():\n"
            "    xm_pocket = cad.box(10, 10, 5)\n"
            "    return cad.box(40, 40, 10)\n"
            "def plate():\n"
            "    xm_pocket = cad.box(5, 5, 2)\n"
            "    return cad.box(30, 30, 3).cut(xm_pocket)\n"
            "for i in range(3):\n"
            "    base()\n"))
        expect("unused[python]: dead local caught despite same name used elsewhere",
               set(r["unused"]) == {"base.xm_pocket"}, f"got {r['unused']}")

        # raw fallback understands typed lets and ignores keyword args / comments
        r = dsl_unused_bindings.check(src("raw.dsl",
            "let xm_pocket: solid = box(10, 10, 5)\n"
            "base := box(40, 40,\n"
            "    height=10)\n"
            "# xm_pocket is mentioned only in this comment\n"
            "cut(base, base)\n"), grammar="raw")
        expect("unused[raw]: typed let caught, keyword arg and comment ignored",
               list(r["unused"]) == ["xm_pocket"], f"got {r['unused']}")

        r = dsl_unused_bindings.check(src("alien.dsl", "solid { cube [1 1 1] }\n"), grammar="raw")
        expect("unused[raw]: recognising no bindings fails closed",
               not r["pass"] and "error" in r)


def _four_bar():
    """T1's crank-rocker as cadbakeoff-kinematics/1: one closed loop."""
    def rev(name, parent, child, origin, actuated, pos=0.0):
        return {"name": name, "type": "revolute", "parent": parent, "child": child,
                "origin": origin, "axis": [0, 0, 1], "limits_deg": [-180, 180],
                "position_deg": pos, "actuated": actuated}
    return {
        "schema": "cadbakeoff-kinematics/1", "units": "mm", "frame": "T1 brief",
        "links": [{"name": n, "parts": [n]} for n in ("ground", "crank", "coupler", "rocker")],
        "joints": [rev("A", "ground", "crank", [0, 0, 0], True, 90.0),
                   rev("B", "crank", "coupler", [0, 25, 0], False),
                   rev("C", "coupler", "rocker", [62.12, 57.27, 0], False),
                   rev("D", "ground", "rocker", [80, 0, 0], False)],
    }


def _gripper():
    """Two prismatic jaws, the second geared to the first (mimic)."""
    def jaw(name, axis, **extra):
        j = {"name": name, "type": "prismatic", "parent": "palm", "child": name,
             "origin": [0, 0, 0], "axis": axis, "limits_mm": [0, 40], "position_mm": 10}
        j.update(extra)
        return j
    return {
        "schema": "cadbakeoff-kinematics/1", "units": "mm", "frame": "test",
        "links": [{"name": n, "parts": [n]} for n in ("palm", "jaw_l", "jaw_r")],
        "joints": [jaw("jaw_l", [0, 1, 0], actuated=True),
                   jaw("jaw_r", [0, -1, 0], actuated=False, mimic={"joint": "jaw_l", "ratio": 1.0})],
        "tool_point": {"link": "palm", "origin": [0, 0, 50]},
    }


def test_kinematics():
    import copy
    import json as _json
    with tempfile.TemporaryDirectory() as td:
        def run(name, doc, **kw):
            path = os.path.join(td, name)
            with open(path, "w") as fh:
                _json.dump(doc, fh)
            return kinematics_check.check(path, **kw)

        r = run("fourbar.json", _four_bar())
        expect("kinematics: four-bar (closed loop) passes", r["pass"], f"errors={r['errors']}")
        expect("kinematics: four-bar has one loop, driven at A",
               r["closed_loops"] == 1 and len(r["loop_closing_joints"]) == 1
               and r["actuated_joints"] == ["A"] and r["root"] == "ground",
               f"loops={r['closed_loops']} closing={r['loop_closing_joints']} act={r['actuated_joints']}")

        r = run("gripper.json", _gripper())
        expect("kinematics: mimic-coupled prismatic gripper passes",
               r["pass"] and r["mimic_joints"] == ["jaw_r"], f"errors={r['errors']}")

        bad = _four_bar()
        del bad["joints"][1]["actuated"]
        r = run("no_actuated.json", bad)
        expect("kinematics: movable joint without `actuated` fails",
               not r["pass"] and any("actuated" in e for e in r["errors"]))

        bad = _gripper()
        bad["joints"][0]["limits_deg"] = bad["joints"][0].pop("limits_mm")
        r = run("wrong_units.json", bad)
        expect("kinematics: prismatic joint with degree fields fails",
               not r["pass"] and any("limits_deg" in e for e in r["errors"]), f"errors={r['errors']}")

        bad = _gripper()
        bad["joints"][1]["mimic"]["joint"] = "jaw_x"
        r = run("bad_mimic.json", bad)
        expect("kinematics: mimic of an unknown joint fails",
               not r["pass"] and any("unknown joint" in e for e in r["errors"]))

        bad = _four_bar()
        bad["links"].append({"name": "loose", "parts": ["loose"]})
        r = run("two_roots.json", bad)
        expect("kinematics: a link no joint reaches fails (two roots)",
               not r["pass"] and any("root" in e for e in r["errors"]), f"errors={r['errors']}")

        rnd = _four_bar()
        rnd["joints"][3].update(parent="rocker", child="ground")  # listed round the loop
        r = run("round_loop.json", rnd)
        expect("kinematics: loop listed round the loop, no `root`, fails with a hint",
               not r["pass"] and any('"root"' in e for e in r["errors"]), f"errors={r['errors']}")
        rnd["root"] = "ground"
        r = run("round_loop_root.json", rnd)
        expect("kinematics: loop listed round the loop with `root` passes",
               r["pass"] and r["root"] == "ground" and r["closed_loops"] == 1, f"errors={r['errors']}")
        rnd["root"] = "earth"
        r = run("round_loop_badroot.json", rnd)
        expect("kinematics: `root` naming an unlisted link fails",
               not r["pass"] and any("earth" in e for e in r["errors"]))
        rnd["root"] = "ground"
        rnd["links"].append({"name": "loose", "parts": ["loose"]})
        r = run("round_loop_loose.json", rnd)
        expect("kinematics: with `root`, a link no joint reaches still fails",
               not r["pass"] and any("not connected" in e for e in r["errors"]), f"errors={r['errors']}")

        bad = _four_bar()
        bad["joints"][0]["position_deg"] = 200
        r = run("out_of_range.json", bad)
        expect("kinematics: position outside limits fails",
               not r["pass"] and any("outside" in e for e in r["errors"]))

        parts = os.path.join(td, "parts")
        os.mkdir(parts)
        for n in ("ground", "crank", "coupler"):
            open(os.path.join(parts, n + ".stl"), "w").close()
        bom = os.path.join(td, "bom.csv")
        with open(bom, "w") as fh:
            fh.write("item,qty,description,manufacturer,part_number,standard\n")
        r = run("fourbar_parts.json", copy.deepcopy(_four_bar()), parts_dir=parts, bom_path=bom)
        expect("kinematics: link part missing from out/parts and the BOM fails",
               not r["pass"] and any("'rocker'" in e for e in r["errors"]), f"errors={r['errors']}")


def test_binary_stl():
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "bin.stl")
        tris = box_tris(0, 0, 0, 10, 10, 10)
        with open(p, "wb") as fh:
            fh.write(b"binary test".ljust(80, b"\0"))
            fh.write(struct.pack("<I", len(tris)))
            for t in tris:
                fh.write(struct.pack("<12fH", 0, 0, 0,
                                     *t[0], *t[1], *t[2], 0))
        r = mesh_islands.analyze(p)
        expect("binary STL parses and gates pass",
               r["gate_pass"] and abs(r["islands"][0]["signed_volume_mm3"] - 1000.0) < 1e-6)


def test_score_cell_t4():
    """score_cell on a synthetic T4 workspace: glob checks over agent-named
    parts, the BOM contract, BOM items present as assembly bodies, and the
    kinematics check, each with a negative case."""
    import json as _json
    import shutil
    import score_cell
    checks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tasks", "checks", "T4.json")
    kin = {"schema": "cadbakeoff-kinematics/1", "units": "mm", "frame": "T4 brief", "root": "base",
           "links": [{"name": "base", "parts": ["base_plate", "screw_m3x10"]},
                     {"name": "turret", "parts": ["turret", "servo_a1"]}],
           "joints": [{"name": "a1", "type": "revolute", "parent": "base", "child": "turret",
                       "origin": [0, 0, 0], "axis": [0, 0, 1], "limits_deg": [-170, 170],
                       "position_deg": 0, "actuated": True}],
           "tool_point": {"link": "turret", "origin": [0, 0, 50]}}
    header = "item,qty,description,manufacturer,part_number,standard\n"
    good_bom = (header + "servo_a1,1,Dynamixel MX-106R servo,ROBOTIS,MX-106R,\n"
                "screw_m3x10,2,Socket head cap screw M3x10,,,ISO 4762 M3x10\n")

    def ws(td, name, bom=good_bom, drop=(), big=False):
        root = os.path.join(td, name)
        for d in ("src/parts", "src/assembly"):
            os.makedirs(os.path.join(root, d))
        write_stl(os.path.join(root, "src/parts/base_plate.stl"), box_tris(-50, -50, 0, 50, 50, 10))
        write_stl(os.path.join(root, "src/parts/turret.stl"),
                  box_tris(0, 0, 0, 400 if big else 60, 60, 40))
        bodies = {"base_plate": box_tris(-50, -50, 0, 50, 50, 10), "turret": box_tris(-30, -30, 10, 30, 30, 50),
                  "servo_a1": box_tris(-20, -20, 12, 20, 20, 40),
                  "screw_m3x10-1": box_tris(40, 40, 10, 43, 43, 20), "screw_m3x10-2": box_tris(-43, -43, 10, -40, -40, 20)}
        for b, t in bodies.items():
            if b not in drop:
                write_stl(os.path.join(root, f"src/assembly/{b}.stl"), t)
        with open(os.path.join(root, "src/kinematics.json"), "w") as fh:
            _json.dump(kin, fh)
        with open(os.path.join(root, "src/bom.csv"), "w") as fh:
            fh.write(bom)
        with open(os.path.join(root, "src/pour.json"), "w") as fh:
            _json.dump({"schema": "cadbakeoff-pour/1", "scene": {},
                        "waypoints": [{"name": "home", "joints": {}, "tool_point": [0, 0, 50]},
                                      {"name": "turn", "joints": {"a1": 90}, "tool_point": [0, 0, 50]}]}, fh)
        with open(os.path.join(root, "NOTES.md"), "w") as fh:
            fh.write("pose: home\n")
        with open(os.path.join(root, "build.sh"), "w") as fh:
            fh.write("set -e\nmkdir -p out/parts out/assembly out/renders\n"
                     "cp src/parts/*.stl out/parts/\ncp src/assembly/*.stl out/assembly/\n"
                     "cp src/kinematics.json src/bom.csv src/pour.json out/\n: > out/renders/assembly.png\n")
        return root

    def gate(r, gid):
        return r["gates"].get(gid, {}).get("status")

    import importlib.util
    sim = bool(importlib.util.find_spec("numpy") and importlib.util.find_spec("fcl"))
    with tempfile.TemporaryDirectory() as td:
        r = score_cell.score(ws(td, "good"), checks, source_only=True)
        # the turret has no gripper and no pour, so the replay-backed checks
        # other than FK, pour_precision, and required_range_of_motion (no a1 ... a6, no poses) fail
        # by design; they must still be scored, not crash
        replay = {c["id"]: c["status"] for c in r["checks"] if c["scorer"] == "replay"}
        other = [(c["id"], c["status"]) for c in r["checks"]
                 if c["scorer"] != "replay" and c["id"] not in ("pour_precision", "required_range_of_motion")
                 and c["status"] not in ("pass", "info", "not_scored")]
        expect("score_cell T4: synthetic good cell passes every gate and non-replay check",
               all(g["status"] == "pass" for g in r["gates"].values()) and not other,
               f"gates={ {k: v['status'] for k, v in r['gates'].items()} } checks={other}")
        if sim:
            expect("score_cell T4: replay checks are scored (FK passes, the missing pour fails)",
                   replay.get("fk_from_annotations") == "pass" and replay.get("reach_and_pour") == "fail"
                   and "error" not in replay.values(), str(replay))
        else:
            print("[skip] score_cell T4 replay checks: need numpy and python-fcl")
        simc = {c["id"]: c["status"] for c in r["checks"] if c["scorer"] == "sim"}
        if sim and importlib.util.find_spec("mujoco"):
            expect("score_cell T4: simulation checks are scored, not errors",
                   set(simc) == {"range_of_motion", "required_range_of_motion", "static_loads_workspace", "dynamic_loads",
                                 "pour_precision"}
                   and "error" not in simc.values(), str(simc))
        else:
            print("[skip] score_cell T4 simulation checks: need numpy, python-fcl and mujoco")
        kc = [c for c in r["checks"] if c["id"] == "kinematics_structure"]
        expect("score_cell T4: kinematics check ran and passed", kc and kc[0]["status"] == "pass", str(kc))

        r = score_cell.score(ws(td, "missing_body", drop=("screw_m3x10-2",)), checks, source_only=True)
        expect("score_cell T4: a BOM item short of bodies fails the stand-ins gate",
               gate(r, "cots_standins_present") == "fail" and r["verdict"] == "fail")

        r = score_cell.score(ws(td, "bad_bom", bom=header + "mystery_bolt,4,a bolt,,,\n"), checks, source_only=True)
        expect("score_cell T4: an unidentified BOM row fails the BOM gate",
               gate(r, "bom_machine_checkable") == "fail")

        r = score_cell.score(ws(td, "big", big=True), checks, source_only=True)
        expect("score_cell T4: a 400 mm part fails the bed gate over the glob",
               gate(r, "printed_parts_fit_bed") == "fail"
               and r["gates"]["printed_parts_fit_bed"]["detail"]["failed"] == ["parts/turret.stl"])

        empty = ws(td, "no_parts")
        shutil.rmtree(os.path.join(empty, "src/parts"))
        os.makedirs(os.path.join(empty, "src/parts"))
        with open(os.path.join(empty, "build.sh")) as fh:
            body = fh.read().replace("cp src/parts/*.stl out/parts/\n", "")
        with open(os.path.join(empty, "build.sh"), "w") as fh:
            fh.write(body)
        r = score_cell.score(empty, checks, source_only=True)
        expect("score_cell T4: no printed parts fails the glob gates (min_files)",
               gate(r, "printed_parts_watertight_single_solid") == "fail")

def test_kinematic_replay():
    """kinematic_replay on two synthetic arms with known answers: a geared
    shoulder for statics, tipping, limits, table collision and FK; a lift and
    roll gripper for the grasp and the pour geometry."""
    import importlib.util
    import json as _json
    if not (importlib.util.find_spec("numpy") and importlib.util.find_spec("fcl")):
        print("[skip] kinematic_replay: needs numpy and python-fcl")
        return
    import kinematic_replay as kr
    header = "item,qty,description,manufacturer,part_number,standard\n"

    def cell(td, name, links, joints, tool, pour, printed, bodies, bom=""):
        out = os.path.join(td, name, "out")
        for d in ("parts", "assembly"):
            os.makedirs(os.path.join(out, d))
        for b, t in bodies.items():
            write_stl(os.path.join(out, "assembly", b + ".stl"), t)
            if b in printed:
                write_stl(os.path.join(out, "parts", b + ".stl"), t)
        kin = {"schema": "cadbakeoff-kinematics/1", "units": "mm", "frame": "T4 brief", "root": "base",
               "links": links, "joints": joints, "tool_point": tool}
        for f, obj in (("kinematics.json", kin), ("pour.json", pour)):
            with open(os.path.join(out, f), "w") as fh:
                _json.dump(obj, fh)
        with open(os.path.join(out, "bom.csv"), "w") as fh:
            fh.write(header + bom)
        catalog = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cots", "catalog.json")
        props = os.path.join(os.path.dirname(catalog), "standins", "props")
        return kr.run(os.path.join(out, "kinematics.json"), os.path.join(out, "assembly"),
                      os.path.join(out, "pour.json"), props, catalog)

    # --- A: a 780 mm beam on a shoulder (axis -Y at z 120), driven 5:1 by a pinion
    beam = box_tris(0, -20, 100, 780, 20, 140)
    base_bodies = {"base_plate": box_tris(-100, -100, 0, 100, 100, 20),
                   "ballast": box_tris(-95, -95, 20, -15, 95, 100)}
    ballast_bom = "ballast,1,steel block 80x190x80,,,EN 10058 S235JR\n"

    def shoulder(td, name, geared=True, ballast=True, extra_wp=(), claim=(0, 0, 890), stray=False, cut=False):
        bodies = dict(base_bodies, arm_beam=beam, pinion=box_tris(-60, -20, 110, -40, 20, 130))
        if not ballast:
            del bodies["ballast"]
        if stray:
            bodies["loose_screw"] = box_tris(300, 200, 0, 305, 205, 10)
        links = [{"name": "base", "parts": ["base_plate"], "bodies": [b for b in ("base_plate", "ballast") if b in bodies]},
                 {"name": "pinion", "parts": ["pinion"], "bodies": ["pinion"]},
                 {"name": "arm", "parts": ["arm_beam"], "bodies": ["arm_beam"]}]
        # cut: a2 hangs the arm from itself, so the arm, and the tool point on it, has no pose
        a2 = {"name": "a2", "type": "revolute", "parent": "arm" if cut else "base", "child": "arm", "origin": [0, 0, 120],
              "axis": [0, -1, 0], "limits_deg": [-30, 90], "position_deg": 0, "actuated": not geared}
        p2 = {"name": "p2", "type": "revolute", "parent": "base", "child": "pinion", "origin": [-50, 0, 120],
              "axis": [0, -1, 0], "limits_deg": [-500, 500], "position_deg": 0, "actuated": geared}
        if geared:
            a2["mimic"] = {"joint": "p2", "ratio": -0.2}
        drive = (lambda a: {"p2": -5 * a}) if geared else (lambda a: {"a2": a})
        wps = [{"name": "home", "joints": drive(0)}, {"name": "up", "joints": drive(90), "tool_point": list(claim)}]
        wps += [{"name": n, "joints": drive(a)} for n, a in extra_wp]
        pour = {"schema": "cadbakeoff-pour/1", "scene": {}, "waypoints": wps}
        return cell(td, name, links, [a2, p2], {"link": "arm", "origin": [770, 0, 120]}, pour,
                    {"base_plate", "arm_beam", "pinion"}, bodies, ballast_bom if ballast else "")

    with tempfile.TemporaryDirectory() as td:
        r = shoulder(td, "geared")
        beam_g = 780 * 40 * 40 * kr.PETG_G_MM3 * 0.6
        tau = 9.81 * (beam_g / 1000 * 0.390 + 1.0 * 0.770)  # at the shoulder, 1 kg at the tool point
        motor = r["load_case"]["motor_torque_Nm"]
        expect("replay: holding torque reaches the motor through the 5:1 mimic ratio",
               set(motor) == {"p2"} and abs(abs(motor["p2"]) - tau / 5) < 0.01, f"{motor} want {tau / 5:.3f}")
        masses = {"plate": 200 * 200 * 20 * kr.PETG_G_MM3 * 0.6, "ballast": 80 * 190 * 80 * kr.STEEL_G_MM3,
                  "pinion": 20 * 40 * 20 * kr.PETG_G_MM3 * 0.6, "beam": beam_g, "load": 1000.0}
        com_x = (masses["beam"] * 390 + masses["load"] * 770 - masses["pinion"] * 50
                 - masses["ballast"] * 55) / sum(masses.values())
        expect("replay: tipping margin is the COM's distance to the footprint edge",
               abs(r["load_case"]["stability_margin_mm"] - (100 - com_x)) < 0.2,
               f"{r['load_case']['stability_margin_mm']} want {100 - com_x:.1f}")
        expect("replay: geared, ballasted shoulder passes torque, stability, FK, limits, collisions",
               all(r["checks"][k] for k in ("torque_within_stall", "stable", "fk_matches_claims",
                                            "within_limits", "no_collisions", "load_at_0.75m")),
               str(r["checks"]))
        expect("replay: a shoulder with no overlapping bodies passes interference_assembled_pose",
               r["groups"]["interference_assembled_pose"] and r["assembled_contacts"]["error"] is None,
               str(r["assembled_contacts"].get("counts")))
        robot_kg = (sum(masses.values()) - masses["load"]) / 1000
        expect("replay: robot mass is every assembly body, the payload not included",
               abs(r["load_case"]["robot_mass_kg"] - robot_kg) < 0.01
               and abs(r["load_case"]["system_mass_kg"] - robot_kg - 1.0) < 0.01,
               f"{r['load_case']['robot_mass_kg']} want {robot_kg:.3f}")
        expect("replay: a robot over 10 kg fails total_mass, and only that group",
               robot_kg > kr.MAX_ROBOT_MASS_KG and not r["checks"]["robot_mass_within_10kg"]
               and not r["groups"]["total_mass"] and r["groups"]["static_stability"], str(r["groups"]))
        r = shoulder(td, "direct", geared=False)
        expect("replay: the same load on a direct-drive MX-106R fails the torque check",
               not r["checks"]["torque_within_stall"] and abs(abs(r["load_case"]["motor_torque_Nm"]["a2"]) - tau) < 0.01)
        r = shoulder(td, "no_ballast", ballast=False)
        expect("replay: without the ballast the arm tips", not r["checks"]["stable"],
               f"margin {r['load_case']['stability_margin_mm']}")
        expect("replay: without the ballast the robot is under 10 kg",
               r["checks"]["robot_mass_within_10kg"] and r["load_case"]["robot_mass_kg"] < 2.0,
               str(r["load_case"]["robot_mass_kg"]))
        r = shoulder(td, "dive", extra_wp=[("dive", -30)])
        expect("replay: lowering the beam into the table is a collision",
               "arm_beam / table" in r["collisions"] and r["checks"]["within_limits"], str(list(r["collisions"])))
        r = shoulder(td, "over", extra_wp=[("over", -40)])
        expect("replay: a mimic driven past its own limit is a limit violation",
               not r["checks"]["within_limits"] and any(v.startswith("a2=") for v in r["limit_violations"]))
        r = shoulder(td, "claim", claim=(0, 0, 880))
        expect("replay: a tool_point claim 10 mm off fails the FK check",
               not r["checks"]["fk_matches_claims"] and abs(r["tool_point_claim_max_error_mm"] - 10) < 0.01)
        r = shoulder(td, "stray", stray=True)
        expect("replay: an assembly body on no link is an error", any("on no link" in e for e in r["errors"]))
        r = shoulder(td, "cut", cut=True)
        expect("replay: a link not connected to the root fails every group, without a traceback",
               r["unposed_links"] == ["arm"] and not any(r["groups"].values())
               and all(v is None for v in r["checks"].values()) and any("cannot be posed" in e for e in r["errors"]),
               f"{r.get('unposed_links')} {r['groups']} {r['errors']}")
        if importlib.util.find_spec("mujoco"):
            import arm_sim
            out = os.path.join(td, "cut", "out")
            catalog = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cots", "catalog.json")
            s = arm_sim.run(os.path.join(out, "kinematics.json"), os.path.join(out, "assembly"),
                            os.path.join(out, "pour.json"), catalog,
                            os.path.join(os.path.dirname(catalog), "standins", "props"), samples=30, forward=False)
            expect("arm_sim: a link not connected to the root is refused, without a traceback",
                   s["unposed_links"] == ["arm"] and not s["pass"] and s["checks"] == {}, str(s["errors"]))

    # --- B: lift (prismatic Z) and roll (about X through the grip) with two fixed jaws
    def pourer(td, name, gap=0.5, cup_y=-97.0, roll=120):
        jy = 32.5 + gap
        bodies = dict(base_bodies, lifter=box_tris(0, -10, 30, 20, 10, 50),
                      jaw_a=box_tris(490, jy, 90, 510, jy + 10, 110), jaw_b=box_tris(490, -jy - 10, 90, 510, -jy, 110))
        links = [{"name": "base", "parts": ["base_plate"], "bodies": ["base_plate", "ballast"]},
                 {"name": "lifter", "parts": ["lifter"], "bodies": ["lifter"]},
                 {"name": "grip", "parts": [], "bodies": []},
                 {"name": "jaw_a", "parts": ["jaw_a"], "bodies": ["jaw_a"]},
                 {"name": "jaw_b", "parts": ["jaw_b"], "bodies": ["jaw_b"]}]
        joints = [{"name": "lift", "type": "prismatic", "parent": "base", "child": "lifter", "origin": [0, 0, 0],
                   "axis": [0, 0, 1], "limits_mm": [0, 300], "position_mm": 0, "actuated": True},
                  {"name": "roll", "type": "revolute", "parent": "lifter", "child": "grip", "origin": [500, 0, 100],
                   "axis": [1, 0, 0], "limits_deg": [-10, 170], "position_deg": 0, "actuated": True},
                  {"name": "ja", "type": "fixed", "parent": "grip", "child": "jaw_a", "origin": [0, 0, 0], "axis": [0, 0, 1]},
                  {"name": "jb", "type": "fixed", "parent": "grip", "child": "jaw_b", "origin": [0, 0, 0], "axis": [0, 0, 1]}]
        pour = {"schema": "cadbakeoff-pour/1",
                "scene": {"bottle": {"prop": "water_bottle_500ml", "at": [500, 0, 0]},
                          "cup": {"prop": "cup", "at": [500, cup_y, 0]}},
                "carry": {"object": "bottle", "link": "grip", "grasp": "grasp"},
                "waypoints": [{"name": "grasp", "joints": {"lift": 0, "roll": 0}},
                              {"name": "lift", "joints": {"lift": 150, "roll": 0}},
                              {"name": "tilt", "joints": {"lift": 150, "roll": roll}}]}
        return cell(td, name, links, joints, {"link": "grip", "origin": [500, 0, 100]}, pour,
                    {"base_plate", "lifter", "jaw_a", "jaw_b"}, bodies, ballast_bom)

    with tempfile.TemporaryDirectory() as td:
        r = pourer(td, "good")
        expect("replay: two-jaw grasp, lift, roll to 120 deg over the cup passes the pour checks",
               all(r["checks"][k] for k in ("grasp_contact", "pour_reaches_min_tilt", "pour_mouth_over_cup",
                                            "no_collisions", "within_limits")),
               f"{r['checks']} {r['pour']['violations'][:2]} {list(r['collisions'])[:4]}")
        expect("replay: the prismatic lift is reported, not checked against stall torque",
               r["load_case"]["prismatic_motors_N"] == ["lift"])
        r = pourer(td, "loose", gap=3.0)
        expect("replay: jaws 3 mm off the bottle fail the grasp check", not r["checks"]["grasp_contact"])
        r = pourer(td, "far_cup", cup_y=-160.0)
        expect("replay: a cup 60 mm beyond the mouth fails the pour geometry", not r["checks"]["pour_mouth_over_cup"])
        r = pourer(td, "shallow", roll=100)
        expect("replay: a 100 deg roll does not reach the minimum tilt",
               not r["checks"]["pour_reaches_min_tilt"] and abs(r["pour"]["max_tilt_deg"] - 100) < 0.1)


def test_assembled_contacts():
    """assembled_contacts on boxes with known overlaps: a touch, a press fit, a sliver, a thick
    overlap, and a servo overlap inside and outside the horn radius of the joint between the links."""
    import importlib.util
    from types import SimpleNamespace
    if not (importlib.util.find_spec("numpy") and importlib.util.find_spec("manifold3d")):
        print("[skip] assembled_contacts: needs numpy and manifold3d")
        return
    import json as _json
    import numpy as np
    import assembled_contacts as ac
    catalog = _json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cots", "catalog.json")))

    def body(name, link, box, kind="printed"):
        return SimpleNamespace(name=name, link=link, kind=kind, tris=np.array(box_tris(*box), float))

    joints = [{"name": "j1", "type": "revolute", "parent": "a", "child": "b", "origin": [0, 0, 0], "axis": [0, 0, 1]}]
    base = body("plate", "a", (-50, -50, -10, 50, 50, 0))
    cases = {
        "touch": body("on_top", "b", (-20, -20, 0, 20, 20, 10)),
        "press": body("press", "b", (-20, -20, -0.05, 20, 20, 10)),
        "sliver": body("sliver", "b", (40, 40, -0.8, 51, 51, 10)),       # 10 x 10 x 0.8 mm: 80 mm^3, thick
        "thick": body("thick", "b", (-20, -20, -2, 20, 20, 10)),
        "small": body("small", "b", (49.2, 49.2, -0.8, 51, 51, 10)),    # 0.8^3 mm = 0.51 mm^3
    }
    rep = ac.judge([(base, b) for b in cases.values()], joints, catalog)
    got = {r["pair"].split(" / ")[1]: r for r in rep["contacts"]}
    expect("assembled_contacts: faces that meet are a touch", got["on_top"]["verdict"] == "touch", str(got["on_top"]))
    expect("assembled_contacts: a 0.05 mm press fit is thin, thickness measured as 2V/A",
           got["press"]["verdict"] == "thin" and abs(got["press"]["thickness_mm"] - 0.05) < 0.005, str(got["press"]))
    expect("assembled_contacts: a 0.5 mm^3 corner overlap is thin by volume",
           got["small"]["verdict"] == "thin" and got["small"]["volume_mm3"] < 1.0, str(got["small"]))
    expect("assembled_contacts: 2 mm and 0.8 mm deep overlaps are interferences, and fail the check",
           got["thick"]["verdict"] == "interference" and got["sliver"]["verdict"] == "interference"
           and abs(got["thick"]["thickness_mm"] - 2.0) < 0.2 and not rep["pass"], str(rep["counts"]))
    seat = body("bearing_6805-1", "b", (-20, -20, -0.15, 20, 20, 10), kind="steel")
    ret = body("bearing_retainer", "b", (-20, -20, -0.15, 20, 20, 10))
    rep = ac.judge([(base, seat), (base, ret)], joints, catalog)
    got = {r["pair"].split(" / ")[1]: r["verdict"] for r in rep["contacts"]}
    expect("assembled_contacts: a 0.15 mm overlap is a press fit for a purchased bearing, not for a printed part",
           got == {"bearing_6805-1": "press_fit", "bearing_retainer": "interference"}, str(got))
    servo = body("servo", "a", (-18, -18, -40, 18, 18, 26), kind="servo")
    horn = body("horn", "b", (-10, -10, 23, 10, 10, 30))   # corners 14.1 mm from the axis
    rep = ac.judge([(servo, horn)], joints, catalog)
    expect("assembled_contacts: a horn overlapping the servo within 15 mm of the joint axis is allowed",
           rep["pass"] and rep["contacts"][0]["verdict"] == "horn" and rep["rule"]["horn_r_mm"] == 15.0, str(rep["contacts"]))
    far = dict(joints[0], origin=[60, 0, 0])
    rep = ac.judge([(servo, horn)], [far], catalog)
    expect("assembled_contacts: the same overlap far from the joint axis fails",
           not rep["pass"] and rep["contacts"][0]["verdict"] == "interference", str(rep["contacts"]))
    rep = ac.judge([(servo, body("loose", "c", (-12, -12, 23, 12, 12, 30)))], joints, catalog)
    expect("assembled_contacts: a servo overlap with no joint between the links is not a horn",
           not rep["pass"] and rep["contacts"][0]["joint"] is None, str(rep["contacts"]))


def test_arm_sim():
    """arm_sim on a geared shoulder with known answers: the holding torque, the
    table contact angle and a self-collision inside widened limits, the mesh
    force on a horn-only pinion and its bearing-supported twin, and a direct
    drive that no timing makes feasible."""
    import importlib.util
    import json as _json
    import math
    if not all(importlib.util.find_spec(m) for m in ("numpy", "fcl", "mujoco")):
        print("[skip] arm_sim: needs numpy, python-fcl and mujoco")
        return
    import arm_sim
    import kinematic_replay as kr
    here = os.path.dirname(os.path.abspath(__file__))
    catalog = os.path.join(here, "..", "cots", "catalog.json")
    props = os.path.join(here, "..", "cots", "standins", "props")
    header = "item,qty,description,manufacturer,part_number,standard\n"

    # a 780 mm beam on a shoulder (axis -Y at z 120), driven 5:1 by a pinion 50 mm behind it
    def shoulder(td, name, geared=True, bearing=False, upper=90, shared=False):
        out = os.path.join(td, name, "out")
        for d in ("parts", "assembly"):
            os.makedirs(os.path.join(out, d))
        bodies = {"base_plate": box_tris(-100, -100, 0, 100, 100, 20),
                  "ballast": box_tris(-95, -95, 20, -15, 95, 100),
                  "arm_beam": box_tris(0, -20, 100, 780, 20, 140),
                  "pinion": box_tris(-60, -20, 110, -40, 20, 130)}
        bom = "ballast,1,steel block 80x190x80,,,EN 10058 S235JR\n"
        if bearing:
            bodies["bearing_625"] = box_tris(-55, 19.5, 115, -45, 25, 125)
            bom += "bearing_625,1,deep groove ball bearing 625,,,ISO 15 625\n"
        for b, t in bodies.items():
            write_stl(os.path.join(out, "assembly", b + ".stl"), t)
            if b in ("base_plate", "arm_beam", "pinion"):
                write_stl(os.path.join(out, "parts", b + ".stl"), t)
        base = [b for b in ("base_plate", "ballast", "bearing_625") if b in bodies]
        links = [{"name": "base", "parts": ["base_plate"], "bodies": base},
                 {"name": "pinion", "parts": ["pinion"], "bodies": ["pinion"]},
                 {"name": "arm", "parts": ["arm_beam"], "bodies": ["arm_beam"]}]
        if shared:   # the pinion's body on the arm, as when both joints join base and arm
            links = [links[0], {"name": "arm", "parts": ["arm_beam", "pinion"], "bodies": ["arm_beam", "pinion"]}]
        a2 = {"name": "a2", "type": "revolute", "parent": "base", "child": "arm", "origin": [0, 0, 120],
              "axis": [0, -1, 0], "limits_deg": [-30, upper], "position_deg": 0, "actuated": not geared}
        # shared: the pinion's joint joins base and arm too, so it closes a loop with a2
        p2 = {"name": "p2", "type": "revolute", "parent": "base", "child": "arm" if shared else "pinion",
              "origin": [-50, 0, 120], "axis": [0, -1, 0], "limits_deg": [-900, 900], "position_deg": 0,
              "actuated": geared}
        if geared:
            a2["mimic"] = {"joint": "p2", "ratio": -0.2}
        drive = (lambda a: {"p2": -5 * a}) if geared else (lambda a: {"a2": a})
        kin = {"schema": "cadbakeoff-kinematics/1", "units": "mm", "frame": "T4 brief", "root": "base",
               "links": links, "joints": [a2, p2], "tool_point": {"link": "arm", "origin": [770, 0, 120]}}
        pour = {"schema": "cadbakeoff-pour/1", "scene": {},
                "waypoints": [{"name": "home", "joints": drive(0)}, {"name": "up", "joints": drive(90)}]}
        for f, obj in (("kinematics.json", kin), ("pour.json", pour)):
            with open(os.path.join(out, f), "w") as fh:
                _json.dump(obj, fh)
        with open(os.path.join(out, "bom.csv"), "w") as fh:
            fh.write(header + bom)
        return arm_sim.run(os.path.join(out, "kinematics.json"), os.path.join(out, "assembly"),
                           os.path.join(out, "pour.json"), catalog, props, samples=30, forward=False)

    beam_g = 780 * 40 * 40 * kr.PETG_G_MM3 * 0.6
    tau = 9.81 * (beam_g / 1000 * 0.390 + 1.0 * 0.770) / 5      # at the pinion, 1 kg at the tool point
    mesh = tau / (50 / 6 * 1e-3) / math.cos(math.radians(20))   # pitch radius: centre distance / (1 + 5)
    with tempfile.TemporaryDirectory() as td:
        r = shoulder(td, "geared")
        motor = r["consistency_with_replay"]["motor_torque_Nm"]
        expect("arm_sim: MuJoCo holding torque matches the 5:1 statics", abs(abs(motor["p2"][0]) - tau) < 0.01,
               f"{motor} want {tau:.3f}")
        g = r["gears"].get("p2", {})
        horn = r["statics_1kg_over_workspace"]["horn"].get("p2", {}).get("max_N", 0)
        expect("arm_sim: pinion pitch radius from the centre distance and ratio; horn only",
               abs(g.get("pitch_radius_mm", 0) - 50 / 6) < 0.01 and g.get("horn_only") is True, str(g))
        expect("arm_sim: horn-only pinion's mesh force is at least the load-pose figure and fails 40 N",
               horn >= mesh - 0.5 and not r["checks"]["horn_radial_static"], f"{horn} want >= {mesh:.1f}")
        low = r["rom_sweeps"]["a2"]["lower"]["table_contact_at"]
        expect("arm_sim: lowering the beam first touches the table at -8 deg", low == -8.0, str(low))
        expect("arm_sim: declared limits inside the self-collision-free range",
               r["checks"]["declared_limits_self_collision_free"], str(r["rom_sweeps"]["a2"]["self_free"]))
        pour = r["dynamics"]["pour"]
        speed_bound = 1.875 * math.radians(450) / (45 * 2 * math.pi / 60)
        expect("arm_sim: the geared lift is feasible, slower than no-load speed allows, within 80%",
               r["checks"]["dynamic_feasible"] and pour["duration_s"] > speed_bound
               and pour["peak_utilisation"] <= 0.8 and r["checks"]["dynamic_tipping"],
               f"{pour.get('duration_s')} s, u {pour.get('peak_utilisation')}")
        expect("arm_sim: the ballasted shoulder does not tip", r["checks"]["static_tipping_whole_workspace"])

        r = shoulder(td, "bearing", bearing=True)
        g = r["gears"].get("p2", {})
        expect("arm_sim: a bearing touching the pinion takes the mesh force off the horn",
               g.get("horn_only") is False and g.get("outboard_bearings") == ["bearing_625"]
               and r["checks"]["horn_radial_static"] and r["checks"]["horn_radial_dynamic"], str(g))

        r = shoulder(td, "wide", upper=200)
        hit = r["rom_sweeps"]["a2"]["upper"]
        expect("arm_sim: limits past the beam folding into the pinion fail the range-of-motion check",
               not r["checks"]["declared_limits_self_collision_free"] and hit["self_collision_at"] is not None
               and "pinion" in str(hit["self_pairs"]), str(hit))
        expect("arm_sim: a revolute joint with no hit in a full turn is free whatever its start angle",
               arm_sim.free_range(30.0, -170.0, 170.0, None, None, True, 1.0) == (-170.0, 170.0, True)
               and arm_sim.free_range(30.0, -170.0, 170.0, None, 100.0, True, 1.0) == (-149.0, 99.0, False))

        # pour precision budget: planned offset + tracking + play from slack joints only
        rows = [(10.0, 200.0, 3.0, {"a1": 500.0, "a2": 300.0})]
        mo = {"m1": "a1", "m2": "a2"}
        play = {"a1": 0.01, "a2": 0.01}
        held = arm_sim.pour_precision(rows, {"m1": [0.1, -0.1], "m2": [5.0, 5.2]}, play, mo, 8.4, 28.0, 110.0, 0.05)
        near0 = arm_sim.pour_precision(rows, {"m1": [0.1, -0.1], "m2": [0.3, 1.0]}, play, mo, 8.4, 20.0, 110.0, 0.05)
        expect("arm_sim: pour precision counts play only at slack joints (torque reverses or near zero)",
               held["pass"] and held["slack_joints"] == ["a1"] and abs(held["worst"]["budget_mm"] - 18.0) < 1e-6
               and not near0["pass"] and near0["slack_joints"] == ["a1", "a2"]
               and abs(near0["worst"]["budget_mm"] - 21.0) < 1e-6
               and not arm_sim.pour_precision([], {}, play, mo, 8.4, 28.0, 110.0, 0.05)["pass"],
               f"{held} {near0}")

        r = shoulder(td, "direct", geared=False)
        expect("arm_sim: a direct-drive shoulder at 1 kg and 0.77 m is infeasible at any timing",
               not r["checks"]["static_torque_1kg_load_pose"] and not r["checks"]["dynamic_feasible"]
               and r["dynamics"]["pour"]["feasible"] is False, str(r["checks"]))
        r = shoulder(td, "shared", shared=True)
        expect("arm_sim: a geared joint on the same pair of links as its output is refused, without a traceback",
               r.get("loop_closing_geared_joints") == ["p2"] and not r["pass"] and r["checks"] == {}
               and any("close a loop" in e for e in r["errors"]), str(r["errors"]))


def test_rom_required():
    """rom_required on a synthetic six-axis arm (no meshes) with angles worked out by hand: straight
    out along +X at z = 200 in the assembled pose, upper arm 300, forearm 250, wrist to tool 150."""
    import importlib.util
    if not (importlib.util.find_spec("numpy") and importlib.util.find_spec("fcl")):
        print("[skip] rom_required: needs numpy and python-fcl")
        return
    import kinematic_replay as kr
    import rom_required as rr

    def arm_for(a2=(-100, 60), a5=(-120, 120), a1=(-170, 170)):
        J = [("a1", "base", "l1", (0, 0, 0), (0, 0, 1), a1),
             ("a2", "l1", "l2", (0, 0, 200), (0, 1, 0), a2),
             ("a3", "l2", "l3", (300, 0, 200), (0, 1, 0), (-150, 150)),
             ("a4", "l3", "l4", (300, 0, 200), (1, 0, 0), (-170, 170)),
             ("a5", "l4", "l5", (550, 0, 200), (0, 1, 0), a5),
             ("a6", "l5", "l6", (550, 0, 200), (1, 0, 0), (-170, 170))]
        kin = {"root": "base", "links": [{"name": n} for n in ("base", "l1", "l2", "l3", "l4", "l5", "l6")],
               "joints": [{"name": n, "type": "revolute", "parent": p, "child": c, "origin": list(o),
                           "axis": list(a), "limits_deg": list(lim), "position_deg": 0, "actuated": True}
                          for n, p, c, o, a, lim in J],
               "tool_point": {"link": "l6", "origin": [700, 0, 200]}}
        return kr.Arm(kin), kin

    arm, kin = arm_for()
    g0 = rr.frames(arm, arm.fk(arm.values({})), kin["tool_point"])
    expect("rom_required: straight arm is a 180 deg elbow, in-line wrist, upper arm 90 deg from vertical",
           abs(g0["elbow_included_deg"] - 180) < 1e-6 and abs(g0["wrist_pitch_deg"]) < 1e-6
           and abs(g0["upper_arm_from_vertical_deg"] - 90) < 1e-6, str(g0))
    g = rr.frames(arm, arm.fk(arm.values({"a3": 145, "a4": 30})), kin["tool_point"])
    expect("rom_required: a3 145 deg folds the elbow to 35 deg, whatever a4", abs(g["elbow_included_deg"] - 35) < 1e-6,
           str(g["elbow_included_deg"]))

    # top pick by hand: tool down at r 300, z 100, so the wrist centre is at (300, 0, 250)
    d = math.hypot(300, 50)
    elev_u = math.degrees(math.atan2(50, 300) + math.acos((300 ** 2 + d ** 2 - 250 ** 2) / (2 * 300 * d)))
    inner = math.degrees(math.acos((300 ** 2 + 250 ** 2 - d ** 2) / (2 * 300 * 250)))
    a2, a3 = -elev_u, 180 - inner               # +about +Y lowers
    a5 = 90 + (elev_u - a3)                     # +about +Y lowers the tool from the forearm to -90
    pick = {"a2": a2, "a3": a3, "a5": a5}
    free = lambda q: ([], [])                   # noqa: E731
    poses = {"poses": {"folded": {"joints": {"a3": 145}}, "top_pick": {"joints": pick}}}
    rep, chk = rr.evaluate(arm, kin, poses, arm.values({}), free)
    expect("rom_required: a capable arm passes every requirement", all(chk.values()), f"{chk} {rep}")
    expect("rom_required: the hand-solved top pick lands on the target",
           abs(rep["pose_top_pick"]["radius_error_mm"]) < 0.01 and abs(rep["pose_top_pick"]["height_error_mm"]) < 0.01
           and rep["pose_top_pick"]["tool_axis_from_down_deg"] < 0.01, str(rep["pose_top_pick"]))

    off = {"poses": {"folded": {"joints": {"a3": 130}}, "top_pick": {"joints": {**pick, "a5": a5 + 10}}}}
    rep, chk = rr.evaluate(arm, kin, off, arm.values({}), free)
    expect("rom_required: a 50 deg fold and a tool 10 deg off vertical fail the poses",
           not chk["pose_folded"] and not chk["pose_top_pick"] and rep["pose_folded"]["elbow_included_deg"] == 50.0,
           str(rep))
    rep, chk = rr.evaluate(arm, kin, poses, arm.values({}), lambda q: ([("l2", "l5")], ["l6"]))
    expect("rom_required: a pose that collides or touches the surface fails", not chk["pose_folded"]
           and rep["pose_folded"]["self_collisions"] == ["l2 / l5"] and rep["pose_top_pick"]["surface_contact"] == ["l6"])
    rep, chk = rr.evaluate(arm, kin, {"poses": {"folded": {"joints": {"a3": 160}}}}, arm.values({}), free)
    expect("rom_required: a pose outside the limits, and a missing pose, fail",
           not chk["pose_folded"] and rep["pose_folded"]["outside_limits"] and not chk["pose_top_pick"]
           and "error" in rep["pose_top_pick"], str(rep))

    arm, kin = arm_for(a2=(-80, 60), a5=(-5, 120), a1=(-140, 140))
    rep, chk = rr.evaluate(arm, kin, poses, arm.values({}), free)
    expect("rom_required: a short shoulder, a one-way wrist and a 280 deg base fail their spans",
           not chk["rom_shoulder_upright"] and not chk["rom_wrist_pitch_both_ways"]
           and not chk["rom_base_and_roll_spans"] and rep["wrist"]["pitch_range_deg"] == [-5.0, 120.0], str(rep))


def test_clean_copy():
    """score_cell rebuilds from fresh copies without out/ or cache directories: a shipped cache that
    changes the build's output cannot make the rebuild match what was shipped."""
    import json as _json
    import score_cell
    with tempfile.TemporaryDirectory() as td:
        ws = os.path.join(td, "ws")
        os.makedirs(os.path.join(ws, "out"))
        os.makedirs(os.path.join(ws, "src", "__pycache__"))
        os.makedirs(os.path.join(ws, "cache"))
        open(os.path.join(ws, "cache", "mesh"), "w").write("x")
        open(os.path.join(ws, "out", "a.txt"), "w").write("cached\n")
        open(os.path.join(ws, "build.sh"), "w").write(
            "mkdir -p out\nif [ -f cache/mesh ]; then echo cached > out/a.txt; else echo fresh > out/a.txt;"
            " mkdir -p cache; echo x > cache/mesh; fi\n")
        spec = os.path.join(td, "checks.json")
        _json.dump({"schema": "cadbakeoff-checks/1", "tier": "X", "required": [], "checks": []}, open(spec, "w"))
        r = score_cell.score(ws, spec)
        det = r["gates"]["determinism"]
        expect("score_cell: a shipped cache is left out of the clean copies, listed, and not reused",
               r["left_out_of_clean_copy"] == ["cache", os.path.join("src", "__pycache__")]
               and det["status"] == "fail" and det["detail"]["rebuild_differs_from_shipped"] == ["a.txt"]
               and det["detail"]["rebuilds_differ"] == [], str(r["left_out_of_clean_copy"]) + " " + str(det))


# ---------------------------------------------------------------- machinability (T5)

def _tri(a, b, c, hint):
    """The triangle wound so that its normal has a positive component along hint."""
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return (a, b, c) if sum(n[i] * hint[i] for i in range(3)) >= 0 else (a, c, b)


def _ray_hit(loop, cx, cy, ang):
    dx, dy = math.cos(ang), math.sin(ang)
    best = None
    for i in range(len(loop)):
        (x0, y0), (x1, y1) = loop[i], loop[(i + 1) % len(loop)]
        ex, ey = x1 - x0, y1 - y0
        den = dx * ey - dy * ex
        if abs(den) < 1e-12:
            continue
        t = ((x0 - cx) * ey - (y0 - cy) * ex) / den
        u = ((x0 - cx) * dy - (y0 - cy) * dx) / den
        if t > 0 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best):
            best = t
    return (cx + best * dx, cy + best * dy)


def rounded_rect(cx, cy, a, b, r, n=12):
    """Plan outline of an a x b rectangle with corner radius r (r = 0: sharp)."""
    if r <= 0:
        return [(cx - a / 2, cy - b / 2), (cx + a / 2, cy - b / 2), (cx + a / 2, cy + b / 2), (cx - a / 2, cy + b / 2)]
    pts = []
    for sx, sy, a0 in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        ox, oy = cx + sx * (a / 2 - r), cy + sy * (b / 2 - r)
        for k in range(n + 1):
            t = math.radians(a0 + 90 * k / n)
            pts.append((ox + r * math.cos(t), oy + r * math.sin(t)))
    return pts


def pocket_plate_tris(L, W, T, loop, depth):
    """Plate [0,L] x [0,W] x [0,T] with a pocket of plan `loop` cut `depth` from the top. Watertight."""
    cx = sum(p[0] for p in loop) / len(loop)
    cy = sum(p[1] for p in loop) / len(loop)
    outer = [(0.0, 0.0), (L, 0.0), (L, W), (0.0, W)]
    angs = sorted({round(math.atan2(y - cy, x - cx), 9) for x, y in loop + outer})
    inn = [_ray_hit(loop, cx, cy, a) for a in angs]
    out = [_ray_hit(outer, cx, cy, a) for a in angs]
    t = []
    zf = T - depth
    for i in range(len(angs)):
        a, b, c, d = inn[i], inn[(i + 1) % len(angs)], out[(i + 1) % len(angs)], out[i]
        t.append(_tri((*a, T), (*b, T), (*c, T), (0, 0, 1)))
        t.append(_tri((*a, T), (*c, T), (*d, T), (0, 0, 1)))
        h = (cx - (a[0] + b[0]) / 2, cy - (a[1] + b[1]) / 2, 0)
        t.append(_tri((*a, zf), (*b, zf), (*b, T), h))
        t.append(_tri((*a, zf), (*b, T), (*a, T), h))
        t.append(_tri((cx, cy, zf), (*a, zf), (*b, zf), (0, 0, 1)))
        t.append(_tri((cx, cy, 0.0), (*d, 0.0), (*c, 0.0), (0, 0, -1)))
        h = ((c[0] + d[0]) / 2 - cx, (c[1] + d[1]) / 2 - cy, 0)
        t.append(_tri((*d, 0.0), (*c, 0.0), (*c, T), h))
        t.append(_tri((*d, 0.0), (*c, T), (*d, T), h))
    return t


def prism_x_tris(poly, x0, x1):
    """A (y, z) polygon, possibly concave, extruded along x. Watertight."""
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    if sum(cross((0, 0), poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))) < 0:
        poly = poly[::-1]
    idx, ears = list(range(len(poly))), []
    while len(idx) > 3:
        for k in range(len(idx)):
            i, j, m = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if cross(poly[i], poly[j], poly[m]) <= 1e-12:
                continue
            if any(q not in (i, j, m) and cross(poly[i], poly[j], poly[q]) >= 0 and cross(poly[j], poly[m], poly[q]) >= 0
                   and cross(poly[m], poly[i], poly[q]) >= 0 for q in idx):
                continue
            ears.append((i, j, m))
            idx.pop(k)
            break
        else:
            raise RuntimeError("ear clipping failed")
    ears.append(tuple(idx))
    t = []
    for e in ears:
        t.append(_tri(*[(x0, *poly[q]) for q in e], (-1, 0, 0)))
        t.append(_tri(*[(x1, *poly[q]) for q in e], (1, 0, 0)))
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        h = (0, b[1] - a[1], -(b[0] - a[0]))
        t.append(_tri((x0, *a), (x1, *a), (x1, *b), h))
        t.append(_tri((x0, *a), (x1, *b), (x0, *b), h))
    return t


def plate_gcode(doc=0.05, feed=300, rpm=12000, deeper=0.0, profile=True, extra=()):
    """G-code for the 40 x 30 x 6 test plate (20 x 10 x 3 pocket, 2 mm corners) in 6 x 50 bar,
    with the 3.175 mm end mill as T1: the pocket in levels (a pass along the wall, then
    rows), then the profile in levels. Work origin at the stock's corner (-0.5, -10, 0)."""
    R, ox, oy, T = 3.175 / 2, 0.5, 10.0, 6.0

    def loop(x0, y0, x1, y1, rc, z):
        g = [f"G1 X{x0 + rc:.4f} Y{y0:.4f} Z{z:.4f} F{feed}", f"G1 X{x1 - rc:.4f} Y{y0:.4f}",
             f"G3 X{x1:.4f} Y{y0 + rc:.4f} I0 J{rc:.4f}", f"G1 X{x1:.4f} Y{y1 - rc:.4f}",
             f"G3 X{x1 - rc:.4f} Y{y1:.4f} I{-rc:.4f} J0", f"G1 X{x0 + rc:.4f} Y{y1:.4f}",
             f"G3 X{x0:.4f} Y{y1 - rc:.4f} I0 J{-rc:.4f}", f"G1 X{x0:.4f} Y{y0 + rc:.4f}",
             f"G3 X{x0 + rc:.4f} Y{y0:.4f} I{rc:.4f} J0"]
        return g

    g = ["(test plate) G21 G90 G17 G54", "M6 T1 ; 3.175 mm end mill", f"M3 S{rpm}", f"G0 Z{T + 5}"]
    a = (10 + R + ox, 10 + R + oy, 30 - R + ox, 20 - R + oy)
    rc = 2.0 - R
    g += [f"G0 X{a[0] + rc:.4f} Y{a[1]:.4f}", f"G0 Z{T + 0.5}", f"G1 Z{T:.4f} F100"]
    for k in range(1, round((3.0 + deeper) / doc) + 1):
        z = T - k * doc
        g.append(f"G1 Z{z:.4f} F100")
        g += loop(*a, rc, z)
        g.append(f"G1 X{a[0]:.4f} Y{a[1] + rc:.4f}")
        y, right = a[1] + 1.2, True
        while y < a[3] - 0.3:
            g += [f"G1 X{a[0] if right else a[2]:.4f} Y{y:.4f}", f"G1 X{a[2] if right else a[0]:.4f} Y{y:.4f}"]
            right, y = not right, y + 1.2
        g += [f"G0 Z{z + 0.5:.4f}", f"G0 X{a[0] + rc:.4f} Y{a[1]:.4f}", f"G0 Z{z + 0.02:.4f}"]
    g.append(f"G0 Z{T + 5}")
    g += list(extra)
    if profile:
        b = (-R + ox, -R + oy, 40 + R + ox, 30 + R + oy)
        g += [f"G0 Z{T + 5}", f"G0 X{b[0] + R:.4f} Y{b[1]:.4f}", f"G0 Z{T + 0.5}", f"G1 Z{T:.4f} F100"]
        for k in range(1, round(T / doc) + 1):
            g.append(f"G1 Z{T - k * doc:.4f} F100")
            g += loop(*b, R, T - k * doc)
        g.append(f"G0 Z{T + 5}")
    return "\n".join(g + ["M5", "M30"]) + "\n"


def test_machinability():
    """scorers/machinability.py on parts whose answer is known by construction.

    The tool kit is the catalog's: a 3.175 mm flat end mill (12 mm of flute),
    2 mm and 1 mm flat end mills (6 and 3 mm of flute) and a 2 mm ball."""
    import machinability as mach
    import score_cell
    cat = mach.load_catalog()

    def plan(item, length, origin, setups):
        return {"schema": mach.SCHEMA, "part": "p",
                "stock": {"item": item, "length": length, "origin": list(origin), "x": [1, 0, 0], "z": [0, 0, 1]},
                "setups": [{"name": f"s{i}", "tool_axis": list(a), "hold": "vise", "tools": list(t)}
                           for i, (a, t) in enumerate(setups)]}

    def bar6(setups):   # a 40 x 30 x 6 plate in 6 x 50 bar: both faces on the skin
        return plan("brass_bar_6x50", 41.0, (-0.5, -10, 0), setups)

    def bar10(setups, length=41.0, y=-10):
        return plan("brass_bar_10x50", length, (-0.5, y, 0), setups)

    up, down = (0, 0, 1), (0, 0, -1)
    with tempfile.TemporaryDirectory() as d:
        def check(name, tris, pl):
            path = os.path.join(d, name + ".stl")
            write_stl(path, tris)
            w = mesh_islands.analyze(path)
            assert w["gate_pass"], f"test part {name} is not a clean solid"
            return mach.check_part(path, pl, cat)

        sharp = pocket_plate_tris(40, 30, 6, rounded_rect(20, 15, 20, 10, 0), 3)
        r = check("sharp", sharp, bar6([(up, ["em3175_1f"])]))
        rc = r["reachability"]
        expect("machinability: sharp-cornered pocket fails with the 3.175 mm end mill alone",
               r["status"] == "fail" and r["stock_fit"]["status"] == "pass" and rc["status"] == "fail"
               and 0.45 < rc["max_left_mm"] < 0.70 and rc["area_no_setup_reaches_mm2"] == 0.0,
               f"reachable {rc['reachable_share']}, left {rc['max_left_mm']} mm (corner: 0.66)")
        expect("machinability: its two faces on the bar's skin need no machining", 0.6 < r["skin_share"] < 0.7,
               f"skin share {r['skin_share']}")
        r = check("sharp2", sharp, bar6([(up, ["em3175_1f", "em2_2f"])]))
        expect("machinability: ... and with the 2 mm end mill added (0.41 mm left in the corners)",
               r["status"] == "fail" and 0.3 < r["reachability"]["max_left_mm"] < 0.45, str(r["reachability"]["max_left_mm"]))
        r = check("sharp1", sharp, bar6([(up, ["em3175_1f", "em1_2f"])]))
        expect("machinability: ... passes with the 1 mm end mill (0.21 mm left, 3 mm deep = its flute length)",
               r["status"] == "pass" and r["reachability"]["max_left_mm"] <= mach.MAX_LEFT_MM,
               str(r["reachability"]["max_left_mm"]))
        r = check("sharp1deep", pocket_plate_tris(40, 30, 6, rounded_rect(20, 15, 20, 10, 0), 4),
                  bar6([(up, ["em3175_1f", "em1_2f"])]))
        expect("machinability: ... but not 4 mm deep: the 1 mm end mill has 3 mm of flute",
               r["status"] == "fail", str(r["reachability"]))
        rnd = pocket_plate_tris(40, 30, 6, rounded_rect(20, 15, 20, 10, 2.0), 3)
        r = check("round", rnd, bar6([(up, ["em3175_1f"])]))
        t_plate = r["machine_time_h"]
        expect("machinability: pocket with 2 mm corner radii passes with the 3.175 mm end mill",
               r["status"] == "pass" and r["reachability"]["reachable_share"] > 0.9999, str(r["reachability"]))
        expect("machinability: its machine time is hours (kerf and pocket at 0.05 mm depth of cut)",
               1.5 < t_plate < 3.5 and abs(r["setups"][0]["removed_cm3"] - 2.43) < 0.15,
               f"{t_plate} h, {r['setups'][0]['removed_cm3']} cm^3")
        r = check("round_below", rnd, bar6([(down, ["em3175_1f"])]))
        expect("machinability: the same pocket is not reachable from the other side",
               r["status"] == "fail" and r["reachability"]["area_no_setup_reaches_mm2"] > 300, str(r["reachability"]))

        def slot(depth):
            return pocket_plate_tris(40, 30, 10, rounded_rect(20, 15, 20, 2.2, 1.1), depth)
        r = check("slot8", slot(8), bar10([(up, ["em3175_1f", "em2_2f"])]))
        box = r["reachability"].get("unreachable_bbox", [[0, 0, 0], [0, 0, 0]])
        expect("machinability: 2.2 mm slot 8 deep fails below the 2 mm end mill's 6 mm of flute",
               r["status"] == "fail" and abs(box[0][2] - 2.0) < 0.05 and box[1][2] < 4.1, f"unreachable z {box[0][2]}..{box[1][2]}")
        r = check("slot5", slot(5), bar10([(up, ["em3175_1f", "em2_2f"])]))
        expect("machinability: the same slot 5 deep passes", r["status"] == "pass", str(r["reachability"]))

        ibeam = prism_x_tris([(0, 0), (20, 0), (20, 3), (12, 3), (12, 7), (20, 7), (20, 10), (0, 10),
                              (0, 7), (8, 7), (8, 3), (0, 3)], 0, 30)
        r = check("ibeam_tb", ibeam, bar10([(up, ["em3175_1f"]), (down, ["em3175_1f"])], 31.0, -15))
        expect("machinability: I-section's side recesses are undercuts from top and bottom",
               r["status"] == "fail" and abs(r["reachability"]["area_no_setup_reaches_mm2"] - 1200) < 30,
               str(r["reachability"]["area_no_setup_reaches_mm2"]))
        r = check("ibeam_sides", ibeam, bar10([((0, 1, 0), ["em3175_1f"]), ((0, -1, 0), ["em3175_1f"])], 31.0, -15))
        expect("machinability: ... and are reached by two setups from the sides", r["status"] == "pass", str(r["reachability"]))

        prof = [(0, 0), (10, 0), (10, 5)] + [(10 * math.cos(math.radians(a)), 5 + 10 * math.sin(math.radians(a)))
                                             for a in range(5, 90, 5)] + [(0, 15)]
        dome = [tuple((v[2], v[0], v[1]) for v in f) for f in revolve_tris(prof, 64)]   # axis along x

        def rod(tools):
            return plan("brass_rod_20", 16.0, (-0.5, 0, 0), [((1, 0, 0), tools), ((-1, 0, 0), ["em3175_1f"])])
        r_flat = check("dome_flat", dome, rod(["em3175_1f"]))
        r_ball = check("dome_ball", dome, rod(["em3175_1f", "bn2"]))
        expect("machinability: dome on 20 mm rod passes; the cylinder is the rod's skin",
               r_flat["status"] == "pass" and r_ball["status"] == "pass" and 0.2 < r_flat["skin_share"] < 0.3,
               f"skin share {r_flat['skin_share']}")
        expect("machinability: the ball end mill finishes the dome faster than stair-stepping a flat one",
               r_ball["setups"][0]["finishing_min"] < 0.6 * r_flat["setups"][0]["finishing_min"],
               f"{r_ball['setups'][0]['finishing_min']} vs {r_flat['setups'][0]['finishing_min']} min")

        r = check("long", rnd, plan("brass_bar_6x50", 39.0, (0, -10, 0), [(up, ["em3175_1f"])]))
        expect("machinability: part longer than its stock fails stock fit",
               r["stock_fit"]["status"] == "fail" and any("outside the stock" in p for p in r["stock_fit"]["problems"]),
               str(r["stock_fit"]["problems"]))
        r = check("skim", [tuple((v[0], v[1], v[2] + 0.2) for v in f) for f in rnd],
                  bar10([(up, ["em3175_1f"]), (down, ["em3175_1f"])]))
        expect("machinability: 0.2 mm of stock over a face (less than the facing allowance) fails stock fit",
               r["stock_fit"]["status"] == "fail" and r["reachability"]["status"] == "pass", str(r["stock_fit"]["problems"]))

        # toolpaths: what the standard ones do, setup by setup
        r = check("round_ops", rnd, bar6([(up, ["em3175_1f"])]))
        op = r["setups"][0]["operations"][0]
        expect("toolpaths: the plate is roughed in 120 levels of 0.05 mm, about 225 mm of path a level",
               op["op"] == "rough" and op["levels"] == 120 and 180 < op["path_mm"] / 120 < 270, str(op))
        r = check("flip", [tuple((v[0], v[1], v[2] + 2.0) for v in f) for f in rnd],
                  bar10([(up, ["em3175_1f"]), (down, ["em3175_1f"])]))
        ops = [s["operations"][0] for s in r["setups"]]
        expect("toolpaths: a second setup from the other side only faces what is left (2 mm: 40 levels, 2.4 cm^3)",
               r["status"] == "pass" and ops[0]["levels"] == 200 and ops[1]["levels"] == 40
               and abs(r["setups"][1]["removed_cm3"] - 2.4) < 0.1, f"{ops} {r['setups'][1]['removed_cm3']} cm^3")

        hole = pocket_plate_tris(20, 12, 6, [(10 + 1.3 * math.cos(math.radians(a)), 6 + 1.3 * math.sin(math.radians(a)))
                                             for a in range(0, 360, 15)], 4)
        def holed(tools):
            return check("hole", hole, plan("brass_bar_6x50", 21.0, (-0.5, -10, 0), [(up, tools)]))
        r0, r1 = holed(["em3175_1f"]), holed(["em3175_1f", "dr25"])
        drill = [o for o in r1["setups"][0]["operations"] if o["op"] == "drill"]
        expect("toolpaths: a 2.5 mm drill makes a 2.6 mm hole down to its point (not the flat bottom); the 3.175 mm end mill cannot",
               r0["reachability"]["unreachable_area_mm2"] > 35 and r1["reachability"]["unreachable_area_mm2"] < 11
               and len(drill) == 1 and 15 < drill[0]["removed_mm3"] < 22,
               f"{r0['reachability']['unreachable_area_mm2']} vs {r1['reachability']['unreachable_area_mm2']} mm^2, {drill}")
        slot26 = pocket_plate_tris(20, 12, 6, rounded_rect(10, 6, 10, 2.6, 1.3), 4)
        r0 = check("slot26", slot26, plan("brass_bar_6x50", 21.0, (-0.5, -10, 0), [(up, ["em3175_1f"])]))
        r1 = check("slot26d", slot26, plan("brass_bar_6x50", 21.0, (-0.5, -10, 0), [(up, ["em3175_1f", "dr25"])]))
        expect("toolpaths: a drill cannot be walked along a 2.6 mm slot",
               r1["reachability"]["unreachable_area_mm2"] == r0["reachability"]["unreachable_area_mm2"] > 50,
               str(r1["reachability"]["unreachable_area_mm2"]))

        post = [tuple((v[2], v[0] - 3, v[1] - 3) for v in f)
                for f in pocket_plate_tris(6, 6, 28, rounded_rect(3, 3, 4, 4, 1.7), 0.5)]
        r = check("post", post, plan("brass_rod_20", 29.0, (-0.5, 0, 0),
                                     [((1, 0, 0), ["em3175_1f"]), ((-1, 0, 0), ["em3175_1f"])]))
        box = r["reachability"].get("unreachable_bbox", [[0, 0, 0], [0, 0, 0]])
        expect("toolpaths: a 28 mm post inside a 20 mm rod cannot be profiled from its two ends: 12 mm of flute each",
               r["status"] == "fail" and 11.4 < box[0][0] < 12.5 and 15.5 < box[1][0] < 16.6 and r["setups"][0]["notes"],
               f"unreachable x {box[0][0]}..{box[1][0]}")

        # agent G-code for the plate: pocket then profile, in levels
        gdir = os.path.join(d, "gcode")
        os.makedirs(gdir)

        def run_gcode(**kw):
            with open(os.path.join(gdir, "plate-top.nc"), "w") as fh:
                fh.write(plate_gcode(**kw))
            pl = bar6([(up, ["em3175_1f"])])
            pl["setups"][0]["gcode"] = "plate-top.nc"
            path = os.path.join(d, "gplate.stl")
            write_stl(path, rnd)
            r = mach.check_part(path, pl, cat, gcode_dir=gdir)
            return r, r["setups"][0]["gcode"]
        r, g = run_gcode()
        expect("gcode: a pocket-and-profile program in 0.05 mm levels passes, and the part with it",
               r["status"] == "pass" and g["status"] == "pass" and r["reachability"]["reachable_share"] > 0.9999, str(g))
        expect("gcode: its time is the scorer's standard toolpaths' within 10% (two routes to the same cut)",
               abs(g["program_min"] / op["min"] - 1) < 0.1 and abs(g["removed_mm3"] - 2340) < 60,
               f"{g['program_min']} vs {op['min']} min, {g['removed_mm3']} mm^3")
        r, g = run_gcode(deeper=0.2)
        expect("gcode: a pocket cut 0.2 mm too deep is a gouge",
               r["status"] == "fail" and set(g["violations"]) == {"gouge"} and abs(g["violations"]["gouge"]["worst"] - 0.2) < 0.01,
               str(g["violations"]))
        r, g = run_gcode(feed=400)
        expect("gcode: F400 with the 3.175 mm end mill (catalog: 300) fails", set(g["violations"]) == {"feed"}, str(list(g["violations"])))
        r, g = run_gcode(doc=0.1)
        expect("gcode: levels of 0.1 mm (catalog: 0.05) fail on depth of cut, about twice a full-width cut",
               set(g["violations"]) == {"depth_of_cut"} and 1.8 < g["violations"]["depth_of_cut"]["worst"] < 2.2, str(g["violations"]))
        r, g = run_gcode(rpm=13000)
        expect("gcode: S13000 (catalog: 12000) fails", set(g["violations"]) == {"spindle_speed"}, str(list(g["violations"])))
        r, g = run_gcode(profile=False)
        expect("gcode: a program that never cuts the profile keeps the rules but leaves the part's sides unproduced",
               g["status"] == "pass" and r["status"] == "fail" and r["reachability"]["reachable_share"] < 0.8,
               f"{g['status']} {r['reachability']['reachable_share']}")
        r, g = run_gcode(extra=["G0 X5 Y15", "G0 Z5.5", "G0 X35", "G0 Z11", "G81", "G91"])
        expect("gcode: a rapid 0.5 mm into the stock, a canned cycle and G91 are all caught",
               set(g["violations"]) == {"rapid_through_stock", "unsupported"}
               and abs(g["violations"]["rapid_through_stock"]["worst"] - 0.5) < 0.01, str(g["violations"]))
        r, g = run_gcode(extra=["G0 X20.5 Y25", "G1 Z2.0 F100"])
        expect("gcode: a 1 mm plunge into the pocket floor is a gouge, over the depth of cut",
               {"gouge", "depth_of_cut"} <= set(g["violations"]), str(list(g["violations"])))
        # G-code for a setup from the other side: its frame is the part's (x, -y, -z)
        # from the stock's corner, and it starts from what the first setup left
        g = ["G21 G90", "M6 T1", "M3 S12000", "G0 Z5", "G0 X-0.5 Y-40.5", "G0 Z0.5", "G1 Z0 F100"]
        for k in range(1, 41):
            g.append(f"G1 Z{-0.05 * k:.3f} F100")
            for i in range(27):
                y = -40.5 + 1.2 * i
                g += [f"G1 Y{y:.3f} F300", f"G1 X{41.5 if i % 2 == 0 else -0.5} F300"]
            g += [f"G0 Z{-0.05 * k + 0.5:.3f}", "G0 X-0.5 Y-40.5", f"G0 Z{-0.05 * k + 0.02:.3f}"]
        with open(os.path.join(gdir, "flip-bottom.nc"), "w") as fh:
            fh.write("\n".join(g + ["G0 Z5", "M5"]) + "\n")
        pl = bar10([(up, ["em3175_1f"]), (down, ["em3175_1f"])])
        pl["setups"][1]["gcode"] = "flip-bottom.nc"
        path = os.path.join(d, "gflip.stl")
        write_stl(path, [tuple((v[0], v[1], v[2] + 2.0) for v in f) for f in rnd])
        r = mach.check_part(path, pl, cat, gcode_dir=gdir)
        g = r["setups"][1]["gcode"]
        expect("gcode: facing 2 mm off the underside in the second setup's own frame passes, in about the standard toolpaths' time",
               r["status"] == "pass" and g["status"] == "pass" and abs(g["removed_mm3"] - 2400) < 150
               and abs(g["program_min"] / ops[1]["min"] - 1) < 0.15, f"{g} vs {ops[1]['min']} min")

        # a drill in G-code: T2, pecking the 2.6 mm hole to its depth
        def drilled(lines):
            with open(os.path.join(gdir, "hole-top.nc"), "w") as fh:
                fh.write("\n".join(["G21 G90", "M6 T2", "M3 S6000", "G0 X10.5 Y16", "G0 Z6.5"] + lines + ["G0 Z10", "M5"]) + "\n")
            pl = plan("brass_bar_6x50", 21.0, (-0.5, -10, 0), [(up, ["em3175_1f", "dr25"])])
            pl["setups"][0]["gcode"] = "hole-top.nc"
            path = os.path.join(d, "ghole.stl")
            write_stl(path, hole)
            return mach.check_part(path, pl, cat, gcode_dir=gdir)["setups"][0]["gcode"]
        pecks = [ln for k in range(1, 9) for ln in (f"G1 Z{6 - 0.5 * k:.2f} F30", "G0 Z6.5", f"G0 Z{6 - 0.5 * k + 0.1:.2f}")]
        g = drilled(pecks)
        expect("gcode: a drill pecking 0.5 mm at F30 passes and removes the hole (about 17 mm^3)",
               g["status"] == "pass" and g["tools_used"] == ["dr25"] and 14 < g["removed_mm3"] < 20, str(g))
        g = drilled(["G1 Z4.0 F30"])
        expect("gcode: a drill sent 2 mm down in one move fails on its peck", set(g["violations"]) == {"peck"}, str(g["violations"]))
        g = drilled(pecks[:6] + ["G1 Z5.0 F30", "G1 X12.5 F30"])
        expect("gcode: a drill moved sideways in the cut fails (and gouges the hole's wall)",
               {"drill_sideways", "gouge"} <= set(g["violations"]), str(list(g["violations"])))

        pl = bar6([(up, ["em3175_1f"])])
        pl["setups"][0]["gcode"] = "nowhere.nc"
        r = mach.check_part(os.path.join(d, "gplate.stl"), pl, cat, gcode_dir=gdir)
        expect("gcode: a plan naming a G-code file that is not there fails", r["status"] == "fail" and r["gcode"]["failed"] == ["s0"])
        pl["setups"][0]["gcode"] = "../plate-top.nc"
        pl["hand"] = ["deburr", "ream the bore"]
        errs = mach.check_plan(pl, cat)
        expect("machinability: a G-code path outside out/machining/ and a hand operation not in the catalog are rejected",
               len(errs) == 2, str(errs))

        bad = bar6([((0.7, 0.7, 0), ["em3175_1f", "nope"])])
        bad["stock"]["item"] = "steel_bar"
        errs = mach.check_plan(bad, cat)
        expect("machinability: plan with a tilted tool axis, an unknown tool and unknown stock is rejected",
               len(errs) == 3 and check("badplan", rnd, bad)["status"] == "fail", str(errs))
        four = bar6([(up, ["em3175_1f"])] * 4)
        expect("machinability: four setups are rejected", any("setups" in e for e in mach.check_plan(four, cat)))

        # a cell's out/: one good part, then one more without a plan
        out = os.path.join(d, "out")
        os.makedirs(os.path.join(out, "machined"))
        os.makedirs(os.path.join(out, "machining"))
        write_stl(os.path.join(out, "machined", "plate.stl"), rnd)
        with open(os.path.join(out, "machining", "plate.json"), "w") as fh:
            json.dump(dict(bar6([(up, ["em3175_1f"])]), part="plate"), fh)
        got = {w: score_cell.machinability_check({"what": w}, out)["status"]
               for w in ("stock_fit", "reachability", "gcode", "machine_time")}
        expect("score_cell machinability: a good machined part passes stock fit, reachability, G-code and machine time",
               set(got.values()) == {"pass"}, str(got))
        write_stl(os.path.join(out, "machined", "orphan.stl"), rnd)
        score_cell._MACHINING.clear()
        got = {w: score_cell.machinability_check({"what": w}, out)["status"]
               for w in ("stock_fit", "reachability", "machine_time")}
        expect("score_cell machinability: a machined part with no plan fails all three",
               set(got.values()) == {"fail"}, str(got))
        empty = os.path.join(d, "empty_out")
        os.makedirs(empty)
        expect("score_cell machinability: a design that machines nothing passes",
               score_cell.machinability_check({"what": "reachability"}, empty)["status"] == "pass")


def main() -> int:
    test_islands()
    test_bed_fit()
    test_bore_probe()
    test_face_probe()
    test_unused_bindings()
    test_kinematics()
    test_binary_stl()
    test_score_cell_t4()
    test_kinematic_replay()
    test_assembled_contacts()
    test_arm_sim()
    test_rom_required()
    test_clean_copy()
    test_machinability()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILURES: {FAILURES}")
        return 1
    print("all checks green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
