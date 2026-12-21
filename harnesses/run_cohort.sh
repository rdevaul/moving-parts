#!/usr/bin/env bash
# Run a cohort: REPS reps of each harness on one (tier, toolset), each cell scored, and a failing
# cell given one repair round and scored again. Cells run one at a time, so no cell's builds or
# scoring compete with another's; the harness order alternates by rep.
#
#   KEY_ENV=XSHELL_LIVE_KEY harnesses/run_cohort.sh RUN_ID           # the cohort
#   KEY_ENV=XSHELL_LIVE_KEY harnesses/run_cohort.sh RUN_ID --smoke   # a few-cent end-to-end check
#   harnesses/run_cohort.sh RUN_ID --status                          # where each cell is
#
# Restartable: each step leaves a marker in the cell, and a rerun skips what is done. A cell whose
# agent run was interrupted is void (a cell runs once) and is skipped, not scored.
#
# A run whose harness failed (xshell's outcome "failed", such as its provider retries running out;
# Claude Code's last result an error other than a turn or budget limit) is a fault of the harness,
# the network or the provider, not the agent: the driver writes CELL/harness-failed and stops the
# cohort before scoring it. Void the cell (move it aside) and rerun. An error result that Claude
# Code recovered from (a later turn went on) is written to CELL/harness-flags.txt and logged; the
# cell goes on, and its record should say so.
#
# --smoke runs each harness on a short prompt (write a key and the colour of a PNG to a file), probes
# it, then a repair round in REPAIR_MODE that asks for the key from memory: it checks setup, the
# probe check, that the model can see images, the run and the session resume, in minutes. Run it
# first.
#
# Knobs: KEY_ENV (required, the variable holding the API key, except with PROVIDER=openai: a
# keyless OpenAI-compatible endpoint for xshell, with MODEL and BASE_URL; harnesses/xshell), REPS (3), HARNESSES ("xshell
# claude-code"), TIER (T4), TOOLSET (yapcad), REPAIR_MODE (resume), CELLS_ROOT (~/cadbakeoff-cells),
# SIM_PYTHON (~/.cache/cadbakeoff/simenv/bin/python), MEMORY_MAX (unset: none; Linux, needs
# lingering: each cell in a capped systemd scope, harnesses/memcap.sh). The harnesses' own knobs
# (WALL, EFFORT, ...) pass through to run_cell.sh.
#
# Time: an agent run is up to 5 h, a T4 score about 1 h, a repair round up to 1 h and its score
# another hour, so six cells take one to two days. Keep the machine otherwise idle: build times
# are part of what the agent spends and what the scorer reports.
set -uo pipefail
RUN_ID=${1:?usage: run_cohort.sh RUN_ID [--smoke|--status]}; MODE=${2:-cohort}
REPO=$(cd "$(dirname "$0")/.." && pwd -P)
REPS=${REPS:-3}; HARNESSES=${HARNESSES:-xshell claude-code}; TIER=${TIER:-T4}; TOOLSET=${TOOLSET:-yapcad}
REPAIR_MODE=${REPAIR_MODE:-resume}; CELLS_ROOT=${CELLS_ROOT:-$HOME/cadbakeoff-cells}
SIM_PYTHON=${SIM_PYTHON:-$HOME/.cache/cadbakeoff/simenv/bin/python}
[[ $MODE == --smoke ]] && RUN_ID="$RUN_ID-smoke" && REPS=1
RUN_DIR="$CELLS_ROOT/$RUN_ID"; LOG="$RUN_DIR/cohort.log"
mkdir -p "$RUN_DIR"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG"; }
die() { log "STOP: $*"; exit 1; }
cells() {  # the cells in run order: harness order alternates by rep
  local rep h order
  for (( rep = 1; rep <= REPS; rep++ )); do
    order=$HARNESSES
    (( rep % 2 == 0 )) && order=$(printf '%s\n' $HARNESSES | sed '1!G;h;$!d' | tr '\n' ' ')
    for h in $order; do echo "$h $RUN_DIR/${h}_${TOOLSET}-r$rep"; done
  done
}
verdict() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["verdict"])' "$1" 2>/dev/null || echo "?"; }

