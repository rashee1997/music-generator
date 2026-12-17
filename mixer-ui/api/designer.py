"""designer.py - build an instrument in the page: a hybrid of layers, or a modelled (instrument/2) instrument.

Nothing here makes a sound. A design is a preset (data); the engine's own modules check it and render it:

    hybrid   <project>/presets/hybrids/<name>.json       checked by hybrid.problems        played as  hybrid:<name>
    model    <project>/presets/instruments/<name>.json   checked by instrument_synth.validate  played as  synth:<name>

A design starts from something that exists: a shipped or project preset (copied under a new name), or an entry of
knowledgebase/world_instruments_db.json (its instrument/2 blueprint, as validate_world_instruments.py --scaffold writes
it). An audition renders a short phrase through render_natural.render_track - the same path a render takes - with the
unsaved preset placed in a temporary preset root that wins over the project's, so what is heard is what will render.

The project's rules are checked as the project gate checks them (project_gate.track_problems): a one-sentence
`character`, cited `sources`, a `why` for every hybrid layer, and an invented instrument declared as one
(`invention: true` on a hybrid; INVENTED in a model's summary and notes, its numbers called starting values).
A save never overwrites a shipped preset's name and backs up any project file it replaces to .ui_backups/.
"""
import io
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from common import ENGINE_LOCK, ROOT, TEST_SECONDS, _load_json, _show, load_json_strict, preset_root, write_all
from projects import pick_score, project_dir

NAME = re.compile(r'^[a-z][a-z0-9_]{1,39}$')
KINDS = {'hybrid': 'hybrids', 'model': 'instruments', 'vocal': 'vocals', 'instrument': 'instruments'}   # instrument: a sampled one
PREFIX = {'hybrid': 'hybrid:', 'model': 'synth:', 'vocal': '', 'instrument': ''}     # a vocal part names its preset as it is
WORLD_DB = os.path.join(ROOT, 'knowledgebase', 'world_instruments_db.json')
MAX_NOTES, MAX_SECONDS = 512, TEST_SECONDS[2]
ROOM_TAIL_S = 6.0          # an audition's room tail is cut here (a 26 s tunnel would make every audition a minute long)


def _with_project(pdir, fn, extra_root=None):
    """Run fn with the engine's presets looking in the project (and a temporary root that wins over it)."""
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


def _origin(p, pdir):
    """'shipped', 'library' (the user's preset library) or 'project'."""
    import presets
    return presets.origin((p or {}).get('_source'), pdir)


_WORLD_CACHE = None


def _world():
    global _WORLD_CACHE
    if _WORLD_CACHE is None:
        doc = _load_json(WORLD_DB, {}) or {}
        _WORLD_CACHE = [e for e in doc.get('instruments') or [] if isinstance(e, dict)]
    return _WORLD_CACHE


def catalog(pid):
    """What a design can be made of: models, hybrids, GM programs, SFZ library instruments, world blueprints, and the
    space a model may declare (the engine's schema, so the page never hardcodes it)."""
    pdir = project_dir(pid)

    def run():
        import presets
        import soundbank
        from instrument_engine import schema as S, shaping
        import hybrid
        models = []
        for name, p in sorted(presets.load('instruments').items()):
            if isinstance(p, dict) and p.get('engine') == S.ENGINE:
                models.append(dict(name=name, summary=p.get('summary') or p.get('character') or '', family=p.get('family'),
                                   range=p.get('range'), origin=_origin(p, pdir), invented='INVENTED' in str(p.get('summary', ''))))
        hybrids = [dict(name=n, character=p.get('character', ''), invention=bool(p.get('invention')), origin=_origin(p, pdir),
                        layers=[f'{ly.get("source")}:{ly.get("instrument")}' for ly in p.get('layers') or [] if isinstance(ly, dict)])
                   for n, p in sorted(presets.load('hybrids').items()) if isinstance(p, dict)]
        sfz = {}
        try:
            for lib, e in sorted(presets.load('sfzlib').items()):
                if isinstance(e, dict) and e.get('type') == 'library' and e.get('instruments'):
                    sfz[lib] = sorted(e['instruments'])
        except Exception:
            pass
        world = []
        for e in _world():
            bp = e.get('engine_synthesis_blueprint') or {}
            world.append(dict(id=e.get('id'), name=e.get('name'), region=e.get('region'), feasibility=bp.get('feasibility'),
                              backend=bp.get('recommended_backend'), usable=bp.get('feasibility') in ('native_instrument_2', 'waveguide_required')))
        return dict(
            vocal=_vocal_catalog(pdir),
            models=models, hybrids=hybrids, gm=sorted(soundbank.GM), sfz=sfz, world=world,
            schema=dict(exciters=list(S.EXCITERS_V2), resonators=list(S.RESONATORS_V2), laws=list(S.LAWS), events=list(S.EVENTS_V2),
                        excite_params={k: sorted(v) for k, v in S.EXCITE_PARAMS.items()},
                        resonator_params={k: sorted(v) for k, v in S.RESONATOR_PARAMS.items()},
                        velocity=sorted(S.VELOCITY_KEYS), vibrato=sorted(S.VIBRATO_KEYS), max_voices=S.MAX_VOICES,
                        hybrid_sources=list(hybrid.SOURCES), hybrid_ranges={k: list(v) for k, v in hybrid.RANGES.items()},
                        hybrid_max_layers=hybrid.MAX_LAYERS, hybrid_env_modes=list(hybrid.ENV_MODES),
                        hybrid_help={k: dict(label=a, unit=b, help=c) for k, (a, b, c) in hybrid.LAYER_HELP.items()},
                        shaping=shaping.ui_spec(), fx=_fx_library()),
            tracks=_tracks(pdir))
    return _with_project(pdir, run)


