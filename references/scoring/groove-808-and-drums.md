---
title: Groove, 808 and drums
summary: Drum layering order, groove patterns for boom bap trap and house, and 808 design rules for tuning, glide, and saturation.
tags: [drums, groove, 808, bass, kick, snare, hat, trap, boom bap, house, layering]
load_when:
  - writing a drum pattern or a bass line under drums
  - designing an 808 or tuning bass to a kick
  - layering drums or choosing a groove pattern
---

# Groove, 808 and drums

## Layering order

Build from the bottom up. Each layer has one job.

| Order | Layer | Job |
|---|---|---|
| 1 | Kick | sub 40-60 Hz plus click 2-5 kHz |
| 2 | Snare, clap | body 150-250 Hz plus crack, on beats 2 and 4 |
| 3 | Hats | 8-12 kHz, velocity and swing carry the groove |
| 4 | Percussion | shaker, rim, toms for bounce |
| 5 | Bass, 808 | tuned to the key, follows the kick |
| 6 | Chords | mid range, 200 Hz-2 kHz |
| 7 | Melody | the hook, above the chords |
| 8 | FX, fills | bar 4 and bar 8: fills, risers, drops |

## Groove patterns

The starting patterns (boom bap 90, trap 140, house 124) are in `references/data/presets/production/production.json` under `groove_patterns`. Read them from there.

| Pattern | Tempo starting value | Kick | Snare | Hat | Bass |
|---|---|---|---|---|---|
| Boom bap | 90 BPM, swing 55-62% | pattern with ghost notes | beats 2 and 4 | 8ths with swing | root movement, locks to the kick |
| Trap | 140 BPM | syncopated | beat 3, half-time | 16th rolls, velocity varies | 808 follows the kick |
| House | 124 BPM, straight 16ths | four on the floor | clap on beats 2 and 4 | off-beat open hats | off-beat 8ths, sidechained |
| Reggaeton | 95 BPM | dembow pattern | rim on beats 3 and 4 | tresillo 3+3+2 | short, tuned |

Rules that hold across patterns:

- Pattern, swing, ghost notes, and velocity. Never every hit at full velocity. Never every hit rigid on the grid.
- Hats carry velocity and swing. That is the groove. A flat hat pattern kills it.
- Keep the kick and the bass in one low owner. One part owns the low end at a time. See `references/mixing/mix-rules.md`.
- Drum rack, step sequencer, and piano roll are tools. The pattern is the decision.

## 808 design

- Oscillator: sine at the root of the key. Open filter.
- Pitch move: start 12 to 24 semitones up, glide down in 30 to 80 ms. That glide is the 808 attack.
- Envelope: attack 0, decay 0.5 to 2 s, sustain 0%. Long decay for a held 808. Short decay for a short sub.
- Saturation: medium to heavy soft clip or tube. A pure sine is inaudible on small speakers. Harmonics at 2 to 4 times the root make it audible on phones.
- Mono below 120 Hz. The 808 is mono. A stereo 808 cancels in mono and on small speakers.
- Tuning: tune the 808 to the key. Tune it to the kick. A kick and an 808 in different keys fight. The same root, or a root a semitone apart only by choice, not by accident.
- Sidechain: duck the 808 or the bass under the kick, or let them share one low owner. Do not stack kick and bass at full level in the same band. That is the most common low-end error in beat making.

## Kick and bass together

Keep one low-end owner per moment. When the kick speaks, the bass ducks or stops. When the bass holds a long note, the kick pattern leaves space. Check the mix in mono. Check it on a small speaker. If the bass vanishes on a phone, add harmonics with saturation, or raise the bass octave. Do not raise the sub level. The phone cannot play it.

## Velocity and human feel

Write velocity that moves. A written velocity that never moves is an arranging fault. Ghost notes sit low. Accents sit high. Humanization rules live in `references/mixing/humanization.md`. This page gives the patterns. That page gives the timing and velocity model. Humanize does not fix a part with no written shape. Write the shape first.
