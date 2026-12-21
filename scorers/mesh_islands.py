#!/usr/bin/env python3
"""Stage 0/1 analyser: triangle count, bbox, islands, per-island volume/area.

Gate semantics (Stage 0, binary):
  - watertight: zero boundary edges, zero non-manifold edges, zero mixed
    orientation edges, per island
  - single island: exactly one solid component (slivers below
    --min-island-volume are reported but excluded from the count)
  - orientation: no inverted shells

Each component gets a role:
  solid     outward normals (positive signed volume)
  cavity    inward normals, enclosed by a solid: a sealed internal void of
            that solid. Not an island; it subtracts from the part's volume.
  inverted  inward normals, not enclosed by any solid: an inside-out shell.
            Fails the gate (slicers treat it as a hole or reject it).
  sliver    |volume| below --min-island-volume; reported, not counted

A mesh that fails watertight with zero-area triangles in it (two corners
welded to one vertex) gets a diagnosis: closed_without_degenerate says
whether dropping them would close it. That is the signature of edges
shorter than the file's float32 resolution, collapsed when the part was
written far from the origin; the gate still fails, since the file is open.

Usage:
  python3 scorers/mesh_islands.py part.stl [--json] [--weld-eps 1e-6]
      [--min-island-volume 1e-9]
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _meshio  # noqa: E402


def analyze(path: str, weld_eps: float = 1e-6, min_island_volume: float = 1e-9) -> dict:
    mesh = _meshio.load_stl(path, weld_eps=weld_eps)
    lo, hi = _meshio.bounds(mesh)
    dims = [hi[i] - lo[i] for i in range(3)]

    islands = []
    for group in _meshio.components(mesh):
        signed_vol = _meshio.signed_volume(mesh, group)
        bmin, bmax = _meshio.island_bounds(mesh, group)
        islands.append({
            "triangles": len(group),
            "signed_volume_mm3": signed_vol,
            "abs_volume_mm3": abs(signed_vol),
            "surface_area_mm2": _meshio.surface_area(mesh, group),
            "normal_orientation": "outward" if signed_vol > 0 else "inward",
            "bounds_min": list(bmin),
            "bounds_max": list(bmax),
            "defects": _meshio.edge_defects(mesh, group),
            "_tris": group,
        })
    islands.sort(key=lambda i: -i["abs_volume_mm3"])

    solids = []
    for isl in islands:
        if isl["abs_volume_mm3"] < min_island_volume:
            isl["role"] = "sliver"
        elif isl["signed_volume_mm3"] > 0:
            isl["role"] = "solid"
            solids.append(isl)
    for isl in islands:
        if "role" in isl:
            continue
        # inward shell: a cavity if some solid encloses it, else inside-out
        probe_pt = mesh.verts[mesh.tris[isl["_tris"][0]].a]
        parent = next(
            (n for n, sol in enumerate(solids)
             if sol["abs_volume_mm3"] > isl["abs_volume_mm3"]
             and _meshio.point_inside(mesh, sol["_tris"], probe_pt,
                                      (sol["bounds_min"], sol["bounds_max"]))),
            None)
        if parent is None:
            isl["role"] = "inverted"
        else:
            isl["role"] = "cavity"
            isl["cavity_of_solid"] = parent + 1  # 1-based among solids
    for isl in islands:
        del isl["_tris"]

    cavities = [i for i in islands if i["role"] == "cavity"]
    inverted = [i for i in islands if i["role"] == "inverted"]
    slivers = [i for i in islands if i["role"] == "sliver"]

    watertight = all(
        d["boundary_edges"] == 0
        and d["nonmanifold_edges"] == 0
        and d["mixed_orientation_edges"] == 0
        for d in (i["defects"] for i in islands)
    )
    orientation_ok = not inverted

    degenerate = [n for n, t in enumerate(mesh.tris) if t.a == t.b or t.b == t.c or t.c == t.a]
    closed_without_degenerate = None
    if degenerate and not watertight:
        skip = set(degenerate)
        d = _meshio.edge_defects(mesh, [n for n in range(len(mesh.tris)) if n not in skip])
        closed_without_degenerate = not any(d.values())

    return {
        "path": path,
        "triangles": len(mesh.tris),
        "vertices_welded": len(mesh.verts),
        "bbox_min": list(lo),
        "bbox_max": list(hi),
        "bbox_dims_mm": dims,
        "island_count": len(solids),
        "cavity_count": len(cavities),
        "inverted_count": len(inverted),
        "sliver_count": len(slivers),
        "net_volume_mm3": sum(i["signed_volume_mm3"] for i in solids + cavities),
        "watertight": watertight,
        "single_island": len(solids) == 1,
        "orientation_ok": orientation_ok,
        "gate_pass": watertight and len(solids) == 1 and orientation_ok,
        "degenerate_triangles": len(degenerate),
        "closed_without_degenerate": closed_without_degenerate,
        "islands": islands,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl", nargs="+")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--weld-eps", type=float, default=1e-6)
    ap.add_argument("--min-island-volume", type=float, default=1e-9,
                    help="components below this |volume| (mm^3) are slivers, not islands")
    args = ap.parse_args()

    results = []
    for path in args.stl:
        try:
            results.append(analyze(path, args.weld_eps, args.min_island_volume))
        except (OSError, ValueError) as exc:
            results.append({"path": path, "error": str(exc), "gate_pass": False})

    if args.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    else:
        for r in results:
            if "error" in r:
                print(f"{r['path']}: ERROR {r['error']}")
                continue
            print(f"{r['path']}: {r['triangles']} tris, "
                  f"{r['vertices_welded']} welded verts, "
                  f"bbox {r['bbox_dims_mm'][0]:.3f} x {r['bbox_dims_mm'][1]:.3f} x {r['bbox_dims_mm'][2]:.3f} mm")
            for n, isl in enumerate(r["islands"], 1):
                bmin, bmax = isl["bounds_min"], isl["bounds_max"]
                d = isl["defects"]
                print(f"  component {n} [{isl['role']}]: {isl['triangles']} tris, "
                      f"signed volume {isl['signed_volume_mm3']:+.3f} mm^3 "
                      f"({isl['normal_orientation']} normals), "
                      f"area {isl['surface_area_mm2']:.3f} mm^2, "
                      f"bbox [{bmin[0]:.1f},{bmin[1]:.1f},{bmin[2]:.1f}] -> "
                      f"[{bmax[0]:.1f},{bmax[1]:.1f},{bmax[2]:.1f}]")
                if any(d.values()):
                    print(f"    defects: boundary_edges={d['boundary_edges']} "
                          f"nonmanifold_edges={d['nonmanifold_edges']} "
                          f"mixed_orientation_edges={d['mixed_orientation_edges']}")
            if r["sliver_count"]:
                print(f"  ({r['sliver_count']} sliver component(s) excluded from island count)")
            if r["cavity_count"]:
                print(f"  ({r['cavity_count']} sealed internal cavit{'y' if r['cavity_count'] == 1 else 'ies'}; "
                      f"net volume {r['net_volume_mm3']:.3f} mm^3)")
            if r["closed_without_degenerate"] is not None:
                print(f"  ({r['degenerate_triangles']} zero-area triangle(s); without them the mesh is "
                      f"{'closed' if r['closed_without_degenerate'] else 'still open'})")
            verdict = "PASS" if r["gate_pass"] else "FAIL"
            print(f"  => {verdict}: single_island={r['single_island']} watertight={r['watertight']} "
                  f"orientation_ok={r['orientation_ok']}")

    return 0 if all(r.get("gate_pass") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
