#!/usr/bin/env python3
"""Stage 0 analyser: per-part build-volume fit (the 316 mm lesson).

Checks each printed part against the bed, per *part*, not per fused assembly.

The part's Z (its declared print orientation: resting on the bed, Z up) is
fixed. Rotation about Z is free, because a slicer turns parts on the bed:
the gate passes if the part fits axis-aligned, or if some rotation about Z
fits its footprint inside the bed's X/Y (a 300 x 20 mm bar fits a 256 x 256
bed on the diagonal). The rotation found is reported. --no-z-rotate makes
the gate axis-aligned only.

--allow-rotate additionally tests the 6 axis-aligned reorientations (laying
the part on another face). That changes the print orientation the cell
declared, so it is reported as advice and never passes the gate.

The gate is on part *size*, not position: slicers re-place a part on the
bed, and parts are commonly exported in assembly coordinates or centred on
the origin. Geometry below z = 0 is reported as a placement warning only.
A file holding more than one island is also warned about, because its
bounding box is then that of the group, not of one printed part.

Usage:
  python3 scorers/bed_fit.py part.stl [more.stl ...] [--bed 256,256,260]
      [--tol-mm 0.05] [--no-z-rotate] [--allow-rotate] [--json]
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _meshio  # noqa: E402

ROTATIONS = list(itertools.permutations(range(3)))  # 6 axis-aligned reorientations
SWEEP_STEP_DEG = 0.25


def _hull_2d(points):
    """Convex hull (monotone chain) of 2D points, counter-clockwise."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _extent(hull, theta):
    """Footprint size (along bed X, along bed Y) with the part turned by theta."""
    c, s = math.cos(theta), math.sin(theta)
    us = [c * x - s * y for x, y in hull]
    vs = [s * x + c * y for x, y in hull]
    return max(us) - min(us), max(vs) - min(vs)


def z_rotation_fit(hull, bed_x, bed_y, tol_mm):
    """Smallest-overshoot rotation about Z. Returns (fits, angle_deg, (w, h)).

    Overshoot f(theta) = max(w - bed_x, h - bed_y). Candidates are every hull
    edge direction (and its perpendicular), where the footprint's extremes
    change, plus a sweep every SWEEP_STEP_DEG; the best is refined by golden
    section within one sweep step either side."""
    if len(hull) < 2:
        return True, 0.0, (0.0, 0.0)

    def over(t):
        w, h = _extent(hull, t)
        return max(w - bed_x, h - bed_y)

    cands = [math.radians(k * SWEEP_STEP_DEG) for k in range(int(180 / SWEEP_STEP_DEG))]
    n = len(hull)
    for i in range(n):
        (x0, y0), (x1, y1) = hull[i], hull[(i + 1) % n]
        a = -math.atan2(y1 - y0, x1 - x0)  # turn this edge onto bed X
        cands += [a % math.pi, (a + math.pi / 2) % math.pi]
    best = min(cands, key=lambda t: (over(t), t))
    lo, hi = best - math.radians(SWEEP_STEP_DEG), best + math.radians(SWEEP_STEP_DEG)
    g = (math.sqrt(5) - 1) / 2
    a, b = hi - g * (hi - lo), lo + g * (hi - lo)
    for _ in range(60):
        if over(a) < over(b):
            hi, b = b, a
            a = hi - g * (hi - lo)
        else:
            lo, a = a, b
            b = lo + g * (hi - lo)
    refined = (lo + hi) / 2
    if over(refined) < over(best):
        best = refined
    w, h = _extent(hull, best)
    deg = math.degrees(best) % 180.0
    return (w <= bed_x + tol_mm and h <= bed_y + tol_mm), deg, (w, h)


