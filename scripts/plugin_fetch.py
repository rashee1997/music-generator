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

"""plugin_fetch.py - open-source VST3 and CLAP plugins, downloaded only when a project uses one.

The catalog (references/plugins/open-source-plugins.json) names each plugin with its version, licence, official
release address per OS and the SHA-256 of that file. Nothing is bundled in this repository. When a render or the
agent asks for a plugin that is not on this machine yet, the build for this OS is downloaded from that address,
checked against the pinned SHA-256 (a mismatch is an error and the file is deleted), and unpacked into a per-user
cache. A build marked "installer" (.exe, .dmg, .deb) is downloaded and checked but never run: you install it, and
the plugin is then found in the usual plugin folders.

A plugin reference is "<catalog id>" (its first bundle) or "<catalog id>/<bundle>" for a package that holds more
than one, for example "dragonfly-reverb/DragonflyHallReverb". A plain file path works too.

    python scripts/plugin_fetch.py list                       the catalog, and what is on this machine
    python scripts/plugin_fetch.py fetch <id> [<id> ...]      download, check and unpack now
    python scripts/plugin_fetch.py path <ref> --format vst3   where the bundle is (downloads it when missing)
    python scripts/plugin_fetch.py check                      the catalog's own problems (empty = good)
    python scripts/plugin_fetch.py remove <id>                delete it from the cache

Environment: MUSICGEN_PLUGIN_CACHE (cache folder), MUSICGEN_PLUGIN_OFFLINE=1 (never download; a missing plugin is
an error), MUSICGEN_VST3_PATH and MUSICGEN_CLAP_PATH (more folders to search, separated like PATH).
"""
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATALOG = os.path.join(ROOT, 'references', 'plugins', 'open-source-plugins.json')
FORMATS = ('vst3', 'clap')
ARCHIVES = ('zip', 'tar.gz', 'tar.xz', 'installer')
OS_KEYS = ('windows-x64', 'macos', 'linux-x64')
ALLOWED_HOSTS = ('github.com',)                       # every catalog address is an official GitHub release
MARK = '.verified.json'
SHA_RE = re.compile(r'^[0-9a-f]{64}$')

SYSTEM_DIRS = {
    'vst3': {'win32': [r'C:\Program Files\Common Files\VST3'],
             'darwin': ['/Library/Audio/Plug-Ins/VST3', '~/Library/Audio/Plug-Ins/VST3']}.get(
        sys.platform, ['~/.vst3', '/usr/lib/vst3', '/usr/local/lib/vst3']),
    'clap': {'win32': [r'C:\Program Files\Common Files\CLAP'],
             'darwin': ['/Library/Audio/Plug-Ins/CLAP', '~/Library/Audio/Plug-Ins/CLAP']}.get(
        sys.platform, ['~/.clap', '/usr/lib/clap', '/usr/local/lib/clap']),
}


# ------------------------------------------------------------------------------------------ catalog
def catalog():
    with open(CATALOG, encoding='utf-8') as fh:
        return json.load(fh)


def entries():
    return {p['id']: p for p in catalog().get('plugins', [])}


def problems(cat=None):
    """What is wrong with the catalog (empty = good)."""
    cat = cat if cat is not None else catalog()
    out = []
    if cat.get('format') != 'mg-plugin-catalog' or cat.get('format_version') != 1:
        out.append('format: expected "mg-plugin-catalog" version 1')
    seen = set()
    for i, p in enumerate(cat.get('plugins') or []):
        lab = f'plugins[{i}] {p.get("id")!r}'
        if not isinstance(p.get('id'), str) or not re.match(r'^[a-z][a-z0-9-]{1,47}$', p['id']) or p['id'] in seen:
            out.append(f'{lab}: id is lowercase letters, digits and "-", and unique')
        seen.add(p.get('id'))
        for k in ('name', 'version', 'licence', 'homepage', 'source', 'summary'):
            if not isinstance(p.get(k), str) or not p[k].strip():
                out.append(f'{lab}: {k} is required text')
        if p.get('kind') not in ('instrument', 'effect'):
            out.append(f'{lab}: kind is "instrument" or "effect"')
        b = p.get('bundles') or {}
        if not b or any(f not in FORMATS or not isinstance(v, list) or not v for f, v in b.items()):
            out.append(f'{lab}: bundles is {{"vst3": [names], "clap": [names]}}')
        for osk, build in (p.get('builds') or {}).items():
            blab = f'{lab} {osk}'
            if osk not in OS_KEYS:
                out.append(f'{blab}: OS is one of {list(OS_KEYS)}')
            url = str(build.get('url') or '')
            if not url.startswith('https://') or _host(url) not in ALLOWED_HOSTS:
                out.append(f'{blab}: url must be an https address on {ALLOWED_HOSTS}')
            if build.get('archive') not in ARCHIVES:
                out.append(f'{blab}: archive is one of {list(ARCHIVES)}')
            if not SHA_RE.match(str(build.get('sha256') or '')):
                out.append(f'{blab}: sha256 is 64 lowercase hex digits')
            if not isinstance(build.get('size'), int) or build['size'] <= 0:
                out.append(f'{blab}: size is the file size in bytes')
        if not p.get('builds'):
            out.append(f'{lab}: no builds')
    return out


