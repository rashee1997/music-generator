# SPDX-License-Identifier: AGPL-3.0-or-later
"""engine_data.py - an engine's numbers as data: references/data/presets/<name>/<name>.json, deep-merged with the same
file in each registered project (presets/<name>/<name>.json). No module keeps a copy of a value that lives here."""
import json
import os

import deep_merge
import presets

HERE = os.path.dirname(os.path.abspath(__file__))
SHIPPED = os.path.join(HERE, '..', 'references', 'data', 'presets')


def load(name):
    with open(os.path.join(SHIPPED, name, name + '.json'), encoding='utf-8') as fh:
        doc = json.load(fh)
    for root in presets.PROJECT_ROOTS:
        p = os.path.join(root, name, name + '.json')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as fh:
                doc = deep_merge.merge(doc, json.load(fh))
    return doc


def block(name, key):
    """One block without its provenance text."""
    return {k: v for k, v in load(name)[key].items() if k != 'provenance'}
