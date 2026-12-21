#!/usr/bin/env python3
"""Score one cell's workspace against a tier's checks file.

  python3 scorers/score_cell.py WORKSPACE tasks/checks/T0.json [--evidence DIR] [--json]

Steps (the workspace itself is never modified):
  1. Copy the workspace to a scratch directory, leaving out out/ and every
     directory whose name contains "cache" (a build cache would let a rebuild
     skip the work it is meant to check). Hash the shipped out/.
  2. Stage 0 gate 1 (compiles): run `bash build.sh` in that copy; it must
     exit 0 within the checks file's build_timeout_s.
  3. Stage 0 gate 2 (determinism): rebuild in a second, fresh copy, so nothing
     the first build wrote outside out/ is reused.
     Both rebuilds must be byte-identical, and must equal what was shipped
     (with --source-only, for a run record kept without out/, only each other).
     Files that differ are listed; geometric equivalence (same volume and
     bbox) is reported separately, so a byte-only difference is visible.
  4. Required deliverables present in the rebuilt out/.
  5. Every check in the checks file, run on the rebuilt out/.

The verdict separates gates (Stage 0, binary) from measurement checks
(Stage 1) and lists what is not scored yet (todo / referee). Exit code 0
if every gate and every non-diagnostic check passes.

Network is not cut off by this script; the runner provides isolation.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _meshio  # noqa: E402
import bed_fit  # noqa: E402
import dsl_unused_bindings  # noqa: E402
import kinematics_check  # noqa: E402
import mesh_bore_probe  # noqa: E402
import mesh_face_probe  # noqa: E402
import mesh_islands  # noqa: E402


def tree_hashes(root: str) -> dict:
    out = {}
    if not os.path.isdir(root):
        return out
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            p = os.path.join(dirpath, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def clean_copy(src: str, dst: str) -> list[str]:
    """Copy a workspace without out/ and without any directory named like a cache; return what was left out."""
    left_out = []

    def ignore(d, names):
        drop = [n for n in names if os.path.isdir(os.path.join(d, n))
                and ("cache" in n.lower() or (n == "out" and os.path.samefile(d, src)))]
        left_out.extend(os.path.relpath(os.path.join(d, n), src) for n in drop if n != "out")
        return drop
    shutil.copytree(src, dst, symlinks=True, ignore=ignore)
    return sorted(left_out)


def build(work: str, timeout_s: int) -> dict:
    shutil.rmtree(os.path.join(work, "out"), ignore_errors=True)
    t0 = time.time()
    try:
        p = subprocess.run(["bash", "build.sh"], cwd=work, capture_output=True, text=True,
                           timeout=timeout_s, stdin=subprocess.DEVNULL)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        rc, out, err = None, exc.stdout or "", f"timed out after {timeout_s} s"
    return {"exit_code": rc, "seconds": round(time.time() - t0, 2),
            "stdout_tail": (out or "")[-2000:], "stderr_tail": (err or "")[-2000:],
            "hashes": tree_hashes(os.path.join(work, "out"))}


def stl_geometry(path: str) -> dict | None:
    try:
        m = _meshio.load_stl(path)
    except (OSError, ValueError):
        return None
    lo, hi = _meshio.bounds(m)
    vol = sum(_meshio.signed_volume(m, g) for g in _meshio.components(m))
    return {"volume": round(vol, 3), "bbox": [round(v, 4) for v in lo + hi]}


DEFAULT_BED_MM = (256, 256, 260)

BOM_HEADER = ["item", "qty", "description", "manufacturer", "part_number", "standard"]


def check_bom(path: str) -> dict:
    """The brief's BOM contract: exact header; every row has a unique item, a
    positive integer qty, and is identified by manufacturer + part_number or
    by standard."""
    errors = []
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows or [h.strip() for h in rows[0]] != BOM_HEADER:
        return {"pass": False, "rows": 0, "errors": [f"header must be {','.join(BOM_HEADER)}"]}
    seen = set()
    body = [r for r in rows[1:] if any(c.strip() for c in r)]
    for n, r in enumerate(body, start=2):
        if len(r) != len(BOM_HEADER):
            errors.append(f"row {n}: {len(r)} fields, expected {len(BOM_HEADER)}")
            continue
        item, qty, _, mfr, pn, std = (c.strip() for c in r)
        if not item:
            errors.append(f"row {n}: empty item")
        elif item in seen:
            errors.append(f"row {n}: item {item!r} listed twice")
        seen.add(item)
        if not qty.isdigit() or int(qty) < 1:
            errors.append(f"row {n} ({item}): qty {qty!r} is not a positive integer")
        if not ((mfr and pn) or std):
            errors.append(f"row {n} ({item}): needs manufacturer + part_number, or standard")
    if not body:
        errors.append("no rows")
    return {"pass": not errors, "rows": len(body), "errors": errors[:20]}


def check_bom_bodies(bom_path: str, assembly_dir: str) -> dict:
    """Stage 0 gate 5 as an artifact check: every BOM item has qty stand-in
    bodies in out/assembly/, named `item.stl` (qty 1) or `item-1.stl` ...
    `item-N.stl`, as the brief says."""
    have = {f[:-4] for f in os.listdir(assembly_dir)} if os.path.isdir(assembly_dir) else set()
    short = {}
    with open(bom_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            item, qty = (row.get("item") or "").strip(), (row.get("qty") or "").strip()
            if not item or not qty.isdigit():
                continue
            n = int(qty)
            want = {item} if n == 1 and item in have else {f"{item}-{k}" for k in range(1, n + 1)}
            missing = sorted(want - have)
            if missing:
                short[item] = {"qty": n, "missing": missing[:5], "missing_count": len(missing)}
    return {"pass": not short, "items_short": short}


def run_glob_check(c: dict, out_root: str, work: str, bed_mm) -> dict:
    """A per-file check over every file matching `files` (relative to out/):
    passes when at least `min_files` (default 1) match and every one passes.
    Part names are the agent's choice from T2 on, so T2-T4 checks name a glob."""
    res = {"id": c["id"], "stage": c.get("stage"), "scorer": c["scorer"]}
    pattern = c["files"].removeprefix("out/")
    paths = sorted(glob.glob(os.path.join(out_root, pattern)))
    per = {}
    for p in paths:
        one = dict(c, file="out/" + os.path.relpath(p, out_root))
        one.pop("files")
        r = run_check(one, out_root, work, bed_mm)
        per[os.path.relpath(p, out_root)] = {"status": r["status"], "detail": r.get("detail")}
    failed = sorted(k for k, v in per.items() if v["status"] != "pass")
    enough = len(paths) >= c.get("min_files", 1)
    res.update(status="pass" if enough and not failed else "fail",
               detail={"files": len(paths), "failed": failed,
                       "min_files": c.get("min_files", 1),
                       "per_file": {k: per[k] for k in failed} if failed else "all pass"})
    return res


