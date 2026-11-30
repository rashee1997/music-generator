#!/usr/bin/env python3
"""instrument_synth.py - a pitched instrument from physics, with no SoundFont program and no recording.

    python3 scripts/instrument_synth.py list
    python3 scripts/instrument_synth.py check handpan
    python3 scripts/instrument_synth.py note handpan --midi 62 --dur 2 --out out/handpan_c4.wav
    python3 scripts/instrument_synth.py export-sfz handpan --out out/handpan

A score plays one with `"instrument": "synth:<name>"`. The preset lives in `presets/instruments/<name>.json`
(project) or `references/data/presets/instruments/<name>.json` (shipped), the same lookup every other instrument
preset uses. Each note is an exciter driven into a bank of damped modes (`sound_model.excitation` ->
`sound_model.modal_bank`), then a fixed body resonance and a short noise bed.

Why this exists: a General MIDI bank has no handpan, no glass harmonica, no theremin and no cristal baschet, and a
recording of one may not exist either. A physical model needs only the measured mode ratios, decay times and the
excitation, which published measurements give. This is not a neural clone and needs no training audio: it is the
classical modal-synthesis approach (Adrien 1991; van den Doel, Kry and Pai 2001), and it is honest about what it
cannot do - it will not reproduce a specific maker's instrument, only the family's physics.

Preset (all lengths in seconds, pitches in Hz unless labelled):

    {"kind": "instrument", "name": "handpan", "engine": "modal/1",
     "range": [48, 79], "sustain": false,
     "excitation": {"kind": "impact", "tau": 0.006},          # impact | friction | burst | noise
     "modes": {"ratios": [1, 2, 3, 4.8, 6.4], "t60": 2.4, "damp_exp": 0.7,
               "gain_exp": 1.1, "strike_spread": 0.22},
     "body": {"f1": 98, "ratios": [1, 1.7], "t60": 0.45},      # fixed shell/cavity resonance, not transposed
     "noise": {"band": [1200, 9000], "level_db": -34, "tau": 0.03},
     "velocity": {"attack_shorten": 0.45, "level_exp": 1.4},  # a harder hit is shorter and louder
     "sources": ["Adrien 1991", "..."]}                        # required: where the numbers come from

`t60` is the fundamental's decay to -60 dB; higher modes decay faster by `ratios ** -damp_exp` and sit at
`ratios ** -gain_exp`. `strike_spread` is the per-mode gain scatter of one strike, which is why two hits are never
identical. A preset that claims measured values must name its sources; `check` refuses one that does not.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

import dsp
import presets
import sound_model

SR = 44100
ENGINE = 'modal/1'
EXCITERS = ('impact', 'friction', 'burst', 'noise')
REQUIRED = ('name', 'engine', 'range', 'modes', 'sources')


def _json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def preset(name_or_dict):
    """A preset dict from a dict, a path or a preset name (project first, shipped second).

    `presets.load` drops the `name` key (it is the lookup key), so it is put back here: every reader of a preset
    can rely on `p['name']` being the instrument's name.
    """
    if isinstance(name_or_dict, dict):
        p = dict(name_or_dict)
        p.setdefault('name', p.get('_name', 'preset'))
        return p
    if isinstance(name_or_dict, str) and name_or_dict.endswith('.json'):
        p = _json(name_or_dict)
        p.setdefault('name', os.path.splitext(os.path.basename(name_or_dict))[0])
        return p
    name = str(name_or_dict)
    if name.startswith('synth:'):
        name = name.split(':', 1)[1]
    hit = presets.find_instrument(name)
    if not isinstance(hit, dict):
        raise ValueError(f'no virtual instrument preset called "{name}" (looked in presets/instruments and '
                         f'references/data/presets/instruments; run `instrument_synth.py list` to see them)')
    p = dict(hit)
    p.setdefault('name', name)
    return p


def validate(p):
    """Every reason a preset cannot be rendered, in the order a reader can fix them. Empty list = good."""
    if not isinstance(p, dict):
        return ['a preset must be an object']
    bad = [f'missing "{k}"' for k in REQUIRED if k not in p]
    if bad:
        return bad
    if p.get('engine') != ENGINE:
        bad.append(f'engine must be "{ENGINE}" (got {p.get("engine")!r})')
    rng = p.get('range')
    if (not isinstance(rng, (list, tuple)) or len(rng) != 2
            or not all(isinstance(v, (int, float)) for v in rng) or not 0 <= rng[0] < rng[1] <= 127):
        bad.append(f'range must be [low, high] MIDI notes with 0 <= low < high <= 127 (got {rng!r})')
    ex = p.get('excitation')
    if not isinstance(ex, dict) or ex.get('kind') not in EXCITERS:
        bad.append(f'excitation must be an object whose "kind" is one of {", ".join(EXCITERS)} (got {ex!r})')
    elif ex['kind'] == 'impact':
        if not isinstance(ex.get('tau'), (int, float)) or not 0 < ex['tau'] <= 0.5:
            bad.append(f'impact excitation needs a contact time "tau" in (0, 0.5] s (got {ex.get("tau")!r})')
    elif ex['kind'] == 'friction':
        if not isinstance(ex.get('beta'), (int, float)):
            bad.append('friction excitation needs a surface exponent "beta" (0 = white, 1 = pink)')
    modes = p.get('modes')
    if not isinstance(modes, dict):
        bad.append('modes must be an object')
    else:
        ratios = modes.get('ratios')
        if (not isinstance(ratios, list) or len(ratios) < 2
                or not all(isinstance(r, (int, float)) and r >= 1 for r in ratios)):
            bad.append('modes.ratios must list at least two ratios >= 1 (the fundamental is 1.0)')
        elif list(ratios) != sorted(ratios):
            bad.append('modes.ratios must be ascending')
        if not isinstance(modes.get('t60'), (int, float)) or not 0 < modes['t60'] <= 30:
            bad.append('modes.t60 must be the fundamental decay in (0, 30] s')
        for k in ('damp_exp', 'gain_exp', 'strike_spread'):
            v = modes.get(k, 0.0)
            if not isinstance(v, (int, float)) or v < 0:
                bad.append(f'modes.{k} must be a number >= 0 (got {v!r})')
    if isinstance(p.get('range'), (list, tuple)) and len(p['range']) == 2:
        try:
            lo, hi = float(p['range'][0]), float(p['range'][1])
            f_hi = 440.0 * 2 ** ((hi - 69) / 12.0)
            if isinstance(modes, dict) and isinstance(modes.get('ratios'), list) and modes['ratios']:
                if f_hi * float(max(modes['ratios'])) >= SR / 2 - 200:
                    bad.append(f'the top mode of the highest note reaches the Nyquist frequency; lower "range" or drop '
                               f'the top ratio (top note {f_hi:.0f} Hz x {max(modes["ratios"]):g})')
            if lo < 0 or hi > 127:
                bad.append('range must stay inside MIDI 0..127')
        except (TypeError, ValueError):
            pass
    src = p.get('sources')
    if not isinstance(src, list) or not src or not all(isinstance(s, str) and s.strip() for s in src):
        bad.append('sources must name where the measured values come from (a preset with no source is a guess)')
    return bad


def is_sustained(name_or_preset):
    """True when the preset holds a note until it is released (friction/air excitation), False for a struck one."""
    p = preset(name_or_preset)
    if 'sustain' in p:
        return bool(p['sustain'])
    ex = (p.get('excitation') or {}).get('kind')
    return ex in ('friction', 'noise')


def _excitation_spec(p, vel):
    """The `sound_model.excitation` block for one note. A harder hit shortens the contact, which brightens it."""
    ex = dict(p['excitation'])
    kind = ex['kind']
    v = float(np.clip(vel / 127.0, 0.0, 1.0))
    if kind == 'impact':
        short = float((p.get('velocity') or {}).get('attack_shorten', 0.45))
        ex['tau'] = float(ex['tau']) * (1.0 - short * v)
    if kind == 'friction':
        ex.setdefault('speed', 1.0)
        ex.setdefault('speed_curve', None)
        ex.setdefault('amp_exp', 1.0)
        ex.setdefault('slip_hz', 0.0)
        ex.setdefault('slip_depth', 0.0)
    if kind in ('burst', 'noise'):
        ex.setdefault('color', 'pink')
        ex.setdefault('tau', 0.05)
        ex.setdefault('attack', 0.001)
        ex.setdefault('hold', 0.0)
    return ex


def _mode_spec(p, f0):
    m = p['modes']
    return dict(n=len(m['ratios']), law='custom', ratios=list(m['ratios']), f1=float(f0),
                t60=float(m['t60']), damp_exp=float(m.get('damp_exp', 0.0)),
                gain_exp=float(m.get('gain_exp', 0.0)), strike_spread=float(m.get('strike_spread', 0.0)))


def _noise_bed(p, n, sr, rng, peak):
    """The contact/air noise that sits on the attack, band-limited and decaying."""
    cfg = p.get('noise')
    if not cfg:
        return np.zeros(n)
    ex = dict(kind='burst', color=cfg.get('color', 'pink'), tau=float(cfg.get('tau', 0.03)))
    x = sound_model.excitation(ex, n / sr, sr, rng)
    band = cfg.get('band')
    if band:
        x = sound_model.resonate(x, dict(kind='bandpass', band=[float(band[0]), float(band[1])], order=2),
                                 sr, rng, pitch=1.0)
    level = 10 ** (float(cfg.get('level_db', -34)) / 20.0) * peak
    return x / (np.abs(x).max() + 1e-12) * level


def render_note(name_or_preset, midi, dur=1.5, vel=100, sr=SR, seed=0, pan=0.0):
    """One note as a stereo float32 array. `dur` is the held time; a struck preset rings on past it.

    The mode bank rings for the note plus a release tail, so a struck note is never cut at `dur` (its decay is the
    sound). A sustained preset is gated at `dur` with a short release. Raises ValueError outside the preset range.
    """
    p = preset(name_or_preset)
    problems = validate(p)
    if problems:
        raise ValueError(f'{p.get("name", "preset")}: ' + '; '.join(problems))
    lo, hi = p['range']
    # a humanised note lands a few cents from its written pitch; a model can be tuned that far outside its measured
    # notes without becoming a different instrument, so the range is a boundary with half a semitone of slack.
    if not (float(lo) - 0.5) <= float(midi) <= (float(hi) + 0.5):
        raise ValueError(f'{p["name"]}: MIDI {midi:g} is outside its range {lo:g}..{hi:g}; transpose the part or '
                         f'widen the preset range (a model has no samples above or below its measured notes)')
    rng = np.random.default_rng(seed)
    f0 = 440.0 * 2 ** ((float(midi) - 69.0) / 12.0)
    m = p['modes']
    sustain = is_sustained(p)
    # a struck note's sound is its decay: the buffer must outlast 1.6 x T60 even when `dur` is short. A sustained
    # preset is gated at `dur`, so its buffer is exactly the held note plus a short release.
    ring = (float(dur) + 0.06) if sustain else (max(float(dur), 1.6 * float(m['t60'])) + 0.05)
    n = max(1, int(round(ring * sr)))

    # excitation: an impact only fills the first samples, a friction surface fills the whole ring
    ex = _excitation_spec(p, vel)
    ex_dur = n / sr if sustain else max(0.02, 4.0 * float(ex.get('tau', 0.006)))
    x = sound_model.excitation(ex, ex_dur, sr, rng)
    if len(x) < n:
        x = np.concatenate([x, np.zeros(n - len(x))])
    x = x[:n]

    y = sound_model.modal_bank(x, _mode_spec(p, f0), sr, rng, pitch=1.0)

    body = p.get('body')
    if body:
        rs = dict(kind='modal', law='custom', f1=float(body.get('f1', 120.0)), n=len(body.get('ratios', [1.0])),
                  ratios=list(body.get('ratios', [1.0])), t60=float(body.get('t60', 0.4)),
                  damp_exp=float(body.get('damp_exp', 0.5)), gain_exp=0.0, strike_spread=0.0)
        y = y + 0.35 * sound_model.resonate(y, rs, sr, rng, pitch=1.0)

    peak = float(np.abs(y).max())
    if peak > 0:
        y = y * (0.5 / peak) + _noise_bed(p, n, sr, rng, 0.5)

    # amplitude: a linear system scales with the exciter, so this is the only level stage
    amp = (float(np.clip(vel / 127.0, 0.0, 1.0)) ** float((p.get('velocity') or {}).get('level_exp', 1.4)))
    y = y * amp
    peak = float(np.abs(y).max())
    if peak > 0.98:
        y = y * (0.95 / peak)

    if sustain:
        gate = int(round(float(dur) * sr))
        rel = max(1, int(0.03 * sr))
        if gate < len(y):
            y[gate:] = 0.0
            a = max(0, gate - rel)
            y[a:gate] *= np.linspace(1.0, 0.0, gate - a) ** 2
    # a struck note ends in its own decay; a click at the buffer edge would still be audible, and the friction
    # exciter can start on a step, so both ends get a short ramp.
    ramp = min(len(y), max(1, int(0.003 * sr)))
    y[:ramp] *= np.linspace(0.0, 1.0, ramp)
    fade = min(len(y), max(1, int(0.02 * sr)))
    y[-fade:] *= np.linspace(1.0, 0.0, fade)

    th = (float(pan) + 1.0) * math.pi / 4.0
    return np.stack([y * math.cos(th), y * math.sin(th)], 1).astype(np.float32)


def render_events(name_or_preset, events, sr=SR, pan=0.0, tail=0.5, seed=0):
    """A track stem from humanize.py events ({t, dur, p, v} in seconds/MIDI velocity)."""
    p = preset(name_or_preset)
    ring = 0.0 if is_sustained(p) else 1.6 * float(p['modes']['t60'])
    end = max((float(e['t']) + max(float(e['dur']), ring) for e in events), default=0.0) + tail
    buf = np.zeros((int(end * sr) + 1, 2), np.float32)
    for i, e in enumerate(events):
        frac = float(e['p']) + float(e.get('c', 0.0)) / 100.0
        y = render_note(p, frac, float(e['dur']), float(e.get('v', 100)), sr=sr, seed=seed + i,
                        pan=float(e.get('pan', pan)))
        i0 = max(0, int(round(float(e['t']) * sr)))
        take = min(len(y), len(buf) - i0)
        if take > 0:
            buf[i0:i0 + take] += y[:take]
    peak = float(np.abs(buf).max())
    if peak > 0.98:
        buf *= 0.95 / peak
    return buf


def export_sfz(name_or_preset, out_dir, sr=SR, step=3, layers=(48, 80, 112)):
    """Render a sampled instrument (every `step` semitones, three velocity layers) and an SFZ that maps it.

    This is for a person who wants the instrument in a DAW or another renderer: the physics stays here, the
    samples it produced are portable. Returns the written .sfz path.
    """
    p = preset(name_or_preset)
    problems = validate(p)
    if problems:
        raise ValueError(f'{p.get("name", "preset")}: ' + '; '.join(problems))
    lo, hi = int(p['range'][0]), int(p['range'][1])
    base = os.path.join(out_dir, p['name'])
    samples = os.path.join(base, 'samples')
    os.makedirs(samples, exist_ok=True)
    roots = list(range(lo, hi + 1, max(1, int(step))))
    if roots[-1] != hi:
        roots.append(hi)
    lines = ['// generated by instrument_synth.py from the preset\'s physics; sources: ' + '; '.join(p['sources']),
             '<control> default_path=samples/',
             '<global> ampeg_attack=0.001 ampeg_release=0.25']
    try:
        import soundfile as sf
    except ImportError as ex:                       # pragma: no cover - the repo requires it for rendering
        raise RuntimeError(f'soundfile is needed to write the samples: {ex}')
    for r in roots:
        for j, v in enumerate(layers):
            y = render_note(p, r, dur=1.0, vel=v, sr=sr, seed=r * 1000 + v)
            fn = f'{r:03d}_v{v:03d}.wav'
            sf.write(os.path.join(samples, fn), y, sr, subtype='FLOAT')
            half = max(1, step // 2)
            lop = max(lo, r - half)
            hip = min(hi, r + half) if r != roots[-1] else hi
            vlo = 0 if j == 0 else (layers[j - 1] + v) // 2
            vhi = 127 if j == len(layers) - 1 else (v + layers[j + 1]) // 2
            lines.append(f'<region> sample={fn} pitch_keycenter={r} lokey={lop} hikey={hip} '
                         f'lovel={vlo} hivel={vhi} volume=0')
    path = os.path.join(base, p['name'] + '.sfz')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return path


def list_presets():
    """Every virtual instrument preset visible to this project, by name."""
    out = {}
    for k, v in presets.load('instruments').items():
        if isinstance(v, dict) and v.get('engine') == ENGINE:
            out[k] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Pitched virtual instruments from physics, with no SoundFont and no recording.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='list the virtual instrument presets')
    c = sub.add_parser('check', help='validate a preset and print its numbers')
    c.add_argument('name')
    n = sub.add_parser('note', help='render one note to a wav')
    n.add_argument('name')
    n.add_argument('--midi', type=float, default=60)
    n.add_argument('--dur', type=float, default=1.5)
    n.add_argument('--vel', type=float, default=100)
    n.add_argument('--out', required=True)
    e = sub.add_parser('export-sfz', help='render samples and an SFZ mapping')
    e.add_argument('name')
    e.add_argument('--out', required=True)
    e.add_argument('--step', type=int, default=3)
    a = ap.parse_args(argv)

    if a.cmd == 'list':
        got = list_presets()
        if not got:
            print('no virtual instrument presets (presets/instruments, references/data/presets/instruments)')
        for k in sorted(got):
            p = got[k]
            print(f'{k:20s} range {p["range"][0]:g}-{p["range"][1]:g}  '
                  f'{len(p["modes"]["ratios"])} modes  {p["excitation"]["kind"]}')
        return 0
    if a.cmd == 'check':
        p = preset(a.name)
        problems = validate(p)
        if problems:
            for x in problems:
                print('FAIL:', x)
            return 1
        print(f'{p["name"]}: {p["engine"]}, range {p["range"][0]:g}-{p["range"][1]:g}, '
              f'modes {p["modes"]["ratios"]}, t60 {p["modes"]["t60"]} s, excitation {p["excitation"]["kind"]}')
        for s in p['sources']:
            print('  source:', s)
        return 0
    if a.cmd == 'note':
        import soundfile as sf
        y = render_note(a.name, a.midi, a.dur, a.vel)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        sf.write(a.out, y, SR, subtype='FLOAT')
        print(f'wrote {a.out} ({len(y) / SR:.2f} s)')
        return 0
    if a.cmd == 'export-sfz':
        print('wrote', export_sfz(a.name, a.out, step=a.step))
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
