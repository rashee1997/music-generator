---
title: Immersive 3.0 deliverables
summary: One mix delivered at every channel count: rendered mono, the 5.1 and 7.1 families, loudness and limiting of a layout file, the fold-down rows, and CPU or GPU rendering.
tags: [immersive, mono, surround, deliverables, loudness, limiter, gpu, fold-down]
load_when:
  - the piece must exist in mono, 5.1 or any loudspeaker layout
  - a fold.* or imm.loudness gate row fails
  - the render should use a GPU, or more than one core
---

# Immersive 3.0: every channel count from one mix

One mix, one set of per-track decisions, and a summing bus per deliverable. `output_targets` names the formats,
a loudspeaker stereo master first; each extra format is rendered after the first is certified and judged by its own rows.

| Target | Layout preset | Channels, in file order |
|---|---|---|
| `mono` | none | `M` |
| `stereo` | none | `L R` |
| `immersive_5_1` | `itu_bs2051_system_b` | `FL FR FC LFE SL SR` |
| `immersive_5_1_2` | `itu_bs2051_system_c` | the 5.1 ring, then `TFL TFR` |
| `immersive_5_1_4` | `itu_bs2051_system_d` | the 5.1 ring, then `TFL TFR TBL TBR` |
| `immersive_7_1`, `immersive_7_1_2`, `immersive_7_1_4` | `itu_bs2051_system_h`, `_i`, `_j` | the 7.1 ring, then the overhead pairs |

Another layout is a JSON file in `<project>/presets/layouts/` and a target in `<project>/presets/outputs/`: speakers
with azimuth and elevation, a `downmix` pair per speaker, the `lfe`, `reverb`, `decorrelation` and `gate` blocks. No
Python changes. `decorrelation.method` is `allpass` (one section per speaker, the default) or `cascade` (a seeded chain
of `sections` all-passes between `f_lo_hz` and `f_hi_hz`, ducked on transients above `duck_ratio`; it decorrelates the
whole band rather than mostly the top). `spatial_engine.config.problems` names a bad method or an out-of-range value.

**Mono is rendered, never folded.** Adding the two channels of a stereo or headphone master inherits everything that
master did to place its sources: a hard-panned part comes out 3 dB down, a widened part loses what was added out of
phase, a head-filtered source is notched where its two ears disagree. The `mono` target takes every track from the
mixer before pan, width and head filter, applies only the distance laws, and sums. A track that is stereo in itself and
the shared reverb return are averaged, and the level that averaging costs is given back with one gain bounded by the
target's `mono.compensate_max_db`; a part whose channels cancel is not boosted to rescue it. The `fold.mono` row then
says what a listener hears when a device sums the stereo file instead.

**A track with a `pan` and no `spatial` block** sits on a layout's front stage at that pan: full left is the front-left
loudspeaker (`reverb.front_azimuth_max` is the half-width of the front stage). A piece with no 3-D staging therefore
keeps its stereo picture on a layout, and `imm.surround_ratio` reports that nothing is behind the listener.

**Loudness and peaks of a layout file.** A target with `"loudness": {"method": "bs1770_layout"}` is levelled on the
delivered channels with the layout's own `loudness_weight_db`, the low-frequency channel excluded; `"stereo_fold"`
levels it on the two-channel fold instead. `"limiter": {"enabled": true, "lookahead_ms", "release_ms", "oversample",
"max_reduction_db", ...}` puts one linked gain curve on every channel, so the picture does not move when a peak is
caught. When reaching the target would take more than `max_reduction_db`, the programme keeps its dynamics, comes out
under the target and `imm.loudness` says so: lower the target or accept it. With no `limiter` block the file is only
trimmed under its ceiling.

**Where the arithmetic runs.** `render.compute.device` in the mix preset is `auto`, `cpu`, `cuda` or `mps`; the
`MUSICGEN_DEVICE` variable overrides it for one run. `auto` takes a GPU when torch is installed and reports one, and the
CPU otherwise; a device that is asked for and absent falls back to the CPU with a line in `mixer.STATE['compute']`.
The convolutions (head filters, air absorption, the late field) are the work that moves; recursive filters, the
limiter and the sample players stay on the CPU. A CPU render is bit-for-bit independent of this setting. A GPU render
differs from it in the last bits of float32, so the gate certifies the render that was made. `render.mix_workers`
(`auto` or a count) processes that many stems at once; the samples are the same as one after another.

## Limits (state them in the reply)

- The layout positions are the nominal ones of ITU-R BS.2051; the gate windows, the fold coefficients for overhead
  speakers, the limiter times and the fold-down band limits are starting values. None was tuned on a room.
- The `fold.*` rows compare long-term spectra after level matching. They are not a listening test. The
  `channel.virtual` / `channel.bars` rows add a per-bar, per-channel check; for AmbiX they decode to the 36-point
  `ambix_qa_36` virtual array first. That virtual array is an observation grid, not a room.
- The `channel.bars` thresholds are starting values. A deliberate whole-bar accent is not a channel fault; a
  one-bar send, dropout, polarity or pan fault is what the row is for.
