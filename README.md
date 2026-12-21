# moving-parts

**A benchmark for coding agents that design whole mechanisms in code-CAD, scored by machine.**

An agent gets a written mechanical brief, a procedural CAD toolkit (build123d or yapCAD), a
catalogue of real parts and a time limit. It has to deliver source code that builds a printable,
moving assembly. The scorer then rebuilds that source from a clean copy and checks the result: the
meshes, the kinematics, and a MuJoCo simulation under load. "Looks plausible" is not a passing grade.

**[Results dashboard →](https://rdevaul.github.io/moving-parts/)**

![a T4 arm pouring in the scorer's simulation](runs/2026-11-21-pilot-T4-02/media/yapcad-pour.gif)

## Why another CAD benchmark

Most CAD benchmarks score the creation or editing of single parts, and frontier models already do
well on them. A part is not a machine. We know of no other benchmark that scores the design of a
whole mechanism: parts that can be manufactured, joints that move, and actuators that carry the
load, checked by rebuilding the design from source and simulating it. Every design is specified for
a desktop 3D printer and catalogue parts, so a result can be checked by building it.

## The final exam: T4

The agent designs a six-axis, KUKA-style arm with a gripper, driven by Dynamixel MX-106R servos,
from printable PETG parts and catalogue hardware, in five hours. To pass, the arm must:

- **build:** the source compiles, rebuilds byte-identically, and every printed part is a single
  watertight solid that fits the bed and lies flat on it;
- **move:** the kinematic model replays without collisions, within its joint limits, through the
  brief's required range of motion;
- **carry:** hold 1 kg at 750 mm within 80% of the servos' stall torque, and weigh at most 10 kg;
- **pour:** grasp a full 500 ml bottle, carry it to a cup and pour into it at a speed the servos can
  reach, with no tipping and within 28 mm of the cup.

A design that fails gets **one repair round**: the scorer's report comes back to the agent, the way a
CI failure comes back to an engineer. The first pass is the headline result.

## What is compared

- **Model:** Claude Opus 5.5 in every cohort so far: one model first, as the baseline. Other
  frontier models, and open-weight models that run on desktop hardware, follow, measured against it.
- **Harnesses:** the agent runtime, on the same model. Claude Code and
  [xshell](https://github.com/rdevaul/xshell), a model-agnostic reference harness.
- **Toolsets:** [build123d](https://github.com/gumyr/build123d) and
  [yapCAD](https://github.com/rdevaul/yapCAD).

Two harnesses and two toolsets, to test the premise first: with the model held fixed, do these
choices measurably change the result? xshell and yapCAD are both the maintainer's projects; the
tasks, scorers, pins and every score are here, so the comparison can be checked
([`DESIGN.md`](DESIGN.md#fairness--contamination-controls)).

A **cohort** is three reps of each harness at one set of pins: model, harness, toolset, prompt and
scorer. Results from different pins are never pooled. The dashboard shows every cohort;
[`runs/README.md`](runs/README.md) lists every run, pilots included.

## What we have found so far

From cohorts v2 and v3: 18 cells, three reps of each harness per cohort.

1. **The harness changes the cost, not the outcome.** With the same model, each harness passed 8
   of its 9 cells after repair. xshell's median cost per cell was 1.5× to 4.3× lower than Claude
   Code's in each cohort, and its repair rounds cost $0.38 to $1.29, against $2.13 to $14.74. (The
   two harnesses count cost differently; the dashboard says how.)
2. **Almost no design passes the first time.** 2 of 18 first passes met every check; 16 of 18 passed
   after one round with the scorer's report.
3. **The toolset may matter too.** Every build123d first pass scored 12 or 13 of 13 checks; the
   yapCAD ones in the same cohort scored 9 to 12, and their repairs cost more. Three reps make this
   a hint, not a result, and models have seen far more build123d code than yapCAD.
4. **Passing is not yet buildable.** After the cohorts, we found parts modelled into each other in
   8 of the 18 final designs: gear teeth cut into each other, screws across joints. The scorer
   allowed it then; from cohort v4 it does not. Each cohort's page says what we found.

## What is in this repository

| Path | What |
|---|---|
| [`tasks/`](tasks/) | The briefs, the toolset preambles, and the checks each tier is scored against |
| [`scorers/`](scorers/) | Every scorer: mesh gates, kinematic replay, the MuJoCo arm simulation, pour precision, repair feedback |
| [`harnesses/`](harnesses/) | Running a cell: setup, isolation (sandboxed shell, no network), limits, repair rounds |
| [`cots/`](cots/) | The parts catalogue and the stand-in meshes the agent assembles with |
| [`toolsets/`](toolsets/) | Toolset pins and the renderer agents use to look at their work |
| [`runs/`](runs/) | Every run's record: manifest, findings, scores, repair feedback and media |
| [`publish/`](publish/) | The dashboard builder and the export that produces this snapshot |
| [`DESIGN.md`](DESIGN.md) | The full design: the hypothesis, the test ladder, the scoring stages, fairness and contamination controls |

**The agents' designs are held out.** This snapshot has every score, but not the source that
produced it, so that the tasks stay usable as a benchmark. [`WITHHELD.md`](WITHHELD.md) lists what
is left out and why.

## Running a cell

See [`harnesses/README.md`](harnesses/README.md). In short:

```bash
python3 cots/vendor/robotis/fetch_mx106r.py --standin           # the MX-106R model, from ROBOTIS
python3 harnesses/setup_cell.py T4 build123d ~/cells/demo/claude-code_build123d
harnesses/claude-code/run_cell.sh ~/cells/demo/claude-code_build123d
python3 scorers/score_cell.py ~/cells/demo/claude-code_build123d/workspace tasks/checks/T4.json
```

`harnesses/run_cohort.sh` runs a whole cohort, with probes, scoring and repair rounds.

## License

MIT; see [`LICENSE`](LICENSE). ROBOTIS's MX-106R CAD is not redistributed here.
