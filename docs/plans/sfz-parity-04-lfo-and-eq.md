# Track A, PR A4: LFOs (SFZ v1 and v2) and the per-region EQ

Status: plan only. No code changed.

## Problem (verified)
- No LFO and no EQ exists in `sfz_core`. SSO: `amplfo_*` on 120 groups; `includes/vibrato.sfz` builds its vibrato
  with `lfo01_*` at 4.5 Hz on pitch, volume and `eq1` gain, depth on CC21, with `lfo01_wave2`, `lfo01_ratio2=0.48`,
  `lfo01_scale2=0.2` (a second, slower wave mixed in). Today SSO plays with no vibrato even with CC21 up, and the
  `controls: {"21": 50}` example in the `sfz` block (`sfz_render.py:25`) does nothing on the Rust engine.

## Changes (Rust and `sfz_py.py`)
- SFZ v1 LFOs: `amplfo_*`, `fillfo_*`, `pitchlfo_*` with `_delay`, `_fade`, `_freq`, `_depth`, `_freqccN`,
  `_depthccN`, `_depthchanaft` skipped (no aftertouch in our events; report it).
- SFZ v2 LFOs: `lfoN_freq`, `_delay`, `_fade`, `_phase`, `_wave` (wave numbers per sfzformat `lfoN_wave`),
  `_count`, `_offset`, the sub-waves `_wave2.._ratio2.._scale2.._offset2` (up to the depth sfizz supports; check
  A0), `_freq_onccN`, and targets `lfoN_pitch`, `lfoN_volume`, `lfoN_amplitude`, `lfoN_pan`, `lfoN_width`,
  `lfoN_cutoff`, `lfoN_cutoff2`, `lfoN_resonance`, `lfoN_eqXgain/freq/bw`, each with `_onccN` depth.
- Per-voice LFO phase starts at `_phase` (default 0) so a section unison is not phase-locked only if the patch asks;
  randomness is the patch's (`_phase` random is ARIA `lfoN_phase_random`? check and report).
- EQ: three bands `eq1..eq3` per region: `_freq`, `_bw` (octaves), `_gain`, `_vel2freq`, `_vel2gain`,
  `_freqccN`, `_gainccN`, `_bwccN`, peaking biquads after the A1 filters, coefficients per 32-sample block.
- Modulation sums happen per block: pitch in cents into the read rate, volume in dB into the A2 gain array.

## Schema
- None at project level. `sfz.controls` now works on the Rust engine; its guide row says "CC21 = SSO vibrato depth".

## UI
- None.

## Agent instructions
- `sfz-libraries.md`, SSO: "SSO vibrato is CC21 (0 off, about 50 natural for strings). Set it in `controls` or as a
  per-note CC curve; do not add `bend_wander_cents` on top of it." Same note in the co-pilot guide.
- `references/mixing/humanization.md`: point at this for SSO.

## References
- https://sfzformat.com/opcodes/lfoN_freq , /lfoN_wave , /amplfo_depth , /eqN_gain
- Vibrato rate and depth of string players (about 4.5-7 Hz): use the sources A7 lists, read before citing.

## Tests
- Fixtures: sine, `lfo01_freq=5 lfo01_pitch=50`: measured pitch swings ±50 cents ±3 at 5 Hz ±0.1.
  `lfo01_wave2=1 lfo01_ratio2=0.5 lfo01_scale2=0.2`: spectrum of the pitch track shows 5 Hz and 2.5 Hz, ratio 0.2.
  `eq1_freq=1000 eq1_gain=6 eq1_bw=1` on noise: +6 dB ±0.3 at 1 kHz.
- Conformance on SSO "1st Violins Sustain" with CC21 at 64: pitch-modulation depth within 10 % of sfizz.

## Risks
- Wave numbering differs between ARIA and older docs; follow sfzformat and check against sfizz with A0.
