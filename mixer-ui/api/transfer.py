"""transfer.py - what goes in and out of a project: a new project, MIDI in, MIDI / stems / mixes out.

  new_project {name, title}          scripts/setup_project.py --new-project under the first scan root, then opened
  new_film {name, title, fps, cues}  scripts/setup_project.py --new-film the same way; the film's cues are opened
  midi_inspect(raw .mid)             its tracks (name, GM program, drums, notes, range) with GigaMIDI's expressive
                                     detectors per track (scripts/expressive_metrics.py), its tempo and bar; the file is
                                     kept under <project>/midi/imported/ so apply can read it again
  midi_apply {file, tracks[], ...}   chosen tracks become parts of the score (or replace a part's notes): notes in beats
                                     (tick / tpq, so the score's own tempo plays them), velocity as written, program -> the
                                     bank's General MIDI name, channel 10 -> a drum part on "drums". The score is backed up
                                     to .ui_backups/ first; a part's sound stays a preset choice, as for any part.
  midi_export {kind: written|performed}  the score as written, or as the humanize engine performs it (the events in
                                     seconds written at the score's tempo, the way a recorded performance is)
  stems_zip                          stems/*.wav (+ stems/components/) in one zip, stored, not recompressed
  files                              the renders a project holds (out/*.wav, midi/*.mid) for download
Nothing here composes or mixes: it moves notes and files, and the engine checks what it renders as always.
"""
import io
import os
import re
import shutil
import time
import zipfile

from common import ENGINE_LOCK, _load_json, _show, _write_json
from projects import SCAN_ROOTS, is_project, pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
MAX_MIDI = 16 * 1024 * 1024
DL_DIRS = ('out', 'midi', 'stems', 'reports')


def _clean_name(s, fallback='part'):
    s = re.sub(r'[^a-z0-9_]+', '_', str(s or '').strip().lower()).strip('_')
    if not s or not s[0].isalpha():
        s = f'{fallback}_{s}' if s else fallback
    return s[:40]


# ------------------------------------------------------------------------------------------------ a new project
def new_project(body):
    import subprocess
    import sys
    from common import ROOT, SCRIPTS
    name = _clean_name(body.get('name'), 'project')
    title = str(body.get('title') or name.replace('_', ' ').title()).strip()[:80]
    root = SCAN_ROOTS[0] if SCAN_ROOTS else os.path.join(ROOT, 'projects')
    pdir = os.path.join(root, name)
    if os.path.exists(pdir):
        raise ValueError(f'a folder called {name} exists in {root}')
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-project', pdir, '--title', title],
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    if r.returncode != 0 or not is_project(pdir):
        raise ValueError('setup_project failed: ' + (r.stderr or r.stdout)[-600:])
    return dict(ok=True, path=pdir, name=name, title=title)


FPS_CHOICES = (23.976, 24.0, 25.0, 29.97, 30.0, 48.0, 50.0, 59.94, 60.0)


