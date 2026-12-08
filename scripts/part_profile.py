"""part_profile.py - what a track plays, decided per track: a dry single-layer bank, or a recording that carries its room.

The mixing engine treats the sample it is handed as the programme material. That is right for a SoundFont with one
sample per programme, and wrong for a recorded library: a VSCO chamber or hall sample already contains the room it
was recorded in, so feeding it to the room generators again stacks two (or three) halls under one note.

Every track is therefore classified before it is mixed:

  sf2_dry        a single-layer / dry bank (the GM SoundFont, a built bank with one velocity layer). Nothing about the
                 mixing chain changes: the family laws, `dynamic_tilt`, the 120 Hz reflection high-pass, the stereo
                 room and the dry sends all run exactly as they did before this module existed.
  recorded_wet   a recording that already has its room (an `.sfz` library, VSCO 2 CE, a converted bank whose audit
                 reports three or more velocity layers, or a bank flagged `recorded_room`).

A piece can hold both: `project_mode()` reports `sf2`, `vsco` or `hybrid` from the set of resolved parts, and each
track keeps its own profile, so a hybrid piece routes each part through its own pipeline.

The rules, in order (the first one that fires wins):

  1. an explicit answer: track `library_profile` ("sf2_dry" / "recorded_wet" / "auto") or a numeric `input_dryness`
     (> 0 means wet); the instrument preset may carry the same two keys
  2. the SFZ back-end: instrument "sfz:<library>/<patch>", or an `sfz` block on the track or the preset
  3. a library name or path that is a known recorded hall/chamber library (`recorded_wet.library_names`)
  4. bank metadata: `layers` / `min_rr` >= 3, or `recorded_room` true (see `bank_meta()` for the accepted shapes)

Everything else is `sf2_dry`, so a project that has never heard of this module renders as it always did.

The numbers the wet profile needs (the default dryness, the reflection high-pass, the air-absorption floor, the
tail gate) are data: `references/data/mix_defaults.json`, section `recorded_wet`. This module only reads them.
"""
import os

MODE_DRY = 'sf2_dry'
MODE_WET = 'recorded_wet'
MODES = (MODE_DRY, MODE_WET)

DEFAULTS = {                       # used only when the mix defaults cannot be read (never in a normal render)
    'input_dryness': 0.75,
    'skip_stereo_room_above': 0.5,
    'reflection_hpf_hz': 300.0,
    'reflection_lp_hz': 6000.0,
    'min_air_cutoff_hz': 7000.0,
    'tail_gate': {'threshold_db': -55.0, 'release_ms': 120.0, 'ratio': 4.0},
    'max_boost_db': 6.0,
    'library_names': ['vsco', 'versilian', 'sonatina', 'sso'],
    'min_recorded_layers': 3,
    'hybrid_wet_share': 0.5,       # a hybrid whose SFZ layers carry at least this share of its level is recorded_wet (a starting value)
}


def _cfg():
    """The `recorded_wet` section of the mix defaults, over the built-in copies."""
    try:
        import mix_schema
        got = mix_schema.section(mix_schema.DEFAULTS, 'recorded_wet') or {}
    except Exception:
        got = {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in got.items() if v is not None})
    out['tail_gate'] = dict(DEFAULTS['tail_gate'], **(out.get('tail_gate') or {}))
    return out


def _as_bool(v):
    return bool(v) if isinstance(v, bool) else str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _layers(meta):
    """The velocity-layer count a bank audit reports, or None. Accepts {"layers": n}, {"min_rr": n}, a nested
    {"audit": {"min_rr": n}} and the flat `bank_audit` blocks the project already writes."""
    if not isinstance(meta, dict):
        return None
    for key in ('layers', 'velocity_layers', 'min_rr', 'min_velocity_layers'):
        if meta.get(key) is not None:
            try:
                return int(meta[key])
            except (TypeError, ValueError):
                return None
    for key in ('audit', 'bank_audit', 'sample_audit'):
        n = _layers(meta.get(key))
        if n is not None:
            return n
    return None


