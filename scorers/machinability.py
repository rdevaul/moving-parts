#!/usr/bin/env python3
"""T5 analyser: can a machined part be cut on the reference 3-axis mill?

For every out/machined/<part>.stl with its plan out/machining/<part>.json
(schema cadbakeoff-machining/1, tasks/README.md), against the machine, tool
kit, stock and cutting parameters in cots/catalog.json:

  plan           the plan is well formed: a catalog stock item, 1-3 setups
                 with the tool along a part axis, at most six catalog tools
  stock_fit      the part lies inside its stock piece; each face is either
                 on the stock's own skin or has the facing allowance
  toolpaths      each setup is cut out of the stock as a height field
                 (scorers/toolpaths.py): by the agent's G-code if the setup
                 names a file, otherwise by the scorer's standard toolpaths
  gcode          an agent's G-code keeps to the dialect, the catalog's feeds,
                 speeds and depth of cut, and does not gouge the part, rapid
                 through stock or bury the shank or holder
  reachability   the share of the part's surface the setups produce
  machine_time   the time those toolpaths take at the catalog's feeds

How a setup is cut. The part is a height field H seen along the tool axis.
A tool whose tip is at height t over a point clears the part if every part
of the tool is above H; the lowest such t over all points is the dilation of
H by the tool's shape (its cutting tip, then its shank above the flute
length, then the holder above the stickout). The standard toolpaths keep
each tool at or above that surface: flat end mills rough in levels, drills
plunge their holes, and each surface is finished by the fastest tool that
reaches it. What is left is the as-machined surface S. It never goes below
H, and wherever it stays above H the tools left material: a sharp internal
corner, a slot narrower than the tool or deeper than its flutes, a floor
under an overhang, a profile deeper beside uncut stock than the flutes are
long. Agent G-code is run move by move on the same height field instead.

A point of the part's surface is produced by a setup if it faces the tool or
stands vertical, is not hidden, and S beside it comes down to it within the
tolerance. A point on the stock's own skin needs no machining. A later setup
starts from the stock as the earlier ones left it.

What this version does not do (see tasks/README.md, T5): check work holding
(vise grip, tabs), or know which faces mate with other parts. A setup from
the side sees an earlier setup's cuts through 0.25 mm voxels, which can cost
it a few thin passes it would not really make.

Needs numpy. Usage:
  python3 scorers/machinability.py OUT_DIR [--catalog cots/catalog.json]
      [--px 0.1] [--json]
Exit 0 if every machined part passes and the totals are within budget.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.append(os.path.join(ROOT, "toolsets", "render"))
import cadbakeoff_render as _render  # noqa: E402  (load_stl, rasterize)
import toolpaths as _tp  # noqa: E402

SCHEMA = "cadbakeoff-machining/1"
TOL_MM = 0.05            # a surface point is produced if the cut comes within this
MIN_REACHABLE = 0.995    # share of surface area that must be produced
SAMPLE_MM = 0.4          # spacing of surface samples
SKIN_TOL = 0.02          # a point this close to the stock's skin is on it
MAX_LEFT_MM = 0.3        # the rest may carry at most this much material
LEFT_SEARCH_MM = 3.0      # more than this left counts as not reached at all
NOISE_AREA_MM2 = 0.5     # area over MAX_LEFT_MM that is put down to sampling
MAX_SETUPS = 3
MAX_GCODE_BYTES = 64_000_000   # of a G-code file; the interpreter stops at toolpaths.MAX_MOVES moves anyway
MAX_TOOLS = 6

# Part frame -> setup frame, as rows (x', y', z'), with z' the tool axis
# (the tool points along -z'). Right-handed for every axis.
_FRAMES = {
    (0, 0, 1):  ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    (0, 0, -1): ((1, 0, 0), (0, -1, 0), (0, 0, -1)),
    (1, 0, 0):  ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
    (-1, 0, 0): ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    (0, 1, 0):  ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
    (0, -1, 0): ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
}


def load_catalog(path: str | None = None) -> dict:
    with open(path or os.path.join(ROOT, "cots", "catalog.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _axis(v) -> tuple | None:
    """A unit vector along a part axis as an int tuple, or None."""
    try:
        a = tuple(int(round(float(c))) for c in v)
    except (TypeError, ValueError):
        return None
    if len(a) != 3 or any(abs(float(c) - r) > 1e-9 for c, r in zip(v, a)) or sorted(map(abs, a)) != [0, 0, 1]:
        return None
    return a


# ---------------------------------------------------------------- plan

def check_plan(plan: dict, cat: dict) -> list:
    """Errors in a machining plan (empty if it is well formed)."""
    errs = []
    if not isinstance(plan, dict):
        return ["the plan must be a JSON object"]
    if plan.get("schema") != SCHEMA:
        errs.append(f"schema must be {SCHEMA!r} (got {plan.get('schema')!r})")
    stock = plan.get("stock")
    items = cat["stock"]["items"]
    if not isinstance(stock, dict) or stock.get("item") not in items:
        errs.append(f"stock.item must be one of {sorted(items)}")
    else:
        item = items[stock["item"]]
        length = stock.get("length")
        if not isinstance(length, (int, float)) or not 0 < length <= item["max_length"]:
            errs.append(f"stock.length must be in (0, {item['max_length']}] mm")
        origin = stock.get("origin")
        if not (isinstance(origin, list) and len(origin) == 3
                and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in origin)):
            errs.append("stock.origin must be [x, y, z]")
        x = _axis(stock.get("x", ()))
        if x is None:
            errs.append("stock.x must be a unit vector along a part axis")
        if item["shape"] == "flat":
            z = _axis(stock.get("z", ()))
            if z is None:
                errs.append("stock.z must be a unit vector along a part axis")
            elif x is not None and sum(a * b for a, b in zip(x, z)) != 0:
                errs.append("stock.x and stock.z must be perpendicular")
    setups = plan.get("setups")
    if not isinstance(setups, list) or not 1 <= len(setups) <= MAX_SETUPS:
        errs.append(f"setups must be a list of 1 to {MAX_SETUPS}")
        setups = []
    tools = cat["cutting_tools"]["items"]
    for k, s in enumerate(setups):
        where = f"setups[{k}]"
        if not isinstance(s, dict):
            errs.append(f"{where} must be an object")
            continue
        if _axis(s.get("tool_axis", ())) is None:
            errs.append(f"{where}.tool_axis must be a unit vector along a part axis (3 axes, no rotary)")
        if s.get("hold") not in ("vise", "tabs"):
            errs.append(f"{where}.hold must be 'vise' or 'tabs'")
        tl = s.get("tools")
        if not isinstance(tl, list) or not 1 <= len(tl) <= MAX_TOOLS:
            errs.append(f"{where}.tools must list 1 to {MAX_TOOLS} tools (the tool changer's slots)")
        else:
            for t in tl:
                if not isinstance(t, str) or t not in tools:
                    errs.append(f"{where}: unknown tool {t!r}")
            if len(set(map(str, tl))) != len(tl):
                errs.append(f"{where}.tools lists a tool twice")
        g = s.get("gcode")
        if g is not None and not (isinstance(g, str) and g and os.path.basename(g) == g and g not in (".", "..")):
            errs.append(f"{where}.gcode must be the name of a file in out/machining/")
    allowed = [a.lower() for a in cat["cutting_tools"].get("hand_operations", [])]
    hand = plan.get("hand") or []
    if not isinstance(hand, list):
        errs.append("hand must be a list")
        hand = []
    for h in hand:
        # the first word of the operation, as the catalog spells it ("deburr" matches "deburring")
        word = h.lower().split()[0] if isinstance(h, str) and h.split() else ""
        if len(word) < 3 or not any(a.startswith(word[:5]) for a in allowed):
            errs.append(f"hand operation {h!r} is not among cutting_tools.hand_operations")
    return errs


# ---------------------------------------------------------------- stock

class Stock:
    """A stock piece in the part frame: an axis-aligned bar or a rod along an axis."""

    def __init__(self, spec: dict, cat: dict):
        self.item = cat["stock"]["items"][spec["item"]]
        self.name = spec["item"]
        self.length = float(spec["length"])
        self.origin = np.array(spec["origin"], dtype=float)
        self.x = np.array(_axis(spec["x"]), dtype=float)
        self.round = self.item["shape"] == "round"
        if self.round:
            self.radius = self.item["diameter"] / 2.0
            self.volume = math.pi * self.radius ** 2 * self.length
        else:
            self.z = np.array(_axis(spec["z"]), dtype=float)
            self.y = np.cross(self.z, self.x)
            self.volume = self.length * self.item["width"] * self.item["thickness"]

    def local(self, pts):
        """Coordinates along the stock: (along length, across, through)."""
        d = pts - self.origin
        if self.round:
            a = d @ self.x
            radial = d - np.outer(a, self.x)
            return a, np.linalg.norm(radial, axis=1), None
        return d @ self.x, d @ self.y, d @ self.z

    def margins(self, pts) -> dict:
        """Smallest distance from the points to each stock face (negative: outside)."""
        a, b, c = self.local(pts)
        m = {"end_0": float(a.min()), "end_1": float(self.length - a.max())}
        if self.round:
            m["skin"] = float(self.radius - b.max())
        else:
            m["width_0"] = float(b.min())
            m["width_1"] = float(self.item["width"] - b.max())
            m["face_0"] = float(c.min())
            m["face_1"] = float(self.item["thickness"] - c.max())
        return m

    def on_skin(self, pts):
        """True where a point lies on a surface the stock is supplied with (not a sawn end)."""
        a, b, c = self.local(pts)
        if self.round:
            return np.abs(b - self.radius) <= SKIN_TOL
        w, t = self.item["width"], self.item["thickness"]
        return ((np.abs(b) <= SKIN_TOL) | (np.abs(b - w) <= SKIN_TOL)
                | (np.abs(c) <= SKIN_TOL) | (np.abs(c - t) <= SKIN_TOL))

    def bbox(self):
        """The stock's axis-aligned bounding box in the part frame."""
        o = self.origin
        if self.round:
            r = self.radius * (1 - np.abs(self.x))
            p0, p1 = o - r, o + self.length * self.x + r
        else:
            corners = [o + i * self.length * self.x + j * self.item["width"] * self.y
                       + k * self.item["thickness"] * self.z for i in (0, 1) for j in (0, 1) for k in (0, 1)]
            corners = np.array(corners)
            return corners.min(0), corners.max(0)
        return np.minimum(p0, p1), np.maximum(p0, p1)

    def inside(self, pts):
        a, b, c = self.local(pts)
        ok = (a >= 0) & (a <= self.length)
        if self.round:
            return ok & (b <= self.radius)
        return ok & (b >= 0) & (b <= self.item["width"]) & (c >= 0) & (c <= self.item["thickness"])


