# Preamble — build123d

**Tiers:** T0–T5. **Pin:** build123d `0.14.0`, with OCP (OpenCascade) `cadquery-ocp-novtk`
8.0.1.1.0 (`toolsets/pins.json`). That is the latest stable release (2026-12-04); the pilots used 0.13.0
with the same OCP.

**Name.** The project is **build123d** (<https://github.com/gumyr/build123d>); the top-level README's
"build123" is the same toolset.

**Rendering.** build123d has no headless renderer of its own. The prompt names `cadbakeoff-render`,
the neutral STL-to-PNG renderer in `toolsets/render/` (see its README; `tasks/README.md` open item 1).
If every toolset gets the same renderer, renders stop being a toolset variable; yapCAD's own
`yapcad.render` would then be optional for it too.

**Runner requirements (met by `harnesses/setup_cell.py`):** build123d installed at the pin for `python3`;
its documentation (the Sphinx source, or a built HTML copy) in `toolset-docs/build123d/`;
`cadbakeoff-render` on `PATH`.

<!-- BEGIN PROMPT -->
## Toolset: build123d

Use build123d, the Python CAD library built on OpenCascade, to do this design. It is installed in your
environment for `python3`, and its documentation is in `toolset-docs/build123d/` in your working
directory (online: <https://build123d.readthedocs.io>). Read the documentation before you start,
in particular the introduction to its builder and algebra modes and the section on joints.

- Write the parts as Python scripts that use build123d, and export each part with build123d's STL
  export.
- Where the task has an assembly, place the parts with build123d joints (`RigidJoint`,
  `RevoluteJoint`, and the others the documentation describes) rather than with hard-coded
  transforms, and generate `out/kinematics.json` from those joints.
- Render previews with `cadbakeoff-render PART.stl -o PART.png` (run it with `--help` for views and
  options). Look at your renders: they are how you catch parts that are disconnected, misplaced, or
  missing features.
- `build.sh` should run your scripts, so a rebuild needs only your source and build123d.
<!-- END PROMPT -->
