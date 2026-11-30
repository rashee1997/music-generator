---
title: Harmonic function, cadence and modulation
summary: Secondary dominants, slash basses, cadence types and pivot chords as engine data, and what the gate can and cannot say about harmonic motion.
tags: [harmony, modulation, cadence, chord, theory]
load_when:
  - a progression is diatonic but static
  - the sheet's harmony_plan declares a key change or a turn
  - a brief asks for a modulation, a secondary dominant, a borrowed chord or a named cadence
---

# Harmonic function, cadence and modulation

`theory.Key.chord` read roman numerals with extensions (7, maj7, m7, 9, add9, sus2/4, dim, dim7, aug, 5, 6) but the
symbol layer stopped at the diatonic scale: there was no way to write `V/V`, no slash bass, and no name for the
cadence you had just written. Modulation existed only as a per-section `root`/`key` in the direction sheet's
`harmony_plan`, with no mechanism behind it.

## The symbol layer

```python
key = Key('C', 'major')
key.chord('V/V')      # D major: the dominant of G, the key's dominant
key.chord('V7/vi')    # E7: the dominant of A minor
key.chord('I/E')      # C major with E in the bass
key.chord('IVmaj7/F') # F major seventh with F in the bass
```

- A slash followed by a **roman numeral** is a secondary dominant: the root is a fifth above the target.
- A slash followed by a **note name** is a slash bass: the chord is unchanged, `bass_pc` moves, and `bass_note`
  follows it.
- Anything else is an error, never a silent diatonic chord.
- `function` says `diatonic`, `secondary_dominant` or `slash`; `target_pc` names the tonicised degree.

Progressions parse the same way, so `parse_progression(key, 'I V/V vi IV')` works unchanged.

## Cadence and pivot

`cadence_type(prev, ch, key, soprano=None)` names `perfect_authentic`, `imperfect_authentic`, `plagal`,
`minor_plagal`, `half`, `deceptive` or `progression`. A cadence is perfect only when the soprano carries the tonic,
which is why the soprano is an argument rather than an assumption.

`pivot_chords(key_a, key_b)` returns the triads two keys share, with both roman numerals. A modulation is a path
through those chords, not a jump: `I` in C is `IV` in G, `vi` in C is `ii` in G.

## What the rows say

`direction.harmony_plan` already asked for a per-section statement of where the harmony turns.
`feature.harmony` (tier 3, advisory) adds the note-level check: no plan, the same move in every section, no section
naming a root or key, and no chord/pad track with four or more pitch classes (the harmony is implied, not written).

`realism.harmonic_motion` stays the audio-side check: a long section either moves or declares a pedal. None of these
rows can tell a good modulation from a bad one.

## Sources and limits

Aldwell and Schachter, *Harmony and Voice Leading* (secondary dominants, pivot modulation, cadence types); Huron,
*Sweet Anticipation* on expectation and cadence; Chew's spiral array for the tension reading the engine already uses.

Enharmonic spelling is chosen by the key's fifths, not by the chord's function: a raised submediant may be written as
a flat one. The chord model is triadic with extensions, not a full functional grammar (no figured bass, no
augmented-sixth classification, no Schenkerian reduction).