def new_film(body):
    """A film folder (film.json, spotting/, analysis/, deliver/, cues/<id>/) next to the other projects."""
    import subprocess
    import sys
    from common import ROOT, SCRIPTS
    name = _clean_name(body.get('name'), 'film')
    title = str(body.get('title') or name.replace('_', ' ').title()).strip()[:80]
    try:
        fps = float(body.get('fps') or 25.0)
    except (TypeError, ValueError):
        raise ValueError('fps must be a number') from None
    if not any(abs(fps - f) < 1e-3 for f in FPS_CHOICES):
        raise ValueError(f'fps {fps:g} is not a picture rate the timecode knows ({", ".join(f"{f:g}" for f in FPS_CHOICES)})')
    raw = body.get('cues') or ''
    cues = [c.strip() for c in (raw if isinstance(raw, list) else str(raw).split(',')) if str(c).strip()]
    bad = [c for c in cues if not re.match(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$', c)]
    if bad:
        raise ValueError(f'cue ids are letters, digits, - and _ (got {", ".join(bad)})')
    if len(set(cues)) != len(cues):
        raise ValueError('a cue id is listed twice')
    root = SCAN_ROOTS[0] if SCAN_ROOTS else os.path.join(ROOT, 'projects')
    fdir = os.path.join(root, name)
    if os.path.exists(fdir):
        raise ValueError(f'a folder called {name} exists in {root}')
    cmd = [sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-film', fdir, '--title', title,
           '--fps', f'{fps:g}'] + (['--cues', ','.join(cues)] if cues else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=ROOT)
    if r.returncode != 0 or not os.path.isfile(os.path.join(fdir, 'film.json')):
        raise ValueError('setup_project failed: ' + (r.stderr or r.stdout)[-600:])
    return dict(ok=True, path=fdir, name=name, title=title)


# ------------------------------------------------------------------------------------------------ MIDI in
def _gm_names():
    import soundbank as sb
    out = {}
    for k, v in sb.GM.items():                  # the first name of each program is its plain one ('piano', not 'grand_piano')
        out.setdefault(int(v), k)
    return out


def _read(path):
    """[(index, name, program, drum, [(tick, dur_ticks, pitch, vel)])], tpq, bpm, ts of a MIDI file (per track and channel)."""
    import mido
    mf = mido.MidiFile(path)
    bpm, ts, out = None, None, []
    for i, tr in enumerate(mf.tracks):
        t, name, prog, ons, chans = 0, tr.name or '', {}, {}, {}
        mpe_setup = False                     # master-channel RPN bend-range setup: the MPE marker
        for msg in tr:
            t += msg.time
            if msg.type == 'control_change' and msg.channel == 0 and msg.control in (100, 101) and msg.value == 0:
                mpe_setup = True
            if msg.type == 'set_tempo' and bpm is None:
                bpm = round(60e6 / msg.tempo, 3)
            elif msg.type == 'time_signature' and ts is None:
                ts = [msg.numerator, msg.denominator]
            elif msg.type == 'program_change':
                prog[msg.channel] = msg.program
            elif msg.type == 'note_on' and msg.velocity > 0:
                ons.setdefault((msg.channel, msg.note), []).append((t, msg.velocity))
            elif msg.type in ('note_off', 'note_on'):
                q = ons.get((msg.channel, msg.note))
                if q:
                    t0, v = q.pop(0)
                    chans.setdefault(msg.channel, []).append((t0, max(1, t - t0), msg.note, v))
        for (ch, p), q in ons.items():          # a note never let go: a beat long
            for t0, v in q:
                chans.setdefault(ch, []).append((t0, mf.ticks_per_beat, p, v))
        # MPE: a take that puts each note on its own channel (3+ non-drum channels).
        # Read it as one part, with each note's own bend/pressure/timbre kept.
        melodic = [c for c in chans if c != 9]
        if len(melodic) >= 3 or (mpe_setup and len(melodic) >= 2):
            curves = {}                                  # (tick, pitch) -> {'bend': [[beat_offset, cents]], ...}
            open_at = {}
            t2, cur_ch = 0, None
            for msg in tr:
                t2 += msg.time
                if msg.type == 'note_on' and msg.velocity > 0 and msg.channel in melodic:
                    open_at[(msg.channel, msg.note)] = t2
                    curves.setdefault((t2, msg.note), {})
                elif msg.type == 'pitchwheel' and msg.channel in melodic:
                    for (ch, p), t0 in open_at.items():
                        if ch == msg.channel:
                            cents = msg.pitch / 8191.0 * 48 * 100.0
                            if abs(cents) > 1.0:
                                curves.setdefault((t0, p), {}).setdefault('bend', []).append(
                                    [round((t2 - t0) / mf.ticks_per_beat, 4), round(cents, 1)])
                elif msg.type == 'aftertouch' and msg.channel in melodic:
                    for (ch, p), t0 in open_at.items():
                        if ch == msg.channel:
                                                            curves.setdefault((t0, p), {}).setdefault('pressure', []).append(
                                    [round((t2 - t0) / mf.ticks_per_beat, 4), round(msg.value / 127.0, 4)])   # channel pressure
                elif msg.type == 'control_change' and msg.control == 74 and msg.channel in melodic:
                    for (ch, p), t0 in open_at.items():
                        if ch == msg.channel:
                            curves.setdefault((t0, p), {}).setdefault('timbre', []).append(
                                [round((t2 - t0) / mf.ticks_per_beat, 4), round(msg.value / 127.0, 4)])
                elif msg.type in ('note_off', 'note_on'):
                    open_at.pop((msg.channel, msg.note), None)
            merged = [n for c in melodic for n in chans[c]]
            out.append(dict(index=len(out), name=name or f'track{i}', channel=0, program=prog.get(0, 0), drum=False,
                            notes=sorted(merged), mpe={f'{t0}:{p}': c for (t0, p), c in curves.items() if c}))
            continue
        for ch, notes in sorted(chans.items()):
            label = name or f'track{i}'
            if len(chans) > 1:
                label = f'{label} ch{ch + 1}'
            out.append(dict(index=len(out), name=label, channel=ch + 1, program=prog.get(ch, 0), drum=ch == 9,
                            notes=sorted(notes)))
    return out, mf.ticks_per_beat, bpm, ts


def _role_guess(inst, drum):
    """A starting role from the General MIDI family (programs 32-39 basses, 88-95 pads, 48-55 ensembles); the dialog
    shows it and the user chooses."""
    if drum:
        return 'drum'
    for word, role in (('bass', 'bass'), ('pad', 'pad'), ('choir', 'pad'), ('strings', 'chord'), ('organ', 'chord')):
        if word in inst:
            return role
    return 'melody'


def midi_inspect(pid, data, filename=''):
    import expressive_metrics as em
    pdir = project_dir(pid)
    if not data or len(data) > MAX_MIDI:
        raise ValueError('a MIDI file of 1 byte to 16 MB')
    keep = os.path.join(pdir, 'midi', 'imported')
    os.makedirs(keep, exist_ok=True)
    base = _clean_name(os.path.splitext(os.path.basename(filename or 'import.mid'))[0], 'import')
    path = os.path.join(keep, f'{base}_{time.strftime("%Y%m%d-%H%M%S")}.mid')
    with open(path, 'wb') as fh:
        fh.write(data)
    try:
        tracks, tpq, bpm, ts = _read(path)
    except Exception as exc:
        os.remove(path)
        raise ValueError(f'not a MIDI file the reader understands: {exc}')
    gm = _gm_names()
    rows = []
    for tr in tracks:
        n = tr['notes']
        m = em.measure([x[0] for x in n], [x[3] for x in n], tpq, tr['name'], tr['drum'])
        inst = 'drums' if tr['drum'] else gm.get(tr['program'], 'piano')
        rows.append(dict(index=tr['index'], name=tr['name'], channel=tr['channel'], program=tr['program'],
                         instrument=inst, drum=tr['drum'], role=_role_guess(inst, tr['drum']),
                         notes=len(n), low=min(x[2] for x in n), high=max(x[2] for x in n),
                         beats=round(max(x[0] + x[1] for x in n) / tpq, 2),
                         expressive=dict(nomml=m['nomml'], dnvr=m['dnvr'], dnodr=m['dnodr'], played=m['expressive'])))
    import roles
    import soundbank as sb
    score_path, _ = pick_score(pdir, None)
    parts = [t.get('name') for t in ((_load_json(score_path, {}) or {}).get('tracks') or []) if isinstance(t, dict)] if score_path else []
    return dict(file=os.path.relpath(path, pdir).replace('\\', '/'), tpq=tpq, bpm=bpm, ts=ts, tracks=rows, parts=parts,
                gm=sorted(set(sb.GM) | {'drums'}), roles=[r for r in roles.CANONICAL_ROLES if r not in ('environment', 'fx')],
                thresholds={k: v.get('level', v.get('percent')) for k, v in em.thresholds()['thresholds'].items()})


def midi_apply(pid, body):
    """body: {file, tracks: [{index, name, instrument, role, replace?}], offset_beats?, set_tempo?, score?}."""
    import roles
    pdir = project_dir(pid)
    path = os.path.abspath(os.path.join(pdir, str(body.get('file') or '')))
    if not path.startswith(os.path.join(pdir, 'midi', 'imported') + os.sep) or not os.path.isfile(path):
        raise ValueError('import the MIDI file first (its file is under midi/imported/)')
    tracks, tpq, bpm, ts = _read(path)
    by_index = {t['index']: t for t in tracks}
    off = float(body.get('offset_beats') or 0.0)
    with ENGINE_LOCK:
        score_path, _ = pick_score(pdir, body.get('score'))
        if not score_path:
            raise ValueError('the project has no score to import into')
        score = _load_json(score_path, {}) or {}
        parts = score.setdefault('tracks', [])
        names = {str(t.get('name')) for t in parts if isinstance(t, dict)}
        done, problems = [], []
        for want in body.get('tracks') or []:
            src = by_index.get(int(want.get('index', -1)))
            if not src:
                problems.append(f'no track {want.get("index")} in the file')
                continue
            curves = src.get('mpe') or {}
            notes = []
            for a, d, p, v in src['notes']:
                nt = dict(t=round(off + a / tpq, 4), d=round(max(1, d) / tpq, 4), p=int(p), v=int(v))
                curve = curves.get(f'{a}:{p}')
                if curve:
                    nt['mpe'] = curve
                notes.append(nt)
            target = want.get('replace')
            if target:
                tr = next((t for t in parts if isinstance(t, dict) and t.get('name') == target), None)
                if not tr:
                    problems.append(f'no part {target} to replace')
                    continue
                tr['notes'] = notes
                done.append(dict(part=target, notes=len(notes), replaced=True))
                continue
            name = _clean_name(want.get('name') or src['name'])
            base, i = name, 2
            while name in names:
                name = f'{base}_{i}'
                i += 1
            try:
                role = roles.canonical(want.get('role') or ('drum' if src['drum'] else 'melody'))
            except Exception as exc:
                problems.append(f'{name}: {exc}')
                continue
            inst = str(want.get('instrument') or ('drums' if src['drum'] else _gm_names().get(src['program'], 'piano')))
            parts.append(dict(name=name, instrument=inst, role=role, notes=notes))
            names.add(name)
            done.append(dict(part=name, notes=len(notes), instrument=inst, role=role))
        if body.get('set_tempo') and bpm:
            score['bpm'] = bpm
            if ts:
                score['ts'] = ts
        if not done:
            return dict(ok=False, problems=problems or ['no track chosen'])
        bdir = os.path.join(pdir, '.ui_backups', time.strftime('%Y%m%d-%H%M%S'))
        rel = os.path.relpath(score_path, pdir)
        os.makedirs(os.path.join(bdir, os.path.dirname(rel)), exist_ok=True)
        shutil.copy2(score_path, os.path.join(bdir, rel))
        _write_json(score_path, score)
    return dict(ok=True, parts=done, problems=problems, written=[_show(score_path, pdir)],
                note='Imported parts play on General MIDI until you give them an instrument preset; render to hear them.')


# ------------------------------------------------------------------------------------------------ out
def midi_export(pid, kind='written', score_name=None):
    """A type-1 MIDI file of the score: as written, or as the humanize engine performs it."""
    import mido
    import numpy as np
    import presets
    import soundbank as sb
    pdir = project_dir(pid)
    if kind not in ('written', 'performed'):
        raise ValueError('kind is written or performed')
    score_path, _ = pick_score(pdir, score_name)
    score = _load_json(score_path, {}) or {}
    bpm = score.get('bpm', 96)
    bpm = float(bpm[0] if isinstance(bpm, list) else bpm)
    tpq = 480
    perf = {}
    with ENGINE_LOCK:
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            if kind == 'performed':
                import humanize as hz
                import humanize_report as hr
                tm = hz.tempo_map_for(score, seed=score.get('seed', 1))
                t0 = float(np.atleast_1d(tm.sec([0.0]))[0])
                for name, ev in hr.events_of(score, tm).items():
                    perf[name] = [(round((e['t'] - t0) * bpm / 60 * tpq), max(1, round(e['dur'] * bpm / 60 * tpq)),
                                   int(e['p']), int(np.clip(round(e['v'] if e['v'] > 1 else e['v'] * 127), 1, 127))) for e in ev]
        finally:
            presets.reset_projects()
    mf = mido.MidiFile(type=1, ticks_per_beat=tpq)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage('track_name', name=str(score.get('title') or os.path.basename(pdir)), time=0))
    meta.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm), time=0))
    ts = score.get('ts') or [4, 4]
    meta.append(mido.MetaMessage('time_signature', numerator=int(ts[0]), denominator=int(ts[1]), time=0))
    mf.tracks.append(meta)
    ch_free = [c for c in range(16) if c != 9]
    for i, tr in enumerate(score.get('tracks') or []):
        if not isinstance(tr, dict):
            continue
        inst, role, name = str(tr.get('instrument') or ''), str(tr.get('role') or ''), str(tr.get('name') or f'track{i}')
        if inst.startswith(('env:', 'sfx:', 'audio:', 'voice:', 'clone:')) or role in ('environment', 'fx'):
            continue
        try:
            _b, prog, drum = sb.resolve_track(tr, presets.find_instrument(inst) if inst else None)
        except Exception:
            prog, drum = 0, role == 'drum'
        drum = drum or role == 'drum'
        if kind == 'performed':
            notes = perf.get(name)
            if notes is None:
                continue
        else:
            notes = []
            for n in tr.get('notes') or []:
                if 'p' not in n or 't' not in n:
                    continue
                p = n['p']
                if isinstance(p, str):
                    import cli_util
                    try:
                        p = cli_util.midi_int(p)
                    except ValueError:
                        p = sb.DRUM_KEYS.get(p)
                if p is None:
                    continue
                v = float(n.get('v', 0.8))
                notes.append((round(float(n['t']) * tpq), max(1, round(float(n.get('d', 1)) * tpq)), int(p),
                              int(np.clip(round(v * 127 if v <= 1 else v), 1, 127))))
        if not notes:
            continue
        ch = 9 if drum else ch_free[(len(mf.tracks) - 1) % len(ch_free)]
        mt = mido.MidiTrack()
        mt.append(mido.MetaMessage('track_name', name=name, time=0))
        if not drum:
            mt.append(mido.Message('program_change', channel=ch, program=int(prog) % 128, time=0))
        evs = []
        for a, d, p, v in notes:
            a = max(0, a)
            evs.append((a, 1, p, v))
            evs.append((a + d, 0, p, 0))
        evs.sort(key=lambda e: (e[0], e[1]))     # at one tick, note-offs before note-ons
        last = 0
        for t, on, p, v in evs:
            mt.append(mido.Message('note_on' if on else 'note_off', channel=ch, note=max(0, min(127, p)), velocity=v,
                                   time=t - last))
            last = t
        mf.tracks.append(mt)
    buf = io.BytesIO()
    mf.save(file=buf)
    stem = re.sub(r'[^A-Za-z0-9_-]+', '_', str(score.get('title') or os.path.basename(pdir)))
    return buf.getvalue(), f'{stem}_{kind}.mid'


