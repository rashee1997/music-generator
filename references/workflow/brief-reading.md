---
title: Reading the brief
summary: Separating the mood from the way of playing it, the order the words are read in, and what to do when they disagree.
tags: [brief, mood, modifier, read, request, energy, direction]
load_when:
  - the start of any piece
  - a brief is vague or contradictory
  - the printed reading does not match what the user asked for
---

# Reading the brief (mood words, modifiers, numbers)

## Read the brief before you score it

**Refine first, score second.** The user's raw request is input, not the brief. Before any other work, distil it into a
refined, meaningful production brief — plain complete sentences naming the place/scene, the listener's position, what must
happen in time, what must never happen, the palette and the delivery — and write that into the direction sheet's `brief`,
the emotion arc's `brief` and `composer_brief.json`'s idea. Never paste vague, fragmentary or typo-ridden chat wording
verbatim into any sheet: a raw dump carries no checkable intent, hides the assumptions the agent made, and reads as a
copied prompt rather than a decision. Keep the user's intent faithfully (every later correction and listening fix
included), spell out words the raw text left vague, and state each assumption in the sheet or STATUS.md. If a raw word
cannot be refined without guessing, ask the user (AGENTS.md section 1, rule 6) instead of inventing quietly.

The brief is usually a phrase, not a preset name:

1. **A mood word sets the emotion.** `compose.py` knows its presets, their aliases and Pixabay's mood words, and
   reads `emotion`, `scene`, `style` and `notes`. `motivational` -> `hopeful` (76-98 BPM), `adventure` ->
   `adventure` (84-104, major/lydian, a journey rather than the `epic` trailer), slow reflective ->
   `dreamy`/`melancholy`.
2. **Modifier words change the arrangement, not the mood.** `slow / slower / ballad / chill / lazy` take the tempo
   to 0.85-0.90 and the energy down 0.12-0.15. `fast / uptempo / driving / frantic` take it to 1.05-1.20 and up
   0.10-0.18. `reverb / wet / spacious / distant` give a `large_hall` and a reverb return of 1.5; `dry / close /
   intimate` give `dry`. `sparse / minimal / bare` enter fewer layers; `dense / full / lush` enter more.
3. **Numbers beat words.** `energy` (0..1, where 0.5 is the mood's own midpoint) replaces the energy a word would
   set; `space` (`dry` ... `cathedral`) replaces the room; `tempo_scale` multiplies the tempo; `intensity` and `bpm`
   are absolute. The CLI has `--energy` and `--space`.
4. **No mood word is not "calm" any more.** With modifiers only, the modifiers choose the mood (slow + wet =
   `dreamy`); with nothing at all, `focused` (neutral, mid-tempo) is used. `meta.mood_notes` and `describe()` print
   the reading, so a wrong one is visible before the render.
5. **The mood beats the genre on tempo.** When their ranges overlap, use the overlap. When they do not ("calm
   house", "motivational corporate"), the mood wins 2:1 and a note says so; the genre still owns its groove,
   instruments and mix. A fusion plans its tempo as a hint (+-7 BPM) and no longer invents a `joyful` mood.

## A worked reading

| Brief | Mood | Modifiers | Numbers | What the sheet says |
|---|---|---|---|---|
| "motivational" | `hopeful` | none | none | major, 76-98 BPM, energy in the mood's band |
| "slow reverb mix" | `dreamy` (from the modifiers) | slow, wet | none | tempo x0.85-0.90, `large_hall`, reverb return 1.5 |
| "calm but corporate" | `calm` | none | none | the mood sets the energy, the genre sets groove and mix, a note names the tempo compromise |
| "adventure, 120 BPM, dry" | `adventure` | dry | `bpm: 120` | the number replaces the mood's tempo, the room is `dry`, the note no longer applies |

`compose.py --list` prints the moods, aliases, genres and arcs it recognises, so a word can be checked before the
brief is written rather than after the render.

## What the reading lands in

- `meta.mood_notes`: every compromise, in the words the report prints: no mood word recognised, a mood and genre
  whose tempo bands do not meet, a fusion whose cultures disagree, a modifier that overrode a word.
- `meta.emotion`, `meta.energy`, `meta.room`: the values actually used, after modifiers and numbers were applied.
- `meta.intent_notes`: what the intent vocabulary added or assumed when the brief named an emotion or a scene, so a
  later revision can see which words were read and which were inferred.
- `describe()`: the same reading on screen, before any audio exists. Read it out loud against the brief; if the two
  sentences disagree, the brief was read wrong and no mix fixes it.

## When the words disagree

- **A number against a word** ("slow, 140 BPM"): the number wins and a note says so. Ask which the user meant if the
  brief is the deliverable, because the note is the only place the conflict becomes visible.
- **A mood against a genre** ("calm trailer"): keep the mood's energy and the genre's structure, and say in the
  direction which one the piece follows where they part.
- **A culture against a modifier** ("celtic, dry, cathedral"): the room is the modifier's, the instruments and the
  soul rules are the culture's; the soul check does not read the room.
- **A scene against a mood** ("battle, hopeful"): the scene sets the structure and the arc, the mood sets the key and
  the energy band; a note records the pairing, and the direction says which one the piece serves.

## What is not the brief

The preset name, the user's reference track and the previous piece are context, not instructions. A brief that names
no mood is not permission to reuse the last one: `focused` is the honest default, and the note says it was chosen
because nothing was named.