def check_stock_fit(tris, stock: Stock, cat: dict) -> dict:
    allow = cat["stock"]["rules"]["facing_allowance_mm"]
    m = stock.margins(tris.reshape(-1, 3))
    problems = []
    for face, d in m.items():
        if d < -1e-6:
            problems.append(f"{face}: the part is {-d:.3f} mm outside the stock")
        elif face.startswith("end") and d < allow - 1e-9:
            problems.append(f"{face}: {max(d, 0.0):.3f} mm to a sawn end; needs {allow} mm to face it")
        elif not face.startswith("end") and SKIN_TOL < d < allow - 1e-9:
            problems.append(f"{face}: {d:.3f} mm of stock left: too thin to cut; "
                            f"put the face on the stock's skin or leave {allow} mm")
    density = cat["materials"]["brass_c360_h02"]["density"]
    return {"status": "pass" if not problems else "fail", "margins_mm": {k: round(v, 4) for k, v in m.items()},
            "stock_mass_g": round(stock.volume * density / 1000.0, 2), "problems": problems}


# ---------------------------------------------------------------- geometry

def sample_surface(tris, h: float = SAMPLE_MM):
    """Points, unit normals and area weights covering a triangle soup about every h mm."""
    e = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(axis=1)
    n = np.clip(np.ceil(e / h).astype(int), 1, 200)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = 0.5 * np.linalg.norm(nrm, axis=1)
    ok = area > 1e-12
    nrm[ok] /= (2 * area[ok])[:, None]
    P, N, Wt = [], [], []
    for k in np.unique(n[ok]):
        sel = np.nonzero(ok & (n == k))[0]
        # centroids of the k*k sub-triangles, in barycentric coordinates
        i, j = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
        up = (i + j) < k
        dn = (i + j) < k - 1
        b = np.concatenate([np.stack([(i[up] + 1 / 3), (j[up] + 1 / 3)], 1),
                            np.stack([(i[dn] + 2 / 3), (j[dn] + 2 / 3)], 1)]) / k
        u, v = b[:, 0], b[:, 1]
        t = tris[sel]
        pts = (t[:, None, 0] * (1 - u - v)[None, :, None] + t[:, None, 1] * u[None, :, None]
               + t[:, None, 2] * v[None, :, None])
        P.append(pts.reshape(-1, 3))
        N.append(np.repeat(nrm[sel], len(b), axis=0))
        Wt.append(np.repeat(area[sel] / len(b), len(b)))
    return np.concatenate(P), np.concatenate(N), np.concatenate(Wt)