def stems_zip(pid):
    pdir = project_dir(pid)
    sd = os.path.join(pdir, 'stems')
    files = []
    for root, _dirs, names in os.walk(sd):
        for n in sorted(names):
            if n.lower().endswith(('.wav', '.json')):
                files.append(os.path.join(root, n))
    if not any(f.lower().endswith('.wav') for f in files):
        raise ValueError('no stems yet: render the project first')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
        for f in files:
            z.write(f, os.path.relpath(f, pdir))
    return buf.getvalue(), f'{os.path.basename(pdir)}_stems.zip'


def files(pid):
    pdir = project_dir(pid)
    out = []
    for d, exts in (('out', ('.wav', '.flac', '.mp3', '.dawproject')), ('midi', ('.mid', '.midi'))):
        full = os.path.join(pdir, d)
        if not os.path.isdir(full):
            continue
        for n in sorted(os.listdir(full)):
            p = os.path.join(full, n)
            if os.path.isfile(p) and n.lower().endswith(exts):
                out.append(dict(path=f'{d}/{n}', size=os.path.getsize(p), mtime=os.path.getmtime(p)))
    out.sort(key=lambda x: -x['mtime'])
    stems = os.path.join(pdir, 'stems')
    n_stems = len([n for n in os.listdir(stems) if n.endswith('.wav')]) if os.path.isdir(stems) else 0
    return dict(files=out, stems=n_stems)


def download(pid, rel):
    """(bytes, filename) of a file under out/, midi/, stems/ or reports/ of the project; nothing else."""
    pdir = project_dir(pid)
    path = os.path.abspath(os.path.join(pdir, rel or ''))
    if not any(path.startswith(os.path.join(pdir, d) + os.sep) for d in DL_DIRS) or not os.path.isfile(path):
        raise KeyError(f'no file {rel!r} to download')
    with open(path, 'rb') as fh:
        return fh.read(), os.path.basename(path)