def bank_meta(tr=None, inst_cfg=None):
    """The bank's audit block for a track, from the track, its preset, or the preset's `sf2` block. {} when none."""
    for src in (tr or {}, inst_cfg or {}, (inst_cfg or {}).get('sf2') or {}, (tr or {}).get('sf2') or {}):
        if not isinstance(src, dict):
            continue
        for key in ('bank_audit', 'audit', 'bank'):
            v = src.get(key)
            if isinstance(v, dict):
                return v
    return {}


def _sfz_block(tr=None, inst_cfg=None):
    """The `sfz` block this track plays through, or None (mirrors sfz_render.block_of)."""
    raw = str((tr or {}).get('instrument', ''))
    if raw.startswith('sfz:'):
        lib, _, patch = raw[4:].partition('/')
        return dict((tr or {}).get('sfz') or {}, library=lib, patch=patch)
    blk = (tr or {}).get('sfz') or (inst_cfg or {}).get('sfz')
    return dict(blk) if blk else None


def _hybrid_share(tr, inst_cfg):
    """(share, n) for a `hybrid:` track that has SFZ layers: the share of its layers' summed linear gain that the SFZ layers carry, and how
    many there are. None for any other track, and for a hybrid with no SFZ layer (that one is dry, as every model+SoundFont hybrid was).

    A hybrid is one stem, so it gets one profile. A recorded layer brings its room with it; when those layers carry at least half of the
    level (`hybrid_wet_share` in mix_defaults.json, a starting value) the stem sends less to the project room, like any recorded part. A
    hybrid whose recording is only a shimmer under a dry body stays dry. An explicit `library_profile` on the hybrid always wins."""
    if not str((tr or {}).get('instrument', '')).lower().startswith('hybrid:'):
        return None
    layers = [ly for ly in ((inst_cfg or {}).get('layers') or []) if isinstance(ly, dict)]
    sfz = [ly for ly in layers if ly.get('source') == 'sfz']
    if not sfz:
        return None
    amp = lambda ly: 10.0 ** (float(ly.get('gain_db', 0.0)) / 20.0)
    total = sum(amp(ly) for ly in layers)
    return (sum(amp(ly) for ly in sfz) / total if total else 0.0), len(sfz)


def _names(tr, inst_cfg, blk):
    """Every name a wet-library match may look at: the instrument, the preset's name, the SFZ library and patch path."""
    out = [str((tr or {}).get('instrument', '')),
           str((tr or {}).get('name', '')),
           str((inst_cfg or {}).get('name', '')),
           str((inst_cfg or {}).get('instrument', ''))]
    if blk:
        out += [str(blk.get('library', '')), str(blk.get('patch', ''))]
    for key in ('path', 'dir', 'root'):
        v = (inst_cfg or {}).get(key)
        if isinstance(v, str):
            out.append(v)
    return [n for n in out if n]


def _explicit(tr, inst_cfg, cfg):
    """(mode, dryness, source) from an explicit answer on the track or the preset, else (None, None, None)."""
    for src in (tr or {}, inst_cfg or {}):
        if not isinstance(src, dict):
            continue
        want = src.get('library_profile')
        if want is not None:
            w = str(want).strip().lower()
            if w in ('auto', ''):
                continue
            if w not in MODES:
                raise ValueError(f'library_profile must be one of {", ".join(MODES)} or "auto", got {want!r}')
            d = src.get('input_dryness')
            return w, (float(cfg['input_dryness']) if w == MODE_WET and d is None else
                       (0.0 if w == MODE_DRY and d is None else float(d))), 'explicit:library_profile'
        if src.get('input_dryness') is not None:
            d = float(src['input_dryness'])
            return (MODE_WET if d > 0.0 else MODE_DRY), d, 'explicit:input_dryness'
    return None, None, None