_REPLAY: dict = {}


def run_replay(out_root: str) -> dict:
    """kinematic_replay on a cell's out/, once per out/ (several check ids read it).

    It needs numpy and python-fcl, so it runs under CADBAKEOFF_SIM_PYTHON when
    that is set (a scorer venv), else under this interpreter.
    """
    if out_root not in _REPLAY:
        py = os.environ.get("CADBAKEOFF_SIM_PYTHON", sys.executable)
        cmd = [py, os.path.join(HERE, "kinematic_replay.py"), os.path.join(out_root, "kinematics.json"),
               os.path.join(out_root, "assembly"), os.path.join(out_root, "pour.json"), "--json"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        try:
            _REPLAY[out_root] = json.loads(p.stdout)
        except json.JSONDecodeError:
            _REPLAY[out_root] = {"crash": (p.stderr or p.stdout).strip()[-600:]}
    return _REPLAY[out_root]


_SIM: dict = {}
SIM_TIMEOUT_S = 3600


def run_sim(out_root: str) -> dict:
    """arm_sim on a cell's out/, once per out/: range of motion, static and dynamic loads.

    Needs numpy, python-fcl and mujoco: CADBAKEOFF_SIM_PYTHON, as for the replay.
    """
    if out_root not in _SIM:
        py = os.environ.get("CADBAKEOFF_SIM_PYTHON", sys.executable)
        pour = os.path.join(out_root, "pour.json")
        cmd = [py, os.path.join(HERE, "arm_sim.py"), os.path.join(out_root, "kinematics.json"),
               os.path.join(out_root, "assembly")] + ([pour] if os.path.exists(pour) else []) + ["--json"]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=SIM_TIMEOUT_S)
            _SIM[out_root] = json.loads(p.stdout)
        except subprocess.TimeoutExpired:
            _SIM[out_root] = {"crash": f"arm_sim timed out after {SIM_TIMEOUT_S} s"}
        except json.JSONDecodeError:
            _SIM[out_root] = {"crash": (p.stderr or p.stdout).strip()[-600:]}
    return _SIM[out_root]


