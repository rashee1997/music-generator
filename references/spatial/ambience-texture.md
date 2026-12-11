---
title: Ambience texture - recordings, granular clouds, drones and the FDN space
summary: How the engines make a realistic or an ethereal place - recorded beds that never loop audibly, scattered recorded events, granular clouds, breathing drones, and a feedback-delay-network space with shimmer - and the sources behind every number.
tags: [ambience, environment, biome, recorded, field recording, granular, drone, ethereal, shimmer, reverb, fdn, texture, loop, sfx, vocal]
load_when:
  - an ambience, a biome or an effect should play a real recording
  - a place must sound ethereal, dreamlike, vast or unreal
  - a recorded bed is heard looping
  - a choir or an effect needs a long hall or a shimmer of its own
---

# Ambience texture

One module, `scripts/texture.py`, serves four engines:

| Engine | What it uses | Where it is declared |
|---|---|---|
| Ambience (`environment.py`, a `layers` preset) | `recorded_bed`, `recorded_events`, `granular_texture`, `drone_pad` primitives; `space` on a layer or in `blending` | `presets/environments/<name>.json` |
| Biome (`biome/`, a `biome/1` preset) | generator kind `recorded` | `generators[]` of the biome |
| Sound effects (`sfx_engine/oneshot.py`) | `space` on any preset; `recorded.loop` | `presets/sfx/<name>.json` |
| Vocals (`vocals.py`) | `dsp.space` | `presets/vocals/<name>.json` |

Every default in `texture.py` that is not from a source is a **starting value** and its docstring says so. The facts
and their sources are in `knowledgebase/sound-design/ambience-texture.md`.

## 1. Recordings in a project

A recording is kept in the project, never referenced from elsewhere:

```
<project>/sounds/ambience/<environment>/<file>.wav   ambience and biome recordings (the Ambience designer's drop zone)
<project>/sounds/sfx/<effect>/<file>.wav             one-hit effects (the SFX designer's drop zone)
```

Every layer or source that reads files must say `source` (who recorded it, or the library and its page) and `licence`
(the terms it is used under), with an optional `url`. The engine refuses a recording without them, and refuses a file
that is missing, does not decode, or is longer than 10 minutes (`texture.MAX_FILE_S`; a one-hit effect: 60 s).
Read the licence before you bring a file in (CHECKLIST.md §12). A library recorded in a real place already carries its
room: give it no second space unless the piece needs more than the recording has (AGENTS.md: a recorded part is not
re-roomed).

## 2. A recorded bed that never loops audibly

Game audio's answer to repetition is the random container: a pool of clips played in random order, with an option that
no clip plays twice in a row, or that every clip plays once before any repeats (Unity's Audio Random Container: Random
with *Avoid Repeating Last*, Shuffle). A short loop is heard as a loop quickly, so a bed should hold as few
distinguishing features as possible and change constantly (Splice,
Game Developer: Eon Altar).

`recorded_bed` (and `texture.TextureStream`) applies the same idea inside one recording:

- each file is divided into `slots` (8) start regions; a shuffle bag plays every region once before any repeats, and
  never the same one twice in a row across refills;
- each segment is `segment_s` long (4-9 s, starting value: a gesture stays whole, the order is never learned), from a
  random point inside its region;
- segments join with an **equal-power** crossfade (`crossfade_s`, 1.5 s starting value): sin/cos gains keep the summed
  power constant when the two signals are uncorrelated, which two moments of a field recording are;
- the recording's own stereo is kept; `width` scales the side signal (0 mono, 1 as recorded, 2 wider) and `pan` /
  `spatial.azimuth` is a balance, not a re-pan.

A 30 s take therefore yields a bed of any length with no audible seam. A biome `recorded` source uses the same stream,
summed to mono, scaled to `level_db_spl` at 1 m and placed by the biome like a physical source.

## 3. Recorded events

`recorded_events` is the other half of the game-audio recipe: sporadic one-shots over the bed, at random times and
places (Splice; Watch Dogs: Legion's birds and wind over a
continuous bed, A Sound Effect). Each event:

- starts at a Poisson time (`rate_per_min`, at least `min_gap_s` after the last);
- takes a file from a shuffle bag;
- gets a level within `level_range_db`, a varispeed within `varispeed_cents` (pitch and length together, as a tape;
  +-1 semitone starting value) and a side within `pan`;
