"""Compatibility alias for quality stem gate rows."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.stem_gate")
_sys.modules[__name__] = _implementation
