#!/usr/bin/env python3
"""Selftest for cadbakeoff-render. Exit 0 = renderer healthy.

Builds tiny STLs, renders them, decodes the PNGs, and checks what a reader
of the image relies on: output is byte-deterministic, a correct closed box
shows no magenta, an inside-out box is magenta, a section shows magenta cut
faces, and each body of an assembly gets its own colour.
"""

from __future__ import annotations

import os
import struct
import sys
import tempfile
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadbakeoff_render as R  # noqa: E402

FAILURES = []


def expect(name, cond, detail=""):
    print(f"[{'ok' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        FAILURES.append(name)


def box(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]
    return [t for a, b, c, d in quads for t in ((v[a], v[b], v[c]), (v[a], v[c], v[d]))]


def write_stl(path, tris):
    with open(path, "wb") as fh:
        fh.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for t in tris:
            fh.write(struct.pack("<12fH", 0, 0, 0, *t[0], *t[1], *t[2], 0))


def read_png(path):
    """Decode the renderer's own output (RGB8, filter 0, one IDAT)."""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, w, h = 8, b"", 0, 0
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos:pos + 4])
        tag, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            w, h = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, 1 + 3 * w)
    return raw[:, 1:].reshape(h, w, 3)


def magenta_fraction(img):
    r, g, b = (img[..., k].astype(int) for k in range(3))
    return float(((r > 1.6 * g + 20) & (b > 1.6 * g + 20)).mean())


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        good = os.path.join(td, "box.stl")
        write_stl(good, box(0, 0, 0, 40, 30, 20))
        inside_out = os.path.join(td, "inside_out.stl")
        write_stl(inside_out, [(a, c, b) for a, b, c in box(0, 0, 0, 40, 30, 20)])

        a, b = os.path.join(td, "a.png"), os.path.join(td, "b.png")
        R.render([good], a, "4up", (480, 360))
        R.render([good], b, "4up", (480, 360))
        expect("render: same input -> byte-identical PNG", open(a, "rb").read() == open(b, "rb").read())
        img = read_png(a)
        expect("render: PNG has the requested size", img.shape == (360, 480, 3), f"{img.shape}")
        expect("render: closed outward box shows no magenta", magenta_fraction(img) == 0.0,
               f"{magenta_fraction(img):.4f}")

        p = os.path.join(td, "inv.png")
        R.render([inside_out], p, "iso", (320, 240), labels=False)
        expect("render: inside-out box is magenta", magenta_fraction(read_png(p)) > 0.05,
               f"{magenta_fraction(read_png(p)):.3f}")

        p = os.path.join(td, "sec.png")
        R.render([good], p, "front", (320, 240), section=("y", 15.0), labels=False)
        expect("render: section shows magenta cut faces", magenta_fraction(read_png(p)) > 0.05,
               f"{magenta_fraction(read_png(p)):.3f}")

        part2 = os.path.join(td, "part2.stl")
        write_stl(part2, box(50, 0, 0, 70, 30, 20))
        p = os.path.join(td, "assy.png")
        R.render([good, part2], p, "front", (320, 240), labels=False, edges=False)
        img = read_png(p).reshape(-1, 3)
        fg = img[(img != 255).any(1)]
        hues = {tuple(c) for c in (fg // 32)}
        expect("render: two bodies get two colours", len(hues) >= 2, f"{len(hues)} colour bins")

        bad = os.path.join(td, "bad.stl")
        open(bad, "w").write("not an stl\n")
        try:
            R.load_stl(bad)
            expect("render: garbage input is rejected", False)
        except ValueError:
            expect("render: garbage input is rejected", True)

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILURES: {FAILURES}")
        return 1
    print("all checks green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
