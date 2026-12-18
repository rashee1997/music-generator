# SPDX-License-Identifier: AGPL-3.0-or-later
"""music_critique.py - does the music work as music: the questions a composer asks of a draft, read from the score.

The gates catch faults (clipping, masking, a note out of range). A piece can pass every one of them and still be dull:
a tune that never comes back, comes back the same every time, peaks on its first note, ends its phrases in mid-air,
over a bass that sits on one note while every section plays the same bars. These rows ask those questions. They are
advice, never a gate: a piece may break any of them on purpose, and the composer brief says so.

    python scripts/music_critique.py <score.json> [--json]

Rows (all INFO, WARN or PASS; nothing here FAILs a render)
    critique.hook       the opening idea of the tune comes back (at the same or another pitch), and not always the same
    critique.peak       the tune's highest note is reached once or twice, between half-way and near the end
    critique.cadence    phrases come to rest on a steady note of the key (the 1st, 3rd or 5th)
    critique.bass       the bass moves: not most of its notes repeating the one before
    critique.sections   each section changes something from the one before (notes, register or who plays)
    critique.ending     the tune or the bass ends on the home note (an open ending is fine when the plan asks for it)

The limits are data: references/data/presets/composition/composition.json, block `critique`. The rows are starting
points from common melody-writing practice (references/scoring/melody-writing.md), not measured limits.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def config():
    import engine_data
    return engine_data.block('composition', 'critique')


def _notes(tr):
    # pitched notes only: a drum part names its hits ("dum", "manjira") in p
    ok = lambda n: isinstance(n, dict) and isinstance(n.get('p'), (int, float)) and isinstance(n.get('t'), (int, float))   # noqa: E731
    return sorted((n for n in tr.get('notes') or [] if ok(n)), key=lambda n: (n['t'], -n['p']))


def _tracks(score, family=None, role=None):
    import roles
    out = []
    for tr in score.get('tracks') or []:
        if roles.is_sound_effect(tr):
            continue
        r = roles.canonical(tr.get('role') or '', default='chord')
        if (family and roles.family(r) == family) or (role and r == role):
            out.append(tr)
    return out


def _lead(score):
    figs = [t for t in _tracks(score, family='figure') if _notes(t)]
    return max(figs, key=lambda t: len(_notes(t))) if figs else None


def _top_line(notes):
    """One note per onset: the highest (a melody written in chords is read by its top voice)."""
    line, last_t = [], None
    for n in notes:
        if last_t is not None and abs(n['t'] - last_t) < 1e-6:
            continue
        line.append(n)
        last_t = n['t']
    return line


def _degree(score, p):
    """1-based scale degree of a pitch in the score's key, or None when it is outside the scale (or the key is unknown)."""
    try:
        import theory
        k = theory.Key(score.get('key') or 'C', score.get('mode') or 'major')
        off = (int(p) - k.tpc) % 12
        scale = [int(s) % 12 for s in k.scale]
        return scale.index(off) + 1 if off in scale else None
    except Exception:
        return None


def _length(score):
    end = 0.0
    for tr in score.get('tracks') or []:
        for n in tr.get('notes') or []:
            if isinstance(n, dict) and 't' in n:
                end = max(end, float(n['t']) + float(n.get('d', 0)))
    return end


def hook_rows(score, line, bar_beats):
    name = 'critique.hook'
    if len(line) < 4:
        return [('INFO', name, 'the tune has fewer than four notes; nothing to compare')]
    start = line[0]['t']
    cell = [n for n in line if n['t'] < start + 2 * bar_beats][:8]
    if len(cell) < 3:
        cell = line[:4]
    shape = [b['p'] - a['p'] for a, b in zip(cell, cell[1:])]
    k = len(cell)
    returns, exact = [], 0
    i = k
    while i + k <= len(line):
        win = line[i:i + k]
        if [b['p'] - a['p'] for a, b in zip(win, win[1:])] == shape:
            returns.append(win[0])
            exact += win[0]['p'] == cell[0]['p'] and [n['d'] for n in win] == [n['d'] for n in cell]
            i += k
        else:
            i += 1
    if not returns:
        return [('WARN', name, f'the opening idea ({k} notes from beat {start:g}) never comes back: a tune a listener can '
                 'hum returns to its idea, changed or not (references/scoring/melody-writing.md)')]
    where = ', '.join(f'beat {n["t"]:g}' for n in returns[:6])
    if exact == len(returns) and len(returns) >= 2:
        return [('WARN', name, f'the opening idea returns {len(returns)} times ({where}), every time the same: change one '
                 'return (higher, longer, a new ending) so it develops')]
    return [('PASS', name, f'the opening idea returns {len(returns)} time(s) ({where}); {len(returns) - exact} of them changed')]


def peak_rows(score, line, total, cfg):
    name = 'critique.peak'
    if not line or total <= 0:
        return []
    top = max(n['p'] for n in line)
    hits = [n for n in line if n['p'] == top]
    where = hits[0]['t'] / total
    lo, hi = cfg.get('peak_window', [0.5, 0.85])
    rows = []
    if len(hits) > 3:
        rows.append(('WARN', name, f'the highest note is played {len(hits)} times: a peak heard often stops being a peak; '
                     'keep it for one or two moments'))
    if not lo <= where <= hi:
        rows.append(('WARN', name, f'the tune first reaches its highest note {where:.0%} of the way through; most tunes '
                     f'save it for between {lo:.0%} and {hi:.0%} (a peak on purpose elsewhere belongs in the brief)'))
    return rows or [('PASS', name, f'the highest note comes {len(hits)} time(s), first at {where:.0%} of the piece')]


