"""Compatibility import for composition idioms."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("composition.idioms")
_sys.modules[__name__] = _implementation
