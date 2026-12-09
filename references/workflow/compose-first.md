---
title: Compose first
summary: The order that writes the music - brief, phrases, candidates, harmony fit - before the checklist.
tags: [compose, phrase, motif, development, candidates, hook, brief]
load_when:
  - before the direction sheet of any piece
  - a motif or accompaniment figure needs writing rather than looping
  - a score needs its hook checked against the brief
---

# Compose first

The direction sheet, the research and the gate test a piece; they do not write it. This is the order that writes it.

## 1. The brief

`<project>/direction/composer_brief.json`, before any note:

| Field | Holds |
|---|---|
| `idea` | one sentence: what happens, to whom |
| `hook` | `track`, `at_bar` and the `shape` in words |
| `form` | what each section does to the hook |
| `orchestration` | who carries what, at which dynamic (for an orchestra, per instrument: `instrument_notes.py show <instrument>`) |
| `bold_choices` | exactly three, each `{choice, why, evidence}`: where in the score it is |
| `generic_version` | the piece an inattentive composer would write for this brief |
| `copy_ok` | parts that repeat by design (a clock, a pedal) |

`python scripts/composer_brief.py check <project> [--score <score>]`. Stage 2 runs the same check as
`preflight.composer_brief`.

## 2. Write phrases

`scripts/phrase.py` compiles a phrase specification into tracks:

```json
{"key": "D", "mode": "minor", "ts": [4, 4],
 "motifs": {"cell": {"degrees": [1, 5, 3, 6], "rhythm": [2, 2, 2, 2], "octave": 4}},
 "tracks": {"horn_theme": [
     {"at_bar": 5, "motif": "cell", "dyn": [0.5, 0.8], "art": "legato"},
     {"at_bar": 9, "motif": "cell", "ops": [["invert", {}]], "dyn": [0.6, 0.9]}],
   "cello_pulse": [{"at_bar": 5, "bars": 8, "idiom": "cello_pulse_8ths", "chords": "i VI iv V", "dyn": [0.4, 0.8]}]}}
```

- A **motif** is scale degrees (1 is the tonic) and a rhythm in beats; `null` is a rest.
- **ops** are the development operations of `scripts/motivic.py`: transpose (by degrees), invert, retrograde, augment,
  diminish, fragment, sequence, expand, contract, displace. The result is snapped into the key unless `"chromatic": true`.
- **dyn** is a velocity line across the phrase with a gentle arch.
- An **idiom** is an orchestral figure from `references/data/presets/idioms/` (or the project's `presets/idioms/`)
  realised over a chord plan and varied on every repeat: accents move, a neighbour slips in, the last note lifts, a beat
  thins, a fill leads into the next bar. Every variation stays on the chord or in the scale.

`python scripts/phrase.py spec.json --score scores/x_score.json -o scores/x_score.json` writes the tracks it names into the
score; other tracks are untouched.

## 3. Try several, keep the best

`python scripts/candidates.py motif.json --key D --mode minor --n 32 --top 4` develops a motif many ways and ranks the
results by interval variety, contour, leap recovery, relation to the motif and novelty; an exact copy ranks last. Choose
among the top few for a musical reason (contrary motion against another line, a climb that outreaches the climax) and
write the reason in the brief.

A development is made in the scale, not in the chord: an inverted chord-tone theme lands on passing tones. Land it on the
harmony that sounds under it before the render:

```
python scripts/harmony_fit.py scores/x_score.json --track horn_theme --window 32:48 --window 78:88
```

It moves only the notes in the windows that sit a semitone from a sounding chord tone, to the nearest scale pitch that
does not clash, keeping the line's direction (`harmonic_resolution_feel`).

## 4. Writing an idiom

```json
{"name": "string_ostinato_drive", "family": "bowed", "roles": ["ostinato"],
 "what": "driving eighths on root and fifth with an octave kick", "source": "...",
 "register": [50, 69], "art": "staccato", "cell_beats": 2,
 "steps": [[0, "r", 0.4, 1.0], [0.5, "5", 0.4, 0.55], [1, "8", 0.4, 0.8], [1.5, "5", 0.4, 0.55]],
 "vary": ["accent_shift", "neighbour", "octave_lift", "thin", "invert_contour"], "cadence": "fill"}
```

Steps are `[beat, token, length, accent]`. Tokens: `r`, `3`, `5`, `7`, `8` (root an octave up), `b` (root an octave
down), `s` (the scale step above the previous tone), joined with `+` for a chord. `idioms.problems(d)` checks a file.

## 5. Then the checklist

With the brief realised, continue with CHECKLIST.md section 2. A failing row is fixed in the notes, the presets or the
placement, as always; the brief says which of those changes the piece can afford.
