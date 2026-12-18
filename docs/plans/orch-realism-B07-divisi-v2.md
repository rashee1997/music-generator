# Track B, PR B7: divisi v2 (real sections from solos and chamber sections)

Status: plan only. No code changed.

## Problem (verified)
- `sfz_render.py:429-451` divisi: up to 6 players, spread 6 cents, 14 ms, velocity 6, every player reads the same
  sample with a static offset, gain 1/sqrt(n). Same sample + static detune = a chorus, not a section (comb filtering
  and a fixed beat pattern).
- Measured section behaviour: between-player onset spreads (SD) of 24-73 ms in string and wind trios (Rasch), and
  each player's intonation drifts independently.

## Changes
- Each virtual player gets: its own round-robin position (so different samples where the patch has them), its own
  `offset_random`-style start offset into the sample (A5), its own slow intonation drift (1/f, `humanize.rs:33`,
  ±3-6 cents), its own timing offset drawn per note (SD 10-25 ms for sections, scaled by tempo so fast passages stay
  together), its own seat on the stage (spread across the section's width in `mic_rig.seat_of`).
- Players are in-memory copies of the matched regions, made when the patch loads (Rasheedh's virtual-layer idea,
  2026-12-18), each with its own `tune`, `offset`, `pan` and `delay`, but drawn again per note from the seeded stream;
  no WAV is copied. Baked duplicates in a fix file are refused (A8 item 6) because a fixed offset and detune per
  player is the chorus sound this PR replaces. A solo patch turned into 8 players still reuses one recording, so
  expect a small section, not a recorded one; decorrelation below and B9 narrow the gap.
- Decorrelate players that must reuse one sample: a short all-pass chain per player (4 stages, random coefficients,
  seeded) and a tiny formant-preserving pitch offset via `stretch.rs:96` if B9 is merged.
- The humaniser keeps owning the part's timing and intonation; divisi adds only the spread between players around
  each note (the A7 one-owner rule).
- Player count up to 16 for strings; `players` above the patch's own section size is the reason to use divisi.

## Schema
- `sfz.divisi`: keeps `players`, `spread_cents`, `spread_ms`, `vel_spread`; adds `drift_cents` (default 4),
  `decorrelate` (default true), `seat_width_m`. Old projects: same numbers as today when the new keys are absent.

## UI
- None (`sfzpreview.py:181` divisi already reaches the preview; the new keys go through the same path).

## Agent instructions
- `scoring-with-vsco.md`: VSCO sections are chamber size (about 4-8 players); `divisi.players` 2-3 per sampled
  section gets a symphonic size. Not for solos marked "solo".

## References
- Rasch, ensemble synchronisation, cited in https://pmc.ncbi.nlm.nih.gov/articles/PMC4196478
- Ternström, choir unison and pitch scatter (for the drift values), read before citing.

## Tests
- `tests/test_divisi.py`: 8 players over a one-sample fixture: inter-player correlation below 0.5; onset SD within
  the set range; drift is slow (spectrum below 1 Hz); old keys only = today's render bit-identical.

## Risks
- CPU grows with players; cap total voices per part at 128.
