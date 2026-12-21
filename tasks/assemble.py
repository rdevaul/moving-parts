#!/usr/bin/env python3
"""Assemble the exact prompt text for a (tier, toolset) cell.

A prompt is the brief's prompt text, one blank line, then the preamble's
prompt text, then a final newline. Prompt text is the content between the
BEGIN/END PROMPT markers of each file, with leading and trailing blank lines
removed. Nothing else is added.

Usage:
  python3 tasks/assemble.py T0 yapcad            # print the prompt
  python3 tasks/assemble.py T0 yapcad --sha256   # print its checksum
  python3 tasks/assemble.py --all --sha256       # every valid cell
  python3 tasks/assemble.py --check              # validate every file; exit 1 on problems
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BEGIN = "<!-- BEGIN PROMPT -->"
END = "<!-- END PROMPT -->"

TIERS = ("T0", "T1", "T2", "T3", "T4", "T5")
# Tier range per toolset. Keep in step with each preamble's "Tiers:" line;
# --check verifies that it is.
TOOLSET_TIERS = {
    "yapcad": TIERS,
    "build123d": TIERS,
    "openscad": ("T0", "T1", "T2"),
}


def _path(kind: str, name: str) -> str:
    return os.path.join(HERE, kind, f"{name}.md")


def prompt_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        raise ValueError(f"{path}: needs exactly one {BEGIN} and one {END}")
    body = text.split(BEGIN, 1)[1].split(END, 1)[0]
    body = body.strip("\n")
    if not body.strip():
        raise ValueError(f"{path}: empty prompt text")
    return body


def assemble(tier: str, toolset: str) -> str:
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier!r}")
    if toolset not in TOOLSET_TIERS:
        raise ValueError(f"unknown toolset {toolset!r}")
    if tier not in TOOLSET_TIERS[toolset]:
        raise ValueError(f"{toolset} does not run {tier} (tiers {', '.join(TOOLSET_TIERS[toolset])})")
    brief = prompt_text(_path("briefs", tier))
    preamble = prompt_text(_path("preambles", toolset))
    return f"{brief}\n\n{preamble}\n"


def cells():
    for toolset, tiers in TOOLSET_TIERS.items():
        for tier in tiers:
            yield tier, toolset


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check() -> list:
    problems = []
    files = [_path("briefs", t) for t in TIERS] + [_path("preambles", s) for s in TOOLSET_TIERS]
    for path in files:
        rel = os.path.relpath(path, os.path.dirname(HERE))
        try:
            body = prompt_text(path)
        except (OSError, ValueError) as exc:
            problems.append(str(exc))
            continue
        if "TODO" in body:
            problems.append(f"{rel}: prompt text contains TODO")
        if "\t" in body:
            problems.append(f"{rel}: prompt text contains a tab")
    for toolset, tiers in TOOLSET_TIERS.items():
        with open(_path("preambles", toolset), encoding="utf-8") as fh:
            head = fh.read().split(BEGIN, 1)[0]
        want = f"**Tiers:** {tiers[0]}–{tiers[-1]}"
        if want not in head:
            problems.append(f"preambles/{toolset}.md: notes do not say {want!r}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tier", nargs="?")
    ap.add_argument("toolset", nargs="?")
    ap.add_argument("--all", action="store_true", help="every valid cell")
    ap.add_argument("--sha256", action="store_true", help="print checksums instead of text")
    ap.add_argument("--check", action="store_true", help="validate every brief and preamble")
    args = ap.parse_args()

    if args.check:
        problems = check()
        for p in problems:
            print(p)
        print(f"{len(problems)} problem(s)" if problems else "ok")
        return 1 if problems else 0

    if args.all:
        for tier, toolset in cells():
            text = assemble(tier, toolset)
            print(f"{sha256(text)}  {tier} {toolset}" if args.sha256 else f"===== {tier} {toolset}\n{text}")
        return 0

    if not (args.tier and args.toolset):
        ap.error("give TIER and TOOLSET, or --all, or --check")
    try:
        text = assemble(args.tier, args.toolset)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(f"{sha256(text)}  {args.tier} {args.toolset}\n" if args.sha256 else text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
