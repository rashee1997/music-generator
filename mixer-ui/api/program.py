"""program.py - the film cue's dialogue program, for listening live: the same duck, band split and swell the render
applies (video-mixer/video_program_mix.py), as gain curves the browser's program bus plays the mix through.

  curves(pid, sr)   {hz, rest, band, shape}: control-rate curves (CONTROL_HZ points a second) of the full-band duck
                    gain, the speech band's deeper duck g^(1 + |duck_depth_db / duck_db|), and the swell into each
                    hit times the bed's fades; `pre` and `split` biquad sections at the page's rate (the bed's carve and
                    high-pass, the speech band's Butterworth); the bed level and the guide's level; the master
                    profile's loudness target. The guide is the voice as build() hears it (voice chain, levelled),
                    written once to analysis/picture/program_voice.wav, so the page plays the very same samples.

The curves are made by the render's own functions on the render's own inputs, then sampled: the browser only
interpolates them. Anything the live path does not do is listed in `differences`, never hidden.
"""
import math
import os

import numpy as np

from common import _load_json, _write_json, project_lock
from projects import project_dir

CONTROL_HZ = 200.0          # 5 ms: the duck's 30 ms smoothing and 25 ms attack are 5 and 6 points long
CACHE_VERSION = 1


def _vpm():
    import sys
    from common import ROOT
    vdir = os.path.join(ROOT, 'video-mixer')
    if vdir not in sys.path:
        sys.path.insert(0, vdir)
    import video_program_mix
    return video_program_mix


def peak_sos(f0, gain_db, q, sr):
    """JUCE IIR::Coefficients::makePeakFilter, which pedalboard.PeakFilter runs (gain_db as a linear factor)."""
    a = math.sqrt(max(0.0, 10 ** (gain_db / 20.0)))
    w = 2.0 * math.pi * min(f0, sr * 0.499) / sr
    al = math.sin(w) / (2.0 * q)
    c2 = -2.0 * math.cos(w)
    b0, b1, b2, a0, a1, a2 = 1 + al * a, c2, 1 - al * a, 1 + al / a, c2, 1 - al / a
    return [b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]


def highpass1_sos(f0, sr):
    """JUCE IIR::Coefficients::makeFirstOrderHighPass, which pedalboard.HighpassFilter runs (6 dB an octave)."""
    n = math.tan(math.pi * min(f0, sr * 0.499) / sr)
    return [1.0 / (n + 1), -1.0 / (n + 1), 0.0, 1.0, (n - 1) / (n + 1), 0.0]


def split_sos(cfg, sr):
    """The speech band of spectral_duck: butter(4, [max(lo, protect), hi], 'band') at the page's rate."""
    from scipy import signal
    lo, hi = cfg['speech_band_hz']
    lo = max(float(lo), float(cfg['low_end_protect_below_hz']))
    return signal.butter(4, [lo, min(float(hi), sr * 0.49)], btype='band', fs=sr, output='sos').tolist()


def _sample(curve, sr, n_ctrl):
    idx = np.minimum(len(curve) - 1, np.round(np.arange(n_ctrl) * (sr / CONTROL_HZ)).astype(np.int64))
    return curve[idx]


def _hit_times(pdir):
    import film
    from film_layout import cue_window
    _rows, vblock = film._latest_video_block(pdir)
    try:
        w = cue_window(pdir)
    except ValueError:
        w = None
    return [h['t'] for h in film._hits(pdir, vblock, w)]


def _config(pdir):
    import presets
    presets.reset_projects()
    presets.add_project(pdir)
    cfg = presets.get('film', 'dialogue')
    delivery = presets.get('film', 'delivery')
    vpm = _vpm()
    prof = vpm.master_profile(delivery, None)
    return cfg, prof


