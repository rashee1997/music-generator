#!/usr/bin/env python3
# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""expressive_metrics.py - does a part read as a human performance or as quantised MIDI? GigaMIDI's three detectors.

    python scripts/expressive_metrics.py midi  <file.mid> [--json]
    python scripts/expressive_metrics.py score <score.json> [--project <dir>] [--tpq 480] [--json]
    python scripts/expressive_metrics.py audio <file.wav> --bpm <bpm> [--tpq 480] [--json]

The method is the one of Lee, Ens, Adkins, Sarmento, Barthet & Pasquier, "The GigaMIDI Dataset with Features for
Expressive Music Performance Detection", TISMIR 8(1), 2025, doi:10.5334/tismir.203, written here from the paper's
description (the dataset is CC BY-NC 4.0 and the repository states no clear licence for its code: nothing of either is
copied into this project, only the method and the published thresholds, cited in
references/data/expressive_detection.json). Per track, on onsets in ticks of a fixed tempo:

  NOMML  note onset median metric level. Each onset gets the coarsest grid it lies on exactly: duple levels 0, 2 .. 10
         (a period of tpq / 2^i, quarter to 32nd), triplet levels 1, 3 .. 11 (2 tpq / (3 2^i)), or 12 when it lies on
         none. The track's value is the median level (truncated to an integer). 12 means most onsets are off every grid
         a sequencer writes: an expressive performance.
  DNVR   distinct note velocity ratio: distinct velocities / 127, in percent.
  DNODR  distinct note onset deviation ratio: distinct onset positions inside the beat (tick mod tpq) / tpq, in
         percent. A sequenced 16th-note part has at most 4 such positions; a played one has dozens.

