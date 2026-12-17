# PR 2: one shared preset-schema core, migrated first into biome and scene

Status: plan only. No code changed.

## Problem (verified)
Every engine re-implements the same validation helpers. `_num` alone has ten copies
(`biome/schema.py:95`, `biome/ecology_schema.py:43`, `biome/fauna_schema.py:22`,
`biome/spatial_coupling_schema.py:40`, `instrument_engine/schema.py:89`, `instrument_engine/shaping.py:196`,
`phys_core/medium.py:80`, `hybrid.py:81`, `cut_windows.py:48`, `project_gate.py:135`), plus
`fx_engine/spec.py:63 _is_number`, `film_layout.py:85`, `threshold_audit.py:25`. Each module also has its own
`_unknown`-style loop and its own bounded-number check.

## Changes

### New `scripts/preset_schema.py` (no engine imports)
```python
POLICIES = ('error', 'warn', 'ignore')
def num(v) -> bool                                  # int/float, not bool, finite
def unknown(where, given, known, out, policy='error')
def bounded(where, obj, spec, out, policy='error')   # spec: key -> (lo, hi[, default[, unit, doc]])
def fields(kind) -> list[dict]                       # path, type, range, default, unit, doc (read by guides.py)
def check(kind, preset, policy) -> list[str]         # thin dispatch; each kind keeps its own validators
```
It imports nothing from the engines; each engine imports it.

### Migration in this PR (largest, most copied first)
- `scripts/biome/schema.py`, `ecology_schema.py`, `fauna_schema.py`, `spatial_coupling_schema.py`: `_num` and
  the per-block unknown-key loops use the core. `NUMBERS` stays where it is (it is this engine's data) but is
  exposed through `fields`.
- `scripts/phys_core/scene.py`, `medium.py`: same for `_num` and the key-set checks.
- Behaviour is identical: same messages, same policy (biome refusals stay refusals).

### Tests
- New `tests/test_preset_schema.py`: `num()`, `unknown()` for each policy, `bounded()` ranges and defaults, and
  `fields()` for biome/scene returning the keys `NUMBERS`/`SOURCE_KEYS` declare.
- New `tests/test_render_parity.py`: a fixture biome and a fixture scene render to hashes; the hashes are recorded
  now and must not change. Validation messages for a fixture of bad presets are compared too.

## Agent instructions
- `AGENTS.md` / `CHECKLIST.md`: one line - a new preset validator uses `preset_schema` helpers rather than a local
  `_num`/`_unknown` copy. (AGENTS.md is capped at 300 lines; add it by trimming an older line.)
- `docs/system_architecture.md`: `preset_schema.py` in the module map.

## References
- `references/spatial/biomes.md`, `references/spatial/physical-scene.md`: a short note that validation is shared and
  what each section's accepted keys are.

## Risks
- Touches many files: mitigated by migrating one engine per PR and by the parity tests.
