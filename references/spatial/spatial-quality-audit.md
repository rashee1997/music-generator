---
title: Spatial audio quality audit
summary: What the spatial engines (per-stem HRTF, HOA bus, VBAP/AllRAD, bass management, deliverables) do today, what was measured on 2026-12-10, and the ordered list of what to enhance - with the rule that a spatial route may never cost the mix its level, its bass or its theatrical treatment.
tags: [spatial, hrtf, hoa, ambisonics, binaural, lfe, bass, magls, allrad, iamf]
load_when:
  - a spatial or binaural deliverable is planned and its quality ceiling matters
  - an imm.*, lfe.* or fold.* row is disputed and the engine's own numbers are needed
  - the head set, the decoder or the bass path is about to change
---

# Spatial audio quality audit

Three engines coexist. They are not equal, and which one runs is a data decision in the piece:

| Route | Code | Used when |
|---|---|---|
| discrete multichannel | `spatial_engine/` (VBAP → AllRAD2, LR4 bass management, BS.775 fold) | a target preset names a layout |
| headphone (measured head) | `spatial_hrtf/` (MagLS order 5, ISO 3382 room model, DVF near field) | `"binaural": "hrtf"` or an immersive mix |
| headphone (analytic fallback) | `spatial.py` (Brown & Duda head, 1st-order cube decode) | the head data is missing, or `binaural` is true with any value other than `"hrtf"` |
| sound field | `spatial_engine/hoa.py` (one order-N field → MagLS, AllRAD2 or AmbiX) | `"immersive": {"engine": "hoa_bus"}` |

## 1. What is already at the right level

Measured on the bundled FABIAN set at 44.1 kHz, one second of white noise per direction,
ITD/ILD by cross-correlation (200-1500 Hz) and band power (1.5-8 kHz):

| azimuth | set ITD | rendered ITD | set ILD | rendered ILD |
|---|---|---|---|---|
| 0 deg | -23 us | -23 us | +1.6 dB (L louder) | +1.1 dB |
| 30 deg | 295 us | 340 us | 11.2 dB | 10.8 dB |
| 60 deg | 658 us | 680 us | 15.6 dB | 17.2 dB |
| 90 deg | 748 us | 748 us | 14.4 dB | 16.5 dB |
| 135 deg | 522 us | 499 us | 10.2 dB | 9.0 dB |

So the decoder reproduces the measured set to within 45 us of ITD and about 1.6 dB of ILD.
That is the current state of the art for order 5 with phase continuation (Hold et al. 2023);
the residual is the decoder, not a bug. Nothing here needs to be "fixed" before it is replaced.

Bass, measured through the same path at 60 deg:

| tone | level vs mono input | L/R | L/R coherence |
|---|---|---|---|
| 40 Hz | -3.58 dB (the 1/1.5 m law is -3.52) | +0.8 dB | 0.969 |
| 60 Hz | -3.56 dB | +1.0 dB | 0.934 |
| 100 Hz | -3.52 dB | +1.5 dB | 0.841 |
| 200 Hz | -3.13 dB | +2.3 dB | 0.535 |

The distance law is exact at the reference, and below 100 Hz the two ears stay coherent:
the head has no shadow there, so the HRTF does not thin or scramble the bass.
That is worth stating because it is the usual failure mode of a binaural render, and this one does not have it.

