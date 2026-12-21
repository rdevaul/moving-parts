# Cohort v2 (2026-12-11-T4-v2), xshell + yapCAD, rep 3: findings

This is the cell's second attempt. The first, at xshell 8c928af, ended after 20 min when one
response hit max_output_tokens (64000) inside a `run_shell` call. It is void and kept outside the
record. This attempt ran at xshell 4fd9a6e (xshell #189) and repo e3ec968; the other cells ran at
8c928af and b6748e5. The scorer is the same at both commits. The [run page](../README.md) has the
detail.

**Verdict: FAIL** on the first pass, with all 7 gates and 8 of 11 scored checks passing. **Still FAIL
after one repair round** (gates 6/7, checks 10/11, see [Repair round 1](#repair-round-1)). The
repair fixed all three first-pass failures and broke closure on two parts. The three first-pass
failures are each the agent's doing:

- `printed_parts_flat_on_bed`: `forearm_root` and `upper_arm_a` rest on 11.19 mm² and 19.11 mm²
  within 0.2 mm of the bed, against the 50 mm² required. The print rotation put a Ø16 axle boss
  down. The agent's own export check tests closure and single bodies, not bed contact.
- `reach_and_pour`: the replay finds new collisions: `a3_pinion` against `forearm_root` at 65
  samples, and the M4 gear-ring screw heads against `turret` and `upper_arm_b`. The heads stood
  4 mm proud of the gear rings and swept the parent cheeks; the elbow housing swept the A3 pinion
  when the elbow folded. The agent's notes say its full pour replay did not finish.
- `range_of_motion`: a2, a3 and a5 are declared past self-collision. The scorer finds a2 free
  over −2…+23° against −100…+60° declared, a3 over ±41° against ±135°, and a5 over −96…+91°
  against ±110°. The screw heads stopped a2 and a3. The notes say plainly that the limits were
  design values and had not been swept.

## The design

- Six axes. A2 is driven 5:1 (18 T pinion, 90 T ring, module 2) and A3 3:1 (18 T, 54 T). A1, A4,
  A5, A6 and the gripper are direct; the second jaw is geared 1:−1 to the first by 20 T printed
  gears. Each pinion's outboard stub runs in a 6800 bearing, so the horn does not carry the mesh
  force alone.
- Assembled pose is the load pose: arm straight out along +X at z = 270, tool point at
  (751, 0, 270). Shoulder to elbow 295 mm, elbow to wrist 245, wrist centre to tool 211, with a
  spherical wrist and closed-form IK.
- Base plate with four printed legs on the diagonals and a 2.5 kg steel ballast disc in the hub.
  16 printed parts and 175 assembly bodies. The scorer measures the system at 8.87 kg.

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 751 mm | 36.8 % of stall at worst (A2 3.09 N·m, A5 2.66, A3 2.43); 124.8 mm stability margin |
| 1 kg over the workspace (82 poses) | A2 peaks at 36.8 % of stall |
| Pour | tilts to 115°; peak A2 at 21.7 % of stall; collisions as listed above |
| Pour, dynamic | 11.48 s at the fastest feasible timing; A1 limits the pace at 0.74 utilisation |
| Pour precision | worst budget 13.45 mm of 28 (5.0 planned, 2.86 tracking, 5.59 backlash); A1, A4, A6 and g1 slack |
| Range of motion | a2, a3 and a5 declared past self-collision; a1, a4, a6 and g1 free |
| One build | 811 s; two rebuilds and the shipped `out/` are byte-identical over 215 files |

## The run

- 2 h 17 min of the 5 h limit, 88 model rounds, 98 tool calls (`run_shell` 64, `write_file` 16,
  `job_output` 11, `read_file` 4, `view_image` 1, `job_kill` 1, `edit_file` 1). No compactions
  and no provider retries. About $11.70 at list prices (260K output tokens, 19.5M cache reads,
  325K 1-hour cache writes).
- About 23 responses in, one response was again cut off at 64000 output tokens inside a tool call.
  Its visible text was a single sentence, so nearly all of it was thinking. At this pin xshell
  dropped it and continued with a notice (`auto_continued`, `tool_call_cut_off`). The next
  response said it had lost work and would write files in smaller parts. The run then finished
  normally. The 64K tokens are counted above. The long response was the model's; the harness's
  handling of it is what voided the first attempt, and #189 fixed that.
- xshell also auto-continued twice when a background job ended. No other harness problem cost
  the agent time that we could find. It stopped with its pour replay and joint sweeps unfinished
  and well inside the time limit, which is the agent's choice.

## Repair round 1

**FAIL: 6/7 gates, 10/11 checks.** The round was resume mode: the same session, given the scorer's
report ([`repair-1/feedback.md`](repair-1/feedback.md)). It took 28 min, 10 model rounds and 10
tool calls (`run_shell` 9, `job_output` 1). Cost about $1.06 at list prices (11.5K output tokens,
3.4M cache reads, 19K 1-hour cache writes). The changes are in
`repair-1/changes.diff` (withheld) and the score in
[`repair-1/score_cell.json`](repair-1/score_cell.json).

The three reported failures now pass:

- **Bed contact.** `upper_arm_a` and `forearm_root` are rotated 90° about Y to print standing on
  their large end faces.
- **Collisions.** The M4 heads are counterbored 4 mm into both gear rings and the screws shortened
  to M4×25. The rear of the elbow housing is trimmed to clear the A3 pinion. The pregrasp moved
  10 mm closer to the bottle to keep the elbow fold under 110°. The replay finds no collisions.
- **Limits.** The agent swept a2, a3 and a5 on its fields and set a2 −95…+35°, a3 −105…+110° and
  a5 −95…+88°. The scorer's free ranges are −142…+40°, −113…+112° and −96…+91°.

Two checks that passed before now fail, so the gate `printed_parts_watertight_single_solid` and
the check `assembly_bodies_watertight` regress:

- **`forearm_root` is two solids** (in `parts/` and `assembly/`). The elbow-housing trim cut the
  bridge to a block of 2,174 mm³ (about 16 × 15 × 16 mm, at y 30–45), which now floats free of the
  273,206 mm³ main body. The agent's repair notes say "the housing still joins the hub inside that
  radius", which is not so. This is the agent's doing.
- **`upper_arm_a` is not closed** (in `parts/` only): 2 zero-area triangles, and without them the
  mesh is closed. The agent meshes with yapCAD (`sdf.to_solid`, then `sdf.simplify_solid`) and
  only rotates by exact 90° and shifts by whole millimetres before writing float32 STL. yapCAD's
  mesher at fdcfe6a emits 6 edges shorter than 1e-4 mm (the shortest 3.5e-6 mm), and 4 survive
  simplification. In the new print orientation, float32 rounding leaves one of them at 1.2e-7 mm,
  which the scorer's 1e-6 mm weld collapses into a zero-area triangle. In the assembled pose the
  same edge stays at 3.3e-6 mm, so the assembly copy passes. This is a yapCAD meshing defect
  exposed by the new orientation, not the agent's own meshing code. The agent did not re-check
  closure after the repair, though its first-pass notes describe a closure check.

The arm's measured performance barely moved: 36.7 % of stall for 1 kg at 751 mm, A2 at 36.7 %
worst over the workspace (now 493 poses, since the narrower limits leave more of them
collision-free), an 11.34 s pour and 13.45 mm of pour-precision budget. One build took 834 s, and
the two rebuilds and the shipped `out/` were identical over 215 files.
