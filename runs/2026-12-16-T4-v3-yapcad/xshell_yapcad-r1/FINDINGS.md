# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), xshell + yapCAD, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `printed_parts_flat_on_bed`: two of the 16 printed parts are exported resting on a curve or an
  edge, with 0 mm² of down-facing area within 0.2 mm of the bed against 50. The forearm lay on its
  +Y side, but its round bearing nose (r 26) stands 1 mm past the flat side wall, so it rested on a
  line. The wrist clevis was exported nose-up on the rounded ends of its arms (the agent's repair
  notes). The agent's first-pass checks covered watertightness and bed fit, not contact area.

## The design

- Six axes in the KUKA layout plus a one-DOF gripper. The assembled pose is the load pose: the arm
  straight out along +X, all joints at 0, tool point at (750, 0, 210).
- A2 is driven 4:1 (15 T pinion on a 60 T gear, module 2.5) and A3 2:1 (16 T on 32 T); each pinion
  stub runs in a 6802, so no pinion is carried by the horn alone (the scorer agrees for both). Both
  pinion servos run in multi-turn mode. A1, A4, A5, A6 and the gripper are direct; jaw B is geared
  to jaw A at 1:1 (22 T, module 1.5).
- A hub on six printed legs reaching r = 308 mm, and two steel flat-bar counterweights (1.88 kg) on
  the back of the turret. 16 printed part files, 170 assembly bodies, 17 BOM rows. The scorer
  measures the robot at 6.377 kg (7.377 kg with the payload), under the 10 kg cap.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 46.1 % of stall at worst (A2 motor 3.871 N·m, A3 motor 3.236, A5 2.489); 105.4 mm stability margin |
| 1 kg over the workspace (494 poses) | the A2 motor peaks at 46.1 %, at the load pose; 73.7 mm centre-of-pressure margin |
| Pour | tilts to 118°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 motor at 26.4 % of stall |
| Pour, dynamic | 8.33 s at the fastest feasible timing; A1 limits the pace at 0.801 utilisation; all six 1 kg joint moves feasible, smallest dynamic tipping margin 60.3 mm (the A1 move) |
| Pour precision | worst budget 11.95 mm of 28 (0.07 planned, 4.09 tracking, 7.79 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 6.3 % self-collide and 16.5 % touch the table (reported, not judged) |
| Flat on bed | 2 of 16 parts under 50 mm² |
| One build | 803 s; two rebuilds and the shipped `out/` byte-identical over 216 files |

## The run

- 3 h 31 min of the 5 h limit, 126 model rounds, 84 tool calls (`run_shell` 53, `write_file` 8,
  `job_output` 8, `view_image` 7, `read_file` 6, `edit_file` 2), no compactions. About $14.48 at
  list prices (output $4.52, cache writes $6.03, cache reads $3.93).
- Vision was on in this cohort. The agent viewed six images (a servo render, a gear, two assembly
  views, the grasp and the tilted pour); one more call failed on a path xshell could not resolve.
- **The connection to the API endpoint kept timing out.** xshell retried 54 times, with 4,016 s
  (1 h 07 min) of backoff between attempts, not counting the time each failed attempt waited
  before timing out, which is not recorded. One stretch was 17 failed attempts in a row. The run
  still finished with 1 h 29 min left, so the lost time did not cut the work short, but it is about
  a third of the cell's wall clock. Not the agent's doing; see the [run page](../README.md).

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 20 min (1,170 s), 13 model rounds and 4 tool calls (all `run_shell`), with 7 provider
retries (26 s of backoff). Cost about $0.57 at list prices. The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Print orientation only.** In `src/build.py` the forearm and wrist clevis are now exported as
  assembled, standing on the flat bottom edges of the servo cage and the collar plate. No geometry,
  kinematics or pour changed. The agent measured 602 mm² and 611 mm² of contact, and at least
  240 mm² for every other part.

Every measured number is the same as on the first pass (46.1 % of stall, an 8.33 s pour,
11.95 mm of pour-precision budget). The rebuild took 765 s and was byte-identical over 216 files.
