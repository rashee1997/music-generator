# Track B, PR B10: release ring and player noise

Status: plan only. No code changed. Delayed vibrato moved to A7 (the player stage).

## Problem (verified)
- SSO has a few release samples (`trigger=release_key` on 20 lines), VSCO none. A note's end on a string is the
  body and the other open strings ringing on; Salamander's realism leans on recorded release and resonance samples.
- `modal.rs:15` `resonator_sum` exists and is unused by the sampler.

## Changes
- Release ring for bowed and plucked strings: at note-off, the voice's last 50 ms excites a small modal bank (open
  strings of the instrument and 6-10 body modes per family, from published measurements) via `resonator_sum`, mixed
  -24 to -36 dB, decaying 0.3-1.5 s. Sympathetic open strings ring only when the note shares a partial (within 15
  cents) with them.
- Player noise: per-part low-level bow/breath noise bed shaped by the dynamic (-45 dB under the part at pp, -55 dB at
  ff relative), only for exposed parts (`role` solo/melody) and only when the library is close-miked (B1 dryness >
  0.5); never on SSO (its hall already carries it).
- Ownership (A7 rule): the release pitch dip stays in A7; this PR adds only ring and noise.

## Schema
- `sfz.release_ring: true|false`, `sfz.player_noise_db: number|null`. Default off old, on new (ring only; noise off
  unless set).

## UI
- None.

## Agent instructions
- `scoring-with-vsco.md`: when to add `player_noise_db` (solo lines, close sound).

## References
- Salamander Grand (release and resonance samples): https://sfzinstruments.github.io/pianos/salamander
- Body modes of violin and cello: Bissinger, "Structural acoustics of good and bad violins", JASA 2008 (read before
  citing; use only the mode frequencies).

## Tests
- Fixture: release ring present after note-off for a note whose partial matches an open string, absent otherwise;
  noise bed level within ±1 dB of the setting.

## Risks
- Modal values are generic per family; they colour every instrument of that family the same way.
