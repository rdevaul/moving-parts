# Addendum to `FINDINGS.md`: local re-verification of the T0 build123d records

Verification pass run **2026-11-19** on a developer machine (macOS, Apple silicon), covering
`runs/2026-11-13-T0-01/claude-code_build123d/` and `runs/2026-11-12-pilot-T0-01/claude-code-subagent_build123d/`.
Every claim below carries a measurement; the reproducing commands are in
[Reproducing](#reproducing).

## 1. Toolchain: healthy on this platform, pins install unmodified

| Item | Measured |
|---|---|
| Python | 3.14.10 (CPython, `clang 21.0.0`) |
| Platform | `Darwin arm64` |
| build123d | `0.13.0` — matches `toolsets/pins.json` |
| OCP | `cadquery-ocp-novtk==8.0.1.1.0` (wheel `cp314-cp314-macosx_11_0_arm64`) — matches the pin |
| yapCAD | `1.2.0 @ 9af6b2ab64b0…` (git pin) — matches `toolsets/pins.json` |
| numpy | `2.5.5` |

The pinned versions installed from PyPI/git as written in `toolsets/pins.json`, with no
platform-specific substitutions. This is the record for `manifest.yaml`'s `toolset_env`.

Two of the repo's own health checks fail on a bare machine for environment reasons, **not repo
defects**, and are worth recording so the next person doesn't spend time on them:

| Check | On a bare machine | After the pinned installs |
|---|---|---|
| `python3 scorers/selftest.py` | `1 FAILURES: ['unused[yapcad]: yapcad.dsl importable (install yapCAD or set YAPCAD_SRC)']` | `all checks green`, exit 0 |
| `python3 toolsets/render/selftest.py` | `ModuleNotFoundError: No module named 'numpy'` | `all checks green`, exit 0 |

The README already notes the scorer self-test needs yapCAD's parser even for build123d-only work;
this run confirms that literally — the only failure was that import.

## 2. Regression guard: 2/2 build123d records pass

`python3 scorers/regress_runs.py --toolset build123d` → `2 scored, 0 failed`.

```
[PASS] runs/2026-11-12-pilot-T0-01/claude-code-subagent_build123d  (5 s)
[PASS] runs/2026-11-13-T0-01/claude-code_build123d  (4 s)
```

Both records: **5/5 gates** (compiles, determinism, deliverables, watertight single solid, fits
bed), **8/8 measured checks scored**, and the same three `NOT_SCORED` items (`ear_gap_20`,
`min_wall_2mm`, `ear_chamfers`) — i.e. this pass reproduces exactly the `FINDINGS.md` scorecard.
Measured values reproduce to the last digit recorded there:

| Check | Re-measured | Recorded |
|---|---|---|
| `overall_bbox` | max error `0.0 mm` | 0.000 mm |
| `mount_hole_±22_±13` (×4) | `r=2.7498` | 2.7498 mm |
| `pin_bore` | `r=4.0997`, open | 4.0997 mm |
| `plate_top_z6` | `2016.98 mm^2` | 2016.98 mm² |
| `flat_on_bed` | `2304.98 mm^2` | 2304.98 mm² |
| volume | `22964.079 mm^3` | — |

Lint guard `ruff check --select F,E9 --exclude runs .` → `All checks passed!`.

## 3. `FINDINGS.md` finding 1 reproduces on different hardware — and the tolerance mechanism is confirmed

`FINDINGS.md` finding 1 (same model, two harnesses, identical artifact) holds here, on macOS/arm64
with Python 3.14 — different OS, CPU, and Python minor version from the original run:

| Artifact | export tolerance | bytes | triangles | sha256 |
|---|---|---|---|---|
| pilot record rebuild | `0.002` | 306,284 | 6,124 | `e8e21a5a4fb3eb00…` |
| T0 cell rebuild | `0.001` | 306,284 | 6,124 | `e8e21a5a4fb3eb00…` |
| second rebuild, same source | `0.001` | 306,284 | 6,124 | `e8e21a5a4fb3eb00…` |

The two records rebuild **byte-identical to each other**, and twice byte-identical to themselves —
gate 2 (determinism) is satisfied on this platform.

Two observations from this:

1. The `0.001` vs `0.002 mm` linear-tolerance difference **produced no difference in the mesh at
   all** (identical bytes, identical triangle count, identical sorted-triangle content hash
   `346278ee0db6808b…`). `FINDINGS.md` attributed the facets to the shared `0.05 rad` angular
   tolerance; this run supports that reading — the angular tolerance dominated and the linear
   parameter changed nothing for this geometry. That is a real effect to know about: the stated
   linear tolerance is not, by itself, a mesh-fidelity knob for these features, and the `±0.05 mm`
   hole-radius tolerance is met regardless of it.
2. The absolute STL hash is **platform-scoped** — see next section.

## 4. Open: the recorded `sha256 1ea36b0c…` is not reproducible on this platform

`FINDINGS.md` finding 1 records `sha256 1ea36b0c2012303f…` for both records' STLs. This machine
produces `e8e21a5a4fb3eb00…` — with the **same byte count (306,284) and the same triangle count
(6,124)**, and with all 8 measured checks matching to the last digit.

That combination (identical size, identical triangle count, identical measured geometry, different
raw hash) is consistent with the same triangles serialized in a different order, rather than any
difference in the model. It is **not proven**: `*.stl` is gitignored (`.gitignore` `*.stl` /
`runs/**`), so the original bytes are not in the checkout and the hypothesis cannot be tested from
this repo alone. No `.stl` file survived anywhere on this machine either (searched `/`).

To close it, anyone with the original bytes runs:

```python
import struct, hashlib
d = open("clevis.stl", "rb").read()
n = struct.unpack("<I", d[80:84])[0]
print(hashlib.sha256(b"".join(sorted(d[84+50*i:134+50*i] for i in range(n)))).hexdigest())
```

If that prints `346278ee0db6808bd62bbdb603200552fa62114e637ede8ff2d56b6fb4a73e91`, the two files
hold the same 6,124 triangles in a different order and the model is byte-equivalent everywhere; the
raw-hash difference is tessellation ordering, not geometry.

### Protocol implication (for the owners; no protocol file changed here)

If raw-byte determinism is platform- or thread-dependent, then **Stage 0 gate 2 means different
things in different contexts**, and the protocol should say which one it means:

- For "did *this* cell reproduce its own artifact": byte-identical within one environment is the
  right test, and it is satisfied here.
- For cross-cell or cross-run claims of the "`1ea36b0c…` equals `1ea36b0c…`" kind: raw bytes tie the
  claim to one machine. A **canonical (order-independent) hash** or the geometry-equivalence numbers
  (`volume` + bbox, which `score_cell.py` already reports separately) are platform-stable, and would
  make finding-1-style claims portable.
- Recording the platform fingerprint (`uname -sm`, Python minor version, OCP wheel tag) alongside
  any raw hash — as this document does — makes such a hash interpretable later.

## Reproducing

```bash
cd CADbakeoff
python3 -m venv .venv && .venv/bin/pip install --upgrade pip
.venv/bin/pip install numpy ruff "$(python3 toolsets/pins.py pip yapcad)"
.venv/bin/pip install $(python3 toolsets/pins.py pip build123d)
export PATH="$PWD/.venv/bin:$PWD/toolsets/render:$PATH"   # cadbakeoff-render on PATH

python3 scorers/selftest.py            # all checks green
python3 toolsets/render/selftest.py    # all checks green
python3 scorers/regress_runs.py --toolset build123d --evidence /tmp/cadbakeoff-regress
# → 2 scored, 0 failed
```