def build(pdir, sr_page):
    """The curves and the guide file. Heavy (seconds for a long cue): `curves` caches it."""
    import soundfile as sf
    from scipy import signal
    import film
    vpm = _vpm()
    mx = vpm.mx
    cfg, prof = _config(pdir)
    pic = film._pic_dir(pdir)
    env = _load_json(os.path.join(pic, 'guide_env.json'), {}) or {}
    src = os.path.join(pdir, env['file']) if env.get('file') else os.path.join(pdir, 'out', 'dialogue.wav')
    if not os.path.isfile(src):
        raise ValueError('this cue has no guide sound yet: prepare the picture first (its sound becomes the guide)')
    SR = vpm.SR
    differences = []
    voice = vpm.load(src, SR)
    try:
        voice = vpm.voice_chain(voice, cfg)
    except ImportError:
        differences.append('the voice chain (EQ and compressor) needs pedalboard, which is not installed: '
                           'the guide is levelled but not processed')
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    picture_s = float((probe.get('source') or {}).get('duration_s') or 0.0) or None
    n = len(voice) + int(cfg['tail_s'] * SR)
    if picture_s:
        n = min(n, int(round(picture_s * SR)))
    v = mx.fit(voice, n)
    v = (v * 10 ** ((cfg['voice_lufs'] - mx.lufs(v, SR)) / 20.0)).astype(np.float32)
    mask = vpm.speech_mask(v, cfg, SR)
    g = vpm.duck_curve(v, n, mask, cfg, SR).astype(np.float64)
    duck, depth = float(cfg['duck_db']), float(cfg['duck_depth_db'])
    extra = abs(depth / duck) if duck else 0.0
    shape = vpm.swell_curve(n, _hit_times(pdir), cfg['swell'], SR).astype(np.float64)
    fo, fi = max(1, int(cfg['fade_out_s'] * SR)), max(1, int(cfg['fade_in_s'] * SR))
    shape[-fo:] *= np.linspace(1, 0, fo) ** 2
    shape[:fi] *= np.linspace(0, 1, fi)
    n_ctrl = int(math.ceil(n / SR * CONTROL_HZ)) + 1

    bed_db, bed_from = 0.0, None
    master = os.path.join(pdir, 'out', 'master.wav')
    if os.path.isfile(master):
        try:
            m = vpm.music_chain(vpm.load(master, SR), cfg)
            bed_db = float((cfg['voice_lufs'] + cfg['bed_db']) - mx.lufs(m, SR))
            bed_from = 'out/master.wav'
        except ImportError:
            differences.append('the bed level needs pedalboard to measure the carved master: the bed plays as it is')
    if bed_from is None:
        differences.append('no rendered master yet: the bed plays at the mixer\'s own level, not levelled under '
                           'the voice (render the cue once)')
    differences.append('the guide is the voice as the render hears it; the master limiter and the dialogue-gated '
                       'loudness correction run only in the render')

    # the guide at the page's rate: one file the page fetches and the engine plays sample for sample
    os.makedirs(pic, exist_ok=True)
    out = os.path.join(pic, 'program_voice.wav')
    vv = v if int(sr_page) == SR else signal.resample_poly(v, int(sr_page), SR, axis=0).astype(np.float32)
    tmp = out + '.tmp.wav'
    sf.write(tmp, vv, int(sr_page), subtype='FLOAT')
    os.replace(tmp, out)
    return dict(
        ok=True, hz=CONTROL_HZ, sr=int(sr_page), duration_s=round(n / SR, 4),
        rest=[round(float(x), 6) for x in _sample(g, SR, n_ctrl)],
        band=[round(float(x), 6) for x in _sample(g ** (1.0 + extra), SR, n_ctrl)],
        shape=[round(float(x), 6) for x in _sample(shape, SR, n_ctrl)],
        pre=[peak_sos(float(cfg['music_carve_hz']), float(cfg['music_carve_db']), 0.8, sr_page),
             highpass1_sos(float(cfg['music_hp_hz']), sr_page)],
        split=split_sos(cfg, sr_page),
        bed_db=round(bed_db, 2), bed_from=bed_from, guide='program_voice.wav',
        speech_ratio=round(float(mask.mean()), 4),
        duck=dict(duck_db=duck, depth_db=depth, band_hz=list(cfg['speech_band_hz'])),
        target=dict(lufs=float(prof['lufs']), true_peak_db=float(prof['true_peak_db']),
                    mode=str(prof.get('loudness_mode') or 'full_program')),
        differences=differences)


def _key(pdir, sr):
    files = [os.path.join(pdir, 'out', 'dialogue.wav'), os.path.join(pdir, 'out', 'master.wav'),
             os.path.join(pdir, 'analysis', 'picture', 'guide_env.json'),
             os.path.join(pdir, 'direction', 'direction_sheet.json'), os.path.join(pdir, 'reports', 'video_rows.json')]
    from film_layout import film_dir_of
    fdir = film_dir_of(pdir)
    if fdir:
        files.append(os.path.join(fdir, 'spotting', 'cuesheet.json'))
    pres = os.path.join(pdir, 'presets', 'film')
    if os.path.isdir(pres):
        files += [os.path.join(pres, f) for f in sorted(os.listdir(pres))]
    return dict(v=CACHE_VERSION, sr=int(sr), files={os.path.relpath(f, pdir): os.path.getmtime(f)
                                                   for f in files if os.path.isfile(f)})


def curves(pid, sr='48000'):
    pdir = project_dir(pid)
    try:
        sr = int(float(sr))
    except (TypeError, ValueError):
        raise ValueError('sr is the page\'s sample rate in Hz') from None
    if not 8000 <= sr <= 192000:
        raise ValueError('sr must be between 8000 and 192000 Hz')
    import film
    cache = os.path.join(film._pic_dir(pdir), 'program.json')
    key = _key(pdir, sr)
    with project_lock(pdir):
        hit = _load_json(cache, None)
        if isinstance(hit, dict) and hit.get('key') == key and os.path.isfile(os.path.join(film._pic_dir(pdir), hit.get('guide') or '')):
            return hit
        res = dict(build(pdir, sr), key=key)
        _write_json(cache, res)
    return res
