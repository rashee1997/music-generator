# Procedural Audio Engine — Architecture & Realism Audit

**Scope:** static, read-only analysis of the Python audio engine in this repository (branch `feats/sf2-realism`).
**Method:** full source traversal — 551 Python modules / ~132 kLOC, plus the JSON preset tree under `references/data/presets/` and the project presets under `projects/`.
**What was *not* done:** nothing was rendered, no audio was auditioned, no thresholds were changed. Every claim below is read from source; where a behaviour depends on data that is absent at runtime (a bank feature file, a mix-preset key), that is stated explicitly rather than assumed.

---

## 1. Executive Summary & Signal Flow Diagram

### 1.1 What the engine is

A data-driven renderer: a JSON score (`{bpm, ts, key, tracks:[{instrument, role, notes:[{t,d,p,v}]}]}`) is humanised into timed events, dispatched per-instrument to one of six rendering back-ends, summed per track into stereo float32 stems at 44.1 kHz, mixed by a preset-driven bus (gain staging → EQ → dynamics → spatial placement → sidechain → shared reverb), mastered to a LUFS/true-peak target, and finally emitted as stereo, mono, loudspeaker layouts, order-5 HOA, ADM objects or IAMF.

Stack: Python 3.10+, `numpy 2.5.3`, `scipy 1.18.1`, `soundfile`, `pedalboard 0.9.26`, `pyloudnorm`, `tinysoundfont 0.3.7` (C sampler, installed `--no-deps`), `pretty_midi`, `librosa`, `music21`, `h5py`/`requests`/`resampy` for measured HRTFs, and an optional external `sfizz_render` binary for SFZ libraries (`requirements.txt`).

### 1.2 The six rendering back-ends (dispatch is by `instrument` prefix)

| Prefix / condition | Back-end | Sound source |
| :--- | :--- | :--- |
| `synth:<name>` | `scripts/instrument_engine/` via `instrument_synth.py` | physics-based: exciter → modal/formant resonator chain, rendered per note |
| `clone:<path>` | `scripts/clone_instrument.py` | user spectral clone, rendered per note |
| `sfx:<name>` | `scripts/sfx.py` | procedural one-hits (`sound_model` graphs) |
| `env:<name>`, `role: environment` | `scripts/environment.py`, `scripts/biome/` | procedural ambience beds and ecologies |
| vocal presets / `synthesis: formant` | `scripts/vocal_engine/` | LF glottal source → Kelly–Lochbaum tract → formant bank |
| `sfz:<lib>` or a preset with an `sfz` block | `scripts/sfz_render.py` → `sfizz_render` | multisampled SFZ library (external process) |
| **default** | `scripts/render_natural.py` → `tinysoundfont` | SoundFont 2 sample playback (GM, GeneralUser-GS by default) |

The default path — and the one every "MIDI-ish" complaint lands on — is the SF2 path in `render_natural.py`.

### 1.3 End-to-end signal flow

```
 JSON score (scores/*.json)
   │  bpm, ts, key, dynamics[], tempo_points[], humanize, swing, seed, tracks[]
   ▼
 pipeline.MusicPipeline.execute()                        scripts/pipeline.py:677
   ├─ stage1 ingest / brief parse                         :210
   ├─ stage2 preflight_lint (score + presets)             :246
   ├─ stage3 humanize  ──► humanize_engine.tempo_map_for  :273
   ├─ stage4 render stems                                 :287
   │     render_natural.build_stems()                     scripts/render_natural.py:1749
   │       ├─ coupling prepass (opt-in phase correction)  :1584
   │       ├─ per track, per bank, thread pool:
   │       │    humanize_engine.humanize_track()          humanize_engine/track.py:35
   │       │      → events [{t(s), dur(s), p, v, art, c, gl, gs, vd}]
   │       │    dispatch:
   │       │      synth:  instrument_engine.render_events()   instrument_engine/render.py:169
   │       │      env:    environment.render_environment_preset()  environment.py:813
   │       │      vocal:  vocals.render_choir() → vocal_engine/*
   │       │      sfz:    sfz_render.render()             sfz_render.py:260
   │       │      GM:     Voice (tinysoundfont.Synth)      render_natural.py:387
   │       │                 events → sampler.generate() → chunks → np.concatenate
   │       │                 → dsp.enhance_sf2_dynamics → family_dsp.apply → mechanics.add
   │       │    per-stem post: repair_clicks → DC block → _align_onset
   │       │                    → trim_digital_lead → hard cuts
   │       └─ stems{name: (N,2) float32 @ SR=44100}
   ├─ stage5 mix + master                                 :303
   │     mix_engine.bus.mix_stems()                       mix_engine/bus.py:42
   │       per stem: chains.process_chain()               chains.py:150
   │                    (gain_stage → role spectral EQ → eq → comp → fades)
   │                 placement._place()                   placement.py:152
   │                    (width/widen → pan │ binaural/HRTF │ hand-off to HOA bus)
   │       sidechain duck (band-limited mid duck)          bus.py
   │       lead carve (carve_for_lead / apply_lead_carve)  carve.py
   │       sympathetic_bed (opt-in)                        theatrical.py
   │       shared reverb send → reverb_bus() → return      bus.py
   │       sum → 30 Hz DC block
   │     mix_engine.mastering.master_chain()               mastering.py:125
   │       section_levels → HP → tone EQ → glue comp → width → fx
   │       → rest dip → virtual bass → mono-below
   │       → BrickwallLimiter, damped convergence to LUFS target → true-peak trim
   │     finalize_pcm → soundfile.write
   ├─ stage6 CI quality gate (~390 rows)                  quality_gate.py / gate_checks.py
   └─ stage7 package (metadata sidecar, versions)
        │
        └─ render_targets → spatial_engine/render.py
             stereo / mono / 5.1 / 7.1.x (LayoutBus, VBAP + AllRAD2)
             ambix (HoaBus, order 5 = 36 ch)   spatial_engine/hoa.py:498
             adm_bw64 / atmos_music / iamf      spatial_engine/adm.py
             binaural (spatial_hrtf/*, measured HRIRs)
```

### 1.4 Vectorisation, sample rates, channel layout

* One sample rate everywhere: `SR = 44100` (`render_natural.py:83`, `spatial.py:SR`, `mix_engine/core.py:SR`). Higher rates only exist as output conversions (`render_targets`, `stereo_48k`, `atmos_music`).
* Audio is `numpy.float32`, always 2-D `(N, 2)` inside the pipeline. Stems are written/read as float32 (`pipeline.load_stems_from_dir` explicitly reads `dtype='float32'`).
* Processing is **block/array vectorised** in every post-render stage (EQ via `pedalboard`, filters via `scipy.signal.sosfilt/sosfiltfilt`, envelope followers on a control grid `CONTROL_RATE`).
* Processing is **event/sample-loop bound** in the two places that dominate CPU: the per-sample MIDI event loop of the SF2 renderer (§3.1.5) and the per-note control-curve generation inside it.
* Parallelism: one thread per stem (`render_natural._stem_workers` → `resources.stem_workers`), one thread per SFZ track (subprocess), `render.mix_workers` for stems in the mix, `compute.configure()` for CUDA/CPU. A single `tinysoundfont.Synth` is 16 MIDI channels and cannot be shared, so slots are borrowed/returned (`_borrow_synth`, `render_natural.py:239`).
* Oversampling: `render.oversample` re-runs the sampler at `SR × k` and decimates with `scipy.signal.resample_poly` (`Voice._render`, `render_natural.py:431`). Documented reason: `tinysoundfont` resamples with linear interpolation, so transposition images fold back (measured +11 dB >15 kHz from C4→C7 on flute, +19 dB on violin).
* Channel layouts: stereo internally; deliverables are built by dedicated buses — `LayoutBus` (VBAP + LFE + all-pass decorrelation), `MonoBus`, `HoaBus` (order 5, AllRAD2 decode), `AdmBus`.

### 1.5 Primary bottlenecks limiting organic realism (summary; details in §4)

1. **One sample per key, one velocity layer** in the shipped GM bank; `tinysoundfont` maps velocity to plain gain, and the SF2 default velocity→filter-cutoff modulator is not applied. Timbre is invariant with dynamics unless a preset declares a compensating layer.
2. **No closed-loop instrument physics.** Model exciters are generated once and fed into a *fixed, linear* resonator bank; there is no bow/breath/pressure feedback, no nonlinear string or bore, and no structure-to-structure coupling.
3. **Almost every expressive lever is opt-in and absent by default** (round robin, coupling, asynchrony, anticipation, transient variety, sympathetic resonance, HOA, binaural).
4. **Static per-stem mix**: one static EQ/comp curve per role, no per-note automation, masking measured but advisory.
5. **Stereo path is amplitude panning only**; ITD/head-shadow/pinna/image-source room exist but only on the `binaural`/HOA routes.
6. **Per-sample Python event loop + full-length array copies** in the SF2 renderer; velocity-layer emulation multiplies full-track renders.

---

## 2. Core Module Inventory

