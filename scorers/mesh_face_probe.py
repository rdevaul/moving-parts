#!/usr/bin/env python3
"""Stage 1 analyser: horizontal-face probe at a given z (blind pockets,
unbored tops).

Reports, for every horizontal face (|n_z| >= 1 - --normal-tol) whose
centroid sits within --z-tol of the probe plane: combined XY extent, radial
range about the face-set centroid, total area, and area split by facing
(up = a top surface, down = an overhang / ceiling). Wall faces whose centroid
happens to land on the probe plane are not counted. A pocket that is supposed to open upward shows up here as a
missing annulus / reduced area at the top plane.

Set --z-tol from the brief's tolerance (T0's plate top is z = 6 +/-0.2, so
probe --z 6 --z-tol 0.2). Every horizontal face inside the window is
reported, grouped into z levels with their areas, so the caller can see
where the face actually is, and whether more than one level fell inside the
window. The default window (1e-4 mm) only finds a face at exactly --z.

Usage:
  python3 scorers/mesh_face_probe.py part.stl --z 40.0 [--z-tol 1e-4]
      [--normal-tol 1e-6] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _meshio  # noqa: E402


def probe(path: str, z: float, z_tol: float = 1e-4, normal_tol: float = 1e-6) -> dict:
    mesh = _meshio.load_stl(path)
    hits = []
    up_area = down_area = 0.0
    levels = {}  # rounded z -> [area, up_area, down_area]
    for i, t in enumerate(mesh.tris):
        p0, p1, p2 = mesh.verts[t.a], mesh.verts[t.b], mesh.verts[t.c]
        cz = (p0[2] + p1[2] + p2[2]) / 3.0
        if abs(cz - z) > z_tol:
            continue
        ux, uy = p1[0] - p0[0], p1[1] - p0[1]
        vx, vy = p2[0] - p0[0], p2[1] - p0[1]
        nz2 = ux * vy - uy * vx  # z component of (p1-p0) x (p2-p0) = 2 * signed xy area
        area = _meshio.tri_area(p0, p1, p2)
        if area == 0 or abs(nz2) / (2.0 * area) < 1.0 - normal_tol:
            continue  # not horizontal: a wall or sloped face crossing the plane
        hits.append(i)
        lvl = levels.setdefault(round(cz, 4), [0.0, 0.0, 0.0])
        lvl[0] += area
        if nz2 > 0:
            up_area += area
            lvl[1] += area
        else:
            down_area += area
            lvl[2] += area

    area = up_area + down_area
    pts = []
    for i in hits:
        t = mesh.tris[i]
        pts.extend(mesh.verts[v] for v in (t.a, t.b, t.c))

    if not pts:
        return {"path": path, "z": z, "z_tol": z_tol, "triangles": 0, "total_area_mm2": 0.0,
                "levels": [], "hit": False, "note": "no faces at this z"}

    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    radii = [math.hypot(p[0] - cx, p[1] - cy) for p in pts]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]

    return {
        "path": path,
        "z": z,
        "z_tol": z_tol,
        "triangles": len(hits),
        "total_area_mm2": area,
        "up_area_mm2": up_area,
        "down_area_mm2": down_area,
        "xy_extent_mm": [min(xs), max(xs), min(ys), max(ys)],
        "centroid": [cx, cy],
        "radial_range_mm": [min(radii), max(radii)],
        "levels": [{"z": lz, "area_mm2": a, "up_area_mm2": ua, "down_area_mm2": da}
                   for lz, (a, ua, da) in sorted(levels.items())],
        "hit": True,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl")
    ap.add_argument("--z", type=float, required=True)
    ap.add_argument("--z-tol", type=float, default=1e-4)
    ap.add_argument("--normal-tol", type=float, default=1e-6,
                    help="a face is horizontal if |n_z| >= 1 - normal_tol")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        result = probe(args.stl, args.z, args.z_tol, args.normal_tol)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if not result["hit"]:
            print(f"{args.stl}: no faces at z={args.z} (tol {args.z_tol})")
        else:
            xe = result["xy_extent_mm"]
            rr = result["radial_range_mm"]
            print(f"{args.stl} @ z={args.z}: {result['triangles']} tri(s), "
                  f"area {result['total_area_mm2']:.3f} mm^2 "
                  f"(up {result['up_area_mm2']:.3f}, down {result['down_area_mm2']:.3f}), "
                  f"extent x[{xe[0]:.3f},{xe[1]:.3f}] y[{xe[2]:.3f},{xe[3]:.3f}], "
                  f"radial about centroid [{rr[0]:.3f},{rr[1]:.3f}] mm")
            if len(result["levels"]) > 1 or result["levels"][0]["z"] != args.z:
                for lv in result["levels"]:
                    print(f"  level z={lv['z']:.4f}: area {lv['area_mm2']:.3f} mm^2 "
                          f"(up {lv['up_area_mm2']:.3f}, down {lv['down_area_mm2']:.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
