# Brief — Black Jaguar Chase (`amazon-jaguar-sf2`)

## What the user asked for
Rebuild this cue from scratch, in this same project, keeping the musical soul that already existed, and update
everything for fully immersive playback: real 3-D space (HOA), not the old per-stem faked elevation. Add custom
instruments, raise the tension, research the idiom on the web, and refresh every document (brief, direction sheet,
research, status). Render stereo first, then immersive 7.1.4.

## The piece in one line
A night-forest pursuit in D minor at 134 BPM: a semitone D–E♭ engine, a stare that builds, a chase, a climax, then
the forest closing over the last breath.

## Kept from the original (the soul)
| | |
|---|---|
| Key / tempo | D minor, 134 BPM, 4/4, 180 beats |
| Form | stare → build → chase → climax → close → outro |
| Engine | the D–E♭ semitone pulse, never resolved |
| Bones | SoundFont orchestra (strings, brass, timpani, bass drum, conga, flute), night-forest bed |
| Restraint | no animal voice, no SFX; the tension is musical |

## What is new
- **Three custom physical-model instruments** (`engine: instrument/2`, not SoundFont), sparse and only on the pulse peaks:
  - `jag_synth_cluster` — bowed cluster, 34 harmonics, overhead tension.
  - `jag_synth_drone` — sine drone with slow wide vibrato, the predator's breath.
  - `jag_synth_breath` — bow-noise breath texture that the jungle breathes through.
- **Common-tone voice leading** across the climax into the close (the D/A frame is held by high strings and horns),
  so the release is led, not teleported.
- **Immersive rebuilt as a real ambisonic field** (see below).

## Spatial spec (this is the part that changed)
| | Old | Now |
|---|---|---|
| Engine | `per_stem` — each stem given an elevation and panned | `hoa_bus`, order 5 — one ambisonic field for the whole piece, decoded once |
| Height | faked per stem (a filter/gain tilt, no real elevation channel) | real spherical harmonics, so the 7.1.4 overhead channels carry actual height |
| Motion | static azimuth per part | `spatial.trajectory` keyframes on two instruments (see below) |
| Delivery | stereo | stereo + 7.1.4 (ITU-R BS.2051 System J), stereo first |

- Field: order 5, allrad decode, binaural stereo decode through the measured FABIAN head set.
- Anchors (held still, ±6°): cello marcato, bass drum, forest bed.
- Movers:
  - `jag_synth_cluster` — quiet and high in the stare, full overhead at the climax.
  - `jag_synth_breath` — enters right and high at the chase, crosses overhead at the climax, falls away left in the outro.
- Heights: cluster 35°, drone 25°, breath 20°, harmonics 30°, forest bed 38°; bass and drums 0° by law (no pinna cue low down).
- Must hear: the cluster overhead at the climax; the forest all around in the outro.

## Constraints
- Byte-identical soul: same key, tempo, form, pulse and orchestral bed.
- No animal sounds, no foley; only musical tension.
- Stereo master is the reference; the 7.1.4 file must fold down cleanly.
- Every earlier stage must pass its gate (project gate, stem gate, mix gate) before a file reaches `out/`.

## Deliverables
- `out/master.wav` — stereo master.
- `out/master_7_1_4.wav` — 12-channel immersive master.
- `stems/` — 21 stems plus `stems.json`.
- `reports/ci_report.json`, `reports/research_amazon_jaguar_chase.md`, `direction/direction_chase.json`, `STATUS.md`.

## Not in scope
Mixing to picture, dialogue, foley, or a music video edit.
