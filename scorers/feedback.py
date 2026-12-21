#!/usr/bin/env python3
"""Turn a cell's score into the feedback a repair round gives the agent.

    python3 scorers/feedback.py EVIDENCE/score.json tasks/checks/T4.json --round 1 > feedback.md

The feedback is what a CI report would show an engineer: the verdict, every gate and check with
its status and what it tests, and for each failure the scorer's measurements, pruned to the parts
that failed. It does not include the scorer's code or the full evidence. Host paths are removed.
"""
from __future__ import annotations

import argparse
import json
import re

# What a check tests, for the checks whose definition has no `why`.
WHAT = {
    "compiles": "./build.sh runs to completion from a clean copy of the workspace",
    "determinism": "two clean rebuilds and the shipped out/ are byte-identical",
    "deliverables_present": "every required file in out/ exists",
    "islands": "each STL is a closed, consistently oriented, single solid",
    "bed_fit": "each printed part, as exported, fits the printer's build volume",
    "bom": "out/bom.csv parses and every row names a catalogue part with a quantity",
    "kinematics": "out/kinematics.json is a well-formed tree of links and joints",
    "face": "each printed part, as exported, rests on a flat face",
}
NUMERIC_LIST_LIMIT = 8
CHECK_TEXT_LIMIT = 6000


def describe(check: dict) -> str:
    if check.get("why"):
        text = check["why"]
    else:
        text = WHAT.get(check.get("scorer", ""), WHAT.get(check["id"], ""))
    if check.get("scorer") == "face":
        text += (f": at least {check['min_area_mm2']} mm² of {check['facing']}-facing area within "
                 f"{check['z_tol']} mm of z = {check['z']}")
    files = check.get("files") or check.get("file")
    if files:
        text += f" ({files})"
    return text


def numeric(value) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    return isinstance(value, list) and value and all(numeric(v) for v in value)


def prune(value, key: str = ""):
    """Keep what failed; elide long numeric arrays."""
    if isinstance(value, dict):
        if key == "per_file":
            value = {k: v for k, v in value.items()
                     if not (isinstance(v, dict) and v.get("status") == "pass")}
        if key == "rom_sweeps":
            value = {k: v for k, v in value.items()
                     if isinstance(v, dict) and not v.get("declared_inside_self_free", True)}
        if key == "assembled_contacts" and "contacts" in value:
            value = dict(value, contacts=f"[{len(value['contacts'])} contacts; the failing ones are under interferences]")
        return {k: prune(v, k) for k, v in value.items()}
    if isinstance(value, list):
        if len(value) > NUMERIC_LIST_LIMIT and all(numeric(v) for v in value):
            return f"[{len(value)} values omitted]"
        return [prune(v) for v in value]
    return value


def pretty(value, indent: int = 0) -> str:
    """JSON, indented, with any part that fits in 100 characters on one line."""
    flat = json.dumps(value, ensure_ascii=False)
    if len(flat) + indent <= 100 or not isinstance(value, (dict, list)) or not value:
        return flat
    pad = " " * (indent + 1)
    if isinstance(value, dict):
        items = [f"{pad}{json.dumps(k)}: {pretty(v, indent + 1)}" for k, v in value.items()]
        return "{\n" + ",\n".join(items) + "\n" + " " * indent + "}"
    items = [pad + pretty(v, indent + 1) for v in value]
    return "[\n" + ",\n".join(items) + "\n" + " " * indent + "]"


def scrub(text: str, workspace: str) -> str:
    if workspace:
        text = text.replace(workspace.rstrip("/") + "/", "").replace(workspace.rstrip("/"), ".")
    text = re.sub(r"/(?:private/)?(?:var/folders|tmp)/[^\s\"']*?/cadbakeoff-score-[^/\s\"']+/(?:work/)?", "", text)
    return re.sub(r"/Users/[^/\s\"']+", "~", text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("score")
    ap.add_argument("checks")
    ap.add_argument("--round", type=int, default=1)
    args = ap.parse_args()
    score = json.load(open(args.score))
    spec = {c["id"]: c for c in json.load(open(args.checks))["checks"]}
    workspace = score.get("workspace", "")

    # a score that stopped at a gate (no build.sh) had no summary before 2026-12-11
    s = score.get("summary") or {
        "gates_passed": sum(g["status"] == "pass" for g in score["gates"].values()),
        "gates_total": len(score["gates"]),
        "checks_passed": sum(c["status"] == "pass" for c in score["checks"]),
        "checks_scored": sum(c["status"] in ("pass", "fail", "error") for c in score["checks"])}
    out = [f"# Score of your design, for repair round {args.round}", ""]
    out.append(f"**Verdict: {score['verdict'].upper()}.** "
               f"Gates {s['gates_passed']}/{s['gates_total']}, "
               f"checks {s['checks_passed']}/{s['checks_scored']} scored.")
    out.append("")
    out.append("The scorer copied your workspace, ran `./build.sh` from a clean copy twice, and "
               "checked the result. Checks marked not scored are not part of the verdict.")
    out.append("")
    failures = []
    out += ["## Gates", "", "| Gate | Status | What it tests |", "|---|---|---|"]
    for gid, gate in score["gates"].items():
        status = gate["status"]
        what = describe(spec[gid]) if gid in spec else WHAT.get(gid, "")
        out.append(f"| `{gid}` | {status} | {what} |")
        if status != "pass":
            failures.append((gid, what, gate.get("detail")))
    out += ["", "## Checks", "", "| Check | Status | What it tests |", "|---|---|---|"]
    for check in score["checks"]:
        cid, status = check["id"], check["status"]
        definition = spec.get(cid, {"id": cid})
        what = describe(definition)
        out.append(f"| `{cid}` | {status.replace('_', ' ')} | {what} |")
        if status == "fail":
            failures.append((cid, what, check.get("detail")))
    if failures:
        out += ["", "## What failed", ""]
        for cid, what, detail in failures:
            out += [f"### `{cid}`", "", what + ".", ""]
            if isinstance(detail, dict) and isinstance(detail.get("checks"), dict):
                failed = [k for k, v in detail["checks"].items() if v is False]
                if failed:
                    out += ["Failed conditions: " + ", ".join(f"`{k}`" for k in failed) + ".", ""]
            text = pretty(prune(detail))
            if len(text) > CHECK_TEXT_LIMIT:
                text = text[:CHECK_TEXT_LIMIT] + "\n... (cut)"
            out += ["```json", text, "```", ""]
    print(scrub("\n".join(out), workspace))


if __name__ == "__main__":
    main()
