---
title: Thematic development
summary: How a motif becomes a piece - statement, sequence, fragmentation, liquidation and return - with the transformations the engine implements and the measurement that says whether the theme developed.
tags: [theme, motif, development, form, composition]
load_when:
  - a piece has a hook but sounds like one cell repeated
  - a brief asks for a theme that grows, returns or pays off
  - melody.variety or feature.theme flags a figure that does not develop
---

# Thematic development

A motif is not a theme because it is memorable; it is a theme because it is *used*. The engine already wrote motifs
(`theory.make_phrase`, `theory.vary_phrase`) and already measured whether the figure varied (`melody.variety`:
interval entropy, range, identical-bar share). What it could not do was develop one: `vary_phrase` offered
transpose, invert and displace, and no plan said where the material should return or how it should have changed.

## The vocabulary (`scripts/motivic.py`)

| Transform | Operation | What it is for |
|---|---|---|
| `statement` | the motif as written | the home the listener leaves |
| `transpose` | same intervals and rhythm, moved by semitones or scale degrees | sequence, new key, brighter register |
| `invert` | contour mirrored around an axis | the strongest "same but different" return |
| `retrograde` | the phrase backwards in time | a closing gesture or a bridge |
| `augment` | durations multiplied (usually 2) | a climax or coda: the theme, slowed, now large |
| `diminish` | durations multiplied by < 1 (usually 0.5) | rising tension, transition, anxious middle |
| `fragment` | one window of the phrase, edges trimmed | liquidation: keep the head, lose the tail |
| `sequence` | repeated at a fixed time and pitch step | the engine of a build: two or three entries |
| `expand` / `contract` | intervals stretched or pulled toward the first note, rhythm unchanged | open the theme out at an arrival / compress before a drop |
| `displace` | same pitches and rhythm, moved inside the bar | development without new material |

Every transform is exact and deterministic: the same motif and the same arguments give the same notes. A plan is
JSON (`references/data/presets/development/plans.json`) and the vocabulary with its craft notes is
`references/data/presets/development/transforms.json`.

## A plan, not a mood

```python
from motivic import develop
notes, events = develop(motif, name='classical_arc', bb=4, key=key)
```

`classical_arc` states, sequences twice down a degree, fragments to the head, augments the fragment and returns
inverted. `build_and_payoff` sequences upward into a fragment riser and closes in augmentation. `song_hook` is the
verse/chorus shape; `loop_development` stays inside a game loop. The events list records which transform landed
where, so the plan can be reported in `STATUS.md` instead of remembered.

## The measurement

`motivic.economy(notes, bar_beats, motif_bars)` takes the opening window as the motif and classifies every later
window as **exact**, **transformed** (inversion, retrograde, augmentation) or **new**. A two-note motif cannot be said
to be inverted - a single interval is its own inversion - so the transform variants require at least two intervals.

The rows (`feature.theme` in the gate, tier 3, advisory):

- the motif never returns: the figure has no home;
- every return is an exact copy: vary one;
- nearly every bar restates the motif: develop it, do not repeat it;
- less than a fifth of the returns are transformed.

These are starting values, not a verdict on taste. A through-composed cue legitimately has no return; a loop
legitimately repeats. The point is that the piece now *says* which it is, and the notes are checked against it.

## Sources and limits

Schoenberg, *Fundamentals of Musical Composition* (statement, sequence, liquidation, development); Schoenberg,
*The Musical Idea*. The claim that varied returns are what make a theme feel necessary is the expectation literature
(Meyer, *Emotion and Meaning in Music*; Huron, *Sweet Anticipation*), summarised in `docs/PSYCHOACOUSTICS.md`.

The transforms are exact, so they cannot tell whether an inversion is *good*; the economy numbers are not calibrated
on a corpus; and no plan can rescue a motif that is not worth developing. Nothing here was auditioned by the module
that measures it.
