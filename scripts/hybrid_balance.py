#!/usr/bin/env python3
"""hybrid_balance.py - measure how loud each layer of a hybrid is on its own, so the layer gains mean what the preset says they mean.

A hybrid sums its layers after each one has its own `gain_db`. The layers come from different sources, and the sources do not play at the
same level: a recorded SSO patch, a SoundFont program and a physical model differ by 10 to 25 dB at the same MIDI velocity (measured in
knowledgebase/sound-design/hybrid-sf2-sso-mixing.md), and the recorded one also changes level faster with velocity. A recipe that says
"SSO -2 dB, SoundFont -10 dB" therefore does not make the SoundFont ten decibels under the SSO layer. This tool renders each layer alone, at
a few pitches and velocities, through the same engine the project renders with, and says:

    layer   source  raw RMS (mean over the probes)   slope across velocities   written gain   effective level   suggested gain

    python scripts/hybrid_balance.py <hybrid name> --project <dir> [--pitches 45,57] [--velocities 45,85,115] [--json] [--apply]

Every number the measurement uses (probe velocities and pitches, note length, the level under which a note counts as not played, the
tolerance, the anchor layer) is the `hybrid_balance` section of the mix defaults (references/data/mix_defaults.json); a project overrides any
of it under `hybrid_balance` in its own mix preset (`--mix`, the `--score`'s `mix_preset`, or the project's only one). A command-line flag overrides both for one run.

The suggestion keeps the anchor layer (`anchor_layer`, else the one with the highest written `gain_db`) and moves every other layer so that its
measured gap to the anchor equals its written gap. It is a measurement of single notes, not a mix: the numbers are starting values for the
preset, and the `slope` column says where the balance will change with dynamics (a layer whose level moves 15 dB across the velocities
against 7 dB for its partner dominates at ff and recedes at pp; the fix is a velocity_scale on one of them or a different patch, not a gain).
The intended gap is the layer's `gap_db` (the gap to the anchor it wants, negative = quieter), else the written `gain_db` difference; `--apply` writes the suggested
`gain_db` AND `gap_db` into the project's own hybrid preset (never into a shipped recipe), so a second run on the output changes nothing.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _project_mix_name(project, mix=None, score=None):
    """The mix preset whose `hybrid_balance` applies: `mix`, else the score's `mix_preset`, else the project's only mix preset, else None."""
    if mix:
        return mix
    if score:
        with open(score, encoding='utf-8') as f:
            return json.load(f).get('mix_preset')
    folder = os.path.join(project or '', 'presets', 'mix')
    names = sorted(x[:-5] for x in os.listdir(folder) if x.endswith('.json')) if os.path.isdir(folder) else []
    return names[0] if len(names) == 1 else None


def settings(project=None, overrides=None, mix=None, score=None):
    """The `hybrid_balance` section: the shipped defaults, then the project's mix preset (`mix`, the score's `mix_preset`, or the project's
    only one), then `overrides` (non-None values only)."""
    import mix_context
    import mix_schema
    import presets
    if project:
        presets.add_project(project)
    name = _project_mix_name(project, mix, score)
    try:
        merged = mix_context.mix_for(name) if name else mix_schema.with_defaults(presets.mix())
    except KeyError:
        raise SystemExit(f'mix preset "{name}" not found in the project')
    cfg = dict(merged['hybrid_balance'])
    cfg.update({k: v for k, v in (overrides or {}).items() if v is not None})
    return cfg


def _rms_db(x):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12))


def _bare(name):
    name = str(name)
    return name[len('hybrid:'):] if name.startswith('hybrid:') else name


def measure(name, project=None, cfg=None):
    """{layer: {source, gain_db, raw: {velocity: dB or None}, silent_pitches}} for each layer of the hybrid, rendered alone (the layer's own
    gain, filter and delay are not applied). Also returns the probe pitches used."""
    import hybrid
    import render_natural as rn
    cfg = cfg or settings(project)
    bare = _bare(name)
    p = hybrid.preset(f'hybrid:{bare}')
    bad = hybrid.problems(p)
    if bad:
        raise SystemExit('the hybrid is not valid: ' + '; '.join(bad))
    lo, hi = (p.get('range') or cfg['fallback_range'])
    pitches = cfg.get('pitches') or [int(lo + (hi - lo) * f) for f in cfg['probe_pitch_fractions']]
    beats, gap = float(cfg['probe_beats']), float(cfg['probe_gap_beats'])
    out = {}
    for ly in p['layers']:
        raw, silent = {}, set()
        for v in cfg['probe_velocities']:
            notes = [dict(t=i * (beats + gap), d=beats, p=int(pp), v=int(v)) for i, pp in enumerate(pitches)]
            probe = dict(name='probe', instrument='hybrid:' + bare, role='melody', notes=notes)
            sub = hybrid.layer_track(probe, ly)
            if not sub['notes']:
                raw[v] = None                                   # no probe pitch falls in this layer's pitch_range
                continue
            sub['name'] = 'layer'
            score = dict(bpm=cfg['probe_bpm'], ts=[4, 4], tracks=[sub], humanize=cfg['probe_humanize'], seed=cfg['probe_seed'])
            stems, _ = rn.build_stems(score, verbose=False)
            x = np.asarray(stems['layer'])
            levels = []
            for n in sub['notes']:                              # RMS over each note's own span, so the gap between probes does not count
                a, b = int(n['t'] * rn.SR), int((n['t'] + beats) * rn.SR)
                lv = _rms_db(x[a:b])
                if lv < float(cfg['silent_db']):                # the library maps no sample here: say so, do not average it in
                    silent.add(int(n['p']))
                else:
                    levels.append(lv)
            raw[v] = float(np.mean(levels)) if levels else None
        out[ly['name']] = dict(source=ly['source'], gain_db=float(ly.get('gain_db', 0.0)), raw=raw, silent_pitches=sorted(silent),
                               gap_db=None if ly.get('gap_db') is None else float(ly['gap_db']))
    return out, pitches


def suggest(res, cfg):
    """Add `mean_raw`, `slope`, `effective`, `suggested_gain_db` and `balanced` to each layer of `measure`'s result."""
    for r in res.values():
        vals = [v for v in r['raw'].values() if v is not None]
        r['mean_raw'] = float(np.mean(vals)) if vals else None
        r['slope'] = float(max(vals) - min(vals)) if len(vals) > 1 else 0.0
        r['effective'] = None if r['mean_raw'] is None else r['mean_raw'] + r['gain_db']
    live = {k: r for k, r in res.items() if r['mean_raw'] is not None}
    if live:
        want = cfg.get('anchor_layer')
        anchor = want if want in live else max(live, key=lambda k: live[k]['gain_db'])
        tol = float(cfg['tolerance_db'])
        a = live[anchor]
        for k, r in live.items():
            # the intent is the gap to the anchor the preset states (`gap_db`, else the written gain difference); the suggestion makes the
            # measured gap equal it, so running the tool again on its own output changes nothing
            r['intent_gap_db'] = 0.0 if k == anchor else (r['gap_db'] if r.get('gap_db') is not None else round(r['gain_db'] - a['gain_db'], 1))
            r['suggested_gain_db'] = r['gain_db'] if k == anchor else round(a['gain_db'] + r['intent_gap_db'] - (r['mean_raw'] - a['mean_raw']), 1)
            r['balanced'] = abs(r['suggested_gain_db'] - r['gain_db']) <= tol
        res['_anchor'] = anchor
    return res


