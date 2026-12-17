# PR 3: migrate the remaining engines onto preset_schema

Status: plan only. No code changed.

## Changes
One engine per commit, each keeping its current behaviour and policy:

| Engine | Files | Policy kept |
|---|---|---|
| instruments | `instrument_engine/schema.py`, `shaping.py`, `excite.py` | unknown = error |
| sfx | `sfx.py` | unknown = error |
| environment | `environment.py` | unknown = problem (warn; error when `presets.STRICT`) |
| vocals | `vocal_engine/config.py` | unknown = warn, out-of-range = clamp + warn |
| fx | `fx_engine/spec.py` | unknown = error |
| voice | `voice_engine/preset.py` | top-level unknown ignored, values refused |
| misc | `hybrid.py`, `cut_windows.py`, `project_gate.py`, `film_layout.py`, `threshold_audit.py` | only the `_num` helpers whose semantics are truly identical (each checked first; `project_gate._num` differs and stays) |

Repeated key lists are given one owner, not merged into a mega-list:
- velocity/vibrato keys: `instrument_engine/shaping.py` tables own them; `schema.py` imports them.
- mix/routing keys: `mix_schema.py` owns them; `sfx.MIX_KEYS`, `placement.py`'s passthrough and
  `vocal_engine/config.py`'s IGNORED import or are generated from them.
- spatial keys: each engine's list stays (they really differ: `distance` vs `distance_m`), but each is documented
  in `preset_schema.fields` so the difference is visible.

## Tests
- `tests/test_render_parity.py` extended with one fixture per migrated engine (instrument, sfx, environment,
  vocal, fx chain): render hashes unchanged, validation messages unchanged.
- Full pytest run for the touched engines.

## Agent instructions
- `CHECKLIST.md` §7 rule 2/6 wording: validators are shared, policies are per kind (error / warn / ignore) and the
  guide states which.
- Each designer's in-page hint keeps its kind's policy in plain words.

## References
- `references/instruments-and-vocals/natural-instruments.md`, `vocal-engine.md`,
  `references/sound-design/fx-engine.md`, `references/spatial/environments-as-presets.md`,
  `references/instruments-and-vocals/voice-tracks.md`: a per-kind "what is refused, warned or ignored" line.

## Risks
- Clamping vs refusing is easy to change by accident for vocals: its parity test compares the warnings, not only
  the audio.
