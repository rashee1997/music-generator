---
title: Rhythm, note values and tempo
summary: Note lengths, dotted notes, tuplets, swing, syncopation, and tempo words with BPM ranges.
tags: [rhythm, note value, tempo, bpm, swing, tuplet, syncopation, meter, groove]
load_when:
  - writing note lengths or a drum pattern
  - choosing a tempo or a tempo word
  - setting swing or a tuplet
---

# Rhythm, note values and tempo

## Note values

Each value is half the one above it. One bar of 4/4 holds the values in the first column.

| Value | Beats | At 120 BPM |
|---|---|---|
| Whole note | 4 | 2000 ms |
| Half note | 2 | 1000 ms |
| Quarter note | 1 | 500 ms |
| Eighth note | 1/2 | 250 ms |
| 16th note | 1/4 | 125 ms |
| 32nd note | 1/8 | 62.5 ms |
| 64th note | 1/16 | about 31 ms |

The data file `references/data/presets/theory/theory.json` lists the same values in ms at 120 BPM. For any other tempo use `60000 / BPM` for one beat, then multiply by the beat count.

## Dotted notes and tuplets

- A dot adds half the value again. A dotted quarter is 1.5 beats.
- A double dot adds half and then half of that. A double-dotted quarter is 1.75 beats.
- A tuplet plays `n` notes in the time of `m`. A triplet plays 3 in the time of 2. The triplet eighth at 120 BPM is about 167 ms.
- Common tuplets: triplet 8ths (3 in 2), triplet quarters (3 in 2), triplet 16ths (3 in 2), quintuplet 16ths (5 in 4), sextuplet 16ths (6 in 4).

## Time signatures

- Simple: the beat splits in 2. Examples: 2/4, 3/4, 4/4.
- Compound: the beat splits in 3. Examples: 6/8, 9/8, 12/8. The beat is a dotted quarter.
- Irregular: unequal groups of 2 and 3. Examples: 5/4 as 3+2, 7/8 as 2+2+3.
- Bar choice, grouping, and accent rules live in `references/workflow/meter-and-tempo.md`. This page gives the lengths. That page gives the decision.

## Syncopation

- On the beat: the hit lands on the beat. Four on the floor is the base case.
- Backbeat: the hit lands on beats 2 and 4. That is the snare in most pop and rock.
- Off-beat: the hit lands between beats. Hats often sit here.
- Tresillo: 3+3+2 in eighth notes. It drives dembow and reggaeton.
- Anticipation: a hit tied into the next beat, so the downbeat goes quiet.
- Charleston: hits on 1 and the and of 2.

## Swing

Swing delays the off-beat eighth. At 50% the eighths are straight: 250 ms plus 250 ms at 120 BPM. The percent is the share of the beat given to the first eighth.

| Swing | Feel | Split at 120 BPM |
|---|---|---|
| 50% | straight | 250 + 250 ms |
| 54% | light push | 270 + 230 ms |
| 58% | medium, hip-hop and neo-soul | 290 + 210 ms |
| 62% | heavy, laid back | 310 + 190 ms |
| 66.7% | triplet swing | 333 + 167 ms |
| 71% | hard, near triplet | 355 + 145 ms |
| 75% | dotted eighth plus 16th | 375 + 125 ms |

## Tempo words

The data file lists each mark with a BPM range. The ranges are starting values. Eras and sources differ.

| Mark | Meaning | BPM range |
|---|---|---|
| Lento | slow | 40-60 |
| Adagio | slow, expressive | 44-76 |
| Andante | walking pace | 56-108 |
| Moderato | moderate | 108-120 |
| Allegretto | moderately fast | 112-120 |
| Allegro | fast, bright | 120-156 |
| Vivace | lively and fast | 156-176 |
| Presto | very fast | 168-200 |

`accel.` means speed up. `rit.` or `rall.` means slow down. `a tempo` means return to the written tempo. `rubato` means free, push and pull.

## Dynamics and velocity

A dynamic mark sets a starting velocity. The table below is one program's playback choice (MuseScore, unmarked note = 80). Other programs and sample libraries differ. Treat each number as a starting value, then check it against the sample layer data with `scripts/sfz_layers.py` before you mix.

| Mark | Meaning | Velocity |
|---|---|---|
| ppp | as soft as possible | 16 |
| pp | very soft | 33 |
| p | soft | 49 |
| mp | moderately soft | 64 |
| mf | moderately loud | 80 |
| f | loud | 96 |
| ff | very loud | 112 |
| fff | as loud as possible | 126 |

`sfz` means a sudden strong accent. `fp` means loud, then soft at once. A hairpin means change level gradually. Crescendo means louder. Diminuendo means softer.

## Articulation and symbols

- Staccato: short, detached. Tenuto: full length, slight weight. Accent: louder attack. Marcato: strong, heavy accent.
- Fermata: hold longer than written. Breath mark: short break to breathe. Caesura: full stop, then go on.
- Tie: same pitch, lengths add, no new attack. Slur: different pitches, play legato.
- Trill: fast alternation with the note above. Mordent: one quick flick and back. Turn: above, main, below, main.

## Repeat and navigation

Repeat bars play the marked part twice. `D.C.` means go back to the start. `D.S.` means go back to the segno sign. Coda means jump to the coda sign. Fine means the end.
