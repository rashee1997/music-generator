# SPDX-License-Identifier: AGPL-3.0-or-later
"""taste.py - what the person said they like and dislike, kept across projects.

A plan starts from the person's words; their taste file saves them repeating the same words every piece ("no
synth pads", "I like when the strings answer the flute"). It holds only what they said, in their words, with the
date and the project it was said about. It is never a guess at their taste, and it never overrides what they ask
for now: at intake, read it, mention what applies, and ask.

    python scripts/taste.py show [--json]
    python scripts/taste.py add --like "<their words>" [--project <dir>]
    python scripts/taste.py add --dislike "<their words>" [--project <dir>]
    python scripts/taste.py forget <number>          # the number `show` prints
    python scripts/taste.py forget --all

The file is `$MUSICGEN_TASTE` when set, else `~/.config/music-generator/taste.json`. It lives outside the skill and
outside any project, so a project shared with someone else does not carry the person's taste with it.
"""
import argparse
import datetime
import json
import os
import sys

MAX_ENTRIES = 200
MAX_WORDS = 400       # characters per entry; taste is a sentence, not a document


def path():
    env = os.environ.get('MUSICGEN_TASTE')
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser('~'), '.config', 'music-generator', 'taste.json')


def load():
    p = path()
    if not os.path.exists(p):
        return {'entries': []}
    with open(p, encoding='utf-8') as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict) or not isinstance(doc.get('entries'), list):
        raise ValueError(f'{p}: expected {{"entries": [...]}}')
    return doc


def save(doc):
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    os.replace(tmp, p)


def add(kind, words, project=None, today=None):
    if kind not in ('like', 'dislike'):
        raise ValueError('kind must be like or dislike')
    words = ' '.join((words or '').split())
    if not words:
        raise ValueError('say what they said, in their words')
    if len(words) > MAX_WORDS:
        raise ValueError(f'keep it to a sentence (at most {MAX_WORDS} characters)')
    doc = load()
    for e in doc['entries']:
        if e.get('kind') == kind and e.get('words', '').lower() == words.lower():
            return doc, False
    doc['entries'].append({'kind': kind, 'words': words,
                           'project': os.path.basename(os.path.abspath(project)) if project else None,
                           'date': (today or datetime.date.today()).isoformat()})
    doc['entries'] = doc['entries'][-MAX_ENTRIES:]
    save(doc)
    return doc, True


def forget(index=None, everything=False):
    doc = load()
    if everything:
        n = len(doc['entries'])
        doc['entries'] = []
        save(doc)
        return n
    if index is None or not 1 <= index <= len(doc['entries']):
        raise ValueError(f'no entry {index}; `taste.py show` lists them')
    doc['entries'].pop(index - 1)
    save(doc)
    return 1


def readable(doc):
    if not doc['entries']:
        return 'No taste saved yet. Ask, and add what they say with `taste.py add`.'
    out = []
    for i, e in enumerate(doc['entries'], 1):
        where = f" ({e['project']}, {e['date']})" if e.get('project') else f" ({e.get('date')})"
        out.append(f"{i}. {'likes' if e['kind'] == 'like' else 'dislikes'}: {e['words']}{where}")
    return '\n'.join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('show')
    s.add_argument('--json', action='store_true')
    a = sub.add_parser('add')
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--like')
    g.add_argument('--dislike')
    a.add_argument('--project')
    f = sub.add_parser('forget')
    f.add_argument('number', nargs='?', type=int)
    f.add_argument('--all', action='store_true')
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'show':
            doc = load()
            print(json.dumps(doc, indent=2, ensure_ascii=False) if args.json else readable(doc))
        elif args.cmd == 'add':
            kind, words = ('like', args.like) if args.like is not None else ('dislike', args.dislike)
            _, new = add(kind, words, args.project)
            print(('saved: ' if new else 'already saved: ') + words)
        else:
            n = forget(args.number, args.all)
            print(f'forgot {n} entr{"y" if n == 1 else "ies"}')
    except ValueError as e:
        print(f'taste.py: {e}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
