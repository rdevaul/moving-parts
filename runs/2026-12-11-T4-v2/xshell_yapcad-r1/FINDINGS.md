# Cohort v2 (2026-12-11-T4-v2), xshell + yapCAD, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 10 of 11 scored checks
pass. The one failure is the agent's doing, not the harness's:

- `range_of_motion`: a5 (wrist pitch) is declared to ±112°, but swept alone from the load pose the
  wrist hits `forearm_roll` at +52°. The self-collision-free range is −123° to 51°. The agent's own
  checker (`src/check.py`) swept every joint to its limits and found nothing, because it exempted
  every pair that touches in the assembled pose, and `forearm_roll` and `wrist` touch through the
  hub and bearing. The other six joints' declared limits are free of self-collision. A2 and A3 can
  reach the table within their limits, which the check reports but does not fail.

## The design

- Six axes plus a one-DOF gripper. A2 is driven 4:1 (16 T pinion, 64 T, module 2.5) and A3 2.5:1
  (16 T, 40 T, module 2); both servos run in multi-turn mode. A1, A4, A5, A6 and the gripper are
  direct, and jaw B is geared 1:1 to jaw A. Every servo joint uses the same module: the servo on a
  12 mm plate, a 6806 bearing concentric with the horn, and the child's 30 mm hub bolted to the
  horn, so no horn carries the bending or gear-mesh loads.
- Shoulder at z = 256, elbow at z = 576, tool point at (431.5, −38.5, 576) in the assembled pose.
  At the load pose the tool point is 752.5 mm from the A1 axis.
- A hub on six 290 mm solid printed legs and a printed counterweight on the turret. 13 printed
  part files and 122 assembly bodies. The scorer measures the system at 8.47 kg.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 47.3 % of stall at worst (A2 motor 3.97 N·m, A3 2.95, A5 1.76); 151.3 mm stability margin |
| 1 kg over the workspace (421 poses) | the A2 motor peaks at 47.3 % of stall, at the load pose |
| Pour | tilts to 115°, no collisions; peak at the A2 motor, 24.1 % of stall |
| Pour, dynamic | 12.34 s at the fastest feasible timing; A1 limits the pace at 0.794 utilisation |
| Pour precision | worst budget 10.03 mm of 28 (3.05 planned, 2.35 tracking, 4.64 backlash); A2, A3, A5 loaded, the rest slack |
| Range of motion | a5's declared upper limit is past wrist collision; the rest are free |
| One build | 175 s; two rebuilds and the shipped `out/` are byte-identical over 162 files |

The agent's hand estimates in `NOTES.md` were close: 47 % for A2, a stability margin of about
135 mm, and a pour-precision budget "under 10 mm". It did not have the scorer's simulation.

## The run

- 1 h 01 min of the 5 h limit, 88 model rounds, 99 tool calls (`run_shell` 77, `write_file` 9,
  `job_output` 8, `read_file` 4, `edit_file` 1). No compactions and no provider retries. About
  $10.74 at list prices (output $4.18, cache writes $2.76, cache reads $3.80).
- xshell at `8c928af`. No harness problem cost the agent time that we could find. The notes say
  it checked the renders only by pixel statistics, not by viewing them.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
resume mode: the same session continued with the scorer's report
([`repair-1/feedback.md`](repair-1/feedback.md)). It took 16 min (967 s), 10 model rounds and
10 tool calls (`run_shell` 9, `job_output` 1). Cost about $0.96 at list prices (6.5K output tokens,
3.55M cache reads, 15K 1-hour cache writes). The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Cause.** The agent found that behind the A5 axis the wrist's inner wall and bottom plate
  reached about 64 mm from the axis, while the `forearm_roll` fork starts 62 mm from it. It also
  found that its checker had exempted the pair.
- **Geometry.** Everything on the wrist behind the A5 axis is trimmed to a 56 mm radius about the
  axis, as a DSL cut (a box minus a cylinder) in `src/design.py` and `src/arm.dsl`. This is a
  geometry change, not only a limit change.
- **Limit.** a5 is now −112° to 95°. The scorer finds the wrist now meets `forearm_roll` at +100°,
  so the self-free range is −123° to 99°. The pour uses a5 between −75° and 0° and is unchanged.
- **Checker.** `src/check.py` has a strict mode (`STRICT_PRINTED=1`) that no longer exempts
  contacts between two printed parts. In that mode the agent's sweeps were clean to every limit.

In the scorer's random whole-arm poses, the self-collision fraction fell from 0.218 to 0.068, and
the `forearm_roll` / `wrist` pair went from 99 colliding samples to none. The arm's measured
performance did not change: 47.3 % of stall at 750 mm, a 12.34 s pour, and 10.03 mm of
pour-precision budget. The rebuild took 163 s and was byte-identical over 162 files.