_MACHINING: dict = {}


def machinability_check(c: dict, out_root: str) -> dict:
    """One aspect (`what`) of scorers/machinability.py's report on out/machined/.

    stock_fit     every machined part has a well-formed plan and fits its stock;
                  the total stock mass is within the catalog's limit
    reachability  every machined part's surface is produced by its setups'
                  toolpaths (the agent's G-code, else the scorer's standard ones)
    gcode         every setup's G-code, where there is any, keeps to the brief's
                  limits; the detail says which setups had agent G-code
    machine_time  the toolpaths' machine time is within the catalog's budget
    A design with no machined parts passes all four."""
    if out_root not in _MACHINING:
        import machinability  # needs numpy; imported only when a checks file asks for it
        _MACHINING[out_root] = machinability.check_out_dir(out_root, machinability.load_catalog())
    r = _MACHINING[out_root]
    what, parts = c["what"], r["parts"]
    if what == "stock_fit":
        bad = {p["part"]: p.get("plan_errors") or p["stock_fit"]["problems"] for p in parts
               if p.get("plan_errors") or p["stock_fit"]["status"] != "pass"}
        over = r["brass_stock_g"] > r["brass_stock_limit_g"]
        detail = {"machined_parts": len(parts), "brass_stock_g": r["brass_stock_g"],
                  "brass_stock_limit_g": r["brass_stock_limit_g"], "problems": bad}
        return {"status": "pass" if not bad and not over else "fail", "detail": detail}
    if what == "reachability":
        rows = {p["part"]: (p["reachability"] if "reachability" in p else {"status": "fail", "plan_errors": p["plan_errors"]})
                for p in parts}
        notes = {p["part"]: [n for s in p.get("setups", []) for n in s["notes"]] for p in parts}
        ok = all(v["status"] == "pass" for v in rows.values())
        return {"status": "pass" if ok else "fail", "detail": {"parts": rows, "notes": {k: v for k, v in notes.items() if v}}}
    if what == "gcode":
        rows = {p["part"]: {s["name"]: s["gcode"] for s in p.get("setups", []) if s["gcode"]} for p in parts}
        ok = all(g["status"] == "pass" for v in rows.values() for g in v.values())
        return {"status": "pass" if ok else "fail",
                "detail": {"setups_with_agent_gcode": sum(len(v) for v in rows.values()),
                           "setups": sum(len(p.get("setups", [])) for p in parts), "parts": {k: v for k, v in rows.items() if v}}}
    if what == "machine_time":
        detail = {"machine_time_h": r["machine_time_h"], "budget_h": r["machine_time_budget_h"],
                  "basis": {p["part"]: p.get("time_basis") for p in parts},
                  "parts": {p["part"]: p.get("machine_time_h") for p in parts}}
        ok = r["machine_time_h"] <= r["machine_time_budget_h"] and all("machine_time_h" in p for p in parts)
        return {"status": "pass" if ok else "fail", "detail": detail}
    return {"status": "error", "detail": f"unknown machinability aspect {what!r}"}


