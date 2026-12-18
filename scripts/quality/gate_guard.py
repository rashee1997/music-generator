# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""gate_guard.py - the stop condition. Attempts that do not lower the FAIL count stop the loop.

    python3 scripts/gate_guard.py <project>              # record this render and say whether to keep going
    python3 scripts/gate_guard.py <project> --history     # what the attempts did
    python3 scripts/gate_guard.py <project> --reset       # a new cue, or a deliberate restart

CHECKLIST.md 8.2 and 17d say it in words: after five attempts that do not lower the FAIL count, stop, write the failure log
and the rca verdict in `STATUS.md`, report, and ask. This is that rule as a check rather than a hope - the failure it
guards against is an agent turning a knob for the sixth time because a number moved somewhere.

It reads the FAIL rows the last render wrote under `<project>/presets/gate/data/`, records the attempt in
`<project>/presets/gate/data/attempts.json`, and exits 3 with the STOP message when the best count has not improved in
`--limit` (default 5) attempts. It renders nothing, changes no preset and writes only its own history file.

Two attempts that measure the identical failures are not progress either: repeating a render without changing anything
stops immediately, because nothing was learned.
"""
import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

LIMIT = 5
HELP = ('write the failure log and the rca verdict in STATUS.md, report the rows that did not move, and ask the user '
        'before another attempt: attempts 6 and later are not a strategy')
STOP, GO, USAGE = 3, 0, 2


def _rows(obj, out):
    """Every {row, level} pair in a nested gate artefact (the same shape every gate file uses)."""
    if isinstance(obj, dict):
        row = obj.get('row') or obj.get('check')
        level = str(obj.get('level') or '').upper()
        if row and level == 'FAIL':
            out.add((str(row), str(obj.get('stem') or '')))
        for v in obj.values():
            _rows(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _rows(v, out)


def failing(project):
    """{(row, stem)} the last render failed, read from the gate's own data files (`presets/gate/data/*.json`)."""
    from quality import gate_profiles as gp
    d = gp.data_dir(project)
    found = set()
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not name.endswith('.json') or name == 'attempts.json':
            continue
        try:
            _rows(json.load(open(os.path.join(d, name), encoding='utf-8')), found)
        except (OSError, ValueError):
            continue
    return found


def history_path(project):
    from quality import gate_profiles as gp
    return os.path.join(gp.data_dir(project), 'attempts.json')


def load_history(project):
    try:
        with open(history_path(project), encoding='utf-8') as f:
            doc = json.load(f)
    except (OSError, ValueError):
        doc = {}
    return doc if isinstance(doc, dict) else {'attempts': []}


def save_history(project, doc):
    path = history_path(project)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc['_source'] = ('gate_guard.py: one entry per render attempt - the FAIL count, the rows that failed and when. '
                      'It is the record the stop rule reads (CHECKLIST.md 8.2): five attempts without a lower count stop the loop.')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1)
        f.write('\n')
    return path


def verdict(attempts, limit=LIMIT):
    """(stop, why) for a history of attempts, newest last: stopping is decided by the counts, not by the clock."""
    if not attempts:
        return False, 'first attempt: nothing to compare yet'
    counts = [int(a.get('fails') or 0) for a in attempts]
    n = len(attempts)
    if n >= 2 and counts[-1] == counts[-2] and attempts[-1].get('rows') == attempts[-2].get('rows'):
        return True, ('this attempt measured the same failures as the last one: nothing changed, so nothing was learned. '
                      + HELP)
    best_before = min(counts[:-1]) if n > 1 else None
    improved = best_before is None or counts[-1] < best_before
    if n < limit:
        return False, (f'attempt {n}: {counts[-1]} failing row(s)'
                       + (f', best so far {min(counts)}' if n > 1 else '')
                       + f'; {limit - n} attempt(s) left before the stop rule applies')
    if improved:
        return False, f'attempt {n}: {counts[-1]} failing row(s), a new best ({best_before} before): keep going'
    return True, (f'{limit} attempts without lowering the FAIL count (best before this one {best_before}, now '
                  f'{counts[-1]}): ' + HELP)


def cmd_record(project, limit=LIMIT):
    rows = failing(project)
    doc = load_history(project)
    attempts = list(doc.get('attempts') or [])
    entry = dict(attempt=len(attempts) + 1, fails=len(rows), rows=sorted(f'{r} on {s}' if s else r for r, s in rows),
                 at=datetime.datetime.now().isoformat(timespec='seconds'))
    attempts.append(entry)
    doc['attempts'] = attempts
    save_history(project, doc)
    stop, why = verdict(attempts, limit)
    print(f'attempt {entry["attempt"]}: {entry["fails"]} failing row(s)'
          + (' - ' + ', '.join(entry['rows'][:6]) if entry['rows'] else ''))
    if stop:
        print(f'[STOP] {why}')
        return STOP
    print(why)
    return GO


def cmd_history(project, limit=LIMIT):
    attempts = list(load_history(project).get('attempts') or [])
    if not attempts:
        print('no attempt recorded yet (gate_guard.py <project> records one)')
        return GO
    for a in attempts:
        print(f'  {a.get("attempt")}: {a.get("fails")} failing row(s)  {a.get("at", "")}'
              + (('  ' + ', '.join(a.get('rows') or [])[:120]) if a.get('rows') else ''))
    stop, why = verdict(attempts, limit)
    print(('[STOP] ' if stop else '') + why)
    return STOP if stop else GO


def main(argv=None):
    ap = argparse.ArgumentParser(description='The stop condition for a render loop: attempts that do not lower the FAIL count.')
    ap.add_argument('project')
    ap.add_argument('--limit', type=int, default=LIMIT, help=f'attempts without a lower count before stopping (default {LIMIT})')
    ap.add_argument('--history', action='store_true', help='print the attempts instead of recording a new one')
    ap.add_argument('--reset', action='store_true', help='forget the attempts (a new cue, or a deliberate restart)')
    a = ap.parse_args(argv)
    if a.limit < 2:
        print('--limit must be at least 2: a stop rule needs something to compare')
        return USAGE
    if not os.path.isdir(a.project):
        print(f'{a.project} is not a project folder')
        return USAGE
    if a.reset:
        save_history(a.project, {'attempts': []})
        print(f'{history_path(a.project)}: attempts cleared')
        return GO
    if a.history:
        return cmd_history(a.project, a.limit)
    return cmd_record(a.project, a.limit)


if __name__ == '__main__':
    sys.exit(main())