| File Path | Primary Classes / Functions | Role in Pipeline | Processing Mode |
| :--- | :--- | :--- | :--- |
| `scripts/pipeline.py` | `MusicPipeline`, `execute()`, `stage1_ingest`…`stage7_package_release` | Orchestrator: ingest → lint → humanise → render → mix/master → gate → package | Event / batch |
| `scripts/render_natural.py` | `Voice`, `_render_track`, `render_track`, `build_stems`, `_render_velocity_layers`, `_RoundRobin`, `_borrow_synth`, `lvl2cc`, `_expr_curve` | GM/SF2 track renderer, per-stem post, bank-slot management | Sample (C sampler) + Event (CC/bend) |
| `scripts/humanize.py` | facade re-exporting `humanize_engine.*` | Public humaniser API | Event |
| `scripts/humanize_engine/track.py` | `humanize_track()` | 20-stage event transform: swing → phrases → microtiming → strum → dynamics → pocket → KTH rules → intonation → legato | Event |
| `scripts/humanize_engine/config.py` | `PRESETS`, `TIMING`, `ROLE`, `MOODS`, `JUST`, `DRUM_PUSH`, `DRUM_LIMB` | Humanisation constants (in Python, not JSON) | Data |
| `scripts/humanize_engine/microtiming.py` | `timing_terms()` | Two-scale 1/f jitter + anti-correlated per-limb motor error + shared drift | Event |
| `scripts/humanize_engine/swing.py` | `auto_swing()`, `apply_swing()` | Tempo-dependent swing ratio, role depth, on-beat delay | Event |
| `scripts/humanize_engine/ensemble.py` | `ensemble_expand()`, `asynchrony_field()` | Section players; per-part stable asynchrony | Event |
| `scripts/humanize_engine/coupling.py` | `phase_correction()`, `resolve_block()` | First-order ensemble phase correction (opt-in) | Event |
| `scripts/humanize_engine/pocket.py` | `get()`, `offsets()` | Per-limb groove pocket (timing + velocity) | Data / Event |
| `scripts/humanize_engine/dynamics.py` | `shape_velocity()` | Phrase arch, accents, fractal/percussion coupling, timbre-velocity coupling | Event |
| `scripts/dsp.py` | `enhance_sf2_dynamics`, `dynamic_tilt`, `level_timbre`, `transient_variety`, `soften_onsets`, `register_tone`, `compressor`, `envelope` | Stem-level corrective DSP and shared primitives | Block |
| `scripts/family_dsp.py` | `velocity_brightness`, `velocity_attack`, `noise_layer`, `brass_flare`, `apply()` | Per-note brightness/attack law, bow/breath noise, brass flare, struck snap | Block (per-note curves) |
| `scripts/mechanics.py` | `add()`, `_burst()`, `_table()` | Mechanism noise (key/bow/breath/damper) at onsets/offsets | Event → block |
| `scripts/soundbank.py` | `ensure_soundfont`, `catalog`, `installed_banks`, `bank_key`, `program_for`, `resolve_track`, `SoundFontMissing` | Bank discovery, download, program mapping, family default | Data |
| `scripts/bank_performance.py` | `for_track()`, `for_model()`, `validate()`, `sidecar()` | Round robin / release / legato / mic declaration resolution | Data |
| `scripts/sf2_read.py` | `read()` | Pure-Python `pdta` reader: velocity layers, zones, key ranges | Data (I/O) |
| `scripts/soundbank_build.py` | `build_bank()`, `check_layout()`, `loop_crossfade()`, `_zone_gens()` | Builds multi-layer, multi-bank (RR/mic) SF2 from WAVs | Offline |
| `scripts/soundbank_audit.py` | `centroid_and_air()`, `choose()`, policy walk | Measures layers / centroid ratio / air / sustain per family | Offline |
| `scripts/sfz_render.py` | `midi_for()`, `render()` | SFZ path via external `sfizz_render` (+ CC11/keyswitch/legato MIDI) | Event (subprocess) |
| `scripts/instrument_synth.py` | public `list/check/note/export-sfz/laws`, `preset`, `render_events` | Facade for the modelled-instrument engine | — |
| `scripts/instrument_engine/render.py` | `render_note_v2`, `render_events`, `_voice_audio`, `_gate`, `_ramps`, `ring_s` | Physical-model note/track renderer | Sample (per-mode IIR) |
| `scripts/instrument_engine/excite.py` | `build_exciter`, `vibrato_curve`, `pitch_array`, `velocity_gain_db` | Exciter parameter resolution and velocity laws | Block |
| `scripts/instrument_engine/resonate.py` | `build_stage`, `build_chain`, `ring_s` | Resonator chain assembly, pitch/decay substitution | Data |
| `scripts/sound_model.py` | `excitation`, `modal_bank`, `resonate`, `event_times`, `control_db`, `render` | The DSP kernel library (modal/formant resonators, exciter types, event processes) | Sample / block |
| `scripts/vocal_engine/source.py` | `lf_pulse`, `glottal_source`, `lf_params` | LF glottal source, jitter/shimmer/subharmonics | Sample |
| `scripts/vocal_engine/waveguide.py` | `chain`, `modes`, `kl`, `nasal_chain`, `bandwidths` | Kelly–Lochbaum vocal tract, mode/bandwidth extraction | Sample |
| `scripts/vocal_engine/tract.py` | `resonate`, `bank`, `lock_to_harmonics`, `ring_cluster` | Formant resonator bank, harmonic locking | Block (220) |
| `scripts/vocal_engine/performance.py` | (998 lines) | Phrasing, vibrato, expression, syllable shaping | Event |
| `scripts/environment.py` | `synth_noise_bed`, `synth_resonant_gust`, `synth_rain`, `synth_bird_chorus`, `render_environment_preset` | Procedural ambience primitives and bed assembly | Block |
| `scripts/biome/` | `engine.py`, `ecology.py`, `fauna.py`, `generators.py`, `spatial.py` | Physically-coupled biome ecology and emitters | Block |
| `scripts/phys_core/` | `excite.py`, `resonate.py`, `medium.py`, `propagate.py`, `scene.py` | Shared physical primitives (impact, medium, propagation) | Block |
| `scripts/sfx.py` | `make()` | Procedural one-hit effects | Block |
| `scripts/mix_engine/bus.py` | `mix_stems()`, `process_stem()` | Stem chains, placement, ducking, sends, summing | Block |
| `scripts/mix_engine/chains.py` | `process_chain()`, `gain_stage()`, `spectral_chain()` | Gain staging, role EQ, compression, fades | Block |
| `scripts/mix_engine/placement.py` | `_place()`, `default_spec()`, `_distance()` | Width/widen, pan, distance, binaural route, HOA hand-off | Block |
| `scripts/mix_engine/mastering.py` | `master_chain()`, `section_gain()`, `rest_gain()`, `virtual_bass()` | Master bus: tone, glue, limiter, loudness convergence | Block |
| `scripts/mix_engine/masking.py` | `band_excess_db()`, `describe()` | Critical-band masking measurement (advisory) | Block (analysis) |
| `scripts/mix_engine/theatrical.py` | `sympathetic_bed`, `theatrical_tone`, `theatrical_send_gain`, `_hoa_bus` | Sympathetic resonance, theatrical tone, HOA bus selection | Block |
| `scripts/spatial.py` | `spatialize_stem`, `brown_duda_head_shadow`, `kuhn_itd`, `pinna_spectral_filter`, `synthesize_early_reflections`, `render_trajectory` | Analytical binaural/room spatialiser | Block |
| `scripts/spatial_hrtf/` | `process.py`, `binaural.py`, `decoder.py`, `sph.py`, `parsa.py` | Measured-HRTF binaural, AllRAD/AllRAD2 decoders, spherical harmonics | Block |
| `scripts/spatial_engine/hoa.py` | `HoaBus`, `encode()`, `tap_signals()`, `allrad2_matrix()` | Order-5 HOA field, image-source room taps, speaker decode | Block / row-stream |
| `scripts/spatial_engine/render.py` | `render_stems`, `LayoutBus`, `MonoBus`, `hoa_mix`, `adm_mix`, `binaural_mix` | Deliverable routing | Block |
| `scripts/spatial_engine/adm.py` | `AdmBus` | ADM/BW64 object audio | Block |
| `scripts/presets.py` | `KINDS`, `load`, `get`, `find_instrument`, `validate`, `scaffold` | Preset registry, deep merge, per-kind validation | Data |
| `scripts/mix_schema.py` | `section()`, `with_defaults()`, `validate()`, `comp_params()` | Mix preset schema + shipped defaults | Data |
| `scripts/roles.py` | `canonical()`, `LEAD`, `ALIASES` | One role vocabulary | Data |
| `scripts/stem_cache.py`, `_render_cached` | content-hash stem cache | Skips unchanged tracks | I/O cache |

---

## 3. Deep-Dive Analysis

### 3.1 Procedural Synthesis & DSP Kernels

#### 3.1.1 The default path is sample playback, not synthesis

For a plain instrument name the renderer resolves a GM program + bank (`soundbank.resolve_track`, `soundbank.py:299`), maps it through the bank's `program_map` (`program_for`, `:279`), and plays it through `tinysoundfont`. Everything the engine calls "realism" on this path is applied **after** the sampler, to the finished stem (`dsp.enhance_sf2_dynamics` → `family_dsp.apply` → `mechanics.add`). No oscillator or filter of the engine's own runs per note on this path except the family brightness law's post-filter.

#### 3.1.2 Physics-based modal synthesis (`instrument/2` presets)

An instrument preset is data: `{excite, resonators[], events, velocity, vibrato}` per voice, with per-register patches. The renderer builds `exciter → resonator chain` per note (`instrument_engine/render.py:67`).

**Exciter kinds** (`sound_model.EXCITE`, `sound_model.py:61`; resolved in `instrument_engine/excite.py:34`):

* `impact` — a raised-cosine force pulse of contact time `tau` (`1 − cos(2πt/τ)`, `phys_core/excite.impact_pulse`); a harder blow shortens `tau` (`tau_shorten`) and thus brightens.
* `friction` — the "needle" surface model: a noise profile with power spectrum `|f|^β` read at a contact speed, optional stick–slip at the note's own rate (`slip_hz`), which is what makes a bow or wet finger speak.
* `periodic` — additive: `x = Σ_{h=1..nh} sin(h·φ)/h`, with glide, jitter, `noise_mix` (reed turbulence), `am_hz`/`am_depth` (pulse-train gating for frogs/insects/rattles); `nh` is capped by Nyquist **and** reduced as velocity falls (`brightness`).
* `noise` — white/pink/brown, optionally band-passed, with attack/τ/hold envelope.
* `burst` — a short exponentially decaying coloured cloud (mallet contact, clave click).

**Resonators** (`sound_model.resonate`, `sound_model.py:428`): `modal` banks, `formant` banks, `bandpass`, `bubble` (Minnaert), `none`.

The modal bank is the engine's core additive/decay kernel (`sound_model.py:400`):

```python
def modal_bank(x, rs, sr, rng, pitch=1.0):
    """Drive a bank of damped resonators with x. An impulse in gives sum a_n exp(-d_n t) sin(2 pi f_n t)  (FoleyAutomatic eq. 1)."""
    ratios = mode_ratios(rs)
    f = rs['f1'] * pitch * ratios
    keep = f < sr / 2 - 200
    f, ratios = f[keep], ratios[keep]
    if len(f) == 0:
        return x * 0.0
    t60 = np.maximum(rs['t60'] * (ratios ** (-rs['damp_exp'])), 0.002)
    d = 6.907755 / t60
    gains = ratios ** (-rs['gain_exp'])
    if rs['strike_spread'] > 0:
        gains = gains * np.exp(rng.standard_normal(len(f)) * rs['strike_spread'])
    gains = gains / (gains.max() + 1e-12)
    y = np.zeros(len(x))
    for fn, dn, an in zip(f, d, gains):
        r = math.exp(-dn / sr)
        th = 2 * math.pi * fn / sr
        y += an * lfilter([0.0, r * math.sin(th)], [1.0, -2 * r * math.cos(th), r * r], x)
    return y
```

Mode ratio laws (`mode_ratios`, `:378`): `string` (1,2,3…), `tube_closed` (odd harmonics), `bar` (measured 1, 2.757, 5.404, 8.933, 13.34 then `((2m+1)/3)²`), `membrane` (J_mn zeros then +0.35 spacing), `power` (`n^exponent`), `free` (explicit ratios, used for piano inharmonicity).

**Open-loop vs closed-loop.** Each mode is a recursive 2-pole IIR — individually feedback, with an exact exponential decay and `1/f`-style damping via `damp_exp`. But the *system* is open-loop: the exciter does not read the resonator state, modes do not couple to each other, and there is no nonlinear element (no bow-string stick–slip state, no reed pressure-flow curve, no bore shock, no soundboard feedback). The piano preset illustrates the intended decomposition — a `strings` voice, a quieter long-decay `aftersound` voice, and a `hammer` noise voice, summed (`references/data/presets/instruments/piano.json`), which *simulates* string–soundboard double decay by adding two independent decays rather than by coupling.

**No Karplus-Strong / digital waveguide string exists.** The only waveguide in the tree is the vocal tract (`vocal_engine/waveguide.py`, Kelly–Lochbaum scattering junctions, `chain()` at `:108`, `kl()` at `:313`, nasal branch at `nasal_chain`). Plucked-string tone on the modelled path comes from the modal bank with `law: string`; on the default path, from SF2 samples.

#### 3.1.3 Vocal synthesis

`vocal_engine/source.py:187 glottal_source()` builds an LF-model glottal pulse (`lf_pulse`, `:96`) with jitter/shimmer, optional subharmonic, breathiness; `tract.bank()` (`tract.py:97`) and `waveguide.chain()` provide formant/bore resonance; `vocal_engine/performance.py` (998 lines) shapes phrasing, vibrato, syllables and consonants. The engine also builds choir layers as separate velocity bands (`vocal_engine/layers.py`).

