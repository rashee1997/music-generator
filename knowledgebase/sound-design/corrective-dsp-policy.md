---
id: corrective-dsp-policy
title: Corrective DSP on a sampled part - one law per part, and why stacked laws disappear from the measurements
domain: sound-design
status: unverified
sources: [internal_engine_measurements]
used_by: [scripts/treatment.py, references/data/presets/treatment/treatment.json, scripts/render_natural.py, scripts/family_dsp.py, scripts/dsp.py, references/data/mix_defaults.json]
updated: 2026-12-04
---

> **Starting values.** The numbers in `references/data/presets/treatment/treatment.json` are the engine's own starting
> values, not measurements of any instrument. The one claim here that is not a matter of taste is the arithmetic in
> section 3: two level-compensated stages on one stem cannot be detected by any level-based gate row.

# Corrective DSP on a sampled part

## 1. Why a one-layer bank needs a stand-in at all

A General MIDI or single-layer SF2 patch maps velocity to gain. Measured on GeneralUser-GS, velocity 127 to 60 is
about -6.5 dB with the spectral centroid unchanged (x1.000): a soft note is the same timbre, quieter. A real player
does not do that - a trumpet's spectral slope flattens as it gets louder (Fletcher et al. 1999 measure roughly
-30 dB/octave at a low level against -10 dB/octave at a high one), and a bowed string's centroid rises with bow force
(Schoonderwaldt 2009). So a bank part needs something to put that coupling back.

There are five stand-ins in the engine, and each one is a separate primitive:

| stage | primitive | what it stands in for |
|---|---|---|
| brightness | `dsp.dynamic_tilt`, `family_dsp.velocity_brightness` | the missing bright velocity layer: a soft passage is darker |
| saturation | `dsp.envelope_saturate`, `family_dsp.brass_flare` | harmonics that appear with level, not only amplitude |
| attack | `family_dsp.velocity_attack`, `dsp.soften_onsets` | a soft note rises slower than a hard one |
| snap | `dsp.transient_shaper` | the front of a hit, which a one-layer sample repeats identically |
| noise | `family_dsp.noise_layer` | bow friction and breath air, which a dry sample does not carry |

A recorded library (VSCO, a wet SFZ set, a bank with three or more velocity layers) already holds all five. It needs
none of them, and applying them again darkens and slows the take that was recorded for it.

## 2. What a family law is

A declared `family` (`references/data/presets/families/families.json`) brings its own version of the first three
stages plus snap and flare. The family's brightness law is per note - the cutoff is the h-th harmonic of that note's
own fundamental, h following the written velocity - which is strictly better than the stem-wide tilt. The tilt is the
fallback for a part with no family.

## 3. The accumulation problem

Two things made the old render path worse than either law alone:

1. **Stacking.** `render_natural._bank_laws` ran `dsp.enhance_sf2_dynamics` (a stem-wide tilt and saturator) and then
   `family_dsp.apply` (a per-note brightness law, saturator, attack law, noise, snap, flare). A part with a declared
   family got a brightness law twice and a saturator twice.
2. **Level compensation.** Every one of those stages divides its own gain back out, so the stem's RMS, crest and
   integrated loudness do not move. That is the right behaviour for gain staging - and it is exactly why the quality
   gate could not see the damage. Every row that could have caught "this part is dull" reads the same number before
   and after.

The arithmetic: a stage that blends `1 - floor` of the signal into a low-pass at `floor` reduces the high band's share
by roughly `-20 * log10(1 / (1 - floor * (1 - warm_share)))`. Two such stages in series do not add in dB the way two
gains do; they compound, and each one's own compensation hides it. The only defence is a resolver that refuses to run
both.

## 4. The rule

`scripts/treatment.py` resolves one decision per part from `references/data/presets/treatment/treatment.json`:

- one brightness law: the family's `velocity_brightness`, else the stem tilt, else nothing;
- one saturator: a family `flare` or the family law's `drive_k` replaces `envelope_saturate`;
- a stage a family already provides does not also run stem-wide;
- a recorded library runs none of them;
- percussion keeps a snap even with no family, because a sampled hit's front is the part.

After the stages the stem's RMS is restored (clipped to 1 dB), so the treatment changes colour and front, never where
the part sits in the mix. The render prints one `[treatment]` line per part naming the stages and why, so what a part
got is observable in a log rather than inferred from the audio.

## 5. What this does not do

- It cannot re-synthesise a velocity layer. The stand-ins approximate the direction of the change, not the sample.
- It says nothing about whether the result sounds good. Only a listening pass can say that, and `scripts/listen.py`
  is the only one that runs.
- The numbers are starting values. A preset may override every one of them.
