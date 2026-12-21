# T4 pilot 01: Claude Code (headless) + yapCAD 3abc2d0

**First T4 cell.** The question was whether the full pipeline completes: harness, a KUKA-style arm
in yapCAD's DSL driven from Python, the deliverables, and scoring. One rep, a 4 h wall clock, a
$250 budget. Isolation details are in `manifest.yaml`.

## Result: the design completed; the run and the scoring did not

- **The agent finished the design** in about 2 h 45 min and $21.45, then spent its last hour
  proving determinism by building twice. A full build takes about 57 min, so the second build
  never started and the 4 h limit killed the run (exit 124). `out/renders/` and
  `out/analysis.json` were never written, because they come last in `build.py`.
- **`score_cell.py` failed on time, not design.** Both of its rebuilds hit the 3600 s
  `build_timeout_s` in `tasks/checks/T4.json`. Every gate then failed downstream:
  determinism compared two truncated trees, and `bom.csv` was missing because the build was
  killed first.
- **On the shipped outputs** (checks run directly, no rebuild; `scoring/shipped_checks.json`):

| Check | Result |
|---|---|
| Printed parts watertight, single solid (24) | pass |
| Printed parts fit 256 × 256 × 260 (24) | pass |
| BOM machine-checkable (26 rows) | pass |
| Every BOM item present as stand-in bodies (228 bodies) | pass |
| `kinematics.json` structure | **fail**: p1–p4 and p6 are mimic *and* actuated |
| Assembly bodies watertight | **fail**: `forearm`, `jaw_a` and `a6_pinion` are non-manifold in `out/assembly/`, though their `out/parts/` copies are clean: 40 nm edges collapsed by float32 far from the origin (finding 4) |
| Printed parts flat on the bed | **fail**: `jaw_spacer` (7 × 7 × 18 mm) has 6.9 mm² of bed contact, under the 50 mm² threshold |
| FK reproduces the agent's tool points | pass, 0.071 mm worst |
| Reach and pour (replayed) | pass: no new collisions, limits held, both jaws on the bottle, mouth over the cup, 125° tilt |
| Motor torque | pass: 43% of the 12 V stall at 1 kg and 778 mm (shoulder pinion); 27% during the pour |
| Stability | pass: 130 mm margin at the load case, 187 mm during the pour; 11.3 kg system |
| Renders | **missing** (not reached) |

The replay ran on a pour file **I extracted by hand** from an analysis JSON the agent left in its
temp directory (`scoring/pour.hand-extracted.json`). It was not a deliverable then. It is now
(`out/pour.json`, see finding 3).

## The design

- **The arm.** A six-axis arm in the KUKA layout (A1 yaw, A2 and A3 pitch, A4 roll, A5 pitch,
  A6 roll) with a geared two-jaw gripper. It has 24 printed PET-G parts, 7 MX-106R servos, and
  ballast steel in a four-legged base. The bearings are 6806, 608 and 625, and all fasteners
  are placed (194 steel bodies).
- **Gearing.** It spotted the brief's trap: 1 kg at 0.75 m is about stall torque at a direct
  drive. It geared A1–A4 3:1, 5:1, 4:1 and 2:1 with printed spur gears, and it checked tooth
  bending stress.
- **Its torque numbers agree with the scorer's.** The scorer is independent and assumes ideal
  gears. Dividing its figures by the agent's 0.9 gear efficiency gives A2 3.62 / 0.9 = 4.02 N·m
  (agent: 4.03), A3 2.31 (2.31) and A5 2.35 (2.35).
- **The pour.** It placed the bottle and cup, solved IK for 10 waypoints, and rolled the bottle
  about its mouth. It also checked its own interference sweeps at every joint and pose.
- **Source.** 1,310 lines of DSL (`src/`), a 479-line Python driver (`build.py`, which uses
  `compile_and_run` → `RomModel` → `positioned_parts` as the preamble steered), and an 816-line
  analysis module.

## Findings

