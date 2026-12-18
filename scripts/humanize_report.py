"""Compatibility import and CLI entrypoint for humanizer measurement reports."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("quality.humanize_report", run_name="__main__")
else:
    _implementation = _importlib.import_module("quality.humanize_report")
    _sys.modules[__name__] = _implementation
