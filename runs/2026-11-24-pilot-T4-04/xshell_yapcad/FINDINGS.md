# Pilot T4-04, xshell + yapCAD: findings

**Verdict: FAIL.** All 7 gates pass and 10 of 11 scored checks pass. The failure is
`printed_parts_flat_on_bed`: `jaw_b` is exported rotated (90, 0, 0) onto a rounded side, which
leaves 0.3 mm² resting on the bed. Its twin `jaw_a`, rotated (180, 0, 0), stands on a 1,091 mm²
face. As exported, `jaw_b` needs supports or reorienting before it can be printed.

## The design

- Six axes. A2 is driven 4:1 (14 T pinion, 56 T gear, module 2.5) and A3 3:1 (14 T, 42 T). A1, A4,
  A5, A6 and the gripper are direct. Every pinion boss runs in a 6800, so no horn carries a
  pinion alone. Upper arm 300 mm, forearm 290 mm; the tool reaches about 807 mm from A1.
- The base is a 250 mm printed plate with four diagonal outrigger legs to r = 418 mm and two
  steel ballast bars of about 2.0 kg each. The turret shaft runs in two 6005s.
- 18 printed parts and 158 assembly bodies. The scorer measures the system at 10.57 kg; the
  agent's notes say 9.57 kg.
- To fit the time, the large printed parts are meshed at 0.8 mm cells without simplification.
  The big gears' teeth are visibly faceted in the STLs.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 49 % of stall at worst (A2 4.11 N·m, A3 2.74, A5 2.94); 145 mm stability margin |
| 1 kg over the workspace (479 poses) | A2 peaks at 52.8 % of stall |
| Pour | tilts to 125°, no collisions; peak A2 at 25.8 % of stall |
| Pour, dynamic | 7.76 s at the fastest feasible timing; A1 limits the pace at 0.71 of its torque–speed line |
| Pour precision | worst budget 15.6 mm of 28 (0.0 planned, 5.3 tracking, 10.4 backlash) |
| Range of motion | the declared limits are free of self-collision |
| One build | 1,412 s; two rebuilds and the shipped `out/` are byte-identical over 201 files |

## The run

- 3 h 18 min, 124 model rounds, 131 tool calls, one server-side compaction at response 63.
  About $12.80 at list prices.
- The agent hit `NonManifoldMeshError` twice at 0.5 mm cells while exploring (a thin-walled box
  unioned with a gear; a fastener in a mesh test). It worked around both. Neither case is in the
  final design.
- Three harness problems cost it time (see `manifest.yaml`, `handicaps`). Heredocs failed under the
  sandbox, which at least once hid a failed edit behind exit status 0. A hung diagnostic used the
  full 60-minute shell timeout. And no command could kill a background build started by an
  earlier one. The first two are fixed in the harness for later cells.
