# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Consonants: the syllable layer the phrase engine was missing.

Every consonant is a *physical recipe*, not a sound name. A row in `consonants.inventory` says what the articulators
do and the renderer follows it:

  stop       closure (near silence) -> burst (short noise around the place of articulation) -> voice-onset time
             (aspiration between the release and the voicing; Ladefoged & Johnson, 30-90 ms per place)
  fricative  band-limited noise with a tilt; `tract_shape: true` filters it through the following vowel's formants,
             which is what /h/ is (aspiration shaped by the tract, not a hiss)
  nasal      a buzz through two nasal poles with an oral anti-formant (the anti-formant is the /m/ - /n/ - /ng/ cue)
  liquid     a buzz through the liquid's own formants
  trill      a buzz through formants, amplitude-modulated at `rate_hz`

A new consonant is therefore a JSON row, never new Python (AGENTS.md: sounds are data). The renderer only knows the
five recipe types. Everything numeric comes from the row; nothing here is a musical decision.
"""
import numpy as np

from . import data
from . import nasal as nasal_mod
from . import pressure as pressure_mod
from . import source, tract
from .utils import bandpass as _bp
from .utils import lowpass as _lp
from .utils import rms


def _env(n, attack_ms, release_ms, sr):
    """Raised-cosine in and out: a consonant may not start or end with a step (that is a click)."""
    x = np.ones(n)
    a = min(int(max(attack_ms, 1.0) * 1e-3 * sr), n // 2)
    r = min(int(max(release_ms, 1.0) * 1e-3 * sr), n // 2)
    if a > 1:
        x[:a] = 0.5 * (1.0 - np.cos(np.pi * np.arange(a) / a))
    if r > 1:
        x[-r:] = np.minimum(x[-r:], 0.5 * (1.0 + np.cos(np.pi * np.arange(r) / r)))
    return np.clip(x, 0.0, 1.0)


def _buzz(n, sr, f0, rng, cn, reg=None, model='pulse'):
    """Periodic excitation for the voiced consonants: the same glottal pulse the vowels use, tilted at
    `consonants.buzz_tilt_hz` with two poles (-12 dB/oct). The old 1/k sine bank was a bright additive
    buzz with no closure and no roll-off; a consonant shares the singer's source, not a different one."""
    if n <= 0:
        return np.zeros(0)
    if reg is None:
        reg = data.defaults()['source']['registers']['modal']
    reg = dict(reg)
    for k in ('open_quotient', 'speed_quotient', 'closure', 'shimmer'):
        if k in reg:
            reg[k] = float(np.mean(np.asarray(reg[k], dtype=float)))
    reg['tilt_hz'] = float(cn['buzz_tilt_hz'])
    y, _c, _flow = source.glottal_source(np.full(int(n), float(max(f0, 30.0))), sr, rng, reg,
                                         breathiness=0.0, tilt_poles=2, model=model)
    return y / (rms(y) + 1e-12)


def _tract_colour(x, vowel, cn, sr, mix=None):
    """Share of a turbulent sound radiated through the vowel's tract: /s/ before /a/ is not the same hiss
    as before /u/. The declared band still dominates; `consonants.tract_mix` sets the share.

    `mix` overrides the section share for a single call (used by /h/, which is
    almost entirely tract-shaped)."""
    w = float(cn['tract_mix'] if mix is None else mix)
    if vowel is None or w <= 0.0:
        return x
    F = list(vowel)
    shaped = _resonate(x, F, [400.0] * len(F), sr)
    shaped = shaped / (rms(shaped) + 1e-12) * (rms(x) + 1e-12)
    return (1.0 - w) * x + w * shaped


def _resonate(x, formants, bandwidths, sr):
    k = min(len(formants), len(bandwidths))
    gains = [1.0, 0.6, 0.3, 0.18, 0.1][:k]
    return tract.bank(x, list(formants[:k]), list(bandwidths[:k]), gains, sr)


def _soft(cn, key, row=None):
    """A softness gain: per-recipe row (`<key>_db`, so `fricative_gain` reads `fricative_gain_db`) or the section
    (`<stem>_gain`); 1.0 = the old render. Data, never code: a preset that wants gentle consonants turns these down
    (references/instruments-and-vocals/vocal-engine.md §5c)."""
    if row is not None and row.get(f'{key}_db') is not None:
        return 10.0 ** (float(row[f'{key}_db']) / 20.0)
    return float((cn or {}).get(key, 1.0)) if cn else 1.0


