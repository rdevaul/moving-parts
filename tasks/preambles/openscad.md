# Preamble — OpenSCAD

**Tiers:** T0–T2 only (the README gates OpenSCAD out of T3–T4 in cohort v1). `assemble.py` refuses
other tiers. **Pin:** `TODO(owner)` — an OpenSCAD release (or a dated development snapshot, which
has the faster Manifold backend), chosen at freeze.

**How OpenSCAD meets the deliverable contract**

- *No assembly or joint concept.* The assembled pose is ordinary transforms, and `kinematics.json`
  cannot come from native annotations. The prompt asks for it to be generated from the same
  parameters as the geometry (a shared parameter file, or `echo()` output parsed by `build.sh`), so
  geometry and kinematics cannot drift apart. That is weaker than yapCAD's and build123d's
  annotation-derived files, and should be reported as a toolset difference, not scored as a defect.
- *Implicit union.* OpenSCAD unions all top-level objects on export, so touching bodies would merge.
  The contract's one-file-per-body `out/assembly/` avoids that: each body is exported by a separate
  invocation.
- *Renders.* The prompt names the neutral `cadbakeoff-render`, as every preamble does, so OpenSCAD
  cells are judged on the same pictures as the others. OpenSCAD's own `-o PART.png` still works;
  the prompt just does not point at it.

**Runner requirements (for `harnesses/setup_cell.py`, which does not set up OpenSCAD yet):** `openscad` at the pin on `PATH`; the OpenSCAD
User Manual and Language Reference (offline copy) in `toolset-docs/openscad/`; `cadbakeoff-render`
on `PATH`, with Python 3 and numpy (OpenSCAD itself does not need them, so this environment must
add them).

<!-- BEGIN PROMPT -->
## Toolset: OpenSCAD

Use OpenSCAD to do this design. `openscad` is installed in your environment, and its user manual and
language reference are in `toolset-docs/openscad/` in your working directory (online:
<https://openscad.org/documentation.html>).

- Write the parts in OpenSCAD's language. `openscad -o PART.stl FILE.scad` renders a file to STL, and
  `-D NAME=VALUE` sets a variable from the command line, so one file can produce several parts.
- OpenSCAD unions everything at the top level of a file on export, so export each part, and each body
  of the assembly, with a separate invocation.
- OpenSCAD has no joints, so write the assembled pose with transforms driven by named parameters,
  and have `build.sh` generate `out/kinematics.json` from those same parameters (for example from a
  shared parameter file, or from `echo()` output), so the geometry and the kinematics cannot
  disagree.
- Render previews with `cadbakeoff-render PART.stl -o PART.png` (run it with `--help` for views and
  options). Look at your renders: they are how you catch parts that are disconnected, misplaced, or
  missing features.
- `build.sh` should call these commands, so a rebuild needs only your source and OpenSCAD.
<!-- END PROMPT -->