def _host(url):
    m = re.match(r'^https://([^/:?#]+)', url)
    return m.group(1).lower() if m else ''


def this_os():
    if sys.platform == 'win32':
        return 'windows-x64'
    if sys.platform == 'darwin':
        return 'macos'
    return 'linux-x64' if platform.machine().lower() in ('x86_64', 'amd64') else 'linux-' + platform.machine().lower()


def cache_dir():
    env = os.environ.get('MUSICGEN_PLUGIN_CACHE')
    if env:
        return os.path.abspath(os.path.expanduser(env))
    if sys.platform == 'win32':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local')
        return os.path.join(base, 'music-generator', 'plugin-cache')
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Caches/music-generator/plugins')
    return os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'music-generator', 'plugins')


def split_ref(ref):
    """("surge-xt", None) or ("dragonfly-reverb", "DragonflyHallReverb")."""
    pid, _, bundle = str(ref).partition('/')
    return pid.strip(), (bundle.strip() or None)


def is_catalog_ref(ref):
    return isinstance(ref, str) and split_ref(ref)[0] in entries()


# ------------------------------------------------------------------------------------------ downloading
def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for blk in iter(lambda: fh.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def _download(url, dest, size=None, log=print):
    if _host(url) not in ALLOWED_HOSTS or not url.startswith('https://'):
        raise ValueError(f'refusing to download from {url}: not an https address on {ALLOWED_HOSTS}')
    if os.environ.get('MUSICGEN_PLUGIN_OFFLINE') == '1':
        raise ValueError(f'MUSICGEN_PLUGIN_OFFLINE=1: not downloading {url}')
    log(f'downloading {url}' + (f' ({size / 1e6:.1f} MB)' if size else ''))
    req = urllib.request.Request(url, headers={'User-Agent': 'music-generator-plugin-fetch'})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, 'wb') as fh:
        shutil.copyfileobj(r, fh, 1 << 20)


def _safe_members(names, root):
    """Every archive member stays inside `root`: no absolute path, no "..", nothing that resolves outside."""
    real = os.path.realpath(root)
    for n in names:
        n2 = n.replace('\\', '/')
        if n2.startswith('/') or re.match(r'^[A-Za-z]:', n2) or '..' in n2.split('/'):
            raise ValueError(f'archive member {n!r} would land outside the cache: refusing the archive')
        if not os.path.realpath(os.path.join(root, n2)).startswith(real):
            raise ValueError(f'archive member {n!r} would land outside the cache: refusing the archive')


def _unpack(archive, kind, dest):
    os.makedirs(dest, exist_ok=True)
    if kind == 'zip':
        with zipfile.ZipFile(archive) as z:
            _safe_members(z.namelist(), dest)
            z.extractall(dest)
        return
    with tarfile.open(archive, 'r:gz' if kind == 'tar.gz' else 'r:xz') as t:
        members = t.getmembers()
        _safe_members([m.name for m in members], dest)
        for m in members:
            if m.issym() or m.islnk():
                target = os.path.normpath(os.path.join(os.path.dirname(m.name), m.linkname))
                if os.path.isabs(m.linkname) or target.startswith('..'):
                    raise ValueError(f'archive link {m.name!r} -> {m.linkname!r} points outside: refusing the archive')
            elif not (m.isfile() or m.isdir()):
                raise ValueError(f'archive member {m.name!r} is not a file or folder: refusing the archive')
        if hasattr(tarfile, 'data_filter'):           # Python 3.12+: the stdlib's own safe extraction too
            t.extractall(dest, filter='data')
        else:
            t.extractall(dest)


