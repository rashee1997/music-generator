# SPDX-License-Identifier: AGPL-3.0-or-later
"""The `voice` preset kind: how one kind of voice is treated and judged (references/data/presets/voice/<name>.json).

    {"name": "podcast_host",
     "character": "what it sounds like, in a sentence",
     "use": "speech" | "sung",
     "chain": [fx_engine chain entries: built-in effects and plugin:voice_* processors, in order],
     "target": {"lufs": -16, "gate": "speech" | "integrated", "tolerance_lu": 1.0, "true_peak_db": -1.0,
                "source": "where the numbers come from"},
     "duck": {"enabled": true, "target_lu": 12, "max_depth_db": 15, "band_hz": [250, 3800], "band_extra_db": 3,
              "attack_ms": 25, "release_ms": 300, "lookahead_ms": 60, "hold_s": 0.35, "source": "..."},
     "checks": {"<check id>": {"max" | "min": number, "advisory": bool, "why": "the source"}},
     "mix": {"reverb": 0.0, "pan": 0.0},
     "sources": [{"what": "...", "where": "a document or URL"}],
     "provenance": "what is measured and what is a starting value"}

Which preset a voice track uses: the track's own `voice` (what a drag onto the timeline writes), else the instrument
preset's `voice` (a name, or {"preset": name}), else `podcast_host` for speech. A project may add or override presets
in presets/voice/, as for every kind.
"""
import copy

CHECK_IDS = ('true_peak', 'clipping', 'noise_floor', 'sibilance', 'plosives', 'breath', 'clicks', 'rate',
             'music_difference', 'intelligibility')
DUCK_KEYS = ('enabled', 'target_lu', 'max_depth_db', 'band_hz', 'band_extra_db', 'attack_ms', 'release_ms',
             'lookahead_ms', 'hold_s', 'source')
USES = ('speech', 'sung')
DEFAULT = 'podcast_host'


def load_all():
    import presets
    return presets.load('voice')


def get(name):
    import presets
    p = presets.exact('voice', name)
    if p is None:
        raise KeyError(f'no voice preset "{name}". Known: {sorted(load_all())}')
    return p


def name_for(tr, inst_cfg=None):
    """The voice preset name a track uses (see the module docstring)."""
    if isinstance(tr, dict) and tr.get('voice'):
        return str(tr['voice'])
    v = (inst_cfg or {}).get('voice')
    if isinstance(v, dict) and v.get('preset'):
        return str(v['preset'])
    if isinstance(v, str) and v.strip():
        return v.strip()
    return DEFAULT


def for_track(tr, inst_cfg=None):
    """The resolved voice preset of a track (a copy, without `_source`)."""
    name = name_for(tr, inst_cfg)
    p = copy.deepcopy(get(name))
    p.pop('_source', None)
    p['name'] = name
    return p


def problems(p):
    """Problems with one voice preset (empty = good)."""
    out = []
    if not isinstance(p, dict):
        return ['a voice preset is an object']
    if p.get('use') not in USES:
        out.append(f'use: one of {list(USES)}')
    chain = p.get('chain')
    if not isinstance(chain, list):
        out.append('chain: a list of effects (may be empty)')
    elif chain:
        try:
            import fx_engine
            out += [f'chain: {w}' for w in fx_engine.problems(chain)]
        except Exception as exc:
            out.append(f'chain: could not be checked ({exc})')
    t = p.get('target')
    if not isinstance(t, dict):
        out.append('target: {lufs, gate, tolerance_lu, true_peak_db, source}')
    else:
        try:
            if not -40.0 <= float(t.get('lufs')) <= -6.0:
                out.append('target.lufs: -40..-6')
            if not -9.0 <= float(t.get('true_peak_db', -1.0)) <= 0.0:
                out.append('target.true_peak_db: -9..0')
            if not 0.1 <= float(t.get('tolerance_lu', 1.0)) <= 6.0:
                out.append('target.tolerance_lu: 0.1..6')
        except (TypeError, ValueError):
            out.append('target: lufs, true_peak_db and tolerance_lu are numbers')
        if t.get('gate', 'speech') not in ('speech', 'integrated'):
            out.append('target.gate: "speech" or "integrated"')
        if not str(t.get('source') or '').strip():
            out.append('target.source: where the loudness target comes from, or "starting value"')
    d = p.get('duck')
    if d is not None:
        if not isinstance(d, dict):
            out.append('duck: an object')
        else:
            bad = sorted(set(d) - set(DUCK_KEYS))
            if bad:
                out.append(f'duck: unknown key(s) {", ".join(bad)}')
            for k, lo, hi in (('target_lu', 0.0, 30.0), ('max_depth_db', 0.0, 40.0), ('band_extra_db', 0.0, 20.0),
                              ('attack_ms', 1.0, 500.0), ('release_ms', 10.0, 3000.0), ('lookahead_ms', 0.0, 500.0),
                              ('hold_s', 0.0, 3.0)):
                if k in d:
                    try:
                        if not lo <= float(d[k]) <= hi:
                            out.append(f'duck.{k}: {lo}..{hi}')
                    except (TypeError, ValueError):
                        out.append(f'duck.{k}: a number')
            if d.get('enabled') and not str(d.get('source') or '').strip():
                out.append('duck.source: where the voice-over-music difference comes from, or "starting value"')
    for cid, lim in (p.get('checks') or {}).items():
        if cid not in CHECK_IDS:
            out.append(f'checks.{cid}: unknown check (known: {", ".join(CHECK_IDS)})')
        elif not isinstance(lim, dict) or not ({'min', 'max'} & set(lim)):
            out.append(f'checks.{cid}: {{"max" or "min": number, "why": "the source"}}')
        elif not str(lim.get('why') or '').strip():
            out.append(f'checks.{cid}.why: name the source, or "starting value"')
    if not str(p.get('character') or '').strip():
        out.append('character: what the voice sounds like, in a sentence')
    if not str(p.get('provenance') or '').strip():
        out.append('provenance: which numbers are measured and which are starting values')
    return out


def readable(name, p):
    """One line a person can pick from: name, what it sounds like and its level target."""
    t = p.get('target') or {}
    duck = ' ducks music under it' if (p.get('duck') or {}).get('enabled') else ''
    return f'{name}: {p.get("character", "")} Level {t.get("lufs")} LUFS, peaks under {t.get("true_peak_db", -1)} dBTP;{duck}'.rstrip(';')
