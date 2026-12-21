#!/usr/bin/env python3
"""Read toolsets/pins.json.

  python3 toolsets/pins.py pip yapcad      # pip requirement(s) for that toolset, space separated
  python3 toolsets/pins.py check           # exit 1 if a preamble's Pin line disagrees with pins.json
"""

from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def pins() -> dict:
    with open(os.path.join(HERE, "pins.json"), encoding="utf-8") as fh:
        return json.load(fh)


def pip_reqs(name: str) -> list:
    p = pins()[name]
    if "commit" in p:
        dist = p.get("dist", name)
        if p.get("extras"):
            dist += "[" + ",".join(p["extras"]) + "]"
        return [f"{dist} @ git+{p['repo']}@{p['commit']}"]
    if p.get("pip"):
        return list(p["pip"])
    raise SystemExit(f"{name}: not pinned in toolsets/pins.json")


def check() -> list:
    problems = []
    for name, p in pins().items():
        if not isinstance(p, dict):
            continue
        path = os.path.join(ROOT, "tasks", "preambles", f"{name}.md")
        if not os.path.exists(path):
            problems.append(f"{name}: no preamble at tasks/preambles/{name}.md")
            continue
        with open(path, encoding="utf-8") as fh:
            m = re.search(r"\*\*Pin:\*\*([^\n]*)", fh.read())
        line = m.group(1) if m else ""
        want = (p.get("commit") or "")[:7] or p.get("version")  # preambles cite short hashes
        if want is None:
            if "TODO" not in line:
                problems.append(f"{name}: pins.json has no pin but the preamble's Pin line has no TODO")
        elif f"`{want}`" not in line and f" {want} " not in f" {line} ":
            problems.append(f"{name}: pins.json says {want!r}; preamble Pin line says{line[:80]!r}")
    return problems


def main(argv) -> int:
    if len(argv) == 2 and argv[0] == "pip":
        print(" ".join(pip_reqs(argv[1])))
        return 0
    if argv == ["check"]:
        probs = check()
        for p in probs:
            print(p)
        print(f"{len(probs)} problem(s)" if probs else "pins agree with the preambles")
        return 1 if probs else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
