---
id: meter-idioms
title: Meters by idiom and by feeling - bars to weigh before the first note, with their groupings
domain: genre
status: partly-sourced
sources: [clayton_time_in_indian_music_2000, london_hearing_in_time_2004, rice_may_it_fill_your_soul_1994]
used_by: [scripts/meter.py, references/data/presets/meter/idioms.json, references/workflow/music-direction.md, AGENTS.md]
updated: 2026-12-02
---

> **Partly sourced; not verified by listening.** The groupings that cite a knowledge-base file are copied from it (itself `unverified`); the rest are
> common practice written as starting values. `references/data/presets/meter/idioms.json` marks each entry `cited` or `starting value`.

# Meters by idiom and by feeling

A piece falls into 4/4 when nobody chooses. The cure is a procedure, not a ban: **weigh three bars, write down why two lost.**

1. Run `python scripts/meter.py --suggest "<the brief>"`. It lists bars by the brief's own words (chase, lullaby, tala, aksak, groove) and never fewer than three distinct meters.
2. Pick one. Write it in the sheet's `meter.plan` with a `why` that names what the bar does to this brief (the limp, the sway, the lean, the breath).
3. Under `meter.considered` list two others with `rejected_because`. A 4/4 piece says so with its reason (a groove, a march, a loop, a hit that must land on the downbeat) and still lists two.
4. A change of bar is a `meter_plan` placed at a section turn; a metric modulation names the old and the new pulse.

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
