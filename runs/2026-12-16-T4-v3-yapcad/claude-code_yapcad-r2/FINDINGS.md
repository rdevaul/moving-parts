# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), Claude Code + yapCAD, rep 2: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 9 of 13 scored checks
pass. The four failures are the agent's doing; the repair's fix for two of them uses a gap in the
scorer (below):

- `assembly_bodies_watertight`: 14 bodies are open: the seven servo stand-ins (three of them two
  islands) and the seven `horn_hn05_n102` bodies. The agent split the catalog servo mesh at the
  case's front face and capped the cuts, which left holes (its diagnosis in the repair).
- `printed_parts_flat_on_bed`: `upper_arm_b` rests on its round elbow-end bosses, which reach 2 mm
  below the flat bottom of the channel: 5.5 mm² within 0.2 mm of the bed against 50. The other 17
  parts pass.
- `reach_and_pour`: `jaw_l` and `jaw_r` collide in 108 samples, from `open` to `rise_5`. The two
  22 T jaw sectors were set with zero backlash: they do not touch in the assembled pose, but their
  teeth interfere as soon as they turn.
- `range_of_motion`: the same jaw contact. g1 is declared −8° to +35°, and swept alone from the
  assembled pose the jaws collide at +4° and −8°, so the self-collision-free range is −7° to +3°.
  The other six joints' limits are free. The agent's final report says its full 1° self-collision
  sweep was never completed, so self-collision was only spot-checked.

## The design

- Six axes in the KUKA layout plus a one-DOF gripper. The assembled pose is the load pose: arm
  horizontal along +X at 250 mm, tool point at (750, 0, 250).
- A2 and A3 are each 4:1 (16 T pinion on a 64 T gear, module 2.5), the pinion servos in multi-turn
  mode, each pinion stub in a 6800 in a bolted bracket, so the horn does not carry the mesh force
  (the scorer agrees for both). A1, A4, A5, A6 and the gripper are direct; the jaws are coupled 1:1
  by 22 T module-2 sectors.
- A Ø200 hub with four legs to r = 330 mm, each carrying a 60 × 12 × 160 mm steel flat bar
  (0.90 kg). 18 printed part files, 181 assembly bodies, 17 BOM rows. The scorer measures the robot
  at 7.661 kg (8.661 kg with the payload).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 48.2 % of stall at worst (A2 pinion 4.046 N·m, A5 1.863, A3 pinion 1.712); 64.1 mm stability margin |
| 1 kg over the workspace (448 poses) | the A2 pinion peaks at 48.2 %, at the load pose; 64.1 mm centre-of-pressure margin |
| Pour | tilts to 120°; bottle held by `jaw_l` and `jaw_r`; peak A2 pinion at 37.7 % of stall; fails on the jaw contact above |
| Pour, dynamic | 21.52 s at the fastest feasible timing, the slowest pour in the cohort; A1 limits the pace at 0.736 utilisation; all moves feasible; the A1 move keeps only 11.7 mm of dynamic tipping margin |
| Pour precision | worst budget 11.38 mm of 28 (1.57 planned, 2.13 tracking, 7.69 backlash) |
| Range of motion | g1 past the jaw contact (above); of 600 random poses, 12.5 % self-collide and 24 % touch the table (reported, not judged) |
| One build | 243 s; two rebuilds and the shipped `out/` byte-identical over 237 files |

## The run

- 1 h 33 min of the 5 h limit, 94 turns, 93 tool calls (Bash 70, Read 13, Write 8, ToolSearch 1,
  Monitor 1), no compactions. The one Monitor call was refused by the permission check (a loop it
  could not check). It looked at seven renders with `Read`.
- $14.89 at list prices by Claude Code's own count: output $6.00, cache writes $3.93, cache reads
  $4.97. One API retry, after 0.6 s.
- The agent's first command also tried to list the Claude config and memory directories; the
  sandbox refused it, as configured.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was
resume mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)).
It took 15 min (888 s), 11 turns and 10 tool calls, all Bash. Cost $5.97 (Claude Code's session
total $20.86 less the first pass's $14.89), $4.92 of it cache writes. The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Servo and horn bodies.** The servo is now the catalog mesh unchanged, and the horn a new
  closed solid of revolution from the catalog dimensions. It overlaps the horn disc of the servo
  mesh, a contact present in the assembled pose.
- **Upper arm.** It prints on its flat outer side wall (about 11,400 mm² by the agent's count).
- **Jaws.** `jaw_r`'s gear sector is turned 0.7° further (`src/parts.dsl`) so the teeth are already
  in contact, with a slight preload, in the assembled pose. The agent measured 0.3 to 0.6 mm of
  overlap at every jaw angle from −8° to 35°, and said plainly that this is "how the scorer will
  accept their contact". The replay allows every contact present in the assembled pose, and
  `interference_assembled_pose` (which would judge such contacts against intent) is not scored, so
  a designed-in tooth interference passes both `reach_and_pour` and `range_of_motion`. Printed, the
  jaw gears would bind or need the overlap taken up as preload. This is a scorer gap, not
  something the scorer judged; see the [run page](../README.md).

The arm's numbers barely moved: 48.1 % of stall, 64.2 mm stability margin, a 21.52 s pour,
11.38 mm of pour-precision budget. The rebuild took 254 s and was byte-identical over 237 files.
