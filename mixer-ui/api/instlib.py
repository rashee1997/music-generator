"""instlib.py - the Browser's Instruments tab: every instrument a part can play, and the free libraries a project can add.

    catalog(pid)          the project's instrument presets (modelled, hybrid), the SFZ patches of the libraries it has,
                          and the free library catalog (references/data/library_catalog.json) with licence, size,
                          parts and whether each is in the project already
    fetch(pid, body)      {id, parts?, licence_read: true}: a background job that downloads the library (or only the
                          parts named) into <project>/libs/sfz/<id>/ with scripts/library_fetch.py, then scans it with
                          scripts/library_ingest.py so its patches become playable as `sfz:<id>/<patch>`

A library is fetched only when the catalog has read its licence (`verified`), the licence allows music to be sold
(`commercial_ok`), it can be downloaded without a person at a web page (`fetchable`), and the page says the person read
the licence (`licence_read`). Samples stay in the project and never go into git (library_fetch.py, AGENTS.md).
"""
import json
import os
import subprocess
import sys
import threading
import time
import uuid

from common import ENGINE_LOCK, ROOT, SCRIPTS, _load_json
from projects import project_dir

MAX_PATCHES = 400            # per library, so one huge bank cannot make the list slow


def _catalog_doc():
    import library_catalog
    return library_catalog.load()


def _curated_ids():
    import library_catalog
    try:
        return set(library_catalog.curated())
    except Exception:                                          # noqa: BLE001 - no curated file: nothing read by hand
        return set()


def _verified(entry, curated_ids):
    """The licence was read: an upstream row marked verified, or a curated entry (read at the primary source)."""
    return entry.get('verified') is True or (entry.get('verified') is None and entry.get('id') in curated_ids)


def _fetched_ids(pdir):
    doc = _load_json(os.path.join(pdir, 'libs', 'FETCHED.json'), {}) or {}
    out = {}
    for row in doc.get('libraries') or []:
        if isinstance(row, dict) and row.get('id'):
            out.setdefault(row['id'], set()).update(row.get('parts') or [])
    lock = _load_json(os.path.join(pdir, 'libs', 'sfz', 'lock.json'), {}) or {}
    for lid, rec in (lock.get('libs') or {}).items():
        if isinstance(rec, dict):
            out.setdefault(lid, set()).update(p for p in (rec.get('parts') or {}) if p != 'core')
    return out


def _summary(p):
    for k in ('summary', 'character', 'description', 'label'):
        if isinstance(p.get(k), str) and p[k].strip():
            return p[k].strip().split('. ')[0][:140]
    return ''


def _plays(sfz):
    """True when an .sfz patch is on disk and its first sample is too (a library fetched in parts keeps every patch
    but only the samples of the parts that came)."""
    if not sfz:
        return False
    import sfz_libs
    samples, _missing = sfz_libs.sfz_samples(sfz)
    return bool(samples) and os.path.exists(samples[0])


def _patches(name, e, entry=None, limit=MAX_PATCHES):
    """[{value, label, family}] a part can be set to, from what library_ingest wrote (`patches`) or the hand-written
    `instruments` map of a shipped library preset. With the library's folder (`entry`), an instrument of the map is
    listed only when its default patch and its samples are on disk: a library fetched in parts holds only some."""
    out, seen = [], set()
    sfz_files = None
    if entry and e.get('instruments'):
        sfz_files = {f[:-4].lower(): os.path.join(d, f) for d, _s, files in os.walk(entry) for f in files if f.lower().endswith('.sfz')}
    for fam, rows in sorted((e.get('patches') or {}).items()):
        for r in rows or []:
            patch = r.get('patch') if isinstance(r, dict) else r
            if not isinstance(patch, str) or patch in seen:
                continue
            seen.add(patch)
            label = os.path.splitext(os.path.basename(patch))[0]
            out.append(dict(value=f'sfz:{name}/{patch}', label=label, family=fam))
            if len(out) >= limit:
                return out
    if entry and not out and not e.get('instruments'):
        for d, dirs, files in sorted(os.walk(entry)):
            dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
            for f in sorted(files):
                if f.lower().endswith('.sfz'):
                    rel = os.path.relpath(os.path.join(d, f), entry).replace(os.sep, '/')
                    out.append(dict(value=f'sfz:{name}/{rel}', label=f[:-4], family=rel.split('/')[0] if '/' in rel else ''))
                    if len(out) >= limit:
                        return out
    for iname, inst in sorted((e.get('instruments') or {}).items()):
        if iname in seen:
            continue
        arts = inst.get('articulations') or {}
        default = arts.get(inst.get('default')) or next(iter(arts.values()), '')
        if sfz_files is not None and not _plays(sfz_files.get(os.path.basename(str(default)).lower().removesuffix('.sfz'))):
            continue
        seen.add(iname)
        out.append(dict(value=iname, label=iname, family=inst.get('family') or '', sfz=dict(library=name, instrument=iname)))
        if len(out) >= limit:
            break
    return out


