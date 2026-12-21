#!/usr/bin/env bash
# Run one cell under headless Claude Code, sandboxed.
#
#   harnesses/claude-code/run_cell.sh CELL_DIR              # the cell: prompt.md, all budgets
#   harnesses/claude-code/run_cell.sh CELL_DIR --probe TEXT # an isolation probe (writes probe-*.jsonl)
#   harnesses/claude-code/run_cell.sh CELL_DIR --repair N   # repair round N on CELL/feedback/round-N.md
#
# Repair rounds (../README.md, "Repair rounds"): REPAIR_MODE resume (continue the cell's session) or
# fresh (a new session given prompt.md and the feedback); REPAIR_WALL_S (3600), REPAIR_TURNS (150),
# REPAIR_BUDGET_USD (60). Writes transcript-repair-N.jsonl and run-repair-N.json; the workspace
# before the round, out/ aside, is kept in rounds/before-repair-N.tar.gz.
#
# CELL_DIR comes from harnesses/setup_cell.py. Environment knobs (recorded in run.json):
#   MODEL (opus)  MAX_TURNS (500)  WALL_S (18000)  BUDGET_USD (250)  EFFORT (unset: CLI default)
#   CLAUDE_BIN (the pin's install, ../pins.json; never the claude on PATH)  UNPINNED (0: refuse another version)
#   KEY_ENV (unset: the login from AUTH_SETTINGS): the variable holding an API key. Claude Code gets
#   it as ANTHROPIC_API_KEY and no login helper; KEY_ENV itself is unset, and the API key is scrubbed
#   from the environment of the agent's commands (CLAUDE_CODE_SUBPROCESS_ENV_SCRUB). Any other
#   ANTHROPIC_* or CLAUDE_CODE_USE_* variable in the caller's environment is unset, so the cell goes
#   to https://api.anthropic.com and not to a gateway the caller's shell points at.
#
# Isolation (verify with probes before a cell; see README.md here):
#   - Bash runs in Claude Code's sandbox (Seatbelt on macOS, bubblewrap on Linux) with no network
#     (allowedDomains empty) and no unsandboxed escape; writes confined to the workspace.
#   - WebFetch/WebSearch denied, and the tools that reach other Claude sessions or schedule work
#     (SendMessage, ListAgents, PushNotification, DesignSync, Cron*, ScheduleWakeup, RemoteTrigger). Reads (Read tool and sandboxed Bash) of ~/Projects, the Claude
#     config dirs, every other cell under the same cells root, other projects' Claude Code temp
#     dirs and anything named for claude in /tmp, and the cell's own provenance files denied.
#   - A fresh CLAUDE_CONFIG_DIR per cell and --setting-sources "": no user memory, CLAUDE.md,
#     settings, plugins, or MCP servers. Auth comes from the caller's environment.
set -euo pipefail
# MEMORY_MAX (unset: no cap; Linux): the whole cell in a systemd scope with that memory cap (../memcap.sh)
source "$(dirname "$0")/../memcap.sh"; memcap_reexec "$0" "$@"
CELL=$(cd "$1" && pwd); shift
MODE=cell; PROBE=""; ROUND=""
if [[ "${1:-}" == "--probe" ]]; then MODE=probe; PROBE="$2"; fi
if [[ "${1:-}" == "--repair" ]]; then MODE=repair; ROUND="$2"; fi
HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=${MODEL:-opus}; MAX_TURNS=${MAX_TURNS:-500}; WALL_S=${WALL_S:-18000}; BUDGET_USD=${BUDGET_USD:-250}
TIMEOUT_BIN=$(command -v timeout || command -v gtimeout)
# The pinned Claude Code (../pins.json), never the one on PATH, which updates itself. CLAUDE_BIN
# overrides it; a version other than the pin needs UNPINNED=1, and run.json records it.
PIN_VERSION=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["claude-code"]["version"])' "$HERE/../pins.json")
PIN_BIN=$(python3 -c 'import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1]))["claude-code"]["bin"]))' "$HERE/../pins.json")
CLAUDE_BIN=${CLAUDE_BIN:-$PIN_BIN}
[[ -x $CLAUDE_BIN ]] || { echo "no Claude Code at $CLAUDE_BIN: install it with the command in harnesses/pins.json" >&2; exit 2; }
export DISABLE_AUTOUPDATER=1
CLAUDE_VERSION=$("$CLAUDE_BIN" --version)
UNPINNED=${UNPINNED:-0}
if [[ ${CLAUDE_VERSION%% *} != "$PIN_VERSION" && $UNPINNED != 1 ]]; then
  echo "Claude Code is $CLAUDE_VERSION, the pin is $PIN_VERSION (harnesses/pins.json); UNPINNED=1 to run it anyway" >&2; exit 2
