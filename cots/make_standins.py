#!/usr/bin/env python3
"""Build STL stand-ins for the parts and props in cots/catalog.json.

Stand-ins carry the real outer dimensions and mounting features of a part
(bore, outside diameter, head, across-flats), not its internal detail. They
are what a cell places in out/assembly/ for a purchased part, and what the
renderer draws. Pure stdlib; output is deterministic binary STL.

  python3 cots/make_standins.py                 # (re)write cots/standins/
  python3 cots/make_standins.py --check         # exit 1 if cots/standins/ is stale
  python3 cots/make_standins.py screw M3x10 -o screw_m3x10.stl
  python3 cots/make_standins.py nut M3 -o nut_m3.stl
  python3 cots/make_standins.py washer M3 -o washer_m3.stl
  python3 cots/make_standins.py bearing 6805 -o bearing_6805.stl

Frames (all Z up, mm):
  bearing   axis Z, centred on the origin (mid-width plane at z = 0)
  screw     axis Z, underside of the head at z = 0, head z 0..k, shank down
            to z = -length
  nut       axis Z, z 0..m, one pair of flats perpendicular to X (across-flats
            measured along X)
  washer    axis Z, z 0..h
  servo     not generated here: cots/standins/servos/mx-106r.stl is tessellated
            from ROBOTIS's STEP model by cots/vendor/robotis/make_mx106r_standin.py
            (needs build123d; run fetch_mx106r.py --standin, since neither the
            STEP nor this STL is committed); frame in catalog.json servos.MX-106R.frame
  props     see catalog.json "props"
"""

from __future__ import annotations

import argparse
import filecmp
import json
import math
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SEGS = 64


def catalog() -> dict:
    with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- geometry

def _oriented(tris):
    """Flip all triangles if the shell's signed volume is negative."""
    vol = sum(a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
              + a[2] * (b[0] * c[1] - b[1] * c[0]) for a, b, c in tris)
    return tris if vol > 0 else [(a, c, b) for a, b, c in tris]


def revolve(profile, segs=SEGS, offset=(0.0, 0.0, 0.0)):
    """Closed solid of revolution about Z from a closed (r, z) profile."""
    ox, oy, oz = offset
    tris = []
    n = len(profile)
    for k in range(n):
        (r0, z0), (r1, z1) = profile[k], profile[(k + 1) % n]
        for i in range(segs):
            a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * ((i + 1) % segs) / segs
            p00 = (ox + r0 * math.cos(a0), oy + r0 * math.sin(a0), oz + z0)
            p01 = (ox + r0 * math.cos(a1), oy + r0 * math.sin(a1), oz + z0)
            p10 = (ox + r1 * math.cos(a0), oy + r1 * math.sin(a0), oz + z1)
            p11 = (ox + r1 * math.cos(a1), oy + r1 * math.sin(a1), oz + z1)
            for t in ((p00, p10, p11), (p00, p11, p01)):
                if len(set(t)) == 3:
                    tris.append(t)
    return _oriented(tris)


def box(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]
    return [t for a, b, c, d in quads for t in ((v[a], v[b], v[c]), (v[a], v[c], v[d]))]


def hex_prism_with_hole(across_flats, height, hole_d, segs=48):
    """Hex prism (one flat pair perpendicular to X) with a round hole, z 0..height.
    segs must be a multiple of 6 so the hex corners are vertices."""
    R = across_flats / 2.0  # apothem
    r = hole_d / 2.0
    outer, inner = [], []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        sector = math.floor((a + math.pi / 6) / (math.pi / 3))  # flats at 0, 60, ... deg normals
        normal = sector * math.pi / 3
        k = R / math.cos(a - normal)
        outer.append((k * math.cos(a), k * math.sin(a)))
        inner.append((r * math.cos(a), r * math.sin(a)))
    tris = []
    for i in range(segs):
        j = (i + 1) % segs
        o0, o1, i0, i1 = outer[i], outer[j], inner[i], inner[j]
        for z, up in ((0.0, False), (height, True)):
            q = [(i0[0], i0[1], z), (o0[0], o0[1], z), (o1[0], o1[1], z), (i1[0], i1[1], z)]
            if up:
                tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            else:
                tris += [(q[0], q[2], q[1]), (q[0], q[3], q[2])]
        tris += [((o0[0], o0[1], 0), (o1[0], o1[1], 0), (o1[0], o1[1], height)),
                 ((o0[0], o0[1], 0), (o1[0], o1[1], height), (o0[0], o0[1], height)),
                 ((i0[0], i0[1], 0), (i0[0], i0[1], height), (i1[0], i1[1], height)),
                 ((i0[0], i0[1], 0), (i1[0], i1[1], height), (i1[0], i1[1], 0))]
    return _oriented(tris)


def write_stl(path, tris):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"cadbakeoff cots stand-in".ljust(80, b"\0") + struct.pack("<I", len(tris)))
        for a, b, c in tris:
            fh.write(struct.pack("<12fH", 0.0, 0.0, 0.0, *a, *b, *c, 0))


# ---------------------------------------------------------------- parts

def _metric(size: str) -> float:
    m = re.fullmatch(r"M(\d+(?:\.\d+)?)", size)
    if not m:
        raise ValueError(f"not a metric size: {size!r}")
    return float(m.group(1))


