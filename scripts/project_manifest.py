# SPDX-License-Identifier: AGPL-3.0-or-later
"""project_manifest.py - the file that makes a folder a project of this DAW: project.mgproj.json.

Before this file a project was "any folder with scores/*.json". Nothing said which format the folder was written in,
which engine wrote it, or whether a half-copied folder was whole. The manifest says all three, carries the project's
own delivery metadata and the licence its audio goes out under, and is checked against
references/schemas/project.mgproj.schema.json by scripts/schema_check.py, the same validator the mixer's metadata
editor and the quality gate use.

    python scripts/project_manifest.py check <folder>             # status and problems, exit 1 unless valid
    python scripts/project_manifest.py scan <folder>              # every child folder with its status
    python scripts/project_manifest.py adopt <folder> [--all]     # write a manifest for an older project (--all: each child)
    python scripts/project_manifest.py upgrade <folder>           # bring an older format version up to date
    python scripts/project_manifest.py license <folder> <id> --words "the person's own words"
    python scripts/project_manifest.py licenses                   # the licence choices, in plain words

Status of a folder (inspect)
    valid          a manifest in the current format that passes the schema
    needs_upgrade  a manifest in an older format version: upgrade() migrates it (the mixer and pipeline do it on open)
    not_adopted    an older project: scores/*.json (or a film's film.json and cues/) but no manifest. Nothing opens it
                   until it is adopted; adoption writes the manifest and folds metadata.json into it (the old file moves to .mgproj_backups/)
    broken         a manifest that is not JSON, is not this format, is from a newer engine, or fails the schema
    (none)         a plain folder

Format versions
    1  the first manifest (2026-12-14). MIGRATIONS maps each older version to the function that lifts it one step;
       there is none yet because 1 is the first.

The output licence is the person's choice (plan step, references/workflow/intake.md). It starts null and a render waits
until they choose: the plan's `output_license` is copied here when they approve the plan, and `license` records it with
their words when they chose outside a plan. A project adopted from before the manifest keeps it null on purpose.
"""
import argparse
import datetime as _dt
import json
import os
import shutil
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import schema_check  # noqa: E402

ROOT = os.path.dirname(HERE)
FILE = 'project.mgproj.json'
FORMAT = 'music-generator.project'
VERSION = 1
SCHEMA = 'project.mgproj'
SCHEMA_REF = 'https://github.com/rashee1997/music-generator/references/schemas/project.mgproj.schema.json'
KINDS = ('piece', 'song', 'cue', 'film', 'game')
BACKUPS = '.mgproj_backups'
DERIVE_DEFAULT = {'title': True, 'genre': True, 'comment': True, 'year': True}
META_KEYS = ('artist', 'album', 'album_artist', 'composer', 'genre', 'year', 'track_number', 'comment', 'publisher',
             'isrc', 'language')

# version -> function(doc) -> doc at version + 1. Each must be pure and keep every field it does not understand.
MIGRATIONS = {}

_ENGINE = {}


def now():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def engine_version():
    """SKILL.md's metadata version, with the git commit when the skill is a checkout ("1.0+effd4a2")."""
    if 'v' in _ENGINE:
        return _ENGINE['v']
    ver = '0'
    try:
        with open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8') as fh:
            head = fh.read(2000)
        for line in head.splitlines():
            s = line.strip()
            if s.startswith('version:'):
                ver = s.split(':', 1)[1].strip().strip('"\'') or ver
                break
    except OSError:
        pass
    try:
        r = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            ver = f'{ver}+{r.stdout.strip()}'
    except (OSError, subprocess.SubprocessError):
        pass
    _ENGINE['v'] = ver
    return ver


def path_of(d):
    return os.path.join(str(d), FILE)


def has_manifest(d):
    return os.path.isfile(path_of(d))


def has_scores(d):
    sd = os.path.join(str(d), 'scores')
    try:
        return os.path.isdir(sd) and any(f.endswith('.json') for f in os.listdir(sd))
    except OSError:
        return False