def installed_dir(pid, version=None):
    p = entries()[pid]
    return os.path.join(cache_dir(), pid, version or p['version'])


def is_cached(pid):
    d = installed_dir(pid)
    try:
        with open(os.path.join(d, MARK), encoding='utf-8') as fh:
            mark = json.load(fh)
    except (OSError, ValueError):
        return False
    build = (entries()[pid].get('builds') or {}).get(this_os()) or {}
    return mark.get('sha256') == build.get('sha256')


def fetch(pid, log=print):
    """Download, check and unpack the build of `pid` for this OS. Returns its cache folder. Already there = no work."""
    if pid not in entries():
        raise ValueError(f'"{pid}" is not in the plugin catalog (python scripts/plugin_fetch.py list)')
    p = entries()[pid]
    osk = this_os()
    build = (p.get('builds') or {}).get(osk)
    if not build:
        raise ValueError(f'{p["name"]} {p["version"]} has no build for {osk} in the catalog')
    dest = installed_dir(pid)
    if is_cached(pid):
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix=f'{pid}-', dir=os.path.dirname(dest))
    try:
        fname = build['url'].rsplit('/', 1)[-1]
        part = os.path.join(tmpdir, fname)
        _download(build['url'], part, build.get('size'), log)
        got = _sha256(part)
        if got != build['sha256']:
            raise ValueError(f'{p["name"]}: SHA-256 mismatch for {fname} (expected {build["sha256"]}, got {got}); '
                             'the file was deleted. The release may have been replaced'
                             + (' (this is a rolling release: the catalog needs a new pin)' if p.get('rolling') else '') + '.')
        stage = os.path.join(tmpdir, 'unpacked')
        if build['archive'] == 'installer':
            os.makedirs(stage)
            shutil.move(part, os.path.join(stage, fname))
        else:
            _unpack(part, build['archive'], stage)
            os.remove(part)
        with open(os.path.join(stage, MARK), 'w', encoding='utf-8') as fh:
            json.dump(dict(id=pid, version=p['version'], os=osk, url=build['url'], sha256=got,
                           archive=build['archive'], licence=p['licence']), fh, indent=1)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.replace(stage, dest)
        if build['archive'] == 'installer':
            log(f'{p["name"]} {p["version"]}: the installer is checked and saved at {os.path.join(dest, fname)}. '
                'It is not run: install it yourself, then the plugin is found in the usual plugin folders.')
        return dest
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def remove(pid):
    d = os.path.join(cache_dir(), pid)
    if os.path.isdir(d):
        shutil.rmtree(d)
        return True
    return False


