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

"""plugin_updates.py - what changed in your plugins since you last looked (docs/PLUGINS.md "Updates").

Nothing here downloads anything. Plugins arrive the way they always do (a git pull, a folder you copy or build), and
this compares what is on disk now with the snapshot you last accepted:

  new       a plugin that was not there before
  updated   its manifest version moved; the changelog entries since your version are listed
  changed   its code or manifest changed but the version did not (a local edit, or an author who forgot to bump it)
  removed   it was there and is gone
  stale     a WebAssembly build older than its Rust source: the page would hear old code (plugin_host.py build <id>)

A plugin from a folder you added in the manager whose code changed is turned off until you accept the change: it is
code that runs with your permissions, so a changed one waits for your look. VST3 plugins in the usual folders (and in
MUSICGEN_VST3_PATH) are listed the same way, by the version their bundle states. The first check takes a snapshot and
reports nothing.

  python scripts/plugin_updates.py            what changed
  python scripts/plugin_updates.py accept     take every change as seen (or: accept <id> ...)
"""
import hashlib
import json
import os
import re
import sys

import plugin_host

VST3_DIRS = {
    'win32': [r'C:\Program Files\Common Files\VST3'],
    'darwin': ['/Library/Audio/Plug-Ins/VST3', '~/Library/Audio/Plug-Ins/VST3'],
}.get(sys.platform, ['~/.vst3', '/usr/lib/vst3', '/usr/local/lib/vst3'])


def snapshot_path():
    return os.path.join(os.path.dirname(plugin_host.state_path()) or '.', 'plugin-updates.json')


def _load():
    try:
        with open(snapshot_path(), encoding='utf-8') as fh:
            snap = json.load(fh)
        return snap if isinstance(snap, dict) else None
    except (OSError, ValueError):
        return None


def _save(snap):
    path = snapshot_path()
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as fh:
        json.dump(snap, fh, indent=1, sort_keys=True)
    os.replace(path + '.tmp', path)


def fingerprint(plug):
    """A hash of the manifest and every file it names (python, wasm, panel): any edit to the plugin's code moves it."""
    h = hashlib.sha256(json.dumps(plug.m, sort_keys=True).encode())
    for key in ('python', 'wasm', 'panel'):
        name = plug.m.get(key)
        path = os.path.join(plug.dir, name) if isinstance(name, str) else None
        if path and os.path.isfile(path):
            with open(path, 'rb') as fh:
                h.update(fh.read())
    return h.hexdigest()[:20]


def _stale_wasm(plug):
    cargo = os.path.join(plug.dir, 'Cargo.toml')
    if not plug.m.get('wasm') or not os.path.isfile(cargo):
        return False
    wasm = plug.wasm_path()
    if not wasm or not os.path.isfile(wasm):
        return True
    src = [cargo] + [os.path.join(r, f) for r, _d, fs in os.walk(os.path.join(plug.dir, 'src')) for f in fs if f.endswith('.rs')]
    return max(os.path.getmtime(p) for p in src) > os.path.getmtime(wasm) + 1.0


def _vkey(v):
    return [int(x) if x.isdigit() else x for x in re.split(r'[.\-+]', str(v or '0'))]


def _newer(a, b):
    try:
        return _vkey(a) > _vkey(b)
    except TypeError:
        return str(a) != str(b)


def vst3_dirs():
    extra = [p for p in os.environ.get('MUSICGEN_VST3_PATH', '').split(os.pathsep) if p]
    return [os.path.expanduser(d) for d in extra + VST3_DIRS]


def _bundle_version(path):
    for rel, pat in (('Contents/Resources/moduleinfo.json', r'"Version"\s*:\s*"([^"]+)"'),
                     ('Contents/Info.plist', r'<key>CFBundleShortVersionString</key>\s*<string>([^<]+)</string>')):
        f = os.path.join(path, *rel.split('/'))
        if os.path.isfile(f):
            try:
                m = re.search(pat, open(f, encoding='utf-8', errors='replace').read())
            except OSError:
                m = None
            if m:
                return m.group(1).strip()
    return None


def scan_vst3():
    """{bundle name: {path, version, mtime}} for each .vst3 in the VST3 folders (two levels deep, vendors' subfolders)."""
    out = {}
    for d in vst3_dirs():
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            depth = root[len(d):].count(os.sep)
            for name in list(dirs) + files:
                if name.lower().endswith('.vst3') and name not in out:
                    p = os.path.join(root, name)
                    out[name] = dict(path=p, version=_bundle_version(p) if os.path.isdir(p) else None,
                                     mtime=round(os.path.getmtime(p)))
            dirs[:] = [x for x in dirs if not x.lower().endswith('.vst3')] if depth < 2 else []
    return out


