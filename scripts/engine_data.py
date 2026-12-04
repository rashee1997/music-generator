# SPDX-License-Identifier: AGPL-3.0-or-later
"""engine_data.py - an engine's numbers as data: references/data/presets/<name>/<name>.json, deep-merged with the same
file in each registered project (presets/<name>/<name>.json). No module keeps a copy of a value that lives here.

A project file may name only keys the shipped file already has: a misspelled key is an error, not a silent no-op
(the value would look applied and never be read). Blocks carry a `provenance` string, which `block()` strips.

    python scripts/engine_data.py list                      # which blocks exist
    python scripts/engine_data.py show engine render        # one block, merged with every added project
    python scripts/engine_data.py check --project <dir>     # a project's overrides name real keys
"""
import argparse
import json
import os
import sys

import deep_merge
import presets

HERE = os.path.dirname(os.path.abspath(__file__))
SHIPPED = os.path.join(HERE, '..', 'references', 'data', 'presets')


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def unknown_keys(base, over, path=''):
    """Every key of `over` that `base` does not have, as dotted paths. `provenance`, `character`, `note` and a
    leading underscore are documentation, not parameters."""
    out = []
    if not isinstance(over, dict) or not isinstance(base, dict):
        return out
    for k, v in over.items():
        if k in ('provenance', 'character', 'note') or k.startswith('_'):
            continue        # documentation, never read as a parameter
        if k not in base:
            out.append(path + k)
        else:
            out.extend(unknown_keys(base[k], v, path + k + '.'))
    return out


def load(name, strict=True):
    """The shipped document plus every registered project's file of the same name.

    `strict` refuses a project key the shipped file does not have, naming the file and the key: a parameter that is
    written but never read is worse than a missing one, because it looks applied.
    """
    doc = _read(os.path.join(SHIPPED, name, name + '.json'))
    for root in presets.PROJECT_ROOTS:
        p = os.path.join(root, name, name + '.json')
        if not os.path.exists(p):
            continue
        over = _read(p)
        if strict:
            bad = unknown_keys(doc, over)
            if bad:
                raise ValueError(f'{p}: unknown key(s) {", ".join(bad)}; the shipped {name}/{name}.json has no such '
                                 f'parameter, so nothing would read it. Known keys are in that file.')
        doc = deep_merge.merge(doc, over)
    return doc


def block(name, key, strict=True):
    """One block without its provenance text."""
    doc = load(name, strict=strict)
    if key not in doc:
        raise KeyError(f'{name} has no block "{key}". Known: {", ".join(k for k in doc if not k.startswith("_"))}')
    return {k: v for k, v in doc[key].items() if k != 'provenance'}


def problems(name, project_dir=None):
    """What a project's override file gets wrong, as sentences (empty = fine). Reads only that file."""
    root = os.path.abspath(os.path.join(project_dir, 'presets')) if project_dir else None
    p = os.path.join(root, name, name + '.json') if root else None
    if not p or not os.path.exists(p):
        return [f'no {name} override at {p}' if p else f'no project: {name}']
    shipped = _read(os.path.join(SHIPPED, name, name + '.json'))
    bad = unknown_keys(shipped, _read(p))
    return [f'{p}: unknown key "{k}" (nothing would read it)' for k in bad]


def _main(argv=None):
    ap = argparse.ArgumentParser(description='Engine numbers as data, with a project override per file.')
    ap.add_argument('cmd', choices=('list', 'show', 'check'))
    ap.add_argument('name', nargs='?', default='engine')
    ap.add_argument('block', nargs='?')
    ap.add_argument('--project')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.project:
        presets.add_project(a.project)
    if a.cmd == 'check':
        bad = problems(a.name, a.project) if a.project else []
        for line in bad:
            print(line)
        return 1 if bad else 0
    doc = load(a.name)
    if a.cmd == 'list':
        for k, v in doc.items():
            if k.startswith('_') or k == 'character':
                continue
            n = f'{len(v):>4}' if isinstance(v, dict) else ''
            print(f'{k:20s} {n}  {str(v.get("provenance", ""))[:90]}')
        return 0
    out = {a.block: doc[a.block]} if a.block else doc
    print(json.dumps(out, indent=2) if a.json else json.dumps(out, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(_main())
