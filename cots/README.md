# cots/ — reference data for purchased parts and task props

Every cell gets this directory in its workspace as `cots/`. It holds the dimensions and stand-in
geometry an agent needs for the purchased parts the briefs mention: servos, bearings and standard
fasteners. It also holds the T4 task objects. With this data in the workspace, cloud and
network-restricted local cells design against the same numbers, and the scorers can check COTS
geometry against a recorded source instead of against whatever a cell found online.

| Path | Contents |
|---|---|
| `catalog.json` | All the numbers, each with its source: servo specs, ISO bearing, screw, nut, washer, clearance-hole and tap-drill tables, and the T4 props |
| `standins/servos/mx-106r.stl` | MX-106R stand-in, tessellated from ROBOTIS's STEP model (frame: origin on the output axis at mid-case, +Z toward the horn). **Not committed**; built at setup (below) |
| `vendor/robotis/` | Scripts that fetch ROBOTIS's MX-106R STEP model at setup and make the stand-in from it. The STEP itself is **not committed** |
| `standins/bearings/bearing_<name>.stl` | Every bearing in the catalog: axis Z, centred on the origin |
| `standins/props/` | 500 ml water bottle, cup, 1 kg test object, screwdriver (T4 task objects) |
| `make_standins.py` | Builds the stand-ins from `catalog.json`; also makes fasteners on demand |

```bash
python3 cots/make_standins.py screw M3x10 -o out/assembly/screw_m3x10-1.stl   # then place it
python3 cots/make_standins.py nut M3 -o nut_m3.stl
python3 cots/make_standins.py washer M3 -o washer_m3.stl
python3 cots/make_standins.py bearing 6805 -o bearing_6805.stl
python3 cots/make_standins.py --check    # committed stand-ins match the catalog
```

Stand-ins carry the outer dimensions and mounting features (bore, outside diameter, head, across
flats), not internal detail. Frames are listed in `make_standins.py`. A cell may instead model a
stand-in in its own toolset from the catalog dimensions; either way it goes in `out/assembly/`,
named after its BOM `item`. All stand-ins are deterministic binary STL, watertight and single-solid
(checked with `scorers/mesh_islands.py`).

## T5: machining and the rover interface

For T5 (the printed and machined rocker differential) `catalog.json` also holds:

| Section | What | Where it comes from |
|---|---|---|
| `machines.carvera` | The reference mill: work area 360 × 240 × 140 mm, 200 W spindle to 15,000 rpm, 1/8 in collet, six tool slots, three axes | Makera's product page, 2026-12-14; the holder clearance is the benchmark's until measured |
| `cutting_tools` | The whole kit: 3.175, 2 and 1 mm flat end mills, 2 and 1 mm ball end mills, a 90° chamfer tool, three tap drills; the hand operations allowed | defined by the benchmark from commonly sold 1/8 in shank sizes |
| `machining_parameters` | Feeds, speeds and depths of cut for C360 on the Carvera; the 10 h machine-time budget | one row is Makera's wiki figure; the rest are scaled from it and **provisional** |
| `stock` | C360 half-hard rod (Ø12, 20, 25, 40) and flat bar (3, 6, 10 × 50), up to 150 mm; 300 g in total | common metric stock sizes |
| `materials` | Design stresses for C360 and for printed PET-G along and across its layers | brass minimums from ASTM B16 (2010 edition, to be checked against the current one); PET-G values and the endurance rule are the benchmark's |
| `hardware` | Keys, dowel pins, shoulder screws, set screws | DIN 6885, ISO 8734, ISO 7379, ISO 4026 |
| `interfaces.yaprover_differential` | The deck, screw pattern, envelope and shafts the cartridge must fit, and the load requirements | `rdevaul/yapRover` at `07e377e`; the envelope and requirements are the benchmark's |

