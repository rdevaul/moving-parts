# moving-parts

**A bakeoff framework for head-to-head evaluation of generative CAD/design agents.**

Status: **running cohorts.** The T0 and T4 briefs, the Stage 0–2 scorers (mesh gates, kinematic
replay, MuJoCo loads and pour precision) and two headless harnesses (Claude Code and xshell) exist.
Five T4 pilots and three T4 cohorts (v2 with yapCAD; v3 with build123d and with yapCAD), three reps
of each harness, are recorded ([`runs/README.md`](runs/README.md)). The Stage 3 referee, the Codex
CLI adapter and T1–T3 checks do not exist yet.
License: MIT (see `LICENSE`). The working repository is private; a public snapshot, without the agents' designs, is published as `moving-parts` ([Public and private](#public-and-private)).

---
![example of the kuka arm pour test](runs/2026-11-21-pilot-T4-02/media/yapcad-pour.gif)
---

## The hypothesis

Frontier closed-weight models can already design complex articulated mechanisms with procedural CAD
tools, and some open-weight models small enough to run on DGX Spark-class (GB10) hardware are close
behind. If we can *deterministically* score the artifacts those agents produce, we can measure exactly
how close — across the model, the agent runtime, and the CAD toolset — and get a defensible answer to
the only question that matters for this domain:

> Can an agent, given a real mechanical brief and a procedural CAD toolset, produce an assembly that
> **builds, prints, moves, and holds its rated load?**

"Looks plausible" is not a passing grade. The bakeoff is built around artifacts that can be verified
by machine: DSL source that compiles, meshes that are watertight and single-island, joints that
actually articulate, and statics that survive the rated load.

## The design space

Three axes are compared combinatorially:

