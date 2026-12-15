# Plan: vocal pitch correction + full MPE

Status: plan only. No code changed.
Date: 2026-12-14.

## What the two options mean

- **Pitch correction:** software moves a sung note toward the right pitch. The user sets how strong the move is. Fender Studio Pro 8.1 (2026) calls this Vocal Tune. It has key/scale, strength, formant shift (keeps the voice sounding like the same person), and since 8.2 a Follow mode and a low-latency mode under 3 ms.
- **MPE:** MIDI Polyphonic Expression. Each note gets its own channel. So one note can bend up while another note next to it stays flat. Pro Tools 2026.11 added this: per-note pitch, pressure and timbre, with per-note lanes in the editor. The MPE spec uses one master channel plus one channel per note, and a pitch-bend range of 48 steps by default.

## What this repo has today

- No pitch correction effect exists. `references/data/presets/fx/effects.json` has `pitch_glide` (one blind glide for a whole stem) and Pedalboard `PitchShift` (also blind). Neither knows the right pitch. Neither can fix a wrong note.
- Voice presets exist for recorded speech and sung parts: `references/data/presets/voice/*.json`, schema `references/schemas/voice_preset.schema.json`. Their `chain` list can hold any effect type. No strength, key or scale field exists.
- The vocal designer (`mixer-ui/web/js/vocaldesigner.js`) designs a modelled voice. Its notes are already on pitch. Pitch correction there would do nothing. It must not be the home for this feature.
- MIDI export (`scripts/notation_export.py`) writes one pitch bend per track channel. A chord with two bends breaks: one bend wins. MIDI import (`transfer`, pretty_midi) drops per-note bends. There is no MPE import and no MPE export.
- The browser preview (`mixer-ui/web/js/fx.js`) has no entry for a new effect until one is added to `SUPPORT` and `BUILD`.

## Option 2: pitch correction as a preset effect

### Fit with your limits

- Your rule says: no sung words, choir is texture only, vocal models are not fitted to a real singer.
- So this feature is for a recorded sung voice only: `voice:` parts and audio stems. Not for the modelled choir. Not for speech.

### Build

1. New effect `pitch_correct` in `references/data/presets/fx/effects.json` and `scripts/fx_engine/` (new file, e.g. `pitchfx.py`), registered in `scripts/fx_engine/__init__.py`.
2. Parameters: `strength` 0-100 (the one the user sets), `root`, `scale`, `formant_shift` in cents, `speed_ms` (how fast it moves), `mix`, plus the common `start_s`/`end_s`.
3. Method, offline only at first: track the pitch of each frame (F0), pull it toward the nearest scale note by `strength`, and re-make the sound with a pitch shifter that keeps formants. librosa pitch tracking and a phase vocoder are enough for a first version. Real-time (under 3 ms like Fender) is a later phase. Do not ship the blind `PitchShift` as a fix: it shifts every note the same way, so a right note becomes wrong.
4. Starter preset `references/data/presets/fx/pitch_correct_natural.json` and `pitch_correct_hard.json`. Per your fx rule, a project copies and re-tunes it; it never uses the shipped one as-is.
5. Voice preset schema: add an optional `pitch` block (`strength`, `root`, `scale`, `formant_shift`) to `voice_preset.schema.json` so a voice preset can carry the setting. Keep it inside the existing `chain` too.

### Gate rows (new, in `scripts/voice_gate.py` and `references/data/presets/gate/data/rows.json`)

- `voice.pitch_accuracy`: median pitch error in cents, before and after. After must be lower.
- `voice.pitch_artifact`: roughness after correction, to catch the robotic sound at high strength.
- `preflight.fx` must pass for the new effect like any other.

### UI

- `fx.js`: add `pitch_correct` to `SUPPORT` (offline in preview; the render is the truth) and a simple preview build or pass-through.
- FX panel: show strength as one big knob. Hide the rest under Advanced.
- Do not add it to `vocaldesigner.js` (modelled voice). Add it to the voice preset card and the FX chain editor.

