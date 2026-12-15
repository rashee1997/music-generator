"""articulation_map.py - per-part articulation maps, the way Cubase expression maps and Logic articulation sets work.

A part names its playing styles once; each note then says which one it plays with `art`. The map turns a name the
composer writes (`short`, `con_sord`, `harmonics`) into what the part's engine plays:

    "articulation_map": "orchestral_strings"          # a shared map, presets/articulation_maps/<name>.json
    "articulation_map": {                              # or the map itself, on the track
        "extends": "orchestral_strings",               # optional: start from a shared map, then add or replace names
        "default": "sustain",                          # what a note without `art` plays (optional)
        "articulations": {
            "short":    {"art": "staccato", "length": 0.5, "velocity": 1.1},
            "con_sord": {"group": 2, "type": "direction", "cc": {"32": 2}},
            "trem":     {"art": "tremolo", "keyswitch": 25}
        }}

An articulation's output (Cubase calls it "output mapping"); every key is optional:

    art        what the engine plays: a modelled technique (references/data/presets/techniques/techniques.json), an SFZ
               articulation or key-switch name the part's bank knows, or a long one (legato, tenuto, sustain)
    group      1..8. Articulations of different groups combine on one note: `"art": "con_sord+short"`
    type       "attribute" (default): this note only. "direction": this note and every later note, until another
               direction of the same group (Cubase's direction type, like a written "con sord." ... "senza sord.")
    length     0.05..4, the note's length times this (a staccato from a sustain patch)
    velocity   0.05..2, the note's velocity times this (an accent)
    transpose  -48..48 semitones (a library that puts an articulation an octave up)
    keyswitch  a MIDI note or a list of them, sent as a short note just before the note: for samplers and VST3
               instruments that switch on keys. On a modelled part the key-switch note is not played.
    program    0..127 and cc {"<number>": 0..127}, channel 1..16: kept on the note (kw.program, kw.cc, kw.channel) for
               engines and exports that speak MIDI

A note's `art` must be a name of the map (or several joined with "+"). An unknown name stops the render with the
nearest known names, the way intent.py does, so a typo never plays the wrong technique in silence. A part with no map
plays its `art` exactly as before: nothing here runs.
"""
import difflib

GROUPS = 8
KEYS = ('art', 'group', 'type', 'length', 'velocity', 'transpose', 'keyswitch', 'program', 'cc', 'channel', 'note')
TYPES = ('attribute', 'direction')
NEUTRAL = ('sustain', 'normal', 'arco', 'ord', 'ordinario')   # the part's own long sound: no engine art at all
KS_BEATS = 0.0625                    # a key-switch note lasts a 64th, and ends where its note starts


def _load_named(name):
    import presets
    p = presets.exact('articulation_maps', name)
    if p is None:
        known = sorted(presets.load('articulation_maps'))
        near = difflib.get_close_matches(str(name), known, n=3, cutoff=0.5)
        raise ValueError(f'articulation map "{name}" is not a preset (presets/articulation_maps/<name>.json)'
                         + (f'; nearest: {", ".join(near)}' if near else f'; known: {", ".join(known) or "none"}'))
    return {k: v for k, v in p.items() if not k.startswith('_') and k not in ('name', 'description')}


def resolve_map(spec, seen=()):
    """The full map of a track's `articulation_map` (a preset name or an object, with `extends` followed), or None."""
    if spec is None or spec == {}:
        return None
    if isinstance(spec, str):
        if spec in seen:
            raise ValueError(f'articulation map "{spec}" extends itself')
        return resolve_map(_load_named(spec), seen + (spec,))
    if not isinstance(spec, dict):
        raise ValueError('articulation_map: a preset name or {"articulations": {...}}')
    base = {'articulations': {}}
    if spec.get('extends'):
        base = resolve_map(str(spec['extends']), seen) or base
    out = {'articulations': dict(base.get('articulations') or {})}
    for name, a in (spec.get('articulations') or {}).items():
        out['articulations'][str(name)] = dict(a or {})
    dflt = spec.get('default', base.get('default'))
    if dflt:
        out['default'] = str(dflt)
    return out


def problems(spec, where='articulation_map'):
    """What is wrong with a track's `articulation_map` (empty = good)."""
    if spec is None:
        return []
    try:
        m = resolve_map(spec)
    except ValueError as exc:
        return [f'{where}: {exc}']
    if m is None:
        return []
    arts = m.get('articulations')
    if not isinstance(arts, dict) or not arts:
        return [f'{where}: "articulations" is an object of at least one name']
    out = []
    for name, a in arts.items():
        at = f'{where}.{name}'
        if not name or '+' in name:
            out.append(f'{at}: a name is not empty and has no "+"')
        if not isinstance(a, dict):
            out.append(f'{at}: an object')
            continue
        bad = [k for k in a if k not in KEYS]
        if bad:
            out.append(f'{at}: unknown key(s) {", ".join(bad)}; known: {", ".join(KEYS)}')
        try:
            if 'group' in a and not 1 <= int(a['group']) <= GROUPS:
                out.append(f'{at}: group is 1..{GROUPS}')
            if 'type' in a and a['type'] not in TYPES:
                out.append(f'{at}: type is attribute or direction')
            for k, lo, hi in (('length', 0.05, 4.0), ('velocity', 0.05, 2.0), ('transpose', -48, 48),
                              ('program', 0, 127), ('channel', 1, 16)):
                if k in a and not lo <= float(a[k]) <= hi:
                    out.append(f'{at}: {k} {a[k]} is outside {lo}..{hi}')
            ks = a.get('keyswitch')
            for p in ([] if ks is None else ks if isinstance(ks, list) else [ks]):
                if not 0 <= int(p) <= 127:
                    out.append(f'{at}: keyswitch {p} is outside 0..127')
            for c, v in (a.get('cc') or {}).items():
                if not 0 <= int(c) <= 127 or not 0 <= int(v) <= 127:
                    out.append(f'{at}: cc {c}={v} is outside 0..127')
        except (TypeError, ValueError, AttributeError):
            out.append(f'{at}: numbers expected')
    if m.get('default') and m['default'] not in arts:
        out.append(f'{where}: default "{m["default"]}" is not one of its articulations')
    return out


