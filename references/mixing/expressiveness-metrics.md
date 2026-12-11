---
title: Expressiveness metrics
summary: GigaMIDI's three detectors (NOMML, DNVR, DNODR) for whether a part reads as played, how to run them and what they showed here.
tags: [humanize, expressive, gigamidi, nomml, dnvr, dnodr, velocity, timing, metrics]
load_when:
  - judging whether a part sounds played or programmed
  - reading the gigamidi columns of a render report or a designer take
---

# Expressiveness metrics: does it read as played?

The humanizer that makes these numbers move is `humanization.md`; this page is how its output is measured.

`python scripts/expressive_metrics.py midi|score|audio <path>` measures the three expressive-performance detectors of
Lee et al., "The GigaMIDI Dataset with Features for Expressive Music Performance Detection", TISMIR 8(1), 2025,
doi:10.5334/tismir.203 (method, thresholds and their provenance: `references/data/expressive_detection.json`):

| Metric | What it counts | Played when |
|---|---|---|
| NOMML | the median metric level of the onsets: 0 = on the beat ... 11 = 32nd triplet, 12 = on no grid | = 12 (paper: 100 % accuracy) |
| DNVR | distinct velocities / 127 | >= 40.965 % (83.4 %) |
| DNODR | distinct onset positions inside the beat / ticks per beat | >= 4.175 % (98.2 %; see the file's open point) |

- `score` measures each part twice: as written, and as the humanize engine performs it, written to ticks at the
  score's tempo the way a performance MIDI file would hold it. `humanize_report.py` prints the same three columns, and
  every render records them per track (`gigamidi_nomml`, `gigamidi_dnvr`, `gigamidi_dnodr` in the render report).
- `audio` finds onsets in a rendered file (stem, instrument-designer take). There is no velocity in audio, and a
  sustained, swelling or legato sound gives more or fewer onsets than notes; the mixer's designer then shows
  "not measured" instead of a number.
- The mixer's Instrument and Vocal designers show the detectors under every take (the server's `X-Expressive` header).

The earlier `dnvr` / `dnodr` keys of `grid_metrics` were not GigaMIDI's: they measured how far apart the velocities
and onsets of a written chord land. They are now `chord_vel_spread` / `chord_onset_spread`.

**Measured on this repository (2026-12-11, 31 project scores, 367 parts of 16+ notes, 480 tpq):**

| | NOMML = 12 | DNVR median | DNVR >= threshold | DNODR median | DNODR >= threshold |
|---|---|---|---|---|---|
| as written | 14 % | 15.0 % | 3 % | 0.4 % | 4 % |
| as performed | 100 % | 29.1 % | 18 % | 10.0 % | 87 % |

The humanizer's timing reads as played everywhere (the written NOMML 12s are scores that already place notes off the
grid by hand). DNVR is bounded by the part's length, not by the engine: a 40-note part cannot hold 52 distinct
velocities. By note count, performed parts reach the DNVR line 0 % of the time under 64 notes, 5 % at 64-127, 58 % at
128-255 and 73 % at 256 and more (median 57 distinct levels in the longest). The weakest roles on DNODR are drone (50 %),
texture (57 %) and pad (79 %): long notes with few onsets. Read a short part's DNVR as "too short to tell", never as a
reason to widen the velocity spread.
