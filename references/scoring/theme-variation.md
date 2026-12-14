---
title: Theme variation
summary: How the returns of a tune and its parts are varied instead of copied - the measured copy share of the shipped scores, the techniques composers use, the plan answer that sets how much, and the variation.repeats gate row.
tags: [theme, variation, repetition, returns, ostinato, composition]
load_when:
  - a tune or a part repeats earlier bars exactly
  - variation.repeats or feature.theme flags a loop
  - the person asks for the tune to come back the same or different
---

# Theme variation: a return is not a copy

`scripts/variation.py` rewrites the bars that repeat an earlier bar exactly, part by part, so a tune that comes back
sounds like the same tune played again by people, not a loop pasted in. `motivic.py` develops a motif into new
material; this page is about the returns that are already in the score.

## What was measured

December 2026, the 30 full-length scores in `projects/` (100 bars or more; stubs and duplicates left out). A bar is
an exact copy when its onsets, pitches and lengths (velocity ignored) match an earlier bar of the same part.

| | median | middle half |
|---|---|---|
| all parts | 52% of bars copied | 19% to 61% |
| the tune (melody, lead, vocal, counter-line) | 24% | 9.5% to 43.5% |

21 of the 30 pieces copy 40% or more of all their bars. Ostinatos, basses and drum loops carry most of it; the
worst tunes copy over half their bars (one chase cue 61%, one temple cue 54%).

## What composers do with a return

- **Keep it the first time, change it later.** A basic idea and its varied repetition make Caplin's presentation
  phrase (Open Music Theory, "The sentence"); exact repetition first makes a tune familiar and easy to sing along to
  (Margulis, *On Repeat*, 2014; Huron: over 90% of the music a listener hears is music they heard before). So the
  engine keeps the first return of each bar and varies the later ones, phrase ends first.
- **Change one detail, keep the contour.** Melodic alteration keeps the shape and rhythm that make the tune
  recognisable and changes one thing: a passing or neighbour note, one interval, a new rhythm, a new last note
  (Hutchinson, *Music Theory for the 21st-Century Classroom* 11.2; Schoenberg, *Fundamentals of Musical
  Composition*, on developing variation; University of Minnesota, "Composing a Theme and Variations").
- **Vary the accompaniment as well as the tune.** An ostinato that changes one detail is heard as a longer cycle;
  one that never changes "runs dead quite quickly" (Hoffmann, "Structuring Ostinatos"). Chords are spread another
  way or thinned (Felts, *Reharmonization Techniques*, on voicing before substitution); a bass walks into the next
  bar; drums fill at a phrase end and add ghost notes (the groove presets).
- **Games and loops need it most.** Players notice an exact loop and mute the music (Berndt, Dachselt and Groh,
  Audio Mostly 2012, citing Collins): structural, sequential and performative variance are the remedies.

## The engine

| part | techniques, in order of preference |
|---|---|
| tune and counter-lines | passing note, neighbour note, new rhythm, one note moved, new last note at a phrase end |
| chords, pads | another spread of the same chord, one note left out |
| arpeggios, ostinatos | the pattern runs backwards, an octave within the part's range |
| bass | a walk into the next bar, a passing note, a new rhythm, an octave |
| drums | a fill at a phrase end, a ghost hit, one hit left out |
| any, at "changes a lot" | the stress moves to another beat (a touch on top: it is not counted as a change) |

A variation must be new: a varied bar that matches another bar of the part is still a copy, so the engine tries
single techniques, then two in a row, until the bar is new. A changed line is landed on the harmony under it by
`harmony_fit.fit`; new pitches stay inside the part's own range; a sung bar (`syl`) only gets changes that keep its
note count. Colour parts (drones, textures, effects, ambience) and the parts that repeat by design (the brief's
`copy_ok`, `direction/variation.json` `keep_exact`) are left alone.

## How much: the person's answer

The plan asks in everyday words when the tune comes back (`plan.returns`, `references/workflow/intake.md`):

| answer | tune copies at most | other parts at most | first return kept |
|---|---|---|---|
| the same each time | all | all | yes |
| a little different each time (default; `experiment: safe` or `balanced`) | 25% | 50% | yes |
| changes a lot each time (`experiment: bold`) | 10% | 30% | no |

`direction/variation.json` (schema `references/schemas/variation.schema.json`, scaffolded by `setup_project.py`,
editable in the mixer's documents) can set the level, per-part levels and techniques, `keep_exact`, `protect_bars`
and a `seed`. The numbers are in `references/data/presets/variation/variation.json`; every one is a starting value.

```bash
python scripts/variation.py measure <score> --project <dir>      # every part's copy share and the gate row
python scripts/variation.py vary <score> --project <dir> --dry-run
python scripts/variation.py vary <score> --project <dir> -o <dir>/scores/<title>_score.json
python scripts/variation.py check <dir>                          # direction/variation.json against its schema
```

`vary` writes `reports/variation.json`: every changed bar, which bar it copied and the change, in everyday words.

## Gate row

`variation.repeats` (tier 2): the tune's copy share against the plan. FAIL above `figure_fail_share` (0.5), WARN
above `figure_warn_share` (0.35); other parts above `part_warn_share` (0.6) are named. PASS when the person asked for
"the same each time" or the tune is kept exact by design. Ambient, dance and game-loop profiles relax it; effects-only
skips it.
