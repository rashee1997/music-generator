---
id: tension-orchestration
title: Writing tension for orchestra - dissonance devices, registers and idiomatic tension figures
domain: genre
status: partly-sourced
sources: [Persichetti - Twentieth-Century Harmony (1961) ch. 3 (seconds and clusters) and ch. 9 (polychords), Adler - The Study of Orchestration 3rd ed. (2002) ranges and string/brass techniques, Messiaen - Technique de mon langage musical (1944) modes of limited transposition, Plomp and Levelt (1965) Tonal consonance and critical bandwidth JASA 38 548-560, references/data/presets/sfzlib/vsco2_ce.json (sampled ranges measured here)]
used_by: [references/data/presets/arranging/arranging.json, scripts/notes_plan.py, references/workflow/arranging-for-tension.md]
updated: 2026-12-09
---

> **Not verified.** The books above are standard texts cited from the author's knowledge of them; they were not re-read in the session
> that wrote this file (web research was stopped). Interval spellings are textbook facts. Every threshold that a script
> uses is a **starting value** and is labelled so in `arranging.json`.

# Writing tension for orchestra

Tension in an orchestral cue is not a mood word. It is a small set of pitch relations and textures a listener's ear
reads as unresolved. A cue built from triads stays consonant however dark the orchestration, which is why a brief that
asks for "high tension" fails when every part is placed on the chord.

## 1. The intervals that carry it

| Interval | Semitones | Why it is tense |
|---|---|---|
| minor second | 1 | the two partials fall inside one critical band and beat (Plomp and Levelt 1965) |
| major seventh / minor ninth | 11 / 13 | the same pitch class relation as the minor second, displaced by an octave: a sharp but sustainable clash |
| tritone | 6 | divides the octave symmetrically, so it implies no root; it wants to move |

A sustained minor ninth between bass and treble is the strongest dissonance an orchestra can hold without sounding like
a wrong note. A minor second inside one register is stronger still and reads as a cluster or a grind.

## 2. Devices

| Device | Pitch content | Typical realisation |
|---|---|---|
| pedal | one held pitch under moving harmony | basses + celli, timpani roll |
| tritone pedal | root + tritone | celli root, violas tremolo on the tritone |
| semitone cluster | 3-5 adjacent semitones | divisi strings tremolo, muted brass, unvibrato woodwinds |
| staggered cluster | the cluster built one voice at a time | each voice enters pp and swells |
| minor-major seventh | 0 3 7 11 | the suspense chord of 1950s-60s thriller scoring |
| polychord | two major triads a tritone apart | low brass on one, horns/trumpets on the other |
| octatonic cell | from 0 1 3 4 6 7 9 10 | ostinati and runs that never cadence (Messiaen mode 2) |
| whole-tone drift | 0 2 4 6 8 10 | mystery and floating rather than threat |
| chromatic crawl | inner voices move by semitone against a fixed outer voice | violas and 2nd violins under held 1st violins |
| odd-grouping ostinato | a 5- or 7-note cell repeated in a 4- or 6-beat bar | its accent drifts across the barline |

## 3. Register

* A cluster is harshest in the middle register (roughly C4-C6) where partials are dense and inside one critical band;
  in the bass register it turns to mud, in the extreme treble to a whistle.
* Strings in high tremolo (above A5) and low brass in close position are the two most-used tension colours.
* Horns: the brassy timbre only comes from a loud attack; in a velocity-layered library that means a high written
  velocity (VSCO 2 CE horn: 8 layers, the top one above v 95, measured from its .sfz).
* A solo double bass is thin; weight comes from doubling the celli an octave up or from low brass.

## 4. What resolves tension (so it can be withheld)

A bass that moves to the tonic, a cluster that collapses to one pitch, a dominant that goes to its tonic, a pulse that
stops. A tense section keeps these back; an ending that should stay unresolved ends on the device itself.
