# SPDX-License-Identifier: AGPL-3.0-or-later
"""output_license.py - the licence the delivered audio goes out under, and whether the sounds in it allow that.

The skill's code is AGPL-3.0-or-later; that says nothing about the music made with it, which belongs to the person who
made it. Until 2026-12-14 every delivered file was still tagged AGPL-3.0-or-later (presets/metadata/metadata.json). Now
the person chooses the output licence in the plan step from references/data/licenses/output_licenses.json, it is kept
in the project manifest (project.mgproj.json `output.license`), and the exporter writes it into the tags. Nothing is
chosen for them: an unset licence holds the render (project_manifest.license_problems).

The sounds a render uses have licences of their own (SoundFont banks, SFZ libraries, fetched libraries, recorded audio,
the head data a binaural render uses). sources() lists them for a score, conflicts() says where one does not sit with the
chosen output licence (a WARN, never a block: the person may have rights this file does not know about), and credits()
gives the credit lines the delivered audio carries.

    python scripts/output_license.py list                       # the choices, in plain words, with the recommendation
    python scripts/output_license.py check <project> [score]    # the sources of a score and how they sit with the licence

Not legal advice: it sorts recorded licence text, it does not read contracts.
"""
import argparse
import datetime as _dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'references', 'data', 'licenses')
CATALOG = os.path.join(DATA, 'output_licenses.json')
SOURCES = os.path.join(DATA, 'sources.json')
CREDITS = os.path.join(DATA, 'credits.json')
ROW = 'license.output'

_CACHE = {}


def _load(path):
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _CACHE:
        with open(path, encoding='utf-8') as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def catalog():
    return _load(CATALOG)


def ids():
    return [lic['id'] for lic in catalog()['licenses']]


def get(license_id):
    for lic in catalog()['licenses']:
        if lic['id'] == license_id:
            return lic
    return None


def recommended():
    return catalog()['recommended']


def readable_choices():
    """The choices as the plan step shows them: one line each, the recommendation first and marked."""
    cat = catalog()
    rec = cat['recommended']
    order = [rec] + [i for i in ids() if i != rec]
    lines = ['Output licence: under what terms the finished audio goes out (your code licence does not pass to your music).']
    for n, i in enumerate(order, 1):
        lic = get(i)
        mark = '  (recommended)' if i == rec else ''
        lines.append(f'{n}. {lic["short"]} [{i}]{mark}: {lic["plain"]} Best for {lic["best_for"]}.')
    lines.append(f'Why the recommendation: {cat.get("recommended_why", "")}')
    return '\n'.join(lines)


def tags(license_id, holder='', year=None):
    """{copyright, license, license_url} for the audio tags. With no licence chosen only a plain copyright line."""
    year = str(year or _dt.date.today().year)
    holder = str(holder or '').strip()
    lic = get(license_id) if license_id else None
    if lic is None:
        return dict(copyright=f'Copyright (C) {year} {holder}'.strip() if holder else '', license='', license_url='')
    text = lic['copyright'].replace('{year}', year).replace('{holder}', holder or 'the author')
    if lic.get('public_domain'):
        text = text.replace('{holder}', holder)
    return dict(copyright=text, license=lic['short'], license_url=lic.get('url') or '')


# ------------------------------------------------------------------------------------------------ what a score uses
def _classify(group, key):
    table = _load(SOURCES).get(group) or {}
    entry = table.get(key)
    if entry:
        return entry['class'], entry.get('why', '')
    return 'unread', 'not in references/data/licenses/sources.json'


def _library_class(cls):
    return (_load(SOURCES).get('library_class') or {}).get(cls, 'unread')


def _bank_source(key):
    try:
        import soundbank
        b = soundbank.catalog().get(key) or {}
    except Exception:
        b = {}
    lic = b.get('license') or {}
    cls, why = _classify('soundfont', key)
    return dict(kind='soundfont', id=key, name=b.get('label') or key, licence=lic.get('name', ''), url=lic.get('url', ''),
                cls=cls, why=why, credit=lic.get('attribution', '') if cls != 'free' else '')


