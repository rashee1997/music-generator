"""fxpanel.py - the FX panel of the page: the engine's effect chains on a stem, heard before they are saved.

Nothing here makes a sound of its own. The effects are scripts/fx_engine (the library is data,
references/data/presets/fx/effects.json); the microphones are scripts/instrument_engine/mic_array.py. This module only
cuts a piece of a stage-4 stem, runs the engine on it and returns the samples, and writes the presets a decision ends in:

    chain    <project>/presets/fx/<name>.json        a project chain preset with its own `character` (AGENTS.md §1: a
                                                     shipped chain is a starting point, never placed verbatim, so a
                                                     shipped name is refused)
    assign   the project mix preset's fx[<instrument>] names the chain (the table the mixer runs on the stem)
    mics     the instrument preset's performance.mic_array (a project override over a shipped model of the same name);
             SIMULATED microphone positions of a modelled instrument, never a recording, and reported as simulated

A preview is the engine's own output, level-honest (never normalised), so the page can switch dry and wet at one level.
"""
import io
import json
import os
import re
import shutil
import tempfile
import time

from common import ENGINE_LOCK, ROOT, _load_json, _show, load_json_strict, preset_root, write_all
from projects import pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{1,39}$')
SHIPPED_FX = os.path.join(ROOT, 'references', 'data', 'presets', 'fx')
SHIPPED_MICS = os.path.join(ROOT, 'references', 'data', 'presets', 'mics')
MAX_PREVIEW_S = 30.0
MAX_MIC_NOTES = 400
PROVENANCE = ('authored in the browser mixer FX panel for this project; parameter values are starting values chosen by '
              'ear against the engine preview, not measurements')


def _with_project(pdir, fn, extra_root=None):
    import presets
    with ENGINE_LOCK:
        presets.reset_projects()
        presets.add_project(pdir)
        if extra_root:
            presets.add_project(extra_root)
        try:
            return fn()
        finally:
            presets.reset_projects()


def _score(pdir, name=None):
    path, _ = pick_score(pdir, name)
    return path, _load_json(path, {}) or {}


def _track(score, name):
    for t in score.get('tracks') or []:
        if t.get('name') == name:
            return t
    raise KeyError(f'no track {name!r} in the score')


def chains(pid):
    """The chain presets a panel may start from: shipped (copy only), the user's library and the project's own."""
    import presets
    pdir = project_dir(pid)
    out = []
    for origin, d in (('shipped', SHIPPED_FX), ('library', os.path.join(presets.user_dir(), 'fx')),
                      ('project', os.path.join(pdir, 'presets', 'fx'))):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if not f.endswith('.json') or f == 'effects.json':
                continue
            c = _load_json(os.path.join(d, f), {}) or {}
            if not isinstance(c.get('chain'), list):
                continue
            out.append(dict(name=os.path.splitext(f)[0], origin=origin, character=c.get('character', ''),
                            relative=bool(c.get('relative')), intent=c.get('intent') or [], chain=c['chain'],
                            derived_from=c.get('derived_from'), file=_show(os.path.join(d, f), pdir)))
    return dict(chains=out)


def _shift(chain, t0, t1):
    """A resolved chain moved to a segment that starts at t0: times become segment times; an effect whose range ends
    before the segment (or starts after it) is dropped, because it does nothing there."""
    out = []
    for e in chain:
        p = dict(e['params'], type=e['type'])
        a = float(p.get('start_s') or 0.0)
        b = p.get('end_s')
        if a >= t1 and p['type'] != 'tape_stop':
            continue
        if p['type'] == 'tape_stop':
            if a < t0 or a >= t1:
                continue
            p['start_s'] = round(a - t0, 4)
        else:
            if b is not None and float(b) <= t0:
                continue
            p['start_s'] = round(max(0.0, a - t0), 4)
            if b is not None:
                p['end_s'] = round(float(b) - t0, 4)
        p.pop('_bypass', None)
        out.append(p)
    return out


def _clean_chain(chain):
    if isinstance(chain, str):
        return chain
    if not isinstance(chain, list):
        raise ValueError('a chain is a list of effects or a chain preset name')
    return [{k: v for k, v in e.items() if not str(k).startswith('_')} if isinstance(e, dict) else e
            for e in chain if not (isinstance(e, dict) and e.get('_bypass'))]


def _wav(y, sr):
    import numpy as np
    import soundfile as sf
    y = np.asarray(y, dtype=np.float32)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format='WAV', subtype='FLOAT')
    return buf.getvalue()


