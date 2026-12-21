# T0 pilot 01: Claude Code subagent + build123d 0.13.0

**Kind:** pilot, not a scored cell. One rep. The harness was a Claude Code subagent (fresh context,
the Claude Code tool loop), not the headless runner the matrix will use. The network was off by
instruction only, not enforced.

## Result

| | As run | After the contract fix |
|---|---|---|
| Stage 0 gates | 3 / 5 | **5 / 5** |
| Stage 1 checks scored | 8 / 8 | **8 / 8** |
| Not scored (no scorer yet) | ear gap, min wall, chamfers | same |

The design itself is correct to within a few µm on every measured dimension:

| Check | Measured | Brief |
|---|---|---|
| Bounding box | 60.000 × 40.000 × 40.000 mm, max error 0.000 mm | ±0.2 |
| Mounting holes ×4 (clear radius, faceted) | 2.7498 mm each, open through the 6 mm plate | 2.75 ± 0.05 |
| Pin bore along X (clear radius) | 4.0997 mm, open from x = −16 to 16 | 4.10 ± 0.05 |
| Up-facing area at z = 6 ± 0.2 | 2016.98 mm² (nominal 2017) | present |
| Bed contact area at z = 0 | 2304.98 mm² | present |
| Watertight single solid | 1 island, watertight, outward | gate |
| Rebuild (`build.sh`) | 6.48 s; two rebuilds byte-identical (3 files) | gate |
| Chamfers | on the outer top edges at x = ±16 (visible in the agent's front view) | referee |

The agent worked for 76 s with 7 tool calls (72,559 tokens), and wrote 36 lines of build123d in
algebra mode. It exported at 0.002 mm linear deflection (about 250 facets per circle; STL 306 kB).
That keeps the faceted clear radius within 0.0003 mm of nominal. It read the tolerance note in the
prompt and acted on it.

## Findings for the protocol

1. **Contract defect (fixed in the same commit as this record): `out/NOTES.md` cannot satisfy
   "build.sh rebuilds everything under out/".** Both failed gates came from this alone.
   `deliverables_present` failed because a clean rebuild has no hand-written NOTES.md.
   `determinism` failed because the rebuilt `out/` differs from the shipped one by exactly one
   file, `NOTES.md`; the STL and both PNGs were byte-identical across both rebuilds and to what
   was shipped. Fix: `NOTES.md` lives at the workspace root, and the briefs now say `out/` holds
   only what `build.sh` writes. Rescored with `NOTES.md` moved (no other change): 5/5 gates.
2. **T0 discriminates little for a frontier model.** The design was correct on the first attempt,
   with no iteration. That is expected (the README says T0 sorts the matrix cheaply). The
   interesting T0 data will come from Class O models and from other toolsets.
3. **Three conditions have no scorer yet:** the 20 mm ear gap (needs an X-normal face probe),
   the 2 mm minimum wall, and the chamfers (referee). The agent's own NOTES report minimum walls of
   3.25 mm (hole to ear), 4.25 mm and 5.9 mm. These are plausible but unverified by a scorer.
4. **The agent did not need the docs.** Seven tool calls is too few to have read much of
   `toolset-docs/build123d/`. Logging which files an agent opens (harness transcript) would show
   whether the docs bundle matters per toolset and model.
5. **Network isolation was by instruction.** A scored cell needs it enforced by the runner.

## Reproduce

```bash
python3 tasks/assemble.py T0 build123d --sha256   # f99a2d60… at tasks-v1 7b8341d
python3 scorers/score_cell.py <workspace> tasks/checks/T0.json
```

`source/` holds the agent's `build.sh`, `src/clevis.py` and its NOTES (shipped as `out/NOTES.md`
under the old contract).
