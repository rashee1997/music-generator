---
title: Reference-track matching
summary: Measure a mix against a commercial master - tonal balance band by band, loudness, LRA, crest, width and true peak - and propose a bounded correction instead of applying one.
tags: [mixing, mastering, reference, eq, loudness]
load_when:
  - a brief says "make it sit next to" a named track or a commercial master
  - the mix is clean but does not translate against the genre
  - a mix preset needs a target, not only defaults
---

# Reference-track matching

A mix preset is a set of defaults. A reference track is a *target*. Production tools let you compare the two and
propose a correction (iZotope Match EQ and Tonal Balance Control, Sonible true:balance); the engine had no way to say
"this is the gap".

## What is measured (`scripts/reference_match.py`)

```bash
python scripts/reference_match.py out/master.wav --reference ref.wav --json out/reference.json
```

- **Tonal balance**: the share of total power in nine bands (20-60 Hz ... 8-16 kHz), in dB relative to the whole
  spectrum. Shares, not absolute levels, so a louder reference does not read as a different balance.
- **Loudness**: integrated BS.1770 from the engine's own meter.
- **Loudness range**: EBU Tech 3342 (short-term 3 s, absolute gate -70 LUFS, relative gate -20 LU).
- **Crest factor** and **stereo width** (side/mid RMS ratio).
- **True peak**: 4x oversampled, as BS.1770-5 Annex 2 specifies.

`compare(mix, reference)` returns the deltas in the direction that would move the mix toward the reference.
`propose(deltas, max_db=6)` turns band deltas into shelf/peak moves, refuses moves inside a 1.5 dB tolerance, and caps
every move at `max_db`.

## The rule that matters

`proposal["applied"]` is always `False`. Nothing is written to the audio and nothing is written to a mix preset. A
reference match is a proposal a person or an agent accepts, records and measures, exactly like every other number in
this engine. The proposal also refuses to "fix" the two things EQ cannot: a loudness-range gap is arrangement and
dynamics, and a width gap is panning and reverb.

## Reading it

- A tilt of several dB across the top bands is usually a real tonal difference; a single band 2 dB off is usually not
  worth a move.
- Loudness: streaming normalises to about -14 LUFS (Spotify, YouTube, Tidal), -16 (Apple Music), -15 (Deezer), with a
  true-peak ceiling of -1 dBTP. A master louder than the target is turned down, and the compression that made it loud
  stays in the file. Match the reference's genre expectation, not its loudest moment.
- LRA tells you whether the reference is a dynamic master; matching its loudness with a squashed mix is the opposite
  of matching it.

## Limits

No automatic EQ is applied, the nine bands are broader than a mastering EQ, and the comparison cannot hear
arrangement, performance or space. A reference match moves the mix toward the reference's *average*; a section that is
deliberately different should stay different.
