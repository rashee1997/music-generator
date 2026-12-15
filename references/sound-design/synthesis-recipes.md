---
title: Synthesis recipes
summary: Waveform harmonics, filter slopes, envelope starting values, LFO targets, and patch recipes for supersaw, Reese, wobble, pluck, pad, and 808.
tags: [synthesis, waveform, filter, envelope, adsr, lfo, supersaw, reese, wobble, 808, patch]
load_when:
  - designing a synth preset or a modelled instrument colour
  - choosing a waveform, filter slope, or envelope shape
  - building a supersaw, Reese, wobble, pluck, pad, or 808 patch
---

# Synthesis recipes

Numbers here are starting values for a preset. A modelled instrument in this skill is JSON data, not code. See `scripts/instrument_synth.py`. Every preset cites its sources. This page gives starting points. It does not replace a citation.

## Waveforms

| Waveform | Harmonics | Sound | Use |
|---|---|---|---|
| Sine | fundamental only | pure, round, no edge | sub bass, 808, kick body, test tones |
| Triangle | odd only, falling fast | soft, mellow | flutes, soft leads, chiptune bass |
| Saw | all harmonics, falling slow | bright, buzzy, rich | strings, brass, supersaw, Reese |
| Square | odd only | hollow, woody, reedy | clarinet, chiptune, hollow bass |
| Pulse | depends on width, 25% has no 4th or 8th | thin, nasal | retro leads, PWM pads |
| Noise, white | flat | hiss, bright | hats, snares, risers, wind |
| Noise, pink | -3 dB per octave | even hiss | room tone, soft noise |

## Filters

| Filter | Sound |
|---|---|
| Low-pass | darkens. The main synth tone control. |
| High-pass | thins. Clears lows from pads and layers. |
| Band-pass | telephone, radio, focused leads. Q near 2. |
| Notch | cuts one band. A phaser moves several notches. |
| Comb | peaks every 1000 Hz at 1 ms delay. Flanger. |
| Formant | vowel peaks. "Ah" formants sit near 730, 1090, and 2440 Hz. |

Slope decides how fast the level falls past the cutoff. 6 dB per octave is one pole, gentle. 12 dB is two poles. 18 dB is three poles, 303-like. 24 dB is four poles, Moog-like ladder.

Resonance peaks at the cutoff. On a 2-pole low-pass: Q 0.707 is -3 dB at cutoff. Q 1 is 0 dB. Q 2 is +6 dB. Q 4 is +12 dB. Q 8 is +18 dB. Q 16 is +24 dB.

Key tracking: at 100% tracking, the cutoff doubles per octave. At 50% it rises by half that. On a 1 kHz cutoff at C4: 50% gives 354 Hz at C1, 500 Hz at C2, 707 Hz at C3, 1 kHz at C4, 1.4 kHz at C5, 2 kHz at C6. At 100% it gives 125 Hz, 250 Hz, 500 Hz, 1 kHz, 2 kHz, 4 kHz.

## Envelopes (ADSR)

Attack, decay, sustain level, release.

| Patch type | Attack | Decay | Sustain | Release | Also |
|---|---|---|---|---|---|
| Pluck | 1 ms | 250 ms | 0% | 150 ms | filter envelope 50-70%, decay 150-300 ms |
| Stab | 2 ms | 180 ms | 15% | 120 ms | filter envelope 40-60%, decay 100-200 ms |
| Bass | 2 ms | 300 ms | 70% | 40 ms | filter envelope 20-40%, decay 200-400 ms |
| Lead | 10 ms | 250 ms | 75% | 200 ms | vibrato 5-6 Hz, delayed 300 ms |
| Pad | 1.2 s | 1.5 s | 80% | 2.5 s | slow LFO on cutoff, 0.1-0.3 Hz |

## LFO targets

| Target | Effect | Rate starting value | Depth starting value |
|---|---|---|---|
| Pitch | vibrato | 5-6 Hz, delayed | +-10 to 50 cents |
| Cutoff | wobble, wah | 1/4 to 1/16 synced | 30-100% |
| Amplitude | tremolo, gate | 1/8 to 1/16 synced | 50-100% |
| Pan | auto-pan | 1/2 to 2 bars | 30-80% |
| Pulse width | PWM chorus | 0.2-1 Hz free | 10-40% |
| Wavetable | morph, motion | 1-4 bars | 25-100% |
| Fine tune | analog drift | 0.05-0.3 Hz | +-3 to 8 cents |

LFO rate in Hz from tempo: Hz equals BPM divided by 60, times beats per cycle. At 120 BPM: one bar is 0.50 Hz, one half bar is 1.00 Hz, one quarter is 2.00 Hz, one eighth is 4.00 Hz, one 16th is 8.00 Hz.

## Patch recipes

The starting values for each patch are in `references/data/presets/production/production.json` under `synthesis_recipes`. Read them from there before you write the preset. The table below is the summary.

| Patch | Oscillators | Filter | Envelope | Modulation | FX |
|---|---|---|---|---|---|
| Supersaw | 7 saws, detune +-15 to 30 cents, spread 100% | low-pass 24 at 8-12 kHz, high-pass 150 Hz | attack 0-10 ms, sustain 100%, release 300 ms | unison 7, random phase | chorus, reverb, sidechain |
| Reese bass | 2 saws detune +-10 to 25 cents plus sine sub | low-pass 24 at 300-800 Hz, resonance 20% | attack 0, sustain 100%, release 50 ms | slow LFO on detune | distortion, mono below 120 Hz |
| Wobble bass | saw plus square plus sine sub | low-pass 24, resonance 30-50% | attack 0, sustain 100%, release 30 ms | LFO to cutoff at 1/4-1/16 triplet | distortion, OTT |
| Pluck | 2 saws detune +-8 to 12 cents | low-pass 24 at 300-600 Hz | attack 0, decay 250 ms, sustain 0%, release 150 ms | filter envelope 60%, decay 200 ms | 1/8 dotted delay, plate |
| Pad | 3 saws plus triangle, unison 4-8 | low-pass 12 at 2-4 kHz, high-pass 200 Hz | attack 1.2 s, decay 1.5 s, sustain 80%, release 2.5 s | LFO to cutoff 0.1-0.3 Hz | chorus, reverb 4-8 s |
| 808 | sine at the key root, open filter | none, or light high-pass | attack 0, decay 0.5-2 s, sustain 0% | pitch +12 to 24 semitones in 30-80 ms | saturation, glide, mono |

## Synthesis types

- Subtractive: bright oscillator, carved by filter and amp. Minimoog, 1970.
- FM: sidebands at carrier plus or minus n times modulator, sized by Bessel functions. Yamaha DX7, 1983.
- Wavetable: scans single-cycle frames, morphs by position. PPG Wave, 1981.
- Additive: sums sine partials, each with its own level. Hammond drawbars, 1935.
- Granular: replays audio as 10-100 ms windowed grains. Gabor grains, 1947.
- Physical model: Karplus-Strong, delay line at sample rate divided by frequency. 1983.
