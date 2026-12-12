# Rust Spatial Migration Plan — `musicgen_dsp_rs`

## 1. Constraints & Target Architecture

- **Python owns decisions, Rust owns arithmetic:** presets (`presets/`), scores (`scores/`), direction (`direction/`), gate profiles, trajectories and scene resolution stay Python. Rust receives only resolved numeric arrays + scalar params. No preset/space/intent value is hard-coded in Rust (`AGENTS.md` §1; `CHECKLIST.md` §2 Phase 5, §7 rules 1/2/7). Mirrors `compute.py:cache_tag()/info()` seam and `spatial_hrtf/binaural.py:_hrtf_cfg()` / `mix_engine/theatrical.py:_hoa_bus()`.
- **No new acoustic numbers:** every coefficient, crossover, RT60, head set and target comes from existing preset/schema defaults (`references/data/mix_defaults.json`, `mix_schema.py`, `presets/outputs/*.json`). Rust must not introduce a tier-1-relaxable value.
- **Determinism:** seeded generation stays Python (`dsp_utils.make_ir(seed=3)`, `room.late_ir(seed)`, `decorrelate._coefficient(seed)`). Rust accumulation order is fixed; `rayon` may parallelise only across independent stems/taps with sequential indexed sum. No `fastmath`/unordered reduction (precedent: `binaural_jit.py` header, `jit_compat.py`).
- **A/B parity + cache safety (DECIDED §6.1):** `MUSICGEN_NO_RUST=1` must be bit-identical to the Python path on OLA kernels and `<1e-6` elsewhere. Cache keys do **not** carry Rust backend/version: `_chain_key()` (`mix_engine/chains.py:286`, already includes `compute.cache_tag()` + `_code_tag()`) and `stem_gate._gate_key()` are unchanged by Rust, so a `maturin` rebuild or an A/B `MUSICGEN_NO_RUST=1` check never invalidates the disk cache. Backend (`rust`/`python`) is logged in render metadata/provenance only. `MIX_CACHE_VERSION` stays `2` while Rust matches Python `<1e-6`; it bumps `2 → 3` only for an intentional math change (the `_doppler` Lagrange4 unification, §6.8, done in Python first). `binaural.MAGLS_VERSION=3` + `_magls_tag()` unchanged (decoder build is not ported).
- **Memory ceiling:** single PC ~10 GB usable. Current peak is documented at 13–14 GB for 7.1.2 (`dsp_utils.active_lufs` comment, `docs/mix_memory_profile.md` §2/§8: 9.1 GB at order 4, 31 stems) capped only by `resources.available_gb()` − `HEADROOM_GB=3.0` (`scripts/resources.py`) and `dsp_utils._workers_that_fit()` / `hoa.HoaBus.workers_that_fit()`. Rust Phase 2 must not regress peak RSS; Phase 1 must be peak-neutral.
- **Fallback is mandatory:** missing `.pyd`/`.so`, `MUSICGEN_NO_RUST=1`, or import error → pure-Python path, same signature. Precedent: `binaural_jit.py:HAVE_NUMBA` + `MUSICGEN_NO_JIT=1`, `jit_compat.py:HAVE_NUMBA`, `compute.py:_fail_over()`.
- **Sample rate:** engine renders at `SR=44100` (`mix_engine/core.py:SR`, `spatial_hrtf/binaural.py:SR`, `spatial_engine/render.py:sr=44100`). `stereo_48k.json:rate_hz=48000` is a post-resample deliverable, not an engine rate. Rust kernels must take `sr: u32` and support any `sr` the Python caller passes; no 48 kHz-only assumption.
- **Layouts/dtypes (DECIDED §6.3):** hot path is `float32`, `(N, C)` C-contiguous (`np.ascontiguousarray` in `dsp_utils._run()`, `bus.process_stem()` returns `float32`). `float64` is **preserved strictly** at the Rust boundary wherever Python uses it today — no `f32` migration: `spatial_engine/render.py:render_stems()` → `(N, channels)` `float64` and `LayoutBus.acc` `float64`; `bass.py:lr4/highpass/lowpass/lfe_*` and `decorrelate.allpass()` → `float64` (LR4/allpass poles sit close to `z=1` at 44.1/48 kHz; `f32` quantisation measurably drifts coefficient/phase — pro EQ/mastering practice keeps biquad state in `f64`); `binaural.spatialize/reflections/late` → `float64` internals, `float32` return; `hoa` field → `float32 (N, K)`, `K=(order+1)**2` (36 at order 5), decoder spectra `(2, M, K) complex64` (`hoa.HoaBus.decoder_spectra()`). Cost is negligible in streaming: `(36, 4096)` in `f64` is 1.18 MB, L2/L3-resident.

```
PHASE 1 — drop-in hot kernels (whole-array, same shapes as today)
  Python caller (pipeline.py stage5 → mixer.mix_stems / spatial_render.render_deliverable)
    ├─ mix_engine/bus.py:mix_stems(score, stems, bus) ── per-stem chain (Python/Pedalboard, unchanged)
    ├─ mix_engine/placement.py:_place() ── binaural route decision (Python, _binaural_route)
    ├─ spatial_engine/hoa.py:HoaBus.add()/result() ── _FieldSink decode per ROWS=65536 block
    └─ spatial_engine/render.py:LayoutBus.add()/result() ── discrete 7.1.4 / 5.1 summing
         │  PyO3 call:  fn(x: PyReadonlyArray<f32|f64>, params…) -> PyArray<f32|f64>  (C-contig; f64 preserved, §6.3)
         ▼
    musicgen_dsp_rs (Rust): ola_add/ola_wsum/lagrange4, encode/encode_many matmul,
      tap multiply (SciPy FFT, §6.2), LR4/allpass biquads (f64), bass_head split, decorrelate,
      widen/mono_below, true_peak block stats  ── returned whole-array, written as today

PHASE 2 — 4096-sample streaming hoa_bus + multi-target renderer (B=4096 fixed internal constant, §6.6)
  Python: still resolves presets → trajectory.path() grid (HOP=64), room.taps(), magls()
    ├─ HoaBus (order K=36) ── per-stem / per-tap / per-scene streaming encoder
    ├─ LayoutBus (12ch 7.1.4) ─┐
    ├─ binaural (2ch) + bass_head ┼─► shared 4096-sample block loop, state structs per source/bus
    └─ ambix (36ch ACN/SN3D) ──┘    one block feeds all requested targets; Python writes per-block
         │  PyO3 streaming:  HoaBusStream::push(block: (4096,K|C)) -> block out   (state in Rust; realfft, §6.2)
         ▼
    Rust holds: IIR/allpass states (f64), fractional-delay ring, partitioned-conv partitions & tails
      (realfft, reused scratch, zero alloc per block), OLA history, envelope state. Trajectory/
      spatial interpolation stays on its fixed 64-sample control grid (HOP=64), independent of 4096.
      Python holds only the preset/decision layer, the master chain, the two-pass gate meter,
      and the output file handle.
```

## 2. Cascading Impact Matrix

