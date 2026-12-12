"""Vocal presets carry macros: named 0..1 knobs whose targets the vocal engine sets before it resolves the config."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from vocal_engine import config as vcfg  # noqa: E402


def _m(value, *targets):
    return {'macros': [{'name': 'Air', 'value': value, 'targets': [dict(path=p, min=a, max=b) for p, a, b in targets]}]}


def test_macro_sets_its_targets_between_min_and_max():
    cfg, warn = vcfg.resolve(_m(0.25, ('vibrato.depth_cents', 0, 40), ('source.breathiness', 0.0, 0.2)))
    assert warn == []
    assert abs(cfg['vibrato']['depth_cents'] - 10) < 1e-9
    assert abs(cfg['source']['breathiness'] - 0.05) < 1e-9


def test_macro_reaches_a_choir_section_by_name():
    p = dict(_m(1.0, ('ensemble.layers.alto.level_db', -6, 3)), ensemble={'layers': [{'name': 'alto', 'voices': 3, 'level_db': 0}]})
    cfg, warn = vcfg.resolve(p)
    assert warn == []
    assert cfg['ensemble']['layers'][0]['level_db'] == 3.0


def test_macro_never_invents_a_setting():
    cfg, warn = vcfg.resolve(_m(0.5, ('ensemble.layers.ghost.level_db', 0, 1), ('nonsense.x', 0, 1)))
    assert isinstance(cfg['ensemble']['layers'], list)
    assert sum('not a vocal engine setting' in w for w in warn) == 2


def test_bad_macro_is_reported_by_validate():
    assert any('value must be from 0 to 1' in w for w in vcfg.validate(_m(2, ('vibrato.depth_cents', 0, 40))))
    assert vcfg.validate(_m(0.5, ('vibrato.depth_cents', 0, 40))) == []


def test_preset_without_macros_resolves_as_before():
    a, _ = vcfg.resolve({'vibrato': {'depth_cents': 30}})
    b, _ = vcfg.resolve({'vibrato': {'depth_cents': 30}, 'macros': []})
    assert a == b
