"""instrument_engine - a pitched instrument as data: excitation -> resonator chain -> radiation.

The engine is split by concern, one module each:

    schema.py    what a preset may say, and every reason it is refused
    preset.py    lookup (project first, shipped second), register patches, sustain
    excite.py    the exciter: velocity laws, vibrato curve, per-note pitch substitution
    resonate.py  the resonator chain: modal banks, formants, band-passes, ring length
    render.py    one note and one track stem, for both preset engines
    legacy.py    `modal/1`, frozen: the single-bank path the first two presets were rendered with
    sfz.py       a sampled snapshot of a model for another renderer
    cli.py       list | check | note | export-sfz | laws

`scripts/instrument_synth.py` is the facade: it re-exports these names so every caller that
predates the split (`render_natural`, `project_gate`, the tests) keeps working. No engine module
imports the facade.
"""
from instrument_engine import cli, excite, legacy, preset, render, resonate, schema, sfz   # noqa: F401

__all__ = ['cli', 'excite', 'legacy', 'preset', 'render', 'resonate', 'schema', 'sfz']
