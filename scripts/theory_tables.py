"""Compatibility import and CLI entrypoint for composition theory tables."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("composition.theory_tables", run_name="__main__")
else:
    _implementation = _importlib.import_module("composition.theory_tables")
    _sys.modules[__name__] = _implementation
