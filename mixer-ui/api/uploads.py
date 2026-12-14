"""uploads.py - a recorded part the user drops on the page becomes a part of the project.

  <project>/stems/custom/<name>.wav           the file as it was dropped (decoded and written as float WAV, its own rate)
  <project>/presets/instruments/<name>.json   {"audio": {"file", "source", "licence"}, ...}: the sound lives in a preset
  the score                                   a track {"instrument": "audio:<name>", "role", "notes": [one clip]}

The engine plays it with scripts/audio_clip.py (each note is one clip), so a render puts it into stems/<name>.wav and
the mix treats it like every other stem: its effects, EQ and place are the mix preset's and its preset's, saved by the
page as for any part. The source and licence are asked at the drop and written into the preset, as the engine requires
for any recorded file. Every file replaced is backed up to .ui_backups/ first.
"""
import io
import os
import re
import shutil
import time

from common import ENGINE_LOCK, _load_json, _show, _write_json
from projects import pick_score, project_dir

MAX_BYTES = 512 * 1024 * 1024
NAME = re.compile(r'^[a-z][a-z0-9_]{0,39}$')


def _beat_at(tm, sec, hi):
    """The beat at `sec` (the inverse of tm.sec, by bisection: the tempo map only goes beats -> seconds)."""
    lo = 0.0
    while float(tm.sec(hi)) < sec and hi < 1e6:
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        if float(tm.sec(mid)) < sec:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def add_recording(pid, data, q):
    """q: name, role, start (beats), source, licence, filename, score, lane?. Returns {ok, track, file, problems}.

    `lane` (voice | music | sfx | ambience | auto) says where the part goes. "auto" classifies the file
    (voice_engine/classify.py: its sound, its name, a sidecar beside it); when the guess is unsure the answer is
    {ok: false, needs: ["lane"], guess} and nothing is written, so the page asks the person "Voice, music or SFX?".
    The lane is saved on the part (`lane`, and `lane_by`: person | sidecar | analysis), and a voice lands as a voice
    part (voice:<name>) with the speech or singing preset. No lane keeps the old behaviour (the role decides)."""
    pdir = project_dir(pid)
    name = (q.get('name') or '').strip().lower().replace(' ', '_').replace('-', '_')
    role = (q.get('role') or 'melody').strip()
    source, licence = (q.get('source') or '').strip(), (q.get('licence') or '').strip()
    problems = []
    if not NAME.match(name):
        problems.append('name: a lowercase word of letters, digits and _ (up to 40), starting with a letter')
    if not source or not licence:
        problems.append('a recorded file states its source and its licence (the engine refuses one without)')
    if not data:
        problems.append('the file is empty')
    if len(data) > MAX_BYTES:
        problems.append(f'the file is larger than {MAX_BYTES // 2 ** 20} MB')
    try:
        start = max(0.0, float(q.get('start') or 0.0))
    except ValueError:
        problems.append('start must be a beat number')
        start = 0.0
    try:
        import roles
        role = roles.canonical(role)
    except Exception as exc:
        problems.append(f'role: {exc}')
    import soundfile as sf
    try:
        x, fs = sf.read(io.BytesIO(data), dtype='float32', always_2d=True)
    except Exception as exc:
        import tempfile
        ext = os.path.splitext(q.get('filename') or '')[1] or '.bin'
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
            tf.write(data)
            tmp_in = tf.name
        try:
            import audio_clip
            fs = 44100
            x = audio_clip.load(tmp_in, fs)
        except Exception as exc2:
            problems.append(f'the file is not audio the engine can read: {exc} / {exc2}')
            x, fs = None, 0
        finally:
            if os.path.exists(tmp_in):
                os.remove(tmp_in)
    if problems:
        return dict(ok=False, problems=problems)
    lane_q = str(q.get('lane') or '').strip().lower()
    lane = None
    if lane_q:
        from voice_engine import classify
        if lane_q != 'auto' and lane_q not in classify.LANES:
            return dict(ok=False, problems=[f'lane: one of {", ".join(classify.LANES)} or auto'])
        lane = classify.classify(x, fs, name=q.get('filename') or name, tags=str(q.get('tags') or '').split(','),
                                 lane=None if lane_q == 'auto' else lane_q)
        if lane['confidence'] < classify.ASK_BELOW:
            return dict(ok=False, needs=['lane'], guess=lane['lane'], confidence=lane['confidence'], why=lane['why'],
                        problems=[f'not sure whether this is a voice, music or an effect (best guess {lane["lane"]}, '
                                  f'{int(round(100 * lane["confidence"]))}% sure): say which'])
        if classify.ROLE.get(lane['lane']):
            role = classify.ROLE[lane['lane']]
    with ENGINE_LOCK:
        import presets
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            score_path, _ = pick_score(pdir, q.get('score'))
            if not score_path:
                return dict(ok=False, problems=['the project has no score to add the part to'])
            score = _load_json(score_path, {}) or {}
            names = {str(t.get('name')) for t in score.get('tracks') or []}
            if name in names:
                return dict(ok=False, problems=[f'the score already has a part called {name}'])
            pre_path = os.path.join(pdir, 'presets', 'instruments', f'{name}.json')
            if os.path.exists(pre_path) or presets.exact('instruments', name):
                return dict(ok=False, problems=[f'an instrument preset called {name} exists: choose another name'])
            from humanize_engine.timemap import tempo_map_for
            tm = tempo_map_for(score)
            length_s = len(x) / fs
            d = _beat_at(tm, float(tm.sec(start)) + length_s, start + 8.0) - start
        finally:
            presets.reset_projects()
    wav = os.path.join(pdir, 'stems', 'custom', f'{name}.wav')
    os.makedirs(os.path.dirname(wav), exist_ok=True)
    sf.write(wav, x, fs, subtype='FLOAT')
    preset = dict(
        name=name,
        summary=f'A recorded part brought by the user ({q.get("filename") or "dropped file"}), played as it is: '
                'the engine places it, the mix treats it (audio_clip.py).',
        audio=dict(file=os.path.relpath(wav, pdir).replace(os.sep, '/'), source=source, licence=licence,
                   original=q.get('filename') or None, seconds=round(length_s, 3), sample_rate=int(fs),
                   channels=int(x.shape[1])),
        gain_db=0.0, spatial=dict(azimuth=0.0, elevation=0.0, distance=1.5))
    stamp = time.strftime('%Y%m%d-%H%M%S')
    bdir = os.path.join(pdir, '.ui_backups', stamp)
    os.makedirs(os.path.join(bdir, os.path.dirname(os.path.relpath(score_path, pdir))), exist_ok=True)
    shutil.copy2(score_path, os.path.join(bdir, os.path.relpath(score_path, pdir)))
    _write_json(pre_path, preset)
    part = dict(name=name, instrument=f'audio:{name}', role=role, notes=[dict(t=round(start, 4), d=round(d, 4), p=60, v=1.0)])
    if lane:
        part.update(lane=lane['lane'], lane_by=lane['by'])
        if lane['lane'] == 'voice':
            from voice_engine import classify
            part.update(instrument=f'voice:{name}', voice=classify.default_voice_preset(lane.get('sung')))
    score.setdefault('tracks', []).append(part)
    _write_json(score_path, score)
    return dict(ok=True, problems=[], track=name, lane=(lane or {}).get('lane'), lane_why=(lane or {}).get('why'),
                voice=part.get('voice'), written=[_show(wav, pdir), _show(pre_path, pdir), _show(score_path, pdir)],
                seconds=round(length_s, 3), beats=round(d, 3))
