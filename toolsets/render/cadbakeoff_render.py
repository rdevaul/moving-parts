#!/usr/bin/env python3
"""cadbakeoff-render: a neutral, headless STL -> PNG renderer.

Every toolset in the bakeoff renders through this one program, so renders
are not a toolset variable: an agent using yapCAD, build123d or OpenSCAD
sees its parts drawn the same way, and the Stage 3 referee compares like
with like. It needs only Python 3 and numpy: no OpenGL, no display, no GPU.

What it draws (orthographic, z-buffered, flat-shaded):
  - each input file as a body; several files (or a directory such as
    out/assembly/) are coloured one colour per body
  - silhouette and crease lines (faces meeting at more than --crease-deg),
    and lines where two bodies meet
  - BACK FACES IN MAGENTA. A closed, outward-facing mesh never shows a back
    face, so magenta means the mesh is open, inside-out, or has flipped
    triangles. With --section, the side of the plane nearer the camera is
    cut away in each view, and the inside of the cut shows the same colour,
    which reads as the cut face.
  - view label, axis triad (X red, Y green, Z blue) and the bounding box of
    everything drawn, in mm

Views: iso (from +X -Y +Z), front (from -Y), back, left, right (from +X),
top (from +Z), bottom, and 4up (top / iso over front / right, third-angle
layout, one common scale so sizes compare across panels).

Output is deterministic: the same input and options give a byte-identical
PNG, so renders can live under out/ and still pass the rebuild check.

Usage:
  cadbakeoff-render PART.stl -o PART.png
  cadbakeoff-render out/assembly/ -o out/renders/assembly.png --view 4up
  cadbakeoff-render a.stl b.stl -o ab.png --view front --section y=0
  options: --view VIEW  --size WxH (default 1200x900)  --section AXIS=VALUE
           --section-flip  --crease-deg 35  --no-edges  --no-labels  --title TEXT
"""

from __future__ import annotations

import argparse
import os
import re
import struct
import sys
import zlib

import numpy as np

# ---------------------------------------------------------------- input

