# VSCO Room & Spectral Audit — recorded samples through the virtual room core

**Scope:** static, read-only analysis of the room, spatialization, velocity and gain-staging paths as they
affect *recorded* acoustic sample libraries (VSCO 2 CE chamber/hall sets), as opposed to single-layer
SF2/GM playback or modelled instruments.

**Method:** source traversal of `scripts/spatial.py`, `scripts/mix_engine/{placement,bus,chains,dsp_utils,mastering}.py`,
`scripts/render_natural.py`, `scripts/family_dsp.py`, `scripts/spatial_engine/hoa.py`, plus the data in
`references/data/presets/families/families.json`, `references/data/mix_defaults.json` and
`presets/mix/default.json`. Numeric claims about filter corners, comb nulls and velocity cutoffs were
computed from those constants.

**What was *not* done:** no audio was rendered or auditioned. The repository holds no `*.wav` and no
`out/` directory, and no VSCO library is installed here, so the user's actual output was not measured.
Every claim about *audible* result is an inference from the DSP, stated as such. Where a finding depends
on whether the library is loaded through the SFZ path or a converted SF2 bank, that dependency is named.

---

## 0. Executive summary

The engine has no representation of an input's dryness. A recorded sample's own hall is treated as part
of the programme material and is fed, unmodified, into **three** independent room generators. Separately,
stereo recordings are collapsed to mono before binaural/HOA placement, and a velocity-brightness law
designed for one-layer SoundFonts is applied to libraries that already carry velocity layers.

Result: four genuine engine faults (F1, F2, F4, F11) account for most of the mud, boxiness and soft-note
veil. Three more (F5, F7, F8) amplify them. Polyphony stealing (F10) is real but conditional and is
*not* the cause of hiss at ten voices.

Priority order is in section 8.

---

## 1. Signal flow as it actually runs for a sampled part

```
score note ─► humanize ─► back-end
                             ├─ sfz:<lib>      → sfizz_render        (no family DSP; optional dynamic_tilt)
                             └─ SF2 / a built bank → tinysoundfont
                                   → family_dsp.apply()
                                       ├─ velocity_attack      (bowed: 45 ms @ pp → 4 ms @ ff)
                                       ├─ velocity_brightness  (LP at h(v)-th harmonic, + saturator)
                                       └─ noise_layer          (bow 2–6 kHz, −42 dB)
                                   → enhance_sf2_dynamics()
                                       └─ dynamic_tilt         (LP on quiet moments, then global RMS restore)
                                   → mechanics.add()           (synthetic bow/key onset noise)
stem ─► chains.process_chain()      gain to −24 LUFS · role EQ (HP 90, −2.5 dB @ 350) · comp
     ─► placement._place()
          ├─ stereo_room  (default ON)  4 image-source taps @ −18 dB, HPF 120 Hz
          ├─ pan (seating) · width
          └─ shared send (0.18 × distance factor) ─► reverb_bus
                                                      IR = 14 ER taps (er.level 0.35) + diffuse tail
                                                      return HP 150 / LP 7500
master ─► section levels · HP 24 Hz · tone EQ · glue · limiter → LUFS target
```

Rooms a single VSCO string stem passes through by default: **(1)** the hall baked into the sample,
**(2)** the four `stereo_room` taps, **(3)** the IR's own early taps plus its diffuse tail. For immersive
outputs, **(4)** the HOA bus image-source taps.

---

## 2. Double-room and reflection stacking

### F1 — The room core treats every input as a 100% dry point source

**Root cause.** There is no `dryness`, `anechoic`, `sample_room` or `room_compensation` term anywhere in
the tree; the only "dry" concept is a *stem* being pre-mix. A wet sample enters all three generators
unchanged. The engine even encodes the opposite assumption as a gate: `project_gate.py:813` **fails** any
track whose SFZ library has `reverb <= 0`, on the grounds that "the libraries are dry and recorded in
different rooms". For a chamber/hall set that premise is false, and the gate therefore forces the
double-room rather than preventing it.

