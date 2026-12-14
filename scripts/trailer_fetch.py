#!/usr/bin/env python3
"""trailer_fetch.py - download verified CC0 / CC-BY recorded trailer SFX building blocks.

    python scripts/trailer_fetch.py --list
    python scripts/trailer_fetch.py --category all --dry-run
    python scripts/trailer_fetch.py --category hit --project <dir>

Enforces ALLOWED_HOSTS and CC0 / CC-BY licences; refuses unread or proprietary entries.
Downloaded WAVs go into <project>/sounds/sfx/trailer/ (or <skill>/libs/sfx/trailer/), never committed to git.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
MANIFEST_PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'sfx', 'trailer_sources.json')

ALLOWED_HOSTS = ('archive.org', 'github.com', 'raw.githubusercontent.com', 'huggingface.co', 'freesound.org')
ALLOWED_LICENCES = ('CC0-1.0', 'CC0', 'CC-BY-4.0', 'CC-BY-3.0', 'CC-BY')


def load_manifest(path=MANIFEST_PATH):
    with open(path, encoding='utf-8') as fh:
        data = json.load(fh)
    return data.get('sources') or []


def validate_entry(entry):
    """Return list of policy problems for a trailer source entry (empty = ok)."""
    probs = []
    lic = str(entry.get('licence') or '').strip()
    if lic not in ALLOWED_LICENCES:
        probs.append(f'{entry.get("id")}: licence {lic!r} is not CC0 or CC-BY')
    if not str(entry.get('credit') or '').strip():
        probs.append(f'{entry.get("id")}: missing attribution credit')
    url = str(entry.get('url') or '')
    host = (urllib.parse.urlparse(url).hostname or '').lower()
    if not any(host == h or host.endswith('.' + h) for h in ALLOWED_HOSTS):
        probs.append(f'{entry.get("id")}: host {host!r} not in ALLOWED_HOSTS')
    return probs


def target_dir(project=None):
    if project:
        return os.path.join(os.path.abspath(project), 'sounds', 'sfx', 'trailer')
    return os.path.join(ROOT, 'libs', 'sfx', 'trailer')


def fetch(category='all', project=None, dry_run=False):
    sources = load_manifest()
    if category != 'all':
        sources = [s for s in sources if s.get('category') == category]
    out_dir = target_dir(project)
    results = []
    for entry in sources:
        probs = validate_entry(entry)
        if probs:
            raise ValueError('; '.join(probs))
        dest = os.path.join(out_dir, entry['filename'])
        if dry_run:
            results.append({'id': entry['id'], 'dest': dest, 'licence': entry['licence'], 'status': 'dry-run'})
            continue
        os.makedirs(out_dir, exist_ok=True)
        if not os.path.isfile(dest):
            urllib.request.urlretrieve(entry['url'], dest)
        if entry.get('sha256'):
            h = hashlib.sha256(open(dest, 'rb').read()).hexdigest()
            if h.lower() != str(entry['sha256']).lower():
                os.remove(dest)
                raise ValueError(f'{entry["id"]}: sha256 mismatch ({h})')
        results.append({'id': entry['id'], 'dest': dest, 'licence': entry['licence'], 'credit': entry['credit'], 'status': 'ok'})
    if not dry_run and results:
        credits_path = os.path.join(out_dir, 'credits.json')
        with open(credits_path, 'w', encoding='utf-8') as fh:
            json.dump(results, fh, indent=2)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--category', default='all', choices=['all', 'braam', 'riser', 'whoosh', 'hit'])
    ap.add_argument('--project', default=None)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    if a.list:
        for s in load_manifest():
            print(f"{s['id']:28s} [{s['category']}/{s['role']}] {s['licence']} - {s['credit']}")
        return 0
    res = fetch(category=a.category, project=a.project, dry_run=a.dry_run)
    for r in res:
        print(f"[{r['status']}] {r['id']} -> {r['dest']} ({r['licence']})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
