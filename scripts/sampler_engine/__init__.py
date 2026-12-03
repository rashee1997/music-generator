# SPDX-License-Identifier: AGPL-3.0-or-later
"""sampler_engine - a CPU sample player for SFZ libraries, with velocity and expression crossfades.

    import sampler_engine as se
    patch = se.Patch('libs/sfz/vsco2_ce/ViolinEnsSusVib.sfz')
    stereo = se.render_events(patch, events, 44100, cfg={'dyn_xfade': True}, dyn_level=curve)

sfz_render.py uses it when the sfizz binary is not installed, or when a preset's sfz block says "engine": "native".
The package is flat on purpose (stem_cache hashes <package>/*.py one level deep).
"""
from .engine import (Patch, bend_config, bend_ratio, defaults, find_joins, glide_ratio, layer_weights, legato_config, pedal_release,  # noqa: F401
                     render_events, render_split)
from . import pool, sfz  # noqa: F401

_PATCHES = {}


def patch(path):
    """A Patch, parsed once per process."""
    p = _PATCHES.get(str(path))
    if p is None:
        p = _PATCHES[str(path)] = Patch(path)
    return p