def is_film_folder(d):
    d = str(d)
    return os.path.isfile(os.path.join(d, 'film.json')) and os.path.isdir(os.path.join(d, 'cues'))


def film_of(d):
    """<film>/cues/<id> -> <film> when <film> holds film.json or a film manifest, else None."""
    p = os.path.abspath(str(d))
    up = os.path.dirname(os.path.dirname(p))
    if os.path.basename(os.path.dirname(p)) != 'cues':
        return None
    if os.path.isfile(os.path.join(up, 'film.json')):
        return up
    try:
        if has_manifest(up) and (read(up) or {}).get('kind') == 'film':
            return up
    except ValueError:
        pass
    return None


def cue_dirs(film_dir):
    cd = os.path.join(str(film_dir), 'cues')
    try:
        return [os.path.join(cd, n) for n in sorted(os.listdir(cd))
                if not n.startswith('.') and os.path.isdir(os.path.join(cd, n))]
    except OSError:
        return []


def read(d):
    """The manifest as written, or None when there is none. Raises ValueError when it is not JSON."""
    p = path_of(d)
    if not os.path.isfile(p):
        return None
    with open(p, encoding='utf-8') as fh:
        text = fh.read()
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValueError(f'{FILE} is not valid JSON: {exc}') from None


def problems(doc):
    """Schema problems as 'path: message' strings ([] when valid)."""
    return schema_check.messages(schema_check.validate(doc, SCHEMA))


def inspect(d):
    """{type: project|film|folder, status, title, kind, id, version, problems} for one folder, without changing it."""
    d = os.path.abspath(os.path.expanduser(str(d)))
    film = is_film_folder(d)
    out = dict(path=d, name=os.path.basename(d), type='film' if film else 'project', status=None, title=None,
               kind=None, id=None, version=None, problems=[])
    if not has_manifest(d):
        if film:
            out.update(status='not_adopted', problems=['a film folder from before project manifests: adopt it to open its cues'])
        elif has_scores(d):
            out.update(status='not_adopted', title=_score_title(d),
                       problems=['an older project (scores/ but no project.mgproj.json): adopt it to open it'])
        else:
            out['type'] = 'folder'
        return out
    try:
        doc = read(d)
    except ValueError as exc:
        out.update(status='broken', problems=[str(exc)])
        return out
    if not isinstance(doc, dict):
        out.update(status='broken', problems=[f'{FILE} is not a JSON object'])
        return out
    out.update(title=doc.get('title'), kind=doc.get('kind'), id=doc.get('id'), version=doc.get('format_version'))
    if doc.get('kind') == 'film':
        out['type'] = 'film'
    if doc.get('format') != FORMAT:
        out.update(status='broken', problems=[f'format is {doc.get("format")!r}, not {FORMAT!r}: not a project of this DAW'])
        return out
    ver = doc.get('format_version')
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        out.update(status='broken', problems=['format_version must be a whole number from 1'])
        return out
    if ver > VERSION:
        out.update(status='broken', problems=[f'format version {ver} was written by a newer engine (this one reads up to '
                                              f'{VERSION}): update the skill'])
        return out
    if ver < VERSION:
        try:
            probs = problems(migrate(doc))
        except Exception as exc:                 # a migration that raises is the problem it names
            probs = [f'the upgrade from version {ver} fails: {exc}']
        out.update(status='broken' if probs else 'needs_upgrade',
                   problems=probs or [f'format version {ver}: upgraded to {VERSION} when opened'])
        return out
    probs = problems(doc)
    out.update(status='broken' if probs else 'valid', problems=probs)
    return out


def status(d):
    return inspect(d)['status']


def is_project(d):
    """A folder the mixer and the pipeline open: a manifest that is valid or can be upgraded, and not a film."""
    info = inspect(d)
    return info['type'] == 'project' and info['status'] in ('valid', 'needs_upgrade')