def _stop(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse', pressure_norm=1.0):
    drive = float((cn or {}).get('pressure_drive', 0.0)) if cn else 0.0
    # Final-plosive silence gap: a word-final T/K/P seals airflow for 40-60 ms
    # of near-silence before the release click. The ear uses that pocket of
    # silence to recognize a crisp stop. `final_gap_ms` (default 50) is added
    # to the closure only when the row is a coda (`final: true` or `coda: true`).
    is_final = bool(row.get('final') or row.get('coda'))
    gap_ms = float((cn or {}).get('final_gap_ms', 50.0)) if is_final else 0.0
    nc = max(int((float(row.get('closure_ms', 40.0)) + gap_ms) * 1e-3 * sr), 8)
    nb = max(int(float(row.get('burst_ms', 6.0)) * 1e-3 * sr), 6)
    vot = max(float(row.get('vot_ms', 60.0)), 5.0)
    nv = max(int((vot - float(row.get('burst_ms', 6.0))) * 1e-3 * sr), 8)
    band = row['band']
    # closure: the vocal tract is shut. Not digital zero (a hole reads as a dropout), a quiet room floor.
    # The final gap is even quieter than the voiced closure floor: near-total silence.
    floor_db = float(row.get('closure_floor_db', -55.0))
    if is_final:
        floor_db = min(floor_db, float((cn or {}).get('final_gap_floor_db', -70.0)))
    floor = 10.0 ** (floor_db / 20.0)
    closure = _lp(rng.standard_normal(nc), sr, 120.0) * floor
    if drive > 0.0:
        # mouth pressure builds while the tract is sealed; the burst releases it
        closure = closure * pressure_mod.intraoral_closure_envelope(nc, sr, subglottal_norm=pressure_norm, drive=drive)
    # burst: broadband release coloured by the place of articulation, decaying in a few ms
    burst = _bp(rng.standard_normal(nb), sr, band[0], band[1])
    burst = burst * np.exp(-np.arange(nb) / max(0.35 * nb, 1.0))
    # a real release has a ~10 ms transition, not a one-sample step from
    # the closure floor to full burst, which reads as a digital click
    burst = burst * _env(nb, 3.0, 2.0, sr)
    burst = _tract_colour(burst, vowel, cn, sr)
    burst = burst / (rms(burst) + 1e-12) * _soft(cn, 'burst_gain', row)
    if drive > 0.0:
        burst = burst * (1.0 + drive * (pressure_norm - 1.0) * 0.5)
    # voice-onset time: aspiration between the release and the voicing, falling into the note.
    # The voicing overlaps the last ~20 ms of the aspiration (crossover_ms): the cords start
    # vibrating under the noise tail, so the handoff has no seam.
    asp = _bp(rng.standard_normal(nv), sr, 220.0, min(band[1] * 1.1, 0.45 * sr))
    asp = asp * np.exp(-np.arange(nv) / max(0.55 * nv, 1.0)) * _env(nv, 2.0, 8.0, sr)
    asp = _tract_colour(asp, vowel, cn, sr)
    asp = 0.35 * _soft(cn, 'aspiration_gain', row) * asp / (rms(asp) + 1e-12)
    tail_len = nb + nv
    voiced = np.zeros(tail_len)
    if row.get('voiced'):
        vb = 0.35 * _resonate(_buzz(tail_len, sr, f0, rng, cn, reg, model), vowel or [500.0, 1500.0, 2500.0],
                              [90.0, 120.0, 200.0], sr)
        vb = vb / (rms(vb) + 1e-12) * 0.6 * _soft(cn, 'voiced_gain', row)
        # fade the buzz in across the burst+asp tail so it is already sounding at the end
        fade = np.linspace(0.0, 1.0, tail_len) ** 1.5
        voiced = vb * fade
    else:
        # even voiceless stops get a quiet voiced buzz under the final aspiration overlap,
        # so the vowel's cords are not a hard switch after the noise.
        overlap = int(float((cn or {}).get('vot_overlap_ms', 20.0)) * 1e-3 * sr)
        if overlap > 0 and tail_len > overlap:
            vb = 0.18 * _resonate(_buzz(overlap, sr, f0, rng, cn, reg, model), vowel or [500.0, 1500.0, 2500.0],
                                  [90.0, 120.0, 200.0], sr)
            vb = vb / (rms(vb) + 1e-12) * 0.5
            voiced[-overlap:] += vb * np.linspace(0.0, 1.0, overlap)
    tail = np.concatenate([burst, asp]) + voiced
    return np.concatenate([closure, tail]), dict(vot_ms=vot)


def _fricative(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse', pressure_norm=1.0):
    drive = float((cn or {}).get('pressure_drive', 0.0)) if cn else 0.0
    scale = float((cn or {}).get('fricative_dur', 1.0)) if cn else 1.0
    # Trim the dramatic long hiss into a sung cadence: cap the recipe duration
    # at fricative_max_ms (default 130 ms) and apply a level trim relative to
    # the vowel (fricative_trim_db, default -4 dB). Both are data keys; a row
    # or section can override. The old 300 ms+ theatrical whisper is opt-in.
    max_ms = float((cn or {}).get('fricative_max_ms', 130.0))
    dur_ms = min(float(row.get('dur_ms', 110.0)) * scale, max_ms)
    n = max(int(dur_ms * 1e-3 * sr), 8)
    trim_db = float((cn or {}).get('fricative_trim_db', -4.0))
    if row.get('fricative_trim_db') is not None:
        trim_db = float(row['fricative_trim_db'])
    trim_gain = 10.0 ** (trim_db / 20.0)
    w = rng.standard_normal(n)
    band = row['band']
    kind = str(row.get('fricative_kind', ''))
    if row.get('tract_shape') and vowel is not None:
        # /h/: broadband air shaped almost entirely by the upcoming vowel's
        # formants (whispered air through the same mouth shape).
        y = _resonate(w, list(vowel), [400.0] * len(vowel), sr)
        y = _tract_colour(y, vowel, cn, sr, mix=0.85)
    elif kind == 'sibilant_high':
        # /s/: sharp high-pass + narrow peak around 5.5-8 kHz, little body.
        y = _bp(w, sr, max(band[0], 5200.0), min(band[1], 9000.0))
        y = y + 0.5 * _bp(w, sr, 6200.0, 7800.0)
        y = _tract_colour(y, vowel, cn, sr, mix=0.12)
    elif kind == 'sibilant_wide':
        # /sh, zh, ch/: wider peak lower, around 2.5-3.5 kHz.
        y = _bp(w, sr, 2000.0, 4500.0)
        y = y + 0.4 * _bp(w, sr, 2600.0, 3400.0)
        y = _tract_colour(y, vowel, cn, sr, mix=0.2)
    elif kind == 'diffuse_low':
        # /f, th/: low-amplitude, flat, diffuse hiss with no sharp peak.
        y = _lp(w, sr, 6500.0)
        y = y * 0.6 + 0.4 * _bp(w, sr, 1500.0, 5000.0)
        y = _tract_colour(y, vowel, cn, sr, mix=0.18)
    else:
        y = _bp(w, sr, band[0], band[1])
        tilt = float(row.get('tilt_db', 0.0))
        if tilt:
            y = y + 10.0 ** (tilt / 20.0) * _lp(y, sr, band[0])
        y = _tract_colour(y, vowel, cn, sr)
    y = y * _env(n, 12.0, 18.0, sr)
    y = y / (rms(y) + 1e-12) * _soft(cn, 'fricative_gain', row) * trim_gain
    if drive > 0.0:
        # lung pressure feeds the noise: louder singing hisses a little more
        y = y * (1.0 + drive * (pressure_norm - 1.0) * 0.5)
    return y, dict(vot_ms=None)


def _nasal(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse'):
    n = max(int(float(row.get('dur_ms', 70.0)) * 1e-3 * sr), 8)
    poles = list(row.get('poles', [250.0, 1000.0]))
    bw = [70.0, 180.0, 300.0][:len(poles)]
    gains = [1.0, 0.25, 0.1][:len(poles)]
    buzz = _buzz(n, sr, f0, rng, cn, reg, model)
    y = tract.bank(buzz, poles, bw, gains, sr)
    # Parallel low nasal branch (~250-300 Hz) plus a sharp oral anti-resonance
    # around 800-1500 Hz: the mouth closes while air escapes through the nose.
    nasal_branch = tract.bank(buzz, [270.0], [80.0], [0.9], sr)
    y = y + 0.5 * nasal_branch
    y = nasal_mod.notch(y, float(row.get('antiformant_hz', 1000.0)), float(row.get('antiformant_bw', 160.0)), 0.9, sr)
    y = y * _env(n, 8.0, 18.0, sr)
    return y / (rms(y) + 1e-12), dict(vot_ms=None)


def _liquid(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse'):
    n = max(int(float(row.get('dur_ms', 60.0)) * 1e-3 * sr), 8)
    buzz = _buzz(n, sr, f0, rng, cn, reg, model)
    y = _resonate(buzz, list(row.get('formants', [360.0, 1300.0, 2700.0])),
                  list(row.get('bandwidths', [90.0, 120.0, 200.0])), sr)
    # Sonorants never stop the vocal folds: add the same low nasal/voice bar
    # branch as the nasals so /l, r, w, y/ blend into the vowel.
    voice_bar = tract.bank(buzz, [270.0], [80.0], [0.5], sr)
    y = y + 0.35 * voice_bar
    y = y * _env(n, 8.0, 18.0, sr)
    return y / (rms(y) + 1e-12), dict(vot_ms=None)


def _trill(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse'):
    n = max(int(float(row.get('dur_ms', 70.0)) * 1e-3 * sr), 8)
    y = _resonate(_buzz(n, sr, f0, rng, cn, reg, model), list(row.get('formants', [420.0, 1300.0, 1700.0])),
                  list(row.get('bandwidths', [90.0, 120.0, 160.0])), sr)
    rate = max(float(row.get('rate_hz', 28.0)), 1.0)
    am = 0.15 + 0.85 * np.maximum(0.0, np.sin(2 * np.pi * rate * np.arange(n) / sr))
    y = y * am * _env(n, 6.0, 15.0, sr)
    return y / (rms(y) + 1e-12), dict(vot_ms=None)


def _glide(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse'):
    """w/y: a voiced approximant - buzz through the glide's own formants, no noise."""
    n = max(int(float(row.get('dur_ms', 80.0)) * 1e-3 * sr), 8)
    y = _resonate(_buzz(n, sr, f0, rng, cn, reg, model), list(row.get('formants', [300.0, 900.0, 2400.0])),
                  list(row.get('bandwidths', [80.0, 110.0, 220.0])), sr)
    y = y * _env(n, 12.0, 18.0, sr)
    return y / (rms(y) + 1e-12) * _soft(cn, 'glide_gain', row), dict(vot_ms=None)


def _affricate(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse', pressure_norm=1.0):
    """ch/j: stop closure + fricative release. Built from the stop then the fricative
    recipes in sequence, so the affricate's place is the fricative band that follows."""
    ns = max(int(float(row.get('closure_ms', 40.0)) * 1e-3 * sr), 8)
    floor = 10.0 ** (float(row.get('closure_floor_db', -55.0)) / 20.0)
    closure = _lp(rng.standard_normal(ns), sr, 120.0) * floor
    f = row.get('fricative') or {'band': [2200.0, 5200.0], 'dur_ms': float(row.get('dur_ms', 90.0)),
                                'tilt_db': -8.0, 'voiced': bool(row.get('voiced', False))}
    y = _fricative(f, sr, rng, f0, vowel, cn, reg, model, pressure_norm=pressure_norm)[0]
    if row.get('voiced'):
        buzz = 0.3 * _resonate(_buzz(len(y), sr, f0, rng, cn, reg, model),
                               list(vowel or [500.0, 1500.0, 2500.0]),
                               [90.0, 120.0, 200.0], sr)
        buzz = buzz / (rms(buzz) + 1e-12) * 0.5 * _soft(cn, 'voiced_gain', row)
        y = y + buzz[:len(y)]
    return np.concatenate([closure, y]), dict(vot_ms=float(row.get('vot_ms', 50.0)))


def _voiced_fricative(row, sr, rng, f0, vowel, cn=None, reg=None, model='pulse', pressure_norm=1.0):
    """z/v/zh/th: band noise plus a voiced buzz through the following vowel."""
    y, meta = _fricative(row, sr, rng, f0, vowel, cn, reg, model, pressure_norm=pressure_norm)
    n = len(y)
    buzz = 0.35 * _resonate(_buzz(n, sr, f0, rng, cn, reg, model),
                           list(vowel or [500.0, 1500.0, 2500.0]),
                           [90.0, 120.0, 200.0], sr)
    buzz = buzz / (rms(buzz) + 1e-12) * 0.6 * _soft(cn, 'voiced_gain', row)
    return y + buzz, meta


_KINDS = {'stop': _stop, 'fricative': _fricative, 'nasal': _nasal, 'liquid': _liquid, 'trill': _trill,
          'glide': _glide, 'affricate': _affricate, 'voiced_fricative': _voiced_fricative}


def recipe(cn, code):
    """The inventory row for a code (None when the code is not in this inventory)."""
    return (cn.get('inventory') or {}).get(str(code))


def length_s(cn, code):
    """How much time the recipe needs before the voiced onset, in seconds."""
    row = recipe(cn, code)
    if not row:
        return 0.0
    if row.get('type') == 'stop':
        return (float(row.get('closure_ms', 40.0)) + max(float(row.get('vot_ms', 60.0)),
                                                         float(row.get('burst_ms', 6.0)))) * 1e-3
    if row.get('type') == 'affricate':
        f = row.get('fricative') or {}
        scale = float((cn or {}).get('fricative_dur', 1.0)) if cn else 1.0
        max_ms = float((cn or {}).get('fricative_max_ms', 130.0)) if cn else 130.0
        fms = min(float(f.get('dur_ms', 90.0)) * scale, max_ms)
        return (float(row.get('closure_ms', 40.0)) + fms) * 1e-3
    if row.get('type') in ('fricative', 'voiced_fricative'):
        scale = float((cn or {}).get('fricative_dur', 1.0)) if cn else 1.0
        max_ms = float((cn or {}).get('fricative_max_ms', 130.0)) if cn else 130.0
        return min(float(row.get('dur_ms', 110.0)) * scale, max_ms) * 1e-3
    return float(row.get('dur_ms', 100.0)) * 1e-3


def measure(seg, sr):
    """Measured properties of the rendered segment: where its energy actually sits and how long it lasts.

    The centroid is taken on the loudest 20 ms window, which for a stop is the burst and not the aspiration
    (averaging the two would drag the centroid below the place of articulation and make the gate meaningless).
    """
    seg = np.asarray(seg, dtype=float)
    a = np.abs(seg)
    peak = float(a.max()) if len(a) else 0.0
    if peak <= 0:
        return dict(centroid_hz=0.0, dur_ms=0.0, vot_ms=0.0)
    idx = np.where(a > 0.1 * peak)[0]
    dur_ms = (int(idx[-1]) - int(idx[0]) + 1) / sr * 1e3
    w = max(64, int(0.02 * sr))
    if len(seg) > w:
        energy = np.convolve(seg * seg, np.ones(w) / w, mode='valid')
        start = int(np.argmax(energy))
    else:
        start = 0
    seg_w = seg[start:start + w]
    win = seg_w * np.hanning(len(seg_w)) if len(seg_w) >= 2 else seg_w
    spec = np.abs(np.fft.rfft(win))
    fr = np.fft.rfftfreq(len(win), 1 / sr)
    centroid = float((spec * fr).sum() / (spec.sum() + 1e-20)) if len(win) else 0.0
    return dict(centroid_hz=centroid, dur_ms=dur_ms, vot_ms=dur_ms)


def render(code, cn, sr, rng, f0=150.0, vowel=None, reg=None, model='pulse', pressure_norm=1.0):
    """code -> (signal, meta). meta carries the recipe's declared band/VOT and the measured values."""
    row = recipe(cn, code)
    if not row:
        return np.zeros(0), dict(code=str(code), error='not in inventory')
    kind = _KINDS.get(str(row.get('type')))
    if kind is None:
        return np.zeros(0), dict(code=str(code), error=f'unknown recipe type {row.get("type")!r}')
    try:
        y, extra = kind(row, sr, rng, f0, vowel, cn, reg, model, pressure_norm=pressure_norm)
    except TypeError:
        y, extra = kind(row, sr, rng, f0, vowel, cn, reg, model)
    m = measure(y, sr)
    return y, dict(code=str(code), type=row.get('type'), band=row.get('band'),
                   vot_ms=extra.get('vot_ms'), measured=m)
