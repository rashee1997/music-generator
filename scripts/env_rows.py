"""Compatibility alias for quality environment rows."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("quality.env_rows")
_sys.modules[__name__] = _implementation
