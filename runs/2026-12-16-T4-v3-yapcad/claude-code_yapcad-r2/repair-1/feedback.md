# Score of your design, for repair round 1

**Verdict: FAIL.** Gates 7/7, checks 9/13 scored.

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
| `total_mass` | pass | the robot, every body in out/assembly/ (arm and base; the 1 kg payload not included), weighs at most 10 kg, with masses from the meshes as for actuator_torque. Added 2026-12-15, so that stability at full reach comes from the design and not from unlimited ballast (out/pour.json) |
| `interference_assembled_pose` | not scored | the replay allows every contact present in the assembled pose; this check would judge those contacts (press fits, gear meshes) against intent |
| `servo_mounting_pattern` | not scored | COTS pattern check against cots/catalog.json |
| `mass_per_part` | not scored | the replay computes masses (see actuator_torque); no per-part pass condition yet |
| `actuator_torque` | pass | quasi-static holding torque per motor, through the mimic gear ratios (ideal gears), under 80% of the 12 V MX-106R stall torque with 1 kg at >= 0.75 m (0.01 mm allowed for float noise) and along the pour; masses from the meshes (PET-G at 60% fill, catalog servo mass, steel otherwise) (out/pour.json) |
| `reach_and_pour` | fail | out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json) |
| `range_of_motion` | fail | each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json) |
| `required_range_of_motion` | pass | added 2026-12-13 (scorers/rom_required.py), so that a self-collision cannot be fixed by narrowing a limit: a1, a4 and a6 declare at least 300 deg; a2 at least 150 deg, with the upper arm pointing straight up inside it; a5 covers wrist pitch -90 to +90 deg from in line with the forearm; and two poses from out/pour.json "poses": folded, an elbow included angle of 40 deg or less, and top_pick, the tool axis within 5 deg of straight down with the tool point 300 mm from a1's axis and 100 mm above the surface (2 mm). Angles come from the arm's geometry, not the joint values; spans are swept with the other joints at the load pose; each pose within every joint's limits, free of self-collision and clear of the surface (out/pour.json) |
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
 "files": 181,
 "failed": [
  "assembly/horn_hn05_n102-1.stl",
  "assembly/horn_hn05_n102-2.stl",
  "assembly/horn_hn05_n102-3.stl",
  "assembly/horn_hn05_n102-4.stl",
  "assembly/horn_hn05_n102-5.stl",
  "assembly/horn_hn05_n102-6.stl",
  "assembly/horn_hn05_n102-7.stl",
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
  "assembly/horn_hn05_n102-1.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 1,
    "net_volume_mm3": 1878.4836958765563,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-2.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 1878.4828762852255,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-3.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 1878.4820483966514,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-4.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 1,
    "net_volume_mm3": 1878.483263442089,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-5.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 1878.482155618708,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-6.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 1878.4799661847549,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/horn_hn05_n102-7.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 1,
    "net_volume_mm3": 1878.4890706402184,
    "triangles": 2014,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-1.stl": {
   "status": "fail",
   "detail": {
    "island_count": 2,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.61776066969,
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
    "net_volume_mm3": 84648.61639700584,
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
    "net_volume_mm3": 84648.62644666199,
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
    "net_volume_mm3": 84648.61717795464,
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
    "net_volume_mm3": 84648.61943247957,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-6.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.62825222805,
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
    "net_volume_mm3": 84648.60607018614,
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
 "files": 18,
 "failed": ["parts/upper_arm_b.stl"],
 "min_files": 1,
 "per_file": {
  "parts/upper_arm_b.stl": {
   "status": "fail",
   "detail": {
    "area_mm2": 5.5,
    "min_area_mm2": 50,
    "levels": [{"z": 0.0, "area_mm2": 5.5003, "up_area_mm2": 0.0, "down_area_mm2": 5.5003}]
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
  "links_in_contact": ["jaw_l", "jaw_r"],
  "bodies": {"jaw_l": ["jaw_l"], "jaw_r": ["jaw_r"]},
  "tol_mm": 1.0
 },
 "pour": {
  "max_tilt_deg": 120.0,
  "min_tilt_deg": 110.0,
  "spill_tilt_deg": 70.0,
  "rim_margin_mm": 5.0,
  "violations": [],
  "peak_motor": {"pct_stall": 37.7, "at": "home_again@1.00", "motor": "p2"},
  "min_stability_margin": {"mm": 97.1, "at": "home_again@1.00"}
 },
 "collisions": {"jaw_l / jaw_r": {"count": 108, "first": "open@1.00", "last": "rise_5@1.00"}}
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
   "declared": [-8.0, 35.0],
   "from": 0.0,
   "upper": {
    "self_collision_at": 4.0,
    "self_pairs": [["jaw_l", "jaw_r"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "lower": {
    "self_collision_at": -8.0,
    "self_pairs": [["jaw_l", "jaw_r"]],
    "table_contact_at": null,
    "table_bodies": []
   },
   "self_free": [-7.0, 3.0],
   "full_turn": false,
   "declared_inside_self_free": false,
   "declared_clear_of_table": true
  }
 },
 "rom_samples": {
  "samples": 600,
  "dofs": ["a1", "a2", "a3", "a4", "a5", "a6"],
  "self_collision_fraction": 0.125,
  "table_contact_fraction": 0.24,
  "free": 447,
  "colliding_link_pairs": {
   "base / forearm": 290,
   "base / upper_arm": 104,
   "base / wrist": 61,
   "base / gripper": 25,
   "base / yoke": 21,
   "forearm / gripper": 7,
   "base / jaw_r": 7,
   "base / jaw_l": 5,
   "jaw_l / turret": 2,
   "jaw_r / turret": 1
  }
 }
}
```

