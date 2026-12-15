"""comping.py - take lanes and comping: keep every take of a part, and play the best bits of each.

The way Cubase lanes and Logic take folders work. A part keeps its takes beside its notes, and a comp says which take
plays where:

    {"name": "Lead", "instrument": "audio:lead_vox",
     "takes": [{"name": "Take 1", "notes": [...]},          # each take: the same notes (or clips) a part holds
               {"name": "Take 2", "notes": [...]}],
     "comp_regions": [{"from": 0, "to": 8, "take": 1},      # beats; take numbers start at 0
                      {"from": 8, "to": 16, "take": 0, "xfade_s": 0.02}]}

- When a part has `takes` and `comp_regions`, the render plays the comp; the part's `notes` are the comp written out (the
  page and the control API write them on every comp edit, so a reader of `notes` sees what plays).
- A note part takes the notes that start inside a region. A recorded part (`audio:` or `voice:`) cuts its clips at
  the region's edges without moving their sound (clip_layers.split), and crossfades the join: the outgoing clip runs
  its region's `xfade_s` / 2 past the edge and fades out, the incoming one starts as early and fades in (`xfade_s` 0.01 s by
  default, 0 for none). The `comp.seam` gate row measures the join.
- A region can also be written `[from, to, take]` (the older form, 0.01 s crossfade). The key is not `comp`, which a
  part already uses for its compressor.
- `takes` without `comp_regions` are kept alternatives: the part plays its `notes` as before.
"""
import copy

XFADE_S = 0.01
MAX_TAKES = 64


def compile_comp(takes, comp_regions):
    """Assemble one composite note list from `takes` (`[[note, ...], ...]`) and `comp_regions` (`[[start_b, end_b, take_idx], ...]`)."""
    if not takes or not comp_regions:
        return []
    out = []
    for reg in sorted(comp_regions, key=lambda r: float(r[0])):
        s_b, e_b, tidx = float(reg[0]), float(reg[1]), int(reg[2])
        if tidx < 0 or tidx >= len(takes) or e_b <= s_b:
            continue
        for n in takes[tidx]:
            nt = float(n['t'])
            nd = float(n.get('d', 0.5))
            if nt >= s_b - 1e-6 and nt < e_b - 1e-6:
                clipped_d = min(nd, e_b - nt)
                if clipped_d > 1e-4:
                    out.append(dict(n, t=round(nt, 4), d=round(clipped_d, 4)))
    out.sort(key=lambda x: float(x['t']))
    return out


def _row(r):
    if isinstance(r, dict):
        return {'from': float(r['from']), 'to': float(r['to']), 'take': int(r['take']),
                'xfade_s': float(r.get('xfade_s', XFADE_S)), '_keys': list(r)}
    return {'from': float(r[0]), 'to': float(r[1]), 'take': int(r[2]), 'xfade_s': XFADE_S, '_keys': []}


def regions(tr):
    """The part's comp as [{from, to, take, xfade_s}] in time order ([] without one)."""
    rows = []
    for r in tr.get('comp_regions') or []:
        row = _row(r)
        row.pop('_keys')
        rows.append(row)
    return sorted(rows, key=lambda r: r['from'])


def take_notes(tr):
    """Each take's notes, as lists."""
    return [list((t or {}).get('notes') or []) if isinstance(t, dict) else list(t or []) for t in (tr.get('takes') or [])]


