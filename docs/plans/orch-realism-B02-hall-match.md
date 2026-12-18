# Track B, PR B2: match VSCO into SSO's hall on the scoring stage

Status: plan only. No code changed. Needs B1.

## Problem (verified)
- The scoring stage (`mix_engine/mic_rig.py`, `mic_response` line 64, `seat_of` line 78; rigs
  `references/data/presets/mic_rigs/decca_tree_scoring.json`, `spaced_pair_chamber.json`) and measured IRs
  (`mix_engine/measured_ir.py`, `load` line 125) exist, but nothing makes two libraries sit in one room: VSCO gets
  the project room, SSO keeps its own baked hall, so they read as two spaces.
- SSO's hall cannot be removed from its samples, so the only honest match is VSCO into a room that sounds like SSO's.

## Changes
- `sample_room.py` (B1) also returns the SSO hall's tail spectrum: T60 in octave bands (125 Hz-8 kHz) and the
  early-decay slope, measured from several SSO patches and averaged per library (`.room_cache.json` library entry).
- New `mix_engine/hall_match.py`:
  - Picks the measured IR in `presets/measured_ir/` whose octave-band T60 is closest to SSO's (least squares on
    log T60), or, with none close (error > 15 %), shapes a decaying noise tail per octave band to SSO's T60s
    (standard band-filtered exponential noise IR, 48 kHz, seeded).
  - Adds pre-delay and an early-reflection set from the scoring stage seat (`seat_of`) so the VSCO part sits on the
    same stage position the score gives it.
- In the arrangement mix: when a project mixes SSO and VSCO parts (or sets `stage.room: "match:sso"`), every VSCO
  part's room send uses the matched IR; SSO parts send only early reflections (their tail is already in the sample)
  at a level scaled by their measured dryness.

## Schema
- Stage block key `room: "match:<library>"` (string) added to the stage/space rows (`register_fields('spaces', ...)`
  in `mixer-ui/api/guides.py:426` today accepts `any`; give `room` a real row).

## UI
- The existing room menu on the mixer's stage (micpanel.js) gets one entry, "Match SSO hall", shown only when the
  project has an SSO part. No new panel.

## Agent instructions
- `scoring-with-vsco.md` and `sfz-libraries.md`: "Mixing SSO and VSCO: set `stage.room` to `match:sso`. Never add a
  long reverb to SSO parts; they carry their hall."
- `microphones-for-recorded-parts.md`: why SSO gets early reflections only.

## References
- Measured IR sources already listed in `presets/measured_ir/measured_ir.json` (Detmold, OpenAIR; fetched on his PC).
- Jot and Chaigne, "Digital delay networks for designing artificial reverberators", AES 1991 (band T60 shaping):
  https://www.aes.org/e-lib/browse.cfm?elib=5663

## Tests
- `tests/test_hall_match.py`: a synthetic "library" whose tail is a 2.0 s noise decay matches an IR whose T60s are
  within 10 % in every band; the shaped fallback IR measures back the target T60s within 10 %.
- `tests/test_mic_rig.py`: SSO part gets early reflections only when `match:sso` is set.

## Risks
- SSO's hall changes across patches (different sessions); use the median and report the spread.
