# PR 6: engine registries as declared data (spaces, mix keys, vocals, environment, sfx)

Status: plan only. No code changed.

## Problem (verified)
- Spaces: no top-level validator, so an unknown key is silently dropped; `project_gate.py:985-987` even reports a
  key that is read by nothing. A material name that does not exist raises `KeyError` at
  `spatial_hrtf/room.py:70-72,114`.
- Mix passthrough: `mix_engine/placement.py:186-191` is a tuple that must agree with what mix modules read, with no
  owner, so a key read elsewhere can be dropped silently.
- Vocals: `vocal_engine/config.py:33-39 IGNORED` is code, not data.
- Environment/SFX: the primitive/generator registries exist but are not exposed for the guides.

## Changes (each package stays self-contained)
1. **Spaces** - `spatial_hrtf/room.py`: one declared `SPACE_KEYS` (the keys its readers use) imported where read.
   `project_gate.space_problems:734-750` **warns** on an unknown top-level key instead of dropping it silently.
   No sound change.
2. **Mix keys** - move the passthrough list to `mix_schema.py` (it owns mix keys), import it in
   `placement.py:186-191`, and let `preset_schema.fields('mix')` read it. One list, one owner.
3. **Vocals** - move `IGNORED` into `references/data/vocal-engine-data/defaults.json`; the check and the guide read it.
4. **Environment / SFX** - add `registry()` (name -> parameter names, via the existing `_params(fn)` / signature)
   to `environment.py` and `sfx.py`. The guide reads it; `layer_problems` keeps using it. No new primitives.
5. **Fx** - no registry change: `effects.json` is the data and `plugin_host.effect_entries()` the extension path;
   the guide lists both and says a plugin effect must be installed with the user's yes.

## Tests
- `tests/test_mixer_*.py`, `tests/test_project_gate*.py`: a space with an unknown key warns and still renders.
- `tests/test_presets*.py`: mix passthrough equals `mix_schema`'s list; vocals' IGNORED data equals what the check reads.
- `tests/test_render_parity.py` for the affected fixtures (no audio change).

## Agent instructions
- `AGENTS.md` / `CHECKLIST.md` §7: an unknown key in a space warns; a mix key is owned by `mix_schema`; a vocal key
  in `IGORED` is ignored on purpose.
- `docs/system_architecture.md`: the registry owners (`mix_schema`, `room.SPACE_KEYS`, `environment.registry`).

## References
- `references/spatial/room-engine.md`, `references/spatial/spatial-presets-and-scoring.md`: the keys a space reads.
- `references/mixing/mix-rules.md`: where the mix key list lives.
- `references/instruments-and-vocals/vocal-engine.md`: the ignored keys.
- `references/spatial/environments-as-presets.md`, `references/sound-design/sound-effects.md`: the primitive and
  generator registries.

## Risks
- Space warnings may surface in old projects: they warn, never fail.
