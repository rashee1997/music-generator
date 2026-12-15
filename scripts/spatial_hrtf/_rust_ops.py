"""_rust_ops - tiny bridge to the optional `musicgen_dsp_rs` Rust extension.

Import-safe: without the built extension (or with `MUSICGEN_NO_RUST=1`) every
caller keeps using the existing Python/Numba path. This module never raises on
import; `HAVE_RUST` is the single decision point.

Env:
  MUSICGEN_NO_RUST=1        force the Python path even when the extension is built
  MUSICGEN_RUST_THREADS=n   thread budget hint for Rust kernels (parsed, not enforced here)
"""
import os

import numpy as np

try:
    if os.environ.get('MUSICGEN_NO_RUST'):
        raise ImportError('rust disabled by MUSICGEN_NO_RUST')
    import musicgen_dsp_rs as _ext
    HAVE_RUST = True
except Exception:
    _ext = None
    HAVE_RUST = False


def version():
    """Extension version string, or `'python'` when the Rust path is unavailable."""
    if HAVE_RUST:
        return _ext.version()
    return 'python'


def ola_add(buf, rows, starts, width):
    """In-place `buf[starts[i] + j] += rows[i, j]`. True when Rust did it, False when the caller must."""
    if not HAVE_RUST:
        return False
    try:
        _ext.ola_add(buf, rows, starts, width)
        return True
    except Exception:
        return False


def ola_wsum(wsum, w, starts, block):
    """In-place `wsum[starts[i] + j] += w[j]`. True when Rust did it, False when the caller must."""
    if not HAVE_RUST:
        return False
    try:
        _ext.ola_wsum(wsum, w, starts, block)
        return True
    except Exception:
        return False


def lagrange4(x, delay):
    """`x` read at `k - delay[k]` with 4-point Lagrange weights, or None when Rust cannot."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.lagrange4(x, delay)
    except Exception:
        return None


def threads():
    """Parsed MUSICGEN_RUST_THREADS (0 = default/unset)."""
    try:
        return int(os.environ.get('MUSICGEN_RUST_THREADS') or 0)
    except ValueError:
        return 0


def lr4_sos(x, sos):
    """`sosfilt(sos, sosfilt(sos, x))`-style SOS filtering of an `(N, C)` f64 array, or None when Rust cannot."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.lr4_sos(x, sos)
    except Exception:
        return None


def allpass_1(x, a):
    """One first-order all-pass `y[n] = -a x[n] + x[n-1] + a y[n-1]`, or None when Rust cannot."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.allpass_1(x, a)
    except Exception:
        return None


def allpass_cascade(x, coeffs):
    """A cascade of first-order all-passes, applied in order, or None when Rust cannot."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.allpass_cascade(x, coeffs)
    except Exception:
        return None


def bass_head_split(x, sos_lo, sos_hi):
    """`(low, high)` of an `(N, 2)` f64 pair through two SOS tables, or None when Rust cannot."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.bass_head_split(x, sos_lo, sos_hi)
    except Exception:
        return None


def encode_block(s, g):
    """`s[:, None] * g[None, :]` (one fixed-direction source into all harmonics), or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.encode_block(s, g)
    except Exception:
        return None


def encode_many_block(signals, gains):
    """`signals @ gains` for `(n, T)` signals and `(T, K)` harmonic gains, or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.encode_many_block(signals, gains)
    except Exception:
        return None


def tap_multiply(spec, resp):
    """`spec * resp` elementwise over `complex64` spectra, or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.tap_multiply(spec, resp)
    except Exception:
        return None


def binaural_block(f, h):
    """`einsum('fk,efk->ef', f, h)` as `(2, bins) complex64`, or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.binaural_block(f, h)
    except Exception:
        return None


def window_energy(x, win):
    """Per-window sum of squares of a `(n, c)` f64 block (`win` rows each), or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.window_energy(x, win)
    except Exception:
        return None


