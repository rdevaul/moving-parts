# Sourced by harnesses/*/run_cell.sh: an optional memory cap for the whole cell (Linux only).
#
#   MEMORY_MAX (unset: no cap), e.g. 12G: run_cell.sh runs again inside a systemd user scope with
#   MemoryMax=MEMORY_MAX and MemorySwapMax=0. Everything the cell starts (the harness, xshell's
#   daemon and shells, the agent's builds) is in the scope. A cell that goes over has its largest
#   process killed by the kernel (a build, typically, exit 137) and the cell goes on
#   (OOMPolicy=continue; systemd's default, stop, would end the whole cell); the host and the
#   cohort driver are not touched. Without a cap, a cell that exhausts the host's memory can take the cohort
#   driver with it (2026-12-16: the host OOM killer ended the tmux session running a cohort).
#
# run.json records memory_max and memory_peak_bytes (the scope's memory.peak: every process, page
# cache included). The cap is a constraint on the agent: say in the record whether the prompt
# stated it.
#
# The scope needs the user's systemd manager to outlive an ssh session: loginctl enable-linger.

memcap_reexec() {   # memcap_reexec "$0" "$@": re-run this script in a capped scope, once
  [[ -z ${MEMORY_MAX:-} || -n ${CADBAKEOFF_IN_MEMCAP:-} ]] && return 0
  [[ $(uname -s) == Linux ]] || { echo "MEMORY_MAX needs Linux (a systemd scope)" >&2; exit 2; }
  [[ $MEMORY_MAX =~ ^[0-9]+[KMGT]?$ ]] || { echo "MEMORY_MAX is a size, such as 12G" >&2; exit 2; }
  command -v systemd-run > /dev/null || { echo "MEMORY_MAX needs systemd-run" >&2; exit 2; }
  exec systemd-run --user --scope --quiet --collect -p MemoryMax="$MEMORY_MAX" -p MemorySwapMax=0 -p OOMPolicy=continue \
    -- env CADBAKEOFF_IN_MEMCAP=1 "$@"
}

memcap_peak() {   # the scope's peak memory in bytes, or None outside a scope
  local cg; cg=$(cut -d: -f3 /proc/self/cgroup 2>/dev/null || true)
  if [[ -n ${CADBAKEOFF_IN_MEMCAP:-} && -r /sys/fs/cgroup$cg/memory.peak ]]; then
    cat "/sys/fs/cgroup$cg/memory.peak"
  else
    echo None
  fi
}
