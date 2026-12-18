"""Compatibility alias for quality preflight level checks."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.preflight_levels")
_sys.modules[__name__] = _implementation
