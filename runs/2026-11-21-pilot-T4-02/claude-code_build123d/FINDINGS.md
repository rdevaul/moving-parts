# T4 pilot 02: Claude Code (headless) + build123d 0.13.0

## Result: FAIL on two mesh-hygiene checks; the kinematics and loads all pass

The agent finished in 65 min (of 5 h) for $9.33, and shipped every deliverable. One build takes
33 s, both rebuilds match the shipped `out/`, and all 7 gates pass. Of the 11 scored checks, 9 pass
(`scoring/score_cell.json`, at c2be917).

## The design

- **The arm.** A six-axis arm in the KUKA layout with a two-jaw gripper, the jaws coupled 1:−1 by
  24-tooth sectors, with 70° V pads. It has 21 printed PET-G parts and 7 MX-106R servos. The base
  has six printed legs (feet at R 350 mm) and a 2.2 kg steel disc, 9.5 kg with the load.
- **The load pose.** The assembled pose is the zero pose, which is also the 1 kg load case:
  stretched out horizontally with the tool point at exactly 750 mm.
- **Gearing.** A2 4:1 and A3 3:1, printed module 2. Each pinion has a Ø10 stub in a 6800 bearing
  in the cheek. A1, A4 and A6 are direct drive into a tube spigot on two 6806 bearings (one at
  A6), so the bearings take the tipping moment, not the servo.
- **Joints.** Parts are modelled in world coordinates at the zero pose and placed with build123d
  joints (`RevoluteJoint` per arm joint, `RigidJoint` per body). `kinematics.json` reads the
  joint origins and axes back from the solved joint locations.
- **Source.** 1,517 lines of Python plus a 365-line approximation of the scorer's checks.

## What the scorer found

| Check | Result |
|---|---|
| Assembly bodies watertight (175) | **fail**: all 7 `servo_mx106r-*` bodies are open (126 boundary edges each; finding 1) |
| Printed parts flat on the bed (21) | **fail**: `wrist` has no flat face at z = 0; `a4_race_spacer` has 29 mm² (finding 2) |
| FK reproduces the agent's tool points | pass |
| Reach and pour (replayed) | pass |
| Motor torque, stability at the load case | pass: 49.2% of stall (A2), 131 mm margin, 9.5 kg |
| Range of motion | pass |
| Static loads over the workspace | pass: worst 49.2% (A2, at the load pose); pinion mesh forces go into the 6800s |
| Dynamic loads | pass: pour in 8.16 s (A2 at 0.78 of its line), tool within 12.6 mm over the whole pour; loaded single-joint moves 1.9–6.5 s; CoP never under 91 mm from the edge |
| Pour precision | pass: 18.3 mm worst budget against 28 mm (9.5 planned offset + 3.3 tracking + 5.5 backlash at the slack joints A1, A4, A6, G1) |

## Findings

1. **The servo failures come from the agent trimming the stand-in, not from build123d.**
   - **What it did.** `meshutil.servo_case_tris()` cuts the horn off the ROBOTIS stand-in at the
     case face and closes the hole with one triangle fan from the centroid of all boundary
     vertices.
   - **Why that leaves it open.** The opening is not a single convex loop, so the fan neither
     closes it nor stays connected. Each copy is left with 126 boundary edges, plus a stray second
     island, mixed orientation or an internal cavity.
   - **What the agent checked.** `meshutil.check_closed()` exists, but nothing calls it.
   - **What it affects.** The shipped stand-in (`cots/standins/servos/mx-106r.stl`) is closed.
     The open servos don't change the scored masses much: the scorer uses the catalog servo mass.
2. **One printed part has no face on the bed.** `wrist` is exported with a curved surface at
   z = 0 (64 triangles touch z < 0.5 mm, none of them flat), so it needs a reorientation or
   supports. `a4_race_spacer` fails the same 50 mm² threshold that pilot 01's `jaw_spacer`
   failed. That threshold is still wrong for small parts (pilot 01 finding 5).
3. **Direct-drive A1 is faster, and no less precise where it counts.** With the base yaw on the
   horn at 1:1:
   - the tool lags by up to 12.6 mm over the whole pour, against 4.1 mm in the yapCAD cell (A1
     geared 3:1). Almost all of that is in the carry. While the bottle is tipped past 70°, both
     arms track within about 3 mm (3.3 against 2.8);
   - with 0.2 mm of printed-gear backlash counted, a geared A1 has about as much play as a
     direct one (0.35° against 0.33°), so the backlash shares at the mouth are about equal
     (5.5 mm against 5.4 mm);
   - the loaded full-range A1 slew takes 3.25 s, against 7.29 s for the geared arm.

   An earlier version of this finding said direct drive cost precision. It compared whole-pour
   tracking, and it counted horn backlash without any gear backlash.

4. **build123d made the build fast, and the agent's time short.**
   - One build takes 33 s, against 17 min for the yapCAD cell.
   - It used 66 turns and finished in about half the yapCAD agent's time.
   - Its design is no simpler: 21 printed parts and 175 bodies, against 16 and 147.

## Not done

- **No referee stage.**
- **One rep.**