# ------------------------------------------------------------------------------------------ finding a bundle
def _norm(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def _find_bundle(folders, name, fmt):
    """The first `<name>.<fmt>` (a folder bundle or a file) under `folders`, matched without case, spaces or dashes."""
    want = _norm(name)
    for base in folders:
        base = os.path.expanduser(base)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            for n in dirnames + filenames:
                stem, ext = os.path.splitext(n)
                if ext.lower() == '.' + fmt and _norm(stem) == want:
                    return os.path.join(dirpath, n)
            dirnames[:] = [d for d in dirnames if not d.lower().endswith('.' + fmt)]   # don't walk into a bundle
    return None


def search_dirs(fmt):
    env = os.environ.get('MUSICGEN_VST3_PATH' if fmt == 'vst3' else 'MUSICGEN_CLAP_PATH', '')
    return [d for d in env.split(os.pathsep) if d] + SYSTEM_DIRS[fmt]


def bundle_path(ref, fmt, fetch_missing=True, log=print):
    """The file or bundle folder for a plugin reference in format `fmt` ("vst3" or "clap"). A path is returned as it
    is; a catalog reference is looked up in the cache, then in the plugin folders, and downloaded when missing (unless
    `fetch_missing` is False or MUSICGEN_PLUGIN_OFFLINE=1)."""
    if fmt not in FORMATS:
        raise ValueError(f'format is one of {FORMATS}')
    if not is_catalog_ref(ref):
        path = os.path.expanduser(str(ref))
        if os.path.exists(path):
            return path
        raise ValueError(f'{ref!r} is neither a catalog plugin (python scripts/plugin_fetch.py list) nor a file on this machine')
    pid, bundle = split_ref(ref)
    p = entries()[pid]
    names = (p.get('bundles') or {}).get(fmt) or []
    if not names:
        raise ValueError(f'{p["name"]} has no {fmt.upper()} build')
    if bundle and _norm(bundle) not in [_norm(n) for n in names]:
        raise ValueError(f'{p["name"]} has no {fmt.upper()} bundle "{bundle}"; it has {names}')
    name = bundle or names[0]
    if is_cached(pid):
        hit = _find_bundle([installed_dir(pid)], name, fmt)
        if hit:
            return hit
    hit = _find_bundle(search_dirs(fmt), name, fmt)
    if hit:
        return hit
    if not fetch_missing:
        raise ValueError(f'{p["name"]} ({fmt}) is not on this machine (python scripts/plugin_fetch.py fetch {pid})')
    dest = fetch(pid, log)
    hit = _find_bundle([dest], name, fmt)
    if hit:
        return hit
    build = p['builds'].get(this_os()) or {}
    if build.get('archive') == 'installer':
        raise ValueError(f'{p["name"]}: run the installer saved in {dest}, then render again')
    raise ValueError(f'{p["name"]}: no {name}.{fmt} in the downloaded package ({dest})')


def describe(ref):
    """What the project should record so a render is repeatable: catalog id, version, licence and checksum."""
    if not is_catalog_ref(ref):
        return dict(ref=str(ref), catalog=False)
    pid, bundle = split_ref(ref)
    p = entries()[pid]
    build = (p.get('builds') or {}).get(this_os()) or {}
    return dict(ref=str(ref), catalog=True, id=pid, bundle=bundle, name=p['name'], version=p['version'],
                licence=p['licence'], sha256=build.get('sha256'))


def project_file(rel):
    """A plugin state file named in a project (`"state": "plugin_states/lead.bin"`): a relative name is inside the
    open project's folder (the folder above its presets/), else the working folder."""
    rel = os.path.expanduser(str(rel))
    if os.path.isabs(rel):
        return rel
    try:
        import presets
        roots = list(getattr(presets, 'PROJECT_ROOTS', []) or [])
    except Exception:
        roots = []
    base = os.path.dirname(os.path.abspath(roots[-1])) if roots else os.getcwd()
    return os.path.join(base, rel)


def load_state_bytes(rel):
    """The saved state of a plugin, or None when the project has none yet."""
    if not rel:
        return None
    path = project_file(rel)
    if not os.path.isfile(path):
        return None
    with open(path, 'rb') as f:
        return f.read()


def save_state_bytes(rel, data):
    """Keep a plugin's state after its first render, so later renders start from the same sound. An existing
    state is never overwritten: delete the file to take a new one."""
    if not rel or not data:
        return None
    path = project_file(rel)
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)
    return path


def listing():
    """The catalog for the Plugins tab: each plugin with its licence, formats and whether it is on this machine."""
    out = []
    for pid, p in entries().items():
        build = (p.get('builds') or {}).get(this_os()) or {}
        out.append(dict(id=pid, name=p['name'], vendor=p.get('vendor'), kind=p['kind'], version=p['version'],
                        licence=p['licence'], homepage=p['homepage'], source=p['source'], summary=p['summary'],
                        formats=sorted((p.get('bundles') or {}).keys()), bundles=p.get('bundles'),
                        rolling=bool(p.get('rolling')), build=build.get('archive'), size=build.get('size'),
                        cached=is_cached(pid), available=bool(build)))
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    sub.add_parser('check')
    f = sub.add_parser('fetch'); f.add_argument('ids', nargs='+')
    pth = sub.add_parser('path'); pth.add_argument('ref'); pth.add_argument('--format', choices=FORMATS, default='vst3')
    r = sub.add_parser('remove'); r.add_argument('id')
    a = ap.parse_args(argv)
    if a.cmd == 'list':
        for e in listing():
            state = 'cached' if e['cached'] else ('no build here' if not e['available'] else 'on demand')
            print(f'{e["id"]:26s} {e["version"]:20s} {e["licence"]:18s} {",".join(e["formats"]):10s} {e["kind"]:10s} {state}')
    elif a.cmd == 'check':
        bad = problems()
        print('\n'.join(bad) or 'ok')
        return 1 if bad else 0
    elif a.cmd == 'fetch':
        for pid in a.ids:
            print(fetch(pid))
    elif a.cmd == 'path':
        print(bundle_path(a.ref, a.format))
    elif a.cmd == 'remove':
        print('removed' if remove(a.id) else 'not cached')
    return 0


if __name__ == '__main__':
    sys.exit(main())
