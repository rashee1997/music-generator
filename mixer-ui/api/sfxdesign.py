"""sfxdesign.py - the SFX designer's engine side: what a one-hit effect can be made of, one hit rendered through the
engine with the checks a hit must pass, and a hit placed in the score.

    catalog(pid)                  the sfx presets (project / shipped, and which way each is made), the vocabulary of each
                                  way (layers: the layer keys, sources and ranges; scene: materials, shapes, interactions, action keys, propagation keys; model and
                                  spec: their layer kinds; generator: the built-in recipes) and a starting preset per way
    render(pid, body)             (wav, meta): one hit of the preset at a seed, as the score's i-th hit plays it (seed+i);
                                  meta: the hit check (sfx.acceptable), peak, RMS, crest, spectral centroid, length
    place(pid, body)              {sfx, at_beats, d_beats?, v?, name?}: a new effects part in the score with that hit
    upload(pid, data, q)          a WAV (or FLAC / AIFF / OGG) from a library or a recording, kept in the project at
                                  sounds/sfx/<effect>/<file>.wav for a "recorded" preset to play; its source and licence
                                  are required before a byte is written

Everything is the engine's: the sound comes from sfx_engine/oneshot.py on the preset staged where the project would
hold it (presetlib._staged), the vocabulary from phys_core and sfx.py, the check from sfx.acceptable. Check and save
go through presetlib (presets.preset_problems, presets/sfx/<name>.json).
"""
import os
import re
import shutil

from common import ENGINE_LOCK, TEST_SECONDS, _load_json, _show, _write_json, backup
from projects import pick_score, project_dir

MAX_S = TEST_SECONDS[2]
NAME = re.compile(r'^[a-z][a-z0-9_]{0,39}$')
MAX_UPLOAD = 200 * 1024 * 1024
SOUNDS = os.path.join('sounds', 'sfx')          # <project>/sounds/sfx/<effect>/: sounds brought in, never written by a render

# a starting preset per way of making a hit; every number is a starting value to tune by ear and from the research
STARTERS = {
    'layers': {'seconds': 2.5, 'character': '', 'layers': [
        {'name': 'sub_thump', 'source': {'generator': 'boom'}, 'lp': 180, 'gain_db': -2,
         'note': 'the weight: low-passed so it never fights the body'},
        {'name': 'impact_body', 'source': {'generator': 'impact'}, 'at_s': 0.0, 'hp': 80, 'vary': {'gain_db': 1.5, 'pitch_semitones': 0.5},
         'note': 'the hit itself; vary keeps two hits from being one sample'},
        {'name': 'shard_crack', 'alternatives': [{'generator': 'hit'}, {'generator': 'glass_break'}], 'seconds': 0.4, 'hp': 1500,
         'gain_db': -6, 'fade_out_s': 0.1, 'note': 'the transient: one of two per hit'},
        {'name': 'reversed_air_tail', 'source': {'generator': 'whoosh'}, 'at_s': 0.05, 'pitch_semitones': -7, 'reverse': True,
         'gain_db': -9, 'gain_curve': [[0, -24], [0.3, 0], [2.0, -30]], 'fade_out_s': 0.4,
         'note': 'a reversed, pitched-down air tail drawn over time'}]},
    'scene': {'seconds': 1.5, 'character': '', 'scene': {
        'seconds': 1.5, 'calibration': {'normalize': 'energy', 'level_db': 0},
        'objects': {'body': {'material': 'oak', 'geometry': {'shape': 'plate', 'width_m': 0.4, 'thickness_m': 0.02}, 'modes': 8}},
        'timeline': [{'at': 0.05, 'interaction': 'impact', 'target': 'body', 'velocity_m_s': 2.0}]}},
    'model': {'seconds': 1.5, 'character': '', 'model': {'seconds': 1.5, 'voices': [
        {'name': 'body', 'excite': {'kind': 'impact', 'tau': 0.004},
         'resonator': {'kind': 'modal', 'law': 'membrane', 'f1': 180, 'n': 6, 't60': 0.3}}]}},
    'spec': {'seconds': 1.5, 'character': '', 'spec': {'seconds': 1.5, 'layers': [
        {'kind': 'noise', 'band': [800, 4000], 'env': {'attack': 0.05, 'decay': 0.3}, 'gain': 0.6}]}},
    'generator': {'seconds': 2.0, 'character': '', 'generator': 'whoosh', 'params': {}},
    'recorded': {'seconds': 2.0, 'character': '', 'recorded': {'files': [], 'source': '', 'licence': ''}},
    'trailer': {'seconds': 3.5, 'character': '', 'trailer': {
        'category': 'hit', 'seconds': 3.5, 'impact_s': 0.04, 'layers': {
            'sub': {'source_id': 'sub_subdrop_cc0', 'gain_db': 0.0, 'lp_hz': 110.0},
            'body': {'source_id': 'body_taiko_slam_cc0', 'gain_db': -1.5},
            'transient': {'source_id': 'transient_anvil_crack_cc0', 'gain_db': -2.0, 'hp_hz': 900.0},
            'tail': {'source_id': 'tail_cavern_bloom_cc0', 'gain_db': -6.0, 'offset_ms': 25.0}}}},
}


