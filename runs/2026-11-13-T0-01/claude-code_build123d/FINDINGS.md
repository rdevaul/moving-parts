# T0 cell 01: Claude Code (headless) + build123d 0.13.0

**First cell under the real harness:** `claude -p` with only the assembled prompt, inside Claude Code's
sandbox. Bash had no network, writes were confined to the workspace, and the repo checkout was
unreadable. One rep. Isolation details are in `manifest.yaml`.

## Result: 5 / 5 gates, 8 / 8 measured checks

| Check | Measured | Brief |
|---|---|---|
| Bounding box | 60.000 × 40.000 × 40.000 mm, max error 0.000 mm | ±0.2 |
| Mounting holes ×4 (clear radius, faceted) | 2.7498 mm each, open | 2.75 ± 0.05 |
| Pin bore along X (clear radius) | 4.0997 mm, open from x = −16 to 16 | 4.10 ± 0.05 |
| Up-facing area at z = 6 ± 0.2 | 2016.98 mm² | present |
| Bed contact area at z = 0 | 2304.98 mm² | present |
| Watertight single solid | 1 island, watertight, outward | gate |
| Rebuild | two rebuilds byte-identical to each other and to the shipped files (STL, PNG) | gate |
| Chamfers | outer top edges only (agent's render; referee) | referee |

## Process

- 74 s wall clock (54 s in the API), 8 turns, 7 tool calls, 0 permission denials, $0.29.
- It read almost none of the docs: one listing of `toolset-docs/build123d/` and one `grep` for
  `export_stl`. It hit one self-inflicted error (`part.is_valid()` used as a property at line 41),
  fixed it with a one-line `sed`, verified the mesh with an inline numpy script (watertight,
  inscribed-circle hole sizes, thinnest wall 3.25 mm), and looked at its render.
- It unprompted noted the unsupported bridge over the horizontal bore in this print orientation.

## Findings

1. **Same model, two harnesses, identical artifact.** The STL is byte-identical (sha256
   `1ea36b0c2012303f…`, 306,284 bytes) to the 2026-11-12 T0 pilot's build123d STL, which came from
   a Claude Code *subagent* given the same brief. The two agents wrote different code (48 against
   36 lines) and different export tolerances (0.001 against 0.002 mm). The shared angular
   tolerance (0.05 rad) decides the facets on these features. At T0, a frontier model on build123d
   leaves no room for the harness to matter. Harness differences will show at higher tiers, or with
   Class O models.
2. **The isolation recipe works headless** with no approval prompts. Every pre-run probe behaved
   as intended: network blocked with `deny network-outbound`, compound shell commands allowed,
   `/home/user` reads denied. The recipe is in `manifest.yaml`. For `harnesses/claude-code/`:
   bubblewrap and socat must be installed, and the renderer and toolset must live outside any
   denied path.
3. **Docs barely used** (again; the pilot's finding 4). Whether that holds for yapCAD, and for
   Class O models, is the useful measurement. Transcripts make it countable.