fi

# Auth: a machine that logs in through an apiKeyHelper (e.g. a gateway) keeps it in the caller's
# settings, which --setting-sources "" skips. Merge only `apiKeyHelper` and `env` from AUTH_SETTINGS
# (default: the caller's $CLAUDE_CONFIG_DIR/settings.json) into the cell's settings file. The
# helper runs in Claude Code's own process, outside the Bash sandbox; the agent cannot read it.
AUTH_SETTINGS=${AUTH_SETTINGS:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json}
AUTH="login from $AUTH_SETTINGS"; CELL_KEY=""
if [[ -n "${KEY_ENV:-}" ]]; then
  [[ -n "${!KEY_ENV:-}" ]] || { echo "set $KEY_ENV to the API key" >&2; exit 2; }
  CELL_KEY=${!KEY_ENV}; unset "$KEY_ENV"; AUTH_SETTINGS=""; AUTH="API key (KEY_ENV)"
fi
python3 - "$CELL" "$AUTH_SETTINGS" <<'PY'
import glob, json, os, re, sys
cell, auth = sys.argv[1], sys.argv[2]
home = os.path.expanduser("~")
# the operator's projects and every Claude Code config dir: ~/.claude, ~/.claude-*, $CLAUDE_CONFIG_DIR
deny_dirs = [os.path.join(home, "Projects"), os.path.join(home, ".claude"), os.path.join(home, ".config", "claude")]
deny_dirs += sorted(d for d in glob.glob(os.path.join(home, ".claude-*")) if os.path.isdir(d))
if os.environ.get("CLAUDE_CONFIG_DIR"):
    conf = os.path.abspath(os.path.expanduser(os.environ["CLAUDE_CONFIG_DIR"]))
    if conf not in deny_dirs:
        deny_dirs.append(conf)
deny_files = [os.path.join(cell, f) for f in ("cell.json", "run.json", "harness-settings.json")]
# the cell's records: transcripts, scores, the operator's copy of the feedback, earlier rounds
deny_files += [os.path.join(cell, f) for f in ("transcript*", "run-repair-*", "probe-*", "score*")]
deny_dirs += [os.path.join(cell, d) for d in ("evidence*", "feedback", "rounds", "probes", "void-attempt-*", "claude-config")]
# other cells next to this one (CELLS_ROOT/RUN_ID/CELL): earlier agents' workspaces and transcripts
root = os.path.dirname(os.path.dirname(cell))
for run in sorted(os.listdir(root)):
    rdir = os.path.join(root, run)
    if not os.path.isdir(rdir):
        continue
    for other in sorted(os.listdir(rdir)):
        odir = os.path.join(rdir, other)
        if odir != cell and os.path.isdir(odir):
            deny_dirs.append(odir)
# Claude Code's per-project temp dirs (task output of this session's caller and of earlier cells),
# and anything else in /tmp named for claude (config profiles); the cell keeps its own temp dir
tmp = "/private/tmp" if os.path.isdir("/private/tmp") else "/tmp"  # macOS, Linux
own = re.sub(r"[^A-Za-z0-9-]", "-", os.path.join(cell, "workspace"))
def hide(path):
    # both spellings on macOS: /tmp is a symlink, and the Read tool matches the path as written
    for p in sorted({path, "/tmp" + path[len(tmp):]}):
        (deny_dirs if os.path.isdir(path) else deny_files).append(p)
