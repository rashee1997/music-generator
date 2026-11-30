---
title: Counterpoint and voice independence
summary: The difference between a doubled line and a second voice - contrary motion, parallel and direct perfects, crossings, species dissonance, imitation and invertibility - and how to write a first-species counterline.
tags: [counterpoint, voice-leading, harmony, polyphony, species]
load_when:
  - two melodic parts sound like one line played twice
  - a brief asks for polyphony, a canon, a fugue or independent inner voices
  - orch.voice_leading finds parallel perfects in a chorus or a string section
---

# Counterpoint and voice independence

`theory.harmony_line` writes a diatonic third below a melody. That is a doubling, not counterpoint: the second voice
has no motion of its own, and the only thing a check could say about it was whether `orch.voice_leading` found
parallel fifths. Independence is a stronger and checkable claim.

## What is measured (`scripts/counterpoint.py`)

`check(upper, lower, species=1)` compares two aligned voices and returns counts and shares:

| Measure | Why it matters |
|---|---|
| contrary / similar / oblique shares | two voices moving together are one voice with a delay |
| parallel perfects | consecutive fifths or octaves: the classic independence failure |
| direct (hidden) perfects | similar motion into a perfect with a leap |
| crossings and overlaps | the upper voice is no longer upper, or the voices trade space |
| dissonances on the beat | a species-1 simultaneity must be consonant |
| unprepared leaps into a perfect | the leap is not prepared by step or by a rest |

The rules are data (`references/data/presets/counterpoint/species.json`): consonant interval classes, preferred
intervals and whether an off-beat passing dissonance is allowed. They are starting values from the species
tradition, not measurements of taste.

`invertible(upper, lower, interval=12)` answers whether the lower voice can be transposed up a twelfth and still sit
under the upper one - the test that makes a canon possible.

`imitation(leader, follower)` searches entry delays and transpositions for a matching interval shape and reports the
delay, the semitone interval, the share matched and whether the follower is an inversion.

## Writing the line

`make_counterline(melody, key, lo, hi, species=1)` is deterministic: for each melody note it chooses the nearest
consonant interval below (third, sixth, fifth, octave by preference), avoids a parallel perfect with the previous
pair, and prefers contrary motion. It never crosses the melody. It is a starting voice, not a finished one: a real
counterline also has a shape, a climax and a cadence of its own.

## Rows

`feature.counterpoint` (tier 3, advisory) compares the two busiest melodic tracks and warns when:

- there are parallel fifths or octaves;
- the voices cross or overlap;
- a beat is dissonant in species 1;
- contrary motion is under a quarter of the movement.

`orch.voice_leading` stays the orchestral row it was; the counterpoint row is about the relationship between two lines,
not the spacing of a section.

## Sources and limits

Fux, *Gradus ad Parnassum* (1725); Piston, *Counterpoint*; Gauldin, *A Practical Approach to Eighteenth-Century
Counterpoint*. The perfect-fourth treatment follows the species convention (a fourth above the bass is dissonant).

The module compares two voices; it does not evaluate a whole texture, and it cannot say that a canon is musically
worthwhile. Imitation matching is interval-shape matching only: rhythm and phrasing are not compared.
