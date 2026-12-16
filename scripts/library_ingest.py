#!/usr/bin/env python3
"""library_ingest.py - adopt ANY CC0 / permissive sample library (SSO, VSCO, VCSL, Iowa, Freepats, or a folder you downloaded) without code changes.

The engine already plays three kinds of source:
  SFZ  -> scripts/sfz_py.py / sfizz_render (scripts/sfz_render.py)
  SF2  -> scripts/render_natural.py via tinysoundfont (scripts/soundbank.py)
  WAV  -> scripts/soundbank_build.py

What was missing was the front door: given a folder on disk, say what is in it, what it can play (velocity layers,
articulations, round-robin, release, legato, mic sets), how it maps to families, and what preset / spec files to write so
the pipeline can use it. This tool does that. It never downloads, never executes samples, and refuses an unlicensed source.

    python scripts/library_ingest.py <folder> --name vsco2 --licence "CC0 1.0" --licence-read --project <dir>
    python scripts/library_ingest.py <folder> --name sso --licence "CC Sampling Plus 1.0" --licence-read --project <dir>
    python scripts/library_ingest.py <folder> --name mylib --licence "CC0 1.0" --licence-read --scan-only

Outputs (into --project, or stdout with --scan-only):
  presets/sfzlib/<name>.json   sfzlib library preset (SFZ libraries) — validates via scripts/sfz_libs.py registry
  presets/soundbank/<name>_spec.json  a soundbank_build.py spec draft for SF2/WAV libraries (edit program numbers)
  reports/library_<name>.json  the scan: format, patches/zones, velocity/articulation/RR/release/legato/mic inventory,
                               family mapping, and the engine path each part should take (sfz_py | sf2 | synth fallback)

Licence rule (AGENTS.md): a source with no read licence is refused. `licence` must name the licence and `--licence-read`
means you opened the licence file / page and read it. Libraries stay in the project (libs/), never committed as samples.

Filename / SFZ heuristics are starting values, declared as such in the report. They widen; they never guess a licence.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ART_WORDS = {
    'sustain': 'sustain', 'sus': 'sustain', 'legato': 'legato', 'leg': 'legato',
    'staccato': 'staccato', 'stac': 'staccato', 'spiccato': 'spiccato', 'marcato': 'marcato',
    'pizzicato': 'pizzicato', 'pizz': 'pizzicato', 'tremolo': 'tremolo', 'trem': 'tremolo',
    'collegno': 'col_legno', 'sul': 'sustain', 'harmonic': 'harmonic', 'release': 'release',
    'keyoff': 'release', 'key_off': 'release', 'rr': 'round_robin',
}
VEL_WORDS = {'pp': (1, 48), 'piano': (1, 48), 'mp': (30, 80), 'mf': (49, 90), 'f': (80, 127),
             'forte': (80, 127), 'ff': (100, 127), 'ppp': (1, 32), 'fff': (110, 127)}
NOTE_RE = re.compile(r'\b([A-Ga-g])(#|b)?(-?\d{1,2})\b')
VEL_NUM_RE = re.compile(r'(?:vel|velocity|v)[ _-]?(\d{1,3})\b', re.I)

FAMILY_HINTS = [
    ('bowed', ('violin', 'viola', 'cello', 'cello', 'bass', 'strings', 'string')),
    ('blown_brass', ('horn', 'trumpet', 'trombone', 'tuba', 'brass')),
    ('blown_reed', ('clarinet', 'oboe', 'bassoon', 'sax', 'reed')),
    ('struck_membrane', ('timpani', 'drum', 'taiko', 'snare', 'kick')),
    ('struck_pitched', ('marimba', 'xylophone', 'celesta', 'piano', 'harp', 'mallet')),
    ('plucked', ('harp', 'guitar', 'pizz', 'pluck', 'banjo', 'mandolin', 'ukulele', 'lute', 'dulcimer', 'zither')),
    ('voice', ('choir', 'vocal', 'voice')),
    ('keys', ('piano', 'key', 'organ', 'harpsichord')),
]


def family_of(text):
    t = str(text).lower()
    for fam, words in FAMILY_HINTS:
        if any(w in t for w in words):
            return fam
    return 'synth'


def parse_filename(path):
    """Best-effort (pitch, vel_range, articulation, rr_index) from a sample filename. All starting values."""
    stem = os.path.splitext(os.path.basename(path))[0]
    low = stem.lower()
    pitch = None
    m = NOTE_RE.search(stem)
    if m:
        base = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}[m.group(1).lower()]
        acc = 1 if m.group(2) == '#' else (-1 if m.group(2) == 'b' else 0)
        pitch = (int(m.group(3)) + 1) * 12 + base + acc
    vel = None
    vm = VEL_NUM_RE.search(stem)
    if vm:
        v = int(vm.group(1))
        vel = (max(1, v - 16), min(127, v + 16)) if v <= 127 else None
    else:
        for w, rng in VEL_WORDS.items():
            if re.search(r'\b' + w + r'\b', low):
                vel = list(rng)
                break
    art = None
    for w, a in ART_WORDS.items():
        if w in low:
            art = a
            break
    return dict(file=stem, pitch=pitch, vel=vel, art=art)


def scan_wav_folder(root):
    rows = []
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if f.lower().endswith(('.wav', '.aif', '.aiff')):
                rows.append(parse_filename(os.path.join(dirpath, f)))
    return rows


def scan_sfz_folder(root):
    import sfz_py
    out = []
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if f.lower().endswith('.sfz'):
                p = os.path.join(dirpath, f)
                try:
                    patch = sfz_py.parse_patch(p)
                    regions = getattr(patch, 'regions', []) or []
                    info = dict(sfz=os.path.relpath(p, root), regions=len(regions),
                                vel_layers=len({(r.get('lovel', 0), r.get('hivel', 127)) for r in regions}),
                                has_release=any('release' == str(r.get('trigger', '')).lower() for r in regions),
                                has_keyswitch=bool(getattr(patch, 'keyswitches', None) or getattr(patch, 'sw_last', None)),
                                has_sequenced=any('seq_length' in r or 'seq_position' in r for r in regions),
                                samples=[str(r.get('sample', ''))[:60] for r in regions[:5]])
                    if regions:
                        keys = [r.get('key', r.get('lokey', 60)) for r in regions if isinstance(r.get('key', r.get('lokey')), int)]
                        if keys:
                            info['range'] = [min(keys), max(keys)]
                except Exception as e:  # noqa: BLE001 - a scan must not crash on one bad patch
                    info = dict(sfz=os.path.relpath(p, root), error=str(e)[:120])
                # the family is read from the patch path AND the library folder: 'ganjo/ganjo.sfz' names no instrument,
                # but the repository it sits in does
                info['family'] = family_of(os.path.relpath(p, root) + ' ' + os.path.basename(root.rstrip(os.sep)))
                out.append(info)
    return out


def entry_root(root, patches):
    """The folder a project sfzlib preset should name as `entry`, so a patch path resolves. sfz_libs resolves a patch
    as <libs>/<name>/<entry>/<patch>: for a repo whose SFZs sit under one top directory, entry is that directory."""
    dirs = {str(p['sfz']).split('/')[0] for p in patches if p.get('sfz') and '/' in str(p['sfz'])}
    top = {f for f in os.listdir(root) if os.path.isdir(os.path.join(root, f))} if os.path.isdir(root) else set()
    if len(dirs) == 1 and dirs & top:
        return dirs.pop()
    return '.'


def patches_index(patches, entry='.'):
    """{family: [ {patch, articulations, vel_layers, keyswitch, release, rr} ]} - the menu an agent picks a patch from.

    `patch` is relative to the container sfz_libs calls the entry folder, because that is what a preset's `sfz.patch`
    resolves against; the scan path is relative to the library root, so the entry prefix is removed here.
    """
    out = defaultdict(list)
    pref = '' if entry in ('', '.') else str(entry).strip('/') + '/'
    for p in patches:
        if p.get('error'):
            continue
        arts = sorted({w for w in ART_WORDS if w in str(p.get('sfz', '')).lower()})
        rel = str(p['sfz'])
        if pref and rel.startswith(pref):
            rel = rel[len(pref):]
        out[p.get('family') or 'synth'].append(dict(patch=rel, articulations=arts,
                                                    vel_layers=p.get('vel_layers'), keyswitch=bool(p.get('has_keyswitch')),
                                                    release=bool(p.get('has_release')), rr=bool(p.get('has_sequenced')),
                                                    range=p.get('range')))
    for fam in out:
        out[fam].sort(key=lambda r: (0 if 'sustain' in str(r['articulations']) else 1, -(r.get('vel_layers') or 0), r['patch']))
    return dict(out)


def scan_sf2_folder(root):
    import sf2_read
    out = []
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if f.lower().endswith('.sf2'):
                p = os.path.join(dirpath, f)
                try:
                    reg = sf2_read.read(p)
                    out.append(dict(sf2=os.path.relpath(p, root), programs=len(reg),
                                    layers=[v.get('layers') for v in list(reg.values())[:10]]))
                except Exception as e:  # noqa: BLE001
                    out.append(dict(sf2=os.path.relpath(p, root), error=str(e)[:120]))
    return out


def probe(library, patch, project=None, notes=(48, 60, 72), sr=44100):
    """Play three notes through the real render path and report what came back.

    It resolves the patch exactly as a score would (`sfz_libs.find_patch` through the project's sfzlib preset), so a
    probe that passes is a library the pipeline can render now; one that fails names what is wrong. Nothing is written
    to disk. Returns {ok, peak_dbfs, rms_by_note, patch, error}.
    """
    import numpy as np
    try:
        import presets as _presets
        import sfz_py
        if project:
            _presets.add_project(project)
    except Exception as exc:                                  # noqa: BLE001
        return dict(ok=False, error=f'render path unavailable: {exc}')
    ev, offs = [], []
    for i, pitch in enumerate(notes):
        t = i * 0.6
        ev.append(dict(t=t, p=pitch, v=100, dur=0.5, art='sustain'))
        offs.append(t + 0.5)
    blk = dict(library=library, patch=patch, tail_s=1.5)
    try:
        x = sfz_py.render_track(ev, offs, blk, 0.8, sr, project=project, tail_s=1.5, polyphony=32)
    except Exception as exc:                                  # noqa: BLE001 - the point is to report why it failed
        return dict(ok=False, patch=patch, error=str(exc)[:300])
    x = np.asarray(x, dtype=np.float64)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    rms = []
    for i in range(len(notes)):
        a, b = int(i * 0.6 * sr), int((i * 0.6 + 0.45) * sr)
        seg = x[a:b]
        rms.append(round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)), 1) if seg.size else -999.0)
    return dict(ok=peak > 1e-4, patch=patch, peak_dbfs=round(20 * np.log10(peak + 1e-12), 1), rms_by_note=rms,
                error=None if peak > 1e-4 else 'rendered silence: the patch or its samples are not loadable')


SFZLIB_FAMILIES = ('strings', 'brass', 'woodwinds', 'winds', 'choir', 'harp', 'percussion', 'drums', 'piano',
                   'electric_piano', 'keys', 'guitar', 'synth', 'world', 'ensemble')
_FAM_MAP = {'bowed': 'strings', 'blown_brass': 'brass', 'blown_reed': 'woodwinds', 'struck_membrane': 'percussion',
            'struck_pitched': 'percussion', 'plucked': 'guitar', 'voice': 'choir', 'keys': 'keys', 'synth': 'synth'}


def families_for_sfzlib(families):
    """Map the instrument families this scanner uses onto the vocabulary an sfzlib preset must declare."""
    out = []
    for fam in families or {}:
        m = _FAM_MAP.get(fam, fam if fam in SFZLIB_FAMILIES else None)
        if m and m not in out:
            out.append(m)
    return out or ['synth']


def instruments_index(patches, entry='.'):
    """{instrument: {family, range, default, articulations: {art: patch}}}: one instrument per playable patch, named
    after its file, so the instrument designer's SFZ layer can list and play it (hybrid.py reads `instruments`).
    The articulation is read from the patch name (sustain when it names none); a starting value, like the family."""
    out = {}
    pref = '' if entry in ('', '.') else str(entry).strip('/') + '/'
    for p in patches:
        if p.get('error') or not p.get('regions'):
            continue
        rel = str(p['sfz']).replace(os.sep, '/')
        if pref and rel.startswith(pref):
            rel = rel[len(pref):]
        stem = re.sub(r'[^a-z0-9]+', '_', os.path.splitext(os.path.basename(rel))[0].lower()).strip('_') or 'patch'
        key, n = stem, 2
        while key in out:
            key, n = f'{stem}_{n}', n + 1
        words = [w for w in ART_WORDS if re.search(r'(^|[^a-z])' + w + r'([^a-z]|$)', rel.lower())]
        art = ART_WORDS[words[0]] if words and ART_WORDS[words[0]] not in ('round_robin', 'release') else 'sustain'
        inst = {'family': _FAM_MAP.get(p.get('family') or 'synth', 'synth'), 'default': art,
                'articulations': {art: rel[:-4] if rel.lower().endswith('.sfz') else rel}}
        rg = p.get('range')
        if isinstance(rg, list) and len(rg) == 2 and 0 <= rg[0] <= rg[1] <= 127:
            inst['range'] = rg
        out[key] = inst
    return out


def build_report(root, name, licence, licence_read, homepage=None, licence_url=None, share_alike=False, attribution=None):
    report = dict(name=name, licence=licence, licence_read=bool(licence_read), homepage=homepage, root=str(root),
                  licence_url=licence_url, share_alike=bool(share_alike), attribution=attribution,
                  formats={}, inventory={}, families={}, engine_path={}, notes=[])
    sfz = scan_sfz_folder(root)
    sf2 = scan_sf2_folder(root)
    wav = scan_wav_folder(root)
    if sfz:
        report['formats']['sfz'] = len(sfz)
        report['inventory']['sfz_patches'] = sfz
        report['inventory']['sfz_vel_layers'] = max((r.get('vel_layers', 0) for r in sfz), default=0)
        report['inventory']['sfz_has_release'] = any(r.get('has_release') for r in sfz)
        report['inventory']['sfz_has_keyswitch'] = any(r.get('has_keyswitch') for r in sfz)
        report['inventory']['sfz_has_sequenced_rr'] = any(r.get('has_sequenced') for r in sfz)
        report['engine_path'] = {'default': 'sfz_py (or sfizz_render if installed)',
                                 'why': 'SFZ carries velocity layers, keyswitches, release and round-robin natively; '
                                        'play it through sfz_render.py, never through the GM sampler.'}
    if sf2:
        report['formats']['sf2'] = len(sf2)
        report['inventory']['sf2'] = sf2
        report['inventory']['sf2_max_layers'] = max((max(v.get('layers') or [0]) for v in sf2), default=0)
        report['engine_path'].setdefault('default', 'sf2 via render_natural.py')
        report['engine_path']['needs_audit'] = 'run soundbank_audit.py <bank>; a one-layer SF2 gets family velocity_brightness instead'
    if wav:
        report['formats']['wav'] = len(wav)
        report['inventory']['wav_articulations'] = dict(Counter(r['art'] for r in wav if r['art']))
        report['inventory']['wav_velocities'] = dict(Counter('%d-%d' % tuple(r['vel']) for r in wav if r['vel']))
        report['inventory']['wav_with_pitch'] = sum(1 for r in wav if r['pitch'] is not None)
        report['engine_path']['wav_route'] = ('assemble with soundbank_build.py from the generated spec draft, '
                                              'then audit; or map filenames to SFZ regions and play via sfz_py')
    fam = Counter(r.get('family') or 'synth' for r in sfz) if sfz else Counter()
    report['families'] = dict(fam)
    if not (sfz or sf2 or wav):
        report['notes'].append('no .sfz / .sf2 / .wav found under root — nothing to ingest')
    report['notes'].append('Filename heuristics are starting values; verify pitch/velocity/articulation against an SFZ '
                           'region or an audit before making this library a family default (soundbank_audit.py).')
    report['notes'].append('Keep the samples in the project (libs/), never committed; record checksums via sfz_libs.py.')
    return report


def write_outputs(report, project, src_root):
    """Write the report, the sfzlib preset and the bank spec draft. Returns the entry folder it named (or None)."""
    entry = None
    os.makedirs(os.path.join(project, 'reports'), exist_ok=True)
    with open(os.path.join(project, 'reports', f"library_{report['name']}.json"), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, indent=2)
        fh.write('\n')
    # sfzlib preset for SFZ libraries: the entry folder and the patch index a score picks from
    if report['formats'].get('sfz'):
        patches = report['inventory'].get('sfz_patches') or []
        entry = entry_root(src_root, patches)
        preset = {'name': report['name'], 'character': f"{report['name']}: ingested library ({report['licence']}). "
                  'See reports/library_%s.json for the scan and its patch index.' % report['name'],
                  'type': 'library', 'licence': report['licence'], 'licence_url': report.get('licence_url') or '',
                  'share_alike': bool(report.get('share_alike')), 'homepage': report.get('homepage') or '',
                  'attribution': report.get('attribution') or f"{report['name']}, {report['licence']}",
                  'source': {'kind': 'local', 'root': 'libs/sfz/' + report['name']},
                  'entry': entry,
                  # a local library is already on disk: sfzlib wants one of paths/url/manual per part, and `manual`
                  # is the honest one (nothing is downloaded by this preset; it points at where it came from)
                  'parts': {'core': {'size_mb': 0, 'what': 'ingested locally',
                                     'manual': report.get('homepage') or 'https://example.invalid/ingested-locally'}},
                  'families': [f for f in families_for_sfzlib(report.get('families') or {})],
                  'patches': patches_index(patches, entry),
                  'instruments': instruments_index(patches, entry),
                  'verified': bool(report['licence_read'])}
        d = os.path.join(project, 'presets', 'sfzlib')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, report['name'] + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(preset, fh, indent=2)
            fh.write('\n')
    # soundbank_build spec draft for WAV libraries (one program per articulation group)
    if report['formats'].get('wav'):
        groups = defaultdict(list)
        for r in scan_wav_folder(src_root):
            groups[(r['art'] or 'sustain')].append(r)
        spec = {'name': report['name'], 'normalize': {'peak_db': -1.0}, 'sources': [
                    {'id': report['name'], 'licence': report['licence'], 'licence_read': bool(report['licence_read'])}],
                'banks': {'release': 8, 'legato': 9}, 'programs': [], '_draft_note': 'Edit program numbers and keys before building.'}
        prog_no = 40
        for art, rows in sorted(groups.items()):
            zones = []
            for r in rows[:64]:
                if r['pitch'] is None:
                    continue
                zones.append({'wav': r['file'] + '.wav', 'source': report['name'], 'root': r['pitch'],
                              'keys': [r['pitch'], r['pitch']], 'vel': r['vel'] or [1, 127]})
            if zones:
                spec['programs'].append({'bank': 0, 'program': prog_no, 'name': f"{report['name']}_{art}", 'zones': zones})
                prog_no += 1
        d = os.path.join(project, 'presets', 'soundbank')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, report['name'] + '_spec.json'), 'w', encoding='utf-8') as fh:
            json.dump(spec, fh, indent=2)
            fh.write('\n')
    return entry


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('folder')
    ap.add_argument('--name', required=True)
    ap.add_argument('--licence', required=True, help='licence text, e.g. "CC0 1.0" or "CC Sampling Plus 1.0"')
    ap.add_argument('--licence-read', action='store_true', help='you opened the licence file/page and read it')
    ap.add_argument('--homepage', default=None)
    ap.add_argument('--licence-url', default=None)
    ap.add_argument('--attribution', default=None, help='the credit line a project must carry, if the licence needs one')
    ap.add_argument('--project', default=None)
    ap.add_argument('--scan-only', action='store_true')
    ap.add_argument('--probe', default=None, help='render a patch (path inside the library) and report whether it plays')
    a = ap.parse_args(argv)
    if not a.licence_read:
        print('refused: a source with no read licence is all rights reserved. '
              'Re-run with --licence "<licence>" --licence-read after reading it.', file=sys.stderr)
        return 2
    if not os.path.isdir(a.folder):
        print(f'not a folder: {a.folder}', file=sys.stderr)
        return 2
    report = build_report(a.folder, a.name, a.licence, a.licence_read, a.homepage, a.licence_url, False, a.attribution)
    if a.scan_only or not a.project:
        print(json.dumps(report, indent=2))
        return 0
    entry = write_outputs(report, a.project, a.folder)
    if a.probe:
        patch = a.probe
        matches = [p for p in (report['inventory'].get('sfz_patches') or []) if patch.lower() in str(p.get('sfz')).lower()]
        if matches:
            pref = '' if entry in ('', '.') else str(entry).strip('/') + '/'
            patch = str(matches[0]['sfz'])[len(pref):] if pref and str(matches[0]['sfz']).startswith(pref) else str(matches[0]['sfz'])
        res = probe(a.name, patch, project=a.project)
        print('probe %s: %s' % (patch, json.dumps(res)))
        with open(os.path.join(a.project, 'reports', f'library_{a.name}.json'), 'w', encoding='utf-8') as fh:
            report['probe'] = res
            json.dump(report, fh, indent=2)
            fh.write('\n')
        if not res.get('ok'):
            return 1
    print(f"{a.name}: SFZ {len(report['inventory'].get('sfz_patches', []))}  SF2 {report['formats'].get('sf2', 0)}  "
          f"WAV {report['formats'].get('wav', 0)}  -> {a.project}/reports/library_{a.name}.json")
    if report['formats'].get('sfz'):
        print('sfzlib preset: presets/sfzlib/%s.json (validate: python scripts/sfz_libs.py registry)' % a.name)
        fams = sorted(report.get('families') or {})
        print('  families with patches: %s' % (', '.join(fams) or 'none detected - check the patch names'))
        print('  patches: see presets/sfzlib/%s.json "patches" (one list per family, layered patches first)' % a.name)
        print('  probe it: python scripts/library_ingest.py %s --name %s --licence "%s" --licence-read --probe "<patch>"' %
              (a.folder, a.name, a.licence))
    if report['formats'].get('wav'):
        print('spec draft:  presets/soundbank/%s_spec.json (edit, then soundbank_build.py)' % a.name)
    return 0


if __name__ == '__main__':
    sys.exit(main())