def _fx_library():
    """The insert effects a preset's `fx` chain may name, with their parameters (fx_engine's library, references/data/presets/fx/effects.json)."""
    try:
        from fx_engine import spec as fxs
        lib = fxs.library()
        return dict(common={k: v for k, v in (lib.get('common') or {}).items() if k in ('mix',)},
                    effects={k: dict(character=e.get('character', ''), params=e.get('params') or {})
                             for k, e in sorted(lib['effects'].items()) if k not in ('pedalboard', 'external', 'custom')})
    except Exception:
        return dict(common={}, effects={})


def _vocal_catalog(pdir):
    """The vocal engine's own tables, so the Vocal designer keeps no second list: the presets to start from, the
    defaults of every section (scripts/vocal_engine/data), the ranges a number is clamped to, the vowels with their
    formants, the registers, the styles and the expressions."""
    import presets
    from vocal_engine import config as vcfg, data, expression
    d = data.defaults()
    vocals = [dict(name=n, character=p.get('character') or p.get('description') or '', origin=_origin(p, pdir), role=p.get('role'),
                   category=p.get('category'), voices=((p.get('ensemble') or {}).get('voices')))
              for n, p in sorted(presets.load('vocals').items()) if isinstance(p, dict)]
    from instrument_engine import shaping
    # the schema's per-key description, enum and bounds: the rack's knob help, choices and the range of a number the
    # engine does not clamp (data `ranges` wins where both exist)
    schema = (data._read('vocal.schema.json').get('properties') or {})
    return dict(presets=vocals, sections=list(vcfg.SECTIONS), defaults={k: v for k, v in d.items() if k != 'ranges'},
                ranges=d.get('ranges') or {}, vowels=d['tract']['vowels'], registers=sorted(d['source']['registers']),
                styles=sorted(data.styles()), expressions=expression.names(), schema=schema,
                limits=dict(macros=shaping.MAX_MACROS, macro_targets=shaping.MAX_MACRO_TARGETS))


def _tracks(pdir):
    path, _ = pick_score(pdir, None)
    score = _load_json(path, {}) if path else {}
    return [dict(name=t.get('name'), instrument=t.get('instrument'), role=t.get('role')) for t in score.get('tracks') or []]


def start(pid, body):
    """A design to edit: {kind: model|hybrid, from: <preset name> | world: <id> | blank: true} -> the preset dict."""
    pdir = project_dir(pid)
    kind = body.get('kind')
    if kind not in KINDS:
        raise ValueError(f'kind must be one of {", ".join(KINDS)}')
    if body.get('world'):
        if kind != 'model':
            raise ValueError('a world instrument starts a model')
        e = next((x for x in _world() if x.get('id') == body['world']), None)
        if not e:
            raise KeyError(f'no world instrument "{body["world"]}"')
        bp = e.get('engine_synthesis_blueprint') or {}
        from helpers import validate_world_instruments as vwi
        p = vwi.as_preset(e)
        if bp.get('feasibility') not in ('native_instrument_2', 'waveguide_required'):
            p['summary'] = 'APPROXIMATION (physics the engine lacks): ' + p['summary']
            p['notes'] = 'APPROXIMATION: this is a stand-in recipe, not a model of the instrument. ' + p.get('notes', '')
        p.setdefault('character', (e.get('acoustics_and_sound') or {}).get('timbre_summary', ''))
        return dict(preset=p, note=f'from the world instrument database: {e.get("name")} ({bp.get("feasibility")})')
    if body.get('blank') and kind == 'vocal':
        return dict(preset=dict(name='', character='', role='melody', category='solo', vowel='a', register_range=['A3', 'E5'],
                                expression='intimate', source=dict(register='modal', breathiness=0.12),
                                vibrato=dict(depth_cents=22.0, rate_hz=5.4, delay_s=0.35), ensemble=dict(voices=1), sources=[]),
                    note='a blank solo voice: one singer, modal register, a late vibrato')
    if body.get('blank') and kind == 'hybrid':
        return dict(preset=dict(name='', character='', invention=True, sustain=True, range=[36, 84], layers=[
            dict(name='model', source='model', instrument='violin', gain_db=-3.0, why=''),
            dict(name='body', source='sf2', instrument='cello', gain_db=-6.0, why='')], sources=[]), note='a blank hybrid')
    if body.get('blank') and kind == 'model':
        # the guide's tested skeleton (guides.MODEL_SKELETON: it passes the check and renders), with its words cleared
        import guides
        p = json.loads(json.dumps(guides.MODEL_SKELETON))
        p.update(name='', summary='', character='')
        return dict(preset=p, note='a blank physical model: one struck modal voice (an exciter into resonators); name it and make it yours')
    name = body.get('from')
    if not name:
        raise ValueError('start from a preset (from), a world instrument (world), or a blank model, hybrid or voice')

    def run():
        import presets
        p = presets.exact(KINDS[kind], name)
        if not isinstance(p, dict):
            raise KeyError(f'no {kind} preset "{name}"')
        p = json.loads(json.dumps({k: v for k, v in p.items() if not k.startswith('_')}))
        p['name'] = name
        origin = _origin(presets.exact(KINDS[kind], name), pdir)
        return dict(preset=p, origin=origin,
                    note=(f'{name} from this project: Save replaces it (the old file is backed up)' if origin == 'project'
                          else f'a copy of {name} ({origin}); save it under a new name'))
    return _with_project(pdir, run)


