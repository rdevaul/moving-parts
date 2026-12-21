#!/usr/bin/env python3
"""Export the public snapshot of this repo: scores, findings and tools, without the solutions.

    python3 publish/export.py OUT [--ref main] [--denylist FILE] [--force]

OUT gets the files git tracks at REF, less what the public repo leaves out
(publish/README.md):

- every cell's `source/` (the agent's design) and each repair round's `changes.diff`;
- this repo's own CI, replaced by `publish/public/.github/` (no source, so no record regression);
- `publish/public/` itself, whose files land at the root instead: its README.md is the
  public front page, and this repo's README.md (the design document) becomes DESIGN.md.

Markdown links into what was left out keep their text and lose the link, with
"(withheld)" after them. `WITHHELD.md` at the root says what is missing and why.

Then every file is checked, and the export stops (and OUT is removed) if any check finds
something: solution files, STEP or vendor meshes, host paths, private addresses,
key-like strings, or any string in the private denylist. The denylist (private
hostnames, the local model's ID, ...) is never in git: it is read from --denylist,
default ~/.config/cadbakeoff/export-denylist.txt, one string per line, and the
export refuses to run without it unless --no-denylist is given.
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_DENYLIST = os.path.expanduser("~/.config/cadbakeoff/export-denylist.txt")

# Paths (relative, '/'-separated) that the public snapshot leaves out.
WITHHELD = [
    (re.compile(r"^runs/[^/]+/[^/]+/source(/|$)"), "an agent's design source"),
    (re.compile(r"^runs/[^/]+/[^/]+/repair-\d+/changes\.diff$"), "a repair round's diff of the source"),
    (re.compile(r"^\.github/"), "the private repo's CI (the public repo has its own)"),
    (re.compile(r"^publish/public/"), "copied to the root instead"),
]
# What a public file may not contain or be.
FORBIDDEN_PATHS = [
    (re.compile(r"(^|/)source/"), "a source/ directory"),
    (re.compile(r"\.diff$"), "a diff"),
    (re.compile(r"\.(step|stp|sldprt|iges|igs)$", re.I), "vendor CAD"),
    (re.compile(r"mx-?106.*\.(stl|obj|3mf)$", re.I), "an MX-106R mesh"),
    (re.compile(r"(^|/)(transcript[^/]*\.jsonl|run(-repair-\d+)?\.json|\.env[^/]*)$"), "a run transcript, run.json or env file"),
]
ALLOWED_PATHS = {"cots/standins/servos/mx-106r_envelope.stl"}   # a box from the catalog's dimensions
FORBIDDEN_TEXT = [
    (re.compile(r"/Users/(?!<|name\b|\$|USER\b)[A-Za-z0-9_.-]+"), "a macOS home path"),
    (re.compile(r"/home/(?!<|user\b|runner\b|\$)[A-Za-z0-9_.-]+"), "a Linux home path"),
    (re.compile(r"/private/var/" r"folders/"), "a macOS temp path"),   # split so this file passes
    (re.compile(r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b"), "a private IP address"),
    # a host name, not an attribute (self.local, cls.internal)
    (re.compile(r"(?<![\w.])(?!(?:self|cls|this|os|np|sys|m|r|a)\.)[a-z0-9-]+\.(?:local|lan|internal|dml)\b", re.I),
     "a private hostname"),
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
                r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"), "a key-like string"),
]
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def tracked_tree(ref):
    """{path: bytes} of the files git tracks at REF."""
    blob = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", ref],
                          check=True, capture_output=True).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for m in tar.getmembers():
            if m.isfile():
                files[m.name] = tar.extractfile(m).read()
    return files


def withheld(path):
    return next((why for rx, why in WITHHELD if rx.search(path)), None)


def unlink_withheld(path, text, kept):
    """Markdown links to a withheld path keep their text, marked (withheld)."""
    base = os.path.dirname(path)

    def fix(m):
        target = m.group(2).split("#")[0]
        if re.match(r"[a-z]+:", target) or not target:
            return m.group(0)
        resolved = os.path.normpath(os.path.join(base, target)).replace(os.sep, "/")
        if resolved in kept or any(k.startswith(resolved.rstrip("/") + "/") for k in kept):
            return m.group(0)
        if withheld(resolved) or withheld(resolved + "/"):
            return f"{m.group(1)} (withheld)"
        return m.group(0)

    return LINK.sub(fix, text)


def leaks(files, denylist):
    found = []
    for path, data in sorted(files.items()):
        if path not in ALLOWED_PATHS:
            for rx, why in FORBIDDEN_PATHS:
                if rx.search(path):
                    found.append(f"{path}: {why}")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        for rx, why in FORBIDDEN_TEXT:
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                found.append(f"{path}:{line}: {why} ({m.group(0)[:40]})")
        low = text.lower()
        for s in denylist:
            if s.lower() in low:
                line = text.count("\n", 0, low.index(s.lower())) + 1
                found.append(f"{path}:{line}: a denylisted string")
    return found


def export(out, ref, denylist, force, pages_url=""):
    if os.path.exists(out) and os.listdir(out) and not force:
        sys.exit(f"{out} is not empty (--force replaces it, keeping a .git directory)")
    files = tracked_tree(ref)
    kept = {p: d for p, d in files.items() if not withheld(p)}
    # This repo's README is the design document; the public front page is publish/public/README.md.
    if "README.md" in kept:
        kept["DESIGN.md"] = kept.pop("README.md")
    public = os.path.join(ROOT, "publish", "public")
    for dirpath, _, names in os.walk(public):
        for n in names:
            src = os.path.join(dirpath, n)
            rel = os.path.relpath(src, public).replace(os.sep, "/")
            if f"publish/public/{rel}" in files:       # only what git tracks
                kept[rel] = files[f"publish/public/{rel}"]
    for p, d in list(kept.items()):
        if p.endswith(".md"):
            kept[p] = unlink_withheld(p, d.decode("utf-8"), kept).encode("utf-8")
    if "README.md" in kept:
        if not pages_url:
            sys.exit("the public README links to the dashboard: give --pages-url")
        kept["README.md"] = kept["README.md"].replace(b"DASHBOARD_URL", pages_url.encode())
    note = ("> **Public snapshot.** The agents' design source (`source/`) and repair diffs are held out "
            "of this repository; see [WITHHELD.md](../WITHHELD.md).\n\n")
    if "runs/README.md" in kept:
        kept["runs/README.md"] = note.encode() + kept["runs/README.md"]
    dropped = sorted({withheld(p) for p in files if withheld(p)})
    n_source = len({p.split("/source/")[0] for p in files if "/source/" in p and p.startswith("runs/")})
    kept["WITHHELD.md"] = (
        "# What this repository leaves out\n\n"
        "This is moving-parts, the public snapshot of the benchmark's private working repository, exported by "
        "`publish/export.py`. It has the tasks, the scorers, the harnesses, and every cohort's scores, "
        "findings, manifests, repair feedback and media. It does not have:\n\n"
        f"- **The agents' designs.** Each cell's `source/` ({n_source} cells at this export) and each repair "
        "round's `changes.diff` are held out, so the tasks stay usable as a benchmark: a published solution "
        "would be an answer key, and training data for the next model. The scores were made from them, and "
        "the findings describe each design in prose.\n"
        "- **ROBOTIS's MX-106R CAD.** It is not ours to redistribute. `cots/vendor/robotis/fetch_mx106r.py` "
        "downloads it from ROBOTIS and builds the stand-in (`--from-branch` reads a private copy and does "
        "not work here).\n"
        "- **Transcripts and run logs.** They stay with each cell on the machine that ran it.\n\n"
        "Links to held-out files keep their text and are marked *(withheld)*. Because the source is "
        "held out, the record regression (`scorers/regress_runs.py`) runs only in the working repository.\n"
    ).encode()
    found = leaks(kept, denylist)
    if found:
        print(f"export stopped: {len(found)} problem(s); nothing written", file=sys.stderr)
        for f in found[:60]:
            print("  " + f, file=sys.stderr)
        return 1
    if os.path.exists(out):
        for entry in os.listdir(out):
            if entry != ".git":
                p = os.path.join(out, entry)
                shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
    for p, d in kept.items():
        dest = os.path.join(out, p)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as fh:
            fh.write(d)
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", ref], capture_output=True, text=True).stdout.strip()
    print(f"exported {len(kept)} files from {ref} ({commit}) to {out}; left out {sum(1 for p in files if withheld(p))} "
          f"({'; '.join(dropped)}); {len(denylist)} denylist strings checked")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--denylist", default=DEFAULT_DENYLIST)
    ap.add_argument("--no-denylist", action="store_true", help="export without the private denylist (a test run)")
    ap.add_argument("--force", action="store_true", help="replace a non-empty OUT, keeping its .git")
    ap.add_argument("--pages-url", default="", help="the dashboard's URL, for the public README")
    a = ap.parse_args(argv)
    denylist = []
    if not a.no_denylist:
        if not os.path.exists(a.denylist):
            sys.exit(f"no denylist at {a.denylist}: one private string per line (hostnames, model IDs); "
                     "--no-denylist for a test export")
        denylist = [ln.strip() for ln in open(a.denylist) if ln.strip() and not ln.startswith("#")]
    return export(a.out, a.ref, denylist, a.force, a.pages_url)


if __name__ == "__main__":
    sys.exit(main())
