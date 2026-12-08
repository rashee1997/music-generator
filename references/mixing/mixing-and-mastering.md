---
title: Mixing and mastering
summary: The whole mix and master path: bus structure, dynamics, space, loudness targets and the embedded checks.
tags: [mix, master, loudness, lufs, true peak, limiter, reverb, depth]
load_when:
  - building or auditing a mix preset
  - loudness or true peak fails
---

# Mixing and mastering

`scripts/mixer.py` does this for you (render_natural.py calls it). Read this page to decide settings, to
fix what `naturalness_check.py` flags, and to mix any stems the user already has
(`python3 scripts/mixer.py stems_dir/ --mix mix.json --out final.wav`).

## 0. Where an effect or ambience sits (preset-driven)

An `sfx:<name>` or `env:<name>` track takes its mix settings from its own preset (`gain_db`, `reverb`, `spatial` with azimuth and distance, `eq`, `hp`, `lp`, `comp`, `duck_by`, `width`, `role`), the same way an instrument does; a key written on the score track overrides the preset, and a shipped default with no mix keys falls back to the role defaults (`fx`, `environment`). Ambience (`env:`) gets the environment treatment in the mixer: level, ducking under the lead, band carving and the ambient gate rows. A one-hit effect is an `fx` stem. So a rain made with a `model_layer`, a creak made with a `model`, and a recorded-and-fitted preset all sit in the mix through the same preset keys.

## 1. Order of operations (what a mix engineer does)

1. **Gain staging** - every stem to the same reference loudness (-24 LUFS), then a role level: melody -3, counter -6, chord -8, pad -11, bass -6, arp -9, drums -7 (dB). Fix balance with these first, EQ second.
2. **Subtractive EQ** - high-pass what does not need lows; cut mud (250-500 Hz); carve 2-4 kHz on accompaniment so the lead/voice is clear; only then add a little presence/air.
3. **Compression** - 2:1 to 4:1, slow-ish attack (15-25 ms) so the pluck/attack survives, release 100-300 ms; 2-4 dB gain reduction is plenty. Bass 3:1, drums 3:1.
4. **Low end** - mono below ~120 Hz; no pad/chord notes below MIDI 48 (C3) unless intended; one instrument owns the sub.
5. **Pan and width** - constant-power pan with orchestral seating (violins left, cello right, bass centre-right); widen pads with a mono-safe decorrelator, never with a delay that cancels in mono.
6. **Space** - one shared reverb bus (convolution with a synthesised impulse response). Return high-passed ~150 Hz and low-passed ~7.5 kHz so the tail adds depth, not mud or hiss.
7. **Ducking** - kick/voice triggers dips on bass/pads/music bed.
8. **Master** - gentle glue (1.6:1, 40 ms attack), tone tilt, limiter, loudness to target, true-peak safe.

## 2. EQ cheat sheet (frequency slots)

| Band | Hz | Do |
|---|---|---|
| Sub | < 60 | only kick/bass; high-pass everything else |
| Bass | 60-250 | bass body, kick thump; keep tidy |
| Mud | 250-500 | the usual problem: cut 2-4 dB on pads/chords/piano (we use -2 to -3 dB around 300-350 Hz) |
| Low-mid / body | 500-1000 | warmth of strings, winds, vocals; cut a little if "boxy" |
| Mids / presence | 1-4 k | where the lead lives and speech intelligibility sits; add +1-2 dB to the lead, cut 2-3 dB from accompaniment (and 3 dB from a music bed under speech) |
| Presence / bite | 4-7 k | attack of strings/guitar/hi-hats; too much = harsh |
| Air | 8-16 k | shimmer: gentle shelf +1-2 dB on lead/overall; low-pass pads ~9 kHz to stay dark |

Per instrument starting points (cut / boost): piano cut 300-400 / boost 3-5 k air; acoustic guitar cut 200-300 / boost 5-10 k sparkle; strings cut 250-400 / boost 3-6 k bow detail; flute cut < 250 (high-pass 250) / boost 3-5 k breath; kick boost 60-80 + 3-5 k click, cut 300-400; snare body 150-250, crack 3-5 k; bass body 60-100, definition 700-1000.

## 3. Loudness and delivery

