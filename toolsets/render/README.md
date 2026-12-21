# cadbakeoff-render

A neutral, headless STL → PNG renderer shared by every toolset, so renders are not a toolset
variable. The task briefs ask for renders under `out/renders/`, agents look at them to catch their own
mistakes, and the Stage 3 referee judges from them. If each toolset used its own renderer, a yapCAD
cell, a build123d cell and an OpenSCAD cell would be judged on different-looking pictures. Some could
not render at all: build123d has no headless renderer, and `yapcad.render` handles only SDF-authored
geometry.

**Requirements:** Python 3 and numpy. No OpenGL, display, or GPU.

```bash
toolsets/render/cadbakeoff-render out/parts/clevis.stl -o out/renders/clevis.png
toolsets/render/cadbakeoff-render out/assembly/ -o out/renders/assembly.png --view 4up
toolsets/render/cadbakeoff-render out/parts/base.stl -o out/renders/base_cut.png --view front --section y=0
toolsets/render/cadbakeoff-render --help
```

## What the picture means

| You see | Meaning |
|---|---|
| Flat-shaded body, dark outline | The mesh, orthographic. Lines mark silhouettes, creases (faces meeting at more than `--crease-deg`, default 35°), and boundaries between bodies |
| One colour per body | Several files, or a directory, were given: each file is a body (`out/assembly/` renders one colour per part and stand-in) |
| **Magenta** | **A back face.** A closed, outward-facing mesh never shows one, so magenta means an open mesh, an inside-out shell, or flipped triangles. With `--section`, the inside of the cut is magenta too, and reads as the cut face |
| Axis triad, bottom left | X red, Y green, Z blue; a dot marks an axis pointing at or away from the viewer |
| `BBOX … MM` | Bounding box of everything drawn, in mm |

Views: `iso` (from +X −Y +Z), `front` (from −Y), `back`, `left`, `right` (from +X), `top` (from +Z),
`bottom`, and `4up`. `4up` is a third-angle layout (top over front, right beside front, iso top
right) at one common scale, so sizes compare across panels.

`--section AXIS=VALUE` cuts the model with a plane. In each view it removes the side between the
camera and the plane, so the cut faces the viewer; `--section-flip` keeps the other side. Sections
show blind pockets, bores that don't go through, and walls that are thinner than they look.

## Properties the protocol relies on

- **Deterministic.** The same input and options always produce a byte-identical PNG: no timestamps,
  fixed zlib level, a stable z-buffer tie-break. That lets renders live under `out/` and still pass
  the Stage 0 rebuild check. ASCII and binary STL of the same mesh can differ by a pixel, because
  binary STL stores float32.
- **No toolset knowledge.** It reads only the STL files the contract already requires.
- **Bounded cost.** About 2 s and 0.65 GB for a 1M-triangle binary STL at 1200 × 900, about 5 s and
  0.8 GB for the same mesh as ASCII (measured on the development container). Part-sized meshes
  render in well under a second.

`python3 toolsets/render/selftest.py` checks determinism, the magenta diagnostics, sections, and
per-body colours. Exit 0 = healthy.

## Runner integration

Each toolset environment puts this directory on `PATH` (or symlinks `cadbakeoff-render` into it) and
provides numpy. `PYTHON` overrides the interpreter the wrapper uses.

## Not yet

- No perspective, shadows, or ambient occlusion. These are deliberately left out: the pictures are
  for checking geometry, not for presentation.
- No hidden-line or dimensioned drawing views; numbers come from the scorers, not from renders.
- No per-body colour key in the image; colours follow input order (sorted file names for a
  directory).
