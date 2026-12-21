# Cohort v3 (2026-12-16-T4-v3-build123d), Claude Code + build123d, rep 1: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (13 of 13, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 12 of 13 scored checks
pass. The one failure is the agent's doing:

- `printed_parts_flat_on_bed`: three of the 17 printed parts touch the bed with too little area.
  `jaw_a` and `jaw_b` stand on their Ø5 bearing stubs (19.6 mm² each) and `wrist_spacer` on its tube
  end (20.2 mm²), against 50 mm². The print orientations are a hand-written table (`PRINT_ROT` in
  `src/build.py`).

Every mechanical check passed on the first pass.

## The design

- Six axes in the KUKA order plus a one-DOF gripper. A2 is driven 4:1 (14 T pinion, 56 T gear,
  module 2.5, 20 mm face) and A3 4:1 (16 T, 64 T, module 2), the only 4:1 elbow in the cohort; both
  servos run in multi-turn mode. A1, A4, A5 and A6 are direct. Two pivoting jaws coupled by 1:1
  gear sectors, jaw A on the gripper servo.
- Every output that carries a moment runs in bearings (two 6806 at a1, a2, a3 and a4), and each
  pinion's stub runs in a 6800. The servo stand-in is the catalogue mesh unmodified, horn disc
  included.
- The assembled pose is the load pose: all joints at 0, the arm straight out along +X at z = 230,
  tool point (750, 0, 230). The links sit in separate Y bands so the forearm folds past the upper
  arm.
- A printed column on four diagonal legs (tips at r = 290 mm) with four steel ballast bars (the
  agent's notes). 17 printed part files, 154 assembly bodies, 18 BOM rows. The scorer weighs the
  robot at 8.988 kg, 12 g under the cap.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 45.4 % of stall at worst (A2 motor 3.811 N·m, A5 2.782, A3 motor 1.781); 64.3 mm stability margin, the smallest of the cohort |
| Robot mass | 8.988 kg of 10 |
| 1 kg over the workspace (470 poses) | the A2 motor peaks at 45.4 %, at the load pose; 64.3 mm centre-of-pressure margin |
| Pour | tilts to 115°; no collisions; bottle held by `jaw_a` and `jaw_b`; peak A2 motor at 26.8 % of stall, at the grasp |
| Pour, dynamic | 9.67 s at the fastest feasible timing; A1 limits the pace at 0.708 utilisation; all six 1 kg joint moves feasible (the A1 move's centre of pressure comes to 18.3 mm of the edge); tracking error up to 12.13 mm |
| Pour precision | worst budget 16.04 mm of 28 (0.07 planned, 5.00 tracking, 10.98 backlash), the largest of the cohort |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 8.3 % self-collide and 20 % touch the table (reported, not judged) |
| Required range | a1, a4, a6 340°; shoulder 165° of 150; folded pose 38° of 40; top pick clean |
| One build | 287 s; two rebuilds and the shipped `out/` byte-identical over 210 files |

The agent estimated the pour-precision budget at 10.6 mm, counting backlash only on a1, a4 and a6
and taking a2 and a3 as loaded on one side. The scorer finds all seven joints slack somewhere in the
tilted part of the pour, so backlash is 10.98 mm and the budget 16.04 mm. It passes either way.

## The run

- 1 h 00 min of the 5 h limit, 77 turns, 76 tool calls (Bash 59, Write 9, Read 7, ToolSearch 1),
  no compactions. Six of the seven Reads were renders.
- $10.20 at list prices by Claude Code's own count: output $4.81, cache writes $2.05, cache reads
  $3.33. All cache writes were 5-minute entries. One request wrote 154K tokens and read none
  (the record does not show why); otherwise the cache held between requests.

## Repair round 1

**PASS: 7/7 gates, 13/13 checks.** Every check that passed before still passes. The round was resume
mode ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 6 min (349 s), 5 turns and 4 tool
calls, all Bash. Cost $2.13 (Claude Code's session total $12.33 less the first pass). The round
began 12 min after the run ended, after the 5-minute cache had expired, so its first request wrote
the whole prompt again (345K tokens, $1.73). The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Jaws.** New print rotations: each jaw lies on its flat outer pad face. The agent measured about
  2,000 mm².
- **Wrist spacer.** A Ø9.2 × 1 mm flange added at its servo-hub end (`src/design.py`), and the part
  printed on it: 58 mm² by the agent's count. This is a small geometry change.
- Every measured number above is unchanged in the repaired score. The rebuild took 286 s and was
  byte-identical over 210 files.
