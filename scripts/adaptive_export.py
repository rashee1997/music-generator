# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""adaptive_export.py - a certified cue as an adaptive music package.

A game does not play a stereo master; it plays layers that follow a parameter, sections that switch at a bar line,
and stingers. This module turns a project's score and stems into the manifest those systems consume, without
pretending to be Wwise or FMOD: the numbers are a plain JSON contract a runtime or a middleware import can read.

    python scripts/adaptive_export.py projects/my_game --out out/adaptive

The manifest holds
    sections      name, start/end bar, start/end seconds, loop flag, energy
    layers        a group of stems, its default level and a parameter curve (0..1 -> dB)
    transitions   from -> to, quantised to "next_bar", with a fade and an optional stinger
    stingers      one-shot cues placed at a section edge
    loop          the piece's own loop points when the score declares `loop`

This is the vertical-remixing / horizontal-re-sequencing contract described by Wwise and FMOD: layers whose volume
follows a parameter, and segments chosen at a bar boundary. `validate()` refuses a manifest a runtime could not
play (unknown stem, unordered sections, a curve that is not monotonic). `verify()` checks the files exist, agree on
sample rate, and that a looping section's seam does not click.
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

FORMAT = 'adaptive-music-manifest/1'
ROLE_LAYER = {
    'drum': 'rhythm', 'bass': 'bass', 'chord': 'harmony', 'pad': 'harmony', 'arp': 'harmony',
    'ostinato': 'harmony', 'melody': 'lead', 'lead': 'lead', 'vocal': 'lead', 'counter': 'counter',
    'texture': 'texture', 'drone': 'texture', 'fx': 'sfx', 'environment': 'sfx',
}


def _bpb(score):
    ts = score.get('ts') or [4, 4]
    return float(ts[0]) * 4.0 / float(ts[1])


def _sec(score):
    bpm = float(score.get('bpm', 90.0))
    pts = sorted((float(a), float(b)) for a, b in (score.get('tempo_points') or []))
    if not pts:
        return lambda beat: float(beat) * 60.0 / bpm

    def f(beat):
        s, pb, pv = 0.0, 0.0, bpm
        for b, v in pts:
            if beat <= b:
                break
            s += (b - pb) * 60.0 / pv
            pb, pv = b, v
        return s + (float(beat) - pb) * 60.0 / pv
    return f