def load_stl(path: str) -> np.ndarray:
    """Triangles as an (N, 3, 3) float64 array. ASCII or binary STL."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        data = fh.read()
    if size >= 84:
        (count,) = struct.unpack("<I", data[80:84])
        if size == 84 + 50 * count:
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
            arr = np.frombuffer(data, dtype=rec, count=count, offset=84)
            return arr["v"].astype(np.float64)
    text = data.decode("utf-8", errors="replace")
    del data
    coords = " ".join(re.findall(r"vertex\s+(\S+\s+\S+\s+\S+)", text))
    del text
    vals = np.fromstring(coords, dtype=np.float64, sep=" ") if coords else np.empty(0)
    if vals.size == 0 or vals.size % 9:
        raise ValueError(f"{path}: not a readable STL")
    return vals.reshape(-1, 3, 3)


def collect_inputs(paths) -> list:
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(".stl"))
        else:
            files.append(p)
    if not files:
        raise ValueError("no STL files given")
    return files


# ---------------------------------------------------------------- views

_ISO = np.array([1.0, -1.0, 1.0]) / np.sqrt(3.0)
VIEWS = {  # name: (direction the camera looks, i.e. into the scene; up hint; label)
    "iso":    (-_ISO, (0, 0, 1), "ISO"),
    "front":  ((0, 1, 0), (0, 0, 1), "FRONT (FROM -Y)"),
    "back":   ((0, -1, 0), (0, 0, 1), "BACK (FROM +Y)"),
    "right":  ((-1, 0, 0), (0, 0, 1), "RIGHT (FROM +X)"),
    "left":   ((1, 0, 0), (0, 0, 1), "LEFT (FROM -X)"),
    "top":    ((0, 0, -1), (0, 1, 0), "TOP (FROM +Z)"),
    "bottom": ((0, 0, 1), (0, -1, 0), "BOTTOM (FROM -Z)"),
}
FOUR_UP = (("top", "iso"), ("front", "right"))  # third-angle: top over front, right beside it


def camera(view: str):
    look, up_hint, label = VIEWS[view]
    v = np.asarray(look, dtype=np.float64)
    v /= np.linalg.norm(v)
    right = np.cross(v, np.asarray(up_hint, dtype=np.float64))
    right /= np.linalg.norm(right)
    up = np.cross(right, v)
    return v, right, up, label


# ---------------------------------------------------------------- raster

BACKGROUND = np.array([255, 255, 255], dtype=np.float64)
BACKFACE = np.array([214, 40, 200], dtype=np.float64)
LINE = np.array([35, 35, 40], dtype=np.float64)
SINGLE = np.array([150, 172, 198], dtype=np.float64)
PALETTE = np.array([  # one colour per body, in input order
    [150, 172, 198], [231, 160, 92], [128, 186, 132], [205, 120, 120], [176, 150, 205],
    [222, 200, 110], [110, 180, 190], [190, 160, 130], [160, 160, 160], [220, 150, 180],
], dtype=np.float64)

_TIERS = (4, 16, 64)  # candidate-grid sizes for vectorised rasterisation


def rasterize(scr, depth, W, H, clip=None):
    """Z-buffer rasterisation.

    scr    (N, 3, 2) pixel coordinates (pixel centres at i + 0.5)
    depth  (N, 3) depth along the view direction (smaller = nearer)
    clip   optional (N, 3) values; pixels where the interpolated value is > 0
           are discarded (section plane)
    Returns (zbuf, tri_id) of shape (H, W); tri_id is -1 for background.
    """
    zbuf = np.full(H * W, np.inf)
    tid = np.full(H * W, -1, dtype=np.int64)
    x, y = scr[:, :, 0], scr[:, :, 1]
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ix0 = np.clip(np.ceil(x.min(1) - 0.5), 0, W - 1).astype(np.int64)
    ix1 = np.clip(np.floor(x.max(1) - 0.5), 0, W - 1).astype(np.int64)
    iy0 = np.clip(np.ceil(y.min(1) - 0.5), 0, H - 1).astype(np.int64)
    iy1 = np.clip(np.floor(y.max(1) - 0.5), 0, H - 1).astype(np.int64)
    onscreen = ((np.abs(area) > 1e-12) & (x.max(1) >= 0) & (x.min(1) <= W)
                & (y.max(1) >= 0) & (y.min(1) <= H) & (ix1 >= ix0) & (iy1 >= iy0))
    span = np.maximum(ix1 - ix0, iy1 - iy0) + 1

    def emit(ids, px, py):
        """px, py: (len(ids), M) candidate pixel indices per triangle."""
        cx, cy = px + 0.5, py + 0.5
        X, Y = x[ids], y[ids]
        a = area[ids][:, None]
        w0 = ((X[:, 2:3] - X[:, 1:2]) * (cy - Y[:, 1:2]) - (cx - X[:, 1:2]) * (Y[:, 2:3] - Y[:, 1:2])) / a
        w1 = ((X[:, 0:1] - X[:, 2:3]) * (cy - Y[:, 2:3]) - (cx - X[:, 2:3]) * (Y[:, 0:1] - Y[:, 2:3])) / a
        w2 = 1.0 - w0 - w1
        eps = -1e-9
        ok = ((w0 >= eps) & (w1 >= eps) & (w2 >= eps)
              & (px >= ix0[ids][:, None]) & (px <= ix1[ids][:, None])
              & (py >= iy0[ids][:, None]) & (py <= iy1[ids][:, None]))
        D = depth[ids]
        z = w0 * D[:, 0:1] + w1 * D[:, 1:2] + w2 * D[:, 2:3]
        if clip is not None:
            C = clip[ids]
            ok &= (w0 * C[:, 0:1] + w1 * C[:, 1:2] + w2 * C[:, 2:3]) <= 0.0
        rows = np.broadcast_to(ids[:, None], ok.shape)[ok]
        pix = (py[ok] * W + px[ok]).astype(np.int64)
        z = z[ok]
        if pix.size == 0:
            return
        order = np.lexsort((rows, z, pix))  # by pixel, then nearest, then lowest id
        pix, z, rows = pix[order], z[order], rows[order]
        first = np.ones(pix.size, dtype=bool)
        first[1:] = pix[1:] != pix[:-1]
        pix, z, rows = pix[first], z[first], rows[first]
        better = z < zbuf[pix]
        zbuf[pix[better]] = z[better]
        tid[pix[better]] = rows[better]

    remaining = onscreen.copy()
    for K in _TIERS:
        sel = np.nonzero(remaining & (span <= K))[0]
        remaining[sel] = False
        if sel.size == 0:
            continue
        oy, ox = np.divmod(np.arange(K * K), K)
        step = max(1, 2_000_000 // (K * K))
        for s in range(0, sel.size, step):
            ids = sel[s:s + step]
            emit(ids, ix0[ids][:, None] + ox[None, :], iy0[ids][:, None] + oy[None, :])
    for i in np.nonzero(remaining)[0]:  # large triangles: one full bbox grid each
        gy, gx = np.mgrid[iy0[i]:iy1[i] + 1, ix0[i]:ix1[i] + 1]
        emit(np.array([i]), gx.reshape(1, -1), gy.reshape(1, -1))
    return zbuf.reshape(H, W), tid.reshape(H, W)


def shade(tris, body, colors, v, right, up, tid, zbuf, px_mm, crease_deg, edges):
    """RGB image (H, W, 3) float from the z-buffer and triangle ids."""
    H, W = tid.shape
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    norm = np.linalg.norm(n, axis=1)
    n = n / np.where(norm > 0, norm, 1.0)[:, None]
    facing = -(n @ v)  # > 0: the face points at the camera
    back = facing < 0
    ns = np.where(back[:, None], -n, n)  # shading normal, toward the camera
    key = -0.75 * v + 0.45 * up - 0.35 * right
    key /= np.linalg.norm(key)
    light = 0.30 + 0.55 * np.clip(ns @ key, 0, 1) + 0.18 * np.clip(ns @ -v, 0, 1)
    light = np.clip(light, 0, 1)
    base = np.where(back[:, None], BACKFACE, colors[body])
    tri_rgb = base * light[:, None]

    img = np.empty((H, W, 3))
    img[:] = BACKGROUND
    fg = tid >= 0
    img[fg] = tri_rgb[tid[fg]]

    if edges:
        line = np.zeros((H, W), dtype=bool)
        cos_c = np.cos(np.radians(crease_deg))
        # faces seen nearly edge-on: on a finely tessellated curved surface,
        # neighbouring pixels near the silhouette land on triangles whose
        # normals differ a lot, which would draw a thick false rim. The
        # silhouette itself is still drawn against the background.
        steep = np.abs(facing) >= 0.2
        for dy, dx in ((0, 1), (1, 0)):
            a = tid[: H - dy, : W - dx]
            b = tid[dy:, dx:]
            fa, fb = a >= 0, b >= 0
            diff = (a != b) & (fa | fb)
            both = diff & fa & fb
            sil = diff & (fa != fb)
            ia, ib = np.where(fa, a, 0), np.where(fb, b, 0)
            square = both & steep[ia] & steep[ib]
            crease = square & ((ns[ia] * ns[ib]).sum(-1) < cos_c)
            bodies = both & (body[ia] != body[ib])
            za, zb = zbuf[: H - dy, : W - dx], zbuf[dy:, dx:]
            jump = square & (np.abs(np.where(fa, za, 0) - np.where(fb, zb, 0)) > 4.0 * px_mm)
            hit = sil | crease | bodies | jump
            # draw on the nearer (or the only foreground) side of the pair
            near_a = hit & (fa & (~fb | (np.where(fa, za, np.inf) <= np.where(fb, zb, np.inf))))
            near_b = hit & ~near_a
            line[: H - dy, : W - dx] |= near_a
            line[dy:, dx:] |= near_b
        img[line] = LINE
    return img


# ---------------------------------------------------------------- overlays

_FONT = {  # 5x7 bitmap glyphs, rows top to bottom
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 10001 11001 10101 10011 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    " ": "00000 00000 00000 00000 00000 00000 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    "-": "00000 00000 00000 11111 00000 00000 00000", "+": "00000 00100 00100 11111 00100 00100 00000",
    ":": "00000 01100 01100 00000 01100 01100 00000", "/": "00001 00001 00010 00100 01000 10000 10000",
    "(": "00010 00100 01000 01000 01000 00100 00010", ")": "01000 00100 00010 00010 00010 00100 01000",
    "=": "00000 00000 11111 00000 11111 00000 00000", "_": "00000 00000 00000 00000 00000 00000 11111",
    ",": "00000 00000 00000 00000 01100 00100 01000", "?": "01110 10001 00001 00010 00100 00000 00100",
}


def draw_text(img, text, x, y, scale=2, color=(30, 30, 30)):
    H, W = img.shape[:2]
    cx = x
    for ch in text.upper():
        rows = _FONT.get(ch, _FONT["?"]).split()
        for r, bits in enumerate(rows):
            for c, bit in enumerate(bits):
                if bit == "1":
                    y0, x0 = y + r * scale, cx + c * scale
                    if 0 <= y0 and y0 + scale <= H and 0 <= x0 and x0 + scale <= W:
                        img[y0:y0 + scale, x0:x0 + scale] = color
        cx += 6 * scale


def draw_line(img, x0, y0, x1, y1, color, width=2):
    H, W = img.shape[:2]
    n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for t in np.linspace(0.0, 1.0, n):
        px, py = int(round(x0 + t * (x1 - x0))), int(round(y0 + t * (y1 - y0)))
        ya, xa = max(0, py - width // 2), max(0, px - width // 2)
        img[ya:min(H, py - width // 2 + width), xa:min(W, px - width // 2 + width)] = color


def draw_triad(img, right, up, x, y, length=34, scale=2):
    for axis, color, name in (((1, 0, 0), (215, 40, 40), "X"), ((0, 1, 0), (40, 160, 60), "Y"),
                              ((0, 0, 1), (40, 80, 215), "Z")):
        a = np.asarray(axis, dtype=np.float64)
        dx, dy = float(a @ right), -float(a @ up)
        if abs(dx) < 0.15 and abs(dy) < 0.15:  # pointing at or away from the camera
            img[y - 3:y + 3, x - 3:x + 3] = color
            draw_text(img, name, x - 22, y + 6, scale, color)
            continue
        draw_line(img, x, y, x + dx * length, y + dy * length, color)
        draw_text(img, name, int(x + dx * (length + 12)) - 5, int(y + dy * (length + 12)) - 7, scale, color)


# ---------------------------------------------------------------- render

def render(files, out, view="iso", size=(1200, 900), section=None, crease_deg=35.0,
           edges=True, labels=True, title=None, section_flip=False):
    meshes = [load_stl(f) for f in files]
    body = np.concatenate([np.full(len(m), k, dtype=np.int64) for k, m in enumerate(meshes)])
    tris = np.concatenate(meshes)
    colors = PALETTE if len(meshes) > 1 else SINGLE[None, :]
    if len(meshes) > 1:
        colors = PALETTE[np.arange(len(meshes)) % len(PALETTE)]

    coord = None
    if section is not None:
        axis, value = section
        coord = tris[:, :, "xyz".index(axis)] - value

    lo = tris.reshape(-1, 3).min(0)
    hi = tris.reshape(-1, 3).max(0)
    W, H = size
    grid = FOUR_UP if view == "4up" else ((view,),)
    rows, cols = len(grid), len(grid[0])
    pw, ph = W // cols, H // rows
    margin = 0.10
    header = 34 if labels else 0
    footer = 30 if labels else 0

    corners = np.array([[a, b, c] for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (lo[2], hi[2])])
    scale = np.inf
    for row in grid:  # one scale for all panels, from the bounding box
        for name in row:
            v, right, up, _ = camera(name)
            ext_r = np.ptp(corners @ right)
            ext_u = np.ptp(corners @ up)
            avail_w = pw * (1 - 2 * margin)
            avail_h = (ph - header - footer) * (1 - 2 * margin)
            scale = min(scale, avail_w / max(ext_r, 1e-9), avail_h / max(ext_u, 1e-9))
    px_mm = 1.0 / scale
    centre = (lo + hi) / 2.0

    canvas = np.empty((H, W, 3))
    canvas[:] = BACKGROUND
    for r, row in enumerate(grid):
        for c, name in enumerate(row):
            v, right, up, label = camera(name)
            rel = tris - centre
            sx = (rel @ right) * scale + pw / 2.0
            sy = (ph + header - footer) / 2.0 - (rel @ up) * scale
            scr = np.stack([sx, sy], axis=-1)
            depth = rel @ v
            clip = None
            if coord is not None:
                # cut away the side between the camera and the plane, so the
                # cut faces look at the viewer; perpendicular views keep the
                # negative side. --section-flip keeps the other side.
                toward = float(v["xyz".index(section[0])])
                keep_pos = toward > 1e-9
                if section_flip:
                    keep_pos = not keep_pos
                clip = -coord if keep_pos else coord  # discard where clip > 0
            zbuf, tid = rasterize(scr, depth, pw, ph, clip)
            panel = shade(tris, body, colors, v, right, up, tid, zbuf, px_mm, crease_deg, edges)
            if labels:
                draw_text(panel, label, 12, 10)
                draw_triad(panel, right, up, 46, ph - footer - 40)
            if rows * cols > 1:
                panel[:, -1] = panel[-1, :] = (200, 200, 200)
            canvas[r * ph:(r + 1) * ph, c * pw:(c + 1) * pw] = panel

    if labels:
        d = hi - lo
        info = f"BBOX {d[0]:.2f} X {d[1]:.2f} X {d[2]:.2f} MM"
        if len(meshes) > 1:
            info += f"   {len(meshes)} BODIES"
        if section is not None:
            info += f"   SECTION {section[0]}={section[1]:g}"
        draw_text(canvas, info, 12, H - 24)
        if title:
            draw_text(canvas, title, max(12, W - 12 - 12 * len(title)), H - 24)

    write_png(out, np.clip(np.rint(canvas), 0, 255).astype(np.uint8))


def write_png(path: str, img: np.ndarray):
    """Deterministic RGB8 PNG (filter 0, zlib level 9, no timestamps)."""
    H, W, _ = img.shape
    raw = np.empty((H, 1 + W * 3), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = img.reshape(H, W * 3)

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw.tobytes(), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cadbakeoff-render", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="STL files, or directories of STL files (one body per file)")
    ap.add_argument("-o", "--output", required=True, help="PNG to write")
    ap.add_argument("--view", default="iso", choices=sorted(VIEWS) + ["4up"])
    ap.add_argument("--size", default="1200x900", help="WxH in pixels (default 1200x900)")
    ap.add_argument("--section", help="AXIS=VALUE: section plane, e.g. y=0. In each view the side between "
                    "the camera and the plane is cut away, so the cut faces the viewer")
    ap.add_argument("--section-flip", action="store_true", help="keep the other side of the section plane")
    ap.add_argument("--crease-deg", type=float, default=35.0,
                    help="draw a line where faces meet at more than this angle (default 35)")
    ap.add_argument("--no-edges", action="store_true", help="no silhouette or crease lines")
    ap.add_argument("--no-labels", action="store_true", help="no view label, triad or bbox text")
    ap.add_argument("--title", help="text for the bottom-right corner")
    args = ap.parse_args(argv)

    try:
        w, h = (int(t) for t in args.size.lower().split("x"))
        if w < 64 or h < 64:
            raise ValueError
    except ValueError:
        ap.error("--size must be WxH, each at least 64")
    section = None
    if args.section:
        m = re.fullmatch(r"\s*([xyzXYZ])\s*=\s*(-?[0-9.]+(?:[eE][-+]?\d+)?)\s*", args.section)
        if not m:
            ap.error("--section must be AXIS=VALUE, e.g. y=0")
        section = (m.group(1).lower(), float(m.group(2)))
    try:
        files = collect_inputs(args.inputs)
        render(files, args.output, args.view, (w, h), section, args.crease_deg,
               not args.no_edges, not args.no_labels, args.title, args.section_flip)
    except (OSError, ValueError) as exc:
        print(f"cadbakeoff-render: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
