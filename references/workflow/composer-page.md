---
title: The composer's page
summary: The one page to read before writing music here - the order of the work, what makes a piece worth hearing, and where to look up the rest by section instead of reading everything first.
tags: [compose, craft, tune, hook, harmony, rhythm, form, orchestration, contrast, ending, generic, reading]
load_when:
  - the start of any piece, before the first note
  - the co-pilot is asked to compose or arrange
  - the person says the piece sounds generic, flat or like every other cue
---

# The composer's page

Read this page whole before writing music. Everything else in the skill is looked up by section when a step needs it
(`python scripts/find_references.py "<what you need>" --top 5`, or `read_rules` in the co-pilot): the rules and the
checklist protect the render, and this page is about the music.

## 1. The order of the work

1. **Ask, plan, get a yes.** The person says what the piece is for and how it should feel; you ask what is missing in
   everyday words and write a plan they approve (`references/workflow/intake.md`, `scripts/plan_gate.py`). Nothing
   below starts before their yes or their words asking to skip it.
2. **One idea.** One sentence about what happens in the piece, and the one musical decision you would defend
   (`direction/composer_brief.json`).
3. **The tune, the bass and the chords first.** Then play them as a piano sketch (`scripts/sketch.py`) and ask the
   person: "Is this the tune?" A changed tune costs minutes now and the whole arrangement later.
4. **Then the arrangement:** who plays what, where the piece gets bigger and smaller, the room and the effects.
5. **Then the checks:** the preflight, the render, the gates, and the musical critique (`scripts/music_critique.py`),
   which reads the questions on this page from the score.
6. **Then the person's ears:** the listening questions (`references/workflow/self-check.md`, "Ask the person"), and
   what they liked into their taste file (`scripts/taste.py`).

## 2. What a listener should notice in the first ten seconds

If you cannot say what the listener notices first, you are not ready to write. A piece is remembered by one thing: a
tune, a rhythm, a sound, a silence. Decide which, and put it where it cannot be missed: early, in the clear, played
by the instrument that does it best. Everything else in the first ten seconds sets it up or stays out of its way.

## 3. The tune

- **Short idea, said twice, then changed.** Three to six notes with one feature (a leap, a rhythm, a repeated note
  that breaks away). Repeat it before you develop it.
- **Phrases that breathe and land.** Question and answer: the first phrase ends open, the second at home. Leave a gap
  at the end of each phrase.
- **One peak.** The highest note comes once or twice, past the middle; the loudest moment of the arrangement goes
  with it.
- **Every return changed.** Higher, lower, longer, a new ending, another instrument, new chords under it. An exact
  copy is a loop, not a return.

`references/scoring/melody-writing.md` has the method; `references/scoring/song-form-and-lyrics.md` sets words.

## 4. Harmony

- **Chords move to go somewhere.** A progression has a direction: away from home, the furthest point, the way back.
  Plan where the furthest point is (usually with the tune's peak).
- **The bass is a second tune.** It moves against the melody (down when the tune climbs, holding when the tune runs)
  and chooses the chord's colour: the same chord over another bass note is another feeling.
- **Colour comes from one surprise, not from many.** One borrowed chord at the right moment (a minor chord in a major
  piece, a chord from the next key just before the change) says more than a progression of unusual chords.
- **A pedal is a decision.** One note held under a whole piece is a choice to write down, not a default.

Chord function is in `references/scoring/harmonic-function.md`; tension devices are in
`references/workflow/arranging-for-tension.md`.

## 5. Rhythm and pulse

- **Choose the bar from what the body should do:** a chase leans forward in 7/8, a ritual sways in 6/8, a march or a
  dance groove is honest in 4/4 (`scripts/meter.py --suggest`).
- **One part keeps time and the others play against it.** If everything plays on the beat the piece is stiff; if
  nothing does it is lost.
- **Silence is rhythm.** A bar of rest before the return is often the strongest beat in the piece.

## 6. Form and contrast

- **Each section changes something:** the register, who plays the tune, the rhythm, the density, the chords. A
  section that keeps three quarters of the last section's notes with the same players sounds like the same section
  (`critique.sections`).
- **Plan the energy as a line**, not a staircase that only goes up: build, release, build higher. The listener needs
  a quieter moment to feel the big one.
- **Endings are composed.** Decide early: land at home, fade with the tune's idea, stop on a hit, or leave it open on
  purpose. The last note is the one people remember second.

## 7. Orchestration

- **Each instrument where it sounds best**, not just where it can play. A flute low is breathy and weak, high is
  bright; a cello's top string sings.
- **One lead at a time.** Two instruments carrying the tune in the same register fight; give the second an answer in
  the gaps instead (a counter part, a call and response).
- **Space between parts.** Wide gaps low (a low chord in close position is mud), closer gaps high.
- **Fewer, played well.** Two instruments played with care beat six filling a count. The number of parts is a
  decision for this piece, written down with a why.

## 8. Culture and idiom

A tradition is more than its scale. A raga has its way up and way down, its resting notes and its ornaments
(`references/data/presets/ragas/`, `scripts/raga.py`); a kuthu has its 6/8 thavil lean; a maqam has its quarter-tones.
Use the tradition's own instruments and figures (`references/data/presets/idioms/tamil_*.json`), and mark what still
needs a musician's check. Never put a neighbour's scale in place of the one asked for.

## 9. What makes a piece generic

- A pad, a piano arpeggio and a drum loop with no tune.
- Every section the same length, the same density, getting louder.
- A tune that never comes back, or comes back the same every time.
- The peak in the first bar.
- An ending that stops because the notes ran out.
- The same choices as the last ten cues for this brief: write the generic version in the composer brief and do
  something else on purpose.

Bold or safe is the person's call (the plan's `experiment`): with "safe", familiar choices done well are the right
answer; with "balanced" or "bold", prefer the more distinctive choice when both serve the piece, and say what you
rejected.

## 10. Where to look things up

| When you need | Read |
| --- | --- |
| the questions and the plan | `references/workflow/intake.md` |
| the brief, hook and development tools | `references/workflow/compose-first.md`, `references/scoring/thematic-development.md` |
| a tune or a song | `references/scoring/melody-writing.md`, `references/scoring/song-form-and-lyrics.md` |
| harmony and tension | `references/scoring/harmonic-function.md`, `references/workflow/arranging-for-tension.md` |
| form, hook, edits | `references/scoring/form-and-hook.md`, `references/scoring/form-edits.md` |
| instruments and parts | `references/workflow/orchestration.md` |
| a culture | `knowledgebase/cultures/` (Tamil: `tamil.md`), the raga files |
| what to change after a render | `references/workflow/music-direction-revision.md` section 6 |
| the rules and the gates | `AGENTS.md` section 1, `CHECKLIST.md` by phase |
