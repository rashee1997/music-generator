# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""daw_export.py - write any project as a DAWproject session (`.dawproject`).

A certified WAV, a MIDI file and a folder of stems still leave a person rebuilding the session by hand. This writes
the session: every part as a named track at its own level and pan, its EQ as the generic Equalizer device, the room
send as a send to a return, the sections as markers, the tempo and meter maps, and the ambience/biome parts from
`stems/components/` as their own tracks. The master render rides along, muted, as the reference.

The score's moving settings go across too (`daw_automation.py`): a part's level, pan and room-send lanes, and its
modifiers and the mix macros, become automation points on the channel, in seconds on the render's own clock. The
channel level is the render's: the part's level plus the gain staging the render applies first.

A part that runs the engine's own effects (its `fx` chain, saturation, or an `fx.<i>.<p>` lane) is bounced: its stem
goes through the same chain the render runs (`mix_engine.chains.process_chain`) up to, not including, the fader, and
the printed file is the clip. The other DAW then hears the effects, and the fader, pan and send stay live and keep
their automation. The part's EQ is printed with it, so no EQ device is written for it.

Three things the format cannot carry, and this file does not pretend otherwise:

  * the room (rt60, reflections, geometry IR) - only the send level is transferable;
  * 3D placement (distance, azimuth, height, binaural) - the format has no spatial concept, so the 3D is the audio
    that was already rendered, and the settings are written to `spatial.json` beside the export;
  * width, ducking, the lead carve - no device exists, so they are a track comment.

Everything that is written is listed in the JSON report beside the file as `exact`, `approximated` or `dropped`,
with the reason. The map itself is data: `references/data/presets/daw/export.json`.

    python scripts/daw_export.py <project> [--out <file>] [--embed] [--notes]

