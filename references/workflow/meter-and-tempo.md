---
title: Meter plans, metric modulation and tuplets
summary: Time signatures that change inside a piece - the validated meter_plan, the beat-to-bar map every module shares, metric modulation and tuplet durations.
tags: [meter, tempo, rhythm, time-signature, tuplet]
load_when:
  - the form changes meter (a 7/8 section into 4/4, a waltz into a chorus)
  - a score needs a bar map that is not one time signature
  - a brief asks for odd meter, metric modulation or tuplets
---

# Meter plans, metric modulation and tuplets

A score named one `ts`, so a bar was one length from the first note to the last. Real forms change meter. This module
makes that a validated plan and one shared bar map, instead of each script dividing by four.

## 4/4 is a choice, not a default

A score's `ts` defaults to 4/4 because a bar needs a length, not because the piece asked for four beats. Before the
first note, the direction sheet's `meter` block says which bars the piece is in and why:

```json
"meter": {"plan": "4/4 statement, 7/8 chase from bar 9, 4/4 return",
          "why": "the chase is a 2+2+3 limp; the return has to feel square again"}
```

Use 4/4 when the pulse is the subject (a groove, a march, a loop, a four-on-the-floor cue). For breath, a folk
idiom, a limp, a ritual or a chase, another bar is usually the point; the table of what each one does is in
`references/workflow/music-direction-fields.md` section 2.14. Two rules keep it musical:

- **Change at a section turn.** A meter change mid-phrase is a cut, not a modulation; if the phrase is built to be
  cut, say so in `why`.
- **Do not fake a bar.** A 7/8 written as a 4/4 bar with a missing beat plays, but the bar map, the notation export and
  every section window are then wrong. Write the plan and let `bar_map` own the arithmetic.

Write the choice as a procedure, not a habit: run `python scripts/meter.py --suggest "<the brief>"`, pick one, and list two bars you rejected under `meter.considered`
with `rejected_because` (a 4/4 piece does the same). `feature.meter` warns on a 4/4 with no recorded decision. Idioms and groupings:
`knowledgebase/genre-and-feel/meter-idioms.md`.

The score carries the machine-readable form (`meter_plan`); the sheet carries the reason. A score without a plan
behaves exactly as before.

## The plan

```json
"meter_plan": [
  {"at_beat": 0,  "num": 4, "den": 4},
  {"at_beat": 32, "num": 7, "den": 8},
  {"at_beat": 60, "num": 4, "den": 4}
]
```

`at_beat` is a beat count on the score's own clock, the same clock `tempo_points` uses. A plan must:

- start at beat 0;
- be strictly increasing;
- use a denominator the engine can divide (2, 4, 8, 16).

`validate_plan` refuses anything else with the entry that cannot be played. A score with no plan behaves exactly as
before: its `ts` is a one-entry plan, so every existing piece measures the same.

## The map

`bar_map(score, total_beats=None)` returns every bar with `index`, `start_beat`, `end_beat`, `beats`, `num`, `den`.
`bar_at(score, beat)` finds the bar containing a beat. A 3/8 bar is 1.5 quarter-note beats; a 7/8 bar is 3.5.

Use it instead of `beat // bb` anywhere a bar boundary matters: notation export, section windows, the adaptive
manifest and any report that names a bar.

## Arithmetic

- `metric_modulation(bpm, ratio=(3, 2))`: the new pulse after a modulation, e.g. 120 at a 3:2 ratio becomes 180.
- `tuplet(beats, n=3, in_the_time_of=2)`: one note of an n-tuplet; a triplet in one beat is 2/3 of a beat.

## The row

`feature.meter` (tier 3, advisory) validates the plan and checks that the sheet's section windows start on a bar
line. A section that starts mid-bar is legal music but usually a mistake in a plan; it is reported, never fatal.

## Limits

The renderer still uses the score's `ts` for its per-bar loops in the places that were written before this module;
the plan is authoritative for the bar map and the exports that use it. A piece that changes meter and also relies on
a per-bar generator should be checked with `arc_report.py` and `listen.py` before it is called certified. Tuplets are
durations this module computes, not a rhythmic generator: the notes still have to be written.
