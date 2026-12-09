# 20 s A/B: SF2 against VSCO, five parts, the same notes

Antigravity 30-50 s (bars of the Orbit section). Five parts from the current arrangement, the same notes, velocities
and humanize in both: `horn_theme` (lead), `strings_theme` (lead, octave above), `cello_pulse` (ostinato),
`brass_low` (bass), `harp_arp` (arp).

- SF2 = `projects/antigravity_theme` instrument presets (GM SoundFont, with `velocity_timbre`).
- VSCO = `projects/antigravity_vsco` instrument presets (VSCO 2 CE through sfz_py, no `velocity_timbre`).

The stems come from `render_natural.build_stems` (the engine). The sum is plain: each part panned by its preset
azimuth, the same for both engines, no room, no EQ, no compression, the total set to -20 dBFS RMS. So every
difference below is the samples and the engine, not the mix.

Files (WAVs are git-ignored and live only in this container):

| file | what |
|---|---|
| `sf2_20s.wav` | SF2, each part at the level its engine gave it |
| `vsco_20s.wav` | VSCO, each part at the level its engine gave it |
| `vsco_matched_20s.wav` | VSCO with each part set to the SF2 part's RMS: the same balance, only the timbre differs |
| `analysis.json` | every number below |

Nobody listened: these are measurements, `listen.py` did not run.

## Per part

| part | engine | RMS dB | velocity->level r | dB per 10 velocity | velocity->brightness r | attack ms | noise floor dB | >4 kHz dB | audible in the mix % |
|---|---|---|---|---|---|---|---|---|---|
| horn_theme (v 64-103, 9 notes) | SF2 | -41.2 | 0.45 | 1.2 | 0.56 | 171 | -25.5 | -39.8 | 59 |
| | VSCO | -30.2 | 0.84 | 1.2 | 0.30 | 180 | -26.0 | -47.6 | 95 (matched 54) |
| strings_theme (v 55-89, 9) | SF2 | -43.2 | 0.51 | 1.6 | 0.44 | 337 | -31.6 | -18.8 | 70 |
| | VSCO | -33.4 | 0.65 | 2.4 | **-0.31** | 284 | -30.0 | -12.3 | 93 (matched 78) |
| cello_pulse (v 37-78, 33) | SF2 | -37.2 | 0.74 | 3.0 | 0.02 | 242 | -28.2 | -45.0 | 75 |
| | VSCO | -38.6 | 0.82 | 2.8 | 0.19 | **107** | **-19.6** | -33.7 | 76 (matched 87) |
| brass_low (v 53-73, 4) | SF2 | -35.4 | -0.36 | -0.6 | 0.73 | 59 | -34.2 | -35.8 | 86 |
| | VSCO | -36.8 | **0.00** | 0.0 | 0.51 | **552** | -31.3 | -34.7 | **59** (matched 84) |
| harp_arp (v 38-64, 68) | SF2 | -38.3 | 0.05 | 0.3 | 0.67 | 78 | -29.4 | -45.9 | 71 |
| | VSCO | **-44.4** | -0.15 | -0.5 | 0.51 | 78 | **-22.5** | -34.0 | **33** (matched 72) |

"Audible %" is the share of a part's energy, in third-octave bands and 85 ms frames, where it is louder than the other four
together. Brightness is the spectral centroid in harmonics of the written pitch, so it does not follow the pitch.
brass_low has 4 notes in the window: its correlations are weak evidence.

## The mix

| | L/R corr | crest dB | 200-500 Hz minus 1-4 kHz dB (mud) | 1-4 kHz share dB | >4 kHz share dB | noise floor dB | 4-30 Hz flutter 60-300 / 300-1.5k dB |
|---|---|---|---|---|---|---|---|
| SF2 | 0.36 | 18.0 | 6.4 | -9.8 | -30.0 | -20.9 | -19.5 / -23.0 |
| VSCO | 0.76 | 15.9 | 3.6 | -7.6 | -19.2 | -23.1 | -17.4 / -21.7 |
| VSCO matched | 0.40 | 14.9 | 4.1 | -8.1 | -24.0 | -19.5 | -15.7 / -19.2 |

Pairs of parts that are both sounding within 6 dB in the same band: 1-12 % of the time for every pair, in both engines.

## What it says

1. **The balance between parts is the biggest difference.** On VSCO the two leads come out about 10 dB above their
   SF2 level relative to the beds, and the harp about 6 dB below. The harp is audible for 33 % of its energy against
   71 % on SF2, and the low brass for 59 % against 86 %. With the part levels matched they come back (72 %, 84 %).
   The preset `gain_db` values were set for the SF2 bank and carried over to a library recorded at its own levels.
   The background is buried by level, not by the notes.
2. **Velocity does not move some VSCO parts.** The low trombone: velocity 53-73 gives 0.0 dB change. The harp:
   velocity 38-64 over 68 notes gives -0.5 dB per 10 velocity, the wrong way. The strings get *darker* as they get
   louder (r -0.31) where SF2 gets brighter (0.44). The SF2 presets had `velocity_timbre` (soft = darker); the VSCO
   presets dropped it, and VSCO CE has few dynamic layers. This is the "velocity clash" you heard: loud and soft
   notes are not told apart the way the score writes them.
3. **The VSCO low brass speaks slowly:** 552 ms from 10 % to 90 % against 59 ms on SF2 (patch `sustain_vib`). A bass
   line that swells into every note smears the bottom.
4. **VSCO carries more noise under the notes** on the cello (-19.6 against -28.2 dB) and the harp (-22.5 against
   -29.4): bow, room and release noise recorded with the samples. Added to the hall the mix puts on top, that is air
   between the notes.
5. **The five-part arrangement is not the problem here:** no pair overlaps more than 12 % of the time on either
   engine, and the VSCO mix is less muddy than the SF2 one (3.6 against 6.4 dB) with more presence. The full piece
   has 22 parts, where the render-11 warnings did find overlaps and three parts below 120 Hz. That is an
   arrangement issue, but a separate one.

**Verdict:** for these five parts it is not the arrangement. It is the VSCO setup: part levels carried over from SF2,
velocity that does not reach the level or the timbre, a slow bass patch and recorded noise. These are preset and
library choices, not an engine fault. The engine plays what the presets ask for.