def problems(tr, where=None):
    """What is wrong with a part's takes and comp (empty = good)."""
    where = where or str(tr.get('name') or tr.get('instrument') or 'track')
    takes = tr.get('takes')
    out = []
    if takes is not None:
        if not isinstance(takes, list) or len(takes) > MAX_TAKES:
            return [f'{where}.takes: a list of at most {MAX_TAKES} takes']
        for i, t in enumerate(takes):
            if not isinstance(t, dict) or not isinstance(t.get('notes'), list):
                out.append(f'{where}.takes[{i}]: {{"name": ..., "notes": [...]}}')
    comp = tr.get('comp_regions')
    if comp is not None:
        if not isinstance(comp, list):
            return out + [f'{where}.comp_regions: a list of {{"from", "to", "take"}} regions']
        n_takes = len(takes or [])
        if comp and not n_takes:
            out.append(f'{where}.comp_regions: the part has no takes to comp from')
        last = None
        try:
            for i, r in enumerate(sorted((_row(x) for x in comp), key=lambda r: r['from'])):
                a, b, k = r['from'], r['to'], r['take']
                if not b > a >= 0:
                    out.append(f'{where}.comp_regions[{i}]: 0 <= from < to')
                if n_takes and not 0 <= k < n_takes:
                    out.append(f'{where}.comp_regions[{i}]: take {k} is not one of the {n_takes} takes (0..{n_takes - 1})')
                if last is not None and a < last - 1e-6:
                    out.append(f'{where}.comp_regions[{i}]: starts at {a:g}, inside the region before (to {last:g})')
                if not 0.0 <= r['xfade_s'] <= 0.5:
                    out.append(f'{where}.comp_regions[{i}]: xfade_s is 0..0.5')
                bad = [key for key in r['_keys'] if key not in ('from', 'to', 'take', 'xfade_s')]
                if bad:
                    out.append(f'{where}.comp_regions[{i}]: unknown key(s) {", ".join(bad)}')
                last = b
        except (TypeError, ValueError, KeyError, AttributeError):
            out.append(f'{where}.comp_regions: each region is {{"from": beats, "to": beats, "take": n}}')
    return out


def plays_comp(tr):
    return bool(tr.get('takes')) and bool(tr.get('comp_regions'))


def _recorded(tr):
    return str(tr.get('instrument', '')).startswith(('audio:', 'voice:'))


def compile_track(tr, tm=None):
    """The notes the part plays: its comp of its takes (a part without both: its own notes)."""
    if not plays_comp(tr):
        return list(tr.get('notes') or [])
    takes, regs = take_notes(tr), regions(tr)
    if not _recorded(tr) or tm is None:
        return compile_comp(takes, [[r['from'], r['to'], r['take']] for r in regs])
    import clip_layers
    sec = tm.sec
    out = []
    for i, r in enumerate(regs):
        k = r['take']
        if not 0 <= k < len(takes):
            continue
        # a region's xfade_s is the crossfade at its end, into the next region; both sides of a join use it
        h_in = regs[i - 1]['xfade_s'] / 2.0 if i else 0.0
        h_out = r['xfade_s'] / 2.0 if i < len(regs) - 1 else 0.0
        lo = r['from'] if h_in <= 0 else max(0.0, float(tm.beat(float(sec(r['from'])) - h_in)))
        hi = r['to'] if h_out <= 0 else float(tm.beat(float(sec(r['to'])) + h_out))
        for n in takes[k]:
            t, d = float(n['t']), float(n.get('d', 1.0))
            if t + d <= lo + 1e-6 or t >= hi - 1e-6:
                continue
            piece = copy.deepcopy(n)
            if t < lo - 1e-6:
                two = clip_layers.split(piece, lo, sec)
                piece = two[1] if two else piece
            pt, pd = float(piece['t']), float(piece.get('d', 1.0))
            if pt + pd > hi + 1e-6:
                two = clip_layers.split(piece, hi, sec)
                piece = two[0] if two else piece
            kw = dict(piece.get('kw') or {})
            pt, pd = float(piece['t']), float(piece.get('d', 1.0))
            if lo < r['from'] and abs(pt - lo) < 1e-4:           # the incoming side of a join: fade in across it
                kw['fade_in'] = round(min(pd / 2, 2 * (r['from'] - lo)), 5)
            if hi > r['to'] and abs(pt + pd - hi) < 1e-4:        # the outgoing side: fade out across it
                kw['fade_out'] = round(min(pd / 2, 2 * (hi - r['to'])), 5)
            if kw.get('fade_in') or kw.get('fade_out'):
                kw.setdefault('fade_shape', 'linear')
            if kw:
                piece['kw'] = kw
            out.append(piece)
    out.sort(key=lambda x: float(x['t']))
    return out
