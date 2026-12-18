"""Compatibility alias for quality scene timeline handling."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.scene_timeline")
_sys.modules[__name__] = _implementation
