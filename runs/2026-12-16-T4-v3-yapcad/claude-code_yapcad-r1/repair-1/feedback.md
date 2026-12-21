# Score of your design, for repair round 1

**Verdict: FAIL.** Gates 7/7, checks 10/13 scored.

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

### `assembly_bodies_watertight`

interference checks need closed bodies; stand-ins included (out/assembly/*.stl).

```json
{
 "files": 173,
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
    "net_volume_mm3": 84648.61780624896,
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
    "net_volume_mm3": 84648.61806049115,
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
    "net_volume_mm3": 84648.62625931147,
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
    "net_volume_mm3": 84648.60950104026,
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
    "net_volume_mm3": 84648.63001572387,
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
    "net_volume_mm3": 84648.60445064359,
    "triangles": 34694,
    "degenerate_triangles": 0,
    "closed_without_degenerate": null
   }
  },
  "assembly/servo_mx106r-7.stl": {
   "status": "fail",
   "detail": {
    "island_count": 1,
    "watertight": false,
    "orientation_ok": true,
    "cavity_count": 0,
    "net_volume_mm3": 84648.58922464798,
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
 "files": 15,
 "failed": ["parts/turret.stl"],
 "min_files": 1,
 "per_file": {
  "parts/turret.stl": {
   "status": "fail",
   "detail": {
    "area_mm2": 31.23,
    "min_area_mm2": 50,
    "levels": [
     {"z": 0.0, "area_mm2": 22.9924, "up_area_mm2": 0.0, "down_area_mm2": 22.9924},
     {"z": 0.0004, "area_mm2": 5.7703, "up_area_mm2": 0.0, "down_area_mm2": 5.7703},
     {"z": 0.001, "area_mm2": 2.4644, "up_area_mm2": 0.0, "down_area_mm2": 2.4644}
    ]
   }
  }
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
   "duration_s": 12.57,
   "time_scale": 3.207,
   "peak_utilisation": 0.746,
   "limiting_motor": "a1",
   "motors": {
    "a1": {
     "utilisation": 0.746,
     "t_s": 5.564,
     "torque_Nm": 5.728,
     "speed_rad_s": 0.407,
     "peak_speed_frac_no_load": 0.173
    },
    "a2_motor": {
     "utilisation": 0.392,
     "t_s": 12.028,
     "torque_Nm": -2.421,
     "speed_rad_s": -1.245,
     "peak_speed_frac_no_load": 0.312
    },
    "a3_motor": {
     "utilisation": 0.171,
     "t_s": 2.224,
     "torque_Nm": 1.059,
     "speed_rad_s": 1.231,
     "peak_speed_frac_no_load": 0.312
    },
    "a4": {
     "utilisation": 0.101,
     "t_s": 5.08,
     "torque_Nm": -0.849,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.194,
     "t_s": 6.316,
     "torque_Nm": -1.558,
     "speed_rad_s": -0.213,
     "peak_speed_frac_no_load": 0.087
    },
    "a6": {
     "utilisation": 0.033,
     "t_s": 9.066,
     "torque_Nm": 0.225,
     "speed_rad_s": 0.865,
     "peak_speed_frac_no_load": 0.312
    },
    "g1": {
     "utilisation": 0.006,
     "t_s": 2.51,
     "torque_Nm": 0.041,
     "speed_rad_s": 0.795,
     "peak_speed_frac_no_load": 0.312
    }
   },
   "horn_peak_N": {"a2_motor": 137.9, "a3_motor": 75.5},
   "cop_margin_mm": 147.2,
   "forward": {
    "tool_error_max_mm": 8.4,
    "tool_error_final_mm": 2.72,
    "saturated_fraction": {"a1": 0.0, "a2_motor": 0.0, "a3_motor": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 12.421},
     "a2_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.926},
     "a3_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.511},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.081},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.089},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.299},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.222}
    }
   },
   "carried_kg": 0.52
  },
  "move_a1_1kg": {
   "feasible": true,
   "duration_s": 2.97,
   "time_scale": 1.338,
   "peak_utilisation": 0.79,
   "limiting_motor": "a1",
   "motors": {
    "a1": {
     "utilisation": 0.79,
     "t_s": 0.98,
     "torque_Nm": 2.761,
     "speed_rad_s": 2.75,
     "peak_speed_frac_no_load": 0.747
    },
    "a2_motor": {
     "utilisation": 0.445,
     "t_s": 2.886,
     "torque_Nm": -3.738,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a3_motor": {
     "utilisation": 0.28,
     "t_s": 2.886,
     "torque_Nm": 2.354,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.008,
     "t_s": 2.33,
     "torque_Nm": -0.066,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.252,
     "t_s": 2.86,
     "torque_Nm": -2.114,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.006,
     "t_s": 0.674,
     "torque_Nm": -0.054,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.0,
     "t_s": 0.822,
     "torque_Nm": 0.003,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"a2_motor": 197.9, "a3_motor": 124.5},
   "cop_margin_mm": -2.7,
   "forward": {
    "tool_error_max_mm": 12.47,
    "tool_error_final_mm": 5.89,
    "saturated_fraction": {"a1": 0.0, "a2_motor": 0.0, "a3_motor": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 19.73},
     "a2_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 5.335},
     "a3_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.746},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.35},
     "a5": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.092},
     "a6": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.29},
     "g1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.222}
    }
   },
   "range_deg": [-160.0, 160.0]
  },
  "move_a2_1kg": {
   "feasible": true,
   "duration_s": 7.21,
   "time_scale": 1.791,
   "peak_utilisation": 0.771,
   "limiting_motor": "a2_motor",
   "motors": {
    "a1": {
     "utilisation": 0.0,
     "t_s": 2.844,
     "torque_Nm": 0.001,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a2_motor": {
     "utilisation": 0.771,
     "t_s": 2.63,
     "torque_Nm": -3.373,
     "speed_rad_s": -2.26,
     "peak_speed_frac_no_load": 0.558
    },
    "a3_motor": {
     "utilisation": 0.286,
     "t_s": 1.568,
     "torque_Nm": 2.401,
     "speed_rad_s": -0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a4": {
     "utilisation": 0.007,
     "t_s": 1.538,
     "torque_Nm": -0.062,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a5": {
     "utilisation": 0.257,
     "t_s": 1.568,
     "torque_Nm": -2.159,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "a6": {
     "utilisation": 0.006,
     "t_s": 1.538,
     "torque_Nm": -0.053,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    },
    "g1": {
     "utilisation": 0.0,
     "t_s": 4.398,
     "torque_Nm": -0.001,
     "speed_rad_s": 0.0,
     "peak_speed_frac_no_load": 0.0
    }
   },
   "horn_peak_N": {"a2_motor": 201.8, "a3_motor": 127.0},
   "cop_margin_mm": 62.9,
   "forward": {
    "tool_error_max_mm": 6.01,
    "tool_error_final_mm": 4.16,
    "saturated_fraction": {"a1": 0.0, "a2_motor": 0.0, "a3_motor": 0.0, "a4": 0.0, "a5": 0.0, "a6": 0.0, "g1": 0.0},
    "gains": {
     "a1": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 19.415},
     "a2_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 5.335},
     "a3_motor": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 3.746},
     "a4": {"kp_Nm_per_rad": 240.6, "kd_Nms_per_rad": 2.35},
... (cut)
```

