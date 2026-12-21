#!/usr/bin/env python3
"""Build the public results dashboard from the committed cohort records.

    python3 publish/dashboard/build.py [--repo ROOT] [--out DIR] [--repo-url URL]

Reads runs/cohorts.json, and for each cohort every cell's manifest.yaml,
scoring/score_cell.json and repair-N/score_cell.json. Writes DIR (default
build/site) with index.html, data.json and media/: the cohort's per-cell
posters (.png) and clips (.gif) from runs/<run>/media/, named <cell>-<clip>.

Nothing here reads a cell's source/: the dashboard is scores, findings and
media only (the solutions are held out; publish/README.md).
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CELL_RE = re.compile(r"^(?P<harness>[a-z0-9-]+)_(?P<toolset>[a-z0-9]+)-r(?P<rep>\d+)$")
HARNESS_LABEL = {"xshell": "xshell", "claude-code": "Claude Code"}


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def check(score, cid):
    return next((c for c in score["checks"] if c["id"] == cid), None)


def detail(score, cid):
    """A check's detail dict; {} when the check is missing or its detail is text (a cell with no design)."""
    d = (check(score, cid) or {}).get("detail")
    return d if isinstance(d, dict) else {}


def summarize(score):
    """A score_cell.json as the dashboard shows it: verdict, counts, and each gate's and check's status."""
    s = score["summary"]
    gates = {g: v["status"] for g, v in score["gates"].items()}
    checks = {c["id"]: c["status"] for c in score["checks"]}
    return {
        "verdict": score["verdict"],
        "gates": [s["gates_passed"], s["gates_total"]],
        "checks": [s["checks_passed"], s["checks_scored"]],
        "failing": [g for g, v in gates.items() if v != "pass"]
                   + [c for c, v in checks.items() if v in ("fail", "error")],
        "gate_status": gates,
        "check_status": checks,
    }


def metrics(score):
    """Headline numbers from the scorer's own measurements; None where a check did not report one."""
    load = detail(score, "total_mass").get("load_case") or detail(score, "actuator_torque").get("load_case") or {}
    robot = load.get("robot_mass_kg")
    if robot is None and load.get("system_mass_kg") is not None:
        robot = round(load["system_mass_kg"] - load.get("load_g", 1000.0) / 1000.0, 3)
    pour = (detail(score, "dynamic_loads").get("dynamics") or {}).get("pour") or {}
    prec = detail(score, "pour_precision").get("pour_precision") or {}
    worst = prec.get("worst") or {}
    return {
        "robot_mass_kg": robot,
        "reach_mm": load.get("radius_mm"),
        "load_pct_stall": load.get("max_pct_stall"),
        "tip_margin_mm": load.get("stability_margin_mm"),
        "pour_s": pour.get("duration_s") if pour.get("feasible") else None,
        "limiting_motor": pour.get("limiting_motor") if pour.get("feasible") else None,
        "precision_mm": worst.get("budget_mm"),
        "precision_limit_mm": prec.get("limit_mm"),
    }


def effort(block):
    """Wall time, rounds and cost from a manifest's agent block or one of its repair rounds."""
    if not block:
        return None
    return {
        "wall_s": block.get("wall_clock_s"),
        "rounds": block.get("model_rounds", block.get("turns")),
        "tool_calls": block.get("tool_calls"),
        "cost_usd": block.get("cost_usd_estimated", block.get("cost_usd")),
    }


