# SPDX-License-Identifier: AGPL-3.0-or-later
"""voicepanel.py - the voice presets in the mixer: listed in the Browser, dragged onto a recorded part, and the
part's voice measured in words.

  GET  /api/project/<p>/voice/presets   [{name, character, use, target, duck}] (references/data/presets/voice/ and the
                                        project's own presets/voice/)
  POST /api/project/<p>/voice/apply     {track, preset, score?}: the recorded part becomes a voice part (voice:<its
                                        recording>) treated by that preset; heard after the next render
  POST /api/project/<p>/voice/check     {track}: the part's rendered stem measured against its preset (voice_engine)
  POST /api/project/<p>/voice/lane      {track, lane}: move a recorded part to another lane (voice, music, sfx,
                                        ambience); the person's choice is saved on the part (lane_by "person")
"""
import os

from common import _show, load_json_strict, write_all
from projects import pick_score, project_dir


def _with(pdir, fn):
    """`fn()` with the project's own presets in reach (presetlib's lock: the preset search path is shared)."""
    import presetlib
    return presetlib._with(pdir, fn)


def catalog(pid):
    pdir = project_dir(pid)
    return _with(pdir, lambda: _catalog(pdir))


def _catalog(pdir):
    from voice_engine import preset as voice_preset
    items = []
    for name, p in sorted(voice_preset.load_all().items()):
        t = p.get('target') or {}
        d = p.get('duck') or {}
        items.append(dict(name=name, character=p.get('character'), use=p.get('use'),
                          target=dict(lufs=t.get('lufs'), true_peak_db=t.get('true_peak_db'), source=t.get('source')),
                          duck=dict(enabled=bool(d.get('enabled')), target_lu=d.get('target_lu')),
                          origin='project' if str(p.get('_source', '')).startswith(pdir) else 'library'))
    return dict(items=items)


def apply(pid, body):
    pdir = project_dir(pid)
    import presets
    name = str(body.get('preset') or '').strip()
    if _with(pdir, lambda: presets.find_voice(name)) is None:
        return dict(ok=False, problems=[f'no voice preset "{name}"'])
    score_path, _ = pick_score(pdir, body.get('score') or None)
    if not score_path:
        return dict(ok=False, problems=['the project has no score'])
    score = load_json_strict(score_path, {}) or {}
    track = str(body.get('track') or '')
    t = next((t for t in score.get('tracks') or [] if isinstance(t, dict) and t.get('name') == track), None)
    inst = str((t or {}).get('instrument', ''))
    if t is None or not inst.lower().startswith(('audio:', 'voice:')):
        return dict(ok=False, problems=[f'"{track}" is not a recorded part: a voice preset treats a recording '
                                        '(record or import the voice first, then drop the preset on it)'])
    before = (inst, t.get('voice'))
    t['instrument'] = 'voice:' + inst.split(':', 1)[1]
    t['voice'] = name
    t['role'] = 'vocal'
    t['lane'], t['lane_by'] = 'voice', 'person'
    write_all(pdir, {score_path: score})
    return dict(ok=True, track=track, instrument=t['instrument'], preset=name, score=_show(score_path, pdir),
                note=f'{track}: {before[0]} ({before[1] or "no voice preset"}) -> {t["instrument"]} ({name}); render to hear it')


def check(pid, body):
    pdir = project_dir(pid)
    return _with(pdir, lambda: _check(pdir, body))


def _check(pdir, body):
    import soundfile as sf
    from voice_engine import measure, preset as voice_preset
    track = str(body.get('track') or '')
    stem = os.path.join(pdir, 'stems', f'{track}.wav')
    if not track or os.sep in track or '/' in track or not os.path.isfile(stem):
        return dict(ok=False, problems=[f'no rendered stem for "{track}": render first'])
    score_path, _ = pick_score(pdir, body.get('score') or None)
    score = (load_json_strict(score_path, {}) or {}) if score_path else {}
    t = next((t for t in score.get('tracks') or [] if isinstance(t, dict) and t.get('name') == track), {})
    vp = voice_preset.for_track(t)
    x, sr = sf.read(stem, dtype='float32', always_2d=True)
    rep = measure.report(x, sr, limits=vp.get('checks'), target=vp.get('target'))
    return dict(ok=True, track=track, preset=vp.get('name'), passed=rep['passed'], words=rep['words_out'],
                checks=rep['checks'])


def lane(pid, body):
    """Move a recorded part to another lane. The lane decides the instrument prefix (voice: for voice, audio: for the
    rest) and the role the mix gives it; the choice is the person's, so it is kept over any later guess."""
    from voice_engine import classify
    pdir = project_dir(pid)
    want = str(body.get('lane') or '').strip().lower()
    if want not in classify.LANES:
        return dict(ok=False, problems=[f'lane must be one of {", ".join(classify.LANES)}'])
    score_path, _ = pick_score(pdir, body.get('score') or None)
    if not score_path:
        return dict(ok=False, problems=['the project has no score'])
    score = load_json_strict(score_path, {}) or {}
    track = str(body.get('track') or '')
    t = next((t for t in score.get('tracks') or [] if isinstance(t, dict) and t.get('name') == track), None)
    inst = str((t or {}).get('instrument', ''))
    if t is None or not inst.lower().startswith(('audio:', 'voice:')):
        return dict(ok=False, problems=[f'"{track}" is not a recorded part: only recordings move between lanes'])
    bare = inst.split(':', 1)[1]
    was = t.get('lane') or ('voice' if inst.lower().startswith('voice:') else 'music')
    if want == 'voice':
        t['instrument'] = 'voice:' + bare
        t.setdefault('voice', classify.default_voice_preset(False))
    else:
        t['instrument'] = 'audio:' + bare
        t.pop('voice', None)
    role = classify.ROLE.get(want)
    if role:
        t['role'] = role
    elif t.get('role') in ('vocal', 'fx', 'environment'):
        t.pop('role', None)
    t['lane'], t['lane_by'] = want, 'person'
    write_all(pdir, {score_path: score})
    return dict(ok=True, track=track, lane=want, was=was, instrument=t['instrument'], score=_show(score_path, pdir),
                note=f'{track}: moved from the {was} lane to the {want} lane')