def _sfz_source(lib):
    try:
        import presets
        e = presets.exact('sfzlib', lib) or {}
    except Exception:
        e = {}
    cls, why = _classify('sfz', lib)
    return dict(kind='sfz', id=lib, name=e.get('name') or lib, licence=str(e.get('licence') or ''),
                url=str(e.get('licence_url') or ''), cls=cls, why=why,
                credit=str(e.get('attribution') or '') if cls != 'free' else '')


def _track_sources(tr):
    """[source] one track plays through (a model or a sung part plays none)."""
    import presets
    raw = str((tr or {}).get('instrument', ''))
    low = raw.lower()
    if low.startswith('synth:') or low.startswith('model:'):
        return []
    try:
        cfg = presets.find_instrument(raw) or {}
    except Exception:
        cfg = {}
    if low.startswith(('audio:', 'voice:')):
        a = cfg.get('audio') or {}
        try:
            import library_catalog
            cls = _library_class(library_catalog.licence_class(a.get('licence')))
        except Exception:
            cls = 'unread'
        return [dict(kind='audio', id=raw[6:], name=raw[6:], licence=str(a.get('licence') or ''), url='', cls=cls,
                     why=f'recorded audio: "{a.get("licence") or "no licence stated"}"',
                     credit=str(a.get('source') or '') if cls != 'free' else '')]
    if low.startswith('hybrid:'):
        out = []
        for ly in cfg.get('layers') or []:
            if not isinstance(ly, dict):
                continue
            if ly.get('source') == 'sfz' and ly.get('library'):
                out.append(_sfz_source(str(ly['library'])))
            elif ly.get('source') == 'sf2':
                out.extend(_bank_for({'name': tr.get('name'), 'instrument': ly.get('instrument')}, None))
        return out
    try:
        import part_profile
        blk = part_profile._sfz_block(tr, cfg)
    except Exception:
        blk = None
    if blk and blk.get('library'):
        return [_sfz_source(str(blk['library']))]
    try:
        if presets.find_vocal(raw) and not cfg:
            return []                                   # the vocal engine sings it: no samples
    except Exception:
        pass
    return _bank_for(tr, cfg)


def _bank_for(tr, cfg):
    try:
        import soundbank
        return [_bank_source(soundbank.bank_key(tr, cfg))]
    except Exception as exc:
        return [dict(kind='soundfont', id='?', name='the SoundFont bank of ' + str((tr or {}).get('name') or '?'),
                     licence='', url='', cls='unread', why=f'could not tell which bank plays it ({exc})', credit='')]


def _hrtf_sources(score):
    """The head data a binaural or immersive deliverable uses, when the score asks for one."""
    try:
        import render_targets
        selected = render_targets.resolve(score).get('selected') or []
        renderers = {(render_targets.get(n) or {}).get('renderer') for n in selected}
    except Exception:
        return []
    if not renderers & {'binaural', 'spatial'}:
        return []
    try:
        import presets
        imm = (presets.mix().get('immersive') or {})
        if isinstance(score, dict) and score.get('mix_preset'):
            try:
                imm = presets.get('mix', score['mix_preset']).get('immersive') or imm
            except KeyError:
                pass
        dataset = str(((imm.get('hrtf') or {}).get('dataset')) or '')
    except Exception:
        dataset = ''
    # the same resolver the render uses (spatial_hrtf/head_sets.py): no name means SADIE II H11 when it is installed,
    # else FABIAN; "fabian" pins FABIAN; a SADIE II subject by name is SADIE II; any other set is the listener's own
    try:
        from spatial_hrtf import head_sets
        if head_sets.is_fallback(dataset):
            used = head_sets.FALLBACK
        elif head_sets.is_default(dataset):
            used = head_sets.PRIMARY if head_sets.primary_path() else head_sets.FALLBACK
        else:
            used = dataset
    except Exception:
        used = dataset or 'fabian'
    low = os.path.basename(str(used)).lower()
    if low.startswith('sadie'):
        key = 'sadie'
    elif low in ('fabian', 'bundled', ''):
        key = 'fabian'
    else:
        return [dict(kind='hrtf', id=low, name=f'head set "{used}"', licence='', url='', cls='unread',
                     why='a listener\'s own head set: its licence is not recorded here', credit='')]
    c = _load(CREDITS)['hrtf'][key]
    return [dict(kind='hrtf', id=key, name=c['name'], licence=c['licence'], url=c['url'], cls=_library_class(c['licence_class']),
                 why=f'{c["licence"]}: credit required', credit=c['credit'])]


