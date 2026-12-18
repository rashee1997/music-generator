"""Compatibility alias for workflow resource management."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("workflow.resources")
_sys.modules[__name__] = _implementation
