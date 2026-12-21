# Cohort v3 (2026-12-16-T4-v3-build123d), Claude Code + build123d, rep 2: findings

**Verdict: PASS** on the first pass: all 7 gates and all 13 scored checks pass. No repair round.
It is the only first-pass pass of the cohort.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 4:1 (20 T pinion, 80 T gear,
  module 2, 20 mm face) and A3 3:1 (60 T gear); the pinion joints run in multi-turn mode. A1, A4,
  A5 and A6 are direct. Jaw A is on the gripper servo's horn and jaw B is coupled to it 1:1 by
  32 T gears.
- **The arm faces −X in the assembled pose.** The load pose is all joints at 0 with the arm
  straight out toward −X, tool point (−750, 0, 200). The agent's notes explain it: swept from a
  straight load pose, a forearm that folds down hits the base, so the elbow folds up only
  (a3 −25° to 145°), and every working pose reaches forward over the shoulder with a2 between 100°
  and 150°. It found this after one full design iteration (it tried to save that as a memory note;
  see below).
- Pinion stubs run in 6806 bearings. A Ø250 hub on six legs (the footprint hexagon's inscribed
  radius 359 mm) and one 1.75 kg steel ballast disc under the hub (the agent's notes). 15 printed
  part files, 180 assembly bodies, 20 BOM rows. The scorer weighs the robot at 6.946 kg, the
  lightest of the cohort by 1.1 kg.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 50.3 % of stall at worst (A2 pinion 4.227 N·m, A3 pinion 2.594, A5 2.459); 148.3 mm stability margin, the largest of the cohort |
| Robot mass | 6.946 kg of 10 |
| 1 kg over the workspace (563 poses) | the A2 pinion peaks at 50.3 %, at the load pose; 148.3 mm centre-of-pressure margin |
| Pour | tilts to 114°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 pinion at 25.5 % of stall, at the grasp |
| Pour, dynamic | 11.18 s at the fastest feasible timing; the A2 pinion limits the pace at 0.738 utilisation; all six 1 kg joint moves feasible; tracking error up to 4.62 mm |
| Pour precision | worst budget 10.51 mm of 28 (3.67 planned, 2.29 tracking, 4.55 backlash) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 5.0 % self-collide and 2.8 % touch the table (reported, not judged) |
| Required range | a1, a4, a6 340°; shoulder 160° of 150; folded pose 38° of 40; top pick clean |
| One build | 49.7 s; two rebuilds and the shipped `out/` byte-identical over 228 files |

The agent's own precision budget (`src/precision.py`, written to the brief's model) was 10.3 mm:
3.7 planned, 2.5 tracking, 4.1 backlash. The scorer's is 10.51 mm.

## The run

- 1 h 27 min of the 5 h limit, 86 turns, 85 tool calls (Bash 64, Read 10, Write 7, ToolSearch 2,
  TaskStop 1, Monitor 1), no compactions. All ten Reads were renders.
- $15.13 at list prices by Claude Code's own count: output $5.45, cache writes $5.87, cache reads
  $3.82. Two requests followed tool calls of 5.5 and 10 min (a replay and a joint sweep) and wrote
  the whole prompt to the 5-minute cache again, 0.73M tokens with none read.
- The stream has two result lines. After the run's result, a 1-turn, 4-second turn from a
  background task's notification wrote the whole prompt to the cache once more (383,489 tokens)
  and brings Claude Code's session total to $17.05. The figures above are the run's.
- **Network and memory, both refused as configured.** Early on the agent ran
  `pip download trimesh python-fcl` to test network access; the sandbox's proxy refused it (403).
  20 min before the end it tried to Write a "lesson" note into
  Claude Code's auto-memory directory, which is under the cell's `CLAUDE_CONFIG_DIR` and outside the
  workspace; the settings denied it. Neither affected the design.