def bearing(cat, name):
    b = cat["bearings"]["items"][name]
    d, D, B = b["d"], b["D"], b["B"]
    return revolve([(d / 2, -B / 2), (D / 2, -B / 2), (D / 2, B / 2), (d / 2, B / 2)])


def screw(cat, spec):
    m = re.fullmatch(r"(M\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", spec)
    if not m:
        raise ValueError(f"screw spec must look like M3x10, got {spec!r}")
    size, length = m.group(1), float(m.group(2))
    h = cat["fasteners"]["socket_head_cap_screw"]["sizes"][size]
    d = _metric(size)
    return revolve([(0, -length), (d / 2, -length), (d / 2, 0), (h["dk"] / 2, 0),
                    (h["dk"] / 2, h["k"]), (0, h["k"])])


def nut(cat, size):
    n = cat["fasteners"]["hex_nut"]["sizes"][size]
    return hex_prism_with_hole(n["s"], n["m"], _metric(size))


def washer(cat, size):
    w = cat["fasteners"]["plain_washer"]["sizes"][size]
    return revolve([(w["d1"] / 2, 0), (w["d2"] / 2, 0), (w["d2"] / 2, w["h"]), (w["d1"] / 2, w["h"])])


def props(cat):
    p = cat["props"]
    b = p["water_bottle_500ml"]
    R, r = b["body_diameter"] / 2, b["neck_diameter"] / 2
    sh, top = b["shoulder_start_z"], b["height"]
    bottle = revolve([(0, 0), (R, 0), (R, sh), (r, top - b["neck_height"]), (r, top), (0, top)])
    c = p["cup"]
    cup = revolve([(0, 0), (c["outer_diameter"] / 2, 0), (c["outer_diameter"] / 2, c["height"]),
                   (c["inner_diameter"] / 2, c["height"]), (c["inner_diameter"] / 2, c["floor_thickness"]),
                   (0, c["floor_thickness"])])
    t = p["test_object_1kg"]
    bh, hd, hh = t["body_height"], t["handle_diameter"], t["handle_height"]
    test_obj = revolve([(0, 0), (t["body_diameter"] / 2, 0), (t["body_diameter"] / 2, bh),
                        (hd / 2, bh), (hd / 2, bh + hh), (0, bh + hh)])
    s = p["screwdriver"]
    hl, sl = s["handle_length"], s["shaft_length"]
    sd = revolve([(0, 0), (s["handle_diameter"] / 2, 0), (s["handle_diameter"] / 2, hl),
                  (s["shaft_diameter"] / 2, hl), (s["shaft_diameter"] / 2, hl + sl), (0, hl + sl)])
    # lying on its side along +X, resting on z = 0
    rh = s["handle_diameter"] / 2
    sd = [tuple((z, y, x + rh) for (x, y, z) in tri) for tri in sd]
    sd = _oriented(sd)
    return {"water_bottle_500ml": bottle, "cup": cup, "test_object_1kg": test_obj, "screwdriver": sd}


# ---------------------------------------------------------------- outputs

def standard_set(cat):
    """name -> triangles for everything committed under cots/standins/."""
    out = {}
    for name in cat["bearings"]["items"]:
        out[f"bearings/bearing_{name}"] = bearing(cat, name)
    for name, tris in props(cat).items():
        out[f"props/{name}"] = tris
    return out


def write_set(root):
    cat = catalog()
    for rel, tris in standard_set(cat).items():
        write_stl(os.path.join(root, rel + ".stl"), tris)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", nargs="?", choices=["screw", "nut", "washer", "bearing"])
    ap.add_argument("spec", nargs="?", help="e.g. M3x10 (screw), M3 (nut/washer), 6805 (bearing)")
    ap.add_argument("-o", "--output", help="STL to write (single part)")
    ap.add_argument("--check", action="store_true", help="verify cots/standins/ matches the catalog")
    args = ap.parse_args(argv)

    standins = os.path.join(HERE, "standins")
    if args.check:
        with tempfile.TemporaryDirectory() as td:
            write_set(td)
            stale = []
            for dirpath, _, files in os.walk(td):
                for f in files:
                    rel = os.path.relpath(os.path.join(dirpath, f), td)  # servos/ is not ours
                    have = os.path.join(standins, rel)
                    if not os.path.exists(have) or not filecmp.cmp(have, os.path.join(dirpath, f), shallow=False):
                        stale.append(rel)
        for rel in stale:
            print(f"stale or missing: cots/standins/{rel}")
        print("cots/standins up to date" if not stale else "run: python3 cots/make_standins.py")
        return 1 if stale else 0

    if args.kind:
        if not (args.spec and args.output):
            ap.error("give KIND SPEC -o OUT.stl")
        cat = catalog()
        try:
            tris = {"screw": screw, "nut": nut, "washer": washer, "bearing": bearing}[args.kind](cat, args.spec)
        except (KeyError, ValueError) as exc:
            print(f"error: unknown {args.kind} {args.spec!r} ({exc})", file=sys.stderr)
            return 2
        write_stl(args.output, tris)
        return 0

    write_set(standins)
    print(f"wrote {standins}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
