#!/usr/bin/env python3
"""Self-test for publish/: the export's leak checks and link rewriting, and a dashboard build."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "dashboard"))
import export  # noqa: E402
import build  # noqa: E402

FAIL = []


def expect(name, cond, detail=""):
    print(f"[{'ok' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAIL.append(name)


home = "/Us" + "ers/alice/x"   # split, so this file passes its own checks
planted = {
    "runs/r/c/source/build.sh": b"x",
    "runs/r/c/repair-1/changes.diff": b"x",
    "cots/vendor/MX-106R.stp": b"x",
    "cots/mx106r.stl": b"x",
    "notes.md": " ".join(["see", home, "and", "192.168" + ".1.4", "and", "runner" + ".local,",
                          "key", "sk-" + "ant-abcdefghijklmnop,", "and Secret-Host"]).encode(),
    "ok.py": b"self.local = 1\nos.path.join('/Users/<name>')\n",
    "cots/standins/servos/mx-106r_envelope.stl": b"box",
}
found = export.leaks(planted, ["secret-host"])
for path, why in [("runs/r/c/source/build.sh", "source"), ("runs/r/c/repair-1/changes.diff", "diff"),
                  ("cots/vendor/MX-106R.stp", "vendor CAD"), ("cots/mx106r.stl", "MX-106R mesh")]:
    expect(f"export refuses {why}", any(f.startswith(path + ":") for f in found), str(found))
for why in ("macOS home path", "private IP", "private hostname", "key-like", "denylisted"):
    expect(f"export refuses a {why}", any(why in f for f in found), str(found))
expect("export allows code attributes, placeholders and the envelope stand-in",
       not any(f.startswith(("ok.py", "cots/standins")) for f in found), str(found))

kept = {"runs/r/c/FINDINGS.md": b"", "runs/r/c/scoring/score_cell.json": b""}
text = "[the source](source/build.sh), [the diff](repair-1/changes.diff), [score](scoring/score_cell.json), [x](https://e.com/source/)"
out = export.unlink_withheld("runs/r/c/FINDINGS.md", text, kept)
expect("links to withheld files keep their text, marked", out.startswith("the source (withheld), the diff (withheld), [score]"), out)
expect("links to kept files and URLs are left alone", "[score](scoring/score_cell.json)" in out and "(https://e.com/source/)" in out, out)

with tempfile.TemporaryDirectory() as td:
    data = build.build(os.path.dirname(HERE), td, "")
    cells = [x for c in data["cohorts"] for x in c["cells"]]
    expect("dashboard builds from every listed cohort", data["cohorts"] and cells and os.path.exists(os.path.join(td, "index.html")))
    expect("dashboard cells have verdicts and costs",
           all(x["first"]["verdict"] in ("pass", "fail") and x["agent"]["cost_usd"] is not None for x in cells))

print(f"{len(FAIL)} FAILURES" + (f": {FAIL}" if FAIL else ""))
sys.exit(1 if FAIL else 0)