Nothing here is redistributed vendor geometry. `make_standins.py` does not yet build keys, dowel
pins or shoulder screws (TODO, with T5's scorers).

## Sources and status

| Entry | Source | Status |
|---|---|---|
| Bearings (16 sizes, 623 to 6806) | ISO 15 boundary dimensions | complete |
| Socket head cap screws M2 to M8 | ISO 4762 (head diameter, head height, key size) | complete |
| Hex nuts M2 to M8 | ISO 4032 | complete |
| Plain washers M2 to M8 | ISO 7089 | complete |
| Clearance holes / tap drills | ISO 273 / ISO metric coarse | complete |
| Props (bottle, cup, 1 kg object, screwdriver) | **defined by the benchmark** | complete. These are task definitions, not purchased parts |
| Dynamixel MX-106R: mass, envelope, gear ratio, stall torque, speed, loads, horn and idler model numbers | ROBOTIS e-manual, MX-106 page, retrieved 2026-11-12 | complete |
| Dynamixel MX-106R: output axis, case and flanges, 8 mounting-hole positions and diameters, horn and idler envelopes, stand-in | ROBOTIS's MX-106R STEP model (fetched into `vendor/robotis/`, sha256 in the catalog), measured 2026-11-12 | complete. The M2.5 thread size is inferred from the 2.05 mm tap drill / 2.7 mm clearance diameters; the STEP does not encode threads |
| Dynamixel MX-106R: horn (HN05-N102) bolt pattern | ROBOTIS dimension drawing DC08_B (EX-106+, same body and horn), from the archived support site; MX-64R and RX-64 drawings agree | complete: 8 × M2.5 tapped DP2.5 on PCD 22 and 4 × Ø2 DP2.5 on PCD 16. ROBOTIS's STEP draws the horn as a plain Ø28 disc |
| Dynamixel MX-106R: idler (HN05-I101) bolt pattern | the Poppy project's SolidWorks model of HN05-I101 (third party; measured, not committed) | complete except the installed face position: 8 × Ø2.05 (M2.5 tap drill) through on PCD 22, Ø28 × 2.5 disc. No ROBOTIS drawing was found. `face_z` is `null` |

**Horn and idler patterns** (`horn_bolt_pattern`, `idler_bolt_pattern`, filled 2026-11-17). The
horn's comes from ROBOTIS's own drawing. The idler's comes from a third-party model: its hole pattern
matches the horn's, as the option frames that bolt to both sides require, but where its outer face
sits once installed is not known from a source (`face_z: null`; about z −25.5 if the disc seats on
the back face). A T2–T4 check should not depend on the idler's face position until that is confirmed.
The stand-in mesh is still the plain STEP tessellation, without the horn holes. `null` in `catalog.json` means *not known from a primary source*; nothing here is a guess.

## Setup: ROBOTIS's MX-106R model

This repo does not redistribute ROBOTIS's CAD files, or the stand-in mesh tessellated from them; both
are gitignored. Every checkout, and the runner when it builds a cell's `cots/`, fetches them:

```bash
python3 cots/vendor/robotis/fetch_mx106r.py --from-branch --standin   # from the private stash (git only)
python3 cots/vendor/robotis/fetch_mx106r.py --standin   # from ROBOTIS, then tessellate (needs build123d)
python3 cots/vendor/robotis/fetch_mx106r.py             # STEP only, from ROBOTIS (stdlib)
```

**Private stash.** The working repository is private, and keeps the files on the orphan branch
`vendor-cots`. It shares no history with `main`, and the public snapshot (`publish/export.py`) is
made from `main`, so the files never reach it. `--from-branch` reads both the STEP and the stashed
stand-in from that branch, checks each against the catalog's sha256, and needs only git and a
checkout's read access. That is the route CI and the runner use, because ROBOTIS's own download is
broken. It does not work in the public repo.

The files were once committed to `main` and were removed from its history on 2026-11-12 (commits
from `7b8341d` on were rewritten). GitHub's read-only refs for PR #3 still hold the old commits
until GitHub support purges them, which is one reason the working repository stays private.

The script accepts the STEP only if its sha256 matches `servos.MX-106R.source.model.sha256` in
`catalog.json`, the file every measurement here was taken from. As of 2026-11-12 ROBOTIS's download
endpoint redirects to an error page, and the script says so. Then download the MX-106R STEP by hand
from the [MX-106 e-manual page](https://emanual.robotis.com/docs/en/dxl/mx/mx-106/) (Drawings / CAD
section) and run `fetch_mx106r.py --from PATH` (a `.stp`, `.step`, or a `.zip` holding one). The
stand-in's sha256 is recorded for build123d 0.13.0 and 0.14.0 (the same OCP); another OpenCascade version may tessellate
differently, which the script reports as a note, not an error. The IGES model is not used.

## Servos other than the MX-106R

The T4 brief allows "MX-106R (or similar)". A cell that uses a servo not in this catalog must state
that servo's datasheet values (mass, envelope, stall torque at its voltage) in `NOTES.md`. The
COTS-geometry and actuator checks can only verify parts that are in the catalog, so the Stage 3
referee scores such parts from the cell's own notes.