| Target | Integrated LUFS | True peak | Source |
|---|---|---|---|
| Broadcast, EBU R 128 | -23 | -1 dBTP | EBU R 128 v5 (2023), +-0.2 LU in QC |
| Television, ATSC A/85 | -24 LKFS | -2 dBTP | ATSC A/85:2026-07, +-2 dB |
| Streaming music, AES TD1008 | -16 | -1 dBTP | AES TD1008 (2021); -14 for an album's loudest track |
| Spotify (platform policy, not a standard) | -14, normalised both ways | -1 dBTP; -2 dBTP when hotter than -14 LUFS | Spotify loudness documentation |
| Film / cinematic underscore | -18 to -16 (leave dynamics) | -1.5 dBTP | starting values |
| Music bed under speech (deliver stem) | about -20 to -18 | -2 dBTP | starting values |
| Podcast | -16 | -1 dBTP | starting values |

Apple Music and YouTube publish no music loudness target. The figures commonly quoted for them (-16 and -14) are
third-party measurements, not specifications, so they are not listed as rules. A mix preset can declare which
document it implements with `mastering.standard`; the gate then checks the declared numbers against it. Figures,
tolerances, versions and URLs are in [`delivery-standards.md`](delivery-standards.md).

Never exceed 0 dBFS; measure true peak with oversampling (mixer does). Keep the noise floor below -60 dB. Delivery
sample rate 44.1 kHz (music) or 48 kHz (video, matches picture), 24-bit WAV; export MP3 192-320 kbps only for sharing.
If the target LUFS cannot be reached without squashing a very dynamic piece, the master prints a note - a
natural 18-20 dB crest piece should be a little quieter, not crushed.

## 4. Music under voice-over (OpenMontage, W3C, BBC practice & Commercial Contract)

- **The Voice-Over First Contract:** the contract, its ducking depths and the persuasion rules live in
  [`knowledgebase/genre-and-feel/commercial-promo.md`](../../knowledgebase/genre-and-feel/commercial-promo.md); this section only says how to apply it.
- Voice: high-pass 80 Hz, cut ~500 Hz, boost 2-5 kHz, tame 6-8 kHz sibilance, compress 3:1 (1-5 ms attack, 10-20 ms release).
- Music peak 18-20 dB under the voice when speaking (W3C: 20 dB lower for accessibility; BBC: go a further 4 dB lower than looks right); duck 6-12 dB while speech is active (up to 22 for complex narration).
- Cut 2-4 kHz on the music bed. Use instrumental only. Avoid bright busy hi-hats under speech.
- Steady dynamics: no crescendos that rise over a sentence.
- Whoosh/SFX start 10-20 ms *before* the visual change, SFX 6+ dB under dialogue.
- Test on a phone speaker: if the voice disappears, cut more at 2-4 kHz on the bed and duck deeper.
Use `video-mixer/video_program_mix.py` - it does all of the above and prints how far under the voice the music sits (aim >= 15 dB).

## 5. Reverb, Space & Algorithmic Engines

For pure-Python algorithmic reverb synthesis models and topologies, see [`knowledgebase/genre-and-feel/commercial-promo.md`](../../knowledgebase/genre-and-feel/commercial-promo.md) Section 6.0:
- **Schroeder/Moorer Comb & All-Pass Networks:** Dense natural room diffusion.
- **The Shimmer Reverb Engine:** Granular octave-up pitch-shifted feedback loop ($+12\text{ semitones}$) for ethereal, celestial swells.
- **80s Phil Collins Gated Reverb:** High-energy non-linear cutoff at 220 ms.
- **Infinite Dune / Cathedral Reverb:** Formant-preserving multi-tap golden-ratio delay matrix (230ms, 372ms, 602ms, 974ms) bandpassed strictly to 350 Hz – 2.6 kHz.

| Room | RT60 | Use |
|---|---|---|
| studio / room_warm | 0.5-0.9 s | lo-fi, folk, close and intimate |
| chamber | 1.2 s | acoustic, chamber music |
| plate | 1.8 s | bright pop vocal-style sheen |
| hall | 2.3 s | piano, strings, default natural |
| large_hall | 3.2 s | cinematic |
| cathedral / cave | 5-6.5 s | ambient, dread; use with slow music |

