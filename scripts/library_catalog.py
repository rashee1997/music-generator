#!/usr/bin/env python3
"""library_catalog.py - the researched index of free sample libraries an agent may adopt, with the licence that decides.

Every entry here comes from a machine-readable upstream index or a page that was fetched and read
(references/data/library_catalog.json records `source` per entry). Nothing is guessed: an entry whose licence
could not be read stays `verified: false` and `library_fetch.py` refuses it until someone reads the page.

    python scripts/library_catalog.py list [--commercial] [--family strings] [--format sfz]
    python scripts/library_catalog.py show vsco2_ce
    python scripts/library_catalog.py needs "strings, brass, timpani"
    python scripts/library_catalog.py refresh          # re-read the upstream sfzinstruments index

Licence classes and what each allows

  cc0 / pd        public domain: commercial use, modification, redistribution, no credit. The default choice.
  cc_by           commercial use with attribution; the credit line is in `attribution`.
  cc_by_sa        commercial use with attribution AND share-alike: a *derived sample bank* inherits the licence.
                  Music made with it is not a derivative of the samples, so rendering is unaffected; shipping a
                  converted SF2 bank is.
  sampling_plus   CC Sampling Plus 1.0: music may be made and sold, but the samples themselves may not be
                  redistributed for commercial use (so `music_ok`, not `bank_redistribute_ok`).
  mit / gpl       software-style licences: fine for use, GPL only matters if the samples themselves are shipped.

`commercial_ok` means "a cue rendered with this may be sold". `bank_redistribute_ok` means "a converted bank of
these samples may be shipped with software". They are different questions; the report prints both.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, '..', 'references', 'data', 'library_catalog.json')
CURATED = os.path.join(HERE, '..', 'references', 'data', 'library_curated.json')
UPSTREAM = 'https://raw.githubusercontent.com/sfzinstruments/sfzinstruments.github.io/master/data/sfz/instruments.yml'

LICENCES = {
    'cc0': dict(commercial_ok=True, bank_redistribute_ok=True, credit=False),
    'pd': dict(commercial_ok=True, bank_redistribute_ok=True, credit=False),
    'cc_by': dict(commercial_ok=True, bank_redistribute_ok=True, credit=True),
    'cc_by_sa': dict(commercial_ok=True, bank_redistribute_ok=True, credit=True, share_alike=True),
    'sampling_plus': dict(commercial_ok=True, bank_redistribute_ok=False, credit=True, music_only=True),
    'mit': dict(commercial_ok=True, bank_redistribute_ok=True, credit=True),
    'gpl': dict(commercial_ok=True, bank_redistribute_ok=True, credit=True, share_alike=True),
    'commercial': dict(commercial_ok=False, bank_redistribute_ok=False, credit=True),
    'unread': dict(commercial_ok=False, bank_redistribute_ok=False, credit=True),
}

# licence text -> class. Matching is on normalised text, longest key first.
_KEYS = [
    ('cc0', 'cc0'), ('public domain', 'pd'), ('public-domain', 'pd'),
    ('sampling plus', 'sampling_plus'), ('sampling+', 'sampling_plus'),
    ('by-sa', 'cc_by_sa'), ('by-sa', 'cc_by_sa'), ('share-alike', 'cc_by_sa'),
    ('by-nc', 'unread'), ('noncommercial', 'unread'), ('non-commercial', 'unread'),
    ('cc-by', 'cc_by'), ('cc by', 'cc_by'), ('attribution', 'cc_by'),
    ('mit', 'mit'), ('gpl', 'gpl'), ('commercial', 'commercial'), ('freemium', 'commercial'),
]


def licence_class(text):
    t = str(text or '').lower().replace('_', '-').replace(' ', ' ')
    if any(w in t for w in ('by-nc', 'noncommercial', 'non-commercial')):
        return 'unread'                       # excluded from the default list, and said why
    for needle, cls in _KEYS:
        if needle in t:
            return cls
    return 'unread'


def rules(cls):
    return dict(LICENCES[cls], licence_class=cls)


def load(path=CATALOG):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def families_of(text):
    t = str(text).lower()
    out = []
    for fam, words in (
        ('strings', ('violin', 'viola', 'cello', 'celli', 'bass', 'strings', 'quartet', 'ensemble')),
        ('brass', ('trumpet', 'trombone', 'horn', 'tuba', 'brass', 'cornet', 'flugel')),
        ('woodwinds', ('flute', 'clarinet', 'oboe', 'bassoon', 'sax', 'recorder', 'piccolo', 'wind')),
        ('percussion', ('drum', 'percussion', 'timpani', 'cymbal', 'gong', 'taiko', 'snare', 'kick', 'tom')),
        ('mallets', ('marimba', 'xylophone', 'vibraphone', 'glockenspiel', 'celesta', 'mallet', 'kalimba', 'hang')),
        ('keys', ('piano', 'organ', 'harpsichord', 'rhodes', 'keyboard', 'clavinet', 'accordion')),
        ('guitar', ('guitar', 'bass guitar', 'ukulele', 'banjo', 'mandolin', 'sitar')),
        ('voice', ('choir', 'vocal', 'voice', 'chant')),
        ('strings_plucked', ('harp', 'lute', 'kora', 'guzheng', 'zither')),
        ('folk', ('folk', 'world', 'ethnic', 'bagpipe', 'flute', 'whistle')),
    ):
        if any(w in t for w in words):
            out.append(fam)
    return out or ['misc']


def _entry_from_upstream(group, item):
    lic = item.get('license') or ''
    cls = licence_class(lic)
    if cls == 'unread' and 'sampling plus' in lic.lower():
        cls = 'sampling_plus'
    dls = []
    for d in item.get('downloads') or []:
        if d.get('url'):
            dls.append(dict(url=d['url'], format=str(d.get('format') or '').lower(), size=d.get('size') or ''))
    return dict(id=_slug(item.get('name', '')),
                name=item.get('name', ''),
                author=item.get('author', ''),
                category=group,
                licence=lic or 'unread',
                licence_text=lic or 'unread',
                **rules(cls),
                attribution=item.get('author', ''),
                homepage=item.get('url') or '',
                version=str(item.get('version') or ''),
                size=item.get('download_size') or '',
                description=' '.join(str(item.get('short_description') or '').split())[:400],
                families=families_of((item.get('name') or '') + ' ' + (item.get('short_description') or '')),
                downloads=dls,
                verified=cls != 'unread',
                source='sfzinstruments.github.io instruments.yml')


def _slug(s):
    out = ''.join(c if c.isalnum() else '_' for c in str(s).lower())
    while '__' in out:
        out = out.replace('__', '_')
    return out.strip('_') or 'library'


def curated(path=CURATED):
    """{id: entry} of entries whose licence was read at the primary source (references/data/library_curated.json)."""
    with open(path, encoding='utf-8') as fh:
        return {e['id']: e for e in json.load(fh).get('libraries', [])}


def _normalise(e):
    """Fill the licence-derived flags from `licence_class`; an unread licence is never free to use."""
    cls = e.get('licence_class') or licence_class(e.get('licence'))
    e['licence_class'] = cls
    for k, v in rules(cls).items():
        if k not in e:
            e[k] = v
    if cls == 'unread':
        e['commercial_ok'] = False
        e['bank_redistribute_ok'] = False
        e['verified'] = False
    return e


def merge(rows, curated_entries, excluded=None):
    """Curated entries win. An upstream row whose homepage/repo a curated entry already covers is dropped, so a
    library cannot appear twice under two ids with two licence claims."""
    covered = set()
    for e in curated_entries:
        for k in ('homepage', 'repo'):
            if e.get(k):
                covered.add(_host_path(e[k]))
    out, seen = [], set()
    for e in curated_entries:
        out.append(_normalise(dict(e)))
        seen.add(e['id'])
    for e in rows:
        if e['id'] in seen:
            continue
        if any(_host_path(e.get(k) or '') == c for k in ('homepage', 'url') for c in covered):
            continue
        out.append(_normalise(e))
    out.sort(key=lambda r: (r['licence_class'] not in ('cc0', 'pd'), r.get('category', ''), r['name']))
    doc_out = dict(_what=_WHAT, provenance=_PROV, updated=_today(), count=len(out), libraries=out)
    if excluded:
        doc_out['excluded_noncommercial'] = excluded
    return doc_out


def _host_path(url):
    """A comparable form of a URL: host + path, no scheme, no .git, no trailing slash."""
    u = str(url or '').lower().split('://')[-1].rstrip('/')
    if u.endswith('.git'):
        u = u[:-4]
    return u


def refresh(path=CATALOG, upstream=UPSTREAM):
    """Re-read the upstream index, merge the curated entries, and write the catalog."""
    try:
        import urllib.request
        docs = yaml_load(urllib.request.urlopen(upstream, timeout=60).read())
    except Exception as exc:                                  # noqa: BLE001 - a refresh that cannot run reports why
        return None, f'could not refresh from {upstream}: {exc}'
    rows = []
    for group in docs:
        for item in group.get('instruments') or []:
            rows.append(_entry_from_upstream(group.get('name', ''), item))
    old = load(path) if os.path.exists(path) else {}
    doc_out = merge(rows, list(curated().values()), excluded=old.get('excluded_noncommercial'))
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(doc_out, fh, indent=2)
        fh.write('\n')
    return doc_out, f'{len(doc_out["libraries"])} entries'


def rebuild(path=CATALOG):
    """Merge the curated entries into the catalog that is already on disk, without the network."""
    old = load(path)
    curated_ids = set(curated())
    doc_out = merge([e for e in old.get('libraries', []) if e['id'] not in curated_ids],
                    list(curated().values()), excluded=old.get('excluded_noncommercial'))
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(doc_out, fh, indent=2)
        fh.write('\n')
    return doc_out, f'{len(doc_out["libraries"])} entries'


def yaml_load(raw):
    import yaml
    return yaml.safe_load(raw)


def _today():
    import datetime
    return datetime.date.today().isoformat()


_WHAT = ("Free sample libraries an agent may adopt, with the licence that decides whether a cue may be sold and "
         "whether a converted bank may be shipped. Read by scripts/library_catalog.py and scripts/library_fetch.py; "
         "refresh re-reads the upstream index, curated entries keep their parts and notes.")
_PROV = ("Generated from the sfzinstruments.github.io instruments.yml index (machine-readable, licence per entry) "
         "plus curated entries whose pages were fetched and read: VSCO 2 CE and VCSL (github license CC0-1.0), "
         "Sonatina (peastman/sso README, CC Sampling Plus 1.0), No Budget Orchestra (ssj71 repo), Meta Open Sound "
         "(facebookincubator, CC0-1.0 / CC BY 4.0). A licence in `unread` is NOT free to use until someone reads "
         "the page; non-commercial entries are kept only to say why they are excluded.")


def search(doc, family=None, commercial=False, fmt=None, category=None):
    out = []
    for e in doc['libraries']:
        if commercial and not e.get('commercial_ok'):
            continue
        if family and family not in (e.get('families') or []):
            continue
        if category and category.lower() not in str(e.get('category', '')).lower():
            continue
        if fmt and not any(fmt in (d.get('format') or '') for d in e.get('downloads') or []):
            continue
        out.append(e)
    return out


def _size_mb(text):
    """A rough MB from a size string ('2.3 GB', '961 MB', '4+ GB', '~1 GB'). 0 when unread."""
    import re as _re
    m = _re.search(r'([\d.]+)\s*\+?\s*(TB|GB|MB)', str(text or ''), _re.I)
    if not m:
        return 0.0
    v, unit = float(m.group(1)), m.group(2).upper()
    return v * {'MB': 1.0, 'GB': 1024.0, 'TB': 1048576.0}[unit]


def needs(doc, wanted, commercial=True):
    """{word: [candidates]} ordered by (names the instrument, CC0, free to use, smallest, name).

    A word that *is* in the library's name or description outranks a library that merely belongs to the same family, so
    asking for 'cello' does not return a room full of basses first.
    """
    words = [w.strip().lower() for w in (wanted.split(',') if isinstance(wanted, str) else wanted) if w.strip()]
    out = {}
    for w in words:
        fam = next((f for f in families_of(w) if f != 'misc'), None)
        scored = []
        for e in search(doc, commercial=commercial):
            hay = (e['name'] + ' ' + e['description'] + ' ' + ' '.join(e.get('aliases') or [])).lower()
            # a curated entry says inside its parts what instruments it holds, so 'timpani' finds VSCO's percussion part
            for pid, p in (e.get('parts') or {}).items():
                hay += ' ' + pid + ' ' + str(p.get('what', '')).lower()
            named = 1 if w in hay else 0
            famhit = 1 if (fam and fam in (e.get('families') or [])) else 0
            if not (named or famhit):
                continue
            scored.append(((0 if named else 1), (0 if e['licence_class'] in ('cc0', 'pd') else 1),
                           0 if e.get('commercial_ok') else 1, _size_mb(e.get('size')), e['name'], e))
        scored.sort(key=lambda t: t[:-1])
        out[w] = [t[-1] for t in scored]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('list')
    p.add_argument('--commercial', action='store_true')
    p.add_argument('--family')
    p.add_argument('--format')
    p.add_argument('--category')
    p.add_argument('--json', action='store_true')
    s = sub.add_parser('show')
    s.add_argument('id')
    n = sub.add_parser('needs')
    n.add_argument('wanted')
    n.add_argument('--include-restricted', action='store_true')
    r = sub.add_parser('refresh')
    r.add_argument('--dry-run', action='store_true')
    sub.add_parser('rebuild')
    a = ap.parse_args(argv)
    doc = load()
    if a.cmd == 'list':
        rows = search(doc, a.family, a.commercial, a.format, a.category)
        if a.json:
            print(json.dumps(rows, indent=2))
            return 0
        print(f'{len(rows)} of {doc["count"]} libraries'
              + (' (commercial use allowed)' if a.commercial else ''))
        for e in rows:
            print(f"  {e['id']:34s} {e['licence_class']:14s} {e.get('size') or '-':>10s}  {e['name']}  [{e['category']}]")
            if e['licence_class'] == 'unread':
                print(f"      not free to use until read: {e['licence']}")
        return 0
    if a.cmd == 'show':
        e = next((x for x in doc['libraries'] if x['id'] == a.id), None)
        if not e:
            print(f'unknown id "{a.id}"; try list --commercial', file=sys.stderr)
            return 2
        print(json.dumps(e, indent=2))
        return 0
    if a.cmd == 'needs':
        res = needs(doc, a.wanted, commercial=not a.include_restricted)
        for w, cands in res.items():
            print(f'{w}: {len(cands)} candidate(s)')
            for e in cands[:6]:
                print(f"  {e['id']:34s} {e['licence_class']:12s} {e.get('size') or '-':>9s}  {e.get('description') or e['name']}"[:150])
        return 0
    if a.cmd == 'refresh':
        if a.dry_run:
            print('would re-read', UPSTREAM)
            return 0
        got, msg = refresh()
        if got is None:
            print(msg, file=sys.stderr)
            return 1
        print(msg)
        return 0
    if a.cmd == 'rebuild':
        _doc, msg = rebuild()
        print(msg)
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
