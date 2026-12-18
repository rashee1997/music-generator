"""Compatibility import and CLI entrypoint for the advisory low-end check."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("quality.low_end_check", run_name="__main__")
else:
    _implementation = _importlib.import_module("quality.low_end_check")
    _sys.modules[__name__] = _implementation
