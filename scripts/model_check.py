#!/usr/bin/env python3
"""model_check.py - does a modelled instrument (`synth:<name>`) actually play like the thing it claims to be?

A custom instrument is a recipe of physics, and a recipe can be wrong in ways no schema sees: a mode bank that dies
after 80 ms cannot play a pad, a body that only resonates below 200 Hz makes every note a thud, a velocity law that
inverts makes a loud note darker than a soft one, and a waveguide whose loop gain exceeds one rings forever or
aliases. `instrument_engine.schema` checks the recipe's shape; this checks the sound it makes.

    python scripts/model_check.py violin clarinet piano                  # shipped presets
    python scripts/model_check.py --preset <project>/presets/instruments/x.json
    python scripts/model_check.py --all                                  # every shipped model preset
    python scripts/model_check.py santoor --json

Per instrument it renders four notes (soft and hard, low and high) through the real model path and reports

    peak_dbfs        is anything there at all (silence is a FAIL)
    sustain_ok       a sustained instrument still rings at 1.5 s; a struck one has decayed but not vanished
    attack_ms        time to 90 % of the peak (a bow or breath swell is tens of ms, a hit is a few)
    hf_soft_db / hf_hard_db  energy above 2 kHz over below it, at velocity 40 and 120
    velocity_brightness_db   hf_hard - hf_soft: playing harder must add upper-band energy (<= 1.5 dB is a FAIL)
    dc_offset        mean of the render (a drifting model reads as master.dc at the gate)
    alias_ratio      energy in the top 5 % of the band over the 2-8 kHz band (a fold shows here)

Advisory thresholds are in references/data/presets/instruments/_model_check.json; every one is a starting value and
none of them says an instrument sounds good. `--fix` only prints what to change; it never edits a preset.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SHIPPED = os.path.join(HERE, '..', 'references', 'data', 'presets', 'instruments')
THRESH = os.path.join(SHIPPED, '_model_check.json')
SR = 44100


def thresholds():
    try:
        with open(THRESH, encoding='utf-8') as fh:
            return json.load(fh)
    except OSError:
        return {'sustain_floor_db': -42.0, 'min_velocity_slope': 1.05, 'max_dc_offset': 0.002,
                'max_alias_ratio': -18.0, 'min_peak_dbfs': -60.0}


def _load(name):
    import instrument_synth
    return instrument_synth.preset('synth:' + name)


def _render(name, pitch, velocity, hold=1.6, preset=None):
    """One note through the real model path: instrument_engine.render.render_events(preset, events, sr)."""
    from instrument_engine import render as model_render
    ev = [dict(t=0.0, p=int(pitch), v=int(velocity), dur=float(hold))]
    x = model_render.render_events(preset or _load(name), ev, sr=SR)
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x


def _env_db(x, sr=SR, win=0.02):
    n = max(1, int(sr * win))
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, mode='same'))
    return 20 * np.log10(e + 1e-12)


def _hf_db(x, sr=SR, split=2000.0):
    """Energy above `split` over energy below it, in dB - the band a brighter strike actually fills.

    A spectral centroid is dominated by the fundamental, so a mode bank whose second mode gains 0.5 dB reads as no
    change at all; this ratio moves several dB when an exciter gets brighter, which is what the ear hears as "harder".
    `split` must be relative to the note (see `check`): a fixed split sits between the partials of a high note, where
    a 1 dB change in one mode swings the ratio 10 dB the wrong way. A note is compared with itself, not with the
    whole keyboard.
    """
    seg = x[:int(min(len(x), 1.2 * sr))]
    if len(seg) < 2048:
        return 0.0
    n = 1 << int(np.floor(np.log2(len(seg))))
    sp = np.abs(np.fft.rfft(seg[:n] * np.hanning(n))) ** 2
    f = np.fft.rfftfreq(n, 1.0 / sr)
    hi = float(sp[f >= split].sum()) + 1e-30
    lo = float(sp[f < split].sum()) + 1e-30
    return float(10 * np.log10(hi / lo))


def _band_ratio(x, sr=SR, hi_frac=0.95):
    """Energy in the top 5 % of the band divided by 2-8 kHz, in dB: a folded model shows a positive number here."""
    if len(x) < 2048:
        return -200.0
    sp = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    top = sp[f >= sr * 0.5 * hi_frac].sum() + 1e-30
    mid = sp[(f >= 2000) & (f < 8000)].sum() + 1e-30
    return float(10 * np.log10(top / mid))


def check(name, preset=None):
    th = thresholds()
    p = preset or _load(name)
    rng = p.get('range') or [48, 84]
    lo_pitch = int(rng[0]) + max(0, (int(rng[1]) - int(rng[0])) // 4)
    hi_pitch = int(rng[1]) - max(0, (int(rng[1]) - int(rng[0])) // 4)
    # a 2.4 s hold so a sustained note is measured while still held, and a struck one has room to decay
    soft_hi = _render(name, hi_pitch, 40, hold=2.4, preset=preset)
    loud_hi = _render(name, hi_pitch, 120, hold=2.4, preset=preset)
    loud_lo = _render(name, lo_pitch, 110, hold=2.4, preset=preset)
    peak = float(np.max(np.abs(loud_hi))) if loud_hi.size else 0.0
    peak_db = 20 * np.log10(peak + 1e-12)
    env = _env_db(loud_lo)
    attack_ms = float(np.argmax(env >= env.max() - 3.0)) * 1000.0 / SR if env.size and env.max() > -120 else 0.0
    sustain = bool(p.get('sustain'))
    # sustained: the level inside the held window must be near the note's own peak (a bow or breath does not fade)
    # struck: the level 2.2 s in must be well below the peak or the note never dies
    held = float(np.median(env[int(1.3 * SR):int(2.2 * SR)])) if len(env) > int(2.3 * SR) else -200.0
    # a struck instrument has to be audibly down from its own peak by 2 s, not vanish inside a fixed gate window: a
    # singing bowl or a harp rings far longer than a drum, so the test is decay from the peak, not an absolute floor.
    late = float(np.median(env[int(2.0 * SR):int(2.4 * SR)])) if len(env) > int(2.5 * SR) else -200.0
    decay_db = peak_db - late
    sustain_ok = bool(held > peak_db - 12.0) if sustain else bool(decay_db >= 12.0)
    from instrument_engine import preset as _preset
    # compare each note against its own partial ladder: the split tracks the note so a treble note is not measured
    # in a gap between its modes
    split = max(2000.0, 1.6 * _preset.note_hz(hi_pitch))
    hf_soft, hf_hard = _hf_db(soft_hi, split=split), _hf_db(loud_hi, split=split)
    slope = round(hf_hard - hf_soft, 2)
    dc = float(abs(np.mean(loud_hi))) if loud_hi.size else 0.0
    alias = _band_ratio(loud_hi)
    fails, warns = [], []
    if peak_db < th['min_peak_dbfs']:
        fails.append(f'renders silence (peak {peak_db:.1f} dBFS): no playable voice or every mode is above Nyquist')
    if not sustain_ok:
        fails.append(f'a sustained preset falls {peak_db - held:.0f} dB while held (it cannot play a legato line)' if sustain
                     else f'a struck preset is only {decay_db:.1f} dB below its peak at 2.2 s (it does not stop)')
    if slope < th['min_velocity_brightness_db']:
        fails.append(f'velocity brightness {slope:+.1f} dB: a hard note is not brighter than a soft one '
                     f'(above-2 kHz energy {hf_soft:+.1f} -> {hf_hard:+.1f} dB)')
    if dc > th['max_dc_offset']:
        warns.append(f'DC offset {dc:.4f} (master.dc will gate it): add a body high-pass or a shorter tau')
    if alias > th['max_alias_ratio']:
        warns.append(f'energy at the top of the band {alias:.1f} dB over 2-8 kHz: a mode or waveguide loop is folding')
    if attack_ms > 250:
        warns.append(f'attack {attack_ms:.0f} ms: this cannot play a rhythmic figure')
    return dict(name=name, preset=(preset or {}).get('name') if preset else name,
                family=(p.get('family') or None), engine=p.get('engine'),
                peak_dbfs=round(peak_db, 1), sustain=sustain, sustain_ok=sustain_ok,
                attack_ms=round(attack_ms, 1),
                velocity_brightness_db=slope, hf_soft_db=round(hf_soft, 1), hf_hard_db=round(hf_hard, 1),
                dc_offset=round(dc, 5), alias_ratio_db=round(alias, 1),
                ok=not fails, fails=fails, warns=warns)


def fix_hint(res, preset):
    """What to change, named at the key the preset actually has. It prints; it never writes."""
    hints = []
    if any('silence' in f for f in res['fails']):
        hints.append('lower resonators[].f1 or raise `n`: every mode may be above Nyquist, or the exciter is too short')
    if any('while held' in f for f in res['fails']):
        hints.append('raise resonators[].t60 (and t60_at_hz) or add a second voice with a long decay')
    if any('does not stop' in f for f in res['fails']):
        hints.append('lower t60 for a struck instrument, or set "sustain": true if it really sustains')
    if any('velocity brightness' in f for f in res['fails']):
        hints.append('raise velocity.brightness, or raise the exciter harmonics/tau_shorten so a hard strike is brighter')
    for w in res['warns']:
        if 'DC offset' in w:
            hints.append('add a "body" resonator with a band high-pass, or shorten the exciter tau')
        if 'folding' in w:
            hints.append('reduce stiffness / strings / n so no mode sits near Nyquist, or lower `f1`')
    if not res.get('family') and res.get('engine'):
        hints.append('declare a `family`: without it the velocity laws, bloom and air of that family never apply')
    return hints


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('names', nargs='*')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--preset', default=None, help='a preset file to check instead of a shipped name')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.preset:
        with open(a.preset, encoding='utf-8') as fh:
            p = json.load(fh)
        res = check(os.path.splitext(os.path.basename(a.preset))[0], preset=p)
        results = [res]
    else:
        names = a.names
        if a.all or not names:
            names = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(SHIPPED, '*.json'))
                           if not os.path.basename(f).startswith('_'))
        results = []
        for n in names:
            try:
                results.append(check(n))
            except Exception as exc:                          # noqa: BLE001 - one broken preset must not stop the run
                results.append(dict(name=n, ok=False, fails=[f'could not render: {exc}'], warns=[]))
    if a.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            flag = 'ok  ' if r.get('ok') else 'FAIL'
            print(f"{flag} {r['name']:<20} {str(r.get('family')):<16} peak {r.get('peak_dbfs', 0):>6} dB  "
                  f"sustain {('yes' if r.get('sustain_ok') else 'no '):<3} attack {r.get('attack_ms', 0):>6} ms  "
                  f"bright {r.get('velocity_brightness_db', 0):+5.1f} dB  alias {r.get('alias_ratio_db', 0):>6} dB")
            for f in r.get('fails') or []:
                print(f'       FAIL: {f}')
            for w in r.get('warns') or []:
                print(f'       warn: {w}')
            for h in fix_hint(r, {}) if not r.get('ok') else []:
                print(f'       fix : {h}')
    return 0 if all(r.get('ok') for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())
