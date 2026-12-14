"""spotting.py - a film's cue sheet and reel for the mixer: where each cue starts and stops on the picture.

A film (scripts/setup_project.py --new-film) keeps one cue sheet, spotting/cuesheet.json, in reel time. Every cue
of the film is opened as its own music project (cues/<id>/), so these calls take any of the film's cues and work on
the film's sheet.

  spotting(pid)          the film's facts, its cues (window, no-music windows, spotted hits, what each has: picture
                         analysed, master, certified) and each reel's layout (placements, gaps, overlaps)
  save_spotting(pid, b)  {cues: [{id, title?, reel?, in_s, out_s, no_music?, purpose?, music?, silence?}]}: the cues'
                         windows and their notes into the cue sheet; {film: {title?, timecode_start?}} the film's own
  remove_cue(pid, b)     {id}: the cue's entry leaves the cue sheet; its folder (cues/<id>/) is kept, untouched
  add_cue(pid, b)        {id, title?, in_s, out_s}: a new cue folder (setup_project.py --new-project) and its sheet entry;
                         a folder of the film that is not in the sheet (a cue taken out) is put back, not made again
  save_hits(pid, b)      {hits: [{t, class, offset_s?, kind?}] | null}: this cue's hand-spotted hits (t is the picture
                         moment in the cue's own time); null gives the hits back to the picture analysis
  build_reel(pid, b)     {reel?}: deliver/reel.py as a job, so the certified masters are placed on the reel

Changing a cue's window makes its analysis stale (film.py says so on the picture); nothing is re-run from here.
"""
import datetime
import os
import re

import film_layout
from common import _load_json, _write_json, load_json_strict, project_lock
import projects
from projects import project_dir, project_id

CUE_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$')
EDITABLE = ('title', 'reel', 'in_s', 'out_s', 'no_music', 'purpose', 'music', 'silence')
TEXT_MAX = 400


def _film_dir(pid):
    pdir = project_dir(pid)
    fdir = film_layout.film_dir_of(pdir) or (pdir if film_layout.is_film(pdir) else None)
    if not fdir:
        raise ValueError('this project is not part of a film: make one with New film')
    return pdir, fdir


def _known(cdir):
    """The id of a cue folder, registered so the mixer can open it even when only another cue was opened."""
    pid = project_id(cdir)
    projects.REGISTRY.setdefault(pid, os.path.abspath(cdir))
    return pid


def _sheet_path(fdir):
    return os.path.join(fdir, 'spotting', 'cuesheet.json')


def _num(v, what, lo=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f'{what} is not a number: {v!r}') from None
    if x != x or x in (float('inf'), float('-inf')):
        raise ValueError(f'{what} is not a number: {v!r}')
    if lo is not None and x < lo:
        raise ValueError(f'{what} must be {lo} or more')
    return x


def _ci_status(cdir):
    rep = _load_json(os.path.join(cdir, 'reports', 'ci_report.json'), None)
    return str(rep.get('status')) if isinstance(rep, dict) and rep.get('status') else None


def _layout(cues, duration_s):
    """Per reel: the cues in start order, the gaps between them and the overlaps (facts, as deliver/reel.py reports)."""
    reels = {}
    for c in cues:
        if c['in_s'] is None or c['out_s'] is None:
            continue
        reels.setdefault(str(c['reel']), []).append(c)
    out = []
    for reel, cs in sorted(reels.items()):
        cs = sorted(cs, key=lambda c: c['in_s'])
        gaps, overlaps, edge = [], [], 0.0
        for a, b in zip(cs, cs[1:]):
            if b['in_s'] < a['out_s'] - 1e-6:
                overlaps.append(dict(a=a['id'], b=b['id'], s=round(a['out_s'] - b['in_s'], 4)))
        for c in cs:
            if c['in_s'] > edge + 1e-6:
                gaps.append([round(edge, 4), round(c['in_s'], 4)])
            edge = max(edge, c['out_s'])
        if duration_s and duration_s > edge + 1e-6:
            gaps.append([round(edge, 4), round(duration_s, 4)])
        out.append(dict(reel=reel, cues=[c['id'] for c in cs], gaps=gaps, overlaps=overlaps,
                        program=os.path.join('deliver', f'reel_{reel}_program.wav')))
    return out


