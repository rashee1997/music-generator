# Rust performance pass, December 2026

What is slow in the engine, what was moved to Rust in this pass, what is worth moving next, and what is not.
Every number below was measured on a 4-core Linux container (Python 3.13, NumPy 2.5.3, SciPy 1.18.1, release build of
`musicgen_dsp_rs`). Nothing here was listened to; parity was measured against the previous output instead.

## 1. How it was measured

| Bench | What it runs |
|---|---|
| 3-D mix | `HoaBus` order 5, binaural decode, the `palace_chase` room (10 image taps, late field, 5 scenes = 6 room states), N stereo noise stems of 60 s, 2 of them moving (`sway`, 120 deg, 3 m). `py-spy` and `cProfile` for the split. |
| Stereo mix | `mix_bench.synthetic` x 4 = 20 stems of 60 s through `mixer.mix_stems` (stereo bus), best of 3. |
| Realtime preview | the `wasm_preview` engine's own bench: 24 stereo stems, all moving, room on, one `render_128` call. |

## 2. Where the time went (before)

3-D mix, 16 stems x 60 s: **46.8 s** (1.3x realtime). One worker, 8 stems x 60 s, by self time:

| Share | Where | Why |
|---|---|---|
| 52 % | `BinauralStream.push` (Rust) | every contribution (direct sound, each tap group, **each moving image**, each late group) was written as a 36-column field block and decoded on its own: 36 forward FFTs per block. The multiply-accumulate ran on 2 threads only and walked the decoder spectra with a stride of 36. |
| 13 % | `airabs.apply` (SciPy) | the 1025-tap air filter as one float64 FFT of the whole signal, once per still source and once per moving image. |
| 5 % | `sph.sh_matrix` (SciPy) | `sph_harm_y` evaluated per harmonic per control point; a moving image needs ~41 000 directions per minute. |
| 4 % | `encode_block` / `encode_moving_block` | writing field rows that a fixed-direction source does not need. |
| 4 % | `dvf_gains` (Python) | near-field gain table looked up in Python once per STFT frame. |
| ~2 % | `sosfilt` in `room.apply_absorption` | per moving image. |

The Rust kernels also held the GIL (`encode_*`), so the two HOA workers serialised on each other.

Stereo mix, 20 stems: **8.84 s**. `pyloudnorm` called once per active 0.4 s window (`active_lufs`: ~150 calls per stem)
was the single largest Python cost; the rest is Pedalboard (already C++) and preset loading.

Realtime preview: **19 us** per 128-sample block for 24 moving stems, i.e. 0.7 % of the 2.67 ms budget at 48 kHz.
The WASM DSP is not what makes the browser preview sluggish (see section 5).

## 3. What changed

| Change | Where | Parity with the old path |
|---|---|---|
| Binaural decode: decoder spectra transposed once, both ears in one pass, bins in parallel (1024-bin jobs), all buffers owned by the stream, `push_add` writes straight into the sink's output | `stream.rs` `BinauralStream` | **bit-identical** (same summation order) |
| Fixed-direction contributions skip the field: `T` signals with gains `g_j` go to the ears through `c_je = sum_k g_jk h_ek`, T transforms per block instead of 36, no encode pass | `stream.rs` `GainedBinauralStream`, `hoa._FieldSink.add_gained` (`encode`, `encode_many`, `_late`) | -127 dB (float32 regrouping); `MUSICGEN_NO_GAINED=1` restores the field route |
| Speakers decode of fixed directions: `signals @ (gains @ D)` instead of `(signals @ gains) @ D` | `hoa._FieldSink.add_gained` | float rounding |
| Moving image sources summed per group (`encode_moving_many`): one field block and one decode per group instead of per image | `fast.rs` `encode_moving_many_block`, `hoa._reflections` | float rounding |
| Late field tails returned unencoded and decoded through the gained route | `fast.rs` `late_tails_chunk` | float rounding |
| Air filter as a float32 overlap-save FIR, blocks in parallel: **15x** (202 ms -> 13 ms on 60 s) | `fast.rs` `fir_centered_f32`, `airabs.apply(fast=True)` | 3.6e-7 relative. **Only the HOA bus opts in**; every other caller keeps SciPy, because the shipped presets are checked byte-identical (`test_medium_wiring`). |
| Real N3D spherical harmonics from a Legendre recurrence: **14x** at order 5 | `fast.rs` `sh_real_n3d`, `sph.sh_matrix` | 1e-11 absolute; `MUSICGEN_NO_RUST_SH=1` restores SciPy |
| BS.1770-4 loudness of many windows at once, pyloudnorm's algorithm and block arithmetic | `fast.rs` `bs1770_windows`, `dsp_utils.lufs` / `active_lufs` | 1e-14 LU, stereo mix output bit-identical |
| GIL released in `encode_block` / `encode_many_block` | `hoa.rs` | none |