- A binaural master summed to one channel is notched by the delay between the ears. That is the head, not a fault, and
  it is why `mono` is its own target.
- A binaural master is a full master, not a monitor: `immersive.bass_head` shares the band below 120 Hz between the
  ears (a head has no shadow there; `imm.head_bass` measures the delivered pair), the `theatrical` block is applied
  before the chain, and `mastering.width` is refused on the pair with a printed reason. The set that rendered it is
  named in the report and can be measured and compared with `python scripts/headsets.py measure <name>`; a listener's
  own set goes in `<project>/presets/hrtf/` (`setup_project.py` writes the README). What none of that does is prove
  the ear it was not measured on: a dummy head is one geometry, and the row reports the bands, not the experience.
- The GPU kernels run only on a machine that has one. A piece certified on the CPU says nothing about the GPU render
  of it until that render is gated too.

## Stereo master: speakers or headphones (`immersive.stereo_decode`)

On the ambisonic engine the two-channel master is decoded from the field once, and the mix preset says how:

| `stereo_decode` | Decoder | Use |
|---|---|---|
| `speakers` (default) | AllRAD to the pair in `immersive.stereo_layout` (default `stereo_bs775`, +-30 deg), no head filter; rear sources mirror to the front pair and `immersive.speaker_height_cue` adds the height band | `master.wav`, and the one `fold.mono` assumes |
| `binaural` | head-filtered (MagLS), ears disagree on purpose | used only by the headphone deliverable (`master_binaural.wav`); set on `master.wav` it is ignored with a note |

On headphones each placed part is head-filtered by its own choice: `"binaural"` true or false with a one-line
`"binaural_why"`, written by the agent beside the part's placement and checked by `preflight.spatial_3d`. A moving
part always is. An older project with no choice falls back to `immersive.binaural_off_roles` (bass, drum, vocal,
drone, environment) with a warning. A part that renders its own room through the head set does not also go to the
shared reverb.

A head-filtered master loses 3-5 dB when its two channels are added, in the 450-1500 Hz band where a lateral source
reaches the ears out of phase. Moving parts toward the centre cut only part of that (measured on one piece: -5.2 to
-4.7 dB); decoding for loudspeakers brought the same piece to +3.1 dB against the 3.5 dB limit. The stereo pair is a
layout preset with `"decode_only": true`: it needs no low-frequency channel and no room return.

`mastering.highpass_order` (default 1) cascades the master high-pass: Pedalboard's filter is first order, so 55-70 Hz at
order 3 is what removes a loud sub from a loudspeaker stereo master. The sub is then carried by the layouts' low-frequency
channel. `master.dc` measures 1 s block means, and a loud 80-120 Hz tone that does not complete its cycles in each block
reads as drift, which is why the high-pass, and not a looser row, is the fix.

## Stereo cues and the crosstalk-cancelled file

On the plain pan route (no head filter), mix preset `stereo_cues` (off by default; `scripts/mix_engine/stereo_cues.py`)
gives a track above ear level a peak near 7.5 kHz scaled by sin(elevation), `height_db` 3 at 90 deg, because Blauert's
8 kHz directional band reads as above. With `object_size`, a `spatial.object` `width_deg` widens the pair and `diffuse`
decorrelates it. Output `stereo_xtc` (`master_xtc.wav`, never a default) is the stereo master with crosstalk cancelled
for a pair at +-30 deg between 200 Hz and 6 kHz, each band's boost capped at `max_gain_db` (9). It is for the centre
seat of that pair only: on headphones or off-axis it sounds worse than plain stereo. The head model is a starting value.
The mixer's speaker preview plays the same height band (`set_height_cue`, `tests/test_immersive_preview.py`).

## Choosing what to render

Each format is its own mixing pass, run one after another after the stereo master is certified, so a render with six formats takes about six times as long. With no format named the default is `stereo` plus `immersive_7_1` (8 channels). `pipeline.py --only <comma list>` renders only those and overrides the score; name `stereo` first because the `fold.*` rows compare every other format with it. A 7.1 file as the only format used to fail three rows on a 117 s cue. Two of them were measurements taken on the wrong basis and are fixed: `master.dc` no longer reads the low-frequency channel (it carries the sub, not the programme), the loudness row reads the basis the master was levelled on (`loudness.method`), and the peak of the two-channel fold is reported INFO instead of failing, because `delivery.true_peak` certifies every delivered channel against the format's own ceiling and a fold is a sum of channels. A genuine clip in one channel still fails `clipping`, so the fix for that is the master chain or the send, never the row. `--only immersive_7_1_2` therefore certifies that format alone; `fold.mono` / `fold.timbre` still compare a format with a stereo master, so a run delivering both keeps `stereo` first.

## Immersive 3.1 deliverables: truthful ADM loudness, `atmos_music`, IAMF