def spotting(pid):
    pdir, fdir = _film_dir(pid)
    film = film_layout.load_film(fdir)
    sheet = _load_json(_sheet_path(fdir), {}) or {}
    dur = film.get('duration_s')
    dur = float(dur) if dur else None
    cues = []
    for e in sheet.get('cues') or []:
        cid = str(e.get('id'))
        cdir = os.path.join(fdir, 'cues', cid)
        in_s = float(e.get('in_s') or 0.0)
        out_s = e.get('out_s')
        if out_s is None and e.get('duration_s') is not None:
            out_s = in_s + float(e['duration_s'])
        if out_s is None:
            out_s = dur                    # not spotted yet: the cue runs to the end of the picture
        master = e.get('master') or f'cues/{cid}/out/master.wav'
        cues.append(dict(
            id=cid, title=e.get('title'), reel=e.get('reel') or 1, in_s=round(in_s, 4),
            out_s=None if out_s is None else round(float(out_s), 4), spotted=e.get('out_s') is not None,
            no_music=[[float(a), float(b)] for a, b in e.get('no_music') or []],
            hits=None if e.get('hits') is None else len(e['hits']),
            purpose=e.get('purpose'), music=e.get('music'), silence=bool(e.get('silence')),
            folder=os.path.isdir(cdir), pid=_known(cdir) if os.path.isdir(cdir) else None,
            analysed=os.path.isfile(os.path.join(cdir, 'reports', 'video_probe.json')),
            master=os.path.isfile(os.path.join(fdir, master)), status=_ci_status(cdir),
            open=os.path.abspath(cdir) == os.path.abspath(pdir)))
    built = {}
    for r in _layout(cues, dur):
        rep = _load_json(os.path.join(fdir, 'deliver', f'reel_{r["reel"]}_report.json'), None)
        r['built'] = os.path.isfile(os.path.join(fdir, r['program']))
        r['status'] = ((rep or {}).get('verdict') or {}).get('status') if isinstance(rep, dict) else None
        built[r['reel']] = r
    listed = {c['id'] for c in cues}
    loose = sorted(d for d in (os.listdir(os.path.join(fdir, 'cues')) if os.path.isdir(os.path.join(fdir, 'cues')) else [])
                   if d not in listed and CUE_ID.match(d) and os.path.isdir(os.path.join(fdir, 'cues', d)))
    return dict(loose=loose, film=dict(title=film.get('title'), folder=os.path.basename(fdir), fps=float(film.get('fps') or 25.0),
                          duration_s=dur, timecode_start=film.get('timecode_start') or '00:00:00:00',
                          has_video=bool(film_layout.film_video(fdir, film))),
                cues=cues, reels=list(built.values()))


def _check_window(cid, in_s, out_s, dur):
    if out_s <= in_s:
        raise ValueError(f'cue {cid}: the out point must be after the in point')
    if dur and in_s >= dur:
        raise ValueError(f'cue {cid}: the in point is past the end of the picture ({dur:.3f} s)')
    if dur and out_s > dur + 1e-6:
        raise ValueError(f'cue {cid}: the out point is past the end of the picture ({dur:.3f} s)')


def _no_music(cid, raw, in_s, out_s):
    out = []
    for w in raw or []:
        if not isinstance(w, (list, tuple)) or len(w) != 2:
            raise ValueError(f'cue {cid}: a no-music window is [start, end]')
        a, b = _num(w[0], f'cue {cid} no-music start', 0.0), _num(w[1], f'cue {cid} no-music end', 0.0)
        if b <= a:
            raise ValueError(f'cue {cid}: a no-music window ends before it starts')
        if a < in_s - 1e-6 or b > out_s + 1e-6:
            raise ValueError(f'cue {cid}: a no-music window is outside the cue ({in_s:.3f} to {out_s:.3f} s)')
        out.append([round(a, 4), round(b, 4)])
    return sorted(out)


def _stamp(sheet, what):
    prov = dict(sheet.get('provenance') or {})
    prov[what] = f'set in the mixer on {datetime.date.today().isoformat()}'
    sheet['provenance'] = prov


def _film_edit(fdir, fb):
    """film.json with the film's title and start timecode changed (not written: the caller writes it with the cue
    sheet, so a refused cue edit leaves both as they were). The rate and the length come from the picture."""
    if not isinstance(fb, dict):
        raise ValueError('film must be an object {title?, timecode_start?}')
    unknown = set(fb) - {'title', 'timecode_start'}
    if unknown:
        raise ValueError(f'film: {", ".join(sorted(unknown))} cannot be set here (the rate and length come from the picture)')
    film = film_layout.load_film(fdir)
    if 'title' in fb:
        title = str(fb['title'] or '').strip()[:120]
        if not title:
            raise ValueError('the film needs a title')
        film['title'] = title
    if 'timecode_start' in fb:
        import film as filmlib
        tc = str(fb['timecode_start'] or '').strip()
        filmlib.tc_to_frames(tc, float(film.get('fps') or 25.0))        # raises the timecode's own message
        film['timecode_start'] = tc
    return film


