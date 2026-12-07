# STATUS — Green Call and Answer (African deep forest, Western/Afro, A/B of the performance layer)

Brief (user's words): *"create a 30 sec audio with and without new implemnetation ... full culture mix of westrn and
afro , enviroinemnet is african deep forest us realistic ambience fro resarch its"* and *"be creative dont lock into
4/4 , use dynamic 6/8 like that"*.

The deliverable is **one score rendered twice**: `out/green_call_and_answer_v01.wav` with the performance layer OFF
(one take per note, no slurred joins) and `out/green_call_and_answer.wav` (v02) with it ON (three takes, slurs).

## 1. What the piece is

| | |
|---|---|
| Length | 30.0 s exactly (48 quarter beats at 96 bpm) |
| Meter | 6/8 bars 1-9 → **9/8** bars 10-11 → 6/8 bars 12-15, no tempo change |
| Key | D dorian |
| Fusion | Mande jeliya (kora kumbengo, balafon, djembe) against a Western bowed chamber sound (one cello pedal, one violin answer) |
| Focus | melody (the kora carries the cell) |
| Place | Congo-basin forest floor, mid-morning: canopy air, cicada drone, katydid band, leaf drip, distant birds |
| Output | stereo only, -16 LUFS, -1.5 dBTP |

## 2. Craft pass (written before the first note)

1. **The hook** — a four-note cell, A-D-E-D (5-1-2-1), first thing heard, plucked, with the last note landing late in
   the bar. It is the only melodic material in the piece.
2. **The arc** — place (0-7.5 s, forest + kora alone) → call (7.5-16.9, balafon and hands enter, violin answers) →
   answer (16.9-22.5, the *meter* opens to 9/8 as the peak, not the volume) → return (22.5-30, everything thins and the
   forest takes over).
3. **The density map** — 2 voices in A, 4 in B, 6 in C, 2-3 in D. No section adds parts without taking one away.
4. **The lanes** — kora 900 Hz-3.4 kHz (leftfree in the mix intent), balafon 300-1.5 kHz, violin 400 Hz-5 kHz panned
   38°, cello 36-50 MIDI centred slightly right, djembe -62°, shekere +58°, forest bed in the sides.
5. **The contrast** — the peak is a *metric* contrast (9/8) plus a density contrast, not a loudness one; the quiet
   opening and the loud middle differ in both level and density, and the ending returns to the opening's level.
6. **The ending** — one D5 on the kora, left to ring under the cicadas. No fade of a peak, no cadence chord.

### Development plan (a repeat is not a return)

| Where | What happens to the cell |
|---|---|
| bar 1 | statement |
| bar 2 | varied: the first note shortened, the tail note moved to A |
| bar 5 | statement again, but the balafon and hands are under it |
| bar 7 | sequenced up a step (D-E-F-E) |
| bars 8-9 | split: kora takes the descent, the violin takes the answer a fourth below |
| bars 10-11 | inverted and augmented on the violin (D-A-G / F-E-D), while the kora runs birimintingo |
| bars 13-15 | fragmented and inverted on the kora, ending alone on D5 |

## 3. Lessons read and applied (step 3.0)

- **X02** (continuous beds mask the strings): the forest bed is high-passed at 140 Hz and notched -3 dB at 2.2 kHz,
  sits at -13 dB overall and is panned to the sides; the kora's band is left free (`mix_intent.leave_free_hz`).
- **S03** (a tied note leaves a 20-40 ms hole): the cello retriggers every bar instead of tying across the piece.
- **A02** (anything after a rest starts late): the violin's answer begins a quarter beat after the kora's rest opens.
- **P06** (one cause per render): the A/B flips exactly one file.

## 4. The performance declaration under test

`presets/performance/performance.json` — `round_robin.takes: 3`, `variation: 0.22` for the roles `ostinato` and
`counter`; `legato` for `counter` with a 0.12 s window. The two parts that can deliver it are the **modelled** balafon
(`synth:balafon`, `instrument/2`, 3 voices) and the **modelled** violin (`synth:violin`).

`release` and `mics` are **turned off in this project**: the SoundFont parts here (kora on GM harp, cello, djembe,
shekere) play GeneralUser GS, which `soundbank_audit.py` measures at one sample per key with no key-off set, no
transition set and one microphone set. Declaring them would be a promise the bank cannot keep, and
`preflight.performance_features` names each part that asks for one — it did, before the roles were narrowed.

## 5. Gate

Profile `green_call_and_answer` (extends `melodic`, no relaxed row). Predictions made before the first render
(`predicted_gate_conflicts`): `stem.tick` on the shekere/djembe, because a periodic part is the idiom here.

## 6. Failure log

(see below, filled from the two renders)

## 7. What was NOT checked

- Nothing was auditioned: `listen.py` has not been run (it is run at step 9.5 below and reported as such).
- The SF2 bank path's round robin / key-off / legato / multi-mic were **not** exercised in audio, because no bank on
  this machine holds those samples; the model path was.
