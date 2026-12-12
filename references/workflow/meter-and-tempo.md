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

### Choosing the bar from what the brief asks the body to do

The bar is a bodily instruction before it is a notation. Read the brief for the motion it wants, then let the
meter carry it (`knowledgebase/musicology/rhythm-meter-and-world-traditions.md` section 1, `meter-idioms.md`):

| What the brief asks for | The bar that carries it | Why |
|---|---|---|
| a locked pulse, a march, a loop, a hit on the downbeat | 4/4 (or 3+3+2 inside it) | four equal beats let the pulse be the subject; 3+3+2 keeps a club/trailer grid odd inside |
| a pursuit, a chase, a forward fall | 7/8 (2+2+3 / 3+2+2) or 9/8 *aksak* (2+2+2+3) | the unequal groups lean forward at every bar line; the limp is the engine of the cue |
| a rocking or limping gait, a ritual | 6/8 (3+3), 12/8 (3+3+3+3) | two or four swaying threes; a 12/8 bell timeline is the West African anchor |
| one beat too many, a threat that will not settle | 5/4 (3+2 / 2+3), 5/8 | the extra beat never resolves into a square bar |
| a waltz, a memory, a turning phrase | 3/4 | the phrase turns every three beats |
| a wide compound sway felt in 4 or against 2 | 12/8 | the slow triple is the surface, the four is the pull |

Then check that the choice is a decision and not a default, in this order:

1. **Grouping, not just numerator.** 9/8 as `3+3+3` is compound triple; 9/8 as `2+2+2+3` is *aksak* and leans. Write the
grouping in the sheet's `why`, because the performance layer accents the groups (`meter.accent_at`). `4/4` written as
`3+3+2` is the same bar with a tresillo inside it — say which you meant.
2. **The phrase length against the bar.** A four-bar phrase in a 7/8 bar ends after 14 beats, not 16: the return of the
motif lands on a different part of the bar. That is the point of the odd bar; if it fights the hook, the bar is wrong.
3. **The bar against the tempo.** A fast 7/8 is a chase; a slow 7/8 is a limp. At the same BPM, a 6/8 bar is 3 quarter
beats, and tempo detection reads the dotted-quarter (so 134 BPM written 6/8 reads ~89). State the written pulse.
4. **A rejected 4/4 must say what lost.** "4/4 would square the limp and put the slam on the wrong group" is a reason;
"4/4 felt too ordinary" is not.

A default answer that is *not* 4/4 is not automatically better: a 7/8 that the material does not group is a 4/4 with a
missing beat and a wrong bar map. The test is whether the accents, the phrase turns and the harmonic rhythm all agree
with the grouping you wrote.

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

## The performance layer reads the plan

The humanizer is the place a bar line becomes a played accent. It reads the plan, not `ts`:

- **Metric accent** (`meter.accent_at`): the bar line is 1.0, an even bar's half 0.65, a compound bar's other group
starts 0.7 (a 9/8 bar breathes on 0, 1.5 and 3.0, not on a half that does not exist), an on-beat note 0.4, an eighth
0.15. Before this, a 9/8 bar was accented at `t % 4`, i.e. performed as a 4/4 bar with a beat missing.
- **Anticipation and bar breath** (`humanize_engine/track.py`): the strong point a note leans into, and the bar line a
last note lets go before, are the plan's bar lines at each note's own beat.
- **Reports and exports** (`pattern_audit`, `features_report`, notation, DAW session) read `meter.bar_map` / `median_bar`,
so a bar-block test measures that piece's bars.

A track may declare its own meter (`"meter": [6, 8]` on the track): it then plays its own cycle with no plan — that is
polymeter, below — while every other track reads the piece's plan. A score with no plan is still one `ts`, exactly as
before, and a score whose plan never changes renders bit-identically to the old path.

## Polymeter: different meters at once

Polymeter is two layers with different bar lengths realigning at their least common multiple
(`knowledgebase/musicology/rhythm-meter-and-world-traditions.md` section 1; `3/4` over `4/4` realigns every 12 beats).
It is a colour, and it has two failure modes: the layers drift so far that no downbeat is shared (the mix sounds like it
is biting itself), or they share a downbeat so often that nothing is felt. Use it deliberately:

1. **Keep one anchor.** One layer (bass, drum, or a written bell/timeline figure) keeps the piece's bar; the others
carry their own cycle against it. West African ensembles do exactly this: the polymeter is heard against one shared
timeline, not as independent downbeats (Agawu, cited in the KB). A piece with nobody on the downbeat has no floor.
2. **Choose cycles that re-align often enough to be heard as a pattern.** With the anchor in 9/8 (4.5 quarter beats),
a 6/8 layer (3.0) realigns every 9 beats = 2 bars; a 4/4 layer (4.0) every 36 beats = 8 bars. The 6/8 is a rub you
hear turn; the 4/4 is a slow phase. Both are valid; name which one the piece wants.
3. **Avoid the tight clash the brief warns about.** Two odd cycles with a long lcm (7/8 over 9/8 = 63 beats) put a
bar-line collision somewhere late and a near-miss everywhere else: it reads as sloppy rather than polymetric. If the
piece needs both, put one of them in a different section, or give the shorter one a rest where the collision lands.
4. **Agree harmonically where the cycles cross.** The layers can disagree rhythmically; they must not disagree about
the chord. A semitone clash is a written tension device (see the tension plan), not an accident of the phase.
5. **Write it, then measure it.** `notes_plan.py check` still measures declared tension; `listen.py` and the
`pattern`/`sync` rows see the result. A polymeter that the humanizer cannot hear (because every part ends up on the
same accented grid) is just two parts in one bar.

Worked shape (this repository's jaguar cue): a 4/4 stare/build, a 9/8 chase whose celli and basses keep a 4/4 pulse
(the anchor), violas in 6/8 against it (realigns every 2 bars), a 6/8 gallop bar as the turn into the climax, 4/4 for
the stop-time slams, 9/8 for the close and 6/8 for the dying pulse. Every part's `meter` is declared; the score's plan
is the piece's bar, not a hidden default.

## The row

`feature.meter` (tier 3, advisory) validates the plan and checks that the sheet's section windows start on a bar
line. A section that starts mid-bar is legal music but usually a mistake in a plan; it is reported, never fatal.

## Limits

A per-bar generator that was written before this module (an idiom or a pattern placed with `arrange.py`) still uses
its own bar length; the plan is authoritative for the bar map, the performance layer and the exports. A piece that
changes meter and also relies on such a generator should be checked with `arc_report.py` and `listen.py` before it is
called certified. Tuplets are durations this module computes, not a rhythmic generator: the notes still have to be
written. The accent law is a starting value for how strongly a group start is played, not a measurement of any one
ensemble.
