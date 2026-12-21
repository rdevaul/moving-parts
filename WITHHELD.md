# What this repository leaves out

This is moving-parts, the public snapshot of the benchmark's private working repository, exported by `publish/export.py`. It has the tasks, the scorers, the harnesses, and every cohort's scores, findings, manifests, repair feedback and media. It does not have:

- **The agents' designs.** Each cell's `source/` (27 cells at this export) and each repair round's `changes.diff` are held out, so the tasks stay usable as a benchmark: a published solution would be an answer key, and training data for the next model. The scores were made from them, and the findings describe each design in prose.
- **ROBOTIS's MX-106R CAD.** It is not ours to redistribute. `cots/vendor/robotis/fetch_mx106r.py` downloads it from ROBOTIS and builds the stand-in (`--from-branch` reads a private copy and does not work here).
- **Transcripts and run logs.** They stay with each cell on the machine that ran it.

Links to held-out files keep their text and are marked *(withheld)*. Because the source is held out, the record regression (`scorers/regress_runs.py`) runs only in the working repository.