Nothing here is specific to a piece or a folder: the session comes from `daw_session.build`, and the file lands in
`<project>/out/` unless `--out` says otherwise. A deliverable, never an input: it cannot change a render's verdict.
"""
from __future__ import annotations

import json
import os
import zipfile

import daw_automation
import daw_session

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'daw', 'export.json')
SCHEMA_DIR = os.path.join(ROOT, 'references', 'data', 'presets', 'daw', 'schema')
DB_PER_UNIT = 1.0


def load_map(path=MAP_PATH):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _safe(name):
    return ''.join(ch if (ch.isalnum() or ch in '-_. ') else '_' for ch in str(name)).strip() or 'track'


def _eq_bands(bands, mapping):
    """Engine EQ bands -> generic Equalizer bands. A type the format has no band for is dropped, not guessed."""
    from dawproject import EqBand, EqBandType
    out, dropped = [], []
    for b in bands or []:
        kind = mapping['eq_band_types'].get(str(b.get('type') or '').lower())
        if not kind:
            dropped.append(dict(band=b, why='no DAWproject band type'))
            continue
        freq = float(b.get('f') or b.get('freq') or 0.0)
        if freq <= 0:
            dropped.append(dict(band=b, why='no frequency'))
            continue
        q = b.get('q')
        q = float(q) if q else float((mapping.get('default_q') or {}).get(kind, 1.0))
        gain = 0.0 if kind in ('highPass', 'lowPass') else float(b.get('gain') or 0.0)
        out.append(EqBand(freq=freq, gain=gain, q=q, enabled=True, band_type=EqBandType(kind)))
    return out, dropped


def _rel(path, base_dir):
    """The audio path as DAWproject wants it: relative to the .dawproject file, forward slashes."""
    return os.path.relpath(os.path.abspath(path), os.path.abspath(base_dir)).replace(os.sep, '/')


def _points(target, unit, time_unit, pts):
    """A Points lane on one channel parameter. `pts` is [(time, value, hold)] from daw_automation.channel_points."""
    from dawproject import AutomationTarget, Interpolation, Points, RealPoint
    return Points(target=AutomationTarget(parameter=target), unit=unit, time_unit=time_unit,
                  points=[RealPoint(time=t, value=v, interpolation=Interpolation.HOLD if hold else Interpolation.LINEAR)
                          for t, v, hold in pts])


def build_project(session, mapping=None, embed=True, include_notes=False, base_dir=None, room_ir=None,
                  lanes_plan=None, lanes_unit='seconds'):
    """The `dawproject.Project` for one session. Returns (project, facts) where facts is what the report counts.

    `lanes_plan` is daw_automation.plan(...): the points each track's channel carries. A track with lanes gets its own
    `Lanes` (track=it) holding its clips and its automation, the layout the DAWproject reference writes."""
    from dawproject import (Application, Arrangement, Audio, BoolParameter, Channel, Clip, Clips, ContentType,
                            DeviceRole, Equalizer, FileReference, Lanes, Marker, Markers, MetaData, MixerRole, Note,
                            Notes, Points, Project, RealParameter, RealPoint, Send, SendType, TimeSignatureParameter,
                            TimeUnit, Transport, Unit, Utility, AutomationTarget, Interpolation)
    mapping = mapping or load_map()
    facts = dict(eq_dropped=[], notes_tracks=0, clips=0, sends=0, tracks=0, markers=0, automation_lanes=0,
                 automation_points=0)
    lanes_plan = lanes_plan or {}
    auto_unit = TimeUnit.BEATS if lanes_unit == 'beats' else TimeUnit.SECONDS
    project = Project()
    project.application = Application(name=mapping['application']['name'],
                                     version=str(mapping['application']['version']))
    tempo_param = RealParameter(value=float(session['bpm']), unit=Unit.BPM)
    ts = session['ts']
    project.transport = Transport(tempo=tempo_param,
                                  time_signature=TimeSignatureParameter(numerator=int(ts[0]),
                                                                       denominator=int(ts[1])))
    master = Utility.create_track('Master', set(), MixerRole.MASTER, 1.0, 0.5)
    master.channel.volume = RealParameter(value=0.0, unit=Unit.DECIBEL)
    # the certified master rides on its own muted track: a reference picture of the render, never a second copy of
    # the mix playing on top of the stems
    reference = Utility.create_track(mapping['master_track']['name'], {ContentType.AUDIO}, MixerRole.REGULAR, 1.0, 0.5)
    reference.channel.volume = RealParameter(value=0.0, unit=Unit.DECIBEL)
    reference.channel.mute = BoolParameter(value=True)
    reference.channel.destination = master.channel
    reference.comment = mapping['master_track']['comment']
    room = Utility.create_track(mapping['room_track']['name'], set(), MixerRole.EFFECT, 1.0, 0.5)
    room.channel.destination = master.channel
    room.comment = mapping['room_track']['comment']
    if session.get('space'):
        space = session['space']
        room.comment = (f"{space.get('name')}: rt60 {space.get('rt60')} s. " + mapping['room_track']['comment'])
    project.structure.extend([master, room, reference])

    lanes = Lanes(time_unit=TimeUnit.SECONDS)
    embedded = {}
    # embed the room impulse response as an audio resource AND reference it from a muted clip on the
    # (already muted) reference track, so the receiving DAW actually imports the IR sample into its pool
    # instead of silently dropping an unreferenced file
    if room_ir is not None and embed:
        room_ir_name, room_ir_bytes = room_ir
        room_ir_entry = f"audio/{len(embedded) + 1:02d}_{_safe(room_ir_name)}"
        embedded[room_ir_bytes] = room_ir_entry
        ir_clips = Clips(time_unit=TimeUnit.SECONDS)
        ir_clips.track = reference
        ir_ref = FileReference(path=room_ir_entry, external=False)
        ir_clip = Clip(time=0.0, duration=1.0, fade_in_time=0.0, fade_out_time=0.0,
                       content=Audio(file=ir_ref), name='Room IR (reference, muted)')
        ir_clips.clips.append(ir_clip)
        lanes.lanes.append(ir_clips)
        reference.comment = (reference.comment or '') + ' | carries the room IR sample for import'
    used_names = set()

    for tr in session['tracks']:
        name = _safe(tr['name'])
        while name in used_names:
            name += ' 2'
        used_names.add(name)
        colour = (mapping.get('track_colors') or {}).get(tr['role'])
        level_db = float(tr.get('level_db', tr['gain_db']))
        track = Utility.create_track(name, {ContentType.AUDIO}, MixerRole.REGULAR,
                                     max(0.0, 10.0 ** (level_db / 20.0)), (float(tr['pan']) + 1.0) / 2.0)
        track.channel.volume = RealParameter(value=round(level_db, 2), unit=Unit.DECIBEL)
        track.channel.pan = RealParameter(value=round((float(tr['pan']) + 1.0) / 2.0, 4), unit=Unit.NORMALIZED)
        track.channel.destination = master.channel
        track.color = colour
        bits = [f"role {tr['role']}"]
        if tr.get('instrument'):
            bits.append(f"instrument {tr['instrument']}")
        if tr.get('library_profile'):
            bits.append(f"library {tr['library_profile']}")
        if tr.get('width'):
            bits.append(f"width {tr['width']:g} (not transferable)")
        if tr.get('spatial'):
            bits.append(f"spatial {json.dumps(tr['spatial'], sort_keys=True)} (not transferable: see spatial.json)")
        if tr.get('staging_db'):
            bits.append(f"level includes {tr['staging_db']:+.1f} dB gain staging")
        if tr.get('bounced'):
            bits.append(f"bounced: {tr['bounced']['why']} printed into the audio; fader, pan and send are live")
        track.comment = '; '.join(bits)
        bands, dropped = _eq_bands(tr.get('eq'), mapping)
        facts['eq_dropped'].extend([dict(track=name, **d) for d in dropped])
        if bands:
            track.channel.devices.append(Equalizer(device_name='EQ', device_role=DeviceRole.AUDIO_FX.value,
                                                   bands=bands))
        send = None
        if float(tr.get('send') or 0.0) > 0.0:
            send = Send(volume=RealParameter(value=round(float(tr['send']), 4), unit=Unit.NORMALIZED),
                        destination=room.channel, type=SendType.POST)
            track.channel.sends.append(send)
            facts['sends'] += 1
        project.structure.append(track)
        facts['tracks'] += 1

        # the track's automation, on the parameters written above; its clips join it in one Lanes for this track
        write = (lanes_plan.get(tr['name']) or {}).get('write') or {}
        targets = dict(gain_db=(track.channel.volume, Unit.DECIBEL), pan=(track.channel.pan, Unit.NORMALIZED),
                       send=((send.volume if send is not None else None), Unit.NORMALIZED))
        track_lanes = None
        for param in daw_automation.CHANNEL_PARAMS:
            pts = write.get(param)
            target, unit = targets[param]
            if not pts or target is None:
                continue
            if track_lanes is None:
                track_lanes = Lanes(track=track)
                lanes.lanes.append(track_lanes)
            track_lanes.lanes.append(_points(target, unit, auto_unit, pts))
            facts['automation_lanes'] += 1
            facts['automation_points'] += len(pts)

        if tr['audio']:
            clips = Clips(time_unit=TimeUnit.SECONDS)
            clips.track = track
            for i, a in enumerate(tr['audio']):
                path = a['path']
                dur = float(a['duration_s'])
                if embed:
                    entry = f"audio/{len(embedded) + 1:02d}_{_safe(os.path.basename(path))}"
                    with open(path, 'rb') as fh:
                        embedded[fh.read()] = entry
                    ref = FileReference(path=entry, external=False)
                else:
                    ref = FileReference(path=_rel(path, base_dir or session['project_dir']), external=True)
                audio = Audio(time_unit=TimeUnit.SECONDS, file=ref, sample_rate=int(a['rate']),
                              channels=int(a['channels']), duration=dur)
                clip = Clip(time=round(float(a['start_s']), 4), duration=round(dur, 4), content=audio,
                            content_time_unit=TimeUnit.SECONDS, name=os.path.basename(path))
                clips.clips.append(clip)
                facts['clips'] += 1
            if track_lanes is not None:                   # the clips first, then the lanes that move them
                track_lanes.lanes.insert(0, clips)
            else:
                lanes.lanes.append(clips)

        if include_notes and tr['notes']:
            notes = Notes(time_unit=TimeUnit.BEATS, track=None, name=f"{name}{mapping['notes_track_suffix']}")
            for n in tr['notes']:
                if not isinstance(n.get('p'), (int, float)):
                    continue
                vel = float(n.get('v', 0.7))
                vel = int(round(vel * 127 if vel <= 1 else vel))
                notes.notes.append(Note(time=float(n['t']), duration=max(0.05, float(n.get('d') or 0.1)),
                                        key=int(n['p']), channel=0, vel=vel))
            if notes.notes:
                notes_track = Utility.create_track(notes.name, {ContentType.NOTES}, MixerRole.REGULAR, 1.0, 0.5)
                notes_track.channel.mute = BoolParameter(value=True)
                notes_track.channel.destination = master.channel
                notes_track.channel.volume = RealParameter(value=0.0, unit=Unit.DECIBEL)
                notes_track.color = colour
                notes_track.comment = 'the written notes, muted: the audio track above is what was rendered'
                # wrap the notes in a Clip: some DAWs (openDAW) only read note content that lives inside a clip,
                # and reject a bare Notes timeline as "content outside of clips"
                end = max(float(n['t']) + max(0.05, float(n.get('d') or 0.1))
                          for n in tr['notes'] if isinstance(n.get('p'), (int, float)))
                note_clip = Clip(time=0.0, duration=round(end, 4), content=notes,
                                 content_time_unit=TimeUnit.BEATS, name=notes.name)
                clips = Clips(time_unit=TimeUnit.BEATS)
                clips.track = notes_track
                clips.clips.append(note_clip)
                notes.track = notes_track
                lanes.lanes.append(clips)
                project.structure.append(notes_track)
                facts['notes_tracks'] += 1

    if session.get('master'):
        path = session['master']
        rate, channels, duration = daw_session._wav_info(path)
        if embed:
            entry = f"audio/00_{_safe(os.path.basename(path))}"
            with open(path, 'rb') as fh:
                embedded[fh.read()] = entry
            ref = FileReference(path=entry, external=False)
        else:
            ref = FileReference(path=_rel(path, base_dir or session['project_dir']), external=True)
        clips = Clips(time_unit=TimeUnit.SECONDS)
        clips.track = reference
        clips.clips.append(Clip(time=0.0, duration=duration, content_time_unit=TimeUnit.SECONDS,
                                content=Audio(time_unit=TimeUnit.SECONDS, file=ref, sample_rate=rate,
                                              channels=channels, duration=duration),
                                name=os.path.basename(path)))
        lanes.lanes.append(clips)
        facts['clips'] += 1

    project.arrangement = Arrangement(lanes=lanes)
    all_markers = list(session['markers'] or [])
    # add an entry marker per instrument so non-musicians can follow who plays when
    for tr in session['tracks']:
        audio = tr.get('audio') or []
        if not audio:
            continue
        first_start = min(float(a.get('start_s', 0.0)) for a in audio)
        beat = first_start * float(session['bpm']) / 60.0
        all_markers.append(dict(beat=round(beat, 6), name=f"Enter: {tr['name']}"))
    if all_markers:
        project.arrangement.markers = Markers(time_unit=TimeUnit.BEATS,
                                              markers=[Marker(time=round(m['beat'], 6), name=m['name'])
                                                       for m in all_markers])
    facts['markers'] = len(all_markers)
    if len(session['tempo_points']) > 1:      # a ritardando: set_tempo points at their beats
        project.arrangement.tempo_automation = Points(
            target=AutomationTarget(parameter=tempo_param), unit=Unit.BPM, time_unit=TimeUnit.BEATS,
            points=[RealPoint(time=beat, value=bpm, interpolation=Interpolation.LINEAR)
                    for beat, bpm in session['tempo_points']])
    facts['embedded'] = embedded
    return project, facts


def _validate(path):
    """Validate the archive's XML against the DAWproject schema, from this repository's own copy.

    `DawProject.validate` looks for the schema beside site-packages, where pip does not put it; the schema is data
    here (`references/data/presets/daw/schema/`, MIT, from bitwig/dawproject), so an install cannot lose it.
    """
    from lxml import etree as ET
    problems = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for member, schema_file in (('project.xml', 'Project.xsd'), ('metadata.xml', 'MetaData.xsd')):
            if member not in names:
                problems.append(f'{member} missing from the archive')
                continue
            try:
                schema = ET.XMLSchema(ET.parse(os.path.join(SCHEMA_DIR, schema_file)))
                schema.assertValid(ET.fromstring(z.read(member)))
            except Exception as exc:
                problems.append(f'{member}: {exc}')
        for name in names:
            if name.startswith('audio/'):
                continue
            if not name.endswith('.xml'):
                problems.append(f'unexpected entry {name}')
    return problems


def _room_ir(project_dir):
    """Generate the room's impulse response as a WAV (bytes) for DAW-side convolution.

    Returns (filename, bytes) or None when the project has no space preset or generation fails.
    The IR is the same one the engine renders with, so loading it into a convolution reverb on the
    Room bus reproduces the engine's space.
    """
    import glob
    import io
    import json
    import os

    spaces_dir = os.path.join(project_dir, 'presets', 'spaces')
    if not os.path.isdir(spaces_dir):
        return None
    files = sorted(glob.glob(os.path.join(spaces_dir, '*.json')))
    if not files:
        return None
    try:
        with open(files[0], encoding='utf-8') as fh:
            cfg = json.load(fh)
        sys_path_added = False
        import sys
        scripts_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
            sys_path_added = True
        try:
            from mix_engine.dsp_utils import make_ir
            from scipy.io import wavfile
        finally:
            if sys_path_added:
                sys.path.remove(scripts_dir)
        ir = make_ir(cfg, sr=44100, seed=3)
        buf = io.BytesIO()
        wavfile.write(buf, 44100, ir.astype('float32'))
        base = os.path.splitext(os.path.basename(files[0]))[0]
        return f'{base}_ir.wav', buf.getvalue()
    except Exception:
        return None


def _read_audio(path):
    """(frames, 2) float32 and its rate."""
    import numpy as np
    import soundfile as sf
    x, sr = sf.read(path, dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return np.ascontiguousarray(x[:, :2]), int(sr)


def _fx_lane_params(score, name):
    """The `fx.<i>.<p>` lanes the score writes for one part."""
    block = ((score or {}).get('automation') or {}).get(name) or {}
    return sorted(k for k in block if str(k).startswith('fx.'))


def bounce_reason(tr, score=None):
    """Why a part has to be printed (its own effects), or None when the channel can carry it as it is."""
    spec = tr.get('spec') or {}
    why = []
    if spec.get('fx'):
        kinds = [str(e.get('type')) for e in spec['fx'] if isinstance(e, dict) and e.get('type')]
        why.append('effects ' + ', '.join(kinds) if kinds else 'its effects chain')
    if spec.get('saturation'):
        why.append('saturation')
    lanes = _fx_lane_params(score, tr['name'])
    if lanes and not spec.get('fx'):
        why.append('effect lanes ' + ', '.join(lanes))
    return ' and '.join(why) or None


def bounce_track(tr, out_dir, fx_lanes_s=None, process=None, tail_s=6.0):
    """Print one part's stem through the render's chain up to the fader; returns the printed audio refs.

    The stem is put back on the piece's clock (padded by its `start_s`, as the render holds it), runs through
    `process_chain` with the fader at 0 dB, no fades and no level lane (those stay live on the channel), then the lead
    is cut off again so the clip starts where the stem did. `tail_s` of silence lets a delay or a shimmer ring out;
    whatever stays silent of it is trimmed. `fx_lanes_s` ({'fx.0.wet_db': [[t, v, shape]], ...}) are printed in."""
    import numpy as np
    import soundfile as sf
    if process is None:
        from mix_engine.chains import process_chain as process
    spec = dict(tr.get('spec') or {})
    spec.update(gain_db=0.0, fade_in_s=0.0, fade_out_s=0.0, intro_outro_boost_db=0.0)
    spec['_lanes'] = dict(fx_lanes_s or {})
    os.makedirs(out_dir, exist_ok=True)
    refs = []
    for i, a in enumerate(tr['audio']):
        x, sr = _read_audio(a['path'])
        lead = int(round(max(0.0, float(a['start_s'])) * sr))
        n = len(x)
        x = np.pad(x, ((lead, int(round(tail_s * sr))), (0, 0)))
        y = np.asarray(process(tr['name'], x, spec, sr), dtype=np.float32)[lead:]
        loud = np.flatnonzero(np.max(np.abs(y), axis=1) > 1e-5)      # -100 dBFS: the tail that still sounds
        end = max(n, int(loud[-1]) + 1 if loud.size else n)
        y = y[:end]
        suffix = f'_{i + 1}' if len(tr['audio']) > 1 else ''
        path = os.path.join(out_dir, f"{_safe(tr['name'])}{suffix}.wav")
        sf.write(path, y, sr, subtype='FLOAT')
        refs.append(dict(a, path=path, duration_s=len(y) / float(sr), rate=sr, channels=2, printed=True))
    return refs


def prepare_tracks(session, out, lanes_s=None, process=None, stage=None, tail_s=6.0):
    """Give each part the render's level, and print the parts that run the engine's own effects.

    Sets `level_db` (the channel level: the part's level plus its gain staging) on every part with one stem, and for a
    part that needs a bounce replaces its clips with the printed files in `<out name>.bounced/` beside the export and
    clears its EQ (printed). Returns (bounced, warnings). `process` and `stage` default to the render's own
    `chains.process_chain` and `chains.staged_gain`; a missing engine leaves the parts dry and says so."""
    bounced, warnings = [], []
    score = session.get('score') or {}
    out_dir = (out[:-len('.dawproject')] if out.endswith('.dawproject') else out) + '.bounced'
    try:
        if process is None or stage is None:
            from mix_engine import chains
            process = process or chains.process_chain
            stage = stage or chains.staged_gain
    except Exception as exc:
        warnings.append(f'mix engine unavailable ({exc}): levels are the mix levels without gain staging, and parts '
                        'with their own effects are exported dry')
        return bounced, warnings
    for tr in session['tracks']:
        tr['level_db'] = float(tr['gain_db'])
        stems = [a for a in tr['audio'] if a.get('kind') == 'stem']
        if not tr.get('spec') or len(stems) != 1 or len(tr['audio']) != 1:
            continue                     # component parts and hits: the render levels them on their own path
        why = bounce_reason(tr, score)
        try:
            if why:
                fx_lanes = {k: v for k, v in ((lanes_s or {}).get(tr['name']) or {}).items() if k.startswith('fx.')}
                tr['audio'] = bounce_track(tr, out_dir, fx_lanes, process=process, tail_s=tail_s)
                tr['bounced'] = dict(why=why, eq_printed=len(tr['eq']), files=[a['path'] for a in tr['audio']])
                tr['eq'] = []
                bounced.append(dict(track=tr['name'], why=why, files=tr['bounced']['files']))
            else:
                x, sr = _read_audio(stems[0]['path'])
                _x, _l, g = stage(x, tr['spec'], sr)
                tr['staging_db'] = round(float(g), 2)
                tr['level_db'] = round(float(tr['gain_db']) + tr['staging_db'], 2)   # as the channel writes it
        except Exception as exc:
            warnings.append(f"{tr['name']}: {'bounce' if why else 'gain staging'} failed ({exc}); exported "
                            f"{'dry' if why else 'at the mix level'}")
    return bounced, warnings


def _follower_stems(session):
    """{part: audio from 0 s} for modifier followers, and its rate. Only read when a follower needs it."""
    import numpy as np
    stems, rate = {}, None
    for tr in session['tracks']:
        for a in tr['audio']:
            if a.get('kind') != 'stem':
                continue
            try:
                x, sr = _read_audio(a['path'])
            except Exception:
                continue
            if rate not in (None, sr):
                continue
            rate = sr
            stems[tr['name']] = np.pad(x, ((int(round(float(a['start_s']) * sr)), 0), (0, 0)))
    return stems, rate or 48000


def spatial_sidecar(session):
    """What the format cannot carry, written down: the room and every track's 3D placement."""
    return dict(title=session['title'], space=session.get('space') or {},
                note='The 3D and the room are already in the rendered audio. DAWproject has no spatial or room '
                     'element, so these settings are documentation, not importable state.',
                tracks=[dict(track=tr['name'], spatial=tr['spatial'], width=tr['width'],
                             library_profile=tr['library_profile'])
                        for tr in session['tracks'] if tr['spatial'] or tr['width'] or tr['library_profile']])


def export(project_dir, out=None, embed=False, include_notes=False, target='safe', score=None):
    """Write `<project>/out/<project>.dawproject` (or `out`) and the report beside it. Returns the report dict."""
    from dawproject import DawProject, MetaData
    mapping = load_map()
    session = daw_session.build(project_dir, score=score)
    project_dir = session['project_dir']
    # a piece that has not been rendered has no stems: the notes are the only content it can hand over, so they are
    # written without being asked for (an empty session would be a worse answer than a muted notes one)
    notes_implied = bool(not include_notes and session['tracks']
                         and not any(tr['audio'] for tr in session['tracks']))
    include_notes = include_notes or notes_implied
    out = out or os.path.join(project_dir, 'out', os.path.basename(project_dir) + '.dawproject')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    # generate the room impulse response as a WAV first, so it can be embedded AND referenced (imported)
    room_ir = _room_ir(project_dir)
    room_ir_name = None
    if room_ir is not None:
        room_ir_name, room_ir_bytes = room_ir
        room_ir_path = os.path.join(os.path.dirname(os.path.abspath(out)), room_ir_name)
        with open(room_ir_path, 'wb') as fh:
            fh.write(room_ir_bytes)
    # the moving settings, on the render's clock; then the render's levels, and a print of every part that runs the
    # engine's own effects (its fx lanes go into that print); then which lane lands on which channel parameter
    score = session.get('score') or {}
    followers, rate = _follower_stems(session) if daw_automation.needs_followers(score) else (None, 48000)
    auto = daw_automation.score_lanes(score, stems=followers, sr=rate,
                                      statics={tr['name']: {'pan': float(tr['pan'])} for tr in session['tracks']})
    fx_lanes = auto['lanes'] if auto['time_unit'] == 'seconds' else {}
    bounced, bounce_warnings = prepare_tracks(session, out, fx_lanes)
    session['warnings'].extend(bounce_warnings)
    lanes_plan = daw_automation.plan(session, auto['lanes'])
    project, facts = build_project(session, mapping, embed=embed, include_notes=include_notes,
                                  base_dir=os.path.dirname(os.path.abspath(out)), room_ir=room_ir if embed else None,
                                  lanes_plan=lanes_plan, lanes_unit=auto['time_unit'])
    embedded = facts['embedded']
    metadata = MetaData(title=session['title'], artist=session['artist'] or None,
                        comment='Exported from the music-generator engine: levels, pan, sends, EQ, level/pan/send '
                                'automation, markers, tempo and meter. Parts with the engine\'s own effects are '
                                'bounced with them printed. The room and the 3D are in the audio.')
    DawProject.save(project, metadata, embedded, out)
    facts['embedded'] = embedded
    problems = _validate(out)
    reload_ok, reload_tracks = False, 0
    try:
        again = DawProject.load_project(out)
        reload_ok, reload_tracks = True, len(again.structure)
    except Exception as exc:
        problems.append(f'reload failed: {exc}')
    sidecar = out[:-len('.dawproject')] + '.spatial.json' if out.endswith('.dawproject') else out + '.spatial.json'
    sc = spatial_sidecar(session)
    if room_ir_name is not None:
        sc['room_ir'] = room_ir_name
        sc['room_ir_note'] = ('Load this IR into a convolution reverb on the Room bus in your DAW; '
                              'the per-stem sends are already wired to that bus at the engine levels.')
    with open(sidecar, 'w', encoding='utf-8', newline='') as fh:
        json.dump(sc, fh, indent=2)
    report = dict(file=os.path.abspath(out), bytes=os.path.getsize(out), target=target, embedded=bool(embed),
                  tracks=facts['tracks'], clips=facts['clips'], markers=facts['markers'],
                  sends=facts['sends'], notes_tracks=facts['notes_tracks'], notes_implied=notes_implied,
                  bpm=session['bpm'], time_signature=session['ts'], meter_plan=len(session['meter_plan']),
                  tempo_points=len(session['tempo_points']),
                  validated=not problems, problems=problems, reloaded=reload_ok, reload_tracks=reload_tracks,
                  spatial_sidecar=os.path.abspath(sidecar),
                  room_ir=room_ir_name,
                  automation=dict(time_unit=auto['time_unit'], lanes=facts['automation_lanes'],
                                  points=facts['automation_points'], notes=auto['notes'],
                                  tracks={name: dict(written={p: len(v) for p, v in rec['write'].items()},
                                                     printed=rec['print'],
                                                     skipped=[dict(param=p, why=w) for p, w in rec['skip']])
                                          for name, rec in lanes_plan.items()}),
                  bounced=bounced,
                  staging_db={tr['name']: tr['staging_db'] for tr in session['tracks'] if 'staging_db' in tr},
                  exact=['track names and colours', 'clip placement from stems.json (start_s)',
                         'channel level in dB (mix level plus gain staging) and pan', 'room send level',
                         'level, pan and room-send automation and modifiers, on the render clock',
                         'section and hit markers', 'tempo and meter map', 'master render as a muted reference',
                         'parts with the engine\'s own effects, bounced through the render chain'],
                  approximated=list(mapping.get('approximations') or []),
                  dropped=list(mapping.get('no_equivalent') or []),
                  eq_dropped=facts['eq_dropped'], warnings=session['warnings'], sources=session['sources'])
    with open(out[:-len('.dawproject')] + '.daw.export.json' if out.endswith('.dawproject')
              else out + '.daw.export.json', 'w', encoding='utf-8', newline='') as fh:
        json.dump(report, fh, indent=2)
    return report


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Export a project as a DAWproject session')
    ap.add_argument('project')
    ap.add_argument('--out', default=None, help='output file (default <project>/out/<project>.dawproject)')
    ap.add_argument('--score', default=None)
    ap.add_argument('--embed', action='store_true',
                    help='copy the audio into the file (portable, large); default points at the project audio')
    ap.add_argument('--web', action='store_true',
                    help='target a web DAW (e.g. OpenDAW): implies --embed, because web DAWs reject external audio files')
    ap.add_argument('--notes', action='store_true', help='also write the written notes as muted notes tracks')
    ap.add_argument('--check', action='store_true', help='describe what would be written and stop')
    a = ap.parse_args(argv)
    if a.web:
        a.embed = True
    if a.check:
        print(daw_session.describe(daw_session.build(a.project, a.score)))
        return 0
    report = export(a.project, out=a.out, embed=a.embed, include_notes=a.notes, score=a.score)
    print(f"{report['file']} ({report['bytes'] / 1e6:.2f} MB)")
    print(f"  {report['tracks']} track(s), {report['clips']} clip(s), {report['sends']} send(s), "
          f"{report['markers']} marker(s), {report['bpm']:g} bpm {'/'.join(map(str, report['time_signature']))}")
    print(f"  schema valid: {report['validated']}  reload: {report['reloaded']} ({report['reload_tracks']} tracks)")
    au = report['automation']
    if au['lanes'] or au['notes']:
        print(f"  automation: {au['lanes']} lane(s), {au['points']} point(s), in {au['time_unit']}")
    for name, rec in au['tracks'].items():
        for item in rec['skipped']:
            print(f"  [skip] {name} {item['param']}: {item['why']}")
    for note in au['notes']:
        print(f'  [auto] {note}')
    for b in report['bounced']:
        print(f"  [bounce] {b['track']}: {b['why']} printed")
    if not report['embedded']:
        print('  note: audio is referenced externally. Web DAWs such as OpenDAW reject external audio files '
              '("File cannot be external") and will show an empty timeline; re-run with --embed (or --web) for those.')
    for problem in report['problems']:
        print(f'  [FAIL] {problem}')
    for item in report['dropped']:
        print(f"  [drop] {item['engine']}: {item['reason']}")
    return 0 if report['validated'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