def names(spec):
    """The articulation names a part's map offers (for the page's articulation lane), or []."""
    try:
        m = resolve_map(spec)
    except ValueError:
        return []
    return sorted((m or {}).get('articulations') or {})


def _unknown(name, arts, where):
    near = difflib.get_close_matches(name, list(arts), n=3, cutoff=0.4)
    return ValueError(f'{where}: articulation "{name}" is not in the part\'s map'
                      + (f'; nearest: {", ".join(near)}' if near else f'; known: {", ".join(sorted(arts))}'))


def note_problems(tr):
    """Notes whose `art` the part's map does not know (empty = good, or no map)."""
    if not tr.get('articulation_map'):
        return []
    try:
        m = resolve_map(tr['articulation_map'])
    except ValueError as exc:
        return [f'{tr.get("name")}: {exc}']
    arts, out = m.get('articulations') or {}, []
    for n in tr.get('notes') or []:
        for a in str(n.get('art') or '').split('+'):
            if a and a not in arts:
                out.append(str(_unknown(a, arts, f'{tr.get("name")} beat {n.get("t")}')))
    return sorted(set(out))


def resolve(tr):
    """The track with its notes as the engine plays them: each note's map names turned into its output. A track with
    no map is returned unchanged (the same object). Raises ValueError on an unknown name."""
    spec = tr.get('articulation_map')
    if not spec:
        return tr
    m = resolve_map(spec)
    arts = m['articulations']
    where = str(tr.get('name') or tr.get('instrument') or 'track')
    held = {}                                        # group -> the direction that holds
    out, ks_notes = [], []
    last_ks = None
    for n in sorted((dict(x) for x in tr.get('notes') or []), key=lambda x: float(x.get('t', 0))):
        names_ = [a for a in str(n.get('art') or '').split('+') if a]
        if not names_ and m.get('default'):
            names_ = [m['default']]
        picked = {}
        for a in names_:
            if a not in arts:
                raise _unknown(a, arts, f'{where} beat {n.get("t")}')
            spec_a = arts[a]
            g = int(spec_a.get('group', 1))
            picked[g] = a
            if spec_a.get('type') == 'direction':
                held[g] = a
        for g, a in held.items():
            picked.setdefault(g, a)
        engine_arts, kw = [], dict(n.get('kw') or {})
        length = vel = 1.0
        tr_st, ks = 0, []
        for g in sorted(picked):
            a = arts[picked[g]]
            if a.get('art') and str(a['art']).lower() not in NEUTRAL:
                engine_arts.append(str(a['art']))
            length *= float(a.get('length', 1.0))
            vel *= float(a.get('velocity', 1.0))
            tr_st += int(a.get('transpose', 0))
            k = a.get('keyswitch')
            ks += [] if k is None else [int(x) for x in (k if isinstance(k, list) else [k])]
            if 'program' in a:
                kw['program'] = int(a['program'])
            if a.get('cc'):
                kw['cc'] = dict(kw.get('cc') or {}, **{str(c): int(v) for c, v in a['cc'].items()})
            if 'channel' in a:
                kw['channel'] = int(a['channel'])
        n.pop('technique', None)
        if engine_arts:
            n['art'] = engine_arts[0]               # the lowest group's: what a sampler or SFZ bank switches on
            if len(engine_arts) > 1:
                n['technique'] = '+'.join(engine_arts)   # a modelled part plays each in turn (techniques.apply)
        else:
            n.pop('art', None)                      # a plain sustain, or a map name with no engine art of its own
        if picked:
            n['art_name'] = '+'.join(picked[g] for g in sorted(picked))
        if length != 1.0:
            n['d'] = round(max(0.01, float(n.get('d', 1.0)) * length), 5)
        if vel != 1.0:
            v = float(n.get('v', 80))
            n['v'] = round(min(1.0, v * vel), 4) if v <= 1.0 else int(max(1, min(127, round(v * vel))))
        if tr_st and 'p' in n:
            n['p'] = int(max(0, min(127, int(n['p']) + tr_st)))
        if kw:
            n['kw'] = kw
        if ks and ks != last_ks:
            t0 = max(0.0, float(n['t']) - KS_BEATS)
            for p in ks:
                ks_notes.append(dict(t=round(t0, 5), d=round(max(0.001, float(n['t']) - t0) or KS_BEATS, 5), p=p, v=1,
                                     kw={'keyswitch': True}))
            last_ks = ks
        out.append(n)
    res = dict(tr, notes=sorted(out + ks_notes, key=lambda x: float(x['t'])))
    res.pop('articulation_map', None)
    res['_articulations_resolved'] = True
    return res


def drop_keyswitch_notes(notes):
    """A modelled part plays no key-switch note: the notes without them."""
    return [n for n in notes if not ((n.get('kw') or {}).get('keyswitch'))]
