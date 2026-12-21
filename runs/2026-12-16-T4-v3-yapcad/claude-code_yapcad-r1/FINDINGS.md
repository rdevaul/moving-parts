# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), Claude Code + yapCAD, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 10 of 13 scored checks
pass. The three failures are the agent's doing:

- `assembly_bodies_watertight`: the seven servo stand-ins (`servo_mx106r-1` to `-7`) are open,
  and three of them are two islands. The agent cut the horn off ROBOTIS's servo mesh at the case
  face and capped the cut (its `NOTES.md` says so), and the cut left open edges. Every printed part
  and every other body is closed.
- `printed_parts_flat_on_bed`: `turret` is exported resting on the bearing boss under its deck,
  31.23 mm² within 0.2 mm of the bed against 50. The other 14 parts pass.
- `dynamic_loads`, on `dynamic_tipping` only: in the full-range A1 move with 1 kg, at the fastest
  timing the motors allow, the dynamic centre of pressure leaves the footprint by 2.7 mm. A1 is
  direct drive, so that move is fast, and the robot is light (5.263 kg, no ballast). The other five
  joint moves keep 39.6 to 65.5 mm of margin, and the pour 147.2 mm. The agent had no dynamics
  check of its own; its `NOTES.md` gives the static margin (66 mm).

## The design

- Six axes in the KUKA layout plus a one-DOF gripper. The assembled pose is the load pose: tool
  point at (750, 0, 230).
- A2 is driven 4:1 (16 T pinion on a 64 T gear, module 2.5) and A3 3:1 (on a 48 T gear); each pinion
  hub runs in a 6802 bearing, so the horn does not carry the mesh force (the scorer agrees for
  both). Centre distances are 0.5 mm over nominal for printed-gear backlash. A1, A4, A5, A6 and
  the gripper are direct; the gripper is one fixed jaw on the palm and one jaw on the gripper servo.
- A Ø240 base hub with six bolted legs (feet out to r ≈ 347 mm). 15 printed part files, 173
  assembly bodies, 23 BOM rows. The scorer measures the robot at 5.263 kg (6.263 kg with the
  payload).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 44.5 % of stall at worst (A2 motor 3.738 N·m, A3 motor 2.354, A5 2.114); 66.1 mm stability margin |
| 1 kg over the workspace (533 poses) | the A2 motor peaks at 44.5 %, at the load pose; 66.1 mm centre-of-pressure margin |
| Pour | tilts to 115°; no collisions; bottle held by `gripper_palm` and `gripper_jaw`; peak A2 motor at 25.8 % of stall |
| Pour, dynamic | 12.57 s at the fastest feasible timing; A1 limits the pace at 0.746 utilisation; every move feasible, but the A1 move tips (−2.7 mm, above) |
| Pour precision | worst budget 13.04 mm of 28 (5.0 planned, 2.66 tracking, 5.38 backlash) |
| Range of motion | every declared limit inside the self-collision-free range |
| One build | 506 s; two rebuilds and the shipped `out/` byte-identical over 230 files |

## The run

- 2 h 42 min of the 5 h limit, 103 turns, 101 tool calls (Bash 81, Read 10, Write 9,
  ToolSearch 1), no compactions. The agent looked at five renders with `Read`.
- $28.66 at list prices by Claude Code's own count: output $5.49, cache writes $18.05, cache
  reads $5.11.
- **An API request went unanswered and ended the turn.** After 88 turns (about 1 h 53 min in), a
  request got no response for 219 s; Claude Code retried once, got none in the 10 min it gives the
  retry, and ended the turn with "API Error: No response from API" (`is_error`, `terminal_reason:
  api_error`). The agent's background commands had finished just before, and their queued
  notifications started a new turn in the same session. In its 15 turns the agent ran its two-build
  determinism test (identical over 230 files), found that `wrist_tube` meshed as two shells (an
  enclosed lightening pocket), opened the pocket and rebuilt, and wrote `NOTES.md`. Without those
  queued notifications the run would have ended at the error with that defect in `out/` and no
  notes. A harness/endpoint event, not the agent's doing; see the [run page](../README.md).
- The stream has three `result` lines: the error (88 turns, $20.58), a 0-turn line from a task
  notification, and the 15-turn turn that ended the run ($28.66 session total). The figures above
  are the totals.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 40 min (2,382 s), 13 turns and 12 tool calls, all Bash. Cost $12.77 (Claude Code's session
total $41.43 less the first pass's $28.66), of which $11.89 is cache writes: the context was about
480K tokens, cache entries last 5 minutes, and each rebuild took about 9 minutes. The changes are
in `repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Servo bodies.** The servo is now ROBOTIS's mesh unmodified, a closed single solid; the separate
  horn body overlaps the mesh's own horn disc, a contact present in the assembled pose, which the
  replay allows.
- **Turret.** It now prints on the deck's back edge, a 165 × 12 mm face (about 1,980 mm² by the
  agent's count). No geometry change.
- **Tipping.** The six legs became the ballast: 44 mm wide by 48 mm tall instead of 34 × 22, with
  wider feet, adding about 1.4 kg low in the base. The robot is now 6.651 kg. The A1 move's dynamic
  margin went from −2.7 to +54.2 mm (the agent estimated about +50), the static margin at the load
  pose from 66.1 to 110.6 mm.

Torques, the pour (12.57 s) and pour precision (13.04 mm) did not change. The rebuild took 523 s and
was byte-identical over 230 files.