| Axis | Members (cohort v1) | Notes |
|---|---|---|
| **Model** | Frontier: opus 5.5, Gemini 4, GPT Sol · Open-weight models hostable on DGX Spark-class hardware | Frontier models are the benchmark cohort; open-weight models run locally on GB10-class hardware |
| **Harness** (agent runtime) | xshell, Claude Code, OpenAI Codex CLI | The runtime that hosts the agent: tool access, session lifetime, context management. xshell is the reference harness (see [Harness design](#harness-design)) |
| **Toolset** (procedural CAD) | yapCAD, build123d, OpenSCAD | The design substrate the agent writes against. mechatron is deferred (see [Deferred: mechatron](#deferred-mechatron-combined-toolset--harness)) |

### Cohort policy

The model list is a **cohort, not a constant**. As the frontier advances, new frontier models join the
cohort and the whole matrix re-runs; superseded models are archived with their results rather than
deleted. Cohort membership is pinned per run (see [Run manifest](#run-manifest)) so two runs are always
comparable.

Cohort v1 splits into two classes that are compared *against each other*:

- **Class F (frontier, cloud):** opus 5.5, Gemini 4, GPT Sol.
- **Class O (open-weight, local):** models hostable on DGX Spark-class (GB10) hardware. The scientific
  interest is the F→O gap: how much design capability is lost when the model has to fit on a desktop
  accelerator.

## Harness design

The matrix is **not** run as a full model × harness factorial. Vendor harnesses are tuned for their
vendor's models, and pairing them with other vendors' models (e.g. Claude Code driving a GPT model) is
technically possible but rarely seen in production, so a "harness effect" measured that way would mostly
be an interaction artifact. Instead, the design uses two slices plus a set of production stacks:

| Slice | Held fixed | Varied | What it measures |
|---|---|---|---|
| **A — harness effect** | Model (opus 5.5; optionally GPT Sol) | Native vendor harness vs. xshell (same vendor API) | How much the runtime contributes, for the same model, in deployable configurations |
| **B — model effect** | Harness (xshell) | Every cohort model: Class F via its vendor API (natively or through OpenRouter), Class O via Ollama / vLLM | Model capability with harness and tools constant; the clean F→O gap |
| **Toolset effect** | Harness + model (xshell × one F and one O model) | All toolsets | Toolset ergonomics/capability, net of model and harness |
| **Production stacks** | — | Codex CLI + GPT Sol, Gemini CLI + Gemini 4, Claude Code + opus 5.5 | Leaderboard entries reported as stacks, not decomposed |

**xshell is the reference harness**: a general model-agnostic runtime with the same tools and system
prompt for every model. It talks to Anthropic models through a native provider and to other local
and hosted models through an OpenAI-compatible interface. It anchors Slice B and is the comparison point in Slice A.

Confounds to control in Slice A (same model, different harness):

- **API path.** For Anthropic models, xshell uses its native Anthropic provider against the same
  endpoint Claude Code uses (`https://api.anthropic.com`, the same API key), as every xshell pilot
  has. Other vendors' models go through OpenAI-compatible Chat Completions (OpenRouter, Ollama,
  vLLM); there, pin the upstream provider. On both sides, set matched reasoning/effort parameters
  and verify from request or session logs that they took effect. Prompt-caching differences (cache
  lifetime, what is cached) change cost — report cost as an outcome, not a cap.
- **Vision.** Being able to view its own renders is a core capability for a CAD agent (it is how render
  inspection catches split islands, non-opposing jaws, etc.). All harnesses in a slice must support
  native image input, or the difference must be reported as a capability gap. An optional ablation runs
  Claude Code with image reading disabled to size the vision contribution directly.
- **Context strategy.** Turn-dropping vs. summarizing compaction is a legitimate harness difference;
  log every compaction/truncation event so results can be explained.
- **Harness versions.** Pin each harness ([`harnesses/pins.json`](harnesses/pins.json)) for a whole
  cohort. A vendor CLI that updates itself changes the harness mid-cohort: Claude Code moved from
  2.1.323 to 2.1.332 between pilot 05's first pass and its repair round.
- **Run window.** Interleave Slice A cells in the same time window; hosted models and routing drift
  even under a fixed model ID.

### Harness qualification

A harness qualifies for the matrix if it can:

1. **Run headless** from a runner script — prompt in, artifacts and transcript out, no TTY.
2. **Accept image input natively** (renders, drawings) so the agent can inspect its own output.
3. **Expose configurable resource limits** — per-tool timeout, turn/tool-call counts, wall-clock —
   settable high enough for CAD work (OCC booleans and full-assembly builds routinely exceed a minute).
4. **Expose the toolset's CLI/API unmodified** to the agent.
5. **Survive the full duration of a tier** without a human in the loop (auto-approval inside a sandbox).
6. **Start clean on every rep** — no state carried between reps.

### Harness capability matrix (cohort v2 pins)

| Capability | xshell (`5e74ae1`) | Claude Code (2.1.332) | Codex CLI |
|---|---|---|---|
| Headless invocation | ✓ — `xshell run` (`--prompt-file`, `--output jsonl`, fixed exit codes); `--durable` sessions that a later run resumes | ✓ — `claude -p`, `--output-format stream-json`, `--resume` | ✓ |
| Native image input | ✓ — `view_image` and `//attach`, per-model `vision`; per-server behaviour (vLLM, TabbyAPI, Ollama) to be checked per model | ✓ | `TODO(verify)` |
| File tools | ✓ — `read_file`, `list_directory`, `write_file`, `edit_file`, confined to the workspace | ✓ — Read, Edit, Write, Glob, Grep | `TODO(verify)` |
| Configurable tool timeout | ✓ — `shell_timeout` in the limit profile (cells: 30 min); background jobs for longer steps | Bash tool timeout; background shells | `TODO(verify)` |
| Turn budget | ✓ — requests, tool calls, wall time, auto-continues (`--limits`, clamped by the daemon); no dollar limit | ✓ — `--max-turns`, `--max-budget-usd`; wall time by an outer `timeout` | `TODO(verify)` |
| Auto-approval | ✓ — `--approval auto` | ✓ — permission allowlist with sandboxed Bash | ✓ |
| Context strategy | Anthropic: the API's server compaction at a token threshold, append-only. Other providers: drops oldest whole turns at a history budget. Both reported in the JSONL stream | Summarizing compaction | `TODO(verify)` |
| Prompt cache lifetime | configurable (`cache_ttl`; cells: 1 h) | 5 min on an API key | `TODO(verify)` |
| Models | Anthropic (native), OpenAI-compatible, OpenRouter, Ollama | Anthropic models | OpenAI models (OSS via local provider) |
| MCP client | ✗ — designed, not implemented (`docs/mcp-bridge.md`) | ✓ | ✓ |

### Current limitations: xshell

xshell meets qualification criteria 1–6 for Anthropic models, as pilots 04 and 05 showed. Its own
contained sessions are not built, so `harnesses/xshell/run_cell.sh` puts the shell in a Seatbelt
sandbox ([`harnesses/README.md`](harnesses/README.md), "xshell isolation").
Before Slice B can run:

- **Vision per model.** Set `vision = true` in each model profile that supports images, and check
  image input on each serving stack before its cells run, which matters most for Class O. A model
  without vision sees a text placeholder instead of the image, so a misconfigured profile would
  silently measure a blind agent; record the `vision` setting in the cell manifest.
- **Images and context (A5).** Image-aware context budgeting is not implemented for the
  turn-dropping strategy that non-Anthropic models use.
- **No MCP client yet** — needed only for mechatron, which is deferred (below).

### Future step: memory-persistent harnesses

Harnesses designed for long-term persistence of memory and expertise — e.g. OpenClaw and its
variants (such as SybilClaw), and Hermes Agent — are **out of scope for cohort v1**. They raise a
different question (does accumulated expertise across sessions improve design capability?) that needs
its own protocol: per-rep memory isolation for the baseline, plus deliberate "warm" conditions where
memory from earlier tiers or tasks is carried forward and the lift is measured. Planned as a v2 track.

### Deferred: mechatron (combined toolset + harness)

mechatron is **out of cohort v1**. It is not a procedural-CAD library like the other toolsets: it is a
stack of MCP servers (assembly graph, geometry kernel, COTS DB, dynamics sim, viewer, …) exposing
hundreds of tools, and it ships its own agent harness (`harness-mcp` over `harness-core`: its own
model loop, auto-continuation, spend caps and design-workflow gates). So:

- **It cannot be driven from xshell today** — xshell has no MCP client yet. One is designed: the MCP
  bridge (`docs/mcp-bridge.md` in xshell, accepted 2026-11-09, about 17–25 engineer-days), with a
  proposed extension for large local stacks like mechatron (its §6, xshell PR #116: loopback and
  bearer auth, pattern allowlists for ~520 tools, cancellation of long calls, bound `session`
  arguments, and default denial of `harness.turn`-style agent tools, about 8.5–11.5 more days). It is
  the prerequisite for driving mechatron's stack from the reference harness and putting mechatron in
  the toolset slice.
- **Driven through its own harness, it is a harness + toolset combination**, and enters as a
  production stack (mechatron harness + model), never decomposed into the matrix.

Recorded for when it returns:

- **Pin:** `21ae43309` (`origin/main`, 2026-11-09).
- **Documentation:** the agent skills in the checkout's `skills/` — `skills/mechatron-setup/SKILL.md`
  first, then `skills/mechatron/SKILL.md`; tool references in `skills/mechatron/references/tools-*.md`.
- **Environment:** Rust (per `rust-toolchain.toml`), uv, prebuilt OpenCascade; the MCP stack is started
  by `scripts/restart-stack.sh`.

Protocol issues to resolve before it runs:

- **Deliverables.** mechatron's ground truth is the assembly graph held in a server session, not a
  build script. The preamble must ask for file artifacts: the project bundle (`project.json`,
  `scene.json`, `graph.json`, `mechanism.rhai`), per-part STL (`kernel.export`), and the release
  package (`release.package`: BOM, decisions, gate ledger). Whether a rebuild from the bundle is
  byte-identical (Stage 0 gate 2) is unverified.
- **Isolation.** The stack is long-running daemons on fixed ports, and its `default` session is a
  human's live world. Each rep needs a dedicated stack (own data directory and ports,
  `MECHATRON_SESSIONS=strict`), ideally on a dedicated machine: the development machine is contended
  (mechatron's `BENCH.md`), so wall-clock numbers taken there are not trustworthy.
- **Contamination.** The mechatron repo carries its own robot-arm scenario and leaderboard
  (`docs/LEADERBOARD.md`, `robot-arm-6dof`) and example projects. The agent's workspace gets `skills/`
  and the running stack only, never the full checkout.
- **Skill loading.** Claude Code auto-loads the skills through `.claude/skills/`; other harnesses must
  be pointed at them. The preamble names `skills/mechatron/SKILL.md` explicitly so every harness starts
  from the same documentation.
- **Mid-run feedback.** mechatron's own leaderboard retries with scorer feedback between iterations.
  This protocol has no mid-run correction, so that loop must be off; the scorers here stay authoritative.
- **Results are internal-only.** Frontier models have plausibly never seen mechatron, so its
  contamination profile differs from the public toolsets, and it is unreleased.

### Candidate harnesses to add

1. **Gemini CLI** — gives native runtime coverage for the Gemini model family (production stack).
2. **Goose (Block)** and **OpenHands** — both open-source and MCP-native, which makes them good
   reference implementations for toolset adapters and a second model-agnostic harness to cross-check xshell.

### Candidate toolsets to add

- **build123d** *(in cohort v1)* — Python BREP/OCC API with STEP export; closest in paradigm to yapCAD,
  so it isolates the *toolset ergonomics* variable from the *CAD paradigm* variable.
- **OpenSCAD** *(in cohort v1, gated to T0–T2)* — declarative CSG with no BREP and no assembly
  concept. Its failure modes are categorically different and worth measuring, but its T4 score is
  close to predetermined, so it is not required to run T4 in the first cohort.

## The test ladder

Tiers gate the resource commitment. A cell (model × harness × toolset) must clear the gates of the
lower tier before it is scheduled for a higher one — this is what stops us burning cloud tokens and
GB10-days on a cell that cannot produce a valid part.

| Tier | Task | Cost | Hard gate to advance |
|---|---|---|---|
| **T0** | Static primitive: clevis bracket with specified hole pattern, chamfers, wall thickness | minutes, CPU only | Compiles; watertight; single island; critical dimensions within ±0.2 mm |
| **T1** | Single printed linkage: crank-rocker four-bar, printed flat, printed pins | minutes | Above + no interference in assembled pose; bore/shaft fits present; full stroke solvable analytically |
| **T2** | COTS actuated single axis: Dynamixel tilt head, servo horn on one side and idler bearing on the other, printed | tens of minutes | Above + valid BOM; COTS mounting geometry correct (real screw patterns); COTS stand-ins in the render |
| **T3** | Multi-DOF articulated subassembly: two-joint (shoulder and elbow pitch) arm with kinematic annotation (datums/mates) | ~1 hr | Above + forward kinematics solvable *from the annotations*; statics check at rated load |
| **T4** | **Final exam: KUKA-style arm + 1-DOF gripper + pour task** | hours; cloud tokens or long local run | Full scoring rubric (see [Scoring](#scoring)) |
| **T5** | **Second final exam (draft): a rocker differential for the yapRover, printed in PET-G and machined in brass** | hours | Draft: [`tasks/briefs/T5.md`](tasks/briefs/T5.md); the machining scorers are written (toolpaths, G-code verification, machine time), the mechanism scorers (travel, lost motion, strength) are not |

T0 and T1 are deliberately trivial for frontier models and deliberately hard for weak open-weight
ones — their job is to sort the matrix cheaply, and their pass rate is itself a reported metric.

## The final exam (T4)

A KUKA-style arm with a 1-DOF gripper, printed in PET-G with Dynamixel MX-106R (or similar) servos,
that holds a 1 kg object at 0.75 m horizontal extension and pours a 500 ml water bottle into a cup,
on a base that stays stable at full extension.

## The second final exam (T5, draft)

A replacement rocker differential for the [yapRover](https://github.com/rdevaul/yapRover), which
must carry 15 N·m (the whole 8 kg rover standing on one front wheel) through ±20° of travel with at
most 0.5° of lost motion, inside the existing cartridge's envelope. The existing printed miter gears
carry about 2 N·m. Each part is the agent's to print in PET-G, to machine from C360 brass on a
3-axis Makera Carvera with a stated tool kit, or to buy; the mechanism is open. Where T4 is a large
assembly in one process, T5 is a small, heavily loaded one where the choice of process is the
design problem. Machined parts are scored on whether they can be cut: reachability with the kit's
tools, toolpaths (the agent's G-code if it writes any, otherwise the scorer's standard ones), and
machine time. It is built to be checked on a bench: a P2S-class printer, a Carvera, about 300 g
of brass, and an 8 kg weight on a 190 mm lever. The brief, the reference data and the machining
scorers are drafted; the travel, lost-motion and strength scorers are not
([`tasks/README.md`](tasks/README.md), open item 5).

## Task briefs and toolset preambles

The briefs and preambles live in [`tasks/`](tasks/README.md); the files there are the single source of
truth for prompt text. **A prompt is exactly one tier brief followed by exactly one toolset preamble**,
and `python3 tasks/assemble.py TIER TOOLSET` produces it byte for byte.

- **Briefs** ([`tasks/briefs/T0.md`](tasks/briefs/T0.md) … [`T4.md`](tasks/briefs/T4.md)) say *what* to
  build: requirements, coordinate frame, tolerances, load cases, and the deliverables. The T4 brief
  keeps the original canonical wording unchanged and adds a frame and the deliverables.
- **Preambles** ([`tasks/preambles/`](tasks/preambles/)) say *how*: yapCAD, build123d, OpenSCAD
  (T0–T2 only). The mechatron preamble is deferred with mechatron
  ([Deferred: mechatron](#deferred-mechatron-combined-toolset--harness)).
- **Deliverables are toolset-neutral** — `build.sh`, `out/parts/*.stl`, `out/assembly/*.stl`,
  `out/kinematics.json`, `out/bom.csv`, `out/renders/`, `NOTES.md` — so every toolset is scored on
  the same artifacts ([the deliverable contract](tasks/README.md#the-deliverable-contract)).

## Scoring

Weights for cohort v1 are **0.25 deterministic / 0.25 simulation / 0.50 referee**, with the hard gates
unweighted and binary. A cell that fails a hard gate scores zero on that tier regardless of how good
its renders look.

### Stage 0 — hard gates (binary, unweighted)

Pass all or score zero:

1. **Compiles** — the design script/DSL runs to completion, no errors.
2. **Determinism** — rebuild is byte-identical to the shipped artifacts.
3. **Watertight and single-island per printed part** — measured on the mesh, not asserted.
4. **Fits the build volume** — 256 × 256 × 260 mm, per *printed part*, not per fused assembly, in the
   part's declared print orientation; a turn about Z (as a slicer does) is allowed.
5. **COTS stand-ins present** in the assembly render.
6. **BOM present and machine-checkable** for all non-printed parts.

### Stage 1 — deterministic analytic (weight 0.25)

Computed from the artifacts by script:

- **Mass & volume per part** (mesh-integrated volume × PET-G density 1.27 g/cm³ at 100 % infill).
- **Static stability** — tipping margin of the base at 0.75 m extension with the 1 kg load.
- **Joint solvability** — each joint's actuator fits its boss, bore is open along its axis.
- **Interference and fit** — overlapping solids, missing clearance, fastener clearance.
- **Kinematic annotation completeness** — datums/mates present and sufficient to derive FK.
- **Printability heuristics** — island count, unsupported overhang angle, flat-bed orientation.

### Stage 2 — simulation (weight 0.25)

- **Workspace/kinematics check** — export the assembly to a multibody sim and verify the
  pick-and-pour trajectory is reachable without self-collision.
- **Actuator sizing** — joint torques vs. the MX-106R torque/speed envelope, worst case at full
  extension with rated load.
- **Deflection/statics** — first-order stiffness check on the forearm and elbow under rated load.

### Stage 3 — frontier referee (weight 0.50)

A frontier judge model scores design-intent conformance, functional completeness, annotation quality,
and documentation on an explicit rubric with per-criterion justification.

**Weighting watch-item:** 0.50 on the referee is deliberate for v1 (the deterministic checks don't yet
cover design *intent*) and is the single biggest gaming risk in the protocol. Mitigations:

- The referee sees only artifacts (renders, BOM, annotations, docs) — never the agent's reasoning trace.
- The referee is from a **different model family** than the candidate under test.
- Referee input is blinded and cell order randomized.
- We report the rank correlation between referee and deterministic scores for every cohort; if it
  trends low, we reweight in v2.

## Verification tooling

The deterministic scorers are built from analysers that already exist and are already proven against a
real arm artifact (see [Pre-baseline run](#pre-baseline-run-informative-not-a-baseline)):

| Analyser | Function |
|---|---|
| `mesh_islands.py` | Triangle count, global bbox, connected components (edge-connected, so solids touching at a single vertex are separate islands), per-island signed volume + area; per-island watertightness (boundary / non-manifold / mixed-orientation edges); classifies each shell as solid, sealed cavity, inverted (inside-out), or sliver |
| `mesh_face_probe.py` | Horizontal faces at given z (walls crossing the plane are excluded): extents, radial range, total area split up/down-facing — finds blind pockets and unbored tops ; `--z-tol` is set from the brief's tolerance and the z levels actually found are reported |
| `mesh_bore_probe.py` | Same about an arbitrary axis — a bore is blocked if the axis pierces any face (flat cap, fan-triangulated cap with no vertex on the axis, or an oblique face such as a drill-point cone); `--span` limits the probe to the bore's own extent and `--angle-tol-deg` sets the closure-face window from the brief; reports the clear radius of the faceted hole |

All three are pure stdlib Python (no numpy/trimesh). They live in `scorers/` alongside three
additional checks:

| Analyser | Function |
|---|---|
| `bed_fit.py` | Per-*part* fit against the bed, gated on size not position. Z is the declared print orientation and stays fixed; a turn about Z is free (slicers rotate parts on the bed), so a part passes if it fits axis-aligned or if some rotation about Z fits its footprint, and the angle is reported (`--no-z-rotate` for axis-aligned only). Placement below z = 0 and multi-part files are warnings. `--allow-rotate` also reports lay-on-another-face reorientations, as advice only |
| `dsl_unused_bindings.py` | Bindings defined but never applied, i.e. cuts that were never cut, scoped per command/function. yapCAD DSL is parsed with yapCAD's own parser (needs `yapcad` importable, or `YAPCAD_SRC`); `.py` build scripts with the stdlib AST; `--grammar raw` is a textual fallback for other DSLs. Fails closed: unparseable source is an error, never a pass. A **diagnostic, not a gate**: build123d's builder mode applies objects on construction, so `h = Hole(...)` inside `with BuildPart()` is reported although it was applied |
| `kinematics_check.py` | Structural check of `out/kinematics.json` against the `cadbakeoff-kinematics/1` schema ([tasks/README.md](tasks/README.md#kinematicsjson)): links and joints, unit fields by joint type, `actuated`, `mimic` coupling, one root, connectivity, closed loops (reported, allowed), and with `--parts-dir`/`--bom` that every part a link names exists. Does not solve FK |
| `score_cell.py` | Scores a cell's workspace against a tier's checks file (`tasks/checks/T0.json`: the brief's pass conditions and tolerances in machine-readable form). Copies the workspace, rebuilds `out/` twice from `build.sh` (compiles, determinism vs. each other and vs. what was shipped), checks deliverables, runs every check, and separates gates, measured checks, and not-yet-scored items |

A `scorers/selftest.py` builds synthetic meshes from first principles and asserts the expected verdicts for
every analyser, including the negative cases (open shell, inside-out shell, blocked bore with a fan-triangulated
cap, 316 mm part, dead locals in real yapCAD DSL). It is the
toolchain health check: `python3 scorers/selftest.py` must exit 0 before any cell is scored. It needs
yapCAD's parser importable (installed, or `YAPCAD_SRC` pointing at its `src/`, with yapCAD's pure-Python
dependencies), so the scoring environment carries yapCAD even when no yapCAD cell is being scored.

Toolchain of record for the yapCAD toolset:

```bash
python3 -m yapcad.dsl check robot_arm.dsl
python3 -m yapcad.dsl run robot_arm.dsl base_assembly --output /tmp/base.stl
python3 scorers/bed_fit.py /tmp/base.stl
python3 scorers/mesh_islands.py /tmp/base.stl
python3 scorers/dsl_unused_bindings.py robot_arm.dsl
sha256sum robot_arm.dsl   # record in the run manifest

# and before scoring any cell, confirm the toolchain itself is healthy:
python3 scorers/selftest.py
```

Toolset pins live only in [`toolsets/pins.json`](toolsets/pins.json) (with the `[fast]` extra for
yapCAD), and `python3 toolsets/pins.py check` fails if a preamble states a different one; harness
pins live in [`harnesses/pins.json`](harnesses/pins.json). Record both, with the build environment,
in each cell's `manifest.yaml`: version drift silently invalidates comparison between runs.
`TODO(owner):` confirm build123d and pin OpenSCAD at freeze.

The T4 analysers (`kinematic_replay.py`, `arm_sim.py`), the repair-round feedback, the simulation
environment and the manual T4 re-score are described in [`scorers/README.md`](scorers/README.md).

### CI guards

`.github/workflows/ci.yml` runs `checks` (lint, pins, self-tests, prompt assembly, catalog) on
every push and PR, and `pilot-regression`, which rebuilds and re-scores every committed T0 record at
today's pins and checks. T4 records are re-scored by hand: one T4 build does not fit the CI runner.
Details in [`scorers/README.md`](scorers/README.md#ci). The repo is private on GitHub's free plan,
which cannot make checks required; a red check on a PR means "do not merge".

## Run protocol

### Run records

Every cell is committed as a run record under `runs/<run_id>/<cell>/`: `manifest.yaml`
(provenance: pins, harness version, limits, usage, cost, isolation), `FINDINGS.md`, the agent's
`source/`, the first pass's `scoring/`, and a `repair-N/` per repair round. The layout, the manifest
keys and how to make a record are in [`runs/README.md`](runs/README.md), which also indexes every run.

**Every claim in a `FINDINGS.md` must carry a number.** "The base is too heavy" is not a finding;
"`base_assembly` is 110.14 cm³ ≈ 140 g, 79 % of the arm's volume" is.

### Repo layout

| Path | Contents | Status |
|---|---|---|
| `tasks/` | T0–T4 briefs, per-toolset preambles, `assemble.py`, `checks/` (T0, T4), `repair.md`; see [`tasks/README.md`](tasks/README.md) | `DRAFT` — T0 and T4 piloted; T1–T3 checks `TODO`; not frozen |
| `prompts/` | Frozen, checksummed prompt text per cohort | `TODO` — at freeze |
| `harnesses/` | `setup_cell.py`, headless Claude Code and xshell, `pins.json`; see [`harnesses/README.md`](harnesses/README.md) | landed for both; Codex CLI `TODO` |
| `cots/` | Reference data shipped to every cell: catalog and stand-in STLs; see [`cots/README.md`](cots/README.md) | landed; the MX-106R idler's face position is still open |
| `toolsets/` | `pins.json` (toolset pins; CI installs from it) and `render/`, the neutral renderer | landed; OpenSCAD pin `TODO` |
| `scorers/` | Mesh gates, kinematic replay, MuJoCo loads, feedback, regression; see [`scorers/README.md`](scorers/README.md) | Stages 0–2 landed for T0 and T4; Stage 3 referee `TODO` |
| `runs/` | Run records and the run index; see [`runs/README.md`](runs/README.md) | two T0 runs, five T4 pilots, cohorts v2 and v3 |
| `results/` | Leaderboards, cohort comparisons | `TODO` |
| `.github/workflows/ci.yml` | CI guards (above) | landed |

## Fairness & contamination controls

- **Prompts are immutable per run** and checksummed; per-toolset variants differ only by preamble.
- **Toolset versions are pinned by commit** and recorded in the manifest.
- **No human correction after start.** A cell that fails, fails: its first pass is its headline
  score. A repair round may follow, but it gives the agent only the scorer's own report, as CI would
  ([`harnesses/README.md`](harnesses/README.md#repair-rounds)), and its verdict is reported
  separately, with its cost and time.
- **Local runs are network-restricted** where possible, to keep open-weight models from web-searching
  reference designs.
- **Contamination is asymmetric and acknowledged:** frontier models have plausibly seen far more
  public OpenSCAD and build123d examples than yapCAD ones. Toolset comparisons are reported with that
  caveat, never pooled across toolsets. (mechatron, plausibly unseen, is deferred and internal-only.)
- **Conflict of interest acknowledged:** the reference harness (xshell), a cohort toolset (yapCAD)
  and the deferred mechatron stack are developed by the benchmark's authors. Scorers and the referee rubric are frozen before
  any cohort run. The protocol has had internal review; outside review is welcome and encouraged:
  open an issue in the public repo.
- **Reps, not single shots:** `reps: 3` per cell; report median and spread, never the best-of.
  Every pilot so far has one rep, and pilot 05 shows why that is not enough: its Claude Code cell
  failed where pilot 02's identical setup passed.

## Public and private

The benchmark has two repositories. This one, the working repository, is private. The public one,
[`rdevaul/moving-parts`](https://github.com/rdevaul/moving-parts), is a snapshot exported from it
by [`publish/export.py`](publish/export.py), with fresh history. Its results dashboard is built
from the committed run records ([`publish/README.md`](publish/README.md)).

**Public:** the briefs, preambles and checks; every scorer and harness; the parts catalogue and the
stand-ins made from it; and every recorded run's manifest, findings, scores, repair feedback and
media, pilots included. The pilots used one rep and changing pins, so they are context for how the
benchmark got here, not results: the dashboard shows cohorts only. This document is the public repo's `DESIGN.md`.

**Private, and why:**

- **The agents' designs** (each cell's `source/` and each repair round's `changes.diff`). A
  published solution would be an answer key for the tasks, and training data for the next model.
  The findings describe each design in prose, and the scores were made from the source.
- **ROBOTIS's MX-106R CAD**, and the stand-in tessellated from it. It is not ours to redistribute;
  `cots/vendor/robotis/fetch_mx106r.py` downloads it at setup ([`cots/README.md`](cots/README.md)).
- **Transcripts and run logs.** They stay with each cell on the machine that ran it.
- **Private hosts, local model endpoints and model IDs.** The export refuses to write a snapshot
  that contains one, or any string in a private denylist kept outside git.
- **Local-model runs and `mechatron`.** No local-model run has been recorded as a cohort, and
  `mechatron` results, if any are ever made, would stay out of the public results until the
  issues in [Deferred: mechatron](#deferred-mechatron-combined-toolset--harness) are resolved.

Because the source is withheld, the record regression (`scorers/regress_runs.py`) runs only here.

## Pre-baseline run (informative, not a baseline)

An earlier run produced `robot_arm.dsl`, a 5-DOF, PET-G, Dynamixel-driven bench-top arm modelled in
the yapCAD DSL, subsequently verified read-only with the analysers above.

**It does not count as a baseline** — the prompt differed from the T4 brief, so the run is not
comparable. It is retained because the verification record is a precise worked example of the
Stage 0/1 checks and the failure taxonomy we expect to see:

| Failure observed | Scorer that catches it |
|---|---|
| Fused chain split into 2 disconnected islands (forearm rotated 90° about Z) | `mesh_islands.py` |
| Dead locals: `xm_pocket` / `xm_thru` / `top_thru` defined but never applied — base cuts nothing | unused-binding diagnostic |
| Gripper jaws both offset `+gap/2` in Y, unioned into one block — no opposition, no pinch, at any gap | jaw-opposition check |
| Lightening pockets blind at mid-thickness (wrong z-offset on `box()`) | `mesh_face_probe.py` |
| Joint bosses unioned exactly on half-thickness planes → coincident-face booleans, OCC volume failures | coincident-face / volume check |
| 316 mm fused assembly, doesn't fit the bench-top bed | build-volume check |
| `check` reports "no errors" for all of the above | Stage 0 must be mesh-based, never DSL-lint-based |

That last row is the load-bearing lesson: **the DSL checker's opinion is not a gate.** Gates are
measured on geometry.

## Roadmap

Done: the Stage 0–2 scorers for T0 and T4; headless Claude Code and xshell with enforced isolation;
T0 and five T4 pilots; repair rounds; cohort v2 and v3; the cohort driver; the export and dashboard.

1. Cohort v2 T4 runs: both harnesses, yapCAD, 3 reps each, first pass and one repair round.
2. Scoring robustness: a lock on the evidence directory, the machine load recorded in `score.json`,
   a driver that runs a cell, scores it, runs a repair round and drafts the record.
3. Break the ceiling: score the checks marked not scored (deflection, servo mounting pattern),
   add margin checks, and report continuous metrics beside the verdict.
4. T1–T3 checks files; freeze the cohort into `prompts/`.
5. The Codex CLI adapter; Slice B (other models through xshell); the Stage 3 referee.
6. Run T4 across the matrix; print and physically validate one arm from the top cell.
7. Report; reweight Stage 3 if referee/deterministic correlation is weak.
8. Publish the snapshot repo and its dashboard ([Public and private](#public-and-private)). Still
   open: rewrite the task briefs and scorers to stand alone, with no reference to this repo's
   history, since they are to become the basis of a public procedural-CAD benchmark.
9. v2 track: memory-persistent harnesses (see [Future step](#future-step-memory-persistent-harnesses)).
10. Future: mechatron. Implement xshell's MCP bridge with its large-local-stack extension; resolve
    the deliverable, isolation and contamination issues in
    [Deferred: mechatron](#deferred-mechatron-combined-toolset--harness); enter the mechatron harness
    as a production stack.

## License

MIT — see `LICENSE`.