def height_field(tris_s, x0, y0, nx, ny, px, floor):
    scr = np.stack([(tris_s[:, :, 0] - x0) / px, (tris_s[:, :, 1] - y0) / px], axis=-1)
    zbuf, _ = _render.rasterize(scr, -tris_s[:, :, 2], nx, ny)
    return np.where(np.isfinite(zbuf), -zbuf, floor)


def _min4(A, x, y, x0, y0, px):
    """The lowest of the four pixels around each point (pixel centres at i + 0.5)."""
    u = np.clip((x - x0) / px - 0.5, 0, A.shape[1] - 1.001)
    v = np.clip((y - y0) / px - 0.5, 0, A.shape[0] - 1.001)
    i, j = np.floor(u).astype(int), np.floor(v).astype(int)
    return np.minimum(np.minimum(A[j, i], A[j, i + 1]), np.minimum(A[j + 1, i], A[j + 1, i + 1]))


# ---------------------------------------------------------------- stock in a setup

def stock_fields(stock: Stock, M, xc, yc):
    """(top, underside, floor) of the stock over a setup's pixels; both are `floor` where there is no stock."""
    smin, smax = stock.bbox()
    corners = np.array([[a, b, c] for a in (smin[0], smax[0]) for b in (smin[1], smax[1])
                        for c in (smin[2], smax[2])]) @ M.T
    lo, hi = corners.min(0), corners.max(0)
    floor = float(lo[2])
    X, Y = xc[None, :], yc[:, None]
    shape = (len(yc), len(xc))
    box = (X >= lo[0] - 1e-9) & (X <= hi[0] + 1e-9) & (Y >= lo[1] - 1e-9) & (Y <= hi[1] + 1e-9)
    if not stock.round:
        return np.where(box, hi[2], floor), np.full(shape, floor), floor
    o, ax, r = M @ stock.origin, M @ stock.x, stock.radius
    if abs(ax[2]) > 0.5:                                      # the rod stands on end
        inside = (X - o[0]) ** 2 + (Y - o[1]) ** 2 <= r * r
        return np.where(inside, hi[2], floor), np.full(shape, floor), floor
    d = (Y - o[1]) if abs(ax[0]) > 0.5 else (X - o[0])        # the rod lies along x' or y'
    h = np.sqrt(np.maximum(r * r - d * d, 0.0))
    inside = box & (np.abs(d) <= r)
    return np.where(inside, o[2] + h, floor), np.where(inside, o[2] - h, floor), floor