def report(res, pitches, cfg):
    anchor = res.get('_anchor')
    lines = [f'probe pitches {pitches}, velocities {list(cfg["probe_velocities"])}; raw = the layer alone before its gain (RMS dB over each note)', '']
    lines.append(f'{"layer":<10}{"source":<7}{"raw (mean)":>11}{"slope":>7}{"gain":>7}{"effective":>11}{"gap":>7}{"suggested":>11}')
    for k, r in res.items():
        if k.startswith('_'):
            continue
        if r['mean_raw'] is None:
            lines.append(f'{k:<10}{r["source"]:<7}   (no probe pitch in this layer\'s pitch_range, or the patch plays nothing there)')
            continue
        tag = '   <- anchor' if k == anchor else ('   balanced' if r['balanced'] else '')
        lines.append(f'{k:<10}{r["source"]:<7}{r["mean_raw"]:>11.1f}{r["slope"]:>7.1f}{r["gain_db"]:>7.1f}{r["effective"]:>11.1f}'
                     f'{r["intent_gap_db"]:>7.1f}{r["suggested_gain_db"]:>11.1f}{tag}')
    for k, r in res.items():
        if not k.startswith('_') and r.get('silent_pitches'):
            lines += ['', f'{k} ({r["source"]}) plays nothing at MIDI {r["silent_pitches"]}: the library maps no sample there. '
                          'Keep the part inside the layer\'s pitch_range, or give the layer a pitch_range that stops where the patch does.']
    live = [r for k, r in res.items() if not k.startswith('_') and r['mean_raw'] is not None]
    if len(live) > 1:
        spread = max(r['slope'] for r in live) - min(r['slope'] for r in live)
        if spread > float(cfg['slope_spread_warn_db']):
            lines += ['', f'The layers move {spread:.0f} dB apart in how much they change with velocity: the balance written here holds at one dynamic only.',
                      'Check it at the quietest and loudest velocity the part uses (--velocities); a velocity_scale on the steeper layer, '
                      'or a patch with fewer velocity layers, narrows it.']
    return '\n'.join(lines)