#### 3.1.4 Procedural ambience & SFX

`sound_model.py` is a general data-driven graph (voices × exciters × resonators × event processes: `single`, `periodic`, `poisson`, `gamma`, `cluster`, `bounce`, `sequence`, `continuous`; `event_times`, `:450`). `environment.py` adds dedicated primitives — rain (drop-size distribution, bubbles), resonant wind gusts, FM chirp clusters, stridulation, water flow, formant babble, doppler sweeps, cricket and bird choruses, voice bouts — and `render_environment_preset` (`environment.py:813`) assembles layers with per-layer decorrelation (`decorrelate`, `:760`) and LUFS matching. Biomes (`scripts/biome/`) add ecology-driven emitters that can hand individual sources to a spatial bus (`biome/spatial.bus_sources`).

#### 3.1.5 The SF2 rendering loop (where time goes)

```python
def _render(self, tail=2.5):
    ev = sorted(self.events, key=lambda e: (e[0], e[1]))
    s = self.synth
    chunks, pos = [], 0
    for smp, _, kind, ch, a, b in ev:
        if smp > pos:
            chunks.append(np.frombuffer(bytes(s.generate(smp - pos)), dtype=np.float32).reshape(-1, 2).copy())
            pos = smp
        if kind == 'on':
            s.noteon(ch, a, b)
        elif kind == 'prog':
            s.program_select(ch, self.sfid, a, b)
        elif kind == 'off':
            s.noteoff(ch, a)
        elif kind == 'cc':
            s.control_change(ch, a, b)
        elif kind == 'bend':
            s.pitchbend(ch, a)
    chunks.append(np.frombuffer(bytes(s.generate(int(tail * self.sr * self.os))), dtype=np.float32).reshape(-1, 2).copy())
    s.notes_off() if hasattr(s, 'notes_off') else None
    out = np.concatenate(chunks) if chunks else np.zeros((1, 2), np.float32)
    if self.os > 1 and len(out):                 # decimate with a real filter: the images stay above Nyquist
        from scipy.signal import resample_poly
        out = resample_poly(out, 1, self.os, axis=0).astype(np.float32)
    return out
```
(`render_natural.py:431`)

Consequences:

* **One C call per scheduled event.** A sustained track with 6 ms control resolution emits ~50 CC/bend events per note-second; the Python loop and `np.frombuffer(...).copy()` allocate a small array per event, then `np.concatenate` doubles peak memory for the track. This is the dominant *per-sample-adjacent* CPU and copy overhead on the local CPU.
* **6 ms control grid.** `step = 0.006` (`render_natural.py:1198`) and `n_steps = max(2, int(dur / step) + 1)`; pitch-bend and CC11 values are computed as vectors, but events are only appended when the quantised value changes. Pitch resolution: ±12 semitones over 8192 LSB ≈ **0.147 cent/LSB** (`BEND_SEMIS = 12`, `render_natural.py:162`; `bend_value`, `:300`), enough for vibrato, insufficient for true glissando smoothness below ~1 cent.
* **Voice budget.** Per-note channels are drawn from `pool = [0..15 except 9]`, with `busy_until`/`free_at` tracking and an explicit note-steal that ends the previous note 2 ms early and increments `STATS['collisions']` (`:1203–1216`). Dense polyphony therefore *steals*, not layers.
* **Bank parsing cost.** A 32 MB SF2 is parsed whole per `Synth` (`_borrow_synth`, `:239`); slots are cached per `(sr, path)` and released between banks (`release_synths`, `:280`, with `malloc_trim`).
* **Full-track multi-renders.** `_render_velocity_layers` (`:816`) renders the *entire track once per velocity band* (default 4, or `zones` 2–16) and low-passes each band; that is a 4× (or up to 16×) render cost for velocity-dependent timbre on a one-layer bank.

---

### 3.2 SF2 SoundFont Engine & Articulation Handling

#### 3.2.1 Parse → load → map → play

* **Parse:** `sf2_read.read()` (`sf2_read.py:30`) reads the `pdta` lists (`phdr/pbag/pgen/inst/ibag/igen`) and reports, per `(bank, program)`: `name`, number of distinct velocity ranges (`layers`), instrument zones with a sample (`zones`), and covered key range. It deliberately does not read sample data or judge sound.
* **Load:** `soundbank.ensure_soundfont()` (`soundbank.py:172`) downloads/validates GeneralUser-GS (SHA-256 via `verify_digest`), then `tinysoundfont.Synth(samplerate=…, gain=0)` + `.sfload(path)`.
* **Key mapping / transposition:** notes are MIDI integers (drum names mapped through `sb.DRUM_KEYS`); pitch change is done inside the sampler by key number. Microtonal offsets and glides are **pitch-bend offsets**, not resampling ratios (`vox.add(t, 'bend', ch, bend_value(cents))`), capped by RPN-0 range set to ±12 semitones (`BEND_SEMIS`). Out-of-range bends increment `STATS['clipped']`.
* **Envelopes:** the SF2 instrument's own generators (attack/decay/sustain/release, as encoded in the bank) plus the renderer's CC11 expression curve `_expr_curve()` (`:306`: `bow`, `breath`, `pluck`, `mallet`, or a custom ADSR dict) sampled at 6 ms. Amplitude law: `lvl2cc()` (`:134`) maps linear level 0..1 to CC11 through a −18 dB amplitude range and a square-root (because "TinySoundFont maps expression ~quadratically").
* **Loops:** loop points come from the SF2 file; nothing in Python crossfades them. `soundbank_build.loop_crossfade()` (`soundbank_build.py:103`) exists only when *building* a bank.

#### 3.2.2 Performance features the renderer can deliver

`bank_performance.for_track()` (`bank_performance.py:225`) resolves the piece's performance declaration and intersects it with what the bank actually holds, read from `<bank>.features.json` (`sidecar()`, `:152`). Delivered features:

* **Round robin** — implemented as *bank variants behind one program*: `_RoundRobin.pick()` (`render_natural.py:689`) cycles bank numbers per pitch with `min_gap_s` and `avoid_immediate_repeat`. Requires a bank built with `round_robin`.
* **Key-off / release samples** — a separate program (`preset + release.program_offset`) on dedicated channels 14/15, delayed and gained (`render_natural.py:1313–1321`). Requires release samples in the bank.
* **Legato transition samples** — interval-keyed program on channels 12/13, sustain joined after `sustain_delay_ms` at `start_cc` (`:1226–1240`). Requires interval samples.
* **Microphone sets** — one full render per mic bank, then gain/delay/HP-LP treatment and sum (`_mic_treat`, `:715`; `_render_track` mic branch). Requires mic banks.

All four are inert on the shipped banks: `references/data/presets/performance/performance.json` itself states *"the shipped banks hold no variants and no release samples"*, and `audit.min_rr = 0`, `audit.require_release = false` are the defaults.

#### 3.2.3 Limitations that produce the "MIDI-ish" timbre