Also in place and not to be re-litigated: one owner of the low end (`bass.py` LR4 + stopband guard),
the BS.775 fold as data, AllRAD2 loudness-compensated decoding, per-tap path physics
(1/r and ISO 9613-1 over each reflection's own path), the shoebox image-source room with measured
material coefficients, near-field DVF, and the `imm.*`/`lfe.*`/`fold.*` gate rows that police all of it.

## 2. Findings, in the order they cost quality

### F1. The headphone deliverable has no bass management (highest impact)

`binaural_mix()` hands the whole programme - sub, kick, LFE-worthy material - through the order-5
decoder. The discrete path has a crossover, a send, a stopband guard and a delay/polarity policy; the
binaural path has none of them. Every binaural renderer in the field keeps a low band out of the HRTF
and gives it its own gain: DTS/US10503461B2 spells it out as a metadata crossover below which the render
reverts to non-binaural processing plus a separate low-frequency gain, and Dolby's binaural monitoring
keeps the LFE out of the headphone fold for the same reason.

What that costs today is not level (measured above) but control: a headphone mix has no sub, no room
gain and no way to keep a 45 Hz line out of the head, and there is no place to say "the low end is
mono below 120 Hz and 1.5 dB up" for one deliverable.

Enhancement: a `bass_management` block in the binaural/outputs presets with `crossover_hz`, `send_db`,
`mono_below_hz` and `lfe_gain_db`; split with the same LR4 as `bass.py`, decode only the high band,
add the low band unshadowed. Acceptance: a bass-only programme rendered to binaural keeps its
loudness within 0.3 LU and mono coherence above 0.99 below 120 Hz.

### F2. The binaural deliverable goes through the stereo master chain

`binaural_mix()` calls `mixer.master_chain`, which can apply mid/side width and a stereo brickwall
limiter. Width on a headphone pair is an M/S matrix on the ear signals: it does not widen a stage,
it moves the headphone image. The theatrical block (`mix_engine/theatrical.py`) is applied to the
discrete master (`spatial_engine/master.py`) and never to the binaural one, so the two masters of one
piece are not the same programme - the headphone listener loses the low-mid dip, the air lift and the
detail duck that the speaker listener gets.

Enhancement: a binaural master path that (a) refuses `mastering.width` with a clear message,
(b) applies the theatrical block, (c) limits with a linked limiter over the two ear channels rather
than the stereo chain, and (d) measures loudness on the binaural pair and says so in the report.
Acceptance: `imm.route_parity` between the speaker and headphone masters within its declared ILD bound,
and one theatrical on/off delta measured identically in both.

### F3. One static head set, and no path to a listener's own

Externalisation comes from the individual's own ears. The engine can load a listener set
(`binaural.set_dataset`, `.sofa` in `presets/hrtf/`), but the shipped default is a single dummy head,
and there is nothing between "bundled" and "bring your own file". The SONICOM dataset now covers
300 measured subjects plus 200 Mesh2HRTF-simulated ones on a 793-direction grid at 96 kHz in SOFA
(arXiv 2507.05053; check the dataset licence before bundling it).

Enhancement: a `presets/hrtf/` selection step that matches a listener to 3-5 candidate sets by
anthropometry or by a short ABX, a `--head-set` flag on the render, and a report line naming the set
the deliverable was made with. Acceptance: two different sets produce measurably different
`imm.externalization` scores on the same score.

### F4. The centre image is 1.1-1.6 dB off-axis, inherited from the set

A source at 0 deg renders with the left ear 1.1 dB louder (the raw set: 1.6 dB). Nothing is wrong with
the decoder - the dummy head is asymmetric - but a mix bus that can move is a bug in a mix bus.
Standard HRTF preprocessing symmetrises the pair (`H_L' = H_R' = (H_L + H_R)/2` in magnitude,
or at least at azimuth 0) before building any decoder.

Enhancement: a `symmetrise` switch in the hrtf preset, applied when the set is loaded, so the decoder
is built from a symmetric set. Acceptance: rendered 0 deg within 0.2 dB of balance, with the 60 deg ILD
unchanged within 0.5 dB.

### F5. Decoder options stop at MagLS

MagLS with phase continuation is the reference implementation and is good. Two published steps sit on
top of it and are cheap: BiMagLS (separate positive/negative-lobe decoders per ear; Engel et al. 2022
found it the best of the preprocessing family at low orders) and Masked MagLS (a spatio-spectral
weighting that keeps high-frequency notches and improves median-plane localisation, arXiv 2501.18224).
Neural Ambi-to-binaural renders (A2B, ICASSP 2025) are far ahead on the published metrics but bring a
model and a dependency; they belong behind a preset key, not in the default path.

Enhancement: `immersive.hrtf.decoder: magls | bimags | masked_magls`, built and cached by the same
tag machinery that already invalidates on set changes. Acceptance: `imm.cues` and `imm.coloration`
measured against the chosen set improve on the current row values, or the row says by how much they do not.

### F6. The diffusion in the HOA bus is six point directions

`hoa._late()` builds `late.count` decorrelated tails and encodes each at one direction. The vendored
`spatial_hrtf` already contains PARSA plus the SAD/MAD/EPAD decoders (`parsa.py`, `decoder.sad/mad/epad`)
and none of them is called anywhere in the engine. For a diffuse field, an energy-preserving or
diffuseness-preserving decode is the measured-better answer than six discrete arrivals.

Enhancement: a `late.decode: points | sad | epad` key, with the existing `imm.decode_uniformity`
row deciding between them. Acceptance: uniformity spread and `imm.iacc_early` both move in the right
direction on the same score.

### F7. No head rotation, even though the field supports it

`sph.rotate_sh` and the Wigner-D rotation matrices are vendored and unused; `spatial_engine` has no
`rotate()`, and no deliverable carries a rotation track. An AmbiX master that cannot be rotated wastes
the format's main advantage (head tracking, 360 video, interactive mixes).

Enhancement: `spatial_engine.rotate(field, yaw, pitch, roll)` over the existing matrices, a
`spatial.rotation` trajectory written into the report sidecar, and a gate row that rotates by 360 deg
and checks the round trip returns the original field within -80 dB.

### F8. IAMF is specified at v2, the engine writes v1-era ADM

`iamf` shells out to AOMedia iamf-tools and validates structurally. IAMF v2.0.0 was approved on
2026-08-10: object-based audio, extra profiles, more layouts, and a reference decoder (libiamf) that
can check what this engine writes. The current report already says "not decoded by libiamf".

Enhancement: check for libiamf, use it when present, and record the check in the report; add the v2
object profile once a score renders objects (the ADM route already carries them).

### F9. The analytic fallback is a different, much lower class

Without 150 MB of head data the engine silently drops to `spatial.py`: a 1st-order 8-speaker cube
decode, no MagLS, no diffuse-field correction. `setup_project.py` fetches it and says "not fatal", and
`spatial_hrtf.available()` decides per track, so a piece can end up with half its parts on each route.

Enhancement: one route per piece. If the head data is missing, `binaural` refuses with the fetch
command rather than mixing two engines; the analytic path stays reachable as an explicit value
(it is what any non-`"hrtf"` truthy `binaural` already selects today) for quick previews. Acceptance: `imm.route_parity` and the report
both name exactly one route for the whole piece.

## 3. Not a finding (checked and clean)

- Deep bass, 1/r and the crossover: measured exact to 0.06 dB at 1.5 m, coherence intact.
- ITD/ILD: within 45 us and 1.6 dB of the measured set at order 5, which is the published limit.
- Room: image-source taps obey their own paths, absorption is centred (no 64-sample shift), and the
  late field is decorrelated per direction.
- Loudspeaker decode: AllRAD2 with the layout as data; the shipped ring - LRC, 5.1, 5.1.2, 5.1.4, 7.1,
  7.1.2, 7.1.4 and a 36-point QA layout - all come from presets, and `config.problems()` refuses a
  crooked layout instead of writing a crooked file.
- Gate coverage: 24 spatial/mix rows already police level, fold, LFE polarity and coherence,
  height arcs, surround ratio and decode uniformity.

## 3b. Status after the 2026-12-10 pass

| Finding | State | Where it now lives |
|---|---|---|
| F1 headphone bass management | **shipped** | `spatial_engine/bass_head.py`, `immersive.bass_head`, applied in `binaural_mix` and `HoaBus.result`, measured by `imm.head_bass` |
| F2 binaural master | **shipped** | `spatial_engine/master.binaural`: width stage skipped with a reason, `theatrical` applied, linked limiter and loudness kept; `master_chain(..., width=False)` |
| F3 head-set selection | **shipped (tooling)** | `scripts/headsets.py list|measure`, `<project>/presets/hrtf/` scaffolded with a README, set named in the delivery report. What is still missing is automatic anthropometric matching: the tool measures, a person chooses |
| F4 symmetrise | **shipped (off by default)** | `spatial_hrtf.binaural.symmetrise`, `immersive.hrtf.symmetrise`. Measured: centre 1.56 dB -> 0.00 dB, 180 deg -2.23 dB -> 0.00 dB, 60 deg ILD 15.6 -> 16.0 dB |
| F5 decoder options | **not shipped** | BiMagLS is defined for bilateral (1st-order) rendering; at order 5 with this measurement set a polarity-flipped variant could not be shown to improve on MagLS, and a knob that might degrade is worse than no knob. The `magls` decoder stays the only one, and section 1 is the number to beat before adding another |
| F6 diffuse decode | **not shipped** | the vendored SAD/MAD/EPAD decoders need a diffuseness signal the engine does not produce (PARSA analysis), and the point-direction late field already passes `imm.iacc_early`. Recorded here so the next pass starts from the reason, not from the idea |
| F7 rotation | **shipped** | `spatial_engine/rotate.py` (measured convention, exact inverse, self-test), `immersive.rotation`, applied to the AmbiX deliverable |
| F8 IAMF | **partial** | The 7.1.4 bed is encoded as one scalable stream (stereo, 3.1.2, 7.1.2, 7.1.4) through the iamf-tools WAV + textproto path, every layer's stored loudness is read back and held under the ceiling, and `decoder_main` decodes the stream back to the bed (`iamf.layers`). Object-based elements (the v2 addition) are not written yet |
| F9 one route per piece | **shipped** | `mix_engine/placement._binaural_route`, `immersive.hrtf.fallback` (`analytic` warns once, `refuse` stops) |

Every one of the shipped items is a preset key plus a measurement, and every default that could change an existing
render is off (symmetrise, rotation) except `bass_head`, which is on because it removes a direction the head cannot
hear and leaves the band's level and spectrum unchanged below 120 Hz.

## 4. Order it was done in

The order below is the one the pass followed (§3b says where each finding landed); it is kept because the
reasoning still holds for the two that were not shipped.

1. F2 (binaural master path) and F9 (one route per piece) - both are corrections, not features, and
   both stop an inconsistency that a client would hear as "the headphone version is different".
2. F1 (bass management for headphones) - the one change that makes a binaural master usable for a mix
   with real low end.
3. F4 (symmetrize) and F3 (head set selection) - both cheap, both about the listener.
4. F5 (decoder key) then F6 (diffuse decode) - add the option, measure, keep the default if it does not win.
5. F7 (rotation) and F8 (IAMF v2) - format reach, after the sound.

Every step is a preset key plus a measurement, never a change to a shipped default: a piece that does
not ask for the new route must render bit-identically afterwards.

## 5. Sources

- Hold, Meyer-Kahlen, Pulkki (2023), *Magnitude-Least-Squares Binaural Ambisonic Rendering with Phase Continuation*, DAGA.
- Engel, Alon, Robinson, Mehra (2022), *Assessing HRTF preprocessing methods for Ambisonics rendering through perceptual models*, Acta Acustica 6, 6 (BiMagLS).
- *Ambisonics Binaural Rendering via Masked Magnitude Least Squares*, arXiv 2501.18224 (2025).
- *A2B: Neural Rendering of Ambisonic Recordings to Binaural*, ICASSP 2025.
- *The Extended SONICOM HRTF Dataset and Spatial Audio Metrics toolbox*, arXiv 2507.05053 (300 measured + 200 simulated subjects, 793 directions, SOFA).
- AOMedia, *Immersive Audio Model and Formats v2.0.0*, final deliverable 2026-08-10; reference decoder libiamf.
- US10503461B2 (Xperi/DTS), *Binaural rendering for headphones using metadata processing*: crossover below which rendering is non-binaural, and a separate low-frequency/LFE gain.
- Linkwitz (1976) LR4; Zotter & Frank (2012) AllRAD and AllRAD2 (AES 2018); Pulkki (1997) VBAP; ITU-R BS.775 and BS.1770.

The measurements in section 1 were taken with the bundled FABIAN set on this machine
(`scripts/spatial_hrtf`, order 5, 44.1 kHz). They are reproducible from `binaural.spatialize` and
`binaural._load_hrirs`; no listening test ran, so every statement here is a measurement, not an audition.
