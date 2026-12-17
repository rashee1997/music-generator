# PR 1: pass each arrangement part's real role (and humanize preset) through testbed.part()

Status: plan only. No code changed.

## Problem (verified)

- `mixer-ui/api/testbed.py:44` `PART_KEYS` has no `role` or `humanize`.
- `mixer-ui/api/testbed.py:809` renders every part as `role='melody'`, so the engine's chord roll, pad
  handling and role shaping never run for arrangements.
- `mixer-ui/api/testbed.py:814` passes the fixed humanize preset `'natural'`.
- What already exists: `humanize_engine/track.py:116` rolls chords only for chord/pad/arp/counter/texture
  (`config.py:114` `CHORD_ROLES`), `strum_ms` natural = 10 ms (`config.py:24`), pad handling in
  `dynamics.py:91`, `track.py:295,385`.

## Changes

### `mixer-ui/api/testbed.py`
- `PART_KEYS` (line 44): add `'role'`, `'humanize'`.
- `HELP['parts']` (line 57): document both (`role` defaults to melody; `humanize` names a shipped preset).
- `problems()` part loop (~line 334): validate both.
  - `role`: when present, must be a string `roles.canonical(role, strict=True)` accepts (import `roles`);
    the message names the canonical role. Absent = `melody`.
  - `humanize`: when present, must be a preset `humanize_engine.config.resolve()` accepts; its error text
    (which lists the known presets) is the message.
- `part()` (lines 789-829): `role = roles.canonical(p.get('role') or 'melody')`,
  `hz = p.get('humanize') or 'natural'`; pass into `tr = dict(..., role=role, ...)` and
  `rn.render_track(tr, tm, ..., hz, ...)`.
- The arrangement guide's "parts" line (the `for_an_ai` example, ~line 553) lists both keys with the role
  vocabulary and the humanize preset names.

### `mixer-ui/web/js/designer.js`
- `partEditor()` (lines 834-859): add a `role` `<select>` (melody, chord, pad, bass, arp, counter, texture) and a
  `humanize` `<select>` (tight, natural, loose, rubato, punchy, bouncy), both through the existing `set(k, v)`.
- `partKey(pt)` (~line 1018): include `pt.role` and `pt.humanize`, or a cached render hides the change.

## Agent instructions
- `testbed.py` guide text (`HELP`, the `for_an_ai` lines): the role vocabulary, what each role turns on (chord
  roll, pad handling, no per-note vibrato on chords) and when to choose each.
- `CHECKLIST.md` §4c (musical structure): one line that an arrangement part declares its role, not melody by default.
- `mixer-ui/web/js/designer.js` part editor labels carry tooltips in the same words.

## References
- `references/mixing/humanization.md`: the role-dependent behaviour (strum on chord roles, pad vibrato rule).
- `references/mixing/humanization-model.md`: `strum_ms` per preset and how role selects it.

## Tests
- `python -m pytest tests/ -k "mixer or testbed" -q` and any test touching `testbed.part`.
- API check: a part with `role: "chord"` renders with spread chord onsets; `role: "bogus"` is refused with the
  canonical list; `humanize: "bogus"` is refused with the preset list.
- Page check: change a part's role, Hear alone, confirm the render is reused only when the role is unchanged.

## Risks
- Only changes sound when `role`/`humanize` are set; saved setups are unaffected.