| Module/File | Current Role | Phase 1 Change | Phase 2 Change | Risk |
|---|---|---|---|---|
| `scripts/pipeline.py` (`stage5_mix_and_master`, `stage6_ci_quality_suite`) | Orchestrates Stage 5 via `mixer.mix_and_master()` or `spatial_render.render_deliverable()`; Stage 6 measures the written WAV via `quality_gate.run_gate()` | No signature change. Rust kernels are internal to Stage 5; `stem_cache.audio_hash` / gate rows observe only the WAV | Stage 5 gains an optional streaming entry; Stage 6 unchanged (still reads file). Draft/full path (`out/_draft_*`) unchanged | Low — if Rust output ≤ parity tolerance, gate is blind to the swap |
| `scripts/mixer.py` (facade) + `scripts/mix_engine/bus.py:mix_stems()/mix_and_master()` | Public surface; `mix_stems` sums `dry/send (n,2) float32`, reverb return, DC-block; `process_stem()` → `process_chain()` + `_place()` | Replace only leaf kernels called from `bus.py`/`dsp_utils.py` (see below). `mix_stems` signature `(score, stems, sr, ctx, bus)` and `STATE['processed']` unchanged | `mix_stems` keeps whole-sum for `stereo`/`binaural` unless `hoa_bus` streaming is selected; do **not** re-architect the stereo sum in Phase 2 | Medium — `bus.py` holds `dry+send+ret` whole-`(n,2)`; streaming it would change `trim_tail`/`wrap_loop`/`fades` semantics |
| `scripts/mix_engine/dsp_utils.py` (`make_ir`, `reverb_bus`, `widen`, `mono_below`, `duck_gain`, `active_lufs`, `lufs`, `true_peak_db`, `finalize_pcm`, `_validate_export`) | IR synthesis (seeded, Python `default_rng`), Pedalboard convolution reverb, width/allpass, envelope ducking, loudness/true-peak, dither/DC-servo | Port pure kernels: `widen()` FFT-allpass, `mono_below()` LR/sosfilt, `true_peak_db` blockwise max, `active_lufs` window RMS loop. **Keep in Python:** `make_ir`/`_ir_from_geometry` (seeded RNG + preset dispatch), `reverb_bus` Pedalboard `Convolution` board, `apply_dither` (seeded `default_rng(12345)`), `finalize_pcm` | `reverb_bus` partitioned-conv retires the `np.pad(x, len(ir))` whole-buffer pad; `duck_gain` envelope becomes a streaming follower (see §3). `trim_tail`/`wrap_loop` stay Python (length decisions) | High if `make_ir` RNG is reimplemented in Rust — float64 `standard_normal` streams will not match NumPy PCG64. Keep RNG in Python and pass the finished `(IR_len,2) float32` IR across the boundary |
| `scripts/mix_engine/mastering.py:master_chain()` (+ `virtual_bass`, `section_gain`, `rest_gain`) | Pedalboard tone/glue/`BrickwallLimiter` loop with LUFS convergence (`converge.max_iterations`, `tolerance_lu`), `virtual_bass` tanh harmonics, section/rest gain curves | **UNCHANGED in Rust (DECIDED §6.4).** Pedalboard is already compiled C++ (JUCE), GIL-releasing; it runs once on the final bus. Porting the limiter gains ~nothing and risks peak/loudness drift. Only stateless math may be called if measured: `section_gain` smoothing (`_moving_average`), `virtual_bass` envelope ratio | **Excluded from streaming (DECIDED §6.4).** Compressor/limiter lookahead + LUFS convergence are whole-programme decisions; streaming them changes `reached` LUFS. Only per-block gain-curve *application* (`section_gain`/`rest_gain`/`theatrical` curves, Python-computed) may run in Rust | High if attempted — a Rust limiter is a new algorithm, not a port. Exclusion keeps `delivery.true_peak` / `master.lufs` rows stable |
| `scripts/mix_engine/theatrical.py` (`theatrical_tone`, `theatrical_multichannel`, `_hoa_bus`, `sympathetic_bed`) | `_hoa_bus()` is the bus-selection seam (returns `HoaBus` or `LayoutBus`); theatrical low-mid/air are envelope-driven whole-array processors | No Rust change. `_hoa_bus()` stays the single place that decides `hoa_bus` vs `per_stem` vs `LayoutBus` | Phase 2 `hoa_bus` streaming is constructed here. `theatrical_multichannel` linked gain across channels must remain a Python-computed per-block curve applied in Rust, never a per-channel independent Rust gain | Medium — duplicating bus selection in Rust would fork the route decision (`placement._binaural_route` forbids per-track fallback) |
| `scripts/mix_engine/placement.py:_place()` (+ `_binaural_route`, `_stereo_room`, `fractional_delay`, `micro_itd`) | Per-stem placement: binaural vs analytic route (once per piece), `spatialize_pair/spatialize` vs `spatial.spatialize_stem`, distance/air laws, width/widen/pan | Port `fractional_delay()` (4-point Lagrange, already duplicated in `binaural_jit.lagrange4`) and `micro_itd` one-pole loop. **Keep in Python:** route decision, `pair_half_width`, preset lookups | `fractional_delay` gains a ring-buffer state (see §3). `_place` itself stays whole-array: it is called per stem before the bus, and the bus is where streaming pays | Low–Medium — `fractional_delay` has two existing implementations (`placement.py` vs `binaural_jit.py`) that must be unified to one Rust kernel |
| `scripts/spatial_engine/hoa.py` (`HoaBus`, `_FieldSink`, `encode`, `encode_many`, `tap_signals`, `allrad_matrix`/`allrad2_matrix`, `_late`, `_reflections`, `_source`, `_place_all`, `ambix`, `read`, `window_span`) | The order-5 bus: encodes direct + image-source taps + late field into `(N,K)` field, decodes per `ROWS=1<<16` block via `_FieldSink` (binaural overlap-save, speakers matmul, ambix scale). Already block-streamed at the sink; `tap_signals`/`read`/`_late` are still whole-`n` | Port the inner loops only: `encode`/`encode_many` row-block `signals @ gains` (`(ROWS,T)@(T,K)`), `_FieldSink._binaural` (`rfft` → `einsum(f,k)` → `irfft`), `tap_signals` per-tap `spec * resp` + `irfft`, `read()` CubicSpline evaluation. Keep in Python: `room.taps()` geometry, `allrad_matrix` build (1200-point VBAP pan, cached in `_ALLRAD`), `trajectory.path()` | Replace `ROWS=65536` block loop with a true 4096-sample streaming `HoaBus`: per-source state, partitioned tap convolution, per-scene crossfade weights (`_states`/`scene_weights`). `_alloc` memmap path and `IN_RAM_BYTES=768MB` spill become unnecessary for the field but stay for the output write | High — this is the Phase 2 core. `_FieldSink` history reset on non-contiguous `start` (`self._hist[:]=0`) must be preserved: each contribution (tap group, late tail, source) starts from silence |
| `scripts/spatial_engine/render.py` (`render_stems`, `LayoutBus`, `render_deliverable`) | Discrete multichannel: `_mono_fold` mid, VBAP `pan.gains`, LFE send/highpass, `decorrelate.bus`, per-channel float64 accumulation (`LayoutBus.acc`) | Port `_mono_fold` + VBAP gain application loop and `LayoutBus._add` accumulation, **`float64` preserved (DECIDED §6.3)**. Keep `config.*` layout/LFE decisions in Python | `LayoutBus` becomes a streaming accumulator: per-channel `float64` running sum + LFE bus state across 4096 blocks, summed in fixed stem index order. `render_stems` whole-array `float64` signature preserved | Medium — `LayoutBus.acc` stays `float64`; a `float32` accumulator would change rounding on 12-channel sums and is rejected (§6.3) |
| `scripts/spatial_engine/bass.py` (`lr4`, `lowpass`, `highpass`, `send_gain`, `lfe_bus`, `lfe_bus_pair`, `lfe_channels`, `allpass_cascade`, `delay_samples`, `guard`, `release_fade`) | LR4 = 2× cascaded Butterworth `sosfilt` (float64); LFE sum + stopband guard + release fade; mode-dependent LFE1/LFE2 decorrelation | Port `lr4` SOS cascade, `lfe_bus._low_sum`, `guard`, `allpass_cascade` (`lfilter` recursion), `delay_samples`, `release_fade`. Coefficients still computed by SciPy `butter()` in Python and passed in as `SOS (sections,6)` floats — Rust does not design filters | Streaming: LR4 SOS state `(sections, 2ch, zi)` carried across blocks; `release_fade` is a tail operation (Python, at flush). `lfe_bus_pair` stereo_bass common-sum rule must stay exact | Low — pure IIR, well-bounded. Coefficient passing (not design) keeps parity with SciPy Butterworth |
| `scripts/spatial_engine/bass_head.py` (`apply`, `split`, `measure`, `config`) | Headphone low band: LR4 split at `crossover_hz=120`, shared mono low band + `gain_db`, idempotent | Port `split`/`apply` (LR4 + `0.5*(L+R)` shared band). Keep `config()`/`DEFAULTS` and `measure()` in Python (gate row `imm.head_bass` reads `measure`) | Same kernel, streaming SOS state. Must run **after** the binaural decode and **before** `mastering.py:master_chain(width=False)` — order is load-bearing (`hoa.HoaBus.result()` calls it last) | Low — small, stateless except SOS state |
| `scripts/spatial_engine/decorrelate.py` (`allpass`, `bus`, `_coefficient`) | First-order allpass `y[n]=-a·x[n]+x[n-1]+a·y[n-1]`, `a` from seeded `default_rng(seed).uniform` per channel | Port `allpass` recursion only. **Keep `_coefficient` RNG in Python** (NumPy PCG64 stream) and pass `a: f64` in | Streaming: one `y[n-1]` state per channel. `bus()` sorted-channel iteration order (`sorted(channels.items())`, seed `1009+i*7919`) must be preserved | Low — one-pole recursion, trivially streamable; RNG is the only parity trap |
| `scripts/spatial_hrtf/binaural.py` (`spatialize`, `spatialize_pair`, `reflections`, `late`, `_stft_place`, `_doppler`, `magls`, `gains`, `apply_near_field`, `stft_gain`, `_air_moving`) | Per-stem HRTF route: fixed source = 2 convolutions (`compute.conv` with `g @ dec[e]`, `dec (2,K,256)`); moving = `_stft_place` (block 1024, hop 256, OLA) + Doppler + time-varying air; reflections = per-tap conv; late = per-direction conv | Port `_stft_place` OLA accumulation (`_ola_rows`/`_ola_wsum_batch` → Rust, replacing `binaural_jit.ola_add/ola_wsum`), fixed-source `g @ dec[e]` matmul + convolution, `_doppler` fractional-delay read. **Keep in Python:** `magls()` build + disk cache (`MAGLS_VERSION`), `gains()` (`sph.sh_matrix`), `set_dataset`/`_load_hrirs` | Streaming `_stft_place`: OLA `wsum` denominator and per-ear output buffers become cross-block state; STFT frame (1024) ≠ block (4096) — frame clock must be independent of block clock (see §3). `spatialize` sr-must-equal-44100 check stays Python | High — STFT/OLA with a 4096 block that is not a multiple of hop 256 alignment, plus Doppler resampling, is the subtlest Phase 2 item. `lagrange4` is already available in `binaural_jit` but `_doppler` still uses `CubicSpline` — unify before porting |
| `scripts/spatial_hrtf/binaural_jit.py` (`ola_add`, `ola_wsum`, `lagrange4`, `HAVE_NUMBA`) | Numba kernels + pure-Python fallback; `MUSICGEN_NO_JIT=1` → bit-parity | Rust replaces Numba as the compiled path for these three kernels. Python fallback becomes the `MUSICGEN_NO_RUST=1` path (keep the Numba path as a third tier during migration, then retire) | Same kernels, now with explicit cross-block state structs instead of whole-buffer `buf/rows/starts` | Low — these are the ideal Phase 1 proof: small, pure, already parity-tested (`tests/test_acoustic_realism.py` JIT on/off) |
| `scripts/spatial_hrtf/room.py` (`taps`, `absorption_fir`, `apply_absorption`, `late_ir`, `eyring_rt60`, `modal_*`) | Geometry → image-source taps; 129-tap linear-phase absorption FIR (cached, read-only); late IR synthesis (seeded) | Port `apply_absorption` (`oaconvolve` + `group_delay` centred read-out) only. **Keep in Python:** `taps()` image enumeration, `absorption_fir` design (`firwin2`, cached in `_FIR_CACHE` — pass the finished FIR in), `late_ir` seeded synthesis, `eyring_rt60` | Partitioned convolution for tap + late tails (see §3). FIR design stays Python; Rust receives `(129,) float32` FIR + spectra cache keyed by `(coeffs, size, sr)` as today (`hoa._absorption_response`) | Medium — `apply_absorption` centred read-out (`out[g:g+len(x)]`, `g=64`) is a classic off-by-64 bug source in a streaming rewrite |
| `scripts/spatial_hrtf/decoder.py` (`magls_bin`, `LoudspeakerSetup`, `vbap`) | MagLS decoder construction from measured HRIRs; VBAP hull/triangulation | **No Rust change in either phase.** Decoder build is a once-per-head-set, disk-cached computation (`binaural.magls()` ~4 s, then `.npy` load). Rust receives the finished `(2,K,256) float32` array | Same. Excluding decoder construction from Rust avoids reimplementing `scipy.spatial.ConvexHull` VBAP and MagLS optimisation | Low (by exclusion) — the plan must state this explicitly so scope does not creep |
| `scripts/spatial_engine/master.py` (`master`, `binaural`, `limit`, `programme_lufs`, `_dc_block`) | Multichannel master: single scalar gain to LUFS target, linked true-peak limiter (`limit`: oversampled peak → lookahead min-filter → release), DC block | **UNCHANGED in Rust (DECIDED §6.4)** — same exclusion as `mastering.py`. Only `_dc_block` SOS may be called as a stateless kernel | Phase 2: **excluded** from streaming. Only `_dc_block` SOS may stream | Medium–High if attempted — `limit` is a lookahead algorithm; a causal streaming version is a different limiter. Out of Rust scope |
| `scripts/spatial_engine/trajectory.py`, `scripts/spatial_engine/rotate.py`, `scripts/spatial_engine/pan.py`, `scripts/spatial_engine/downmix.py`, `scripts/spatial_engine/nfc.py`, `scripts/spatial_engine/adm.py` | Trajectory grid (`HOP=64`, PCHIP keyframes), Wigner-D rotation, VBAP gains, downmix folds, near-field compensation | Port only `pan.gains` application and `encode` gain interpolation (`hoa.encode` already interpolates `(m,K)` gains linearly between control points). **Keep in Python:** `trajectory.path()` (PCHIP, tempo-map dependent), `rotate.apply` Wigner-D, `nfc.apply` | Trajectory evaluation stays Python and produces the per-block gain/delay curves that Rust consumes. That is the Python/Rust boundary for Phase 2 | Low — boundary is already clean; Rust must not learn about bars/sections/tempo maps |
| `scripts/spatial_gate.py`, `scripts/quality_gate.py`, `scripts/project_gate.py`, `scripts/channel_qa.py`, `scripts/headsets.py`, `scripts/lfe_qa.py` | Gate rows `imm_*`, `mix.*`, `master.*`, `delivery.*` measuring delivered WAVs; `headsets.measure()` names the head set | No change. Rust output must keep every row within tolerance (see §4) | Same. Gate still measures files, never Rust internals | Low — verification surface, not a port target |
| `scripts/mix_bench.py`, `scripts/helpers/bench_mix.py`, `scripts/helpers/bench_memory.py` | Benchmarks: `bench_memory.py` peak-RSS cases (`lufs`/`mix`/`validate`), `bench_mix.py` timing | Add a Rust A/B mode (`--backend rust|python`) that runs the same fixture through both paths and reports `max|Δ|`, peak RSS, wall time | Same harness becomes the Phase 2 exit-gate runner (4096-block vs whole-array) | Low — extend, do not replace; memory claims need the same bench |
| Tests: `tests/test_hrtf.py`, `test_immersive_v2.py`, `test_immersive_v2_phases.py`, `test_immersive_v3.py`, `test_immersive_31.py`, `test_immersive_3_2.py`, `test_spatial_engine.py`, `test_spatial.py`, `test_spatial_quality.py`, `test_mix_engine.py`, `test_mix_cache.py`, `test_acoustic_realism.py` (JIT on/off precedent), `test_hoa_absorption_cache.py`, `test_dual_lfe.py`, `test_lfe_qa.py` | Existing correctness surface | Add Rust-parity tests mirroring the JIT on/off pattern: same fixture, `MUSICGEN_NO_RUST=0/1`, assert tolerance (see §4). No existing test is modified to pass | Add streaming tests: block-size invariance (4096 vs whole), tail/flush correctness, scene-crossfade at block boundaries, silent/zero-length stems | Medium — the test files above are the exit gate; new tests must not weaken existing assertions |

