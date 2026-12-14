---
title: Writing a melody
summary: How to write a tune a listener can hum - the idea, its shape, phrases and where they rest, one peak, how it returns changed, and how it sits on the bass and chords.
tags: [melody, tune, hook, motif, phrase, contour, peak, cadence, question, answer, sequence, singable]
load_when:
  - before writing the notes of a tune, a hook or a vocal line
  - critique.hook, critique.peak or critique.cadence warns
  - the person says the tune is boring, forgettable or wandering
---

# Writing a melody

A melody is what a listener walks away humming. Everything else in the arrangement exists to carry it, frame it or
answer it, and no amount of orchestration rescues a tune nobody can remember. `scripts/music_critique.py` reads a draft
for the faults below; this page is how to avoid them while writing.

## 1. Start from one short idea

Write a cell of three to six notes with one clear feature: a leap and a fall back, a repeated note that breaks away, a
rhythm the ear can tap. Sing it, or play it on the sketch piano (`scripts/sketch.py`). If it does not stick after two
hearings, write another; the cell is the cheapest thing in the piece to replace.

- **Rhythm first.** A memorable rhythm with plain notes beats clever notes on an even rhythm. Mix one long note with a
  few short ones; avoid a cell where every note has the same length.
- **One leap, then steps.** A leap of a fourth or more is the cell's event. Follow it with steps the other way, which is
  how the ear expects a leap to be answered.
- **Repeat to be remembered.** Say the idea at least twice before changing it. Novelty that never repeats is heard as
  noise (`critique.hook` warns when the opening idea never returns).

## 2. Build phrases from the idea: question and answer

Two-bar ideas pair into four-bar phrases, and phrases into eight-bar periods:

| Shape | What it does | How to write it |
| --- | --- | --- |
| Question and answer | the first phrase ends open, the second at home | end phrase 1 on the 2nd or 5th note of the key, phrase 2 on the 1st |
| Sentence | idea, idea again, then a longer run to the end | bars 1-2 idea, 3-4 the idea changed, 5-8 one longer line that cadences |
| Sequence | the idea repeated a step higher or lower | keep the shape, move the start note by a step; stop after three |
| Call and response | the tune calls, another part answers | leave a gap at the end of each call for the answer (a counter part) |

Let phrases breathe: a rest or a long note at the end of each one. A singer needs it, and a listener hears the
punctuation. A line with no gaps sounds like a scale exercise.

## 3. Where phrases rest

Steady notes of the key are the 1st, 3rd and 5th. Phrases that end on them sound settled; phrases that end anywhere
else sound like a question. Use both on purpose: most phrase endings settle, the last one settles on the 1st, and the
open endings sit where the music should lean forward (the end of a verse before the chorus, a cliffhanger in a film
cue). `critique.cadence` warns when fewer than half of the phrase endings settle.

In a raga the resting notes are the raga's own (its nyasa notes, `references/data/presets/ragas/`), not the 1st, 3rd
and 5th of a Western key; follow the raga file and its check (`scripts/raga.py`).

## 4. One peak

A tune has one highest note, reached once or twice, usually past the middle and before the end (about two thirds of the
way through). The climb to it is the tune's arc; reaching it in the first bar leaves nowhere to go, and reaching it
every phrase makes it ordinary. Plan the peak with the section that is the emotional high point in the plan, and put the
loudest moment of the arrangement there too. `critique.peak` reads where the peak is and how often it comes.

## 5. Return it changed

Each return of the idea keeps what makes it recognisable (its rhythm and its first interval) and changes one thing:

- higher (the second chorus a step or a third up), or lower and quieter (the last time, as a memory);
- longer note values (augmentation, for weight) or shorter (diminution, for urgency);
- a new ending (the same start, a different last bar);
- another instrument or voice (the violins take what the piano had);
- new chords under the same notes (the same tune over a sadder chord is a different feeling).

`critique.hook` warns when every return is identical. `references/scoring/thematic-development.md` has the full list
of development operations; `scripts/phrase.py` writes them.

## 6. Sit it on the bass and chords

- **Strong beats on chord notes**, passing notes between them. A tune note that clashes with its chord on a strong beat
  is heard as a mistake unless it resolves by step on the next note.
- **The bass moves against the tune.** When the tune climbs, a bass that falls (or holds) widens the space; both moving
  the same way in parallel octaves or fifths thins the sound. `critique.bass` warns when the bass sits on one note.
- **Leave room.** While the tune moves, the accompaniment holds or repeats; when the tune holds a long note, a counter
  part can move. Two busy lines in the same register fight.

## 7. Range and singability

Keep a sung line within about an octave and a third (a non-professional singer, Tamil film songs included, rarely goes
beyond), and put the peak at the top of that range, not beyond it. An instrumental tune can be wider, but every
instrument has a sweet spot where it sounds best (`references/workflow/orchestration.md`). Words change everything:
`references/scoring/song-form-and-lyrics.md` sets them.

## 8. Check it

1. Play the tune alone on the sketch piano. Can you hum it after two hearings?
2. `python scripts/music_critique.py <score>`: read every WARN and decide, in the composer brief, whether it is on
   purpose.
3. Play the sketch to the person and ask: "Is this the tune?" (`references/workflow/intake.md` step 6).
