# Plans: JSON presets everywhere, unlimited flex, engine consolidation

Status: plan only. No code changed.
Date: 2026-12-17.

The master plan is `designer-json-and-unlimited-flex.md` (kept outside the repo, in the command's plans folder).
Each PR below is one document here, done one at a time with tests passing before the next starts.

| # | Plan | Size | Sound change? |
|---|---|---|---|
| 1 | [Role pass-through in arrangement parts](json-flex-01-role-passthrough.md) | S | only when `role` is set |
| 2 | [Shared preset schema core + biome/scene](json-flex-02-preset-schema-core.md) | M | no |
| 3 | [Migrate the remaining engines to the core](json-flex-03-migrate-engines.md) | M each | no |
| 4 | [Shared Rust JSON decoder + curve helper](json-flex-04-rust-json-core.md) | M | no |
| 5 | [AI guides + JSON applier on every designer](json-flex-05-guides-and-applier.md) | L | no |
| 6 | [Engine registries as declared data](json-flex-06-engine-registries.md) | S-M | no |
| 7 | [Fx chain preview](json-flex-07-fx-chain-preview.md) | M | no |
| 8 | [90 s test cap](json-flex-08-test-cap-90s.md) | S | no |

Every plan carries three extra sections beyond the code: **Agent instructions** (what an AI is told about the
feature, since engine code alone teaches it nothing in a headless run) and **References** (which
`references/` documents are updated with it), plus **Tests**.

"Unlimited flex" means: an AI can reach, combine and be told about every capability the engine already has, and
anything genuinely new goes through a plugin or a one-line data entry. No permissive switch ever lets a typo
render as noise.

## Other plan sets

- [Shared scripts modularization](scripts-modularization.md): group the shared top-level `scripts/` implementation
  by responsibility while preserving root orchestrators and command entrypoints; project-local scripts stay
  untouched, and SFZ A6-A8 paths stay stable until A8 is complete.
- [SSO and VSCO towards BBC Symphony Orchestra realism, and the SFZ engine to sfizz level](orch-realism-README.md)
  (Track A `sfz-parity-*`, Track B `orch-realism-B*`).
- [One plugin engine for VST3 (and CLAP), readable by an AI](plugin-engine-plan.md): fold the DawDreamer, CLAP,
  catalog, scan and MGP code into `scripts/plugin_engine/`, then scan, knob JSON, per-plugin MIDI maps (BBC SO
  Discover first), presets and mixer sliders. Six small PRs, after SFZ A6-A8.
