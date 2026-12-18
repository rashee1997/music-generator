# Rust Port Audit — Music-Generator Engine

Date: 2026-12-18. Analysis only; no code changed.

## 1. Method

- Enumerated every `pub fn` in `scripts/rust_engine/src/*.rs`, `spatial_core` and `sfz_core`.
- Enumerated every Python file that imports `musicgen_dsp_rs` (28 files).
- Grouped the 437 Python scripts by directory and checked Rust usage per directory.
- Cross-checked against `docs/system_architecture.md` (which is partly stale: it says the crate exposes only `version()`, but it now exposes ~160 kernels plus the shared cores).

## 2. Rust crate inventory

`musicgen_dsp_rs` (v0.1.0, pyo3 0.22, numpy 0.22, rayon 1.10, num-complex 0.4, opt-level 3, LTO, no fast-math).

| Rust module | pub fns | Role |
|---|---|---|
| iir | 12 | SOS/allpass/bass-head/phaser/biquad-sweep/micro-ITD |
| hoa | 11 | HOA encode/decode/layout |
| coupled | 11 | coupled room modes |
| spatial | 11 | shared spatial core bindings (rotation, decorrelate, dynamics, DVF, HRTF, power map) |
| procedural | 10 | SOS cascade, Schroeder AP, FDN8, modal/bubble events, TV resonator |
| fxk | 5 | FX kernels |
| fast | 8 | moving encode, late tails, FIR, BS.1770 windows, SH real |
| mixcheck | 9 | block peak, interp centres, masked attacks, stem sum residual |
| ola | 7 | OLA add/wsum, Lagrange4, lagrange4_pos |
| stats | 7 | window energy, peak, envelope, telemetry frames |
| mix_fx | 5 | RBJ biquad chain, stem chain, reverb bus |
| stretch | 5 | time stretch, spectral split |
| modal | 4 | resonator sum, boxcar |
| modulators | 4 | envelope follower, multiband split |
| ear | 4 | ear cascade, hair cell |
| vocal | 3 | glottal pulse |
| voice | 4 | voice subtract/late gain |
| swell | 3 | phase-align blend, spectral bloom |
| waveguide | 3 | KL waveguide, wg string |
| svf | 2 | SVF mod |
| dynamics | 2 | follow rows |
| grid | 2 | grid eval |
| loudness | 2 | loudness blocks |
| room | 4 | raytrace, ISM |
| qa | 5 | band mean square, filtfilt mean square |
| humanize | 4 | fractal shape, smooth conv |
| stream | 5 | tap convolve, stereo convolve, late encode, STFT place/gain + BinauralStream |
| vocal (core) | 3 | glottal pulse |
| sfz | 1 | sfz voice |
| sfz_track | 2 | sfz render track, clear cache |
| coupled | 11 | (above) |
| clap_host | 2 | CLAP describe/render |
| (shared) spatial_core | 88 | SH rotation, partitioned conv, decorrelation, field dynamics, DVF, HRTF interp, power map |
| (shared) sfz_core | 72 | SFZ parser, sample decode, voice/track scheduling, blend |

Total musicgen_dsp_rs exports: ~160 kernels + 2 classes. Shared cores add 160.

## 3. Python modules that already use Rust (28)

| Area | Files | Kernels used |
|---|---|---|
| spatial_hrtf | _rust_ops, binaural_jit | ola, iir, hoa, stream, spatial, stats, mixcheck, ear, qa |
| phys_core | kernels, motion, coupled, mechanisms | procedural, modal |
| fx_engine | _fast, containers, modulators, mixfx, modfx | mix_fx, fxk, iir, stats |
| instrument_engine | render, shaping | modal, waveguide, svf |
| vocal_engine | source, tract, utils | vocal, waveguide |
| humanize_engine | noise, coupling | humanize, stats |
| grid_engine | grid | grid |
| room_engine | tracer | room |
| quality_gate | gate checks | qa, stats |
| sound_model | modal bank | modal |
| family_dsp | shaping | modal, boxcar |
| hybrid | layering | (conditional) |
| note_fx | (conditional) | (conditional) |
| sfz_py / sfz_rs / sfz_render | SFZ render | sfz, sfz_track |
| spatial (top) | (conditional) | spatial |
| clip_layers, warp | (conditional) | (various) |
| clap_host | CLAP | clap_host |
| engine_build_check, setup_skill | build checks | version |

## 4. Area-by-area coverage

