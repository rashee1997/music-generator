---
title: EQ, compression and saturation by source
summary: Starting settings for EQ cuts and boosts, compressor ratios and gain reduction, and saturation type and drive for common sources.
tags: [eq, compression, saturation, kick, snare, vocal, bass, guitar, mix, starting values]
load_when:
  - setting EQ, compression or saturation for a named source
  - a part sounds muddy, boxy, harsh, or thin
  - choosing a compressor or saturator type for a preset
---

# EQ, compression and saturation by source

Every number on this page is a starting value. Move by ear and by measurement from there. A starting value is not a final setting. Author the chain for this piece. Record what you changed and what you rejected. Your existing rules still apply: one brightness law, one saturator, and one attack shaper per part. A recorded library gets none of the one-layer laws. See `scripts/treatment.py`. This page gives starting settings. That script decides what actually runs.

## EQ: problem and fix

The by-source EQ starting values (kick, snare, lead vocal, bass, acoustic guitar) are also in `references/data/presets/production/production.json` under `eq_by_source_starting_values`. Read them from there when you write a preset.

| You hear | Band | Move |
|---|---|---|
| Rumble, plosives | 20-80 Hz | high-pass filter, fix pops with clip gain first |
| Proximity boom | 100-200 Hz | -2 to -4 dB, or a dynamic EQ |
| Mud | 200-400 Hz | -2 to -4 dB, Q 1-2 |
| Boxy | 400-800 Hz | -2 to -3 dB |
| Nasal, honky | 800 Hz-1.5 kHz | -1 to -3 dB, narrow |
| Harsh | 2.5-4 kHz | dynamic EQ, -2 to -4 dB |
| Presence | 2-5 kHz | +1 to +3 dB, wide |
| Sibilance | 5-9 kHz | de-esser, -2 to -6 dB on the sibilant only |
| Air | 10-16 kHz | +1 to +4 dB shelf, after the de-esser |

By source, starting values:

| Source | Cut | Boost |
|---|---|---|
| Kick | mud 300-400 Hz, -2 to -4 dB | click 2-5 kHz, low shelf 60-100 Hz |
| Snare | boxy 400-800 Hz, -2 to -3 dB | body 150-250 Hz, crack 2-4 kHz |
| Lead vocal | mud 200-400 Hz, harsh 2.5-4 kHz dynamic | presence 2-5 kHz, air shelf 10-12 kHz |
| Bass | boxy 300-500 Hz | growl 800 Hz-1.5 kHz |
| Acoustic guitar | mud 200-300 Hz | body 100-200 Hz, pick 2-4 kHz |

## High-pass by voice

Set the high-pass at about 0.8 times the lowest sung note. Lower it if the singer goes lower. Close cardioid microphones add up to about 10 dB below 200 Hz. Cut that with a shelf, not with a higher high-pass.

| Voice | Lowest note | High-pass starting value |
|---|---|---|
| Bass | E2, 82 Hz | 65 Hz |
| Baritone | A2, 110 Hz | 90 Hz |
| Tenor | C3, 131 Hz | 105 Hz |
| Alto | F3, 175 Hz | 140 Hz |
| Mezzo | A3, 220 Hz | 175 Hz |
| Soprano | C4, 262 Hz | 210 Hz |

## Compression

| Job | Ratio | Attack | Release | Gain reduction |
|---|---|---|---|---|
| Fast peaks, first compressor | 4:1 to 8:1 | 1-5 ms | 40-80 ms | 3-5 dB on the loudest words |
| Level phrases, second compressor | 2:1 to 4:1 | 10-30 ms | 100-300 ms or auto | 2-4 dB, almost always moving |
| Snare and kick peaks | 4:1 | 1-5 ms | 40-80 ms | 3-5 dB |
| Bass, even notes | 3:1 to 4:1 | 10-30 ms | 100-300 ms | 2-4 dB |

Two gentle compressors beat one compressor working hard. Ride the level first. Compress less.

## Saturation

Even harmonics fill and round the sound. Odd harmonics cut through. Level-match before you judge. Drive makes a part louder, so a louder part is not proof of a better sound.

| Goal | Reach for | Starting move |
|---|---|---|
| Warmth | tube or tape, light drive | even harmonics, mix 10-40% |
| Weight | transformer or tube on the lows | drive below 200 Hz |
| Presence | transistor or tape | tilt the input up 1-5 kHz |
| Grit, edge | diode or hard clip, heavy, in parallel | low-pass after the drive to tame fizz |
| Glue | tape or console, light, on the bus | 1-2 dB of soft peaks |
| Loudness | soft clip 1-3 dB before the limiter | check the true peak after the drive |
| Lo-fi | bitcrusher, sample rate reduction, band limit | keep it on an effects part, not on the lead |

By source, starting values:

| Source | Type | Drive | Mix | Goal |
|---|---|---|---|---|
| Kick | tape, soft clip | medium | 100% | click and weight on small speakers |
| Snare | tape, transistor | medium | 50-100% | crack and body |
| Room microphones | FET, hard clip | heavy | 20-40% | energy and size, in parallel |
| Drum bus | tape, console | light | 100% | glue and density |
| Bass | tube, transformer | medium | 50-100% | harmonics heard on small speakers |
| 808 | soft clip, tube | medium to heavy | 100% | audible above 100 Hz |
| Electric guitar | tape | light | 100% | rounds fizz, adds sustain |
| Acoustic guitar | tube | light | 20-40% | body without losing detail |
| Lead vocal | tube, tape | light to medium | 20-50% | presence and density |
| Mix bus | tape, console | light | 100% | glue |

THD in plain terms: 0.1% is clean. 1% is subtle warmth on most sources. 3% is audible colour. 10% is obvious distortion. 30% is fuzz. Low orders hide. High orders show at the same percent.

Aliasing note: harmonics above half the sample rate fold back as false tones. Oversampling at 2 to 8 times pushes them out of hearing. Use it when a bright source is driven hard.
