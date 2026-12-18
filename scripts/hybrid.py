"""Compatibility alias for the rendering hybrid instrument."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("rendering.hybrid")
_sys.modules[__name__] = _implementation
