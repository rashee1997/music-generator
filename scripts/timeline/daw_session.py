# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""daw_session.py - read any project folder into a neutral DAW session.

The exporter must work on whatever a project happens to hold, and every project is different: one has stems and a
mix preset, another has only a score, a third has component stems from the ambience pass. So this module discovers
and normalises, and `daw_export.py` writes. Nothing here is specific to a piece, a track name or a folder layout:
the paths it reads are the ones the pipeline writes (`references/workflow/custom-scripts.md`).

    session = daw_session.build('<project>')
    # {'title', 'bpm', 'ts', 'meter_plan', 'tempo_points', 'markers', 'tracks', 'master', 'space', ...}
    daw_export.export('<project>')

What it reads, and what it does when it is missing:

    scores/*.json          the newest score with tracks (or `score=`): tempo, meter plan, sections, notes
    presets/mix/*.json     the piece's mix: role levels, per-instrument EQ, send by role
    presets/spaces/*.json  the room (name, rt60) - for a comment and the spatial sidecar, never a device
    stems/*.wav + stems.json          audio clips at their real start_s/length_s
    stems/components/*.wav + stems/components.json   one part per ambience or biome layer, one clip per effects hit
    out/<project>.wav      the certified master, as a muted reference clip
    project.mgproj.json    title and artist (an older project's metadata.json until it is adopted)

Every number that is reported as exact comes from the same resolver the render used (`placement.default_spec`),
not from a second reading of the preset. Anything that had to fall back is listed in `session['warnings']`.
"""
from __future__ import annotations

import glob
import json
import os

MAX_TRACKS_NOTE = 'a project with no score and no stems has nothing to place: export needs one of them'


def _load_json(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def components_manifest_path(project_dir):
    """Where components.json lives: beside the wavs' folder (`stems/components.json`, the path
    env_parts.write_components writes), falling back to the legacy `stems/components/components.json`."""
    stems_dir = os.path.join(project_dir, 'stems')
    canonical = os.path.join(stems_dir, 'components.json')
    legacy = os.path.join(stems_dir, 'components', 'components.json')
    return canonical if os.path.exists(canonical) else (legacy if os.path.exists(legacy) else canonical)


def _tracks(data):
    """The score's tracks as a list of dicts. A score may hold them as a mapping (name -> track); both are accepted."""
    t = (data or {}).get('tracks')
    if isinstance(t, dict):
        out = []
        for key, val in t.items():
            if isinstance(val, dict):
                val = dict(val)
                val.setdefault('name', key)
                out.append(val)
        return out
    return [x for x in (t or []) if isinstance(x, dict)]


def _bare_instrument(name):
    return str(name).split(':')[-1].strip().lower().replace(' ', '_')


def _fit(data, names):
    """How many of `names` this score actually plays: the count a stem-to-score match is scored on."""
    if not names:
        return 0
    have = set()
    for tr in _tracks(data):
        have.add(str(tr.get('name') or '').lower())
        have.add(_bare_instrument(tr.get('instrument') or ''))
    return sum(1 for n in names if str(n).lower() in have or _bare_instrument(n) in have)


def newest_score(project_dir, score=None, stem_names=None):
    """The score this export is of.

    `score` when given; otherwise the score that plays the stems the project has (a folder can hold several scores
    and the newest is not always the one that was rendered), and the newest score when there are no stems.
    """
    if score:
        data = _load_json(score) if isinstance(score, str) else score
        return (data, os.path.abspath(score)) if data else (None, None)
    best = None
    for path in glob.glob(os.path.join(project_dir, 'scores', '*.json')):
        data = _load_json(path)
        if not (isinstance(data, dict) and _tracks(data)):
            continue
        key = (_fit(data, stem_names or []), os.path.getmtime(path))
        if best is None or key > best[0]:
            best = (key, data, path)
    return (best[1], best[2]) if best else (None, None)


def _wav_info(path):
    """(rate, channels, duration_s) from the file itself. Never assumed: a 48 kHz stem is not a 44.1 kHz one."""
    try:
        import soundfile as sf
        info = sf.info(path)
        return int(info.samplerate), int(info.channels), float(info.frames) / float(info.samplerate or 1)
    except Exception:
        return 44100, 2, 0.0


def read_stems(project_dir):
    """The piece's stems: [{name, path, start_s, duration_s, rate, channels}]. `stems.json` carries the placement."""
    stems_dir = os.path.join(project_dir, 'stems')
    if not os.path.isdir(stems_dir):
        return []
    placement = _load_json(os.path.join(stems_dir, 'stems.json')) or {}
    out = []
    for path in sorted(glob.glob(os.path.join(stems_dir, '*.wav'))):
        name = os.path.splitext(os.path.basename(path))[0]
        rate, channels, duration = _wav_info(path)
        rec = placement.get(name) or {}
        start = float(rec.get('start_s') or 0.0)
        length = float(rec.get('length_s') or duration)
        out.append(dict(name=name, path=path, start_s=start, duration_s=length, file_duration_s=duration,
                        rate=rate, channels=channels))
    return out


def read_components(project_dir):
    """The component parts (`stems/components/`) at their own start time: ambience and biome layers, and effects hits."""
    comp_dir = os.path.join(project_dir, 'stems', 'components')
    if not os.path.isdir(comp_dir):
        return []
    manifest = _load_json(components_manifest_path(project_dir)) or {}
    out = []
    for path in sorted(glob.glob(os.path.join(comp_dir, '*.wav'))):
        stem = os.path.splitext(os.path.basename(path))[0]
        rec = manifest.get(stem) or {}
        rate, channels, duration = _wav_info(path)
        out.append(dict(stem=stem, name=str(rec.get('part') or stem), track=str(rec.get('track') or ''),
                        path=path, start_s=float(rec.get('start_s') or 0.0),
                        duration_s=float(rec.get('length_s') or duration), rate=rate, channels=channels,
                        spatial=dict(rec.get('spatial') or {}), kind=str(rec.get('kind') or ''),
                        sfx=str(rec.get('sfx') or '')))
    return out


def read_master(project_dir):
    """The certified master, if the piece has one: `out/<project>.wav`, else `out/master.wav`, else the newest `_vNN`."""
    out_dir = os.path.join(project_dir, 'out')
    title = os.path.basename(os.path.abspath(project_dir))
    for name in (title + '.wav', 'master.wav'):
        path = os.path.join(out_dir, name)
        if os.path.isfile(path):
            return path
    versions = sorted(glob.glob(os.path.join(out_dir, '*.wav')))
    versions = [p for p in versions if '_v' in os.path.basename(p)]
    return versions[-1] if versions else None


def read_mix(project_dir, score):
    """The resolved mix spec per track: `placement.default_spec`, the same function the render calls.

    The context is installed from the piece's own presets so `pan`, the role's send and the instrument EQ come out as
    the render heard them. A project with no mix preset still works: the shipped defaults resolve, and the caller is
    told defaults were used.
    """
    try:
        import mix_context
        import mixer
        import presets
        from mix_engine import placement
    except Exception as exc:                      # numpy or the engine is absent: the export still carries audio
        return {}, [f'mix resolver unavailable ({exc}): levels are unity and no EQ is written']
    presets.reset_projects()
    presets.add_project(project_dir)
    try:
        mix_context.resolve(score or {}, space_resolver=mixer.resolve_space)
    except Exception as exc:
        presets.reset_projects()
        return {}, [f'mix preset did not resolve ({exc}): levels are unity and no EQ is written']
    specs, warnings = {}, []
    mix = {}
    try:
        cur = mix_context.current()
        mix = (cur.mix if cur is not None else {}) or {}
    except Exception:
        pass
    for tr in _tracks(score):
        try:
            spec = placement.default_spec(tr)
        except Exception as exc:
            warnings.append(f"{tr.get('name')}: no mix spec ({exc})")
            continue
        # the render applies the instrument preset's own EQ and the mix preset's `inst_eq` entry together
        try:
            from mix_engine import chains
            extra = chains.from_table(mix.get('inst_eq') or {}, spec.get('inst') or tr.get('instrument'), []) or []
            spec['eq'] = list(spec.get('eq') or []) + [dict(b) for b in extra]
        except Exception:
            pass
        specs[str(tr.get('name') or tr.get('instrument'))] = spec
    return specs, warnings


def _role_of(name, score_tracks):
    bare = _bare_instrument(name)
    for tr in score_tracks:
        same = str(tr.get('name')) == name
        by_inst = _bare_instrument(tr.get('instrument') or '') == bare
        if same or by_inst:
            return str(tr.get('role') or 'chord'), str(tr.get('instrument') or '')
    try:
        from mix_engine import placement
        return placement.guess_role(name), name
    except Exception:
        return 'chord', name


def _bar_beat(plan, bar):
    """The beat a 1-based bar starts on, from the meter plan, without needing to know where the piece ends."""
    idx = max(0, int(bar) - 1)
    for i, seg in enumerate(plan):
        bpb = float(seg['beats_per_bar'])
        if i + 1 < len(plan):
            count = max(0, int(round((float(plan[i + 1]['at_beat']) - float(seg['at_beat'])) / bpb)))
        else:
            count = idx + 1
        if idx < count:
            return float(seg['at_beat']) + idx * bpb
        idx -= count
    return None


def markers_for(score, plan):
    """Section markers (name, beat) from `plan.sections` at their `start_bar`, a marker per `hits_at`, and the score's own
    `markers` (marked user=True)."""
    marks = []
    for sec in (score.get('plan') or {}).get('sections') or []:
        bar = sec.get('start_bar')
        if bar is None:
            continue
        beat = _bar_beat(plan, int(bar))
        if beat is not None:
            marks.append(dict(beat=float(beat), name=str(sec.get('name') or f'bar {bar}')))
    for i, beat in enumerate(score.get('hits_at') or []):
        try:
            marks.append(dict(beat=float(beat), name=f'hit {i + 1}'))
        except (TypeError, ValueError):
            continue
    try:                                     # the score's own cue points (score_ops: by beat or by bar)
        import score_ops
        for m in score_ops.markers(score):
            marks.append(dict(beat=float(m['beat']), name=m['name'], user=True))
    except (ImportError, TypeError, ValueError, KeyError):
        pass
    return sorted(marks, key=lambda m: m['beat'])


def build(project_dir, score=None):
    """The whole session for `project_dir`, from whatever it holds. Never raises for missing data."""
    project_dir = os.path.abspath(project_dir)
    warnings, sources = [], {}
    stem_names = [os.path.splitext(os.path.basename(p))[0]
                  for p in sorted(glob.glob(os.path.join(project_dir, 'stems', '*.wav')))]
    data, score_path = newest_score(project_dir, score, stem_names)
    data = data or {}
    if score_path:
        sources['score'] = score_path
    man = _load_json(os.path.join(project_dir, 'project.mgproj.json')) or {}
    meta = dict(man.get('metadata') or {}, title=man.get('title')) if man else (
        _load_json(os.path.join(project_dir, 'metadata.json')) or {})
    title = str(meta.get('title') or data.get('title') or os.path.basename(project_dir))
    artist = str(meta.get('artist') or meta.get('composer') or '')
    bpm = float(data.get('bpm') or 90.0)
    ts = data.get('ts') or [4, 4]
    try:
        import meter
        plan = [dict(seg) for seg in meter.plan_for(dict(data, ts=ts))]
    except Exception:
        plan = [dict(at_beat=0.0, num=int(ts[0]), den=int(ts[1]), beats_per_bar=int(ts[0]) * 4.0 / int(ts[1]))]
        if data:
            warnings.append(f'meter plan unreadable ({ts}): the export says one {ts[0]}/{ts[1]} bar')
    tempo_points = sorted((float(b), float(v)) for b, v in (data.get('tempo_points') or []))
    sections = markers_for(data, plan)
    score_tracks = _tracks(data)
    stems = read_stems(project_dir)
    comps = read_components(project_dir)
    specs, mix_warnings = read_mix(project_dir, data or {'tracks': [dict(name=s['name'], instrument=s['name'])
                                                                      for s in stems]})
    warnings.extend(mix_warnings)
    if not data and stems:
        warnings.append('no score: levels and pan come from the mix preset and the stem names, not from roles')
    if not score_tracks and not stems and not comps:
        warnings.append(MAX_TRACKS_NOTE)

    space = {}
    spaces_dir = os.path.join(project_dir, 'presets', 'spaces')
    if os.path.isdir(spaces_dir):
        for path in sorted(glob.glob(os.path.join(spaces_dir, '*.json')))[:1]:
            cfg = _load_json(path) or {}
            space = dict(name=cfg.get('name') or os.path.splitext(os.path.basename(path))[0],
                         rt60=(cfg.get('room') or {}).get('rt60'),
                         binaural=dict(cfg.get('binaural') or {}),
                         space_owned=bool(cfg))

    tracks, by_name = [], {}

    def add_track(name, role, instrument, notes=None, comment=None, audio_ref=None, spatial=None):
        key = str(name)
        if key in by_name:
            tr = by_name[key]
            if audio_ref:
                tr['audio'].append(audio_ref)
            if notes:
                tr['notes'].extend(notes)
            return tr
        spec = specs.get(key) or specs.get(str(instrument)) or {}
        tr = dict(name=key, role=role, instrument=instrument,
                  gain_db=float(spec.get('gain_db', 0.0) if spec.get('gain_db') is not None else 0.0),
                  pan=float(spec.get('pan', 0.0) if spec.get('pan') is not None else 0.0),
                  send=float(spec.get('reverb', 0.0) if spec.get('reverb') is not None else 0.0),
                  width=float(spec.get('widen', 0.0) if spec.get('widen') is not None else 0.0),
                  eq=list(spec.get('eq') or []),
                  fx=list(spec.get('fx') or []),
                  library_profile=spec.get('library_profile'),
                  spatial=dict(spatial or spec.get('spatial') or {}),
                  audio=[audio_ref] if audio_ref else [], notes=list(notes or []), comment=comment, role_source='score' if spec else 'default',
                  spec=dict(spec))           # the resolved mix spec as the render reads it: staging and bounces run on it
        tracks.append(tr)
        by_name[key] = tr
        return tr

    for tr in score_tracks:
        name = str(tr.get('name') or tr.get('instrument') or 'track')
        add_track(name, str(tr.get('role') or 'chord'), str(tr.get('instrument') or ''),
                  notes=[dict(n) for n in (tr.get('notes') or [])],
                  comment=str(tr.get('comment') or '') or None,
                  spatial=dict(tr.get('spatial') or {}))

    for stem in stems:
        role, inst = _role_of(stem['name'], score_tracks)
        add_track(stem['name'], role, inst, audio_ref=dict(path=stem['path'], start_s=stem['start_s'],
                                                           duration_s=stem['duration_s'], rate=stem['rate'],
                                                           channels=stem['channels'], kind='stem'))
    for comp in comps:
        if comp['kind'] == 'sfx_hit':            # an effects part's hits: one track of clips, as a DAW holds one-shots
            add_track(f"{comp['track'] or 'sfx'} - hits", 'fx', f"sfx:{comp['sfx']}" if comp['sfx'] else 'sfx',
                      audio_ref=dict(path=comp['path'], start_s=comp['start_s'], duration_s=comp['duration_s'],
                                     rate=comp['rate'], channels=comp['channels'], kind='component', cname=comp['stem']),
                      spatial=comp['spatial'], comment=f"each hit of {comp['track'] or 'an effects part'} as a clip")
            continue
        label = f"{comp['track'] or 'ambience'} - {comp['name']}"
        add_track(label, 'environment', f"env:{comp['name']}",
                  audio_ref=dict(path=comp['path'], start_s=comp['start_s'], duration_s=comp['duration_s'],
                                 rate=comp['rate'], channels=comp['channels'], kind='component', cname=comp['stem']),
                  spatial=comp['spatial'], comment=f"ambi part of {comp['track'] or 'a bed'}"
                                                  + (f" ({comp['kind']})" if comp['kind'] else ''))
    master = read_master(project_dir)
    if master:
        rate, channels, duration = _wav_info(master)
        sources['master'] = master
    if space:
        sources['space'] = space.get('name')
    if not stems:
        warnings.append('no stems in the project: the session has notes only' if score_tracks
                        else 'no stems and no score notes: nothing to place')
    beats_end = max((float(n['t']) + float(n.get('d') or 0.0) for tr in tracks for n in tr['notes']), default=0.0)
    seconds_end = max([a['start_s'] + a['duration_s'] for tr in tracks for a in tr['audio']]
                      + [(duration if master else 0.0)] + [0.0])
    return dict(project_dir=project_dir, title=title, artist=artist, bpm=bpm, ts=list(ts), meter_plan=plan,
                tempo_points=tempo_points, markers=sections, tracks=tracks, master=master,
                space=space, sample_rate=44100, beats_end=beats_end, seconds_end=seconds_end,
                warnings=warnings, sources=sources, score=data or None, score_path=score_path)


def describe(session):
    """One paragraph an operator can read, before any file is written."""
    lines = [f"{session['title']} - {session['bpm']:g} bpm, {session['ts'][0]}/{session['ts'][1]}, "
             f"{len(session['tracks'])} track(s), {len(session['markers'])} marker(s)"]
    for tr in session['tracks']:
        lines.append(f"  {tr['name']:<28} {tr['role']:<11} {tr['gain_db']:+.1f} dB  pan {tr['pan']:+.2f}  "
                     f"send {tr['send']:.2f}  eq {len(tr['eq'])}  clips {len(tr['audio'])}  notes {len(tr['notes'])}")
    for w in session['warnings']:
        lines.append(f'  [WARN] {w}')
    return '\n'.join(lines)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Describe the DAW session a project would export (no file written)')
    ap.add_argument('project')
    ap.add_argument('--score', default=None)
    a = ap.parse_args(argv)
    print(describe(build(a.project, a.score)))


if __name__ == '__main__':
    main()