def _from_other_side(d: dict, M, xc, yc):
    """A finished setup's height field read at this setup's pixels (same plane, any turn); NaN off its grid."""
    Q = d["M"][:2] @ M[:2].T
    xj = Q[0, 0] * xc[None, :] + Q[0, 1] * yc[:, None]
    yj = Q[1, 0] * xc[None, :] + Q[1, 1] * yc[:, None]
    i = np.rint((xj - d["x0"]) / d["px"] - 0.5).astype(int)
    j = np.rint((yj - d["y0"]) / d["px"] - 0.5).astype(int)
    ny, nx = d["S"].shape
    ok = (i >= 0) & (i < nx) & (j >= 0) & (j < ny)
    return np.where(ok, d["S"][np.clip(j, 0, ny - 1), np.clip(i, 0, nx - 1)], np.nan)


def _voxel_top(cur, orig, lo, vox: float, M, xc, yc, floor: float):
    """The top of the material in each pixel's column where an earlier setup from the side changed it; +inf elsewhere.

    From voxels, so it is up to half a voxel high: never low, which would
    count material as cut that no tool reached."""
    ax = [int(np.argmax(np.abs(M[i]))) for i in range(3)]
    sg = [M[i, ax[i]] for i in range(3)]

    def turn(a):
        a = a.transpose(ax)
        for i in range(3):
            if sg[i] < 0:
                a = np.flip(a, axis=i)
        return a

    def top(a):
        return a.any(axis=2), a.shape[2] - 1 - np.argmax(a[:, :, ::-1], axis=2)

    c, o = turn(cur), turn(orig)
    n = c.shape
    lo2 = [lo[ax[i]] if sg[i] > 0 else -(lo[ax[i]] + n[i] * vox) for i in range(3)]
    (ac, ic), (ao, io) = top(c), top(o)
    h = np.where((ac != ao) | (ac & (ic != io)), np.where(ac, lo2[2] + (ic + 1) * vox, floor), np.inf)
    vi = np.floor((xc - lo2[0]) / vox).astype(int)
    vj = np.floor((yc - lo2[1]) / vox).astype(int)
    ok = ((vi >= 0) & (vi < n[0]))[None, :] & ((vj >= 0) & (vj < n[1]))[:, None]
    return np.where(ok, h[np.clip(vi, 0, n[0] - 1)[None, :], np.clip(vj, 0, n[1] - 1)[:, None]], np.inf)


