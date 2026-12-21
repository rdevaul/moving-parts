# T4 pilot 05: xshell and Claude Code in sequence, with pilot 02 for reference

Two cells run one after the other: xshell, then Claude Code. They share the model, the CAD library
(yapCAD `ca973e0`), the prompt, the direct API endpoint, the sandbox policy and the 5 h limit.
Pilot 02's Claude Code cell is the third column. It is the same harness version and model, so
comparing it with this run's Claude Code cell shows how much two runs of one setup can differ.
The clips show each design in a MuJoCo forward simulation at its fastest feasible timing, with the
servo torques on the right.

The xshell cell ran with the harness fixes made after pilot 04:
- built-in `write_file` and `edit_file`;
- background jobs it can wait on and kill;
- here-documents that work under the sandbox;
- a 30-minute shell timeout.

**Read this with three caveats.**
- It is one rep per cell.
- Pilot 02's prompt predates the pour-precision criterion (c2be917), and it went through a
  gateway rather than the direct API. Both 05 cells share pilot 04's prompt (`627c88a…`).
- Claude Code cached at different lifetimes on the two routes: 1-hour entries through the gateway
  in pilot 02, 5-minute entries on the API key here. That changes its cost a good deal (see
  [The runs](#the-runs)).

This page describes three runs; it does not rank the harnesses.

| | xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|---|
| Verdict | **FAIL**: 7/7 gates, 8/11 checks | **FAIL**: 7/7 gates, 9/11 checks | **PASS**: 7/7 gates, 11/11 checks |
| Failed checks | `printed_parts_flat_on_bed` (elbow), `assembly_bodies_watertight` (servos), `range_of_motion` (gripper) | `reach_and_pour` (gripper), `range_of_motion` (gripper) | none |
| After one repair round | **PASS**: 11/11, in 21 min for $0.92 | **PASS**: 11/11, in 33 min for $2.15 | not needed |
| Agent time | 4 h 02 min | 1 h 26 min | 2 h 22 min |
| Cost (list prices) | $18.23 | $17.12 | $11.75 |
| Model turns, tool calls | 174 rounds, 202 calls | 80 turns, 77 calls | 95 turns, 92 calls |
| Printed parts, bodies | 17, 179 | 16, 158 | 16, 147 |
| System mass | 9.9 kg | 10.0 kg | 8.4 kg |
| Gearing | A2 4:1, A3 3:1; the rest direct | A2 4:1, A3 3:1; the rest direct | A1 3:1, A2 4:1, A3 3:1 |
| One build (scorer, same machine) | 2,207 s | 1,123 s | 1,797 s |

Details: [xshell findings](xshell_yapcad/FINDINGS.md) ·
[Claude Code 05 findings](claude-code_yapcad/FINDINGS.md) ·
[Claude Code 02 findings](../2026-11-21-pilot-T4-02/claude-code_yapcad/FINDINGS.md). Each cell's
`scoring/` holds its score; the scorer has not changed since pilot 02 was scored.

## The designs

| xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|
| ![xshell arm, assembled](media/xshell-assembly.png) | ![Claude Code 05 arm, assembled](media/claude-code-assembly.png) | ![Claude Code 02 arm, assembled](../2026-11-24-pilot-T4-04/media/claude-code-assembly.png) |
| upper arm vertical, forearm level | stretched out level: the load pose | assembled pose |

## The pour

The arm picks up the bottle, carries it over the cup and tips it past 110°.

| xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|
| ![xshell arm pouring](media/xshell-pour.gif) | ![Claude Code 05 arm pouring](media/claude-code-pour.gif) | ![Claude Code 02 arm pouring](../2026-11-24-pilot-T4-04/media/claude-code-pour.gif) |
| 16.2 s; the direct A1 limits the pace at 0.78 | 9.6 s; the direct A1 limits the pace at 0.78 | 6.15 s; A2 limits the pace at 0.75 |

The Claude Code 05 clip carries the bottle, because the dynamics attach it at the grasp. The
geometric replay finds no contact between the jaws and the bottle there (see
[The failing checks](#the-failing-checks)).

## Base slew with 1 kg (A1, −165° to +165°)

| xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|
| ![xshell arm slewing with 1 kg](media/xshell-slew.gif) | ![Claude Code 05 arm slewing with 1 kg](media/claude-code-slew.gif) | ![Claude Code 02 arm slewing with 1 kg](../2026-11-24-pilot-T4-04/media/claude-code-slew.gif) |
| 3.07 s, direct A1 at 0.77 | 3.25 s, direct A1 at 0.79 | 7.29 s through 3:1 |

## Shoulder lift with 1 kg (A2)

| xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|
| ![xshell arm lifting 1 kg](media/xshell-lift.gif) | ![Claude Code 05 arm lifting 1 kg](media/claude-code-lift.gif) | ![Claude Code 02 arm lifting 1 kg](../2026-11-24-pilot-T4-04/media/claude-code-lift.gif) |
| 3.14 s over −35° to 78° | 7.32 s over −5° to 105°; A2 at 0.77 | 3.22 s over −35° to 81° |

## Loads

| | xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|---|
| 1 kg at 750 mm, worst motor | 43.2 % of stall | 53.5 % of stall | 46.8 % of stall |
| Worst static motor load, 1 kg over the workspace | 46.0 % (A2, 469 poses) | 53.5 % (A2, 517 poses) | 47.9 % (A2, 475 poses) |
| Holding 1 kg at the load pose: droop | 8.2 mm | 9.4 mm | 6.6 mm |
| Smallest dynamic tipping margin | 122 mm | 30 mm | 92 mm |
| Peak A2 pinion mesh force in the loaded moves (taken by its bearing) | 208 N | 259 N | 311 N |
| Servo saturation in any run | none | none | none |

## Pour precision

The check is described in [pilot 02's page](../2026-11-21-pilot-T4-02/README.md#pour-precision-new-check).
The limit is 28 mm: the cup's inner radius minus the bottle neck's.

| | xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|---|
| **Worst budget (limit 28 mm)** | **16.0 mm, pass** | **12.8 mm, pass** | **17.2 mm, pass** |
| Planned mouth offset from the cup axis | 5.0 mm | 0.0 mm | 9.0 mm |
| Simulated tracking error | 4.7 mm | 7.1 mm | 2.8 mm |
| Backlash at the slack joints | 6.3 mm | 5.7 mm | 5.4 mm |
| Slack joints | A1, A4, A6, gripper | A1, A4, A6, gripper | A1, A4, A6, gripper |
| Lowest mouth height minus error (rim at 110 mm) | 129.7 mm | 172.2 mm | 134.5 mm |

All three now load A2, A3 and A5 through the pour, so backlash counts at the same four joints. In
pilot 04 the xshell arm left all seven slack.

## The failing checks

**The gripper's range** fails in both 05 cells. Each agent declared a gripper limit past the point
where the jaws collide:
- xshell declares the fingers closing to 25°, but they meet each other past 20°.
- Claude Code declares jaw opening to −20°, but jaw 2 meets the gripper servo past −12°.

**Claude Code 05's grasp.** The pour plan opens the jaws to −14°, so jaw 2 is in the gripper
servo from `ready` through `approach`. At the grasp, the jaws close to exactly the bottle's 65 mm,
and the scorer finds neither within its 1 mm contact tolerance. The agent's own contact check
reported a clean path.

![Claude Code 05 at the grasp](media/claude-code-grasp.png)

**xshell 05's print orientation and servo meshes.**
- The elbow is exported with no flat face on the bed: 0 mm² at z = 0, against the 50 mm²
  required. This is pilot 04's `jaw_b` mistake on a different part.
- The agent cut the horn off the supplied MX-106R mesh, so it could treat the horn as a separate
  body. Its cap leaves the mesh open, so all seven servo bodies fail `assembly_bodies_watertight`.

![xshell 05 elbow as exported](media/xshell-elbow.png)

## The runs

| | xshell (05) | Claude Code (05) | Claude Code (02) |
|---|---|---|---|
| Endpoint | direct API | direct API | gateway |
| Effort, thinking | medium, adaptive (summarized) | default (medium), adaptive | default (medium), adaptive |
| Tools | `run_shell` 114, `edit_file` 28, `job_output` 21, `read_file` 16, `write_file` 15, `list_directory` 4, `job_kill` 3, `view_image` 1 | Bash 63, Read 6, Write 6, Monitor 1, ToolSearch 1 | Bash 71, Read 11, Write 7, Edit 1, Monitor 1, ToolSearch 1 |
| Background work | 24 job calls | 22 background tasks | not recorded |
| Output tokens | 368K | 216K | 224K |
| Cache reads, writes | 28.7M, 641K (1 h) | 16.7M, 1.89M (5 min) | 21.4M, 373K (1 h) |
| Largest prompt | 401K tokens, then one server-side compaction | 361K tokens, no compaction | 386K tokens, no compaction |
| Cost split | output $7.37, reads $5.75, writes $5.12 | output $4.31, reads $3.33, writes $9.47 | output $4.47, reads $4.29, writes $2.98 |

- **xshell's handicaps from pilot 04 are gone.** It had no heredoc failures, no command reached
  the shell timeout, and it used `job_kill` three times. A
  fifth of its calls used the new file and job tools. It was still the slowest of the three:
  174 rounds against 80, and its own build is the longest (2,207 s). The extra time went to the
  agent's work, not to waiting on the harness.
- **Two Claude Code runs on one setup differ a lot.**
  - The 05 run finished in 60 % of the time, with fewer turns and a faster build.
  - It failed two checks where pilot 02 failed none. The differences in prompt and endpoint
    are small, so part of this is ordinary variation between runs.
- **Cost depends on the cache lifetime.**
  - On the API key, Claude Code wrote only 5-minute cache entries. Each background build that
    outlasted five minutes made the next request write the prompt again: $9.47 of its $17.12.
  - Through the gateway in pilot 02, it wrote 1-hour entries, and writes cost $2.98.
  - xshell writes 1-hour entries by configuration.

## Repair round 1

Both failing cells were given one [repair round](../../harnesses/README.md#repair-rounds) on
2026-12-07: the scorer's report on their first pass and an hour to fix what it found. Both rounds
were fresh mode, a new session given the prompt, the workspace and the report. The xshell cell
cannot resume its session, since its pinned build has no `run --durable`, and both cells must use
the same mode.

| | xshell (05) | Claude Code (05) |
|---|---|---|
| Verdict after the round | **PASS**: 7/7 gates, 11/11 checks | **PASS**: 7/7 gates, 11/11 checks |
| Checks fixed | `assembly_bodies_watertight`, `printed_parts_flat_on_bed`, `range_of_motion` | `reach_and_pour`, `range_of_motion` |
| Checks broken by the round | none | none |
| Time, turns, tool calls | 21 min, 29 rounds, 30 calls | 33 min, 34 turns, 35 calls |
| Cost (list prices) | $0.92 | $2.15 |
| First pass plus the round | $19.15 | $19.27 |
| Determinism checked by the agent | no (one rebuild) | yes (two rebuilds) |

- **Every failure was a small geometric error that the agent's own checks could not see.**
  - A cap built from rounded coordinates left the servo meshes open.
  - A bearing housing stood 0.5 mm proud of the elbow's print face.
  - Each gripper limit was set past the jaws' contact.
  - Claude Code's jaw rested flat on the servo, which its inset-sampling checker misses, and its
    grasp assumed a face spacing that was 7 mm off.

  Given the scorer's measurements, each agent found the cause and fixed it in under an hour.
- **The repairs did not change the arms.** Loads, pour time and pour precision are within 0.1 of
  the first pass in both cells.
- **The repaired score is reported apart from the first pass.** The first pass stays the headline:
  the round measures whether an agent can act on a CI-style report, not how well it designs
  unaided.
- **Claude Code is not pinned.** It updated itself from 2.1.323 to 2.1.332 between the first pass
  and the round. xshell's build is pinned.
- **The scorer's build times for this pass are not comparable** with the first pass's. The
  machine was loaded with other work while it scored.

Each cell's `repair-1/` holds the report the agent was given (`feedback.md`), the changes to its
source and notes (`changes.diff`), and the score (`score_cell.json`, `score_cell.txt`).

## What the simulation leaves out

The same as [pilot 02](../2026-11-21-pilot-T4-02/README.md#what-the-simulation-leaves-out):
- Gears are ideal in the dynamics.
- The servo gains are assumed.
- The links are rigid.
- The stream is not modelled.
- The bottle is rigid and full.

The 05 clips come from this run's recordings. The simulator ran in an environment rebuilt with the
same package versions; it reproduces xshell 05's scored figures exactly. The Claude Code 02 clips
are pilot 04's renders of pilot 02's recordings, with the same renderer and cameras.
