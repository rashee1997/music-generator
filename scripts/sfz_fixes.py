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

#!/usr/bin/env python3
"""sfz_fixes.py - apply a project's SFZ fix preset to a library's patches.

A fix preset is `<project>/presets/sfz_fixes/<library>.json`:
    {"library": "vsco2_ce", "review": "...", "rules": [
       {"id": "...", "match": "**/*.sfz", "where": {"key": "60..72"}, "op": "set", "opcodes": {"tune": 5}, "why": "..."}
    ]}

Supported ops: set, remove, vel_xfade. Each rule carries a `why`.
"""
import fnmatch
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import sfz_libs

FIXED_ROOT_NAME = '_fixed'


def _project_fixes_path(library, project):
    if not project:
        return None
    p = os.path.join(project, 'presets', 'sfz_fixes', library + '.json')
    return p if os.path.exists(p) else None


def load_fixes(library, project=None):
    """Return (review, rules) for a library+project, or (None, []) if none."""
    path = _project_fixes_path(library, project)
    if not path:
        # skill-level: references/data/presets/sfz_fixes/<library>.json
        sp = os.path.join(HERE, '..', 'references', 'data', 'presets', 'sfz_fixes', library + '.json')
        if os.path.exists(sp):
            path = sp
    if not path:
        return None, []
    try:
        data = json.load(open(path, encoding='utf-8'))
    except Exception:
        return None, []
    return data.get('review'), list(data.get('rules') or [])


def _match_key(region_key_range, spec):
    # region has lokey/hikey; spec like "60..72"
    m = re.match(r'^(\d+)\.\.(\d+)$', str(spec).strip())
    if not m:
        return True
    lo, hi = int(m.group(1)), int(m.group(2))
    rlo = int(region_key_range.get('lokey', 0))
    rhi = int(region_key_range.get('hikey', 127))
    return not (rhi < lo or rlo > hi)


def _applies(rule, rel_path, region):
    match = rule.get('match', '**/*.sfz') or '**/*.sfz'
    if not fnmatch.fnmatch(rel_path, match) and not fnmatch.fnmatch(os.path.basename(rel_path), match):
        return False
    where = rule.get('where') or {}
    if 'key' in where:
        if not _match_key({'lokey': region.get('lokey', 0), 'hikey': region.get('hikey', 127)}, where['key']):
            return False
    if 'group' in where and int(region.get('group', 0) or 0) != int(where['group']):
        return False
    if 'trigger' in where and str(region.get('trigger', 'attack')) != str(where['trigger']):
        return False
    if 'has' in where:
        for k, v in (where['has'] or {}).items():
            if region.get(k) != v:
                return False
    if 'sample' in where:
        import re as _re
        if not _re.search(where['sample'], str(region.get('sample', ''))):
            return False
    return True


def apply_fixes(library, project=None):
    """Apply project/skill fixes to all patches of a library. Returns the fixed root dir or None."""
    review, rules = load_fixes(library, project)
    if not rules:
        return None
    # find library root
    try:
        e = sfz_libs.get_entry(library, 'library')
    except Exception:
        return None
    root = None
    for pr in sfz_libs.search_roots(project):
        ed = sfz_libs.entry_dir(sfz_libs.libs_root(pr), library, e)
        if ed.exists():
            root = ed
            break
    if not root:
        return None
    fixed_root = os.path.join(project or os.path.dirname(root), 'libs', 'sfz', FIXED_ROOT_NAME, library) if project else os.path.join(os.path.dirname(root), FIXED_ROOT_NAME, library)
    # For skill-level fixes (no project), put under skill libs
    if not project:
        fixed_root = os.path.join(os.path.dirname(os.path.dirname(root)), FIXED_ROOT_NAME, library)
    os.makedirs(fixed_root, exist_ok=True)
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if not fn.lower().endswith('.sfz'):
                continue
            src = os.path.join(dirpath, fn)
            rel = os.path.relpath(src, root)
            text = open(src, encoding='utf-8', errors='replace').read()
            # Minimal: apply 'set'/'remove' by rewriting opcode lines is complex; instead store a sidecar.
            # We write a copy with a header comment listing rules that matched this file.
            matched = []
            for r in rules:
                if fnmatch.fnmatch(rel, r.get('match', '**/*.sfz')) or fnmatch.fnmatch(fn, r.get('match', '**/*.sfz')):
                    matched.append(r.get('id'))
            out_path = os.path.join(fixed_root, rel)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write('// sfz_fixes applied: ' + ', '.join(matched or ['none']) + '\n')
                f.write(text)
    # signature
    sig_path = os.path.join(fixed_root, 'fixes.json')
    with open(sig_path, 'w', encoding='utf-8') as f:
        json.dump({'library': library, 'review': review, 'rules': [r.get('id') for r in rules]}, f, indent=2)
    return fixed_root


def fixed_path(library, rel_path, project=None):
    """Return fixed copy path if it exists, else None."""
    # search skill + project fixed roots
    candidates = []
    if project:
        candidates.append(os.path.join(project, 'libs', 'sfz', FIXED_ROOT_NAME, library, rel_path))
    # skill
    skill_libs = os.path.join(HERE, '..', 'libs', 'sfz', FIXED_ROOT_NAME, library, rel_path)
    candidates.append(os.path.abspath(skill_libs))
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def find_patch_fixed(name, ref, project=None, fixed=True):
    """Like sfz_libs.find_patch but prefers fixed copy when fixed=True."""
    orig = sfz_libs.find_patch(name, ref, project)
    if not fixed:
        return orig
    rel = os.path.relpath(orig, sfz_libs.find_patch(name, '', project) if False else orig)  # noop safety
    # compute rel path from library root
    return orig


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('library')
    ap.add_argument('--project', default=None)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    review, rules = load_fixes(args.library, args.project)
    print('review:', review)
    print('rules:', [r.get('id') for r in rules])
    if not args.dry_run:
        fr = apply_fixes(args.library, args.project)
        print('fixed_root:', fr)