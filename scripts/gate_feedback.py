"""Compatibility import and CLI entrypoint for quality gate feedback."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("quality.gate_feedback", run_name="__main__")
else:
    _implementation = _importlib.import_module("quality.gate_feedback")
    _sys.modules[__name__] = _implementation
