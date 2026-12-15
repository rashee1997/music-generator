---
title: Vocal chain and pitch
summary: Vocal chain order with starting settings, settings by style, high-pass by voice, retune speed, and pitch and formant recipes.
tags: [vocal, chain, de-esser, pitch correction, autotune, formant, harmonizer, retune, voice]
load_when:
  - building a vocal chain in a preset
  - choosing pitch correction or formant settings for a recorded voice
  - setting a high-pass or a de-esser for a voice type
---

# Vocal chain and pitch

Your rules first: pitch correction runs on a recorded voice part only. It never runs on the modelled choir. At strength 0 it is a no-op. The preset files are `references/data/presets/fx/pitch_correct_natural.json` and `pitch_correct_robotic.json`. This page gives starting settings and recipes. Those files carry the engine values.

## Chain order

| Step | Job | Starting settings |
|---|---|---|
| 1. Clean up | edit, tune, clip gain | breaths at -6 to -12 |
| 2. Cut EQ | high-pass, mud, rings | high-pass 70-120 Hz, 12-24 dB per octave. Mud -2 to -4 dB at 200-400 Hz. Rings -3 to -6 dB, Q 4-8 |
| 3. Compressor 1, peaks | fast, catches peaks | FET, 4:1 to 8:1, attack 1-5 ms, release 40-80 ms, 3-5 dB gain reduction |
| 4. De-esser | tames S, T, SH | 5-9 kHz, -2 to -6 dB on the sibilant only. Male 4-7 kHz. Female 6-9 kHz. Split band. Listen to the sibilant solo. |
| 5. Compressor 2, level | slow, levels phrases | opto, 2:1 to 4:1, attack 10-30 ms, release 100-300 ms or auto, 2-4 dB gain reduction |
| 6. Saturate | density, harmonics | tape or tube, light drive, mix 10-40% in parallel. Level-match before you judge. |
| 7. Tone EQ | presence and air | presence +1 to +3 dB at 2-5 kHz. Air +1 to +4 dB shelf at 10-12 kHz. Body +1 to +2 dB at 150-250 Hz. |
| 8. Reverb send | depth | plate or hall, 1.2-2.5 s. Pre-delay 20-60 ms. Return high-pass 300 Hz, low-pass 8 kHz. |
| 9. Delay send | width, throws | 1/4 or 1/8 dotted, feedback 15-30%. Return high-pass 300 Hz, low-pass 5 kHz. Duck from the dry vocal. |

Order notes: de-ess before the air boost, not after. Pre-delay keeps words clear in a long reverb. Duck reverb and delay returns from the dry vocal. Two gentle compressors beat one working hard. Ride the level first, then compress less. Check the vocal at low volume. Every word should read.

## Settings by style

Values are in `references/data/presets/production/production.json` under `vocal_chain_by_style`. Read them from there. The table below is the summary.

| Style | High-pass | Compression total | De-ess | Reverb | Delay |
|---|---|---|---|---|---|
| Pop lead | 100 Hz | 4:1, 6-10 dB | 3-5 dB | plate 1.5 s, pre-delay 30 ms | 1/4 plus 1/8 dotted throws |
| Hip-hop, rap | 100-120 Hz | 4:1 to 8:1, 8-12 dB | 3-6 dB | room 0.6-1 s, low | slap 80-120 ms, throws |
| R&B, soul | 80-100 Hz | 3:1, 4-8 dB | 2-4 dB | hall 2-2.5 s, pre-delay 40 ms | 1/4, 1/8 dotted, stereo |
| Rock | 100 Hz | 4:1 to 6:1, 6-10 dB | 3-5 dB | plate 1-1.5 s | slap 100-140 ms |
| Ballad | 80 Hz | 2:1 to 3:1, 3-6 dB | 2-4 dB | hall 2.5-3.5 s, pre-delay 60 ms | 1/4, low and long |
| Folk, acoustic | 80 Hz | 2:1, 3-5 dB | 2-3 dB | room 1-1.5 s | rarely, short slap |
| Backing vocals | 150-250 Hz | 4:1, 6-10 dB | 4-8 dB | more than the lead | wider, lower |

## Pitch correction: hard tune and transparent