# ---------------------------------------------------------------- part

def check_part(stl_path: str, plan: dict, cat: dict, px: float = 0.1, gcode_dir: str | None = None) -> dict:
    name = os.path.splitext(os.path.basename(stl_path))[0]
    out = {"part": name, "plan_errors": check_plan(plan, cat)}
    if out["plan_errors"]:
        out["status"] = "fail"
        return out
    tris = _render.load_stl(stl_path)
    stock = Stock(plan["stock"], cat)
    out["stock"] = {"item": stock.name, "length_mm": stock.length}
    out["stock_fit"] = check_stock_fit(tris, stock, cat)

    P, N, Wt = sample_surface(tris)
    produced = stock.on_skin(P)
    left = np.full(len(P), np.inf)       # material left on each point no setup produces
    out["skin_share"] = round(float(Wt[produced].sum() / Wt.sum()), 4)
    mp = cat["machining_parameters"]
    params = mp["brass_c360"]
    tools = cat["cutting_tools"]["items"]
    machine = cat["machines"]["carvera"]
    holder_d = machine["holder_clearance"]["diameter_mm"]
    biggest = max(t["diameter"] for t in tools.values())
    smin, smax = stock.bbox()

    # the stock as voxels over the part and the kerf around it: what each
    # setup removes, and what a later setup from the side finds already gone
    lo = np.maximum(tris.reshape(-1, 3).min(0) - biggest, smin)
    hi = np.minimum(tris.reshape(-1, 3).max(0) + biggest, smax)
    vox = 0.25 if float(np.prod(np.maximum(hi - lo, 0.25))) / 0.25 ** 3 <= 4e6 else 0.5
    dims = np.maximum(np.ceil((hi - lo) / vox).astype(int), 1)
    gi = np.stack(np.meshgrid(*[np.arange(d) for d in dims], indexing="ij"), -1).reshape(-1, 3)
    centres = lo + (gi + 0.5) * vox
    material0 = stock.inside(centres)
    material = material0.copy()

    setups, done, cut_s, change_s = [], [], 0.0, 0.0
    for s in plan["setups"]:
        axis = _axis(s["tool_axis"])
        M = np.array(_FRAMES[axis], dtype=float)
        ts = tris @ M.T
        Ps, Ns = P @ M.T, N @ M.T
        # pixels on one lattice for every setup, so that a setup from the other side lines up
        margin = biggest + 1.0
        i0, i1 = math.floor((ts[:, :, 0].min() - margin) / px), math.ceil((ts[:, :, 0].max() + margin) / px)
        j0, j1 = math.floor((ts[:, :, 1].min() - margin) / px), math.ceil((ts[:, :, 1].max() + margin) / px)
        x0, y0, nx, ny = i0 * px, j0 * px, i1 - i0, j1 - j0
        xc, yc = x0 + (np.arange(nx) + 0.5) * px, y0 + (np.arange(ny) + 0.5) * px
        S, B, floor = stock_fields(stock, M, xc, yc)
        H = height_field(ts, x0, y0, nx, ny, px, floor)
        part = H > floor + 1e-6

        # the stock as earlier setups left it
        side = None
        for d in done:
            if d["axis"] == axis:
                S = np.minimum(S, d["S"])
            elif d["axis"] == tuple(-a for a in axis):
                other = _from_other_side(d, M, xc, yc)
                through = other <= d["floor"] + 1e-9
                S[through] = floor
                B = np.where(np.isfinite(other) & ~through, np.maximum(B, -other), B)
            else:
                side = d["gone"] if side is None else side | d["gone"]
        if side is not None:
            S = np.minimum(S, _voxel_top((material0 & ~side).reshape(dims), material0.reshape(dims),
                                         lo, vox, M, xc, yc, floor))
        S[S <= B + 1e-9] = floor
        S = np.maximum(S, H)
        B = np.minimum(B, S)

        surf = {t: _tp.tool_surfaces(H, tools[t], px, floor, holder_d) for t in s["tools"]}
        gres = None
        text = None
        if s.get("gcode"):
            gres = {"file": s["gcode"]}
            try:
                with open(os.path.join(gcode_dir or os.path.dirname(stl_path), s["gcode"]), encoding="utf-8", errors="replace") as fh:
                    text = fh.read(MAX_GCODE_BYTES)
            except OSError as exc:
                gres.update(status="fail", violations={"missing": {"count": 1, "lines": [], "first": f"cannot read it: {exc.strerror}"}})
        if text is not None:
            run = _tp.GcodeRun(S, B, floor, x0, y0, px, M @ stock.origin, s["tools"], tools, params, machine,
                               mp["rapid_mm_min"], mp["tool_change_s"])
            run.run(text)
            g = _tp.gouges(H, S, floor, px)
            if g["area_mm2"] > 0:
                run.flag("gouge", 0, f"cuts into the part by more than {_tp.GOUGE_MM} mm "
                         f"({g['area_mm2']} mm^2, up to {g['max_mm']} mm)", g["max_mm"])
            gres.update(status="pass" if not run.viol else "fail", violations=run.viol, moves=run.moves,
                        tools_used=run.used, removed_mm3=round(run.removed, 1), program_min=round(run.time_s / 60.0, 1))
            res = {"ops": [], "notes": [], "roughing_min": None, "finishing_min": None}
            cut_s += run.time_s
            change_s += mp["setup_change_s"]
        else:
            res = _tp.standard_toolpaths(H, part, S, B, floor, s["tools"], tools, params, surf, px, holder_d / 2.0)
            cut_s += res["cut_s"]
            change_s += mp["setup_change_s"] + mp["tool_change_s"] * len(s["tools"])

        # surface points this setup produces: the as-machined surface comes down to them
        nh = np.hypot(Ns[:, 0], Ns[:, 1])
        step = np.where(nh > 0.05, 1.5 * px / np.maximum(nh, 1e-12), 0.0)
        qx, qy = Ps[:, 0] + step * Ns[:, 0], Ps[:, 1] + step * Ns[:, 1]
        seen = _min4(H, qx, qy, x0, y0, px) <= Ps[:, 2] + TOL_MM
        cut = _min4(S, qx, qy, x0, y0, px) <= Ps[:, 2] + TOL_MM
        here = (Ns[:, 2] >= -0.05) & seen & cut
        produced_before = produced.copy()
        produced |= here
        # material left on the points this setup can see but does not produce:
        # how far the point is from where the cut does come down to its height
        todo = np.nonzero((Ns[:, 2] >= -0.05) & seen & ~here)[0]
        n = int(math.ceil(LEFT_SEARCH_MM / px))
        oy, ox = np.mgrid[-n:n + 1, -n:n + 1]
        dist = np.hypot(ox, oy).ravel() * px
        Cp = np.pad(S, n, constant_values=np.inf)
        for chunk in np.array_split(todo, max(1, len(todo) // 500)):
            if not len(chunk):
                continue
            ix = np.clip(((Ps[chunk, 0] - x0) / px).astype(int), 0, nx - 1)
            iy = np.clip(((Ps[chunk, 1] - y0) / px).astype(int), 0, ny - 1)
            win = Cp[(iy[:, None] + n + oy.ravel()[None, :]), (ix[:, None] + n + ox.ravel()[None, :])]
            d = np.where(win <= Ps[chunk, 2][:, None] + TOL_MM, dist[None, :], np.inf).min(axis=1)
            left[chunk] = np.minimum(left[chunk], np.where(d <= LEFT_SEARCH_MM, d, np.inf))

        # material this setup removes
        cs = centres @ M.T
        ix = np.clip(((cs[:, 0] - x0) / px).astype(int), 0, nx - 1)
        iy = np.clip(((cs[:, 1] - y0) / px).astype(int), 0, ny - 1)
        gone = material & (cs[:, 2] > S[iy, ix])
        material &= ~gone
        done.append({"axis": axis, "M": M, "x0": x0, "y0": y0, "px": px, "S": S, "floor": floor, "gone": gone})
        setups.append({"name": s.get("name"), "tool_axis": list(axis), "tools": s["tools"],
                       "has_gcode": bool(s.get("gcode")), "gcode": gres,
                       "newly_produced_share": round(float(Wt[produced & ~produced_before].sum() / Wt.sum()), 4),
                       "removed_cm3": round(float(gone.sum()) * vox ** 3 / 1000.0, 3),
                       "roughing_min": res["roughing_min"], "finishing_min": res["finishing_min"],
                       "operations": res["ops"], "notes": res["notes"]})

    share = float(Wt[produced].sum() / Wt.sum())
    miss = ~produced
    left[produced] = 0.0
    thick = miss & (left > MAX_LEFT_MM)
    thick_area = float(Wt[thick].sum())
    finite = left[miss & np.isfinite(left)]
    reach = {"status": "pass" if share >= MIN_REACHABLE and thick_area <= NOISE_AREA_MM2 else "fail",
             "reachable_share": round(share, 5), "required": MIN_REACHABLE,
             "unreachable_area_mm2": round(float(Wt[miss].sum()), 2),
             "surface_area_mm2": round(float(Wt.sum()), 2),
             "max_left_mm": round(float(finite.max()), 3) if len(finite) else 0.0, "max_left_allowed_mm": MAX_LEFT_MM,
             "area_over_max_left_mm2": round(thick_area, 2),
             "area_no_setup_reaches_mm2": round(float(Wt[miss & np.isinf(left)].sum()), 2)}
    if miss.any():
        m = P[thick] if thick.any() else P[miss]
        reach["unreachable_bbox"] = [[round(float(v), 2) for v in m.min(0)], [round(float(v), 2) for v in m.max(0)]]
    out["reachability"] = reach
    out["setups"] = setups
    with_gcode = [s["name"] for s in setups if s["gcode"]]
    bad_gcode = [s["name"] for s in setups if s["gcode"] and s["gcode"]["status"] != "pass"]
    out["gcode"] = {"status": "fail" if bad_gcode else "pass", "setups_with_gcode": with_gcode, "failed": bad_gcode}
    out["machine_time_h"] = round((cut_s + change_s) / 3600.0, 3)
    out["time_basis"] = ("toolpaths at the catalog's cutting parameters: the agent's G-code for setups "
                         f"{with_gcode}, the scorer's standard toolpaths for the rest" if with_gcode else
                         "the scorer's standard toolpaths at the catalog's cutting parameters")
    out["status"] = "pass" if (out["stock_fit"]["status"] == "pass" and reach["status"] == "pass"
                               and not bad_gcode) else "fail"
    return out

def check_out_dir(out_dir: str, cat: dict, px: float = 0.1) -> dict:
    parts, problems = [], []
    stls = sorted(glob.glob(os.path.join(out_dir, "machined", "*.stl")))
    stls = [p for p in stls if not p.endswith(".tabs.stl")]
    for stl in stls:
        name = os.path.splitext(os.path.basename(stl))[0]
        plan_path = os.path.join(out_dir, "machining", name + ".json")
        try:
            with open(plan_path, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, ValueError) as exc:
            parts.append({"part": name, "status": "fail", "plan_errors": [f"cannot read {plan_path}: {exc}"]})
            continue
        if isinstance(plan, dict) and plan.get("part") not in (None, name):
            parts.append({"part": name, "status": "fail", "plan_errors": [f"the plan's `part` is {plan.get('part')!r}, not {name!r}"]})
            continue
        parts.append(check_part(stl, plan, cat, px, os.path.join(out_dir, "machining")))
    time_h = sum(p.get("machine_time_h", 0.0) for p in parts)
    mass_g = sum(p.get("stock_fit", {}).get("stock_mass_g", 0.0) for p in parts)
    budget_h = cat["machining_parameters"]["machine_time_budget_h"]
    limit_g = cat["stock"]["total_brass_stock_limit_g"]
    if time_h > budget_h:
        problems.append(f"machine time {time_h:.2f} h is over the {budget_h} h budget")
    if mass_g > limit_g:
        problems.append(f"brass stock {mass_g:.0f} g is over the {limit_g} g limit")
    ok = all(p["status"] == "pass" for p in parts) and not problems
    return {"machined_parts": len(parts), "machine_time_h": round(time_h, 3), "machine_time_budget_h": budget_h,
            "brass_stock_g": round(mass_g, 1), "brass_stock_limit_g": limit_g, "problems": problems,
            "parts": parts, "status": "pass" if ok else "fail"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir", help="a cell's out/ directory (machined/ and machining/ inside it)")
    ap.add_argument("--catalog", help="cots/catalog.json (default: this repo's)")
    ap.add_argument("--px", type=float, default=0.1, help="height-field pixel in mm (default 0.1)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    r = check_out_dir(args.out_dir, load_catalog(args.catalog), args.px)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        for p in r["parts"]:
            print(f"{p['part']}: {p['status'].upper()}")
            for e in p.get("plan_errors", []):
                print(f"  plan: {e}")
            if "stock_fit" in p:
                sf = p["stock_fit"]
                print(f"  stock {p['stock']['item']} x {p['stock']['length_mm']:g} mm ({sf['stock_mass_g']} g): {sf['status']}")
                for e in sf["problems"]:
                    print(f"    {e}")
                rc = p["reachability"]
                print(f"  reachable {100 * rc['reachable_share']:.2f}% of {rc['surface_area_mm2']} mm^2 "
                      f"(need {100 * rc['required']:.1f}%): {rc['status']}"
                      + (f"; up to {rc['max_left_mm']} mm left (limit {rc['max_left_allowed_mm']}), "
                         f"{rc['area_no_setup_reaches_mm2']} mm^2 no setup sees, within {rc['unreachable_bbox']}"
                         if "unreachable_bbox" in rc else ""))
                for s in p["setups"]:
                    g = s["gcode"]
                    how = (f"G-code {g['file']}: {g['status']}" + (f", {g['program_min']} min" if "program_min" in g else "")
                           if g else f"standard toolpaths: rough {s['roughing_min']} min, finish {s['finishing_min']} min")
                    print(f"    setup {s['name']}: +{100 * s['newly_produced_share']:.1f}% of the surface, "
                          f"{s['removed_cm3']} cm^3, {how}" + ("".join(f"; {n}" for n in s["notes"])))
                    for kind, v in (g or {}).get("violations", {}).items():
                        print(f"      {kind} x{v['count']}" + (f" (lines {v['lines']})" if v["lines"] else "") + f": {v['first']}")
                print(f"  machine time {p['machine_time_h']} h")
        print(f"total: {r['machine_time_h']} h of {r['machine_time_budget_h']} h, "
              f"{r['brass_stock_g']} g of {r['brass_stock_limit_g']} g brass")
        for e in r["problems"]:
            print(f"  {e}")
        print(f"=> {r['status'].upper()}")
    return 0 if r["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
