"""Compatibility alias for the quality preset probe."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.preset_probe")
_sys.modules[__name__] = _implementation
