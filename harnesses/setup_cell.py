#!/usr/bin/env python3
"""Build a cell directory: an isolated workspace for one (tier, toolset) run.

  python3 harnesses/setup_cell.py T4 yapcad CELL_DIR [--gpu]

CELL_DIR must be outside this repo (the agent must not see briefs, scorers
or earlier runs). It gets:

  env/              venv with the toolset at its pin (toolsets/pins.json), numpy;
                    reused if it already holds the pinned commit
  bin/              cadbakeoff-render (the neutral renderer)
  numba-cache/      prewarmed compiled-kernel cache (yapCAD [fast]); read-only to the agent
  workspace/        the agent's working directory:
                      cots/                  reference data (incl. the MX-106R stand-in)
                      toolset-docs/<ts>/     the toolset's docs/ and examples/ at the pin
                                             (yapCAD from YAPCAD_REPO; build123d from a bare
                                             clone, BUILD123D_REPO, at the pinned tag)
  prompt.md         the exact prompt (tasks/assemble.py), and prompt.sha256
  cell.json         provenance: pins, prompt sha, platform, pip freeze

The MX-106R stand-in must exist first:
  python3 cots/vendor/robotis/fetch_mx106r.py --from-branch --standin
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "toolsets"))
import pins  # noqa: E402


def run(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def env_python(env):
    return os.path.join(env, "bin", "python3")


def build_env(env: str, toolset: str, gpu: bool) -> None:
    spec = pins.pins()[toolset]
    if os.path.exists(env_python(env)):
        if toolset == "yapcad":
            out = subprocess.run([env_python(env), "-m", "pip", "freeze"], capture_output=True, text=True).stdout
            if spec["commit"] in out:
                print(f"env {env}: already at {spec['commit'][:7]}")
                return
        raise SystemExit(f"{env} exists but is not at the pin; delete it or pass another --env")
    run([sys.executable, "-m", "venv", env])
    py = env_python(env)
    run([py, "-m", "pip", "install", "-q", "--upgrade", "pip"])
    reqs = ["numpy"] + pins.pip_reqs(toolset) + (["wgpu>=0.19"] if gpu else [])
    run([py, "-m", "pip", "install", "-q", *reqs])


def prewarm_numba(env: str, cache: str) -> None:
    """Compile yapCAD's numba kernels once, outside the sandbox, so the agent's
    first build does not pay for it (the cache dir is read-only to the agent)."""
    os.makedirs(cache, exist_ok=True)
    code = ("import warnings; warnings.filterwarnings('ignore')\n"
            "from yapcad.dsl import compile_and_run\n"
            "src='module w\\ncommand P() -> solid:\\n    emit difference(box(10.0,10.0,10.0), cylinder(2.0, 20.0))\\n'\n"
            "r=compile_and_run(src,'P',{},representation='sdf')\n"
            "print('prewarm', r.success)\n")
    run([env_python(env), "-c", code], env={**os.environ, "NUMBA_CACHE_DIR": cache})


def toolset_docs(toolset: str, dest: str) -> dict:
    """docs/ and examples/ from the toolset's own repository, at the pin."""
    os.makedirs(dest, exist_ok=True)
    if toolset == "yapcad":
        src = os.environ.get("YAPCAD_REPO", os.path.expanduser("~/Projects/yapCAD"))
        commit = pins.pins()["yapcad"]["commit"]
    elif toolset == "build123d":
        # a bare clone outside ~/Projects, fetched once; the tag is the pinned release
        src = os.environ.get("BUILD123D_REPO", os.path.expanduser("~/.cache/cadbakeoff/build123d.git"))
        if not os.path.exists(src):
            run(["git", "clone", "--bare", "--filter=blob:none", "https://github.com/gumyr/build123d", src])
        tag = "v" + pins.pins()["build123d"]["version"]
        commit = subprocess.run(["git", "-C", src, "rev-parse", tag + "^{commit}"], check=True,
                                capture_output=True, text=True).stdout.strip()
    else:
        raise SystemExit(f"toolset-docs for {toolset!r}: not implemented yet")
    run(["git", "-C", src, "cat-file", "-e", commit + "^{commit}"])
    archive = subprocess.run(["git", "-C", src, "archive", commit, "docs", "examples"],
                             check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", dest], input=archive, check=True)
    return {"source": src, "commit": commit}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tier")
    ap.add_argument("toolset")
    ap.add_argument("cell_dir")
    ap.add_argument("--env", help="venv to create or reuse (default CELL_DIR/env)")
    ap.add_argument("--gpu", action="store_true", help="also install wgpu (yapCAD previews only)")
    a = ap.parse_args()

    cell = os.path.abspath(a.cell_dir)
    if os.path.commonpath([cell, REPO]) == REPO:
        raise SystemExit("CELL_DIR must be outside the repo")
    ws = os.path.join(cell, "workspace")
    if os.path.exists(ws):
        raise SystemExit(f"{ws} exists; a cell is built once")
    standin = os.path.join(REPO, "cots", "standins", "servos", "mx-106r.stl")
    if not os.path.exists(standin):
        raise SystemExit("MX-106R stand-in missing: run cots/vendor/robotis/fetch_mx106r.py --from-branch --standin")
    os.makedirs(cell, exist_ok=True)

    env = os.path.abspath(a.env or os.path.join(cell, "env"))
    build_env(env, a.toolset, a.gpu)
    cache = os.path.join(cell, "numba-cache")
    if a.toolset == "yapcad":
        prewarm_numba(env, cache)

    bindir = os.path.join(cell, "bin")
    os.makedirs(bindir, exist_ok=True)
    for f in ("cadbakeoff-render", "cadbakeoff_render.py"):
        shutil.copy2(os.path.join(REPO, "toolsets", "render", f), bindir)

    os.makedirs(ws)
    shutil.copytree(os.path.join(REPO, "cots"), os.path.join(ws, "cots"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.stp", "*.step", "*.zip"))
    docs = toolset_docs(a.toolset, os.path.join(ws, "toolset-docs", a.toolset))

    prompt = subprocess.run([sys.executable, os.path.join(REPO, "tasks", "assemble.py"), a.tier, a.toolset],
                            check=True, capture_output=True, text=True).stdout
    with open(os.path.join(cell, "prompt.md"), "w", encoding="utf-8") as fh:
        fh.write(prompt)
    sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    with open(os.path.join(cell, "prompt.sha256"), "w") as fh:
        fh.write(sha + "\n")

    freeze = subprocess.run([env_python(env), "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    repo_commit = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", REPO, "status", "--porcelain"], capture_output=True, text=True).stdout.strip())
    info = {"tier": a.tier, "toolset": a.toolset, "prompt_sha256": sha,
            "repo_commit": repo_commit, "repo_dirty": dirty,
            "pin": pins.pins()[a.toolset], "toolset_docs": docs, "env": env,
            "env_python": subprocess.run([env_python(env), "--version"], capture_output=True, text=True).stdout.strip(),
            "platform": f"{platform.system()} {platform.machine()} {platform.mac_ver()[0] or platform.release()}",
            "pip_freeze": freeze.splitlines()}
    with open(os.path.join(cell, "cell.json"), "w") as fh:
        json.dump(info, fh, indent=2)
    print(f"cell ready: {cell}\n  prompt sha256 {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