- sits at a distance within `distance_m`: level as 1/r from the nearest distance, and the air of that distance by
  ISO 9613-1 (`airabs.py`, the preset's `atmosphere`).

## 4. Granular clouds

Granular synthesis builds a sound from short enveloped grains. The documented grain length is 10-100 ms, with 10-30 ms
typical for a dense cloud, at hundreds to thousands of grains per second; grains of similar character fuse into a
pitched sound, varied grains into a noise-like texture, and asynchronous (stochastic) scattering is the form most used
for clouds (Roads, *Microsound*, MIT Press 2001, pp. 20-28; Truax,
SFU Handbook for Acoustic Ecology;
Indiana University CMT).

`granular_texture` is asynchronous granulation:

| Key | Meaning | Default (starting value) |
|---|---|---|
| `grain_ms` | [short, long] Hann grain | 40-120 ms: longer than the dense-cloud range, so a halo stays smooth |
| `density_hz` | grains per second (Poisson) | 30 |
| `pitch_semitones` | the set a grain's transposition is drawn from | [0]; [0, 7, 12] gives a fifth-and-octave halo |
| `jitter_cents` | random detune of each grain | 8 |
| `scan` | source seconds the read head moves per second | 0.25 (0 freezes one moment) |
| `position_jitter_s`, `spread`, `reverse` | scatter in time, stereo width, share of grains backwards | 0.4 s, 0.8, 0 |

Without `files`, the grains are cut from band noise (`band_hz`): glittering air rather than a frozen recording.

## 5. Drones

`drone_pad` holds partials at `ratios` of `root_hz`, each sung by `voices` detuned voices (`detune_cents`), each voice
with its own slow swell (`breathe_hz`, `breathe_depth`) and pitch drift (`drift_cents`), harmonics falling at
`tilt_db_oct`, spread across the field. The defaults (an open fifth stack, -9 dB/octave, swells of 0.03-0.12 Hz) are
starting values: they aim at a sustained layer that is felt more than heard. Choose the root and ratios from the piece's
key; a drone in another key is a decision, not a default.

## 6. The space: an FDN with an optional shimmer

`texture.space` mixes a feedback delay network into a signal (Jot and Chaigne, 1991; J. O. Smith,
*Physical Audio Signal Processing*, "FDN Reverberation"):

- **8 delay lines of mutually prime length** (distinct primes from 29 to 71 ms times `size`): coprime lengths keep the
  lossless network from repeating early and keep the lines' modes apart
  (JOS, choice of delay lengths);
- **Hadamard feedback** (orthogonal, entries +-1/sqrt(8)): every line feeds every other, so echo density builds fast and
  the loop is lossless before absorption;
- **Jot's absorption per line**: g = 10^(-3 M / (T60 fs)) and a one-pole low-pass with pole
  p = ln(10)/4 * log10(g) * (1 - 1/a^2), a = T60(high)/T60(DC) (`hf_ratio`), so the DC decay is `rt60_s` and the top
  decays in `hf_ratio` of it. Measured here (hf_ratio 1): a 2.0 s request decays in 2.00 s (EDC slope, -5 to -35 dB);
- two Schroeder allpasses (4.7 and 11.3 ms, gain `diffusion`) diffuse the input first; `predelay_ms`; `low_cut_hz`
  keeps the wash off the bass;
- the wet signal is scaled by a fixed gain (1 / the energy of the network's impulse response), so the space is linear:
  in a `layers` preset every part gets the shared `blending.space` and the parts still sum to the bed.

**Shimmer** is a pitch shifter inside the reverb's feedback loop: +12 semitones with feedback of 0.5 or more is the
classic bloom (Sound On Sound;
Valhalla Shimmer notes; Eventide's ShimmerVerb puts its
shifters in the loop). Pitch shifting inside an FDN breaks the strict T60 and can alias (Dal Santo and Pi, DAFx 2026), so
`texture.space` unrolls the loop instead: each of `shimmer_passes` passes is the previous tail shifted by
`shimmer_semitones` (an overlap-add shifter, coarse but fine on a diffuse tail), reverberated again and scaled by
`shimmer_feedback`. The halo climbs and decays as the loop would, and the base decay stays the one asked for.

| Key | Range | Starting value |
|---|---|---|
| `mix` | 0-1 (equal-power dry/wet) | 0.3 (vocals: 0, off until set) |
| `rt60_s` | 0.1-60 s | 3 |
| `hf_ratio` | 0.05-1 | 0.5 |
| `predelay_ms` | 0-500 | 20 |
| `size` | 0.25-4 | 1 |
| `diffusion` | 0-0.85 | 0.6 |
| `shimmer_semitones`, `shimmer_feedback`, `shimmer_passes` | -24..24, 0-0.9, 0-4 | 0, 0, 2 |
| `low_cut_hz` | 0-2000 (a 20 Hz floor always applies: the loop gain peaks at DC) | 0 |

## 7. What makes a place ethereal

There is no measured definition; these are design choices, stated as such. An ethereal place in this engine is:

1. a **sustained** layer with no attacks (a drone, a frozen granular cloud, a slowed recording);
2. **slow movement** everywhere: swells under 0.1 Hz, drift of a few cents, grains that scan slowly;
3. **air above the fundamental**: an octave-and-fifth granular halo, a shimmer an octave up;
4. a **long decay** with a soft top (`rt60_s` 5-10 s, `hf_ratio` 0.5-0.7) and a pre-delay that separates the source
   from the wash;
5. **no fixed place**: wide, decorrelated beds and a balance rather than a point.

`references/data/presets/environments/ethereal_veil.json` is the shipped example (drone, granular halo, wind floor,
shimmering hall); every number in it is a starting value, not auditioned. For a realistic place, start from a
recording: a `recorded_bed` of the place, `recorded_events` for what happens in it, and the engine's own primitives
only for what the recording lacks.

## 8. The designers

- **Ambience designer**: a recorded layer or a biome `recorded` source shows a *Recordings* box (source, licence,
  link, the files with a play button, a drop zone and the project's other recordings). Every layer has a *Space of this
  layer* box, and *The place* has *Space of the whole place* (`blending.space`), each with an *ethereal shimmer* and a
  *room* starting point.
- **SFX designer**: *Space of its own* on every effect; a recorded effect has *Fill a long hit unbrokenly (loop)*.
- **Vocal designer**: the `dsp` section shows `space`; set `mix` above 0 to hear it. The stem is padded by the T60
  (up to 10 s) so the tail is not cut at the last note.