def detect_kind(p, asked):
    """The design kind a pasted preset is written in, read from its own keys: an `engine` of instrument/N or modal/N
    (or `voices`) is a model, `layers` a hybrid. Only the Instrument designer's two kinds switch; the page's choice
    stands when the JSON says nothing, and a vocal or sampled `instrument` preset is never re-read."""
    if not isinstance(p, dict) or asked not in ('hybrid', 'model'):
        return asked
    eng = str(p.get('engine') or '')
    if eng.startswith(('instrument/', 'modal/')) or isinstance(p.get('voices'), list):
        return 'model'
    if isinstance(p.get('layers'), list):
        return 'hybrid'
    return asked


def _slug(s):
    s = re.sub(r'[^a-z0-9]+', '_', str(s).lower()).strip('_')
    s = re.sub(r'^[^a-z]+', '', s)[:40].rstrip('_')
    return s if NAME.match(s) else ''


def fills(kind, p):
    """What the designer can fill in for a pasted preset that lacks it, read from the preset's own words: a name and
    a character from its summary ("Nacre-Viol: hollow, ..." -> nacre_viol, "Hollow, ..."), and invention: true when its
    summary or notes call it invented. Offered on the page, never written without a press."""
    out = {}
    summ = str(p.get('summary') or '').strip()
    head, _, tail = summ.partition(':')
    if not NAME.match(str(p.get('name') or '')):
        n = _slug(head if tail else summ.split('.')[0])
        if n:
            out['name'] = n
    ch = str(p.get('character') or '').strip()
    if (not ch or len(ch) < 20 or 'TODO' in ch) and kind != 'vocal':
        cand = (tail or summ).strip()
        if len(cand) < 20:
            cand = str(p.get('notes') or '').split('. ')[0].strip()
        if len(cand) >= 20:
            out['character'] = cand if cand.endswith('.') else cand + '.'
    if kind in ('model', 'hybrid') and p.get('invention') is None and \
            re.search(r'\binvent(ed|ion)\b', summ + ' ' + str(p.get('notes') or ''), re.I):
        out['invention'] = True
    return out


def _rules(kind, p, pdir):
    """The project gate's rules for a project preset, beyond the engine's own check."""
    out = []
    ch = str(p.get('character') or '').strip()
    if not ch or ch.startswith('ONE SENTENCE') or 'TODO' in ch or len(ch) < 20:
        out.append(f'character: write one sentence on what this {"voice" if kind == "vocal" else "instrument"} is and how it sounds (the project gate requires it)')
    src = p.get('sources')
    if not isinstance(src, list) or not [s for s in src if isinstance(s, str) and len(s.strip()) > 8]:
        out.append('sources: cite what it rests on (a paper, a book, a measurement, a research note, or "starting values, not measured: ...")')
    if kind == 'hybrid' and p.get('invention') is not True and p.get('invention') is not False:
        out.append('invention: say whether this instrument exists (a hybrid that does not is declared invention: true)')
    if kind == 'model' and 'INVENTED' in str(p.get('summary', '')).upper() and 'INVENTED' not in str(p.get('notes', '')).upper():
        out.append('notes: an invented model says INVENTED in its notes too, and calls its numbers starting values')
    return out


def _inline_root(tmp, instruments, skip=None):
    """A test setup's own instruments (testbed/1 "instruments") written under tmp, so a design opened from the setup is
    checked and heard as the setup plays it: a hybrid layer may name an inline model of the same setup."""
    if not isinstance(instruments, dict):
        return
    for n, q in instruments.items():
        if n == skip or not isinstance(q, dict) or not re.fullmatch(r'[a-z0-9_]{1,48}', str(n)):
            continue
        k = 'model' if str(q.get('engine') or '').startswith('instrument/') or 'voices' in q else 'hybrid' if 'layers' in q else None
        if not k:
            continue
        d = os.path.join(tmp, 'presets', KINDS[k])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, n + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(_clean(k, {kk: v for kk, v in q.items() if kk != 'type'}), name=n), fh)   # "type" is the arrangement's key


def _clean(kind, p):
    p = {k: v for k, v in (p or {}).items() if not str(k).startswith('_')}
    if kind == 'vocal':
        p['kind'] = 'vocals'
    if kind == 'model':
        p.setdefault('kind', 'instrument')
        p.setdefault('engine', 'instrument/2')
    return p


def _engine_problems(kind, p):
    if kind == 'vocal':
        from vocal_engine import config as vcfg
        return vcfg.validate(p)
    if kind == 'hybrid':
        import hybrid
        return hybrid.problems(p)
    if kind == 'instrument':                     # a SoundFont / SFZ / GM preset: which bank plays it, a recorded clip's file
        import audio_clip
        import presets
        return presets.soundfont_problems(p) + audio_clip.problems(p)
    from instrument_engine import schema
    return schema.problems(p)


def check(pid, body):
    """{kind, preset, instruments?} -> {kind (as the JSON is written), problems (the engine's), rules (the project's), fill}.
    `instruments`: the test setup the design was opened from (its inline presets), so a layer may name one of them.
    A preset written in another kind's schema (an instrument/2 model pasted into the hybrid page) is checked as
    what it is, and `kind` tells the page to switch; `fill` holds what the page can fill in for a missing field."""
    pdir = project_dir(pid)
    kind = body.get('kind')
    if kind not in KINDS:
        raise ValueError(f'kind must be one of {", ".join(KINDS)}')
    pre = body.get('preset')
    if isinstance(pre, dict) and (pre.get('format') == 'testbed/1' or ('parts' in pre and not {'layers', 'voices', 'engine'} & set(pre))):
        return dict(kind=kind, rules=[], fill={}, problems=[
            'This JSON is a test setup (testbed/1), not an instrument preset: apply it in the designer JSON box, which opens it as a setup and runs the setup check.'])
    kind = detect_kind(pre, kind)
    p = _clean(kind, pre)
    tmp = tempfile.mkdtemp(prefix='mixer_check_') if body.get('instruments') else None
    try:
        if tmp:
            _inline_root(tmp, body.get('instruments'), skip=p.get('name'))
        probs = _with_project(pdir, lambda: _engine_problems(kind, p), extra_root=tmp)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    rules = _rules(kind, p, pdir)
    name = str(p.get('name') or '')
    if not NAME.match(name):
        rules.insert(0, 'name: lowercase letters, digits and _ (2 to 40), starting with a letter')
    return dict(kind=kind, problems=probs, rules=rules, fill=fills(kind, p))


