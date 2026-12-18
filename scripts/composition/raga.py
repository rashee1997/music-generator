# SPDX-License-Identifier: AGPL-3.0-or-later
"""raga.py - a raga as more than a scale: its way up and its way down, the notes a phrase rests on, the notes held
plain and the notes that are ornamented, and its characteristic phrases.

`theory.MODES` holds ragas as note sets, which is enough to stay in tune and not enough to sound like the raga: two
ragas with the same notes differ in the order the notes are taken, where the phrases rest and how each note is sung.
These files carry that, and the check reads a score's tune against them.

    python scripts/raga.py list
    python scripts/raga.py show mohanam
    python scripts/raga.py check <score.json> [--raga mohanam] [--track flute]
    python scripts/raga.py ornament <score.json> --track flute [--raga mohanam] [--out <score.json>]

references/data/presets/ragas/<name>.json (a project's presets/ragas/<name>.json overrides it)
    {"name", "review", "what", "melakarta", "mode" (theory.MODES name, when there is one),
     "arohanam": ["S", "R2", "G3", "P", "D2", "S'"],         # the way up; S' is the upper Sa, .N3 a lower Ni
     "avarohanam": ["S'", "D2", "P", "G3", "R2", "S"],       # the way down
     "nyasa": ["S", "G3", "P"],                              # notes a phrase can rest on
     "plain": ["S", "P"],                                    # notes held without ornament
     "gamaka": {"G3": "kampita" | "slide"},                  # kampita: a shake on the note; slide: a glide into it
     "phrases": [["G3", "P", "D2", "S'"], ...], "mood", "tamil_film_use", "source"}

Every shipped file says "review": the phrases, resting notes and ornaments need a Carnatic musician's check before a
piece leans on them as authentic. Rows: raga.notes (a note outside the raga), raga.direction (a run upward or downward
through a note that the raga's way up or way down leaves out), raga.nyasa (where phrases rest), raga.gamaka (long notes
the raga ornaments, written plain), raga.review (the file is unchecked). Advice, never a render gate.
"""
import argparse
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SHIPPED = os.path.join(HERE, '..', 'references', 'data', 'presets', 'ragas')
SWARA = {'S': 0, 'R1': 1, 'R2': 2, 'R3': 3, 'G1': 2, 'G2': 3, 'G3': 4, 'M1': 5, 'M2': 6, 'P': 7,
         'D1': 8, 'D2': 9, 'D3': 10, 'N1': 9, 'N2': 10, 'N3': 11}
# a shake, as starting values: a voice takes the per-note depth and rate (the vocal engine reads vib_cents / vib_hz);
# an instrument has one vibrato per track (its preset's `vibrato`), so on it the shake is that vibrato starting at once
KAMPITA = dict(vib_cents=60, vib_hz=6.0, vd=0.05)
SLIDE_CENTS = 120                                      # a slide into the note from just over a semitone below


def _dirs():
    out = []
    try:
        import presets
        out += [os.path.join(r, 'ragas') for r in reversed(presets.PROJECT_ROOTS)]
    except Exception:
        pass
    return out + [SHIPPED]


def library():
    lib = {}
    for d in reversed(_dirs()):
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.endswith('.json'):
                    with open(os.path.join(d, f), encoding='utf-8') as fh:
                        lib[f[:-5]] = json.load(fh)
    return lib


def swara_pc(name):
    """'G3' -> 4, "S'" -> 12, '.N3' -> -1 (semitones from Sa)."""
    s = str(name).strip()
    octv = 0
    while s.startswith('.'):
        octv -= 12
        s = s[1:]
    while s.endswith("'"):
        octv += 12
        s = s[:-1]
    if s not in SWARA:
        raise ValueError(f'unknown swara "{name}"')
    return SWARA[s] + octv


def pcs(r, key='arohanam'):
    return {swara_pc(x) % 12 for x in r.get(key) or []}