def resolve(tr=None, inst_cfg=None, cfg=None):
    """The profile of one track: {mode, input_dryness, source, sfz, reasons}.

    Deterministic and side-effect free. An explicit answer wins; then the SFZ back-end; then a known recorded
    library name; then the bank's own audit. Anything else is sf2_dry, which is the behaviour every existing
    project already has.
    """
    cfg = cfg or _cfg()
    tr = tr or {}
    reasons = []
    blk = _sfz_block(tr, inst_cfg)

    mode, dryness, source = _explicit(tr, inst_cfg, cfg)
    if mode:
        reasons.append(source)
    else:
        hy = _hybrid_share(tr, inst_cfg)
        if hy is not None:
            share, n = hy
            if share >= float(cfg.get('hybrid_wet_share', 0.5)):
                mode, source = MODE_WET, 'hybrid-sfz-share'
                reasons.append(f'hybrid: {n} sfz layer(s) carry {share:.0%} of the layers\' level, so the stem is a recording with its room')
            else:
                mode, source = MODE_DRY, 'hybrid-sfz-share'
                reasons.append(f'hybrid: its sfz layers carry only {share:.0%} of the level; the stem stays dry and is roomed by the project')
        elif blk:
            mode, source = MODE_WET, 'sfz-backend'
            reasons.append(f'sfz back-end ({blk.get("library", "?")}/{blk.get("patch", "?")})')
        if not mode:
            hints = [h for h in (cfg.get('library_names') or []) if h]
            hit = next((h for h in hints for n in _names(tr, inst_cfg, blk) if h in n.lower()), None)
            if hit:
                mode, source = MODE_WET, 'library-name'
                reasons.append(f'library name matches "{hit}"')
        if not mode:
            meta = bank_meta(tr, inst_cfg)
            n = _layers(meta)
            if meta.get('recorded_room') is not None and _as_bool(meta['recorded_room']):
                mode, source = MODE_WET, 'bank-recorded-room'
                reasons.append('bank reports recorded_room')
            elif n is not None and n >= int(cfg.get('min_recorded_layers', 3)):
                mode, source = MODE_WET, 'bank-layers'
                reasons.append(f'bank has {n} velocity layers')
        if not mode:
            mode, source = MODE_DRY, 'default'
            reasons.append('no recorded-library evidence: single-layer/dry bank')

    if dryness is None:
        dryness = float(cfg['input_dryness']) if mode == MODE_WET else 0.0
    dryness = float(min(max(dryness, 0.0), 1.0))
    if mode == MODE_DRY:
        dryness = 0.0                      # a dry part is never compensated, whatever a stray number says
    return {'mode': mode, 'input_dryness': dryness, 'source': source,
            'sfz': bool(blk), 'reasons': reasons}


def for_track(tr=None, inst_cfg=None):
    """`resolve()` for a render path that must never fail on a classification: an unreadable profile is dry."""
    try:
        return resolve(tr, inst_cfg)
    except Exception:
        return {'mode': MODE_DRY, 'input_dryness': 0.0, 'source': 'error:dry-fallback',
                'sfz': bool((tr or {}).get('sfz') or str((tr or {}).get('instrument', '')).startswith('sfz:')),
                'reasons': ['profile could not be resolved; treated as dry']}


def is_wet(prof):
    return bool(prof) and prof.get('mode') == MODE_WET and float(prof.get('input_dryness') or 0.0) > 0.0


def project_mode(profiles):
    """'sf2', 'vsco' or 'hybrid' from the resolved parts of a piece (an empty set is 'sf2')."""
    modes = {p.get('mode') for p in profiles if p}
    wet, dry = MODE_WET in modes, MODE_DRY in modes
    if wet and dry:
        return 'hybrid'
    return 'vsco' if wet else 'sf2'


def project_modes(score):
    """(mode, profiles) for every track of a score, so the gate and the render log see the same routing."""
    try:
        import presets
    except Exception:
        presets = None
    profs = []
    for t in (score or {}).get('tracks', []):
        cfg = {}
        if presets is not None:
            try:
                cfg = presets.find_instrument(str(t.get('instrument', ''))) or {}
            except Exception:
                cfg = {}
        profs.append(for_track(t, cfg))
    return project_mode(profs), profs


def summary(profiles):
    """One line for the render log: the project mode and how many tracks each rule resolved."""
    profs = [p for p in profiles if p]
    from collections import Counter
    how = Counter(p.get('source', '?') for p in profs)
    wet = sum(1 for p in profs if p.get('mode') == MODE_WET)
    parts = ', '.join(f'{k} x{v}' for k, v in sorted(how.items()))
    return f'project mode {project_mode(profs)}: {wet}/{len(profs)} recorded_wet' + (f' ({parts})' if parts else '')
