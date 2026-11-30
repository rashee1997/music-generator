---
title: Adaptive music delivery
summary: Turning a certified cue into the package a game consumes - sections, layers, parameter curves, bar-quantised transitions and stingers - with validation and loop-seam verification.
tags: [game, adaptive, interactive, stems, delivery, wwise, fmod]
load_when:
  - the brief is for a game, an app or an interactive installation
  - the cue must loop, change intensity or switch sections at runtime
  - a delivery asks for stems, middleware or an adaptive manifest
---

# Adaptive music delivery

A game does not play a stereo master. It plays layers whose volume follows a parameter, sections that switch at a bar
line, and one-shot stingers. The two techniques have standard names:

- **Vertical remixing / re-orchestration**: the same timeline with layers added, removed or re-levelled as a parameter
  moves (Wwise's vertical project structure; FMOD's vertical re-orchestration).
- **Horizontal re-sequencing**: choosing which segment plays next, quantised to a bar or phrase, with a transition
  (Wwise's horizontal structure; FMOD transition regions).

The engine already wrote loops (`"loop": true`, `loop_seconds`, the seam check in `short_form_report.py`) and shipped a
`game_loop` gate profile. What it did not write was the contract those systems consume.

## The manifest

```bash
python scripts/adaptive_export.py projects/my_game --out out/adaptive --verify
```

`scripts/adaptive_export.py` writes `manifest.json`:

| Block | Contents |
|---|---|
| `sections` | id, name, start/end bar, start/end seconds, loop flag, energy |
| `layers` | a group of stems (rhythm, bass, harmony, lead, counter, texture, sfx), default level, and a parameter curve mapping 0..1 to dB |
| `transitions` | from -> to, `when: "next_bar"`, fade seconds, optional stinger |
| `stingers` | one-shot cues at a section edge |
| `loop` | the piece's loop points and whether looping is enabled |

Layer families follow the track `role` vocabulary, so a piece does not name a layer in code. Curves follow the
declared section energy for rhythm and lead and stay constant for the rest, which is a starting shape: a real game
usually automation-writes these from playtests.

`validate()` refuses a manifest a runtime could not play: unknown stem, duplicate section id, overlapping sections,
a section that ends before it starts, more than one sample rate, a curve that is not sorted or outside 0..1, or a
transition naming an unknown section.

`verify()` checks the files exist, that the stems agree on a sample rate, and that every looping section's seam does
not jump (over -20 dB is reported as a click).

## What is not claimed

The manifest is a plain JSON contract, not a Wwise or FMOD project file; importing it is a runtime or middleware step.
Stingers and transitions are described, not rendered as separate audio. A section boundary inside a sustained note
still needs the tails handled by the runtime's fades, which is why `fade_s` is in the manifest.
