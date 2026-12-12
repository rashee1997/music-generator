---
id: meter-idioms
title: Meters by idiom and by feeling - bars to weigh before the first note, with their groupings
domain: genre
status: partly-sourced
sources: [clayton_time_in_indian_music_2000, london_hearing_in_time_2004, rice_may_it_fill_your_soul_1994]
used_by: [scripts/meter.py, references/data/presets/meter/idioms.json, references/workflow/music-direction.md, references/workflow/meter-and-tempo.md, AGENTS.md]
updated: 2026-12-12
---

> **Partly sourced; not verified by listening.** The groupings that cite a knowledge-base file are copied from it (itself `unverified`); the rest are
> common practice written as starting values. `references/data/presets/meter/idioms.json` marks each entry `cited` or `starting value`.

# Meters by idiom and by feeling

A piece falls into 4/4 when nobody chooses. The cure is a procedure, not a ban: **weigh three bars, write down why two lost.**

1. Run `python scripts/meter.py --suggest "<the brief>"`. It lists bars by the brief's own words (chase, lullaby, tala, aksak, groove) and never fewer than three distinct meters.
2. Pick one. Write it in the sheet's `meter.plan` with a `why` that names what the bar does to this brief (the limp, the sway, the lean, the breath).
3. Under `meter.considered` list two others with `rejected_because`. A 4/4 piece says so with its reason (a groove, a march, a loop, a hit that must land on the downbeat) and still lists two.
4. A change of bar is a `meter_plan` placed at a section turn; a metric modulation names the old and the new pulse.

## How to choose, instead of inheriting 4/4

Four questions, in this order. The first one that has an answer decides the bar; the rest test it.

1. **What does the brief ask the body to do?** The bar is a gait before it is a notation. A body that walks even
   hears 4/4; a body that *leans* (a chase, a Balkan dance, a limp) hears an additive bar. This is the divisive vs
   additive distinction: 4/4 and 6/8 divide equally (2+2, 3+3), while 5/8, 7/8 and aksak 9/8 sum unequal pulses and
   therefore fall forward (`knowledgebase/musicology/rhythm-meter-and-world-traditions.md` §1).
2. **Is the pulse the subject, or is the phrase?** If the cue *is* the pulse (a groove, a march, a loop, a club cue,
   a hit that must land on the downbeat), 4/4 is the honest answer and 3+3+2 inside it keeps the grid from being
   square. If the phrase is the subject (a theme that breathes, a scene that turns), a bar that turns with it — 3/4,
   6/8, 5/4 — is doing work 4/4 cannot.
3. **How long is the phrase against the bar?** A four-bar phrase in 7/8 ends after 14 beats, not 16, so the return of
   the motif lands on a different part of the bar. That is the point of an odd bar and the reason it can fight a hook;
   if the hook needs the square return, the odd bar is the wrong choice, not the hook.
4. **Can it be played and heard at this tempo?** A fast 7/8 is a chase; a slow 7/8 is a limp. 6/8 at 134 written BPM is
   3 quarter beats per bar, and a beat tracker reads the dotted-quarter (about 89). Write the pulse you mean and check
   that the accents you wrote land on the groups the meter implies.

### Grouping is part of the choice

A numerator without a grouping is half a decision:

| Written | Grouped | Feels |
|---|---|---|
| 9/8 | 3+3+3 | Western compound triple: a wide, slow three-beat sway |
| 9/8 | 2+2+2+3 | Turkish/Balkan *aksak*: a limp that lands late |
| 8/8 | 3+3+2 | tresillo drive: a square bar re-grouped, common in modern cinematic percussion |
| 7/8 | 2+2+3 vs 3+2+2 | Rachenitsa falls forward; Lesnoto turns early — same numerator, different gait |
| 5/4 | 3+2 vs 2+3 | the extra beat sits before or after the strong pair |
| 4/4 | 4 vs 3+3+2 | even pulse vs clave/tresillo grid under the same bar |

The grouping is what the performance layer accents (`scripts/meter.py` `accent_at`): a 9/8 bar is accented at 0, 1.5
and 3.0 quarter beats when grouped 3+3+3, not at a half that does not exist. Writing 9/8 and leaving the grouping
unstated is how a compound bar gets performed as a broken 4/4.

### Changes of meter

A change is a plan, not an accident: place it at a section turn (the air changes, the chase starts, the ritual
begins) and say what the new bar does that the old one could not. A metric modulation (the old dotted quarter becomes
the new beat) is a way to change tempo and bar together; `scripts/meter.py` `metric_modulation` computes the new pulse.
A change mid-phrase is a cut: legal, but it has to be the point.

### Polymeter

Simultaneous layers with different bar lengths realign at their least common multiple (3/4 over 4/4 every 12 beats;
`knowledgebase/musicology/rhythm-meter-and-world-traditions.md` §1). Two consequences decide whether it is music or
mush:

- **It needs an anchor.** West African ensembles that sound polymetric are usually anchored to one shared timeline
  (a bell pattern) rather than independent downbeats (Agawu, in the KB). Keep one part on the piece's bar.
- **The lcm decides what is heard.** Short lcm = a rub you hear turn (6/8 against 9/8, every 9 beats). Long lcm = a
  slow phase (4/4 against 9/8, every 36 beats) or, for two odd cycles (7/8 against 9/8, 63 beats), a near-miss that
  reads as an error. Choose the re-alignment rate on purpose and write it down.

In a score, the anchor keeps the piece's `meter_plan` and a polymetric part declares its own `"meter": [num, den]`.
See `references/workflow/meter-and-tempo.md` "Polymeter".

## What each bar does

| Bar | Grouping | Does | Idioms in this repository |
|---|---|---|---|
| 3/4 | 3 | the phrase turns every three beats | waltz, lullaby, carousel, a memory |
| 6/8 | 3+3 | two groups of three: a rocking or limping gait | jig, barcarolle, Tisra under a Kuthu, Gulf and Gnawa swing |
| 5/4 | 3+2 or 2+3 | one beat too many; will not settle | a threat, a limp; Khanda Chapu (5 beats, 2+3) |
| 7/8 | 2+2+3 or 3+2+2 | forward-falling asymmetry | Rachenitsa (2+2+3), Lesnoto (3+2+2), Misra Chapu (3+2+2) |
| 12/8 | 3+3+3+3 | a wide compound sway, felt in 4 or against 2 | West African bell timeline, Ji-uchi, Iraqi Chobi |
| 16 matras | 4+4+4+4 | a cycle with a sam and a khali | Teentaal (`knowledgebase/cultures/pan-indian.md`) |
| 4/4 | 4 or 3+3+2 | the pulse is the subject | club, march, loop, trailer hit; a 3+3+2 grid keeps it odd inside |

Where the detail lives: `knowledgebase/cultures/world-other.md` section 4.2 (aksak), `knowledgebase/cultures/indian-film-fusion.md` (chapu talas),
`knowledgebase/cultures/pan-indian.md` (Teentaal), `knowledgebase/cultures/african.md` (the 12/8 bell), `knowledgebase/cultures/arabic.md` (Gulf and Maghreb compound swing).

## Honest limits

- The report reads the sheet and the score; it cannot hear whether an odd bar feels natural. A 7/8 written as 4/4 with a missing beat is wrong in the bar map and the export.
- Odd groupings (2+2+3) are accent plans inside one bar: the score's `ts` (or `meter_plan`) sets the bar, the pattern sets where the accents fall.
