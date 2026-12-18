"""Compatibility import and CLI entrypoint for composition sketches."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("composition.sketch", run_name="__main__")
else:
    _implementation = _importlib.import_module("composition.sketch")
    _sys.modules[__name__] = _implementation
