#!/usr/bin/env python3
"""Regression guard: re-score every committed run record against today's checks.

A run record (runs/<run>/<cell>/) that keeps its agent's source
(source/build.sh) is rebuilt with the installed toolset and scored with
tasks/checks/<tier>.json in --source-only mode. Every record must still
pass. That catches a scorer change that breaks a known-good design, a checks
file that drifts from its brief, and a toolset pin that no longer builds the
designs it was piloted with.

  python3 scorers/regress_runs.py --toolset yapcad [--evidence DIR] [--list]

A record keeps the agent's source only. The cell also had the repo's cots/
(reference data and stand-ins, as harnesses/setup_cell.py copies it), so the
record is rebuilt in a temporary copy with cots/ put back. T4 needs the
MX-106R stand-in, which is not committed: fetch it first with
cots/vendor/robotis/fetch_mx106r.py --from-branch --standin.

The record's manifest.yaml supplies `tier:` and `toolset:` (plain
`key: value` lines; no YAML parser needed). A record that should not be
re-scored says `regression: skip` with a comment saying why.
Exit 1 if any selected record fails, or if none is selected.
"""

from __future__ import annotations

import argparse
import json
import glob
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import score_cell  # noqa: E402


def manifest_fields(path: str) -> dict:
    fields = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r"^\s*(tier|toolset|regression):\s*([^#\s]+)", line)
            if m and m.group(1) not in fields:
                fields[m.group(1)] = m.group(2)
    return fields


def records(toolset: str | None):
    for man in sorted(glob.glob(os.path.join(ROOT, "runs", "*", "*", "manifest.yaml"))):
        cell = os.path.dirname(man)
        src = os.path.join(cell, "source")
        if not os.path.exists(os.path.join(src, "build.sh")):
            continue
        f = manifest_fields(man)
        if toolset and f.get("toolset") != toolset:
            continue
        yield os.path.relpath(cell, ROOT), src, f


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toolset", help="only records for this toolset (the one installed)")
    ap.add_argument("--evidence", help="write each record's score.json / score.txt under this directory")
    ap.add_argument("--list", action="store_true", help="list the records that would run")
    args = ap.parse_args()

    selected = list(records(args.toolset))
    if args.list:
        for rel, _, f in selected:
            print(f"{rel}  tier={f.get('tier')} toolset={f.get('toolset')} regression={f.get('regression', 'run')}")
        return 0

    failed, ran = [], 0
    for rel, src, f in selected:
        if f.get("regression") == "skip":
            print(f"[SKIP] {rel} (manifest says regression: skip)")
            continue
        checks = os.path.join(ROOT, "tasks", "checks", f"{f.get('tier')}.json")
        if not os.path.exists(checks):
            print(f"[FAIL] {rel}: no checks file for tier {f.get('tier')!r}")
            failed.append(rel)
            continue
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="cadbakeoff-regress-") as td:
            ws = os.path.join(td, "workspace")
            shutil.copytree(src, ws, symlinks=True)
            if not os.path.exists(os.path.join(ws, "cots")):
                shutil.copytree(os.path.join(ROOT, "cots"), os.path.join(ws, "cots"),
                                ignore=shutil.ignore_patterns("__pycache__", "*.stp", "*.step", "*.zip"))
            r = score_cell.score(ws, checks, source_only=True)
            r["workspace"] = rel
        ran += 1
        text = score_cell.render_text(r)
        if args.evidence:
            out = os.path.join(args.evidence, rel.replace(os.sep, "__"))
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, "score.json"), "w") as fh:
                json.dump(r, fh, indent=2)
            with open(os.path.join(out, "score.txt"), "w") as fh:
                fh.write(text + "\n")
        verdict = r["verdict"].upper()
        print(f"[{verdict}] {rel}  ({time.time() - t0:.0f} s)")
        if r["verdict"] != "pass":
            print("\n".join("    " + line for line in text.splitlines()))
            failed.append(rel)

    if not ran and not failed:
        print(f"no run records selected (toolset={args.toolset!r})")
        return 1
    print(f"{ran} scored, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
