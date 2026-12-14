---
title: Intake - questions, a plan the person approves, then a sketch
summary: What to ask a person who cannot read music before composing, how to write the plan they approve in everyday words, and the piano sketch they hear before the full arrangement.
tags: [intake, questions, plan, approval, sketch, clarify, brief, request, non-musician]
load_when:
  - the start of any new piece, section or part
  - a request is short, vague or names only a mood
  - the person asked for a change to what the music is (its tune, mood, form or instruments)
  - before the first note of a score
---

# Intake: questions, a plan, a sketch

Most people who ask for music cannot read a score, name a mode or hear a chord chart in their head. They know what
they want when they hear it, and they can say what it is for, how it should feel and what it should be like. So the
piece is not composed from the request. It is composed from a plan the person has read and said yes to, in words they
can check, and the tune is played to them as a short piano sketch before the full arrangement is built around it.

The order is: say back, ask, offer directions when the answer is open, write the plan, get the person's yes, write
the tune, bass and chords, play the sketch, get their verdict, then arrange. `direction/plan.json` keeps all of it
(`scripts/plan_gate.py`), and `preflight.plan` FAILs a render whose plan nobody approved.

## 1. Say back what you understood

One sentence, in the person's own terms: "A calm piano piece for a wedding video, about two minutes." A wrong reading
caught here costs one message; caught after the render it costs the render.

## 2. Ask what is missing, at most five questions, in one message

Ask only what the request and the project do not already answer. Each question gets two to four choices in everyday
words, and your guess is marked, so the person can answer with a number or "yes, your guesses":

1. **Where it plays and how long:** "Is this for a video, a game, a podcast intro, or just to listen to? About how
   long? (my guess: background for a video, 90 seconds)"
2. **The feeling at the start and at the end:** "Should it stay calm, or build to something big? Does it end happy,
   sad or open? (my guess: starts quiet and hopeful, ends warm)"
3. **A song it should be like:** "Is there a song or film whose music is close to what you want? What do you like in
   it: the tune, the beat, the instruments, the mood?" Keep what they name as a reference: what to borrow and what not
   to copy. Never copy its tune.
4. **Singing:** "Instruments only, a voice humming without words, or a song with lyrics that a real singer would sing?"
   The engine sings vowels; lyrics are written as a lead sheet for a singer (`references/scoring/song-form-and-lyrics.md`).
5. **How adventurous:** "Safe and familiar, balanced, or something unusual?"

Other questions that are often worth one line: instruments they love or hate, a culture or region the music should
come from, a beat they can dance to or none. Never ask a theory question ("major or minor?", "which mode?"); ask what
it should feel like and choose the theory yourself.

If the person says "just make it", "skip the questions" or answers none of them, do not ask again: guess, mark every
guess in the plan as `assumed`, and record their words with `plan_gate.py skip`. Their taste file (`scripts/taste.py
show`) can fill guesses for a person who has made music here before; say that you used it.

## 3. Offer directions when the answer is open

When the request leaves the music genuinely open ("something cinematic"), offer two or three directions in one
everyday sentence each and let the person pick:

- **Quiet and close:** a solo piano and a cello, slow, like a memory.
- **Wide and rising:** strings and soft drums that grow into a full orchestra by the end.
- **Warm and local:** a nadaswaram tune over a gentle thavil beat and strings.

Keep the directions in `directions_offered`. The one they pick goes into the plan.

## 4. Write the plan in everyday words

`python scripts/plan_gate.py new <project> --request "their words"` starts `direction/plan.json` from
`templates/plan.json`. Fill it:

| Field | What it says | Example |
| --- | --- | --- |
| `in_one_sentence` | what the piece is | "A gentle piano and strings piece that opens shy and ends in a warm swell, for the first look at the bride." |
| `where_it_plays` | the use | "under the video, no speech over it" |
| `length_s` | seconds | 120 |
| `feel_start`, `feel_end` | the feeling at each end | "shy, hopeful" / "warm, full, a little tearful" |
| `what_happens` | a moment every 15 to 30 seconds, `{at, what}` | `{"at": "0:45", "what": "the strings join and the tune comes back higher"}` |
| `tune_carried_by` | who plays the tune | "the piano first, then the violins" |
| `sound_like` | the colour, in plain words or a reference | "soft and close, like a film's quiet scene" |
| `avoid` | what it leaves out | "no drums, nothing sudden" |
| `singing` | none, vowels, or lyrics for a real singer | none |
| `experiment` | safe, balanced or bold | balanced |

Every question goes into `questions` with its answer and `from: user` or `from: assumed`. The person reads the plan
with `plan_gate.py show`, which lists the guesses under "I guessed these (say if any is wrong)".

Write no theory words the person did not use first: `plan_gate.py check` warns on mode names, cadence, ostinato,
modulation, raga and the rest of the list in `composition.json` block `plan`. Say what it sounds like instead: "sad,
like a slow goodbye" rather than "D dorian"; "the tune comes back a step higher" rather than "modulates up a tone".
The theory goes into the composer brief and the direction sheet, which the person does not have to read.

## 5. Show it and wait for the person's yes

Show the plan's text (`plan_gate.py show`) and ask: "Is this the piece you want? Say yes, or tell me what to change."
Compose nothing until they answer. Then:

- **Yes:** `python scripts/plan_gate.py approve <project> --words "<their words, quoted>"`. The plan's digest is
  stored with their words; any later edit to the plan shows as changed and needs their yes again.
- **A change:** edit the plan, show it again, ask again.
- **"Skip it" / "just make it":** `plan_gate.py skip <project> --words "<their words>"`.

The words are the person's, quoted. An agent never approves its own plan, and an earlier "go ahead" is not approval of
a plan the person has not seen. In the mixer, the co-pilot's plan card has Approve, Change and Skip buttons, and only
the person's press writes the record.

## 6. The sketch: the tune before the arrangement

Once the plan is approved, write the tune, the bass and the chords first (the composer brief and
`references/workflow/composer-page.md`). Then:

    python scripts/sketch.py <project>/scores/<title>_score.json --project <project> [--bars 1:16] [--render]

keeps those parts, plays them all on a piano, drops the drums, effects and atmosphere, and renders a short draft
(`pipeline.py --draft`, not published). Play it to the person with one question: "Is this the tune? Say yes, or what
to change." Record their answer:

    python scripts/plan_gate.py sketch <project> --verdict go --words "<their words>"
    python scripts/plan_gate.py sketch <project> --verdict change --words "<what they asked for>"

A changed tune costs minutes at this stage and a whole arrangement after it. Arrange (CHECKLIST Phase 4) only after a
`go`. If the person cannot listen now, say so in the delivery message and go on: `preflight.plan` stays a WARN, not a
FAIL.

## 7. After delivery

Ask the listening questions in `references/workflow/self-check.md` section "Ask the person", and keep what they say
about what they liked in their taste file (`scripts/taste.py add`), so the next plan starts from it.
