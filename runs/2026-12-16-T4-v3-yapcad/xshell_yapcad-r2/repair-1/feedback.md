# Score of your design, for repair round 1

**Verdict: FAIL.** Gates 7/7, checks 11/13 scored.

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
| `total_mass` | pass | the robot, every body in out/assembly/ (arm and base; the 1 kg payload not included), weighs at most 10 kg, with masses from the meshes as for actuator_torque. Added 2026-12-15, so that stability at full reach comes from the design and not from unlimited ballast (out/pour.json) |
| `interference_assembled_pose` | not scored | the replay allows every contact present in the assembled pose; this check would judge those contacts (press fits, gear meshes) against intent |
| `servo_mounting_pattern` | not scored | COTS pattern check against cots/catalog.json |
| `mass_per_part` | not scored | the replay computes masses (see actuator_torque); no per-part pass condition yet |
| `actuator_torque` | pass | quasi-static holding torque per motor, through the mimic gear ratios (ideal gears), under 80% of the 12 V MX-106R stall torque with 1 kg at >= 0.75 m (0.01 mm allowed for float noise) and along the pour; masses from the meshes (PET-G at 60% fill, catalog servo mass, steel otherwise) (out/pour.json) |
| `reach_and_pour` | pass | out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json) |
| `range_of_motion` | pass | each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json) |
| `required_range_of_motion` | pass | added 2026-12-13 (scorers/rom_required.py), so that a self-collision cannot be fixed by narrowing a limit: a1, a4 and a6 declare at least 300 deg; a2 at least 150 deg, with the upper arm pointing straight up inside it; a5 covers wrist pitch -90 to +90 deg from in line with the forearm; and two poses from out/pour.json "poses": folded, an elbow included angle of 40 deg or less, and top_pick, the tool axis within 5 deg of straight down with the tool point 300 mm from a1's axis and 100 mm above the surface (2 mm). Angles come from the arm's geometry, not the joint values; spans are swept with the other joints at the load pose; each pose within every joint's limits, free of self-collision and clear of the surface (out/pour.json) |
| `static_loads_workspace` | pass | 1 kg at the tool point at the load pose and at every collision-free random pose: holding torque under 80% of the 12 V stall, centre of pressure inside the base footprint, and the gear-mesh force on each pinion carried by its servo horn alone (no bearing body touching it in the assembled pose) under the horn's catalog radial rating (out/kinematics.json) |
| `dynamic_loads` | fail | the pour (bottle carried from the grasp) and a full-range move of each arm joint with 1 kg, as rest-to-rest minimum-jerk segments, at the fastest timing that keeps every motor within 80% of its torque-speed line (inverse dynamics, rotor inertia reflected through the 225:1 servo gearbox); at that timing the dynamic centre of pressure inside the footprint and the horn-only pinions under the horn rating. A forward simulation with servo-like PD control reports tracking, not judged (out/kinematics.json) |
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
 "failed": ["parts/forearm_rear.stl", "parts/wrist.stl"],
 "min_files": 1,
 "per_file": {
  "parts/forearm_rear.stl": {"status": "fail", "detail": {"area_mm2": 0.0, "min_area_mm2": 50, "levels": []}},
  "parts/wrist.stl": {"status": "fail", "detail": {"area_mm2": 0.0, "min_area_mm2": 50, "levels": []}}
 }
}
```

### `dynamic_loads`

the pour (bottle carried from the grasp) and a full-range move of each arm joint with 1 kg, as rest-to-rest minimum-jerk segments, at the fastest timing that keeps every motor within 80% of its torque-speed line (inverse dynamics, rotor inertia reflected through the 225:1 servo gearbox); at that timing the dynamic centre of pressure inside the footprint and the horn-only pinions under the horn rating. A forward simulation with servo-like PD control reports tracking, not judged (out/kinematics.json).

Failed conditions: `dynamic_tipping`.

```json
{
 "checks": {"dynamic_feasible": true, "dynamic_tipping": false, "horn_radial_dynamic": true},
 "errors": [],
 "warnings": [],
 "dynamics": {
  "pour": {
   "feasible": true,
   "duration_s": 5.44,
   "time_scale": 1.594,
   "peak_utilisation": 0.784,
   "limiting_motor": "p2",
   "motors": {
    "a1": {
     "utilisation": 0.653,
     "t_s": 1.874,
     "torque_Nm": -3.713,
     "speed_rad_s": -1.523,
     "peak_speed_frac_no_load": 0.552
    },
    "p2": {
     "utilisation": 0.784,
     "t_s": 3.124,
     "torque_Nm": -3.85,
     "speed_rad_s": -1.956,
     "peak_speed_frac_no_load": 0.627
    },
    "p3": {
     "utilisation": 0.31,
     "t_s": 3.834,
     "torque_Nm": -2.346,
     "speed_rad_s": -0.47,
     "peak_speed_frac_no_load": 0.555
    },
    "a4": {
     "utilisation": 0.224,
     "t_s": 3.956,
     "torque_Nm": 1.784,
     "speed_rad_s": 0.239,
     "peak_speed_frac_no_load": 0.627
    },
    "a5": {
     "utilisation": 0.34,
     "t_s": 3.034,
     "torque_Nm": 2.856,
     "speed_rad_s": -0.122,
     "peak_speed_frac_no_load": 0.219
    },
    "a6": {
     "utilisation": 0.176,
     "t_s": 3.838,
     "torque_Nm": 0.883,
     "speed_rad_s": 1.896,
     "peak_speed_frac_no_load": 0.627
    },
    "g1": {
     "utilisation": 0.028,
     "t_s": 0.496,
     "torque_Nm": -0.133,
     "speed_rad_s": -2.058,
     "peak_speed_frac_no_load": 0.627
    }
   },
   "horn_peak_N": {"p2": 269.6, "p3": 144.3},
   "cop_margin_mm": 97.6,
   "forward": {
    "tool_error_max_mm": 9.1,
    "tool_error_final_mm": 2.88,
    "saturated_fraction": {"a1": 0.0, "p2": 0.0, "p3": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 11.975},
     "p2": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 4.404},
     "p3": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.714},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.274},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.359},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.334},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.213}
    }
   },
   "carried_kg": 0.52
  },
  "move_a1_1kg": {
   "feasible": true,
   "duration_s": 3.07,
   "time_scale": 1.338,
   "peak_utilisation": 0.761,
   "limiting_motor": "a1",
   "motors": {
    "a1": {
     "utilisation": 0.761,
     "t_s": 1.01,
     "torque_Nm": 2.663,
     "speed_rad_s": 2.749,
     "peak_speed_frac_no_load": 0.747
    },
    "p2": {
     "utilisation": 0.548,
     "t_s": 0.106,
     "torque_Nm": -4.607,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "p3": {
     "utilisation": 0.303,
     "t_s": 2.94,
     "torque_Nm": -2.545,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.009,
     "t_s": 0.622,
     "torque_Nm": 0.079,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.287,
     "t_s": 2.928,
     "torque_Nm": 2.408,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.008,
     "t_s": 0.61,
     "torque_Nm": 0.07,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.0,
     "t_s": 1.53,
     "torque_Nm": 0.001,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"p2": 280.6, "p3": 155.0},
   "cop_margin_mm": -8.7,
   "forward": {
    "tool_error_max_mm": 13.34,
    "tool_error_final_mm": 8.14,
    "saturated_fraction": {"a1": 0.0, "p2": 0.0, "p3": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 19.582},
     "p2": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 6.484},
     "p3": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.985},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.39},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.368},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.328},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.213}
    }
   },
   "range_deg": [-165.0, 165.0]
  },
  "move_a2_1kg": {
   "feasible": true,
   "duration_s": 6.99,
   "time_scale": 2.54,
   "peak_utilisation": 0.781,
   "limiting_motor": "p2",
   "motors": {
    "a1": {
     "utilisation": 0.0,
     "t_s": 2.818,
     "torque_Nm": 0.002,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "p2": {
     "utilisation": 0.781,
     "t_s": 2.446,
     "torque_Nm": -4.42,
     "speed_rad_s": -1.537,
     "peak_speed_frac_no_load": 0.394
    },
    "p3": {
     "utilisation": 0.308,
     "t_s": 1.684,
     "torque_Nm": -2.591,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.007,
     "t_s": 1.646,
     "torque_Nm": 0.059,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.292,
     "t_s": 1.734,
     "torque_Nm": 2.455,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.007,
     "t_s": 1.646,
     "torque_Nm": 0.058,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.0,
     "t_s": 4.638,
     "torque_Nm": -0.002,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"p2": 285.6, "p3": 157.8},
   "cop_margin_mm": 55.5,
   "forward": {
    "tool_error_max_mm": 8.29,
    "tool_error_final_mm": 4.02,
    "saturated_fraction": {"a1": 0.0, "p2": 0.0, "p3": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 19.125},
     "p2": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 6.484},
     "p3": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.985},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.39},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.368},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.328},
     "g1": {"kp_Nm_pe
... (cut)
```