## 3. Stateful DSP Boundary Spec

Block size for Phase 2: `B = 4096` samples — a **fixed internal constant** in Rust, not a preset key (DECIDED §6.6). Presets (`AGENTS.md`) encode musical/spatial intent, not CPU cache geometry. 4096 = ~93 ms @ 44.1 kHz / ~85 ms @ 48 kHz; `(36, 4096)` `f64` = 1.18 MB, L2/L3-resident, and aligns with power-of-2 `realfft` partitions. **Invariant:** spatial parameter/trajectory interpolation stays on its fixed control step (`trajectory.HOP=64`, per §3 encoder row) — never tied to 4096 — so a future block-size change can never change rendered audio. All state structs are per-source/per-bus instances in Rust; Python owns construction (from presets) and destruction (at piece end). Column-major vs row-major: Python arrays are `(N, C)` C-contiguous; Rust `numpy` (rust-numpy) must require `LAYOUT::C` and copy F-contiguous views to C on entry (never silently transpose).

| Operation | File | Scope | State Carried Across 4096-Sample Blocks | Edge Case |
|---|---|---|---|---|
| LR4 crossover (`lr4`/`highpass`/`lowpass`, 2× Butterworth SOS) | `spatial_engine/bass.py`, `bass_head.py:_lr4/split` | Per-stem (LFE send split), per-bus (`bass_head` on decoded pair, `guard` on LFE bus) | SOS `zi` per section per channel: `SosState { sos: (S,6) f64 coefficients (passed in), zi: (S, C) f64, sr }`. Two cascaded `sosfilt` passes = one SOS with `zi` chained | Empty stem (`len==0`): no state created, no output. `sr` change mid-piece: rebuild coefficients in Python, reset `zi` (must never reuse 44.1 kHz `zi` at 48 kHz) |
| Allpass decorrelator (`allpass`, `allpass_cascade`) | `spatial_engine/decorrelate.py`, `bass.py:allpass_cascade` | Per-channel (surround/height bus, LFE2 upper band) | One `y_prev: f64` per channel per stage: `AllpassState { a: f64, y_prev: f64 }` (cascade: `Vec<AllpassState>`, one per stage) | `amount==0` → identity, no state. Block boundary must not reset `y_prev` (click). Seed/`a` computed in Python, never in Rust |
| Fractional-delay / Lagrange4 (`lagrange4`, `placement.fractional_delay`, `micro_itd`) | `spatial_hrtf/binaural_jit.py`, `mix_engine/placement.py`, `binaural.py:_doppler` | Per-stem per-channel (Doppler read, micro-ITD far channel) | Ring buffer of last 4 input samples + fractional offset counter: `FracDelayState { ring: [f32; 4], write_pos: usize, delay: f64 }`. Delay itself is a Python-computed per-block curve (trajectory), not a Rust decision | Delay ≥ block length: ring must be sized to `ceil(max_delay)+4`, not fixed 4. `pos` clamping at stream start/end (today: `clip(0, n-1)`) must be reproduced at flush, not per block |
| CubicSpline Doppler read (`binaural._doppler`, `hoa.read`) — **REMOVED by Phase 0.5 (DECIDED §6.8)** | `spatial_hrtf/binaural.py`, `spatial_engine/hoa.py:read` | Per-stem (moving source direct + moving image tracks) | **No state: Lagrange4 is a local 4-tap FIR.** `binaural._doppler` is unified from `CubicSpline` (global tridiagonal solve, non-causal prefilter — breaks clean 4096 streaming) to `lagrange4` (already in `binaural_jit.py`) **in Python first**, in isolation, with `MIX_CACHE_VERSION 2 → 3`. Only 3 samples of cross-block state remain (`FracDelayState` ring, §3 frac-delay row) | Same as frac-delay row. `hoa.read` CubicSpline is unified identically before any Rust port. Moving-source span is the whole stem (`hoa._span` returns `(0,n)` for trajectory sources), so no span shortcut applies |
| Partitioned FFT / OLA convolution — head filters (`_FieldSink._binaural`, `_stft_place`) | `spatial_engine/hoa.py:_FieldSink._binaural`, `spatial_hrtf/binaural.py:_stft_place` | Shared bus (one decoder for the whole field) / per-stem (STFT place) | Overlap-save history: `_hist (L-1, K) float32` (`L=256` MagLS taps) per contribution stream; OLA `wsum` denominator buffer + per-ear output tail. In streaming form: `PartConvState { hist: (L-1, K), fft_size: M, spectra: (2, M, K) complex64 }` — spectra are built once per bus in Python (`decoder_spectra()`) and passed in | `_FieldSink` resets `_hist` to zero on a non-contiguous `start` (new contribution). Streaming must replicate: a new source/tap/late contribution = fresh zero history, not carried history. STFT frame 1024 / hop 256 is **not** a divisor of 4096 alignment in general — frame clock is independent (see below) |
| Partitioned convolution — room (tap absorption FIR, air, late IR, shared reverb IR) | `spatial_hrtf/room.py:apply_absorption`, `hoa.tap_signals/_late`, `dsp_utils.make_ir/reverb_bus`, `binaural.reflections/late` | Per-tap (129-tap FIR, delay = sample offset), per-room (late IR, shared stereo IR) | Uniform partitioned overlap-save: input block spectra ring (`Vec<Complex32>` per partition — Rust `Complex32` = `Complex<f32>` = NumPy `complex64`; **not** `Complex64`, which is `Complex<f64>` = NumPy `complex128`), IR partitions (precomputed in Python from the finished IR/FIR), output overlap tail. `PartConvState { in_spectra: ring, ir_partitions: Vec<Complex32>, tail: Vec<f32> }`. Tap delay stays a Python-side sample offset (`tap_signals` writes at `d`), never a phase ramp | IR longer than one partition (cathedral RT60 5.2 s ≈ 229 k samples): partition count must be derived from IR length, not fixed. `late_ir` length `min(12, rt60*1.6)*sr` — same rule. Flush must emit the full tail (`len(ir)` samples), matching today's `np.pad(x, len(ir))` in `reverb_bus` |
| STFT time-varying filter (`stft_gain`, `_stft_place`, `_air_moving`, `apply_near_field` DVF) | `spatial_hrtf/binaural.py` | Per-stem (moving source, near-field DVF) | Analysis window state: `StftState { frame: 1024, hop: 256, window_sum: Vec<f32> (wsum, len = block+history), pending_frame: Vec<f32> }`. Gain curve `g (F, K)` is Python-computed per frame (direction at frame centre) and passed per block as `(num_frames_in_block, K)` | `stft_gain` pads with `block` zeros on both sides and divides by `wsum`; streaming must carry the right-side pad into the flush or the last 1024 samples are short by the window denominator. `_air_moving` blends a grid of distance filters — that blend stays Python (per-block weight curve) |
| Encoder gain interpolation (`hoa.encode` `(m,K)` branch, `trajectory.at_samples`) | `spatial_engine/hoa.py:encode`, `trajectory.py:at_samples` (`HOP=64`) | Per-source (moving source direct + each image track) | Control-grid cursor: `GainCursor { grid: (m,3) path (Python-owned), next_idx: usize, frac: f32 }`. Rust interpolates linearly between control points exactly as today (`g[i]*(1-fr)+g[i+1]*fr`) | Grid step is **fixed at 64 samples (HOP), independent of the 4096 block (DECIDED §6.6 invariant)** — changing the internal block size must never change audio. `at_samples` uses `np.interp` over `arange(len(p))*HOP` — Rust must use the same linear rule, not PCHIP (PCHIP is only in `trajectory.path` construction, in Python) |
| Scene crossfade (`hoa._states`, `scene_weights`, `scene_fade_samples`) | `spatial_engine/hoa.py` | Shared bus (one room per scene, windows sum to 1) | Per-scene input weight window `w (n,) float32` is Python-computed whole-length today; in streaming form Python supplies per-block `w_block (4096, num_scenes)` and Rust multiplies the feed per scene. No Rust state beyond the block weight slice | `scene_fade_samples` **requires** `transition_s` or `transition_bars` (raises otherwise — a 1-sample fade is a click). Rust must not be given a scene it cannot weight. Windows that are all-ones (`np.all(w==1)`) are elided in Python (`_states` returns `None` window) — preserve the elision |
| Envelope followers + ducking (`dsp.envelope`, `dsp_utils.duck_gain`, `theatrical.theatrical_send_gain`, `wet_tail_gate`, `dsp.compressor` detector) | `scripts/dsp.py`, `mix_engine/dsp_utils.py`, `theatrical.py`, `dsp_utils.wet_tail_gate` | Per-stem (duck source → ducked stem), shared bus (theatrical detail gain from `dry_ref`), per-stem (`wet_tail_gate` on recorded parts) | Control-rate follower state: `EnvState { prev: f64 (per channel), block_peak partial, rate: 400 Hz }` — the follower runs at `sr//rate` block peaks (`dsp._follow_rows`), not per sample. `duck_gain` lookahead shift (`lookahead_ms`, applied **after** smoothing) needs a lookahead delay line of `ceil(lookahead_ms*sr/1000)` samples | Zero-phase variants (`sosfiltfilt` in `duck_gain` smoothing, `mono_below`, `theatrical._theatrical_low_mid` band measurement) **cannot stream causally**. They stay whole-array Python in both phases, or are replaced by a causal equivalent with an explicit parity note. Do not silently stream a `filtfilt` |
| Mastering compressor/limiter + LUFS convergence (`master_chain`, `spatial_engine/master.limit`) | `mix_engine/mastering.py`, `spatial_engine/master.py` | Shared bus (whole programme) | **EXCLUDED from Rust entirely (DECIDED §6.4).** No state struct exists for this. Limiter lookahead (`master.limit`: centred `minimum_filter1d`/`uniform_filter1d` window, oversampled peak envelope) + iterative LUFS gain correction are whole-programme algorithms in already-compiled C++ (Pedalboard/JUCE) | N/A — if ever revisited, a causal version is a new limiter requiring gate recalibration, not a port. Not in scope |
| Loudness metering for gate rows (`meters.master_measures`, `dsp.meter`, `loudness.Blocks`) | `mix_engine/meters.py`, `scripts/dsp.py`, `scripts/loudness.py` | Shared bus (delivered programme) | **EXCLUDED for gate rows (DECIDED §6.5): two-pass `pyloudnorm` on the finished file stands.** BS.1770-4/-5 integrated loudness is inherently two-stage gated (400 ms blocks / 100 ms hop, −70 LKFS absolute gate, then −10 LU relative gate over the whole programme). A one-pass stream computing only 400 ms block energies (~10 floats/s) and gating at the end is possible, but `pyloudnorm` on a 3-minute file costs milliseconds and guarantees identical K-weighting derivation across sample rates. Streaming block energies may be reported for progress only; they never feed a gate row. `dsp.true_peak_db` blockwise max is the only metering kernel eligible for Rust | Same. Any future streaming meter must match `meters.master_measures` within `0.01 LU` / `0.1 dB` on fixtures before a gate row may read it |
| Tail padding / length extension (`reverb_bus` pad, `trim_tail`, `wrap_loop`, `fades`, `fit`, `hoa._span` pads) | `dsp_utils.py`, `bus.py:mix_and_master`, `hoa.py` (`SPAN_LEAD_S=0.25`, `SPAN_PAD_S=1.0`) | Per-stem / shared bus | Flush operation, not steady-state: `flush()` emits `max(IR_len, reflection_delay_max, SPAN_PAD)` tail samples through the same state structs, then `trim_tail`/`fades` (Python) decide the final length | Silent/zero-length stems: `_span` returns `(0,0)` and `_run` returns immediately — streaming must emit zero blocks, not hang waiting for input. `wrap_loop` folds the tail onto the start (needs the tail **before** the body is finalised) — looped pieces cannot stream the master tail; they flush, then wrap in Python |
| `hoa_bus` disabled path (`engine: per_stem`, `LayoutBus`, stereo `mix_stems`) | `theatrical._hoa_bus`, `bus.mix_stems`, `placement._place` | Per-stem | Phase 2 streaming applies **only** when `immersive.engine == "hoa_bus"` (or a `LayoutBus`/`HoaBus` is passed as `bus=`). The stereo `mix_stems` dry/send sum and the per-stem `binaural.spatialize` route keep their current whole-array code paths untouched | A Rust streaming bus must never be selected implicitly. If the extension is missing, `_hoa_bus` falls back to `per_stem` with the existing printed warning — the same behaviour as missing head data today |
| Deterministic parallel accumulation (`hoa._place_all`, `bus.mix_stems` ThreadPoolExecutor) | `spatial_engine/hoa.py:_place_all`, `mix_engine/bus.py:mix_stems` | Shared bus | Per-worker private output buffers (`own.out (n, out_channels)`, `stereo (n,2)`, `sends` dict) summed **sequentially in fixed stem index order** after the pool joins (`for own, st, sd in parts:` — pool.map preserves order). Rust `rayon` must use the same rule: parallelise per-stem/per-tap scratch, sum in index order with `+` on `float32` in that order | `hoa._place_all` sorts sources by descending span for load balancing (`order = sorted(..., key=-(span))`) then chunks greedily — that ordering affects only which worker computes a source, never the sum order. Rust must not sum in completion order. `ambix` decode forces `workers=1` (the field is the deliverable) |

