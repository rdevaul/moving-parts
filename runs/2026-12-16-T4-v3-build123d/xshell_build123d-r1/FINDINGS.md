# Cohort v3 (2026-12-16-T4-v3-build123d), xshell + build123d, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `printed_parts_flat_on_bed`: `shoulder_pinion.stl` and `elbow_pinion.stl` have 0 mm² of
  down-facing area within 0.2 mm of the bed, against 50 mm². Both were exported in their assembled
  orientation, axis along Y, so each rests on its tooth tips (the agent's diagnosis in the repair
  round). The other 15 printed parts pass.

Every mechanical check passed on the first pass: torque, range of motion, the required range of
motion and poses, workspace statics, dynamics and pour precision.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 4:1 (18 T pinion, 72 T gear,
  module 2) and A3 3:1 (18 T, 54 T); both servos run in multi-turn mode. A1, A4, A5 and A6 are
  direct. The gripper is a 22 T pinion on racks: two parallel jaws, prismatic in
  `kinematics.json`.
- Each geared servo's pinion has a stub in a 6802 bearing, so the scorer finds no pinion carried by
  its horn alone. The a1 shaft runs in two 6806 bearings in the base column.
- The assembled pose is the load pose: all joints at 0, the arm straight out along +X at z = 290,
  tool point (746.4, 73, 290), 750.0 mm from the a1 axis. The elbow, forearm and gripper sit 73 mm
  to the side of the upper arm, so the forearm folds past it.
- A Ø130 column on six bolted legs (tips at r = 330 mm), each with a steel ballast bar, about
  2.5 kg in all (the agent's notes). 17 printed part files, 185 assembly bodies, 14 BOM rows. The
  scorer weighs the robot at 8.064 kg.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 52.9 % of stall at worst (A2 motor 4.442 N·m, A3 motor 2.162, A5 1.726); 108.1 mm stability margin |
| Robot mass | 8.064 kg of 10 |
| 1 kg over the workspace (320 poses) | A2 motor peaks at 52.9 %, at the load pose; 91.4 mm centre-of-pressure margin |
| Pour | tilts to 125°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 motor at 42.0 % of stall |
| Pour, dynamic | 9.78 s at the fastest feasible timing; the A2 motor limits the pace at 0.798 utilisation; all six 1 kg joint moves feasible; tracking error up to 7.49 mm |
| Pour precision | worst budget 15.16 mm of 28 (5.87 planned, 4.20 tracking, 5.08 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 44.5 % self-collide (396 of them forearm against gripper) and 5.7 % touch the table (reported, not judged) |
| Required range | a1 340°, a4 340°, a6 360°; shoulder 155° of 150; folded pose 35° of 40; top pick clean |
| One build | 42.1 s; two rebuilds and the shipped `out/` byte-identical over 229 files |

The agent's own estimate of the pour-precision budget was "about 10 mm" plus a 5.9 mm planned
offset; the scorer's worst sample is 15.16 mm. The range-of-motion and later checks warn
`g1: pinion not parallel to jaw_a; mesh force not computed`: the scorer does not compute a mesh
force for a rack-and-pinion gripper, so the gripper pinion's horn load is not checked
([run page](../README.md#scorer-and-toolset-findings)).

## The run

- 1 h 17 min of the 5 h limit, 56 model rounds, 63 tool calls (`run_shell` 44, `write_file` 9,
  `view_image` 5, `job_output` 5). No compactions and no provider retries. About $8.82 at list
  prices (output $4.36, 1-hour cache writes $2.32, cache reads $2.13).
- The agent looked at 5 images with `view_image`, which v3 enables for xshell.
- No harness problem that we could find.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was resume
mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)). It
took 1 min 43 s (103 s), 5 model rounds and 3 tool calls (`run_shell` 3). About $0.38 at list prices
(2.0K output tokens, 1.47M cache reads, 5.6K 1-hour cache writes). The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Change.** Both pinions get a print rotation of `Rot(90, 0, 0)` in `src/design.py`, so each
  prints on its flat horn-side face. Print orientation only; the geometry and the assembly are
  unchanged. The agent measured 909 mm² for each pinion and at least 176 mm² for every other part.
- Every measured number above is unchanged in the repaired score. The rebuild took 41.6 s and was
  byte-identical over 229 files.
