# SPDX-License-Identifier: AGPL-3.0-or-later
"""The measurements of a voice an agent reads in words, and the checks against a voice preset's limits.

`report(voice, sr, music=None, limits=None, words=None)` returns {values, checks, passed, words_out}. `checks` is the
plugin analyzer format (docs/PLUGINS.md): id, label, value, unit, limit, passed, advisory, at_s, why. Each limit comes
from the voice preset's `checks` block (references/data/presets/voice/), which names its source; DEFAULTS holds the
fall-back values with theirs.

    loudness            integrated BS.1770 loudness, and over the speech only (this engine's speech detector, an
                        approximation of dialogue gating, not Dolby Dialogue Intelligence), LUFS
    true_peak           the larger of the 4x and 8x oversampled peaks, dBTP (as the quality gate reads it)
    clipping            runs of 3 or more samples at full scale, the clip detectors' usual rule (starting value)
    noise_floor         RMS of the quiet between words, dBFS (ACX: -60 dB RMS or lower)
    sibilance           how far the 5-10 kHz band of the loudest speech frames stands over the 300-3000 Hz band, dB
                        (the band sibilance sits in: Sound On Sound, "Managing sibilance")
    plosives            low-frequency pops per minute of speech (detect.plosives)
    breath              the median breath level against the speech, dB, and the count
    clicks              mouth clicks per minute of speech (detect.clicks)
    rate                words per minute of speech, when the words are known (conversation about 150 wpm; audiobooks,
                        radio and podcasts 150-160 wpm)
    music_difference    voice loudness minus music loudness while the voice speaks, LU (AES e-Library 20711: at least
                        7 LU for speech over music, typically 16-23 LU in broadcast)
    intelligibility     a speech intelligibility index against the music: the ANSI S3.5-1997 octave-band importance
                        of the bands 250-8000 Hz, each band's audibility (SNR + 15) / 30 clipped to 0..1. 1.0 is every
                        cue audible; the music is the only noise counted, so a noisy room is the noise_floor check's
"""
import numpy as np

from . import detect

EPS = 1e-12
SII_BANDS = (250, 500, 1000, 2000, 4000, 8000)
SII_IMPORTANCE = (0.0617, 0.1671, 0.2373, 0.2648, 0.2142, 0.0549)   # ANSI S3.5-1997 Table 3 (octave bands)

# limit, comparison, advisory, why (the source). A preset's `checks` block replaces any of these.
DEFAULTS = {
    'true_peak': dict(max=-1.0, why='Apple Podcasts and AES TD1008: true peak at most -1 dBTP'),
    'clipping': dict(max=0, why='a clipped sample cannot be repaired by the mix: none is allowed'),
    'noise_floor': dict(max=-60.0, why='ACX audio submission requirements: noise floor -60 dB RMS or lower'),
    'sibilance': dict(max=6.0, advisory=True, why='starting value: sibilant frames more than 6 dB over the voice body read as harsh'),
    'plosives': dict(max=2.0, advisory=True, why='starting value: more than 2 pops a minute is heard as a pattern'),
    'breath': dict(max=-12.0, advisory=True, why='starting value: breaths within 12 dB of the speech are louder than a listener expects'),
    'clicks': dict(max=6.0, advisory=True, why='starting value: mouth clicks are heard once they are more than a few a minute'),
    'rate': dict(min=110.0, max=190.0, advisory=True, why='NCVS / virtualspeech: conversation about 150 wpm, audiobooks and podcasts 150-160 wpm'),
    'music_difference': dict(min=7.0, why='AES e-Library 20711: speech at least 7 LU over the music, typically 16-23 LU'),
    'intelligibility': dict(min=0.75, advisory=True, why='starting value: an index of 0.75 or more is usually read as good communication, under 0.45 as poor'),
}
LABELS = {
    'loudness': 'Loudness', 'true_peak': 'True peak', 'clipping': 'Clipped runs', 'noise_floor': 'Noise floor',
    'sibilance': 'Sibilance', 'plosives': 'Plosive pops', 'breath': 'Breath level', 'clicks': 'Mouth clicks',
    'rate': 'Speaking rate', 'music_difference': 'Voice over music', 'intelligibility': 'Intelligibility against the music',
}


def _2d(x):
    x = np.asarray(x, dtype=np.float64)
    return x[:, None] if x.ndim == 1 else x


def clipped_runs(x, level=0.9995, min_run=3):
    """[(start sample, length)] of runs of `min_run` or more samples at or over `level` on any channel."""
    hot = np.any(np.abs(_2d(x)) >= level, axis=1)
    return [(a, b - a) for a, b in detect.runs(hot) if b - a >= min_run]