## 4. Build, Parity & Determinism Spec

**Environment toggles (exact names, mirroring existing precedent):**

| Variable | Values | Behaviour | Precedent |
|---|---|---|---|
| `MUSICGEN_NO_RUST` | `1` (any non-empty) | Force the Python path for every Rust kernel. Log once: `[dsp-rs] disabled (MUSICGEN_NO_RUST=1), using Python kernels` | `MUSICGEN_NO_JIT=1` (`binaural_jit.py:15`, `jit_compat.py:17`) |
| `MUSICGEN_NO_RUST` unset + `ImportError` on `musicgen_dsp_rs` | — | Same as above, log: `[dsp-rs] extension unavailable (<error>), using Python kernels`. Never a hard failure | `binaural_jit.py: HAVE_NUMBA=False` fallback; `compute.py:_fail_over()` |
| `MUSICGEN_RUST_THREADS` | int ≥ 1, default = `resources.cores()` | `rayon` thread pool size for Rust kernels. `1` = fully serial (deterministic reference) | `resources.cores()` / `MUSICGEN_FFT_WORKERS` (`compute.py:WORKERS_ENV`) |
| `MUSICGEN_DEVICE` | unchanged (`auto`/`cpu`/`cuda`/`mps`) | Rust is CPU-only; it never claims the GPU path. `compute.cache_tag()` stays `cpu` for Rust kernels (they are CPU arithmetic) | `compute.py:ENV`, `cache_tag()` |