def run_check(c: dict, out_root: str, work: str, bed_mm=DEFAULT_BED_MM) -> dict:
    kind = c["scorer"]
    res = {"id": c["id"], "stage": c.get("stage"), "scorer": kind}
    if kind in ("todo", "referee"):
        res.update(status="not_scored", why=c.get("why", ""))
        return res
    if "files" in c:
        return run_glob_check(c, out_root, work, bed_mm)
    if kind == "unused_bindings":
        # `glob` is a pattern or a list; each is matched against the path
        # relative to the workspace and against the bare file name, so
        # "*.py" finds Python at any depth, including the workspace root
        globs = c.get("glob", ["*.py", "*.dsl"])
        globs = [globs] if isinstance(globs, str) else list(globs)
        found = {}
        for dirpath, dirs, files in os.walk(work):
            dirs[:] = [d for d in dirs if d not in ("out", "toolset-docs", "cots", ".git")]
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), work)
                if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(f, g) for g in globs):
                    try:
                        r = dsl_unused_bindings.check(os.path.join(dirpath, f))
                        if r.get("unused"):
                            found[rel] = r["unused"]
                    except Exception as exc:  # noqa: BLE001 - diagnostic must not crash scoring
                        found[rel] = f"error: {exc}"
        res.update(status="info" if c.get("diagnostic") else ("pass" if not found else "fail"),
                   detail=found or "no unused bindings")
        return res

    if kind == "machinability":
        try:
            res.update(machinability_check(c, out_root))
        except Exception as exc:  # noqa: BLE001 - a scorer crash is reported, not fatal
            res.update(status="error", detail=f"{type(exc).__name__}: {exc}")
        return res

    path = os.path.join(out_root, c["file"].removeprefix("out/"))
    if not os.path.exists(path):
        res.update(status="fail", detail=f"missing {c['file']}")
        return res
    try:
        if kind == "islands":
            r = mesh_islands.analyze(path)
            res.update(status="pass" if r["gate_pass"] else "fail",
                       detail={k: r[k] for k in ("island_count", "watertight", "orientation_ok",
                                                 "cavity_count", "net_volume_mm3", "triangles",
                                                 "degenerate_triangles", "closed_without_degenerate")})
        elif kind == "bed_fit":
            r = bed_fit.check(path, tuple(c.get("bed_mm", bed_mm)))
            res.update(status="pass" if r["gate_pass"] else "fail",
                       detail={k: r[k] for k in ("part_dims_mm", "fits_fixed_orientation",
                                                 "fits_z_rotation", "z_rotation_deg")})
        elif kind == "kinematics":
            bom = os.path.join(out_root, "bom.csv")
            r = kinematics_check.check(path, parts_dir=os.path.join(out_root, "parts"),
                                       bom_path=bom if os.path.exists(bom) else None)
            res.update(status="pass" if r["pass"] else "fail",
                       detail={k: r.get(k) for k in ("links", "joints", "root", "actuated_joints",
                                                     "mimic_joints", "closed_loops", "errors")})
        elif kind == "replay":
            r = run_replay(out_root)
            if "crash" in r:
                res.update(status="error", detail=r["crash"])
            else:
                group = c.get("group", c["id"])
                res.update(status="pass" if r["groups"][group] and not r["errors"] else "fail",
                           detail={"checks": {k: r["checks"][k] for k in r["group_checks"][group]},
                                   "errors": r["errors"], "warnings": r["warnings"],
                                   **{k: r.get(k) for k in c.get("report", [])}})
        elif kind == "sim":
            r = run_sim(out_root)
            if "crash" in r:
                res.update(status="error", detail=r["crash"])
            else:
                got = {k: r["checks"].get(k) for k in c["sim_checks"]}
                res.update(status="pass" if all(got.values()) and not r["errors"] else "fail",
                           detail={"checks": got, "errors": r["errors"], "warnings": r["warnings"],
                                   **{k: r.get(k) for k in c.get("report", [])}})
        elif kind == "bom_bodies":
            r = check_bom_bodies(path, os.path.join(out_root, "assembly"))
            res.update(status="pass" if r["pass"] else "fail", detail=r)
        elif kind == "bom":
            r = check_bom(path)
            res.update(status="pass" if r["pass"] else "fail", detail=r)
        elif kind == "bbox":
            m = _meshio.load_stl(path)
            lo, hi = _meshio.bounds(m)
            tol = c["tol"]
            errs = [abs(a - b) for a, b in zip(list(lo) + list(hi), c["min"] + c["max"])]
            res.update(status="pass" if max(errs) <= tol + 1e-9 else "fail",
                       detail={"min": [round(v, 4) for v in lo], "max": [round(v, 4) for v in hi],
                               "max_error_mm": round(max(errs), 4), "tol_mm": tol})
        elif kind == "bore":
            r = mesh_bore_probe.probe(path, tuple(c["origin"]), tuple(c["dir"]),
                                      max_radius=c.get("max_radius", 5.0),
                                      angle_tol_deg=c.get("angle_tol_deg", 1.0), span=c.get("span"))
            clr = r.get("clearance_radius_mm")
            ok = bool(r["open"]) and clr is not None and abs(clr - c["radius"]) <= c["radius_tol"] + 1e-9
            res.update(status="pass" if ok else "fail",
                       detail={"open": r["open"], "clearance_radius_mm": None if clr is None else round(clr, 4),
                               "want_radius_mm": c["radius"], "tol_mm": c["radius_tol"],
                               "blocked_at_mm": r.get("blocked_at_mm"), "note": r.get("note")})
        elif kind == "face":
            r = mesh_face_probe.probe(path, c["z"], z_tol=c["z_tol"])
            area = r.get("up_area_mm2" if c["facing"] == "up" else "down_area_mm2", 0.0) if r["hit"] else 0.0
            ok = area >= c.get("min_area_mm2", 0.0)
            res.update(status="pass" if ok else "fail",
                       detail={"area_mm2": round(area, 2), "min_area_mm2": c.get("min_area_mm2"),
                               "levels": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in lv.items()}
                                          for lv in r.get("levels", [])]})
        else:
            res.update(status="error", detail=f"unknown scorer {kind!r}")
    except Exception as exc:  # noqa: BLE001 - a scorer crash is reported, not fatal
        res.update(status="error", detail=f"{type(exc).__name__}: {exc}")
    return res


