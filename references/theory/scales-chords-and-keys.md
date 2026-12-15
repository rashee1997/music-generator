---
title: Scales, chords and keys
summary: The computed tables for writing in any key: scale notes, mode colour, chord notes, and note frequency.
tags: [scale, chord, key, mode, melody, harmony, piano, midi, frequency]
load_when:
  - writing a melody or a chord plan in a key
  - choosing a mode for a mood
  - checking a note frequency or a pitch against a key
---

# Scales, chords and keys

Use the data file `references/data/presets/theory/theory.json`. The script `scripts/theory_tables.py` builds it from formulas. Run `python scripts/theory_tables.py --check` before you trust a hand edit. If the check fails, rebuild the file. Do not edit the file by hand.

## Formulas

- Frequency in Hz: `440 * 2^((midi - 69) / 12)`. A4 is MIDI 69 at 440 Hz. Middle C is MIDI 60 at 261.63 Hz.
- One beat in ms: `60000 / BPM`. At 120 BPM one beat is 500 ms.
- Dotted value: value times 1.5. Triplet: value times 2/3.
- A chord is degrees of the major scale on its root. `b` lowers a degree by a semitone. `#` raises it. A 9 is a 2 one octave up.

## Scales in any key

The data file lists each scale in each key as note names. Read the root from the key name. The offsets from the root are fixed:

| Scale | Offsets from root |
|---|---|
| Major | 0, 2, 4, 5, 7, 9, 11 |
| Natural minor | 0, 2, 3, 5, 7, 8, 10 |
| Harmonic minor | 0, 2, 3, 5, 7, 8, 11 |
| Melodic minor, ascending | 0, 2, 3, 5, 7, 9, 11 |
| Major pentatonic | 0, 2, 4, 7, 9 |
| Minor pentatonic | 0, 3, 5, 7, 10 |
| Blues | 0, 3, 5, 6, 7, 10 |
| Whole tone | 0, 2, 4, 6, 8, 10 |

Use a check before you write: every note of the part must sit in the chosen scale, or be a named passing note. `scripts/harmony_fit.py` checks a melody against the harmony under it. `scripts/raga.py` checks raga material. World material uses the scale lists in `scripts/world.py`. This file adds the western tables. It does not replace them.

## Modes: bright to dark

Each mode starts on a different degree of the major scale. Each step darker flattens one note. The defining note is the one that changed.

| Mode | Starts on | Sound | Common use |
|---|---|---|---|
| Lydian | 4th degree | dreamy, floating | film, dream pop |
| Ionian | 1st degree | bright, settled | pop, folk, anthems |
| Mixolydian | 5th degree | major with a blues edge | rock, funk, Celtic |
| Dorian | 2nd degree | minor with a lift | funk, jazz, deep house |
| Aeolian | 6th degree | sad, serious | ballads, EDM, hip-hop |
| Phrygian | 3rd degree | dark, menacing | flamenco, metal, film tension |
| Locrian | 7th degree | unstable | metal riffs, jazz over a half-diminished chord |

## Chords

The data file lists chord notes in each key. The formulas on C are:

| Chord | Degrees | Notes on C |
|---|---|---|
| Major | 1, 3, 5 | C, E, G |
| Minor | 1, b3, 5 | C, Eb, G |
| Diminished | 1, b3, b5 | C, Eb, Gb |
| Augmented | 1, 3, #5 | C, E, G# |
| Sus2 | 1, 2, 5 | C, D, G |
| Sus4 | 1, 4, 5 | C, F, G |
| Dominant 7 | 1, 3, 5, b7 | C, E, G, Bb |
| Major 7 | 1, 3, 5, 7 | C, E, G, B |
| Minor 7 | 1, b3, 5, b7 | C, Eb, G, Bb |
| Half-diminished 7 | 1, b3, b5, b7 | C, Eb, Gb, Bb |
| Diminished 7 | 1, b3, b5, bb7 | C, Eb, Gb, Bbb |

Read a chord symbol in this order: root, then quality (`m` for minor, `maj7`, `7` for dominant, `dim`, `aug`, `sus4`, `sus2`). After the quality, numbers add notes: `9` adds the 9th, `add9` adds the 9th with no 7th, `6` adds the 6th. A slash chord names the bass note: `C/E` means a C chord with E in the bass.

## Inversions

Move the lowest note up an octave. The new lowest note names the inversion. On C: root position is C, E, G. First inversion is E, G, C, written `C/E`. Second inversion is G, C, E, written `C/G`. Use inversions to walk the bass line in steps instead of jumps.

## Degrees and the chords they build

In C major the triads are: I, ii, iii, IV, V, vi, vii. In C natural minor they are: i, ii, III, iv, v, VI, VII. The data file lists the 7th chords for major, natural minor, harmonic minor, and melodic minor. Use the degree plan in `references/scoring/harmonic-function.md` for cadence and modulation. This page gives the notes. That page gives the moves.

## Pitch names

- C sits left of the group of 2 black keys. F sits left of the group of 3 black keys.
- A black key is `#` of the white key below it and `b` of the white key above it. C# is Db.
- E to F and B to C have no black key between them. They are semitone steps.
- Octave names differ by program. MIDI 60 is middle C in every program. The printed octave number may differ. A pitch error after export is often a label, not a pitch.
