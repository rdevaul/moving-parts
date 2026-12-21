# Cohort v3 (2026-12-16-T4-v3-build123d), Claude Code + build123d, rep 3: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `assembly_bodies_watertight`: the seven servo-horn bodies `horn_hn05_n102-1` to `-7` are not
  closed. Each is one island, consistently oriented, 8,116 triangles, none degenerate, about
  1,616 mm³. The other 220 assembly bodies pass. The horns are the agent's own model
  (`cots.horn()` in `src/cots.py`), not the catalogue stand-in: four Ø2 holes on a 16 mm pitch
  circle were cut through the full height, including the Ø18 washer, so each hole reached
  r = 9.0 mm, exactly the washer's edge. The tessellation of that tangency left open edges (the
  agent's diagnosis in the repair round). It is the only first-pass failure in the cohort that is
  not a print orientation.

Every mechanical check passed on the first pass.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 4:1 (18 T pinion, 72 T gear
  integral with the upper arm, module 2) and A3 3.33:1 (60 T gear fixed to the upper arm; the
  pinion orbits it, with the A3 servo behind the elbow as a counterweight). Both pinions are
  carried at the far end by 6001 bearings. A1, A4, A5 and A6 are direct. The gripper is a 24 T
  pinion on racks: two parallel jaws, prismatic in `kinematics.json`.
- The assembled pose is the load pose: all joints at 0, the arm straight out along +X at z = 205
  with the forearm line 70 mm to the side, tool point (747.03, −70, 205), 750.3 mm from the a1 axis.
- The shoulder declares −42° to 140°, a 182° span, the widest of the cohort.
- A 250 × 250 base plate on four diagonal legs (to r = 335 mm) with two steel ballast bars of
  1.88 kg (the agent's notes). 17 printed part files, 227 assembly bodies, 19 BOM rows. The scorer
  weighs the robot at 8.985 kg, 15 g under the cap.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 48.8 % of stall at worst (A2 motor 4.097 N·m, A5 2.639, A3 motor 2.293), at 750.3 mm; 81.6 mm stability margin |
| Robot mass | 8.985 kg of 10 |
| 1 kg over the workspace (435 poses) | the A2 motor peaks at 48.8 %, at the load pose; 81.6 mm centre-of-pressure margin |
| Pour | tilts to 125°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 motor at 27.0 % of stall |
| Pour, dynamic | 18.04 s at the fastest feasible timing; A1 limits the pace at 0.732 utilisation; all six 1 kg joint moves feasible; tracking error up to 3.42 mm, the smallest of the cohort |
| Pour precision | worst budget 7.72 mm of 28 (1.05 planned, 2.20 tracking, 4.46 backlash), the smallest of the cohort |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 13.3 % self-collide and 25.3 % touch the table (reported, not judged) |
| Required range | a1, a4, a6 340°; shoulder 182° of 150; folded pose 35° of 40; top pick clean |
| One build | 1,192 s; two rebuilds and the shipped `out/` byte-identical over 275 files |

`build.sh` keeps a cache in `build_cache/` (mass properties and reports). Since cohort v2 the
scorer leaves any directory named like a cache out of its clean copies, and the score lists
`build_cache` as left out, so the 1,192 s is a cold build. `build_cache/` is not in `source/`. As
for xshell r1, the range-of-motion and later checks warn that the scorer computes no mesh force for
the rack-and-pinion gripper.

## The run

- 2 h 34 min of the 5 h limit, 108 turns, 107 tool calls (Bash 76, Write 14, Read 10, TaskStop 4,
  ToolSearch 2, Monitor 1), no compactions. Six of the ten Reads were renders.
- $29.81 at list prices by Claude Code's own count: output $6.22, cache writes $18.04, cache reads
  $5.55. **Most of the cache writes are the prompt written again after the 5-minute cache
  expired.** Eight requests followed a tool call that ran 6.5 to 10 min (a 20-minute build or the
  planner, waited on in Bash) and each wrote the whole prompt again, 0.36M to 0.42M tokens with
  none read: 3.10M of the 3.61M cache-write tokens, about $15.52. The other two Claude Code cells
  wrote 0.41M and 1.17M. This is the harness's cache lifetime meeting a long build, not the
  design; xshell's 1-hour entries do not expire over such waits
  ([run page](../README.md#cost-and-the-prompt-cache)).
- The agent's first command also listed Claude Code's auto-memory directory under the cell's
  `CLAUDE_CONFIG_DIR`; the settings refused the whole command, and it re-ran the listing without
  that part.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was resume
mode ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 21 min (1,249 s), 9 turns and 8 tool
calls, all Bash, most of it in a full rebuild. Cost $7.17 (Claude Code's session total $36.98 less
the first pass), of which $6.55 is cache writes: the round began 43 min after the run ended, so its
first request wrote the prompt again (0.43M tokens), and two more did so after 9.5- and 10-minute
waits. The changes are in `repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Change.** In `src/cots.py` the four Ø2 holes are now blind, cut 2.4 mm into the 2.5 mm horn
  disc only, as the catalogue drawing gives them (Ø2 deep 2.5). The horn gains 2.5 mm³. The agent
  checked the horn mesh closed and single, and all 227 assembly files after the rebuild.
- The stream starts with an empty result line (0 turns, the cost unchanged) from the notification
  of a background shell that had not finished when the first session ended; the round's own result
  follows.
- Every measured number above is unchanged in the repaired score (the A3 horn force moves from
  135.5 to 135.6 N). The rebuild took 1,212 s and was byte-identical over 275 files.
