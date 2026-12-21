# Cohort v2 (2026-12-11-T4-v2), Claude Code + yapCAD, rep 2: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 9 of 11 scored checks
pass. Both failures were the agent's doing; the harness ran cleanly and within its limits.

- `printed_parts_flat_on_bed`: two of the 13 printed parts do not rest on a flat face as
  exported. `forearm_a` has 7.03 mm² of down-facing area at z = 0 and `upper_arm_a` has 5.16 mm²,
  against the 50 mm² the check requires. The agent chose those print orientations itself; its
  notes say the hub axes of the arm halves lie flat on the bed.
- `range_of_motion`: a3 is declared −122…150°, but the scorer's sweep finds upper_arm_b meeting
  forearm_a at −121° and at 146°, so the self-collision-free range is −120…145°. The other six
  joints' declared limits are free of self-collision. The agent set the limits from its own sweep
  (`src/collide.py`, 3° steps on sampled mesh vertices), which reported a3 first meeting the base
  at −128° and missed the elbow contact on both sides.

## The design

- Six axes in the KUKA layout, stretched out horizontally at z = 180 in the assembled pose, which
  is also the load pose: the tool point is at (755, 0, 180). Seven MX-106R servos. A1 is geared
  3:1, A2 4:1 and A3 3:1 (module 2.5, 15 T pinions), with those three servos in multi-turn mode.
  A4, A5, A6 and the gripper are direct; jaw 2 is geared to jaw 1 at 1:1 (20 T, module 2).
- A hexagonal hub with six bolted legs reaching r = 358 mm. 13 printed part files and 151
  assembly bodies. The scorer's load case puts the system at 8.45 kg; the agent's notes give
  7.46 kg without the 1 kg load.
- The pour is a pure A6 roll to 115°, with the cup placed so the mouth's arc passes over it.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 755 mm | 52.7 % of stall at worst (A2 4.43 N·m, A3 2.61, A5 1.60); 112.3 mm stability margin |
| 1 kg over the workspace (464 poses) | A2 peaks at 52.7 % of stall, at the load pose |
| Pour | tilts to 115°; no collisions; two-jaw grasp; peak A2 at 27.6 % of stall |
| Pour, dynamic | 8.22 s at the fastest feasible timing; A2 limits the pace at 0.778 utilisation |
| Pour precision | worst budget 11.35 mm of 28 (4.5 planned, 2.22 tracking, 4.63 backlash) |
| Range of motion | a3's declared limits pass the elbow contact on both sides; the rest are free |
| One build | 210 s; two rebuilds and the shipped `out/` are byte-identical over 191 files |

Two findings are reported but not judged. a2 and a3 bring the gripper servo to the table at −10°
and −18° from the load pose, inside their declared limits. Of 600 random whole-arm poses, 11.5 %
self-collide and 18.3 % touch the table. The agent's notes estimate backlash at the mouth at about
0.6 mm, counting only A6; the scorer finds four slack joints (a1, a4, a6, g1) and 4.63 mm.

## The run

- 1 h 28 min of the 5 h limit, 88 turns, 87 tool calls (Bash 58, Read 20, Write 9), no
  compactions. $17.50 at list prices by Claude Code's own count.
- Most of the cost is cache writes: 1.92M tokens at the 5-minute price, $9.58. Output cost $4.62
  and cache reads $3.31. Claude Code wrote no 1-hour cache entries.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 13 min 41 s, 8 turns and 7 tool calls, all Bash. Cost $4.77: Claude Code's session total
of $22.27 less the first pass. Its 824K cache writes were all 5-minute entries; the round started
11 min after the first pass ended. The changes are in `repair-1/changes.diff` (withheld)
and the score in [`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Bed faces.** The print rotation of `upper_arm_a` and `forearm_a` in `PRINTED`
  (`src/gen_dsl.py`) went from (90, 0, 0) to (0, 90, 0), so each now stands on its flat +X end
  face. This changes only the export orientation; the part geometry is unchanged. By the agent's
  account, both had stood on the end of a Ø11 pivot boss. All 13 parts now pass.
- **a3 limits.** a3 is now −115…140° (`LIMITS` in `src/params.py`), and a3_motor follows as
  −420…345°. The geometry did not change, so the scorer's free range is still −120…145°; the new
  limits sit 5° inside it on both sides.
- **One pour waypoint.** The agent also moved the `ready` waypoint from r = 460 to r = 485 mm
  (`src/plan.py`) to keep a3 well inside the new lower limit along the pour.

The measured performance barely moved: 52.7 % of stall for 1 kg at 755 mm and over the
workspace (now 481 poses), an 8.08 s pour, 11.35 mm of pour-precision budget. Random poses that
self-collide fell from 11.5 % to 8.7 %. The build took 204 s and was again byte-identical over 191
files.
