#!/usr/bin/env python3
"""bank_performance.py - the SoundFont renderer's performance features, as data.

A SoundFont 2 file is one sample per key per velocity zone: it has no round robin, no key-off sample and no legato
transition, and TinySoundFont applies no modulators either. Those features therefore live on the *bank* and on the
*renderer*, and every number they use is declared in JSON:

  references/data/presets/performance/performance.json     the shipped defaults (what a piece inherits)
  <project>/presets/performance/performance.json           a piece's own values, deep-merged over the shipped ones

`presets.py` treats `banks` as a preset kind, so a project overrides any key it wants and inherits the rest, exactly as
it does for the mix preset. Nothing here decides a number: this module checks a declaration (an unknown key, an
out-of-range value or a role that does not exist is an error, never a silent default) and resolves it for a track.

The layout of a built bank is *measured off the bank*, not typed twice: `soundbank_build.py` writes
`<bank>.features.json` beside the .sf2 (which bank numbers hold the round-robin variants, where the release and legato
samples live, which microphone sets exist), and this module reads that sidecar. A bank built elsewhere may carry a
hand-written sidecar; without one, every feature is absent and the bank plays one sample per key as before.
"""
import json
import os

import presets
import roles as rolelib

KIND = 'performance'                    # the preset kind (presets.py): references/data/presets/performance/, <project>/presets/performance/
DOC = 'performance'                     # the preset a project overrides by writing a file of this name

BLOCKS = ('round_robin', 'release', 'legato', 'mics', 'mic_array', 'damping', 'audit')
KEYS = {
    'round_robin': ('enabled', 'roles', 'min_gap_s', 'avoid_immediate_repeat', 'takes', 'variation', 'note'),
    'release': ('enabled', 'roles', 'gain_db', 'hold_ms', 'delay_ms', 'min_note_s', 'channels', 'note'),
    'legato': ('enabled', 'roles', 'articulations', 'window_s', 'max_interval', 'crossfade_ms', 'sustain_delay_ms',
               'start_cc', 'hold_ms', 'channels', 'note'),
    'mics': ('enabled', 'max_passes', 'note'),
    # simulated microphone positions of a MODELLED instrument (instrument_engine/mic_array.py); `mics` above is a bank's recorded sets
    'mic_array': ('enabled', 'setup', 'mics', 'space', 'reference_m', 'source_radius_m', 'directivity_floor_db', 'room_db', 'align_to', 'note'),
    # a modelled struck or plucked part stopped by hand: notes with one of these articulations die with this T60 at their end
    'damping': ('enabled', 'articulations', 'release_t60_s', 'note'),
    'audit': ('min_rr', 'require_release', 'note'),
}
# name -> (low, high, kind). A range is the contract: a number outside it is refused, not clamped.
RANGES = {
    ('round_robin', 'min_gap_s'): (0.0, 2.0, 'number'),
    ('round_robin', 'takes'): (1, 16, 'int'),            # a model's variants: another strike, not another recording
    ('round_robin', 'variation'): (0.0, 0.5, 'number'),   # how far the contact point may move between takes
    ('release', 'gain_db'): (-60.0, 0.0, 'number'),
    ('release', 'hold_ms'): (10.0, 2000.0, 'number'),
    ('release', 'delay_ms'): (0.0, 200.0, 'number'),
    ('release', 'min_note_s'): (0.0, 2.0, 'number'),
    ('legato', 'window_s'): (0.0, 0.3, 'number'),
    ('legato', 'max_interval'): (1, 24, 'int'),
    ('legato', 'crossfade_ms'): (1.0, 200.0, 'number'),
    ('legato', 'sustain_delay_ms'): (0.0, 200.0, 'number'),
    ('legato', 'start_cc'): (1, 127, 'int'),
    ('legato', 'hold_ms'): (10.0, 2000.0, 'number'),
    ('mics', 'max_passes'): (1, 16, 'int'),
    ('damping', 'release_t60_s'): (0.01, 2.0, 'number'),
    ('audit', 'min_rr'): (0, 16, 'int'),
}
CHANNELS_RANGE = (0, 15)


