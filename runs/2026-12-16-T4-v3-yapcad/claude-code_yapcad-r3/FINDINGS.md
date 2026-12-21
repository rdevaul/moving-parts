# Cohort v3 yapCAD (2026-12-16-T4-v3-yapcad), Claude Code + yapCAD, rep 3: findings

**Verdict: FAIL** on the first pass and **FAIL after one repair round** (7/7 gates, 12 of 13
checks; see [Repair round 1](#repair-round-1)). This is the second attempt at the cell, run alone
with a 12 GB memory cap after the first attempt was voided by a host out-of-memory event
([below](#the-memory-cap-and-the-void-first-attempt)).

On the first pass, 5 of 7 gates and 11 of 13 scored checks pass. All four failures are the agent's
doing:

- `compiles`: `build.sh` exits 1 after 597 s with `NameError: name 'pose_renders' is not defined`.
  The agent had added `pose_renders` to `tools/build_arm.py` after the
  `if __name__ == "__main__": main()` line, so it did not exist when `main()` called it. The rest of
  `out/` is written before that call, so the other gates and checks still had files to judge.
- `determinism`: the two rebuilds match each other, but six of the shipped pour renders
  (`renders/pour_*.png`, of 211 files) differ from the rebuild: they came from a separate script of
  the agent's, not from `build.sh`. The agent's final report says it ran two clean builds that were
  byte-identical over 211 files; that was before the late edit.
- `reach_and_pour`: `forearm` touches `gripper_base` in 53 samples, from `pour030` to `back025`
  (with the wrist pitched about 75° and the tool rolling, the square corners of the gripper's horn
  flange sweep into the forearm's wrist-servo cradle, up to 0.6 mm deep), and `gripper_base`
  touches the bottle in 8 samples from `insert` to `grasp` (the gripper-servo cradle reaches 0.5 mm
  past the bottle surface). The agent's checker sampled meshes on a grid too coarse to see either
  (its account in the repair).
- `dynamic_loads`, on `dynamic_tipping` only: in the full-range A1 move with 1 kg, the dynamic
  centre of pressure leaves the footprint by 4.3 mm. The other moves keep 70.3 to 77.2 mm and the
  pour 72.2 mm. The agent had no dynamics check of its own.

## The design

- Six axes in KUKA order, with offset links: each link sits in its own Y slab so they fold past
  one another, and the forearm axis is 170 mm to +Y of the A1 axis. The assembled pose is the load
  pose, tool point at (730.5, 170, 310), 750.0 mm from the A1 axis.
- A2 is driven 5:1 (14 T on 70 T, module 2.5) and A3 3:1 (14 T on 42 T); each pinion servo rides on
  the moving link behind its joint, as a counterweight, and its pinion walks round a gear fixed to
  the link before; the servos run in multi-turn mode. Each pinion runs in a 6806 bearing (the
  scorer agrees the horn does not carry the mesh). A1, A4, A5, A6 and jaw A are direct; jaw B is
  geared to jaw A (16:16).
- A printed hub with five legs, and five Ø52 × 30 mm steel slugs as ballast. 17 printed part
  files, 171 assembly bodies, 16 BOM rows. The scorer measures the robot at 7.387 kg (8.387 kg with
  the payload).

## Measured by the scorer

| Check | Result |
|---|---|
| 1 kg at 750 mm | 35.4 % of stall at worst (A2 motor 2.971 N·m, A3 motor 1.981, A5 1.605); 78.5 mm stability margin |
| 1 kg over the workspace (505 poses) | the A2 motor peaks at 35.4 %, at the load pose; 61.6 mm centre-of-pressure margin |
| Pour | tilts to 125°; peak A2 motor at 20.5 % of stall; fails on the two contacts above |
| Pour, dynamic | 11.27 s at the fastest feasible timing; A1 limits the pace at 0.789 utilisation; every move feasible, but the A1 move tips (−4.3 mm, above) |
| Pour precision | worst budget 11.74 mm of 28 (0.03 planned, 2.05 tracking, 9.66 backlash; every joint slack somewhere) |
| Range of motion | every declared limit inside the self-collision-free range; of 600 random poses, 13 % self-collide (80 of them `forearm` / `gripper`) and 4.3 % touch the table |
| One build | exits 1 after 597 s (above); the two rebuilds match over 211 files |

## The run

- 2 h 01 min of the 5 h limit, 125 turns, 124 tool calls (Bash 94, Read 22, Write 8), no
  compactions. The agent looked at eleven renders with `Read`, the most in the cohort.
- $26.59 at list prices by Claude Code's own count: output $5.87, cache writes $13.44, cache reads
  $7.28. One API retry, after 0.6 s.
- Its final report says each of its two clean builds took about 18 min with both running at once.

## The memory cap and the void first attempt

- **The first attempt** started 2026-12-16T15:14:51Z at repo `d5636ec`. At 15:58 UTC, 43 minutes
  in, with three of the agent's yapCAD builds running at once, the runner (15 GB RAM) ran out of
  memory, and the kernel's OOM killer ended the agent's session and the cohort driver's tmux
  session. A cell runs once, so that attempt is void. It is kept on the runner as
  `claude-code_yapcad-r3.void-host-oom` and is not in this record; its cost is not recorded here.
- **This attempt** ran alone on 2026-12-17 (17:02Z to 20:43Z) with `MEMORY_MAX=12G`: the whole
  cell in a systemd scope with `MemoryMax=12G`, no swap, `OOMPolicy=continue`
  (`harnesses/memcap.sh`, #34), so a build over the cap would be killed and the cell would go on.
  The repo was `75a44d3` (branch `v3-yapcad-memcap-rerun`: `d5636ec` plus the two memory-cap
  commits, harness changes only; no scorer or prompt change). **The prompt did not state the cap**;
  it is the same prompt as every other cell of the cohort (sha256 `ba2dc8da...`). A smoke test
  under the cap passed for both harnesses before the run.
- The scope's peak memory (`memory.peak`, which includes page cache) was 7,948,595,200 bytes
  (7.95 GB) over the first pass and 5,199,785,984 bytes (5.20 GB) over the repair. No process was
  killed for memory (the kernel log was checked). So the cap did not bind on anything this agent
  did, but this cell ran under a condition the other five did not. See the
  [run page](../README.md) for the cohort's build memory.

## Repair round 1

**FAIL: 7/7 gates, 12/13 checks** ([`repair-1/score_cell.json`](repair-1/score_cell.json)). All
four reported failures are fixed, and one check that had passed now fails. The round was resume
mode, with the scorer's report as feedback ([`repair-1/feedback.md`](repair-1/feedback.md)). It
took 52 min (3,098 s), 18 turns and 17 tool calls (Bash 15, ToolSearch 1, TaskStop 1). Twice an
API request went unanswered (for 181 s and 232 s) and was retried successfully. Cost $14.74
(Claude Code's session total $41.33 less the first pass's $26.59), $12.92 of it cache writes:
the context was about 520K tokens, cache entries last 5 minutes, and the round's build took about
11 min. The changes are in `repair-1/changes.diff` (withheld).

- **Compiles and determinism.** The `__main__` guard is now the last thing in
  `tools/build_arm.py`, and `out/` comes from one clean `./build.sh` run. Both gates pass
  (653 s; byte-identical over 217 files).
- **Pour contacts.** The gripper's square horn flange is now a Ø52 disc about the A6 axis, the rest
  of `gripper_base` starts at x ≥ 630, and the servo cradle is trimmed at x 694. The agent checked
  every `gripper_base` surface point against the forearm's exact field at every waypoint: 6.0 mm
  clearance (from −0.58), and 4.0 mm to the bottle. The scorer finds no contact. Random-pose
  self-collision fell from 13 % to 4.3 %.
- **Tipping.** The base's ballast ring is 16 mm taller and the five slugs 46 mm long instead of 30
  (+1.33 kg). The robot is now 9.001 kg, 10.001 kg with the payload, against the 10 kg robot cap.
  The A1 move's dynamic margin went from −4.3 to +37.2 mm (the agent estimated about +30), the
  static margin at the load pose from 78.5 to 106.6 mm.
- **New failure: `printed_parts_flat_on_bed` on `gripper_base`**, 0 mm² within 0.2 mm of the bed
  against 50; it passed on the first pass. `gripper_base` is exported turned 180° about X, so its
  highest face prints down. Before, that was the flat 12 × 48 mm top of the box flange (z 333); the
  new Ø52 disc (centre z 310) reaches z 336, above it, so the part now rests on the disc's rim (our
  reading of the diff; the scorer reports no contact level). The agent re-checked watertightness, single solid and bed fit after the
  change, not contact area. This is the agent's doing.

Torques, the pour (11.27 s) and pour precision (11.74 mm) did not change.
