---
title: Arranging for tension - the notes plan
summary: Write the pitches of every instrument per section in direction/notes.json, name the tension device, check that a tense section sounds tense, then build the score.
tags: [tension, dissonance, cluster, arrangement, orchestration, notes plan, vsco, articulation, thriller, adventure, danger]
load_when:
  - the brief asks for tension, danger, threat, peril, suspense, horror or a chase
  - an orchestral cue plays from an SFZ library (VSCO 2 CE, SSO)
  - a draft sounded consonant, polite or "like a hymn" where it should press
---

# Arranging for tension - the notes plan

A cue asked for "high tension" fails when every part is placed on the chord. The idiom and phrase tools write scale
degrees over a chord plan, so their output is consonant by construction. Tension is written as pitch relations a listener
reads as unresolved: a minor second, a minor ninth, a tritone, a cluster, a polychord, a symmetrical scale. The facts are
in `knowledgebase/genre-and-feel/tension-orchestration.md`; the device data is `references/data/presets/arranging/arranging.json`.

## 1. Order

1. `composer_brief.json` first (`compose-first.md`): the idea, the hook, the bold choices.
2. `python scripts/notes_plan.py devices` - the devices and what each instrument does with them.
3. Write `<project>/direction/notes.json` (format in the `scripts/notes_plan.py` docstring):
   * `sections` with `from_bar`, `to_bar`, `tension` 0-1, the `devices` that make each tense one tense, and a `why`;
   * `parts`, one per instrument, each with its `track` block (an SFZ instrument, humanize, spatial) and its `phrases`.
4. `python scripts/notes_plan.py check <project>` - ranges, articulations, copies, flat velocity, and the tension
   measure: in a section declared tense (tension >= `notes_plan.tense_threshold`) a share of its sounding time
   (`min_tense_frac`) must hold a minor second / major seventh / minor ninth or a tritone. A tense section written as
   triads FAILs here, before any render.
5. `python scripts/notes_plan.py build <project> --out <project>/scores/<score>.json` (`--into` keeps vocal and
   ambience tracks written elsewhere). The score carries `notes_plan_sections`.
6. Render with `pipeline.py`. Preflight runs `preflight.notes_plan` on every render.

## 2. What the declared tension changes downstream

* `harmony_fit.fit` leaves a semitone clash alone inside a tense section (`arranging.harmony_fit.keep_in_tension`).
* The `cochlear_roughness` row does not judge frames inside a tense section, and says how many it skipped; the
  `preflight.roughness_partials` forecast does not flag them. A calm section is still judged as before.
* Declaring a section tense is a claim the checker holds you to: it cannot be used to hide a muddy mix in a calm one.

## 3. Writing it well

* One device per section is enough if it is the right one; name it in `devices` and in the phrase that realises it.
* Put the clash where it is heard: a cluster in the middle register (around C4-C6), a minor ninth between a bass and a
  violin line, a tritone pedal under a moving line. A cluster spread over octaves softens to a colour.
* Stagger a cluster (`device` phrase with `stagger`) so tension grows without a beat.
* Keep a pulse under tension in an adventure or chase: an odd-grouping ostinato in low strings, transposed per repeat
  (`repeat` + `transpose`), never copied.
* Withhold resolution: no bass move to the tonic inside a tense section; end a tense cue on the device itself.
* Velocity is timbre on a velocity-layered library: the brassy layer of a VSCO horn sounds only when written loud.

## 4. Playing it from VSCO 2 CE

* Name the instrument, not a patch: `"sfz": {"library": "vsco2_ce", "instrument": "celli"}`. Each note's `art`
  (`sustain`, `sustain_soft`, `spiccato`, `staccato`, `pizz`, `tremolo`, `muted`, `marcato`, `roll`) picks its patch from
  the instrument's `articulations` map (`sfz_render.patch_for_art`); one part can move between techniques like a section.
* `sfz_libs.py get vsco2_ce --project <project>` fetches the patches and the default parts.
* The library preset's `play` block sets the playback defaults (crossfaded `auto_loop` for notes longer than their
  recording, a release floor, a repeated pitch releasing the previous voice, cubic reads). A track's own `sfz.play`
  overrides a key.
* Ranges in the instrument map are the sampled ranges; `notes_plan.py check` FAILs a pitch outside them.
* It is a chamber-sized library recorded in a room: double low strings at the octave and violins above D6 with flute or
  piccolo for weight, and leave its room alone (`part_profile` resolves it `recorded_wet`).
