#!/usr/bin/env python3
"""T5 toolpaths: cut a machined part out of its stock, as a height field.

Used by scorers/machinability.py. Everything here works in one setup's frame
(z' is the tool axis, the tool points along -z') on a grid of `px` mm pixels:

  H   the part's height field (the stock's underside where there is no part)
  S   the top of the material still there; it starts as the stock and only
      comes down. A pixel with no material left holds `floor`
  B   the underside of the material in each column (the stock's own, or what
      a setup from the other side left)

Two things lower S:

  standard_toolpaths()   the scorer's own, for a setup with no G-code. Every
      flat end mill, largest first, roughs in levels of its depth of cut:
      rows a stepover apart plus a pass along every wall, wherever the tool
      fits and material is left that it can reach. Drills then plunge the
      holes that are theirs. Then each surface is finished by the fastest
      tool that reaches it. Machine time is the length of those paths over
      the catalog's feeds.
  GcodeRun               an agent's G-code for a setup, in the Carvera's
      dialect (cots/catalog.json, machines.carvera.gcode_dialect), move by
      move, with every limit of the brief checked as it goes.

Either way the result is the as-machined height field, which
machinability.py compares with the part.

Needs numpy.
"""

from __future__ import annotations

import math
import re

import numpy as np

WALL_SLOPE = 3.0         # rise over run above which a surface is a wall, not a slope
STAIR_MM = 0.02          # a flat end mill on a slope steps over by this
FIN_EPS = 0.005          # material thinner than this needs no finishing pass
GOUGE_MM = 0.05          # G-code may not cut deeper into the part than this
RAPID_TOL = 0.05         # a rapid this far into material is a rapid through stock
OVERLOAD = 1.5           # allowance on the material a cutting move may remove
CHUNK_MM = 2.0           # removal is judged over at least this much travel
Z_STEP = 0.02            # a sloping move of a shaped tool is simulated in steps of this
ARC_TOL = 0.005          # chord error when an arc is cut into straight moves
SAFE_Z = 15.0            # the tool starts, and changes, this far above the stock
MAX_MOVES = 2_000_000


# ---------------------------------------------------------------- tool shapes

def tool_tip(tool: dict, px: float):
    """Offsets (dy, dx) and tip heights p for the cutting part of a tool, in pixels and mm."""
    R = tool["diameter"] / 2.0
    n = int(math.ceil(R / px))
    ys, xs = np.mgrid[-n:n + 1, -n:n + 1]
    r = np.hypot(xs, ys) * px
    keep = r <= R + 1e-9
    return ys[keep], xs[keep], tip_profile(tool, r[keep])


def tip_profile(tool: dict, r):
    """Height of the tool's cutting surface above its tip at radius r."""
    R = tool["diameter"] / 2.0
    kind = tool["type"]
    if kind == "ball_end_mill":
        return R - np.sqrt(np.maximum(R * R - r * r, 0.0))
    if kind == "chamfer_mill":
        return r / math.tan(math.radians(tool.get("included_angle_deg", 90) / 2.0))
    if kind == "drill":
        return r / math.tan(math.radians(tool.get("point_angle_deg", 118) / 2.0))
    return np.zeros_like(r)


def cut_tip(tool: dict, px: float):
    """tool_tip() for the scorer's own toolpaths. A drill is taken a pixel
    slim, so that it enters a hole modelled at exactly its diameter (an STL
    circle is a polygon inside the true one)."""
    if tool["type"] == "drill":
        return tool_tip(dict(tool, diameter=tool["diameter"] - 2 * px), px)
    return tool_tip(tool, px)


def point_height(tool: dict) -> float:
    """How far a drill's point reaches below its full diameter (0 for other tools)."""
    if tool["type"] != "drill":
        return 0.0
    return tool["diameter"] / 2.0 / math.tan(math.radians(tool.get("point_angle_deg", 118) / 2.0))


def _disk(radius_px: float):
    n = int(math.ceil(radius_px))
    ys, xs = np.mgrid[-n:n + 1, -n:n + 1]
    keep = np.hypot(xs, ys) <= radius_px + 1e-9
    return ys[keep], xs[keep]


def _morph(A, dys, dxs, vals, dilate: bool):
    """Grey dilation (max of A shifted minus vals) or erosion (min of A shifted plus vals)."""
    pad = int(max(np.abs(dys).max(), np.abs(dxs).max())) if len(dys) else 0
    fill = -np.inf if dilate else np.inf
    P = np.pad(A, pad, constant_values=fill)
    ny, nx = A.shape
    out = np.full_like(A, fill)
    for dy, dx, v in zip(dys.tolist(), dxs.tolist(), np.broadcast_to(vals, dys.shape).tolist()):
        view = P[pad + dy: pad + dy + ny, pad + dx: pad + dx + nx]
        if dilate:
            np.maximum(out, view - v, out=out)
        else:
            np.minimum(out, view + v, out=out)
    return out