def problems(r):
    out = []
    for k in ('name', 'arohanam', 'avarohanam', 'nyasa', 'source'):
        if k not in r:
            out.append(f'missing "{k}"')
    for k in ('arohanam', 'avarohanam', 'nyasa', 'plain'):
        for x in r.get(k) or []:
            try:
                swara_pc(x)
            except ValueError as exc:
                out.append(f'{k}: {exc}')
    allowed = pcs(r) | pcs(r, 'avarohanam')
    for k in ('nyasa', 'plain'):
        for x in r.get(k) or []:
            if swara_pc(x) % 12 not in allowed:
                out.append(f'{k}: {x} is not in the raga')
    for x, kind in (r.get('gamaka') or {}).items():
        if kind not in ('kampita', 'slide'):
            out.append(f'gamaka.{x}: kampita or slide')
    for i, ph in enumerate(r.get('phrases') or []):
        for x in ph:
            if swara_pc(x) % 12 not in allowed:
                out.append(f'phrases[{i}]: {x} is not in the raga')
    return out


def for_score(score, name=None):
    """The raga file a score uses: --raga, the score's `raga`, or its mode `raga_<name>`."""
    lib = library()
    name = name or score.get('raga') or str(score.get('mode') or '')
    name = name[5:] if name.startswith('raga_') else name
    return lib.get(name)


def _tonic(score):
    import theory
    return theory.NOTE_PC[score.get('key') or 'C']


def _lead(score, track=None):
    import roles
    tracks = [t for t in score.get('tracks') or [] if isinstance(t, dict)]
    if track:
        tracks = [t for t in tracks if t.get('name') == track]
    else:
        tracks = [t for t in tracks if roles.family(roles.canonical(t.get('role') or '', default='chord')) == 'figure']
    tracks = [t for t in tracks if any(isinstance(n.get('p'), (int, float)) for n in t.get('notes') or [])]
    return max(tracks, key=lambda t: len(t.get('notes') or [])) if tracks else None


def _line(tr):
    ns = sorted((n for n in tr.get('notes') or [] if isinstance(n.get('p'), (int, float))), key=lambda n: (n['t'], -n['p']))
    out, last = [], None
    for n in ns:
        if last is None or abs(n['t'] - last) > 1e-6:
            out.append(n)
            last = n['t']
    return out


def check(score, r, track=None):
    """[(level, name, detail)] for the tune against the raga."""
    rows = []
    if str(r.get('review') or '').strip():
        rows.append(('INFO', 'raga.review', f'{r["name"]}: {r["review"]}'))
    tr = _lead(score, track)
    if tr is None:
        return rows + [('INFO', 'raga.notes', 'no tune part with notes')]
    tonic = _tonic(score)
    line = _line(tr)
    up, down = pcs(r, 'arohanam'), pcs(r, 'avarohanam')
    rel = [(n, (int(n['p']) - tonic) % 12) for n in line]
    outside = [n for n, pc in rel if pc not in up | down]
    if outside:
        where = ', '.join(f'beat {n["t"]:g}' for n in outside[:5])
        rows.append(('WARN', 'raga.notes', f'"{tr.get("name")}": {len(outside)} note(s) outside {r["name"]} ({where})'))
    else:
        rows.append(('PASS', 'raga.notes', f'"{tr.get("name")}": every note is in {r["name"]}'))
    wrong = []
    for (a, _), (b, pc), (c, _) in zip(rel, rel[1:], rel[2:]):
        if a['p'] < b['p'] < c['p'] and pc not in up:
            wrong.append((b, 'up'))
        elif a['p'] > b['p'] > c['p'] and pc not in down:
            wrong.append((b, 'down'))
    if wrong:
        rows.append(('WARN', 'raga.direction', f'{len(wrong)} note(s) taken on a run {wrong[0][1]} that the raga\'s way '
                     f'{wrong[0][1]} leaves out (first at beat {wrong[0][0]["t"]:g})'))
    ends = [a for a, b in zip(line, line[1:]) if b['t'] - (a['t'] + a.get('d', 0)) >= 0.99 or a.get('d', 0) >= 2] + line[-1:]
    nyasa = {swara_pc(x) % 12 for x in r.get('nyasa') or []}
    if ends:
        share = sum(((int(n['p']) - tonic) % 12) in nyasa for n in ends) / len(ends)
        rows.append(('PASS' if share >= 0.5 else 'WARN', 'raga.nyasa',
                     f'{share:.0%} of {len(ends)} phrase endings rest on the raga\'s resting notes ({", ".join(r.get("nyasa") or [])})'))
    orn = {swara_pc(x) % 12 for x in r.get('gamaka') or {}}
    bare = [n for n, pc in rel if pc in orn and n.get('d', 0) >= 1 and not any(k in n for k in ('gl', 'vib_cents', 'art'))]
    if bare:
        rows.append(('INFO', 'raga.gamaka', f'{len(bare)} long note(s) on notes {r["name"]} ornaments are written plain: '
                     '`raga.py ornament` adds the raga\'s slides and shakes (starting values, to be checked by ear)'))
    return rows


