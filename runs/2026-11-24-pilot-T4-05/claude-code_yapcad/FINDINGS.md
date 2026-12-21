# Pilot T4-05, Claude Code + yapCAD: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 9 of 11 scored checks
pass. Pilot 02, the same harness and
model on an earlier prompt, passed 11 of 11. Both failures are in the gripper:

- `reach_and_pour`: with the jaws open for the approach (g1 = −14°), jaw 2 runs into the gripper
  servo (`servo_mx106r-7`) from `ready` through `approach`. At the grasp (g1 = 0) the jaws are set
  to be exactly tangent to the 65 mm bottle, and the scorer finds neither touching it within its
  1 mm tolerance, so there is no grasp. The agent's own contact check reported a clean path.
- `range_of_motion`: g1 is declared from −20°, but jaw 2 meets the servo past −12°. The other six
  joints' declared limits are free of self-collision. The agent set the limits from its own sweep
  (`src/sweep.py`), which starts from the load pose; the scorer's sweep found the jaw contact.

## The design

- Six axes, stretched out horizontally in the assembled pose, which is also the load pose: the
  tool point is at (800, 0, 215), 800 mm out. A2 is driven 4:1 (15 T pinion, 60 T, module 2.5) and
  A3 3:1 (16 T, 48 T); both servos run in multi-turn mode. A1, A4, A5, A6 and the gripper are
  direct; jaw 2 is geared to jaw 1 at 1:1. Turret, forearm and gripper spigots run on pairs of 6806s.
- A square base plate with four legs and four steel ballast plates. 16 distinct printed parts
  (19 prints) and 158 assembly bodies. The scorer measures the system at 9.99 kg.
- Print orientations are chosen automatically, on each part's largest flat face; every part
  passes `printed_parts_flat_on_bed`, the check both xshell cells failed.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 53.5 % of stall at worst (A2 4.49 N·m, A5 3.48, A3 2.95); 73 mm stability margin |
| 1 kg over the workspace (517 poses) | A2 peaks at 53.5 % of stall |
| Pour | tilts to 114°; the gripper collision above; peak A2 at 33.3 % of stall |
| Pour, dynamic | 9.6 s at the fastest feasible timing; A1 limits the pace at 0.78 utilisation |
| Pour precision | worst budget 12.8 mm of 28 (0.0 planned, 7.1 tracking, 5.7 backlash) |
| Range of motion | g1's declared lower limit is past the jaw-servo contact; the rest are free |
| One build | 1,123 s; two rebuilds and the shipped `out/` are byte-identical over 205 files |

## The run

- 1 h 26 min, 80 turns, 77 tool calls, 22 background tasks. $17.12 at list prices by Claude
  Code's own count: 42 % more than pilot 02 in 60 % of the time.
- Most of the cost is cache writes: 1.89M tokens at the 5-minute price, $9.47. Claude Code wrote
  no 1-hour cache entries, so each background build that outlasted five minutes left the next
  request to write the prompt again.
- Its one permission denial was a `Monitor` command with a `while` loop, which the sandbox
  cannot check before it runs; the agent waited another way.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
fresh mode, as for the xshell cell ([`repair-1/feedback.md`](repair-1/feedback.md)). It took
33 min, 34 turns and 35 tool calls (Bash 30, two of them background builds; Edit, Read and
ToolSearch 1 each; ScheduleWakeup 2). Cost $2.15 by Claude Code's own figure; 249K of its cache
writes were 5-minute entries. Claude Code had moved from 2.1.323 to 2.1.332 since the first pass:
the harness does not pin it. The changes are in `repair-1/changes.diff` (withheld)
and the score in [`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Jaw 2 and the servo.** The underside of jaw 2's gear sat at exactly the height of the gripper
  servo's horn disc (z = 212), so its teeth swept the disc with no gap. The agent's own checker
  samples points 0.35 mm inside each surface, so it cannot see one face resting on another, which
  is why its first-pass check reported a clean path. It took 1 mm off the gear hub's underside
  (`src/arm.dsl`). The gears still mesh over 7 of their 8 mm.
- **The grasp.** The finger faces are 72 mm apart at g1 = 0, not the 65 mm its notes assumed, so
  each finger stood about 2.5 mm off the bottle. The grasp now closes to g1 = 3.3°
  (`src/plan.py`), 0.42 mm from the bottle on each side.
- **A thin margin it reported itself.** With the corrected spacing, holding the 1 kg object's
  handle needs g1 = 24.7° against the 25° limit.

The measured performance did not change: 53.5 % of stall for 1 kg at 750 mm and over the
workspace, a 9.65 s pour, 12.8 mm of pour-precision budget. The agent's summary gives the worst
motor load as 33 % of stall, which is not what the scorer measures for the 1 kg cases. The agent
ran two full builds (about 15 min each) and checked that they were byte-identical.
