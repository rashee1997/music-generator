---
title: Delay and reverb time by BPM
summary: Tempo based delay and reverb times from formulas, reverb type starting values, and sample rate and bit depth maths.
tags: [delay, reverb, bpm, tempo, pre-delay, decay, sample rate, bit depth, nyquist]
load_when:
  - setting a tempo synced delay or a reverb pre-delay
  - choosing a reverb type and decay
  - choosing a sample rate or a bit depth for delivery
---

# Delay and reverb time by BPM

## Formulas

- Quarter note in ms: `60000 / BPM`. At 120 BPM that is 500 ms.
- Any note: quarter note times its beat count. An eighth is one half. A 16th is one quarter.
- Dotted note: value times 1.5. Triplet: value times 2/3.
- Rate in Hz: `1000 / ms`. 500 ms is 2 Hz.
- Samples: ms times kHz. 10 ms at 48 kHz is 480 samples.

Delay times in ms at common tempos:

| BPM | Quarter | Dotted eighth | Eighth | 16th |
|---|---|---|---|---|
| 60 | 1000 | 750 | 500 | 250 |
| 80 | 750 | 563 | 375 | 188 |
| 90 | 667 | 500 | 333 | 167 |
| 100 | 600 | 450 | 300 | 150 |
| 110 | 545 | 409 | 273 | 136 |
| 120 | 500 | 375 | 250 | 125 |
| 128 | 469 | 352 | 234 | 117 |
| 140 | 429 | 321 | 214 | 107 |
| 150 | 400 | 300 | 200 | 100 |
| 160 | 375 | 281 | 188 | 94 |
| 174 | 345 | 259 | 172 | 86 |

Pre-delay in ms as a note value:

| BPM | 1/64 | 1/32 | 1/2 beat tail end |
|---|---|---|---|
| 70 | 54 | 107 | 1.71 s |
| 85 | 44 | 88 | 1.41 s |
| 100 | 38 | 75 | 1.20 s |
| 120 | 31 | 63 | 1.00 s |
| 140 | 27 | 54 | 0.86 s |

Let the reverb tail end on the note: decay equals tail minus pre-delay. A 1/64 to 1/32 pre-delay keeps the dry attack clear.

## Delay styles

| Style | Time | Feedback | Use |
|---|---|---|---|
| Doubling | 10-30 ms | 0% | thicken a vocal or guitar |
| Haas widening | 5-35 ms, one side | 0% | width, check mono |
| Slapback | 60-140 ms | 0-10% | rockabilly vocals, guitars |
| Rhythmic | 1/8 or 1/4 | 15-35% | groove on the grid |
| Dotted eighth | 1/8 dotted | 20-40% | fills gaps between straight notes |
| Ping-pong | 1/8 or 1/4, left-right | 20-40% | width and movement |
| Dub throw | 1/4 dotted or 1/2 | 40-70% | single words, snare hits, filtered |

Filter the returns: high-pass 150-300 Hz, low-pass 5-10 kHz. Duck delay and reverb returns from the dry vocal. Automate throws: send single words or hits to a long delay.

## Reverb types

| Type | Decay starting value | Pre-delay | Use |
|---|---|---|---|
| Ambience | 0.1-0.5 s | 0-10 ms | glue, no tail |
| Room | 0.3-1.0 s | 0-20 ms | drums, guitars |
| Chamber | 1.0-2.0 s | 10-40 ms | vocals, vintage |
| Plate | 1.0-2.5 s | 10-40 ms | vocals, snare |
| Spring | 1.5-3.0 s | 0 ms | guitar, dub |
| Hall | 1.8-3.5 s | 20-80 ms | strings, pads |
| Large space | 3-6 s or more | 40-120 ms | ambient, throws |

Your room rule still applies: a space declares its decay once. A measured impulse response, a geometry, or a stated decay time. Do not add a second room to a recorded library that already carries one.

## Sample rate and bit depth

Nyquist frequency is half the sample rate. A rate above Nyquist folds back as a false tone (aliasing).

| Rate | Nyquist | Sample period | Common use |
|---|---|---|---|
| 44.1 kHz | 22.05 kHz | 22.7 microseconds | CD, streaming, most releases |
| 48 kHz | 24 kHz | 20.8 microseconds | video, broadcast, games |
| 88.2 kHz | 44.1 kHz | 11.3 microseconds | production, clean 2 times down to 44.1 |
| 96 kHz | 48 kHz | 10.4 microseconds | film, sound design |
| 192 kHz | 96 kHz | 5.2 microseconds | archive, extreme slow-down |

Dynamic range is about `6.02 times bits plus 1.76 dB`. 8-bit is about 50 dB. 16-bit is about 98 dB. 24-bit is about 146 dB. 32-bit float does not clip inside the program. It keeps 24-bit precision at each level.

Delivery rules from the sheet, checked against `references/mixing/delivery-standards.md`:

- Record at 24-bit. Peaks at -12 dBFS still leave about 130 dB of range.
- Dither once, only when you go to 16-bit.
- Never re-encode lossy to lossy. Export from the WAV master.
- Stay at one rate per session. Convert once, at the end.
- Higher rates cut plug-in aliasing. They do not add audible range.
- Upsampling, or MP3 to WAV, adds no detail. It adds size only.

Buffer latency in ms is one way. At 44.1 kHz: 64 samples is 1.5 ms, 128 is 2.9 ms, 256 is 5.8 ms, 512 is 11.6 ms, 1024 is 23.2 ms. At 48 kHz the same buffers are 1.3, 2.7, 5.3, 10.7, and 21.3 ms. Record at 64-128 samples. Mix at 512-1024 samples.