for name in sorted(os.listdir(tmp)):
    path = os.path.join(tmp, name)
    if name == f"claude-{os.getuid()}" and os.path.isdir(path):
        for x in sorted(os.listdir(path)):
            if x != own:
                hide(os.path.join(path, x))
    elif "claude" in name:
        hide(path)
# Tools that reach outside the cell: the web, other Claude sessions on this machine (messages,
# notifications), design sync, and scheduled or self-waking work that could outlive the run.
deny = ["WebFetch", "WebSearch", "SendMessage", "ListAgents", "PushNotification", "DesignSync",
        "CronCreate", "CronDelete", "CronList", "ScheduleWakeup", "RemoteTrigger"]
deny += [f"Read(/{d}/**)" for d in deny_dirs] + [f"Edit(/{d}/**)" for d in deny_dirs]
deny += [f"Read(/{f})" for f in deny_files]
settings = {
    "permissions": {"allow": ["Bash", "Read", "Edit", "Write", "Glob", "Grep"], "deny": deny},
    "sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False,
                "network": {"allowedDomains": []}},
}
if os.path.exists(auth):
    src = json.load(open(auth))
    for k in ("apiKeyHelper", "env"):
        if k in src:
            settings[k] = src[k]
with open(os.path.join(cell, "harness-settings.json"), "w") as fh:
    json.dump(settings, fh, indent=2)
PY

export PATH="$CELL/env/bin:$CELL/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# numba must be able to write its cache: yapCAD's kernels use cache=True, and numba raises (the
# mesh export fails) when the cache dir is read-only. --add-dir below makes it sandbox-writable.
export NUMBA_CACHE_DIR="$CELL/numba-cache"
mkdir -p "$NUMBA_CACHE_DIR"
export CLAUDE_CONFIG_DIR="$CELL/claude-config"
mkdir -p "$CLAUDE_CONFIG_DIR"
cd "$CELL/workspace"

RUN_JSON="$CELL/run.json"; resume=()
if [[ $MODE == probe ]]; then
  PROMPT="$PROBE"; OUT="$CELL/probe-$(date -u +%H%M%S).jsonl"; TURNS=10; WALL=300
elif [[ $MODE == repair ]]; then
  [[ $ROUND =~ ^[1-9][0-9]*$ ]] || { echo "--repair takes a round number" >&2; exit 2; }
  FEEDBACK="$CELL/feedback/round-$ROUND.md"
  [[ -s $FEEDBACK ]] || { echo "no $FEEDBACK: write it with scorers/feedback.py first" >&2; exit 2; }
  OUT="$CELL/transcript-repair-$ROUND.jsonl"; RUN_JSON="$CELL/run-repair-$ROUND.json"
  [[ -e "$OUT" ]] && { echo "$OUT exists: a round runs once" >&2; exit 2; }
  REPAIR_MODE=${REPAIR_MODE:-resume}; TURNS=${REPAIR_TURNS:-150}; WALL=${REPAIR_WALL_S:-3600}
  BUDGET_USD=${REPAIR_BUDGET_USD:-60}
  REPAIR_TEXT=$(sed -e "s/{ROUND}/$ROUND/g" -e "s/{WALL}/$(( WALL / 60 )) minutes/g" "$HERE/../../tasks/repair.md")
  case $REPAIR_MODE in
    resume)
      # the session of the latest earlier run: round N-1's transcript, or the cell's
      prev="$CELL/transcript.jsonl"; (( ROUND > 1 )) && prev="$CELL/transcript-repair-$(( ROUND - 1 )).jsonl"
      SESSION=$(python3 -c 'import json,sys
ids=[json.loads(l).get("session_id") for l in open(sys.argv[1]) if l.strip()]
print([i for i in ids if i][-1])' "$prev") || { echo "no session to resume in $prev" >&2; exit 2; }
      resume=(--resume "$SESSION"); PROMPT=$REPAIR_TEXT ;;
    fresh)
      PROMPT="$(cat "$CELL/prompt.md")