def cadence_rows(score, line, cfg):
    name = 'critique.cadence'
    ends = []
    for a, b in zip(line, line[1:]):
        if b['t'] - (a['t'] + a.get('d', 0)) >= 0.99 or a.get('d', 0) >= 2:
            ends.append(a)
    if line:
        ends.append(line[-1])
    degs = [_degree(score, n['p']) for n in ends]
    known = [d for d in degs if d is not None]
    if len(known) < 2:
        return [('INFO', name, 'too few phrase endings in the key to read')]
    stable = set(cfg.get('stable_degrees', [1, 3, 5]))
    share = sum(d in stable for d in known) / len(known)
    if share < 0.5:
        return [('WARN', name, f'{share:.0%} of the tune\'s {len(known)} phrase endings rest on a steady note (the 1st, 3rd or '
                 '5th of the key): phrases that never settle sound unfinished; end some of them at home')]
    return [('PASS', name, f'{share:.0%} of {len(known)} phrase endings rest on a steady note')]


def bass_rows(score, cfg):
    name = 'critique.bass'
    bass = [t for t in _tracks(score, role='bass') if _notes(t)]
    if not bass:
        return [('INFO', name, 'no bass part')]
    line = _top_line(sorted(_notes(bass[0]), key=lambda n: (n['t'], n['p'])))
    if len(line) < 4:
        return [('INFO', name, 'the bass has fewer than four notes')]
    same = sum(b['p'] == a['p'] for a, b in zip(line, line[1:])) / (len(line) - 1)
    lim = cfg.get('max_bass_repeat_share', 0.6)
    if same > lim:
        return [('WARN', name, f'"{bass[0].get("name")}": {same:.0%} of its notes repeat the one before: a bass that '
                 'moves (to the next chord\'s root, by step, against the tune) carries the harmony forward; a held '
                 'pedal on purpose belongs in the brief')]
    return [('PASS', name, f'"{bass[0].get("name")}": {same:.0%} of its notes repeat the one before')]


def section_rows(score, cfg):
    name = 'critique.sections'
    secs = ((score.get('plan') or {}).get('sections') or [])
    bpm = float(score.get('bpm') or 0)
    if len(secs) < 2 or bpm <= 0:
        return [('INFO', name, 'no sections in the score\'s plan to compare')]
    import roles
    keep = [t for t in score.get('tracks') or [] if not roles.is_sound_effect(t)
            and roles.family(roles.canonical(t.get('role') or '', default='chord')) != 'colour']
    beat = 60.0 / bpm
    def content(sec):
        a, b = float(sec.get('start_s', 0)) / beat, float(sec.get('end_s', 0)) / beat
        return {(t.get('name'), int(n['p']), round((n['t'] - a) % 16, 2)) for t in keep for n in _notes(t) if a <= n['t'] < b}
    rows, need = [], cfg.get('min_section_change', 0.25)
    for prev, cur in zip(secs, secs[1:]):
        x, y = content(prev), content(cur)
        if not x or not y:
            continue
        same = len(x & y) / len(x | y)
        players_same = {p for p, _, _ in x} == {p for p, _, _ in y}
        if 1 - same < need and players_same:
            rows.append(('WARN', name, f'"{cur.get("name")}" keeps {same:.0%} of "{prev.get("name")}"\'s notes with the same '
                         'players: change what the section does (the register, who plays the tune, the rhythm, a new chord)'))
    return rows or [('PASS', name, f'each of the {len(secs)} sections changes something from the one before')]


def ending_rows(score, line):
    name = 'critique.ending'
    bass = [t for t in _tracks(score, role='bass') if _notes(t)]
    last = [line[-1]['p']] if line else []
    if bass:
        last.append(_notes(bass[0])[-1]['p'])
    degs = [_degree(score, p) for p in last]
    if 1 in degs:
        return [('PASS', name, 'the piece ends on the home note')]
    if not any(d is not None for d in degs):
        return [('INFO', name, 'the last notes are outside the key, or the key is unknown')]
    return [('INFO', name, 'neither the tune nor the bass ends on the home note: an open ending; fine when the plan asks for one')]


def critique(score, cfg=None):
    """[(level, name, detail)]"""
    cfg = cfg or config()
    import meter
    try:
        bar_beats = float(meter.median_bar(score))
    except Exception:
        bar_beats = 4.0
    lead = _lead(score)
    rows = []
    if lead is None:
        rows.append(('INFO', 'critique.hook', 'no tune part (role melody, lead or vocal) with notes'))
        line = []
    else:
        line = _top_line(_notes(lead))
        rows += hook_rows(score, line, bar_beats)
        rows += peak_rows(score, line, _length(score), cfg)
        rows += cadence_rows(score, line, cfg)
    rows += bass_rows(score, cfg)
    rows += section_rows(score, cfg)
    rows += ending_rows(score, line)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('score')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    rows = critique(score)
    if a.json:
        print(json.dumps([dict(level=l, name=n, detail=d) for l, n, d in rows], indent=2))
    else:
        for l, n, d in rows:
            print(f'{l:4}  {n:18} {d}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
