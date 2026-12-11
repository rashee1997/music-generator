#!/usr/bin/env python3
"""adopt_media.py - Adopt any MIDI file (.mid/.midi) or any audio/sound file into a project.

Usage:
  python scripts/adopt_media.py midi path/to/file.mid --project projects/<name>
  python scripts/adopt_media.py sound path/to/sound.mp3 --project projects/<name> --role texture --add-to-score
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _slug(name):
    s = re.sub(r'[^a-z0-9_]+', '_', str(name or '').lower()).strip('_')
    return s or 'part'


def adopt_midi(midi_path, project_dir, out_score=None, role_override=None):
    """Convert any .mid/.midi file into a project score JSON."""
    import pretty_midi
    import soundbank

    midi_path = os.path.abspath(midi_path)
    project_dir = os.path.abspath(project_dir)
    pm = pretty_midi.PrettyMIDI(midi_path)
    tpq = float(pm.resolution or 480)
    beat_of = lambda sec: float(pm.time_to_tick(sec)) / tpq

    tempos_t, tempos_bpm = pm.get_tempo_changes()
    bpm = round(float(tempos_bpm[0]), 3) if len(tempos_bpm) else 120.0
    tempo_points = []
    if len(tempos_bpm) > 1:
        for ts_s, b_val in zip(tempos_t, tempos_bpm):
            tempo_points.append([round(beat_of(float(ts_s)), 4), round(float(b_val), 3)])

    ts_list = pm.time_signature_changes
    ts = [int(ts_list[0].numerator), int(ts_list[0].denominator)] if ts_list else [4, 4]

    gm_by_prog = {v[1]: k for k, v in soundbank.GM.items() if isinstance(v, (tuple, list)) and len(v) >= 2}
    tracks = []
    used_names = set()
    for i, inst in enumerate(pm.instruments):
        if not inst.notes:
            continue
        base = _slug(inst.name or ('drums' if inst.is_drum else f'track_{i + 1}'))
        tname = base
        k = 2
        while tname in used_names:
            tname = f'{base}_{k}'
            k += 1
        used_names.add(tname)

        gm_name = 'drums' if inst.is_drum else gm_by_prog.get(int(inst.program), 'acoustic_grand_piano')
        if role_override:
            role = role_override
        elif inst.is_drum:
            role = 'drum'
        else:
            from mix_engine.placement import guess_role
            role = guess_role(f'{tname} {gm_name}')

        notes = []
        for n in sorted(inst.notes, key=lambda x: (x.start, x.pitch)):
            b0 = beat_of(float(n.start))
            b1 = beat_of(float(n.end))
            notes.append(dict(
                t=round(max(0.0, b0), 4),
                d=round(max(0.02, b1 - b0), 4),
                p=int(n.pitch),
                v=int(max(1, min(127, n.velocity))),
            ))
        tracks.append(dict(name=tname, instrument=gm_name, role=role, notes=notes))

    if not tracks:
        raise ValueError(f'{midi_path}: MIDI file contains no notes')

    stem = _slug(os.path.splitext(os.path.basename(midi_path))[0])
    score_path = out_score or os.path.join(project_dir, 'scores', f'{stem}.json')
    os.makedirs(os.path.dirname(score_path), exist_ok=True)
    score = dict(
        title=os.path.splitext(os.path.basename(midi_path))[0],
        bpm=bpm,
        ts=ts,
        key='C',
        mode='major',
        tracks=tracks,
    )
    if tempo_points:
        score['tempo_points'] = tempo_points
    with open(score_path, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    return score_path, score


def adopt_sound(audio_path, project_dir, name=None, role='texture', source='user',
                licence='user-supplied', add_to_score=None, at_beats=0.0):
    """Adopt any audio/sound file into <project>/stems/custom/ + presets/instruments/<name>.json."""
    import audio_clip
    import soundfile as sf

    audio_path = os.path.abspath(audio_path)
    project_dir = os.path.abspath(project_dir)
    pname = _slug(name or os.path.splitext(os.path.basename(audio_path))[0])
    sr = 44100
    x = audio_clip.load(audio_path, sr)
    dur_s = len(x) / float(sr)

    custom_dir = os.path.join(project_dir, 'stems', 'custom')
    os.makedirs(custom_dir, exist_ok=True)
    wav_path = os.path.join(custom_dir, f'{pname}.wav')
    sf.write(wav_path, x, sr, subtype='FLOAT')

    preset_dir = os.path.join(project_dir, 'presets', 'instruments')
    os.makedirs(preset_dir, exist_ok=True)
    preset_path = os.path.join(preset_dir, f'{pname}.json')
    preset = dict(
        name=pname,
        role=role,
        audio=dict(file=f'stems/custom/{pname}.wav', source=source, licence=licence),
    )
    with open(preset_path, 'w', encoding='utf-8') as fh:
        json.dump(preset, fh, indent=2, ensure_ascii=False)
        fh.write('\n')

    if add_to_score:
        with open(add_to_score, encoding='utf-8') as fh:
            sc = json.load(fh)
        bpm = float(sc.get('bpm') or 120.0)
        d_beats = round(dur_s * bpm / 60.0, 4)
        sc.setdefault('tracks', []).append(dict(
            name=pname,
            instrument=f'audio:{pname}',
            role=role,
            notes=[dict(t=round(float(at_beats), 4), d=max(0.25, d_beats), p=60, v=1.0)],
        ))
        with open(add_to_score, 'w', encoding='utf-8') as fh:
            json.dump(sc, fh, indent=2, ensure_ascii=False)
            fh.write('\n')
    return dict(preset=preset_path, wav=wav_path, duration_s=round(dur_s, 3))


def main(argv=None):
    ap = argparse.ArgumentParser(description='Adopt any MIDI or audio/sound file into a project')
    sub = ap.add_subparsers(dest='cmd', required=True)
    pm = sub.add_parser('midi', help='Convert any .mid/.midi into scores/<name>.json')
    pm.add_argument('file')
    pm.add_argument('--project', required=True)
    pm.add_argument('--out', default=None)
    pm.add_argument('--role', default=None)

    ps = sub.add_parser('sound', help='Adopt any audio file (.wav/.mp3/.flac/.ogg/.m4a) as audio:<name>')
    ps.add_argument('file')
    ps.add_argument('--project', required=True)
    ps.add_argument('--name', default=None)
    ps.add_argument('--role', default='texture')
    ps.add_argument('--source', default='user')
    ps.add_argument('--licence', default='user-supplied')
    ps.add_argument('--add-to-score', default=None)
    ps.add_argument('--at-beats', type=float, default=0.0)

    a = ap.parse_args(argv)
    if a.cmd == 'midi':
        sp, sc = adopt_midi(a.file, a.project, out_score=a.out, role_override=a.role)
        print(f'[adopt] MIDI -> {sp} ({len(sc["tracks"])} tracks, {sc["bpm"]} bpm)')
    else:
        res = adopt_sound(a.file, a.project, name=a.name, role=a.role, source=a.source,
                          licence=a.licence, add_to_score=a.add_to_score, at_beats=a.at_beats)
        print(f'[adopt] sound -> {res["preset"]} ({res["duration_s"]} s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