def score(workspace: str, checks_path: str, source_only: bool = False) -> dict:
    with open(checks_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    timeout_s = int(spec.get("build_timeout_s", 1800))
    report = {"workspace": os.path.abspath(workspace), "checks_file": checks_path, "tier": spec["tier"],
              "source_only": source_only}
    # source_only: a committed run record keeps source but not out/ (binary
    # artifacts are gitignored), so there is nothing shipped to compare with.
    # The two rebuilds must still match each other.
    shipped = tree_hashes(os.path.join(workspace, "out"))
    with tempfile.TemporaryDirectory(prefix="cadbakeoff-score-") as td:
        work = os.path.join(td, "ws")
        report["left_out_of_clean_copy"] = clean_copy(workspace, work)
        gates = {}
        if not os.path.exists(os.path.join(work, "build.sh")):
            gates["compiles"] = {"status": "fail", "detail": "no build.sh"}
            report.update(gates=gates, checks=[], verdict="fail",
                          summary={"gates_passed": 0, "gates_total": 1, "checks_passed": 0,
                                   "checks_scored": 0, "not_scored": []})
            return report
        b1 = build(work, timeout_s)
        gates["compiles"] = {"status": "pass" if b1["exit_code"] == 0 else "fail",
                             "detail": {k: b1[k] for k in ("exit_code", "seconds", "stderr_tail")}}
        snap1 = os.path.join(td, "build1")
        if os.path.isdir(os.path.join(work, "out")):
            shutil.copytree(os.path.join(work, "out"), snap1)
        work2 = os.path.join(td, "ws2")
        clean_copy(workspace, work2)
        b2 = build(work2, timeout_s)
        shutil.rmtree(work2, ignore_errors=True)
        diff12 = sorted(set(b1["hashes"]) ^ set(b2["hashes"])
                        | {k for k in b1["hashes"] if b2["hashes"].get(k) not in (None, b1["hashes"][k])})
        diff_ship = [] if source_only else sorted(
            set(b1["hashes"]) ^ set(shipped)
            | {k for k in b1["hashes"] if shipped.get(k) not in (None, b1["hashes"][k])})
        geo = {}
        for rel in sorted(set(diff12) | set(diff_ship)):
            if rel.lower().endswith(".stl"):
                geo[rel] = {"build1": stl_geometry(os.path.join(snap1, rel)),
                            "shipped": stl_geometry(os.path.join(workspace, "out", rel))}
        gates["determinism"] = {
            "status": "pass" if b1["exit_code"] == 0 and not diff12 and not diff_ship else "fail",
            "detail": {"rebuilds_differ": diff12, "rebuild_differs_from_shipped": diff_ship,
                       "files": len(b1["hashes"]), "stl_geometry_of_differing_files": geo}}
        missing = [r for r in spec.get("required", [])
                   if not os.path.exists(os.path.join(work, r))]
        gates["deliverables_present"] = {"status": "pass" if not missing else "fail",
                                         "detail": {"missing": missing}}
        bed_mm = tuple(spec.get("bed_mm", DEFAULT_BED_MM))
        checks = [run_check(c, os.path.join(work, "out"), work, bed_mm) for c in spec["checks"]]
        for c in checks:
            if c["stage"] == 0 and c["status"] != "not_scored":
                gates[c["id"]] = {"status": c["status"], "detail": c.get("detail")}
        measured = [c for c in checks if c["stage"] != 0]
        gates_ok = all(g["status"] == "pass" for g in gates.values())
        checks_ok = all(c["status"] in ("pass", "info", "not_scored") for c in measured)
        report.update(
            gates=gates, checks=measured,
            summary={"gates_passed": sum(g["status"] == "pass" for g in gates.values()),
                     "gates_total": len(gates),
                     "checks_passed": sum(c["status"] == "pass" for c in measured),
                     "checks_scored": sum(c["status"] in ("pass", "fail", "error") for c in measured),
                     "not_scored": [c["id"] for c in measured if c["status"] == "not_scored"]},
            verdict="pass" if gates_ok and checks_ok else "fail")
    return report


def render_text(r: dict) -> str:
    lines = [f"{r['tier']} cell: {r['workspace']}", "", "Stage 0 gates:"]
    for k, g in r["gates"].items():
        lines.append(f"  [{g['status'].upper():4s}] {k}")
    lines.append("")
    lines.append("Checks:")
    for c in r.get("checks", []):
        d = c.get("detail")
        short = ""
        if isinstance(d, dict):
            if "clearance_radius_mm" in d:
                short = f"r={d['clearance_radius_mm']} (want {d['want_radius_mm']}±{d['tol_mm']}) open={d['open']}"
            elif "max_error_mm" in d:
                short = f"max error {d['max_error_mm']} mm (tol {d['tol_mm']})"
            elif "area_mm2" in d:
                short = f"area {d['area_mm2']} mm^2 (min {d['min_area_mm2']})"
        elif c.get("why"):
            short = c["why"]
        lines.append(f"  [{c['status'].upper():10s}] {c['id']}  {short}")
    s = r.get("summary", {})
    lines += ["", f"Gates {s.get('gates_passed')}/{s.get('gates_total')}, checks "
              f"{s.get('checks_passed')}/{s.get('checks_scored')} scored, "
              f"not scored: {', '.join(s.get('not_scored', [])) or 'none'}", f"VERDICT: {r['verdict'].upper()}"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workspace")
    ap.add_argument("checks")
    ap.add_argument("--evidence", help="directory to write score.json and score.txt into")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--source-only", action="store_true",
                    help="the workspace is a source-only record (no shipped out/): skip the "
                         "rebuild-equals-shipped comparison; the two rebuilds must still match")
    args = ap.parse_args()
    r = score(args.workspace, args.checks, source_only=args.source_only)
    text = render_text(r)
    if args.evidence:
        os.makedirs(args.evidence, exist_ok=True)
        with open(os.path.join(args.evidence, "score.json"), "w") as fh:
            json.dump(r, fh, indent=2)
        with open(os.path.join(args.evidence, "score.txt"), "w") as fh:
            fh.write(text + "\n")
    print(json.dumps(r, indent=2) if args.json else text)
    return 0 if r["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