### Tests

- One sung test file with a known wrong note. After correction, pitch error must fall. At strength 0, output must match input.

## Option 3: full MPE support

### What changes

- Today bends are per track. MPE makes bends per note. This is a data change first, not an effect.
- Score note gains optional per-note curves: pitch bend (cents over time), pressure, timbre (CC74). Most notes have none. Old scores must still load.
- Export must use mido, not pretty_midi. pretty_midi only has one bend per instrument. mido writes the real MPE layout: master channel, one channel per note, bend range set with RPN.
- Import must read the same layout back and store the curves on the notes.
- Players that read bends today: the synth renderer (`c` cents, `gl` glide in `render_natural.py`, `instrument_engine/render.py`). Extend them to read the per-note curve. SFZ/SF2 tracks cannot play per-note bends: the gate must say so, not fake it.

### Build order

1. Score data + schema for per-note curves. One new module, e.g. `scripts/mpe.py`: write MPE, read MPE, round-trip test.
2. Export MPE from `notation_export.py` behind a flag (`--mpe`). Default export stays as today.
3. Import MPE in `transfer` (mixer MIDI import) and in `notation_export` read path.
4. Players read the curves (synth and vocal engine first).
5. UI: per-note bend lane in the piano roll (`pianoroll.js`), and a toggle for MPE export. The designer page gets a per-note expression view only after the data works.

### Gate rows

- `midi.mpe_roundtrip`: export then import must give the same curves.
- `midi.mpe_channels`: each note on its own channel; master channel holds no notes.
- `preflight.mpe`: SFZ/SF2 track with per-note bends = FAIL with a plain sentence (unsupported is said, not faked).

### Tests

- Two notes start together. One bends up, one stays flat. Export, import, check each curve. Render check: the two pitches differ. This is the user request in one test.

## Schema, rules and reference updates

| File | Change |
|---|---|
| `references/schemas/fx_chain.schema.json` | Allow `pitch_correct` params (strength, root, scale, formant_shift, speed_ms). |
| `references/schemas/voice_preset.schema.json` | Optional `pitch` block. |
| Score schema (note) | Optional per-note `mpe` object: `bend` curve, `pressure`, `timbre`. |
| `AGENTS.md` | One row: pitch correction is offline, recorded voice only, never the modelled choir. One row: MPE is per note; SFZ path says unsupported. |
| `CHECKLIST.md` | One line each under the fx and MIDI steps. Copy the AGENTS.md wording. |
| New `references/sound-design/pitch-correction.md` | What it does, params, limits (offline, sung voice only, formants). |
| `references/workflow/notation-and-midi.md` | Add MPE section: layout, flag, what SFZ cannot do. |
| `mixer-ui/web/js/fx.js` | `SUPPORT` + `BUILD` for `pitch_correct`. |
| `mixer-ui/web/js/pianoroll.js` | Per-note bend lane (phase 5). |

## Build order (small steps, one check each)

1. Option 2 DSP + schema + gate rows. Test with the wrong-note file.
2. Option 2 UI (fx panel, voice preset card).
3. Option 3 data module + round-trip test. No UI yet.
4. Option 3 export flag + import.
5. Option 3 players + piano roll lane.
6. Rules, reference pages, checklist lines last, so the docs match the built thing.

## Decisions I need from you

1. Pitch correction: natural only, or also the hard robotic sound? Fender ships both.
2. MPE first use: export to Pro Tools, import from a controller, or both?
3. Does pitch correction also apply to a plain audio stem, or only to `voice:` parts?

## What not to do

- Do not use blind PitchShift and call it correction.
- Do not put pitch correction in the modelled-voice designer.
- Do not fake MPE on SFZ tracks.
- Do not add real-time pitch correction in the first build. Offline first. Real-time needs a different engine.
