import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import doctor


def test_every_problem_carries_a_level_and_a_fix():
    for level, msg, fix in doctor.problems():
        assert level in ('FAIL', 'WARN') and msg and fix


def test_a_missing_package_is_a_fail(monkeypatch):
    real = doctor.importlib.util.find_spec
    monkeypatch.setattr(doctor.importlib.util, 'find_spec', lambda m: None if m == 'pedalboard' else real(m))
    assert ('FAIL', 'pedalboard is not installed') in [(l, m) for l, m, _ in doctor.problems()]