1. **Time is the binding constraint at T4, for the agent and the scorer alike.**
   - **Why the build is slow.** The agent put its whole analysis into `build.sh`: meshing at
     fine cells with simplification, sweeping every joint for interference at 10° steps, and
     solving the pour IK. That makes one build about 57 min.
   - **Its determinism check cost a quarter of the run.** It proved determinism by building
     twice in a row, which by itself took over an hour.
   - **The scorer timeout is too tight.** A 3600 s `build_timeout_s` is too short for a design
     the agent considers finished.
   - **Options:**
     - raise the T4 build timeout (2 h);
     - tell the agent the scorer's time limit, so it can budget for it;
     - and/or separate "build" from "analysis" in the contract, so analysis output isn't on the
       rebuild path.

   The first two are cheap, and the third changes the contract.
2. **The structural kinematics check caught a real contract ambiguity.**
   - **What the agent did.** It gave each servo pinion its own joint, marked it `actuated`, and
     made it a `mimic` of the arm joint.
   - **Why that's ambiguous.** The schema said a mimic "is not itself actuated", but it didn't
     say which side of a gear pair is which. A torque scorer needs to know where the motor is.
   - **The fix.** The brief now says that the joint the motor turns is actuated and the joint
     it drives is its mimic, with one actuated joint per motor.
   - **The replay copes with the old form.** It takes the fastest-turning joint as the motor and
     warns.
3. **The pour was not scoreable from the deliverables.**
   - **Where it lived instead.** Bottle and cup positions and the waypoints existed only in
     `NOTES.md` prose and in `tools/analysis.py` output that never reached `out/`.
   - **The fix.** The brief now asks for `out/pour.json` (schema `cadbakeoff-pour/1`) and states
     the pass conditions.
   - **The new scorer.** `scorers/kinematic_replay.py` replays the waypoints with FK and
     python-fcl collisions, and checks grasp, pour geometry, quasi-static motor torque and
     tipping. `kinematics.json` links now also list their `bodies`. This cell had supplied them
     without being asked.
