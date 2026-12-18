"""Compatibility alias for quality scene gate rows."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.scene_gate")
_sys.modules[__name__] = _implementation