**Symptom.** Boxy, "two halls at once", congestion that grows with note count rather than with the
declared reverb time; the room does not decay like one space.

**Minimal fix.** One scalar, `spatial.input_dryness` (0 = anechoic render, 1 = fully wet recording),
resolved per part with a family/bank default and used as:

```
send        *= (1 - d)
stereo_room  = skip when d > 0.5
space.er.level *= (1 - d)
```

Preset-only equivalent until that key exists, per wet part: `spatial.stereo_room: false`, `reverb: 0.05`,
`space.er.level: 0.0`, `space.send_by_role` at 0.05 for the orchestral roles.

### F2 — Early reflections are built from the already-wet signal, then added on top

**Root cause.** `dry_mono = x.mean(axis=1)` (`placement.py:242`) is taken from the chain-processed stem,
which already contains the recorded room, and `synthesize_early_reflections()` (`spatial.py:463`) builds
its taps from it. The taps are feed-forward (no feedback matrix), so this is not runaway regeneration; it
is the sample's own tail re-delayed at 11/32/41/43 ms and summed again.

**Symptom.** A short roomy slap under every note, thickening that tracks note count rather than the
reverb time.

**Minimal fix.** Gate the generator by `input_dryness` (F1). Otherwise feed it a transient-only copy —
the envelope-follower high-passed signal — rather than the full stem.

### F3 — No per-note tail management

**Root cause.** `trim_tail()` runs once per stem at −62 dB and only trims the end of the file. Nothing
gates a sampled part's release tail between phrases, so ten voices' baked tails plus their reflections
overlap unbounded in the middle of the piece.

**Symptom.** Progressive congestion; the last chord of a phrase is muddier than the first.

**Minimal fix.** An expander in the part's `fx` chain (threshold −55 dB, release ~120 ms) on wet sampled
parts only.

---

## 3. Stereo phase and spatialization mismatch

### F4 — Stereo recordings are collapsed to mono before spatialization

**Root cause.** `x.mean(axis=1)` at `spatial.py:551` (`spatialize_stem`), `:622` (`render_trajectory`),
`:679` (ambisonic encode), `placement.py:211` (HRTF route) and `hoa.py:698` (immersive bus). A stereo
section loses its recorded L/R and ITD, then receives a *synthetic* HRTF or pan.

**Symptom.** Hollow midrange, the section shrinking to a point and being re-widened artificially; phase
wash where the synthetic ITD disagrees with the recorded one.

**Minimal fix.** Route mid/side instead of averaging:

```
M = 0.5*(L+R);  S = 0.5*(L-R)
out_L = M + ISM(M) + S
out_R = M + ISM(M) - S
```

The side image is preserved, the reflection field is common-mode, and no synthetic ITD is imposed on a
recording that already has one. For the HRTF route, `spatial_hrtf.binaural.spatialize_pair()` already
exists (used for immersive beds); route stereo stems through it with `half_width_deg` derived from
inter-channel correlation (`pair_half_width`, `dsp_utils.py:557`).

### F5 — Image-source taps comb-filter the 150–450 Hz window

**Root cause.** A single delayed copy at *T* produces nulls at (2k+1)/2T. With the shipped defaults:

| tap (at 3 m) | delay | nulls in 120–600 Hz |
| --- | --- | --- |
| ground | 11.1 ms | **136, 226, 317, 407, 498 Hz** |
| lateral | 31.9 ms | ripple every **15.7 Hz** |
| ceiling | 40.8 ms | ripple every ~12 Hz |
| rear | 43.1 ms | ripple every ~12 Hz |

`stereo_room.reflection_hpf_hz` is 120 Hz, so none of this ripple is filtered out. Four taps at −18 dB
with 2nd-order low-passes yield a couple of dB of ripple whose period reads as boxy resonance, not as
reverb. The delays scale with distance (`1 + 0.1·d`), so the comb moves when a part is re-seated.

