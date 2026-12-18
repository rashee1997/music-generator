"""Compatibility import and CLI entrypoint for rendering instrument cloning."""
import importlib as _importlib
import runpy as _runpy
import sys as _sys

if __name__ == "__main__":
    _runpy.run_module("rendering.clone_instrument", run_name="__main__")
else:
    _implementation = _importlib.import_module("rendering.clone_instrument")
    _sys.modules[__name__] = _implementation
