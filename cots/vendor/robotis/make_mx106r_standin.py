#!/usr/bin/env python3
"""Tessellate ROBOTIS's MX-106R STEP model into the cots/ stand-in STL.

The STEP is ROBOTIS's simplified ("DUMMY") model of the MX-106R, as linked
from the e-manual's Drawings section. Its frame is kept as-is: origin on the
output axis at mid-case, +Z toward the horn (see cots/catalog.json).

Needs build123d (OpenCascade). Deterministic for a given build123d/OCP.
The STEP is not committed: fetch it first (fetch_mx106r.py --standin does both).

  python3 cots/vendor/robotis/make_mx106r_standin.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "MX-106R.stp")
DST = os.path.join(HERE, "..", "..", "standins", "servos", "mx-106r.stl")


def main() -> int:
    from build123d import export_stl, import_step
    shape = import_step(SRC)
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    export_stl(shape, DST, tolerance=0.01, angular_tolerance=0.1, ascii_format=False)
    print(f"wrote {os.path.normpath(DST)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