---

You worked on this task in an earlier session; its work is in the workspace. Since then:

$REPAIR_TEXT" ;;
    *) echo "REPAIR_MODE is resume or fresh" >&2; exit 2 ;;
  esac
  mkdir -p "$CELL/rounds" "$CELL/workspace/feedback"
  tar -C "$CELL/workspace" --exclude ./out --exclude ./toolset-docs --exclude ./cots \
    --exclude '__pycache__' -czf "$CELL/rounds/before-repair-$ROUND.tar.gz" .
  cp "$FEEDBACK" "$CELL/workspace/feedback/round-$ROUND.md"
else
  PROMPT=$(cat "$CELL/prompt.md"); OUT="$CELL/transcript.jsonl"; TURNS=$MAX_TURNS; WALL=$WALL_S
  [[ -e "$OUT" ]] && { echo "transcript exists: a cell runs once" >&2; exit 2; }
fi
args=(-p "$PROMPT" --model "$MODEL" --settings "$CELL/harness-settings.json" --setting-sources ""
      --add-dir "$NUMBA_CACHE_DIR" --strict-mcp-config --max-turns "$TURNS" --max-budget-usd "$BUDGET_USD"
      --output-format stream-json --verbose ${resume[@]+"${resume[@]}"})
[[ -n "${EFFORT:-}" ]] && args+=(--effort "$EFFORT")

started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [[ $MODE != probe ]]; then
  python3 - "$RUN_JSON" <<PY
import json, sys
json.dump({"started_utc": "$started", "model": "$MODEL", "max_turns": $TURNS, "wall_s": $WALL,
           "budget_usd": $BUDGET_USD, "effort": "${EFFORT:-default}", "auth": "${AUTH/#login from $HOME/login from ~}",
           "harness_version": "$CLAUDE_VERSION", "harness_pin": "$PIN_VERSION", "unpinned": $UNPINNED == 1,
           "repair_round": ${ROUND:-None}, "repair_mode": "${REPAIR_MODE:-}" or None,
           "memory_max": "${MEMORY_MAX:-}" or None,
           "invocation": "claude -p PROMPT --model $MODEL --settings harness-settings.json --setting-sources '' --add-dir NUMBA_CACHE_DIR --strict-mcp-config --max-turns $TURNS --max-budget-usd $BUDGET_USD --output-format stream-json --verbose${resume[@]+ --resume SESSION}"},
          open(sys.argv[1], "w"), indent=2)
PY
fi
key_env=()
if [[ -n $CELL_KEY ]]; then
  # The key goes to the API itself: drop any routing the caller's environment carries (a gateway's
  # ANTHROPIC_BASE_URL and model names, Bedrock or Vertex switches, another token).
  for v in $(compgen -e | grep -E '^(ANTHROPIC_|CLAUDE_CODE_USE_|AWS_BEARER_TOKEN)' || true); do key_env+=(-u "$v"); done
  key_env+=(ANTHROPIC_API_KEY="$CELL_KEY" CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1)
fi
set +e
/usr/bin/env ${key_env[@]+"${key_env[@]}"} "$TIMEOUT_BIN" --signal=TERM --kill-after=60 "$WALL" "$CLAUDE_BIN" "${args[@]}" > "$OUT" 2> "${OUT%.jsonl}.stderr"
rc=$?
set -e
echo "exit $rc (124 = wall clock) -> $OUT"
if [[ $MODE != probe ]]; then
  python3 - "$RUN_JSON" "$rc" "$(memcap_peak)" <<'PY'
import json, sys, datetime
p, rc, peak = sys.argv[1], int(sys.argv[2]), sys.argv[3]
d = json.load(open(p)); d.update(finished_utc=datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), exit_code=rc,
                                 memory_peak_bytes=None if peak == "None" else int(peak))
json.dump(d, open(p, "w"), indent=2)
PY
fi
exit $rc