1. **No velocity layers in the default bank.** `soundbank_audit` measures `layers` via `sf2_read`; the project documentation and `dsp.enhance_sf2_dynamics` docstring record the measured result: velocity 127→60 is −6.5 dB **with the spectral centroid unchanged at ×1.000**. GM instruments are one sample per key.
2. **No SF2 modulator processing for velocity→filter.** TinySoundFont does not apply the SF2 default velocity-to-filter-cutoff modulator (stated in `_render_velocity_layers`' docstring, `render_natural.py:816`). Every velocity→timbre move in the engine is therefore an approximation layered afterwards.
3. **No per-note filter envelope, no velocity-dependent attack inside the sampler.** Attack shaping is a *stem-level onset ramp* (`dsp.soften_onsets`) or family `velocity_attack`, not an envelope on the note's own filter.
4. **No round robin unless the bank is rebuilt.** Repeated notes take the identical PCM sample; the only relief is the drum path's `ALT_KEY` table and per-hit level jitter (`render_natural.py:1058`ff) and the opt-in `transient_variety` block.
5. **No loop-point crossfade control at render time** (loop is whatever the bank encodes).
6. **Static sample playback by construction:** nothing modulates the sample's spectral content over the life of a note beyond the bank's own SF2 envelope and the renderer's CC11 curve.
7. **16-channel ceiling** for a whole track; sustained parts allocate one channel per note, so a dense pad will steal (collisions counted) and its stolen note's bend/`off` is truncated.

The engine's own budget for this is explicit in `dsp.enhance_sf2_dynamics` (`dsp.py:764`):

> *"A SoundFont has one sample layer per instrument, and TinySoundFont maps velocity to plain gain: a quiet note is the same timbre, only quieter … No DSP can re-synthesise the missing bright velocity layer, so this puts back the two things a flat layer loses: the front of the note, and a harmonic lift that follows level."*

---

### 3.3 Velocity Mapping & Dynamic Timbre Control

#### 3.3.1 How velocity travels

1. **Score** writes `v` as 0..127 or 0..1; `humanize_engine` normalises (`_vel127`, `form.py`), applies role offsets (`ROLE[role]['vel']`, `config.py:48`), phrase arch (`vel_arch`), accents, pocket deltas, KTH rules — then clamps to 1..127.
2. **GM path:** the event's `v` is sent as MIDI velocity to the sampler (`vox.add(t_on, 'on', ch, e['p'], e['v'])`). Expression CC11, not velocity, carries the within-note shape (`dyn_level` × `_expr_curve`).
3. **SFZ path:** `sfz_render.midi_for()` writes `pretty_midi.Note(velocity=…)` plus a CC11/CC7/CC1 dynamics curve every 15 ms; slurred notes get `vel × slur_vel_scale (0.88)`.
4. **Modelled path:** `excite.build_exciter(..., vel)` sets harmonic count (`harmonics × (1 − b(1−v))`), contact time (`tau × (1 − s·v)`), modal `gain_exp` steepening at low velocity, `level_exp`, and `soft_gain_db` layers; `render_note_v2` applies the final `v^level_exp`.

#### 3.3.2 What velocity actually modulates

| Dimension | GM/SF2 default | With declared preset blocks | Modelled (`instrument/2`) | SFZ |
| :--- | :--- | :--- | :--- | :--- |
| Amplitude | yes (sampler) | yes | yes (`level_exp`, e.g. 1.55 piano) | yes (velocity + CC) |
| Filter cutoff | **no** (sampler) | `family.velocity_brightness` per-note LP at the h(v)-th harmonic + velocity saturator (`family_dsp.py:97`); or legacy `velocity_timbre` band re-render (`render_natural.py:816`) | harmonic count of the exciter, modal `gain_exp` | library's own layers (if any) |
| Attack time | **no** (flat SF2 attack) | `family.velocity_attack` → onset ramp `ms_hard + (ms_soft−ms_hard)(1−v)^power` (`family_dsp.py:152`) | contact `tau`, exciter attack | no (patch attack) |
| Harmonic brightness over the note | stem-level `dynamic_tilt` (envelope-driven) | + per-note law | exciter harmonics | library |
| Pitch droop / scoop | only explicit `c`/`gl` per note | same | vibrato curve, no velocity→pitch | no |
| Stereo spread / pan | no | no | no | no |
| Round robin / timbre variation by velocity | no | per-take jitter via `jitter_oct` in brightness only | `takes` + `variation` (contact-point move) | library |
| Key/pedal noise by velocity | `mechanics` burst gain `(0.35 + 0.65 v)` (`mechanics.py:83`) | same | — | — |

**Verdict:** velocity in the default configuration is **amplitude plus a stem-level envelope-following tilt**, not per-note timbre. Per-note brightness exists, but only when (a) the instrument preset declares a `family` (or an explicit `velocity_timbre`), and (b) the part is a plain GM track (`_velocity_timbre` refuses `sfz:`, `clone:`, `sfx:`, `env:`, `synth:`). There is no velocity→cutoff *envelope* (depth/decay), no velocity→attack inside the sampler, no velocity→pan/spread, and no velocity→pitch-droop anywhere.

#### 3.3.3 The compensating laws, quantified

`family_dsp.velocity_brightness` (`:97`) defines the cutoff law from `references/data/presets/families/families.json`:

```
f0(p) = 440 · 2^((p−69)/12)
h(v)  = h_lo · (h_hi/h_lo)^(v^gamma)          v = velocity/127
fc    = clip(f0 · h(v) · 2^N(0, jitter_oct), fc_min, fc_max)
y'    = tanh(D(v)·y/s) · s/D(v),  D(v) = 1 + drive_k·v^gamma
```

applied by crossfading a bank of 9 log-spaced 2nd-order low-passes on a per-note piecewise-constant cutoff curve smoothed over 15 ms, then globally level-compensated. Documented shipped values: bowed `h_lo 3 → h_hi 22`, `drive_k 8.0`; struck_pitched `h_lo 5 → h_hi 26`, `drive_k 3.0`, `fc_min 500`, `fc_max 12000`.

This is a **timbre approximation by one-pole-per-note filtering**, not a velocity crossfade: it cannot create overtones the sample lacks (hence the saturator), it applies one cutoff per chord cluster (`_note_groups`, 30 ms window), and it is a *post-process of the whole stem*, so a note that is too quiet cannot be made spectrally different from a loud neighbour in the same cluster.

---

### 3.4 Humanization, Timing & Micro-Motions

`humanize_track()` (`humanize_engine/track.py:35`) is a fixed 20-stage pipeline whose draw order is documented as load-bearing:

```
resolve → swing → phrases → microtiming → strum → dynamics → drums/pocket → KTH rules
→ tonal charge → phrase dynamics → expectation → velocity lead → onsets → durations
→ intonation → events → legato
```

Present machinery:

* **Swing** — `auto_swing(bpm)` (`swing.py:15`) derives BUR→ratio from tempo (≈3.5:1 slow, 2:1 medium-fast, straight when fast); figure roles swing at `SWING_FIG_DEPTH` of the accompaniment; the shift is capped at 45 % of the gap to the next onset; optional `swing_downbeat_ms` delays on-beat notes; the short side never drops below `SWING_FLOOR_S`.
* **Microtiming** — two scales (`microtiming.timing_terms`, `:20`): a short-scale 1/f process (`fractal_beta 0.85`, band shared with `short_share`) plus per-limb motor error with negative lag-1 correlation (`note_lag1 0.5`) drawn per limb/finger stream (`_motor_streams`), plus long-scale `drift_ms` shared across the ensemble when the tempo map carries one. Drum jitter is capped (`min(drum_ms, 8.0)`, and 10 ms cap in the beat-fraction path).
* **Asymmetry / limbs** — `DRUM_LIMB` maps keys to limbs; `pocket.offsets()` gives per-limb ms + velocity deltas from a JSON pocket (`references/data/presets/humanize/<name>.json`); layered hits get 3 ms flam offsets; hand percussion gets a 25 ms ghost-stroke flam 25 % of the time (`render_natural.py:1058`ff).
* **Strike-point variance** — modelled instruments only: `round_robin.variation` perturbs `strike_spread` per take (`instrument_engine/render.py:67`).
* **Pitch drift / vibrato** — intonation block: per-phrase `tune_drift_cents` (1.2), just-intonation leaning for chords (`JUST`, `just_ratio 0.45`), high-register sharpening (`high_sharp_cents 1.5`); GM vibrato as a per-note pitch-bend LFO with delayed onset, per-note random depth (0.8–1.2×), rate (±4 %), optional Ornstein–Uhlenbeck wandering of rate/depth, and `jitter_cents`/`shimmer` hooks.
* **Note overlap / legato** — `finalize_durations()` + a final pass that extends a note into the next by `legato_overlap_ms` (35 ms default, from the role or the instrument's `articulation`), skipping staccato, chord tones and "breathed" bar-ends. Drums get clamped releases (120 ms, or 4 ms before the next same-pitch hit) — a documented fix for releases cutting a new hit.
* **KTH/expressive rules** — duration contrast, double-duration, leap agogic + articulation of the note before a leap, "faster uphill", anticipation, bar breath, punctuation, repetition gap, melodic/harmonic charge, phrase-tempo→dynamics, expectation hesitation.
* **Ensemble** — `ensemble_expand()` (`ensemble.py:18`) turns one line into 2–8 players with stratified cents/ms/level offsets; `asynchrony_field()` (`:110`) gives each named part a stable signed ms offset; `phase_correction()` (`coupling.py:85`) applies a bounded first-order correction toward an anchor.

**Where it still quantises or repeats.** These are all *defaults*, not bugs in the code path:

* `coupling` defaults to `mode: "off"` (`coupling.resolve_block`, `:33`); `score.asynchrony` absent → `amount_ms 0` → no field (`ensemble.asynchrony_field`).
* `anticipate_ms`, `bar_breath_ms`, `ic_agogic_ms`, `ic_vel`, `h_breath_ms`, `timing_beat_frac`, `swing_downbeat_ms` all default to `0` (`config.TIMING`, `:31`).
* `pocket` is `None` unless the humanise preset names one; the named presets (`tight`…`bouncy`) set `timing_ms 3–12` and `drum_ms 2–9`.
* `transient_variety`, `ensemble`, `register`, `velocity_timbre`, `timbre_dynamics`, `dynamic_tilt` are per-track/preset opt-ins.
* Repeated notes on the GM path reuse the same PCM sample and the same per-note channel recipe; the only default variation is per-note micro-detune (0.8 cents for chord/pad, 3.0 cents otherwise), vibrato phase/rate, and humanised onset/velocity. Pads are forced to `per_note = False` and vibrato depth 0 (`render_natural.py:1171–1180`, `:1254–1263`) to avoid chorus beating — which also removes their per-note pitch drift.
* The humanizer's whole timing model is applied **before** the sampler, so the sampler's own fixed sample starts are what the listener hears; `_align_onset` (`:1670`) can move a stem by up to 25 ms after the fact.

---

### 3.5 Spatialization, Room Physics & Auto-Mixing Bus

#### 3.5.1 Two spatial routes

**(a) Analytical binaural / physical route — `spatialize_stem()` (`spatial.py:537`).** Used when a track/preset sets `spatial.binaural` (or a trajectory) and the HOA bus is not active. Chain, in order:

1. **Torso bounce** — 0.9 ms, elevation-dependent reflection, low-passed at 2.8 kHz (`apply_torso_bounce`, `:397`).
2. **Distance** — 1/r against a 1.5 m unity reference (`distance_attenuation`, `:333`) + **ISO 9613-1** molecular air absorption (`iso9613_air_absorption`, `:322` → `scripts/airabs.py`), applied only beyond 1 m.
3. **Pinna** — concha +3 dB at 4.5 kHz; elevation notch N1 sweeping 6.0→9.5 kHz with elevation (`iirnotch`, Q 6); front/back notch N2 at 11.5 kHz crossfaded over 80–110° (`pinna_spectral_filter`, `:349`).
4. **Head shadow** — Brown & Duda (1998) spherical-head filter, bilinear-transformed, α(θ) 2.0→0.15, incident angle taken in 3D (`brown_duda_head_shadow`, `:174`).
5. **ITD** — Kuhn (1977) frequency-dependent delay: a fractional-delay (16-tap Hann-windowed sinc, `:219`) plus a first-order all-pass whose pole is solved so DC arrives at `τ₀=(3a/c)sinθ` and Nyquist at `τ∞` (`apply_kuhn_dispersive_delay`, `:248`).
6. **Near-field** — below 1 m, spherical divergence per ear + low-frequency ILD boost (`apply_near_field_divergence`, `:286`).
7. **Early reflections** — 6-surface image-source model: ground (from −25° elevation), contralateral lateral, ceiling (+60°), rear (180°−|az|), each with per-space delay/gain/cutoff, path attenuation, then pinna + head shadow + ITD per reflection (`synthesize_early_reflections`, `:463`).

`render_trajectory()` (`:613`) adds true Doppler via one continuous cubic-spline variable delay `r(t)/c`, with the angle/distance filters applied on 50 %-overlapped periodic-Hann blocks (8192/4096) so filter memory and early reflections survive; reflections are built once outside the block loop (documented fix for a 10.8 Hz warble).

**(b) Default stereo route — `placement._place()` (`mix_engine/placement.py:152`).** With no `binaural`, a track gets: air absorption if beyond the reference distance, 1/r level with `direct_falloff_scale`, proximity bass (`_proximity`), apparent width (`spread`) × `width`, decorrelating `widen`, and **amplitude pan** (`_pan_inplace`, `pan_law` `legacy` or equal-power). No ITD, no head shadow, no pinna, no per-track early reflections. Room comes only from the shared reverb send.

**(c) HOA bus — `HoaBus` (`spatial_engine/hoa.py:498`).** Order 5 (36 channels), per-source harmonic encoding (`encode`, `:116`) with the room's image-source taps rendered as spectral multiplications (`tap_signals`, `:191`: absorption FIR + ISO 9613-1 air gain + 1/d, one inverse FFT per tap), material-dependent absorption (`room.absorption_fir`, cached), per-section room scenes crossfaded with raised-cosine windows (`_states`), decode to speakers with **AllRAD2** (default) or AllRAD (`allrad2_matrix`, `:302`), or to binaural with measured HRTFs (`spatial_hrtf`).

**(d) Measured HRTF — `spatial_hrtf/`** (vendored from spaudiopy): resampled HRIRs, CTF/MagLS filters (`process.hrirs_ctf`, `:124`), ILD/ITD extraction, `binaural.spatialize` / `spatialize_pair` / `reflections` / `late`. Selected by `spatial.binaural: "hrtf"` or any immersive preset (`placement._place`: `if imm and sp.get('binaural') is not False: binaural, route = True, 'hrtf'`).

**Ambisonics levels:** `spatial.encode_ambisonic_bformat()` (`:668`) and `decode_ambisonic_to_binaural()` (`:693`) are **first-order** (W/Y/Z/X, 8 virtual speakers) and are a standalone utility; the production immersive path is order-5 `HoaBus`.

#### 3.5.2 Automatic mixing pipeline

`mix_engine.bus.mix_stems()` (`bus.py:42`):

1. **Gain staging** — `chains.gain_stage()` (`chains.py:102`): active-block LUFS to `ref_lufs` (−22 dB default) with `max_boost_db` cap; lead boost floor raised to +24 dB; optional `adaptive` strategy adds cut cap, peak-headroom cap, crest guard and a sparse-material −6 dB.
2. **Role spectral chain + EQ + dynamics** — `process_chain()` (`:150`): role board from the mix preset, `inst_eq` table, explicit bands, `pedalboard.Compressor` from `dynamics`/role defaults; slope filters for HP/LP with order.
3. **Placement** — width/widen/pan or the binaural/HOA route (§3.5.1).
4. **Sidechain** — `duck_gain()` with attack/release/lookahead/smoothing; environment beds get a plateau lock across the musical body; band roles are ducked only inside `sidechain.band_hz` with `residual` for the rest.
5. **Lead carve** — `carve_for_lead()` (spectral) and `apply_lead_carve()` (dynamic, keyed by the lead) carve beds under the figure.
6. **Sympathetic resonance** — `theatrical.sympathetic_bed()` adds a bed derived from the processed mix, **only when the mix preset declares `sympathetic_resonance`**; otherwise every instrument is an isolated dry track plus the reverb send.
7. **Shared reverb** — one send per stem (`reverb_send_level`), optional role pre-delay and distance-based pre-delay, then `reverb_bus(send, room, sr)` → single return added to the bus; `space.auto_env_blend` raises musical send floors when an environment layer is present.
8. **Bus hygiene** — 30 Hz 2nd-order high-pass on the mix.
9. **Master** — `master_chain()` (`mastering.py:125`): section-level gain from the plan's `energy` (`section_gain`, `:51`), HP (order from preset), tone EQ from `mastering.tones`, glue compressor, width, `mastering.fx`, declared-rest dip (`rest_gain`, `:72`), virtual bass (`virtual_bass`, `:95`), mono-below, `BrickwallLimiter(true_peak=True)` inside a damped fixed-point loop to `lufs` with crest floor protection, then a final true-peak trim.

**Masking/EQ carving:** `mix_engine/masking.py` measures per-critical-band excess of beds over the figure (`band_excess_db`, `:55`) and an upward-spread term, but the module states explicitly that it is a *band-level proxy, reported not asserted*; the only automatic carve is the lead-carve rule and the role EQ board.

**Sympathetic resonance / coupling between instruments:** the only inter-instrument coupling is (a) the shared reverb return, (b) the opt-in `sympathetic_bed`, (c) sidechain ducking, (d) the HOA bus, where all sources share one room and its reflections — so *only the immersive route* actually places instruments in one coupled acoustic field by default.

---

### 3.6 JSON Preset Architecture & Parameter Coverage

#### 3.6.1 Registry and validation

`scripts/presets.py`:

* `KINDS` (`:53`) declares 23 preset kinds with required keys (`spaces` need `room`+`distance`; `mix` needs `carve_db`+`max_boost_db`; `calls` need `character`+`elements`; `performance` needs `character`; …).
* `load(kind)` (`:125`) loads shipped presets from `references/data/presets/<kind>/`, deep-merges project presets (`PROJECT_ROOTS`) over them (`_deep_merge`), and records provenance in `_source`.
* `get(kind, name)` (`:138`) resolves by exact name in strict project mode, else substring; unknown keys raise.
* `validate()` (`:202`) delegates to per-kind validators: `mix_schema.validate` (unknown key, range, EQ band, profile), `vocal_engine.config.validate`, `presets.soundfont_problems` (program/bank mapping), `presets.humanize_problems` (limb, offset, tempo power), `bank_performance.problems` (RR/release/legato/mic schema + roles), `fx_engine` (effect library/chain), `render_targets.manifest_problems`, `chem_model.config.problems`.

Score-side validation is not in `presets.py`: it lives in `preflight_lint` (stage 2) and `project_gate`, plus `render_natural`'s per-block validators (`_tilt_block`, `_ensemble_block`, `_timbre_block`, `_register_block`, `_variety_block`, `_velocity_timbre`, `VIBRATO_MODELS`) which raise on unknown keys and impossible values.

#### 3.6.2 Exposed parameter surface (by kind)

| Kind | Representative exposed keys |
| :--- | :--- |
| score | `bpm`, `ts`, `key`, `mode`, `seed`, `humanize`, `swing`, `swing_unit`, `dynamics[]`, `tempo_points[]`, `ritard*`, `wander`, `phrase_beats`, `elastic`, `rubato`, `space`, `room`, `mix_preset`, `master{lufs,true_peak,tone,profile}`, `asynchrony`, `coupling`, `loop_seconds`, `output_targets`, `mood`, `humanize.anticipate_ms`/`bar_breath_ms` (via preset) |
| track | `instrument`, `role`, `notes[]{t,d,p,v,c,gl,gs,vd,art,vowel,style,formants,voices,lyric}`, `gain_db`, `pan`, `reverb`, `width`, `spread`, `widen`, `pedal`, `pedal_beats`, `vibrato`, `expression`, `articulation`, `per_note_channels`, `detune_cents`, `strum`, `swing_16th`, `dynamics`, `ensemble`, `register`, `velocity_timbre`, `timbre_dynamics`, `dynamic_tilt`, `transient_variety`, `mechanics_class`, `onset_fade_ms`/`_all`/`_by_pitch`, `sfz`, `performance`, `spatial{azimuth,elevation,distance,space,binaural,trajectory,pan,width,spread,widen,air_absorption,ref_distance,falloff_scale,min_cutoff_hz}` |
| instrument | `engine`, `range`, `sustain`, `velocity{level_exp}`, `registers[]`, `voices[]{excite,resonators[],events,vibrato,velocity,gain_db,control}`, `gm`, `family`, `bank`, `program`, `vibrato`, `expression`, `sustain`/`per_note_channels`, `sfz{library,patch,trim_db,…}`, `velocity_timbre`, `timbre_dynamics`, `dynamic_tilt`, `onsets`, `sources` |
| families | `bloom{start_depth,ramp_s}`, `noise{kind,level_db}`, `flare{onset_velocity,gain_db_per_unit,corner_hz}`, `snap{attack,sustain}`, `velocity_attack{ms_soft,ms_hard,power}`, `velocity_brightness{h_lo,h_hi,gamma,jitter_oct,fc_min,fc_max,drive_k}` |
| performance | `round_robin{enabled,roles,min_gap_s,avoid_immediate_repeat,takes,variation}`, `release{enabled,roles,gain_db,hold_ms,delay_ms,min_note_s,channels}`, `legato{enabled,roles,articulations,window_s,max_interval,crossfade_ms,sustain_delay_ms,start_cc,hold_ms,channels}`, `mics{enabled,max_passes}`, `audit{min_rr,require_release}` |
| spaces | `room`, `distance`, `reflections{ground_*,lateral_*,ceiling_*,rear_*,path_physics}`, `pre_delay_ms_by_role`, `scenes[]`, `binaural`, `rt60_s` |
| mix | `gain_staging`, `dynamics`, `spectral` (role/inst EQ profiles, `max_auto_cut_db`), `sidechain{mode,band_hz,residual,timing,threshold,lookahead_ms,env_plateau}`, `space{send_by_role,auto_env_blend,predelay_ms_by_role}`, `mastering{profiles,tones,glue,highpass_hz,highpass_order,virtual_bass,rest_dip,section_levels,converge,fx,mono_below,width,crest_floor_db}`, `render{oversample,mix_workers,mechanics,compute}`, `immersive{engine,order,decoder,…}`, `sympathetic_resonance`, `inst_eq`, `fx` |
| humanize | groove pocket: `instruments{<limb>{ms,vel}}`, `tempo_power` |

#### 3.6.3 Expressive articulation in presets

* **Per note:** `v` (velocity, 0..127 or 0..1), `art` (`legato|slur|staccato|marcato|…`, used by SFZ keyswitches and GM legato gating), `c` (cents, microtone), `gl`/`gs` (glide depth/length), `vd` (vibrato delay for *nyasa*), vocal `vowel|style|formants|voices|lyric`.
* **Per track/preset:** `articulation{gate,overlap_ms,release_ms}`, `vibrato{depth_cents,rate_hz,delay_ms,model,tau_s,rate_sigma,depth_sigma,jitter_cents,shimmer}`, `expression` (`bow|breath|pluck|mallet|flat|ADSR dict`), `humanize` preset or dict, `dynamics` curve.
* **No velocity-curve remapping field exists** (a `v → v'` table). Dynamic response is fixed by the sampler plus the laws above; expressivity is a per-note scalar and a global curve.

#### 3.6.4 Hardcoded magic numbers in Python that belong in presets

| Location | Constant | Why it should be data |
| :--- | :--- | :--- |
| `render_natural.py:83–130`, `:162` | `SR=44100`, `DYN_RANGE_DB=18.0`, `BEND_SEMIS=12`, `GLIDE_S=0.14`, `PLUCK_TAIL_S=0.22`, `ALT_KEY` (pitch pair + probability), `SINGLE_HIT`, `LEVEL_BY_ROLE`, `VIBRATO_DEFAULT` per-instrument table | per-instrument/piece tuning; `ALT_KEY` is a hand-written round-robin surrogate |
| `render_natural.py:1198` | `step = 0.006` control rate | control bandwidth vs CPU is a preset decision |
| `render_natural.py:1226–1245` | `micro_spread = 0.8 / 3.0` cents, vibrato depth `0.8+0.4r`, rate `1+N(0,0.04)`, `phase` LFO, `bloom_ramp_s` default 0.35 | per-family/per-piece variation amounts |
| `render_natural.py:1058–1130` | drum release 120 ms, `rapid` windows 0.4/0.35 s, level jitter 0.05/0.07, clap double 0.28 + ±8 ms, flam −25 ms @ 0.3 | groove/production decisions |
| `render_natural.py:306` | `_expr_curve` bow/breath/pluck/mallet shapes (0.14 s attack, 18 % bow taper, `exp(-3t)`, `exp(-1.6t)`) | articulation shape per instrument |
| `humanize_engine/config.py:15–85` | all humanisation defaults (`TIMING`, `ROLE`, `MOODS`, `JUST`, `DRUM_PUSH`, `DRUM_LIMB`) | the file itself calls this "the engine's data", but it is Python, not a preset |
| `family_dsp.py:31` | `NOISE_BANDS = {'bow': (2000,6000), 'breath': (1000,4000)}` | per-family measured bands |
| `instrument_engine/render.py` | 3 ms in-ramp, 20 ms out-ramp, 30 ms gate release, peak normalise to 0.5, clip at 0.95 | note shaping per instrument |
| `sound_model.py:52–58` | `MAX_WORK 6e8`, `MAX_VOICES 24`, `MAX_MODES 96`, `MAX_RING_S 8.0` | render budgets |
| `spatial.py` module constants | `HEAD_RADIUS`, `SPEED_OF_SOUND`, `ACOUSTIC_SPACES` defaults, notch Q/frequencies | anthropometric + space data |
| `dsp.py:581` `dynamic_tilt` | `low_hz 1500, span_hz 2600, floor 0.55, curve 1.2` | perceptual law defaults |
| `mechanics.py:90` | default class `'keys'` | fallback mechanism for an unclassified part |
| `mix_engine/mastering.py` limiter fallback | margin/release defaults | already partly in preset; fallback literals remain |

---

## 4. Root-Cause Diagnosis: Why Output Sounds Synthetic / Static

Ranked by impact on perceived realism. Each item names the exact code that causes it.

### P0 — The default instrument is one PCM layer per key, and velocity is gain only

`tinysoundfont` performs no velocity→filter modulation; the shipped GM bank has no velocity zones. The engine documents the measurement itself:

```python
# scripts/dsp.py:764  (dsp.enhance_sf2_dynamics)
    """Restores transient snap and velocity-driven harmonic excitement to SF2 stems.

    A SoundFont has one sample layer per instrument, and TinySoundFont maps velocity to plain gain: a quiet
    note is the same timbre, only quieter (measured on GeneralUser-GS: velocity 127 -> 60 is -6.5 dB with the
    spectral centroid unchanged at x1.000). ...
```

and the velocity-layer emulation says the same from the other side:

```python
# scripts/render_natural.py:816
    """A SoundFont has one sample per key, so velocity moves level and nothing else: the SF2 default velocity-to-cutoff
    modulator (a soft note is darker) is not applied by TinySoundFont. ...
```

**Effect:** every dynamic in the piece is a volume ride on one frozen spectrum → the classic "MIDI-ish" flatness. All downstream compensation (`dynamic_tilt`, `velocity_brightness`, `velocity_timbre`, saturator) is post-hoc filtering of an already-recorded spectrum.

### P1 — No closed-loop instrument physics: exciter → fixed linear resonator

`modal_bank` (`sound_model.py:400`) is a parallel bank of independent 2-pole IIR decays; `build_chain` (`instrument_engine/resonate.py:48`) concatenates them; `render_note_v2` (`instrument_engine/render.py:119`) sums voices. Nothing reads the resonator state back into the exciter, modes are uncoupled, and there is no nonlinearity. The consequences are audible as:

* identical attack transient for every note of the same velocity (excitation is a deterministic function of `seed`, `vel`, `pitch`);
* no bow-pressure / breath-pressure interaction → no `sul tasto`→`sul ponticello` shift, no overblown timbre, no pitch-dependent brightness beyond the preset's `registers` patches;
* decay is a fixed exponential per mode: `t60 · ratio^(−damp_exp)` with `damp_exp` a constant — so a note cannot get brighter as it decays, nor can loudness change damping;
* "body" is emulated by stacking a second modal voice (`aftersound`) rather than by coupling string → soundboard.

### P2 — Nearly all natural-variation machinery is opt-in and absent by default

Concrete defaults read from source:

```python
# scripts/humanize_engine/coupling.py:33  (resolve_block)
    mode = str(blk.get('mode', 'off') or 'off').lower()
```
```python
# scripts/humanize_engine/ensemble.py:110  (asynchrony_field)
    amount = float(blk.get('amount_ms', 0.0) or 0.0)
    if amount <= 0.0:
        return {}, None
```
```python
# scripts/humanize_engine/config.py:31  (TIMING)
TIMING = dict(note_lag1=0.5, drift_corr_beats=6.0, ..., ic_agogic_ms=0.0, ic_vel=0.0, h_breath_ms=0.0,
              timing_beat_frac=0.0, timing_cap_ms=40.0, swing_downbeat_ms=0.0)
```

Anticipation/bar-breath are gated by `an > 0 or bb > 0` (`track.py`, humanize_track), ensemble expansion by an `ensemble` block, transient variety by `transient_variety`, register splitting by `register`, round robin/key-off/legato/mics by a bank feature file that does not exist for shipped banks. A score that declares none of them renders with: straight grid at `timing_ms 7` (`natural`), swing 0.5, no ensemble asynchrony, no phase coupling, no RR, no key-off, no sympathetic resonance, no per-note timbre variation.

**Effect:** the same bar played twice is the same samples, the same attacks, the same room, at the same offsets ±7 ms.

### P3 — Per-note brightness is a whole-stem filter pass, not an instrument behaviour

`_render_velocity_layers` (`render_natural.py:816`) re-renders the whole track once per velocity band, then applies one low-pass per band; the family law (`family_dsp.velocity_brightness`, `:97`) applies a piecewise-constant cutoff per onset group. Both are *after the sampler*, so:

* harmonics that the sample lacks cannot appear (hence `drive_k` saturation, which itself is level-compensated back to the input envelope — so it changes timbre *less* than intended);
* one cutoff per 30 ms chord cluster (`_note_groups`), so a melody note and its accompaniment in the same cluster share a cutoff;
* the velocity-band render re-humanises each band separately: overlap-based articulation (a slur across two bands) is explicitly not shared (documented in the docstring);
* a note's brightness does not follow its own envelope (no filter ADSR), only its written velocity.

### P4 — Round robin, key-off, legato and mic sets are dead code on the shipped banks

`bank_performance.for_track()` (`bank_performance.py:225`) reads the sidecar `<bank>.features.json`; `performance.json` states the shipped banks hold no variants and no release samples. So:

```json
"round_robin": { "enabled": true, "roles": [...], "min_gap_s": 0.0, "avoid_immediate_repeat": true, "takes": 1, "variation": 0.12 }
```
is enabled in data but delivers **one take**. The only built-in repetition relief on the GM path is the drum `ALT_KEY`/jitter heuristic and `transient_variety` (opt-in). Melodic repeats are literally the same sample.

### P5 — Sample-start transients are patched, not modelled

The engine carries a growing set of onset repairs: `soften_onsets` ramps (`dsp.py:539`), `onset_fade_ms`/`onset_fade_by_pitch`/`onset_fade_all` (`_onset_ramps`, `render_natural.py:350`), `transient_shaper` (`family.snap`), `_ramps`/`_gate` for models, per-pitch drum ramps + 4 ms fade-out at release, `repair_clicks`, `trim_digital_lead`, `_align_onset` (±25 ms). Each exists because a sample begins on a hard step or a bank's release is truncated. The accumulation of onset shaping is itself a timbre: every note of a family gets the same millisecond ramp, which flattens the natural spread of attack sharpness.

### P6 — Control-rate and channel-count ceilings in the GM voice engine

`step = 0.006` and 15 melodic channels. On a sustained, dense part the pool saturates and the renderer steals: it ends the previous note 2 ms early (`render_natural.py:1203–1216`) and counts a collision. Pitch bend resolution is ~0.15 cent (adequate for vibrato, coarse for slow glides), CC11 is 7-bit through an 18 dB range, and expression is sampled every 6 ms — fine for a bow swell, too coarse for a fast transient shape. There is no per-note channel count above 15, so a cluster chord of 16+ simultaneous sustained notes cannot be rendered without stealing.

### P7 — The stereo mix has almost no physical space

Default placement is pan + width + `widen` decorrelation; distance/air absorption apply only beyond 1.5 m; no ITD, no head shadow, no pinna, no per-track early reflections. The room is a single shared reverb return. Instruments therefore do not share an acoustic field: they share a reverb algorithm. Only `binaural`/`hrtf`/HOA tracks get an image-source room, and only HOA places *all* sources in one room by default.

### P8 — The mix is static

`process_chain` applies one gain, one EQ board, one compressor and one spatial position for the whole piece. There is no per-section or per-note automation of EQ/comp/pan except `fx` chains with `automate` (opt-in) and the master's `section_levels`. Masking is measured (`band_excess_db`) but the docstring is explicit that it is *"a report, not a threshold"*. Sympathetic resonance is opt-in. So a bed does not duck spectrally around the figure except through the fixed lead carve and the role EQ profile.

### P9 — CPU/memory patterns that limit how much realism can be afforded

* One `Synth.generate()` + `np.frombuffer(...).copy()` per event, then `np.concatenate` (`Voice._render`, `:431`): allocator churn proportional to CC event count.
* Velocity bands multiply the *entire* track render (default ×4, up to ×16 with `zones`).
* Mic sets multiply the entire track render (up to `max_passes 4`).
* A 32 MB bank is parsed whole per slot; multiple banks are loaded/released serially per score (`build_stems`, `:1749`).
* Per-stem full-length float32 copies: chain output cached, then `fit()`/`_place()` may work in place, but stems are held as `(N,2)` until the mix finishes.
* The result is a render that cannot afford per-note physical modelling at the same track count as sample playback, which is why the default path stays sample-based.

### P10 — Preset data is incomplete relative to the engine's capability

Many families/instruments declare `family: null`, no `velocity_timbre`, no `performance` overrides, no `ensemble`, no `spatial` (so `default_spec` guesses role and pan). `families.json` itself carries `"flare": null`, `"snap": null` for several families, and the shipped `performance.json` thresholds are `min_rr: 0`, `require_release: false`. The engine's realism ceiling is therefore set by *what presets actually declare*, and the shipped defaults are deliberately conservative.

---

## 5. Key Code Excerpts for Refactoring

### 5.1 The GM voice renderer — `render_natural.py:387–456`

```python
class Voice:
    """One Synth instance playing one track; collects events then renders."""

    def __init__(self, sfpath, sample_rate=SR, oversample=1):
        import tinysoundfont
        self.ts = tinysoundfont
        self.os = max(1, int(oversample))
        self._slot = _borrow_synth(sfpath, sample_rate * self.os, _stem_workers())
        self.synth, self.sfid = self._slot.synth, self._slot.sfid
        self.sr = sample_rate
        self.events = []        # (sample, order, kind, ch, a, b) at the render rate (sr * os)
        self.prog = {}

    def _release(self):
        """Give the borrowed slot back (idempotent). Called by render's `finally`, by render_track's, and by __del__."""
        slot, self._slot = getattr(self, '_slot', None), None
        if slot is not None:
            slot.give_back()

    def program(self, ch, bank, preset, drums=False):
        self.synth.program_select(ch, self.sfid, bank, preset)
        self.prog[ch] = (bank, preset)

    def add(self, t, kind, ch, a=0, b=0):
        """Queue one MIDI event. `prog` is a program change (a=bank, b=preset): it is ordered before everything else at
        the same sample, because round robin, a key-off sample and a legato transition each need the right bank selected
        before their note-on. It has to be an event and not a `program()` call: a bank selected while the events are still
        being built would be the bank every note of the pass plays."""
        order = {'prog': -1, 'cc': 0, 'bend': 1, 'off': 2, 'on': 3}[kind]
        self.events.append((int(round(t * self.sr * self.os)), order, kind, ch, a, b))
```

and the render loop quoted in §3.1.5 (`:431`).

### 5.2 Per-note expression/bend scheduling — `render_natural.py:1203–1310` (abridged verbatim)

```python
    if per_note:
        pool = [c for c in range(16) if c != 9]
        free_at = {c: -1.0 for c in pool}
        busy_until = {c: -1.0 for c in pool}
        open_p = {}                              # the pitch each channel is currently sounding
        for j, e in enumerate(ev):
            ch = min(pool, key=lambda c: (free_at[c] > e['t'] - 0.5, free_at[c]))
            if busy_until[ch] > e['t']:
                _count('collisions')
                if open_p.get(ch):
                    vox.add(max(0.0, e['t'] - 0.002), 'off', ch, open_p[ch])
                    open_p[ch] = None
            if ch not in vox.prog:
                vox.program(ch, bank, preset)
                for num, val in ((101, 0), (100, 0), (6, BEND_SEMIS), (38, 0)):      # RPN 0: pitch-bend range
                    vox.add(0.0, 'cc', ch, num, val)
            use_bank = rr.pick(e['p'], e['t']) if rr else bank
            if sent_bank.get(ch, bank) != use_bank:      # a variant is a bank select, ordered before the note-on
                vox.add(max(0.0, e['t'] - 0.002), 'prog', ch, use_bank, preset)
                sent_bank[ch] = use_bank
            ...
            micro_spread = 0.8 if role in ('chord', 'pad') else 3.0     # a chord's notes must not beat against each other
            micro = rng.normal(0, micro_spread) + detune + e.get('c', 0.0)
            glide = e.get('gl', 0.0)
            gs = e.get('gs', GLIDE_S)                # meend glide length (per note), default GLIDE_S
            ...
            depth = vib.get('depth_cents', 0) * (0.8 + 0.4 * rng.random())
            if role in ('chord', 'pad'):
                depth = 0.0     # each note would get its own LFO phase: that is the chorus beating, not the detune
            rate = vib.get('rate_hz', 5.5) * (1 + rng.normal(0, 0.04))
            delay = e.get('vd', vib.get('delay_ms', 250) / 1000.0)     # nyasa notes: vibrato waits longer
            phase = rng.random() * 6.283
            ...
            for k in range(1, n_steps):
                t = ts_[k]
                if t >= offs[j]:
                    break
                cc = lvl2cc(lv[k] * (1.0 + shimmer * np.sin(2 * np.pi * 0.7 * (t - e['t']) + phase * 1.3))
                            if shimmer else lv[k])
                if cc != last_cc:                 # only changes are sent: a fine step costs nothing on a steady note
                    vox.add(t, 'cc', ch, 11, cc)
                    last_cc = cc
                age = t - e['t']
                slide = glide * (1 - min(age / gs, 1.0)) ** 2 if glide else 0.0
                if depth > 0 and dur > 0.30 and age > delay * 0.5:
                    ramp = np.clip((age - delay * 0.5) / bloom_ramp_s, 0, 1)
                    if bloom_start:                     # a family bloom: pure at the start, the vibrato warms up to full depth
                        ramp = bloom_start + (1.0 - bloom_start) * ramp
                    osc = np.sin(2 * np.pi * rate * age + phase) if vph is None else vdep[k] * np.sin(vph[k])
                    cents = (micro + slide + depth * ramp * osc
                             + jitter_cents * np.sin(2 * np.pi * 0.9 * age + phase * 1.7))
                    b = bend_value(cents)
                    if b != last_b:
                        vox.add(t, 'bend', ch, b)
                        last_b = b
```

### 5.3 Velocity-layer emulation — `render_natural.py:816–868` (docstring + core)

```python
def _render_velocity_layers(tr, vt, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead):
    """A SoundFont has one sample per key, so velocity moves level and nothing else: the SF2 default velocity-to-cutoff
    modulator (a soft note is darker) is not applied by TinySoundFont. This plays the track's notes in `bands` groups
    by written velocity, one render per group, and low-passes each group at the cutoff the preset's `points` give for
    that group's mean velocity (log-frequency interpolation between points), then sums them: a soft note is warmer and a
    hard one open, per note, from numbers in the preset. A note's neighbours in another band are invisible to the
    humanizer, so overlap-based articulation (a slur across two bands) is not shared between layers."""
    ...
    for b in sorted(set(idx.tolist())):
        sub = [n for n, i in zip(notes, idx) if i == b]
        mv = float(np.mean([float(n.get('v', 80)) for n in sub])) * unit
        lp = float(np.exp(np.interp(mv, xs, fs)))
        t2 = {k: v for k, v in tr.items() if k != 'velocity_timbre'}
        t2['notes'] = sub
        ...
        x = _render_track(t2, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
        x = dsp.slope_filter(x, sr=SR, f=lp, kind='lp', order=int(vt.get('order', 2)))
        layers.append(x)
```

### 5.4 The modal kernel — `sound_model.py:400–427`

Verbatim in §3.1.2. Its signature is the refactoring seam for adding coupling/nonlinearity:

```python
def modal_bank(x, rs, sr, rng, pitch=1.0):
```

### 5.5 The physical-model note renderer — `instrument_engine/render.py:67–147`

```python
def _voice_audio(voice, f_note, vel, sr, sec, seed, index, take=0, variation=0.0):
    """One layer of the instrument, normalized the way its event kind implies, before its own gain."""
    events = (voice.get('events') or {}).get('kind', 'single')
    vel_spec = voice.get('velocity')
    ex, pitch_scale = excite.build_exciter(voice['excite'], vel_spec, f_note, vel)
    chain = resonate.build_chain(voice, f_note)
    # a harder strike (or a harder blow) is brighter: with an impact the bank's own mode gains are the spectrum,
    # so the velocity law steepens the upper-mode damping at low velocity instead of touching the level.
    v = float(np.clip(float(vel) / 127.0, 0.0, 1.0))
    brightness = float((vel_spec or {}).get('brightness', 0.0))
    if brightness:
        for rs in chain:
            if rs.get('kind') == 'modal':
                rs['gain_exp'] = float(rs.get('gain_exp', 1.0)) * (1.0 + brightness * (1.0 - v))
    ...
    x = sound_model.excitation(ex, sec, sr, rng, pitch=pitch)
    y = x
    for rs in chain:
        y = sound_model.resonate(y, rs, sr, rng, pitch=1.0)
    ...
    gain_db = float(voice.get('gain_db', 0.0)) + excite.velocity_gain_db(vel_spec, vel)
    if isinstance(vel_spec, dict) and 'level_exp' in vel_spec:
        gain_db += 20.0 * math.log10(max(v, 1e-4)) * float(vel_spec['level_exp'])
    y = y * 10 ** (gain_db / 20.0)
```

### 5.6 The binaural/room spatialiser — `spatial.py:537–612`

```python
def spatialize_stem(audio, azimuth_deg=0.0, elevation_deg=0.0, distance_m=1.0,
                    acoustic_space='outdoor_open', externalize=True, proximity_db=0.0,
                    proximity_hz=200.0, er_distance_exponent=None, sr=SR):
    """Spatializes mono audio into a naturally externalized 3D physical sound field:
    1. Torso scattering for externalization.
    2. Distance attenuation & ISO 9613-1 atmospheric air absorption.
    3. Pinna & concha elevation/front-back spectral shaping.
    4. Brown & Duda analytical spherical head shadow ILD.
    5. Kuhn frequency-dependent ITD with phase dispersion.
    6. Proximal near-field divergence (r < 1.0m).
    7. 6-surface Image Source Model (ISM) early reflections.
    """
    ...
    # 4. Brown & Duda (1998) analytical head shadow
    l_shadow, r_shadow = brown_duda_head_shadow(x_direct, azimuth_deg=azimuth_deg, elevation_deg=elevation_deg, sr=sr)

    # 5. Kuhn frequency-dependent ITD
    _, _, tau_0_samps, tau_inf_samps = kuhn_itd(azimuth_deg=azimuth_deg, sr=sr)
    if tau_inf_samps > 0:  # Source on right: left ear delayed
        l_direct = apply_kuhn_dispersive_delay(l_shadow, azimuth_deg=azimuth_deg, sr=sr)
        r_direct = r_shadow
    elif tau_inf_samps < 0:  # Source on left: right ear delayed
        l_direct = l_shadow
        r_direct = apply_kuhn_dispersive_delay(r_shadow, azimuth_deg=azimuth_deg, sr=sr)
    ...
    if externalize:
        ref_l, ref_r = synthesize_early_reflections(x, azimuth_deg=azimuth_deg,
                                                    distance_m=distance_m,
                                                    space_cfg=space_cfg,
                                                    elevation_deg=elevation_deg, sr=sr)
        l_out = l_direct + ref_l
        r_out = r_direct + ref_r
```

### 5.7 The mixer bus — `mix_engine/bus.py:42–120` (abridged verbatim)

```python
def mix_stems(score, stems, sr=SR, ctx=None, bus=None):
    """Return the pre-master mix (float32). ..."""
    ...
    for i, tr in enumerate(score.get('tracks', [])):
        specs[tr.get('name', f'track{i}')] = default_spec(tr)
    ...
    sc_mode = str(((mx.get('sidechain') or {}).get('mode')) or 'legacy').lower()
    ...
    carve_for_lead(specs, mx)                           # the mix rule: beds make room for the lead
    ...
    def _work(item):
        nm, v = item
        _context_for(score, ctx)
        got = _cache_get(cache, keys.get(nm), nm, n) if keys else None
        hit = got is not None
        x = got if hit else process_chain(nm, v, specs[nm], sr, ctx)
        if not hit and x.size:
            _cache_put(cache, keys.get(nm), nm, x, n)
        y = fit(_place(nm, x, specs[nm], mx, sr), n) if x.size else fit(x, n)
        return nm, y, hit
    ...
    for name, sp in specs.items():
        src = sp.get('duck_by')
        ...
        d_gain = duck_gain(processed[src], n, sp.get('duck_db', float(sc['default_duck_db'])), float(sc['threshold']), ...)
    bed = sympathetic_bed(score, processed, specs, mx, sr)
    ...
    if space_name != 'none' and send.any():
        ret = reverb_bus(send, room, sr) * float(score.get('mix', {}).get('reverb_return', 1.0))
        ...
```

### 5.8 The master chain — `mix_engine/mastering.py:125–207` (abridged verbatim)

```python
def master_chain(x, m, sr=SR, ctx=None):
    """Glue + tone + limiter + loudness. m: {"lufs":-14,"true_peak":-1.5,"tone":"neutral","glue":true}."""
    ...
    chain = ([pb.HighpassFilter(float(mm['highpass_hz'])) for _ in range(max(1, int(mm.get('highpass_order') or 1)))]
             if float(mm.get('highpass_hz') or 0.0) > 0.0 else [])
    chain += [eq_object(band) for band in tones.get(tone) or []]
    glue = mm.get('glue') or {}
    if cfg.get('glue', True) and glue:
        chain.append(pb.Compressor(threshold_db=float(glue['threshold_db']), ratio=float(glue['ratio']),
                                   attack_ms=float(glue['attack_ms']), release_ms=float(glue['release_ms'])))
    ...
    try:
        lim = pb.Pedalboard([pb.BrickwallLimiter(ceiling_db=ceiling, true_peak=True)])
    except Exception:
        fb = mm.get('fallback_limiter') or {}
        lim = pb.Pedalboard([pb.Limiter(threshold_db=ceiling - float(fb['margin_db']), release_ms=float(fb['release_ms']))])
    ...
    for _ in range(int(conv['max_iterations'])):          # converge on loudness with the limiter in the loop
        y = _run(lim, x * 10 ** (gain_db / 20.0), sr)
        err = target - lufs(y, sr)
        if abs(err) < float(conv['tolerance_lu']):
            break
        if crest_floor > 0 and dsp.crest_db(y) < crest_floor:
            ...
            break
        gain_db += err * float(conv['step'])
    ...
    if tp > ceiling:                       # last safety: oversampled true peak
        y = y * 10 ** ((ceiling - tp) / 20.0)
```

### 5.9 A representative JSON performance preset — `references/data/presets/performance/performance.json` (verbatim, abridged to the blocks)

```json
{
  "name": "performance",
  "character": "What the SoundFont renderer does beyond one sample per key: a repeated note takes the next round-robin variant the bank holds, a released string or key gets its key-off sample, a legato join plays the interval's transition sample instead of a fresh attack, and a bank that holds several microphone sets is mixed from all of them. A feature whose data is absent does nothing at all, so every bank plays exactly as it did before.",
  "round_robin": {
    "enabled": true,
    "roles": ["melody", "lead", "vocal", "counter", "chord", "arp", "ostinato", "bass", "drum"],
    "min_gap_s": 0.0,
    "avoid_immediate_repeat": true,
    "takes": 1,
    "variation": 0.12
  },
  "release": {
    "enabled": true,
    "roles": ["melody", "lead", "vocal", "counter", "chord", "arp", "ostinato", "bass"],
    "gain_db": -6.0,
    "hold_ms": 140.0,
    "delay_ms": 0.0,
    "min_note_s": 0.1,
    "channels": [14, 15]
  },
  "legato": {
    "enabled": true,
    "roles": ["melody", "lead", "vocal", "counter", "bass"],
    "articulations": ["legato", "slur"],
    "window_s": 0.04,
    "max_interval": 12,
    "crossfade_ms": 30.0,
    "sustain_delay_ms": 40.0,
    "start_cc": 12,
    "hold_ms": 220.0,
    "channels": [12, 13]
  },
  "mics": { "enabled": true, "max_passes": 4 },
  "audit": { "min_rr": 0, "require_release": false }
}
```

### 5.10 A representative family law — `references/data/presets/families/families.json` (bowed + struck_pitched, verbatim)

```json
"bowed": {
  "audit_programs": [40, 41, 42, 43, 48, 49],
  "bloom": { "start_depth": 0.0, "ramp_s": 0.55 },
  "noise": { "kind": "bow", "level_db": -42 },
  "flare": null,
  "snap": null,
  "velocity_attack": { "ms_soft": 45, "ms_hard": 4, "power": 1.5 },
  "velocity_brightness": { "h_lo": 3, "h_hi": 22, "gamma": 1.0, "jitter_oct": 0.1, "fc_min": 500, "fc_max": 12000, "drive_k": 8.0 }
},
"struck_pitched": {
  "audit_programs": [0, 8, 9, 11, 12, 14],
  "bloom": null, "noise": null, "flare": null,
  "snap": { "attack": 2.0, "sustain": -0.4 },
  "velocity_attack": null,
  "velocity_brightness": { "h_lo": 5, "h_hi": 26, "gamma": 1.0, "jitter_oct": 0.1, "fc_min": 500, "fc_max": 12000, "drive_k": 3.0 }
}
```

### 5.11 A representative instrument preset — `references/data/presets/instruments/piano.json` (structure)

```json
{
  "kind": "instrument", "name": "piano", "engine": "instrument/2",
  "range": [21, 108], "sustain": false,
  "velocity": { "level_exp": 1.55 },
  "registers": [
    { "from": 21, "to": 47, "voices": { "strings": { "resonators": [
        { "kind": "modal", "f1": "note", "n": 10,
          "ratios": [1.0, 2.001, 3.002, 4.003, 5.005, 6.007, 7.01, 8.013, 9.016, 10.02],
          "t60": 6.0, "damp_exp": 0.7, "gain_exp": 0.9, "strike_spread": 0.06 }] } } }
  ],
  "voices": [
    { "name": "strings", "excite": { "kind": "impact", "tau": 0.0015 },
      "resonators": [{ "kind": "modal", "f1": "note", "n": 8, "ratios": [/* … */], "t60": 4.0,
                       "damp_exp": 0.7, "gain_exp": 0.9, "strike_spread": 0.06 }],
      "events": { "kind": "single" },
      "velocity": { "brightness": 0.5, "tau_shorten": 0.5 } },
    { "name": "aftersound", "gain_db": -14.0, "excite": { "kind": "impact", "tau": 0.004 },
      "resonators": [{ "kind": "modal", "law": "string", "f1": "note", "n": 6, "t60": 9.0,
                       "damp_exp": 0.5, "gain_exp": 1.4 }] },
    { "name": "hammer", "gain_db": -34.0, "excite": { "kind": "burst", "tau": 0.002, "color": "pink" },
      "resonators": [{ "kind": "bandpass", "band": [1200, 9000], "order": 2 }] }
  ]
}
```

### 5.12 A representative score (project) — `projects/night_pursuit_cinematic/scores/main_score.json` (verbatim head)

```json
{
  "title": "Night Pursuit Cinematic",
  "bpm": 84.0,
  "ts": [4, 4],
  "key": "D",
  "mode": "dorian",
  "space": "night_pursuit_cinematic_room",
  "mix_preset": "night_pursuit_cinematic_mix",
  "dynamics": [[0.0, 0.4], [8.0, 0.5], [16.0, 0.7], [24.0, 0.9], [28.0, 0.75], [32.0, 0.4]],
  "ritard": 0.35,
  "ritard_beats": 6,
  "master": { "lufs": -16.0, "true_peak": -1.5, "tone": "warm" },
  "tracks": [
    { "name": "flute_melody", "instrument": "lead_flute", "role": "melody",
      "notes": [ { "t": 0.0, "d": 1.5, "p": 69, "v": 78 },
                 { "t": 1.5, "d": 0.5, "p": 71, "v": 74 },
                 { "t": 2.0, "d": 2.0, "p": 74, "v": 82 } ] }
  ]
}
```

### 5.13 Refactoring seams (summary, not a plan)

* **Instrument abstraction:** `instrument_engine/render.py:render_events()` is the only entry point a track needs; a velocity-crossfade back-end would slot in beside `Voice` and be selected by `render_natural._render_track`'s dispatch (currently six `raw_inst.startswith` branches at `:879`ff).
* **Sample-bank abstraction:** `soundbank.resolve_track()` + `bank_performance.for_track()` already describe (program, bank, RR variants, release program, legato program, mic list). A real multi-layer player needs only `sf2_read`'s `layers`/`zones` plus a velocity→(bank, program, gain) map.
* **Per-note timbre:** `family_dsp.apply(stem, inst_cfg, tr, sr, seed, events)` is where per-note laws run today; moving them inside a player (before summing) removes the stem-level clustering and the ×4 full-track re-render.
* **Physics coupling:** `sound_model.modal_bank()` is per-mode and stateless between calls; a coupled/nonlinear version needs state returned (mode displacement) and a feedback path from `resonate()` into `excitation()`.
* **Space:** `placement._place()` already branches to binaural/HOA; the default stereo branch is where a cheap per-track ITD + early-reflection pair (reusing `spatial.synthesize_early_reflections`) would restore a shared room without the full HRTF path.

---

### Verification limits

* All findings are from source reading. No render was produced for this audit, so the audible magnitude of each item is **not measured here**; the engine's own docstrings record the measurements it relies on (centroid invariance with velocity, oversampling image reduction, AllRAD2 vs AllRAD power spread).
* Line numbers refer to the working tree of this branch; a rebase may shift them.
* Behaviours gated on external data (`.features.json`, SFZ libraries, HRTF downloads, `sfizz_render`) are described as the code reads them; whether a given project actually holds that data was not verified per project.

---

### Status after the `sf2-realism` upgrades (2026-12-02, renderer `natural-12`)

The audit above is a read-only snapshot of the earlier tree. These items were acted on; the measured limits are stated, not hidden.

| Audit finding | What changed | Where | Measured / limit |
|---|---|---|---|
| `Voice._render` copied every block and concatenated (render cost) | one pre-allocated `(total, 2)` float32 buffer, slice-assigned | `render_natural.py` `Voice._render` | same samples as the old path (`tests/test_acoustic_realism.py` VoiceRender); one extra silent sample at the end |
| No velocity to pitch-droop; no velocity to cutoff envelope (section 3, "Verdict") | per-note pitch droop and CC74, data in `references/data/presets/strike/strike_response.json` | `scripts/strike_response.py`, `render_natural.py` per-note loop | droop is real on every path. **TinySoundFont ignores CC74** (centroid 2215.93 vs 2215.92 Hz at CC74 10 vs 127), so on GM it only reaches an SFZ patch that maps it |
| No Karplus-Strong / digital waveguide string | `kind: "waveguide"` resonator, a unison course with Thiran tuning, stiffness all-pass, velocity loss, strike comb, roll, droop; `santoor` preset | `sound_model.py`, `instrument_engine/`, `jit_compat.py` | pitch within 0.3 cent at MIDI 50-84; numba loop 54x faster than the Python fallback; body modes and detune are starting values |
| Rigid defaults: anticipation, breath, expectation coupling, asynchrony (P-list) | `anticipate_ms` 14, `bar_breath_ms` 18, `ic_agogic_ms` 12, `ic_vel` 3.5, soft coupling 0.30, asynchrony 7.5 ms; `tight` keeps 0 | `humanize_engine/` | a version bump, each switched off by zero or `off` |
| Sympathetic resonance off unless asked | an omitted block gets a -34 dB bed tuned to the score's key and mode | `mix_context.mix_for`, `mix_engine/theatrical.py`, `mix_defaults.json` | `false` still switches it off |
| Stereo route is amplitude pan only; no ITD, no shared room (section 5.13) | micro-ITD (<= 0.24 ms, below 1 kHz) and early reflections from the space, `stereo_room` | `mix_engine/placement.py` | mono sum within 1 dB per band (limit 6 dB) over three spaces x seven azimuths x three distances |

Not changed: the sample player is still one layer per key on the GM path (a velocity-layered bank is `soundbank_build.py`), no HRTF on the speaker route, no coupled-string model in the loop, and nothing was auditioned.

## Production refactor - 2026-12-04

The audit above describes the engine as it rendered before the treatment refactor. What changed, and what it was for:

| Was | Now | Where |
|---|---|---|
| `enhance_sf2_dynamics` (stem tilt + saturator) ran, then `family_dsp.apply` (per-note brightness + saturator + attack + noise + snap + flare) ran on the same stem | `scripts/treatment.py` resolves **one** brightness law, **one** saturator and **one** attack shaper per part, restores the stem's RMS, and prints a `[treatment]` line | `scripts/treatment.py`, `references/data/presets/treatment/treatment.json`, `render_natural._bank_laws` |
| gain staging pushed every part to one reference loudness with no cut cap (`legacy`) | `adaptive` with a per-role reference, a cut cap and a 6 dB crest guard, so the written dynamic hierarchy survives the mix | `references/data/mix_defaults.json`, `mix_engine/chains.py` |
| a fixed -4 dB dip at 2 kHz on every bed, with its cap disabled by `max_auto_cut_db: 0.0` | off by default (`auto_carve`), capped at 3 dB, and skipped where a role chain already cuts that band | `mix_engine/carve.py` |
| a -34 dB resonator bed added to any piece that did not mention `sympathetic_resonance` | off unless a preset asks (`auto` default false) | `mix_defaults.json`, `mix_engine/theatrical.py` |
| a second synthesised stereo room on every stem (`stereo_room`) | off by default; the space preset is the one room | `mix_defaults.json`, `mix_engine/placement.py` |
| one 0.18 room send for every role | per role: bass and sub dry, pad wetter than a lead, drum barely wet | `mix_defaults.json`, `mix_engine/placement.py` |
| the master dipped every declared rest to -36 dB so the `silence` row would not fire | a written rest is silent; the row already exempts a declared rest window | `mix_defaults.json` |
| the loudness target was a tier-1 invariant, so a dynamic cue could not certify | `loudness` is a tier-2 judgement; `true_peak`, `clipping`, `silence` and the ceiling stay protected | `references/data/presets/gate/data/tiers.json`, `rows.json` |

| `cochlear_roughness`'s outro row failed any tail 20% rougher than the piece's own median, in a sparse cue whose cadence is by construction its densest moment | the ratio test now also needs the tail to be rough in absolute terms (above the audible threshold), so a full cadence is not called a defect while a real unresolved cluster still is | `naturalness_check.py` |
| the adaptive crest guard multiplied a part's lift by `crest / crest_floor`, which is zero for a pure tone or a fully sustained pad | the ratio is floored at 0.25, so a low-crest part is lifted less instead of vanishing | `mix_engine/chains.py` |

Still true after it: the sample player is one layer per key on the GM path, the stand-ins approximate the direction of
a layer they cannot re-synthesise, and nothing here was auditioned. `tests/test_treatment.py` holds the resolution
rules and the mix defaults; `tests/test_gate_no_loosening.py` holds the rows that must never become relaxable.
