# T4 pilot 04: xshell and Claude Code, side by side

Two cells, one harness each. The model, the CAD library (yapCAD `ca973e0`), the sandbox policy and
the 5 h limit are the same. Both agents designed a six-axis KUKA-style arm that pours from a bottle
into a cup and can hold 1 kg at 750 mm. The Claude Code cell is pilot 02's; this run adds the xshell
cell. The clips show each design in a MuJoCo forward simulation at its fastest feasible timing,
with the servo torques on the right.

**Read this with three caveats.**
- It is one rep each.
- The prompts differ. Since c2be917 the T4 prompt states the pour-precision criterion. The xshell
  agent saw it; Claude Code's agent did not, though both were scored on it.
- The xshell cell carried three harness handicaps that Claude Code did not (see
  [Harness differences](#harness-differences)).

This page describes two runs; it does not rank the harnesses.

| | Claude Code (pilot 02) | xshell (pilot 04) |
|---|---|---|
| Verdict | **PASS**: 7/7 gates, 11/11 checks | **FAIL**: 7/7 gates, 10/11 checks |
| Failed checks | none | `printed_parts_flat_on_bed` (`jaw_b`) |
| Agent time | 2 h 22 min | 3 h 18 min |
| Cost (list prices) | $11.75 | $12.80 |
| Model turns, tool calls | 95 turns, 92 tool calls | 124 model rounds, 131 tool calls |
| Printed parts, bodies | 16, 147 | 18, 158 |
| System mass | 8.4 kg | 10.6 kg |
| Base | round hub, six legs, 2.4 kg steel disc | 250 mm plate, four diagonal legs, two 2.0 kg steel bars |
| Gearing | A1 3:1, A2 4:1, A3 3:1; outboard 608 on every pinion | A2 4:1, A3 3:1, 6800 on each pinion; A1, A4–A6 direct |
| One build (scorer, same machine) | 1,797 s | 1,412 s |

Details: [xshell findings](xshell_yapcad/FINDINGS.md) ·
[Claude Code findings](../2026-11-21-pilot-T4-02/claude-code_yapcad/FINDINGS.md). The scores are in
each cell's `scoring/`.

## The designs

| Claude Code | xshell |
|---|---|
| ![Claude Code arm, assembled](media/claude-code-assembly.png) | ![xshell arm, home pose](media/xshell-assembly.png) |
| 825 × 609 × 553 mm, assembled pose | 837 × 606 × 625 mm, home pose |

## The pour

The arm picks up the bottle, carries it over the cup and tips it past 125°.

| Claude Code | xshell |
|---|---|
| ![Claude Code arm pouring](media/claude-code-pour.gif) | ![xshell arm pouring](media/xshell-pour.gif) |
| 6.15 s; A2 limits the pace at 0.75 of its torque–speed line | 7.76 s; the direct A1 limits the pace at 0.71 |

## Base slew with 1 kg (A1, −165° to +165°)

| Claude Code | xshell |
|---|---|
| ![Claude Code arm slewing with 1 kg](media/claude-code-slew.gif) | ![xshell arm slewing with 1 kg](media/xshell-slew.gif) |
| 7.29 s. Through 3:1 the A1 servo turns three times as far | 3.25 s. The direct A1 sets the pace (0.68 of its line) |

## Shoulder lift with 1 kg (A2)

| Claude Code | xshell |
|---|---|
| ![Claude Code arm lifting 1 kg](media/claude-code-lift.gif) | ![xshell arm lifting 1 kg](media/xshell-lift.gif) |
| 3.22 s over −35° to 81° | 3.14 s over −35° to 78° |

## Loads

| | Claude Code | xshell |
|---|---|---|
| 1 kg at 750 mm, worst motor | 46.8 % of stall | 49.0 % of stall |
| Worst static motor load, 1 kg over the workspace | 47.9 % of stall (A2, 475 poses) | 52.8 % of stall (A2, 479 poses) |
| Holding 1 kg at the load pose: droop | 6.6 mm | 7.7 mm |
| Smallest dynamic tipping margin | 92 mm | 95 mm |
| Peak A2 pinion mesh force in the loaded moves (taken by its bearing) | 311 N | 282 N |
| Servo saturation in any run | none | none |

## Pour precision

The check is described in [pilot 02's page](../2026-11-21-pilot-T4-02/README.md#pour-precision-new-check).
The limit is 28 mm: the cup's inner radius minus the bottle neck's.

| | Claude Code | xshell |
|---|---|---|
| **Worst budget (limit 28 mm)** | **17.2 mm, pass** | **15.6 mm, pass** |
| Planned mouth offset from the cup axis | 9.0 mm | 0.0 mm |
| Simulated tracking error | 2.8 mm | 5.3 mm |
| Backlash at the slack joints | 5.4 mm | 10.4 mm |
| Slack joints | A1, A4, A6, gripper | all seven |
| Lowest mouth height minus error (rim at 110 mm) | 134.5 mm | 179.4 mm |

The two arms reach a similar total by different routes:
- The xshell agent, whose prompt stated the criterion, planned the bottle mouth exactly over the
  cup's axis.
- Its pour, though, leaves every joint slack at some point, A2 and A3 included. So backlash
  counts on all seven joints, nearly double Claude Code's.
- Its direct-drive A1 also lags more in the carry: up to 11.1 mm over the whole pour, against
  4.1 mm.

## The failing check

`printed_parts_flat_on_bed` asks that each printed part, as exported, rest on at least 50 mm² of
flat face at z = 0. In `jaw_b`'s print orientation the part stands on the tips of its gear teeth
and the flat jaw plate is in the air: 0.3 mm² touches the bed. Its twin `jaw_a` stands on a
1,091 mm² face. The fix is a one-line change of orientation.

![jaw_b as exported](media/xshell-jaw_b.png)

## The runs

| | Claude Code | xshell |
|---|---|---|
| Effort, thinking | default (medium), adaptive | medium, adaptive (summarized) |
| Tools | Bash 71, Read 11, Write 7, Edit 1, Monitor 1, ToolSearch 1 | `run_shell` 114, `read_file` 12, `list_directory` 5 |
| Output tokens | 224K | 293K |
| Cache reads, writes | 21.4M, 373K (1 h) | 16.3M, 461K (1 h) |
| Largest prompt | 386K tokens, no compaction | 403K tokens, then one server-side compaction |
| Cost split | output $4.47, reads $4.29, writes $2.98 | output $5.86, reads $3.26, writes $3.67 |

xshell has no file-writing tool, so its agent wrote files through shell here-documents. That is
part of why its output is larger.

## Harness differences

These problems hit the xshell cell. Claude Code has none of them.

- **Here-documents failed** under the sandbox, because zsh writes them to `/tmp/zsh`. When a
  failed heredoc was followed by a command that succeeded, the call reported exit status 0, so at
  least once an edit silently did not apply. The agent found the cause and worked around it.
  Fixed in the harness at e1681c0.
- **A diagnostic hung for the full 60-minute shell timeout:** an hour of the 5. Claude Code's
  Bash tool times out after at most 10 minutes. The xshell harness default is now 30 minutes.
- **The agent could not kill a stale background build.** Each `run_shell` call is its own sandbox,
  and signals are allowed only within one. Not fixed (`harnesses/README.md`).

## What the simulation leaves out

The same as [pilot 02](../2026-11-21-pilot-T4-02/README.md#what-the-simulation-leaves-out):
- Gears are ideal in the dynamics.
- The servo gains are assumed.
- The links are rigid.
- The stream is not modelled.
- The bottle is rigid and full.

For the xshell clips only, the viewer meshes of its 12 largest bodies were decimated by vertex
clustering to fit MuJoCo's 200,000-face limit per mesh. The agent meshed its large parts at 0.8 mm
without simplification. The simulation itself ran on the agent's meshes. The Claude Code clips are
re-rendered from pilot 02's recordings with the same renderer and cameras.