Resolution order: `MUSICGEN_NO_RUST` → import attempt → `HAVE_RUST` flag exported from a thin Python shim (e.g. `scripts/musicgen_dsp_rs_shim.py`), mirroring `binaural_jit.HAVE_NUMBA` / `jit_compat.HAVE_NUMBA`. Call sites do `if HAVE_RUST: rust_fn(...) else: python_fn(...)` at module import, not per call.

**Crate layout (new files only in Phase 0; nothing existing moves):**

```
rust/musicgen_dsp_rs/
  Cargo.toml            # [lib] crate-type = ["cdylib"], name = "musicgen_dsp_rs"
  src/lib.rs            # PyO3 module: ola_add, ola_wsum, lagrange4, encode_block, encode_many_block,
                        #   binaural_block, lr4_sos, allpass, bass_head_block, decorrelate_block,
                        #   widen_block, true_peak_block, tap_block, (Phase 2) HoaBusStream
  src/ola.rs  src/iir.rs  src/conv.rs  src/hoa.rs  src/stats.rs
scripts/musicgen_dsp_rs_shim.py   # HAVE_RUST detection + Python fallbacks (the only new scripts/ file)
pyproject.toml          # NEW at repo root (none exists today): [build-system] maturin, [project] name/version
```

**`Cargo.toml` (exact baseline):**

```toml
[package]
name = "musicgen_dsp_rs"
version = "0.1.0"
edition = "2021"

[lib]
name = "musicgen_dsp_rs"
crate-type = ["cdylib"]

[dependencies]
pyo3 = { version = "0.22", features = ["abi3-py311", "extension-module", "generate-import-lib"] }
# NOTE: crates.io name is `numpy` (GitHub repo: PyO3/rust-numpy). Version must match pyo3.
# `generate-import-lib` is required for the Windows GNU (x86_64-pc-windows-gnu) abi3 build:
# it lets pyo3 synthesize the MinGW-compatible python3.dll import library (python3.dll.a)
# with no Visual Studio / MSVC link.exe present. Harmless on Linux/macOS.
numpy = "0.22"
rayon = "1.10"
# Phase 1: NO Rust FFT (SciPy pocketfft via compute.py, §6.2). Phase 2 only:
# realfft = "3"  (real-to-complex wrapper over rustfft; reused scratch plans, zero alloc per 4096 block)
num-complex = "0.4"

[profile.release]
lto = true
codegen-units = 1
opt-level = 3
# NO fast-math: no reassociation, no FMA contraction across the OLA sum.
# (Rust has no global fast-math flag; the rule is: no `a*b+c` fusion across accumulation
#  boundaries, and the OLA/encode sums run in the Python loop's order.)
```

**`pyproject.toml` / `maturin` (exact):**

```toml
[build-system]
requires = ["maturin>=1.7,<2"]
build-backend = "maturin"

[project]
name = "musicgen-dsp-rs"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["numpy>=2.0"]

[tool.maturin]
module-name = "musicgen_dsp_rs"
manifest-path = "rust/musicgen_dsp_rs/Cargo.toml"
bindings = "pyo3"
# abi3: one wheel per OS/arch serves every CPython >=3.11 — no per-version rebuild.
```

Build (manual/optional, DECIDED §6.7): `maturin develop --release` from repo root, inside the existing `.venv` created by `scripts/setup_project.py`. `setup_project.py` is **never** modified to build Rust and never requires `rustc`/a C++ linker — the Python fallback (`HAVE_RUST=False`, `MUSICGEN_NO_RUST=1`) is the supported no-toolchain path (`requirements.txt` gains no Rust runtime dependency; like `numba>=0.60` and `pysfizz==0.1.3` today, the extension is optional). `setup_project.py` may *detect* `cargo`/`maturin` and print a hint, nothing more:

```
RUSTFLAGS="-C target-cpu=native" maturin develop --release   # LOCAL build only — never for a shipped wheel
```

**All-OS build without Visual Studio (verified on this machine: `rustup` has both `stable-x86_64-pc-windows-gnu` and `stable-x86_64-pc-windows-msvc` installed; `rustc 1.99.0`).** The crate is pure Rust (`pyo3`, `numpy` (rust-numpy), `rayon`, `realfft`, `num-complex`) — no FFTW/BLAS/OpenSSL or other C system libraries — so no OS vendor SDK is needed on any platform:

| OS | Default target | Toolchain that builds it | Visual Studio needed? | Artifact |
|---|---|---|---|---|
| Windows (x86_64) | `x86_64-pc-windows-gnu` | `rustup` GNU toolchain (MinGW-w64 `gcc`/`ld` bundled by rustup) | **No** — no VS Build Tools, no `link.exe`, no MSVC redistributable | `musicgen_dsp_rs.cp311-abi3.pyd` / abi3 wheel (`win_amd64`) |
| Linux (x86_64) | `x86_64-unknown-linux-gnu` | system `cc` (already required by `numpy`/`scipy` wheels) | No (N/A) | `musicgen_dsp_rs.abi3.so` / abi3 wheel (`manylinux`) |
| macOS (arm64 + x86_64) | `aarch64-apple-darwin` / `x86_64-apple-darwin` | Xcode Command Line Tools `clang` (already required for `numpy`/`scipy`) | No (N/A) | `musicgen_dsp_rs.abi3.so` / abi3 wheel (`macosx`) |

Primary distribution is a **prebuilt abi3 wheel** (`maturin build --release` in CI, one per row above): end users `pip install musicgen-dsp-rs` and need **no compiler at all** on any OS. Local `maturin develop` is a developer convenience. Phase 0 exit gate includes a clean-machine check: Windows with **no Visual Studio installed** (GNU rustup toolchain only) builds and imports the extension; Linux/macOS builds are smoke-tested in CI. `target-cpu=native` is local-only — a shipped wheel must build generic (or per-CI-target), never `native`, or it will `SIGILL` on other CPUs.

**Stable Rust only:** no nightly `std::simd`, no `portable_simd`. Vectorisation via (a) auto-vectorised scalar loops over contiguous slices (Rust/LLVM does this reliably for simple map/add/mul kernels), or (b) the `wide` crate (stable) if a measured kernel needs explicit SIMD. `rayon` for per-stem/per-tap parallelism only. **FFT (DECIDED §6.2): Phase 1 keeps all FFTs in SciPy** (`scipy.fft` pocketfft, via `compute.py`) — the multiply kernels (`tap_multiply`, `binaural_block`) receive spectra and avoid complex-buffer FFI conversion for zero gain. Multi-threaded BLAS/FFT may drift at ULP level across runs; that stays `< 1e-6` and is accepted. **Phase 2 uses `realfft`** (real-to-complex over `rustfft`, not complex `rustfft` directly): ~2× faster on real signals, plans reuse scratch buffers with zero allocation across 4096-sample blocks, and it rivals FFTW / beats PocketFFT's public API on repeated 256–16384-point blocks — exactly the partitioned-convolution shape.

