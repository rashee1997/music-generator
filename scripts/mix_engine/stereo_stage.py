"""stereo_stage.py - 1st-order Ambisonic stereo stage bus using vendored spaudiopy (spatial_hrtf).

Encodes every placed stem (and optional image-source early reflections) into a 4-channel ACN/SN3D
B-format field via `spatial_hrtf.sph.eval_sph_harm`, and decodes to stereo via a virtual microphone
pair (`ortf`, `blumlein`, `cardioid`, `hypercardioid`, or `spatial_hrtf.process.b_to_stereo`).
"""
from __future__ import annotations

import numpy as np
import mix_schema
from .dsp_utils import pair_half_width, place_of, wet_dryness


def _encode_dir(sig_1d, az_deg, el_deg):
    """Encode a mono 1D signal into 4-channel ACN/SN3D 1st-order SH."""
    from spatial_hrtf import sph, utils
    az = float(utils.deg2rad(-az_deg))          # spaudiopy: +az is left; engine: +az is right
    colat = float(np.pi / 2.0 - utils.deg2rad(el_deg))
    Y = np.asarray(sph.sh_matrix(1, az, colat, sh_type='real'), dtype=np.float32).ravel()
    return sig_1d[:, None] * Y[None, :]


def _decode_stereo(b_acn, cfg):
    """Decode (N, 4) ACN/SN3D B-format to (N, 2) stereo using spaudiopy virtual mics."""
    from spatial_hrtf import process, sig, sph, utils
    mode = str(cfg.get('mic_pair') or 'ortf').lower()
    if mode == 'b_to_stereo':
        # process.b_to_stereo expects (4, N) FuMa-like AmbiBSignal
        w = b_acn[:, 0] * np.float32(1.0 / np.sqrt(2.0))
        x = b_acn[:, 3]
        y = b_acn[:, 1]
        z = b_acn[:, 2]
        ambi = sig.AmbiBSignal(w, x, y, z, fs=44100)
        st = process.b_to_stereo(ambi)
        return np.column_stack([st.left, st.right]).astype(np.float32)

    half_ang = float(cfg.get('mic_angle_deg', 110.0)) * 0.5
    if mode == 'blumlein':
        # Crossed figure-8 at +-45 deg
        a = float(utils.deg2rad(45.0))
        Y_l = np.asarray(sph.sh_matrix(1, +a, np.pi / 2.0, sh_type='real'), dtype=np.float32).ravel()
        Y_r = np.asarray(sph.sh_matrix(1, -a, np.pi / 2.0, sh_type='real'), dtype=np.float32).ravel()
        w_m = np.array([0.0, 1.0, 1.0, 1.0], dtype=np.float32)
    else:
        a = float(utils.deg2rad(half_ang))
        Y_l = np.asarray(sph.sh_matrix(1, +a, np.pi / 2.0, sh_type='real'), dtype=np.float32).ravel()
        Y_r = np.asarray(sph.sh_matrix(1, -a, np.pi / 2.0, sh_type='real'), dtype=np.float32).ravel()
        if mode == 'hypercardioid':
            mw = np.asarray(sph.hypercardioid_modal_weights(1), dtype=np.float32)
        elif mode == 'cardioid':
            mw = np.asarray(sph.cardioid_modal_weights(1), dtype=np.float32)
        else:
            mw = np.asarray(sph.maxre_modal_weights(1), dtype=np.float32)
        w_m = np.array([mw[0], mw[1], mw[1], mw[1]], dtype=np.float32)

    g_l = (Y_l * w_m)
    g_r = (Y_r * w_m)
    # Normalize front energy to unity
    norm = max(1e-6, float(np.linalg.norm(g_l)))
    out_l = b_acn @ (g_l / norm)
    out_r = b_acn @ (g_r / norm)
    return np.column_stack([out_l, out_r]).astype(np.float32)


class StereoStageBus:
    """Bus compatible with `mix_stems(..., bus=...)` using spaudiopy 1st-order SH + image-source ER."""

    def __init__(self, mx, space_cfg, sr=44100):
        self.cfg = mix_schema.section(mx, 'stereo_stage')
        self.imm = (mx or {}).get('immersive') or {}
        self.space = space_cfg or {}
        self.sr = int(sr)
        self.field = None
        self.reverb = None

    def _ensure_len(self, n):
        if self.field is None:
            self.field = np.zeros((n, 4), dtype=np.float32)
        elif len(self.field) < n:
            pad = np.zeros((n - len(self.field), 4), dtype=np.float32)
            self.field = np.vstack([self.field, pad])

    def add(self, name, signal, spec):
        x = np.asarray(signal, dtype=np.float32)
        if x.size == 0:
            return
        self._ensure_len(len(x))
        az, el, dist = place_of(spec, self.imm)
        hw = pair_half_width(x, spec.get('spatial') or {}, self.imm)
        if hw <= 0.0 and x.shape[1] == 2:
            hw = float(self.cfg.get('pair_width_deg', 24.0)) * 0.5 * float(spec.get('width', 1.0))

        n = len(x)
        if x.shape[1] == 2 and hw > 0.5:
            self.field[:n] += _encode_dir(x[:, 0] * 0.7071, az - hw, el)
            self.field[:n] += _encode_dir(x[:, 1] * 0.7071, az + hw, el)
        else:
            mono = x.mean(axis=1) if x.ndim == 2 else x
            self.field[:n] += _encode_dir(mono, az, el)

        # Optional image-source early reflections via spaudiopy room.image_tracks
        er_scale = float(self.cfg.get('room_er_scale', 0.45)) * (1.0 - wet_dryness(spec))
        geom = (self.space.get('reflections') or {}).get('geometry')
        if geom and er_scale > 1e-3:
            try:
                from spatial_hrtf import room as hroom
                mono = x.mean(axis=1) if x.ndim == 2 else x
                # room.taps, not image_tracks: image_tracks returns (direct, tracks) for a moving source, and the
                # loop below read keys neither function has, so this branch silently added nothing
                taps = hroom.taps(geom, az, el, dist, sr=self.sr)
                for tap in (taps or [])[:6]:
                    d_samp = int(round(float(tap.get('delay_ms', 0.0)) / 1000.0 * self.sr))
                    g = float(tap.get('level', 0.0)) * er_scale
                    if d_samp <= 0 or g <= 1e-4 or d_samp >= n:
                        continue
                    tap_sig = np.zeros(n, dtype=np.float32)
                    tap_sig[d_samp:] = mono[:n - d_samp] * np.float32(g)
                    self.field[:n] += _encode_dir(tap_sig, float(tap.get('azimuth', az)), float(tap.get('elevation', el)))
            except Exception:
                pass

    def add_reverb(self, signal):
        rv = np.asarray(signal, dtype=np.float32)
        if rv.size == 0:
            return
        if self.reverb is None:
            self.reverb = rv.copy()
        else:
            n = max(len(self.reverb), len(rv))
            out = np.zeros((n, 2), dtype=np.float32)
            out[:len(self.reverb)] += self.reverb
            out[:len(rv)] += rv
            self.reverb = out

    def result(self):
        if self.field is None:
            return np.zeros((0, 2), dtype=np.float32)
        st = _decode_stereo(self.field, self.cfg)
        if self.reverb is not None:
            n = max(len(st), len(self.reverb))
            out = np.zeros((n, 2), dtype=np.float32)
            out[:len(st)] += st
            out[:len(self.reverb)] += self.reverb
            return out
        return st
