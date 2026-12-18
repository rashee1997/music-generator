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

"""daw_import.py - bring a .dawproject back from Cubase, Studio One, Bitwig or any DAW that writes the open DAWproject
format (MIT, github.com/bitwig/dawproject), into the project it was exported from (daw_export.py).

It reads project.xml with the standard library (no dawproject package needed) and turns what the DAW changed into the
mixer's own save payload (mixer-ui/api/edits.py), so every change goes through the same checks as an edit by hand and
nothing is written until you apply it. The report says, change by change, what came over exactly, what came over
approximately, and what could not come over:

  exact         a fader (channel volume minus the gain staging the export put in it) -> the part's gain_db
                a room send level -> its send;  the written notes on "<part> (notes)" -> the score's notes
                markers you added, moved, renamed or removed (not the section, hit and "Enter:" ones) -> score markers
  approximate   volume / pan / send automation -> the score's gain_db / pan / send lanes, in beats; a lane written
                in seconds comes over at the score tempo (the export used the render's clock, rubato included)
                a pan change -> a held pan lane (a part's pan lives in its seating, not in a preset)
  not imported  a new tempo, a mute, a part's pan when it is placed by its spatial block, new audio tracks, plugins
                and EQ on the DAW's side (print them into audio and add it as a recorded part)

A lane the score already has stays the score's unless you ask to replace lanes: the score may hold it by bar or
section, and the DAW only has its points.

  python scripts/daw_import.py <project> <file.dawproject> [--replace-lanes]     prints the plan (changes nothing)
"""
import json
import math
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

STAGING = re.compile(r'level includes ([+-]?\d+(?:\.\d+)?) dB gain staging')
ENTER = 'Enter: '


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _volume_db(el):
    if el is None:
        return None
    v = _f(el.get('value'))
    if v is None:
        return None
    if (el.get('unit') or 'decibel') == 'linear':
        return 20.0 * math.log10(max(v, 1e-9))
    return v


def read_project(src):
    """The parts of a DAWproject this importer uses: {bpm, tracks: [{id, name, comment, content, volume_db, pan,
    mute, send, ids: {volume, pan, send}}], points: {param id: {time_unit, points: [[t, v, interp]]}},
    notes: {track id: [[beat, dur, key, vel 0..1]]}, markers: [[t, name]], markers_unit}. `src` is a path or bytes."""
    if isinstance(src, (bytes, bytearray)):
        import io
        src = io.BytesIO(src)
    with zipfile.ZipFile(src) as zf:
        root = ET.fromstring(zf.read('project.xml'))
    out = dict(bpm=None, tracks=[], points={}, notes={}, markers=[], markers_unit='beats')
    tempo = root.find('./Transport/Tempo')
    if tempo is not None:
        out['bpm'] = _f(tempo.get('value'))

    def walk_tracks(el):
        for tr in el.findall('Track'):
            ch = tr.find('Channel')
            vol = ch.find('Volume') if ch is not None else None
            pan = ch.find('Pan') if ch is not None else None
            mute = ch.find('Mute') if ch is not None else None
            send = ch.find('./Sends/Send/Volume') if ch is not None else None
            out['tracks'].append(dict(
                id=tr.get('id'), name=tr.get('name') or '', comment=tr.get('comment') or '',
                content=tr.get('contentType') or '', role=(ch.get('role') if ch is not None else None),
                volume_db=_volume_db(vol), pan=_f(pan.get('value')) if pan is not None else None,
                mute=(mute is not None and str(mute.get('value')).lower() == 'true'),
                send=_f(send.get('value')) if send is not None else None,
                ids=dict(volume=vol.get('id') if vol is not None else None, pan=pan.get('id') if pan is not None else None,
                         send=send.get('id') if send is not None else None)))
            walk_tracks(tr)                         # a folder track holds its tracks
    structure = root.find('Structure')
    if structure is not None:
        walk_tracks(structure)

    def walk_lanes(el, unit, track):
        unit = el.get('timeUnit') or unit
        track = el.get('track') or track
        for child in el:
            tag = child.tag
            if tag in ('Lanes', 'Clips'):
                walk_lanes(child, unit, track)
            elif tag == 'Points':
                target = child.find('Target')
                pid = target.get('parameter') if target is not None else None
                if pid:
                    pts = [[_f(p.get('time'), 0.0), _f(p.get('value'), 0.0), p.get('interpolation') or 'linear']
                           for p in child.findall('RealPoint')]
                    out['points'][pid] = dict(time_unit=child.get('timeUnit') or unit, points=pts)
            elif tag == 'Clip':
                c_unit = child.get('contentTimeUnit') or unit
                t0 = _f(child.get('time'), 0.0)
                for notes in child.iter('Notes'):
                    n_unit = notes.get('timeUnit') or c_unit
                    owner = notes.get('track') or track
                    for n in notes.findall('Note'):
                        vel = _f(n.get('vel'), 0.8)
                        out['notes'].setdefault(owner, []).append(
                            [t0 + _f(n.get('time'), 0.0), _f(n.get('duration'), 0.1), int(_f(n.get('key'), 60)),
                             vel / 127.0 if vel > 1.0 else vel, n_unit])
    arr = root.find('Arrangement')
    if arr is not None:
        lanes = arr.find('Lanes')
        if lanes is not None:
            walk_lanes(lanes, 'beats', None)
        mk = arr.find('Markers')
        if mk is not None:
            out['markers_unit'] = mk.get('timeUnit') or 'beats'
            out['markers'] = [[_f(m.get('time'), 0.0), m.get('name') or ''] for m in mk.findall('Marker')]
    return out


