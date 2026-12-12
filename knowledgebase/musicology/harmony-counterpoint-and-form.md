---
id: harmony-counterpoint-and-form
title: Harmony, voice leading, counterpoint, motivic development and musical form
domain: genre
status: partly-sourced
sources:
  - https://remnote.com
  - https://soundand.design
used_by: [AGENTS.md, CHECKLIST.md, scripts/research_kb.py]
updated: 2026-12-12
---

# Harmony, voice leading, counterpoint, motivic development and musical form

> **Status:** `partly-sourced` — textbook musicology results and web-researched principles are labelled; practical scoring ranges are not verified against a single corpus study.

Core Western and cross-idiom musicology principles governing how pitches combine vertically (harmony), move horizontally (voice leading and counterpoint), evolve cell-by-cell (motivic development), and organize across time (musical form).

## 1. Harmony and tonal architecture

- **Functional hierarchy (standard result):** Tonal progressions organize around three harmonic functions:
  - **Tonic (T):** stability and arrival (`I`, `vi`, `iii` in major; `i`, `VI`, `III` in minor).
  - **Predominant (PD):** departure and forward pull (`ii`, `IV`, `iiø7`, Neapolitan `bII6`, augmented sixths).
  - **Dominant (D):** maximum tension demanding resolution (`V`, `V7`, `vii°7`, tritone substitute `bII7`).
- **Voice-leading vs. chord-root logic (read in source):** Harmony is the vertical slice of simultaneous contrapuntal lines. Even in non-functional, modal, or cinematic progressions (e.g., chromatic mediants `I -> bVI` or `i -> bIII`, pedal points, quartal stacks), smooth semitone/whole-tone voice connections between inner voices make abrupt root motions sound inevitable rather than arbitrary.
- **Cadential punctuation (standard result):** Phrases are shaped by cadences:
  - *Authentic (PAC/IAC):* `V -> I` (closure).
  - *Half (HC):* `-> V` (expectation, breath before a contrasting phrase).
  - *Deceptive:* `V -> vi` or `V -> bVI` (dramatic extension).
  - *Plagal:* `IV -> I` or `iv -> I` (reflective, hymn-like).

## 2. Voice leading and counterpoint

- **Stepwise preference & tendency tones (standard result):** Melodic lines favor conjunct (stepwise) motion balanced by leaps that are subsequently filled in by contrary stepwise motion ("gap-fill"). Active tendency tones—leading tone (`^7 -> ^1`) and chordal seventh (`^4 -> ^3` in `V7`)—resolve by step.
- **Independence of voices (read in source):** In polyphonic textures, voices maintain rhythmic and contour independence:
  - Prefer **contrary** and **oblique** motion over similar motion.
  - Avoid **parallel fifths and octaves** in classical, choral, and four-part orchestral textures where voice independence is desired (they fuse two lines into one timbre; reserve them intentionally for medieval organum, power-chord rock, or Debussy-style planing).
- **Counterpoint devices (read in source):**
  - *Imitation & Canon:* A second voice enters with the leader's contour at a fixed time and pitch interval.
  - *Invertible counterpoint:* Two lines written so either can sit above the other (requiring careful treatment of fourths, which are consonant in upper voices but dissonant against the bass).
  - *Fugal architecture:* **Subject** (primary theme) -> **Answer** (transposed, usually at the dominant, real or tonal) -> **Countersubject** (recurring contrasting line) -> **Episodes** (modulating sequences built from subject fragments) -> **Stretto** (overlapping subject entries building climax).

## 3. Motivic development and phrase syntax

- **The motive (read in source):** The smallest identifiable musical cell (pitch contour + rhythm, e.g., Beethoven's 5th opening *short-short-short-long*). A piece without motivic economy reads as a stream of unrelated ideas; a piece that copies a motive verbatim reads as a loop.
- **Core development operations (read in source):**
  - **Sequence:** Restating the motive at a higher or lower diatonic/chromatic step (`+2`, `-3`).
  - **Fragmentation:** Splitting the motive to its head or tail and repeating it at shorter intervals to accelerate harmonic rhythm toward a cadence.
  - **Inversion:** Mirroring intervals upside down (ascending third becomes descending third).
  - **Retrograde:** Reversing the pitch/rhythm order.
  - **Augmentation / Diminution:** Doubling or halving rhythmic durations (e.g., turning an eighth-note motif into a majestic brass half-note statement).
- **Phrase syntax (standard result):**
  - *Sentence (8 bars typical):* Presentation (`2+2` basic idea + varied repetition) -> Continuation (`4` bars of fragmentation, faster harmonic rhythm, cadence).
  - *Period (8 bars typical):* Antecedent (`4` bars ending on HC) -> Consequent (`4` bars returning to the opening and closing on PAC).

## 4. Macro-architectural forms

| Form | Structural Blueprint | Dramatic / Scoring Use |
|---|---|---|
| **Binary (`AA'BB'` / Rounded `ABA'`)** | Departure to secondary key, return/closure | Dance suites, folk tunes, short cues |
| **Ternary (`A - B - A'`)** | Self-contained statement, contrasting middle (key/texture/meter), varied return | Lyrical themes, character pieces, underscore |
| **Theme & Variations (`A - A1 - A2...`)** | One harmonic/melodic skeleton re-dressed in changing meter, mode, orchestration, density | Building long cues from one memorable hook |
| **Rondo (`A - B - A - C - A`)** | Recurring refrain alternating with contrasting episodes | Energetic finales, playful chases |
| **Sonata-Allegro** | **Exposition** (Tonic Theme 1 -> Dominant/Relative Theme 2) -> **Development** (fragmentation, remote keys, tension) -> **Recapitulation** (both themes in Tonic) -> **Coda** (read in source) | Long-form dramatic arcs, symphonic movements |
| **Cue / Narrative Arc** | Establish motif & world -> Escalate (register, density, dissonance) -> Climax / Turn -> Resolution or open-ended sting | Film, game, and programmatic scoring |