def tool_surfaces(H, tool: dict, px: float, floor: float, holder_d: float):
    """(T, C) for `tool` over the height field H.

    T is the lowest the tool's tip can be over each pixel without any part of
    the tool (tip, shank above the flutes, holder above the stickout) entering
    the part. C is the lowest surface the tool can leave: the erosion of T by
    the tip. A drill only plunges, and only where the part encloses the hole
    it makes, so it cannot be walked sideways to cut a slot: the hole may be
    up to about 0.15 mm larger than the drill."""
    dys, dxs, p = cut_tip(tool, px)
    T = _morph(H, dys, dxs, p, dilate=True)                       # tip clear of the part
    # above the flutes nothing cuts: a pixel wider than the cutter, so that a
    # wall taller than the flute length cannot be cut to its foot
    Rs = max(tool["shank"] / 2.0, tool["diameter"] / 2.0 + px)
    sy, sx = _disk(Rs / px)
    T = np.maximum(T, _morph(H, sy, sx, 0.0, dilate=True) - tool["flute_length"])
    f = max(1, int(round(0.5 / px)))                              # holder: on a 0.5 mm grid
    ny, nx = H.shape
    py, pxn = (-ny) % f, (-nx) % f
    Hc = np.pad(H, ((0, py), (0, pxn)), constant_values=-np.inf)
    Hc = Hc.reshape(Hc.shape[0] // f, f, Hc.shape[1] // f, f).max(axis=(1, 3))
    hy, hx = _disk((holder_d / 2.0) / (px * f) + 1.0)             # +1 cell: never optimistic
    Th = _morph(Hc, hy, hx, 0.0, dilate=True) - tool["stickout"]
    T = np.maximum(T, np.repeat(np.repeat(Th, f, axis=0), f, axis=1)[:ny, :nx])
    # not below the stock's underside, except a drill's point, which breaks through
    T = np.maximum(T, floor - point_height(tool))
    if tool["type"] == "drill":
        # a hole axis: the part stands above the drill's tip all round, just
        # outside the drill's diameter
        n = int(math.ceil(tool["diameter"] / 2.0 / px)) + 3
        ys, xs = np.mgrid[-n:n + 1, -n:n + 1]
        r = np.hypot(xs, ys) * px
        ring = (r > tool["diameter"] / 2.0 + 1.5 * px) & (r <= tool["diameter"] / 2.0 + 2.5 * px)
        around = _morph(H, ys[ring], xs[ring], 0.0, dilate=False)
        around[~np.isfinite(around)] = -np.inf
        edge = np.ones(H.shape, dtype=bool)                       # the ring must be on the grid
        edge[n:-n, n:-n] = False
        T = np.where((around > T + 1e-6) & ~edge, T, np.inf)
    return T, _morph(T, dys, dxs, p, dilate=False)


# ---------------------------------------------------------------- masks

def disk_rows(R: float, px: float) -> list:
    """The pixel disk of radius R as rows: (dy, w) spans dx in [-w, w]."""
    k = R / px
    n = int(math.floor(k + 1e-9))
    return [(dy, int(math.floor(math.sqrt(max(k * k - dy * dy, 0.0)) + 1e-9))) for dy in range(-n, n + 1)]


def dilate_disk(mask, rows: list):
    """Binary dilation of a mask by a pixel disk given as rows."""
    out = np.zeros_like(mask)
    if not mask.any():
        return out
    ny, nx = mask.shape
    wmax = max(w for _, w in rows)
    c = np.zeros((ny, nx + 2 * wmax + 1), dtype=np.int32)
    np.cumsum(np.pad(mask, ((0, 0), (wmax, wmax))), axis=1, out=c[:, 1:])
    for dy, w in rows:
        if abs(dy) >= ny:
            continue
        h = (c[:, wmax + w + 1: wmax + w + 1 + nx] - c[:, wmax - w: wmax - w + nx]) > 0
        if dy >= 0:
            out[dy:] |= h[:ny - dy]
        else:
            out[:dy] |= h[-dy:]
    return out


def boundary4(A):
    """Pixels of A with a neighbour (left, right, up, down) outside A. Off the grid counts as inside."""
    P = np.pad(A, 1, constant_values=True)
    return A & ~(P[:-2, 1:-1] & P[2:, 1:-1] & P[1:-1, :-2] & P[1:-1, 2:])


def chain_length(Bm, px: float) -> float:
    """Length of the thin curves a pixel mask draws: straight steps and diagonal ones."""
    if not Bm.any():
        return 0.0
    n4 = int((Bm[:, 1:] & Bm[:, :-1]).sum() + (Bm[1:] & Bm[:-1]).sum())
    d1 = Bm[1:, 1:] & Bm[:-1, :-1] & ~Bm[1:, :-1] & ~Bm[:-1, 1:]
    d2 = Bm[1:, :-1] & Bm[:-1, 1:] & ~Bm[1:, 1:] & ~Bm[:-1, :-1]
    return px * (n4 + math.sqrt(2.0) * int(d1.sum() + d2.sum()))


def _runs(rows) -> int:
    """How many separate runs of pixels a rows mask has."""
    return int(rows[:, 0].sum() + (rows[:, 1:] & ~rows[:, :-1]).sum())


def _crop(mask, n: int):
    """Slices of the bounding box of a mask, grown by n pixels."""
    ys = np.nonzero(mask.any(axis=1))[0]
    xs = np.nonzero(mask.any(axis=0))[0]
    return (slice(max(int(ys[0]) - n, 0), min(int(ys[-1]) + n + 1, mask.shape[0])),
            slice(max(int(xs[0]) - n, 0), min(int(xs[-1]) + n + 1, mask.shape[1])))


def active_centres(T, C, own, tip, eps: float = 1e-6):
    """Tool positions that cut the surface C at the pixels of `own`.

    C is the erosion of T by the tip; a position c cuts pixel q if
    T[c] + p(q - c) comes down to C[q]."""
    act = np.zeros(T.shape, dtype=bool)
    if not own.any():
        return act
    dys, dxs, p = tip
    n = int(max(np.abs(dys).max(), np.abs(dxs).max()))
    sl = _crop(own, n)
    Tc = T[sl]
    ny, nx = Tc.shape
    Cq = np.pad(np.where(own[sl], C[sl], -np.inf), n, constant_values=-np.inf) + eps
    a = np.zeros(Tc.shape, dtype=bool)
    for dy, dx, v in zip(dys.tolist(), dxs.tolist(), p.tolist()):
        a |= (Tc + v) <= Cq[n + dy: n + dy + ny, n + dx: n + dx + nx]
    act[sl] = a
    return act


def cut_from(T, V, tip):
    """The surface the tool leaves when its tip visits the positions V at height T: +inf where it cuts nothing."""
    out = np.full(T.shape, np.inf)
    if not V.any():
        return out
    dys, dxs, p = tip
    n = int(max(np.abs(dys).max(), np.abs(dxs).max()))
    sl = _crop(V, n)
    out[sl] = _morph(np.where(V[sl], T[sl], np.inf), dys, dxs, p, dilate=False)
    return out


def guard_block(S, T, V, tool: dict, px: float, holder_r: float):
    """Of the tool positions V at height T, those where the shank (above the
    flutes) or the holder (above the stickout) would meet the material S."""
    block = np.zeros(S.shape, dtype=bool)
    if not V.any():
        return block
    smax, tmin = float(S.max()), float(T[V].min())
    if tmin + tool["flute_length"] < smax - 1e-9:
        sy, sx = _disk(max(tool["shank"] / 2.0, tool["diameter"] / 2.0 + px) / px)
        block |= _morph(S, sy, sx, 0.0, dilate=True) > T + tool["flute_length"] + 1e-6
    if tmin + tool["stickout"] < smax - 1e-9:
        f = max(1, int(round(0.5 / px)))
        ny, nx = S.shape
        Sc = np.pad(S, ((0, (-ny) % f), (0, (-nx) % f)), constant_values=-np.inf)
        Sc = Sc.reshape(Sc.shape[0] // f, f, Sc.shape[1] // f, f).max(axis=(1, 3))
        hy, hx = _disk(holder_r / (px * f) + 1.0)
        up = _morph(Sc, hy, hx, 0.0, dilate=True)
        block |= np.repeat(np.repeat(up, f, axis=0), f, axis=1)[:ny, :nx] > T + tool["stickout"] + 1e-6
    return block & V


def _lower(S, B, floor, cand):
    """Lower S to cand where cand is below it; a column cut to its underside is empty. Returns mm^2 x mm removed."""
    hit = cand < S
    if not hit.any():
        return 0.0
    gone = float((S[hit] - np.maximum(cand[hit], B[hit])).clip(min=0.0).sum())
    S[hit] = np.where(cand[hit] <= B[hit] + 1e-9, floor, cand[hit])
    return gone


# ---------------------------------------------------------------- standard toolpaths

def standard_toolpaths(H, part, S, B, floor: float, names: list, tools: dict, params: dict,
                       surf: dict, px: float, holder_r: float) -> dict:
    """Cut the setup with the scorer's own toolpaths. Lowers S in place.

    names: the setup's tools; surf[name] = (T, C) from tool_surfaces().
    Returns the cutting time and what each tool did."""
    ny, nx = H.shape
    Cfin = np.minimum.reduce([surf[n][1] for n in names])
    Tg = np.maximum(Cfin, B)                                  # where the material should end up
    flats = sorted((n for n in names if tools[n]["type"] == "flat_end_mill"),
                   key=lambda n: -tools[n]["diameter"])
    leave = max([params[n]["depth_of_cut_mm"] for n in flats] or [0.05]) + 1e-6
    ops, notes, total_s = [], [], 0.0
    smax = float(S.max())

    # -- roughing: each flat end mill in levels, largest first, where it fits
    #    and where more than a finishing pass of material is left
    for n in flats:
        tool, q = tools[n], params[n]
        R, doc = tool["diameter"] / 2.0, q["depth_of_cut_mm"]
        T = surf[n][0]
        rest = S > Tg + leave
        if not rest.any():
            continue
        disk = disk_rows(R, px)
        # the tool stays within a tool width of the part: the rest of the stock is an offcut
        roi = dilate_disk(part, disk_rows(R + 2 * px, px))
        if not roi.any():
            continue
        pitch = max(1, int(q["stepover_mm"] / px + 1e-9))
        rowmask = (np.arange(ny) % pitch == pitch // 2)[:, None]
        ztop = float(S[rest].max())
        zlow = max(floor, float(T[roi].min()))
        z, levels, path, secs = ztop, 0, 0.0, 0.0
        prevA = prevM = None
        F = None
        length = 0.0
        # uncut stock the shank (above the flutes) or the holder (above the stickout) would meet
        guards = [[disk_rows(max(tool["shank"] / 2.0, R + px), px), tool["flute_length"], None, None],
                  [disk_rows(holder_r, px), tool["stickout"], None, None]]
        blocked = False
        while z > zlow + 1e-9:
            z = max(z - doc, zlow)
            A_T = T <= z + 1e-9
            mat = rest & (S > z + 1e-9)
            if not mat.any():
                continue
            fresh = prevA is None or not (np.array_equal(mat, prevM) and np.array_equal(A_T, prevA))
            block = None
            for g in guards:
                if z + g[1] >= smax - 1e-9:
                    continue
                m = S > z + g[1] + 1e-6
                if g[2] is None or not np.array_equal(m, g[2]):
                    g[2], g[3] = m, dilate_disk(m, g[0])
                    fresh = True
                block = g[3] if block is None else block | g[3]
            if fresh:
                prevA, prevM = A_T, mat
                ok = A_T & roi if block is None else A_T & roi & ~block
                contour = ok & boundary4(A_T) & dilate_disk(mat, disk)
                F = dilate_disk(contour, disk)
                # rows a stepover apart for what the pass along the walls leaves
                rows = ok & rowmask & ~contour & dilate_disk(mat & ~F, disk)
                F |= dilate_disk(rows, disk)
                length = float(rows.sum()) * px + _runs(rows) * pitch * px + chain_length(contour, px)
                if block is not None and (A_T & roi & block & dilate_disk(mat, disk)).any():
                    blocked = True
                if not F.any():
                    F = None
            if F is None:
                continue
            low = F & (S > z)
            S[low] = z
            S[low & (B >= z - 1e-9)] = floor
            levels += 1
            path += length
            secs += (length / q["feed_mm_min"] + doc / q["plunge_mm_min"]) * 60.0
        if levels:
            ops.append({"tool": n, "op": "rough", "levels": levels, "path_mm": round(path, 1), "min": round(secs / 60.0, 2)})
            total_s += secs
        if blocked:
            notes.append(f"{n} would have to go deeper beside uncut stock than its flute length "
                         f"({tool['flute_length']} mm) or stickout ({tool['stickout']} mm) allows; that material is left")

    # -- drilling: holes that still hold material and that a drill's shape makes
    for n in names:
        tool = tools[n]
        if tool["type"] != "drill":
            continue
        T, C = surf[n]
        own = (C <= Cfin + 1e-9) & (S > Tg + leave) & np.isfinite(C)
        if not own.any():
            continue
        tip = cut_tip(tool, px)
        V = active_centres(T, C, own, tip)
        V &= ~guard_block(S, T, V, tool, px, holder_r)
        gone = _lower(S, B, floor, cut_from(T, V, tip)) * px * px
        secs = gone / (math.pi * (tool["diameter"] / 2.0) ** 2) / params[n]["feed_mm_min"] * 60.0
        ops.append({"tool": n, "op": "drill", "removed_mm3": round(gone, 1), "min": round(secs / 60.0, 2)})
        total_s += secs

    # -- finishing: every surface by the fastest tool that reaches it there
    #    (a flat end mill on a slope has to stair-step it)
    gy, gx = np.gradient(np.where(np.isfinite(Cfin), Cfin, floor), px)
    sloped = np.hypot(gx, gy) >= 0.02
    near = dilate_disk(part, disk_rows(3 * px, px))
    tofin = (S > Tg + FIN_EPS) & near
    finishers = [n for n in names if tools[n]["type"] != "drill"]
    owner = np.full(H.shape, -1)
    best = np.zeros(H.shape)
    for k, n in enumerate(finishers):
        q = params[n]
        step = q.get("stepover_mm", px)
        fine = STAIR_MM if tools[n]["type"] == "flat_end_mill" else step
        rate = np.where(sloped, fine, step) * q["feed_mm_min"]
        better = (surf[n][1] <= Cfin + 1e-9) & (rate > best)
        owner[better], best[better] = k, rate[better]
    for k, n in enumerate(finishers):
        O = tofin & (owner == k)
        if not O.any():
            continue
        tool, q = tools[n], params[n]
        T, C = surf[n]
        tip = cut_tip(tool, px)
        step = q.get("stepover_mm", px)
        flat = tool["type"] == "flat_end_mill"
        if flat:
            Vf = active_centres(T, C, O & ~sloped, tip)
            pitch = max(1, int(step / px + 1e-9))
            rowmask = (np.arange(ny) % pitch == pitch // 2)[:, None]
            contour = boundary4(Vf)
            dense = active_centres(T, C, O & sloped, tip)
            rows = Vf & rowmask & ~contour & ~dense
            contour &= ~dense
            V = rows | contour | dense
            cand = np.minimum(S, cut_from(T, V, tip))
            missed = O & (cand > Tg + FIN_EPS)
            if missed.any():                                   # rows and a wall pass were not enough here
                dense |= active_centres(T, C, missed, tip)
                rows &= ~dense
                contour &= ~dense
                V = rows | contour | dense
            every = px / STAIR_MM                              # passes per pixel row on a slope
        else:
            dense, rows, contour, pitch = active_centres(T, C, O, tip), None, None, 1
            V = dense
            every = max(px / step, 1.0)
        block = guard_block(S, T, V, tool, px, holder_r)
        if block.any():
            notes.append(f"{n} would have to finish deeper beside uncut stock than its flute length "
                         f"({tool['flute_length']} mm) or stickout ({tool['stickout']} mm) allows; that surface is left")
            V, dense = V & ~block, dense & ~block
            if flat:
                rows, contour = rows & ~block, contour & ~block
        # the path follows T: its length along each pixel, walls excepted
        Tx = np.where(np.isfinite(T), T, floor)
        along = px * np.sqrt(1.0 + np.minimum(np.abs(np.gradient(Tx, px, axis=1)), WALL_SLOPE) ** 2)
        length = float(along[dense].sum()) * every
        if flat:
            length += float(along[rows].sum()) + _runs(rows) * pitch * px + chain_length(contour, px)
        if not V.any():
            continue
        before = S.copy()
        cand = cut_from(T, V, tip)
        gone = _lower(S, B, floor, cand) * px * px
        # a finishing pass takes what roughing leaves; anything thicker is cut at the tool's own rate
        thin = leave * float((S < before).sum()) * px * px
        excess = max(0.0, gone - thin)
        mrr = q["feed_mm_min"] * q["depth_of_cut_mm"] * q.get("stepover_mm", tool["diameter"] / 2.0)
        secs = (length / q["feed_mm_min"] + excess / mrr) * 60.0
        ops.append({"tool": n, "op": "finish", "path_mm": round(length, 1), "removed_mm3": round(gone, 1),
                    "min": round(secs / 60.0, 2)})
        total_s += secs
    return {"cut_s": total_s, "ops": ops, "notes": notes,
            "roughing_min": round(sum(o["min"] for o in ops if o["op"] != "finish"), 1),
            "finishing_min": round(sum(o["min"] for o in ops if o["op"] == "finish"), 1)}


# ---------------------------------------------------------------- G-code

_WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_OK_G = {17, 21, 40, 49, 54, 80, 90, 94}      # modes the dialect is already in, and cancels
_OK_M = {0, 1, 7, 8, 9}                       # pauses, air and vacuum: no effect here
_ENDS = {2, 30}


class GcodeRun:
    """One setup's G-code, run on the height field S (lowered in place).

    Coordinates are the setup frame's with the work origin at `offset`. The
    tool starts SAFE_Z above the stock, with no tool loaded and the spindle
    stopped. `names` are the setup's tools: T1 is names[0]."""

    def __init__(self, S, B, floor, x0, y0, px, offset, names, tools, params, machine, rapid_mm_min, tool_change_s):
        self.S, self.B, self.floor, self.px = S, B, floor, px
        ny, nx = S.shape
        self.xc = x0 + (np.arange(nx) + 0.5) * px
        self.yc = y0 + (np.arange(ny) + 0.5) * px
        self.x0, self.y0 = x0, y0
        self.off = [float(v) for v in offset]
        self.names, self.tools, self.params = names, tools, params
        self.max_rpm = machine["spindle"]["max_rpm"]
        self.work = machine["work_area_mm"]
        self.holder_r = machine["holder_clearance"]["diameter_mm"] / 2.0
        self.rapid, self.tool_change_s = rapid_mm_min, tool_change_s
        self.smax = float(S.max())
        self.safe = self.smax + SAFE_Z
        self.viol: dict = {}
        self.time_s = 0.0
        self.removed = 0.0
        self.moves = 0
        self.tool_changes = 0
        self.used: list = []

    def flag(self, kind: str, line: int, what: str, worst: float | None = None):
        v = self.viol.setdefault(kind, {"count": 0, "lines": [], "first": what})
        v["count"] += 1
        if len(v["lines"]) < 5:
            v["lines"].append(line)
        if worst is not None:
            v["worst"] = round(max(v.get("worst", worst), worst), 4)

    # -- one straight move of the tool tip, in setup coordinates
    def _window(self, a, b, rad):
        px = self.px
        i0 = max(int(math.floor((min(a[0], b[0]) - rad - self.x0) / px - 0.5)), 0)
        i1 = min(int(math.ceil((max(a[0], b[0]) + rad - self.x0) / px - 0.5)) + 1, len(self.xc))
        j0 = max(int(math.floor((min(a[1], b[1]) - rad - self.y0) / px - 0.5)), 0)
        j1 = min(int(math.ceil((max(a[1], b[1]) + rad - self.y0) / px - 0.5)) + 1, len(self.yc))
        return (slice(j0, j1), slice(i0, i1)) if i1 > i0 and j1 > j0 else None

    def _dist2(self, sl, a, b):
        """Squared distance of each pixel of the window to the segment, and the parameter of its foot."""
        X, Y = self.xc[sl[1]][None, :], self.yc[sl[0]][:, None]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        if L2 < 1e-12:
            return (X - a[0]) ** 2 + (Y - a[1]) ** 2, None, None, L2
        tp = ((X - a[0]) * dx + (Y - a[1]) * dy) / L2
        tc = np.clip(tp, 0.0, 1.0)
        return (X - a[0] - tc * dx) ** 2 + (Y - a[1] - tc * dy) ** 2, tp, tc, L2

    def _tip_surface(self, tool, a, b):
        """(window, inside the tool, the height of its cutting surface there) for one move."""
        R = tool["diameter"] / 2.0
        sl = self._window(a, b, R)
        if sl is None:
            return None, None, None
        d2, tp, tc, L2 = self._dist2(sl, a, b)
        inside = d2 <= (R + 1e-9) ** 2
        if tp is None:
            z = min(a[2], b[2])
        elif a[2] == b[2]:
            z = a[2]
        elif tool["type"] == "flat_end_mill":
            # the lowest the flat end comes over each pixel while it is under the tool
            X, Y = self.xc[sl[1]][None, :], self.yc[sl[0]][:, None]
            perp2 = (X - a[0] - tp * (b[0] - a[0])) ** 2 + (Y - a[1] - tp * (b[1] - a[1])) ** 2
            h = np.sqrt(np.maximum(R * R - perp2, 0.0) / L2)
            ts = np.clip(tp + h, 0.0, 1.0) if b[2] < a[2] else np.clip(tp - h, 0.0, 1.0)
            z = a[2] + (b[2] - a[2]) * ts
        else:
            z = a[2] + (b[2] - a[2]) * tc
        if tool["type"] == "flat_end_mill":
            return sl, inside, z + np.zeros(d2.shape)
        return sl, inside, z + tip_profile(tool, np.sqrt(d2))

    def _clear(self, tool, a, b, line):
        """The shank above the flutes and the holder above the stickout must not meet material."""
        zmin = min(a[2], b[2])
        R = tool["diameter"] / 2.0
        for kind, rad, up in (("shank", max(tool["shank"] / 2.0, R + self.px), tool["flute_length"]),
                              ("holder", self.holder_r, tool["stickout"])):
            if zmin + up >= self.smax - 1e-9:
                continue
            sl = self._window(a, b, rad)
            if sl is None:
                continue
            d2 = self._dist2(sl, a, b)[0]
            over = self.S[sl][d2 <= rad * rad] - (zmin + up)
            if over.size and float(over.max()) > RAPID_TOL:
                self.flag(kind, line, f"the {kind} meets material: the tool is in deeper than its "
                          f"{'flute length' if kind == 'shank' else 'stickout'} ({up} mm)", float(over.max()))

    def feed(self, tool, a, b, line) -> float:
        """Cut from a to b. Returns the volume removed, mm^3."""
        steps = 1
        if tool["type"] != "flat_end_mill" and a[2] != b[2] and (a[0] != b[0] or a[1] != b[1]):
            steps = min(int(math.ceil(abs(b[2] - a[2]) / Z_STEP)), 400)
        gone = 0.0
        for k in range(steps):
            p = [a[i] + (b[i] - a[i]) * k / steps for i in range(3)]
            q = [a[i] + (b[i] - a[i]) * (k + 1) / steps for i in range(3)]
            if steps > 1:
                p[2] = q[2] = 0.5 * (p[2] + q[2])
            sl, inside, cand = self._tip_surface(tool, p, q)
            if sl is None:
                continue
            Sw, Bw = self.S[sl], self.B[sl]
            gone += _lower(Sw, Bw, self.floor, np.where(inside, cand, np.inf))
        self._clear(tool, a, b, line)
        return gone * self.px * self.px

    def rapid_check(self, tool, a, b, line):
        sl, inside, cand = self._tip_surface(tool, a, b)
        if sl is None:
            return
        deep = (self.S[sl] - cand)[inside]
        if deep.size and float(deep.max()) > RAPID_TOL:
            self.flag("rapid_through_stock", line, "a rapid move (G0) passes through material", float(deep.max()))

    # -- the program
    def run(self, text: str):
        pos = [-self.off[0], -self.off[1], self.safe - self.off[2]]     # work coordinates
        mode = None
        feed = None
        rpm, spinning = 0.0, False
        tool_no = pending = None
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        chunk = {"gone": 0.0, "len": 0.0, "line": 0}

        def close_chunk(tool, q):
            if chunk["gone"] > 0 and tool is not None and "depth_of_cut_mm" in q:
                D = tool["diameter"]
                allowed = OVERLOAD * q["depth_of_cut_mm"] * (D * chunk["len"] + math.pi * D * D / 4.0) + 1e-3
                if chunk["gone"] > allowed:
                    self.flag("depth_of_cut", chunk["line"],
                              f"removes more material than a full-width cut at the catalog's depth of cut "
                              f"({q['depth_of_cut_mm']} mm) does (`worst`: how many times as much)",
                              chunk["gone"] / allowed * OVERLOAD)
            chunk.update(gone=0.0, len=0.0, line=0)

        def current():
            if tool_no is None:
                return None, None, {}
            n = self.names[tool_no - 1]
            return n, self.tools[n], self.params[n]

        for line, raw in enumerate(text.splitlines(), 1):
            body = re.sub(r"\(.*?\)", "", raw).split(";")[0].strip()
            if not body or body == "%":
                continue
            words = [(m.group(1).upper(), float(m.group(2))) for m in _WORD.finditer(body)]
            if _WORD.sub("", body).strip():
                self.flag("syntax", line, f"cannot read {raw.strip()[:40]!r}")
                continue
            args, ended = {}, False
            for letter, val in words:
                if letter == "N":
                    continue
                if letter == "G":
                    g = int(round(val))
                    if abs(val - g) > 1e-9 or (g not in (0, 1, 2, 3) and g not in _OK_G):
                        self.flag("unsupported", line, f"G{val:g} is not in the Carvera dialect the brief allows")
                    elif g in (0, 1, 2, 3):
                        mode = g
                elif letter == "M":
                    m = int(round(val))
                    if m == 3:
                        spinning = True
                    elif m == 5:
                        spinning = False
                    elif m == 6:
                        args["M6"] = True
                    elif m in _ENDS:
                        ended = True
                    elif m not in _OK_M:
                        self.flag("unsupported", line, f"M{val:g} is not in the Carvera dialect the brief allows")
                elif letter == "T":
                    pending = int(round(val))
                elif letter == "S":
                    rpm = val
                elif letter == "F":
                    feed = val
                elif letter in "XYZIJ":
                    args[letter] = val
                else:
                    self.flag("unsupported", line, f"word {letter}{val:g} is not in the Carvera dialect the brief allows")
            name, tool, q = current()
            if args.pop("M6", False):
                close_chunk(tool, q)
                if pending is None or not 1 <= pending <= len(self.names):
                    self.flag("tool", line, f"M6 needs T1 to T{len(self.names)}: the setup's `tools`, in order")
                else:
                    tool_no = pending
                    name, tool, q = current()
                    if name not in self.used:
                        self.used.append(name)
                    self.tool_changes += 1
                    self.time_s += self.tool_change_s
                    pos[2] = self.safe - self.off[2]
            if spinning and tool is not None and rpm > min(q.get("rpm", self.max_rpm), self.max_rpm) + 1e-6:
                self.flag("spindle_speed", line, f"S{rpm:g} is over the catalog's {q.get('rpm')} rpm for {name}", rpm)
            if ended:
                break
            if not any(k in args for k in "XYZIJ"):
                continue
            if mode is None:
                self.flag("syntax", line, "a move before any G0 or G1")
                continue
            end = [args.get("X", pos[0]), args.get("Y", pos[1]), args.get("Z", pos[2])]
            pts = [end]
            if mode in (2, 3):
                ci, cj = args.get("I", 0.0), args.get("J", 0.0)
                cx, cy, r = pos[0] + ci, pos[1] + cj, math.hypot(ci, cj)
                if r < 1e-6 or abs(math.hypot(end[0] - cx, end[1] - cy) - r) > 0.01:
                    self.flag("syntax", line, "an arc whose end is not on the circle that I and J give")
                else:
                    a0 = math.atan2(pos[1] - cy, pos[0] - cx)
                    a1 = math.atan2(end[1] - cy, end[0] - cx)
                    sweep = (a0 - a1) % (2 * math.pi) if mode == 2 else (a1 - a0) % (2 * math.pi)
                    if sweep < 1e-9:
                        sweep = 2 * math.pi
                    n = max(2, int(math.ceil(sweep / (2 * math.acos(max(1 - ARC_TOL / r, -1.0))))))
                    sgn = -1.0 if mode == 2 else 1.0
                    pts = [[cx + r * math.cos(a0 + sgn * sweep * k / n), cy + r * math.sin(a0 + sgn * sweep * k / n),
                            pos[2] + (end[2] - pos[2]) * k / n] for k in range(1, n)] + [end]
            elif "I" in args or "J" in args:
                self.flag("syntax", line, "I or J on a straight move")
            for p in pts:
                a = [pos[i] + self.off[i] for i in range(3)]
                b = [p[i] + self.off[i] for i in range(3)]
                pos = list(p)
                self.moves += 1
                if self.moves > MAX_MOVES:
                    self.flag("too_long", line, f"more than {MAX_MOVES} moves: not verified past this line")
                    return
                low = self.floor - (point_height(tool) if tool else 0.0)
                if b[2] < low - 1e-6:
                    self.flag("below_stock", line, "the tool goes below the stock's underside", low - b[2])
                    b[2] = low
                    a[2] = max(a[2], low)
                for i in range(3):
                    lo[i], hi[i] = min(lo[i], b[i]), max(hi[i], b[i])
                dist = math.dist(a, b)
                lh = math.hypot(b[0] - a[0], b[1] - a[1])
                if mode == 0:
                    close_chunk(tool, q)
                    self.time_s += dist / self.rapid * 60.0
                    if tool is not None:
                        self.rapid_check(tool, a, b, line)
                    continue
                if tool is None:
                    self.flag("tool", line, "a cutting move with no tool loaded (M6 T1 first)")
                    continue
                limit = q["feed_mm_min"]
                if feed is None or feed <= 0:
                    self.flag("feed", line, "a cutting move with no feed (F) set")
                    f = limit
                else:
                    f = feed
                    if f > limit + 1e-6:
                        self.flag("feed", line, f"F{f:g} is over the catalog's {limit} mm/min for {name}", f)
                self.time_s += dist / f * 60.0
                gone = self.feed(tool, a, b, line)
                if gone <= 1e-9:
                    continue
                self.removed += gone
                if not spinning or rpm <= 0:
                    self.flag("spindle_stopped", line, "cuts material with the spindle stopped (M3 S... first)")
                down = a[2] - b[2]
                if tool["type"] == "drill":
                    if lh > 0.01:
                        self.flag("drill_sideways", line, f"{name} is a drill: it cuts only straight down")
                    depth = gone / (math.pi * (tool["diameter"] / 2.0) ** 2)
                    if depth > OVERLOAD * q["peck_mm"] + 1e-3:
                        self.flag("peck", line, f"{name} drills more than the catalog's peck ({q['peck_mm']} mm) in one move", depth)
                    continue
                if down > 1e-9 and f * down / dist > q["plunge_mm_min"] + 1e-6:
                    self.flag("plunge", line, f"descends into material faster than the catalog's "
                              f"{q['plunge_mm_min']} mm/min plunge for {name}", f * down / dist)
                if chunk["gone"] == 0.0:
                    chunk["line"] = line
                chunk["gone"] += gone
                chunk["len"] += lh
                if chunk["len"] >= max(CHUNK_MM, tool["diameter"]):
                    close_chunk(tool, q)
        name, tool, q = current()
        close_chunk(tool, q)
        if hi[0] - lo[0] > self.work[0] or hi[1] - lo[1] > self.work[1] or (hi[2] > -math.inf and hi[2] - self.floor > self.work[2]):
            self.flag("work_area", 0, f"the moves span more than the machine's work area {self.work} mm")


def gouges(H, S, floor: float, px: float) -> dict:
    """Where the as-machined surface S is below the part H by more than GOUGE_MM.

    H is taken at its lowest over each pixel's eight neighbours, so a cut
    that strays less than a pixel across an edge is not counted."""
    P = np.pad(H, 1, constant_values=floor)
    ny, nx = H.shape
    Hmin = np.minimum.reduce([P[1 + dy: 1 + dy + ny, 1 + dx: 1 + dx + nx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
    deep = Hmin - np.where(np.isfinite(S), S, floor)
    bad = deep > GOUGE_MM
    return {"area_mm2": round(float(bad.sum()) * px * px, 2), "max_mm": round(float(deep[bad].max()), 3) if bad.any() else 0.0}