def _safe(name):
    return ''.join(ch if (ch.isalnum() or ch in '-_. ') else '_' for ch in str(name)).strip() or 'track'


def _to_beats(t, unit, bpm):
    return t if unit == 'beats' else t * bpm / 60.0


def plan(imported, session, score=None, replace_lanes=False, suffix=' (notes)',
         skip=('MASTER (reference render)', 'Room (send)', 'Master')):
    """{payload: edits.save payload, report: {exact, approximate, dropped}} for what the DAW changed in `session`
    (daw_session.build) and `score` (its automation and markers)."""
    score = score or {}
    bpm = float(session.get('bpm') or 120.0)
    tempo_moves = len(session.get('tempo_points') or []) > 1
    rep = dict(exact=[], approximate=[], dropped=[])
    payload = dict(tracks={}, notes={}, score_meta={})
    auto_out = {}
    lanes_now = score.get('automation') or {}
    by_name = {}
    for tr in session.get('tracks') or []:
        by_name.setdefault(_safe(tr['name']), tr)
        by_name.setdefault(tr['name'], tr)
    seen = set()
    for it in imported['tracks']:
        name = it['name']
        if name in skip:
            continue
        if name.endswith(suffix):
            base = name[:-len(suffix)]
            tr = by_name.get(base)
            if tr is None:
                rep['dropped'].append(f'"{name}": no part "{base}" in the project for these notes')
                continue
            got = sorted([round(_to_beats(n[0], n[4], bpm), 3), round(_to_beats(n[1], n[4], bpm), 3), n[2], n[3]]
                         for n in imported['notes'].get(it['id'], []))
            old = [n for n in tr.get('notes') or [] if isinstance(n.get('p'), (int, float))]
            have = sorted([round(float(n['t']), 3), round(float(n.get('d') or 0.1), 3), int(n['p'])] for n in old)
            if [g[:3] for g in got] != have and got:
                pool = {}
                for i, n in enumerate(tr.get('notes') or []):
                    if isinstance(n.get('p'), (int, float)):
                        pool.setdefault((round(float(n['t']), 3), int(n['p'])), []).append(i)
                rows = []
                for t, d, p, v in got:
                    idx = (pool.get((t, p)) or [None]).pop(0) if pool.get((t, p)) else None
                    rows.append([t, d, p, max(1, min(127, int(round(v * 127)))), idx] if idx is not None
                                else [t, d, p, max(1, min(127, int(round(v * 127))))])
                payload['notes'][tr['name']] = rows
                rep['exact'].append(f'{tr["name"]}: notes ({len(have)} -> {len(got)})')
            continue
        tr = by_name.get(name)
        if tr is None:
            if 'audio' in it['content'] or 'notes' in it['content']:
                rep['dropped'].append(f'"{name}": a track the project does not have (add its audio as a recorded part)')
            continue
        seen.add(tr['name'])
        m = STAGING.search(it['comment'] or '')
        staging = float(m.group(1)) if m else 0.0
        level = it['volume_db']
        edit = {}
        if level is not None:
            gain = level - staging
            if abs(gain - float(tr.get('gain_db') or 0.0)) > 0.05:
                edit['gain_db'] = round(gain, 2)
                rep['exact'].append(f'{tr["name"]}: level {float(tr.get("gain_db") or 0.0):+.2f} -> {gain:+.2f} dB'
                                    + ('' if m else ' (no gain staging note on the track: read as the fader alone)'))
        if it['send'] is not None and abs(it['send'] - float(tr.get('send') or 0.0)) > 0.005:
            edit['send'] = round(it['send'], 4)
            rep['exact'].append(f'{tr["name"]}: room send {float(tr.get("send") or 0.0):.3f} -> {it["send"]:.3f}')
        if edit:
            payload['tracks'][tr['name']] = edit
        if it['mute']:
            rep['dropped'].append(f'{tr["name"]}: muted in the DAW (a mute is not saved; mute it in the mixer)')
        spatial = bool(tr.get('spatial'))
        if it['pan'] is not None:
            pan = 2.0 * it['pan'] - 1.0
            if abs(pan - float(tr.get('pan') or 0.0)) > 0.01:
                if spatial:
                    rep['dropped'].append(f'{tr["name"]}: pan {pan:+.2f} (the part is placed by its spatial block)')
                elif 'pan' in (lanes_now.get(tr['name']) or {}) and not replace_lanes:
                    rep['dropped'].append(f'{tr["name"]}: pan {pan:+.2f} (the score has a pan lane; replace lanes to take it)')
                else:
                    auto_out.setdefault(tr['name'], {})['pan'] = [[0.0, round(pan, 4), 'step']]
                    rep['approximate'].append(f'{tr["name"]}: pan {float(tr.get("pan") or 0.0):+.2f} -> {pan:+.2f}, held as a pan lane')
        for param, key in (('gain_db', 'volume'), ('pan', 'pan'), ('send', 'send')):
            pid = it['ids'].get(key)
            lane = imported['points'].get(pid) if pid else None
            if not lane or not lane['points']:
                continue
            if param == 'pan' and spatial:
                rep['dropped'].append(f'{tr["name"]}: pan automation (the part is placed by its spatial block)')
                continue
            if param in (lanes_now.get(tr['name']) or {}) and not replace_lanes:
                rep['dropped'].append(f'{tr["name"]}: {param} automation (the score has this lane; replace lanes to take the DAW\'s)')
                continue
            static_send = it['send'] or 0.0
            if param == 'send' and static_send <= 0:
                rep['dropped'].append(f'{tr["name"]}: send automation on a send at 0')
                continue
            pts = []
            for t, v, interp in lane['points']:
                val = v - (level or 0.0) if param == 'gain_db' else (2.0 * v - 1.0 if param == 'pan' else v / static_send)
                shape = 'step' if interp == 'hold' else 'linear'
                pts.append([round(_to_beats(t, lane['time_unit'], bpm), 4), round(val, 4), shape])
            auto_out.setdefault(tr['name'], {})[param] = pts
            how = 'in beats' if lane['time_unit'] == 'beats' else ('from seconds at the score tempo'
                                                                   + (' (the score has tempo changes)' if tempo_moves else ''))
            rep['approximate'].append(f'{tr["name"]}: {param} automation, {len(pts)} points, {how}')
    if auto_out:
        payload['score_meta']['automation'] = auto_out
    # markers: the score's own ones come back as the DAW has them; section, hit and entry markers are the export's
    fixed = {(m['name']) for m in session.get('markers') or [] if not m.get('user')}
    mine = sorted((round(float(m['beat']), 3), m['name']) for m in session.get('markers') or [] if m.get('user'))
    got = sorted((round(_to_beats(t, imported['markers_unit'], bpm), 3), name) for t, name in imported['markers']
                 if name not in fixed and not name.startswith(ENTER))
    if got != mine and (got or mine):
        payload['score_meta']['markers'] = [dict(beat=b, name=n) for b, n in got]
        rep['exact'].append(f'markers: {len(mine)} -> {len(got)} of your own')
    if imported['bpm'] and abs(imported['bpm'] - bpm) > 0.01:
        rep['dropped'].append(f'tempo {imported["bpm"]:g} bpm (the score has {bpm:g}; change bpm in the score)')
    for k in ('tracks', 'notes', 'score_meta'):
        if not payload[k]:
            payload.pop(k)
    return dict(payload=payload, report=rep, changes=sum(len(v) for v in rep.values()))


def import_file(project_dir, path, replace_lanes=False):
    from timeline import daw_session
    session = daw_session.build(project_dir)
    score = session.get('score') or {}
    try:
        from timeline import daw_export
        suffix = daw_export.load_map().get('notes_track_suffix') or ' (notes)'
        m = daw_export.load_map()
        skip = (m['master_track']['name'], m['room_track']['name'], 'Master')
    except Exception:
        suffix, skip = ' (notes)', ('MASTER (reference render)', 'Room (send)', 'Master')
    return plan(read_project(path), session, score, replace_lanes, suffix=suffix, skip=skip)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print(__doc__)
        return 2
    res = import_file(argv[0], argv[1], '--replace-lanes' in argv)
    for k, label in (('exact', 'comes over'), ('approximate', 'comes over approximately'), ('dropped', 'not imported')):
        for line in res['report'][k]:
            print(f'{label:<26} {line}')
    if not res['changes']:
        print('no changes from the DAW')
    print(json.dumps(res['payload'], indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