**Symptom.** Cupped-hands tone on chords; a resonance that changes when distance changes but not when
reverb time changes.

**Minimal fix.** `reflection_hpf_hz` 120 → 300 Hz for orchestral material, fewer taps for wet sources
(F1), and mid-only taps (F4) so the ripple cannot decorrelate the side image.

### F6 — Pan (seating) and reflection azimuth are independent

**Root cause.** `presets/mix/default.json` seats `violin: -0.35`, `cello: +0.25`, but `_place()` derives
reflections from `spatial.azimuth` (default 0) while the direct sound is panned from seating. The direct
image sits at −0.35 and its own reflections arrive from centre.

**Symptom.** Image smears between two positions; the room disagrees with the seat.

**Minimal fix.** Derive `az` from `pan` when `spatial.azimuth` is absent (`az = degrees(asin(pan))`), or
set both explicitly on every part.

**Checked and clean.** The `legacy` pan law is a correct constant-power law with exactly 0.00 dB at
centre (verified arithmetically), and sampler oversampling defaults to 2 with `resample_poly` decimation,
so transposition aliasing is not a fault in this chain. `pan_law: "energy"` is available and avoids the
far-channel cut on stereo sources.

---

## 4. Air absorption versus spectral tilt

### F7 — Air absorption is not the cause of the mud; it is the only stage behaving correctly

**Root cause.** `_air_absorb` (`dsp_utils.py:529`, `damp 0.4`, `min_air_cutoff_hz 3200`) is a one-pole
whose corner is `22000 / (1 + 0.4·(d − 1.5))`:

| distance | corner |
| --- | --- |
| 1.5 m | 19.8 kHz |
| 3 m | **13.8 kHz** |
| 5 m | 9.2 kHz |
| 8 m | 6.1 kHz |
| 20 m | 3.2 kHz (floor) |

At ISO 9613-1, 250 Hz absorbs roughly 0.1 dB per 100 m. **Air absorption cannot build up 150–450 Hz.**
The tilt that *sounds* like mud is one-directional and comes from elsewhere:

1. **Reflection material cutoffs** — ground 3200, lateral 2400, ceiling 2800, rear 2000 Hz, all 2nd order,
   so the entire early field is band-limited below ~3 kHz before it is summed.
2. **Reverb return** — `highpass 150` / `lowpass 7500`: removes air, keeps low-mids.
3. **`dynamic_tilt` (`dsp.py:581`)** — removes HF on quiet passages, then restores **total RMS** with a
   single scalar (`y * before/rms(y)`). Every decibel the filter takes off the top is returned as
   broadband gain, i.e. into the low-mids. This stage runs on every SF2 stem of role
   chord/melody/counter/bass.

**Symptom.** Dark and veiled while 200–400 Hz feels loud; soft passages are muddier than loud ones, which
is the opposite of a real ensemble.

**Minimal fix.** (a) `min_air_cutoff_hz` 3200 → 7000 Hz for recorded ensembles so the air law never bites
inside 12 m; (b) give the reflections a `reflection_lp_hz` floor of 6000 Hz; (c) replace the global RMS
restore in `dynamic_tilt` with a peak-based or per-band compensation, or bypass the stage for recorded
libraries (`preserve_spectrum: true`, no `timbre_dynamics`). Do **not** raise the master high-pass
(24 Hz, order 1): it is not the problem and raising it eats the cello/bass fundamental.

---

## 5. Noise floor and polyphony accumulation

### F8 — Synthetic noise layers are added on top of recorded noise

**Root cause.** `families.json` `bowed` declares `noise: {kind: "bow", level_db: -42}`, and
`family_dsp.noise_layer()` (`family_dsp.py:34`) adds band-passed 2–6 kHz noise following the stem
envelope, **independently per channel**, with no velocity scaling. A recorded bowed sample already
contains rosin. `mechanics.add()` adds a second synthetic onset burst per note.