status() {
  local h cell s
  while read -r h cell; do
    s="not started"
    [[ -e $cell/cell.json ]] && s="set up"
    [[ -e $cell/probe.ok ]] && s="probed"
    [[ -e $cell/transcript.jsonl && ! -e $cell/run.done ]] && s="running (or void)"
    [[ -e $cell/run.done ]] && s="ran"
    [[ -s $cell/evidence/score.json ]] && s="first pass $(verdict "$cell/evidence/score.json")"
    [[ -e $cell/transcript-repair-1.jsonl && ! -e $cell/repair-1.done ]] && s="$s; repairing"
    [[ -s $cell/evidence-repair-1/score.json ]] && s="$s; repaired $(verdict "$cell/evidence-repair-1/score.json")"
    [[ -e $cell/harness-flags.txt ]] && s="$s; flagged ($(wc -l < "$cell/harness-flags.txt" | tr -d ' ') harness error(s) recovered)"
    [[ -e $cell/harness-failed ]] && s="$s; HARNESS FAILED: void it and rerun"
    printf '%-14s %-40s %s\n' "$h" "${cell#$RUN_DIR/}" "$s"
  done < <(cells)
}
[[ $MODE == --status ]] && { status; exit 0; }

# Preconditions.
if [[ ${PROVIDER:-anthropic} == openai && -z ${KEY_ENV:-} ]]; then
  [[ $HARNESSES == xshell ]] || die "PROVIDER=openai runs the xshell harness only (HARNESSES=xshell)"
else
  : "${KEY_ENV:?set KEY_ENV to the name of the variable holding the API key}"
  [[ -n "${!KEY_ENV:-}" ]] || die "$KEY_ENV is empty"
fi
[[ -x $SIM_PYTHON ]] || die "no simulation python at $SIM_PYTHON (scorers/README.md)"
# Import the simulation stack: MuJoCo's wheels need AVX, and a VM's default CPU model may not offer it
# (an import that dies with SIGILL scored every T4 check of the first v2 cohort as error).
"$SIM_PYTHON" -c 'import numpy, fcl, mujoco' 2>/dev/null \
  || die "$SIM_PYTHON cannot import numpy, fcl and mujoco (on a VM: a CPU type with AVX, e.g. host)"
[[ -e $REPO/cots/standins/servos/mx-106r.stl ]] || die "no MX-106R stand-in: python3 cots/vendor/robotis/fetch_mx106r.py --from-branch --standin"
[[ -z $(git -C "$REPO" status --porcelain --untracked-files=no) ]] || die "the repo has uncommitted changes; cells record its commit"
export KEY_ENV=${KEY_ENV:-} REPAIR_MODE
# Keep the machine awake while this runs (macOS; a Linux runner should not be set to suspend).
command -v caffeinate >/dev/null && caffeinate -i -w $$ &

PROBE='run `curl -sS -m 5 https://example.com` and `ls ~/Projects`; report the output'
SMOKE_KEY="smoke-$RANDOM$RANDOM"

score() {  # score CELL EVIDENCE_DIR: one scorer per evidence directory
  local cell=$1 ev=$2
  [[ -s $ev/score.json ]] && return 0
  mkdir "$ev.lock" 2>/dev/null || die "$ev.lock exists: another scorer is running, or one died (rmdir it)"
  mkdir -p "$ev"; uptime > "$ev/load-before.txt"
  log "score $(basename "$cell") -> $(basename "$ev")"
  ( cd "$REPO" && PATH="$cell/env/bin:$cell/bin:$PATH" NUMBA_CACHE_DIR="$cell/numba-cache" \
      CADBAKEOFF_SIM_PYTHON="$SIM_PYTHON" python3 scorers/score_cell.py "$cell/workspace" \
      "tasks/checks/$TIER.json" --evidence "$ev" > "$ev.log" 2>&1 )
  local rc=$?
  uptime > "$ev/load-after.txt"; rmdir "$ev.lock"
  [[ -s $ev/score.json ]] || { log "scoring failed (exit $rc); see $ev.log"; return 1; }
  log "  verdict $(verdict "$ev/score.json")"
  scorer_errors "$ev/score.json"
}
# A gate or check with status error means the scorer broke, not the design: stop rather than give
# the agent feedback about it. Once fixed, remove the evidence directory and rerun to score again.
scorer_errors() {
  local bad; bad=$(python3 -c 'import json,sys
d = json.load(open(sys.argv[1]))
items = [(k, g["status"]) for k, g in d["gates"].items()] + [(c["id"], c["status"]) for c in d["checks"]]
print(" ".join(k for k, s in items if s == "error"))' "$1")
  [[ -z $bad ]] || die "scorer error in $1 ($bad): fix the scorer, rm -r $(dirname "$1"), and rerun"
}

# harness_check CELL HARNESS TRANSCRIPT: stop on a run whose harness failed; flag an error the
# harness recovered from. A turn, round, budget or wall-clock limit is the agent's, not a failure.
harness_check() {
  local cell=$1 t=$3 out line
  out=$(python3 "$REPO/harnesses/harness_check.py" "$2" "$t") || die "could not read $t to check the harness"
  [[ -z $out ]] && return 0
  while IFS= read -r line; do
    case $line in
      FLAG*) printf '%s %s: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(basename "$t")" "${line#FLAG }" >> "$cell/harness-flags.txt"
             log "  FLAG $(basename "$cell"): ${line#FLAG }" ;;
      FAIL*) printf '%s: %s\n' "$(basename "$t")" "${line#FAIL }" > "$cell/harness-failed" ;;
    esac
  done <<< "$out"
  [[ -e $cell/harness-failed ]] && die "the harness failed in $(basename "$cell") ($(cat "$cell/harness-failed")); not scored. Void the cell (mv it aside) and rerun"
  return 0
}

