---
title: Microphones for recorded parts
summary: Polar patterns, stereo techniques, placement by source, and gain numbers for recorded parts and simulated mic arrays.
tags: [microphone, polar pattern, cardioid, condenser, dynamic, ribbon, recording, mic array, placement]
load_when:
  - choosing a microphone or a mic array preset for a recorded part
  - placing a simulated mic array for a modelled part
  - a recorded part needs more isolation or more room
---

# Microphones for recorded parts

Your engine does not record real microphones. It renders modelled, sampled, and recorded parts. A modelled part can carry simulated microphone positions (`performance.mic_array`). Report a simulated array as simulated, never as a recording. This page helps you choose a mic type and a pattern for a recorded part, and a position set for a simulated array.

## Polar patterns

`r(theta) = A + B cos(theta)`. Rings at 0, -6, -12, -18 dB. Gold is in phase. Teal is the rear lobe, polarity flipped.

| Pattern | Null at | At 90 degrees | At 180 degrees | -3 dB width | Reach vs omni | Use |
|---|---|---|---|---|---|---|
| Omni | none | 0 dB | 0 dB | 360 degrees | 1.00 times | room, ensembles, natural sound, no proximity effect |
| Wide cardioid | none | -3.1 dB | -8.0 dB | 177 degrees | 1.39 times | acoustic, choirs, open, less off-axis colour |
| Cardioid | 180 degrees | -6.0 dB | silent | 131 degrees | 1.73 times | vocals, most close miking |
| Supercardioid | 126 degrees | -8.6 dB | -11.7 dB | 115 degrees | 1.93 times | live stage, drums, more side rejection |
| Hypercardioid | 109 degrees | -12.0 dB | -6.0 dB | 105 degrees | 2.00 times | max side isolation, aim the rear lobe |
| Figure-8 | 90 degrees | silent | 0 dB | 90 degrees | 1.73 times | Blumlein, two singers face to face |

## Mic types

| Type | Principle | Output | Gain at typical level | Max SPL | Phantom | Sound | Best for |
|---|---|---|---|---|---|---|---|
| Dynamic | coil moves in a magnet | 1-3 mV per Pa | 56 dB | very high, rarely the limit | not needed, harmless | mid-forward, presence peak | snare, toms, amps, live vocals |
| Condenser | diaphragm is a capacitor plate | 8-40 mV per Pa | 36 dB | 125-140 dB, pad for more | 48 V needed | detailed, fast, airy | vocals, acoustic, overheads |
| Ribbon | thin foil in a magnet | 1-2.5 mV per Pa | 58 dB | high, no wind or pops | passive: off. Active: 48 V | smooth, dark, natural top | guitar amps, brass, room, strings |
| Boundary | on a surface | - | - | - | - | no comb from reflections | kick, piano lid, stage |
| Shotgun | narrow at high frequencies | - | - | - | - | - | film dialogue, distant sources |

Move the mic before you reach for EQ. Point the null at the loudest bleed, not just at the source. Flip polarity on bottom and inside mics, then check. Omni has no proximity effect. Use it close for even lows. Turn phantom off on passive ribbons before you patch.

## Stereo techniques

| Technique | Mics | Angle | Spacing | Max time difference | Sound |
|---|---|---|---|---|---|
| XY | 2 cardioids | 90 degrees | 0 | 0 | excellent, tight, focused, narrower |
| Blumlein | 2 figure-8 | 90 degrees | 0 | 0 | good, vivid, lots of room from the rear |
| M/S | cardioid plus figure-8 | 90 degrees | 0 | 0 | perfect mono match. Width set later in the mix. |
| ORTF | 2 cardioids | 110 degrees | 17 cm | 0.50 ms | good, natural width and depth |
| NOS | 2 cardioids | 90 degrees | 30 cm | 0.87 ms | fair, wider, a little more air |
| Spaced pair | 2 omnis | 0 degrees | 60 cm | 1.75 ms | check it. Big, lush, vague centre. |

## Placement by source

| Source | Mic | Where | Move it for |
|---|---|---|---|
| Lead vocal | large diaphragm condenser, cardioid | 15-25 cm, pop filter, level with the mouth | closer for warmth (proximity effect) |
| Acoustic guitar | small diaphragm condenser, cardioid | 15-30 cm at the 12th fret | toward the hole for more boom |
| Guitar amp | dynamic or ribbon | 2-5 cm, edge of the dust cap | centre bright, edge darker |
| Bass amp | large dynamic plus DI | 5-15 cm, on the cone | align the mic to the DI |
| Kick | large dynamic | inside 5-15 cm toward the beater | outside the port for boom |
| Snare | dynamic, cardioid | 3-5 cm over the rim, 30-45 degrees down | rear null at the hi-hat |
| Toms | dynamic or clip-on | 3-5 cm over the rim, 30-60 degrees | aim away from cymbals |
| Overheads | small diaphragm condenser pair | 60-120 cm over the kit | equal distance to the snare |
| Piano | small or large condenser pair | 20-40 cm over the strings, lid open | hammers mean attack |
| Room | omni or figure-8 pair | 2-5 m from the source | higher means less floor bounce |

## Distance and bleed

Inverse square: 2 times the distance is -6 dB. 2:1 is -6.0 dB. 3:1 is -9.5 dB. 4:1 is -12.0 dB. 5:1 is -14.0 dB. 10:1 is -20.0 dB. The 3:1 rule: bleed lands about 9.5 dB down.

## Sensitivity and gain

At 94 dB SPL: 1.5 mV per Pa is -56.5 dBV, gain 58 dB, passive ribbon. 2 mV is -54.0 dBV, 56 dB, dynamic. 8 mV is -41.9 dBV, 44 dB, active ribbon. 12 mV is -38.4 dBV, 40 dB, small condenser. 20 mV is -34.0 dBV, 36 dB, large condenser. 40 mV is -28.0 dBV, 30 dB, hot condenser.
