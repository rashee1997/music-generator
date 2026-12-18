"""Compatibility import and CLI entrypoint for mixing diagnostics."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("mixing.mix_diagnostics", run_name="__main__")
else:
    _implementation = _importlib.import_module("mixing.mix_diagnostics")
    _sys.modules[__name__] = _implementation
