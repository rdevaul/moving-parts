# Cohort v2 (2026-12-11-T4-v2), Claude Code + yapCAD, rep 3: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 9 of 11 scored checks
pass. The two failures:

- `actuator_torque`: only the `load_at_0.75m` condition fails. The torques are well inside the
  limit (46.8 % of stall at worst), and the scorer reports the tool point at 750.0 mm. In rep 1 the
  same failure, replayed unrounded, is 749.999684 mm, 0.3 µm inside 750. This cell's was not
  replayed unrounded, so the cause is likely the same; not checked. The agent put the load point
  exactly on the threshold with no margin, and the scorer's `>=` test on replayed floating-point
  kinematics rejects it. That is mostly a scorer strictness finding.
- `range_of_motion`: two declared limits run past the scorer's self-collision-free range. a3 is
  declared to +37° and is free to +36.3° (a base leg, `base_leg-6`, meets `servo_mx106r-5` at
  +37.3°). g1 is declared to +30°, and the jaws touch the palm at +19.6°, so it is free to +18.6°.
  This one is the agent's: it set the limits from its own field sweeps, and by its repair notes
  the g1 sweep used 5° steps and stepped over the contact. The other five joints are free.

## The design

- Six axes in a KUKA layout: shoulder height 180 mm, upper arm 320 mm, forearm 300 mm, A5 to the
  tool point 147 mm, spherical wrist about A5. A2 is driven 4:1 (14 T pinion, 56 T, module 2.5)
  and A3 3:1 (14 T, 42 T); each pinion stub runs in a 6800 in a bolted support. A1, A4, A6 and the
  gripper are direct; jaw 2 is geared to jaw 1 at 1:−1. The roll joints run on pairs of 6806s.
- A Ø240 base hub with six radial legs, each carrying a 0.63 kg steel ballast bar. 18 printed
  part files, 193 assembly bodies, 23 BOM rows. The scorer's system mass for the load case is
  10.075 kg.
- The load pose holds the 1 kg object by its handle with the arm almost straight and horizontal,
  tool point at (750, 0, 260).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 46.8 % of stall at worst (A2 3.93 N·m, A3 2.56, A5 1.77); 166.6 mm stability margin; fails only on the 0.75 m condition |
| 1 kg over the workspace (494 poses) | A2 peaks at 48.1 % of stall; 166.0 mm centre-of-pressure margin |
| Pour | tilts to 125°; no collisions; two-jaw grasp; peak A2 at 24.8 % of stall; 239 mm minimum stability margin |
| Pour, dynamic | 15.04 s at the fastest feasible timing; A1 limits the pace at 0.718 utilisation |
| Pour precision | worst budget 16.74 mm of 28 (9.5 planned, 2.27 tracking, 4.97 backlash) |
| Range of motion | a3's upper limit is past +36.3° and g1's past +18.6°; the rest are free |
| One build | 1,408 s; two rebuilds and the shipped `out/` are byte-identical over 241 files |

## The run

- 2 h 49 min (10,169 s) of the 5 h limit, 121 turns, 120 tool calls (Bash 91, Read 16, Write 10,
  ToolSearch 1, Monitor 1, Edit 1), no compactions. The agent used Claude Code's `Monitor` tool once.
- $45.27 at list prices by Claude Code's own count: output $6.70, cache writes $30.98, cache reads
  $7.42. All 6.20M cache-write tokens were 5-minute entries; Claude Code wrote no 1-hour entries.
- The stream has two result lines. After the run's result, a 1-turn, 1-second turn from a
  background task's notification brings Claude Code's session total to $45.39. The figures above
  are the run's own; the repair cost below is taken against the $45.39 total.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
resume mode ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 28 min 32 s (1,712 s),
9 turns and 8 tool calls (all Bash). Cost $9.30: Claude Code's session total of $54.69 less the
first pass's $45.39; 1.70M of its cache writes were 5-minute entries. The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Joint limits only, no geometry.** In `src/arm.dsl` the only edits are to `set_mate_limits`:
  a3 is now −150…+34° (a3m −450…+102°) and g1 −20…+16° (g2 −16…+20°). Both are inside the
  scorer's self-free ranges, which the agent took from the feedback.
- **The load point.** `src/plan.py` now solves the load pose for (752, 0, 260). The scorer
  measures 752.0 mm, 47.0 % of stall at worst and a 166.1 mm stability margin.
- **The approach.** With g1 capped at +16°, the approach waypoints open the jaws to +15° instead
  of +25°. The agent reports 0.59 mm clearance to the bottle on the approach.

The rest of the measured performance is unchanged or within rounding: A2 peaks at 48.1 % over
the workspace (495 poses), the pour tilts to 125°, the dynamic pour takes 14.77 s, and the
precision budget is still 16.74 mm. The build took 1,371 s and stayed byte-identical over
241 files.