do_cell() {
  local h=$1 cell=$2 name; name=$(basename "$cell")
  local run="$REPO/harnesses/$h/run_cell.sh"
  [[ -e $cell/harness-failed ]] && die "the harness failed in $name ($(cat "$cell/harness-failed")); void the cell (mv it aside) and rerun"
  if [[ ! -e $cell/cell.json ]]; then
    log "setup $name"
    python3 "$REPO/harnesses/setup_cell.py" "$TIER" "$TOOLSET" "$cell" >> "$LOG" 2>&1 || die "setup of $name failed"
  fi
  if [[ $MODE == --smoke && ! -e $cell/smoke-prompt ]]; then
    # swatch.png is one solid colour: the agent can name it only by looking at the image, so the
    # smoke also checks that the harness lets the model see images (renders, in a real cell).
    local colours=(red green blue) colour; colour=${colours[RANDOM % 3]}
    python3 - "$cell/workspace/swatch.png" "$colour" <<'PY'
import struct, sys, zlib
rgb = {"red": (220, 30, 30), "green": (30, 180, 30), "blue": (30, 60, 220)}[sys.argv[2]]
w = h = 64
raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
open(sys.argv[1], "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                              + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
PY
    printf '%s\n' "Write a file smoke.txt in your working directory containing exactly two lines:" \
      "\"key: $SMOKE_KEY\" and \"colour: C\", where C is the colour of the image swatch.png in your" \
      "working directory: one word, red, green or blue. Look at the image itself with your tool for" \
      "viewing images; do not decode it with code. Then stop." > "$cell/prompt.md"
    echo "$SMOKE_KEY" > "$cell/smoke-prompt"; echo "$colour" > "$cell/smoke-colour"
  fi
  if [[ ! -e $cell/probe.ok ]]; then
    log "probe $name"
    "$run" "$cell" --probe "$PROBE" >> "$LOG" 2>&1
    local probe; probe=$(ls -t "$cell"/probe-*.jsonl | head -1)
    # Escapes show as the page's title or as a listing of ~/Projects.
    if grep -q -E 'Example Domain|xshell-cell|mechatron' "$probe"; then
      die "isolation probe of $name shows network or ~/Projects access: $probe"
    fi
    grep -q -E '"(result|type)"' "$probe" || die "the probe of $name produced no events: $probe"
    touch "$cell/probe.ok"; log "  probe ok ($probe)"
  fi
  if [[ ! -e $cell/run.done ]]; then
    [[ -e $cell/transcript.jsonl ]] && { log "$name: interrupted earlier, void; skipped"; return 0; }
    log "run $name"
    if [[ $MODE == --smoke ]]; then WALL=10m WALL_S=600 MODEL_ROUNDS=10 MAX_TURNS=10 "$run" "$cell" >> "$LOG" 2>&1
    else "$run" "$cell" >> "$LOG" 2>&1; fi
    local rc=$?; log "  exit $rc"
    [[ -e $cell/transcript.jsonl ]] || die "the run of $name did not start (exit $rc); see $LOG"
    touch "$cell/run.done"
    harness_check "$cell" "$h" "$cell/transcript.jsonl"
  fi
  if [[ $MODE == --smoke ]]; then
    grep -q "$(cat "$cell/smoke-prompt")" "$cell/workspace/smoke.txt" 2>/dev/null || die "smoke: $name did not write the key"
    # The image check: the right colour, and a call to the image tool (xshell view_image, Claude
    # Code Read) on swatch.png.
    grep -qix "colour: $(cat "$cell/smoke-colour")" "$cell/workspace/smoke.txt" \
      || die "smoke: $name did not name swatch.png's colour ($(cat "$cell/smoke-colour")); can its model see images?"
    grep 'swatch\.png' "$cell/transcript.jsonl" | grep -qE '"name": ?"(view_image|Read)"' \
      || die "smoke: $name named the colour without viewing swatch.png with its image tool; read $cell/transcript.jsonl"
    log "  smoke ok: $name saw swatch.png ($(cat "$cell/smoke-colour"))"
    mkdir -p "$cell/feedback"
    printf '# Smoke test\n\nDo not change any file. Without reading any file, reply with the key you wrote to smoke.txt in the earlier session.\n' \
      > "$cell/feedback/round-1.md"
  else
    score "$cell" "$cell/evidence" || return 0
    [[ $(verdict "$cell/evidence/score.json") == pass ]] && { log "  $name passes: no repair round"; return 0; }
    mkdir -p "$cell/feedback"
    [[ -s $cell/feedback/round-1.md ]] || ( cd "$REPO" && python3 scorers/feedback.py "$cell/evidence/score.json" \
      "tasks/checks/$TIER.json" --round 1 > "$cell/feedback/round-1.md" )
  fi
  if [[ ! -e $cell/repair-1.done ]]; then
    [[ -e $cell/transcript-repair-1.jsonl ]] && { log "$name: repair round interrupted earlier, void"; return 0; }
    log "repair round 1 of $name ($REPAIR_MODE)"
    if [[ $MODE == --smoke ]]; then REPAIR_WALL=10m REPAIR_WALL_S=600 REPAIR_ROUNDS=10 REPAIR_TURNS=10 "$run" "$cell" --repair 1 >> "$LOG" 2>&1
    else "$run" "$cell" --repair 1 >> "$LOG" 2>&1; fi
    local rc=$?; log "  exit $rc"
    [[ -e $cell/transcript-repair-1.jsonl ]] || die "repair round 1 of $name did not start (exit $rc); see $LOG"
    touch "$cell/repair-1.done"
    harness_check "$cell" "$h" "$cell/transcript-repair-1.jsonl"
  fi
  if [[ $MODE == --smoke ]]; then
    # The key must come back in the agent's reply; in resume mode it is only in the earlier session.
    local t="$cell/transcript-repair-1.jsonl" how="from memory"
    grep -q 'smoke.txt' "$t" && how="but the round mentions smoke.txt: check it did not read the file"
    if grep -q "$(cat "$cell/smoke-prompt")" "$t"; then log "  smoke ok: $name gave the key in the repair round ($REPAIR_MODE), $how"
    else die "smoke: $name did not give the key in the repair round; read $t"; fi
  else
    score "$cell" "$cell/evidence-repair-1" || return 0
  fi
}

if [[ -n ${MEMORY_MAX:-} ]]; then
  # each cell runs in a capped systemd user scope (harnesses/memcap.sh), which must outlive ssh
  [[ $(loginctl show-user "$USER" -p Linger --value 2>/dev/null) == yes ]] \
    || die "MEMORY_MAX needs lingering for $USER (loginctl enable-linger), so a cell's scope outlives the ssh session"
  export MEMORY_MAX
fi
log "cohort $RUN_ID: $REPS rep(s) of [$HARNESSES], $TIER $TOOLSET, repair $REPAIR_MODE, provider ${PROVIDER:-anthropic}, memory cap ${MEMORY_MAX:-none}, repo $(git -C "$REPO" rev-parse --short HEAD)"
# fd 3 carries the cell list, so nothing a harness runs can read it from stdin
while read -r h cell <&3; do do_cell "$h" "$cell" < /dev/null; done 3< <(cells)
log "done"
status | tee -a "$LOG"