def save_spotting(pid, body):
    _pdir, fdir = _film_dir(pid)
    body = body or {}
    edits = body.get('cues', [])
    if not isinstance(edits, list):
        raise ValueError('cues must be a list')
    if body.get('film') is None and not edits:
        return spotting(pid)
    with project_lock(fdir):
        film_new = _film_edit(fdir, body['film']) if body.get('film') is not None else None
        if not edits:
            _write_json(os.path.join(fdir, 'film.json'), film_new)
            return spotting(pid)
        path = _sheet_path(fdir)
        sheet = load_json_strict(path, {}) or {}
        film = film_layout.load_film(fdir)
        fps = float(film.get('fps') or 25.0)
        dur = float(film['duration_s']) if film.get('duration_s') else None
        by_id = {str(e.get('id')): e for e in sheet.get('cues') or []}
        for ed in edits:
            cid = str((ed or {}).get('id'))
            e = by_id.get(cid)
            if e is None:
                raise ValueError(f'cue {cid} is not in the cue sheet: add it first')
            unknown = set(ed) - set(EDITABLE) - {'id'}
            if unknown:
                raise ValueError(f'cue {cid}: {", ".join(sorted(unknown))} cannot be set here')
            # the picture starts on a frame: a window is kept on frames, so the reel places it where it was analysed.
            # A cue not spotted yet (no out) can still take its title, reel and notes without one.
            if e.get('out_s') is not None or any(k in ed for k in ('in_s', 'out_s', 'no_music')):
                in_s = round(round(_num(ed.get('in_s', e.get('in_s') or 0.0), f'cue {cid} in', 0.0) * fps) / fps, 4)
                out_s = round(round(_num(ed.get('out_s', e.get('out_s')), f'cue {cid} out', 0.0) * fps) / fps, 4)
                _check_window(cid, in_s, out_s, dur)
                e.update(in_s=in_s, out_s=out_s, duration_s=round(out_s - in_s, 4),
                         no_music=_no_music(cid, ed.get('no_music', e.get('no_music')), in_s, out_s))
            if 'title' in ed:
                e['title'] = str(ed['title'] or '').strip()[:120] or cid
            if 'reel' in ed:
                e['reel'] = int(_num(ed['reel'], f'cue {cid} reel', 1))
            for key in ('purpose', 'music'):
                if key in ed:
                    text = str(ed[key] or '').strip()[:TEXT_MAX]
                    if text:
                        e[key] = text
                    else:
                        e.pop(key, None)
            if 'silence' in ed:
                if not isinstance(ed['silence'], bool):
                    raise ValueError(f'cue {cid}: silence is true or false')
                e['silence'] = ed['silence']
        _stamp(sheet, 'windows')
        _write_json(path, sheet)
        if film_new is not None:
            _write_json(os.path.join(fdir, 'film.json'), film_new)
    return spotting(pid)


def add_cue(pid, body):
    import subprocess
    import sys
    from common import ROOT, SCRIPTS
    _pdir, fdir = _film_dir(pid)
    body = body or {}
    cid = str(body.get('id') or '').strip()
    if not CUE_ID.match(cid):
        raise ValueError('a cue id is letters, digits, - and _ (like 1m3)')
    cdir = os.path.join(fdir, 'cues', cid)
    with project_lock(fdir):
        path = _sheet_path(fdir)
        sheet = load_json_strict(path, {}) or {}
        if any(str(e.get('id')) == cid for e in sheet.get('cues') or []):
            raise ValueError(f'the film has a cue {cid} already')
        if os.path.exists(cdir) and not os.path.isdir(cdir):
            raise ValueError(f'cues/{cid} is a file, not a cue folder')
        adopt = os.path.isdir(cdir)
        film = film_layout.load_film(fdir)
        fps = float(film.get('fps') or 25.0)
        dur = float(film['duration_s']) if film.get('duration_s') else None
        in_s = round(round(_num(body.get('in_s', 0.0), 'in', 0.0) * fps) / fps, 4)
        out_s = round(round(_num(body.get('out_s', dur or in_s + 10.0), 'out', 0.0) * fps) / fps, 4)
        _check_window(cid, in_s, out_s, dur)
        title = str(body.get('title') or '').strip()[:120] or cid
        if not adopt:
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-project', cdir,
                                '--title', f'{film.get("title") or "Film"} {cid}'],
                               capture_output=True, text=True, timeout=180, cwd=ROOT)
            if r.returncode != 0 or not os.path.isdir(cdir):
                raise ValueError('setup_project failed: ' + (r.stderr or r.stdout)[-600:])
        sheet.setdefault('cues', []).append(dict(
            id=cid, title=title, reel=int(_num(body.get('reel', 1), 'reel', 1)), in_s=in_s, out_s=out_s,
            duration_s=round(out_s - in_s, 4), master=f'cues/{cid}/out/master.wav',
            purpose='TODO: the job the music does here', music='TODO: sustained / sparse / none', silence=False))
        sheet['cues'].sort(key=lambda e: (int(e.get('reel') or 1), float(e.get('in_s') or 0.0)))
        _stamp(sheet, 'cues')
        _write_json(path, sheet)
    return dict(spotting(pid), added=dict(id=cid, pid=_known(cdir), existing=adopt))


