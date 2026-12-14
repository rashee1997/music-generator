# SPDX-License-Identifier: AGPL-3.0-or-later
"""schema_check.py - the one JSON Schema validator the mixer, the command line and the gate share.

The schemas live in references/schemas/*.schema.json (JSON Schema draft 2020-12). This module checks a document
against one, using the standard library only, so it runs before the virtual environment exists and the mixer's
metadata editor gets exactly the verdict the pipeline will give. The page does not validate on its own: it asks the
server, which calls validate() here.

Supported keywords (the subset the schemas use; an unknown keyword is reported, never ignored):
    type (a name or a list), const, enum, required, properties, additionalProperties (bool or schema), items,
    minItems, maxItems, minLength, maxLength, minimum, maximum, pattern, format (date-time, uuid)
Annotations that change nothing: $schema, $id, title, description, default, readOnly, examples.

    python scripts/schema_check.py <schema name or path> <document.json>     # exit 1 on a problem
"""
import datetime as _dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMAS = os.path.join(ROOT, 'references', 'schemas')

ANNOTATIONS = {'$schema', '$id', 'title', 'description', 'default', 'readOnly', 'examples', '$comment'}
KEYWORDS = {'type', 'const', 'enum', 'required', 'properties', 'additionalProperties', 'items', 'minItems', 'maxItems',
            'minLength', 'maxLength', 'minimum', 'maximum', 'pattern', 'format'}
_TYPES = {
    'object': lambda v: isinstance(v, dict),
    'array': lambda v: isinstance(v, list),
    'string': lambda v: isinstance(v, str),
    'integer': lambda v: isinstance(v, int) and not isinstance(v, bool),
    'number': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    'boolean': lambda v: isinstance(v, bool),
    'null': lambda v: v is None,
}
_UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
_CACHE = {}


def schema_path(name):
    """A schema by file name ('project.mgproj'), by file ('project.mgproj.schema.json') or by path."""
    if os.path.isfile(name):
        return name
    for cand in (name, f'{name}.schema.json', f'{name}.json'):
        p = os.path.join(SCHEMAS, cand)
        if os.path.isfile(p):
            return p
    raise FileNotFoundError(f'no schema {name!r} in {SCHEMAS}')


def load(name):
    p = schema_path(name)
    key = (p, os.path.getmtime(p))
    if key not in _CACHE:
        with open(p, encoding='utf-8') as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def _date_time(s):
    try:
        _dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
        return 'T' in s or ' ' in s
    except ValueError:
        return False


def _where(path):
    return path or '(document)'


def _show(v):
    return json.dumps(v, ensure_ascii=False)


def validate(doc, schema):
    """[(path, message)] for every way `doc` breaks `schema` (a dict, or a schema name). [] when it is valid."""
    if not isinstance(schema, dict):
        schema = load(schema)
    out = []
    _check(doc, schema, '', out)
    return out


def _check(v, s, path, out):
    unknown = set(s) - KEYWORDS - ANNOTATIONS
    if unknown:
        out.append((_where(path), f'the schema uses {sorted(unknown)}, which this validator does not support'))
    if 'const' in s and v != s['const']:
        out.append((_where(path), f'must be {_show(s["const"])}'))
        return
    if 'type' in s:
        types = s['type'] if isinstance(s['type'], list) else [s['type']]
        if not any(_TYPES[t](v) for t in types):
            out.append((_where(path), f'must be {" or ".join(types)}, not {type(v).__name__ if v is not None else "null"}'))
            return
    if 'enum' in s and v not in s['enum']:
        opts = ', '.join(_show(x) for x in s['enum'])
        out.append((_where(path), f'{_show(v)} is not one of {opts}'))
        return
    if isinstance(v, str):
        if 'minLength' in s and len(v) < s['minLength']:
            out.append((_where(path), 'must not be empty' if s['minLength'] == 1 else f'at least {s["minLength"]} characters'))
        if 'maxLength' in s and len(v) > s['maxLength']:
            out.append((_where(path), f'at most {s["maxLength"]} characters ({len(v)} given)'))
        if 'pattern' in s and not re.search(s['pattern'], v):
            out.append((_where(path), f'{_show(v)} does not have the expected form'))
        fmt = s.get('format')
        if fmt == 'date-time' and not _date_time(v):
            out.append((_where(path), f'{_show(v)} is not a date and time (ISO 8601)'))
        elif fmt == 'uuid' and not _UUID.match(v):
            out.append((_where(path), f'{_show(v)} is not a UUID'))
    if _TYPES['number'](v):
        if 'minimum' in s and v < s['minimum']:
            out.append((_where(path), f'{v} is below {s["minimum"]}'))
        if 'maximum' in s and v > s['maximum']:
            out.append((_where(path), f'{v} is above {s["maximum"]}'))
    if isinstance(v, list):
        if 'minItems' in s and len(v) < s['minItems']:
            out.append((_where(path), f'at least {s["minItems"]} items'))
        if 'maxItems' in s and len(v) > s['maxItems']:
            out.append((_where(path), f'at most {s["maxItems"]} items'))
        if isinstance(s.get('items'), dict):
            for i, x in enumerate(v):
                _check(x, s['items'], f'{path}[{i}]', out)
    if isinstance(v, dict):
        props = s.get('properties') or {}
        for k in s.get('required') or []:
            if k not in v:
                out.append((_where(f'{path}.{k}' if path else k), 'is required'))
        extra = s.get('additionalProperties', True)
        for k, x in v.items():
            sub = f'{path}.{k}' if path else k
            if k in props:
                _check(x, props[k], sub, out)
            elif extra is False:
                out.append((sub, 'is not a field of this document'))
            elif isinstance(extra, dict):
                _check(x, extra, sub, out)


def messages(problems):
    return [f'{p}: {m}' for p, m in problems]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 2
    with open(argv[1], encoding='utf-8') as fh:
        doc = json.load(fh)
    probs = validate(doc, argv[0])
    for line in messages(probs):
        print(f'  [FAIL] {line}')
    if not probs:
        print(f'  [PASS] {argv[1]} matches {os.path.basename(schema_path(argv[0]))}')
    return 1 if probs else 0


if __name__ == '__main__':
    sys.exit(main())
