#!/usr/bin/env bash
# Run one cell under headless xshell (`xshell run`), with the shell sandboxed.
#
#   harnesses/xshell/run_cell.sh CELL_DIR              # the cell: prompt.md, all limits
#   harnesses/xshell/run_cell.sh CELL_DIR --probe TEXT # an isolation probe (writes probe-*.jsonl)
#   harnesses/xshell/run_cell.sh CELL_DIR --repair N   # repair round N on CELL/feedback/round-N.md
#
# A cell's session is durable (`run --durable --session cell`, in CELL/xshell/state) when the
# xshell build has --durable, so a repair round can continue it. Repair rounds (../README.md,
# "Repair rounds"): REPAIR_MODE resume or fresh; REPAIR_WALL (1h), REPAIR_ROUNDS (150). Writes
# transcript-repair-N.jsonl and run-repair-N.json; the workspace before the round, out/ aside, is
# kept in rounds/before-repair-N.tar.gz.
#
# CELL_DIR comes from harnesses/setup_cell.py. Environment knobs (recorded in run.json):
#   MODEL (claude-opus-5-5)  EFFORT (medium: matches the Claude Code cells)  WALL (5h)  MODEL_ROUNDS (500)  SHELL_TIMEOUT (30m)
#   CACHE_TTL (1h: shell steps and long outputs outlast 5m)  KEY_ENV (ANTHROPIC_API_KEY: the variable holding the API key)
#   BASE_URL (unset: https://api.anthropic.com)
#   PROVIDER (anthropic; openai for an OpenAI-compatible endpoint, such as a locally hosted model:
#   MODEL and BASE_URL required, KEY_ENV optional (keyless if unset), CONTEXT_TOKENS (262144);
#   the profile takes images (vision), and xshell's own compaction keeps the history inside the
#   window, since there is no server compaction. EFFORT, CACHE_TTL and COMPACT_AT do not apply.
#   MAX_IMAGES (unset: no limit): send only the most recent N images as images, the earlier ones
#   as placeholders, for an endpoint that limits images per request; needs an xshell with
#   max_images. MAX_OUTPUT_TOKENS (32768): the most tokens one reply may produce, sent as
#   max_tokens and held back from the window; without it the server's default applies, and a
#   reasoning model can spend that thinking and end the turn with nothing done. Needs an xshell
#   with max_output_tokens for the openai provider.)
#   COMPACT_AT (400000: the prompt size in tokens at which the API compacts; "off" for none)
#   PROVIDER_RETRIES (24: transient API failures retried in a row, in the profile and its ceiling)
#   XSHELL_REPO (~/Projects/xshell-cell: a checkout with the Anthropic provider, built here; a
#   worktree of its own, so the cell does not move with the checkout you work in), checked out at
#   the pin in ../pins.json; UNPINNED (0: refuse another commit)
#
# Isolation (verify with probes before a cell; see ../README.md):
#   - run_shell starts $SHELL, which here is a per-cell wrapper: zsh under sandbox-exec with
#     shell.sb on macOS, under bubblewrap on Linux. Read-write: the workspace, the numba cache, a
#     scratch HOME/TMPDIR. Read-only: the venv, the renderer, the interpreter the venv links to,
#     and the system. No network. Linux mounts only those paths plus /usr and /etc (no other home
#     directory, no /home), with a private /tmp and its own PID namespace.
#   - xshell's read tools (read_file, list_directory, view_image) are confined to the session's
#     directory, the workspace, symlink escapes included. Its write tools (write_file, edit_file)
#     are confined beneath the same directory by the same walk, and run in auto without approval.
#   - A private xshelld for the cell, with its own config, socket and state, started from the
#     cell's config. The API key is in its environment only; shells get neither it nor the
#     daemon's environment.
set -euo pipefail
# MEMORY_MAX (unset: no cap; Linux): the whole cell in a systemd scope with that memory cap (../memcap.sh)
source "$(dirname "$0")/../memcap.sh"; memcap_reexec "$0" "$@"
CELL=$(cd "$1" && pwd -P); shift
MODE=cell; PROBE=""; ROUND=""
if [[ "${1:-}" == "--probe" ]]; then MODE=probe; PROBE="$2"; fi
if [[ "${1:-}" == "--repair" ]]; then MODE=repair; ROUND="$2"; fi
HERE=$(cd "$(dirname "$0")" && pwd -P)
MODEL=${MODEL:-claude-opus-5-5}; EFFORT=${EFFORT:-medium}; WALL=${WALL:-5h}
MODEL_ROUNDS=${MODEL_ROUNDS:-500}; SHELL_TIMEOUT=${SHELL_TIMEOUT:-30m}; CACHE_TTL=${CACHE_TTL:-1h}
PROVIDER=${PROVIDER:-anthropic}; CONTEXT_TOKENS=${CONTEXT_TOKENS:-262144}; MAX_IMAGES=${MAX_IMAGES:-}
MAX_OUTPUT_TOKENS=${MAX_OUTPUT_TOKENS:-32768}
if [[ $PROVIDER == openai ]]; then KEY_ENV=${KEY_ENV:-}; else KEY_ENV=${KEY_ENV:-ANTHROPIC_API_KEY}; fi
COMPACT_AT=${COMPACT_AT:-400000}; PROVIDER_RETRIES=${PROVIDER_RETRIES:-24}
XSHELL_REPO=$(cd "${XSHELL_REPO:-$HOME/Projects/xshell-cell}" && pwd -P)
TIMEOUT_BIN=$(command -v timeout || command -v gtimeout)
seconds() {  # "5h", "90m", "1h30m" -> seconds
  local text=$1 total=0
  while [[ $text =~ ^([0-9]+)([smhd])(.*)$ ]]; do
    case ${BASH_REMATCH[2]} in s) m=1 ;; m) m=60 ;; h) m=3600 ;; d) m=86400 ;; esac
    total=$(( total + BASH_REMATCH[1] * m )); text=${BASH_REMATCH[3]}
  done
  [[ -z $text ]] || { echo "not a duration: $1" >&2; exit 2; }
  echo $total
}
case $PROVIDER in
  anthropic) [[ -n "${!KEY_ENV:-}" ]] || { echo "set $KEY_ENV to the API key" >&2; exit 2; } ;;
  openai)
    [[ -n ${BASE_URL:-} && $MODEL != claude-opus-5-5 ]] || { echo "PROVIDER=openai needs MODEL and BASE_URL" >&2; exit 2; }
    [[ -z $KEY_ENV || -n "${!KEY_ENV:-}" ]] || { echo "set $KEY_ENV to the API key" >&2; exit 2; }
    [[ $CONTEXT_TOKENS =~ ^[0-9]+$ ]] || { echo "CONTEXT_TOKENS is a token count" >&2; exit 2; }
    [[ -z $MAX_IMAGES || $MAX_IMAGES =~ ^[0-9]+$ ]] || { echo "MAX_IMAGES is a count" >&2; exit 2; }
    [[ $MAX_OUTPUT_TOKENS =~ ^[1-9][0-9]*$ ]] && (( MAX_OUTPUT_TOKENS < CONTEXT_TOKENS )) \
      || { echo "MAX_OUTPUT_TOKENS is a token count below CONTEXT_TOKENS" >&2; exit 2; } ;;
  *) echo "PROVIDER is anthropic or openai" >&2; exit 2 ;;