def absolute_peak(x):
    """Largest `|x|` of a `(n, c)` f64 block, or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.absolute_peak(x)
    except Exception:
        return None


def envelope(x):
    """Per-row largest `|x|` of a `(n, c)` f64 block, or None."""
    if not HAVE_RUST:
        return None
    try:
        return _ext.envelope(x)
    except Exception:
        return None


def binaural_stream(taps, decoder):
    """A streaming overlap-save decode of the field (Stage 3), or None when Rust cannot hold it."""
    if not HAVE_RUST or not hasattr(_ext, 'BinauralStream'):
        return None
    try:
        return _ext.BinauralStream(int(decoder.shape[2]), int(taps),
                                   np.ascontiguousarray(decoder, dtype=np.complex64))
    except Exception:
        return None


def layout_add_f64(acc, sig, gain):
    """In-place `acc[:len(sig)] += sig * gain` (`float64`). True when Rust did it, False otherwise."""
    if not HAVE_RUST or not hasattr(_ext, 'layout_add_f64'):
        return False
    try:
        _ext.layout_add_f64(acc, sig, float(gain))
        return True
    except Exception:
        return False


def micro_itd_f64(ch, a, tau):
    """1-pole LP + zero-padded Lagrange4 micro-ITD (`float64`), or None when Rust cannot."""
    if not HAVE_RUST or not hasattr(_ext, 'micro_itd_f64'):
        return None
    try:
        return _ext.micro_itd_f64(ch, float(a), float(tau))
    except Exception:
        return None


def tap_convolve_chunk(spec, fir_specs, fir_idx, inv_dist, air, air_dist, delays, size, n):
    """Parallel reflection-tap spectral multiply + IRFFT + delay scatter into `(n, T) f32`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'tap_convolve_chunk'):
        return None
    try:
        return _ext.tap_convolve_chunk(
            np.ascontiguousarray(spec, dtype=np.complex64),
            np.ascontiguousarray(fir_specs, dtype=np.complex64),
            np.ascontiguousarray(fir_idx, dtype=np.uint32),
            np.ascontiguousarray(inv_dist, dtype=np.float32),
            (np.ascontiguousarray(air, dtype=np.float32) if air is not None else None),
            np.ascontiguousarray(air_dist, dtype=np.float32),
            np.ascontiguousarray(delays, dtype=np.uint32),
            int(size),
            int(n),
        )
    except Exception:
        return None


def kl_waveguide(x, areas, r_glottis=1.0, r_lip=-1.0):
    """Kelly-Lochbaum vocal-tract waveguide (`float64`), or None when Rust cannot."""
    if not HAVE_RUST or not hasattr(_ext, 'kl_waveguide'):
        return None
    try:
        return _ext.kl_waveguide(
            np.ascontiguousarray(x, dtype=np.float64),
            np.ascontiguousarray(areas, dtype=np.float64),
            float(r_glottis),
            float(r_lip),
        )
    except Exception:
        return None


def stereo_convolve(x, ir):
    """Parallel multi-channel linear FFT convolution (`(N, C) f32`, `(M, C_ir) f32`), or None."""
    if not HAVE_RUST or not hasattr(_ext, 'stereo_convolve'):
        return None
    try:
        return _ext.stereo_convolve(
            np.ascontiguousarray(x, dtype=np.float32),
            np.ascontiguousarray(ir, dtype=np.float32),
        )
    except Exception:
        return None


def phaser_allpass_f64(sub, g_blocks, block, stages):
    """Blockwise 1st-order allpass cascade (`(N, C) f64`), or None when Rust cannot."""
    if not HAVE_RUST or not hasattr(_ext, 'phaser_allpass_f64'):
        return None
    try:
        return _ext.phaser_allpass_f64(
            np.ascontiguousarray(sub, dtype=np.float64),
            np.ascontiguousarray(g_blocks, dtype=np.float64),
            int(block),
            int(stages),
        )
    except Exception:
        return None


def biquad_sweep_f64(x, b_blocks, a_blocks, block, zi_init):
    """Blockwise time-varying biquad filter (`(N, C) f64`), or None."""
    if not HAVE_RUST or not hasattr(_ext, 'biquad_sweep_f64'):
        return None
    try:
        return _ext.biquad_sweep_f64(
            np.ascontiguousarray(x, dtype=np.float64),
            np.ascontiguousarray(b_blocks, dtype=np.float64),
            np.ascontiguousarray(a_blocks, dtype=np.float64),
            int(block),
            np.ascontiguousarray(zi_init, dtype=np.float64),
        )
    except Exception:
        return None


