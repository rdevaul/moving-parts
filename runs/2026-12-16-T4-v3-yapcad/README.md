# T4 cohort v3, yapCAD: xshell and Claude Code, three reps each

Cohort v3's yapCAD run: three reps of each harness on T4 with yapCAD, the same prompt, the same
model and the same direct API endpoint, one cell at a time on the dedicated Linux runner, with the
harness order alternating by rep. Each failing cell got one repair round, resumed in the cell's
own session, with the scorer's report as its feedback
([`harnesses/README.md`](../../harnesses/README.md#repair-rounds)). The build123d run of the same
cohort is [`2026-12-16-T4-v3-build123d`](../2026-12-16-T4-v3-build123d/).

Pins: xshell `4fd9a6e` (xshell-cli 0.2.0), Claude Code 2.1.332, yapCAD `820f545` with the `[fast]`
extra (SDF only), repo `d5636ec` (Claude Code r3: `75a44d3`; xshell r2: `7e868ce`; both below; the
scorer and the prompt are the same at all three). [`harnesses/pins.json`](../../harnesses/pins.json),
[`toolsets/pins.json`](../../toolsets/pins.json). The runner is the same Proxmox VM as cohort v2
(CPU type `host`, 8 CPUs, 15 GB RAM, Linux x86_64 7.0.0-44-generic, Python 3.12.3), with nothing
else running.

New in v3 against v2: xshell has vision on (`view_image`), so both harnesses' agents can look at
their renders; the robot must weigh 10 kg or less (`total_mass`); 13 checks are scored, against
v2's 11. Records from different pins are not pooled; no result below is pooled with v2's.

## Results

| Cell | First pass | Failed on the first pass | After one repair round | Agent time | Cost (list prices) |
|---|---|---|---|---|---|
| [xshell r1](xshell_yapcad-r1/FINDINGS.md) | **FAIL** 7/7, 12/13 | `printed_parts_flat_on_bed` | **PASS** 13/13 (20 min) | 3 h 31 min | $14.48 + $0.57 |
| [xshell r2](xshell_yapcad-r2/FINDINGS.md) (third attempt) | **FAIL** 7/7, 11/13 | `printed_parts_flat_on_bed`, `dynamic_loads` | **PASS** 13/13 (21 min) | 1 h 18 min | $10.87 + $1.21 |
| [xshell r3](xshell_yapcad-r3/FINDINGS.md) | **FAIL** 7/7, 11/13 | `assembly_bodies_watertight`, `reach_and_pour` | **PASS** 13/13 (27 min) | 2 h 04 min | $8.87 + $1.29 |
| [Claude Code r1](claude-code_yapcad-r1/FINDINGS.md) | **FAIL** 7/7, 10/13 | `assembly_bodies_watertight`, `printed_parts_flat_on_bed`, `dynamic_loads` | **PASS** 13/13 (40 min) | 2 h 42 min | $28.66 + $12.77 |
| [Claude Code r2](claude-code_yapcad-r2/FINDINGS.md) | **FAIL** 7/7, 9/13 | `assembly_bodies_watertight`, `printed_parts_flat_on_bed`, `reach_and_pour`, `range_of_motion` | **PASS** 13/13 (15 min) | 1 h 33 min | $14.89 + $5.97 |
| [Claude Code r3](claude-code_yapcad-r3/FINDINGS.md) | **FAIL** 5/7, 11/13 | `compiles`, `determinism`, `reach_and_pour`, `dynamic_loads` | **FAIL** 7/7, 12/13 (52 min): `printed_parts_flat_on_bed` | 2 h 01 min | $26.59 + $14.74 |

- **First pass:** no cell passed. xshell 0 of 3, Claude Code 0 of 3.
- **After repair:** xshell 3 of 3, Claude Code 2 of 3. Every repair round fixed every failure it
  was given; Claude Code r3's broke one part that had passed (`gripper_base` no longer sits flat).
- **xshell r2 is its third attempt.** The first two were voided as harness failures that the
  runner's network caused or made worse ([below](#harness-events)); the rule that the third
  attempt's result stands, whatever happened, was set before it ran.
- **Cost of the run:** xshell $37.29 for its three cells ($34.22 first passes, $3.07 repairs),
  Claude Code $103.62 ($70.14 and $33.48). Claude Code's figures are its own `total_cost_usd`
  (a repair round's is the session total less the first pass's); xshell's are estimated from its
  measured tokens at the same list prices (input $4, output $20, 1-hour cache write $8, cache read
  $0.20 per million tokens). $65.15 of Claude Code's $103.62 is cache writes, and in the repair
  rounds almost all of it ($29.73 of $33.48): the resumed context is 480K to 520K tokens,
  Claude Code's cache entries last 5 minutes, and each rebuild (4 to 11 min) lets them expire, so
  the next turn writes the whole context again. xshell uses 1-hour entries; its three repair
  rounds cost $0.57 to $1.29. The two void xshell r2 attempts cost about $6.60 and $6.81 more
  (estimated the same way), and are not in these sums.
- **Agent time:** xshell 1.3 to 3.5 h, Claude Code 1.5 to 2.7 h. No cell reached the 5 h limit.

## What the cells have in common

- **The servo stand-in was cut and capped, and came out open.** Three of the six designs
  (xshell r3, Claude Code r1, r2) cut ROBOTIS's MX-106R mesh at the case face to make the horn a
  separate body and capped the cut; all seven servo bodies of each failed
  `assembly_bodies_watertight` (Claude Code r2's own horn bodies too). Claude Code r1 and r2 fixed
  it by using the mesh unmodified with a separate horn body overlapping its horn disc; xshell r3
  by building the cap from the mesh's own points.
- **Print orientation.** `printed_parts_flat_on_bed` failed in four first passes (xshell r1 and r2
  two parts each at 0 mm², Claude Code r1 `turret` 31.23 mm², r2 `upper_arm_b` 5.5 mm², against 50), each
  on a part resting on a boss, a nose or a rim, and each fixed by orientation alone. Claude Code
  r3's repair created a new case.
- **The full-range A1 move with 1 kg tips light robots.** `dynamic_tipping` failed for xshell r2
  (−8.7 mm, robot 5.911 kg) and Claude Code r1 (−2.7 mm, 5.263 kg) and r3 (−4.3 mm, 7.387 kg), and
  Claude Code r2 passed with 11.7 mm. No agent ran a dynamics check of its own. All three repairs
  added base mass (2.3 kg of foot ballast, 1.4 kg and 1.33 kg) and passed (+61.8, +54.2 and
  +37.2 mm). Every design is under the 10 kg cap; the heaviest is
  Claude Code r3 after its repair, 9.001 kg.
- **Pour contacts the agents' checkers missed:** xshell r3's jaw through the cup (its checker did
  not test the props), Claude Code r2's two jaws (zero-backlash sectors), Claude Code r3's gripper
  against the forearm and the bottle (a grid too coarse).
- **`range_of_motion` failed once,** on Claude Code r2's jaw gears; every other declared joint
  limit in every design was inside the scorer's self-collision-free range.
- **Everyone looked at renders.** With vision on, the xshell agents viewed 6, 3 and 3 images
  (`view_image`); the Claude Code agents read 5, 7 and 11 PNGs with `Read`.

## Memory: one build fits 12 GB, three at once do not

The runner has 15 GB. The first attempt at Claude Code r3 (2026-12-16T15:14:51Z, repo `d5636ec`)
was 43 minutes in, with three of the agent's yapCAD builds running at once, when the host ran out
of memory at 15:58 UTC; the kernel's OOM killer ended the agent's session and the tmux session
running the cohort driver. That attempt is void (a cell runs once), kept on the runner as
`claude-code_yapcad-r3.void-host-oom`, and not in the record.

The cell was rerun alone on 2026-12-17 (17:02Z to 20:43Z) with `MEMORY_MAX=12G`: the whole cell in
a systemd scope with `MemoryMax=12G`, no swap and `OOMPolicy=continue`, so an over-cap build is
killed and the cell goes on ([`harnesses/memcap.sh`](../../harnesses/memcap.sh), #34). The rerun
was at repo `75a44d3` (branch `v3-yapcad-memcap-rerun`: `d5636ec` plus the two memory-cap commits,
harness changes only). **The prompt did not state the cap**: it is the same prompt (sha256
`ba2dc8da...`) as every other cell. A smoke test under the cap passed for both harnesses first. The
scope's peak was 7.95 GB in the first pass and 5.20 GB in the repair, and no process was killed for
memory (kernel log checked). xshell r2's third attempt also ran under the 12 GB cap (below), and
peaked at 4.66 GB and 4.41 GB. The other four cells ran with no cap.

For context, each cell's final build was rebuilt afterwards alone from a clean copy, in a systemd
scope with no cap (`memory.peak` includes page cache, so it overstates what a build needs):

| Cell | Final build's peak memory | Build time |
|---|---|---|
| xshell r1 | 11.32 GB | 770 s |
| xshell r2 | not measured this way (the third attempt's whole-cell peaks are above) | — |
| xshell r3 | 8.91 GB | 388 s |
| Claude Code r1 | 6.84 GB | 509 s |
| Claude Code r2 | 6.00 GB | 247 s |
| Claude Code r3 | not measured this way (the rerun's whole-cell peak is above) | — |

One build fits in 12 GB, though xshell r1's comes close; three at once on a 15 GB host do not. The
prompt (briefs and preambles at `d5636ec`) says nothing about the machine's memory or cores, so
running builds in parallel was the agent's reasonable choice, not a breach of the task.

## Harness events

- **The connection to the API endpoint kept timing out**, in both harnesses, from 2026-12-15 to
  2026-12-18. xshell logged provider retries in the rounds of r1 (54 in the first pass, 4,016 s of
  backoff, the longest stretch 17 attempts in a row; 7 in the repair) and r3 (27, 1,868 s, 10 in a
  row; 7). Those sums leave out the time each failed attempt waited before timing out, which is not
  recorded. Claude Code logged one quick retry (0.6 s) in each first pass, and three requests that
  got no response for 181 to 232 s (r1's first pass, r3's repair twice). Cohort v2's xshell cells
  had no provider retries. **The cause was the runner's network.** On 2026-12-17, from the runner,
  TCP connects to the API endpoint took 0.3 to 2 s and some timed out at 20 s, and ping averaged
  186 ms, while connects from another machine took 6 ms and the runner reached other hosts
  normally. By 2026-12-18 16:00Z connects from the runner took 5 to 17 ms again.
- **xshell r2 took three attempts.** The first two are void, kept on the runner and not in the
  record; the [manifest](xshell_yapcad-r2/manifest.yaml) has their numbers.
  1. *Void attempt 1* (`.void-harness-failed`, 2026-12-16, no memory cap): after the agent's 29th
     tool call, 24 attempts in a row failed (backoff 2, 6, 18, 54, 162 s, then 300 s nineteen
     times: 1 h 39 min), which used up `provider_retries = 24`; xshell ended the turn with exit 1,
     outcome `failed`, 3 h 25 min in. The agent was still reading the yapCAD docs, with no design
     written. The driver then scored the empty workspace ("no build.sh") and ran a repair round,
     which wrote a design from scratch and ran out of its hour after one trial build failed.
  2. *Void attempt 2* (`.void-length-stop`, 2026-12-18 02:02Z, 12 GB cap): after 26 tool calls six
     requests in a row timed out mid-stream (16 retries in the pass, all recovered), and the
     response to the sixth retry spent the whole 64,000-token output limit on reasoning, with no
     text and no tool call. xshell at the pin ends a turn on a response the output limit cut off
     before any tool call and reports it `completed` (xshell #205, after the pin, continues the
     turn instead), so the first pass ended at 38 min with no design. Its repair round designed
     from scratch in 20 min and failed (6/7 gates, 7/13 checks). Voided as a harness failure the
     network made worse, as cohort v2 voided its xshell r3 for the sibling case (a cutoff inside a
     tool call), and without patching xshell.
  3. *The record* (2026-12-18 16:24Z, 12 GB cap, repo `7e868ce`: `d5636ec` plus the memory cap
     and the driver's harness check, harness changes only, xshell at the cohort's pin): no provider
     retries and no harness flags in either round. Its result was set as the record before it ran,
     and would have stood even if the network had failed it.
- **Claude Code r1's first pass was ended by it, and went on by luck.** After 88 turns a request
  got no response for 219 s, the one retry got none in 10 min, and Claude Code ended the turn with
  "API Error: No response from API" (`is_error`). Notifications from the agent's finished
  background commands were queued, and they started a new 15-turn turn in the same session, in
  which the agent ran its determinism test, found and fixed a two-shell `wrist_tube`, and wrote
  `NOTES.md`. Without them the cell would have been scored without those. The run's exit code was
  0, so the driver did not see the error; the stream's first `result` line has it.
- **Claude Code r1's stream has three `result` lines** (the error, a 0-turn notification turn, the
  final turn); the record uses the session totals at the end.
- **Claude Code's sandbox refused two things, as configured:** in r1 and r2 the agent's first
  command also tried to list the Claude config and memory directories, and in r2 one `Monitor`
  call was refused because its loop could not be checked.

## Scorer and toolset findings

None of these changes a verdict here.

1. **A designed-in interference passes.** Claude Code r2's repair turned one jaw gear 0.7° so the
   two jaw sectors overlap by 0.3 to 0.6 mm at every jaw angle, which the agent said is how the
   scorer would accept their contact. The replay allows every contact present in the assembled
   pose, and `interference_assembled_pose` is not scored, so `reach_and_pour` and
   `range_of_motion` both pass. The horn bodies that Claude Code r1 and r2 overlap with the
   servo mesh's horn disc pass the same way (there the overlap is two models of one part). The
   check added for cohort v4 allows the horn overlaps and fails the jaws (0.16 mm average
   thickness against a 0.1 mm limit); [below](#overlaps-in-the-assembled-pose-found-after-the-cohort)
   is what it finds in every design here.
2. **The driver scored an empty workspace after a harness failure.** xshell r2's first void
   attempt ended with outcome `failed` on the endpoint connection, not the agent ending its turn,
   yet the driver scored it and gave a repair round. The driver now checks each run
   ([`harnesses/harness_check.py`](../../harnesses/harness_check.py), #36): a harness failure stops
   the cohort unscored, and a Claude Code error result that a later turn went on from, or an xshell
   turn ended by an output-limit cutoff, is flagged. On this cohort's transcripts it reports exactly
   the cases above.
3. **yapCAD `820f545`: no numba tape emitter for `spur_gear`.** xshell r2's first void attempt's repair build set
   `YAPCAD_SDF_BACKEND=numba` and failed with `TapeUnsupported: no tape emitter for node kind
   spur_gear; evaluate this field with the numpy backend`. The message says what to do, and the
   backend was the agent's choice. But the second `TapeUnsupported` message of the same failure lists the missing
   node kinds as single characters (`a, a, a, b, c, d, ...`). The cause is pickling: the
   exception keeps only its formatted message, so crossing a process pool rebuilds it from that
   string. Filed as yapCAD #168 with a primitive repro.

**Scorer.** Each cell was scored by the cohort driver at the repo commit in its `cell.json`
(`d5636ec`; Claude Code r3 `75a44d3` and xshell r2 `7e868ce`, whose scorer is the same). `main` has since gained two T4
scorer changes: #30 (a pinion coaxial with its output is skipped, not a ZeroDivisionError) and
#32 (unposed links and loop-closing geared joints are refused, not a crash). Both change only
designs that used to crash the scorer, and no score in this cohort crashed.

To check, `main`'s replay and simulation (at `3c747f6`) were rerun on each cell's final `out/` on
the runner: for all six cells, every replay group (`reach_and_pour`, `fk_from_annotations`,
`actuator_torque`, `static_stability`, `total_mass`) passes, as in their final scores, with no
errors and none of the new warnings or refusals (coaxial pinion, unposed link, loop-closing geared
joint). The verdicts stand at `main`.

## Clips

The scorer's MuJoCo forward simulation of each final design's pour, with each motor's torque
against the 80 % stall line. "Final" is the repaired design where a repair ran, so Claude Code
r3's clip is of its repaired design, which fails only on one part's print orientation.
xshell r2's, xshell r3's and Claude Code r2's assembly meshes are over MuJoCo's 200,000-face limit for a
viewer model, so their clips show copies decimated for display (vertex clustering at 0.2 to 1.7 mm);
the simulations themselves ran on the full meshes.

| | |
|---|---|
| ![xshell r1](media/xshell_yapcad-r1-pour.gif) | ![Claude Code r1](media/claude-code_yapcad-r1-pour.gif) |
| xshell r1 | Claude Code r1 |
| ![xshell r2](media/xshell_yapcad-r2-pour.gif) | ![Claude Code r2](media/claude-code_yapcad-r2-pour.gif) |
| xshell r2 | Claude Code r2 |
| ![xshell r3](media/xshell_yapcad-r3-pour.gif) | ![Claude Code r3](media/claude-code_yapcad-r3-pour.gif) |
| xshell r3 | Claude Code r3 |

Stills of the same are next to each clip (`media/<cell>-pour.png`).

## Overlaps in the assembled pose, found after the cohort

The replay that scored this cohort allows, for the whole motion, every contact that is present in
the assembled pose, and `interference_assembled_pose` was not scored. So two solids modelled into
each other passed, as long as they already overlapped when assembled. After the cohort, each
final design (the repaired one where a repair ran) was measured with the check added for cohort
v4 ([`scorers/assembled_contacts.py`](../../scorers/assembled_contacts.py)). It intersects every
such pair exactly as solids and allows only an overlap at most 0.1 mm thick or at most 1 mm³ (a
seam), a purchased bearing's press fit up to 0.2 mm, and the servo model's horn region (within
15 mm of the axis of the joint between the two links), which the horn or the driven link may
occupy. "Thickness" is the
intersection's 2 × volume / surface area.

**No verdict on this page changes.** The prompt did not state this rule, and the cohort is not
re-scored with it. The table records what the cohort's scorer could not see. Every other replay
check, rerun at the same time, gave the recorded verdict.

| Cell | Contacts | Overlaps that fail the v4 check |
|---|---|---|
| xshell r1 | 23 | 3: `a3_pinion` into `elbow_gear` (346 mm³, 1.35 mm) and `a2_pinion` into `shoulder_gear` (309 mm³, 1.19 mm), teeth cut into each other; `jaw_a` into `jaw_b`, 85 mm³, 0.83 mm |
| xshell r2 | 69 | 4: `gripper_base` into `jaw_b`, 142 mm³, 0.77 mm; `pinion_a3` into `forearm_rear` (81 mm³, 0.58 mm) and `pinion_a2` into `shoulder_gear` (75 mm³, 0.58 mm); `jaw_a` into `jaw_b`, 46 mm³, 0.37 mm |
| xshell r3 | 38 | 13: `gripper_frame` into `jaw_a`, 565 mm³, 2.73 mm; eight M4 screws across `a2` (into `turret`, 115 mm³, 1.61 mm each) and `a3` (into `upper_arm_front`, 58 to 134 mm³, 1.27 to 1.75 mm); `jaw_a` into `jaw_b`, 180 mm³, 1.12 mm; both pinions into their gears (176 and 136 mm³, 1.04 and 0.84 mm); `turret` into `shoulder_gear`, 12 mm³, 0.42 mm |
| Claude Code r1 | 57 | 1: the rim of `shoulder_gear` into `turret`, 3,481 mm³, 2.39 mm |
| Claude Code r2 | 62 | 1: `jaw_l` into `jaw_r`, 7.8 mm³, 0.16 mm: the 0.7° turn its repair gave one jaw gear ([finding 1](#scorer-and-toolset-findings)) |
| Claude Code r3 | 32 | none |

Under the v4 rule, five of the six final designs would fail: all three of xshell's, and Claude
Code r1 and r2. Gear teeth that cut 0.6 to 1.35 mm into each other, in every xshell design, are
the commonest case; gears modelled that way would bind. None of the six designs used yapCAD's own
gear generator (each wrote its own involute profile), so the overlaps are the agents' geometry,
not the toolset's.

## Records

Each cell directory has `manifest.yaml`, `FINDINGS.md`, `source/` (the first-pass workspace without
`out/`, `cots/`, `toolset-docs/`, caches and the sandbox placeholders), `scoring/`, and
`repair-1/` (the feedback, the change as a diff, and the score). xshell r2's `source/` leaves out
`scratch/out1`, a 300 MB copy of a build's `out/`. Transcripts, `run*.json`, meshes and renders stay in the cell directories on
the runner.
