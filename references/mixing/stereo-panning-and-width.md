---
title: Stereo, panning and width
summary: Pan laws, mid and side maths, Haas delay, correlation zones, and width by frequency band.
tags: [stereo, pan, panning, width, mid side, haas, mono, correlation, imaging]
load_when:
  - placing a part in the stereo field
  - a mix sounds narrow, wide, or phasey in mono
  - choosing a pan law or a Haas delay
---

# Stereo, panning and width

Left-right is pan. Near-far is depth: level, brightness, and reverb. Keep the low end mono. The band below 120 Hz carries kick and bass. Width there makes the mix fall apart on small speakers and in mono.

## The stage

| Source | Place |
|---|---|
| Lead vocal, snare, kick, bass | centre |
| Hi-hat | 20-40, one side |
| Toms | left-right 30-70 |
| Guitars, doubled | left-right 80-100, hard pan each take |
| Lead guitar | centre to 25, one side, up to 40 opposite the hat |
| Keys, doubled | left-right 50, blend for size |
| Overhead microphones | left-right 60-100 |
| Room microphones | left-right 80-100, hard wide, blend for size |
| Strings, section | left 70 to right 70, cellos right |
| Brass, section | left-right 20-50, section left or split |
| Pads and synths | left-right 50-100, keep the low end mono |
| Percussion | 40-80, one side, up to 100 opposite the hat |
| Backing vocals | left-right 30-70 |
| Reverb returns | left 100 to right 100, the back wall |

Pan mono sources. Widen stereo sources with mid/side. Real doubled takes beat any widener in mono. Hard-pan doubled takes. Do not delay the same take to make a double.

## Pan laws

A pan law sets how loud each side is at each pan position. Set one law per session. Programs differ.

| Law | Centre | R25 | R50 | R75 | R100 | Mono jump |
|---|---|---|---|---|---|---|
| -3 dB, equal power | -3.0 and -3.0 dB | -5.1 and -1.6 dB | -8.3 and -0.7 dB | -14.2 and -0.2 dB | silent and 0 dB | +3 dB |
| -4.5 dB, compromise | -4.5 and -4.5 dB | -6.8 and -2.8 dB | -10.2 and -1.6 dB | -16.1 and -0.7 dB | silent and 0 dB | +1.5 dB |
| -6 dB, equal voltage | -6.0 and -6.0 dB | -8.5 and -4.1 dB | -12.0 and -2.5 dB | -18.1 and -1.2 dB | silent and 0 dB | 0 dB |
| 0 dB, balance | 0 and 0 dB | -2.5 and 0 dB | -6.0 and 0 dB | -12.0 and 0 dB | silent and 0 dB | +6 dB |

Mono jump is how much louder a centred source gets when the mix is summed to mono, compared with a hard-panned source.

## Mid and side

`M = (L + R) / 2`. `S = (L - R) / 2`. `L = M + S`. `R = M - S`. Side gain sets width: +6 dB is 200%, +3 dB is 141%, 0 dB is 100%, -3 dB is 71%, -6 dB is 50%, -12 dB is 25%, silent is 0%.

## Haas delay and mono

Delay one side by a few ms. Summed to mono, the delay combs the sound: notches repeat at regular frequency steps.

| Delay | Path | First notch | You hear |
|---|---|---|---|
| 0.5 ms | 17 cm | 1 kHz | image shifts toward the early side |
| 1 ms | 34 cm | 500 Hz | image sits at the early side |
| 5 ms | 1.7 m | 100 Hz | one fused source, wider |
| 10 ms | 3.4 m | 50 Hz | one fused source, wider |
| 20 ms | 6.9 m | 25 Hz | fused, thicker, a little roomy |
| 30 ms | 10.3 m | 16.7 Hz | edge of fusion, keep it lower |
| 40 ms | 13.7 m | 12.5 Hz | heard as a separate echo |

Haas delays under 35 ms widen. Always check mono. Haas widening is a starting move. Your spatial rules still govern the master: headphone renders run without mid/side width on the master chain.

## Correlation meter

| Reading | Meaning |
|---|---|
| +0.5 to +1 | solid, mono-safe. Most finished mixes sit here. |
| 0 to +0.5 | wide and healthy: reverb, doubles. |
| Around 0 | very wide. Check mono now. |
| Below -0.2 | phase trouble. Parts cancel in mono. |

Check mono at the start, the middle, and the end of the piece. Use `scripts/low_end_check.py` on the master for the low band. It reports a mono ratio and side level below the mid. The numbers are advisory starting values, not a gate row.

## Width by frequency

| Band | Width rule |
|---|---|
| 20-120 Hz | mono. Kick, bass, sub centred. |
| 120-300 Hz | narrow. Low mids mostly centred. Width here muddies. |
| 300 Hz-2 kHz | moderate. Guitars, keys, doubles spread by panning. |
| 2-20 kHz | wide. Air, cymbals, reverb widen freely. |
