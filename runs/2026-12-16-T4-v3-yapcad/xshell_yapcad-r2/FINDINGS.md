# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), xshell + yapCAD, rep 2: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 11 of 13 scored checks
pass. Both failures are the agent's doing:

- `printed_parts_flat_on_bed`: `forearm_rear` and `wrist` were exported rotated −90° about Y, which
  put their rounded rear ends (the elbow hub and the fork discs) on the bed: 0 mm² of down-facing
  area within 0.2 mm of the bed, against 50.
- `dynamic_loads`, sub-check `dynamic_tipping`: at the fastest feasible timing, the reaction to the
  1 kg move about a1 puts the centre of pressure 8.7 mm outside the footprint. The static margin was
  58.5 mm with a 6.9 kg system. The agent's own checks were static; it did not model the inertial
  moment.

**This is the cell's third attempt.** The first two were voided as harness failures that the
runner's network caused or made worse (the [manifest](manifest.yaml)'s notes and the
[run page](../README.md)). This attempt's result was set as the record before it ran. It had no
provider retries and no harness flags.

## The design

- Six axes in the KUKA layout plus a one-DOF gripper. The assembled pose is the load pose: all
  joints at 0, the arm straight and horizontal along +X, tool point at (750, 0, 250).
- `src/gen_dsl.py` writes the yapCAD DSL source (`src/robot_arm.dsl`, 918 lines) from one
  placement table. That way every fastener, bearing and servo datum, the hole for it and its mate
  come from one entry. `src/build.py` solves the assembly, meshes the printed parts and places the
  `cots/` stand-ins with the solver's transforms.
- A2 and A3 are each driven 3:1 (14 T pinion on a 42 T gear, module 2.5), each pinion in its own
  6806 bearing, so no pinion hangs on the horn alone (the scorer agrees). The pinion joints `p2` and
  `p3` are the actuated joints, in the MX-106R's multi-turn mode. A1, A4, A5, A6 and the gripper are
  direct; jaw B is geared to jaw A at 1:1.
- A printed hub (Ø190) on six legs with feet at r = 282 mm, and a 2.46 kg steel ballast disc inside
  the hub. 16 printed part files and 144 assembly bodies. The scorer measures the robot at
  5.911 kg (6.911 kg with the payload).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 54.8 % of stall at worst (p2 motor 4.607 N·m, p3 2.545, a5 2.408); 58.5 mm stability margin |
| 1 kg over the workspace (499 poses) | p2 peaks at 54.8 %, at the load pose; 58.5 mm centre-of-pressure margin |
| Pour | tilts to 125°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak p2 at 28.1 % of stall |
| Pour, dynamic | 5.44 s at the fastest feasible timing; p2 limits the pace at 0.784 utilisation; all six 1 kg joint moves feasible; the a1 move tips (centre of pressure −8.7 mm), the others keep 48.0–57.5 mm |
| Pour precision | worst budget 17.11 mm of 28 (0.00 planned, 5.37 tracking, 11.73 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 6.5 % self-collide and 15.8 % touch the table (reported, not judged) |
| Flat on bed | 2 of 16 parts under 50 mm² |
| One build | 488 s; two rebuilds and the shipped `out/` byte-identical over 189 files |

## The run

- 1 h 18 min of the 5 h limit, 66 model rounds, 74 tool calls (`run_shell` 50, `job_output` 9,
  `write_file` 8, `read_file` 4, `view_image` 3), no compactions. About $10.87 at list prices
  (output $4.85, cache writes $2.96, cache reads $3.05).
- The whole cell ran under a 12 GB memory cap that the prompt did not state. The peak was 4.66 GB
  in the first pass and 4.41 GB in the repair; nothing was killed.
- Vision was on. The agent viewed a render of a test assembly (base, arm and a screw), and the assembly and
  pour renders of a full build.
- One automatic continuation, the routine kind: after the agent's last reply, a background job (its
  second clean rebuild) ended, and xshell passed the notice on. The agent replied that the task was
  complete.
- No provider retries. The two void attempts lost 49 and 16 to connection timeouts.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 21 min (1,256 s), 12 model rounds and 10 tool calls (`run_shell` 8, `job_output` 2), with
no provider retries. Cost about $1.21 at list prices. The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Print orientation.** `forearm_rear` and `wrist` are now exported +90° about Y, standing on the
  flat front face of their bearing rings. The agent measured 424 mm² of contact for each, and
  checked that both still fit the bed and are still single watertight shells.
- **Ballast.** The agent judged that the arm, its motors and the timing were fine and the base was
  too light for the a1 move's inertial moment. It added six steel discs (Ø56 × 20 mm, about
  0.385 kg each), each in a 4 mm recess in a foot pad, held by an M5×25 screw. The discs and screws
  are placed by datums on the legs and listed in the BOM. The robot goes from 5.911 kg to 8.207 kg,
  under the 10 kg cap, and the moving arm is unchanged.
- **The agent's estimate held.** It reasoned that the inertial shift scales roughly with
  1/(total mass) and predicted about 60 mm of dynamic margin. The scorer measures 61.8 mm on the a1
  move and 103.9–111.4 mm on the others. The static margin rises from 58.5 mm to 112.3 mm.
- The motor torques, the pour timing (5.44 s) and the precision budget (17.11 mm) are unchanged.
  The rebuild took 580 s and was byte-identical over 201 files, as were the agent's own two clean
  rebuilds.

The ballast fix is a real design change, not a scorer workaround. It trades mass, 2.3 kg of the
4.1 kg left under the cap, for stability, which a lighter arm or a wider stance would also have
bought.
