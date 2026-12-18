# Plan: modularize the shared `scripts/` package

Status: implementation in progress. Nine bounded migration slices are complete; remaining command, path-sensitive,
orchestrator, and SFZ-owned modules require separate assessment under the boundaries below.
Updated: 2026-12-18, after SFZ parity A5 merged (`5c8f2b23`, PR #171).
Scope: shared top-level `scripts/`; this plan does not move or rename project-local scripts.

## Goal

Reduce the top-level `scripts/` directory's responsibility sprawl by grouping implementation modules into
cohesive, domain-owned packages. Keep workflow orchestration and user-facing command entrypoints at the
`scripts/` root (for example, `scripts/pipeline.py`), with those entrypoints delegating to the domain packages.
Make the migration smaller to understand and safer to review, while removing only demonstrably redundant or
unused complexity.

This is a structural cleanup, not a feature or sound redesign. Existing CLI commands, import behavior used by
callers, generated files, render results, error behavior, and quality gates must remain stable unless a separate
change explicitly approves a behavior change.

## Current shape (verified)

- The shared `scripts/` tree still has 198 Python files at its root, including compatibility adapters for moved
  implementations; 87 implementations are now package-owned, alongside Rust, data, and package files.
- It already has domain packages such as `mix_engine/`, `humanize_engine/`, `instrument_engine/`, `biome/`,
  `spatial_engine/`, `sfx_engine/`, and `rust_engine/`. Prefer extending these boundaries over wrapping them in
  another abstraction layer.
- Modules are imported as flat names (`import compose`, `import mixer`, `import quality_gate`) by tests and
  other code. Several modules also manipulate `sys.path`, and GitHub Actions use explicit `scripts/...` paths.
- SFZ A5 is merged. A6 (curves/controllers/pitch), A7 (player movement), and A8 (project patch fixes) remain
  planned work and name several `scripts/` paths as interfaces.
- `projects/*/scripts/` contains project-specific composition and analysis scripts. Those scripts are not part of
  this shared-library reorganization.

## Proposed shape

Keep stable commands and workflow control at the root:

```text
scripts/
  pipeline.py                 # stable CLI and end-to-end workflow orchestration
  setup_skill.py              # stable environment setup command
  setup_project.py            # stable project scaffolding command
  ...                         # other established user-facing command entrypoints
  composition/                # composition and score construction internals
  rendering/                  # render coordination and instrument/source internals
  mixing/                     # mix orchestration and mix-domain internals
  quality/                    # checks, reports, and gate implementation
  workflow/                   # project lifecycle and reusable workflow services
  ...                         # additional packages only where the dependency map supports them
```

The new domain packages are implementation homes, not additional workflow layers. The root keeps orchestration and
stable commands; new package names and exact membership are finalized from the dependency map, not imposed before
the graph is understood. Existing engine packages stay where they are unless the graph shows a compelling reason
to move one. Avoid adding empty packages, generalized registries, facade layers, or a new framework just to make
the tree look uniform.

### Candidate ownership map (to validate in phase 1)

| Responsibility | Existing modules that look related | Boundary rule |
|---|---|---|
| Score construction | `compose.py`, `arrange.py`, `theory.py`, `theory_tables.py`, `patterns.py`, `phrase.py`, `form.py`, `counterpoint.py`, `motivic.py`, `variation.py`, `harmony_fit.py`, `score_ops.py`, `notes_plan.py`, `texture.py` | Keep public command names stable; move reusable score-building logic together only if imports support it. |
| Rendering | `render_natural.py`, `sfz_render.py`, `sfz_rs.py`, `sfz_py.py`, `soundbank.py`, `instrument_synth.py`, `clone_instrument.py`, `environment.py`, `spatial.py`, `vocals.py` | Respect existing `*_engine/` packages. Hold SFZ modules and Rust paths stable through A6-A8. |
| Mixing and effects | `mixer.py`, `live_fx.py`, `dsp.py`, `mix_context.py`, `mix_diagnostics.py`, `mix_schema.py`, `mix_engine/`, `fx_engine/` | Extend existing engine ownership; keep `mixer.py` as the established entrypoint/facade while callers migrate. |
| Quality and reporting | `quality_gate.py`, `preflight_lint.py`, `pattern_audit.py`, `naturalness_check.py`, `gate_*.py`, `*_gate.py`, `*_rows.py`, `*_report.py` | Separate reusable checks from command wrappers; do not merge distinct gate policies into a generic rule engine. |
| Project/workflow lifecycle | `pipeline.py`, `project_manifest.py`, `project_gate.py`, `plan_gate.py`, `setup_project.py`, `resources.py`, `presets.py` | `pipeline.py` remains the top-level orchestrator; lifecycle services may move behind stable root commands. |
| Analysis and research | `auditory.py`, `affect.py`, `expectation.py`, `emotion_trace.py`, `research_kb.py`, `lessons.py`, `reference_match.py` | Keep only modules with a cohesive caller/data boundary together; don't create an `analysis/` dumping ground. |
| Shared helpers | `cli_util.py`, `deep_merge.py`, `meter.py`, `numba_cache.py`, `helpers/` | Promote a helper only with multiple real consumers and a clear owner; do not add `utils.py`/`common.py` as an escape hatch. |

These are candidates, not an instruction to move every listed module. Dual-purpose root files should be split only
when tests identify the stable command/facade and the actual reusable implementation boundary.

## Implementation progress

- **Slice 1 — musical-structure report:** implementation moved to `scripts/quality/features_report.py`; the
  existing `scripts/features_report.py` import and CLI remain as a compatibility entrypoint. `quality_gate.py`
  continues to consume the old import path. The docs and an import-boundary regression test are updated.
- **Slice 2 — analysis libraries:** `affect.py`, `auditory.py`, `expectation.py`, and `realism_cinema.py` now live
  under `scripts/music_analysis/` (renamed to avoid colliding with `video-mixer/analysis/`); their root imports
  are compatibility aliases. Existing affected tests pass, and a
  shared compatibility test checks that each root import resolves to the same module object as its package path.
  The report CLI is a named re-export adapter, tested separately for function identity.
- **Slice 3 — domain libraries and timeline services:** 44 modules now live in `composition/`, `media/`, `mixing/`,
  `quality/`, `rendering/`, `sounddesign/`, `timeline/`, and `workflow/`. Their original root imports remain
  identity-preserving aliases. The `daw_session`, `daw_export`, and `daw_import` implementations now live in
  `timeline/`; root adapters preserve all three import identities and CLI paths. The DAW export's preset/schema
  lookup and mix-engine import path are rooted correctly after the move. `media.film_sections` now resolves its
  preset path from the `scripts/` root; its preflight caller and tests use the package import. Remaining command
  modules, files whose runtime paths depend on `__file__`, the shared SFZ implementation, and central root
  orchestrators remain at the root pending dedicated migrations.
- **Slice 4 — shared implementation helpers and checks:** `cli_util` and `resources` now live under `workflow/`;
  `deep_merge` and `jit_compat` under `mixing/`; `preset_schema`, `preset_probe`, and `voice_gate` under
  `quality/`; `hybrid` under `rendering/`; and `strike_response` under `sounddesign/`. Thin root compatibility
  aliases preserve flat imports. Package-relative data lookup was corrected for `strike_response`; active docs
  now point to package locations while preserving legacy import guidance. `preflight_levels` and `grid_engine`
  are also package-owned under `quality/` and `mixing/`. This raises the verified implementation inventory to 55
  package-owned modules, with compatibility coverage for every moved root alias.
- **Slice 5 — composition and focused utilities:** `theory`, `roles`, `world`, and `arrange` now live in
  `composition/`; `clone_instrument` in `rendering/`; `mix_diagnostics` in `mixing/`; and `ambience_reference` and
  `low_end_check` in `quality/`. Their former root paths remain identity-preserving import aliases and use
  `runpy` for direct CLI execution. None of these moved modules relies on a `__file__`-relative runtime data path.
  The package-owned implementation inventory after this slice was 63 modules.
- **Slice 6 — composition internals:** Moved candidate generation, composer briefs, counterpoint, form, harmony
  fitting, idioms, motivic development, critique, phrase generation, raga tools, section feel, sketching, theory
  tables, and variation into `composition/`. Root adapters preserve imports and executable commands. Runtime
  script/data roots are anchored to the `scripts/` and repository roots, including the shipped idiom/raga and
  theory/counterpoint/motivic data paths. The implementation inventory is now 77 modules.
- **Slice 7 — quality gate libraries:** Moved environment rows, gate constants, scene-gate rules and timeline,
  and stem-gate execution into `quality/`. Preset/score roots are anchored at the repository root, and the stem
  cache fingerprint now includes the package-owned implementation paths so code changes invalidate stale cache
  entries. Root import aliases remain identity-preserving. The implementation inventory is now 82 modules.
- **Slice 8 — gate profile authority:** Moved `gate_profiles` and `gate_tiers` into `quality/`. Their former root
  paths remain import-identity and CLI-compatible adapters; profile/tier dependencies now resolve within the
  package, and preset/data paths remain rooted at the repository.
- **Slice 9 — quality feedback and reports:** Moved `gate_feedback`, `gate_guard`, and `humanize_report` into
  `quality/`, retaining root import and command paths. Gate-report internals now use the package-owned feedback
  module. The package-owned implementation inventory is now 87 modules.
- **Checks:** installed the repository's `requirements.txt` in the local `.venv/`. The focused report/palette
  tests pass (26 tests); analysis regressions pass (95 tests); module compatibility and film-section regressions
  pass (11 tests); the combined DAW export/import, module compatibility, and film-section regressions pass (35
  tests). The DAW session/export `--help` commands work; the importer retains its existing usage behavior (no args
  prints its usage and exits 2).
  A combined focused run of compatibility, analysis, report, film, and preflight tests ran 128 tests with 1
  environment error: a preflight test requires a SoundFont that is not installed. Gate profile/tier/feedback/guard
  plus compatibility tests pass (90 tests); gate CLI and import-identity smoke checks pass. A broader 150-test run
  had one failure in `test_gate_no_loosening`: the existing `tests/fixtures/gate/thresholds.json` snapshot omits
  seven rows already present in gate data, and the failure is unrelated to these path-only moves. Syntax compilation, legacy
  import/CLI smoke checks, and whitespace checks pass. An earlier full discovery run completed with 4,159
  tests, 51 failures, 34 errors, and 188 skips. Two import errors were caused by naming the new package `analysis`,
  which collided with `video-mixer/analysis`; renaming it to `music_analysis` fixed that collision. A new full-suite
  attempt after the fix did not complete: it terminated with a native segmentation fault in librosa/Numba while
  running `test_adm_bw64` (outside the migrated modules), and also encountered an existing acoustic-realism test
  failure. `tests/check_references.py` still reports 22 failures and 7 warnings, none in the changed reference
  lines; these are existing URL, length, banned-word, and stale-path findings. The consolidated final migration run
  passed 100 compatibility, DAW, film, preflight-level, grid, preset, voice, and strike-response tests.

## Migration rules

1. Inventory each root module's responsibility, callers, CLI use, data-file paths, and import dependencies before
   moving it. Classify it as an entrypoint, domain implementation, shared primitive, or obsolete candidate.
2. Move code in small, dependency-cohesive slices. Do not combine a large-scale rename with behavior changes.
3. Keep root-level entrypoints thin and stable. Where callers rely on an old flat import, use a small temporary
   compatibility shim only when needed; give each shim an owner and removal condition. Do not preserve permanent
   duplicate implementations.
4. Avoid circular imports and hidden path setup. Domain packages should depend on lower-level shared utilities,
   not import orchestration entrypoints. Make runtime data/config paths independent of the current working
   directory.
5. Before removing compatibility paths, migrate and search all callers, then test direct CLI invocation, imports
   from the repository root, and imports from the same contexts used by the mixer API and tests.
6. Preserve project-local scripts and their documented contract, including the guidance in
   `references/workflow/custom-scripts.md`.

## De-overengineering and "AI slop" cleanup

Apply this cleanup only when it is tightly coupled to a module being moved and supported by evidence:

- Remove dead code, unused wrappers, duplicate helpers, stale comments/docstrings, and speculative extension
  points only after a repository-wide usage search and relevant test review.
- Prefer one clear implementation and direct calls over pass-through layers, generic frameworks, configuration
  for hypothetical consumers, and abstractions with only one trivial use.
- Replace misleading or inflated comments with concise descriptions of real constraints; do not delete useful
  rationale, safety checks, domain-specific logic, or tests just because they are verbose.
- Do not use subjective "AI-written" appearance as evidence for deletion. Each cleanup must identify the
  unnecessary behavior/abstraction and demonstrate that removing it preserves supported behavior.
- Do not fold unrelated refactors, formatting sweeps, algorithm tuning, gate relaxation, or sound changes into
  the reorganization.

## Cascading updates to include with each migration slice

- **Python callers:** imports and path assumptions in `scripts/`, `tests/`, `mixer-ui/api/`, and any package
  entrypoints. Search dynamic imports, subprocess command strings, monkeypatch targets, and test fixtures as well
  as ordinary imports.
- **Commands and agent instructions:** `AGENTS.md`, `SKILL.md`, `README.md`, `docs/installation.md`, relevant
  `docs/` pages, and `references/workflow/custom-scripts.md`. Keep public command examples working at the root
  command paths.
- **Automation:** GitHub Actions workflow commands and `paths` filters, especially `.github/workflows/gate.yml`
  and `.github/workflows/references.yml`.
- **Data and runtime paths:** references to presets, libraries, generated build outputs, caches, and the Rust
  engine. Keep `scripts/rust_engine/` and its build/setup contract stable during this work.
- **Project-local scripts:** identify them during searches to avoid accidentally rewriting project instructions
  or changing their required layout.

Update documentation and path filters in the same slice as the moved code; do not leave instructions that point
to stale module locations.

## Phases and review boundaries

### 0. Baseline and coordination

- Record the existing test/build commands, public script entrypoints, flat imports, and the current working-tree
  baseline.
- Treat merged A5 as the structural baseline; preserve its behavior and add no changes to its implementation
  under this plan.
- Hold the public SFZ paths used by A6-A8 stable until A8 lands: `scripts/sfz_libs.py`, `scripts/sfz_py.py`,
  `scripts/sfz_render.py`, `scripts/sfz_patchfix.py` (introduced by A8), `scripts/sfz_fixes_gate.py` (introduced
  by A8), `scripts/preflight_lint.py`, `scripts/rust_engine/`, and the corresponding tests and fixtures.
- Unrelated domains may proceed while A6-A8 are in flight, provided their changes do not touch these files or
  alter SFZ setup/runtime behavior. If a necessary shared utility must move, keep a root-level compatibility
  path and coordinate that interface in the relevant SFZ plan.
- Record representative baseline test results and outputs before moving code; do not use the running A6-A8 work
  as an opportunistic cleanup surface.

### 1. Ownership and dependency map

- Produce an auditable inventory of root modules and existing packages, with callers and import edges.
- Identify strongly connected components, cross-domain imports, duplicate utilities, root-path assumptions, and
  modules that are genuine commands rather than libraries.
- For each file, record: owner/domain, command status, importers (including dynamic imports and monkeypatches),
  data/config paths, existing tests, doc/CI references, and move risk. Record unresolved/ambiguous ownership
  rather than forcing it into a package.
- Produce a small package map and dependency-ordered migration order. Reject a move if it increases coupling or
  adds indirection without reducing responsibility sprawl. Identify public flat imports that need compatibility
  wrappers, and set a removal condition for each.

### 2. Establish boundaries and move one low-risk slice

- Add only the package structure needed for the first cohesive slice.
- Choose the slice from the dependency map (prefer an isolated helper/report cluster, not a central orchestrator,
  engine, or gate).
- Move one low-coupling group, update imports and direct references, and retain thin compatibility shims where
  callers cannot reasonably migrate in the same change.
- Include focused tests for the moved public behavior and import/CLI compatibility.

### 3. Migrate by domain

- Repeat in separately reviewable PRs, one dependency-cohesive domain at a time, following the phase-1 graph.
- Suggested order, subject to evidence: isolated helpers/reports; score-building internals; analysis modules;
  quality-check implementations; project/workflow services; rendering and mixing internals last because they
  have the broadest callers and path contracts.
- Keep `pipeline.py` at `scripts/pipeline.py`; keep any other stable user-facing command at its existing root path
  unless a separate compatibility decision approves a change. Move reusable implementation behind these commands.
- Do not move the SFZ-owned files listed in phase 0 before A8 is merged. After A8, assess those files as their own
  migration slice, retaining the command and import paths promised by the A6-A8 plans.
- Update callers, docs, CI path filters, fixtures, and tests alongside each move.
- Keep PRs small enough to review by ownership domain; do not migrate all 198 root modules in one change. Stop
  and revise boundaries if a slice creates cycles, widespread path hacks, or more shims than moved modules.
- Remaining work: classify path-sensitive helpers and CLI modules for a second pass; split command entrypoints
  from reusable bodies only where existing tests provide a stable boundary. Migrate flat callers and remove
  obsolete aliases after regression coverage exists; do not move a module solely to reduce the root file count.
- Compatibility alias removal is deferred until all in-repository callers/docs use package imports, at least one
  release cycle has elapsed, and a separate change explicitly ends the compatibility window. The root aliases
  contain no duplicate implementation.

### 4. Remove verified leftovers

- After all callers have moved, remove temporary shims and dead duplicates whose removal conditions are met.
- Apply the evidence-based cleanup above only to touched areas.
- Leave unrelated or uncertain candidates alone; record unresolved candidates for a separate decision rather than
  broadening the migration.
- Remove a shim only after a repository-wide caller search, tests against supported import contexts, and a
  documented compatibility window/removal condition are satisfied.

### 5. Finalize and document

- Update module ownership documentation and all remaining command/import examples.
- Verify no stale paths remain in code, tests, docs, instructions, or workflow configuration.
- Summarize the resulting package boundaries, stable entrypoints, intentional compatibility exceptions, and
  deferred cleanup items.

## Acceptance criteria

- Established root commands and their arguments still work from the repository root and supported invocation
  contexts.
- No behavior changes in scores, audio/render outputs, gate decisions, exit codes, or error reporting are
  introduced by file moves.
- Tests and consumers use the intended package imports; any remaining flat-import shim is documented, minimal,
  and has a removal condition.
- Imports flow from orchestrators to domain modules, without new circular dependencies or broad `sys.path`
  mutation.
- Every moved or removed path has corresponding updates to its callers, docs/instructions, data paths, and CI
  filters where applicable.
- Existing project-local `scripts/` layouts remain untouched; A5's merged behavior remains unchanged and A6-A8
  receive the path stability described above.
- Cleanup is demonstrably smaller and simpler: no replacement framework or speculative abstraction is added.

## Validation

For every slice, run its focused tests and import/CLI smoke checks from the repository root and supported
invocation contexts. Search for old paths across Python, Rust build/setup configuration, tests, docs,
instructions, and workflow files. Compare representative score JSON, audio/render hashes or measured output
properties, gate rows, exit codes, and errors against the baseline where applicable.

At the end, run the full Python test suite plus the repository's existing setup/check and Rust/WASM checks. For
the SFZ slice, run A6-A8's own test/conformance requirements without relocating implementation paths mid-flight.
Do not claim a sound-neutral refactor based only on passing imports; investigate output or gate differences.

## Risks

- Flat imports, monkeypatching, and path manipulation make simple file moves API changes unless compatibility is
  planned.
- Moving modules can silently change relative data/config lookup and subprocess behavior.
- Broad cleanup can erase domain rationale or change sound behavior under the label of simplification.
- CI path filters can stop running relevant checks after directories move.
- Parallel A6-A8 work may conflict with shared setup/docs; keep ownership boundaries explicit and coordinate
  rather than moving a shared path underneath an active plan.