# a note's own performance keys, as written in a score or sent by the Vocal designer: the humanizer passes them
# through (scripts/humanize_engine/track.py) and the vocal engine reads syl/consonant/vowel/breath/art per note.
_AUDITION_EXTRA_STR = ('syl', 'consonant', 'vowel', 'style', 'art', 'lyric')
_AUDITION_EXTRA_NUM = ('breath', 'attack', 'release', 'vib_cents', 'vib_hz', 'vib_delay', 'formant_scale', 'spread_cents',
                       'c', 'gl', 'gs')
_AUDITION_EXTRA_ANY = ('formants', 'bandwidths')


def _audition_note(t, d, pitch, v, extra, raw):
    """One audition note dict, with its performance extras validated loudly: a syllable the engine cannot sing,
    or a key it would silently drop, is an error here, not a quieter render. Unknown keys raise."""
    note = dict(t=float(t), d=float(d), p=int(round(float(pitch))), v=float(v))
    frac = round((float(pitch) - note['p']) * 100.0, 2)       # a fractional pitch is a microtone, kept as cents
    if frac:
        note['c'] = frac
    if not isinstance(extra, dict):
        raise ValueError(f'bad audition note extras in {raw}')
    for k, val in extra.items():
        if k in _AUDITION_EXTRA_STR:
            if not isinstance(val, str) or not val:
                raise ValueError(f'audition note key {k!r} must be a non-empty string in {raw}')
        elif k in _AUDITION_EXTRA_NUM:
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                raise ValueError(f'audition note key {k!r} must be a number in {raw}')
            val = float(val)
        elif k in ('bend', 'orn'):
            import vocalarr
            bad = vocalarr.shape_problem(k, val)
            if bad:
                raise ValueError(f'audition note key {k!r}: {bad} in {raw}')
        elif k in _AUDITION_EXTRA_ANY:
            if not isinstance(val, (list, str)):
                raise ValueError(f'audition note key {k!r} must be a list or vowel name in {raw}')
        else:
            raise ValueError(f'unknown audition note key {k!r} in {raw}; allowed: '
                             f'{sorted(_AUDITION_EXTRA_STR + _AUDITION_EXTRA_NUM + _AUDITION_EXTRA_ANY + ("bend", "orn"))}')
        note[k] = note.get(k, 0.0) + val if k == 'c' else val
    return note