**Symptom.** Hiss/grit that scales with part count and is proportionally worst at *pp*, since the layer is
level-relative to the envelope rather than to velocity.

**Minimal fix.** `noise: null` and `mechanics: false` for sampled (non-bank) parts; keep both for
single-layer banks that need the cue.

### F9 — Per-stem loudness normalisation lifts the floor of every sampled part

**Root cause.** Every stem is soloed to `ref_lufs −24` with `max_boost_db 12` (`chains.py:102`), measured
by `active_lufs` over 400 ms windows above −55 dB. A sampled part's baked room tone is therefore
*included in the loudness target* and boosted with the signal. Ten stems' uncorrelated floors then sum to
about +10 dB, and each has already been reflected and reverbed (F1).

**Symptom.** The mix gets noisier as instruments are added, at constant integrated loudness.

**Minimal fix.** Gate before the measurement (F3), and/or `gain_staging.strategy: "adaptive"` with a
per-role reference for sampled parts so a quiet part is not pushed to a fixed number.

### F10 — Polyphony ceiling: real, but not the cause of hiss

**Root cause.** One track is one 16-channel synth with channel 9 reserved: **15 simultaneously *held*
notes**. `render_natural.py:1245` steals by ending the previous note 2 ms early and increments
`STATS['collisions']`, surfaced as gate row `channels` (`quality_gate.py:208`). Release tails do not
count, because `busy_until` is the note-off.

**Symptom.** Truncated releases and occasional clicks when overlapping sustains in one part exceed 15
voices — not a raised noise floor, and not the ten-voice case.

**Minimal fix.** Split dense divisi across tracks; do not raise polyphony on the GM path.

---

## 6. Velocity and expressive-layer interaction

### F11 — The velocity-brightness law is too aggressive for layered libraries and is anchored to the wrong pitch

**Root cause.** `velocity_brightness` (`family_dsp.py:97`) low-passes each note at the *h(v)-th harmonic
of its fundamental*; bowed ships `h_lo 3`, `h_hi 22`, `drive_k 8.0`. Computed corners:

| note | v20 | v39 | v64 | v100 | v127 |
| --- | --- | --- | --- | --- | --- |
| G3 (196 Hz) | **809 Hz** | **1090 Hz** | 1592 Hz | 2838 Hz | 4312 Hz |
| G4 (392 Hz) | 1618 Hz | 2181 Hz | 3185 Hz | 5675 Hz | 8624 Hz |

A *pp* violin G3 loses everything above ~0.8–1.1 kHz — exactly the 2–6 kHz rosin band that defines a
recorded soft bowed note. On that same note the chain also applies `velocity_attack` (bowed
`ms_soft 45` → 45 ms fade-in at pp), CC11 (`lvl2cc`, `DYN_RANGE_DB 18`, ≈ −9 dB at half level), and, on
the SF2 path, `dynamic_tilt`'s low-pass. Four mechanisms stack on one soft note: **velocity selects the pp
layer, CC11 takes another −9 dB, a 45 ms ramp removes the attack, and a ~1 kHz low-pass removes the
rosin.**

`_note_groups(events, window_s=0.03)` compounds this: notes starting within 30 ms become one group and
the law uses `pmin`, the *lowest* pitch. A close C4–E4–G4 voicing at v≈40 gets a single cutoff of
261.6 × 5.6 ≈ **1.46 kHz applied to the whole chord**, so the G4's second harmonic at 1.57 kHz is cut.
Dense mid-register writing is punished twice — by the voicing and by the law's anchor.

**Symptom.** Soft passages are pure low-mid; the same pitch played inside a chord is duller than played
alone; loud notes gain a synthetic tanh edge from `drive_k 8.0` on top of already-bright `ff` samples.

**Minimal fix.** In order:

1. **Code** — anchor the cutoff to each note's own pitch and take the *maximum* cutoff over overlapping
   notes instead of the minimum pitch.
