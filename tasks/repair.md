# Repair round {ROUND}

The benchmark's scorer has rebuilt and scored your design. Its report is in
`feedback/round-{ROUND}.md` in the workspace. Read it first.

Fix the defects it reports. Then:

- Rebuild `out/` with `./build.sh`. The scorer will rebuild from a clean copy and score again,
  with the same checks. Every gate and check that passes now must still pass.
- Keep the build deterministic and keep every output that `out/` has now.
- Add a short section to `NOTES.md` headed "Repair round {ROUND}": what each reported defect was,
  what you changed, and how you checked the fix.

You have {WALL} for this round. Finish with a short summary of what you changed.
