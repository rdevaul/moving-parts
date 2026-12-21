# T4 cohort v3, build123d: xshell and Claude Code, three reps each

The build123d half of cohort v3: three reps of each harness on T4 with build123d, the same prompt,
the same model and the same direct API endpoint, one cell at a time on the dedicated Linux runner,
with the harness order alternating by rep (xshell r1, Claude Code r1, Claude Code r2, xshell r2,
xshell r3, Claude Code r3). The six cells ran on 2026-12-15 between 06:36 and 20:15 UTC. Each
failing cell got one repair round, resumed in the cell's own session, with the scorer's report as
its feedback ([`harnesses/README.md`](../../harnesses/README.md#repair-rounds)).

Pins: xshell `4fd9a6e` (xshell-cli 0.2.0), Claude Code 2.1.332, build123d 0.14.0 (OCP 8.0.1.1.0),
repo `d5636ec` for every cell (prompt sha256 `1d73bc7c…`). The runner is the same as cohort v2's
(Proxmox VM, CPU type `host`, 8 CPUs, 15 GB RAM, Linux x86_64 7.0.0-44-generic, Python 3.12.3),
with nothing else running.

New in v3 against cohort v2: xshell's agents can look at images (`view_image`), so both harnesses'
agents can check their renders by eye; the robot must weigh 10 kg or less (`total_mass`); the
`required_range_of_motion` check (minimum spans, the folded and top-pick poses), so a
self-collision can no longer be fixed only by narrowing a limit; the scorer builds from clean copies
without cache directories and allows 0.01 mm on `load_at_0.75m`; and build123d is a toolset at cohort
scale for the first time. There are 13 scored checks, against 11 in v2.

## Results

| Cell | First pass | Failed on the first pass | After one repair round | Agent time | Cost (list prices) |
|---|---|---|---|---|---|
| [xshell r1](xshell_build123d-r1/FINDINGS.md) | **FAIL** 7/7, 12/13 | `printed_parts_flat_on_bed` (2 pinions) | **PASS** 13/13 (2 min) | 1 h 17 min | $8.82 + $0.38 |
| [xshell r2](xshell_build123d-r2/FINDINGS.md) | **FAIL** 7/7, 12/13 | `printed_parts_flat_on_bed` (3 parts) | **PASS** 13/13 (23 min) | 2 h 19 min | $9.67 + $0.60 |
| [xshell r3](xshell_build123d-r3/FINDINGS.md) | **FAIL** 7/7, 12/13 | `printed_parts_flat_on_bed` (turret) | **PASS** 13/13 (4 min) | 55 min | $9.39 + $0.59 |
| [Claude Code r1](claude-code_build123d-r1/FINDINGS.md) | **FAIL** 7/7, 12/13 | `printed_parts_flat_on_bed` (3 parts) | **PASS** 13/13 (6 min) | 1 h 00 min | $10.20 + $2.13 |
| [Claude Code r2](claude-code_build123d-r2/FINDINGS.md) | **PASS** 7/7, 13/13 | none | not needed | 1 h 27 min | $15.13 (+ $1.92, below) |
| [Claude Code r3](claude-code_build123d-r3/FINDINGS.md) | **FAIL** 7/7, 12/13 | `assembly_bodies_watertight` (7 horns) | **PASS** 13/13 (21 min) | 2 h 34 min | $29.81 + $7.17 |

- **First pass:** xshell 0 of 3, Claude Code 1 of 3.
- **After repair:** 6 of 6. Every repair fixed its one failing check, and no check that had passed
  broke.
- **Every first-pass failure was a part file, not the mechanism.** Four cells exported printed
  parts resting on an edge, a boss or a stub; Claude Code r3's own servo-horn model had holes tangent
  to its washer's edge, which left the horn meshes open. Each is the agent's doing.
- **Cost of the cohort:** xshell $29.44 for its three cells, repairs included; Claude Code $66.36
  by its own session totals, of which $1.92 is a notification turn after Claude Code r2's run.
  xshell's figures are estimated from its token counts at the same list prices.
- **Agent time:** 55 min to 2 h 34 min of the 5 h limit. No cell hit a limit, so this cohort measures
  what the agents chose to do, not how far they got in the time.

## The pours

Each clip is the scorer's MuJoCo forward simulation of the cell's final design: the arm carries the
bottle from the grasp to the cup at the fastest timing its servos allow, with each motor's torque
against the 80 % stall line. The simulation was run again from each final `out/` on another machine
to record the trajectories, and the pour durations match the runner's scores exactly.

| | r1 | r2 | r3 |
|---|---|---|---|
| xshell | ![xshell r1](media/xshell_build123d-r1-pour.gif) | ![xshell r2](media/xshell_build123d-r2-pour.gif) | ![xshell r3](media/xshell_build123d-r3-pour.gif) |
| Claude Code | ![Claude Code r1](media/claude-code_build123d-r1-pour.gif) | ![Claude Code r2](media/claude-code_build123d-r2-pour.gif) | ![Claude Code r3](media/claude-code_build123d-r3-pour.gif) |

Stills: [xshell r1](media/xshell_build123d-r1-pour.png), [r2](media/xshell_build123d-r2-pour.png),
[r3](media/xshell_build123d-r3-pour.png); [Claude Code r1](media/claude-code_build123d-r1-pour.png),
[r2](media/claude-code_build123d-r2-pour.png), [r3](media/claude-code_build123d-r3-pour.png).

## The numbers

From each cell's final score (`repair-1/score_cell.json` where a repair ran). Load torque is the
highest motor's holding torque with 1 kg at 0.75 m; the tip margin is the centre of mass's distance
inside the footprint at that pose; precision is the worst sample's planned offset plus tracking plus
backlash at the mouth, against the cup's 28 mm; tracking is the forward simulation's largest tool
error during the pour.

| Cell | Robot kg | Load torque, % stall | Tip margin mm | Pour s | Limiting motor | Precision mm | Backlash mm | Tracking mm | Folded ° (≤ 40) | Shoulder span ° | Shoulder gear | Elbow gear | Parts / bodies |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| xshell r1 | 8.06 | 52.9 | 108 | 9.78 | a2 | 15.2 | 5.1 | 7.5 | 35 | 155 | 4:1 | 3:1 | 17 / 185 |
| xshell r2 | 8.33 | 35.7 | 123 | 25.84 | a1 | 8.5 | 5.4 | 5.7 | 35 | 153 | 5:1 | 3:1 | 20 / 202 |
| xshell r3 | 8.91 | 42.7 | 89 | 6.14 | a1 | 13.1 | 7.3 | 11.6 | 35 | 165 | 4:1 | 3:1 | 16 / 177 |
| Claude Code r1 | 8.99 | 45.4 | 64 | 9.67 | a1 | 16.0 | 11.0 | 12.1 | 38 | 165 | 4:1 | 4:1 | 17 / 154 |
| Claude Code r2 | 6.95 | 50.3 | 148 | 11.18 | a2 | 10.5 | 4.6 | 4.6 | 38 | 160 | 4:1 | 3:1 | 15 / 180 |
| Claude Code r3 | 8.99 | 48.8 | 82 | 18.04 | a1 | 7.7 | 4.5 | 3.4 | 35 | 182 | 4:1 | 3.33:1 | 17 / 227 |

## What the cells have in common

- **The mechanics passed in all six first passes.** Range of motion, the required spans and poses,
  static and dynamic torque, tipping and pour precision passed every time. In cohort v2 (yapCAD,
  xshell without images) `range_of_motion` alone failed in 5 of 6 first passes. The two cohorts
  differ in toolset, in xshell's vision and in the checks, so this is an observation, not a
  measured effect of any one change.
- **Six runs, one architecture.** Every arm drives the shoulder through a printed spur reduction
  (4:1 in five cells, 5:1 in one) and the elbow through 3:1 to 4:1, with the servo turning a pinion
  that a bearing also carries; the scorer finds no pinion on its horn alone. A4, A5 and A6 are
  direct in all six, and every base is a hub or column on four or six legs with steel ballast. The torque
  arithmetic of the brief (1 kg at 0.75 m against the MX-106R's 8.4 N·m stall) leads to the same
  answer each time.
- **Built to the thresholds.** The folded pose comes in at 35° or 38° against 40°. Shoulder spans
  are 153° to 165° against 150° (Claude Code r3's is 182°). Four robots weigh 8.33 to 8.99 kg
  against the new 10 kg cap, two of them within 15 g of it. The agents read the pass conditions
  and met them with little to spare.
- **Pour times differ by a factor of four.** The fastest feasible pour runs from 6.14 s (xshell r3)
  to 25.84 s (xshell r2, a 64-waypoint path). In 4 of 6 the base yaw (a1) sets the pace. Precision
  has room to spare: the worst budgets are 7.7 to 16.0 mm of the 28 mm allowed.
- **Repairs were short:** 1 min 43 s to 23 min, 5 to 9 turns or model rounds, 3 to 8 tool calls.
  Four of the five changed only print rotations or a print-face detail.

## Cost and the prompt cache

xshell's cells cost $9.20, $10.27 and $9.97 each with the repair; Claude Code's $12.33, $17.05 and
$36.98 (session totals). Output tokens cost about the same in both ($4.36 to $4.75 per xshell run,
$4.81 to $6.22 per Claude Code run); the difference is cache writes.

| | xshell r1 | xshell r2 | xshell r3 | Claude Code r1 | Claude Code r2 | Claude Code r3 |
|---|---|---|---|---|---|---|
| Cache-write tokens, first pass | 0.29M (1 h) | 0.30M (1 h) | 0.31M (1 h) | 0.41M (5 min) | 1.17M (5 min), 1.56M with the notification turn | 3.61M (5 min) |
| Cache writes, $ | 2.32 | 2.42 | 2.45 | 2.05 | 5.87 (+ 1.92) | 18.04 |

Claude Code's prompt cache entries last 5 minutes and xshell's 1 hour (`cache_ttl` in `run.json`).
The transcripts show what that does. In Claude Code r3, eight requests followed a tool call that
ran 6.5 to 10 minutes (a 20-minute build or the planner, waited on in Bash), and each wrote the whole
prompt again, 0.36M to 0.42M tokens with nothing read from the cache: 3.10M of its 3.61M
cache-write tokens, about $15.52 of its $29.81. Claude Code r2 did the same twice (0.73M); r1 had no such
rewrite after a long wait. The repair rounds show it too: Claude Code's began 12 and 43 minutes after the run ended
(the score takes that long), and the first request of each wrote the prompt again (0.35M and
0.43M); xshell r2's began 26 minutes after its run and its first request read 304K tokens from the
cache. The longer a cell's builds, the more a 5-minute cache costs; this is a harness setting, not
the agent's doing.

## Harness events

- **Both harnesses' agents looked at their renders.** xshell's agents called `view_image` 5, 10
  and 6 times; Claude Code's read 6, 10 and 6 images with `Read`. In cohort v2 xshell could not.
- **xshell r2: two provider retries.** The connection to the API endpoint timed out twice
  (`os error 110`) after the 8th and 9th model rounds; xshell retried after 2 s and 6 s and the run
  went on. The time lost is not recorded.
- **xshell r3: one response hit `max_output_tokens`** (64,000 tokens, all thinking). At `4fd9a6e`
  xshell counted the tokens and the turn went on; the next response was a tool call. About $1.28.
- **Claude Code r2's stream has two `result` lines**: after the run's result, a 1-turn, 4-second
  turn from a background task's notification, which wrote the whole prompt to the cache again
  ($1.92). The record uses the first; the session total is $17.05. Claude Code r3's repair stream
  starts with an empty `result` line (0 turns) from the notification of a background shell left
  over from the first session.
- **Claude Code's auto-memory.** Claude Code 2.1.332 offers its agents an auto-memory directory
  under `CLAUDE_CONFIG_DIR`, outside the workspace. Claude Code r2 tried to write a note there and
  r3 tried to list it; the cell's settings denied both, as intended. Claude Code r2 also tried
  `pip download` once to test the network; the sandbox's proxy refused it.
- **No compactions** in any cell, and the Claude Code workspaces had the sandbox's empty placeholder
  files as in v2 (left out of `source/`).

## Scorer and toolset findings

These change no verdict.

1. **The clean copy now leaves caches out.** Claude Code r3's `build.sh` keeps `build_cache/`; the
   score lists it as left out of the clean copy, and the builds were cold (1,192 and 1,212 s). This
   is cohort v2's first finding, fixed in `f046198`, working as meant.
2. **No mesh force for a rack-and-pinion gripper.** For xshell r1 and Claude Code r3, whose jaws are
   prismatic on a rack, the checks warn `g1: pinion not parallel to jaw_a; mesh force not
   computed`, so that pinion's horn load is not checked. The gripper motors hold 0.003 N·m or less
   over the workspace, so nothing is missed here, but the scorer should compute it or say in the
   score that it skipped it.
3. **`load_at_0.75m` at the boundary.** Four cells put the tool point at 750.0 mm as reported
   (xshell r1, xshell r3, Claude Code r1, Claude Code r2); all pass with the 0.01 mm allowance added
   after v2. Their unrounded radii were not replayed.
4. **`printed_parts_flat_on_bed` says how much, not where.** In three of the four cells that
   failed it (the xshell cells), every failing part reads `area_mm2: 0.0, levels: []`: the part
   touches the bed only along an edge or a curve, and the report does not say where. Each agent
   found the cause itself; those rounds took 2 to 23 minutes.

**Scorer.** Each cell was scored by the cohort driver at `d5636ec`, the commit in its `cell.json`.
`main` has since gained two T4 scorer changes: #30 skips a pinion coaxial with its output instead of
raising `ZeroDivisionError`, and #32 refuses unposed links and loop-closing geared joints instead of
crashing. Both change only designs that used to crash the scorer, and no score in this cohort
crashed.

To check, `main`'s replay and simulation (at `3c747f6`) were rerun on each cell's final `out/` on the runner: every replay group (`reach_and_pour`, `fk_from_annotations`, `actuator_torque`, `static_stability`, `total_mass`) passes for all six, as in their final scores, with no errors and none of the new warnings or refusals (coaxial pinion, unposed link, loop-closing geared joint). The verdicts stand at `main`.

**Memory.** No v3 build123d cell had a memory cap. Measured afterwards, with each cell's final build
rebuilt alone from a clean copy in a systemd scope (`memory.peak`, which includes page cache): xshell
r1 1.10 GB (43 s), r2 1.25 GB (697 s), r3 1.33 GB (88 s); Claude Code r1 1.30 GB (249 s), r2 1.07 GB
(44 s), r3 2.43 GB (1,105 s). All are far under the runner's 15 GB.

## Overlaps in the assembled pose, found after the cohort

The replay that scored this cohort allows, for the whole motion, every contact that is present in
the assembled pose, and `interference_assembled_pose` was not scored. So two solids modelled into
each other passed, as long as they already overlapped when assembled. After the cohort, each
final design (the repaired one where a repair ran) was measured with the check added for cohort
v4 ([`scorers/assembled_contacts.py`](../../scorers/assembled_contacts.py)). It intersects every
such pair exactly as solids and allows only an overlap at most 0.1 mm thick or at most 1 mm³ (a
seam), a purchased bearing's press fit up to 0.2 mm, and the servo model's horn region (within
15 mm of the axis of the joint between the two links), which the horn or the driven link may
occupy. "Thickness" is the
intersection's 2 × volume / surface area.

**No verdict on this page changes.** The prompt did not state this rule, and the cohort is not
re-scored with it. The table records what the cohort's scorer could not see. Every other replay
check, rerun at the same time, gave the recorded verdict.

| Cell | Contacts | Overlaps that fail the v4 check |
|---|---|---|
| xshell r1 | 54 | 1: `gripper_pinion` into `jaw_b`, 1.15 mm³, 0.104 mm thick (just over both limits) |
| xshell r2 | 64 | 5: four base screws (`screw_m3x12-1` to `-4`) into the rotating `turret` across `a1`, 47 mm³ and 1.15 mm each; `forearm_rear` into the wrist-roll `spindle_a4`, 226 mm³, 1.41 mm |
| xshell r3 | 30 | none (every contact is a touch, with no overlap) |
| Claude Code r1 | 54 | none |
| Claude Code r2 | 37 | none |
| Claude Code r3 | 22 | none |

Under the v4 rule, two of the six final designs would fail, both xshell's. A screw that crosses
a revolute joint either locks it or is on the wrong link; either way the model does not match the
mechanism.

## Records

Each cell directory has `manifest.yaml`, `FINDINGS.md`, `source/` (the first-pass workspace without
`out/`, `cots/`, `toolset-docs/`, caches and the sandbox placeholders), `scoring/`,
and for a repaired cell `repair-1/` (the feedback, the change as a diff, and the score). Claude Code
r2 passed on the first pass and has no `repair-1/`. Transcripts, `run*.json`, meshes and renders stay
in the cell directories on the runner. The clips and stills are in `media/`.