The three modes measure what the engine makes:
  midi   any MIDI file (a performance, a reference, an exported take).
  score  each played part of a score twice: as written (the score's beats) and as the humanize engine performs it
         (scripts/humanize_report.events_of, the same call the report uses), converted to ticks at the score's written
         tempo - the way a performance is written to a MIDI file, so rubato and drift show as off-grid onsets.
  audio  a rendered stem or an instrument-designer take: onsets found in the audio (librosa, backtracked to the
         energy minimum, at the hop resolution reported). Audio has no velocity, so DNVR is not given; NOMML and DNODR
         then measure the instrument and the performance together (an instrument's slow attack moves the onset too).

Advisory: it measures, it never edits a score or a preset, and it is not a gate row. The thresholds are the paper's
(logistic regression on 361 + 361 hand-labelled tracks); read a verdict as "the paper's detector would call this
expressive", not as "this sounds human".
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DATA = os.path.join(HERE, '..', 'references', 'data', 'expressive_detection.json')
MAX_DEPTH = 6                                   # duple and triplet grids down to the 32nd: levels 0..11, 12 = off grid
DEFAULT_TPQ = 480


def thresholds():
    with open(DATA, encoding='utf-8') as fh:
        return json.load(fh)


# ------------------------------------------------------------------------------------------------ the three metrics
def _on(tick, period, tol):
    r = tick % period
    return min(r, period - r) <= tol + 1e-9


def metric_level(tick, tpq, max_depth=MAX_DEPTH, tol=0.0):
    """The coarsest metric level an onset lies on (0 = on the beat ... 11 = 32nd triplet), 2 * max_depth if none.
    Duple grids are tried before triplet ones, the order of the paper. `tol` (ticks) is 0 for MIDI, as in the paper:
    an onset is on a grid only exactly. Audio onsets are found at a hop's resolution, so there it is half a hop."""
    tick, tpq = int(tick), int(tpq)
    for i in range(max_depth):
        if _on(tick, tpq / 2 ** i, tol):
            return 2 * i
    for i in range(max_depth):
        if _on(tick, 2 * tpq / (3 * 2 ** i), tol):
            return 2 * i + 1
    return 2 * max_depth


def nomml(ticks, tpq, tol=0.0):
    """Median metric level of a track's onsets (every note counts, a chord's notes each once), truncated."""
    if not len(ticks):
        return None
    return int(np.median([metric_level(t, tpq, tol=tol) for t in ticks]))


def dnvr(velocities):
    """Distinct velocities over the 127 a MIDI note can carry, in percent."""
    v = [int(x) for x in velocities if x is not None]
    return round(100.0 * len(set(v)) / 127.0, 3) if v else None


def dnodr(ticks, tpq, step=1):
    """Distinct onset positions inside the beat over the tpq positions the beat has, in percent. With `step` > 1 (audio:
    positions told apart only to a hop) the positions are counted in bins of `step` ticks, so it is a lower bound."""
    if not len(ticks):
        return None
    step = max(1, int(step))
    return round(100.0 * len({(int(t) % int(tpq)) // step for t in ticks}) / float(tpq), 3)


def measure(ticks, velocities, tpq, name='', drum=False, tol=0.0):
    """All three for one track, with the verdict of each against the paper's thresholds. `tol` > 0 only for audio."""
    th = thresholds()['thresholds']
    ticks = [int(round(t)) for t in ticks]
    out = dict(name=name, notes=len(ticks), tpq=int(tpq), drum=bool(drum),
               nomml=nomml(ticks, tpq, tol), dnvr=dnvr(velocities) if velocities is not None else None,
               dnodr=dnodr(ticks, tpq, step=max(1, int(round(2 * tol)))),
               distinct_velocities=len(set(int(v) for v in velocities)) if velocities is not None else None,
               distinct_onsets=len({t % int(tpq) for t in ticks}))
    out['expressive'] = {
        'nomml': None if out['nomml'] is None else out['nomml'] >= th['nomml']['level'],
        'dnvr': None if out['dnvr'] is None else out['dnvr'] >= th['dnvr']['percent'],
        'dnodr': None if out['dnodr'] is None else out['dnodr'] >= th['dnodr']['percent'],
    }
    if len(ticks) < thresholds()['few_notes']:
        out['note'] = f'only {len(ticks)} notes: a ratio over so few onsets says little'
    return out


# ------------------------------------------------------------------------------------------------ sources
def from_midi(path):
    """[(name, ticks, velocities, drum)] per track and channel of a MIDI file, and its tpq."""
    import mido
    mf = mido.MidiFile(path)
    tracks = []
    for i, tr in enumerate(mf.tracks):
        t, by_ch, name = 0, {}, tr.name or f'track{i}'
        for msg in tr:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                by_ch.setdefault(msg.channel, ([], []))
                by_ch[msg.channel][0].append(t)
                by_ch[msg.channel][1].append(msg.velocity)
        for ch, (ticks, vel) in sorted(by_ch.items()):
            label = name if len(by_ch) == 1 else f'{name}/ch{ch + 1}'
            tracks.append((label, ticks, vel, ch == 9))
    return tracks, mf.ticks_per_beat


def _bpm(score):
    b = score.get('bpm', 96)
    return float(b[0] if isinstance(b, list) else b)


def from_score(score, tpq=DEFAULT_TPQ):
    """{name: {'written': (ticks, vel, drum), 'performed': (ticks, vel, drum)}} for each played part of a score.
    Written: the score's beats on the grid. Performed: the humanize engine's events, in seconds, written to ticks at the
    score's tempo as a MIDI file of the performance would be."""
    import humanize as hz
    import humanize_report as hr
    import roles
    import gate_clock
    tm = gate_clock.render_tempo_map(score)
    performed = hr.events_of(score, tm)
    beat_s = 60.0 / _bpm(score)
    t0 = float(np.atleast_1d(tm.sec([0.0]))[0])
    out = {}
    for i, tr in enumerate(score.get('tracks', []) or []):
        name = tr.get('name', f'track{i}')
        if name not in performed:
            continue
        drum = roles.canonical(tr.get('role') or 'chord') == 'drum' if tr.get('role') else False
        notes = [n for n in tr.get('notes', []) if 'p' in n and 't' in n]
        written = ([round(float(n['t']) * tpq) for n in notes], [_vel127(n.get('v', 0.8)) for n in notes], drum)
        ev = performed[name]
        perf = ([round((float(e['t']) - t0) / beat_s * tpq) for e in ev], [_vel127(e['v']) for e in ev], drum)
        out[name] = {'written': written, 'performed': perf}
    return out


def _vel127(v):
    """A score or event velocity as the MIDI 1..127 a file would hold (scores write 0..1 or 1..127)."""
    v = float(v)
    return int(np.clip(round(v * 127.0 if v <= 1.0 else v), 1, 127))


def from_audio(path, bpm, tpq=DEFAULT_TPQ, hop=128, offset='first'):
    """Onset ticks found in a rendered file, the resolution they were found at (ms), and the offset removed (s).

    A render starts its first note a little after 0 (the attack, a layer's delay, the file's lead-in), and that constant
    would put every onset off the grid. `offset='first'` (default) puts the first onset on beat 1, which is right when
    the audio starts with a note on the downbeat (an audition, a stem from bar 1); a number is the downbeat in seconds."""
    import soundfile as sf
    y, sr = sf.read(path, always_2d=True)
    return onsets_of(y, sr, bpm, tpq, hop, offset)


def onsets_of(y, sr, bpm, tpq=DEFAULT_TPQ, hop=128, offset='first'):
    """from_audio on samples in memory (an audition the engine just rendered)."""
    import librosa
    y = np.asarray(y, np.float32)
    y = y.mean(axis=1) if y.ndim > 1 else y
    on = librosa.onset.onset_detect(y=y, sr=sr, hop_length=hop, backtrack=True, units='time')
    t0 = (float(on[0]) if len(on) else 0.0) if offset == 'first' else float(offset)
    beat_s = 60.0 / float(bpm)
    return [round((float(t) - t0) / beat_s * tpq) for t in on if t >= t0 - 1e-6], 1000.0 * hop / sr, t0


# ------------------------------------------------------------------------------------------------ report
def _row(m, label=''):
    def f(v, d=1):
        return '-' if v is None else (f'{v:.{d}f}' if isinstance(v, float) else str(v))
    e = m['expressive']
    mark = lambda k: '' if e[k] is None else ('*' if e[k] else ' ')     # noqa: E731
    return (f'  {(label or m["name"])[:30]:30s} {m["notes"]:6d} {f(m["nomml"]):>5s}{mark("nomml")} '
            f'{f(m["dnvr"]):>6s}{mark("dnvr")} {f(m["dnodr"]):>6s}{mark("dnodr")}{"  drum" if m["drum"] else ""}'
            f'{"  (" + m["note"] + ")" if m.get("note") else ""}')


def _head():
    th = thresholds()['thresholds']
    return (f'  {"part":30s} {"notes":>6s} {"NOMML":>6s} {"DNVR%":>7s} {"DNODR%":>7s}\n'
            f'  * = expressive by the paper\'s threshold (NOMML >= {th["nomml"]["level"]}, DNVR >= {th["dnvr"]["percent"]} %, '
            f'DNODR >= {th["dnodr"]["percent"]} %)')


def measure_audio(y, sr, bpm, tpq=DEFAULT_TPQ, name='audio', offset='first'):
    """The audio mode on samples: NOMML and DNODR of the onsets found, with the resolution and the downbeat used."""
    ticks, res_ms, t0 = onsets_of(y, sr, bpm, tpq, offset=offset)
    tol = res_ms / 2000.0 / (60.0 / bpm) * tpq
    m = measure(ticks, None, tpq, name, tol=tol)
    m.update(onset_resolution_ms=round(res_ms, 2), downbeat_s=round(t0, 4), tolerance_ticks=round(tol, 2))
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='mode', required=True)
    a = sub.add_parser('midi', help='a MIDI file')
    a.add_argument('path')
    a = sub.add_parser('score', help='a score: as written and as the humanize engine performs it')
    a.add_argument('path')
    a.add_argument('--project', help='the project dir, so its presets resolve (default: the score\'s project)')
    a.add_argument('--tpq', type=int, default=DEFAULT_TPQ)
    a = sub.add_parser('audio', help='a rendered stem or a designer take (onsets from the audio)')
    a.add_argument('path')
    a.add_argument('--bpm', type=float, required=True, help='the tempo the audio was played at')
    a.add_argument('--offset', default='first', help='the downbeat in seconds, or "first" (the first onset; default)')
    a.add_argument('--tpq', type=int, default=DEFAULT_TPQ)
    for p in sub.choices.values():
        p.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)

    if args.mode == 'midi':
        tracks, tpq = from_midi(args.path)
        res = dict(source=args.path, mode='midi', tracks=[measure(t, v, tpq, n, d) for n, t, v, d in tracks if t])
    elif args.mode == 'score':
        with open(args.path, encoding='utf-8') as fh:
            score = json.load(fh)
        proj = args.project or os.path.dirname(os.path.dirname(os.path.abspath(args.path)))
        if os.path.isdir(os.path.join(proj, 'presets')):
            import presets
            presets.add_project(proj)
        parts = from_score(score, args.tpq)
        res = dict(source=args.path, mode='score', tpq=args.tpq, bpm=_bpm(score), parts={
            n: {k: measure(*v[:2], args.tpq, n, v[2]) for k, v in p.items()} for n, p in parts.items()})
    else:
        ticks, res_ms, t0 = from_audio(args.path, args.bpm, args.tpq, offset=args.offset)
        tol = res_ms / 2000.0 / (60.0 / args.bpm) * args.tpq            # half a hop, in ticks
        m = measure(ticks, None, args.tpq, os.path.basename(args.path), tol=tol)
        res = dict(source=args.path, mode='audio', bpm=args.bpm, onset_resolution_ms=round(res_ms, 2),
                   downbeat_s=round(t0, 4), tolerance_ticks=round(tol, 2), tracks=[m])

    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(f'expressive metrics (GigaMIDI, Lee et al. 2025): {args.path}')
    print(_head())
    if args.mode == 'score':
        print(f'  written = the score\'s grid; performed = the humanize engine at {res["bpm"]:g} bpm, {res["tpq"]} tpq')
        for n, p in res['parts'].items():
            print(_row(p['written'], f'{n} written'))
            print(_row(p['performed'], f'{n} performed'))
    else:
        if args.mode == 'audio':
            print(f'  onsets from the audio at {res["onset_resolution_ms"]} ms resolution (grid tolerance {res["tolerance_ticks"]} ticks, '
                  f'downbeat {res["downbeat_s"]} s); no velocity in audio; DNODR is a lower bound')
        for m in res['tracks']:
            print(_row(m))
    print('  advisory: the paper\'s detector, not a gate row and not a listening test.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
