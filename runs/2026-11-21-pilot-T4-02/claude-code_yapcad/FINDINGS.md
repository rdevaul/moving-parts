# T4 pilot 02: Claude Code (headless) + yapCAD ca973e0

## Result: PASS

The agent finished in 2 h 22 min (of 5 h) for $11.75, and shipped every deliverable, renders
and `out/pour.json` included. The scorer rebuilt it twice: one build takes 17 min, both rebuilds
match the shipped `out/` (192 files), and every gate and all 11 scored checks pass
(`scoring/score_cell.json`, at c2be917, with the new `pour_precision` check).

## The design

- **The arm.** A six-axis arm in the KUKA layout with a two-jaw gripper, the jaws coupled 1:−1 by
  17-tooth gears. It has 16 printed PET-G parts and 7 MX-106R servos. The base has six printed
  legs (hexagonal footprint, inradius 301 mm) and a 2.4 kg steel disc in the hub, 8.4 kg in all.
- **Gearing.** Printed module 2 spur stages: A1 3:1, A2 4:1, A3 3:1. Every pinion has an outboard
  608 bearing, so no pinion runs on the servo horn alone. That is the pass condition the brief
  now states, and it is what pilot 01 failed.
- **Source.** An 818-line yapCAD DSL file driven from Python (`build.py`, `plan.py` for the pour
  IK, `render.py`), plus the agent's own approximate check script.

## What the scorer found

| Check | Result |
|---|---|
| Assembly bodies watertight (147) | pass. The float32 collapse of pilot 01 (yapCAD#121) is gone at `ca973e0` |
| Printed parts flat on the bed (16) | pass |
| FK reproduces the agent's tool points | pass |
| Reach and pour (replayed) | pass: no new collisions, 125° tilt, mouth over the cup |
| Motor torque, stability at the load case | pass: 46.8% of stall (A2), 120 mm margin, 8.4 kg |
| Range of motion | pass: every declared range inside the collision-free range |
| Static loads over the workspace | pass: worst 47.9% of stall (A2, 758 mm radius, 475 poses); the A2 pinion's 226 N mesh force goes into its 608 |
| Dynamic loads | pass: pour in 6.15 s at the fastest timing (A2 at 0.75 of its line), tool within 4.1 mm; loaded single-joint moves 0.9–7.3 s; CoP never under 92 mm from the edge |
| Pour precision | pass: 17.2 mm worst budget against 28 mm (9.0 planned offset + 2.8 tracking + 5.4 backlash at the slack joints A1, A4, A6, G1) |

## Findings

1. **Time stopped being the constraint.** With the 5 h limit and the 2 h scorer limit stated in
   the brief, the build is 17 min, against 57 min in pilot 01. The agent still proved
   determinism by building twice and comparing hashes, as in pilot 01, but that now costs 35 min.
   It finished with 2.6 h to spare.
2. **The yapCAD repin fixed the watertightness failures.** All 147 assembly bodies are closed in
   world coordinates. The coplanar-face regression introduced by the fix (yapCAD#128) hit the
   agent once. yapCAD's automatic refinement meshed that part at 1 mm, and the build went on.
3. **The first score was a scorer bug, not the design.** Scored at `4b50935`, `range_of_motion`
   failed on A1. That joint is collision-free all the way round, but the sweep started from the
   load pose's A1 = 30° and treated the free range as 30° ± 180°, so −170° counted as outside.
   Pilot 01's A1 started at 0°, which hid the bug. Fixed in `8dbaebe` (`free_range` in
   `arm_sim.py`, with a selftest case). The before-fix score is kept in
   `scoring/score_cell.before-rom-fix.json`.
4. **The agent's own torque figures agree with the scorer's.** Its notes put A2 and A3 at about
   60% and 35% of the 80% budget at full reach. As fractions of stall that is 48% and 28%. The
   scorer, with ideal gears, gives 47.9% and 28.3%. Its notes also size the pinion support
   against the horn's 40 N radial rating, which the brief now states.

## Not done

- **No referee stage.** `design_intent` and the other unscored checks were not judged.
- **One rep.**
