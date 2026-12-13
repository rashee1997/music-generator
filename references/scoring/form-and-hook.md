---
title: Form and the hook's return
summary: A declared form is a promise - statement, departure, return, payoff - and the engine checks the promise against the notes instead of trusting the section list.
tags: [form, hook, structure, arrangement, dramaturgy]
load_when:
  - the sheet declares sections, roles or a payoff
  - a cue builds but never pays off
  - a brief asks for verse/chorus, AABA, sonata, a drop or a return
---

# Form and the hook's return

A section list is a timetable, not a form. A form makes a promise: this idea will leave, something will happen, and
it will come back changed. The director-craft pass already asked for that promise in words (`director-craft.md` §1),
and `shape.contrast` measured whether the sections differ in level or density. Nothing checked the hook.

## What is read (`scripts/form.py`)

`sections(score, sheet)` prefers the score's own `sections` (`{"name", "bars": [first, last], "energy", "role"}`,
1-based inclusive) and falls back to the sheet's `start_s`/`end_s` windows converted through the tempo. A section with
neither is skipped, never guessed.

`report(score, sheet, motif_bars=1.0)` combines those windows with `motivic.economy` and reports:

- every return, its bar, whether it is exact or transformed, and which section holds it;
- a section declared a return (`return`, `recap`, `reprise`, `chorus`, `hook`, `finale`, `payoff`) that contains no
  return;
- a payoff section that restates the motif unchanged;
- a form with sections but no roles at all: a list of windows, not a plan.

## The flags

`feature.form` (tier 3, advisory) warns when the figure never returns, when every return is an exact copy, when a
declared return has nothing in it, or when the payoff repeats itself. It never fails: a through-composed cue, a drone
or a loop may legitimately do none of these things, and the sheet is where that decision is written.

## How to use it

1. Write the sections with roles and energies in the sheet (already required by the director pass).
2. Write the motif development as a plan (`references/scoring/thematic-development.md`), with the return inside the
   section that claims it.
3. Run `python scripts/features_report.py <score> --sheet <sheet>` before the render; fix what it names.
4. After the render, `arc_report.py --emotion` says whether the *sound* has the pressure the form promised. The two
   checks disagree in useful ways: a form can return while the arrangement stays flat.
5. When the fix is the form itself (the hook needs another return, a section is in the wrong place), move whole
   sections and develop the copy: `form-edits.md`.

## Sources and limits

Schoenberg on form and development; Meyer and Huron on expectation and deferred resolution (see
`docs/PSYCHOACOUSTICS.md`); the director-craft discipline already in this repo.

The module reads one figure track. A piece with two themes (a first and second subject), or a hook carried by the
production rather than the notes, can pass or fail these flags for the wrong reason; the reported section names and
bars are there so a person can check.
