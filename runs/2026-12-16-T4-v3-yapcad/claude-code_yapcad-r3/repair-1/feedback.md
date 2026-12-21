# Score of your design, for repair round 1

**Verdict: FAIL.** Gates 5/7, checks 11/13 scored.

The scorer copied your workspace, ran `./build.sh` from a clean copy twice, and checked the result. Checks marked not scored are not part of the verdict.

## Gates

| Gate | Status | What it tests |
|---|---|---|
| `compiles` | fail | ./build.sh runs to completion from a clean copy of the workspace |
| `determinism` | fail | two clean rebuilds and the shipped out/ are byte-identical |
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
| `printed_parts_flat_on_bed` | pass | each printed part, as exported, rests on a flat face: at least 50 mm² of down-facing area within 0.2 mm of z = 0.0 (out/parts/*.stl) |
| `kuka_dof` | not scored | six actuated revolute joints in a KUKA chain (axis directions), plus the gripper |
| `fk_from_annotations` | pass | FK from kinematics.json reproduces the tool_point the agent states on each pour waypoint, within 1 mm (out/pour.json) |
| `static_stability` | pass | system centre of mass, payload included, inside the root link's footprint at the load pose and every pour sample (out/pour.json) |
| `total_mass` | pass | the robot, every body in out/assembly/ (arm and base; the 1 kg payload not included), weighs at most 10 kg, with masses from the meshes as for actuator_torque. Added 2026-12-15, so that stability at full reach comes from the design and not from unlimited ballast (out/pour.json) |
| `interference_assembled_pose` | not scored | the replay allows every contact present in the assembled pose; this check would judge those contacts (press fits, gear meshes) against intent |
| `servo_mounting_pattern` | not scored | COTS pattern check against cots/catalog.json |
| `mass_per_part` | not scored | the replay computes masses (see actuator_torque); no per-part pass condition yet |
| `actuator_torque` | pass | quasi-static holding torque per motor, through the mimic gear ratios (ideal gears), under 80% of the 12 V MX-106R stall torque with 1 kg at >= 0.75 m (0.01 mm allowed for float noise) and along the pour; masses from the meshes (PET-G at 60% fill, catalog servo mass, steel otherwise) (out/pour.json) |
| `reach_and_pour` | fail | out/pour.json replayed: no new collisions, joints within limits, the bottle touched by two gripper links at the grasp, the mouth over the cup past 70 deg of tilt, tilt reaching 110 deg (out/pour.json) |
| `range_of_motion` | pass | each output joint swept alone from the load pose in 1 deg steps on the exact assembly meshes; its declared limits inside the self-collision-free range. Random whole-arm poses inside the limits are reported, not judged (out/kinematics.json) |
| `required_range_of_motion` | pass | added 2026-12-13 (scorers/rom_required.py), so that a self-collision cannot be fixed by narrowing a limit: a1, a4 and a6 declare at least 300 deg; a2 at least 150 deg, with the upper arm pointing straight up inside it; a5 covers wrist pitch -90 to +90 deg from in line with the forearm; and two poses from out/pour.json "poses": folded, an elbow included angle of 40 deg or less, and top_pick, the tool axis within 5 deg of straight down with the tool point 300 mm from a1's axis and 100 mm above the surface (2 mm). Angles come from the arm's geometry, not the joint values; spans are swept with the other joints at the load pose; each pose within every joint's limits, free of self-collision and clear of the surface (out/pour.json) |
| `static_loads_workspace` | pass | 1 kg at the tool point at the load pose and at every collision-free random pose: holding torque under 80% of the 12 V stall, centre of pressure inside the base footprint, and the gear-mesh force on each pinion carried by its servo horn alone (no bearing body touching it in the assembled pose) under the horn's catalog radial rating (out/kinematics.json) |
| `dynamic_loads` | fail | the pour (bottle carried from the grasp) and a full-range move of each arm joint with 1 kg, as rest-to-rest minimum-jerk segments, at the fastest timing that keeps every motor within 80% of its torque-speed line (inverse dynamics, rotor inertia reflected through the 225:1 servo gearbox); at that timing the dynamic centre of pressure inside the footprint and the horn-only pinions under the horn rating. A forward simulation with servo-like PD control reports tracking, not judged (out/kinematics.json) |
| `pour_precision` | pass | in the pour's forward simulation at its fastest feasible timing, at every sample tilted 70 deg or more: the planned mouth's distance from the cup axis + the simulated mouth tracking error + backlash play at the mouth from every slack joint (torque changes sign or comes within 5% of stall of zero; 20 arcmin at the horn / gear reduction, plus 0.2 mm at a printed gear's pitch circle) within the cup's inner radius minus the bottle neck's radius (28 mm), and the mouth above the rim by the same error. Servo gains assumed: stall torque at 2 deg of error (out/kinematics.json) |
| `deflection` | not scored | first-order stiffness of forearm and elbow |
| `design_intent` | not scored | renders, BOM, annotations, NOTES.md |
| `dead_cuts_in_source` | info | diagnostic only |

## What failed

### `compiles`

./build.sh runs to completion from a clean copy of the workspace.

```json
{
 "exit_code": 1,
 "seconds": 597.25,
 "stderr_tail": "Traceback (most recent call last):\n  File \"/tmp/cadbakeoff-score-x3aw5gr8/ws/tools/build_arm.py\", line 369, in <module>\n    main()\n  File \"/tmp/cadbakeoff-score-x3aw5gr8/ws/tools/build_arm.py\", line 352, in main\n    pose_renders(asm, names, links, link_of, world, kin)\n    ^^^^^^^^^^^^\nNameError: name 'pose_renders' is not defined\n"
}
```

### `determinism`

two clean rebuilds and the shipped out/ are byte-identical.

```json
{
 "rebuilds_differ": [],
 "rebuild_differs_from_shipped": [
  "renders/pour_grasp_front.png",
  "renders/pour_grasp_iso.png",
  "renders/pour_tilt125_front.png",
  "renders/pour_tilt125_iso.png",
  "renders/pour_tilt90_front.png",
  "renders/pour_tilt90_iso.png"
 ],
 "files": 211,
 "stl_geometry_of_differing_files": {}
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
  "links_in_contact": ["gripper", "jaw_a", "jaw_b"],
  "bodies": {"gripper": ["gripper_base"], "jaw_a": ["finger_a"], "jaw_b": ["finger_b"]},
  "tol_mm": 1.0
 },
 "pour": {
  "max_tilt_deg": 125.0,
  "min_tilt_deg": 110.0,
  "spill_tilt_deg": 70.0,
  "rim_margin_mm": 5.0,
  "violations": [],
  "peak_motor": {"pct_stall": 20.5, "at": "grasp@1.00", "motor": "a2m"},
  "min_stability_margin": {"mm": 132.5, "at": "grasp@1.00"}
 },
 "collisions": {
  "forearm / gripper_base": {"count": 53, "first": "pour030.0@0.88", "last": "back025.0@0.12"},
  "gripper_base / bottle": {"count": 8, "first": "insert@1.00", "last": "grasp@0.88"}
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
   "duration_s": 11.27,
   "time_scale": 1.689,
   "peak_utilisation": 0.789,
   "limiting_motor": "a1",
   "motors": {
    "a1": {
     "utilisation": 0.789,
     "t_s": 10.804,
     "torque_Nm": -6.298,
     "speed_rad_s": -0.234,
     "peak_speed_frac_no_load": 0.112
    },
    "a2m": {
     "utilisation": 0.664,
     "t_s": 10.648,
     "torque_Nm": 2.694,
     "speed_rad_s": 2.435,
     "peak_speed_frac_no_load": 0.592
    },
    "a3m": {
     "utilisation": 0.128,
     "t_s": 2.214,
     "torque_Nm": 0.515,
     "speed_rad_s": 2.463,
     "peak_speed_frac_no_load": 0.592
    },
    "a4": {
     "utilisation": 0.067,
     "t_s": 4.464,
     "torque_Nm": 0.53,
     "speed_rad_s": 0.271,
     "peak_speed_frac_no_load": 0.117
    },
    "a5": {
     "utilisation": 0.186,
     "t_s": 4.634,
     "torque_Nm": 1.529,
     "speed_rad_s": 0.095,
     "peak_speed_frac_no_load": 0.319
    },
    "a6": {
     "utilisation": 0.094,
     "t_s": 5.672,
     "torque_Nm": 0.597,
     "speed_rad_s": 1.166,
     "peak_speed_frac_no_load": 0.418
    },
    "g1": {
     "utilisation": 0.027,
     "t_s": 2.522,
     "torque_Nm": 0.135,
     "speed_rad_s": 1.889,
     "peak_speed_frac_no_load": 0.592
    }
   },
   "horn_peak_N": {"a2m": 202.9, "a3m": 48.5},
   "cop_margin_mm": 72.2,
   "forward": {
    "tool_error_max_mm": 5.21,
    "tool_error_final_mm": 1.45,
    "saturated_fraction": {"a1": 0.0, "a2m": 0.0, "a3m": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 15.691},
     "a2m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.775},
     "a3m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.453},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.448},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.658},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.299},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.214}
    }
   },
   "carried_kg": 0.52
  },
  "move_a1_1kg": {
   "feasible": true,
   "duration_s": 3.25,
   "time_scale": 1.419,
   "peak_utilisation": 0.672,
   "limiting_motor": "a1",
   "motors": {
    "a1": {
     "utilisation": 0.672,
     "t_s": 1.032,
     "torque_Nm": 2.655,
     "speed_rad_s": 2.496,
     "peak_speed_frac_no_load": 0.705
    },
    "a2m": {
     "utilisation": 0.354,
     "t_s": 2.964,
     "torque_Nm": 2.972,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a3m": {
     "utilisation": 0.236,
     "t_s": 2.964,
     "torque_Nm": 1.982,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.008,
     "t_s": 0.55,
     "torque_Nm": 0.067,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.191,
     "t_s": 2.978,
     "torque_Nm": 1.608,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.006,
     "t_s": 2.232,
     "torque_Nm": -0.049,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.0,
     "t_s": 1.582,
     "torque_Nm": -0.004,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"a2m": 181.0, "a3m": 120.8},
   "cop_margin_mm": -4.3,
   "forward": {
    "tool_error_max_mm": 10.76,
    "tool_error_final_mm": 3.84,
    "saturated_fraction": {"a1": 0.0, "a2m": 0.0, "a3m": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 21.118},
     "a2m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 4.517},
     "a3m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.445},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.45},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.672},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.293},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.214}
    }
   },
   "range_deg": [-165.0, 165.0]
  },
  "move_a2_1kg": {
   "feasible": true,
   "duration_s": 5.03,
   "time_scale": 1.0,
   "peak_utilisation": 0.475,
   "limiting_motor": "a2m",
   "motors": {
    "a1": {
     "utilisation": 0.024,
     "t_s": 3.05,
     "torque_Nm": 0.199,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a2m": {
     "utilisation": 0.475,
     "t_s": 1.576,
     "torque_Nm": -1.037,
     "speed_rad_s": -3.487,
     "peak_speed_frac_no_load": 1.0
    },
    "a3m": {
     "utilisation": 0.246,
     "t_s": 3.928,
     "torque_Nm": 2.063,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.006,
     "t_s": 3.966,
     "torque_Nm": 0.054,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.199,
     "t_s": 3.876,
     "torque_Nm": 1.674,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.004,
     "t_s": 3.954,
     "torque_Nm": -0.035,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.001,
     "t_s": 1.938,
     "torque_Nm": 0.005,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"a2m": 188.4, "a3m": 125.7},
   "cop_margin_mm": 73.5,
   "forward": {
    "tool_error_max_mm": 4.01,
    "tool_error_final_mm": 3.76,
    "saturated_fraction": {"a1": 0.0, "a2m": 0.0, "a3m": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 15.691},
     "a2m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 4.517},
     "a3m": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.445},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.45},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.672},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2
... (cut)
```

