"""Compatibility alias for mixing JIT support."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("mixing.jit_compat")
_sys.modules[__name__] = _implementation
