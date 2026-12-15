---
title: Song form and arrangement energy
summary: Pop and hip-hop forms in bars, energy by section, and the rules for adding or dropping layers at each change.
tags: [song form, arrangement, pop, hiphop, edm, energy, sections, intro, chorus, drop]
load_when:
  - laying out a pop, hip-hop, or EDM piece in bars
  - deciding what enters or leaves at a section change
  - checking energy across a form
---

# Song form and arrangement energy

Length in seconds equals bars times 240 divided by BPM. At 118 BPM, 120 bars is about 4 minutes. At 140 BPM, 88 bars is about 2 minutes 31 seconds.

## Pop form

The bar counts for pop and hip-hop/trap forms are in `references/data/presets/production/production.json` under `song_forms_bars_starting_values`. Read the starting values from there.

| Section | Bars | Energy |
|---|---|---|
| Intro | 8 | low. One layer, the hook idea in soft form. |
| Verse | 16 | low to mid. Groove, bass, chords. |
| Pre-chorus | 8 | rising. Add one layer. Lift the drums. |
| Chorus | 16 | high. Full layers, hook on top. |
| Verse | 16 | back to low. Change one thing from the first verse. |
| Pre-chorus | 8 | rising again, one step higher than the first. |
| Chorus | 16 | high. |
| Bridge | 16 | a change: new interval, new texture, or a drop to one layer. |
| Chorus | 16 | highest. Add the top layer. |
| Outro | 8 | falling. Strip back to the intro idea. |

## Hip-hop and trap form

| Section | Bars | Energy |
|---|---|---|
| Intro | 8 | low. |
| Hook | 8 | high. The hook lands early. |
| Verse | 16 | mid. |
| Hook | 8 | high. |
| Verse | 16 | mid, one layer more than the first verse. |
| Hook | 8 | high. |
| Bridge | 8 | a break. Drop to one layer, or open wide. |
| Hook | 8 | highest. |
| Outro | 8 | falling. |

## EDM arc

| Section | Energy move |
|---|---|
| Intro | low. Kick enters first, then the groove. |
| Build | rise. Add layers in order. Open the filter. Raise the snare density. |
| Drop | peak. Full layers, hook on top, sidechain pumping. |
| Break | fall. Drop to pads or melody. One layer leaves at each step. |
| Build | rise again, one step higher than the first build. |
| Drop | peak, with a new top layer. |
| Outro | fall to the intro idea. |

## Arrangement rules

- Phrases come in groups of 4, 8, and 16 bars. Change something every 8 bars.
- Add or drop one layer at each new section. Two changes at once hide both.
- Put the hook inside the first 30 seconds for streaming. That is a delivery rule, not a taste rule. Check the brief before you obey it.
- Leave a 1-bar gap or a fill before the chorus lifts. The hole makes the lift read.
- Never let one 1-bar loop run for 3 minutes. Develop it, or leave it.
- Markers name the section turns. Tempo and meter points move with the section. See `references/scoring/form-edits.md` for whole-section edits.
- Energy is measured, not hoped for. The density map in the craft pass (`references/workflow/director-craft.md`) states the energy per section before the first note. `scripts/music_critique.py` checks the hook return, the peak, and the ending after the render.

## The 12-step path from idea to release

| Step | Do | Do not |
|---|---|---|
| 1. Idea, sketch | tempo, key, the one hook worth keeping. Voice memo, DAW template, metronome. | polish sounds before the idea exists |
| 2. Sound selection | a palette of 5-8 core sounds, a reference track | hours of preset scrolling, sounds fighting one range |
| 3. Drums, groove | pattern, swing, ghost notes, velocity | every hit at full velocity, rigid on the grid |
| 4. Bass | root movement, lock to the kick or answer it | kick and bass stacked at 50-100 Hz |
| 5. Chords, melody | key, a 4-chord loop, the hook rhythm | chords and lead in the same octave |
| 6. Arrangement | sections in 4, 8, 16 bars, what enters, what leaves | one 1-bar loop for 3 minutes |
| 7. Sound design | transitions, risers, ear candy, automation | design patches before the arrangement |
| 8. Recording | mic, room, gain. Peaks -12 to -6 dBFS at 24-bit | clipping the input, click in the vocal mic |
| 9. Editing | comp best takes, timing, tuning, clean noise | quantise the life out, edits without fades |
| 10. Mixing | balance, space, focus. Check in mono. | mix loud, judge in solo. EQ, compressor, reverb, delay as a reflex |
| 11. Mastering | tonal balance and loudness vs references | limit for loudness, true peak over -1 dBTP |
| 12. Release | date, distributor, artwork, ISRC codes | no lead time. Pitch to playlists 7+ days ahead. |

This path matches the workflow in `SKILL.md`. Where the two differ, `SKILL.md` and `AGENTS.md` win. This page is the plain-words version for a person who does not know the engine.
