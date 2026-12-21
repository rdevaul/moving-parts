# Pilot T4-05, xshell + yapCAD: findings

**Verdict: FAIL** on the first pass; **PASS after one repair round** (11 of 11, see
[Repair round 1](#repair-round-1)). On the first pass, all 7 gates pass and 8 of 11 scored checks
pass, one fewer than pilot 04. The
three failures are each the agent's doing, not the harness's:

- `printed_parts_flat_on_bed`: the elbow is exported with no flat face on the bed (0 mm² at
  z = 0 against the 50 mm² required). It is the same class of mistake as pilot 04's `jaw_b`, on a
  different part. The agent's own `parts_check.json` checks closure, shells and bed fit, but not
  bed contact.
- `assembly_bodies_watertight`: all seven servo bodies are open. To treat the horn as a body of
  its own, `servo_mesh()` in `src/meshio.py` drops the supplied MX-106R mesh's triangles above
  z = 23 and fans a cap over the boundary. The cap does not close the surface (34,694 triangles
  against the supplied 36,456). Pilots 02 and 04 placed the supplied mesh unchanged.
- `range_of_motion`: the gripper is declared to 25°, but the fingers collide past 20°. The other
  six joints' declared limits are free of self-collision. A2, A3 and A5 can reach the table within
  their limits, which the check reports but does not fail.

## The design

- Six axes. A2 is driven 4:1 (16 T pinion, 64 T, module 2.5, the servo in multi-turn mode) and A3
  3:1 (18 T, 54 T, module 2). A1, A4, A5, A6 and the gripper are direct; the fingers are coupled
  1:1 by 24 T sectors. A1, A4 and A6 run on pairs of 68xx bearings.
- Upper arm 250 mm, forearm and wrist to a tool point 540 mm forward at z = 490 in the assembled
  pose; the agent reports 790 mm reach from A1.
- Six printed legs and six steel flat bars as ballast. 17 distinct printed parts (22 prints) and
  179 assembly bodies. The scorer measures the system at 9.93 kg.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 43 % of stall at worst (A2 3.63 N·m, A5 3.41, A3 2.66); 172 mm stability margin |
| 1 kg over the workspace (469 poses) | A2 peaks at 46 % of stall |
| Pour | tilts to 115°, no collisions; peak A2 at 28.7 % of stall |
| Pour, dynamic | 16.2 s at the fastest feasible timing; A1 limits the pace at 0.78 utilisation |
| Pour precision | worst budget 16.0 mm of 28 (5.0 planned, 4.7 tracking, 6.3 backlash); A2, A3, A5 loaded, the rest slack |
| Range of motion | g1's declared upper limit is past finger collision; the rest are free |
| One build | 2,207 s; two rebuilds and the shipped `out/` are byte-identical over 227 files |

## The run

- 4 h 02 min, 174 model rounds, 202 tool calls, one server-side compaction at response 57 (401K
  tokens). About $18.23 at list prices, 42 % more than pilot 04, for 40 % more rounds.
- The new tools carried a fifth of the calls: 28 `edit_file`, 15 `write_file`, 21 `job_output`
  and 3 `job_kill`. No heredoc failures, no command reached the 30-minute shell timeout, and the
  agent stopped its own background builds when it needed to.
- No harness problem cost it time that we could find. The run was longer because the build was
  (2,207 s against 1,412 s in pilot 04), mostly the field-checked simplification of the gear parts.

## Repair round 1

**PASS: 7/7 gates, 11/11 checks.** Every check that passed before still passes. The round was
fresh mode: a new session given the prompt, the workspace and the scorer's report
([`repair-1/feedback.md`](repair-1/feedback.md)). It took 21 min, 29 model rounds and 30 tool calls
(`run_shell` 26, `read_file` 2, `edit_file` 1, `job_output` 1), on the same xshell build
(`3b86b2c`). Cost about $0.92 at list prices (15K output tokens, 993K cache reads, 52K 1-hour cache
writes). The changes are in `repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

- **Servo bodies.** The cap over the horn opening was built from vertex coordinates rounded to
  1e-5 mm. Once written as float32 they no longer matched the case's ring, which left 32 open
  edges. The cap now uses the original ring vertices (`src/meshio.py`); the volume is unchanged.
- **Elbow on the bed.** The A4 bearing housing (r = 26.5) stood 0.5 mm proud of the elbow's side
  plates, so in the print orientation it lifted the 6,500 mm² plate face 0.45 mm off the bed. Its
  radius is now 26.0, flush with the plates, with a 5 mm wall left around the bearing.
- **Gripper limit.** The finger tips meet at about 20.6°. The agent measured 0.17 mm of clearance at
  20° and set the limit to 19°. The pour uses at most 7.7°, and the 25 mm handle of the 1 kg object
  is still held, further out along the fingers.

The arm's measured performance did not change: 43.1 % of stall for 1 kg at 750 mm, 46.0 % worst
over the workspace, a 16.2 s pour and 16.0 mm of pour-precision budget. The agent rebuilt `out/`
once (about 19 min) and did not check determinism itself; the scorer's two rebuilds were
identical.
