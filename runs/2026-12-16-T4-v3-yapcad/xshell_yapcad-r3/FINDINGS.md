# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), xshell + yapCAD, rep 3: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 11 of 13 scored checks
pass. Both failures are the agent's doing:

- `assembly_bodies_watertight`: the seven servo stand-ins (`servo_mx106r-1` to `-7`, 34,694
  triangles each) are open, and three of them are two islands. The agent cut the ROBOTIS mesh at
  z = 23 to make the horn a separate body and capped the cut. The cap's corner points were rounded
  differently from the mesh, so after placement its 126 rim edges no longer met the mesh (the
  agent's diagnosis in the repair). The printed parts and every other body are closed.
- `reach_and_pour`: `jaw_b` passes through the cup in 31 samples of the pour, from `pregrasp`
  (at 0.88 of the segment) to `retreat` (0.75). With the jaws closed the cup wall was about 3 mm
  from jaw B, and opening them 22° for the approach pushed the jaw into it. `NOTES.md` says the
  replay found no collision with the cup, but the agent's checker did not test the arm against the
  cup or the bottle (its own account in the repair).

## The design

- Six axes in the KUKA layout plus a one-DOF gripper. The assembled pose is the load pose: arm
  straight out along +X, all joints at 0, tool point at (750, 0, 220). A `src/layout.py` skeleton
  holds every datum, and `src/gen.py` writes the DSL datums from it, because DSL `@meta` datums must
  be literals.
- A2 is driven 5:1 (17 T on 85 T) and A3 3:1 (17 T on 51 T), module 2 involute gears from yapCAD's
  `involute_gear`; the pinion servos run in multi-turn mode. Each horn-mounted pinion has a hub in a
  6806 bearing, so the horn carries torque only (the scorer agrees for both). A1, A4, A5, A6 and
  the gripper are direct; jaw B is geared to jaw A (20:20).
- A printed hub with four diagonal legs (feet at r ≈ 335 mm) and two 50 × 25 × 200 mm steel flat
  bars inside the hub as ballast (3.93 kg). 16 printed part files, 187 assembly bodies, 16 BOM
  rows. The scorer measures the robot at 8.517 kg (9.517 kg with the payload), under the 10 kg cap.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 36.3 % of stall at worst (A2 pinion 3.05 N·m, A3 pinion 2.479, A5 2.248); 104.5 mm stability margin |
| 1 kg over the workspace (544 poses) | the A2 pinion peaks at 36.3 %, at the load pose; 104.5 mm centre-of-pressure margin |
| Pour | tilts to 120°; bottle held by `jaw_a` and `jaw_b`; peak A2 pinion at 19.3 % of stall; fails on the `jaw_b` / cup contact above |
| Pour, dynamic | 6.14 s at the fastest feasible timing; the A2 pinion limits the pace at 0.755 utilisation; all six 1 kg joint moves feasible, smallest dynamic tipping margin 64.8 mm (the A1 move) |
| Pour precision | worst budget 13.94 mm of 28 (6.71 planned, 2.29 tracking, 4.94 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 2.8 % self-collide and 8.7 % touch the table (reported, not judged) |
| One build | 403 s; two rebuilds and the shipped `out/` byte-identical over 233 files |

## The run

- 2 h 04 min of the 5 h limit, 84 model rounds, 69 tool calls (`run_shell` 51, `write_file` 10,
  `read_file` 3, `view_image` 3, `job_output` 2), no compactions. About $8.87 at list prices
  (output $3.82, cache writes $2.48, cache reads $2.57).
- The agent viewed three of its renders (the assembly, the pour at 120° and the gripper on the
  bottle).
- 27 provider retries on connection timeouts, with 1,868 s (31 min) of backoff, the longest
  stretch 10 attempts in a row. The run finished with 2 h 56 min left. Not the agent's doing; see the
  [run page](../README.md).

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 27 min (1,603 s), 20 model rounds and 13 tool calls (`run_shell` 11, `edit_file` 2), with
7 provider retries (26 s of backoff). Cost about $1.29 at list prices. The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Servo bodies.** The cap now uses the mesh's own corner points (`src/common.py`). The agent read
  back all 189 bodies in `out/assembly/` and found each closed; the scorer passes all 187.
- **Cup.** In `src/pour.py` the cup moves to (520, −103, 0), the jaws open 10° instead of 22° for
  the approach, and the grasp is lower on the bottle (z = 95) with the pour at tool height 200.
  `src/verify.py` now tests every moving part against the cup and the bottle; on the old plan it
  reproduced the scorer's contact (jaw B 0.9 mm into the cup). This is a change to the pour plan
  and scene, not to the arm.

The arm's numbers are unchanged (36.3 % of stall, 104.5 mm stability margin). The pour now takes
6.48 s (from 6.14) and its worst precision budget rose from 13.94 to 15.11 mm (7.73 planned,
2.34 tracking, 5.04 backlash), still within 28. The rebuild took 375 s and was byte-identical over
233 files.