2. **Data** — for a library with real pp/mf/ff layers, set `families.bowed.velocity_brightness: null` and
   `velocity_attack: null` in the project's family block. The library already performs this job.
3. Keep `velocity_attack` only for single-layer banks.

### F12 — The family law never asks how many layers the bank has

**Root cause.** `family_dsp.apply()` (`family_dsp.py:162`) runs on every SF2 stem
(`render_natural.py:1378`, `:1417`) without consulting the layer count that `sf2_read` / 
`soundbank_audit` already measure (`audit.min_rr`).

**Symptom.** The compensation for a one-layer bank is applied to a multi-layer library, which is the
F11 over-darkening at its widest.

**Minimal fix.** Skip `velocity_brightness` when the resolved bank reports `layers >= 3`. This is the
general form of F11's data fix and removes the need for per-project overrides.

**Backend dependency.** The SFZ path (`_sfz_track`, `render_natural.py:648`) does **not** apply the family
laws — only an optional `dynamic_tilt` when a preset declares `timbre_dynamics`. If VSCO plays through
`sfizz`, F11/F12 do not fire at all and F1–F7 are the entire problem.

---

## 7. DSP fault versus arrangement fault

**Engine faults — reproduce on a single sustained note:** F1, F2, F3, F4, F5, F7, F8, F9, F11, F12.

**Arrangement faults — measured by the engine, fixed in the score:**

| row | what it names |
| --- | --- |
| `pattern_audit.low_interval_mud` (`pattern_audit.py:225`) | close intervals (< 5 semitones) below F3 (MIDI 53) in > 20 % of chords |
| `theory_lil` (Huron) | close thirds/fourths below G3 beating in one critical band |
| `orch.voice_leading`, `orch.range` | parallel motion, range |
| `cochlear_roughness` | beating partials |
| `erb_binaural_masking` | a lead buried inside a bed's critical band |
| `channels` | note stealing inside one track |

None of these can be fixed by EQ, and none of the engine faults can be fixed by revoicing.

### Differential protocol — attribute the mud in four short renders of the same bars

1. **Bypass the room:** `stereo_room.enabled: false`, every `reverb: 0`. Mud gone → F1/F2/F5
   (room-on-room). Still muddy → step 2.
2. **Bypass the family laws:** `velocity_brightness: null`, `velocity_attack: null`, `noise: null`,
   `preserve_spectrum: true`. If only *soft* notes clear → F11. Still muddy → step 3.
3. **Same chord as single notes, then as root-5th-10th.** If only the close voicing is muddy, it is
   `low_interval_mud` — arrangement.
4. **Double the voice count at constant loudness.** If noise and congestion rise but the spectrum does
   not, it is F8/F9 accumulation, not voicing.

---

## 8. What to change first

1. **`input_dryness` (F1/F2/F3).** One scalar removes two of the three rooms and most of the combing.
   This is the change that matches the diagnosis and has the largest effect.
2. **Mid/side reflection routing plus `reflection_hpf_hz: 300` (F4/F5).** Removes the mono collapse and
   the 226 / 317 / 407 Hz null pattern.
3. **Per-note cutoff anchoring and a layer-count guard in the family law (F11/F12).** Removes soft-note
   mud at its source, generally rather than per project.

Then F7(a–c) for the perceived veil, and F8 for hiss.

---

## 9. Limits of this audit

- Nothing was rendered or heard. All audible symptoms are inferred from filter corners, delays and gains.
- VSCO is not installed in this repository, so the library's actual ambience content, layer count and
  microphone distance were not measured; they are taken from the brief.
- Which back-end loads the library (`sfz:` via `sfizz_render`, or a bank built by `soundbank_build.py`)
  changes whether F11/F12 apply. That determines whether these are primary or irrelevant findings.
- The existing `ENGINE_ARCHITECTURE_AUDIT.md` describes the same chain accurately but does not ask
  whether its input is dry; this document exists to answer that question specifically for recorded
  libraries.