def _shipped(lid):
    """The shipped sfzlib preset of a catalog library that sfz_libs.py fetches itself (git, in parts), or None.

    VSCO 2 CE and SSO keep their playable .sfz patches on another branch than the one the catalog names; the shipped
    preset knows that branch and the instrument map the player reads, so these two are fetched the player's way."""
    import sfz_libs
    e = sfz_libs.registry().get(lid)
    if e and e.get('type') == 'library' and (e.get('source') or {}).get('kind') == 'git' and e.get('parts'):
        return e
    return None


def _part_rows(entry):
    shipped = _shipped(entry.get('id'))
    if shipped:
        return [dict(id=k, what=str(v.get('what') or '')[:140], size=f"{v['size_mb']} MB" if v.get('size_mb') else '')
                for k, v in shipped['parts'].items() if k != 'core' and isinstance(v, dict)]
    parts = entry.get('parts') or {}
    return [dict(id=k, what=str(v.get('what') or '')[:140], size=v.get('size') or '') for k, v in parts.items()
            if isinstance(v, dict)]


def catalog(pid):
    pdir = project_dir(pid)
    import presets
    import sfz_libs
    import library_fetch
    with ENGINE_LOCK:
        presets.reset_projects()
        presets.add_project(pdir)
        try:
            src = os.path.abspath(pdir) + os.sep
            items = []
            for kind, prefix, label in (('instruments', '', 'Modelled'), ('hybrids', 'hybrid:', 'Hybrid')):
                for name, p in sorted(presets.load(kind).items()):
                    if not isinstance(p, dict) or name.startswith('_'):
                        continue
                    sampled = kind == 'instruments' and not p.get('engine') and not p.get('voices')
                    items.append(dict(kind=kind, group=label if not sampled else 'Sampled', name=name,
                                      value=prefix + name, summary=_summary(p),
                                      origin='project' if os.path.abspath(str(p.get('_source') or '')).startswith(src) else 'shipped'))
            libs_installed = []
            for name, e in sorted(sfz_libs.registry().items()):
                if e.get('type') != 'library':
                    continue
                ent = sfz_libs.resolve_entry_dir(name, e, pdir) if e.get('entry') else None
                if not (ent and os.path.isdir(ent)):
                    continue
                libs_installed.append(dict(name=name, licence=e.get('licence') or '', attribution=e.get('attribution') or '',
                                           patches=_patches(name, e, ent)))
        finally:
            presets.reset_projects()
    have = _fetched_ids(pdir)
    installed_names = {lb['name'] for lb in libs_installed}
    libraries = []
    read_here = _curated_ids()
    for e in _catalog_doc().get('libraries') or []:
        lid = e.get('id')
        if not lid:
            continue
        on_disk = os.path.isdir(os.path.join(pdir, 'libs', 'sfz', lid))
        libraries.append(dict(
            id=lid, name=e.get('name') or lid, author=e.get('author') or '', description=str(e.get('description') or '')[:200],
            licence=e.get('licence') or '', licence_class=e.get('licence_class') or 'unread',
            licence_url=e.get('licence_url') or '', homepage=e.get('homepage') or '',
            commercial_ok=bool(e.get('commercial_ok')), credit=bool(e.get('credit')), attribution=e.get('attribution') or '',
            bank_redistribute_ok=bool(e.get('bank_redistribute_ok')),
            size=e.get('size') or '', size_gb=library_fetch._size_gb(e), families=e.get('families') or [],
            verified=_verified(e, read_here),
            fetchable=bool(_shipped(lid)) or library_fetch.fetchable(e), parts=_part_rows(e),
            installed=lid in installed_names or on_disk or lid in have, fetched_parts=sorted(have.get(lid, ())),
            playable=lid in installed_names,
        ))
    return dict(presets=items, installed=libs_installed, libraries=libraries)


