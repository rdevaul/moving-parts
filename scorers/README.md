# scorers/

Everything that turns a cell's workspace into a verdict. All of it is deterministic: the same
source, pins and checks file give the same score. Only the T4 simulation's timing figures depend
on the machine (see [Timing](#timing)).

## The tools

| Tool | Use |
|---|---|
| `score_cell.py` | The scorer. Copies the workspace, rebuilds `out/` twice from `build.sh`, checks determinism and the deliverables, runs every check in `tasks/checks/<tier>.json`, writes `score.json` and `score.txt` to `--evidence`. `--source-only` for a record kept without `out/` |
| `mesh_islands.py` | Watertightness, islands, inside-out shells, float32 collapse (yapCAD#121) |
| `mesh_face_probe.py`, `mesh_bore_probe.py` | Faces at a height (pockets, flat-on-bed) and bores along an axis (open, clear radius) |
| `bed_fit.py` | Each printed part against the build volume; a turn about Z is free |
| `kinematics_check.py` | `out/kinematics.json` against `cadbakeoff-kinematics/1` (structure only) |
| `kinematic_replay.py` | T4: replays `out/pour.json` through the agent's own kinematics. FK from the annotations, reach and pour, collisions (python-fcl), motor torque at the load case, tipping |
| `assembled_contacts.py` | T4, from `kinematic_replay.py`: each contact present in the assembled pose, intersected exactly as solids (manifold3d); fails an overlap thicker than 0.1 mm and over 1 mm³, except a bearing press fit up to 0.2 mm and inside a servo's horn region |
| `arm_sim.py` | T4: range of motion on the exact meshes (python-fcl), static loads over the workspace, dynamic loads and pour precision (MuJoCo) |
| `rom_required.py` | T4: the required range of motion (minimum joint ranges, the folded and top-pick poses), measured from the arm's geometry; called by `arm_sim.py` |
| `arm_sim_render.py` | T4 clips: plays an `arm_sim.py --record` run as video with each motor's torque. Media only, not scoring |
| `machinability.py` | T5: each machined part against its machining plan and the catalog's mill, tool kit and stock. Stock fit; each setup cut out of the stock by the agent's G-code or by standard toolpaths; the share of the surface that produces; machine time from the toolpaths. Needs numpy |
| `toolpaths.py` | T5, used by `machinability.py`: the standard toolpaths (roughing in levels, drilling, finishing) and the G-code interpreter, both as material removal on a height field |
| `dsl_unused_bindings.py` | Cuts defined but never applied. A diagnostic, not a gate |
| `feedback.py` | Turns `score.json` into the repair-round feedback ([`harnesses/README.md`](../harnesses/README.md#repair-rounds)) |
| `regress_runs.py` | Rebuilds and re-scores every committed record that does not say `regression: skip` (CI's `pilot-regression`) |
| `selftest.py` | Synthetic meshes with known verdicts for every analyser. Run it before scoring anything |

What each brief requirement maps to, and what is still unscored, is in
[`tasks/README.md`](../tasks/README.md#what-the-scorers-can-check-today).

## Scoring a cell

The scorer runs outside the sandbox, with the cell's own environment and renderer on `PATH`:

```bash
python3 scorers/selftest.py
PATH="CELL/env/bin:CELL/bin:$PATH" NUMBA_CACHE_DIR=CELL/numba-cache \
  CADBAKEOFF_SIM_PYTHON=~/.cache/cadbakeoff/simenv/bin/python \
  python3 scorers/score_cell.py CELL/workspace tasks/checks/T4.json --evidence CELL/evidence
```

- **One scorer per evidence directory.** Two scorers writing the same directory overwrite each
  other's files. A repair round's score goes to `CELL/evidence-repair-N`.
- **A T4 score takes about an hour.** Two clean builds (17 to 37 minutes each for the pilot 05
  designs), then the replay and the simulation (several minutes on a 200-body arm).

## The simulation environment

`CADBAKEOFF_SIM_PYTHON` names an interpreter for `kinematic_replay.py`, `arm_sim.py` and
`arm_sim_render.py`. Without it those checks report `error`. Keep it out of `/tmp`: macOS deletes
files there that have not been used for three days, which broke an environment in the middle of
scoring pilot 05.

```bash
python3 -m venv ~/.cache/cadbakeoff/simenv
~/.cache/cadbakeoff/simenv/bin/pip install numpy==2.5.5 python-fcl==0.7.0.11 mujoco==4.0.1 \
  manifold3d==4.0.0 imageio==2.38.2 imageio-ffmpeg==0.8.1 pillow==13.0.0 pyyaml==6.0.4
```

These are the versions pilot 05 was scored with, plus `manifold3d` (added 2026-12-20 for
`interference_assembled_pose`, an exact solid intersection; without it that check fails with
"needs manifold3d" and the others are unaffected).

## T4 records are re-scored by hand

CI's `pilot-regression` job rebuilds T0 records only. One T4 build is 17 to 37 minutes and several
GB of memory at 14 or more processes, and the scorer builds twice, which does not fit the 2-vCPU,
7 GB runner. Every T4 record says `regression: skip`. When a pin or the scorer changes, re-score
the T4 records locally:

```bash
python3 cots/vendor/robotis/fetch_mx106r.py --from-branch --standin   # once per checkout
V=~/.cache/cadbakeoff/pin-<commit>                # an environment at the pin under test
python3 -m venv $V && $V/bin/pip install numpy "$(python3 toolsets/pins.py pip yapcad)"
W=~/.cache/cadbakeoff/rescore/<run>/<cell>        # a scratch workspace: the source and cots/
mkdir -p $W && cp -R runs/<run>/<cell>/source/. $W/ && cp -R cots $W/cots
# a repaired cell: (cd $W && patch -p1 < $OLDPWD/runs/<run>/<cell>/repair-1/changes.diff)
PATH="$V/bin:$PWD/toolsets/render:$PATH" CADBAKEOFF_SIM_PYTHON=~/.cache/cadbakeoff/simenv/bin/python \
  python3 scorers/score_cell.py $W tasks/checks/T4.json --source-only --evidence $W-evidence
```

`regress_runs.py` makes the same scratch copy for the records it does not skip. The first-pass
`source/` of a repaired cell failed, so apply its `repair-N/changes.diff` before re-scoring it.

## Timing

Build times and the simulation's wall times are measured on whatever machine scores. Under load
they grow: pilot 05's repair scores ran at a load average of 14 to 28. Compare build times only
between scores taken on a quiet machine, and note the load in the record when it was not.

## CI

`.github/workflows/ci.yml`:

- **`checks`**, on every push and PR, and nightly: lint (`ruff --select F,E9`, excluding `runs/`),
  `toolsets/pins.py check`, the scorer and renderer self-tests, every prompt assembles with no
  TODO in its prompt text, the checks files and COTS catalog parse, and the committed COTS
  stand-ins match the catalog.
- **`pilot-regression`**, when a PR touches `scorers/`, `tasks/`, `toolsets/`, `cots/`, `runs/` or
  the workflow, on pushes to `main`, weekly, and by hand: per toolset, install it at its pin and run
  `regress_runs.py`. Every non-skipped record must still pass.

The repo is private on GitHub's free plan, which cannot make checks required. A red check on a PR
means "do not merge".
