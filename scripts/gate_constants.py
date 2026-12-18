"""Compatibility alias for quality gate constants."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.gate_constants")
_sys.modules[__name__] = _implementation