def _current():
    plugins = {pid: dict(version=p.m.get('version'), hash=fingerprint(p), source=p.source, name=p.m.get('name'))
               for pid, p in plugin_host.rescan().items()}       # rescan: read every manifest again
    return dict(plugins=plugins, vst3=scan_vst3())


def check(hold=True):
    """{baseline, changes: [{id, kind: plugin|vst3, status, from, to, changelog, held, name}], stale: [ids]}.
    `hold`: turn off an added-folder plugin whose code changed, until accept()."""
    now = _current()
    found = plugin_host.discover()
    stale = sorted(pid for pid, p in found.items() if _stale_wasm(p))
    snap = _load()
    if snap is None:
        _save(dict(now, held=[]))
        return dict(baseline=True, changes=[], stale=stale, snapshot=snapshot_path())
    held = set(snap.get('held') or [])
    changes = []
    old = snap.get('plugins') or {}
    for pid, cur in sorted(now['plugins'].items()):
        was = old.get(pid)
        if was is None:
            status = 'new'
        elif _newer(cur['version'], was.get('version')) or str(cur['version']) != str(was.get('version')):
            status = 'updated'
        elif cur['hash'] != was.get('hash'):
            status = 'changed'
        else:
            continue
        plug = found[pid]
        log = [c for c in plug.m.get('changelog') or []
               if was is None or _newer(c.get('version'), was.get('version'))]
        row = dict(id=pid, kind='plugin', name=cur['name'], status=status, source=cur['source'],
                   to=cur['version'], changelog=log, held=pid in held, **{'from': (was or {}).get('version')})
        if hold and cur['source'] == 'added' and status in ('updated', 'changed') and plug.enabled:
            plugin_host.set_enabled(pid, False)
            held.add(pid)
            row['held'] = True
        changes.append(row)
    for pid in sorted(set(old) - set(now['plugins'])):
        changes.append(dict(id=pid, kind='plugin', name=old[pid].get('name'), status='removed', changelog=[],
                            held=False, to=None, **{'from': old[pid].get('version')}))
    vold = snap.get('vst3') or {}
    for name, cur in sorted(now['vst3'].items()):
        was = vold.get(name)
        status = 'new' if was is None else 'updated' if (cur['version'], cur['mtime']) != (was.get('version'), was.get('mtime')) else None
        if status:
            changes.append(dict(id=name, kind='vst3', name=name, status=status, path=cur['path'], changelog=[], held=False,
                                to=cur['version'], **{'from': (was or {}).get('version')}))
    for name in sorted(set(vold) - set(now['vst3'])):
        changes.append(dict(id=name, kind='vst3', name=name, status='removed', changelog=[], held=False, to=None,
                            **{'from': vold[name].get('version')}))
    if held != set(snap.get('held') or []):
        _save(dict(snap, held=sorted(held)))
    return dict(baseline=False, changes=changes, stale=stale, snapshot=snapshot_path())


def accept(ids=None):
    """Take the changes as seen: all of them, or only those `ids` (plugin ids or VST3 bundle names). A plugin held off
    because its code changed is turned back on. Returns check() after."""
    now = _current()
    snap = _load() or dict(plugins={}, vst3={}, held=[])
    want = None if not ids else set(ids)
    for part in ('plugins', 'vst3'):
        keep = dict(snap.get(part) or {})
        for k in set(keep) | set(now[part]):
            if want is None or k in want:
                if k in now[part]:
                    keep[k] = now[part][k]
                else:
                    keep.pop(k, None)
        snap[part] = keep
    held = set(snap.get('held') or [])
    for pid in sorted(held if want is None else held & want):
        try:
            plugin_host.set_enabled(pid, True)
        except Exception:
            pass
        held.discard(pid)
    snap['held'] = sorted(held)
    _save(snap)
    return check(hold=False)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    res = accept(argv[1:] or None) if argv[:1] == ['accept'] else check()
    if res['baseline']:
        print(f"first look: snapshot taken ({res['snapshot']}); the next check lists what changed")
    for c in res['changes']:
        held = '  (turned off until you accept it)' if c['held'] else ''
        print(f"{c['kind']:<6} {c['id']:<28} {c['status']:<8} {c['from'] or '-'} -> {c['to'] or '-'}{held}")
        for e in c['changelog']:
            print(f"         {e.get('version')}: {e.get('text')}")
    for pid in res['stale']:
        print(f"stale  {pid:<28} its WebAssembly is older than its source: python scripts/plugin_host.py build {pid}")
    if not res['changes'] and not res['stale'] and not res['baseline']:
        print('no changes since you last accepted')
    return 0


if __name__ == '__main__':
    sys.exit(main())
