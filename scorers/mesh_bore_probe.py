#!/usr/bin/env python3
"""Stage 1 analyser: bore probe about an arbitrary axis.

The bore WALL is axis-parallel: its face normal is perpendicular to the axis
(axis_align = |n . u| = 0). The bore CLOSURE (a disc that was never cut) is
axis-perpendicular: its normal is parallel to the axis (axis_align = 1).
So:

  - open bore    -> axis-perpendicular faces near the axis are RINGS only;
                    the axis passes through no face at all
  - blocked bore -> the axis pierces at least one face: a flat cap, or an
                    oblique one (a drill-point cone, a sloped wall)

The test is geometric (does the axis line pierce a face?), not "is there a
vertex on the axis": a CAD cap is often triangulated as a fan of rim
vertices with no vertex at the centre, and a vertex test would call that
blocked bore open.

Two settings must come from the brief, not the defaults:
  --angle-tol-deg  closure faces are those within this angle of
                   perpendicular. A hole whose axis is off by less than the
                   brief's angular tolerance must still be found.
  --span           the stretch of the axis to probe. The line is infinite;
                   in an assembly it runs on through other bodies, which
                   would read as a blocked bore.

Reported radii:
  clearance_radius_mm  distance from the axis to the nearest closure face,
                       measured in the face plane (0 when the axis pierces a
                       face). For an open bore this is the clear radius of
                       the faceted hole: the largest circle that fits inside
                       the polygon, which is what a pin actually sees.
  min/max_radius_mm    nearest/farthest closure-face vertex (informative)

Usage:
  python3 scorers/mesh_bore_probe.py part.stl --axis-origin 0,0,0 --axis-dir 0,0,1
      [--span S_MIN,S_MAX] [--angle-tol-deg 1.0] [--max-radius 5.0]
      [--open-min-radius 1e-3] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _meshio  # noqa: E402


def probe(path: str, origin, direction, max_radius: float = 5.0,
          open_min_radius: float = 1e-3, normal_tol: float | None = None,
          angle_tol_deg: float = 1.0, span=None) -> dict:
    """Probe the bore along the line origin + s * direction.

    angle_tol_deg  a face counts as a closure (axis-perpendicular) if its
                   normal is within this angle of the axis. Set it from the
                   brief's angular tolerance: a hole whose axis is off by
                   less than the tolerance must still be found. normal_tol,
                   if given, overrides it (|n . u| >= 1 - normal_tol).
    span           (s_min, s_max) in mm along the axis from `origin`, or None
                   for the whole line. In an assembly the line runs on
                   through other bodies, so probe only the bore's own extent.
    """
    n = math.sqrt(sum(c * c for c in direction))
    if n == 0:
        raise ValueError("axis direction is degenerate")
    ux, uy, uz = (c / n for c in direction)
    if normal_tol is None:
        normal_tol = 1.0 - math.cos(math.radians(angle_tol_deg))
    if span is not None:
        s_lo, s_hi = sorted(float(x) for x in span)

    def in_span(s):
        return span is None or s_lo - 1e-9 <= s <= s_hi + 1e-9

    mesh = _meshio.load_stl(path)
    u = (ux, uy, uz)
    # orthonormal basis (e1, e2) of the plane perpendicular to the axis
    helper = (1.0, 0.0, 0.0) if abs(ux) < 0.9 else (0.0, 1.0, 0.0)
    e1 = _normalize(_cross(u, helper))
    e2 = _cross(u, e1)

    def to_plane(p):
        """Axis-relative 2D coordinates of p, plus its position along the axis."""
        c = [p[k] - origin[k] for k in range(3)]
        return (_dot(c, e1), _dot(c, e2)), _dot(c, u)

    closures = []  # (tri index, 2D verts, station along axis, distance from axis)
    pierced = set()  # stations where the axis line passes through any face
    for i, t in enumerate(mesh.tris):
        p0, p1, p2 = mesh.verts[t.a], mesh.verts[t.b], mesh.verts[t.c]
        hit = _line_hits_triangle(origin, u, p0, p1, p2)
        if hit is not None and in_span(hit):
            pierced.add(round(hit, 6))
        cr = _cross(_sub(p1, p0), _sub(p2, p0))
        crlen = math.sqrt(_dot(cr, cr))
        if crlen == 0:
            continue
        if abs(_dot(cr, u) / crlen) < 1.0 - normal_tol:
            continue  # wall face (normal not along the axis) -> not a closure
        q = [to_plane(p) for p in (p0, p1, p2)]
        station = sum(qq[1] for qq in q) / 3.0
        if not in_span(station):
            continue
        pts2d = [qq[0] for qq in q]
        d = _point_tri_distance_2d((0.0, 0.0), pts2d)
        if d == 0.0:
            pierced.add(round(station, 6))
        if d <= max_radius:
            closures.append((i, pts2d, station, d))

    span_out = None if span is None else [s_lo, s_hi]
    if not closures and not pierced:
        return {"path": path, "bore_faces": 0, "min_radius_mm": None,
                "clearance_radius_mm": None, "open": False, "span_mm": span_out,
                "angle_tol_deg": math.degrees(math.acos(1.0 - normal_tol)),
                "note": "no axis-perpendicular faces near the axis -> bore not present"}

    radii = [math.hypot(*v) for _, pts2d, _, _ in closures for v in pts2d]
    clearance = 0.0 if pierced else min(d for *_, d in closures)
    return {
        "path": path,
        "bore_faces": len(closures),
        "clearance_radius_mm": clearance,
        "min_radius_mm": min(radii) if radii else 0.0,
        "max_radius_mm": max(radii) if radii else 0.0,
        "blocked_at_mm": sorted(pierced),  # stations along the axis where a face closes it
        "span_mm": span_out,
        "angle_tol_deg": math.degrees(math.acos(1.0 - normal_tol)),
        "open": not pierced and clearance > open_min_radius,
    }


def _line_hits_triangle(origin, u, p0, p1, p2, eps=1e-9):
    """Station s where the line origin + s*u meets the triangle (edges and
    vertices included), or None. Moller-Trumbore without the ray's s >= 0
    restriction; a line lying in the triangle's plane is not a hit."""
    e1 = _sub(p1, p0)
    e2 = _sub(p2, p0)
    h = _cross(u, e2)
    a = _dot(e1, h)
    scale = math.sqrt(_dot(e1, e1) * _dot(e2, e2))
    if scale == 0 or abs(a) <= 1e-12 * scale:
        return None
    f = 1.0 / a
    s = _sub(origin, p0)
    bu = f * _dot(s, h)
    if bu < -eps or bu > 1.0 + eps:
        return None
    q = _cross(s, e1)
    bv = f * _dot(u, q)
    if bv < -eps or bu + bv > 1.0 + eps:
        return None
    return f * _dot(e2, q)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normalize(a):
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n)