def migrate(doc):
    """The document lifted to VERSION through MIGRATIONS, one step at a time (the input is not changed)."""
    doc = json.loads(json.dumps(doc))
    ver = doc.get('format_version')
    while isinstance(ver, int) and ver < VERSION:
        step = MIGRATIONS.get(ver)
        if step is None:
            raise ValueError(f'no migration from format version {ver}')
        doc = step(doc)
        doc['format_version'] = ver + 1
        ver += 1
    return doc


def _backup(d):
    src = path_of(d)
    if not os.path.isfile(src):
        return None
    bdir = os.path.join(str(d), BACKUPS)
    os.makedirs(bdir, exist_ok=True)
    stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dst = os.path.join(bdir, f'project.mgproj.{stamp}.json')
    shutil.copy2(src, dst)
    return dst


def write(d, doc, stamp=True):
    """Validate and write the manifest (atomically). `stamp` refreshes updated_at and the engine that saved it."""
    doc = dict(doc)
    if stamp:
        doc['updated_at'] = now()
        doc['engine'] = dict(name='music-generator', version=engine_version())
    probs = problems(doc)
    if probs:
        raise ValueError('the manifest does not match its schema: ' + '; '.join(probs))
    p = path_of(d)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(_ordered(doc), fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    os.replace(tmp, p)
    return doc


def _ordered(doc):
    """Keys in the schema's order, so a manifest reads the same way in every project (unknown keys last)."""
    props = list(schema_check.load(SCHEMA)['properties'])
    return {k: doc[k] for k in props if k in doc} | {k: v for k, v in doc.items() if k not in props}


def upgrade(d):
    """Migrate an older manifest to VERSION, keeping the old file in .mgproj_backups/. Returns the new document."""
    doc = read(d)
    if doc is None:
        raise FileNotFoundError(f'no {FILE} in {d}')
    if doc.get('format_version') == VERSION:
        return doc
    new = migrate(doc)
    _backup(d)
    return write(d, new)


def ensure_current(d):
    """For the mixer and the pipeline on open: upgrade a needs_upgrade manifest; return inspect() after."""
    info = inspect(d)
    if info['status'] == 'needs_upgrade':
        upgrade(d)
        info = inspect(d)
        info['upgraded'] = True
    return info


def _score_title(d):
    sd = os.path.join(str(d), 'scores')
    best = None
    try:
        names = sorted(f for f in os.listdir(sd) if f.endswith('.json'))
    except OSError:
        return None
    for f in names:
        try:
            with open(os.path.join(sd, f), encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        tracks = [t for t in data.get('tracks') or [] if isinstance(t, dict)]
        notes = sum(len(t.get('notes') or []) for t in tracks)
        if data.get('title') and (best is None or notes > best[0]):
            best = (notes, str(data['title']))
    return best[1] if best else None


def blank(title, kind='piece', film=None):
    """A new manifest (not written)."""
    if kind not in KINDS:
        raise ValueError(f'kind: one of {", ".join(KINDS)}')
    t = now()
    doc = {'$schema': SCHEMA_REF, 'format': FORMAT, 'format_version': VERSION, 'id': str(uuid.uuid4()), 'kind': kind,
           'title': str(title or 'Untitled').strip() or 'Untitled', 'description': '', 'created_at': t, 'updated_at': t,
           'engine': dict(name='music-generator', version=engine_version()),
           'metadata': {'derive_from_score': dict(DERIVE_DEFAULT)},
           'output': {'license': None, 'chosen': None, 'rights_holder': '', 'credits': []}}
    if film is not None:
        doc['film'] = film
    return doc


def create(d, title, kind='piece', film=None):
    """Write a manifest for a new project (setup_project.py). An existing manifest is kept as it is."""
    if has_manifest(d):
        return read(d)
    return write(d, blank(title, kind, film), stamp=False)


def _legacy_metadata(d):
    """<folder>/metadata.json (the delivery overrides before the manifest): (metadata block, problem or None)."""
    p = os.path.join(str(d), 'metadata.json')
    if not os.path.isfile(p):
        return None, None
    try:
        with open(p, encoding='utf-8') as fh:
            old = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, f'metadata.json could not be read ({exc}); it was left in place'
    if not isinstance(old, dict):
        return None, 'metadata.json is not an object; it was left in place'
    meta = {}
    if isinstance(old.get('overrides'), dict):
        over = old['overrides']
    else:                                   # a flat file: the tags at the top level
        over = {k: v for k, v in old.items() if k != 'derive_from_score' and not k.startswith('_')}
    for k, v in over.items():
        if k in META_KEYS and v not in (None, ''):
            meta[k] = str(v)
    derive = dict(DERIVE_DEFAULT)
    if isinstance(old.get('derive_from_score'), dict):
        derive.update({k: bool(v) for k, v in old['derive_from_score'].items() if k in DERIVE_DEFAULT})
    meta['derive_from_score'] = derive
    extra = {k: v for k, v in over.items() if k not in META_KEYS + ('title', 'copyright', 'license', 'licence') and v not in (None, '')}
    return dict(meta=meta, title=over.get('title'), copyright=over.get('copyright'), license=over.get('license') or over.get('licence'),
                extra=extra), None


def adopt(d, film_id=None, keep_legacy=False):
    """Write a manifest for an older project or film (status not_adopted) and fold its metadata.json into it.

    Returns {path, status, doc, moved, notes}. A folder that already has a manifest is returned unchanged; a folder
    that is not a project is refused. The output licence stays null: choosing it is the person's step."""
    d = os.path.abspath(os.path.expanduser(str(d)))
    if has_manifest(d):
        info = inspect(d)
        return dict(path=d, status=info['status'], doc=None, moved=[], notes=['already has a manifest'], adopted=False)
    film = is_film_folder(d)
    if not film and not has_scores(d):
        raise ValueError(f'{d}: not a project (no scores/*.json) and not a film (film.json and cues/)')
    notes = []
    legacy, problem = _legacy_metadata(d)
    if problem:
        notes.append(problem)
    fdir = film_of(d)
    if film:
        kind, title = 'film', None
        try:
            with open(os.path.join(d, 'film.json'), encoding='utf-8') as fh:
                title = (json.load(fh) or {}).get('title')
        except (OSError, ValueError):
            pass
    else:
        kind, title = ('cue' if fdir else 'piece'), _score_title(d)
    if legacy and legacy.get('title'):
        title = legacy['title']
    filmref = None
    if fdir and not film:
        fid = film_id
        if fid is None and has_manifest(fdir):
            try:
                fid = (read(fdir) or {}).get('id')
            except ValueError:
                fid = None
        filmref = dict(id=fid, cue=os.path.basename(d))
    doc = blank(title or os.path.basename(d).replace('_', ' ').strip().title(), kind, filmref)
    moved = []
    if legacy:
        doc['metadata'] = legacy['meta']
        moved.append('metadata.json')
        if legacy.get('copyright'):
            notes.append(f'metadata.json had a copyright override ({legacy["copyright"]!r}); the copyright line now '
                         'comes from the output licence and the rights holder')
        if legacy.get('license'):
            notes.append(f'metadata.json had a licence override ({legacy["license"]!r}); it was not carried over: the '
                         'output licence is chosen by the person in the plan step')
        if legacy.get('extra'):
            notes.append(f'metadata.json overrides not carried over: {sorted(legacy["extra"])}')
    doc['adopted'] = {'at': doc['created_at'], 'from': 'scores folder without a manifest' if not film
                      else 'film folder without a manifest', 'moved': moved}
    write(d, doc, stamp=False)
    if legacy and not keep_legacy:            # kept beside the manifest's own backups, never deleted outright
        bdir = os.path.join(d, BACKUPS)
        os.makedirs(bdir, exist_ok=True)
        stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        shutil.move(os.path.join(d, 'metadata.json'), os.path.join(bdir, f'metadata.{stamp}.json'))
    return dict(path=d, status='valid', doc=doc, moved=moved, notes=notes, adopted=True)


def adopt_tree(d):
    """Adopt a project, or a film and each of its cues (the film first, so each cue records the film's id)."""
    d = os.path.abspath(os.path.expanduser(str(d)))
    results = []
    if is_film_folder(d):
        res = adopt(d)
        results.append(res)
        fid = (read(d) or {}).get('id')
        for c in cue_dirs(d):
            if has_scores(c) or has_manifest(c):
                results.append(adopt(c, film_id=fid))
        return results
    results.append(adopt(d))
    return results


def adopt_all(root):
    """Adopt every older project or film directly under `root` (a folder of projects)."""
    out = []
    for n in sorted(os.listdir(root)):
        p = os.path.join(root, n)
        if n.startswith('.') or not os.path.isdir(p):
            continue
        info = inspect(p)
        if info['status'] == 'not_adopted':
            out.extend(adopt_tree(p))
        elif info['type'] == 'film':
            for c in cue_dirs(p):
                if inspect(c)['status'] == 'not_adopted':
                    out.append(adopt(c, film_id=info.get('id')))
    return out


def scan(root, show_hidden=False):
    """inspect() of every child folder of `root`, sorted: projects and films first, then plain folders."""
    root = os.path.abspath(os.path.expanduser(str(root)))
    out = []
    for n in sorted(os.listdir(root), key=str.lower):
        p = os.path.join(root, n)
        if (n.startswith('.') and not show_hidden) or not os.path.isdir(p):
            continue
        try:
            out.append(inspect(p))
        except OSError as exc:
            out.append(dict(path=p, name=n, type='folder', status=None, problems=[str(exc)]))
    order = {'project': 0, 'film': 0, 'folder': 1}
    return sorted(out, key=lambda e: (order.get(e['type'], 2), e['name'].lower()))


# ------------------------------------------------------------------------------------------------ output licence
def set_license(d, license_id, words='', via='cli'):
    """Record the person's choice of output licence. `words` are their own words (required from the plan or the
    command line: an agent never chooses a licence for them)."""
    import output_license
    if license_id not in output_license.ids():
        raise ValueError(f'licence: one of {", ".join(output_license.ids())}')
    words = str(words or '').strip()
    if via in ('plan', 'cli') and not words:
        raise ValueError('the person\'s own words are needed: quote what they said, never choose a licence for them')
    doc = read(d)
    if doc is None:
        raise FileNotFoundError(f'no {FILE} in {d}: adopt the project first')
    out = dict(doc.get('output') or {})
    out['license'] = license_id
    out['chosen'] = {k: v for k, v in dict(at=now(), via=via, words=words).items() if v}
    doc['output'] = out
    return write(d, doc)


def license_of(d):
    try:
        doc = read(d)
    except ValueError:
        return None
    return ((doc or {}).get('output') or {}).get('license')


def render_problems(d):
    """Pipeline stage 1b and the mixer's render: the reasons a project render must not start ([] when it may).
    An older format version is upgraded here, as on open."""
    if not d:
        return []
    info = inspect(d)
    if info['status'] == 'needs_upgrade':
        upgrade(d)
        info = inspect(d)
    st = info['status']
    if st == 'not_adopted':
        return [f'{d} is an older project with no {FILE}: adopt it first (python scripts/project_manifest.py adopt '
                f'"{d}", or open it in the mixer and choose Adopt)']
    if st == 'broken':
        return [f'{FILE} is broken: ' + '; '.join(info['problems'])]
    if st != 'valid':
        return [f'{d} is not a project of this DAW (no {FILE})']
    return []


def license_problems(d):
    """The render hold for an output licence nobody chose yet ([] once the person has chosen)."""
    if not d or license_of(d):
        return []
    return ['the audio\'s output licence is not chosen: ask the person in the plan step (python scripts/project_manifest.py '
            'licenses lists the choices in plain words) and record their answer: plan output_license, approved with the '
            'plan, or python scripts/project_manifest.py license <project> <id> --words "their words"']


def gate_rows(project_dir):
    """project.manifest: the folder's manifest, by the same schema the mixer's editor uses."""
    if not project_dir:
        return [('INFO', 'project.manifest', 'no project folder, so no manifest to check')]
    info = inspect(project_dir)
    st = info['status']
    if st == 'valid':
        return [('PASS', 'project.manifest', f'{FILE} format {info["version"]}, {info["kind"]} "{info["title"]}"')]
    if st == 'needs_upgrade':
        return [('WARN', 'project.manifest', f'{FILE} is format {info["version"]}: upgrade it (project_manifest.py upgrade)')]
    if st == 'not_adopted':
        return [('FAIL', 'project.manifest', f'no {FILE}: adopt the project (project_manifest.py adopt)')]
    return [('FAIL', 'project.manifest', '; '.join(info['problems']) or f'no {FILE}')]


# ------------------------------------------------------------------------------------------------ command line
def _print_info(info):
    st = info['status'] or 'not a project'
    label = info.get('title') or info['name']
    print(f'  {st:<13} {info["type"]:<8} {label}  ({info["path"]})')
    for p in info.get('problems') or []:
        print(f'                 - {p}')


def main(argv=None):
    ap = argparse.ArgumentParser(description='The project manifest (project.mgproj.json)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check')
    c.add_argument('folder')
    s = sub.add_parser('scan')
    s.add_argument('folder')
    a = sub.add_parser('adopt')
    a.add_argument('folder')
    a.add_argument('--all', action='store_true', help='adopt every older project under the folder')
    a.add_argument('--keep-metadata-json', action='store_true', help='leave metadata.json in place after folding it in')
    u = sub.add_parser('upgrade')
    u.add_argument('folder')
    lic = sub.add_parser('license')
    lic.add_argument('folder')
    lic.add_argument('license_id')
    lic.add_argument('--words', required=True, help="the person's own words choosing it")
    sub.add_parser('licenses')
    args = ap.parse_args(argv)

    if args.cmd == 'check':
        info = inspect(args.folder)
        _print_info(info)
        return 0 if info['status'] == 'valid' else 1
    if args.cmd == 'scan':
        for info in scan(args.folder):
            if info['type'] != 'folder':
                _print_info(info)
        return 0
    if args.cmd == 'adopt':
        if args.all:
            results = adopt_all(args.folder)
        else:
            results = adopt_tree(args.folder) if not args.keep_metadata_json else [adopt(args.folder, keep_legacy=True)]
        n = 0
        for r in results:
            if r.get('adopted'):
                n += 1
                print(f'  [ADOPTED] {r["path"]}' + (f'  (folded in: {", ".join(r["moved"])})' if r['moved'] else ''))
            else:
                print(f'  [KEPT]    {r["path"]}: {"; ".join(r["notes"])}')
            for note in r['notes'] if r.get('adopted') else []:
                print(f'            note: {note}')
        print(f'{n} adopted. The output licence of each is unset until the person chooses it in the plan step.')
        return 0
    if args.cmd == 'upgrade':
        doc = upgrade(args.folder)
        print(f'  {FILE} is format {doc["format_version"]}')
        return 0
    if args.cmd == 'license':
        doc = set_license(args.folder, args.license_id, args.words, via='cli')
        print(f'  output licence: {doc["output"]["license"]} ("{args.words}")')
        return 0
    if args.cmd == 'licenses':
        import output_license
        print(output_license.readable_choices())
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
