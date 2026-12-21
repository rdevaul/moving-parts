# Cohort v2 (2026-12-11-T4-v2), xshell + yapCAD, rep 2: findings

**Verdict: PASS** on the first pass: 7 of 7 gates and 11 of 11 scored checks. No repair round was
needed. It is the only cell of the cohort to pass on the first pass, and the only one whose first
pass passed `range_of_motion`. The agent set each joint limit from its own self-collision sweep:
`tools/collide.py sweep` turns each actuated joint alone from the load pose in 2° steps and tests
every body's SDF against the other bodies' vertices. Every declared limit sits inside the range the
scorer found free of self-collision. The sweeps do not check the table, and NOTES.md says so.

## The design

- Six axes in the KUKA layout and a one-motor parallel gripper, driven by seven MX-106R servos.
  A2 is driven 4:1 (18 T pinion, 72 T, module 2) and A3 3:1 (18 T, 54 T, module 2), both with the
  servo in multi-turn mode and the pinion's outboard end in a 6800 bearing. A1, A4, A5, A6 and the
  gripper are direct. A1, A4 and A6 run on pairs of 6806 bearings. Finger B follows finger A through
  an 18 T:18 T gear pair.
- Upper arm 280 mm, A3 to the wrist centre 255 mm, wrist centre to the tool point 186.5 mm. The
  wrist is spherical, so the IK is closed-form. The assembled pose is the load pose: arm straight
  along +X, tool point at (751.5, 0, 210).
- The 72 T and 54 T gears are part of the upper-arm and forearm roots. Each root is printed as two
  mirror halves split on its plane of symmetry and bolted together, which removed the 165 and 96 cm²
  of support the one-piece parts needed.
- Four diagonal printed legs, each carrying a 1 kg steel flat bar. 17 printed part files (20 prints,
  the leg file used four times) and 193 assembly bodies. The scorer measures the system at 9.22 kg.
  NOTES.md gives 8.22 kg as the total in one place and 9.2 kg in another.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 751.5 mm | 45.9 % of stall at worst (A2 motor 3.85 N·m, A3 motor 2.65, A5 2.47); 74.0 mm stability margin |
| 1 kg over the workspace (494 poses) | A2 motor peaks at 45.9 % of stall, in the stretched pose; A4 28.8 %, A5 29.4 % |
| Pour | tilts to 115°, no collisions; peak A2 motor at 26.1 % of stall; stability margin at least 144.7 mm |
| Pour, dynamic | 8.34 s at the fastest feasible timing; A1 limits the pace at 0.757 utilisation |
| Single-joint moves with 1 kg | all feasible; peak utilisation 0.76 (A2 motor and A5) |
| Pour precision | worst budget 12.61 mm of 28 (4.45 planned, 2.91 tracking, 5.25 backlash); A2, A3, A5 loaded, A1, A4, A6 and the gripper slack |
| Range of motion | every declared limit is free of self-collision. A2 (−25…110°) is free over −35…115°, A3 (−118…100°) over −120…120°, A5 (−5…95°) over −5…98°, the gripper (−7…30°) over −74…106°. A2 and A3 can reach the table within their limits (at −13° and −22°), which the check reports but does not fail |
| One build | 1,855 s; two rebuilds and the shipped `out/` are byte-identical over 242 files |

The tightest margin in the range-of-motion sweep is A5's lower limit: the scorer finds the wrist
yoke and wrist pitch collide at −6°, one degree past the declared −5°.

## The run

- 3 h 18 min (11,863 s) of the 5 h limit, 189 model rounds, 211 tool calls, one server-side
  compaction and no provider retries. About $21.22 at list prices (output $8.42, cache writes
  $5.64, cache reads $7.16).
- Tool calls: 155 `run_shell`, 19 `edit_file`, 15 `job_output`, 10 `write_file`, 8 `read_file`
  and 4 `job_kill`.
- The agent checked determinism itself before stopping: it ran `./build.sh` twice from scratch
  without its mesh cache (32 min each, by its notes) and compared the `sha256sum` of all 242 files
  under `out/`. The scorer's rebuilds agree.
- Its other self-checks, recorded in NOTES.md, cover the assembled-pose contacts, the pour path
  sampled at 12 steps per segment, the 1 kg test-object hold, and watertightness of all 193
  assembly STLs and 17 part STLs. Each of these matches what the scorer later measured.
- The scorer's dead-cut report (informational) lists three unused names in `tools/analysis.py`.