def _point_tri_distance_2d(p, tri, eps=1e-12):
    """0 if p is inside (or on) the 2D triangle, else distance to its nearest edge."""
    (ax, ay), (bx, by), (cx, cy) = tri
    px, py = p
    d1 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    d2 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
    d3 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
    has_neg = d1 < -eps or d2 < -eps or d3 < -eps
    has_pos = d1 > eps or d2 > eps or d3 > eps
    if not (has_neg and has_pos):
        return 0.0
    return min(_point_segment_distance_2d(p, tri[0], tri[1]),
               _point_segment_distance_2d(p, tri[1], tri[2]),
               _point_segment_distance_2d(p, tri[2], tri[0]))


def _point_segment_distance_2d(p, a, b):
    abx, aby = b[0] - a[0], b[1] - a[1]
    L2 = abx * abx + aby * aby
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby) / L2))
    return math.hypot(p[0] - (a[0] + t * abx), p[1] - (a[1] + t * aby))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl")
    ap.add_argument("--axis-origin", default="0,0,0")
    ap.add_argument("--axis-dir", default="0,0,1")
    ap.add_argument("--max-radius", type=float, default=5.0,
                    help="probe window: ignore axis-perpendicular faces farther than this from the axis")
    ap.add_argument("--open-min-radius", type=float, default=1e-3,
                    help="an unpierced bore narrower than this (mm) still counts as blocked")
    ap.add_argument("--angle-tol-deg", type=float, default=1.0,
                    help="a face is a closure if its normal is within this angle of the axis; "
                         "set from the brief's angular tolerance (default 1.0)")
    ap.add_argument("--normal-tol", type=float, default=None,
                    help="override: a face is a closure if |n . axis| >= 1 - normal_tol")
    ap.add_argument("--span", default=None,
                    help="S_MIN,S_MAX: probe only this stretch of the axis, in mm from "
                         "--axis-origin (default: the whole line)")
    ap.add_argument("--json", action="store_true")
    # "--span -16,16" or "--axis-origin -22,13,0": argparse reads a value
    # with a leading minus that is not a plain number as an option, so join
    # these vector options to their value before parsing
    argv, vec_opts, i = [], ("--axis-origin", "--axis-dir", "--span"), 0
    raw = sys.argv[1:]
    while i < len(raw):
        if raw[i] in vec_opts and i + 1 < len(raw):
            argv.append(f"{raw[i]}={raw[i + 1]}")
            i += 2
        else:
            argv.append(raw[i])
            i += 1
    args = ap.parse_args(argv)

    origin = tuple(float(x) for x in args.axis_origin.split(","))
    direction = tuple(float(x) for x in args.axis_dir.split(","))
    if len(origin) != 3 or len(direction) != 3:
        ap.error("origin and dir must be 3 comma-separated floats")

    try:
        span = None
        if args.span is not None:
            span = tuple(float(x) for x in args.span.split(","))
            if len(span) != 2:
                ap.error("--span must be S_MIN,S_MAX")
        result = probe(args.stl, origin, direction, args.max_radius, args.open_min_radius,
                       args.normal_tol, args.angle_tol_deg, span)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result["min_radius_mm"] is None:
            print(f"{args.stl}: {result['note']}")
        else:
            if result["open"]:
                verdict = "OPEN"
            elif result["blocked_at_mm"]:
                verdict = f"BLOCKED (axis pierces a face at {result['blocked_at_mm']} mm along the axis)"
            else:
                verdict = "BLOCKED (clearance below --open-min-radius)"
            print(f"{args.stl}: {result['bore_faces']} closure face(s), "
                  f"clearance radius {result['clearance_radius_mm']:.3f} mm, "
                  f"vertex radii {result['min_radius_mm']:.3f}-{result['max_radius_mm']:.3f} mm -> {verdict}")
    return 0 if result.get("open") else 1


if __name__ == "__main__":
    raise SystemExit(main())