**Linker notes (all OS, no Visual Studio):** see the build table above. Windows default is `x86_64-pc-windows-gnu` (MinGW-w64, bundled with rustup) — **not** `x86_64-pc-windows-msvc` — so `maturin develop`/`build` on Windows needs no Visual Studio Build Tools and no `link.exe`. `.gitignore` already ignores `*.so`; add `*.pyd` and `rust/**/target/` (see §5). No system libraries beyond the libc/libm the Rust toolchain itself brings — no FFTW/BLAS linkage in either phase (`docs/mix_memory_profile.md` §6 P7 FFTW remains a separate optional step).

**Python/Rust boundary contract (every kernel):**

- Inputs: `PyReadonlyArray2<f32>` or `PyReadonlyArray2<f64>` (or the `Array1` equivalents), **matching the caller's dtype exactly — never downcast `f64` to `f32`** (e.g. `ola_add`, `ola_wsum`, `lr4_sos`, `allpass_1`, `allpass_cascade`, `bass_head_split`, and the `LayoutBus` accumulator are `f64` in Python and stay `f64` in Rust; hot-path kernels that are `f32` in Python stay `f32`). **C-contiguous required**. If `!arr.is_contiguous()`, `arr.to_owned()` copy in the shim before the call (Python side, `np.ascontiguousarray`) — never `transmute` an F-contiguous view. Non-contiguous NumPy views (e.g. `x[a:b]` slices, `y.T` transposes in `dsp_utils._run`) are made contiguous by the existing Python call sites (`_run` already does `np.ascontiguousarray(x.T)`), not by Rust.
- Outputs: newly allocated `PyArray2<f32>` or `PyArray2<f64>` (matching the input dtype), C-contiguous, `(N, C)` same `N` as input unless the kernel documents a tail (convolution kernels return `(N + M - 1, C)`). Complex outputs: `c32` (`Complex32` = `Complex<f32>` = NumPy `complex64`) — **never** `Complex64` (`Complex<f64>` = NumPy `complex128`, double the memory and the wrong dtype).
- Scalars (`sr`, cutoffs, gains, `a` coefficients, SOS `(S,6)` arrays) are passed as Python floats / small `Array2<f64>` coefficients computed by SciPy `butter()` in Python. Rust never designs a filter.
- Errors: Rust returns `PyErr` with a message naming the kernel and the offending shape/dtype; the shim catches it once and falls back to Python (logged), it does not propagate as a render failure.

**Deterministic reduction rule (exact):**

1. Any `rayon` parallelism is over **independent** items only: stems, taps, channels, frequency bins. Each item writes only its own scratch/output slice.
2. All accumulation into a shared output (`buf[start+j] += …`, `bus[start:start+n] += …`, `acc[channel] += …`) is performed **sequentially in ascending index order** (frame/stem/tap index), in the kernel's own dtype (`f32` or `f64` per the caller — never downcast), one `+=` at a time. No atomic `fetch_add` on floats, no `par_iter().sum()`.
3. FFTs: fixed plans only — SciPy pocketfft (Phase 1) and `realfft` (Phase 2), no runtime benchmarking that picks different algorithms per run. Phase 1 rule is vacuous for the FFT itself (SciPy owns it) and applies to the surrounding multiply/accumulate.
4. `MUSICGEN_RUST_THREADS=1` must produce **bit-identical** output to the default thread count. That is the testable form of this rule.

**Parity tolerances (exact, per kernel class):**

| Kernel class | `atol` | `rtol` | Bit-identical required? | Rationale |
|---|---|---|---|---|
| Integer-index OLA accumulation (`ola_add`, `ola_wsum`) | `0` | `0` | **Yes** — same order, `f64` add is exact per step (these kernels are `f64`, §6.3) | Precedent: `binaural_jit` header ("no fastmath: the overlap-add sum must accumulate in the same order every time"). `tests/test_acoustic_realism.py` proves JIT on/off agreement |
| Pure `f32` arithmetic loops (encode matmul, pan gains, `send_gain`, gain curves) | `1e-6` | `1e-6` | No — FMA contraction/order may differ from NumPy BLAS | Floor is one `f32` ULP at 1.0 (≈1.2e-7) × accumulation depth. Target `< 1e-6` as specified; measure `max|Δ|` on the fixture and record it |
| Recursive IIR (`lr4`, `allpass`, `allpass_cascade`, SOS) | `1e-6` | `1e-6` | No | Recursion order is identical (sample-by-sample); only FMA contraction can differ. Long pieces accumulate — measure at piece length, not on 1 s fixtures |
| FFT convolution (`tap_block`, `binaural_block`, `reverb` partitioned) | `1e-5` | `1e-5` | No | FFT rounding differs across implementations (SciPy pocketfft vs `realfft`). `compute.py` already accepts this class of difference for GPU (`tests/test_immersive_v3.py` bounds CPU/GPU difference) |
| Loudness / true-peak statistics (if ported) | `0.01 LU` / `0.1 dB` | — | No | Existing acceptance in `docs/mix_memory_profile.md` §7: "gate rows within 0.01 LU and 0.1 dB". Gate thresholds in `references/data/presets/gate/` are not loosened to accommodate Rust |
| Delivered WAV (PCM_24) | — | — | No, but gate rows must not change status | A `1e-6` sample difference is ~120 dB below full scale, far below the 24-bit quantisation step (≈3e-8 is the step; 1e-6 is ~30 steps — visible in a byte diff, inaudible, and must not move any gate row) |

**Cache-key impact (DECIDED §6.1, exact):** `_chain_key` and `_gate_key` are **unchanged by Rust** — no `musicgen_dsp_rs.__version__`, no `HAVE_RUST` term. A `maturin` rebuild or a `MUSICGEN_NO_RUST=1` A/B run must never invalidate the disk cache. The backend used (`rust` vs `python`, plus extension version string) is written to render metadata/provenance only (e.g. `reports/ci_report.json`, pipeline `[TIME]` line alongside `compute.info()`), never to a key. `MIX_CACHE_VERSION` stays `2`; the sole planned bump is `2 → 3` for the intentional `_doppler` Lagrange4 math change (§6.8), landed in Python in Phase 0.5 with its own parity test. `binaural._magls_tag` unchanged.

## 5. Phased Execution Plan

### Phase 0 — Scaffolding, shim, parity harness (no behaviour change)

- **Files Touched:**
  - `rust/musicgen_dsp_rs/Cargo.toml`, `rust/musicgen_dsp_rs/src/lib.rs` (+ module files) — new.
  - `pyproject.toml` — new at repo root (none exists today).
  - `scripts/musicgen_dsp_rs_shim.py` — new: `HAVE_RUST`, `ola_add/ola_wsum/lagrange4` dispatch with Python fallback.
  - `.gitignore` — add `*.pyd`, `rust/**/target/`, `*.egg-info` already present (verify).
  - `requirements.txt` — add a commented optional block for `maturin` (build-time only, not a runtime dep). No other change.
  - `scripts/helpers/bench_memory.py` / `scripts/helpers/bench_mix.py` — add `--backend` A/B flag.
  - `tests/test_rust_parity.py` — new: fixture runner (1 s stereo stem, 4 s HOA source, 2 s LFE bus) comparing Rust vs Python with §4 tolerances.
- **Rust Boundary:** `ola_add`, `ola_wsum`, `lagrange4` only (the three `binaural_jit` kernels, already parity-tested). Everything else still Numba/Python.
- **Exit Gate:**
  - `maturin develop --release` builds **without Visual Studio on all three OSes**: Windows via `x86_64-pc-windows-gnu` (rustup MinGW, no VS Build Tools/`link.exe`), Linux via `x86_64-unknown-linux-gnu`, macOS via `aarch64/x86_64-apple-darwin`; `python -c "import musicgen_dsp_rs"` succeeds on each. The CI abi3 wheel (`pip install musicgen-dsp-rs`) is smoke-tested with no compiler present.
  - `MUSICGEN_NO_RUST=1` and missing-extension paths both produce bit-identical output to today on `tests/test_acoustic_realism.py` JIT on/off fixtures.
  - `tests/test_rust_parity.py` green at `atol=rtol=0` for OLA kernels; `bench_memory.py` peak RSS unchanged (±2%).
  - No existing test modified; `git status` shows only the files above.

### Phase 0.5 — `_doppler` Lagrange4 unification (Python only, intentional math change)

- **Files Touched:**
  - `scripts/spatial_hrtf/binaural.py:_doppler` (and `spatial_engine/hoa.py:read` if it keeps a spline path) — `CubicSpline` → `lagrange4` (`binaural_jit.lagrange4`, already present).
  - `scripts/mix_engine/chains.py` — `MIX_CACHE_VERSION 2 → 3` (the only planned cache-version bump).
  - `tests/` — new parity/fixture test for the interpolator change in isolation; listening note recorded (moving-source sound changes slightly by design — this is the point of the change).
