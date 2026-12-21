# publish/

How the public repository and its results dashboard are made. This working repository stays
private. It holds the agents' design source, which is the benchmark's answer key, and the private
copy of ROBOTIS's CAD. The public repository is a snapshot exported from it, with fresh history.

| File | What |
|---|---|
| `export.py` | Writes the public snapshot. See its docstring for what is left out and what is checked |
| `public/` | Files that exist only in the public repo: its README (the front page), and CI and Pages workflows that need no source |
| `dashboard/build.py`, `dashboard/index.html` | The results dashboard, built from `runs/cohorts.json` and each cohort's records |
| `selftest.py` | Tests the export's leak checks, its link rewriting, and a dashboard build (run in CI) |

## Making a release

```bash
# once: the private denylist (hostnames, local model IDs), never committed
$EDITOR ~/.config/cadbakeoff/export-denylist.txt

# the snapshot: stops, and writes nothing, if any check finds a leak
git clone git@github.com:rdevaul/<public-repo>.git ../public
python3 publish/export.py ../public --ref main --force --pages-url https://rdevaul.github.io/<public-repo>/
cd ../public && git add -A && git commit -m "Release <date>: <what changed>" && git push
```

The public repo's `pages.yml` rebuilds the dashboard on every push. Look at the dashboard locally
first: `python3 publish/dashboard/build.py && python3 -m http.server -d build/site`.

## Adding a cohort to the dashboard

Record the cohort as `runs/README.md` describes, add it to `runs/cohorts.json`, and put each cell's
pour clip in the cohort's `media/` as `<cell>-pour.png` (poster) and `<cell>-pour.gif`. The
dashboard shows every cohort the index lists, latest first, and never reads `source/`.
