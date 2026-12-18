# Track B, PR B9: formant-keeping pitch stretch for sparse sampling

Status: plan only. No code changed.

## Problem (verified)
- SSO samples one note per minor third (1st Violins Sustain: 14 regions); some patches stretch a sample up to 3
  semitones (`pitch_keytrack` resampling in `voice.rs` `render_voice`, line 223). Resampling moves the body
  resonances with the pitch, which is the "chipmunk" colour on the far notes of each zone.
- `stretch.rs:96` `time_stretch_pitch` exists (WSOLA/phase vocoder) and is not used by the sampler.

## Changes
- Optional per-voice correction when |transpose from the sample's key| >= 2 semitones: resample as today, then
  apply a static formant-restoring EQ: the spectral envelope (cepstral, 30 coefficients) of the original sample
  divided by that of the resampled one, smoothed, applied as a 64-band minimum-phase FIR, computed once per sample
  and transpose step and cached.
- Simpler than a full formant-preserving shifter and fine for offline renders; the WASM preview uses the same cache.

## Schema
- `sfz.formant_fix: true|false` (default false old, true new).

## UI
- None.

## Agent instructions
- `sfz-libraries.md`: SSO notes far from a sampled key benefit; VSCO samples more densely and rarely needs it.

## References
- Röbel and Rodet, "Efficient spectral envelope estimation and its application to pitch shifting and envelope
  preservation", DAFx 2005: https://www.dafx.de/paper-archive/2005/P_030.pdf (read before citing).

## Tests
- Fixture: a pulse train through a fixed formant filter, transposed +3 semitones: formant peak stays within 3 % of
  its original frequency with `formant_fix`, moves by 19 % without.

## Risks
- Noise in short samples gives a poor envelope; skip samples under 300 ms.