## 4. Results

| Bench | Before | After | Speed-up |
|---|---|---|---|
| `BinauralStream.push`, 65 601 rows | 11.9 ms | 7.0 ms | 1.7x |
| 3-D mix, 8 stems x 60 s, 1 worker | 48.3 s | 17.4 s | 2.8x |
| 3-D mix, 16 stems x 60 s, default workers | 46.8 s | **14.7 s** | **3.2x** (1.3x -> 4.1x realtime) |
| 3-D mix output difference | | -127.6 dB RMS, 4.8e-7 peak relative | |
| Stereo mix, 20 stems x 60 s | 8.84 s | 7.24 s | 1.2x, bit-identical |

Tests: the 22 spatial/mix/Rust test files give the same 2 failures as `master` (both environmental:
`sounddevice` missing prints into a subprocess's stdout, and a biome reset test); `tests/test_rust_perf_kernels.py`
checks every new kernel against the path it replaces.

## 5. What else is worth porting (ranked)

Ranked by measured or estimated share of a full render (stage shares from `docs/mix_profile_palace.md`: stage 5 mix
64 %, stage 6 gate 20 %, stage 4 stems 11 %, stage 4b stem gate 3 %).

| # | Candidate | Today | Estimated gain | Why Rust helps |
|---|---|---|---|---|
| 1 | **Stage 6 band filters** (`band_db` `sosfilt`, `_band_frames`) | SciPy `sosfilt` per stem per band, the same stems filtered repeatedly (71 s + 30 s of a 290 s gate in the palace profile) | 3-5x on those rows (filter once per stem into all bands, in parallel, f64 state) | one pass, no repeated work, no GIL; parity is exact if the SOS coefficients still come from SciPy |
| 2 | Near-field `dvf_gains` / `stft_gain` gain frames | Python per STFT frame (4 % of the 3-D mix when a source is inside 1 m) | ~10x on that path | a table lookup and bilinear blend per frame; trivially a Rust loop |
| 3 | `room.apply_absorption` per moving image (`sosfilt`) | ~2 % | 2-3x | fold into the image loop with the air FIR |
| 4 | Still sources: one binaural room response per source (direct + every tap + air folded into one IR per ear, one convolution) | the gained route already removed most of this cost | another ~1.5x on still sources | fewer transforms; changes the air arithmetic slightly, so it needs its own parity budget |
| 5 | Moving sources' reflections only inside their scene window | a moving source renders every room state over the whole piece | up to 6x on moving reflections in a 6-state room | needs the Doppler lead's global minimum passed in; a Python change, not a kernel |
| 6 | Stem gate meters | 3 % | 2x | same windowed loudness kernel as this pass |
| - | Mastering (Pedalboard limiter, LUFS convergence) | C++ already | none | `rust_spatial_migration_plan.md` §6.4 excludes it on purpose |
| - | Seeded RNG (`make_ir`, `late_ir`, decorrelation seeds) | NumPy PCG64 | none | porting it breaks determinism; keep in Python |
| - | Instrument synthesis (waveguide, humanize, OLA) | already Rust | - | done in earlier stages |

### The browser preview

The WASM engine renders 24 moving stems in 19 us per block natively (<1 % of the budget), so more Rust there will not
fix a sluggish preview. What still costs is in JavaScript: the stem decode and chunked load on the main thread, the
telemetry message every quantum, and meter/UI repaint. The WASM path also still skips per-stem EQ, compressor and
fx, and has no headphone HRTF; adding those is where the next WASM work belongs, and it will cost real CPU (a 36-
channel decode per block is ~50x today's work), so it should come with `simd128` builds.

## 6. Switches

`MUSICGEN_NO_RUST=1` (everything back to Python), `MUSICGEN_NO_GAINED=1` (the field route for fixed directions),
`MUSICGEN_NO_RUST_SH=1` (SciPy harmonics), `MUSICGEN_NO_RUST_FIR=1` (SciPy air filter in the HOA bus).
After pulling, rebuild the extension: `python scripts/setup_skill.py` (or `maturin develop --release` in
`scripts/rust_engine`).