def audition(pid, body, want_meta=False):
    """{kind, preset, notes?: [[t_beats, d_beats, pitch, vel 0..1]], bpm?, room?, send?, solo?, instruments?} -> WAV bytes of the engine's render.
    `instruments`: the test setup the design was opened from, so a hybrid layer naming one of its inline models plays.

    With want_meta: (wav, meta), meta = _expressive (GigaMIDI's detectors on the performed notes and on the dry audio).
    `solo` (hybrid only): a layer index - that layer alone, as the hybrid plays it (hybrid.layer_track + hybrid.treat).

    `room`: none (dry, as the stem leaves stage 4), "project" (the score's space) or a room / space name: the render is
    convolved with the engine's own impulse response of that space (mix_engine.dsp_utils.make_ir, the IR the mix bus
    uses) at `send` (0..1, default 0.25). The mix's per-role send, staging and placement are not applied here."""
    import numpy as np
    import soundfile as sf
    pdir = project_dir(pid)
    kind = body.get('kind')
    if kind not in KINDS:
        raise ValueError(f'kind must be one of {", ".join(KINDS)}')
    kind = detect_kind(body.get('preset'), kind)
    p = _clean(kind, body.get('preset'))
    orig_name = str(p.get('name') or '')
    if kind == 'instrument' and not p.get('instrument') and not p.get('gm') and not isinstance(p.get('audio'), dict) and orig_name:
        p['instrument'] = orig_name
    if isinstance(p.get('audio'), dict) and isinstance(p['audio'].get('file'), str):
        af = p['audio']['file']
        if not os.path.isabs(af):
            cand = os.path.join(pdir, af)
            if os.path.exists(cand):
                p = json.loads(json.dumps(p))
                p['audio']['file'] = cand
    name = 'ui_audition_' + re.sub(r'[^a-z0-9_]', '', orig_name.lower() or 'x')[:24]
    bpm = float(body.get('bpm') or 96)
    raw = body.get('notes') or [[0, 0.5, 60, 0.7], [0.5, 0.5, 64, 0.7], [1, 0.5, 67, 0.7], [1.5, 0.5, 72, 0.75], [2, 2, 60, 0.8]]
    if not isinstance(raw, list) or not raw or len(raw) > MAX_NOTES:
        raise ValueError(f'an audition plays 1 to {MAX_NOTES} notes')
    notes = []
    for n in raw:
        extra = {}
        if isinstance(n, dict):            # {t, d, p, v, ...extras}: the extras ride along for the vocal engine
            core = {k: n.get(k) for k in ('t', 'd', 'p', 'v')}
            extra = {k: n[k] for k in n if k not in core}
            t, d, pitch, v = (float(core[k]) for k in ('t', 'd', 'p', 'v'))
        else:                               # [t, d, pitch, vel, extras?]: a 5th element carries the note's own keys
            t, d, pitch, v = (float(x) for x in n[:4])
            if len(n) > 4 and isinstance(n[4], dict):
                extra = dict(n[4])
        if not (0 <= t and 0 < d and 0 <= pitch <= 127 and 0 < v <= 1):
            raise ValueError(f'bad audition note {n}')
        notes.append(_audition_note(t, d, pitch, v, extra, n))
    if max(n['t'] + n['d'] for n in notes) * 60.0 / bpm > MAX_SECONDS:
        raise ValueError(f'an audition is at most {MAX_SECONDS:.0f} s')
    expression = body.get('expression')    # [[beat, 0..1], ...]: the part's expression curve (a swell), as a score's 'dynamics'
    if expression is not None:
        if not (isinstance(expression, list) and 0 < len(expression) <= 64
                and all(isinstance(x, list) and len(x) == 2 and all(isinstance(y, (int, float)) for y in x) and x[0] >= 0 and 0 <= x[1] <= 1.5
                        for x in expression)):
            raise ValueError('expression must be a list of [beat, level 0..1.5] points')
        expression = sorted([float(b), float(v)] for b, v in expression)
    p_aud = json.loads(json.dumps(p))
    if kind == 'hybrid':
        if not p_aud.get('character'):
            p_aud['character'] = 'audition draft instrument'
        if not p_aud.get('sources'):
            p_aud['sources'] = ['audition draft source']
        for ly in p_aud.get('layers') or []:
            if isinstance(ly, dict) and (not ly.get('why') or len(str(ly.get('why')).strip()) < 16):
                ly['why'] = 'audition draft layer contribution'
    elif kind == 'model':
        if not p_aud.get('character'):
            p_aud['character'] = 'audition draft instrument'
        if not p_aud.get('sources'):
            p_aud['sources'] = ['audition draft source']
    tmp = tempfile.mkdtemp(prefix='mixer_design_')
    try:
        os.makedirs(os.path.join(tmp, 'presets', KINDS[kind]))
        with open(os.path.join(tmp, 'presets', KINDS[kind], name + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(p_aud, name=name), fh)
        _inline_root(tmp, body.get('instruments'), skip=orig_name)   # opened from a test setup: its other instruments

        def run():
            bad = _engine_problems(kind, dict(p_aud, name=name))
            if bad:
                raise ValueError('the engine refuses this design: ' + '; '.join(bad[:4]))
            import render_natural as rn
            import soundbank
            from humanize_engine.timemap import tempo_map_for
            tm = tempo_map_for({'bpm': bpm, 'ts': [4, 4]})
            tr = dict(name='audition', instrument=PREFIX[kind] + name, role=body.get('role') or 'melody', notes=notes)
            if expression:
                tr['dynamics'] = expression
            with rn._STATS_LOCK:                 # this audition's own report: the humanizer's numbers for its notes
                for k in [k for k in rn.REPORT if k.startswith('audition')]:
                    del rn.REPORT[k]
            solo = body.get('solo')
            if kind == 'hybrid' and solo is not None:
                # one layer alone, exactly as the hybrid plays it (its notes, transpose, range, filters, gain, delay)
                import hybrid
                layers = p.get('layers') or []
                if not isinstance(solo, int) or not 0 <= solo < len(layers):
                    raise ValueError(f'solo must be a layer index 0..{len(layers) - 1}')
                ly = layers[solo]
                sub = hybrid.layer_track(tr, ly)
                if not sub['notes']:
                    raise ValueError(f'layer "{ly.get("name")}" plays none of these notes (its pitch_range)')
                y = rn.render_track(sub, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
                y = hybrid.treat(y, ly, rn.SR)
                if ly.get('expr_range'):
                    y = y * rn._expr_layer_gain(ly, len(y), tm, None, tr.get('dynamics'))[:, None]
            else:
                y = rn.render_track(tr, tm, soundbank.ensure_soundfont(), None, 'natural', 1, [4, 4], 0.5)
            meta = _expressive(y, rn.SR, bpm, {k: dict(v) for k, v in rn.REPORT.items() if k.startswith('audition')})
            if p_aud.get('fx') and kind in ('hybrid', 'model') and solo is None:
                # the preset's insert chain, as the mixer runs it on the stem (mix_engine.chains): heard in the audition too
                import fx_engine
                y = fx_engine.apply(np.asarray(y, dtype=np.float32), rn.SR, p_aud['fx'], seed=7)
            room = body.get('room')
            if room:
                y = _in_room(y, rn.SR, room, pdir, float(body.get('send') if body.get('send') is not None else 0.25))
            return y, rn.SR, meta
        y, sr, meta = _with_project(pdir, run, extra_root=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 2 and y.shape[0] in (1, 2) and y.shape[1] > 2:
        y = y.T
    meta = dict(meta or {}, played=_played(kind, p_aud, y, sr, body.get('solo')))
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.98:                      # an audition is a listening level, not a mix level
        y = y * (0.98 / peak)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format='WAV', subtype='PCM_16')
    return (buf.getvalue(), meta) if want_meta else buf.getvalue()


def _played(kind, p, y, sr, solo=None):
    """What this audition actually rendered, said on the page: the design's own voices or layers, a fingerprint of the
    preset that was sent, and the take's brightness (spectral centroid). Two designs that show different numbers were
    rendered differently; the same numbers for different designs would mean one of them never reached the engine."""
    import hashlib
    import numpy as np
    mono = np.asarray(y, dtype=np.float64)
    mono = mono.mean(axis=1) if mono.ndim == 2 else mono
    S = np.abs(np.fft.rfft(mono[: int(sr * 4)])) if mono.size else np.zeros(1)
    f = np.fft.rfftfreq(max(1, min(mono.size, int(sr * 4))), 1.0 / sr)[: len(S)]
    cen = float((S * f).sum() / (S.sum() + 1e-12))
    parts = [str(v.get('name') or f'voice {i + 1}') for i, v in enumerate(p.get('voices') or []) if isinstance(v, dict)] \
        if kind == 'model' else [str(ly.get('name') or f'layer {i + 1}') for i, ly in enumerate(p.get('layers') or []) if isinstance(ly, dict)] \
        if kind == 'hybrid' else []
    if solo is not None and kind == 'hybrid' and isinstance(solo, int) and 0 <= solo < len(parts):
        parts = [parts[solo]]
    fp = hashlib.sha1(json.dumps({k: v for k, v in p.items() if k != 'name'}, sort_keys=True).encode()).hexdigest()[:6]
    return dict(kind=kind, parts=parts, design=fp, brightness_hz=round(cen))


def _expressive(y, sr, bpm, report):
    """GigaMIDI's detectors (scripts/expressive_metrics.py) for one audition: `performed` - the notes as the humanize
    engine played them (the render's own report, one entry per hybrid layer); `audio` - the onsets found in the dry
    render, which carry the instrument's attack as well as the performance. Advisory numbers, never a verdict on taste."""
    import expressive_metrics as em
    out = {'performed': {}, 'audio': None, 'thresholds': {k: v.get('level', v.get('percent'))
                                                        for k, v in em.thresholds()['thresholds'].items()}}
    for k, v in report.items():
        if v.get('gigamidi_nomml') is not None:
            out['performed'][k.split('.', 1)[1] if '.' in k else 'part'] = {
                'nomml': v['gigamidi_nomml'], 'dnvr': v['gigamidi_dnvr'], 'dnodr': v['gigamidi_dnodr'], 'notes': v.get('notes')}
    try:
        a = em.measure_audio(y, sr, bpm)
        out['audio'] = {k: a[k] for k in ('nomml', 'dnodr', 'notes', 'onset_resolution_ms')}
    except Exception as exc:                     # an audition plays even when its onsets cannot be read
        out['audio_error'] = f'{type(exc).__name__}: {exc}'
    return out


def _in_room(y, sr, room, pdir, send):
    """`y` heard in a space: dry + send x (y convolved with the engine's IR of that space), the tail cut at ROOM_TAIL_S."""
    import numpy as np
    from scipy.signal import fftconvolve
    from mix_engine import dsp_utils
    if room == 'project':
        path, _ = pick_score(pdir)
        room = (_load_json(path, {}) or {}).get('space') or 'hall'
    if not 0.0 <= send <= 1.0:
        raise ValueError('send is 0..1')
    ir = np.asarray(dsp_utils.make_ir(room, sr), dtype=np.float32)
    n_ir = min(len(ir), int(ROOM_TAIL_S * sr))
    ir = ir[:n_ir].copy()
    fade = min(n_ir, int(0.5 * sr))
    ir[n_ir - fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 1:
        y = np.stack([y, y], axis=1)
    from spatial_hrtf import _rust_ops
    wet = _rust_ops.stereo_convolve(y, ir)
    if wet is None:
        wet = np.stack([fftconvolve(y[:, c], ir[:, min(c, ir.shape[1] - 1)]) for c in range(2)], axis=1).astype(np.float32)
    out = np.zeros_like(wet)
    out[:len(y)] = y
    return out + np.float32(send) * wet


def rooms(pid):
    """The spaces an audition can be heard in: the project's score space first, then the engine's named rooms."""
    from mix_engine import dsp_utils
    pdir = project_dir(pid)
    path, _ = pick_score(pdir)
    own = (_load_json(path, {}) or {}).get('space')
    return dict(project=own, rooms=sorted(dsp_utils.ROOMS))


def save(pid, body):
    """{kind, preset, overwrite?, assign?: track name, add_track?: {name, role}} -> writes the preset (and the score)."""
    pdir = project_dir(pid)
    kind = body.get('kind')
    if kind not in KINDS:
        raise ValueError(f'kind must be one of {", ".join(KINDS)}')
    kind = detect_kind(body.get('preset'), kind)
    p = _clean(kind, body.get('preset'))
    name = str(p.get('name') or '')
    res = check(pid, dict(kind=kind, preset=p))
    if res['problems'] or res['rules']:
        return dict(ok=False, problems=res['problems'] + res['rules'])
    root, where = preset_root(pdir, body)
    path = os.path.join(root, KINDS[kind], name + '.json')
    import presets
    if presets.is_shipped(KINDS[kind], name):        # the skill's presets alone: is the name taken there?
        return dict(ok=False, problems=[f'"{name}" is a shipped {kind} preset: save your design under a new name '
                                        '(a project file of the same name would change every piece that plays it here)'])
    if os.path.exists(path) and not body.get('overwrite'):
        return dict(ok=False, exists=True, problems=[f'presets/{KINDS[kind]}/{name}.json exists in {where}'])
    written = []
    score_path = None
    score = None
    lib = body.get('to') == 'library'                # a library save writes the preset alone, never a score
    assign, add = (None, None) if lib else (body.get('assign'), body.get('add_track'))
    if assign or add:
        score_path, _ = pick_score(pdir, body.get('score'))
        if not score_path:
            return dict(ok=False, problems=['the project has no score'])
        score = load_json_strict(score_path, {}) or {}
        tracks = score.setdefault('tracks', [])
        inst = PREFIX[kind] + name
        if assign:
            t = next((t for t in tracks if t.get('name') == assign), None)
            if not t:
                return dict(ok=False, problems=[f'no part "{assign}" in the score'])
            if str(t.get('instrument', '')).startswith(('audio:', 'voice:', 'sfx:', 'env:')) or t.get('role') in ('drum', 'environment'):
                return dict(ok=False, problems=[f'"{assign}" is a {t.get("instrument")} part: a pitched instrument cannot replace it'])
        if add:
            tn = str(add.get('name') or '')
            if not NAME.match(tn) or any(t.get('name') == tn for t in tracks):
                return dict(ok=False, problems=[f'the new part needs a new name (lowercase, digits, _): "{tn}"'])
    out = {path: p}
    note = ''
    if score_path:
        tracks = score.setdefault('tracks', [])
        inst = PREFIX[kind] + name
        if assign:
            t = next((t for t in tracks if t.get('name') == assign), None)
            note = f'{assign}: {t.get("instrument")} -> {inst}'
            t['instrument'] = inst
        if add:
            tn = str(add.get('name') or '')
            import roles
            tracks.append(dict(name=tn, instrument=inst, role=roles.canonical(add.get('role') or 'melody'), notes=[]))
            note = f'new part {tn} on {inst}: write its notes in the Editor before a render'
        out[score_path] = score
    bshown = write_all(pdir, out)                   # the preset and the score land together or not at all
    written = [_show(f, pdir) for f in out]
    return dict(ok=True, written=written, instrument=PREFIX[kind] + name, note=note, backup=bshown)


# ---------------------------------------------------------------- examples
# kind -> the presets folder its examples come from. Every designer page asks here for "a preset the engine accepts".
EXAMPLE_KINDS = {'hybrid': 'hybrids', 'model': 'instruments', 'vocal': 'vocals', 'sfx': 'sfx', 'environment': 'environments',
                 'space': 'spaces', 'fx': 'fx'}
_EXAMPLES = {}


def _example_problems(pid, kind, name, p):
    """The same check the designer of `kind` runs before a save (and the project's rules). The AI guide (for_an_ai)
    rides inside an example but is never a value the engine reads."""
    p = {k: v for k, v in (p or {}).items() if k != 'for_an_ai'}
    if kind == 'fx':
        import presetlib
        return presetlib.check(pid, dict(kind='fx', name=name, preset=p))['problems']
    if kind in ('hybrid', 'model', 'vocal'):
        r = check(pid, dict(kind=kind, preset=p))
        return r['problems'] + r['rules']
    if kind == 'sfx':
        import presetlib
        return presetlib.check(pid, dict(kind='sfx', name=name, preset=p))['problems']
    if kind == 'environment':
        import ambience
        r = ambience.check(pid, dict(preset=p))
        return r['problems'] + r['rules']
    import rooms
    return rooms.analyze(pid, dict(preset=p)).get('problems') or []


def _with_expr_zones(kind, p):
    """An example with its first two voices (model) or layers (hybrid) handed over by expression: the first plays soft
    expression, the second fades in as it rises (an equal-power crossfade over the fade width). p itself when it has
    fewer than two."""
    key, zk = ('voices', 'exprs') if kind == 'model' else ('layers', 'expr_range') if kind == 'hybrid' else (None, None)
    items = p.get(key) if key else None
    if not isinstance(items, list) or len(items) < 2 or not all(isinstance(x, dict) for x in items[:2]):
        return p
    q = json.loads(json.dumps(p))
    q[key][0].update({zk: [0, 80], 'expr_fade': 24})
    q[key][1].update({zk: [56, 127], 'expr_fade': 24})
    return q


def example(pid, body):
    """{kind} -> {preset, name}: a shipped preset of that kind that passes its designer's own check, the smallest one
    first so it reads as a schema sample. A model gets the fills its designer offers (a character from its summary)."""
    kind = body.get('kind')
    if kind not in EXAMPLE_KINDS:
        raise ValueError(f'kind must be one of {", ".join(EXAMPLE_KINDS)}')
    if kind in _EXAMPLES:
        return _EXAMPLES[kind]
    pdir = project_dir(pid)

    def guided(p, n):                              # the AI's instructions ride on top: one copy of the JSON is a whole prompt
        import guides
        p = {k: v for k, v in p.items() if k != 'for_an_ai'}      # the template's own copy is replaced by the whole guide
        return dict(preset={'for_an_ai': guides.guide(kind, p, n), **p}, name=n)
    if kind in ('hybrid', 'model'):                  # the shipped single-instrument template: fx and the AI's instructions inside
        try:
            import testbed
            t = testbed.single(kind)
            if t and not _example_problems(pid, kind, t['name'], {k: v for k, v in t['instrument'].items() if k not in ('for_an_ai', 'type')}):
                _EXAMPLES[kind] = guided(t['instrument'], t['name'])
                return _EXAMPLES[kind]
        except Exception:
            pass                                     # fall back to the smallest shipped preset

    def shipped():
        import presets
        out = []
        for n, p in presets.load(EXAMPLE_KINDS[kind]).items():
            if isinstance(p, dict) and presets.is_shipped(EXAMPLE_KINDS[kind], n) and not n.startswith('_'):
                if kind == 'model' and not str(p.get('engine') or '').startswith('instrument/'):
                    continue
                out.append((len(json.dumps(p)), n, {k: v for k, v in p.items() if not str(k).startswith('_')}))
        return sorted(out, key=lambda x: (x[0], x[1]))
    for _size, n, p in _with_project(pdir, shipped)[:25]:
        p = json.loads(json.dumps(p))
        p.setdefault('name', n) if kind != 'sfx' else None
        if kind in ('model', 'hybrid'):
            p.update({k: v for k, v in fills(kind, p).items() if k != 'name'})
        try:
            if not _example_problems(pid, kind, n, p):
                q = _with_expr_zones(kind, p)    # the sample also shows expression layers, when they still pass
                if q is not p and not _example_problems(pid, kind, n, q):
                    p = q
                _EXAMPLES[kind] = guided(p, n)
                return _EXAMPLES[kind]
        except Exception:
            continue
    raise KeyError(f'no shipped {kind} preset passes the check to show as an example')


def templates(pid, body):
    """{kind} -> {templates: [{name, label}], presets: {name: preset}}: the shipped presets of that kind, smallest
    first, each carrying its AI guide (the same JSON "Show an example" shows, picked by name)."""
    import guides
    import presets
    kind = body.get('kind')
    folder = EXAMPLE_KINDS.get(kind) or (kind if kind in presets.KINDS else None)
    if folder is None:
        raise ValueError(f'kind must be one of {", ".join(sorted(set(EXAMPLE_KINDS) | set(presets.KINDS)))}')
    rows = []
    for n, p in presets.load(folder).items():
        if not isinstance(p, dict) or n.startswith('_') or not presets.is_shipped(folder, n):
            continue
        if kind == 'model' and not str(p.get('engine') or '').startswith('instrument/'):
            continue
        rows.append((len(json.dumps(p)), n, {k: v for k, v in p.items() if not str(k).startswith('_')}))
    rows.sort(key=lambda x: (x[0], x[1]))
    out, names = {}, []
    for size, n, p in rows[:40]:
        out[n] = {'for_an_ai': guides.guide(kind, p, n), **p}
        names.append(dict(name=n, label=f'{n} ({size} B)'))
    return dict(templates=names, presets=out)


def guide(pid, body):
    """{kind} -> {lines, unknown, out_of_range}: the AI guide of a kind and its strictness in plain words (the JSON box
    shows them folded, under the box, and copies them with the preset)."""
    import guides
    kind = str(body.get('kind') or '')
    lines = _with_project(project_dir(pid), lambda: guides.guide(kind))   # a project's own _fields.json lines too
    unknown, rng = guides.strictness(kind)
    return dict(lines=lines, unknown=unknown, out_of_range=rng)


def add_sfz_library(pid, body):
    """{folder, name, licence, licence_read, attribution?, homepage?, where: 'project'|'library'} -> an SFZ library the
    instrument designer can play. The folder is copied into <project>/libs/sfz/<name> (this project only) or the
    user's own library (~/.config/music-generator/libs/sfz/<name>, read by every project), scanned by
    library_ingest.py, and its sfzlib preset written beside it. Refuses an unread licence, as the command line does.
    Returns {ok, name, instruments, where, problems, notes}."""
    import library_ingest
    import presets
    import sfz_libs
    pdir = project_dir(pid)
    folder = os.path.abspath(os.path.expanduser(str(body.get('folder') or '').strip().strip('"')))
    name = presets._norm(str(body.get('name') or '').strip())
    licence = str(body.get('licence') or '').strip()
    where = 'library' if body.get('where') == 'library' else 'project'
    problems = []
    if not body.get('licence_read'):
        problems.append('Tick "I have read the licence" first. A library whose licence nobody read can\'t be used.')
    if not licence:
        problems.append('Say which licence the library is under (for example "CC0 1.0").')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_]{1,40}', name or ''):
        problems.append('Give the library a short name: letters, numbers and _ only (for example my_strings).')
    if not os.path.isdir(folder):
        problems.append(f'No folder at {folder}. Pick the folder that holds the .sfz files.')
    if problems:
        return dict(ok=False, problems=problems)
    base = sfz_libs.user_root() if where == 'library' else Path(pdir)
    exists = _with_project(pdir, lambda: name in sfz_libs.registry())
    if exists and not body.get('overwrite'):
        return dict(ok=False, problems=[f'A library called "{name}" already exists. Pick another name.'])
    dest = sfz_libs.lib_dir(sfz_libs.libs_root(base), name)
    if os.path.realpath(folder) != os.path.realpath(dest):
        if os.path.realpath(str(dest)).startswith(os.path.realpath(folder) + os.sep):
            return dict(ok=False, problems=['The library can\'t be copied into a folder inside itself. Pick its own folder.'])
        if not any(f.lower().endswith('.sfz') for _, _, fs in os.walk(folder) for f in fs):
            return dict(ok=False, problems=['That folder has no .sfz files in it (or in its subfolders).'])
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(folder, dest)
    report = library_ingest.build_report(str(dest), name, licence, True, body.get('homepage') or None, None, False,
                                         body.get('attribution') or None)
    library_ingest.write_outputs(report, str(base), str(dest))
    pre = os.path.join(str(base), 'presets', 'sfzlib', name + '.json')
    if where == 'library' and os.path.realpath(os.path.dirname(os.path.dirname(pre))) != os.path.realpath(presets.user_dir()) and os.path.exists(pre):
        os.makedirs(os.path.join(presets.user_dir(), 'sfzlib'), exist_ok=True)     # MUSICGEN_USER_PRESETS moved the library
        pre = shutil.move(pre, os.path.join(presets.user_dir(), 'sfzlib', name + '.json'))
    insts = []
    if os.path.exists(pre):
        with open(pre, encoding='utf-8') as fh:
            insts = sorted((json.load(fh).get('instruments') or {}))
    bad = [p for p in (report['inventory'].get('sfz_patches') or []) if p.get('error')]
    out_problems = [f'{p["sfz"]}: could not be read ({p["error"]})' for p in bad[:8]]
    if not insts:
        out_problems.append('No playable .sfz patch was found, so the library has no instruments to pick.')
    entry_bad = _with_project(pdir, lambda: sfz_libs.entry_problems(name, sfz_libs.registry().get(name, {}))) if insts else []
    out_problems += [str(x) for x in entry_bad]
    return dict(ok=bool(insts) and not entry_bad, name=name, where=where, instruments=insts, folder=str(dest),
                problems=out_problems, notes=[n for n in report.get('notes') or [] if 'libs/' not in n][:2])