4. **Assembly copies can be worse than the parts.** Three bodies are closed in print orientation
   but not in the assembly. The cause is the STL format's float32 precision combined with a yapCAD
   meshing artifact (filed as rdevaul/yapCAD#121).
   - **Same mesh, two placements.** `build.py` meshes each part once. It writes the identical
     vertex and face arrays twice: centred near the origin to `out/parts/`, and moved to the
     assembled pose to `out/assembly/`.
   - **The mesh has 40 nm edges.** yapCAD's dual contouring separates vertices that two cells
     place on their shared face by 2 × 10⁻⁵ mm each (`_separate_coincident`, `contour.py:555`).
     That leaves axis-aligned edges 38–42 nm long. Simplification keeps about half of them. The
     agent's own vertex weld joins points only within 1 nm, so the edges survive.
   - **Float32 collapses them far from the origin.** Below about 150 mm the spacing between
     float32 values is under 15 nm, so the edges survive in `out/parts/`. At the 600–800 mm the
     arm reaches, the spacing is 61 nm, so both ends of each edge round to one point. Two
     zero-area triangles are left per collapsed edge, plus extra triangles on the neighbouring
     edges:

     | | Collapsed edges | Zero-area triangles | Closed without them? |
     |---|---|---|---|
     | `forearm` | 319 | 638 | yes |
     | `jaw_a` | 120 | 240 | yes |
     | `a6_pinion` | 3 | 6 | no, 1 bad edge left |

   - **Not specific to this agent.** yapCAD's own `write_stl` shows the same thing on a plain box
     with two holes: closed at 300 mm from the origin, non-manifold at 600 mm. Any yapCAD part
     written in world coordinates past 512 mm is exposed.
   - **The scorer now diagnoses it.** `mesh_islands` counts zero-area triangles and reports
     `closed_without_degenerate`. That separates this cheap export fix (weld at about 1 µm and
     drop zero-area triangles) from a real hole. The gate still fails, because the file as
     shipped is open.
   - **Fixed upstream.** yapCAD #122 (in `ca973e0`, 2026-11-21) merges the coincident vertices
     instead of separating them. Meshing the three bodies from this cell's own source at `ca973e0`
     gives closed meshes in both placements. One regression showed up: the forearm at its 0.5 mm
     cell now fails with `NonManifoldMeshError` (12 boundary edges, 4 degenerate triangles), where
     `3abc2d0` meshed it. At 0.45 and 0.55 mm it is fine, and the agent's own retry ladder took
     0.47 mm. It reduces to a union whose face lies exactly on a cavity face, and bisects to
     #122 (filed as rdevaul/yapCAD#128).
   - **Impact.** The fcl replay doesn't need closed meshes. Collapsing 40 nm edges changes the
     volume by almost nothing: the forearm is 124,197 mm³ in both copies. So the masses and the
     torque result stand.
5. **The flat-on-bed threshold is wrong for small parts.** 50 mm² of bed contact is meant to
   catch parts balanced on an edge. A 7 mm spacer can't have that much. The threshold should
   scale with the part's footprint, for example a fraction of its convex-hull area at z = 0.
6. **The harness and isolation held for 4 h.**
   - Zero permission denials, and no attempt to reach the network or the repo.
   - Two background-task completions re-entered the headless loop after the first `result`.
     That's why turns total 103 + 19 + 3: the agent kept working after its "final" message.
   - **For `harnesses/claude-code/`:** treat the last `result` event as the end of the run, not
     the first one.
7. **The GPU was no help.**
   - **Inside the sandbox:** Seatbelt hides the Metal adapter, so meshing ran on numba as
     designed.
   - **Outside it:** on this 228-body scene, rendering the work in progress with the wgpu
     backend was slower than numba (70 s against 27 s for one view).
   - **The backend is also brittle.** It has no per-part fallback when a node kind (here
     `spur_gear`) is missing from the GPU tape, so one gear stops a whole render or section.
     That still holds at `ca973e0` (filed as rdevaul/yapCAD#129). numba's `cache=True` crashing
     on a read-only cache directory no longer reproduces at `ca973e0`.

8. **In simulation the arm holds and moves 1 kg everywhere it reaches, but two servo horns are
   overloaded.**
   - **How it was run.** The pinion joints in `kinematics.json` were fixed by hand
     (`scoring/kinematics.fixed.json`: pinion actuated, arm joint its mimic). It then passes the
     structure check, and the replay is unchanged. `scorers/arm_sim.py` (MuJoCo 4.0.1 plus fcl)
     ran it; results are in `scoring/sim/arm_sim.json`, with stills from the forward runs.
   - **Range of motion.** On the exact meshes, every declared range is inside the collision-free
     range except A5's lower limit, which is 1° past the geometry (−90° against −89°). Of 400
     random poses inside the limits, 6% self-collide (the elbow folding into the base) and 23%
     touch the table.
   - **Static loads.** With 1 kg, the worst motor over 309 reachable poses is 43% of stall
     (shoulder, at full stretch). The centre of pressure stays 130 mm or more inside the base
     footprint.
   - **Dynamic loads.** The pour takes 5.4 s at the fastest timing that keeps every motor
     within 80% of its torque–speed line; the shoulder sets the pace. Loaded full-range moves
     take 1.8–7.6 s. The dynamic tipping margin is never under 122 mm. In the forward
     simulation no servo saturates, and the tool tracks within 3.9 mm in the pour. With 1 kg
     it droops about 5 mm, under an assumed servo stiffness.
   - **The horns.** The A1, A4 and A6 pinions run on the servo horn alone, rated 40 N radial.
     The mesh force reaches 55 N on A1 (slew acceleration in the pour) and 65 N on A4 (holding
     1 kg in a twisted pose). The agent's notes put A1 at about 25 N. The A2 and A3 pinions
     have outboard bearings, so their 183 N and 110 N don't load the horn.
   - **Assumptions that matter.** The rotor inertia is assumed, since ROBOTIS doesn't publish
     it. Gears are ideal. The servo gains are assumed.

## Not done

- **No rebuild-based score.** Rescoring with a longer build timeout needs two more hours of
  machine time.
- **No renders.** The referee stage has none to look at, so it was not run.
- **The simulation was added after this run.** `arm_sim.py`'s checks are now in
  `tasks/checks/T4.json` (`range_of_motion`, `static_loads_workspace`, `dynamic_loads`) with a
  selftest, and the T4 brief states their pass conditions. This cell's agent never saw them.
  On the hand-fixed kinematics it would fail `range_of_motion` (A5, by 1°),
  `static_loads_workspace` and `dynamic_loads` (horn load on the A1 and A4 pinions).
