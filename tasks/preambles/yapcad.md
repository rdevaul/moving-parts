# Preamble — yapCAD

**Tiers:** T0–T5. **Pin:** yapCAD `820f545` (origin/main, 2026-12-14; `toolsets/pins.json`), installed
with the `[fast]` extra (numba). Moved from `fdcfe6a` after cohort v2 for mesher fixes (#137–#141,
#144). #144 collapses dual-contouring edges shorter than a thousandth of a cell; at `fdcfe6a` a few
µm-long edges survived `simplify_solid` and could round away in float32 STL depending on where the
part sat, which left xshell r3's repaired `upper_arm_a` open in cohort v2 (#143). #142 models
fastener threads to ASME B1.1 with a 0.1 mm clearance. Earlier, `ca973e0` -> `fdcfe6a` at the
cohort v2 boundary (after T4 pilot 05) for the new field operations (#131, #132: revolve, polar and lattice repeat, extrude as a field) and
adaptive dual contouring (#130, #133–#135). Adaptive meshing is opt-in (`adaptive=False` is the
default), so a design that does not ask for it meshes as before; the prompt does not mention it, and
the agent finds it in the docs at the pin. #128 (a union with a face coplanar to a cavity face fails
to mesh) is open at all three pins. Earlier, `3abc2d0` -> `ca973e0` for #122, which merges coincident dual-contour
vertices instead of nudging them 40 nm apart: at `3abc2d0` those edges collapsed in float32 STL past
512 mm from the origin, leaving the first T4 pilot's `forearm`, `jaw_a` and `a6_pinion` open in
`out/assembly/` (#121). The T0 pilot's source still passes 5/5 gates and 8/8 checks and rebuilds
deterministically; its STL has 329,892 triangles against 333,236, and its volume agrees to 2e-7.
The `[gpu]` extra (wgpu) speeds up yapCAD's own previews only; yapCAD refuses it for meshing (single
precision). Earlier: `9af6b2a` -> `3abc2d0` for the compiled field backend (#118, #119) and the
simplifier speedups (#117); `e128afb` -> `9af6b2a` for deferred SDF meshing (#114; 60x the
triangles, 1/19 the CPU); `0536ad9` -> `e128afb` after the T0 pilot (byte-identical rebuild).

**Changes from the README's earlier T4 preamble**

- The deliverables moved into the briefs (see `tasks/README.md`), so this preamble is the same for
  every tier and says only how to work with yapCAD.
- "Annotations … using the 'decorator' syntax" is replaced. In yapCAD the DSL's decorators (`@meta`,
  `@ui`) are informational only; datums, mates, and joints belong to the assembly system
  (`docs/assembly_system.rst`). The earlier wording would have pointed agents at the wrong
  mechanism.
- Rendering points at the neutral `cadbakeoff-render` (`toolsets/render/`), the same instruction,
  word for word, as every other preamble. `yapcad.render` renders SDF-authored geometry only (its
  module docstring), so an agent building BREP solids could not have seen them; it stays installed
  and usable, but the prompt no longer points at it.

- **SDF-only environment (no conda / OCC).** yapCAD's BREP layer needs `pythonocc-core`, which installs
  only from conda-forge. At the pin, everything a task needs except BREP import/export works without
  it: the DSL builds primitives, booleans, fillets and chamfers as SDF fields with
  `--representation sdf` (the default `mesh` representation also runs without OCC, but the
  preamble names the SDF path, which is the supported OCC-free route). The prompt says so explicitly,
  and the agent's `build.sh` carries the flag, so a scorer's clean rebuild does not depend on an
  environment variable. Smoke test at the pin: a box minus a Ø5.5 cylinder builds watertight, with
  volume 7057.84 mm³ against an exact 7057.45, and a faceted clear radius of 2.735 mm at the default
  cell size. The assembly system (T1+) reads as OCC-free: `yapcad/assembly/assembly.py`
  imports `yapcad.brep`/OCC only inside `try … except ImportError` and behind `occ_available()`, and
  placing a part moves its SDF field along with its mesh. That comes from reading the code, not from
  a test; the T1 pilot will exercise it.

- **Assemblies go through a Python driver, not the command line.** `python3 -m yapcad.dsl run` writes
  one STL per command, while T1–T4 need one STL per body in the assembled pose plus the joints for
  `kinematics.json`. The way to get both at the pin is `compile_and_run` and `yapcad.rom.RomModel`,
  as yapCAD's own `examples/ivy_vine/build_vine.py` does. An agent can find that example, but nothing
  in the docs points at it, so the prompt names the pattern (added 2026-11-20 for the first T4 pilot).
  This is a stopgap: the upstream fix is a documented yapCAD entry point (or CLI mode) that writes the
  posed bodies and the joint table. How to turn the joints into `cadbakeoff-kinematics/1` is left
  to the agent.

**Runner requirements (met by `harnesses/setup_cell.py`):** yapCAD installed at the pin (`pip install .`,
no conda, no `pythonocc-core`), importable as `yapcad` with `python3`; its `docs/` and `examples/` copied to `toolset-docs/yapcad/` in the
workspace; `cadbakeoff-render` on `PATH` (with numpy, which yapCAD already needs).

<!-- BEGIN PROMPT -->
## Toolset: yapCAD

Use yapCAD to do this design. It is installed in your environment, and its documentation and examples
are in `toolset-docs/yapcad/` in your working directory (online: <https://github.com/rdevaul/yapCAD>).
Read the documentation before you start so you understand the yapCAD DSL; `docs/dsl_guide.md`,
`docs/dsl_reference.md`, and `docs/dsl_tutorial.md` are the place to begin.

- Write the parts in the yapCAD DSL. `python3 -m yapcad.dsl check FILE.dsl` checks a file, and
  `python3 -m yapcad.dsl run FILE.dsl COMMAND --representation sdf --output PART.stl` builds a
  command and writes an STL. A clean `check` does not mean the geometry is right: inspect what you
  build.
- This environment has no OpenCASCADE, so build with `--representation sdf`: primitives, booleans,
  fillets and chamfers are then signed distance fields, meshed with numpy (see "Fields in the DSL"
  in `docs/sdf_guide.rst`; `--sdf-cell MM` sets the meshing cell size). STEP import and export are
  not available, and no part of this task needs them.
- Where the task has an assembly, define it with yapCAD's assembly system — datums on the parts, and
  mates and joints between them, as described in `docs/assembly_system.rst` — and position parts
  from those datums rather than with hard-coded transforms. Generate `out/kinematics.json` from these
  annotations.
- For an assembly, have `build.sh` run a short Python driver instead of the command line, which writes
  only one STL per command. The driver calls `yapcad.dsl.compile_and_run(source, COMMAND, params,
  representation="sdf", sdf_mesh=False, source_path=PATH)` on the command that builds and solves
  the assembly, then `yapcad.rom.RomModel.from_result(result)`. From the model, `assembly.positioned_parts()`
  gives every part's solid in its solved pose, and `movable_joints()`, `joint_values()` and
  `pose(values)` give the joints and each part's transform. `yapcad.sdf.realize(solid)` meshes a part
  and `yapcad.io.stl.write_stl(solid, PATH)` writes it. `examples/ivy_vine/build_vine.py` in the
  documentation is a worked example.
- Render previews with `cadbakeoff-render PART.stl -o PART.png` (run it with `--help` for views and
  options). Look at your renders: they are how you catch parts that are disconnected, misplaced, or
  missing features.
- `build.sh` should call these commands, so a rebuild needs only your source and yapCAD.
<!-- END PROMPT -->
