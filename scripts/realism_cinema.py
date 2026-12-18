# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Compatibility alias for the reorganized implementation."""
import importlib as _importlib
import sys as _sys
_implementation = _importlib.import_module("music_analysis.realism_cinema")
_sys.modules[__name__] = _implementation
