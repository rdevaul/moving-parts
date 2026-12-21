#!/usr/bin/env python3
"""Stage 1 analyser: structural check of a cell's out/kinematics.json.

Checks that the file follows the deliverable contract's schema
(cadbakeoff-kinematics/1, see tasks/README.md) well enough that forward
kinematics *could* be derived from it. It does not solve FK and does not
look at geometry; it answers "is the annotation complete and consistent?"

Errors (exit 1):
  - not JSON, or a required field missing or of the wrong type
  - duplicate link or joint names; a joint naming a link that is not listed
  - revolute joint without limits_deg/position_deg, prismatic joint without
    limits_mm/position_mm (or with the other type's unit fields)
  - position outside its limits; zero-length axis
  - movable joint without a boolean `actuated`
  - mimic naming a missing or fixed joint, an actuated joint that is also a
    mimic, or a mimic cycle
  - no single root link: the link named by `root`, or else the one link that
    is never a joint's child (a closed loop listed round the loop has none,
    and must name it); a `root` that is not listed; a link not connected to
    the root (connectivity ignores joint direction)
  - tool_point on an unknown link
  - with --parts-dir / --bom: a link part that is neither a printed part
    (PARTS_DIR/<name>.stl) nor a BOM item

Reported (not errors): actuated joint count, mimic joints, closed loops and
the joints that close them, non-unit axes (normalised for the check).

Usage:
  python3 scorers/kinematics_check.py out/kinematics.json
      [--parts-dir out/parts] [--bom out/bom.csv] [--json]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os

SCHEMA = "cadbakeoff-kinematics/1"
JOINT_TYPES = ("revolute", "prismatic", "fixed")
UNIT_FIELDS = {"revolute": ("limits_deg", "position_deg"),
               "prismatic": ("limits_mm", "position_mm")}


def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _is_vec3(x) -> bool:
    return isinstance(x, list) and len(x) == 3 and all(_is_num(c) for c in x)


def check(path: str, parts_dir: str | None = None, bom_path: str | None = None) -> dict:
    errors, notes = [], []
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return {"path": path, "errors": [f"cannot read JSON: {exc}"], "notes": [], "pass": False}
    if not isinstance(doc, dict):
        return {"path": path, "errors": ["top level is not an object"], "notes": [], "pass": False}

    schema = doc.get("schema")
    if schema is None:
        notes.append(f"no `schema` field; checked as {SCHEMA}")
    elif schema != SCHEMA:
        errors.append(f"schema is {schema!r}, expected {SCHEMA!r}")
    if doc.get("units") != "mm":
        errors.append(f"units must be \"mm\" (got {doc.get('units')!r})")

    # ------------------------------------------------------------ links
    links = doc.get("links")
    link_names = []
    link_parts = {}
    if not isinstance(links, list) or not links:
        errors.append("`links` must be a non-empty list")
        links = []
    for k, link in enumerate(links):
        if not isinstance(link, dict) or not isinstance(link.get("name"), str):
            errors.append(f"links[{k}]: needs a string `name`")
            continue
        name = link["name"]
        if name in link_parts:
            errors.append(f"link {name!r} listed twice")
        parts = link.get("parts")
        if not isinstance(parts, list) or not all(isinstance(p, str) for p in parts):
            errors.append(f"link {name!r}: `parts` must be a list of names")
            parts = []
        link_names.append(name)
        link_parts[name] = parts

    # ------------------------------------------------------------ joints
    joints = doc.get("joints")
    if not isinstance(joints, list) or not joints:
        errors.append("`joints` must be a non-empty list")
        joints = []
    by_name = {}
    for k, j in enumerate(joints):
        if not isinstance(j, dict) or not isinstance(j.get("name"), str):
            errors.append(f"joints[{k}]: needs a string `name`")
            continue
        name = j["name"]
        if name in by_name:
            errors.append(f"joint {name!r} listed twice")
        by_name[name] = j
        where = f"joint {name!r}"
        jtype = j.get("type")
        if jtype not in JOINT_TYPES:
            errors.append(f"{where}: type must be one of {JOINT_TYPES} (got {jtype!r})")
            continue
        for end in ("parent", "child"):
            if j.get(end) not in link_parts:
                errors.append(f"{where}: {end} {j.get(end)!r} is not a listed link")
        if j.get("parent") == j.get("child"):
            errors.append(f"{where}: parent and child are the same link")
        if not _is_vec3(j.get("origin")):
            errors.append(f"{where}: `origin` must be [x, y, z]")
        if jtype == "fixed":
            continue
        axis = j.get("axis")
        if not _is_vec3(axis):
            errors.append(f"{where}: `axis` must be [x, y, z]")
        else:
            norm = math.sqrt(sum(c * c for c in axis))
            if norm < 1e-9:
                errors.append(f"{where}: `axis` has zero length")
            elif abs(norm - 1.0) > 1e-6:
                notes.append(f"{where}: axis length {norm:.6g}, normalised for the check")
        lim_key, pos_key = UNIT_FIELDS[jtype]
        other = UNIT_FIELDS["prismatic" if jtype == "revolute" else "revolute"]
        for wrong in other:
            if wrong in j:
                errors.append(f"{where}: {jtype} joint has `{wrong}`; use `{lim_key}`/`{pos_key}`")
        lim, pos = j.get(lim_key), j.get(pos_key)
        if not (isinstance(lim, list) and len(lim) == 2 and all(_is_num(v) for v in lim)):
            errors.append(f"{where}: `{lim_key}` must be [low, high]")
            lim = None
        elif lim[0] > lim[1]:
            errors.append(f"{where}: `{lim_key}` low > high")
        if not _is_num(pos):
            errors.append(f"{where}: `{pos_key}` must be a number")
        elif lim is not None and not (lim[0] - 1e-9 <= pos <= lim[1] + 1e-9):
            errors.append(f"{where}: `{pos_key}` {pos} is outside `{lim_key}` {lim}")
        if not isinstance(j.get("actuated"), bool):
            errors.append(f"{where}: movable joint needs `actuated`: true or false")

    # ------------------------------------------------------------ mimic
    mimics = {}
    for name, j in by_name.items():
        m = j.get("mimic")
        if m is None:
            continue
        where = f"joint {name!r}"
        if not isinstance(m, dict) or not isinstance(m.get("joint"), str) or not _is_num(m.get("ratio")):
            errors.append(f"{where}: `mimic` must be {{\"joint\": NAME, \"ratio\": R}}")
            continue
        if "offset" in m and not _is_num(m["offset"]):
            errors.append(f"{where}: mimic `offset` must be a number")
        target = by_name.get(m["joint"])
        if target is None:
            errors.append(f"{where}: mimics unknown joint {m['joint']!r}")
            continue
        if target.get("type") == "fixed" or j.get("type") == "fixed":
            errors.append(f"{where}: mimic between fixed joints is meaningless")
        if j.get("actuated") is True:
            errors.append(f"{where}: a mimic joint is driven by {m['joint']!r}; it cannot also be actuated")
        mimics[name] = m["joint"]
    for start in mimics:
        seen, cur = set(), start
        while cur in mimics:
            if cur in seen:
                errors.append(f"mimic cycle through joint {start!r}")
                break
            seen.add(cur)
            cur = mimics[cur]

    # ------------------------------------------------------------ graph
    good = [j for j in by_name.values()
            if j.get("parent") in link_parts and j.get("child") in link_parts
            and j.get("parent") != j.get("child")]
    # The root is the fixed link. A file may name it with "root"; otherwise
    # it is the one link that is never a joint's child. Naming it matters
    # for closed loops: a four-bar listed in order round the loop
    # (ground->crank->coupler->rocker->ground) makes every link a child.
    # Connectivity below ignores joint direction either way.
    children = {j["child"] for j in good}
    root = None
    declared = doc.get("root")
    if declared is not None:
        if declared in link_parts:
            root = declared
        else:
            errors.append(f"`root` {declared!r} is not a listed link")
    else:
        roots = [n for n in link_names if n not in children]
        if len(roots) == 1:
            root = roots[0]
        elif not roots:
            errors.append("every link is some joint's child (a closed loop listed round the loop?); "
                          "name the fixed link with \"root\"")
        else:
            errors.append(f"expected exactly one root link (never a child), found {roots}; "
                          "name the fixed link with \"root\"")
    loops, loop_joints = 0, []
    if root is not None:
        adj = {n: [] for n in link_names}
        for j in good:
            adj[j["parent"]].append((j["child"], j["name"]))
            adj[j["child"]].append((j["parent"], j["name"]))
        seen, tree_joints, queue = {root}, set(), [root]
        while queue:
            cur = queue.pop(0)
            for nxt, jname in adj[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    tree_joints.add(jname)
                    queue.append(nxt)
        unreached = [n for n in link_names if n not in seen]
        if unreached:
            errors.append(f"links not connected to root {root!r}: {unreached}")
        loop_joints = sorted(j["name"] for j in good if j["name"] not in tree_joints)
        loops = len(loop_joints)

    # ------------------------------------------------------------ tool point
    tp = doc.get("tool_point")
    if tp is not None:
        if not isinstance(tp, dict) or tp.get("link") not in link_parts or not _is_vec3(tp.get("origin")):
            errors.append("`tool_point` must be {\"link\": LISTED_LINK, \"origin\": [x, y, z]}")

    # ------------------------------------------------------------ parts
    if parts_dir is not None or bom_path is not None:
        known = set()
        if parts_dir is not None and os.path.isdir(parts_dir):
            known |= {f[:-4] for f in os.listdir(parts_dir) if f.lower().endswith(".stl")}
        elif parts_dir is not None:
            errors.append(f"parts dir {parts_dir!r} not found")
        if bom_path is not None:
            try:
                with open(bom_path, newline="", encoding="utf-8") as fh:
                    known |= {row["item"] for row in csv.DictReader(fh) if row.get("item")}
            except (OSError, KeyError, csv.Error) as exc:
                errors.append(f"cannot read BOM items from {bom_path!r}: {exc}")
        for name, parts in link_parts.items():
            for p in parts:
                if p not in known:
                    errors.append(f"link {name!r}: part {p!r} is neither a printed part nor a BOM item")

    actuated = sorted(n for n, j in by_name.items() if j.get("actuated") is True)
    return {
        "path": path,
        "links": len(link_names),
        "joints": len(by_name),
        "root": root,
        "actuated_joints": actuated,
        "mimic_joints": sorted(mimics),
        "closed_loops": loops,
        "loop_closing_joints": loop_joints,
        "errors": errors,
        "notes": notes,
        "pass": not errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kinematics")
    ap.add_argument("--parts-dir", help="printed parts directory (out/parts)")
    ap.add_argument("--bom", help="BOM csv (out/bom.csv)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    r = check(args.kinematics, args.parts_dir, args.bom)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        if "links" in r:
            print(f"{r['path']}: {r['links']} links, {r['joints']} joints, root {r['root']!r}, "
                  f"actuated {r['actuated_joints']}, mimic {r['mimic_joints']}, "
                  f"{r['closed_loops']} closed loop(s) {r['loop_closing_joints']}")
        for n in r["notes"]:
            print(f"  note: {n}")
        for e in r["errors"]:
            print(f"  error: {e}")
        print(f"  => {'PASS' if r['pass'] else 'FAIL'}")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
