---
title: The emotion arc - declaring what each section should feel like
summary: How a project writes presets/gate/chem/emotion_arc.json from the user's brief and the research, what the loader refuses, and how the report reads it.
tags: [emotion, intent, brief, research, arc, valence, arousal, section, preset, chem]
load_when:
  - writing the emotion arc of a new piece (CHECKLIST.md step 4.10)
  - the pipeline prints "emotion_arc.json is missing" or "emotion trace skipped"
  - the section_emotion flag appears in arc_report.py --emotion or in an [EMOTION] line
---

# The emotion arc

A project **must** declare the emotion each section carries, in `<project>/presets/gate/chem/emotion_arc.json`
(CHECKLIST.md section 2, step 4.10). The gate says a render is not faulty; the arc says what it was meant to feel like, so a
render can be read against that promise and not against a loudness number. `setup_project.py --new-project` writes the
template (`templates/emotion_arc.json`); it is invalid until filled.

## Write it in this order

1. **Write a refined, meaningful brief.** Distil the user's raw request into `brief` as checkable production intent: the place/scene, the listener's position, what must happen in time, what must never happen, the palette and the delivery, in plain complete sentences. Never paste vague, typo-ridden or fragmentary chat wording verbatim — refine it, and name every assumption you made from it in `provenance` or STATUS.md. If the brief says "happy upbeat", the refined brief carries that intent in fuller words; if the raw brief is silent on emotion, say what you assumed and ask only if it changes the outcome (CHECKLIST.md 1.1).
2. **Research the words.** Run the research phase (CHECKLIST.md 3.2-3.5) for the emotion as well as the culture: which cues of
   mode, tempo, register, articulation and density carry it, with the source. The note must end with "Decisions taken from this
   research" and name the emotion words chosen per section. List every note the choice rests on under `research`
   (`reports/research_<topic>.md`, `knowledgebase/...`); each path must exist, and a TODO stub is not research.
3. **Choose words from the vocabulary.** `references/data/presets/intent/emotions.json` (24 words: `python scripts/intent.py check`
   lists them). One or two per section. A word must resolve to exactly one emotion; a scene, a register or an invented mood is an
   error. Respect the sheet's `avoid_feel`: a section never asks for a word the sheet rules out.
4. **Give each section a `why`**: what in the brief, the sheet (`sections[].music`, `role`, `energy`, `expression.cues`) or the
   research note asks for those words there. Section names must match the score's `plan.sections`.
5. **Do not type valence or arousal.** They are the mean of the words' coordinates in `valence_arousal.json`. If a coordinate is
   wrong for the piece, say so in the research note and change the words, not the number.

```json
{"name": "emotion_arc", "character": "...", "provenance": "...",
 "brief": "happy upbeat indo afro ...",
 "research": ["reports/research_indo_afro_....md", "knowledgebase/sound-design/valence-arousal.md"],
 "sections": [{"section": "dawn", "emotions": ["calm", "hopeful"], "why": "sheet: low arousal, drone and two flute calls"}]}
```

## Thresholds

The numbers the report judges with (`hit`, `flat`, `habituation`, `valence`, `groove`, `loudness`, `emotion_arc`) are in
`references/data/presets/gate/chem/emotion_trace.json`, each a starting value with a reason. A project may override a block in
`<project>/presets/gate/chem/emotion_trace.json`, and the block must carry its **own** `why` naming the research note or the
measurement that justifies the change (the loader refuses one without). Never loosen a threshold to clear a flag; a flag whose
sheet declares the opposite already reads as `matches declaration`. When the change would cost something important to the piece,
ask the user first (CHECKLIST.md rule 20).

## What reads it

* The pipeline's `[EMOTION]` stage (after the gate, advisory, no row) writes `emotion.json` into the project's gate data folder and prints the
  `section_emotion` flag. A missing file prints a `[WARN]`; an invalid one prints `emotion trace skipped` with the reason.
* `python scripts/helpers/arc_report.py out/<project>.wav --score scores/<title>_score.json --emotion` prints each section's
  measured arousal and valence beside what its words ask for.
* `section_emotion` FLAGs when measured arousal does not follow the order the words ask for, or a section's valence has the
  opposite sign. Audio-only valence is a weak measure (mode template minus adjacent-pitch-class clash): listen before changing
  notes, say what was not heard, and change the notes, never the arc, to answer a flag.

What the flags read (all inside the same six, never a new gate row; `docs/EMOTION-4-STAGE-AUDIT.md` section 7):

* `habituation` flags a trace that repeats more than its own block-shuffled self (a ceiling between `min_autocorr` and `max_autocorr`), so a loop declared as the groove is a `mismatch` for `rca.py --emotion`, never a fault.
* `hit_response` says how many independent channels (arousal proxy, loudness, onset edge, beat lock, roughness) rise at a declared hit; one channel alone is a spike, not a change.
* `groove_lock` uses the beat-oscillator bank's lock per section (`chem_model/entrain.py`) when the trace has it, pulse clarity otherwise.
* `section_emotion` also compares the arousal trace's shape with the arc the words ask for against reorderings of the same sections.
* The arousal proxy divides by a JND floor, not only by the piece's own spread: a drone with a 0.4 dB ripple is not a build.

To read the flags as root causes: `python scripts/rca.py projects/<piece> --emotion` (reads `emotion.json`, writes only `rca.*`; a flag is a `fault` in the notes, a `mismatch` where the sheet declares it, or `unknown`; audio-only valence is always `unknown`).

Limits: the layer reports whether the render contains the elicitors the words ask for. It does not say a listener will feel it.