- **Rust Boundary:** none. Pure Python change; lands and is verified **before** any Rust Doppler kernel.
- **Exit Gate:**
  - Moving-source fixtures (trajectory `spatialize`, `hoa` moving `_source`) green against the new Python path; gate rows on a real project re-render re-baselined and recorded (a small, intentional delta is expected and documented — not a regression).
  - Cache: version bump invalidates processed-stem/gate caches exactly once (one re-render), then hits as before. `MIX_CACHE_VERSION` is `3` from this phase on.

### Phase 1 — Drop-in hot kernels (whole-array, call-site-local)

- **Files Touched:**
  - `rust/musicgen_dsp_rs/src/{ola,iir,conv,hoa,stats}.rs` — kernels below.
  - `scripts/musicgen_dsp_rs_shim.py` — extend dispatch.
  - `scripts/spatial_hrtf/binaural.py` — `_ola_rows`/`_ola_wsum_batch` call the shim; `_stft_place` unchanged otherwise.
  - `scripts/spatial_engine/hoa.py` — `encode`, `encode_many`, `tap_signals` inner multiply, `_FieldSink._binaural` call the shim (signatures and `ROWS`/`BLOCK` unchanged).
  - `scripts/spatial_engine/bass.py`, `bass_head.py`, `decorrelate.py` — `lr4`/`allpass_cascade`/`allpass`/`split` call the shim; `butter()` coefficient computation stays.
  - `scripts/mix_engine/dsp_utils.py` — `widen`, `mono_below`, `true_peak_db` block max call the shim. `make_ir`/`reverb_bus`/`apply_dither`/`finalize_pcm` **not touched**.
  - `scripts/mix_engine/mastering.py` — **not touched** (DECIDED §6.4: Pedalboard limiter/LUFS loop stays Python). `section_gain._moving_average` / `virtual_bass` envelope math are eligible only if the fixture shows >5% of master time.
  - `scripts/mix_engine/chains.py` — **not touched** (DECIDED §6.1: no Rust term in `_chain_key`; `MIX_CACHE_VERSION` already `3` from Phase 0.5).
  - `tests/test_rust_parity.py` — extend to every Phase 1 kernel.
- **Rust Boundary (exact function list):**
  ```
  ola_add(buf: (N,) f64, rows: (F,W) f64, starts: (F,) i64, width)          # replaces binaural_jit.ola_add
  ola_wsum(wsum: (N,) f64, w: (B,) f64, starts: (F,) i64, block)           # replaces binaural_jit.ola_wsum
  lagrange4(x: (N,) f32, delay: (N,) f32) -> (N,) f32                      # replaces binaural_jit.lagrange4
  encode_block(s: (B,) f32, g: (K,) f32) -> (B,K) f32                      # hoa.encode fixed-direction branch
  encode_many_block(signals: (B,T) f32, gains: (T,K) f32) -> (B,K) f32     # hoa.encode_many
  tap_multiply(spec: (M,) c32, resp: (M,) c32, out: (M,) c32)              # hoa.tap_signals per-tap product — c32 = Complex32 (NumPy complex64); NEVER Complex64 (= NumPy complex128)
  binaural_block(f: (M,K) c32, h: (2,M,K) c32) -> (2,M) c32                # _FieldSink._binaural einsum
  lr4_sos(x: (N,C) f64, sos: (S,6) f64) -> (N,C) f64                       # bass.lr4 / bass_head._lr4
  allpass_1(x: (N,) f64, a: f64) -> (N,) f64                               # decorrelate.allpass
  allpass_cascade(x: (N,) f64, coeffs: (S,) f64) -> (N,) f64              # bass.allpass_cascade
  bass_head_split(x: (N,2) f64, sos_lo, sos_hi) -> (low, high)             # bass_head.split
  widen_ir(mid: (N,) f32, ir: (T,) f32) -> (N,) f32                       # dsp_utils.widen (convolution part)
  mono_below(x: (N,2) f32, sos: (S,6) f64) -> (N,2) f32                   # dsp_utils.mono_below
  true_peak_block(x: (B,C) f32) -> f32 (running max)                      # dsp.true_peak_db inner loop
  ```
- **Exit Gate:**
  - Full existing suite green: `test_hrtf`, `test_immersive_*`, `test_spatial*`, `test_mix*`, `test_acoustic_realism` (both `MUSICGEN_NO_RUST=0/1`).
  - Parity: every kernel within §4 tolerance on fixtures **and** on one real project re-render (`projects/palace_chase` or equivalent) with gate rows identical in status and value (precedent: `docs/mix_memory_profile.md` §8.1 table).
  - Performance: `bench_mix.py` stage-5 wall time strictly lower, peak RSS not higher (±2%). If a kernel is slower, it is not shipped (the shim keeps the Python path for that kernel).
  - Cache: Rust and Python renders share the same cache entries (certified by `< 1e-6` parity); a `MUSICGEN_NO_RUST=1` A/B run after a Rust render is a cache **hit**, not a miss. Backend used is recorded in render metadata only.

### Phase 2 — 4096-sample streaming `hoa_bus` + multi-target renderer

- **Files Touched:**
  - `rust/musicgen_dsp_rs/src/stream.rs` — `HoaBusStream`, `LayoutBusStream`, `PartConvState`, `SosState`, `FracDelayState`, `EnvState`. **No `MeterState`** (DECIDED §6.5: two-pass `pyloudnorm` on the file stands for gate rows; streaming block energies are progress-only if computed at all). Partitioned convolution uses **`realfft`** (DECIDED §6.2).
  - `scripts/spatial_engine/hoa.py` — `HoaBus` gains a streaming `result()` path (block loop over 4096) **behind** the existing `_FieldSink` path; `encode`/`encode_many`/`tap_signals` whole-`n` generators become block generators. `_states`/`scene_weights` supply per-block weights.
  - `scripts/spatial_engine/render.py` — `LayoutBus` gains a streaming accumulator; `render_stems` keeps its whole-array signature (deprecated path) while `render_deliverable` gains the streaming path.
  - `scripts/mix_engine/theatrical.py:_hoa_bus` — selects streaming when `immersive.engine == "hoa_bus"` and `HAVE_RUST`; otherwise the Phase 1 path.
  - `scripts/spatial_engine/bass_head.py`, `bass.py`, `decorrelate.py` — expose `*_stateful` variants (construct state, `process_block`, `flush`) alongside the whole-array functions.
  - `scripts/spatial_hrtf/binaural.py` — `_stft_place` streaming variant (frame clock independent of 4096 block clock). `_doppler` Lagrange4 unification is **already done in Phase 0.5** — this phase only ports the unified kernel.
  - `scripts/resources.py` — `workers_that_fit` accounting updated for streaming per-worker footprint (`out_channels*n*4` whole-output term is replaced by output-block + state term). `HEADROOM_GB` unchanged.
  - `tests/test_rust_streaming.py` — new: block-size invariance, flush/tail, scene crossfade at block boundary, silent/zero-length, `hoa_bus` disabled, non-contiguous input.
- **Rust Boundary (exact):** one streaming object per bus, constructed from Python-resolved data:
  ```
  HoaBusStream::new(sr, order, decode, decoder_spectra: (2,M,K) c32, speaker_matrix: (K,L) f32,
                   ir_partitions: per-room, taps: per-source (delay, FIR spectra, gains (K,)),
                   scene_weights: per-block (4096, S) f32, trajectory_grids: per-source (m,3))
    .push(block: (4096, C) f32, block_idx) -> (4096, out_channels) f32   # binaural 2 / speakers L / ambix K
    .flush(n_tail: usize) -> (n_tail, out_channels) f32
  LayoutBusStream::new(sr, layout channels, lfe cfg, sos coefficients, decorrelation seeds/coeffs)
    .push(block) -> block;  .flush()
  ```
  Python still owns: preset resolution, `trajectory.path()`, `room.taps()`, `magls()`, `allrad_matrix`, scene anchors, output file writing (`sf.write` per block or a temp file assembled in Python), `trim_tail`/`fades`/`wrap_loop`, and the master chain.
- **Exit Gate:**
  - Block-size invariance: 4096-block output vs whole-array output within §4 FFT tolerance (`1e-5`) on the same fixture, for `binaural`, `immersive_7_1_4` (12 ch), and `ambix` (36 ch).
  - Tail correctness: flushed tail length equals today's whole-array length for `reverb_bus` (`+len(ir)`), `hoa` (`SPAN_PAD_S`), and late field; no click at any block boundary in `tests/test_rust_streaming.py` (max inter-block step ≤ max intra-block step on a sine fixture).
  - Memory: peak RSS on the §8 palace fixture **strictly below** the Phase 1 peak, and below 10 GB on the target PC with `mix_workers: auto`. `bench_memory.py mix --stems 12 --seconds 120` reported before/after.
  - Gate: full project re-render, every row identical in status; `imm_*` rows (including `imm.head_bass`, `imm_kinematics`, `imm_low_fold`, `imm_clarity`) unchanged.
  - Determinism: `MUSICGEN_RUST_THREADS=1` vs default, and `MUSICGEN_NO_RUST=1` vs Rust — all three pairwise within tolerance; OLA kernels bit-identical across thread counts.
  - Rollback: `MUSICGEN_NO_RUST=1` restores the exact Phase 0 behaviour with no code change (see §6/edge cases).

