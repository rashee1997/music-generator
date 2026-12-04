---
title: Orchestration compiler
summary: How a recipe becomes a declared arrangement, what the compiler emits, and what you still have to write.
tags: [orchestration, arrangement, recipe, lanes, density, compile, arrange]
load_when:
  - a piece needs a Hollywood-style arrangement instead of hand-written notes
  - choosing or adding an orchestration recipe
  - an arrangement JSON needs editing before arrange.py
---

# Orchestration

An arrangement is a declared artefact, not code. A **recipe** carries the orchestral decisions as data
(`references/data/presets/orchestration/<recipe>.json`); `scripts/orchestrate.py` compiles the recipe with a harmony
plan and a palette into an **arrangement JSON**; `scripts/arrange.py` expands that arrangement into the score's notes.
Sound still lives in presets and intent in the direction sheet; an arrangement holds only lanes, registers, sections,
patterns and events.

```
python scripts/orchestrate.py --recipe chase --title Chase --key Dm --bpm 132 \
    --harmony "Dm Dm Bb A" --palette "strings,taiko,brass" -o scores/chase_arrangement.json
python scripts/arrange.py scores/chase_arrangement.json -o scores/chase_score.json
```

`--bars-per-section` sets the length of each density section (default 8), `--seed` fixes the humanising jitter, and
`--palette` is a comma list of instrument names recorded in the arrangement for the sheet.

## The recipes

`chase`, `trailer_build`, `emotional_lift`, `dread`. A recipe is a JSON file with these keys, all read by the compiler:

| Key | Holds |
|---|---|
| `name`, `what`, `source` | what the recipe is, and where its practice comes from (a citation, or the words "starting value") |
| `pulse_bpm` | the tempo range the recipe is written for |
| `meter` | the bar the compiler writes when the arrangement names none |
| `lanes` | which function each lane plays, in words: `carrier`, `pulse`, `bed`, `answer`, `colour` |
| `density_map` | section name -> the lanes that play in it; the number of sections and their order come from this map |
| `register` | `bass`, `mid` and `lead` MIDI bands the tracks are placed in |
| `doubling` | what may be doubled and what never may (usually: never the lead in its own register) |
| `rest_rule` | which lane has to rest in a section |
| `hits` | how an impact is built (the engine's rule: click + body + sub + tail) |
| `idioms` | names from `references/data/presets/idioms/`, assigned to the lanes that have them |

A new recipe is a new JSON file: lanes, density map, register bands, doubling, rest rule, hits, idioms. No Python
change, and no second list of roles: `orchestrate.py` maps each lane to one role from `scripts/roles.py` (`carrier` ->
`ostinato`, `pulse` -> `drum`, `bed` -> `pad`, `answer` -> `counter`, `colour` -> `texture`).

## What the compiler emits

An arrangement with the keys `arrange.py` validates:

| Key | Emitted as |
|---|---|
| `title`, `bpm`, `ts`, `key`, `mode`, `seed`, `recipe` | the piece, the bar, the key and a repeatable seed |
| `score` | the keys copied to the score unchanged (`piece_type`, `space`, `mix_preset`) |
| `scale.pcs` | the pitch classes the `run` and `shift` helpers walk |
| `tracks` | a track per lane, with its role and register |
| `sections` | one per density-map entry: name, bar range, an energy from the map's order, and the chord plan |
| `events` | one pattern event per lane per section, scaled by the section's energy |
| `palette`, `lanes`, `idioms`, `doubling`, `rest_rule` | carried for the direction sheet, not for the render |

## What you still write

The compiler is a skeleton, and saying so is the point: it lays out lanes, sections and roles, and it writes a
placeholder dyad for a bed and a placeholder pulse for the drums. It does **not** parse chord symbols into voicings,
and it emits no `lines` (a tune) and no `runs` (a scale run that lands on a held note). Before `arrange.py`:

1. Write `voicings` (named note sets per chord) so patterns can read `@set[i]`, or write `lines` and `runs` directly.
2. Replace the placeholder `patterns` with the figure each lane actually plays, one variant per bar so a pattern never
   repeats a bar by accident.
3. Set each track's `role` and `lean` (how far ahead or behind the grid the player sits), and the section `energy`.
4. Keep the recipe's rules: one carrier per section; the answer speaks only in the carrier's rests; never double the
   lead in the same register; at least one part rests in every section.

Then check the result the way any score is checked: `python scripts/preflight_lint.py <score> <dir>`, then the render
and the structural rows (`feature.theme`, `feature.form`, `feature.palette`). An arrangement that reproduces the
recipe's lanes but not its contrast passes those rows and still sounds like a template: the density map and the
carrier's figure are what a listener hears.

## Where each decision belongs

| Decision | Home |
|---|---|
| Lanes, density map, register bands, doubling, rest rule, hits | the recipe JSON |
| Chord plan, sections, energy, the tune, figures, runs | the arrangement JSON |
| Instruments, family, bank, room, mix, effects | presets |
| Feel, purpose, hook, the bold choices | the direction sheet and `composer_brief.json` |