def _sections(score, sheet=None):
    bpb = _bpb(score)
    sec = _sec(score)
    out = []
    for s in score.get('sections') or []:
        bars = s.get('bars') or []
        if len(bars) != 2:
            continue
        a, b = int(bars[0]), int(bars[1])
        out.append(dict(id=_slug(s.get('name') or f'bar{a}'), name=s.get('name') or f'bar{a}',
                        start_bar=a, end_bar=b, start_s=round(sec((a - 1) * bpb), 6),
                        end_s=round(sec(b * bpb), 6), energy=float(s.get('energy') or 0.5), loop=False))
    if out:
        return out
    for s in (sheet or {}).get('sections') or []:
        if 'start_s' not in s or 'end_s' not in s:
            continue
        a, b = float(s['start_s']), float(s['end_s'])
        out.append(dict(id=_slug(s.get('name') or 'section'), name=s.get('name') or 'section',
                        start_bar=int(a * float(score.get('bpm', 90)) / 60.0 // bpb) + 1,
                        end_bar=int((b - 1e-9) * float(score.get('bpm', 90)) / 60.0 // bpb) + 1,
                        start_s=round(a, 6), end_s=round(b, 6), energy=float(s.get('energy') or 0.5), loop=False))
    return out


def _tracks(score):
    """Tracks as a list, whether the score stores them as a list (current) or a dict keyed by name (older projects)."""
    t = score.get('tracks') or []
    if isinstance(t, dict):
        return [dict(v, name=v.get('name', k)) if isinstance(v, dict) else dict(name=k) for k, v in t.items()]
    return [x for x in t if isinstance(x, dict)]


def _slug(name):
    out = ''.join(c if c.isalnum() else '_' for c in str(name).lower()).strip('_')
    return out or 'section'


def manifest(score, sheet=None, stems=None):
    """The package contract for one score. `stems` is the list of available stem names (default: track names)."""
    secs = _sections(score, sheet)
    if not secs:
        raise ValueError('the score declares no sections: an adaptive package is made of sections')
    if score.get('loop') and score.get('loop_seconds'):
        last = secs[-1]
        last['loop'] = True
        last['end_s'] = round(float(score['loop_seconds']), 6)
    tracks = [t for t in _tracks(score) if t.get('name')]
    if stems is None:
        stems = [str(t['name']) for t in tracks]
    layers = {}
    for t in tracks:
        name = str(t['name'])
        if name not in stems:
            continue
        lid = ROLE_LAYER.get(t.get('role'), str(t.get('role') or 'other'))
        layers.setdefault(lid, []).append(name)
    layer_list = []
    for lid, names in sorted(layers.items()):
        energy = max(s['energy'] for s in secs)
        layer_list.append(dict(id=lid, stems=names, default=0.0,
                               parameter=dict(name='intensity',
                                              curve=[[0.0, -60.0], [round(max(0.05, energy), 3), 0.0], [1.0, 0.0]]),
                               follows='energy' if lid in ('rhythm', 'lead') else 'constant'))
    out = dict(format=FORMAT, title=str(score.get('title') or 'Untitled'), bpm=float(score.get('bpm', 90.0)),
               time_signature=[int(x) for x in (score.get('ts') or [4, 4])], sample_rate=48000,
               sections=secs, stems=sorted(stems), layers=layer_list,
               transitions=[dict(**{'from': a['id'], 'to': b['id']}, when='next_bar', fade_s=0.25, stinger=None)
                            for a, b in zip(secs, secs[1:])],
               stingers=[], loop=dict(start_s=secs[0]['start_s'], end_s=secs[-1]['end_s'],
                                      enabled=bool(score.get('loop'))))
    if score.get('stingers'):
        out['stingers'] = [dict(id=_slug(s.get('name') or f'stinger{i}'), at_section=s.get('section'),
                                file=s.get('file'), when=s.get('when', 'next_bar'))
                           for i, s in enumerate(score['stingers'])]
    return out


def validate(man):
    """Raise ValueError with the first thing a runtime could not play. Returns the manifest when valid."""
    if man.get('format') != FORMAT:
        raise ValueError(f"format must be {FORMAT!r}, not {man.get('format')!r}")
    if float(man.get('bpm', 0)) <= 0:
        raise ValueError('bpm must be positive')
    secs = man.get('sections') or []
    if not secs:
        raise ValueError('no sections')
    ids = [s.get('id') for s in secs]
    if len(set(ids)) != len(ids):
        raise ValueError('two sections share an id')
    for i, s in enumerate(secs):
        if not s.get('id') or 'start_s' not in s or 'end_s' not in s:
            raise ValueError(f'section {i} needs id, start_s and end_s')
        if float(s['end_s']) <= float(s['start_s']):
            raise ValueError(f"section {s['id']!r} ends before it starts")
        if i and float(s['start_s']) < float(secs[i - 1]['end_s']) - 1e-6:
            raise ValueError(f"section {s['id']!r} overlaps the one before it")
        if s.get('start_bar') is not None and s.get('end_bar') is not None and s['end_bar'] < s['start_bar']:
            raise ValueError(f"section {s['id']!r} has end_bar before start_bar")
    known = set(man.get('stems') or [])
    for layer in man.get('layers') or []:
        if not layer.get('stems'):
            raise ValueError(f"layer {layer.get('id')!r} has no stems")
        for stem in layer['stems']:
            if stem not in known:
                raise ValueError(f"layer {layer['id']!r} names stem {stem!r}, which is not in `stems`")
        curve = (layer.get('parameter') or {}).get('curve') or []
        if len(curve) < 2:
            raise ValueError(f"layer {layer['id']!r} needs a curve with at least two points")
        xs = [float(p[0]) for p in curve]
        if xs != sorted(xs) or xs[0] < 0 or xs[-1] > 1:
            raise ValueError(f"layer {layer['id']!r} curve must be sorted and inside 0..1")
    for tr in man.get('transitions') or []:
        if tr.get('from') not in ids or tr.get('to') not in ids:
            raise ValueError(f"transition {tr.get('from')!r} -> {tr.get('to')!r} names an unknown section")
    return man


def verify(project_dir, man, stems_dir=None):
    """Check every referenced stem exists and they share a sample rate; measure each loop seam."""
    import soundfile as sf
    stems_dir = stems_dir or os.path.join(project_dir, 'stems')
    out = dict(missing=[], rates={}, seams=[], flags=[])
    for stem in man.get('stems') or []:
        for ext in ('.wav', '.flac'):
            path = os.path.join(stems_dir, stem + ext)
            if os.path.exists(path):
                with sf.SoundFile(path) as f:
                    out['rates'][stem] = f.samplerate
                break
        else:
            out['missing'].append(stem)
    if out['missing']:
        out['flags'].append(f"{len(out['missing'])} referenced stem(s) are not in {stems_dir}")
    rates = set(out['rates'].values())
    if len(rates) > 1:
        out['flags'].append(f'stems disagree on sample rate: {sorted(rates)}')
    for s in man.get('sections') or []:
        if not s.get('loop'):
            continue
        for stem in man.get('stems') or []:
            path = os.path.join(stems_dir, stem + '.wav')
            if not os.path.exists(path):
                continue
            x, sr = sf.read(path, always_2d=True, dtype='float64')
            a = int(max(0, float(s['start_s']) * sr))
            b = int(min(len(x), float(s['end_s']) * sr))
            if b - a < sr // 10:
                continue
            seg = x[a:b, 0]
            n = int(min(len(seg), sr * 0.01))
            seam = 20.0 * np.log10(max(float(np.sqrt(np.mean((seg[-n:] - seg[:n]) ** 2))), 1e-12))
            out['seams'].append(dict(section=s['id'], stem=stem, seam_db=round(seam, 2)))
            if seam > -20.0:
                out['flags'].append(f"loop seam in {stem!r}/{s['id']!r} jumps {seam:.1f} dB: it will click")
    return out


def build(project_dir, out_dir=None, sheet=None, score=None):
    """Read the project's score, write out/adaptive/manifest.json and return (manifest, path)."""
    if score is None:
        cands = sorted(glob.glob(os.path.join(project_dir, 'scores', '*.json')))
        if not cands:
            raise FileNotFoundError(f'no score JSON under {project_dir}/scores')
        score = json.load(open(cands[0], encoding='utf-8'))
    stems_dir = os.path.join(project_dir, 'stems')
    stems = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(stems_dir, '*.wav')))
    if not stems:
        stems = [str(t['name']) for t in _tracks(score) if t.get('name')]
    man = validate(manifest(score, sheet, stems))
    out_dir = out_dir or os.path.join(project_dir, 'out', 'adaptive')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'manifest.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(man, f, indent=2)
    return man, path


def main(argv=None):
    ap = argparse.ArgumentParser(description='write an adaptive music package (manifest) from a project')
    ap.add_argument('project')
    ap.add_argument('--out', default=None)
    ap.add_argument('--sheet', default=None)
    ap.add_argument('--verify', action='store_true')
    a = ap.parse_args(argv)
    sheet = json.load(open(a.sheet, encoding='utf-8')) if a.sheet else None
    man, path = build(a.project, a.out, sheet)
    print(f"{path}: {len(man['sections'])} sections, {len(man['layers'])} layers, {len(man['stems'])} stems")
    if a.verify:
        v = verify(a.project, man)
        for f in v['flags']:
            print(' !', f)
        if not v['flags']:
            print('stems present, rates agree, loop seams clean')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