esac
# The pinned xshell (../pins.json); another commit needs UNPINNED=1, and run.json records it.
xshell_commit=$(git -C "$XSHELL_REPO" rev-parse HEAD)
xshell_pin=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["xshell"]["commit"])' "$HERE/../pins.json")
UNPINNED=${UNPINNED:-0}
if [[ $xshell_commit != "$xshell_pin"* && $UNPINNED != 1 ]]; then
  echo "$XSHELL_REPO is at ${xshell_commit:0:7}, the pin is $xshell_pin (harnesses/pins.json); UNPINNED=1 to run it anyway" >&2; exit 2
fi

RUN_JSON="$CELL/run.json"
if [[ $MODE == probe ]]; then
  PROMPT_FILE=$(mktemp); printf '%s\n' "$PROBE" > "$PROMPT_FILE"
  OUT="$CELL/probe-$(date -u +%H%M%S).jsonl"; ROUNDS=10; WALL_RUN=5m
elif [[ $MODE == repair ]]; then
  [[ $ROUND =~ ^[1-9][0-9]*$ ]] || { echo "--repair takes a round number" >&2; exit 2; }
  FEEDBACK="$CELL/feedback/round-$ROUND.md"
  [[ -s $FEEDBACK ]] || { echo "no $FEEDBACK: write it with scorers/feedback.py first" >&2; exit 2; }
  OUT="$CELL/transcript-repair-$ROUND.jsonl"; RUN_JSON="$CELL/run-repair-$ROUND.json"
  [[ -e "$OUT" ]] && { echo "$OUT exists: a round runs once" >&2; exit 2; }
  REPAIR_MODE=${REPAIR_MODE:-resume}; ROUNDS=${REPAIR_ROUNDS:-150}; WALL_RUN=${REPAIR_WALL:-1h}
  REPAIR_TEXT=$(sed -e "s/{ROUND}/$ROUND/g" -e "s/{WALL}/$(( $(seconds "$WALL_RUN") / 60 )) minutes/g" \
    "$HERE/../../tasks/repair.md")
  PROMPT_FILE=$(mktemp)
  case $REPAIR_MODE in
    resume)
      session=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session") or "")' "$CELL/run.json")
      [[ -n $session ]] || { echo "the cell's session is not durable; use REPAIR_MODE=fresh" >&2; exit 2; }
      printf '%s\n' "$REPAIR_TEXT" > "$PROMPT_FILE" ;;
    fresh)
      { cat "$CELL/prompt.md"
        printf '\n---\n\nYou worked on this task in an earlier session; its work is in the workspace. Since then:\n\n%s\n' "$REPAIR_TEXT"
      } > "$PROMPT_FILE" ;;
    *) echo "REPAIR_MODE is resume or fresh" >&2; exit 2 ;;
  esac
  mkdir -p "$CELL/rounds" "$CELL/workspace/feedback"
  tar -C "$CELL/workspace" --exclude ./out --exclude ./toolset-docs --exclude ./cots \
    --exclude '__pycache__' -czf "$CELL/rounds/before-repair-$ROUND.tar.gz" .
  cp "$FEEDBACK" "$CELL/workspace/feedback/round-$ROUND.md"
