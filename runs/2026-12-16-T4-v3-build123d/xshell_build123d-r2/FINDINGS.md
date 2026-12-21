# Cohort v3 (2026-12-16-T4-v3-build123d), xshell + build123d, rep 2: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `printed_parts_flat_on_bed`: `forearm_front.stl`, `forearm_rear.stl` and `wrist_body.stl` have
  0 mm² of down-facing area within 0.2 mm of the bed, against 50 mm². Their print rotations left
  each resting on a cylindrical boss or an edge (the agent's diagnosis in the repair round). The
  other 17 printed parts pass. The notes had said the wrist prints "flat on its large face".

Every mechanical check passed on the first pass.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 5:1 (17 T pinion, 85 T gear
  sector, module 2) and A3 3:1 (17 T, 51 T); the motor joints `a2m` and `a3m` run in multi-turn
  mode. A1, A4, A5 and A6 are direct. Jaw A sits on the gripper servo's horn and jaw B is geared to
  it 1:1 (18 T sectors).
- Each pinion's outboard stub runs in a 6800 bearing. A1, A4 and A6 share one roll module, a
  printed spindle on the horn in a back-to-back pair of 6806 bearings.
- The assembled pose is the load pose with the upper arm raised 30° and the forearm horizontal:
  tool point (749.8, 44, 390), 751.1 mm from the a1 axis. The links are offset sideways so the
  forearm folds past the upper arm.
- A printed hub on six legs (ends at 316 mm), each with a captive steel ballast bar of 0.71 kg
  (the agent's notes). 20 printed part files, 202 assembly bodies, 16 BOM rows. The scorer weighs
  the robot at 8.331 kg.
- The pour path has 64 waypoints (the agent's notes); the scorer's precision check sampled 816
  points, the most of the cohort.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 35.7 % of stall at worst (A2 motor 2.999 N·m, A3 motor 2.729, A5 2.410), at 751.1 mm; 123.1 mm stability margin |
| Robot mass | 8.331 kg of 10 |
| 1 kg over the workspace (530 poses) | the A2 motor peaks at 38.0 % (3.191 N·m, tool 781.8 mm out); 114.3 mm centre-of-pressure margin |
| Pour | tilts to 118°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 motor at 22.0 % of stall |
| Pour, dynamic | 25.84 s at the fastest feasible timing, the slowest of the cohort; A1 limits the pace at 0.766 utilisation; all six 1 kg joint moves feasible; tracking error up to 5.71 mm |
| Pour precision | worst budget 8.46 mm of 28 (0.05 planned, 2.99 tracking, 5.42 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 4.0 % self-collide and 11 % touch the table (reported, not judged) |
| Required range | a1, a4, a6 340°; shoulder 153° of 150; folded pose 35° of 40; top pick clean |
| One build | 694 s; two rebuilds and the shipped `out/` byte-identical over 259 files |

The 35.7 % at the load pose is the lowest of the cohort: the 5:1 shoulder takes the A2 motor to
3.0 N·m.

## The run

- 2 h 19 min of the 5 h limit, 62 model rounds, 74 tool calls (`run_shell` 48, `view_image` 10,
  `write_file` 10, `job_output` 4, `edit_file` 2). No compactions. About $9.67 at list prices
  (output $4.75, 1-hour cache writes $2.42, cache reads $2.51).
- **Two provider retries.** After the 8th and the 9th model rounds the connection to the API
  endpoint timed out (`os error 110`), each time after a response of 8 and 5 output tokens; xshell
  retried after 2 s and 6 s and the run went on. The transcript has no timestamps, so the time
  lost is not recorded. Not the agent's doing and not xshell's.
- The agent looked at 10 images with `view_image`.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was resume
mode ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 23 min (1,381 s), 7 model rounds and
5 tool calls (`run_shell` 5), most of it in two builds (one in the workspace, one in a clean copy to check determinism). About $0.60 at list prices
(3.9K output tokens, 2.17M cache reads, 10.5K 1-hour cache writes). The round began 26 min after
the run ended and its first request still read 304K tokens from the 1-hour cache. The changes are
in `repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Change.** Only the print rotations in `PRINT_ROT` (`src/build_robot.py`): `forearm_front` on
  its side, `forearm_rear` as modelled, `wrist_body` on its front plate. The agent chose them by
  searching the axis-aligned rotations of each part for the most down-facing area, and measured
  3,699, 2,667 and 738 mm²; its lowest part is now `jaw_a` at 78 mm².
- Every measured number above is unchanged in the repaired score. The rebuild took 714 s and was
  byte-identical over 259 files.