def check(pid, body):
    """{chain} -> {problems}: the engine's own check, with the project's chain presets in reach."""
    pdir = project_dir(pid)
    chain = _clean_chain(body.get('chain') or [])

    def run():
        import fx_engine
        return list(fx_engine.problems(chain)) if chain else []
    return dict(problems=_with_project(pdir, run))


def preview(pid, body):
    """{track, chain, start_s, end_s, seed?} -> WAV (float, stereo) of the stem's segment through the chain.

    The stem is stage 4's (before the mix bus), the same samples the mixer runs the chain on. Times in the chain are
    score times; the segment is cut out and the chain moved onto it. Never normalised: the page compares it with the
    dry stem at the same level."""
    import numpy as np
    import soundfile as sf
    pdir = project_dir(pid)
    track = str(body.get('track') or '')
    stems = os.path.join(pdir, 'stems')
    fname = track + '.wav'
    if fname not in (os.listdir(stems) if os.path.isdir(stems) else []):
        raise KeyError(f'no stem for {track!r}: render the stems first')
    info = sf.info(os.path.join(stems, fname))
    dur = info.frames / float(info.samplerate)
    t0 = max(0.0, float(body.get('start_s') or 0.0))
    t1 = min(dur, float(body.get('end_s') if body.get('end_s') is not None else t0 + 12.0))
    if t1 <= t0:
        raise ValueError(f'the segment {t0:.2f}-{t1:.2f} s is empty (the stem is {dur:.2f} s)')
    if t1 - t0 > MAX_PREVIEW_S:
        raise ValueError(f'a preview is at most {MAX_PREVIEW_S:.0f} s; choose a shorter segment')
    sr = info.samplerate
    x, _ = sf.read(os.path.join(stems, fname), start=int(t0 * sr), stop=int(t1 * sr), dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    chain = _clean_chain(body.get('chain') or [])
    seed = int(body.get('seed') or 0)

    def run():
        import fx_engine
        bad = fx_engine.problems(chain) if chain else []
        if bad:
            raise ValueError('the engine refuses this chain: ' + '; '.join(bad[:4]))
        moved = _shift(fx_engine.resolve(chain), t0, t1) if chain else []
        t = time.time()
        y = fx_engine.apply(x, sr, moved, seed=seed) if moved else x
        return y, time.time() - t, len(moved)
    y, secs, n = _with_project(pdir, run)
    print(f'[fxpanel] preview {track} {t0:.2f}-{t1:.2f}s: {n} effect(s) in {secs * 1000:.0f} ms')
    return _wav(y, sr)


def save_chain(pid, body):
    """{name, character, chain, derived_from?, intent?, assign?: track, overwrite?} -> {ok, file, changes, problems}."""
    pdir = project_dir(pid)
    name = str(body.get('name') or '').strip()
    character = str(body.get('character') or '').strip()
    problems = []
    if not NAME.match(name):
        problems.append('name: lower case letters, digits and _ , 2-40 characters, starting with a letter')
    if os.path.isfile(os.path.join(SHIPPED_FX, name + '.json')) or name == 'effects':
        problems.append(f'name: "{name}" is a shipped chain; a project chain is a copy under its own name (AGENTS.md §1)')
    if len(character) < 12 or character.count('.') > 2:
        problems.append('character: one sentence that says what this chain does to this part, in this piece')
    try:
        chain = _clean_chain(body.get('chain'))
    except ValueError as exc:
        problems.append(str(exc))
        chain = []
    if isinstance(chain, str) or not chain:
        problems.append('chain: a project chain writes its effects out (at least one)')
    root, _where = preset_root(pdir, body)
    path = os.path.join(root, 'fx', name + '.json')
    if os.path.isfile(path) and not body.get('overwrite'):
        problems.append(f'{_show(path, pdir)} exists: save with overwrite to replace it')
    if not problems:
        def run():
            import fx_engine
            return list(fx_engine.problems(chain))
        problems += _with_project(pdir, run)
    plan = None
    if not problems and body.get('assign') and body.get('to') != 'library':   # a library save writes the chain alone
        plan = _assign_plan(pdir, str(body['assign']), name)
        problems += plan.get('problems', [])
    if problems:
        return dict(ok=False, problems=problems, exists=os.path.isfile(path) and not body.get('overwrite'))
    doc = dict(name=name, character=character, provenance=PROVENANCE, chain=chain)
    if body.get('derived_from'):
        doc['derived_from'] = str(body['derived_from'])
    if body.get('intent'):
        doc['intent'] = [str(i) for i in body['intent']][:8]
    out = {path: doc}
    changes = [dict(file=_show(path, pdir), key='chain', new=len(chain))]
    if plan:
        out[plan['path']] = plan['data']
        changes += plan['changes']
    bshown = write_all(pdir, out)                   # the chain and the mix preset that uses it land together
    return dict(ok=True, file=_show(path, pdir), changes=changes, problems=[], backup=bshown)


def _assign_plan(pdir, track, chain_name):
    """The mix preset with fx[<instrument>] pointing at a project chain (by name), not yet written."""
    spath, score = _score(pdir)
    try:
        t = _track(score, track)
    except (KeyError, ValueError) as exc:
        return dict(problems=[str(exc.args[0] if exc.args else exc)])
    import session as _sess
    mix_path = _sess._mix_preset_path(pdir, score)
    if not mix_path or not os.path.isfile(mix_path):
        return dict(problems=[f'{track}: the project has no mix preset of its own to hold fx (score.mix_preset)'])
    inst_key = str(t.get('instrument') or t.get('name') or '').lower().replace(' ', '_')   # as edits.save keys it
    if not inst_key:
        return dict(problems=[f'{track}: the part names no instrument to key its fx by'])
    m = load_json_strict(mix_path, {}) or {}
    table = dict(m.get('fx') or {})
    old = table.get(inst_key)
    table[inst_key] = chain_name
    m['fx'] = table
    return dict(path=mix_path, data=m,
                changes=[dict(file=_show(mix_path, pdir), key=f'fx.{inst_key}', track=track, old=old, new=chain_name)])


# ---------------------------------------------------------------- simulated microphones (modelled instruments only)

def _model_of(pdir, t):
    inst = str(t.get('instrument') or '')
    if not inst.startswith('synth:'):
        return None, None
    name = inst[len('synth:'):]

    def run():
        import presets
        return presets.exact('instruments', name)
    return name, _with_project(pdir, run)


def mics(pid, track):
    """{track, model, simulated: true, mic_array (as the engine resolves it), own (the preset's block), setups, limits}."""
    pdir = project_dir(pid)
    _, score = _score(pdir)
    t = _track(score, track)
    name, preset = _model_of(pdir, t)
    setups = {}
    for d in (SHIPPED_MICS, os.path.join(pdir, 'presets', 'mics')):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith('.json'):
                s = _load_json(os.path.join(d, f), {}) or {}
                setups[os.path.splitext(f)[0]] = {k: v for k, v in s.items() if k != 'provenance'}
    if not preset:
        return dict(track=track, model=None, setups=setups,
                    why=f'{t.get("instrument")!r} is not a modelled (synth:) instrument: a sampled or recorded part '
                        'carries its own microphones, so no simulated array is applied to it')

    def run():
        import bank_performance
        from instrument_engine import mic_array as ma
        return bank_performance.for_model(t, preset).get('mic_array'), list(ma.CAPSULES)
    try:
        resolved, capsules = _with_project(pdir, run)
    except Exception as exc:                  # noqa: BLE001 - shown, not hidden
        resolved, capsules = None, ['omni', 'cardioid', 'figure8']
        print(f'[fxpanel] mics {track}: {exc}')
    import spatial
    own = ((preset.get('performance') or {}).get('mic_array')) or {}
    src = os.path.abspath(str(preset.get('_source') or ''))
    engine = str(preset.get('engine') or '')
    supported = engine != 'modal/1'
    return dict(track=track, model=name, simulated=True, engine=engine, supported=supported,
                why=None if supported else f'{name} uses the older model engine (modal/1), which renders one strike with '
                'no microphone array (bank_performance.for_model): rebuild it as an instrument/2 model in Design to place mics',
                mic_array=resolved, own=own, setups=setups,
                capsules=capsules, spaces=sorted(spatial.ACOUSTIC_SPACES),
                owned=src.startswith(os.path.abspath(pdir) + os.sep), file=_show(src, pdir),
                limits=dict(distance_m=[0.05, 30.0], azimuth_deg=[-90.0, 90.0], gain_db=[-40.0, 12.0],
                            room_gain_db=[-30.0, 12.0], room_db=[-60.0, 0.0], max_mics=6))


def _clean_mic_block(block):
    from instrument_engine import mic_array as ma
    if not isinstance(block, dict):
        raise ValueError('mic_array is an object')
    b = {k: v for k, v in block.items() if k in ma.BLOCK_KEYS}
    if 'mics' in b:
        b['mics'] = [{k: v for k, v in m.items() if k in ma.MIC_KEYS} for m in b['mics'] if isinstance(m, dict)]
    return b


def mic_preview(pid, body):
    """{track, mic_array, start_s, end_s} -> WAV of the track's notes in the segment, rendered by its model through the
    given (simulated) microphones. The model is copied under a temporary name, so nothing on disk changes."""
    import numpy as np
    pdir = project_dir(pid)
    spath, score = _score(pdir)
    t = _track(score, str(body.get('track') or ''))
    name, preset = _model_of(pdir, t)
    if not preset:
        raise ValueError('microphones are simulated for a modelled (synth:) instrument only')
    if str(preset.get('engine') or '') == 'modal/1':
        raise ValueError(f'{name} is a modal/1 model: its engine applies no microphone array')
    t0 = max(0.0, float(body.get('start_s') or 0.0))
    t1 = float(body.get('end_s') if body.get('end_s') is not None else t0 + 8.0)
    if not 0 < t1 - t0 <= MAX_PREVIEW_S:
        raise ValueError(f'a microphone preview is 0-{MAX_PREVIEW_S:.0f} s')
    block = _clean_mic_block(body.get('mic_array') or {})
    tmp = tempfile.mkdtemp(prefix='mixer_mics_')
    tmp_name = 'ui_mics_' + re.sub(r'[^a-z0-9_]', '', name.lower())[:24]
    try:
        p = {k: v for k, v in preset.items() if not k.startswith('_')}
        perf = dict(p.get('performance') or {})
        perf['mic_array'] = dict(block, enabled=block.get('enabled', True))
        p.update(name=tmp_name, performance=perf)
        os.makedirs(os.path.join(tmp, 'presets', 'instruments'))
        with open(os.path.join(tmp, 'presets', 'instruments', tmp_name + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(p, fh)

        def run():
            from instrument_engine import mic_array as ma
            bad = ma.problems(perf['mic_array']) if perf['mic_array'].get('enabled', True) else []
            if bad:
                raise ValueError('the engine refuses these microphones: ' + '; '.join(bad[:4]))
            import render_natural as rn
            import soundbank
            from humanize_engine.timemap import tempo_map_for
            tm = tempo_map_for(score)
            notes = [n for n in t.get('notes') or [] if t0 - 4.0 <= tm.sec(float(n['t'])) < t1]
            if not notes:
                raise ValueError(f'{t["name"]} plays no note between {t0:.1f} and {t1:.1f} s')
            if len(notes) > MAX_MIC_NOTES:
                notes = notes[:MAX_MIC_NOTES]
            tr = dict(t, instrument='synth:' + tmp_name, notes=notes)
            ts = score.get('ts') or [4, 4]
            return rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, ts, float(score.get('swing') or 0.5)), rn.SR
        y, sr = _with_project(pdir, run, extra_root=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 1:
        y = np.stack([y, y], axis=1)
    seg = y[int(t0 * sr):int(t1 * sr)]
    if len(seg) < int((t1 - t0) * sr):
        seg = np.concatenate([seg, np.zeros((int((t1 - t0) * sr) - len(seg), seg.shape[1]), np.float32)])
    return _wav(seg, sr)


def save_mics(pid, body):
    """{track, mic_array} -> the model's performance.mic_array, written in the project (an override over a shipped
    model of the same name; presets.load deep-merges it)."""
    pdir = project_dir(pid)
    _, score = _score(pdir)
    t = _track(score, str(body.get('track') or ''))
    name, preset = _model_of(pdir, t)
    if not preset:
        return dict(ok=False, problems=['microphones are simulated for a modelled (synth:) instrument only'])
    try:
        block = _clean_mic_block(body.get('mic_array') or {})
    except ValueError as exc:
        return dict(ok=False, problems=[str(exc)])

    def run():
        from instrument_engine import mic_array as ma
        return ma.problems(block) if block.get('enabled', True) else []
    problems = _with_project(pdir, run)
    if problems:
        return dict(ok=False, problems=problems)
    src = os.path.abspath(str(preset.get('_source') or ''))
    owned = src.startswith(os.path.abspath(pdir) + os.sep)
    path = src if owned else os.path.join(pdir, 'presets', 'instruments', f'{name}.json')
    doc = load_json_strict(path, None)
    if doc is None:
        doc = dict(name=name, note='project override written by the browser mixer over the shipped preset of the same '
                                   'name (presets.load deep-merges it)')
    perf = dict(doc.get('performance') or {})
    old = perf.get('mic_array')
    block.setdefault('note', 'SIMULATED microphone positions (instrument_engine/mic_array.py), set in the browser mixer; '
                             'starting values chosen by ear, not a recording or a measurement')
    perf['mic_array'] = block
    doc['performance'] = perf
    bshown = write_all(pdir, {path: doc})
    return dict(ok=True, file=_show(path, pdir), backup=bshown, changes=[dict(file=_show(path, pdir), key='performance.mic_array',
                                                               track=t['name'], old=old, new=block)])
