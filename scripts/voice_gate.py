"""Compatibility alias for the quality voice gate."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.voice_gate")
_sys.modules[__name__] = _implementation
