# Cohort v3 (2026-12-16-T4-v3-build123d), xshell + build123d, rep 3: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `printed_parts_flat_on_bed`: `turret.stl` has 0 mm² of down-facing area within 0.2 mm of the
  bed, against 50 mm². The turret prints on its −Y wall face (y = −28), but its Ø80 base disc
  reached y = −40, so only the disc's curved edge touched the bed (the agent's diagnosis in the
  repair round). The other 15 printed parts pass.

Every mechanical check passed on the first pass.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 4:1 (18 T pinion, 72 T gear,
  module 2, involute) and A3 3:1 (18 T, 54 T); the pinion joints run in multi-turn mode. A1, A4,
  A5 and A6 are direct, and the wrist is spherical. Jaw A is on the gripper servo's horn and jaw B
  is geared to it 1:1 (18 T sectors), with V-pads.
- One joint module throughout: the servo under a printed plate, the child's Ø30 hub on the horn,
  and the hub in two 6806 bearings. Each pinion runs in two 6806 bearings, the only cell with two
  outboard bearings per pinion in the scorer's report.
- The assembled pose is the load pose: all joints at 0, the arm straight along +X at z = 200,
  tool point (750, 0, 200).
- A column on four legs with feet to r = 300 mm, ballast four steel bars of 1.13 kg (the agent's
  notes). 16 printed part files, 177 assembly bodies, 21 BOM rows. The scorer weighs the robot at
  8.908 kg (8.905 after the repair).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 42.7 % of stall at worst (A2 pinion 3.583 N·m, A5 2.696, A3 pinion 2.262); 88.7 mm stability margin |
| Robot mass | 8.908 kg of 10 |
| 1 kg over the workspace (425 poses) | the A2 pinion peaks at 42.7 %, at the load pose; 88.7 mm centre-of-pressure margin |
| Pour | tilts to 120°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 pinion at 25.3 % of stall, at the grasp |
| Pour, dynamic | 6.14 s at the fastest feasible timing, the fastest of the cohort; A1 limits the pace at 0.738 utilisation; all six 1 kg joint moves feasible; tracking error up to 11.59 mm |
| Pour precision | worst budget 13.11 mm of 28 (2.69 planned, 3.15 tracking, 7.27 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 14.5 % self-collide and 26.7 % touch the table (reported, not judged) |
| Required range | a1, a4, a6 340°; shoulder 165° of 150; folded pose 35° of 40; top pick clean |
| One build | 106 s; two rebuilds and the shipped `out/` byte-identical over 222 files |

The agent estimated the pour-precision error at 8 mm or less; the scorer's worst sample is
13.11 mm, mostly backlash (7.27 mm) from five joints it finds slack (a1, a3, a4, a6, g1).

## The run

- 55 min of the 5 h limit, the shortest of the cohort: 54 model rounds, 62 tool calls
  (`run_shell` 48, `view_image` 6, `write_file` 6, `job_output` 2). No compactions and no provider
  retries. About $9.39 at list prices (output $4.71, 1-hour cache writes $2.45, cache reads $2.23).
- **One response hit `max_output_tokens`.** The 10th response was 64,000 output tokens of thinking
  with no text and no tool call. xshell `4fd9a6e` counted its tokens and went on, and the next
  response was a tool call. It cost about $1.28 of output; no time or work was lost that we could
  see. Not a harness fault at this pin (cohort v2's void run was the one that ended on it).
- The agent looked at 6 images with `view_image`.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was resume
mode ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 4 min (254 s), 7 model rounds and
6 tool calls (`run_shell` 5, `edit_file` 1). About $0.59 at list prices (4.2K output tokens, 2.18M
cache reads, 8.3K 1-hour cache writes). The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Change.** In `src/cad.py` the turret's base disc is intersected with y ≥ −28, so it ends flush
  with the print face. This is a geometry change, a 12 mm sliver; the turret is 3.6 g lighter. The
  agent measured 19,203 mm² for the turret, and its lowest part is now the forearm at 109 mm².
- The repaired score moves only in the third digit: robot 8.905 kg, the pour's minimum stability
  margin 149.9 mm (was 150.0). The rebuild took 101 s and was byte-identical over 222 files.
