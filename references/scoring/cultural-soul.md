---
title: Cultural soul
summary: What the soul fields mean, where a culture's profile lives, how each check reads, and how to add or override one.
tags: [culture, soul, traditional, feel, phrase, rhythm, fusion, override]
load_when:
  - a piece uses a traditional idiom
  - adding or checking a culture's soul profile
  - soul_check reports a failure
---

# Cultural soul

The soul is the thing a listener recognises before they can name it: what the music is for, its rhythm, what the
phrase does and what the rest means. It is data: `scripts/soul.py` (built-in table),
`references/data/presets/soul/<culture>.json` and each project's `presets/soul/` (editable, one file per culture).
`scripts/soul_check.py` checks a score against it before release.

For the acoustic models, tuning, ranges and synthesis behind each tradition, use the file the knowledge base lists
for that culture: `knowledgebase/README.md`.

## A profile

```json
{"name": "afro_cuban",
 "feel": ["clave-locked groove", "call and response", "montuno"],
 "breath_beats": 0.25,
 "groove": "offbeat",
 "call_response": true,
 "ornament": false,
 "cadence": true,
 "tempo": [92, 126],
 "avoid_instruments": ["oud", "qanun"]}
```

`feel` is for the reader and the report, not a check. The rest are what `soul_check` reads. The shipped profiles in
`references/data/presets/soul/` cover `western`, `indian`, `tamil`, `carnatic`, `arabic`, `celtic`, `chinese`,
`japanese` and `west_african`, with `afro_cuban` alongside them; a culture not in that folder is added by a file, not
by a branch in code.

## What each check reads

| Field | Check | A failure means |
|---|---|---|
| `tempo` | score BPM inside the culture's band | the piece is the wrong speed for the idiom; move it into the band, or state why the brief needs the edge |
| `breath_beats` | longest phrase gap against the asked rest | phrases run together, so the culture's silence is missing; add the rest at phrase ends |
| `groove` (`offbeat`) | share of percussion hits off the beat | the groove sits on the grid; move the pattern's accents off the beat |
| `call_response` | overlap between the melody parts that answer each other | they play together instead of answering; give the answer the gap the lead leaves |
| `ornament` | share of melodic notes carrying a slide, grace or microtone | the line is plain; add ornaments where the idiom puts them, not uniformly |
| `cadence` | last melody note against the tonic | the piece does not resolve; end on the tonic or a cadence the culture allows |
| `avoid_instruments` | ids present in the score | an instrument of another culture is in the mix; replace it or drop the role |

`tempo` and `call_response` warn rather than fail when the piece is between cultures or the answer is close; the
message names the measured value so the next render can answer it.

## A fusion carries both souls

A fusion is checked against every culture it names and the report prints them joined (`carnatic + west_african`).
Where the cultures disagree the check warns instead of failing: non-overlapping tempo bands, a groove neither
culture asks for. `avoid_instruments` applies in both directions, so an instrument one culture excludes cannot be
borrowed from the other. When the two souls cannot be satisfied at once, the sheet's direction says which one wins
and why, and that reason is what the user reads.

## Overriding one culture for a project

Put `<project>/presets/soul/<culture>.json` beside the score. It replaces the skill's file of that name for that
project, so copy the shipped one and change only the field the brief disagrees with. Say in the sheet's direction
which field the brief overrides and which source the new value comes from; a value with no source is a starting
value, not a finding.

## Adding a culture

1. Research the soul: what the music is for, its rhythm, what the phrase does, what the rest means.
2. Write `references/data/presets/soul/<culture>.json` with the fields above, citing the knowledge base `id` the
   values come from.
3. Add its scales, tempo and instruments to `scripts/fusion.py` (CULTURES).
4. Run `soul_check.py` on a piece in that culture before release.

`references/scoring/world-music.md` is where the rhythm and phrasing of each tradition are described; the profile is
the part of that description a script can measure.
