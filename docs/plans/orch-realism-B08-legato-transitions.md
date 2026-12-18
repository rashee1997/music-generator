# Track B, PR B8: modelled legato transitions (beyond the A7 blend)

Status: plan only. No code changed. Needs A5 (legato triggers) and A7 (legato blend).

## Problem
- A7 joins two notes with a phase-aligned crossfade and a short partial glide. Real legato has more: the bow change
  or tongue/slur noise in the joint, a spectral dip on string crossings, interval-dependent speed (wider = slower),
  and the target note's attack replaced by the old note's sustain.

## Changes
- Extends A7's `player.legato` (same owner, no second legato path):
  - Joint time from the interval: 40 ms (step) up to 120 ms (octave+), shortened by tempo.
  - The new note's sample is read from past its attack (start offset = measured attack end, cached like A7's attack
    measure) so the joint has no second attack.
  - A joint noise burst for bowed strings (band-passed noise around 2-4 kHz, -30 dB under the note, 20-40 ms) on
    bow-change slurs only (articulation `detache`-legato, or `legato` with `bow: "change"`); wind slurs get none.
  - A 1-3 dB spectral dip in the joint for string crossings (interval over a fifth on strings).
- Patches with their own legato triggers (SSO): untouched, as in A7.

## Schema
- `sfz.player.legato`: `true` (A7 blend) or `"modelled"` (this PR). Note field `bow: "change"|"same"` optional.

## UI
- None.

## Agent instructions
- `scoring-with-vsco.md`: when to write `"modelled"` (slow exposed lines) and `bow` changes.

## References
- Lindemann 2007 (reconstructive phrase modelling); Bonada, solo-to-choir and transition work, AES 2005:
  https://www.aes.org/e-lib/browse.cfm?elib=13078

## Tests
- Fixture: joint time grows with interval; no second attack (onset detector finds one onset per slurred pair);
  noise burst present only with `bow: "change"`.

## Risks
- The joint noise can sound pasted; level and band are starting points for his ear.
