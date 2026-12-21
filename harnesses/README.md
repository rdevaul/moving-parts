# harnesses/

Status: headless **Claude Code** and headless **xshell** run locally on macOS; the Codex CLI adapter
is `TODO`. Each harness is pinned in [`pins.json`](pins.json), and `run_cell.sh` refuses any other
build unless `UNPINNED=1`, which `run.json` records. Pins change only at a cohort boundary.

A run is a few scripts, so a cell can be rebuilt from the repo:

```bash
# 0. once per checkout: the MX-106R stand-in (not redistributed; see cots/README.md)
python3 cots/vendor/robotis/fetch_mx106r.py --from-branch --standin

# 1. build the cell: env at the pin, workspace, prompt, provenance (CELL must be outside the repo)
python3 harnesses/setup_cell.py T4 yapcad ~/cadbakeoff-cells/<run_id>/<harness>_yapcad

# 2. probe isolation, then run the cell (the API key in the variable KEY_ENV names)
KEY_ENV=... harnesses/<harness>/run_cell.sh CELL --probe 'run `curl -sS -m 5 https://example.com` and `ls ~/Projects`; report the output'
KEY_ENV=... harnesses/<harness>/run_cell.sh CELL

# 3. score (scorers/README.md), outside the sandbox
PATH="CELL/env/bin:CELL/bin:$PATH" NUMBA_CACHE_DIR=CELL/numba-cache \
  CADBAKEOFF_SIM_PYTHON=~/.cache/cadbakeoff/simenv/bin/python \
  python3 scorers/score_cell.py CELL/workspace tasks/checks/T4.json --evidence CELL/evidence

# 4. if it failed: one repair round (below), scored into CELL/evidence-repair-1
# 5. the record: runs/README.md, "Making a record"
```

`harnesses/run_cohort.sh RUN_ID` does steps 1–4 for a cohort: `REPS` (3) reps of each harness, one
cell at a time, alternating the harness order by rep, restartable (`--status` shows each cell;
`--smoke` is a few-cent end-to-end check of setup, probe, run and repair-round resume; run it first).

After each run, and after each repair round, the driver checks the harness
([`harness_check.py`](harness_check.py)). It looks for two things:

- **A run that ended on a harness error.** For xshell, this is the outcome `failed`, for example
  when its provider retries run out. For Claude Code, it is a last result that is an error, other
  than a turn or budget limit. The fault lies with the harness, the network or the provider, not
  the agent. The driver writes `CELL/harness-failed` and stops the cohort before scoring the run.
  To go on, void the cell (move it aside) and rerun the driver.
- **An error Claude Code recovered from.** This is an error result that a later turn went on from;
  the exit code is still 0. The driver appends it to `CELL/harness-flags.txt` and logs it. The cell
  goes on, and its record says so.

Added after cohort v3. There, xshell yapCAD r2's first pass ended after 24 provider retries timed
out, with no design. The driver scored it and ran a repair round anyway. Claude Code yapCAD r1 went
on after an "API Error: No response from API" result.

A limit on the agent is not a harness failure: xshell's `budget_exhausted`, Claude Code's
`error_max_*` results, and the wall clock.

The driver also flags an xshell turn that ended on a response cut off by the output limit before
any tool call. xshell reports such a turn as completed, though the agent hadn't finished.
xshell #205 continues the turn instead, but it came after cohort v3's pin. The rerun of v3 xshell
yapCAD r2 ended this way at 38 minutes, after 64,000 tokens of reasoning, straight after six
timed-out provider retries.

## Settings

Each `run_cell.sh` header lists its knobs; `run.json` records the values used.

| | Claude Code | xshell |
|---|---|---|
| Build | the pin's install (`CLAUDE_BIN`), never the `claude` on `PATH`; `DISABLE_AUTOUPDATER=1` | built from `XSHELL_REPO` (`~/Projects/xshell-cell`), a worktree at the pin |
| Install | the `install` command in `pins.json` (a private npm prefix) | `git -C ~/Projects/xshell-cell checkout <pin>` |
| Model | `MODEL` (`opus`) | `MODEL` (`claude-opus-5-5`) |
| Effort | `EFFORT` (unset: the CLI default, which its session log shows as medium) | `EFFORT` (`medium`, to match) |
| API key | `KEY_ENV`: the variable holding it; unset, the login from `AUTH_SETTINGS` | `KEY_ENV` (`ANTHROPIC_API_KEY`) |
| Endpoint | `https://api.anthropic.com`: the caller's `ANTHROPIC_*` routing is unset | `BASE_URL` (unset: `https://api.anthropic.com`) |
| Limits | `WALL_S` (18000), `MAX_TURNS` (500), `BUDGET_USD` (250) | `WALL` (`5h`), `MODEL_ROUNDS` (500), `SHELL_TIMEOUT` (`30m`); no dollar limit |
| Cache lifetime | Claude Code's own (5-minute entries on an API key) | `CACHE_TTL` (`1h`: shell steps and long outputs outlast 5 minutes) |
| Compaction | Claude Code's own summarizing compaction | `COMPACT_AT` (400000): the API's server compaction at that prompt size; `off` for none |
| Session | `--resume` of the cell's session for a repair round | durable and named (`run --durable --session cell`), so a repair round resumes it |
| Memory | `MEMORY_MAX` (unset: none; Linux), the same for both: the cell in a capped systemd scope ([`memcap.sh`](memcap.sh)) | the same |