def _problems(entry, parts, body):
    out = []
    if entry.get('licence_class') in (None, 'unread', 'commercial'):
        out.append(f"{entry['id']}: its licence is not one this project can use for paid music "
                   f"({entry.get('licence') or 'unread'}); read {entry.get('homepage') or 'its page'} first")
    elif not entry.get('commercial_ok'):
        out.append(f"{entry['id']}: its licence does not allow selling music made with it")
    if not _verified(entry, _curated_ids()):
        out.append(f"{entry['id']}: the catalog has not read its licence page yet")
    import library_fetch
    if not (_shipped(entry['id']) or library_fetch.fetchable(entry)):
        page = entry.get('manual') or entry.get('homepage') or 'its page'
        out.append(f"{entry['id']}: it can only be downloaded by hand from {page}")
    known = {r['id'] for r in _part_rows(entry)}
    bad = [p for p in parts if p not in known]
    if bad:
        out.append(f"{entry['id']}: no part named {', '.join(bad)} (parts: {', '.join(sorted(known)) or 'none'})")
    if body.get('licence_read') is not True:
        out.append('open the licence and confirm you read it before the download')
    return out


def fetch(pid, body):
    pdir = project_dir(pid)
    lid = str(body.get('id') or '').strip()
    entry = next((e for e in _catalog_doc().get('libraries') or [] if e.get('id') == lid), None)
    if entry is None:
        raise KeyError(f'no library {lid!r} in the catalog')
    parts = [str(p) for p in (body.get('parts') or []) if str(p).strip()]
    bad = _problems(entry, parts, body)
    if bad:
        raise ValueError('; '.join(bad))
    for jid, j in JOBS_RUNNING.items():
        if j.get('kind') == 'library' and j.get('library') == lid and j.get('path') == pdir and j.get('state') == 'running':
            return j
    if _shipped(lid):
        cmd = [sys.executable, os.path.join(SCRIPTS, 'sfz_libs.py'), 'get', lid, '--project', pdir, '--yes']
        if parts:
            cmd += ['--part', ','.join(parts)]
    else:
        cmd = [sys.executable, os.path.join(SCRIPTS, 'library_fetch.py'), lid, '--project', pdir]
        if parts:
            cmd += ['--parts', ','.join(parts)]
    import jobs
    job_id = uuid.uuid4().hex[:10]
    job = dict(id=job_id, project=os.path.basename(pdir), path=pdir, cmd=cmd, kind='library', library=lid, parts=parts,
               state='running', returncode=None, log=[], started=time.time())
    jobs.JOBS[job_id] = job
    JOBS_RUNNING[job_id] = job
    threading.Thread(target=_run, args=(job, entry, pdir), daemon=True).start()
    return job


JOBS_RUNNING = {}


def _stream(job, cmd):
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    job['pid'] = p.pid
    for line in p.stdout:
        job['log'].append(line.rstrip('\n'))
        if len(job['log']) > 4000:
            del job['log'][:1000]
    return p.wait()


def _run(job, entry, pdir):
    try:
        job['log'].append(f"[ui] downloading {entry.get('name')} ({entry.get('licence')})")
        rc = _stream(job, job['cmd'])
        dest = os.path.join(pdir, 'libs', 'sfz', entry['id'])
        if rc == 0 and _shipped(entry['id']):
            pass                                               # the shipped preset already maps its patches
        elif rc == 0 and os.path.isdir(dest):
            job['log'].append('[ui] scanning the library for playable patches')
            ingest = [sys.executable, os.path.join(SCRIPTS, 'library_ingest.py'), dest, '--name', entry['id'],
                      '--licence', str(entry.get('licence') or ''), '--licence-read', '--project', pdir]
            for flag, key in (('--homepage', 'homepage'), ('--licence-url', 'licence_url'), ('--attribution', 'attribution')):
                if entry.get(key):
                    ingest += [flag, str(entry[key])]
            rc = _stream(job, ingest)
        elif rc == 0:
            rc = 1
            job['log'].append('[ui] nothing arrived in the project (the library may be a manual download)')
        job['returncode'] = rc
        job['state'] = 'done' if rc == 0 else 'failed'
    except Exception as exc:                                   # noqa: BLE001 - the page shows the reason
        job['log'].append(f'[ui] could not run: {exc}')
        job['returncode'] = 1
        job['state'] = 'failed'
    finally:
        JOBS_RUNNING.pop(job['id'], None)