def doc():
    """The resolved declaration: the shipped performance preset with the project's overrides merged in.

    `presets.load('banks')` merges every file of the kind by preset name across the skill and the project roots, so a
    project file called performance.json replaces only the keys it writes.
    """
    d = dict(presets.get(KIND, DOC))
    d.pop('_source', None)
    for block in BLOCKS:
        if isinstance(d.get(block), dict):
            d[block] = {k: v for k, v in d[block].items() if k != 'note'}
    d.pop('note', None)
    return d


def _chan_list(where, val, out):
    if not isinstance(val, list) or not val:
        out.append(f'{where} must be a non-empty list of MIDI channels')
        return
    for c in val:
        if isinstance(c, bool) or not isinstance(c, int) or not CHANNELS_RANGE[0] <= c <= CHANNELS_RANGE[1]:
            out.append(f'{where} has channel {c!r}, which is not an integer 0..15')


def validate(d):
    """Problems with a performance declaration: an unknown block or key, a value outside its range, a role or an
    articulation that resolves to nothing. Returns a list of sentences (empty = good)."""
    out = []
    if not isinstance(d, dict):
        return ['a performance preset must be a JSON object']
    unknown = sorted(set(d) - set(BLOCKS) - {'name', 'character', 'note', 'provenance'})
    if unknown:
        out.append(f'unknown block(s) {", ".join(unknown)}; known: {", ".join(BLOCKS)}')
    for block in BLOCKS:
        if block not in d:
            continue
        blk = d[block]
        if not isinstance(blk, dict):
            out.append(f'{block} must be an object')
            continue
        bad = sorted(set(blk) - set(KEYS[block]))
        if bad:
            out.append(f'{block}: unknown key(s) {", ".join(bad)}; known: {", ".join(KEYS[block])}')
        if 'enabled' in blk and not isinstance(blk['enabled'], bool):
            out.append(f'{block}.enabled must be true or false')
        if block == 'mic_array' and blk.get('enabled'):
            from instrument_engine import mic_array as _ma
            out += _ma.problems(blk)
        for (b, k), (lo, hi, kind) in RANGES.items():
            if b != block or k not in blk:
                continue
            v = blk[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                out.append(f'{block}.{k} must be a number')
            elif kind == 'int' and int(v) != v:
                out.append(f'{block}.{k} must be a whole number')
            elif not lo <= v <= hi:
                out.append(f'{block}.{k}: {v} outside {lo}..{hi}')
        for k in ('channels',):
            if k in blk:
                _chan_list(f'{block}.{k}', blk[k], out)
        for k in ('roles',):
            if k in blk:
                if not isinstance(blk[k], list) or not blk[k]:
                    out.append(f'{block}.{k} must be a non-empty list of roles')
                    continue
                for r in blk[k]:
                    try:
                        rolelib.canonical(r, strict=True)
                    except rolelib.UnknownRole:
                        out.append(f'{block}.{k}: "{r}" is not a role of scripts/roles.py')
        if block in ('legato', 'damping') and 'articulations' in blk:
            if not isinstance(blk['articulations'], list) or not blk['articulations']:
                out.append(f'{block}.articulations must be a non-empty list of articulation names')
            elif any(not isinstance(a, str) or not a for a in blk['articulations']):
                out.append(f'{block}.articulations must be articulation names (strings)')
    return out


def problems(p):
    """The `presets.py validate` hook for the performance kind. `_source` is the loader's note of which file supplied the
    preset, not part of the declaration."""
    return validate({k: v for k, v in p.items() if k != '_source'})


# ---- the bank's own layout ---------------------------------------------------------------------------------------

def sidecar_path(sf2_path):
    """Where a bank's feature layout lives: `cello.sf2` -> `cello.features.json`, beside the bank."""
    stem, _ext = os.path.splitext(str(sf2_path))
    return stem + '.features.json'


SIDECAR_KEYS = ('bank', 'ifil', 'programs', 'release', 'legato', 'mics')


def sidecar(sf2_path):
    """The layout document of a bank file, or None when it holds none. An unreadable one is a bug in the bank, not a
    reason to guess: it raises rather than rendering a feature from nowhere."""
    if not sf2_path:
        return None
    p = sidecar_path(sf2_path)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as fh:
        doc_ = json.load(fh)
    if not isinstance(doc_, dict):
        raise ValueError(f'{p}: a bank feature sidecar must be a JSON object')
    unknown = sorted(set(doc_) - set(SIDECAR_KEYS))
    if unknown:
        raise ValueError(f'{p}: unknown key(s) {", ".join(unknown)}; known: {", ".join(SIDECAR_KEYS)}')
    return doc_


def _program_entry(layout, program):
    progs = (layout or {}).get('programs') or {}
    return progs.get(str(int(program))) if isinstance(progs, dict) else None


def _merged(tr, inst_cfg):
    """The declaration for this track: the project's file (or the shipped one) with the track's own `performance` block, or its
    instrument preset's, over it. Raises on an unknown block, an unknown key inside one, or a value the schema refuses."""
    cfg = doc()
    over = (tr or {}).get('performance') or (inst_cfg or {}).get('performance') or {}
    if over and not isinstance(over, dict):
        raise ValueError(f'track "{(tr or {}).get("name", "?")}": performance must be an object with block names '
                         f'{", ".join(BLOCKS)} (got {type(over).__name__})')
    bad = sorted(set(over) - set(BLOCKS))
    if bad:
        raise ValueError(f'track "{(tr or {}).get("name", "?")}": performance takes only {", ".join(BLOCKS)} '
                         f'(got {", ".join(bad)})')
    merged = {}
    for block in BLOCKS:
        base = dict(cfg.get(block) or {})
        if block == 'audit':
            merged[block] = base
            continue
        if isinstance(over.get(block), dict):
            sub_bad = sorted(set(over[block]) - set(KEYS[block]))
            if sub_bad:
                raise ValueError(f'track "{(tr or {}).get("name", "?")}": performance.{block} takes only '
                                 f'{", ".join(KEYS[block])} (got {", ".join(sub_bad)})')
            base.update(over[block])
        merged[block] = base
    probs = validate({k: v for k, v in merged.items() if k != 'audit'})
    if probs:
        raise ValueError(f'track "{(tr or {}).get("name", "?")}": performance declaration: ' + '; '.join(probs))
    return merged


def wanted(tr, inst_cfg=None):
    """{feature: bool}: which of the four the declaration asks of this track, before any bank is looked at.

    A piece that asks for round robin on a bank holding one variant gets the same sample twice, silently. The gate's
    `preflight.performance_features` compares this with `for_track`, so the asking and the getting are one comparison.
    """
    merged = _merged(tr, inst_cfg)
    role = rolelib.canonical((tr or {}).get('role', 'chord'), default='chord')
    rr = merged.get('round_robin') or {}
    rel = merged.get('release') or {}
    leg = merged.get('legato') or {}
    mc = merged.get('mics') or {}
    return dict(round_robin=bool(rr.get('enabled') and role in set(rr.get('roles') or [])),
                release=bool(rel.get('enabled') and role in set(rel.get('roles') or [])),
                legato=bool(leg.get('enabled') and role in set(leg.get('roles') or [])
                            and (leg.get('articulations') or [])),
                mics=bool(mc.get('enabled')))


def for_track(tr, inst_cfg, sf2_path, program):
    """What this track may use, resolved from the declaration and the bank's own layout.

    Returns {round_robin, release, legato, mics} where each is None (the bank or the declaration does not offer it) or
    a dict of the numbers that apply. A track's own `performance` block, or its instrument preset's, overrides the declaration
    for that part alone: one cello may take round robin while the pad next to it must not.
    """
    merged = _merged(tr, inst_cfg)
    layout = sidecar(sf2_path)
    entry = _program_entry(layout, program) or {}
    role = rolelib.canonical((tr or {}).get('role', 'chord'), default='chord')

    out = {'round_robin': None, 'release': None, 'legato': None, 'mics': None}
    rr = merged.get('round_robin') or {}
    banks = [int(b) for b in (entry.get('rr_banks') or [])]
    if rr.get('enabled') and len(banks) > 1 and role in set(rr.get('roles') or []):
        out['round_robin'] = dict(banks=banks, min_gap_s=float(rr.get('min_gap_s', 0.0)),
                                  avoid_immediate_repeat=bool(rr.get('avoid_immediate_repeat', True)))
    rel = merged.get('release') or {}
    rel_spec = (layout or {}).get('release') or {}
    if rel.get('enabled') and rel_spec.get('bank') is not None and role in set(rel.get('roles') or []):
        out['release'] = dict(bank=int(rel_spec['bank']),
                              program_offset=int(rel_spec.get('program_offset', 0)),
                              gain_db=float(rel.get('gain_db', 0.0)), hold_ms=float(rel.get('hold_ms', 100.0)),
                              delay_ms=float(rel.get('delay_ms', 0.0)), min_note_s=float(rel.get('min_note_s', 0.0)),
                              channels=[int(c) for c in (rel.get('channels') or [])])
    leg = merged.get('legato') or {}
    leg_spec = (layout or {}).get('legato') or {}
    arts = {str(a) for a in (leg.get('articulations') or [])}
    if leg.get('enabled') and leg_spec.get('bank') is not None and role in set(leg.get('roles') or []) and arts:
        out['legato'] = dict(bank=int(leg_spec['bank']), base_key=int(leg_spec.get('base_key', 60)),
                             window_s=float(leg.get('window_s', 0.0)), max_interval=int(leg.get('max_interval', 12)),
                             crossfade_ms=float(leg.get('crossfade_ms', 30.0)),
                             sustain_delay_ms=float(leg.get('sustain_delay_ms', 0.0)),
                             start_cc=int(leg.get('start_cc', 1)), hold_ms=float(leg.get('hold_ms', 200.0)),
                             articulations=arts, channels=[int(c) for c in (leg.get('channels') or [])])
    mc = merged.get('mics') or {}
    sets = (layout or {}).get('mics') or entry.get('mics') or []
    sets = [m for m in sets if isinstance(m, dict) and m.get('bank') is not None]
    if mc.get('enabled') and len(sets) > 1:
        out['mics'] = dict(layers=[dict(name=str(m.get('name', f'mic{i}')), bank=int(m['bank']),
                                        gain_db=float(m.get('gain_db', 0.0)), delay_ms=float(m.get('delay_ms', 0.0)),
                                        hpf_hz=m.get('hpf_hz'), lpf_hz=m.get('lpf_hz'))
                                   for i, m in enumerate(sets)][:int(mc.get('max_passes', 4))],
                           max_passes=int(mc.get('max_passes', 4)))
    return out


def explicit_blocks(tr, inst_cfg=None):
    """The blocks this part or this piece wrote itself, rather than inheriting from the shipped preset.

    A model cannot play a key-off sample or a microphone set, so a shipped `release` that is on for every piece must not
    turn into a warning on every synth part: only what the piece actually asked for is reported.
    """
    asked = set()
    for src in ((tr or {}).get('performance'), (inst_cfg or {}).get('performance')):
        if isinstance(src, dict):
            asked |= {k for k in src if k in BLOCKS}
    for root in presets.PROJECT_ROOTS:            # a project root is its presets directory (presets.add_project)
        path = os.path.join(root, KIND, DOC + '.json')
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as fh:
                asked |= {k for k in (json.load(fh) or {}) if k in BLOCKS}
    return asked


def for_model(tr, inst_cfg=None):
    """What a modelled instrument (`synth:<name>`, instrument_engine) may use.

    A model has no recordings, so two of the four features have nothing to play and are not offered: `release` and
    `mics`. The other two have a physical meaning in a model and are resolved here: `round_robin` is `takes` variants
    of the same physics struck (or blown) at a slightly different point, and `legato` is a note joined to the one still
    sounding instead of re-attacked. Numbers come from the same declaration, so a piece writes them once.
    """
    merged = _merged(tr, inst_cfg)
    role = rolelib.canonical((tr or {}).get('role', 'chord'), default='chord')
    engine = str((inst_cfg or {}).get('engine') or '')
    modern = engine != 'modal/1'          # the older model engine has one strike and one attack
    out = {'round_robin': None, 'legato': None, 'mic_array': None, 'damping': None, 'unsupported': []}
    want = {k: v for k, v in wanted(tr, inst_cfg).items()}
    rr = merged.get('round_robin') or {}
    takes = int(rr.get('takes', 1) or 1)
    if want['round_robin']:
        if takes > 1 and modern:
            out['round_robin'] = dict(takes=takes, variation=float(rr.get('variation', 0.0) or 0.0))
        elif takes > 1:
            out['unsupported'].append('round_robin')
    leg = merged.get('legato') or {}
    arts = {str(a) for a in (leg.get('articulations') or [])}
    if want['legato']:
        if modern:
            out['legato'] = dict(window_s=float(leg.get('window_s', 0.0) or 0.0),
                                 crossfade_ms=float(leg.get('crossfade_ms', 30.0) or 30.0), articulations=arts)
        else:
            out['unsupported'].append('legato')
    dm = merged.get('damping') or {}
    if dm.get('enabled') and modern:
        out['damping'] = dict(articulations=set(str(a) for a in (dm.get('articulations') or [])), release_t60_s=float(dm.get('release_t60_s', 0.12)))
    ma = merged.get('mic_array') or {}
    if ma.get('enabled') and modern:
        from instrument_engine import mic_array as _ma
        own = (((tr or {}).get('performance') or (inst_cfg or {}).get('performance') or {}).get('mic_array')) or {}
        ma = _ma.resolve(ma, own if isinstance(own, dict) else {})        # a named setup replaces the default microphones
        out['mic_array'] = {k: v for k, v in ma.items() if k not in ('enabled', 'note', 'setup')}
    # a model has no recordings to play: a key-off or a microphone set it was asked for is reported, an inherited
    # default is not, because the piece never asked
    out['unsupported'] += [f for f in ('release', 'mics') if want[f] and f in explicit_blocks(tr, inst_cfg)]
    return out


def layout_report(sf2_path, program):
    """What a bank really holds for a programme: {'round_robin': n, 'release': bool, 'legato': bool, 'mics': n}.
    The gate's `preflight.performance_features` prints these, so a fail names the bank's own numbers instead of a claim."""
    layout = sidecar(sf2_path)
    entry = _program_entry(layout, program) or {}
    rr = [b for b in (entry.get('rr_banks') or []) if b is not None]
    rel = (layout or {}).get('release') or {}
    leg = (layout or {}).get('legato') or {}
    sets = entry.get('mics') or (layout or {}).get('mics') or []
    return dict(round_robin=len(rr) or 1, release=rel.get('bank') is not None, legato=leg.get('bank') is not None,
                mics=len([m for m in sets if isinstance(m, dict) and m.get('bank') is not None]))


def audit_thresholds():
    """What a bank must measure to be chosen as a family's default: the `audit` block of the performance declaration. Returned
    so `soundbank_audit.choose` reads one declaration instead of its own constants."""
    a = doc().get('audit') or {}
    return dict(min_rr=int(a.get('min_rr', 0)), require_release=bool(a.get('require_release', False)))