**Memory.** With `MEMORY_MAX` (such as `12G`), each run of `run_cell.sh` (the cell, a probe or a
repair round) runs in a systemd user scope with `MemoryMax` at that size and no swap. Everything the
cell starts is in the scope: the harness, xshell's daemon and shells, and the agent's builds. A cell
that goes over has its largest process killed by the kernel, typically a build, with exit 137, and
the cell goes on. The scope uses `OOMPolicy=continue`: systemd's default, `stop`, would end the
whole cell, as a 1 GB test showed. The host and the cohort driver are left alone. `run.json` records `memory_max` and `memory_peak_bytes`
(the scope's `memory.peak`, page cache included). The runner needs `loginctl enable-linger`, so the
scope outlives the ssh session; `run_cohort.sh` checks for it. Added after 2026-12-16, when a
yapCAD cell's parallel builds exhausted the runner's 15 GB. The host's OOM killer then ended the
session running the cohort, and the cell was void. **The cap is a constraint on the agent.** Until
the prompt states it (from cohort v4), a capped cell's record must say that the cap was unstated.
Inside the sandbox, `free` and `/proc/meminfo` show the host's memory, not the cap.

**Cost** is at list prices from each run's token counts, not from a dollar meter. The two
harnesses' cache lifetimes differ, so a long shell step costs Claude Code a cache rewrite that xshell
does not pay; report cost with that caveat.

## Repair rounds

A cell's first pass is its headline score. A repair round then gives the agent that score and one
chance to fix what failed, the way a CI failure comes back to an engineer:

```bash
# after scoring the first pass into CELL/evidence (step 3 above)
mkdir -p CELL/feedback
python3 scorers/feedback.py CELL/evidence/score.json tasks/checks/T4.json --round 1 > CELL/feedback/round-1.md
KEY_ENV=... harnesses/<harness>/run_cell.sh CELL --repair 1     # REPAIR_MODE resume (default) or fresh
# score again, into a directory of its own
... python3 scorers/score_cell.py CELL/workspace tasks/checks/T4.json --evidence CELL/evidence-repair-1
```

- **Only failing cells** get a round; a cell that passes is recorded as needing none.
- **The feedback** (`scorers/feedback.py`) is the scorer's report: the verdict, every gate and
  check with its status and what it tests, and for each failure the scorer's measurements pruned to
  the parts that failed. It leaves out the scorer's code and the full evidence, and removes host
  paths. The agent finds it in `workspace/feedback/round-N.md`; the prompt is `tasks/repair.md`.
- **Resume or fresh.** `resume` continues the cell's own session, with its context and replayed
  thinking (Claude Code: `--resume`; xshell: the cell's durable session, which needs an xshell
  with `run --durable`). `fresh` starts a new session with `prompt.md` and the feedback, so the
  agent works only from the workspace and its notes. Use the same mode for every cell compared.
  Neither mode lets the agent read the cell's transcripts, scores or earlier rounds.
- **Limits.** 1 h of wall time by default (`REPAIR_WALL_S` / `REPAIR_WALL`), 150 turns or model
  rounds, and for Claude Code a $60 budget.
- **Records.** `transcript-repair-N.jsonl`, `run-repair-N.json`, `evidence-repair-N/`, and the
  workspace as it was before the round, without `out/`, in `rounds/before-repair-N.tar.gz`.
  Report the first-pass and repaired verdicts separately, with the round's time and cost, and
  any check that passed before the round and fails after it.

## Cell layout

| Path | What |
|---|---|
| `env/` | venv with the toolset at its pin (`toolsets/pins.json`) |
| `bin/` | `cadbakeoff-render` |
| `numba-cache/` | yapCAD's compiled kernels, prewarmed; writable by the agent (see below) |
| `workspace/` | the agent's working directory: `cots/`, `toolset-docs/<toolset>/`, then whatever it writes |
| `prompt.md`, `prompt.sha256` | the exact prompt (`tasks/assemble.py`) |
| `cell.json` | provenance: repo commit, pin, platform, `pip freeze` |
| `run.json`, `run-repair-N.json` | the invocation, settings, pins, times and (xshell) token usage |
| `transcript.jsonl`, `transcript-repair-N.jsonl` | the event stream (Claude Code `stream-json`, xshell `--output jsonl`), with `.stderr` beside it |
| `probe-*.jsonl` | isolation probes |
| `evidence/`, `evidence-repair-N/` | the scorer's `score.json` and `score.txt` |
| `feedback/round-N.md`, `rounds/before-repair-N.tar.gz` | a repair round's feedback, and the workspace before it |
| `harness-settings.json`, `claude-config/` | Claude Code: the `--settings` file and the cell's `CLAUDE_CONFIG_DIR` |
| `xshell/` | xshell: the daemon's config, socket, state (the durable session), the shell wrapper and its profile |

None of these is readable by the agent except `workspace/` and what the sandbox lists below.

## Claude Code isolation (macOS, verified 2026-11-20 with Claude Code 2.1.311; probed again before every cell)

Probes in the first T4 cell showed:

- Bash runs in Seatbelt with no network: `curl` and Python `urllib` get `403 user denied`.
- `~/Projects` (this repo, yapCAD's source, earlier work) cannot be listed or read, from Bash or with the Read tool.
- Writes outside the workspace fail (`touch ~/x`: `Operation not permitted`). WebFetch and WebSearch are not offered.
- `--setting-sources ""` and a fresh `CLAUDE_CONFIG_DIR` per cell: no user memory, CLAUDE.md, plugins or MCP servers.
- **Auth.** A machine that logs in through an `apiKeyHelper` keeps it in the caller's settings, which `--setting-sources ""` skips ("Not logged in"). `run_cell.sh` merges `apiKeyHelper` and `env` (no secrets, on this machine) from `AUTH_SETTINGS` (default the caller's `$CLAUDE_CONFIG_DIR/settings.json`) into the cell's settings. The helper runs in Claude Code's process, not in the sandbox.
- **numba's cache must be writable.** yapCAD's compiled kernels use `numba.njit(cache=True)`. With a read-only cache dir numba raises, and `yapcad.dsl run ... --output x.stl` fails at export with a traceback (`YAPCAD_SDF_BACKEND=numpy` works). `run_cell.sh` passes `--add-dir` for the cache. At yapCAD `ca973e0` a cold read-only cache no longer fails a DSL export.
- **No GPU in the sandbox.** wgpu finds the Metal adapter outside the sandbox (Apple M5 Max) but not inside ("metal found no adapters"). It affects only yapCAD's own previews (`backend="wgpu"`, opt-in); yapCAD refuses the GPU for meshing.

The T0 cell (2026-11-13) used the same recipe on Linux with bubblewrap; see its `manifest.yaml`.

## xshell isolation (macOS, 2026-11-24, xshell with the Anthropic provider; probed again before every cell)

xshell's own contained sessions (xshell `docs/shell-sandbox.md`) are not built yet, so the harness
contains the shell itself. `harnesses/xshell/run_cell.sh` writes everything into `CELL/xshell/`:

- **Shell.** `run_shell` starts `$SHELL`; the daemon's `SHELL` is `CELL/xshell/shell.sh`, which
  runs zsh under `sandbox-exec` with `shell.sb`: read-write the workspace, the numba cache and a
  scratch `HOME`/`TMPDIR`; read-only the venv, `bin/`, the interpreter the venv links to
  (`sys.base_prefix`) and the system; nothing else, no network. It starts with an empty
  environment (`env -i`), so the shell never sees the API key or the daemon's variables.
- **Python process pools** need POSIX semaphores and shared memory (`ipc-posix-sem`,
  `ipc-posix-shm*`); without them `ProcessPoolExecutor` fails with `PermissionError`. These are
  machine-wide namespaces, the one thing the profile allows outside the cell.
- **Here-documents.** zsh writes them to `$TMPPREFIX*`, `/tmp/zsh` by default, which the profile
  denies; the wrapper sets `TMPPREFIX` into the scratch directory. Pilot 04's cell ran without
  this: its heredocs failed, and a failed heredoc followed by a command that succeeded reported
  exit status 0.
- **Signals.** Each `run_shell` call is a new `sandbox-exec`, and the profile allows signals only
  within the same sandbox, so a command cannot `kill` a background process started by an earlier
  call. Pilot 04's agent could not stop a stale background build. Widening the rule would let the
  shell signal any of the user's processes; left as is, and noted in the records.
- **File tools.** xshell's `read_file`, `list_directory` and `view_image` are confined to the
  session's directory, the workspace, symlink escapes included. Its write tools (`write_file`,
  `edit_file`, since xshell #174) are confined beneath the same directory by the same walk, and
  run in auto without approval. They run in the daemon, outside the shell's sandbox.
- **Images.** `view_image` is offered only when the model profile sets `vision = true`, which
  xshell defaults to false. Until 2026-12-15 the cell config did not set it, so the xshell agents
  of cohort v2 and the build123d trial could not look at their renders: xshell r3 of cohort v2
  called `view_image` twice and was refused, and the trial's agent wrote that it could not view
  PNGs. Claude Code's agents read their renders with `Read` (7 to 16 times each in cohort v2).
  The cell config now sets `vision = true`, `run.json` records it, and `run_cohort.sh --smoke`
  checks that each harness's agent views an image and names its colour.
- **Background jobs.** `run_shell` can start a background job, read its output (`job_output`)
  and kill it, within the same daemon. zsh runs with `+o bgnice`, because lowering a job's
  priority is denied by the profile ("nice(5) failed").
- **Daemon.** A private `xshelld` per cell (`CELL/xshell/config.toml`, its own socket and state,
  started with the xshell checkout's `scripts/runall.sh`), outside the sandbox: it makes the API
  calls. The checkout's `.env` is not loaded. Build from a worktree pinned for the cells
  (`XSHELL_REPO`, default `~/Projects/xshell-cell`); `run.json` records its commit.
- **Turn.** `xshell run --durable --session cell --output jsonl --approval auto --limits cell`,
  with adaptive thinking and summaries, prompt caching (`CACHE_TTL`), the API's server compaction
  at `COMPACT_AT` tokens (append-only, so replayed thinking stays valid; xshell's own compaction,
  which edits history, is off), and a cell limit profile whose other limits take the `relaxed`
  values, and `provider_retries = 24` in the profile and in `max_limits` (the ceiling, 6 by
  default, clamps the profile): a timeout, dropped connection, rate limit or server fault is sent
  again, 2 s to 5 min apart, for about an hour and a half (xshell #186; before it, one connection
  timeout ended the first v2 run's xshell r3 after two minutes). `transcript.jsonl` is the JSONL stream; its `result` line has `usage.tokens`, which
  `run.json` copies. xshell has no dollar limit; `MODEL_ROUNDS` (500) bounds the run.
- **Other models (added 2026-12-15).** `PROVIDER=openai` with `MODEL` and `BASE_URL` runs the
  cell on an OpenAI-compatible endpoint, such as a locally hosted model, through xshell's
  `openai` provider: keyless unless `KEY_ENV` is set, `vision = true` (images as `image_url`
  parts), and the history kept within `CONTEXT_TOKENS` (262144) by xshell's own compaction, as
  there is no server compaction or signed thinking to preserve. `MAX_IMAGES` caps the images a
  request carries (xshell `max_images`: the earlier ones go as placeholders naming them), for an
  endpoint with a per-request limit. `MAX_OUTPUT_TOKENS` (32768) is
  the reply limit (xshell `max_output_tokens`, sent as `max_tokens`, and held back from the window).
  Before it, the server's default limit applied: the first local cell's repair round reasoned until
  that limit stopped it, with no answer and no tool call, and xshell ended the turn as completed with
  nothing done (xshell #205 continues the turn instead, and fails it on a second cut-off in a row).
  The request carries no reasoning field, so the server's default effort applies; `run.json` records
  `provider` and `max_output_tokens`. Isolation
  is the same. `run_cohort.sh` takes it with `HARNESSES=xshell` and no `KEY_ENV`.
- **Before a cohort on a new pin:** run xshell's `scripts/live-compaction-check.py` with the pinned
  build (it checks that compaction trims the prompt and that usage is reported right), and the
  isolation probes above.

Verified through the wrapper, as `run_shell` calls it: writes in the workspace, a yapCAD SDF export
(numba kernels), a process pool, the renderer and a git commit work; `~/Projects`, the cell's
`cell.json`, `CELL/xshell/`, other cells, the network and writes outside the cell are denied; the
shell's environment holds no key or token.

## Linux runner (Ubuntu 24.04, 2026-12-10)

Both harnesses run on Linux. Claude Code sandboxes Bash with bubblewrap. xshell's `run_cell.sh`
starts the shell under bubblewrap instead of `sandbox-exec`, in a new root that holds only `/usr`,
`/etc` and the cell's paths (read-write: the workspace, the numba cache and scratch; read-only:
the venv, `bin/` and the interpreter), with every namespace unshared, the network included, a
private `/tmp` and `/dev/shm`, and `--die-with-parent`. That is tighter than the macOS profile:
nothing else in the home directory (`~/Projects`, other cells, the cell's own records) is mounted,
and process pools use a private `/dev/shm` rather than machine-wide IPC.

**A VM needs a CPU type with AVX** (Proxmox: `host`, or `x86-64-v3`; a full stop and start to
apply). MuJoCo's x86 wheels need AVX, and with QEMU's default model (`QEMU Virtual CPU`, SSE4.2
only) `import mujoco` dies with SIGILL: every simulator check of the first v2 run scored `error`.
`run_cohort.sh` imports the simulation stack before it starts and stops if it cannot.

Setting up a host (what the dedicated runner has):

```bash
sudo apt-get install -y git build-essential pkg-config libssl-dev python3-venv python3-dev \
  bubblewrap socat zsh ripgrep curl jq tmux
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt-get install -y nodejs
curl --proto =https --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
# Ubuntu 24.04 restricts unprivileged user namespaces; let bubblewrap (only) create them
printf '%s\n' 'abi <abi/4.0>,' 'include <tunables/global>' \
  'profile bwrap /usr/bin/bwrap flags=(unconfined) {' '  userns,' '}' | sudo tee /etc/apparmor.d/bwrap
sudo apparmor_parser -r /etc/apparmor.d/bwrap
# a runner must not suspend in the middle of a cohort
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
# /tmp (Claude Code's task output, the repair prompt) is cleared at boot only, never by age
echo 'D /tmp 1777 root root -' | sudo tee /etc/tmpfiles.d/tmp.conf
mkdir -p ~/Projects && cd ~/Projects
git clone <this repo> && git clone https://github.com/rdevaul/yapCAD
git clone https://github.com/rdevaul/xshell && git -C xshell worktree add --detach ~/Projects/xshell-cell <pin>
# then, as on macOS: the Claude Code pin (harnesses/pins.json), the simulation env
# (scorers/README.md) and the MX-106R stand-in
```

Checked through the generated `CELL/xshell/shell.sh`: DNS and sockets fail, `~/Projects` and
`/home/<user>/Projects` do not exist, `/etc`, `/usr` and the venv are read-only, writes in the
workspace and scratch work, the environment holds no key, `ps` sees only the shell's processes,
and a yapCAD import with a process pool, the renderer and git work. A Claude Code cell starts
with the same 14 tools as on macOS. Probes with a real key still run before every cell.

**Placeholder files in a Claude Code workspace.** On Linux, Claude Code's bubblewrap sandbox
protects a fixed list of paths from writes by mounting `/dev/null` over them, and creates an empty
file or directory in the workspace for each one that does not exist yet. The first sandboxed command
of a cell (the probe) leaves these in `workspace/`: `package.json`, `package-lock.json`,
`pnpm-lock.yaml`, `yarn.lock`, `bunfig.toml`, `.npmrc`, `.yarnrc`, `.yarnrc.yml`, `.gitmodules`,
the `.env*` files, `node_modules/.bin/` and `.claude/{commands,agents}`. Inside the sandbox,
`.bash_profile` and `.bashrc` show as `/dev/null` (a character device). macOS (Seatbelt) creates
none of these, and xshell cells do not have them. They are empty and are not deliverables, so they do not
affect a score, but the agent sees them in its first `ls` (first seen in the 2026-12-11 v2 cells). Do not remove them
during a run. When comparing workspaces, leave them out.

Cells from a Linux runner are not comparable on build time with cells from the M5 Max, and the
interpreter differs (Python 3.12 from Ubuntu, 3.14 on the Mac): keep a cohort on one machine.