def check(path: str, bed: tuple, tol_mm: float = 0.05, allow_rotate: bool = False,
          z_rotate: bool = True) -> dict:
    mesh = _meshio.load_stl(path)
    lo, hi = _meshio.bounds(mesh)
    dims = [hi[i] - lo[i] for i in range(3)]

    def fits(d):
        return all(d[i] <= bed[i] + tol_mm for i in range(3))

    fixed = fits(dims)
    z_fit, z_angle, z_dims = None, None, None  # None: not needed, or not tested
    if z_rotate and not fixed:
        if dims[2] > bed[2] + tol_mm:
            z_fit = False  # too tall: no turn about Z helps
        else:
            hull = _hull_2d([(v[0], v[1]) for v in mesh.verts])
            z_fit, z_angle, (zw, zh) = z_rotation_fit(hull, bed[0], bed[1], tol_mm)
            z_dims = [zw, zh, dims[2]]
    fit_rotations = []
    if allow_rotate:
        axes = ("x", "y", "z")
        for perm in ROTATIONS:
            # perm[i] = part axis placed along bed axis i
            placed = [dims[perm[i]] for i in range(3)]
            if fits(placed):
                fit_rotations.append({
                    "bed_X": f"part_{axes[perm[0]]}",
                    "bed_Y": f"part_{axes[perm[1]]}",
                    "bed_Z": f"part_{axes[perm[2]]}",
                    "placed_dims_mm": placed,
                })

    warnings = []
    # placement, not fit: reported, never gated
    z_below_floor = lo[2] < -tol_mm
    if z_below_floor:
        warnings.append(f"geometry extends below z=0 (min z {lo[2]:.3f} mm); "
                        "slicer must re-place the part")
    # count outward solids only: an inward shell is a cavity (or an inverted
    # shell, which mesh_islands gates on), not another part
    n_islands = sum(1 for g in _meshio.components(mesh) if _meshio.signed_volume(mesh, g) > 1e-9)
    if n_islands > 1:
        warnings.append(f"file holds {n_islands} islands; fit is measured on their "
                        "combined bbox, export one part per file for a per-part verdict")

    return {
        "path": path,
        "part_dims_mm": dims,
        "bbox_min": list(lo),
        "bbox_max": list(hi),
        "bed_mm": list(bed),
        "tol_mm": tol_mm,
        "overhang_mm": [max(0.0, dims[i] - bed[i]) for i in range(3)],
        "z_below_floor": z_below_floor,
        "islands": n_islands,
        "warnings": warnings,
        "fits_fixed_orientation": fixed,
        "fits_z_rotation": z_fit,          # None when not needed or not tested
        "z_rotation_deg": z_angle,         # turn about Z (CCW, degrees) that fits
        "z_rotated_dims_mm": z_dims,
        "fits_any_rotation": bool(fit_rotations) if allow_rotate else None,
        "fit_rotations": fit_rotations,
        "gate_pass": bool(fixed or z_fit),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl", nargs="+")
    ap.add_argument("--bed", default="256,256,260", help="bed size W,H,Z in mm (default P2S)")
    ap.add_argument("--tol-mm", type=float, default=0.05)
    ap.add_argument("--no-z-rotate", action="store_true",
                    help="axis-aligned only: do not let a rotation about Z rescue the fit")
    ap.add_argument("--allow-rotate", action="store_true",
                    help="also test axis-aligned reorientations onto another face (reporting only)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    bed = tuple(float(x) for x in args.bed.split(","))
    if len(bed) != 3:
        ap.error("--bed must be W,H,Z in mm")

    results = []
    for path in args.stl:
        try:
            results.append(check(path, bed, args.tol_mm, args.allow_rotate, not args.no_z_rotate))
        except (OSError, ValueError) as exc:
            results.append({"path": path, "error": str(exc), "gate_pass": False})

    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    else:
        for r in results:
            if "error" in r:
                print(f"{r['path']}: ERROR {r['error']}")
                continue
            d = r["part_dims_mm"]
            print(f"{r['path']}: part {d[0]:.3f} x {d[1]:.3f} x {d[2]:.3f} mm "
                  f"vs bed {r['bed_mm'][0]:g} x {r['bed_mm'][1]:g} x {r['bed_mm'][2]:g} mm "
                  f"(tol {r['tol_mm']} mm)")
            over = r["overhang_mm"]
            if any(over):
                print(f"  overhang: X +{over[0]:.3f} mm, Y +{over[1]:.3f} mm, Z +{over[2]:.3f} mm")
            for w in r["warnings"]:
                print(f"  warning: {w}")
            if args.allow_rotate:
                if r["fits_any_rotation"]:
                    print(f"  could fit with rotation: {r['fit_rotations']}")
                elif not r["fits_fixed_orientation"]:
                    print("  no axis-aligned rotation fits either")
            if r["fits_z_rotation"]:
                zd = r["z_rotated_dims_mm"]
                print(f"  fits turned {r['z_rotation_deg']:.2f} deg about Z: footprint "
                      f"{zd[0]:.3f} x {zd[1]:.3f} mm")
            verdict = "PASS" if r["gate_pass"] else "FAIL"
            how = "as built" if r["fits_fixed_orientation"] else (
                "turned about Z" if r["fits_z_rotation"] else "no rotation about Z fits")
            print(f"  => {verdict} (print orientation fixed; {how})")

    return 0 if all(r.get("gate_pass") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
