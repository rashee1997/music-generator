# SPDX-License-Identifier: AGPL-3.0-or-later
"""sampling.py - one decision, read by the renderer, the stem cache, the project gate and stage 2: does a part with an
`sfz` block play its recorded library, or the General MIDI SoundFont?

The mode is, in order of precedence: the environment (`MUSICGEN_SAMPLING`, set by `pipeline.py --sampling`), the score's
`"sampling"` key, then `auto`.

    auto      the recorded library when it is installed in the project, otherwise the part's GM program; the fallback is
              printed, recorded in the render report and named by `preflight.sampling`, never silent. A library that is
              installed but lacks the named patch is an error, not a fallback (a typo must not change the sound)
    recorded  the recorded library, and a missing library is an error (the strict mode for a delivery)
    gm        every part on the GM SoundFont, `sfz` blocks ignored (a quick draft, or a machine without the libraries)

A block's own `"fallback": "gm"` lets that part fall back even in `recorded` mode. A part with no `sfz` block is not
decided here: it plays whatever its preset names, as before.
"""
import os

MODES = ('auto', 'recorded', 'gm')
ENV = 'MUSICGEN_SAMPLING'
_SCORE_MODE = [None]          # the mode of the score being rendered (set by render_natural.build_stems)


def _check(m, where):
    if m not in MODES:
        raise ValueError(f'{where}: sampling must be one of {", ".join(MODES)}, not {m!r}')
    return m


def mode(score=None):
    env = os.environ.get(ENV)
    if env:
        return _check(env.strip().lower(), ENV)
    if score is not None:
        return _check(str(score.get('sampling', 'auto')).lower(), 'score')
    return _SCORE_MODE[0] or 'auto'


def use_score(score):
    """Remember the score's mode for the calls that only see a track (the renderer's per-track functions)."""
    _SCORE_MODE[0] = _check(str((score or {}).get('sampling', 'auto')).lower(), 'score')


def block(tr, inst_cfg=None):
    """The track's sfz block (its own, the preset's, or `sfz:<lib>/<patch>`), or None."""
    raw = str(tr.get('instrument', ''))
    if raw.startswith(('clone:', 'sfx:', 'env:', 'synth:', 'hybrid:')):
        return None
    if inst_cfg is None and not raw.startswith('sfz:'):
        import presets
        inst_cfg = presets.find_instrument(raw) or presets.find_instrument(raw.split(':')[-1])
    import sfz_render
    return sfz_render.block_of(raw, tr, inst_cfg)


def installed(blk, project=None):
    """(True, 'library/patch') when the block (or one of its alternatives) is installed, else (False, why)."""
    import sfz_libs
    try:
        eff = sfz_libs.effective_block(blk, project)
        sfz_libs.find_patch(eff['library'], eff['patch'], project)
        for sp in eff.get('splits') or []:
            sfz_libs.find_patch(eff['library'], sp['patch'], project)
        return True, f"{eff['library']}/{eff['patch']}"
    except (LookupError, SystemExit, KeyError, TypeError) as ex:
        return False, str(ex).split('\n')[0]


def library_installed(blk, project=None):
    """True when the folder of the block's library (or of one of its alternatives) exists in a project: a wrong patch
    name inside an installed library is an error to fix, never a reason to fall back to GM."""
    import sfz_libs
    from pathlib import Path
    roots = ([Path(project)] if project else []) + sfz_libs.project_dirs()
    for lib, _patch in sfz_libs.block_choices(blk):
        if not lib:
            continue
        try:
            e = sfz_libs.get_entry(lib, 'library')
        except SystemExit:
            continue
        if any(sfz_libs.entry_dir(sfz_libs.libs_root(r), lib, e).exists() for r in roots):
            return True
    return False


def decide(tr, inst_cfg=None, score=None, project=None):
    """{'play': 'recorded' | 'gm' | None, 'reason': str, 'mode': str}. None: the track has no sfz block."""
    m = mode(score)
    blk = block(tr, inst_cfg)
    if not blk:
        return {'play': None, 'reason': 'no sfz block', 'mode': m}
    if m == 'gm':
        return {'play': 'gm', 'reason': 'sampling: gm', 'mode': m}
    ok, what = installed(blk, project)
    if ok:
        return {'play': 'recorded', 'reason': what, 'mode': m}
    if library_installed(blk, project) and blk.get('fallback') != 'gm':
        return {'play': 'recorded', 'reason': f'patch not found in the installed library ({what})', 'mode': m}
    if m == 'recorded' and blk.get('fallback') != 'gm':
        return {'play': 'recorded', 'reason': f'library missing ({what})', 'mode': m}     # the render raises with the fix
    return {'play': 'gm', 'reason': f'library not installed, GM program instead ({what})', 'mode': m}


def gm_program(tr, inst_cfg=None):
    """The GM program a sampled part falls back to: the preset's `gm` (or `instrument`), else None."""
    if inst_cfg is None:
        import presets
        raw = str(tr.get('instrument', ''))
        inst_cfg = presets.find_instrument(raw) or presets.find_instrument(raw.split(':')[-1]) or {}
    return (inst_cfg or {}).get('gm') or (inst_cfg or {}).get('instrument')