def ornament(notes, r, tonic_pc):
    """The raga's gamaka on a tune: a slide into notes marked slide, a shake on long notes marked kampita (a vibrato for
    an instrument, and for a singer `orn: kampita` reaching the raga's next note up); Sa, Pa and the plain notes are left
    alone. Returns new notes."""
    kinds = {swara_pc(x) % 12: k for x, k in (r.get('gamaka') or {}).items()}
    plain = {swara_pc(x) % 12 for x in r.get('plain') or []}
    scale = {q % 12 for q in pcs(r) | pcs(r, 'avarohanam')}
    out, prev = [], None
    for n in sorted(notes, key=lambda n: n.get('t', 0)):
        n2 = copy.deepcopy(n)
        if isinstance(n2.get('p'), (int, float)):
            pc = (int(n2['p']) - tonic_pc) % 12
            kind = kinds.get(pc)
            if pc not in plain and kind == 'slide' and 'gl' not in n2 and n2.get('d', 0) >= 0.25:
                below = prev is None or prev <= n2['p']
                n2['gl'] = -SLIDE_CENTS if below else SLIDE_CENTS
            elif pc not in plain and kind == 'kampita' and n2.get('d', 0) >= 1 and 'vib_cents' not in n2:
                n2.update(KAMPITA)                         # an instrument shakes with these; a singer reads orn
                above = [q for q in sorted(scale) if q > pc] or [min(scale) + 12]
                n2['orn'] = {'name': 'kampita', 'cents': 100 * (above[0] - pc)}   # to the raga's next note up
            prev = n2['p']
        out.append(n2)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    p = sub.add_parser('show')
    p.add_argument('name')
    for name in ('check', 'ornament'):
        p = sub.add_parser(name)
        p.add_argument('score')
        p.add_argument('--raga')
        p.add_argument('--track', required=name == 'ornament')
        if name == 'ornament':
            p.add_argument('--out')
    a = ap.parse_args(argv)
    lib = library()
    if a.cmd == 'list':
        for k, r in sorted(lib.items()):
            flag = '  (needs a musician\'s check)' if r.get('review') else ''
            print(f'{k:20} {r.get("mood", "")}{flag}')
        return 0
    if a.cmd == 'show':
        r = lib.get(a.name)
        if not r:
            print(f'no raga "{a.name}" (raga.py list)', file=sys.stderr)
            return 1
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    r = for_score(score, a.raga)
    if not r:
        print('no raga: pass --raga, or give the score "raga" or a mode raga_<name> with a file in presets/ragas', file=sys.stderr)
        return 1
    if a.cmd == 'check':
        for lvl, name, detail in check(score, r, a.track):
            print(f'{lvl:4}  {name:16} {detail}')
        return 0
    tr = next((t for t in score.get('tracks') or [] if t.get('name') == a.track), None)
    if tr is None:
        print(f'no track "{a.track}"', file=sys.stderr)
        return 1
    tr['notes'] = ornament(tr.get('notes') or [], r, _tonic(score))
    out = a.out or a.score
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=2)
    print(f'ornamented "{a.track}" with {r["name"]}\'s gamaka -> {out} (starting values; listen and adjust)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
