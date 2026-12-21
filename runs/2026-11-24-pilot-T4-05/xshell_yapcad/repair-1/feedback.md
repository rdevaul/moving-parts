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
| `assembly_bodies_watertight` | fail | interference checks need closed bodies; stand-ins included (out/assembly/*.stl) |
| `printed_parts_flat_on_bed` | fail | each printed part, as exported, rests on a flat face: at least 50 mm² of down-facing area within 0.2 mm of z = 0.0 (out/parts/*.stl) |
| `kuka_dof` | not scored | six actuated revolute joints in a KUKA chain (axis directions), plus the gripper |
| `fk_from_annotations` | pass | FK from kinematics.json reproduces the tool_point the agent states on each pour waypoint, within 1 mm (out/pour.json) |
| `static_stability` | pass | system centre of mass, payload included, inside the root link's footprint at the load pose and every pour sample (out/pour.json) |
| `interference_assembled_pose` | not scored | the replay allows every contact present in the assembled pose; this check would judge those contacts (press fits, gear meshes) against intent |
| `servo_mounting_pattern` | not scored | COTS pattern check against cots/catalog.json |
| `mass_per_part` | not scored | the replay computes masses (see actuator_torque); no per-part pass condition yet |
| `actuator_torque` | pass | quasi-static holding torque per motor, through the mimic gear ratios (ideal gears), under 80% of the 12 V MX-106R stall torque with 1 kg at >= 0.75 m and along the pour; masses from the meshes (PET-G at 60% fill, catalog servo mass, steel otherwise) (out/pour.json) |
| `reach_and_pour` | pass | out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json) |
| `range_of_motion` | fail | each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json) |
| `static_loads_workspace` | pass | 1 kg at the tool point at the load pose and at every collision-free random pose: holding torque under 80% of the 12 V stall, centre of pressure inside the base footprint, and the gear-mesh force on each pinion carried by its servo horn alone (no bearing body touching it in the assembled pose) under the horn's catalog radial rating (out/kinematics.json) |
| `dynamic_loads` | pass | the pour (bottle carried from the grasp) and a full-range move of each arm joint with 1 kg, as rest-to-rest minimum-jerk segments, at the fastest timing that keeps every motor within 80% of its torque-speed line (inverse dynamics, rotor inertia reflected through the 225:1 servo gearbox); at that timing the dynamic centre of pressure inside the footprint and the horn-only pinions under the horn rating. A forward simulation with servo-like PD control reports tracking, not judged (out/kinematics.json) |
| `pour_precision` | pass | in the pour's forward simulation at its fastest feasible timing, at every sample tilted 70 deg or more: the planned mouth's distance from the cup axis + the simulated mouth tracking error + backlash play at the mouth from every slack joint (torque changes sign or comes within 5% of stall of zero; 20 arcmin at the horn / gear reduction, plus 0.2 mm at a printed gear's pitch circle) within the cup's inner radius minus the bottle neck's radius (28 mm), and the mouth above the rim by the same error. Servo gains assumed: stall torque at 2 deg of error (out/kinematics.json) |
| `deflection` | not scored | first-order stiffness of forearm and elbow |
| `design_intent` | not scored | renders, BOM, annotations, NOTES.md |
| `dead_cuts_in_source` | info | diagnostic only |

## What failed

### `assembly_bodies_watertight`

interference checks need closed bodies; stand-ins included (out/assembly/*.stl).

```json
{
 "files": 179,
 "failed": [
  "assembly/servo_mx106r-1.stl",
  "assembly/servo_mx106r-2.stl",
  "assembly/servo_mx106r-3.stl",
  "assembly/servo_mx106r-4.stl",
  "assembly/servo_mx106r-5.stl",
  "assembly/servo_mx106r-6.stl",
  "assembly/servo_mx106r-7.stl"
 ],
 "min_files": 1,
 "per_file": {
  "assembly/servo_mx106r-1.stl": {
   "status": "fail",
   "detail": {
    "island_count": 2,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.61787300021,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-2.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.6188195265,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-3.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.61973078357,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-4.stl": {
   "status": "fail",
   "detail": {
    "island_count": 2,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.62130254382,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-5.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.62602290636,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-6.stl": {
   "status": "fail",
   "detail": {
    "island_count": 2,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.62184155773,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-7.stl": {
   "status": "fail",
   "detail": {
    "island_count": 2,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.62217945338,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  }
 }
}
```

### `printed_parts_flat_on_bed`

each printed part, as exported, rests on a flat face: at least 50 mm² of down-facing area within 0.2 mm of z = 0.0 (out/parts/*.stl).

```json
{
 "files": 17,
 "failed": ["parts/elbow.stl"],
 "min_files": 1,
 "per_file": {
  "parts/elbow.stl": {"status": "fail", "detail": {"area_mm2": 0.0, "min_area_mm2": 50, "levels": []}}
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
  "g1": {
   "declared": [-5.0, 25.0],
   "from": 0.0,
   "upper": {
    "self_collision_at": 21.0,
    "self_pairs": [["finger_a", "finger_b"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "lower": {
    "self_collision_at": -119.0,
    "self_pairs": [["gripper_base", "finger_a"], ["gripper_base", "finger_b"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "self_free": [-118.0, 20.0],
   "full_turn": false,
   "declared_inside_self_free": false,
   "declared_clear_of_table": true
  }
 },
 "rom_samples": {
  "samples": 600,
  "dofs": ["a1", "a2", "a3", "a4", "a5", "a6"],
  "self_collision_fraction": 0.075,
  "table_contact_fraction": 0.22,
  "free": 468,
  "colliding_link_pairs": {
   "base / wrist": 128,
   "base / forearm": 101,
   "base / gripper": 82,
   "base / finger_a": 24,
   "base / finger_b": 15,
   "finger_b / turret": 4
  }
 }
}
```