def remove_cue(pid, body):
    """Take a cue out of the cue sheet. Its folder is a music project of its own, with its score and renders: it is
    left exactly where it is (the answer says so); Add cue with the same id puts it back in the sheet as it was."""
    pdir, fdir = _film_dir(pid)
    cid = str((body or {}).get('id') or '').strip()
    if not cid:
        raise ValueError('name the cue to take out of the cue sheet')
    cdir = os.path.join(fdir, 'cues', cid)
    if os.path.abspath(cdir) == os.path.abspath(pdir):
        raise ValueError(f'cue {cid} is the one open: open another cue of the film first')
    with project_lock(fdir):
        path = _sheet_path(fdir)
        sheet = load_json_strict(path, {}) or {}
        cues = sheet.get('cues') or []
        keep = [e for e in cues if str(e.get('id')) != cid]
        if len(keep) == len(cues):
            raise ValueError(f'cue {cid} is not in the cue sheet')
        sheet['cues'] = keep
        _stamp(sheet, 'cues')
        _write_json(path, sheet)
    folder = os.path.relpath(cdir, fdir) if os.path.isdir(cdir) else None
    return dict(spotting(pid), removed=dict(id=cid, folder_kept=folder))


def save_hits(pid, body):
    pdir, fdir = _film_dir(pid)
    w = film_layout.cue_window(pdir)
    if not w:
        raise ValueError('hits are spotted on a cue: open one of the film\'s cues')
    raw = (body or {}).get('hits')
    hits = None
    if raw is not None:
        if not isinstance(raw, list):
            raise ValueError('hits must be a list, or null to let the picture place them')
        end = (w['out_s'] - w['in_s']) if w['out_s'] is not None else float('inf')
        hits = []
        for h in raw:
            t = _num((h or {}).get('t'), 'a hit\'s time', 0.0)
            if t >= end:
                raise ValueError(f'a hit at {t:.3f} s is past the end of the cue ({end:.3f} s)')
            hit = {'t': round(w['in_s'] + t, 4), 'class': str(h.get('class') or 'dead_on'),
                   'kind': str(h.get('kind') or 'cut')}
            if h.get('offset_s') is not None:
                hit['offset_s'] = round(_num(h['offset_s'], 'a hit\'s offset'), 4)
            hits.append(hit)
        hits.sort(key=lambda h: h['t'])
    with project_lock(fdir):
        path = _sheet_path(fdir)
        sheet = load_json_strict(path, {}) or {}
        e = next((c for c in sheet.get('cues') or [] if str(c.get('id')) == w['cue']), None)
        if e is None:
            raise ValueError(f'cue {w["cue"]} is not in the cue sheet')
        if hits is None:
            e.pop('hits', None)
        else:
            e['hits'] = hits
        _stamp(sheet, 'hits')
        _write_json(path, sheet)
    return dict(ok=True, cue=w['cue'], hits=None if hits is None else len(hits))


def build_reel(pid, body):
    import jobs
    _pdir, fdir = _film_dir(pid)
    reel = str((body or {}).get('reel') or '1')
    if not re.match(r'^[A-Za-z0-9_-]{1,16}$', reel):
        raise ValueError('a reel is named by its number')
    sheet = _load_json(_sheet_path(fdir), {}) or {}
    if not any(str(c.get('reel') or 1) == reel for c in sheet.get('cues') or []):
        raise ValueError(f'reel {reel} has no cue in the cue sheet')
    return jobs.start_reel(pid, fdir, reel)