else
  PROMPT_FILE="$CELL/prompt.md"; OUT="$CELL/transcript.jsonl"; ROUNDS=$MODEL_ROUNDS; WALL_RUN=$WALL
  [[ -e "$OUT" ]] && { echo "transcript exists: a cell runs once" >&2; exit 2; }
fi

# The cell's xshell state. The scratch directory is the shell's HOME and TMPDIR.
X="$CELL/xshell"; SCRATCH="$X/home"
mkdir -p "$X/state" "$SCRATCH" "$CELL/numba-cache"
# xshelld wants its socket and state directories private to the user.
chmod 700 "$X" "$X/state"
SOCKET="$X/d.sock"
(( ${#SOCKET} < 100 )) || { echo "socket path too long: $SOCKET" >&2; exit 2; }
ENV_DIR=$(cd "$CELL/env" && pwd -P); BIN_DIR=$(cd "$CELL/bin" && pwd -P)
PYBASE=$("$ENV_DIR/bin/python3" -c 'import sys; print(sys.base_prefix)')
PYBASE=$(cd "$PYBASE" && pwd -P)
if [[ $(uname -s) == Linux ]]; then
command -v bwrap >/dev/null || { echo "no bwrap: apt install bubblewrap (harnesses/README.md, Linux)" >&2; exit 2; }
# bubblewrap: a new root holding only /usr (and its merged-/usr links), /etc and the cell's paths;
# every namespace unshared, the network included; the shell dies with xshell.
cat > "$X/shell.sh" <<EOF
#!/bin/bash
# run_shell's shell for this cell: zsh under bubblewrap (harnesses/xshell/run_cell.sh).
exec /usr/bin/env -i HOME="$SCRATCH" TMPDIR="$SCRATCH/" TMPPREFIX="$SCRATCH/zsh" XDG_CONFIG_HOME="$SCRATCH" \\
  NUMBA_CACHE_DIR="$CELL/numba-cache" LANG=C.UTF-8 TERM=dumb \\
  PATH="$ENV_DIR/bin:$BIN_DIR:/usr/bin:/bin:/usr/sbin:/sbin" \\
  /usr/bin/bwrap --unshare-all --die-with-parent \\
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/sbin /sbin \\
  --symlink usr/lib /lib --symlink usr/lib64 /lib64 --ro-bind /etc /etc \\
  --proc /proc --dev /dev --tmpfs /dev/shm --tmpfs /tmp \\
  --ro-bind "$PYBASE" "$PYBASE" --ro-bind "$ENV_DIR" "$ENV_DIR" --ro-bind "$BIN_DIR" "$BIN_DIR" \\
  --bind "$CELL/workspace" "$CELL/workspace" --bind "$CELL/numba-cache" "$CELL/numba-cache" \\
  --bind "$SCRATCH" "$SCRATCH" \\
  /usr/bin/zsh -f +o bgnice "\$@"
EOF
else
# The /usr/bin shims (git, python3) run xcrun; the developer directory first avoids its cache
# writes, which the profile denies.
DEV_BIN=$(xcode-select -p 2>/dev/null || echo /Library/Developer/CommandLineTools)/usr/bin
cp "$HERE/shell.sb" "$X/shell.sb"

cat > "$X/shell.sh" <<EOF
#!/bin/bash
# run_shell's shell for this cell: zsh under the cell's Seatbelt profile (harnesses/xshell).
# TMPPREFIX: zsh writes here-documents to \$TMPPREFIX* (default /tmp/zsh), which the profile denies.
# +o bgnice: zsh lowers background jobs' priority, which the profile denies ("nice(5) failed").
exec /usr/bin/env -i HOME="$SCRATCH" TMPDIR="$SCRATCH/" TMPPREFIX="$SCRATCH/zsh" XDG_CONFIG_HOME="$SCRATCH" \\
  NUMBA_CACHE_DIR="$CELL/numba-cache" LANG=en_US.UTF-8 TERM=dumb \\
  PATH="$ENV_DIR/bin:$BIN_DIR:$DEV_BIN:/usr/bin:/bin:/usr/sbin:/sbin" \\
  /usr/bin/sandbox-exec -f "$X/shell.sb" -D WORK="$CELL/workspace" -D NUMBA="$CELL/numba-cache" \\
  -D SCRATCH="$SCRATCH" -D ENV="$ENV_DIR" -D BIN="$BIN_DIR" -D PYBASE="$PYBASE" \\
  /bin/zsh -f +o bgnice "\$@"
EOF
fi
chmod +x "$X/shell.sh"

COMPACTION_LINES='context_management = "none"'; COMPACTION="off"
if [[ $COMPACT_AT != off ]]; then
  [[ $COMPACT_AT =~ ^[0-9]+$ ]] || { echo "COMPACT_AT is a token count or off" >&2; exit 2; }
  COMPACTION_LINES="context_management = \"compact\"
compact_at_tokens = $COMPACT_AT"
  COMPACTION="server, at $COMPACT_AT input tokens"
fi
BASE_URL_LINE=""
[[ -n "${BASE_URL:-}" ]] && BASE_URL_LINE="base_url = \"$BASE_URL\""
if [[ $PROVIDER == openai ]]; then
  KEY_LINE=""; [[ -n $KEY_ENV ]] && KEY_LINE="api_key_env = \"$KEY_ENV\""
  IMAGES_LINE=""; [[ -n $MAX_IMAGES ]] && IMAGES_LINE="max_images = $MAX_IMAGES"
  # History budget in bytes: about 3 bytes a token over the window less the reply's reserve,
  # which is the reply's limit.
  MODEL_PROFILE="provider = \"openai\"
model = \"$MODEL\"
$BASE_URL_LINE
$KEY_LINE
# The model takes images; without this xshell leaves view_image out of the toolset.
vision = true
$IMAGES_LINE
context_tokens = $CONTEXT_TOKENS
max_output_tokens = $MAX_OUTPUT_TOKENS
reserve_output_tokens = $MAX_OUTPUT_TOKENS
max_history_bytes = $(( (CONTEXT_TOKENS - MAX_OUTPUT_TOKENS) * 3 ))"
  EFFORT="server default"; THINKING="server default"; CACHE_TTL="n/a"
  COMPACTION="xshell, history kept within $CONTEXT_TOKENS tokens"
else
  THINKING="adaptive, summarized"
  MODEL_PROFILE="provider = \"anthropic\"
model = \"$MODEL\"
api_key_env = \"$KEY_ENV\"
$BASE_URL_LINE
effort = \"$EFFORT\"
thinking = \"adaptive\"
thinking_display = \"summarized\"
# The model takes images. Without this xshell leaves view_image out of the toolset, so the agent
# cannot look at its renders (cohort v2 and the build123d trial ran without it).
vision = true
max_output_tokens = 64000
context_tokens = 1000000
# xshell's own compaction is off: it edits earlier messages, which invalidates the replayed
# thinking (xshell docs/anthropic-provider.md 5.2). The API compacts instead, append-only.
max_history_bytes = 0
cache_ttl = \"$CACHE_TTL\"
$COMPACTION_LINES"
fi
cat > "$X/config.toml" <<EOF
default_model = "cell"

[models.cell]
$MODEL_PROFILE

[agent]
limits = "cell"

[agent.limit_profiles.cell]
provider_requests = $ROUNDS
tool_calls = 5000
wall_time = "$WALL_RUN"
shell_timeout = "$SHELL_TIMEOUT"
# A named profile starts from "default"; these take the "relaxed" values so they never end a
# long cell before the wall time does.
auto_continues = 50
tool_output_bytes = 134217728
tool_calls_per_response = 128
# A request that times out, drops or meets a rate limit or server fault is sent again, up to
# PROVIDER_RETRIES in a row (2 s to 5 min apart; 24 is about an hour and a half of outage).
provider_retries = $PROVIDER_RETRIES

[session_fabric]
enabled = true
socket = "$SOCKET"
state_directory = "$X/state"
max_approval = "auto"

[session_fabric.max_limits]
provider_requests = $ROUNDS
tool_calls = 5000
wall_time = "$WALL_RUN"
shell_timeout = "$SHELL_TIMEOUT"
# A named profile starts from "default"; these take the "relaxed" values so they never end a
# long cell before the wall time does.
auto_continues = 50
tool_output_bytes = 134217728
tool_calls_per_response = 128
# A request that times out, drops or meets a rate limit or server fault is sent again, up to
# PROVIDER_RETRIES in a row (2 s to 5 min apart; 24 is about an hour and a half of outage).
provider_retries = $PROVIDER_RETRIES
EOF

# Build the client; runall builds and starts the daemon from the same checkout.
cargo build -q --release --manifest-path "$XSHELL_REPO/Cargo.toml" -p xshell-cli
XSHELL="$XSHELL_REPO/target/release/xshell"
runall() {
  # XSHELL_ENV_FILE=/dev/null: never load the checkout's .env, which may hold other keys.
  SHELL="$X/shell.sh" XSHELL_CONFIG="$X/config.toml" XSHELL_ENV_FILE=/dev/null \
    "$XSHELL_REPO/scripts/runall.sh" "$@"
}
trap 'runall stop >/dev/null 2>&1 || true' EXIT
runall start > "$X/daemon-start.log" 2>&1 || { cat "$X/daemon-start.log" >&2; exit 1; }

started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
# The session: durable and named in a cell, so a repair round can resume it; ephemeral otherwise.
SESSION_ARGS=(--ephemeral); SESSION_NAME=""
if [[ $MODE == cell ]] && "$XSHELL" run --help 2>/dev/null | grep -q -- '--durable'; then
  SESSION_ARGS=(--durable --session cell); SESSION_NAME=cell
elif [[ $MODE == repair && $REPAIR_MODE == resume ]]; then
  SESSION_ARGS=(--session "$session"); SESSION_NAME=$session
fi
xshell_dirty=$([[ -n $(git -C "$XSHELL_REPO" status --porcelain --untracked-files=no) ]] && echo true || echo false)
if [[ $MODE != probe ]]; then
  python3 - "$RUN_JSON" <<PY
import json, sys
json.dump({"started_utc": "$started", "provider": "$PROVIDER", "model": "$MODEL", "effort": "$EFFORT",
           "thinking": "$THINKING", "vision": True, "max_images": ${MAX_IMAGES:-None},
           "max_output_tokens": $([[ $PROVIDER == openai ]] && echo "$MAX_OUTPUT_TOKENS" || echo None), "model_rounds": $ROUNDS, "wall": "$WALL_RUN",
           "shell_timeout": "$SHELL_TIMEOUT", "cache_ttl": "$CACHE_TTL", "compaction": "$COMPACTION",
           "provider_retries": $PROVIDER_RETRIES,
           "base_url": "${BASE_URL:-https://api.anthropic.com}",
           "harness": "xshell", "harness_version": "$("$XSHELL" --version 2>/dev/null || echo unknown)",
           "xshell_commit": "$xshell_commit", "xshell_dirty": "$xshell_dirty" == "true",
           "harness_pin": "$xshell_pin", "unpinned": $UNPINNED == 1,
           "session": "$SESSION_NAME" or None, "repair_round": ${ROUND:-None}, "repair_mode": "${REPAIR_MODE:-}" or None,
           "memory_max": "${MEMORY_MAX:-}" or None,
           "invocation": "xshell --config xshell/config.toml run ${SESSION_ARGS[*]} --output jsonl --approval auto --limits cell --prompt-file PROMPT, under timeout WALL + 10m"},
          open(sys.argv[1], "w"), indent=2)
PY
fi

cd "$CELL/workspace"
set +e
# xshell enforces the wall time itself; the outer timeout is a backstop.
"$TIMEOUT_BIN" --signal=TERM --kill-after=60 "$(( $(seconds "$WALL_RUN") + 600 ))" \
  "$XSHELL" --config "$X/config.toml" run "${SESSION_ARGS[@]}" --output jsonl --approval auto \
  --limits cell --prompt-file "$PROMPT_FILE" > "$OUT" 2> "${OUT%.jsonl}.stderr"
rc=$?
set -e
echo "exit $rc (124 = outer timeout) -> $OUT"
if [[ $MODE != probe ]]; then
  python3 - "$RUN_JSON" "$OUT" "$rc" "$(memcap_peak)" <<'PY'
import json, sys, datetime
path, out, rc, peak = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
d = json.load(open(path))
d.update(finished_utc=datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), exit_code=rc,
         memory_peak_bytes=None if peak == "None" else int(peak))
for line in open(out):
    try:
        event = json.loads(line)
    except ValueError:
        continue
    if event.get("event") == "result":
        d.update(outcome=event.get("outcome"), usage=event.get("usage"))
json.dump(d, open(path, "w"), indent=2)
PY
fi
exit $rc
