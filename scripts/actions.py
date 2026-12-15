# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""actions.py - action lists: a sequence of the page's named commands, recorded in the mixer and played back
(docs/MIXER-UI.md "Actions"). This is the scripting the plan asked for: no second language, only the commands the page
already has (control.js), each with the same checks it has when you press its button.

An action list is a JSON file in ~/.config/music-generator/actions/<name>.json (MUSICGEN_ACTIONS_DIR moves it):

  {"name": "pad_wash", "title": "Wide wet pad", "steps": [{"name": "track.set", "args": {"name": "Pad", "send": 0.4}}, ...]}

  python scripts/actions.py                 list them
  python scripts/actions.py show <name>     the steps of one
  python scripts/actions.py check <file>    check a file before you copy it in

A step that changes something outside the page (plugin.enable, studio.save, ...) still asks the person at the page when
it is played, exactly as when a panel sends it."""
import json
import os
import re
import sys

NAME = re.compile(r'^[a-z][a-z0-9_]{1,39}$')
COMMAND = re.compile(r'^[a-z][\w]*(\.[a-z][\w-]*)+$', re.I)
MAX_STEPS = 500
MAX_BYTES = 256 * 1024


def folder():
    return os.environ.get('MUSICGEN_ACTIONS_DIR') or os.path.join(os.path.expanduser('~'), '.config', 'music-generator', 'actions')


def problems(doc):
    """Why `doc` is not an action list ([] when it is)."""
    out = []
    if not isinstance(doc, dict):
        return ['an action list is an object {name, title?, steps}']
    if not isinstance(doc.get('name'), str) or not NAME.match(doc['name']):
        out.append('name: lower case letters, digits and _, 2-40 characters, starting with a letter')
    if 'title' in doc and not isinstance(doc['title'], str):
        out.append('title: a line of text')
    steps = doc.get('steps')
    if not isinstance(steps, list) or not steps:
        return out + ['steps: a list of {name, args} with at least one step']
    if len(steps) > MAX_STEPS:
        out.append(f'steps: at most {MAX_STEPS}')
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or not isinstance(s.get('name'), str) or not COMMAND.match(s['name']):
            out.append(f'steps[{i}]: {{"name": "group.action", "args": {{...}}}}')
            continue
        if not isinstance(s.get('args', {}), dict):
            out.append(f'steps[{i}].args: an object')
        if s['name'] == 'action.run' and isinstance(s.get('args'), dict) and s['args'].get('name') == doc.get('name'):
            out.append(f'steps[{i}]: an action list cannot run itself')
        extra = set(s) - {'name', 'args', 'note'}
        if extra:
            out.append(f'steps[{i}]: unknown key{"s" if len(extra) > 1 else ""} {", ".join(sorted(extra))}')
    if len(json.dumps(doc)) > MAX_BYTES:
        out.append(f'the list is larger than {MAX_BYTES // 1024} KB')
    return out


def _path(name):
    if not isinstance(name, str) or not NAME.match(name):
        raise ValueError('name: lower case letters, digits and _, 2-40 characters, starting with a letter')
    return os.path.join(folder(), name + '.json')


def listing():
    d = folder()
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith('.json') and NAME.match(f[:-5]):
            try:
                doc = load(f[:-5])
                out.append(dict(name=doc['name'], title=doc.get('title') or '', steps=len(doc['steps'])))
            except (OSError, ValueError):
                continue
    return out


def load(name):
    if not os.path.isfile(_path(name)):
        raise KeyError(f'no action list "{name}"')
    with open(_path(name), encoding='utf-8') as fh:
        doc = json.load(fh)
    bad = problems(doc)
    if bad:
        raise ValueError(f'{name}: ' + '; '.join(bad[:4]))
    return doc


def save(doc, overwrite=False):
    bad = problems(doc)
    if bad:
        raise ValueError('; '.join(bad[:6]))
    path = _path(doc['name'])
    if os.path.exists(path) and not overwrite:
        raise ValueError(f'an action list "{doc["name"]}" exists; save with overwrite to replace it')
    os.makedirs(folder(), exist_ok=True)
    clean = dict(name=doc['name'], title=doc.get('title') or '',
                 steps=[{k: s[k] for k in ('name', 'args', 'note') if k in s} for s in doc['steps']])
    with open(path + '.tmp', 'w', encoding='utf-8') as fh:
        json.dump(clean, fh, indent=1)
    os.replace(path + '.tmp', path)
    return dict(ok=True, name=doc['name'], steps=len(clean['steps']))


def delete(name):
    path = _path(name)
    if not os.path.exists(path):
        raise KeyError(f'no action list "{name}"')
    os.remove(path)
    return dict(ok=True, deleted=name)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['show'] and len(argv) == 2:
        print(json.dumps(load(argv[1]), indent=1))
    elif argv[:1] == ['check'] and len(argv) == 2:
        with open(argv[1], encoding='utf-8') as fh:
            bad = problems(json.load(fh))
        print('\n'.join(bad) if bad else 'ok')
        return 1 if bad else 0
    else:
        for a in listing():
            print(f"{a['name']:<28} {a['steps']:>4} steps  {a['title']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