def cell_record(run_dir, name, repo_url, run):
    m = CELL_RE.match(name)
    if not m:
        return None
    path = os.path.join(run_dir, name)
    man = yaml.safe_load(open(os.path.join(path, "manifest.yaml")))
    first = load_json(os.path.join(path, "scoring", "score_cell.json"))
    repairs = sorted((d for d in os.listdir(path) if re.fullmatch(r"repair-\d+", d)),
                     key=lambda d: int(d.split("-")[1]))
    last = load_json(os.path.join(path, repairs[-1], "score_cell.json")) if repairs else None
    rounds = man.get("repair_rounds") or []
    final = last or first
    rel = f"runs/{run}/{name}"
    return {
        "cell": name,
        "harness": m["harness"],
        "harness_label": HARNESS_LABEL.get(m["harness"], m["harness"]),
        "toolset": m["toolset"],
        "rep": int(m["rep"]),
        "model_class": (man.get("cell") or {}).get("model_class"),
        "harness_version": (man.get("cell") or {}).get("harness_version"),
        "started_utc": str(man.get("started_utc") or ""),
        "first": summarize(first),
        "repaired": summarize(last) if last else None,
        "repair_rounds": len(repairs),
        "final_verdict": final["verdict"],
        "metrics": metrics(final),
        "agent": effort(man.get("agent")),
        "repair": effort(rounds[0]) if rounds else None,
        "findings_url": f"{repo_url}/blob/main/{rel}/FINDINGS.md" if repo_url else f"{rel}/FINDINGS.md",
        "manifest_url": f"{repo_url}/blob/main/{rel}/manifest.yaml" if repo_url else f"{rel}/manifest.yaml",
    }


def media_for(run_dir, cell, out_media, cohort_id):
    """Copy the cell's posters and clips into the site; return {clip: {poster, gif}}."""
    src = os.path.join(run_dir, "media")
    found = {}
    if not os.path.isdir(src):
        return found
    for f in sorted(os.listdir(src)):
        m = re.fullmatch(re.escape(cell) + r"-(?P<clip>[a-z0-9-]+)\.(?P<ext>png|gif)", f)
        if not m:
            continue
        dest = f"{cohort_id}-{f}"
        shutil.copy2(os.path.join(src, f), os.path.join(out_media, dest))
        found.setdefault(m["clip"], {})["poster" if m["ext"] == "png" else "gif"] = f"media/{dest}"
    return found


def build(root, out, repo_url):
    index = load_json(os.path.join(root, "runs", "cohorts.json"))
    os.makedirs(os.path.join(out, "media"), exist_ok=True)
    cohorts = []
    for c in index["cohorts"]:
        run_dir = os.path.join(root, "runs", c["run"])
        if not os.path.isdir(run_dir):
            sys.exit(f"runs/cohorts.json lists {c['run']}, which has no record under runs/")
        cells = []
        for name in sorted(os.listdir(run_dir)):
            if not os.path.isdir(os.path.join(run_dir, name)) or name == "media":
                continue
            rec = cell_record(run_dir, name, repo_url, c["run"])
            if rec is None:
                continue
            rec["media"] = media_for(run_dir, name, os.path.join(out, "media"), c["id"])
            cells.append(rec)
        if not cells:
            sys.exit(f"cohort {c['id']} ({c['run']}) has no cell records")
        check_ids = list(dict.fromkeys(cid for cell in cells for cid in cell["first"]["check_status"]))
        gate_ids = list(dict.fromkeys(g for cell in cells for g in cell["first"]["gate_status"]))
        page = os.path.join(run_dir, "README.md")
        cohorts.append({**c, "cells": cells, "gate_ids": gate_ids, "check_ids": check_ids,
                        "page_url": (f"{repo_url}/blob/main/runs/{c['run']}/README.md" if repo_url
                                     else f"runs/{c['run']}/README.md") if os.path.exists(page) else None})
    data = {"schema": "cadbakeoff-dashboard/1",
            "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "repo_url": repo_url or None,
            "cohorts": cohorts}
    with open(os.path.join(out, "data.json"), "w") as fh:
        json.dump(data, fh, indent=1)
    shutil.copy2(os.path.join(HERE, "index.html"), os.path.join(out, "index.html"))
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=ROOT, help="the repo (or public export) to read runs/ from")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "site"))
    ap.add_argument("--repo-url", default=(f"https://github.com/{os.environ['GITHUB_REPOSITORY']}"
                                           if os.environ.get("GITHUB_REPOSITORY") else ""),
                    help="links to findings go to this repo's main branch (default: relative paths)")
    a = ap.parse_args(argv)
    data = build(a.repo, a.out, a.repo_url.rstrip("/"))
    n = sum(len(c["cells"]) for c in data["cohorts"])
    print(f"dashboard: {len(data['cohorts'])} cohort(s), {n} cells -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