def way_of(p):
    """Which way a preset makes its sound: the newest one present wins, as oneshot.make reads it."""
    for k in ('layers', 'recorded', 'trailer', 'scene', 'model', 'spec', 'generator'):
        if p.get(k) is not None:
            return k
    return None


def missing_files(p, pdir):
    """What a preset needs on disk and does not have, in words with the way to get it, or None when it can play."""
    try:
        if isinstance(p.get('trailer'), dict):
            from sfx_engine import trailer_kit
            gone = [role for role, ly in (p['trailer'].get('layers') or {}).items()
                    if isinstance(ly, dict) and not trailer_kit._resolve_layer_file(ly, project_dirs=(pdir,))]
            if gone:
                cat_ = p['trailer'].get('category', 'hit')
                return (f'its {", ".join(gone)} recording(s) are not downloaded: python scripts/trailer_fetch.py --category {cat_} '
                        f'(CC0/CC-BY files; read their licences first)')
        if isinstance(p.get('recorded'), dict):
            import sfx
            files = p['recorded'].get('files') or []
            if not files:
                return 'no WAV file yet: bring one in with its source and licence'
            gone = [os.path.basename(f) for f in sfx.recorded_paths(p) if not os.path.isfile(f)]
            if gone:
                return f'{len(gone)} of its WAV files are not on disk ({", ".join(gone[:3])}): bring them in again'
    except Exception as e:                             # a preset the check cannot read says so, never silently
        return f'cannot check its files: {e}'
    return None


def catalog(pid):
    import presetlib
    import presets
    import sfx
    from sfx_engine import layers as sfx_layers
    import phys_core.geometry as geo
    import phys_core.materials as mat
    import phys_core.render as prender
    import phys_core.scene as scene
    import phys_core.mechanisms as mech
    import phys_core.motion as motion
    pdir = project_dir(pid)

    def run():
        items = []
        for name, p in sorted(presets.load('sfx').items()):
            if isinstance(p, dict) and way_of(p):         # a data file in the folder (trailer_sources.json) is not an effect
                items.append(dict(name=name, origin=presetlib._origin(p, pdir), way=way_of(p), seconds=p.get('seconds'),
                                  summary=presetlib._summary(p), missing=missing_files(p, pdir)))
        mats = sorted(set(mat.PRESETS) | set((presets.load('materials') or {}).keys()))
        return items, mats
    items, mats = presetlib._with(pdir, run)
    used = {}
    path, _ = pick_score(pdir, None)
    for t in ((_load_json(path, {}) or {}).get('tracks') or []) if path else []:
        inst = str(t.get('instrument') or '')
        if inst.startswith('sfx:'):
            used.setdefault(inst[4:], []).append(t.get('name'))
    return dict(items=items, used=used, starters=STARTERS, generators=list(sfx.GENERATORS),
                interactions=list(prender.INTERACTIONS), materials=mats, shapes=list(geo.SHAPES),
                families=list(mat.FAMILIES), action_keys=list(scene.ACTION_KEYS), propagation_keys=list(scene.PROPAGATION_KEYS),
                spec_layers=['noise', 'glide', 'tone', 'click'], preset_keys=sorted(sfx.PRESET_KEYS),
                mechanisms=mech.catalog(), motion_keys=list(motion.PASS_KEYS),
                sounds=_sounds(pdir), sounds_dir=SOUNDS.replace(os.sep, '/'), max_upload_mb=MAX_UPLOAD // 2 ** 20,
                trailer_categories=['braam', 'riser', 'whoosh', 'hit'],
                trailer_roles=['sub', 'body', 'transient', 'tail'],
                layer_keys=sorted(sfx_layers.LAYER_KEYS), layer_sources=list(sfx_layers.SOURCE_KEYS),
                layer_vary=sorted(sfx_layers.VARY_KEYS), layer_ranges={k: list(v) for k, v in sfx_layers.RANGES.items()},
                max_layers=sfx_layers.MAX_LAYERS)