def telemetry_frames(y, pad, window, hop, win_size, n_frames, band_ranges, norm):
    """Fast `stem_telemetry.frame_features` kernel -> `(rms_db, bands_db, flux)` or None."""
    if not HAVE_RUST or not hasattr(_ext, 'telemetry_frames'):
        return None
    try:
        return _ext.telemetry_frames(
            np.ascontiguousarray(y, dtype=np.float64),
            np.ascontiguousarray(pad, dtype=np.float64),
            np.ascontiguousarray(window, dtype=np.float64),
            int(hop),
            int(win_size),
            int(n_frames),
            np.ascontiguousarray(band_ranges, dtype=np.uintp),
            float(norm),
        )
    except Exception:
        return None


def wg_string_f64(x, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, n_out):
    """Digital waveguide struck/plucked string (`float64`), or None when Rust cannot."""
    if not HAVE_RUST or not hasattr(_ext, 'wg_string_f64'):
        return None
    try:
        return _ext.wg_string_f64(
            np.ascontiguousarray(x, dtype=np.float64),
            float(f0), float(sr), float(comp), float(stiffness),
            float(brightness), float(loop_gain), float(droop_cents),
            float(droop_tau), int(n_out),
        )
    except Exception:
        return None


def encode_moving_block(s, g, start, hop):
    """Linearly interpolated moving-source HOA encode `(n, K) f32`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'encode_moving_block'):
        return None
    try:
        return _ext.encode_moving_block(
            np.ascontiguousarray(s, dtype=np.float32),
            np.ascontiguousarray(g, dtype=np.float32),
            int(start),
            int(hop),
        )
    except Exception:
        return None


def lagrange4_pos_f64(x, pos):
    """4-point Lagrange interpolation at explicit positions `pos` (`f64`), or None."""
    if not HAVE_RUST or not hasattr(_ext, 'lagrange4_pos_f64'):
        return None
    try:
        return _ext.lagrange4_pos_f64(
            np.ascontiguousarray(x, dtype=np.float64),
            np.ascontiguousarray(pos, dtype=np.float64),
        )
    except Exception:
        return None


def late_encode_chunk(send, irs, gains, level):
    """Parallel late-field convolution + HOA encode `(n, K) f32`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'late_encode_chunk'):
        return None
    try:
        return _ext.late_encode_chunk(
            np.ascontiguousarray(send, dtype=np.float32),
            np.ascontiguousarray(irs, dtype=np.float32),
            np.ascontiguousarray(gains, dtype=np.float32),
            float(level),
        )
    except Exception:
        return None


def stft_place_f64(xp, w, starts, g, dec, block, nfft, out_len):
    """Full STFT binaural frame placement `(2, out_len) f64`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'stft_place_f64'):
        return None
    try:
        return _ext.stft_place_f64(
            np.ascontiguousarray(xp, dtype=np.float64),
            np.ascontiguousarray(w, dtype=np.float64),
            np.ascontiguousarray(starts, dtype=np.int64),
            np.ascontiguousarray(g, dtype=np.float64),
            np.ascontiguousarray(dec, dtype=np.float64),
            int(block),
            int(nfft),
            int(out_len),
        )
    except Exception:
        return None


def stft_gain_f64(xp, w, g_frames, hop):
    """Time-varying zero-phase STFT filter `(N_pad, C) f64`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'stft_gain_f64'):
        return None
    try:
        return _ext.stft_gain_f64(
            np.ascontiguousarray(xp, dtype=np.float64),
            np.ascontiguousarray(w, dtype=np.float64),
            np.ascontiguousarray(g_frames, dtype=np.float64),
            int(hop),
        )
    except Exception:
        return None