## 6. Open Decisions

**All eight decisions are resolved (see the rationale supplied with the update request). No blocking open decisions remain.** Each row below is binding on the phases that cite it: if a future change contradicts a row, it re-opens that row and needs fresh sign-off.

| # | Decision (binding) | Rationale (decisive) | Blocks |
|---|---|---|---|
| 1 | **Cache:** no Rust backend/version in `_chain_key`/`_gate_key`. Backend logged in render metadata/provenance only. `MIX_CACHE_VERSION=2` while Rust matches Python `<1e-6`; bump `2 → 3` only for intentional math changes (row 8). | A version/`HAVE_RUST` key term would invalidate the entire disk cache on every `maturin` rebuild and on every `MUSICGEN_NO_RUST=1` A/B check — destroying the A/B workflow the parity spec depends on. Provenance logging gives the same auditability for free. | Phase 1 cache code |
| 2 | **FFT:** SciPy pocketfft (via `compute.py`) in Phase 1; **`realfft`** (real-to-complex over `rustfft`) in Phase 2. | `scipy.fft` is already compiled pocketfft C++; Phase 1 full-array FFTs gain nothing from complex-buffer FFI conversions. In Phase 2, `realfft` runs ~2× faster on real signals, reuses scratch plans with zero allocation across 4096-sample blocks, and rivals FFTW / beats PocketFFT's public API on repeated 256–16384-point blocks — the partitioned-convolution shape. (Multi-threaded BLAS/FFT ULP drift stays `< 1e-6`.) | Phase 1/2 `conv.rs` scope |
| 3 | **Dtype:** preserve `float64` strictly at the Rust boundary (`bass.py` LR4, `decorrelate.py` allpass, `render_stems`/`LayoutBus.acc`). | LR4/allpass poles sit very close to `z=1` at 44.1/48 kHz; `float32` quantisation introduces measurable coefficient error, noise-floor bumps and phase/gain drift (why pro EQs/mastering keep biquad state in `f64`). `(36, 4096)` in `f64` is only 1.18 MB — the RAM saving from `f32` is negligible against the parity risk. | Phase 1/2 Rust signatures |
| 4 | **Mastering:** `mastering.py:master_chain` and `spatial_engine/master.py:limit` stay entirely in Python, both phases. | Pedalboard is already compiled C++ (JUCE), GIL-releasing, ~300× over pure Python, and runs once on the final bus. A Rust limiter rewrite buys ~no render time and risks subtle peak/loudness differences. | Phase 2 scope (excluded) |
| 5 | **Metering:** gate rows keep two-pass `pyloudnorm` on the finished file. Streaming block energies (~10 floats/s of 400 ms block power, gated at the end) are progress-only, never gate input. | BS.1770-4/-5 integrated loudness is inherently two-stage gated (400 ms blocks, 100 ms hop, −70 LKFS absolute gate, then −10 LU relative gate over the whole programme). One-pass streaming is possible but `pyloudnorm` on a 3-minute file costs milliseconds and guarantees identical K-weighting derivation across sample rates. | Phase 2 scope (excluded from gate) |
| 6 | **Block size:** `4096` is a fixed internal Rust constant — not a preset key. Trajectory/spatial interpolation stays on its fixed 64-sample control grid, independent of 4096. | Mix presets (`AGENTS.md`) encode musical/spatial intent, not CPU cache geometry. 4096 (~85 ms @ 48 kHz) keeps `(36, 4096)` `f64` at 1.18 MB (L2/L3-resident) and aligns with power-of-2 `realfft` partitions. The 64-sample control-step invariant guarantees a future block-size change can never change rendered audio. | Phase 2 `stream.rs` |
| 7 | **Build:** `maturin develop --release` stays manual/optional; `setup_project.py` never requires Rust. `setup_project.py` may only *detect* `cargo`/`maturin` and print a hint (incl. the local-only `RUSTFLAGS="-C target-cpu=native"` variant). | `HAVE_RUST`/`MUSICGEN_NO_RUST=1` already gives a clean Python fallback, so requiring `rustc` + OS C++ linkers during setup adds fragility for zero benefit. **We can build for all OS without Visual Studio** (see §4 build table): Windows defaults to the rustup `x86_64-pc-windows-gnu` toolchain (MinGW-w64 bundled by rustup — no VS Build Tools, no `link.exe`); Linux uses system `cc` and macOS uses Xcode CLT `clang`, both already required by `numpy`/`scipy`; the crate is pure Rust with no FFTW/BLAS/OpenSSL system libraries; and the primary distribution is a prebuilt abi3 wheel (`maturin build --release` in CI: `win_amd64`/`manylinux`/`macosx`), so end users need no compiler on any OS. Verified locally: both `stable-x86_64-pc-windows-gnu` and `stable-x86_64-pc-windows-msvc` toolchains are installed, `rustc 1.99.0`. | Phase 0 distribution |
| 8 | **`_doppler`:** unify `binaural.py:_doppler` from `CubicSpline` to Lagrange4 **in Python first** (Phase 0.5), bump `MIX_CACHE_VERSION 2 → 3` in that same isolated change, then port the unified kernel to Rust. | `CubicSpline` is a global tridiagonal solve requiring non-causal prefiltering across boundaries — it breaks clean 4096 streaming unless overlap halos are carried and spline boundaries re-solved every block. Lagrange4 is a purely local, causal 4-tap FIR needing only 3 samples of cross-block state, and is already implemented in `binaural_jit.py`. Unifying in Python first verifies audio quality and takes the one-time cache invalidation cleanly, in isolation, before any Rust work. | Phase 0.5, then Phase 1/2 Doppler kernel |

## 7. Implementation status (Stages 0–3 landed)

Every stage is behind the shim `scripts/spatial_hrtf/_rust_ops.py`; `MUSICGEN_NO_RUST=1` restores the
Python/numba path with no code change, and a missing `.pyd` degrades per kernel.

| Stage | Rust | Python wiring | Parity |
|---|---|---|---|
| 0 wire | `lib.rs:version` | `_rust_ops.py`, `tests/test_rust_wire.py` | — |
| 1 `_doppler` | — (Python first, per §6 row 8) | `binaural._doppler` → `lagrange4`; `hoa.read` → vectorised Lagrange4; `MIX_CACHE_VERSION 2→3` | `tests/test_doppler.py`: 7 passed |
| 2A `ola.rs` | `ola_add`, `ola_wsum`, `lagrange4` | `binaural_jit.py` dispatches Rust → numba → Python (`binaural.py` unchanged) | OLA **bit-identical** (`np.array_equal`), lagrange4 <1e-9 |
| 2B `iir.rs` | `lr4_sos`, `allpass_1`, `allpass_cascade`, `bass_head_split` | `bass.py`, `bass_head.py`, `decorrelate.py` | ≤1e-12 vs SciPy `sosfilt`/`lfilter` |
| 2C `hoa.rs` | `encode_block`, `encode_many_block`, `tap_multiply`, `binaural_block` | `hoa.encode`, `hoa.encode_many`, `_FieldSink._binaural` | ≤1e-5 vs NumPy (`complex64` ↔ `Complex32`) |
| 2D `stats.rs` | `window_energy`, `absolute_peak`, `envelope` | `dsp_utils.active_lufs`, `dsp_utils.trim_tail` | ≤1e-9 vs `einsum`; envelope exact |
| 3 `stream.rs` | `BinauralStream` (overlap-save, `realfft` plans, own scratch) | `_FieldSink` decodes through it, chunks a block larger than its buffer, `reset()` on a new contribution | block-size invariant (<1e-5 relative), <1e-5 vs the whole-array path |

**Measured (60 s fixtures, this machine, `--release`, `target-cpu=native`):**

| Kernel | Rust | Baseline | |
|---|---|---|---|
| `ola_add`, 128 frames × 1024 | 68 µs | 221 µs (numba) | 3.3× |
| LR4 120 Hz, stereo | 105 ms | 114 ms (`sosfilt` ×2) | 1.1× |
| order-5 binaural decode, 4096 blocks | 26.4 s | 123.6 s (NumPy) | 4.7× |
| `lagrange4`, 2.6 M samples | 54 ms | 23 ms (numba) | **0.44× — numba kept** |

`lagrange4` keeps the numba path: a PyO3 call must allocate its result while the numba kernel writes in
place, and the kernel is ~10 flops per sample, so the FFI/allocation cost is the whole difference. Rust is
still used where numba is absent (~40× the pure-Python loop). `binaural_jit.lagrange_backend()` reports
which one is live. Per §1's determinism rule no kernel is parallelised across samples.

**Two things verified as pre-existing, not caused by the port** (they fail identically with `scripts/`
stashed at `75f6242`): `tests/test_immersive_v2.py::Bus::test_a_still_source_is_the_same_on_both_engines`
(per-stem vs hoa_bus agree to −14 dB, not −60 dB), and the SFZ/hybrid/extraction failures that need a
missing external engine or fixture.
