# T0 pilot 01: Claude Code subagent + yapCAD 0536ad9 (SDF only, no OCC)

**Kind:** pilot, not a scored cell. One rep. The harness, the prompt wrapper and the scoring are the
same as the build123d pilot alongside. The toolset ran without conda/OpenCASCADE, using
`--representation sdf`, as the preamble now instructs.

## Result: 5 / 5 gates, 8 / 8 measured checks

| Check | Measured | Brief |
|---|---|---|
| Bounding box | 60.000 × 40.000 × 40.000 mm, max error 0.000 mm | ±0.2 |
| Mounting holes ×4 (clear radius, faceted) | 2.7375 – 2.7380 mm, open through the plate | 2.75 ± 0.05 |
| Pin bore along X (clear radius) | 4.0876 mm, open from x = −16 to 16 | 4.10 ± 0.05 |
| Up-facing area at z = 6 ± 0.2 | 2016.96 mm² (nominal 2017) | present |
| Bed contact area at z = 0 | 2304.57 mm² | present |
| Watertight single solid | 1 island, watertight, outward; 5,428 triangles; 22,966.4 mm³ (exact 22,964) | gate |
| Rebuild (`build.sh`) | **306.9 s**; two rebuilds byte-identical to each other and to the shipped STL | gate |
| Chamfers | on the outer top edges (visible in the agent's iso render) | referee |

The agent worked for 1,006 s with 16 tool calls (91,662 tokens). It wrote 58 lines of DSL with every
dimension as a command parameter, plus `require` guards. It also wrote a 55-line STL checker of its
own, `tools/check_stl.py`. Its hole measurements (Ø5.476–5.479, Ø8.177–8.179) agree with the
scorer's.

## Findings for the protocol and for yapCAD

1. **The SDF-only path is sufficient for T0.** Primitives, booleans and the chamfers all built
   without OCC, and the result is watertight and within tolerance.
2. **No edge-selective chamfer in SDF mode.** `chamfer_edges` is BREP-only, so the agent cut each
   chamfer with a square bar rotated 45°. That is correct, and the agent found it in the docs, but
   it is a workaround a less capable model may not find. For a toolset comparison it is a real
   ergonomic difference from build123d's `chamfer(edges, 1)`.
3. **Resolution costs time.** To keep the faceted holes inside ±0.05 mm, the agent chose a 0.25 mm
   cell; it noted that 0.5 mm only just passed (about Ø5.47). At 0.25 mm one rebuild takes 307 s,
   against 6.5 s for the build123d cell (about 47×). The scorer rebuilds twice, so scoring this cell
   took over 10 minutes. At T4 scale (dozens of parts) that becomes an hours-long build. That matters
   for `build_timeout_s` and the run budget, and it is a yapCAD performance target.
4. **`PYTHONHASHSEED=0` in `build.sh` is unnecessary.** The agent pinned Python's hash seed as a
   precaution. Rebuilt outside its `build.sh` with `PYTHONHASHSEED=1` and `=12345`, the STL is
   byte-identical to the shipped one (sha256 `5bd0b0f13c11b0f2…`, 271,484 bytes). yapCAD's SDF
   output does not depend on the hash seed.
5. **`-W ignore`** hides yapCAD's "installed without BREP support" warning. Harmless, but the warning
   fires on every run in an SDF-only environment.
6. **Agent time: 1,006 s against 76 s for build123d (13×), with 16 tool calls against 7.** Most of
   that is two long builds; the rest is reading the DSL and SDF docs. This is the toolset-ergonomics
   signal the slice design is meant to measure, from one rep only.

## Reproduce

```bash
python3 tasks/assemble.py T0 yapcad --sha256   # 53b6a184… at tasks-v1 cdff7fc
python3 scorers/score_cell.py <workspace> tasks/checks/T0.json
```