| Control | Hard tune, T-Pain | Transparent |
|---|---|---|
| Key, scale | exact key, fewer notes | exact key, or MIDI notes |
| Retune speed | 0 ms | 20-50 ms. Ballads 50-100 ms. |
| Humanize | 0 | 20-60 |
| Flex tune | 0, fixes everything | 20-50, keeps scoops |
| Natural vibrato | 0, flattens it | 0, leave it alone |
| Formant | off, the classic tone | preserve on |
| Chain position | first, before compression | first, after clip gain |
| Performance | straight notes, jumps | hand-edit problem notes |

Retune speed in ms: 0 is hard tune, robotic steps. 1-10 is very fast, on slides. 10-25 is tight, pop and rap. 25-50 is natural, most leads. 50-100 is slow, ballads and vibrato. 100 and up is gentle, drift only.

## Semitones, ratio, and cents

Ratio equals `2^(semitones/12)`. Cents equals `1200 * log2(ratio)`. 12 semitones is a ratio of 2. 100 cents is one semitone. Detune of +-10 cents reads as a doubler with no pitch change, ADT width.

| Shift | Use |
|---|---|
| +10 cents detune | doubler, ADT width, no pitch change |
| +3 or +4 semitones | 3rd up, in key if the key is 3 or 4 |
| +5 semitones | 4th up, open harmony |
| +7 semitones | 5th up, power harmony |
| +12 semitones | octave up. Chipmunk unless formants are held. |
| -5 semitones | 4th down, darker double, bigger speaker |
| -12 semitones | octave down. Monster or sub double if held. |
| +24 semitones | 2 octaves up. Squeak or demon. Effect only. |

## Formant recipes

The pitch and formant recipes and retune speeds are in `references/data/presets/production/production.json` under `pitch_and_formant_recipes`. Read the starting values from there.

Pitch moves the note. Formants carry the vowel and the body size. Hold formants to keep the same vowel at a higher note. Move formants with pitch for chipmunk or monster.

| Goal | Pitch | Formant | Note |
|---|---|---|---|
| Octave double up | +12 | held, or -1 | mix -12 dB, high-pass 300 Hz |
| Octave double down | -12 | held, or +1 | mix -12 to -15 dB, low-pass 5 kHz |
| Male to female | +9 | +2.6 | reverse for female to male |
| Child voice from adult male | +12 | +5.3 | from an adult male voice |
| Chipmunk | +7 to +12 | follows pitch | varispeed, tape up |
| Monster, demon | -7 to -12 | follows pitch, or -4 | add distortion, low-pass |
| Bigger, same note | 0 | -1 to -2 | thicker leads, rap |
| Cute, hyperpop chop | +5 to +12 | +2 to +5 | hard tune before it |

## Harmonizer intervals that stay in key

A fixed interval is not in key on every note. Fixed +4 is in key on 3 of 7 notes in a major key. Fixed +3 is in key on 4 of 7. Use a scale-aware harmonizer.

| Sung note in C major | 3rd up | 5th up | 6th up | 3rd down |
|---|---|---|---|---|
| C | E, +4 | G, +7 | A, +9 | A, -3 |
| D | F, +3 | A, +7 | B, +9 | B, -3 |
| E | G, +3 | B, +7 | C, +8 | C, -4 |
| F | A, +4 | C, +7 | D, +9 | D, -3 |
| G | B, +4 | D, +7 | E, +9 | E, -3 |
| A | C, +3 | E, +7 | F, +8 | F, -4 |
| B | D, +3 | F, +6 | G, +8 | G, -4 |

Vocal stack starting values: lead centre at 0 dB. Double left-right 80-100% at -6 to -10 dB, tight edit. 3rd above left 40-70% at -6 to -9 dB, formant -1. 3rd below or 6th right 40-70% at -6 to -9 dB, formant +1, less low end. Octave up centre or wide at -12 dB, formants held, high-pass 300 Hz. Octave down centre at -12 to -15 dB, formants held, low-pass 5 kHz.

## Vocoder, in brief

A vocoder shapes a carrier (a saw chord) with the envelope of a modulator (a voice). Analysis bank: N band-pass filters. Each band feeds a VCA. Synthesis bank: the same N band-pass filters shape the carrier. Sum the outputs. Band count sets the sound: 8 is robotic and blurry, 12 is retro and gritty, 16 is the classic, 20 is clear and smooth, 32 is near speech.
