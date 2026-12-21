# T4 pilot 02: yapCAD and build123d, side by side

These are two cells from the same run. Each has the same model, harness, brief and 5 h limit;
only the CAD library differs. Both agents designed a six-axis KUKA-style arm that pours from a
bottle into a cup and can hold 1 kg at 750 mm. The clips show each design in a MuJoCo forward
simulation at its fastest feasible timing, with the servo torques on the right.

| | yapCAD (`ca973e0`) | build123d (0.13.0) |
|---|---|---|
| Verdict | **PASS**: 7/7 gates, 11/11 checks | **FAIL**: 7/7 gates, 9/11 checks |
| Failed checks | none | `assembly_bodies_watertight` (7 trimmed servo stand-ins), `printed_parts_flat_on_bed` (`wrist`, `a4_race_spacer`) |
| Agent time, cost | 2 h 22 min, $11.75, 95 turns | 65 min, $9.33, 66 turns |
| One build | 17 min (1,038 s) | 33 s |
| Printed parts, bodies | 16, 147 | 21, 175 |
| System mass | 8.4 kg | 9.5 kg |
| Base | six legs, 2.4 kg steel disc | six legs, 2.2 kg steel disc |
| Gearing | A1 3:1, A2 4:1, A3 3:1; every pinion has an outboard 608 | A2 4:1, A3 3:1 on 6800s; A1, A4, A6 direct, spigots on 6806s |

Details: [yapCAD findings](claude-code_yapcad/FINDINGS.md) ·
[build123d findings](claude-code_build123d/FINDINGS.md) · scores in each cell's `scoring/`.

## The pour

The arm picks up the bottle, carries it over the cup and tips it past 125°.

| yapCAD | build123d |
|---|---|
| ![yapCAD arm pouring](media/yapcad-pour.gif) | ![build123d arm pouring](media/build123d-pour.gif) |
| 6.15 s; A2 limits the pace at 0.75 of its torque–speed line | 8.16 s; A2 limits the pace at 0.78. The direct A1 peaks at 5.5 N·m (0.70) |

## Base slew with 1 kg (A1, −165° to +165°)

| yapCAD | build123d |
|---|---|
| ![yapCAD arm slewing with 1 kg](media/yapcad-slew.gif) | ![build123d arm slewing with 1 kg](media/build123d-slew.gif) |
| 7.29 s. Through 3:1 the A1 servo turns three times as far | 3.25 s. The direct A1 sets the pace (0.67 of its line), and the tool lags up to 12.2 mm |

## Shoulder lift with 1 kg (A2, full range)

| yapCAD | build123d |
|---|---|
| ![yapCAD arm lifting 1 kg](media/yapcad-lift.gif) | ![build123d arm lifting 1 kg](media/build123d-lift.gif) |
| 3.22 s over −35° to 81° | 6.53 s over −9° to 95° |

## Loads

| | yapCAD | build123d |
|---|---|---|
| Worst static motor load, 1 kg over the workspace | 47.9% of stall (A2, 475 poses) | 49.2% of stall (A2, 502 poses) |
| Holding 1 kg at the load pose: droop | 6.6 mm | 6.9 mm |
| Smallest dynamic tipping margin | 92 mm | 91 mm |
| Peak A2 pinion mesh force in the loaded moves (taken by its bearing) | 311 N | 255 N |
| Servo saturation in any run | none | none |

## Pour precision (new check)

This is `pour_precision` in `tasks/checks/T4.json`, added after this run, so neither agent saw
it. It asks whether the stream lands in the cup, given that the arm is not perfect.

- **Window.** It counts every simulated sample in which the bottle is tipped at least 70°,
  past the point where the liquid starts to flow.
- **Budget.** At each sample it adds three terms:
  - how far the planned bottle mouth is from the cup's axis;
  - how far the simulated mouth lags the planned one;
  - the backlash at the mouth from every *slack* joint. A joint is slack if its motor torque
    changes sign, or comes within 5% of stall of zero. Then gravity no longer holds it against
    one side of its play.
- **Backlash.** Each servo horn has 20 arcmin, divided by the gear ratio. Each printed gear
  mesh adds 0.2 mm at the pitch circle.
- **Pass.** The worst budget must be no more than the cup's inner radius minus the bottle neck's
  radius (43 − 15 = 28 mm). The mouth must also stay above the rim allowing for that error.

| | yapCAD | build123d |
|---|---|---|
| **Worst budget (limit 28 mm)** | **17.2 mm, pass** | **18.3 mm, pass** |
| Planned mouth offset from the cup axis | 9.0 mm | 9.5 mm |
| Simulated tracking error | 2.8 mm | 3.3 mm |
| Backlash at the slack joints | 5.4 mm | 5.5 mm |
| Slack joints | A1, A4, A6, gripper | A1, A4, A6, gripper |
| Lowest mouth height minus error (rim at 110 mm) | 134.5 mm | 166.1 mm |

The two arms are about equally precise where it matters. build123d's direct-drive A1 lags more
in the carry: up to 12.6 mm over the whole pour, against 4.1 mm. Once the bottle is tipped both
track within about 3 mm. With printed-gear backlash counted, a 3:1 A1 has about the same play as
a direct one (0.35° against 0.33°).

## What the simulation leaves out

- Gears are ideal in the dynamics; backlash enters only the precision budget.
- Rotor inertia and the servo gains are assumed: full stall torque at 2° of error, critically
  damped.
- The links are rigid. The precision check does not include structural compliance.
- The stream is not modelled: no jet trajectory, no slosh.
- The bottle is rigid and full (520 g).

## Making these clips

The clips are rendered from `scorers/arm_sim.py --record` runs by `scorers/arm_sim_render.py`
(MuJoCo, real time), then cut to GIF at 15 fps. The MP4 masters and the viewer models stay out of
git. They are built from each cell's `source/`, and the MX-106R stand-in mesh is not
redistributable.
