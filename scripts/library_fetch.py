#!/usr/bin/env python3
"""library_fetch.py - download only the sample library parts a piece actually needs, and nothing else.

An agent should never pull a 4 GB library for one cello line, and should never download an entry whose licence it has
not read. This is the chooser:

    python scripts/library_fetch.py --list                                       # what is available, licence first
    python scripts/library_fetch.py --need "cello,horn,timpani" --project D --dry-run
    python scripts/library_fetch.py vsco2_ce --part strings --project D          # one part, not the library
    python scripts/library_fetch.py vsco2_ce --parts strings,brass --project D
    python scripts/library_fetch.py bigcat_cello --project D                     # a single-instrument library
    python scripts/library_fetch.py --need "timpani" --project D --max-gb 3      # a budget that refuses the rest

What it will not do

  * download an entry whose `licence_class` is `unread` (say which page to read instead),
  * download a library the licence forbids redistributing when `--for-bank` asks for a converted bank
    (`bank_redistribute_ok` false means: play it through SFZ, do not sell a bank built from it),
  * clone a whole repository when a `--part` names subpaths: git is used in no-checkout mode and only the named paths
    are materialised (`git sparse-checkout`, `--depth 1`, `--filter=blob:none`),
  * exceed `--max-gb` silently: it stops and says what did not fit,
  * execute anything it downloaded.

Where it goes: `<project>/libs/sfz/<library>/` - the folder `scripts/sfz_libs.py` and `scripts/sfz_render.py` already
resolve a library from, so a fetched library is playable without moving files. `library_ingest.py` then scans what
arrived, writes the project `presets/sfzlib/<library>.json` (entry folder + patch index) or a `soundbank_build` spec,
and can probe a patch through the renderer to prove it plays. Samples stay out of the skill and out of git.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import library_catalog as cat  # noqa: E402

ALLOWED_HOSTS = ('github.com', 'raw.githubusercontent.com', 'codeload.github.com', 'objects.githubusercontent.com',
                 'freepats.zenvoid.org', 'versilian-studios.com', 'theremin.music.uiowa.edu',
                 'philharmonia.co.uk', 'keypleezer.com', 'archive.org', 'pianobook.co.uk',
                 'huggingface.co', 'osuosl.org', 'gitlab.com')


class FetchError(RuntimeError):
    pass


def _size_gb(entry):
    mb = cat._size_mb(entry.get('size'))
    if not mb:
        mb = sum(cat._size_mb(d.get('size')) for d in entry.get('downloads') or [])
    return round(mb / 1024.0, 2)


def _host_ok(url):
    host = urllib.parse.urlparse(url).hostname or ''
    return any(host == h or host.endswith('.' + h) for h in ALLOWED_HOSTS)


def fetchable(entry):
    """Can this be fetched unattended? A git repo or an https download. A page-only entry is manual."""
    if entry.get('source_kind') == 'git' and entry.get('repo'):
        return True
    if entry.get('source_kind') == 'manual':
        return False
    return any(str(d.get('url', '')).startswith('https://') for d in entry.get('downloads') or [])


def _merge(picked):
    """One entry per library with the union of its parts: a library is cloned once, however many instruments were asked
    for, because every part of it lives in the same repository."""
    by_id, order = {}, []
    for e, parts in picked:
        if e['id'] not in by_id:
            by_id[e['id']] = (e, [])
            order.append(e['id'])
        have = by_id[e['id']][1]
        for p in parts:
            if p not in have:
                have.append(p)
    return [by_id[i] for i in order]


def plan(doc, want, project=None, max_gb=None, for_bank=False):
    """[(entry, [parts])] that would be fetched, plus the refusals. Pure: touches nothing."""
    picked, refused = [], []
    for word in want:
        cands = cat.needs(doc, word, commercial=True).get(word, [])
        if not cands:
            refused.append((word, 'no commercial-usable library names it'))
            continue
        # prefer a candidate that can actually be fetched, then the cheap one
        cands = sorted(cands, key=lambda r: (0 if fetchable(r) else 1))
        e = cands[0]
        if e.get('licence_class') == 'unread':
            refused.append((word, f"{e['id']}: licence not read ({e.get('homepage') or ''}) - read it first"))
            continue
        if for_bank and not e.get('bank_redistribute_ok'):
            refused.append((word, f"{e['id']}: licence forbids redistributing the samples, so no converted bank; "
                                   f"play it through SFZ instead"))
            continue
        if not fetchable(e):
            # a page-only library cannot be fetched unattended; name the page rather than pretend
            refused.append((word, f"{e['id']}: page-only, open {e.get('manual') or e.get('homepage')} and download by hand"))
            continue
        parts = _choose_parts(e, word)
        if not parts:
            refused.append((word, f"{e['id']}: no part of it covers {word}"))
            continue
        picked.append((e, parts))
    picked = _merge(picked)
    # a budget across everything asked for, counted per library (the clone is per library)
    if max_gb:
        kept, spent = [], 0.0
        for e, parts in picked:
            cost = _part_cost(e, parts)
            if spent + cost > float(max_gb):
                refused.append((e['id'], f'would exceed --max-gb {max_gb} ({spent + cost:.2f} GB needed)'))
                continue
            spent += cost
            kept.append((e, parts))
        picked = kept
    return picked, refused


def _choose_parts(entry, word):
    parts = entry.get('parts') or {}
    if not parts:
        return ['_all']
    if len(parts) == 1 and 'all' in parts:
        return ['_all']
    # the part that names the instrument wins over the part that merely shares its family
    for pid, p in parts.items():
        hay = ' '.join([pid, str(p.get('what', '')), ' '.join(p.get('paths') or [])]).lower()
        if word in hay:
            return [pid]
    fam = next((f for f in cat.families_of(word) if f != 'misc'), None)
    for pid in parts:
        if fam and fam in pid:
            return [pid]
    # a library whose parts do not name it may still hold it: say so by taking every part that could
    return ['_all'] if not any(p.get('paths') for p in parts.values()) else []


def _part_cost(entry, parts):
    """An upper bound in GB. A sparse checkout materialises less than the whole repository, but the honest figure to
    plan with is the library's own size, because a part's share of it is not published per directory."""
    total = _size_gb(entry)
    if parts == ['_all'] or not entry.get('parts'):
        return total
    return total


def _git(args, cwd=None):
    return subprocess.run(['git'] + args, cwd=cwd, capture_output=True, text=True)


def fetch_git(entry, parts, dest):
    """Sparse clone: only the declared paths are materialised."""
    repo = entry.get('repo')
    if not repo or not _host_ok(repo):
        raise FetchError(f'{entry["id"]}: repo host not allowed')
    root = entry.get('root') or '.'
    paths = []
    for pid in parts:
        p = (entry.get('parts') or {}).get(pid) or {}
        paths += list(p.get('paths') or (['.'] if pid == '_all' else []))
    if not paths:
        raise FetchError(f'{entry["id"]}: no paths for parts {parts}')
    paths = [p for p in dict.fromkeys(paths) if p not in ('', '.')] or ['.']
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    r = _git(['clone', '--depth', '1', '--filter=blob:none', '--no-checkout', '--branch',
              entry.get('ref') or 'HEAD', repo, dest])
    if r.returncode != 0:
        raise FetchError(f'{entry["id"]}: git clone failed: {r.stderr.strip()[:300]}')
    r = _git(['sparse-checkout', 'init', '--cone'], cwd=dest)
    if r.returncode != 0:
        raise FetchError(f'{entry["id"]}: git sparse-checkout failed: {r.stderr.strip()[:300]}')
    r = _git(['sparse-checkout', 'set'] + [os.path.join(root, p) if root not in ('', '.') else p for p in paths], cwd=dest)
    if r.returncode != 0:
        raise FetchError(f'{entry["id"]}: git sparse-checkout set failed: {r.stderr.strip()[:300]}')
    r = _git(['checkout'], cwd=dest)
    if r.returncode != 0:
        raise FetchError(f'{entry["id"]}: git checkout failed: {r.stderr.strip()[:300]}')
    return dest


def fetch_url(entry, dest):
    """One archive, https only, from an allowed host, into dest (unpacked if it is a zip)."""
    dls = [d for d in entry.get('downloads') or [] if str(d.get('url', '')).startswith('https://')]
    if not dls:
        raise FetchError(f'{entry["id"]}: no direct https download; homepage {entry.get("homepage")}')
    url = dls[0]['url']
    if not _host_ok(url):
        raise FetchError(f'{entry["id"]}: host of {url} is not in the allow list: add it after reading the page')
    import urllib.request
    import zipfile
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.part'
    with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, 'wb') as fh:
        shutil.copyfileobj(resp, fh, length=1 << 20)
    if zipfile.is_zipfile(tmp):
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(tmp) as z:
            for info in z.infolist():
                target = os.path.realpath(os.path.join(dest, info.filename))
                if not target.startswith(os.path.realpath(dest) + os.sep) and target != os.path.realpath(dest):
                    raise FetchError(f'{entry["id"]}: archive escapes the destination: {info.filename}')
            z.extractall(dest)
        os.remove(tmp)
    else:
        os.replace(tmp, dest)
    return dest


def _lib_dest(project, entry):
    """Route by format: midi -> midi/libraries/<id>, sound/ir -> sounds/libraries/<id>, sfz -> libs/sfz/<id>."""
    fmt = str(entry.get('format') or 'sfz').lower()
    if fmt == 'midi':
        return os.path.join(project, 'midi', 'libraries', entry['id'])
    if fmt in ('sound', 'ir'):
        return os.path.join(project, 'sounds', 'libraries', entry['id'])
    return os.path.join(project, 'libs', 'sfz', entry['id'])


def write_manifest(project, entry, parts, dest, licence_note):
    d = os.path.join(project, 'libs')
    os.makedirs(d, exist_ok=True)
    fp = os.path.join(d, 'FETCHED.json')
    doc = {'libraries': []}
    if os.path.exists(fp):
        with open(fp, encoding='utf-8') as fh:
            doc = json.load(fh)
    doc['libraries'].append({'id': entry['id'], 'name': entry['name'], 'parts': parts, 'path': os.path.relpath(dest, project),
                             'licence': entry.get('licence'), 'licence_class': entry.get('licence_class'),
                             'commercial_ok': entry.get('commercial_ok'),
                             'bank_redistribute_ok': entry.get('bank_redistribute_ok'),
                             'attribution': entry.get('attribution'), 'note': licence_note,
                             'fetched': cat._today()})
    with open(fp, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2)
        fh.write('\n')


def credit_file(project, docs):
    """libs/LICENCES.md: every fetched library, its licence and its credit line, so a release can carry it."""
    lines = ['# Sample library licences', '',
             'Generated by scripts/library_fetch.py. Keep this file with the project; a release that uses a library',
             'needing attribution must carry its credit line. Samples are not redistributed by this project.',
             '']
    seen = set()
    for e in docs:
        if e['id'] in seen:
            continue
        seen.add(e['id'])
        lines += [f"## {e['name']} ({e['id']})", '', f"- Licence: {e.get('licence')}",
                  f"- Commercial use: {'yes' if e.get('commercial_ok') else 'no'}",
                  f"- Converted bank may be shipped: {'yes' if e.get('bank_redistribute_ok') else 'no'}",
                  f"- Credit line: {e.get('attribution') or 'none required'}", '']
    d = os.path.join(project, 'libs')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'LICENCES.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def run(entries, project, dry_run=False):
    fetched = []
    for entry, parts in entries:
        dest = _lib_dest(project, entry)
        if dry_run:
            print(f"[dry-run] {entry['id']} {parts} -> {os.path.relpath(dest, project)} "
                  f"(<= {_part_cost(entry, parts)} GB, licence {entry.get('licence_class')}, "
                  f"bank_shippable={entry.get('bank_redistribute_ok')})")
            continue
        if entry.get('source_kind') == 'git' and entry.get('repo'):
            target = _lib_dest(project, entry)
            fetch_git(entry, parts, target)
            dest = target
        elif not fetchable(entry):
            page = entry.get('manual') or entry.get('homepage')
            print(f"[manual] {entry['id']}: open {page} and download {parts}; then "
                  f"python scripts/library_ingest.py <folder> --name {entry['id']} --licence \"{entry.get('licence')}\" --licence-read --project {project}")
            continue
        else:
            target = _lib_dest(project, entry)
            fetch_url(entry, target)
            dest = target
        note = 'music use ok, samples not redistributable' if not entry.get('bank_redistribute_ok') else 'redistribution ok'
        write_manifest(project, entry, parts, dest, note)
        fetched.append(entry)
        print(f"[ok] {entry['id']} {parts} -> {os.path.relpath(dest, project)}")
        print(f"     next: python scripts/library_ingest.py {os.path.relpath(dest, project)} --name {entry['id']} "
              f"--licence \"{entry.get('licence')}\" --licence-read --project {project}")
    if fetched:
        credit_file(project, fetched)
        print(f"     licences: {os.path.join(project, 'libs', 'LICENCES.md')}  manifest: "
              f"{os.path.join(project, 'libs', 'FETCHED.json')}")
    return fetched


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('library', nargs='?', help='a catalog id')
    ap.add_argument('--part', action='append', default=[], help='a part of that library (repeatable)')
    ap.add_argument('--parts', default='', help='comma-separated parts')
    ap.add_argument('--need', default='', help='comma-separated instruments/families; pick a library for each')
    ap.add_argument('--project', default=None)
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--family')
    ap.add_argument('--max-gb', type=float, default=None)
    ap.add_argument('--for-bank', action='store_true', help='a converted SF2 bank will be shipped')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    doc = cat.load()
    if a.list:
        return cat.main(['list', '--commercial'] + (['--family', a.family] if a.family else []))
    if not a.project:
        print('--project is required (samples live in the project, never in the skill)', file=sys.stderr)
        return 2
    if a.need:
        want = [w.strip().lower() for w in a.need.split(',') if w.strip()]
        picked, refused = plan(doc, want, a.project, a.max_gb, a.for_bank)
    elif a.library:
        e = next((x for x in doc['libraries'] if x['id'] == a.library), None)
        if e is None:
            print(f'unknown library "{a.library}"; try --list', file=sys.stderr)
            return 2
        if e.get('licence_class') == 'unread':
            print(f"refused: {e['id']} licence is unread. Open {e.get('homepage') or e.get('licence_url')} and read it, "
                  f"then add it to references/data/library_curated.json.", file=sys.stderr)
            return 3
        if a.for_bank and not e.get('bank_redistribute_ok'):
            print(f"refused: {e['id']} is {e.get('licence_class')}: music may be sold, the samples may not be "
                  f"redistributed, so a converted bank may not ship. Play it through SFZ (drop --for-bank).",
                  file=sys.stderr)
            return 4
        parts = a.part + [p for p in a.parts.split(',') if p]
        picked, refused = [(e, parts or ['_all'])], []
    else:
        print('give a library id or --need "…"', file=sys.stderr)
        return 2
    for e, parts in picked:
        print(f"plan: {e['id']} [{e.get('licence_class')}] parts={parts} <= {_part_cost(e, parts)} GB")
    for word, why in refused:
        print(f"  refused {word}: {why}")
    if not picked:
        return 1
    run(picked, a.project, a.dry_run)
    return 0


if __name__ == '__main__':
    sys.exit(main())