def stem_chain_f32(x, bands, sr, comp=None):
    """In-house Rust RBJ EQ + optional Compressor `(N, C) f32`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'stem_chain_f32'):
        return None
    try:
        return _ext.stem_chain_f32(
            np.ascontiguousarray(x, dtype=np.float32),
            list(bands),
            float(sr),
            comp,
        )
    except Exception:
        return None


def reverb_bus_f32(x, ir, sr, hp_hz, lp_hz, gated=False, gate_thr_db=-32.0, gate_rel_ms=80.0):
    """In-house Rust fused reverb_bus `(N + M, C) f32`, or None."""
    if not HAVE_RUST or not hasattr(_ext, 'reverb_bus_f32'):
        return None
    try:
        return _ext.reverb_bus_f32(
            np.ascontiguousarray(x, dtype=np.float32),
            np.ascontiguousarray(ir, dtype=np.float32),
            float(sr),
            float(hp_hz),
            float(lp_hz),
            bool(gated),
            float(gate_thr_db),
            float(gate_rel_ms),
        )
    except Exception:
        return None


def have(name):
    """True when the extension exports kernel `name` (lets a caller degrade per kernel, not per build)."""
    return bool(HAVE_RUST and hasattr(_ext, name))


# --- Dec 2026 performance pass (docs/rust_performance_2026-12.md (not in the repo)) -------------------------------------------

_WARNED = set()


def _fell_back(name, err):
    """A kernel that raised is not hidden: the caller still falls back to Python, and the first failure is said."""
    if name not in _WARNED:
        _WARNED.add(name)
        import warnings
        warnings.warn(f'musicgen_dsp_rs.{name} failed ({err!r}); using the Python path', RuntimeWarning, stacklevel=3)
    return None


def gained_stream(decoder_td, size):
    """A `GainedBinauralStream` (fixed-direction signals to the ears without a field), or None."""
    if not have('GainedBinauralStream'):
        return None
    try:
        return _ext.GainedBinauralStream(np.ascontiguousarray(decoder_td, dtype=np.float32), int(size))
    except Exception as err:
        return _fell_back('GainedBinauralStream', err)


def encode_moving_many_block(signals, gains, start, hop):
    """`sum_j signals[:, j] * lerp(gains[j])` into `(n, K)` field rows, or None."""
    if not have('encode_moving_many_block'):
        return None
    try:
        return _ext.encode_moving_many_block(np.ascontiguousarray(signals, dtype=np.float32),
                                             np.ascontiguousarray(gains, dtype=np.float32), int(start), int(hop))
    except Exception as err:
        return _fell_back('encode_moving_many_block', err)


def late_tails_chunk(send, irs, level):
    """`(n, T)` late tails (send * ir_j, normalised, times level), or None."""
    if not have('late_tails_chunk'):
        return None
    try:
        return _ext.late_tails_chunk(np.ascontiguousarray(send, dtype=np.float32),
                                     np.ascontiguousarray(irs, dtype=np.float32), float(level))
    except Exception as err:
        return _fell_back('late_tails_chunk', err)


def fir_centered_f32(x, h, centre):
    """`x` `(N, C)` float32 full-convolved with `h` and read out from `centre`, or None."""
    if not have('fir_centered_f32'):
        return None
    try:
        return _ext.fir_centered_f32(np.ascontiguousarray(x, dtype=np.float32),
                                     np.ascontiguousarray(h, dtype=np.float32), int(centre))
    except Exception as err:
        return _fell_back('fir_centered_f32', err)


def bs1770_windows(x, starts, win, b, a, gains, rate, block_s=0.4, overlap=0.75):
    """Integrated BS.1770 loudness of each window (pyloudnorm's algorithm), or None."""
    if not have('bs1770_windows'):
        return None
    try:
        return _ext.bs1770_windows(np.ascontiguousarray(x, dtype=np.float64), np.asarray(starts, dtype=np.int64),
                                   int(win), np.ascontiguousarray(b, dtype=np.float64),
                                   np.ascontiguousarray(a, dtype=np.float64),
                                   np.ascontiguousarray(gains, dtype=np.float64), float(rate),
                                   float(block_s), float(overlap))
    except Exception as err:
        return _fell_back('bs1770_windows', err)


def loudness_blocks(x, b, a, gains, weights, n_block, hop):
    """`loudness.Blocks` block energies (K-weighted, channel-weighted mean square per gating block), or None."""
    if not have('loudness_blocks'):
        return None
    try:
        return _ext.loudness_blocks(np.ascontiguousarray(x, dtype=np.float64), np.ascontiguousarray(b, dtype=np.float64),
                                    np.ascontiguousarray(a, dtype=np.float64),
                                    np.ascontiguousarray(gains, dtype=np.float64),
                                    np.ascontiguousarray(weights, dtype=np.float64), int(n_block), int(hop))
    except Exception as err:
        return _fell_back('loudness_blocks', err)


def sh_real_n3d(order, azi, zen):
    """`sph.sh_matrix(order, azi, zen, 'real')` from Rust, or None."""
    if not have('sh_real_n3d'):
        return None
    try:
        azi = np.ascontiguousarray(azi, dtype=np.float64).reshape(-1)
        zen = np.ascontiguousarray(zen, dtype=np.float64).reshape(-1)
        if len(azi) != len(zen):
            return None
        return _ext.sh_real_n3d(int(order), azi, zen)
    except Exception as err:
        return _fell_back('sh_real_n3d', err)


# --- virtual ear (ear_model.EarModel._chunk) ------------------------------------------------------------------

def ear_cascade_f64(y, b, a, z):
    """The CAR cascade over one chunk: `tap (n, T)` float32, `z (n, 2)` updated in place; or None."""
    if not have('ear_cascade_f64'):
        return None
    try:
        return _ext.ear_cascade_f64(np.ascontiguousarray(y, dtype=np.float64), b, a, z)
    except Exception as err:
        return _fell_back('ear_cascade_f64', err)


def ear_hair_cell_f64(tap, gain, block, decimate, agc_up, thr, sat, c0, ad_fast, ad_slow, ihc_sos, aa_sos,
                      last_gain, z_ihc, z_fast, z_slow, z_aa):
    """Gain upsampling, hair cell, adaptation and decimation of every channel: `(nap, depth)` float32 `(n, T / decimate)`,
    the five state arrays updated in place; or None."""
    if not have('ear_hair_cell_f64'):
        return None
    try:
        return _ext.ear_hair_cell_f64(np.ascontiguousarray(tap, dtype=np.float32),
                                      np.ascontiguousarray(gain, dtype=np.float64), int(block), int(decimate),
                                      float(agc_up), float(thr), float(sat), float(c0), float(ad_fast), float(ad_slow),
                                      np.ascontiguousarray(ihc_sos, dtype=np.float64),
                                      np.ascontiguousarray(aa_sos, dtype=np.float64),
                                      last_gain, z_ihc, z_fast, z_slow, z_aa)
    except Exception as err:
        return _fell_back('ear_hair_cell_f64', err)


# --- QA gate (quality_gate.masking_rows, quality_gate._band_frames) -----------------------------------------

def band_mean_square_f64(x, sos_bank, win):
    """`(bands, len(x) // win)` mean squares of `sosfilt(sos, x)` per whole window, one row per SOS table; or None.
    `sos_bank` is a list of `(sections, 6)` tables with the same number of sections."""
    if not have('band_mean_square_f64'):
        return None
    try:
        bank = np.ascontiguousarray([np.asarray(s, dtype=np.float64).reshape(-1) for s in sos_bank], dtype=np.float64)
        return _ext.band_mean_square_f64(np.ascontiguousarray(x, dtype=np.float64).reshape(-1), bank, int(win))
    except Exception as err:
        return _fell_back('band_mean_square_f64', err)


def filtfilt_mean_square_f64(x, sos_bank):
    """Mean square of `scipy.signal.sosfiltfilt(sos, x)` for each SOS table, or None (the caller keeps scipy).

    The odd extension and `sosfilt_zi` are scipy's own, built here once per table, so the kernel only runs the two
    recursions; bands are filtered in parallel. A signal no longer than scipy's pad raises in scipy too: None here."""
    if not have('filtfilt_mean_square_f64'):
        return None
    try:
        from scipy.signal import sosfilt_zi
        from scipy.signal._arraytools import odd_ext
        x = np.ascontiguousarray(x, dtype=np.float64).reshape(-1)
        groups = {}
        for i, sos in enumerate(sos_bank):
            sos = np.asarray(sos, dtype=np.float64)
            ntaps = 2 * sos.shape[0] + 1 - min(int((sos[:, 2] == 0).sum()), int((sos[:, 5] == 0).sum()))
            groups.setdefault((3 * ntaps, sos.shape[0]), []).append((i, sos))
        out = np.empty(len(sos_bank), dtype=np.float64)
        for (padlen, _sections), items in groups.items():
            if x.size <= padlen:
                return None
            ext = np.ascontiguousarray(odd_ext(x, padlen))
            bank = np.ascontiguousarray([s.reshape(-1) for _, s in items])
            zi = np.ascontiguousarray([sosfilt_zi(s).reshape(-1) for _, s in items])
            ms = _ext.filtfilt_mean_square_f64(ext, bank, zi, int(padlen))
            for (i, _), v in zip(items, ms):
                out[i] = v
        return out
    except Exception as err:
        return _fell_back('filtfilt_mean_square_f64', err)


# --- dynamics (dsp._follow_rows) -------------------------------------------------------------------------------

def follow_rows_f64(c, attack, release):
    """`dsp._follow_rows` on a `(blocks, channels)` control array with its two coefficients, or None."""
    if not have('follow_rows_f64'):
        return None
    try:
        c = np.asarray(c)
        if c.ndim != 2:
            return None
        return _ext.follow_rows_f64(np.ascontiguousarray(c, dtype=np.float64), float(attack), float(release))
    except Exception as err:
        return _fell_back('follow_rows_f64', err)


# --- voice repair (voice_engine/ops.py) ---------------------------------------------------------------------------

def voice_subtract_gain(mag, noise, sensitivity, floor, smooth):
    """The noise reduction's per-bin gain on a `(rows, frames)` magnitude with one noise value per row, or None."""
    if not have('voice_subtract_gain_f64'):
        return None
    try:
        return _ext.voice_subtract_gain_f64(np.ascontiguousarray(mag, dtype=np.float64),
                                            np.ascontiguousarray(noise, dtype=np.float64).ravel(),
                                            float(sensitivity), float(floor), float(smooth))
    except Exception as err:
        return _fell_back('voice_subtract_gain_f64', err)


def voice_late_gain(power, lag, decay, floor_power):
    """The de-reverb's per-bin gain on a `(rows, frames)` power, or None."""
    if not have('voice_late_gain_f64'):
        return None
    try:
        return _ext.voice_late_gain_f64(np.ascontiguousarray(power, dtype=np.float64), int(lag), float(decay),
                                        float(floor_power))
    except Exception as err:
        return _fell_back('voice_late_gain_f64', err)


# --- shared spatial core (scripts/rust_engine/spatial_core, docs/SPATIAL-CORE.md) ------------------------------

def sh_rotation(order, yaw, pitch, roll):
    """`sph.sh_rotation_matrix(order, yaw, pitch, roll, 'real')` (angles in radians) from Rust, or None."""
    if not have('sh_rotation'):
        return None
    try:
        return _ext.sh_rotation(int(order), float(yaw), float(pitch), float(roll))
    except Exception as err:
        return _fell_back('sh_rotation', err)


def decorrelate(signal, sr, seed, **kw):
    """`(n, C)` float32 through the seeded all-pass cascade with the transient ducker, or None.
    `kw` are the cascade settings `musicgen_dsp_rs.decorrelate` takes (sections, f_lo, f_hi, amount, duck_ratio, ...)."""
    if not have('decorrelate'):
        return None
    try:
        x = np.ascontiguousarray(np.asarray(signal, dtype=np.float32).reshape(len(signal), -1))
        return _ext.decorrelate(x, float(sr), int(seed), **{k: float(v) if k != 'sections' else int(v)
                                                            for k, v in kw.items()})
    except Exception as err:
        return _fell_back('decorrelate', err)


def ambi_dynamics(field, sr, crossovers, bands, trace_hop=1024):
    """Multiband dynamics on a sound field `(n, K)`: gain from W per band, applied to every channel alike.
    `bands` is `(B, 6)` rows of (threshold dB, ratio, knee dB, attack s, release s, makeup dB). Returns
    `(field, trace (frames, B) mean gain reduction in dB)` or None."""
    if not have('ambi_dynamics'):
        return None
    try:
        return _ext.ambi_dynamics(np.ascontiguousarray(field, dtype=np.float32), float(sr),
                                  np.ascontiguousarray(crossovers, dtype=np.float64).reshape(-1),
                                  np.ascontiguousarray(bands, dtype=np.float64).reshape(-1, 6), int(trace_hop))
    except Exception as err:
        return _fell_back('ambi_dynamics', err)


def dvf_magnitude_db(distance_m, theta_deg, freqs_hz, head_radius_m=0.0875, reference_m=None):
    """The rigid-sphere distance variation function in dB at `freqs_hz`, relative to `reference_m`; or None."""
    if not have('dvf_magnitude_db'):
        return None
    try:
        return _ext.dvf_magnitude_db(float(distance_m), float(theta_deg),
                                     np.ascontiguousarray(freqs_hz, dtype=np.float64).reshape(-1),
                                     float(head_radius_m), None if reference_m is None else float(reference_m))
    except Exception as err:
        return _fell_back('dvf_magnitude_db', err)


def hrtf_render(signal, hrir, delays, dirs, tri, inv, track, hop):
    """A mono signal `(n,)` rendered straight to two ears through time-aligned HRIRs along a direction track
    (see `spatial_hrtf.direct`); `(n, 2)` delayed by `HRTF_READ_LATENCY` samples, or None."""
    if not have('hrtf_render'):
        return None
    try:
        return _ext.hrtf_render(np.ascontiguousarray(signal, dtype=np.float32).reshape(-1),
                                np.ascontiguousarray(hrir, dtype=np.float32),
                                np.ascontiguousarray(delays, dtype=np.float32),
                                np.ascontiguousarray(dirs, dtype=np.float32),
                                np.ascontiguousarray(tri, dtype=np.int64),
                                np.ascontiguousarray(inv, dtype=np.float32),
                                np.ascontiguousarray(track, dtype=np.float32), int(hop))
    except Exception as err:
        return _fell_back('hrtf_render', err)


HRTF_READ_LATENCY = 2      # samples: spatial_core::hrtf::READ_LATENCY, the fractional delay line's look-back


def field_power_map(field, sr, grid, edges_hz, win=1024, hop=512):
    """Per frame and band, the steered power over `grid (Q, K)` and the intensity direction
    `(az, el, diffuseness, energy)`: `(maps (F, B, Q), doa (F, B, 4))`, or None."""
    if not have('field_power_map'):
        return None
    try:
        return _ext.field_power_map(np.ascontiguousarray(field, dtype=np.float32), float(sr),
                                    np.ascontiguousarray(grid, dtype=np.float64),
                                    np.ascontiguousarray(edges_hz, dtype=np.float64).reshape(-1), int(win), int(hop))
    except Exception as err:
        return _fell_back('field_power_map', err)


# --- mix checks (dsp.envelope, mix_diagnostics._transients) ----------------------------------------------------

def block_peak(x, blk):
    """`np.pad(np.abs(x).max(1), ...).reshape(-1, blk).max(1)` of a `(n, c)` float32/float64 array as float64, or None."""
    x = np.asarray(x)
    kernel = {np.dtype(np.float32): 'block_peak_f32', np.dtype(np.float64): 'block_peak_f64'}.get(x.dtype)
    if kernel is None or x.ndim != 2 or not have(kernel):
        return None
    try:
        return getattr(_ext, kernel)(np.ascontiguousarray(x), int(blk))
    except Exception as err:
        return _fell_back(kernel, err)


def interp_centres(fp, blk, length):
    """`np.interp(np.arange(length), np.arange(len(fp)) * blk + blk / 2, fp)`, or None."""
    if not have('interp_centres_f64'):
        return None
    try:
        return _ext.interp_centres_f64(np.ascontiguousarray(fp, dtype=np.float64), int(blk), int(length))
    except Exception as err:
        return _fell_back('interp_centres_f64', err)


def masked_attacks(e_lead, e_bed, attacks, win):
    """How many `attacks` see `e_bed[a - win:a + win].max() > e_lead[a] * 1.4`, or None."""
    if not have('masked_attacks_f64'):
        return None
    try:
        return int(_ext.masked_attacks_f64(np.ascontiguousarray(e_lead, dtype=np.float64),
                                           np.ascontiguousarray(e_bed, dtype=np.float64),
                                           np.ascontiguousarray(attacks, dtype=np.int64), int(win)))
    except Exception as err:
        return _fell_back('masked_attacks_f64', err)