def sibilance_db(x, sr, mask=None):
    m = detect.mono(x)
    n = int(2 ** np.round(np.log2(sr * 0.02)))
    fr, p, f = detect._spectra(m, sr, n)
    if len(fr) < 4 or sr < 22000:
        return None
    hi = p[:, (f >= 5000) & (f < 10000)].sum(axis=1) + EPS
    body = p[:, (f >= 300) & (f < 3000)].sum(axis=1) + EPS
    lvl = detect.level_db(fr)
    loud = lvl > np.percentile(lvl, 50)
    if loud.sum() < 4:
        return None
    ratio = 10.0 * np.log10(hi / np.median(body[loud]))
    return float(np.percentile(ratio[loud], 98))


def band_levels(x, sr, bands=SII_BANDS):
    """(frames, bands) octave-band levels in dB, 100 ms frames."""
    m = detect.mono(x)
    n = int(2 ** np.round(np.log2(sr * 0.1)))
    fr, p, f = detect._spectra(m, sr, n)
    out = np.zeros((len(fr), len(bands)))
    for j, fc in enumerate(bands):
        sel = (f >= fc / np.sqrt(2)) & (f < min(fc * np.sqrt(2), sr / 2))
        out[:, j] = 10.0 * np.log10(p[:, sel].sum(axis=1) + EPS) if sel.any() else -120.0
    return out, n / float(sr)


def sii(voice, music, sr, mask=None, mask_hop=0.02):
    """(index 0..1, per-band audibility) while the voice speaks."""
    vb, hop = band_levels(voice, sr)
    mb, _ = band_levels(music, sr)
    k = min(len(vb), len(mb))
    vb, mb = vb[:k], mb[:k]
    if mask is not None and len(mask):
        idx = np.minimum(((np.arange(k) + 0.5) * hop / mask_hop).astype(int), len(mask) - 1)
        sel = mask[idx]
        if sel.sum() >= 3:
            vb, mb = vb[sel], mb[sel]
    if not len(vb):
        return None, []
    snr = np.median(vb - mb, axis=0)
    a = np.clip((snr + 15.0) / 30.0, 0.0, 1.0)
    return float(np.dot(SII_IMPORTANCE, a)), [round(float(v), 3) for v in a]


def _check(cid, value, unit, lim, at_s=None, value_text=None):
    lim = dict(DEFAULTS.get(cid, {}), **(lim or {}))
    ok, limit_text = True, ''
    if value is None:
        return None
    if 'max' in lim and lim['max'] is not None:
        ok = ok and value <= float(lim['max'])
        limit_text = f'<= {lim["max"]}'
    if 'min' in lim and lim['min'] is not None:
        ok = ok and value >= float(lim['min'])
        limit_text = (limit_text + ' and ' if limit_text else '') + f'>= {lim["min"]}'
    return dict(id=f'voice.{cid}', label=LABELS.get(cid, cid), value=round(float(value), 3) if not isinstance(value, int) else value,
                unit=unit, limit=limit_text, passed=bool(ok), advisory=bool(lim.get('advisory', False)),
                at_s=at_s, why=str(lim.get('why', '')))