def _sounds(pdir):
    """Every file already in sounds/sfx/ ({effect: [relative path]}), so a take can be reused by another effect."""
    return listing(pdir, SOUNDS)


def upload(pid, data, q):
    """q: effect, filename, source, licence. Decodes the file (it must be audio), writes it as a WAV at its own rate and
    channels under sounds/sfx/<effect>/ (a new name when one is taken: nothing is overwritten) and returns
    {ok, file, seconds, rate, channels, peak_db}. The preset is not changed here: the designer adds the file to the
    effect's "recorded" block, and Save writes it."""
    import sfx
    return store(project_dir(pid), SOUNDS, q.get('effect'), 'effect', data, q, MAX_UPLOAD, sfx.RECORDED_MAX_S,
                 'long for a one-hit effect: cut the hit you want first, or bring it as an ambience or a recorded part')


def store(pdir, sounds, owner, what, data, q, max_bytes, max_s, too_long):
    """A sound brought into the project: decoded (it must be audio), written as a float WAV at its own rate and channels
    to <pdir>/<sounds>/<owner>/<name>.wav under a name never taken before, with its source and licence required first.
    Shared by the SFX and Ambience designers."""
    import io
    import numpy as np
    import soundfile as sf
    owner = str(owner or '').strip().lower()
    source, licence = str(q.get('source') or '').strip(), str(q.get('licence') or '').strip()
    if not NAME.match(owner):
        raise ValueError(f'{what}: a lowercase name of letters, digits and _ (the {what} the file belongs to)')
    if not source or not licence:
        raise ValueError('say where the file comes from (source: the library or who recorded it) and its licence first')
    if not data:
        raise ValueError('the file is empty')
    if len(data) > max_bytes:
        raise ValueError(f'the file is larger than {max_bytes // 2 ** 20} MB')
    try:
        x, fs = sf.read(io.BytesIO(data), dtype='float32', always_2d=True)
    except Exception as exc:
        raise ValueError(f'not an audio file the engine can read (WAV, FLAC, AIFF or OGG): {exc}')
    if not len(x):
        raise ValueError('the file holds no samples')
    if len(x) / fs > max_s:
        raise ValueError(f'{len(x) / fs:.0f} s is {too_long} (at most {max_s:.0f} s)')
    stem = re.sub(r'[^a-z0-9_]+', '_', os.path.splitext(os.path.basename(str(q.get('filename') or 'take')))[0].lower()).strip('_')[:48] or 'take'
    with ENGINE_LOCK:
        d = os.path.join(pdir, sounds, owner)
        os.makedirs(d, exist_ok=True)
        name, i = stem, 2
        while os.path.exists(os.path.join(d, name + '.wav')):
            name = f'{stem}_{i}'
            i += 1
        path = os.path.join(d, name + '.wav')
        sf.write(path, x, fs, subtype='FLOAT')
    peak = float(np.max(np.abs(x)))
    return dict(ok=True, file=f'{sounds}/{owner}/{name}.wav'.replace(os.sep, '/'), seconds=round(len(x) / fs, 3),
                rate=int(fs), channels=int(x.shape[1]), peak_db=round(float(20 * np.log10(max(peak, 1e-9))), 1),
                source=source, licence=licence)


def listing(pdir, sounds):
    """Every WAV already under <pdir>/<sounds>/ ({owner: [relative path]}), so a file can be reused."""
    root, out = os.path.join(pdir, sounds), {}
    if os.path.isdir(root):
        for eff in sorted(os.listdir(root)):
            d = os.path.join(root, eff)
            if os.path.isdir(d):
                out[eff] = [f'{sounds}/{eff}/{f}'.replace(os.sep, '/') for f in sorted(os.listdir(d)) if f.lower().endswith('.wav')]
    return out