Send levels: lead 0.2, pads 0.3, piano 0.18, drums 0.08, bass 0 (bass and kick stay dry). Longer reverb = slower tempo and
fewer notes, or it smears.

A send pre-delay keeps a part clear of its own tail. `space.predelay_ms_by_role` delays only the send, never the dry
path; 20-80 ms is the practitioner range for a vocal (iZotope, guidance rather than a measured optimum), and the
~30 ms precedence/Haas boundary is the perceptual reason it is audible (AES Convention Paper 10264, 2019).

**Space is a brief decision, not an afterthought.** `room` sets the impulse response; `mix.reverb_return` sets how
much wet signal returns (1.0 is neutral, 1.5 for a "reverb mix", 0.6 dry). `compose.py` sets both from the brief:
`space: large_hall`, or the words `reverb / wet / spacious / distant`, give a 3.2 s hall with a 1.5 return; `dry /
close / intimate` give the dry room. If a slow piece still smears, shorten the room before adding notes, and if a
"reverb mix" still sounds dry, raise the return before changing the room. A reverb tail over 4 s needs a tempo under
about 80 BPM and sparse layers; that is exactly why "slow reverb mix" reads as `dreamy` at 64 BPM and not as a fast
piece with a long tail.

### A part whose samples already carry the room

A recorded library (VSCO 2 CE, a wet SFZ set, a bank built from hall recordings) has the hall on the sample. `scripts/part_profile.py`
resolves every track before the mix, and the render prints the routing once:

```
[mix] project mode hybrid: 6/19 recorded_wet (sfz-backend x 4, library-name x 2)
```

`sf2_dry` is the old behaviour, unchanged: family laws, `dynamic_tilt`, the 120 Hz reflection high-pass, the full send and the
stereo room. `recorded_wet` keeps the recorded room and takes a lighter added one. The numbers are the `recorded_wet` section of
`references/data/mix_defaults.json`:

