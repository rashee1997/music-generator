"""The shipped cinematic mix validates, and a project scaffolded from it keeps what it changes."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import mix_schema, presets, fx_engine


def test_cinematic_validates_against_the_schema():
    cfg = presets.get('mix', 'cinematic')
    body = {k: v for k, v in cfg.items() if k not in ('name', '_source')}
    assert mix_schema.validate(mix_schema.with_defaults(body)) == []
    assert fx_engine.spec.problems(cfg['mastering']['fx']) == []


def test_scaffold_from_keeps_sections_and_plain_scaffold_stays_slim():
    with tempfile.TemporaryDirectory() as d:
        p = presets.scaffold('mix', 'default', d, from_name='cinematic') if hasattr(presets, 'scaffold') else None
        body = json.load(open(p))
        assert body['gain_staging']['strategy'] == 'adaptive' and body['mastering']['virtual_bass']['enabled']
        p2 = presets.scaffold('mix', 'plain', d)
        assert 'gain_staging' not in json.load(open(p2))
