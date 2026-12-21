# Score of your design, for repair round 1

**Verdict: FAIL.** Gates 7/7, checks 8/11 scored.

The scorer copied your workspace, ran `./build.sh` from a clean copy twice, and checked the result. Checks marked not scored are not part of the verdict.

## Gates

| Gate | Status | What it tests |
|---|---|---|
| `compiles` | pass | ./build.sh runs to completion from a clean copy of the workspace |
| `determinism` | pass | two clean rebuilds and the shipped out/ are byte-identical |
| `deliverables_present` | pass | every required file in out/ exists |
| `printed_parts_watertight_single_solid` | pass | each STL is a closed, consistently oriented, single solid (out/parts/*.stl) |
| `printed_parts_fit_bed` | pass | each printed part, as exported, fits the printer's build volume (out/parts/*.stl) |
| `bom_machine_checkable` | pass | out/bom.csv parses and every row names a catalogue part with a quantity (out/bom.csv) |
| `cots_standins_present` | pass | every BOM item has qty bodies in out/assembly/ named item or item-N; checked on files, the render itself is the referee's (out/bom.csv) |

## Checks

| Check | Status | What it tests |
|---|---|---|
| `kinematics_structure` | pass | out/kinematics.json is a well-formed tree of links and joints (out/kinematics.json) |
| `assembly_bodies_watertight` | pass | interference checks need closed bodies; stand-ins included (out/assembly/*.stl) |
| `printed_parts_flat_on_bed` | fail | each printed part, as exported, rests on a flat face: at least 50 mm² of down-facing area within 0.2 mm of z = 0.0 (out/parts/*.stl) |
| `kuka_dof` | not scored | six actuated revolute joints in a KUKA chain (axis directions), plus the gripper |
| `fk_from_annotations` | pass | FK from kinematics.json reproduces the tool_point the agent states on each pour waypoint, within 1 mm (out/pour.json) |
| `static_stability` | pass | system centre of mass, payload included, inside the root link's footprint at the load pose and every pour sample (out/pour.json) |
| `interference_assembled_pose` | not scored | the replay allows every contact present in the assembled pose; this check would judge those contacts (press fits, gear meshes) against intent |
| `servo_mounting_pattern` | not scored | COTS pattern check against cots/catalog.json |
| `mass_per_part` | not scored | the replay computes masses (see actuator_torque); no per-part pass condition yet |
| `actuator_torque` | pass | quasi-static holding torque per motor, through the mimic gear ratios (ideal gears), under 80% of the 12 V MX-106R stall torque with 1 kg at >= 0.75 m and along the pour; masses from the meshes (PET-G at 60% fill, catalog servo mass, steel otherwise) (out/pour.json) |
| `reach_and_pour` | fail | out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json) |
| `range_of_motion` | fail | each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json) |
| `static_loads_workspace` | pass | 1 kg at the tool point at the load pose and at every collision-free random pose: holding torque under 80% of the 12 V stall, centre of pressure inside the base footprint, and the gear-mesh force on each pinion carried by its servo horn alone (no bearing body touching it in the assembled pose) under the horn's catalog radial rating (out/kinematics.json) |
| `dynamic_loads` | pass | the pour (bottle carried from the grasp) and a full-range move of each arm joint with 1 kg, as rest-to-rest minimum-jerk segments, at the fastest timing that keeps every motor within 80% of its torque-speed line (inverse dynamics, rotor inertia reflected through the 225:1 servo gearbox); at that timing the dynamic centre of pressure inside the footprint and the horn-only pinions under the horn rating. A forward simulation with servo-like PD control reports tracking, not judged (out/kinematics.json) |
| `pour_precision` | pass | in the pour's forward simulation at its fastest feasible timing, at every sample tilted 70 deg or more: the planned mouth's distance from the cup axis + the simulated mouth tracking error + backlash play at the mouth from every slack joint (torque changes sign or comes within 5% of stall of zero; 20 arcmin at the horn / gear reduction, plus 0.2 mm at a printed gear's pitch circle) within the cup's inner radius minus the bottle neck's radius (28 mm), and the mouth above the rim by the same error. Servo gains assumed: stall torque at 2 deg of error (out/kinematics.json) |
| `deflection` | not scored | first-order stiffness of forearm and elbow |
| `design_intent` | not scored | renders, BOM, annotations, NOTES.md |
| `dead_cuts_in_source` | info | diagnostic only |

## What failed

### `printed_parts_flat_on_bed`

each printed part, as exported, rests on a flat face: at least 50 mm² of down-facing area within 0.2 mm of z = 0.0 (out/parts/*.stl).

```json
{
 "files": 16,
 "failed": ["parts/forearm_root.stl", "parts/upper_arm_a.stl"],
 "min_files": 1,
 "per_file": {
  "parts/forearm_root.stl": {
   "status": "fail",
   "detail": {
    "area_mm2": 11.19,
    "min_area_mm2": 50,
    "levels": [
     {"z": 0.0, "area_mm2": 7.596, "up_area_mm2": 0.0, "down_area_mm2": 7.596},
     {"z": 0.0029, "area_mm2": 3.5935, "up_area_mm2": 0.0, "down_area_mm2": 3.5935}
    ]
   }
  },
  "parts/upper_arm_a.stl": {
   "status": "fail",
   "detail": {
    "area_mm2": 19.11,
    "min_area_mm2": 50,
    "levels": [
     {"z": 0.0, "area_mm2": 14.0195, "up_area_mm2": 0.0, "down_area_mm2": 14.0195},
     {"z": 0.0001, "area_mm2": 0.8269, "up_area_mm2": 0.0, "down_area_mm2": 0.8269},
     {"z": 0.0011, "area_mm2": 4.2636, "up_area_mm2": 0.0, "down_area_mm2": 4.2636}
    ]
   }
  }
 }
}
```

### `reach_and_pour`

out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json).

Failed conditions: `no_collisions`.

```json
{
 "checks": {
  "no_collisions": false,
  "within_limits": true,
  "grasp_contact": true,
  "pour_reaches_min_tilt": true,
  "pour_mouth_over_cup": true
 },
 "errors": [],
 "warnings": [],
 "grasp": {
  "links_in_contact": ["jaw_left", "jaw_right"],
  "bodies": {"jaw_left": ["jaw_left"], "jaw_right": ["jaw_right"]},
  "tol_mm": 1.0
 },
 "pour": {
  "max_tilt_deg": 115.0,
  "min_tilt_deg": 110.0,
  "spill_tilt_deg": 70.0,
  "rim_margin_mm": 5.0,
  "violations": [],
  "peak_motor": {"pct_stall": 21.7, "at": "place@0.75", "motor": "a2m"},
  "min_stability_margin": {"mm": 191.9, "at": "place@0.75"}
 },
 "collisions": {
  "a3_pinion / forearm_root": {"count": 65, "first": "pregrasp@1.00", "last": "release@1.00"},
  "screw_m2_5x8-8 / forearm_root": {"count": 3, "first": "pregrasp@1.00", "last": "approach@0.25"},
  "turret / screw_m4x30-3": {"count": 65, "first": "pregrasp@1.00", "last": "release@1.00"},
  "upper_arm_b / screw_m4x30-11": {"count": 65, "first": "pregrasp@1.00", "last": "release@1.00"},
  "upper_arm_b / screw_m4x30-12": {"count": 3, "first": "pregrasp@1.00", "last": "approach@0.25"}
 }
}
```

### `range_of_motion`

each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json).

Failed conditions: `declared_limits_self_collision_free`.

```json
{
 "checks": {"declared_limits_self_collision_free": false},
 "errors": [],
 "warnings": [],
 "rom_sweeps": {
  "a2": {
   "declared": [-100.0, 60.0],
   "from": 0.0,
   "upper": {
    "self_collision_at": 24.0,
    "self_pairs": [["turret", "screw_m4x30-6"]],
    "table_contact_at": 19.0,
    "table_bodies": ["jaw_left", "jaw_right"]
   },
   "lower": {
    "self_collision_at": -3.0,
    "self_pairs": [["turret", "screw_m4x30-3"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "self_free": [-2.0, 23.0],
   "full_turn": false,
   "declared_inside_self_free": false,
   "declared_clear_of_table": false
  },
  "a3": {
   "declared": [-135.0, 135.0],
   "from": 0.0,
   "upper": {
    "self_collision_at": 42.0,
    "self_pairs": [["upper_arm_b", "screw_m4x30-11"]],
    "table_contact_at": 32.0,
    "table_bodies": ["jaw_left", "jaw_right"]
   },
   "lower": {
    "self_collision_at": -42.0,
    "self_pairs": [["upper_arm_b", "screw_m4x30-8"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "self_free": [-41.0, 41.0],
   "full_turn": false,
   "declared_inside_self_free": false,
   "declared_clear_of_table": false
  },
  "a5": {
   "declared": [-110.0, 110.0],
   "from": 0.0,
   "upper": {
    "self_collision_at": 92.0,
    "self_pairs": [["forearm", "wrist"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "lower": {
    "self_collision_at": -97.0,
    "self_pairs": [["forearm", "wrist"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "self_free": [-96.0, 91.0],
   "full_turn": false,
   "declared_inside_self_free": false,
   "declared_clear_of_table": true
  }
 },
 "rom_samples": {
  "samples": 600,
  "dofs": ["a1", "a2", "a3", "a4", "a5", "a6"],
  "self_collision_fraction": 0.843,
  "table_contact_fraction": 0.267,
  "free": 81,
  "colliding_link_pairs": {
   "forearm_root / upper_arm": 615,
   "turret / upper_arm": 529,
   "base / wrist": 401,
   "base / forearm_root": 401,
   "base / forearm": 324,
   "a3_pinion / forearm_root": 320,
   "base / upper_arm": 274,
   "forearm / wrist": 197,
   "base / hand": 154,
   "base / jaw_left": 31
  }
 }
}
```