| Directory | Py files | Rust users | Status |
|---|---|---|---|
| spatial_hrtf | 17 | 6 | Best covered: OLA, IIR, HOA, stream, spatial core all ported with numpy fallback |
| phys_core | 20 | 9 | kernels (procedural/modal) ported; excite, mechanisms, resonate still pure Python loops |
| fx_engine | 13 | 9 | _fast, containers, modulators ported; mixfx/modfx partly |
| instrument_engine | 12 | 6 | render/shaping ported; mic_array, techniques pure Python |
| vocal_engine | 20 | 3 | source/tract/utils ported; breath, consonant, nasal, performance pure Python |
| humanize_engine | 15 | 3 | noise/coupling ported; rest pure Python |
| mix_engine | 18 | 0 | No direct Rust; uses spatial_hrtf indirectly. bus/chains/placement pure Python loops |
| spatial_engine | 18 | 0 | No direct Rust; uses spatial_hrtf. hoa/render/trajectory pure Python |
| voice_engine | 9 | 0 | ops uses rust via vocal_engine/_rust_ops; render/classify/detect pure Python |
| room_engine | 7 | 2 | tracer ported; late.py pure Python |
| mix_engine (bus) | — | 0 | hoa_bus bottleneck (docs: 7-12 min on 3-min cues) not yet ported |

## 5. High-value pure-Python hot paths still unported

These are the heavy loops / DSP paths with no Rust kernel today. Each is a candidate for a port. Ordered by likely impact.

1. mix_engine/bus.py — hoa_bus: encodes all stems + early reflection taps into 36-ch 5th-order Ambisonics, evaluates trajectory.path (PCHIP/sway), crossfades multi-scene Eyring late rooms, decodes. Documented bottleneck (7-12+ min on 3-min 10-stem cues). No Rust port.
2. spatial_engine/hoa.py — HOA encode/decode helpers called by bus; some kernels exist (hoa.encode_block) but orchestration is Python.
3. spatial_engine/render.py — 7.1.4 VBAP + decorrelate orchestration; decorrelate kernel exists but render loop is Python.
4. mix_engine/chains.py — EQ/comp/FX chain orchestration; stem_chain_f32 kernel exists but chains.py does not call it (uses fx_engine).
5. voice_engine/render.py, classify.py, detect.py — voice repair pipeline; ops.py uses rust but render/classify/detect are pure Python.
6. vocal_engine/breath.py, consonant.py, nasal.py, performance.py — vocal DSP; only source/tract/utils ported.
7. phys_core/excite.py, mechanisms.py, resonate.py — excitation and resonance loops; only kernels/modal ported.
8. humanize_engine (12 of 15 modules) — timing/velocity humanization loops; only noise/coupling ported.
9. instrument_engine/mic_array.py, techniques.py — mic array simulation; pure Python.
10. room_engine/late.py — late reverberation; tracer ported, late not.
11. airabs.py — FIR cache eviction O(n) sum; valid Python fix exists but no Rust port.
12. environment.py, ambience — environment rendering loops.

## 6. Modules already well covered (do not re-port)

- spatial_hrtf: OLA, IIR, HOA, stream, spatial core, stats, mixcheck, ear, qa — all have Rust + numpy fallback.
- procedural kernels: sos_cascade, schroeder_ap, fdn8, modal_events, bubble_events, tv_resonator.
- SFZ: sfz_core (parser, decode, voice, track) shared with WASM preview.
- room raytrace/ISM, coupled modes.
- SFZ render (sfz_rs default when built).

## 7. Gaps in the Rust port itself (correctness, not coverage)

- PROPAGATION_KEYS in phys_core/scene.py is missing canopy_measured_spectrum, ground_flow_resistivity, radiation_directivity/anisotropy/orientation_deg (propagate.py computes them; scene.py does not list them). Fix: add to the list.
- phys_core/render.py _flow collapses a speed dict to .get('value', 4.0); excite.flow is scalar-only. Fix: accept the dict.
- airabs.py cached FIR eviction uses O(n) sum; should maintain a running counter (must stay exact and reset on clear_caches).
- procedural.rs: zero-copy slices, FDN ring buffer, modal_event split + early cutoff, trig elimination (near-bit-exact), hardware FTZ/DAZ (platform-specific). See earlier analysis.

## 8. Recommendations (priority)

1. Port mix_engine/bus.py hoa_bus to Rust (highest impact; documented 7-12 min bottleneck). Needs a streaming chunk design matching stream.rs.
2. Port voice_engine/render + classify + detect (voice repair is user-facing and slow).
3. Port vocal_engine breath/consonant/nasal/performance (per-note DSP).
4. Port phys_core excite/mechanisms/resonate loops.
5. Port humanize_engine timing/velocity loops.
6. Fix the three small propagation/flow/airabs gaps first (cheap, correct).
7. Keep Python as the decision layer; Rust stays pure arithmetic with numpy fallbacks, per the seam in docs/system_architecture.md §5.

## 9. Notes

- All Rust kernels keep a numpy/Python fallback behind `*_rust_ops.have()` / `backend()`. This pattern must be preserved for every new port.
- No fast-math: opt-level 3, LTO, codegen-units 1, no reassociation. New ports must match this to stay bit-identical.
- Tests in tests/test_rust_port_parity.py and tests/test_procedural_mechanisms.py are the parity template for new ports.