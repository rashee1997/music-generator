# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Stable import and CLI entrypoint for the musical-structure report."""

from quality.features_report import collect, harmony_report, main

__all__ = ['collect', 'harmony_report', 'main']


if __name__ == '__main__':
    raise SystemExit(main())