def render(pid, body):
    """{preset, name?, seed?, seconds?} -> (wav bytes, meta)."""
    import numpy as np
    import presetlib
    pdir = project_dir(pid)
    p = body.get('preset')
    if not isinstance(p, dict):
        raise ValueError('a preset is a JSON object')
    seconds = float(body.get('seconds') or p.get('seconds') or 2.0)
    if not 0.05 <= seconds <= MAX_S:
        raise ValueError(f'a hit is 0.05 to {MAX_S:.0f} s')
    seed = int(body.get('seed') or 1)
    name = 'ui_sfx_' + re.sub(r'[^a-z0-9_]', '', str(body.get('name') or 'x').lower())[:24]
    tmp = presetlib._staged('sfx', name, p)
    try:
        def run():
            import sfx
            x, source, note = sfx.make(name, seconds, sfx.SR, seed)
            return np.asarray(x, np.float64), sfx.SR, source, note
        x, sr, source, note = presetlib._with(pdir, run, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    import sfx
    try:
        ok, why = sfx.acceptable(x, sr, seconds)
    except Exception as exc:                         # the check itself failing is reported, not hidden
        ok, why = False, f'the check could not run ({type(exc).__name__}: {exc})'
    mono = x if x.ndim == 1 else x.mean(axis=1)
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    rms = float(np.sqrt(np.mean(mono ** 2))) if mono.size else 0.0
    spec = np.abs(np.fft.rfft(mono[: 1 << 16])) if mono.size else np.zeros(1)
    freqs = np.fft.rfftfreq(min(len(mono), 1 << 16), 1.0 / sr) if mono.size else np.zeros(1)
    centroid = float((spec * freqs).sum() / max(1e-12, spec.sum()))
    meta = dict(ok=bool(ok), why=str(why or ''), source=source, note=re.sub(r'\S*mixer_preset_\w+\S*', '(unsaved)', str(note or '')), seed=seed,
                length_s=round(len(mono) / sr, 3), peak_db=round(float(20 * np.log10(max(peak, 1e-9))), 1),
                rms_db=round(float(20 * np.log10(max(rms, 1e-9))), 1), crest=round(peak / max(rms, 1e-12), 1),
                centroid_hz=round(centroid))
    return presetlib._wav(x, sr), meta


def place(pid, body):
    """A new effects part playing one hit of `sfx` at `at_beats` (the score is backed up first)."""
    import presets
    import presetlib
    pdir = project_dir(pid)
    name_sfx = str(body.get('sfx') or '')
    if not presetlib._with(pdir, lambda: presets.find_sfx(name_sfx)):
        raise ValueError(f'no sfx preset "{name_sfx}" (save the design first)')
    at, d = float(body.get('at_beats') or 0.0), float(body.get('d_beats') or 2.0)
    if at < 0 or not 0 < d <= 256:
        raise ValueError('a hit starts at 0 or later and lasts more than 0 beats')
    v = float(body.get('v') if body.get('v') is not None else 0.8)
    if not 0 < v <= 127:
        raise ValueError('v is a gain 0..1 or a MIDI velocity up to 127')
    with ENGINE_LOCK:
        path, _ = pick_score(pdir, body.get('score'))
        if not path:
            raise ValueError('the project has no score')
        score = _load_json(path, {}) or {}
        tracks = score.setdefault('tracks', [])
        names = {str(t.get('name')) for t in tracks if isinstance(t, dict)}
        tn = str(body.get('name') or f'sfx_{name_sfx}')
        if not NAME.match(tn):
            raise ValueError('a part name of lower-case letters, digits and _')
        base, i = tn, 2
        while tn in names:
            tn = f'{base}_{i}'
            i += 1
        tracks.append(dict(name=tn, instrument=f'sfx:{name_sfx}', role='fx',
                           notes=[dict(t=round(at, 4), d=round(d, 4), p=60, v=v)]))
        saved = backup(pdir, [path])
        _write_json(path, score)
    return dict(ok=True, part=tn, written=[_show(path, pdir)], backup=saved,
                note='A new effects part: Render to hear the hit in the mix (it is its own stem, and each hit a component).')