def apply(res, name, project):
    """Write each layer's `suggested_gain_db` into the project's own preset file for the hybrid; returns the path. Raises if there is none."""
    path = os.path.join(project, 'presets', 'hybrids', _bare(name) + '.json')
    if not os.path.isfile(path):
        raise SystemExit(f'--apply writes the project\'s own hybrid preset; {path} does not exist (scaffold it first)')
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    import hybrid
    lo, hi = hybrid.RANGES['gain_db']
    for ly in doc.get('layers', []):
        r = res.get(ly.get('name'))
        if r and r.get('suggested_gain_db') is not None:
            if not lo <= r['suggested_gain_db'] <= hi:
                raise SystemExit(f'{ly["name"]}: the balanced gain {r["suggested_gain_db"]} dB is outside {lo:g}..{hi:g}: the layers are too far apart in '
                                 'raw level for one gain to close the gap; pick a quieter source or a narrower intended gap (gap_db) and measure again')
            ly['gain_db'] = r['suggested_gain_db']
            ly['gap_db'] = r['intent_gap_db']
    doc['balance'] = dict(measured=True, anchor=res.get('_anchor'),
                          note='layer gains set by scripts/hybrid_balance.py from single-note renders of each layer alone; a starting value, not a mix')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write('\n')
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('hybrid')
    ap.add_argument('--project')
    ap.add_argument('--pitches', help='comma-separated MIDI pitches to probe (default: placed from the preset range)')
    ap.add_argument('--velocities', help='comma-separated MIDI velocities (default: hybrid_balance.probe_velocities)')
    ap.add_argument('--mix', help="the project's mix preset whose hybrid_balance section applies (default: the score's, else the only one)")
    ap.add_argument('--score', help="a score whose mix_preset names it")
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--apply', action='store_true', help="write the suggested gain_db values into the project's own hybrid preset")
    a = ap.parse_args(argv)
    cfg = settings(a.project, dict(
        pitches=[int(x) for x in a.pitches.split(',')] if a.pitches else None,
        probe_velocities=[int(x) for x in a.velocities.split(',')] if a.velocities else None), a.mix, a.score)
    res, used = measure(a.hybrid, a.project, cfg)
    res = suggest(res, cfg)
    print(json.dumps(res, indent=1) if a.json else report(res, used, cfg))
    if a.apply:
        if not a.project:
            raise SystemExit('--apply needs --project')
        print('wrote', apply(res, a.hybrid, a.project))
    return 0


if __name__ == '__main__':
    sys.exit(main())
