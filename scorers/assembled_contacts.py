"""Judge the contacts present in the assembled pose: which overlaps are allowed.

kinematic_replay allows, for the whole motion, every body pair on different
links that already collides in the assembled pose (a MoveIt-style allowed
collision matrix). That is right for a screw in its hole or a bearing in its
seat, but it also waves through solids that overlap: gear teeth cut into each
other, a screw crossing a joint, two jaws modelled into one another. This
module measures each such pair exactly and keeps only the overlaps a real
assembly can have.

Each pair is intersected as solids (manifold3d, an exact mesh boolean). The
intersection's volume V and surface area A give its thickness, 2V/A (for a
thin slab of thickness t, V = t x face and A ~ 2 x face). A pair is:

  touch         V is 0: the surfaces meet, nothing overlaps;
  horn          one body is a catalog servo, the two links are joined by a
                revolute joint, and the whole overlap lies within HORN_R_MM of
                that joint's axis. That is the servo model's own horn disc,
                washer, bolt head or idler hub, which turns with the output and
                which another body (a separate horn, the link bolted to it) may
                legitimately occupy;
  thin          thickness <= THIN_MM or V <= SMALL_MM3: a modelling seam or
                a light fit, not two parts in one place;
  press fit     one body is a purchased bearing (not a printed part, named
                bearing...) and the thickness is <= PRESS_FIT_MM: a bearing
                pressed into its seat or onto its journal;
  interference  anything else. The check fails.

A pair whose mesh, or whose intersection, manifold3d reports as not a valid
solid is "unverifiable", and also fails the check (assembly bodies must be
watertight single solids already, by assembly_bodies_watertight).

Needs numpy and manifold3d.
"""
from __future__ import annotations

import numpy as np

THIN_MM = 0.1        # a seam or a light fit
PRESS_FIT_MM = 0.2   # a purchased bearing in its seat (cohort v2's measure 0.06 to 0.19 mm)
SMALL_MM3 = 1.0      # a sliver, however it is shaped
HORN_MARGIN_MM = 1.0  # beyond the horn disc's radius


def horn_radius(catalog):
    """The largest horn disc or idler feature radius among catalog servos, plus a margin (mm)."""
    r = 0.0
    for s in catalog.get("servos", {}).values():
        h, i = s.get("horn_geometry", {}), s.get("idler_geometry", {})
        r = max(r, h.get("disc_diameter", 0) / 2, h.get("washer_diameter", 0) / 2,
                i.get("hub_diameter", 0) / 2, i.get("recess_diameter", 0) / 2)
    return r + HORN_MARGIN_MM


def is_bearing(body):
    """A purchased bearing: named bearing... (as the T4 brief asks) and not a printed part."""
    return body.name.lower().startswith("bearing") and getattr(body, "kind", "") != "printed"


def _manifold(m3, tris):
    v, idx = np.unique(np.asarray(tris, float).reshape(-1, 3).round(6), axis=0, return_inverse=True)
    mesh = m3.Mesh(vert_properties=v.astype(np.float32), tri_verts=idx.reshape(-1, 3).astype(np.uint32))
    return m3.Manifold(mesh)


def _ok(m3, m):
    return m.status() == m3.Error.NoError


def judge(pairs, joints, catalog):
    """pairs: (a, b) Bodies colliding in the assembled pose, each with .name, .link, .kind and
    .tris in the assembled pose. joints: kinematics.json joints. Returns the report section."""
    rule = {"thin_mm": THIN_MM, "small_mm3": SMALL_MM3, "bearing_press_fit_mm": PRESS_FIT_MM,
            "horn_r_mm": horn_radius(catalog)}
    try:
        import manifold3d as m3
    except ImportError:
        return {"rule": rule, "pass": False, "contacts": [], "interferences": [],
                "error": "needs manifold3d (pip install manifold3d), in CADBAKEOFF_SIM_PYTHON"}
    by_links = {}
    for j in joints:
        by_links[(j["parent"], j["child"])] = by_links[(j["child"], j["parent"])] = j
    cache, rows = {}, []
    for a, b in pairs:
        for x in (a, b):
            if x.name not in cache:
                cache[x.name] = _manifold(m3, x.tris)
        ma, mb = cache[a.name], cache[b.name]
        row = {"pair": f"{a.name} / {b.name}", "links": [a.link, b.link]}
        j = by_links.get((a.link, b.link))
        row["joint"] = j["name"] if j else None
        if not (_ok(m3, ma) and _ok(m3, mb)):
            row.update(verdict="unverifiable",
                       why=f"not a valid solid: {a.name} {ma.status().name}, {b.name} {mb.status().name}")
            rows.append(row)
            continue
        inter = ma ^ mb
        vol = float(inter.volume())
        if not _ok(m3, inter):
            row.update(verdict="unverifiable", why=f"intersection {inter.status().name}")
        elif vol <= 1e-6:
            row.update(verdict="touch", volume_mm3=0.0)
        else:
            area = float(inter.surface_area())
            thick = 2 * vol / area if area > 0 else 0.0
            pts = np.asarray(inter.to_mesh().vert_properties)[:, :3].astype(float)
            row.update(volume_mm3=round(vol, 3), thickness_mm=round(thick, 3),
                       extent_mm=[round(float(e), 2) for e in pts.max(0) - pts.min(0)])
            horn = False
            if j and j["type"] == "revolute" and "servo" in (a.kind, b.kind):
                o, ax = np.array(j["origin"], float), np.array(j["axis"], float)
                ax /= np.linalg.norm(ax)
                v = pts - o
                r = float(np.linalg.norm(v - np.outer(v @ ax, ax), axis=1).max())
                row["max_r_from_axis_mm"] = round(r, 2)
                horn = r <= rule["horn_r_mm"]
            if horn:
                row["verdict"] = "horn"
            elif thick <= THIN_MM or vol <= SMALL_MM3:
                row["verdict"] = "thin"
            elif thick <= PRESS_FIT_MM and any(is_bearing(x) for x in (a, b)):
                row["verdict"] = "press_fit"
            else:
                row["verdict"] = "interference"
        rows.append(row)
    bad = [r for r in rows if r["verdict"] in ("interference", "unverifiable")]
    counts = {k: sum(r["verdict"] == k for r in rows)
              for k in ("touch", "horn", "thin", "press_fit", "interference", "unverifiable")}
    return {"rule": rule, "pass": not bad, "counts": counts,
            "interferences": sorted(bad, key=lambda r: -r.get("volume_mm3", 0)),
            "contacts": rows, "error": None}