**ADM metadata is now BS.2076-3 (02/2025).** The `audioFormatExtended` version says `ITU-R_BS.2076-3`, and every ADM
file carries a `loudnessMetadata` block. The renderer measures the integrated loudness (BS.1770 on the engine's
constant-power stereo fold) and the maximum true peak on the delivered audio and writes both, with the method named as a
renderer URI (`urn:rashee1997:music-generator:adm-stereo-fold`). This is deliberate: BS.1770-5 Annex 4 notes that object
audio has no loudness of its own, only the loudness of a render, so a number without the renderer would be a claim the
file cannot support. The structural validator rejects a file whose version is not -3 or that has no `loudnessMetadata`.

**`atmos_music` target.** ADM BW64, 24-bit PCM at 48 kHz, integrated loudness ceiling -18 LKFS, true peak -1 dBTP,
duration within 50 ms of the certified stereo master. Those are the public Apple Immersive Audio Source Profile and
Dolby Atmos Music delivery figures. The engine writes and measures an ADM file and checks `delivery.loudness_ceiling` and
`delivery.conform`; it does not encode Dolby Atmos, does not write a DAMF master and is not vendor-certified. The
loudness row measures the engine's own stereo fold, and says so.

**`iamf` target.** The engine renders and masters the 7.1.4 bed the target names (`"bed": "immersive_7_1_4"`) and
the external AOMedia `iamf-tools` encoder writes it as one stream with four scalable layers: stereo, 3.1.2, 7.1.2 and
7.1.4 (`"layers"`). A player takes the largest layer its speakers can use, so the phone and the 7.1.4 room play the same
file, and every lower layer is the encoder's own downmix of the one master (demixing mode 1), never a second mix. The
engine writes the bed as a 24-bit WAV and a textproto (`scripts/spatial_engine/iamf.py`) and runs `encoder_main` on the
pair. It does not hand the encoder its ADM file: the encoder's ADM input expects a RIFF header and refuses BW64.

The encoder measures every layer (BS.1770-4 integrated loudness and true peak) and stores the figures in the stream.
`probe_main` reads them back into the render report (`layers`); if any layer is over the -1.0 dBTP ceiling, usually the
stereo layer, where the downmix sums the room, the bed is turned down by the overshoot and encoded again, once
(`layer_trim_db`). `decoder_main` then decodes the stream twice: the 7.1.4 layer must give back the bed within 8 steps
of 24 bits (LPCM; the demixed channels round), and the stereo layer must measure within 0.5 LU of its declared
loudness. `iamf.layers` fails a layer over the ceiling or a failed decode. No anchored loudness is written: IAMF's
anchors are unknown, dialogue and album, and a musical lead is none of them.

Nothing is vendored. Build iamf-tools and set `IAMF_ENCODER` to its `encoder_main` (or have `iamf-tools-encoder` /
`encoder_main` on PATH); `probe_main` and `decoder_main` are found next to it, or through `IAMF_PROBE` and
`IAMF_DECODER`. Without the encoder the render raises an error naming the tool and writes no file; without the probe or
the decoder the report says what was not checked and `iamf.layers` warns. The stream itself is checked by
`iamf.container` (an IA sequence header, or an ISO-BMFF box); it is not profile-validated here. Both targets are listed
in `render_targets` and can be named in `output_targets` like any other format.

**Loudness range and the lead anchor.** The `loudnessMetadata` block also carries `loudnessRange` (EBU Tech 3342 on the
same stereo fold), and the validator rejects a negative one. The ADM render report adds the lead anchor: the
focus roles present (`anchor_roles`), the loudness of a fold of those objects alone (`anchor_lufs`) and its distance from
the programme (`anchor_ratio_lu`), the figure the `loud.anchor_ratio` row checks on the stereo master. It stays in the
report, not in `dialogueLoudness`, because a sung or played lead is not dialogue.

## Device masters and the impact dip

**`stereo_mobile` and `stereo_night`.** One mix, a copy of the certified stereo master for each device, never one
master squeezed for all of them. The output preset's `dynamics` block names a loudness-range limit (`lra_max_lu`, EBU
Tech 3342): 9 LU for a phone, 6 LU for night listening. `mix_engine/device_dynamics.py` designs a slow curve on the 3 s
short-term loudness around the programme's integrated loudness and picks the smallest ratio whose range fits, then
measures the result and aims lower by what it missed. It never lifts what the range gate leaves out (silence, a fade),
and the file keeps the master's integrated loudness. The phone copy also adds `virtual_bass`: the even harmonics of the
band below 150 Hz from a half-wave rectifier, so a speaker that cannot play the fundamental still carries the bass line.
The plain `stereo`, `binaural` and layout files keep their full range. The render prints the range before and after.

**The impact dip.** With the mix preset's `impact` section on, every track that does not carry a planned hit
(`plan.hits`, type `impact`; the carrying roles are `hit_roles`) dips by `dip_db` over the `lead_ms` before the hit and
comes back from the hit, so its reverb send dips with it. `realism.hit_contrast` measures the step from the 350 ms before
each hit to the 400 ms after it on the master. All of these numbers are starting values until the listening calibration.
