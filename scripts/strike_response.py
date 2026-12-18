"""Compatibility alias for the sounddesign strike response."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("sounddesign.strike_response")
_sys.modules[__name__] = _implementation
