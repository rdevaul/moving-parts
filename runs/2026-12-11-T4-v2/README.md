# T4 cohort v2: xshell and Claude Code, three reps each

The first cohort of the benchmark: three reps of each harness on T4 (yapCAD), the same prompt,
the same model and the same direct API endpoint, one cell at a time on a dedicated Linux runner,
with the harness order alternating by rep. Each failing cell got one repair round, resumed in the
cell's own session, with the scorer's report as its feedback
([`harnesses/README.md`](../../harnesses/README.md#repair-rounds)).

Pins: xshell `8c928af` (rep 3: `4fd9a6e`, below), Claude Code 2.1.332, yapCAD `fdcfe6a`, repo
`b6748e5` (rep 3 of xshell: `e3ec968`; the scorer is the same at both). The runner is a Proxmox VM
(CPU type `host`, Ubuntu 24.04, Python 3.12.3), so build times are not comparable with the pilots'
M5 Max.

## Results

| Cell | First pass | Failed on the first pass | After one repair round | Agent time | Cost (list prices) |
|---|---|---|---|---|---|
| [xshell r1](xshell_yapcad-r1/FINDINGS.md) | **FAIL** 7/7, 10/11 | `range_of_motion` | **PASS** 11/11 (16 min) | 1 h 02 min | $10.74 + $0.96 |
| [xshell r2](xshell_yapcad-r2/FINDINGS.md) | **PASS** 7/7, 11/11 | none | not needed | 3 h 18 min | $21.22 |
| [xshell r3](xshell_yapcad-r3/FINDINGS.md) | **FAIL** 7/7, 8/11 | `printed_parts_flat_on_bed`, `reach_and_pour`, `range_of_motion` | **FAIL** 6/7, 10/11 (28 min) | 2 h 17 min | $11.70 + $1.06 |
| [Claude Code r1](claude-code_yapcad-r1/FINDINGS.md) | **FAIL** 7/7, 8/11 | `printed_parts_flat_on_bed`, `actuator_torque`, `range_of_motion` | **PASS** 11/11 (20 min) | 4 h 24 min | $68.47 + $4.59 |
| [Claude Code r2](claude-code_yapcad-r2/FINDINGS.md) | **FAIL** 7/7, 9/11 | `printed_parts_flat_on_bed`, `range_of_motion` | **PASS** 11/11 (14 min) | 1 h 29 min | $17.50 + $4.77 |
| [Claude Code r3](claude-code_yapcad-r3/FINDINGS.md) | **FAIL** 7/7, 9/11 | `actuator_torque`, `range_of_motion` | **PASS** 11/11 (29 min) | 2 h 49 min | $45.27 + $9.30 |

- **First pass:** xshell 1 of 3, Claude Code 0 of 3.
- **After repair:** xshell 2 of 3, Claude Code 3 of 3. xshell r3's repair fixed the three
  failures it was given and broke two parts that had passed: one became two solids, and one has
  two zero-area triangles (below).
- **Cost of the cohort:** xshell $45.68 for its three cells, Claude Code $150.02. Claude Code's
  figures are its own; xshell's are estimated from its token counts at the same list prices.
  Most of the difference is cache writes: Claude Code's prompt cache entries last 5 minutes, and
  a long build or simulation step rewrites the cache, so r1 paid $53 of its $68 in cache writes.
  xshell uses 1-hour entries.
- **Agent time:** xshell 1.0 to 3.3 h, Claude Code 1.5 to 4.4 h. No cell reached the 5 h limit.

## What the cells have in common

- **`range_of_motion` failed in all five first passes that failed.** The check sweeps each joint
  alone on the exact assembly meshes. The agents' own checks exempted pairs of parts that touch in
  the assembled pose (a hub in its bearing, a pinion on its gear), and the clashes were between
  those pairs. xshell r1 said so in its repair notes. xshell r2, the one first-pass pass, swept
  the joints on the meshes itself.
- **The repairs fixed range of motion in two ways.** xshell r1 and r3 changed geometry (a wrist
  trim; counterbored screw heads and an elbow trim) and then set limits from a sweep. The three
  Claude Code cells narrowed joint limits to inside the free range the scorer reported, which the
  check accepts: the pours do not use the range given up.
- **`printed_parts_flat_on_bed`** failed in three first passes, each on parts exported resting on
  a boss or an edge (1 to 19 mm² of contact against 50).
- **Every repair round was short:** 8 to 13 turns or rounds, 14 to 29 minutes, under $10.

## Harness events

- **The xshell agents could not see images.** The cell config did not set `vision = true` on the
  model profile, and without it xshell leaves `view_image` out of the toolset. xshell r3 called it
  twice and was refused; none of the xshell agents saw a render. Claude Code's agents read their
  renders with `Read` (r1 16 times, r2 7, r3 8). So the two harnesses differed in whether the
  agent could check its design by eye, which this cohort's comparison should be read with. Fixed
  for later cohorts ([`harnesses/README.md`](../../harnesses/README.md)).
- **xshell r3 was run twice.** The first attempt (xshell `8c928af`) ended after 20 minutes when
  one response hit `max_output_tokens` (64,000) in the middle of a `run_shell` call. That xshell
  treated it as a terminal invalid response, so the turn ended with hours left; it also left the
  cut-off response's tokens out of its usage. The cohort then scored an empty workspace and gave
  the agent its repair round, so neither score said anything about a design. The attempt is void
  and kept in the cell directory as `xshell_yapcad-r3-void`, not in this record. Its two runs cost
  about $5.73 at list prices from the counted tokens, plus about $1.30 for the 64,000 output
  tokens that were not counted. xshell #189 (`4fd9a6e`) continues the
  turn after such a cut-off and counts the tokens; the pin changed for this one cell
  ([`harnesses/pins.json`](../../harnesses/pins.json)), with every other setting unchanged.
- **The second attempt hit the same limit once**, about 23 responses in, on a response that was
  almost all thinking. xshell dropped it, told the model, and the run went on to finish normally.
- **No provider retries** in any xshell cell (`provider_retries = 24` was set after a connection
  timeout in the first, void, v2 run).
- **Claude Code r3's stream has two `result` lines**: after the run's result, a 1-turn,
  1-second turn from a background task's notification. The record uses the first.
- **Claude Code's Linux sandbox leaves empty placeholder files** (`package.json`, lock files,
  `.env*` and others) in the workspace. The agents saw them; they are left out of `source/`
  ([`harnesses/README.md`](../../harnesses/README.md#linux-runner-ubuntu-2404-2026-12-10)).

## Scorer and toolset findings

These change no verdict in this cohort, but each should be fixed before the next one.

1. **A mesh cache in the workspace bypasses the clean build.** Claude Code r1's `build.sh` keeps a
   content-addressed mesh cache in `cache/` (65 MB). The scorer's clean copies include it, so its
   two rebuilds re-meshed nothing (11 s, against 3 to 31 minutes for the other cells), and
   `compiles` and `determinism` were checked against cached meshes. The agent says in its notes
   that a cold build is byte-identical. We checked the repaired workspace: with `cache/` removed,
   `./build.sh` took 1,717 s on the idle runner and its `out/` matched the shipped one file for
   file. So the claim holds for the repaired design; the first pass was not checked cold. The
   scorer should build from a copy without untracked caches, or run one cold build.
2. **`load_at_0.75m` fails on float noise.** Claude Code r1's load pose puts the tool point at
   749.999684 mm, 0.3 µm inside 750, and the report shows it rounded to 750.0. r3 shows the same
   750.0 and failed the same way. The check should allow a small tolerance (the FK claim check
   already allows 1 mm) and report the radius to more decimals. Both cells also failed
   `range_of_motion`, so the verdicts stand.
3. **yapCAD's mesher emits sub-micron edges.** At `fdcfe6a`, `sdf.to_solid` gives `upper_arm_a`
   of xshell r3 three edges under 10⁻⁴ mm (the shortest 3.5 × 10⁻⁶ mm), and two survive
   `sdf.simplify_solid`. Whether one becomes a zero-area triangle depends on where the part sits
   when it is written as float32: in the print orientation one edge rounds to 1.2 × 10⁻⁷ mm and
   the scorer's 10⁻⁶ mm weld collapses it, so the part fails `printed_parts_watertight_single_solid`;
   in the assembled pose the same edge stays 3.3 × 10⁻⁶ mm and passes. The agent's own code
   only rotates by exact quarter turns and shifts by whole millimetres. The gate is right that the
   file is open; the cause was in yapCAD (yapCAD #143), fixed by #144 at `820f545`, the next pin.

## Overlaps in the assembled pose, found after the cohort

The replay that scored this cohort allows, for the whole motion, every contact present in the
assembled pose, and `interference_assembled_pose` was not scored. After cohort v3, each final
design here (the repaired one where a repair ran) was measured with the check added for cohort v4
([`scorers/assembled_contacts.py`](../../scorers/assembled_contacts.py)): an exact solid
intersection of every such pair, allowing only an overlap at most 0.1 mm thick or at most 1 mm³,
a purchased bearing's press fit up to 0.2 mm, and the servo model's horn region (within 15 mm of
the axis of the joint between the two links). **No verdict on this page changes**: the prompt did
not state the rule. Every other replay check, rerun at the same time, gave the recorded verdict.

| Cell | Contacts | Overlaps that fail the v4 check |
|---|---|---|
| xshell r1 | 51 | none |
| xshell r2 | 36 | none |
| xshell r3 | 31 | none |
| Claude Code r1 | 42 | 3: `gripper_frame` into both jaws (135 and 131 mm³, 0.97 and 1.06 mm); `pinion-2` into `turret`, 4.5 mm³, 0.22 mm |
| Claude Code r2 | 39 | none |
| Claude Code r3 | 56 | none (its nine bearings are pressed 0.10 to 0.19 mm into their seats, which the bearing allowance was set from) |

## Records

Each cell directory has `manifest.yaml`, `FINDINGS.md`, `source/` (the first-pass workspace
without `out/`, `cots/`, `toolset-docs/`, scratch files, caches and the sandbox placeholders),
`scoring/`, and for a repaired cell `repair-1/` (the feedback, the change as a diff, and the
score). Transcripts, `run*.json`, meshes and renders stay in the cell directories on the runner.
There are no renders or clips on this page yet.
