---
title: Pitch correction
summary: The offline pitch_correct effect for a sung voice or audio stem - strength, scale, natural and robotic modes, formants, presets and limits.
tags: [pitch correction, autotune, tuning, retune, formant, vocal, scale, hard tune]
load_when:
  - a recorded sung vocal needs tuning
  - setting pitch correction strength, scale or retune speed
  - choosing natural or robotic (hard tune) correction
  - the voice.pitch_accuracy row needs checking
---

# Pitch correction (`pitch_correct`)

Pitch correction moves a sung note toward the right pitch. The user sets how strong the move is. For retune speed and hard-tune settings by vocal style, see `references/instruments-and-vocals/vocal-chain-and-pitch.md`.

## What it is

An offline effect for a recorded sung voice (`voice:` parts) or a plain audio stem. It tracks pitch frame by frame. It pulls each frame toward the nearest note of the chosen scale by `strength` (0-100). It remakes the sound chunk by chunk.

It is not a blind pitch shift. A blind shift moves right notes wrong too.

## Modes

- `natural`: smooth pull, formants kept. The voice stays the same person. Use for a real vocal take.
- `robotic`: fast pull, formants move with pitch. The sound turns hard and stepped. Use for a stylized effect.

## Parameters

`strength` (0-100), `root` (0=C), `scale` (major, minor, chromatic, major_pent, minor_pent), `mode`, `formant_shift_cents`, `speed_ms`, plus common `mix`, `start_s`, `end_s`.

At strength 0, output is input. A project copies a starter preset (`pitch_correct_natural`, `pitch_correct_robotic`) and re-tunes it. It never uses the shipped one as-is.

## Limits

- Offline only. No real-time mode in this build.
- Sung voice and plain audio stems only. Not the modelled choir. Modelled notes are already on pitch.
- Speech is out of scope.
- Browser preview is offline. The render is the truth.
- Gate row `voice.pitch_accuracy` measures median pitch error after correction.

## Sources

- Fender Studio Pro 8.1 (2026), Vocal Tune plug-in: key/scale, strength, formant shift. https://www.fender.com/newsroom/270193-introducing-fender-studio-pro-8-1-keeping-artists-at-the-core-of-the-creative-process
- Fender Studio Pro 8.2 (2026), Vocal Tune Follow mode and low-latency mode. https://www.fender.com/newsroom/273556-fender-studio-pro-8-2-expands-mixing-and-creative-production-tools