def report(voice, sr, music=None, limits=None, target=None, words=None):
    """The measurements and checks of one voice (and of the music under it, when given)."""
    import dsp
    import loudness
    v = _2d(voice)
    limits = dict(limits or {})
    mask, hop = detect.speech_mask(v, sr)
    speech_s = float(mask.sum() * hop)
    vals = dict(duration_s=round(len(v) / sr, 3), speech_s=round(speech_s, 2))
    vals['loudness_lufs'] = round(loudness.integrated(v, sr), 2)
    from .ops import speech_only
    sp = speech_only(v, sr)
    vals['speech_lufs'] = round(loudness.integrated(sp, sr), 2) if len(sp) >= int(0.4 * sr) else vals['loudness_lufs']
    tp = max(dsp.true_peak_db(v, sr, 4), dsp.true_peak_db(v, sr, 8))
    vals['true_peak_db'] = round(float(tp), 2)
    clips = clipped_runs(v)
    vals['clipped_runs'] = len(clips)
    vals['noise_floor_db'] = round(detect.noise_floor_db(v, sr, detect.mask_samples(mask, hop, sr, len(v))), 1)
    sib = sibilance_db(v, sr)
    vals['sibilance_db'] = None if sib is None else round(sib, 1)
    per_min = 60.0 / max(speech_s, 1.0)
    pops = detect.plosives(v, sr)
    vals['plosives_per_min'] = round(len(pops) * per_min, 2)
    br = detect.breaths(v, sr)
    vals['breaths'] = len(br)
    if br:
        m = detect.mono(v)
        b_db = [10 * np.log10(np.mean(np.square(m[int(a * sr):int(b * sr)])) + EPS) for a, b in br]
        s_db = 10 * np.log10(np.mean(np.square(detect.mono(sp))) + EPS) if len(sp) else max(b_db)
        vals['breath_db'] = round(float(np.median(b_db) - s_db), 1)
    else:
        vals['breath_db'] = None
    ck = detect.clicks(v, sr)
    vals['clicks_per_min'] = round(len(ck) * per_min, 2)
    if words:
        vals['words'] = int(words)
        vals['rate_wpm'] = round(int(words) / max(speech_s / 60.0, 1e-6), 1)
    checks = []
    if target:
        t = float(target.get('lufs'))
        tol = float(target.get('tolerance_lu', 1.0))
        key = 'speech_lufs' if target.get('gate', 'speech') == 'speech' else 'loudness_lufs'
        c = dict(id='voice.loudness', label=LABELS['loudness'], value=vals[key], unit='LUFS',
                 limit=f'{t} +-{tol}', passed=abs(vals[key] - t) <= tol, advisory=False, at_s=None,
                 why=str(target.get('why') or target.get('source') or ''))
        checks.append(c)
        limits.setdefault('true_peak', {'max': float(target.get('true_peak_db', -1.0)), 'why': str(target.get('source') or DEFAULTS['true_peak']['why'])})
    checks.append(_check('true_peak', vals['true_peak_db'], 'dBTP', limits.get('true_peak')))
    checks.append(_check('clipping', vals['clipped_runs'], 'runs', limits.get('clipping'),
                         at_s=round(clips[0][0] / sr, 2) if clips else None))
    checks.append(_check('noise_floor', vals['noise_floor_db'], 'dBFS', limits.get('noise_floor')))
    checks.append(_check('sibilance', vals['sibilance_db'], 'dB', limits.get('sibilance')))
    checks.append(_check('plosives', vals['plosives_per_min'], '/min', limits.get('plosives'), at_s=pops[0][0] if pops else None))
    checks.append(_check('breath', vals['breath_db'], 'dB', limits.get('breath'), at_s=br[0][0] if br else None))
    checks.append(_check('clicks', vals['clicks_per_min'], '/min', limits.get('clicks'), at_s=ck[0] if ck else None))
    if words:
        checks.append(_check('rate', vals['rate_wpm'], 'wpm', limits.get('rate')))
    if music is not None:
        mu = _2d(music)
        k = min(len(mu), len(v))
        vm = detect.mask_samples(mask, hop, sr, k)
        if vm.sum() >= int(0.4 * sr):
            lv = loudness.integrated(v[:k][vm], sr)
            lm = loudness.integrated(mu[:k][vm], sr)
            diff = None if lm <= loudness.SILENCE + 1 else lv - lm
            vals['voice_lufs_while_speaking'] = round(lv, 2)
            vals['music_lufs_while_speaking'] = round(lm, 2)
            vals['music_difference_lu'] = None if diff is None else round(diff, 2)
            if diff is not None:
                checks.append(_check('music_difference', diff, 'LU', limits.get('music_difference')))
            idx, aud = sii(v[:k], mu[:k], sr, mask, hop)
            vals['intelligibility'] = None if idx is None else round(idx, 3)
            vals['band_audibility'] = aud
            checks.append(_check('intelligibility', idx, 'index', limits.get('intelligibility')))
    checks = [c for c in checks if c is not None]
    return dict(values=vals, checks=checks, passed=all(c['passed'] or c['advisory'] for c in checks),
                words_out=in_words(vals, checks))


def in_words(vals, checks):
    """The report as sentences, worst first: what is wrong, where, and why it matters."""
    out = []
    bad = [c for c in checks if not c['passed'] and not c['advisory']]
    warn = [c for c in checks if not c['passed'] and c['advisory']]
    for c in bad + warn:
        where = f' (first at {c["at_s"]} s)' if c.get('at_s') is not None else ''
        kind = 'FAIL' if c in bad else 'WARN'
        out.append(f'{kind} {c["label"]}: {c["value"]} {c["unit"]}, limit {c["limit"]}{where}. {c["why"]}')
    lufs = vals.get('speech_lufs')
    out.append(f'The voice measures {lufs} LUFS over its speech ({vals.get("loudness_lufs")} integrated), true peak '
               f'{vals.get("true_peak_db")} dBTP, noise floor {vals.get("noise_floor_db")} dBFS, '
               f'{vals.get("breaths")} breaths, {vals.get("plosives_per_min")} pops and {vals.get("clicks_per_min")} '
               f'clicks a minute over {vals.get("speech_s")} s of speech.')
    if vals.get('music_difference_lu') is not None:
        out.append(f'Over the music it stands {vals["music_difference_lu"]} LU above it while speaking, intelligibility '
                   f'index {vals.get("intelligibility")}.')
    if not bad and not warn:
        out.append('Every check passed.')
    return out
