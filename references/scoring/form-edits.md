---
title: Changing the form - cut, repeat and reorder whole sections; markers and the loop
summary: How a composer changes a finished score's form (a section cut, repeated or moved in every part at once with scripts/score_ops.py), what to fix at each join afterwards, and when to write markers and a loop in the score.
tags: [form, sections, cut, repeat, reorder, arrangement, edit, markers, cue points, loop, recut, length, payoff]
load_when:
  - the piece is the wrong length, or the brief or the director asks for a cut, a repeat or a new order
  - the payoff comes too late, or the hook never comes back
  - a picture recut moves where sections must fall
  - a cue point (a picture cut, a line of dialogue, a place to revise) needs a name in the score
  - preflight.markers fails or warns
---

# Changing the form

A form change is composition, not editing. A DAW lets an engineer cut bars out of a song; a composer asks what the
cut does to the promise the form made (`form-and-hook.md`). Use the tool for the mechanics, then do the composer's
part at every join.

## 1. The mechanics: `scripts/score_ops.py`

A section is a row of `plan.sections` with `start_bar` and `end_bar` (1-based, inclusive). One operation moves
everything inside it, in every part, as one block, and everything after it moves to make room:

```
python scripts/score_ops.py <score> --check                              # the sections, markers and loop, in bars and beats
python scripts/score_ops.py <score> --delete-section bridge              # dry run: prints the new form
python scripts/score_ops.py <score> --copy-section chorus --before outro --write
python scripts/score_ops.py <score> --move-section intro --to-end --write
```

`--copy-section X` alone lands the copy right after X (named "X 2"). `--write` keeps the score before it as
`<score>.bak.json`. On the mixer page the same moves are a right-click on a section in the Structure row; the save
shows the new form before it writes, and the parts are rendered again.

What moves with the bars: notes, `automation` lanes (a point placed on a section by name follows that section),
`hits_at`, `markers`, `fermata`, `elastic.breaths`, `tempo_points` and `dynamics` (the value on each side of a join is
kept), `meter_plan` (the meter after a join is the one the music had there), the other sections' bars and seconds,
`spatial.trajectory` keyframes placed by bar, and the `loop`.

What does not move: anything placed in seconds. The direction sheet's hits and sections (`start_s`), a keyframe with
`t_s`, a part's `fade_in_s`. The report names the keyframes; the sheet is yours to update (§3).

It refuses a score whose parts are still `lines` or `events` (an arrangement): change the arrangement it is built
from, or resolve it to notes first.

## 2. The composer's part, at every join

The tool joins bars; it does not join music. After each operation, listen to every join (loop round it on the mixer
page) and fix what it names:

- **A cut.** Read the last chord before the join and the first after it. A dominant that now resolves into the wrong
  key, or a pickup that leads into bars that are gone, is a broken sentence: rewrite the bar before the join (a new
  cadence, a pivot chord, or a pickup into what now follows). A note that rang across the cut is shortened to the
  cut, so a sustained pad or a reverb tail may now stop dead: give the part a release in the last bar, or a
  `fade_out` on a clip. The `dynamics` and tempo jump to what the music had after the cut; if that jump is not the
  point, write the approach (a crescendo, a short ramp in `tempo_points`).
- **A repeat.** A copy is an exact repeat, and an exact repeat is not a return (`AGENTS.md`, "A repeat is not a
  return"). Develop the copy before the render: a new register or orchestration for the line, a counter-line, a
  reharmonised last phrase, a higher `energy` in the section and a bigger dynamic. `composer_brief.py check` refuses
  a part that repeats more than half its bars exactly unless the brief lists it in `copy_ok`, and `feature.form`
  warns when every return is a copy. A final chorus usually changes its last four bars, not its first four.
- **A move.** The section now starts from different music. Check its first bar against what now precedes it (key,
  register, density), and its last bar against what now follows. An intro moved to the end is not an ending: it
  needs a close (a cadence, a `ritard`, a held last chord).
- **Every operation.** Read the energy of the sections in order: the arc must still rise to the payoff and leave it.
  Re-run `composer_brief.py check <project> --score <score>`, `features_report.py` (form) and the preflight, and say
  in `STATUS.md` which sections moved and why.

## 3. The direction sheet and the picture

The sheet's sections and hits are in seconds, because a picture is. After a form change:

1. Update the sheet's sections (`start_s`, `end_s`) from the score's new bars; the score's own `plan.sections` already
   carry new seconds when they had them.
2. A picture cue cannot be moved by a form edit: the cut is where it is. If a hit no longer lands on its section's
   music, the fix is in the music around the hit (a shorter or longer section before it, a tempo ramp), not in the
   hit. `preflight.clock` names a section that no longer starts where the tempo map puts it.
3. Re-run the emotion arc (`emotion_trace.load_arc`), which reads the sections.

## 4. When a form change is the right lever

| Symptom | Form change | Not this |
|---|---|---|
| The piece runs long by a section or more | delete the weakest section (the one whose energy repeats its neighbour's) | a faster tempo, which changes the feel |
| The payoff arrives too late | delete or shorten what precedes it | moving the payoff earlier, which leaves nothing after it |
| The hook never comes back | copy the hook's section before the outro, then develop the copy | pasting the motif bars into another section's notes |
| A section reads as the wrong place in the story | move it, then rewrite both of its joins | a transition sound papering over the join |
| A loop for a game or a playlist | make the last bar lead into the first, then check the join with the loop round it | a fade at the end |

One form change at a time, then listen, like every other lever (`music-direction-revision.md` §6).

## 5. Markers and the loop

```
"markers": [{"beat": 96, "name": "door opens"}, {"bar": 33, "name": "last line"}],
"loop":    {"a": 64, "b": 96}
```

- **A marker** names a place the form does not name: a picture cut inside a section, a line of dialogue, the bar the
  director wants to revisit. It changes nothing in the render. Sections and `hits_at` are markers already, so do not
  duplicate them. A sync hit that must land is `hits_at` (it is checked); a marker is only a name. Markers travel to the
  `.dawproject` export with the sections and hits, so a person opening the session in another DAW finds them.
- **The loop** is the range the mixer page plays round. Write it for the passage a revision is about, so the person
  reviewing hears that passage first. It moves with section edits; one that ends up empty is removed.
- `preflight.markers` fails a marker that is not a place in the piece or a loop that ends before it starts, and warns
  about a marker after the last note.
