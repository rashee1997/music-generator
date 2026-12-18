"""Compatibility alias for the mixing deep-merge helper."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("mixing.deep_merge")
_sys.modules[__name__] = _implementation
