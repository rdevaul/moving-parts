# Pilot T4-03: first xshell cell (void)

One xshell cell on T4 with yapCAD, run headless under `harnesses/xshell/run_cell.sh`. It stopped 49
minutes in, when the API key it ran with expired (it had been created with a 3 h lifetime). Nothing
was scored. The run found two harness problems, both fixed before pilot 04: the 5-minute prompt
cache expiring during long outputs and shell steps, and a prompt growing toward the 1M context
window with no compaction. See `xshell_yapcad/manifest.yaml`.