def _fetched_sources(project_dir):
    p = os.path.join(str(project_dir or ''), 'libs', 'FETCHED.json')
    if not project_dir or not os.path.isfile(p):
        return []
    try:
        with open(p, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    items = data.values() if isinstance(data, dict) else data
    out = []
    for e in items:
        if not isinstance(e, dict):
            continue
        cls = _library_class(e.get('licence_class') or 'unread')
        out.append(dict(kind='library', id=str(e.get('id') or e.get('name') or '?'), name=str(e.get('name') or e.get('id') or '?'),
                        licence=str(e.get('licence') or e.get('license') or ''), url=str(e.get('licence_url') or ''),
                        cls=cls, why=f'fetched library, class {e.get("licence_class") or "unread"}',
                        credit=str(e.get('attribution') or '') if cls != 'free' else ''))
    return out


def sources(project_dir, score):
    """Every sample source the score's render uses, once each (kind, id, name, licence, url, cls, why, credit)."""
    if project_dir:
        try:
            import presets
            presets.add_project(project_dir)
        except Exception:
            pass
    seen, out = set(), []
    tracks = [t for t in ((score or {}).get('tracks') or []) if isinstance(t, dict)]
    found = []
    for tr in tracks:
        if tr.get('mute') is True:
            continue
        for s in _track_sources(tr):
            s.setdefault('tracks', [])
            found.append((s, tr.get('name') or tr.get('instrument')))
    for s, tname in found:
        k = (s['kind'], s['id'])
        if k not in seen:
            seen.add(k)
            out.append(dict(s, tracks=[tname]))
        else:
            for o in out:
                if (o['kind'], o['id']) == k and tname not in o['tracks']:
                    o['tracks'].append(tname)
    for s in _hrtf_sources(score) + _fetched_sources(project_dir):
        if (s['kind'], s['id']) not in seen:
            seen.add((s['kind'], s['id']))
            out.append(dict(s, tracks=[]))
    return out


# ------------------------------------------------------------------------------------------------ the verdicts
def conflicts(license_id, srcs):
    """[(status, text)] where a source does not sit with the output licence (WARN) or carries a duty (INFO)."""
    lic = get(license_id) if license_id else None
    if lic is None:
        return []
    out = []
    sells = not lic.get('noncommercial')                  # the owner, or anyone, may sell it
    for s in srcs:
        cls, who = s['cls'], f'{s["name"]} ({s["kind"]})'
        if cls == 'noncommercial' and sells:
            out.append(('WARN', f'{who} may not be used commercially, but {lic["short"]} lets the music be sold: '
                                'pick a non-commercial licence or replace the source'))
        elif cls == 'unread':
            out.append(('WARN', f'{who}: its licence was not read ({s["why"]}), so nobody has confirmed the music may go '
                                f'out under {lic["short"]}'))
        elif cls == 'share_alike' and license_id != 'cc_by_sa_4':
            out.append(('WARN', f'{who} has share-alike parts ({s["why"]}): music built on them may have to go out under '
                                f'CC BY-SA, not {lic["short"]}'))
        elif cls == 'sampling_plus':
            out.append(('INFO', f'{who} is CC Sampling Plus 1.0: the music may be sold, but not used to advertise or '
                                'promote anything; it is credited'))
        if cls in ('credit', 'sampling_plus', 'share_alike') and license_id == 'cc0_1':
            out.append(('INFO', f'{who} asks for credit: the music goes out as CC0, and the credit line still travels '
                                'in its tags'))
    return out


def credits(srcs):
    """The credit lines the delivered audio carries, one per source that asks for it."""
    out = []
    for s in srcs:
        line = str(s.get('credit') or '').strip()
        if s['cls'] != 'free' and line and line not in out:
            out.append(line)
    return out


def voice_releases(project_dir, score):
    """[(status, text)]: every recorded voice the score plays needs the speaker's or singer's agreement, written as the
    voice's `release` in direction/script.json (voice_script.RELEASES). A WARN, never a block: the person may hold a
    release this file does not know about."""
    tracks = [t for t in (score or {}).get('tracks') or []
              if isinstance(t, dict) and str(t.get('instrument', '')).lower().startswith('voice:')]
    if not tracks:
        return []
    try:
        import voice_script
        doc = voice_script.load(project_dir) or {}
    except Exception:
        voice_script, doc = None, {}
    by_track = {str(v.get('track')): (n, v) for n, v in (doc.get('voices') or {}).items() if isinstance(v, dict)}
    out = []
    for t in tracks:
        name, v = by_track.get(str(t.get('name')), (None, {}))
        if voice_script and voice_script.release_ok(v.get('release')):
            out.append(('INFO', f'{t["name"]} (voice): {v.get("talent") or name} - {v.get("release")}'))
        else:
            out.append(('WARN', f'{t["name"]} (voice): no release on file for whoever speaks or sings it; write it as the '
                                'voice\'s release in direction/script.json (own voice, signed release, synthetic voice, '
                                'public domain recording or licensed recording)'))
    return out


def gate_rows(project_dir, score):
    """license.output: whether a licence is chosen and how the sources sit with it (WARN at worst, never FAIL)."""
    if not project_dir:
        return [('INFO', ROW, 'no project folder: no output licence to check')]
    try:
        import project_manifest
        doc = project_manifest.read(project_dir) or {}
    except Exception:
        doc = {}
    lid = (doc.get('output') or {}).get('license')
    if not lid:
        return [('WARN', ROW, 'no output licence chosen yet: the person chooses it in the plan step')]
    lic = get(lid)
    try:
        found = sources(project_dir, score)
    except Exception as exc:
        return [('WARN', ROW, f'{lic["short"]}; could not list the sounds this render uses ({exc})')]
    rows = [(st, ROW, text) for st, text in conflicts(lid, found) + voice_releases(project_dir, score)]
    if not any(st == 'WARN' for st, _ in rows):
        rows.insert(0, ('PASS', ROW, f'{lic["short"]}; {len(found)} sound source(s), none in conflict'))
    return rows


# ------------------------------------------------------------------------------------------------ command line
def main(argv=None):
    ap = argparse.ArgumentParser(description='The output licence of the delivered audio')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    c = sub.add_parser('check')
    c.add_argument('project')
    c.add_argument('score', nargs='?')
    args = ap.parse_args(argv)
    if args.cmd == 'list':
        print(readable_choices())
        return 0
    pdir = os.path.abspath(args.project)
    score_path = args.score
    if not score_path:
        sd = os.path.join(pdir, 'scores')
        names = sorted(f for f in os.listdir(sd) if f.endswith('.json')) if os.path.isdir(sd) else []
        if not names:
            print('no score to check')
            return 1
        score_path = os.path.join(sd, names[0])
    with open(score_path, encoding='utf-8') as fh:
        score = json.load(fh)
    import project_manifest
    lid = project_manifest.license_of(pdir)
    print(f'output licence: {(get(lid) or {}).get("short", "not chosen yet")}')
    found = sources(pdir, score)
    for s in found:
        print(f'  {s["cls"]:<14} {s["kind"]:<9} {s["name"]}  ({s["licence"] or "no licence text"})')
    for st, text in conflicts(lid, found):
        print(f'  [{st}] {text}')
    for line in credits(found):
        print(f'  credit: {line}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
