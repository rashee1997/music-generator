"""Compatibility alias for the mixing modular-grid engine."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("mixing.grid_engine")
_sys.modules[__name__] = _implementation