| Key | Shipped value | What it does |
|---|---|---|
| `input_dryness` | 0.75 | the send and the stereo-room taps are scaled by `1 - 0.75`: the share of the room the recording already holds |
| `skip_stereo_room_above` | 0.5 | above this dryness the stereo-room tap is skipped (the recording's own width stands in for it) |
| `reflection_hpf_hz` / `reflection_lp_hz` | 300 / 6000 | the early-reflection band: above the recorded room's comb nulls, below the dead-air ceiling |
| `min_air_cutoff_hz` | 7000 | the distance law's air-cut floor, so it cannot thin a recorded part's air |
| `tail_gate` | -55 dB, 120 ms, 4:1 | the sample's baked tail is gated before loudness, so the re-levelling does not push it up |
| `max_boost_db` | 6 | cap on the make-up gain a quiet wet stem would otherwise receive |
| `min_recorded_layers` / `library_names` | 3 / `vsco`, `versilian`, `sonatina`, `sso` | what the resolver reads from a bank audit and from a library name |

The engine also skips the synthetic one-layer laws on such a part: its `family` block, `dsp.enhance_sf2_dynamics`, `dynamic_tilt`
and `mechanics.add` exist to make one sample behave like a played note, and a multi-layer recording already does. A stereo sample
stays a stereo pair (both sides at one azimuth on the HRTF, ISM and HOA routes) instead of being averaged to mono and re-panned.

It is not a way to skip the `space`. The preset is still the piece's room and a wet part takes a reduced send of it; what changes is
that the second hall is no longer stacked on the first. Override the detection on the track or its instrument preset only when you
have evidence, never to move a row:

```json
"library_profile": "recorded_wet"   // "sf2_dry", or "auto" (the detection)
"input_dryness": 0.6
```

## 6. Fix table (checker message -> action)

| naturalness_check says | Do this |
|---|---|
| clipped / true peak hot | lower `master.true_peak`, reduce loud stems' `gain_db`, avoid stacking many loud layers |
| loudness far from target | check `master.lufs`; a very dynamic piece may not reach it - accept |
| dynamics barely change | add/steepen the `dynamics` arc; layers with `min` thresholds; reduce compression |
| crest < 9 dB | the master is squashing: lower the LUFS target a little, remove stem compressors (`"chain":"none"` for one stem) |
| mud 250-500 Hz | `"eq":[{"type":"peak","f":320,"gain":-3,"q":1}]` on chords/pad/piano; high-pass pads higher |
| bright / harsh top | `"lp": 9000` on the offender; lower synth/lead level; avoid raw GM synth leads |
| too much sub | `"hp": 40` on non-bass stems; keep bass above MIDI 33 (A1) for small speakers |
| low end wide / mono loss | `"mono_below": 140` on the stem; reduce `"widen"` |
| stereo essentially mono | pan layers differently; raise `"widen"` on pads (0.4-0.7); use a bigger room |
| timing too grid-like | `humanize: "natural"` or `"loose"`; add `rubato` |
| timbre static | add vibrato/expression, layer a second instrument, vary articulation, change texture between sections |

## 7. Stem delivery

If the user will mix elsewhere: `render_natural.py score.json --stems-only --stems-dir stems/` writes one WAV per
track (pre-mix, normalised only by the instrument), and `compose.export_midi(score, "song.mid")` writes the MIDI.
Deliver: master WAV, instrumental/underscore version, stems, MIDI.

## 8. Ambient & Nature Fusion (The 5 Zero-Overlap Blending Laws)

The five zero-overlap laws, the weather and bio-acoustic models belong to
[`knowledgebase/sound-design/sfx-ambience.md`](../../knowledgebase/sound-design/sfx-ambience.md); this section only says how to
place the result in the mix.

1. **The Shared Acoustic Space Rule (Eliminating the Dry vs Wet Perception Gap)**:
   - *Why it sounds artificial:* If the instruments (guitar, flute, drums) sound like bone-dry studio recordings while nature sounds have wide outdoor reverberance, the brain immediately detects two separate unrelated audio files playing at the same time.
   - *The Solution:* Musical instruments and environmental soundscapes must inhabit the EXACT same shared acoustic space (`room` convolution / IR impulse response). When environmental tracks are present, acoustic guitars, flutes, strings, and percussion must send a cohesive portion (0.14–0.28) to the shared room reverb bus (`hall`, `large_hall`, `forest_canopy`). The environmental tracks themselves must also route a moderate send (0.18–0.24) to the shared bus so both music and nature blend into a single physical world.
2. **Dynamic Volume Staging & Macro-Automation**:
   - Nature sounds must act as a subtle background texture (-12 dB to -16 dB relative to lead instruments), never competing as lead elements.
   - *Intro/Outro Swelling:* Nature sounds should swell naturally (+3 to +4 dB) during musical intros (00:00–00:05) and outro decays, and duck automatically into the background as the rhythmic arrangement and drums kick in.
3. **Frequency Niche Allocation (Anti-Hiss & Unmasking)**:
   - *Water & Rain:* High-pass filter at 280–320 Hz to eliminate low-frequency mud and avoid clashing with kick/bass. Gentle low-pass shelf roll-off at 6.8–7.5 kHz to eliminate the constant white-noise hiss wall that blinds hi-hats, shakers, and guitar pick transients.
   - *Mid-Range Lead Scoop:* Ambient beds must scoop 1.5–3.5 kHz (around `LEAD_BAND_HZ`) by 3–5 dB, leaving an open acoustic pocket for the lead flute, solo strings, or vocals.
4. **Avian Syrinx Physical Modeling (Authentic Biological Calls)**:
   - *Why sines sound synthetic:* Simple FM sinusoidal sweeps sound like 8-bit video game beeps. Real birdsong is produced by syringeal labia oscillating in a non-linear limit cycle (Mindlin-Goller dynamics) coupled with dual bronchus biphonation (micro-detuned beating between two independent labial sources), dynamic tracheal/beak acoustic cavity formant tracking, and aerodynamic aspiration breath noise at onset.
5. **Dynamic Sidechain Ducking**:
   - Environmental beds must automatically duck by 2.5–4.5 dB whenever the rhythm section (kick, snare, cajón) or lead melody sounds, allowing the musical groove to breathe naturally without fighting a static noise wall.
6. **Mid-Side Staging**:
   - Keep the phantom center clear and grounded for kick, snare, bass, and lead flute. Distribute ambient beds across the stereo periphery ($W = 1.2\text{--}1.4$), wrapping the listener in an immersive 3D natural envelopment.

## 8b. What the engine can do now, and what is off by default

The shipped default of every strategy (gain staging, dynamics, spectral carving, space and sends, sidechain,
mastering, what is deliberately off) is `references/mixing/mix-defaults-explained.md`. Read it before changing one.

## 9. Spotify Pedalboard DSP Architecture & Broadcast Mastering

The mixing engine ([`scripts/mixer.py`](../../scripts/mixer.py)) uses Spotify's **Pedalboard** library for stem filtering, dynamics and master limiting:

1. **ITU-R BS.1770 Broadcast Mastering via `pb.BrickwallLimiter`**:
   - Enforces a precise true-peak ceiling (e.g. `-1.5 dBTP`) using lookahead delay lines and exponential release envelopes without unwanted makeup gain or hard-clipping distortion.
   - Enables 4x oversampled sidechain analysis (`true_peak=True`) to detect and eliminate inter-sample peaks prior to DAC conversion.
2. **Gated Reverb via `pb.NoiseGate`**:
   - For 80s drums, snare bursts, and modern synthwave: chains `pb.Convolution` (or `pb.Reverb`) into `pb.NoiseGate(threshold_db=-32.0, release_ms=80.0)`, cleanly cutting reverb tails on rhythmic boundaries.
3. **Parallel Processing via `pb.Mix`**:
   - Combines dry stem transients with heavily compressed/saturated wet paths (New York drum compression: `pb.Compressor(threshold_db=-30, ratio=8.0, attack_ms=5)`) for punchy drums and fat bass without destroying dynamic range.
4. **Data Contract**:
   - Pedalboard processes NumPy float32 arrays in `(channels, samples)` shape (`[2, N]`). Scripts automatically handle transposition between Scipy/Soundfile format (`[N, 2]`) and Pedalboard format.


### 8c. Where the EQ comes from, and how many times it runs (traced in `mix_engine/chains.py`)
- A stem gets **one** spectral chain: its `spectral_profile` if it names one, else its role chain (`mixer.spectral_chain`). They never run together.
- An environment preset's own `blending` (high-pass and the vocal-pocket notch, applied in `environment.py`) runs **before** that, inside the environment render. So an ambience stem can hold two notches near 2.2-2.4 kHz: keep the blending notch or the chain's, or move one by a third of an octave.
- A `spectral_profile` belongs to the **stem**, and an environment preset's layers are summed into one stem. A bright layer (insects above 7.2 kHz) therefore shares the stem's chain; give the preset a profile that keeps that band, or set `preserve_spectrum` on the track.
- A project mix preset lists only what differs from the schema. `mix_schema.redundant_chains(mix)` names role chains and profiles that repeat the shipped values; such copies stop following later tuning of the defaults. The scaffold writes every key on purpose (so each is visible); trim the ones you did not change before you rely on a default.

## Section levels (`mastering.section_levels`)

`{"range_db": 10.0, "ramp_s": 1.5}` applies a gain curve from the plan's section `energy` before the limiter loop: range_db between energy 0 and 1, centred
on the duration-weighted mean, ramped at the edges. The loudness target still lands (the converge loop re-levels), so the loud sections stand above the
quiet ones without a louder cue. Off by default. It collides with nothing protected, but check `master.dc`, `dropout` and `fold.timbre` after turning it on.


## 11. The master's low end (high-pass, theatrical tone, virtual bass)

- `mastering.highpass_hz` is the master high-pass and `highpass_order` the number of cascaded first-order stages (6 dB/octave each). The shipped
  default is 24 Hz, order 1. A high-pass at 105 Hz, order 4 (written into one preset script and copied from project to project) removed the
  whole sub and bass of a chase cue: the stems held 22 dB more of 20-80 Hz than the master. `preflight.master_highpass` fails a pitched bass or
  drone part the high-pass takes down by 6 dB or more on 30 % of its notes, and warns above 45 Hz; both numbers are in `constants.json`.
- `mastering.tones.theatrical` is a low shelf (+3 dB at 70 Hz) and a high shelf (+1 dB at 9 kHz); a master picks it with `master.tone`.
- `mastering.virtual_bass` adds harmonics of the 30-90 Hz band at 80-240 Hz, scaled to the sub's own level, so bass is heard on headphones
  and small speakers. It is off unless the preset enables it. Equations and sources: `knowledgebase/sound-design/low-end-and-virtual-bass.md`.

## 12. Where the mixer's numbers live

The shipped defaults are `references/data/mix_defaults.json` (gain staging, dynamics, spectral profiles, space, sidechain, the master chain,
role chains; each section has a provenance line, the loudness profiles are `references/data/master_targets.json`). `scripts/mix_schema.py`
keeps the ranges, the enums and `validate()`. A piece's mix is the project's own preset (`presets.py scaffold mix <name> --project <dir>`): it
lists only what the piece changes, a key it leaves out is the default, and `project_gate` requires the preset to be the project's, not the
shipped one, and described. `presets.py show mix default` prints every key with its shipped value; `scaffold mix --full` writes them all out. The `recorded_wet` section holds the starting values for a part that already carries its room
(see section 5); `scripts/part_profile.py` decides which parts read it and the render logs the project mode. The `hybrid_balance` section holds the measurement settings of `scripts/hybrid_balance.py` (probe velocities and pitch placement, note length, the level under which a note counts as not played, the tolerance, the slope warning, the anchor layer); the renderer never reads it, and a piece overrides it in its own mix preset.

## 13. Mixing techniques as effects (parallel compression, de-essing, gates, saturation, width, delays, resonators)

The mix preset has two effect chains next to the EQ and dynamics. They use the fx engine (`references/sound-design/fx-engine.md`), so every number
has a range and a sentence in `references/data/presets/fx/effects.json` and an unknown effect, key or out-of-range value is a `mix_schema.validate`
problem naming it.

- `"fx": {"*": chain, "@drum": chain, "qf_snare": chain}` in the mix preset: a chain run on a stem after its EQ and dynamics and after the instrument
  preset's own `fx`. `*` is every stem, `@<role>` a role, anything else an instrument name (or one of its base names). All that match run, in that order.
- `"mastering": {"fx": [ ... ]}`: a chain on the summed master, after the tone curve, the glue compressor and the width, before the rest dip, the
  virtual bass and the limiter. Empty by default, so an older master is unchanged.

The effects: `saturator` (tube, tape, soft_clip, hard_clip, fold, diode), `de_esser`, `gate`, `parallel_comp`, `upward_comp`, `band_width`, `tilt_eq`,
`freq_shift`, `resonator_bank`, `ping_delay`; eleven shipped chain presets (`mix_vocal_air`, `mix_new_york_drums`, `mix_tape_glue`,
`mix_mono_low_wide_top`, `mix_ducked_echo`, `mix_key_air`, `mix_tight_gate`, `mix_lift_tails`, `mix_inharmonic_pad`, `mix_fold_grit`, `mix_pulse_dark`)
are starting points to name in a chain. Which to use for which problem:

| Problem | Technique | Not |
|---|---|---|
| A sampled drum is thin and the hits are fine | `parallel_comp` at `mix` 0.3-0.5, `hp_hz` 120-200 | a compressor on the whole part (it flattens the hits) |
| A sparse part's tails and quiet notes disappear | `upward_comp`, `max_gain_db` 6-12 | raising the part's `gain_db` (the peaks go too) |
| A voice or a bright sample is harsh at 4-8 kHz | `de_esser`, then `tilt_eq` or a shelf | an EQ notch over the whole part |
| The room between notes (sample hiss, a reverb tail, a ring) fills the gaps | `gate` with a hold, `sidechain_hp_hz` 80+ | a fade (it takes the notes too) |
| A bed or pad is flat | `saturator` tape or tube at `mix` 0.3-0.6, `freq_shift` 2-4 Hz with `spread` 1, a `resonator_bank` on the key | an EQ boost |
| The low end is wide and fights the mono fold | `band_width` `mono_below_hz` 120-200, `width` 1.2-1.5 above | narrowing the whole part |
| An echo that must not cover the part | `ping_delay` with `duck_db` 8-12 | a send at a fixed level |

Rules: a technique can move a stem's level (the gain staging ran before it), so read the balance and loudness rows after adding one and lower the
effect's `mix` instead of loosening a row; only add one a measured row or a written intent asks for. Research and sources:
`knowledgebase/sound-design/mixing-techniques.md`. Tests: `tests/test_mixfx.py`. Nothing here has been listened to.

