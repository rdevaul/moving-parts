> **Public snapshot.** The agents' design source (`source/`) and repair diffs are held out of this repository; see [WITHHELD.md](../WITHHELD.md).

# runs/

The committed record of every cell that has been run: what the agent wrote, how it scored, and
where it came from. The runs before 2026-12-11 are **pilots**: one rep per cell, so none of them is a
cohort result. `2026-12-11-T4-v2` is the first cohort: three reps of each harness. Cohort v3 is two runs, `2026-12-16-T4-v3-build123d` and `2026-12-16-T4-v3-yapcad`, at the same pins apart from the toolset. Each run's own
page (where it has one) has the comparison, the clips and the notes.

## Index

Verdicts are the scorer's, at the scorer commit the record names. "Repaired" is the verdict after
one repair round ([`harnesses/README.md`](../harnesses/README.md#repair-rounds)); a run before
pilot 05 had no repair rounds.

| Run | Tier | Cell | Toolset pin | First pass | Repaired | Page |
|---|---|---|---|---|---|---|
| `2026-11-12-pilot-T0-01` | T0 | Claude Code subagent, build123d | 0.13.0 | 5/5 gates, 8/8 after the `NOTES.md` contract fix | — | [findings](2026-11-12-pilot-T0-01/claude-code-subagent_build123d/FINDINGS.md) |
| `2026-11-12-pilot-T0-01` | T0 | Claude Code subagent, yapCAD | `0536ad9` | **PASS** 5/5, 8/8 | — | [findings](2026-11-12-pilot-T0-01/claude-code-subagent_yapcad/FINDINGS.md) |
| `2026-11-13-T0-01` | T0 | Claude Code, build123d | 0.13.0 | **PASS** 5/5, 8/8 | — | [findings](2026-11-13-T0-01/claude-code_build123d/FINDINGS.md) |
| `2026-11-20-pilot-T4-01` | T4 | Claude Code, yapCAD | `3abc2d0` | not completed (4 h limit) | — | [findings](2026-11-20-pilot-T4-01/claude-code_yapcad/FINDINGS.md) |
| `2026-11-21-pilot-T4-02` | T4 | Claude Code, build123d | 0.13.0 | **FAIL** 7/7, 9/11 | — | [page](2026-11-21-pilot-T4-02/README.md) |
| `2026-11-21-pilot-T4-02` | T4 | Claude Code, yapCAD | `ca973e0` | **PASS** 7/7, 11/11 | not needed | [page](2026-11-21-pilot-T4-02/README.md) |
| `2026-11-24-pilot-T4-03` | T4 | xshell, yapCAD | `ca973e0` | void (API key expired at 49 min) | — | [page](2026-11-24-pilot-T4-03/README.md) |
| `2026-11-24-pilot-T4-04` | T4 | xshell, yapCAD | `ca973e0` | **FAIL** 7/7, 10/11 | — | [page](2026-11-24-pilot-T4-04/README.md) |
| `2026-11-24-pilot-T4-05` | T4 | xshell, yapCAD | `ca973e0` | **FAIL** 7/7, 8/11 | **PASS** 11/11 ($0.92, 21 min) | [page](2026-11-24-pilot-T4-05/README.md) |
| `2026-11-24-pilot-T4-05` | T4 | Claude Code, yapCAD | `ca973e0` | **FAIL** 7/7, 9/11 | **PASS** 11/11 ($2.15, 33 min) | [page](2026-11-24-pilot-T4-05/README.md) |
| `2026-12-11-T4-v2` | T4 | xshell r1, yapCAD | `fdcfe6a` | **FAIL** 7/7, 10/11 | **PASS** 11/11 ($0.96, 16 min) | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-11-T4-v2` | T4 | Claude Code r1, yapCAD | `fdcfe6a` | **FAIL** 7/7, 8/11 | **PASS** 11/11 ($4.59, 20 min) | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-11-T4-v2` | T4 | Claude Code r2, yapCAD | `fdcfe6a` | **FAIL** 7/7, 9/11 | **PASS** 11/11 ($4.77, 14 min) | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-11-T4-v2` | T4 | xshell r2, yapCAD | `fdcfe6a` | **PASS** 7/7, 11/11 | not needed | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-11-T4-v2` | T4 | xshell r3, yapCAD | `fdcfe6a` | **FAIL** 7/7, 8/11 | **FAIL** 6/7, 10/11 ($1.06, 28 min) | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-11-T4-v2` | T4 | Claude Code r3, yapCAD | `fdcfe6a` | **FAIL** 7/7, 9/11 | **PASS** 11/11 ($9.30, 29 min) | [page](2026-12-11-T4-v2/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | xshell r1, build123d | 0.14.0 | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($0.38, 2 min) | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | Claude Code r1, build123d | 0.14.0 | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($2.13, 6 min) | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | Claude Code r2, build123d | 0.14.0 | **PASS** 7/7, 13/13 | not needed | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | xshell r2, build123d | 0.14.0 | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($0.60, 23 min) | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | xshell r3, build123d | 0.14.0 | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($0.59, 4 min) | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-build123d` | T4 | Claude Code r3, build123d | 0.14.0 | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($7.17, 21 min) | [page](2026-12-16-T4-v3-build123d/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | xshell r1, yapCAD | `820f545` | **FAIL** 7/7, 12/13 | **PASS** 13/13 ($0.57, 20 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | Claude Code r1, yapCAD | `820f545` | **FAIL** 7/7, 10/13 | **PASS** 13/13 ($12.77, 40 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | Claude Code r2, yapCAD | `820f545` | **FAIL** 7/7, 9/13 | **PASS** 13/13 ($5.97, 15 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | xshell r2, yapCAD (third attempt, under a 12 GB cap) | `820f545` | **FAIL** 7/7, 11/13 | **PASS** 13/13 ($1.21, 21 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | xshell r3, yapCAD | `820f545` | **FAIL** 7/7, 11/13 | **PASS** 13/13 ($1.29, 27 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |
| `2026-12-16-T4-v3-yapcad` | T4 | Claude Code r3, yapCAD (rerun under a 12 GB cap) | `820f545` | **FAIL** 5/7, 11/13 | **FAIL** 7/7, 12/13 ($14.74, 52 min) | [page](2026-12-16-T4-v3-yapcad/README.md) |

Pilots 01–05 are cohort v1's harness and scorer shakedown. Cohort v2 starts with the pins of
2026-12-08 (xshell `5e74ae1`, Claude Code 2.1.332, yapCAD `fdcfe6a`; see
[`harnesses/pins.json`](../harnesses/pins.json) and [`toolsets/pins.json`](../toolsets/pins.json)).
Records from different pins are not pooled. Cohort v2's xshell r3 ran at xshell `4fd9a6e` after a
harness failure voided its first attempt; the other five cells ran at `8c928af` (the run page).
Cohort v3 runs at xshell `4fd9a6e`, Claude Code 2.1.332, yapCAD `820f545` and build123d 0.14.0.
Its yapCAD Claude Code r3 was rerun under a 12 GB memory cap, which the prompt did not state,
after the host ran out of memory during its first attempt (the run page). Its yapCAD xshell r2 is
a third attempt, under the same cap. The first two were voided as harness failures that the
runner's network caused or made worse (the run page).

## What a record holds

Everything under `runs/` is gitignored except an allowlist (`.gitignore`), so a record keeps
what is needed to rebuild and re-score it and nothing that can be regenerated:

```
runs/<run_id>/
  README.md                  the run's comparison page (optional; one per run, not per cell)
  media/*.gif, *.png         clips and renders the page shows (MP4s stay out)
  <harness>_<toolset>/       one directory per cell
    manifest.yaml            provenance: tier, pins, harness version, limits, cost, times, isolation
    FINDINGS.md              the result, the design, and every failure, each claim with a number
    source/                  the agent's workspace without out/, cots/ or toolset-docs/: what
                             build.sh needs to rebuild out/ (agent-written; CI does not lint it)
    scoring/                 score_cell.json and score_cell.txt of the first pass
    repair-N/                one per repair round: feedback.md (what the agent was given),
                             changes.diff (source/ before -> after), score_cell.json, score_cell.txt
```

What stays out of git: transcripts and `run*.json` (they stay in the cell directory), meshes and
renders (rebuildable from `source/`), the MX-106R files (not redistributable;
[`cots/README.md`](../cots/README.md)), and the model ID (the manifest names the model class).

### `manifest.yaml`

Plain `key: value` lines at the top level (`regress_runs.py` reads `tier:`, `toolset:` and
`regression:` without a YAML parser), then nested blocks. A T4 record (pilot 05's is the model)
has:

| Key | What |
|---|---|
| `run_id`, `kind`, `cohort`, `tier` | the run; `kind: pilot` for a pilot, `cohort` for a cohort cell |
| `regression` | `skip` with a comment saying why, for a record CI does not rebuild (every T4 record: see [`scorers/README.md`](../scorers/README.md#t4-records-are-re-scored-by-hand)) |
| `cell` | model class (never the model ID), effort, thinking, `harness`, `harness_version`, `harness_invocation`, `isolation`, `toolset`, `toolset_version`, `toolset_docs`, `renderer` |
| `prompt`, `reps` | how the prompt was assembled (and at which commit); 1 rep for every pilot, 3 per harness in cohort v2 |
| `started_utc`, `finished_utc`, `exit` | from `run.json` |
| `agent` | wall time, model rounds or turns, tool calls, compactions, tokens, `cost_usd_estimated` at list prices |
| `scoring` | scorer commit, verdict, gates and checks |
| `handicaps` | harness problems that affected the run, if any |
| `repair_rounds` | per round: mode, limits, wall time, cost, verdict |
| `notes` | anything a reader needs to interpret the result |

## Making a record

After a cell is scored (and, if it failed, after its repair round is scored):

1. `mkdir -p runs/<run_id>/<harness>_<toolset>/` and copy into `source/` the cell's
   `workspace/` without `out/`, `cots/`, `toolset-docs/`, `feedback/` and `__pycache__/`. For a
   repaired cell, `source/` is the **first-pass** workspace (`rounds/before-repair-1.tar.gz`), and
   the round's change is `repair-1/changes.diff` (`diff -ruN` of the two trees).
2. Copy `evidence/score.json` and `score.txt` to `scoring/score_cell.json` and `score_cell.txt`;
   for each round, `feedback/round-N.md` and `evidence-repair-N/score.*` into `repair-N/`.
3. Replace host paths in everything copied: the cell directory becomes `CELL`, `/Users/<name>`
   becomes `~`. Check with `grep -rn "/Users/\|/private/var" runs/<run_id>`.
4. Write `manifest.yaml` from `cell.json` and `run*.json` (no model ID), and `FINDINGS.md`
   from the score: the verdict line first, then each failure with the scorer's numbers.
5. Add a row to the index above. For a T4 record, set `regression: skip` and say why.
6. Open a PR. CI's `checks` job runs on it; `pilot-regression` rebuilds any T0 record.
