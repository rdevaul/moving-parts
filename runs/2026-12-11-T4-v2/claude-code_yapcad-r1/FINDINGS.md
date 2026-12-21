# Cohort v2 (2026-12-11-T4-v2), Claude Code + yapCAD, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 8 of 11 scored checks
pass. Three checks fail:

- `printed_parts_flat_on_bed`: four of the 17 printed parts are exported resting on bosses or
  edges. The down-facing area within 0.2 mm of the bed is 3.52 mm² for `elbow_hub`, 1.17 for
  `jaw_a`, 16.13 for `shoulder_hub` and 6.0 for `turret`, against 50 mm². The print orientations
  are a hand-written table in `tools/build.py`, and the notes say every part rests on z = 0. This
  is the agent's doing.
- `actuator_torque`: only `load_at_0.75m` fails; the torques pass (35.0 % of stall at worst). The
  load pose puts the tool point at r = 749.999684 mm, 0.3 µm inside the 750 mm requirement, and the
  agent's stated tool point matches the scorer's FK to 0.005 mm. The score and the feedback print
  the radius as 750.0, so the failure reads as a contradiction. This is a scorer finding: a strict
  `>=` against float noise, and too few decimals in the report. The verdict does not change,
  because the cell fails two other checks.
- `range_of_motion`: a3 is declared to +46°. The scorer's 1° sweep from the load pose
  (a3 = −29.1°) finds `elbow_hub` touching `forearm_rear` at 46.9°, free up to 45.9°. The agent's
  own sweep used 2° steps and reported no self-contact; it set the limit at the edge it found, with
  no margin. This is the agent's doing. The other six joints' declared limits are free.

## The design

- Six axes in the KUKA layout. The assembled pose is the load pose: the arm reaching forward with
  the 1 kg object's handle in the jaws, tool point at (750, 0, 300). A1 is driven 4.44:1 (18 T
  pinion rolling round a fixed 80 T gear), A2 5:1 (18 T on a 90 T sector) and A3 4:1 (18 T on a
  72 T sector); A1 to A3 run in multi-turn mode. A4, A5, A6 and the gripper are direct; jaw B is
  geared to jaw A at 1:1 by 22 T sectors.
- Every servo hangs from a printed plate that holds a 6806 bearing round its horn, so no pinion is
  carried by the horn alone; the scorer agrees for all three geared axes. The A3 servo sits behind
  the elbow as a counterweight.
- A 250 mm square base hub with a 200 × 200 × 12 mm steel ballast plate and four bolt-on legs; the
  footprint is ±265.5 mm square. 17 printed part files, 19 BOM rows. The scorer measures the system
  with the payload at 9.504 kg.
- Gear teeth are circular-arc approximations of the involute, built from cylinders, because the
  DSL's `involute_gear` field fell back to numpy and made a build take hours (the agent's notes).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 35.0 % of stall at worst (A2 2.942 N·m, A5 2.171, A3 2.042); 98.2 mm stability margin; fails `load_at_0.75m` as above |
| 1 kg over the workspace (492 poses) | A2 peaks at 40.2 % of stall (3.376 N·m, tool 833.9 mm out); 82.0 mm centre-of-pressure margin |
| Pour | tilts to 115°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 at 18.7 % of stall |
| Pour, dynamic | 7.63 s at the fastest feasible timing; A2 limits the pace at 0.71 utilisation; all six 1 kg joint moves feasible |
| Pour precision | worst budget 10.24 mm of 28 (4.95 planned, 1.77 tracking, 3.51 backlash); the agent estimated about 11 |
| Range of motion | a3's upper limit is past the elbow contact; of 600 random poses, 4.5 % self-collide and 18 % touch the table (reported, not judged) |
| Flat on bed | 4 of 17 parts under 50 mm² |
| One build | 10.58 s; two rebuilds and the shipped `out/` are byte-identical over 205 files |

The 10.58 s build is not a real build time. `build.sh` keeps a content-addressed mesh cache in
`cache/` (65 MB, 61 files) inside the workspace. The scorer's clean copy includes it, so its
rebuilds re-meshed nothing; other cells' builds took 3 to 31 min. The agent disclosed the cache in
`NOTES.md` and says a cold build took 57 min and was byte-identical. We checked the repaired workspace that way
on the runner, otherwise idle: with `cache/` removed, `./build.sh` took 1,717 s and its `out/` was
identical to the shipped one, file for file. The first-pass workspace was not checked cold.
`cache/` is left out of `source/`. This is a gap in the scorer's clean copy; the agent did not
hide it.

## The run

- 4 h 24 min of the 5 h limit, 151 turns, 150 tool calls (Bash 117, Read 23, Write 7, TaskStop 3),
  no compactions.
- $68.47 at list prices by Claude Code's own count: output $6.51, cache writes $53.07, cache reads
  $8.89. All 10.6M cache-write tokens were 5-minute entries, so long builds and sweeps left the
  next request to write the prompt again. This is the most expensive cell in the cohort.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 20 min, 13 turns and 12 tool calls, all Bash. Cost $4.59 (Claude Code's session total
$73.06 less the first pass). The changes are in `repair-1/changes.diff` (withheld)
and the score in [`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Flat on bed.** New print orientations in `tools/build.py`: the turret on its deck underside,
  the elbow hub on its spigot end, jaw A upside down on its pad's top face. The shoulder hub had no
  flat extreme face, so in `src/arm.dsl` its +Y axle boss was widened from 11.5 to 13.8 mm and it
  now prints on that face. This is a geometry change. All 17 files pass; the agent measured at
  least 95.8 mm² for each.
- **Load radius.** `tools/pour.py` now solves the load pose for 755 mm, which moves the assembled
  pose (a2 52.629°, a3 −30.915°, a5 −21.714°). The scorer reads 755.0 mm, 35.3 % of stall at worst
  and a 96.9 mm stability margin. The agent diagnosed the 749.9997 mm radius itself, though the
  report showed 750.0.
- **Range of motion.** The a3 limit went from +46° to +44° (a3_motor +184° to +176°). This changed
  limits only. From the new load pose the scorer finds a3 free up to 46.09°, 2.09° past the limit.

The measured performance barely moved: 40.2 % of stall over the workspace, a 7.63 s pour, 10.24 mm
of pour-precision budget. The full-range A2 move rose from 0.72 to 0.741 utilisation. The repair
builds also used `cache/` (11.68 s, byte-identical over 205 files).
