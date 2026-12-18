"""Compatibility alias for the quality preset-schema helpers."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.preset_schema")
_sys.modules[__name__] = _implementation
