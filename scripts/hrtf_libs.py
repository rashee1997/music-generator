#!/usr/bin/env python3
"""hrtf_libs.py - on-demand measured-human HRTF sets (SADIE II), kept in the skill, never in a project.

    python scripts/hrtf_libs.py list                 # SADIE II human subjects H3-H20: installed or not
    python scripts/hrtf_libs.py get h11              # download one subject (~10 MB) into <skill>/libs/hrtf/
    python scripts/hrtf_libs.py get h3 h11 h20       # several at once (measure them, then pick)
    python scripts/hrtf_libs.py get h11 --dry-run    # show URL/md5/destination; downloads nothing
    python scripts/hrtf_libs.py check                # every installed set loads in the engine's SOFA reader
    python scripts/hrtf_libs.py verify               # installed files still match lock.json checksums
    python scripts/hrtf_libs.py remove sadie_h11     # delete a local set

SADIE II H11 is the engine's primary head set: a mix preset that names no set renders with sadie_h11 when it is
installed (spatial_hrtf/head_sets.py), and setup_project.py fetches it once. `get h11` is the same step by hand.

Why this exists: the bundled FABIAN set is one dummy head (its centre sits 1.6 dB off-axis, and dummy
heads localise elevation poorly). A set measured on a real human head is the established upgrade for
generic binaural rendering. SADIE II (University of York, Zenodo record 12092466) is the practical
choice here: in-the-ear HRIRs of 18 human subjects (H3-H20) on a constant-radius full-sphere grid,
in AES69 SOFA - exactly what spatial_hrtf.io.load_sofa_hrirs accepts. The BRIR archives (a room baked
in) and the D1/D2 mannequin sets are intentionally not offered: this engine adds its own room, and a
mannequin is what we are improving on. No published ranking names a single "best" subject; H11 is the
project's chosen default, and `scripts/headsets.py measure <name>` is how you compare it with another
subject (centre balance, ITD/ILD at 60 deg, diffuse tilt) before naming that one in a preset.

Storage: <skill>/libs/hrtf/ - skill-local, shared by every project, and gitignored (libs/), so no
dataset binary is ever committed and nothing is written into any projects/*/presets/hrtf/ folder.
Licence: the SADIE II record (Zenodo 12092466) is published under the Apache License 2.0 by the
University of York (LICENSE.txt in the record). Cite Armstrong, Thresh, Murphy and Kearney, Applied
Sciences 8(11), 2018, doi 10.3390/app8112029. The files stay out of git anyway: they are fetched data
(about 10 MB a subject), checksummed on arrival, not source.

Sample rates: each subject's archive holds the set at 44.1, 48 and 96 kHz. The 44.1 kHz file becomes
<name>.sofa (the engine's binaural rate); the others are kept as rates/<name>_48000.sofa and
rates/<name>_96000.sofa, and the direct path reads the one measured at its render rate.

Use in a piece: name the set in the mix preset, exactly like a project set:

    "immersive": { "hrtf": { "dataset": "sadie_h11" } }

Resolution order (spatial_hrtf.head_sets, used by the mixer, the gate and scripts/headsets.py): a
project's own presets/hrtf/<name>.sofa first, then this skill store. An empty dataset means sadie_h11,
and the bundled FABIAN set when sadie_h11 is not installed; "fabian" pins FABIAN.

Downloads: https only, initial host must be zenodo.org (redirects must stay https), resumable,
md5-checked against the Zenodo record when known, sha256 recorded in libs/hrtf/lock.json.
Nothing is downloaded unless you run `get`.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
DEST = SKILL_ROOT / 'libs' / 'hrtf'
LOCK_PATH = DEST / 'lock.json'
RECORD = 12092466
HOST = 'zenodo.org'
RECORD_URL = f'https://zenodo.org/records/{RECORD}'
API_URL = f'https://zenodo.org/api/records/{RECORD}'
MAX_UNPACK_BYTES = 2_000_000_000

# md5 (from the Zenodo record API, verified at authoring time) of each subject's HRIR_SOFA zip.
# At runtime the record API is consulted again and its md5 wins when it answers; the built-in
# table is the fallback so a download is still verified when the API is unreachable.
MD5 = {
    'H3': '145826ddba3db973bec5340322b27909', 'H4': '1e44b127d40f2098263d5f0b76faf2c4',
    'H5': '8ba6ef23bf97bec3d2eaedc5269572cd', 'H6': 'a74c25aea92193af5782925f7f15539b',
    'H7': '0a14c7ced9335e4b279d721de2fb5f57', 'H8': '1586ae2367eed58a2685c3deb112afff',
    'H9': '1a02cb35604b3f4f75f54ae15b875b75', 'H10': '501542240c1e2688a00a7f4267a11c5e',
    'H11': '087a22222c645e10fda6b1b157ff28e7', 'H12': '004eb65eb2dd61c4536edbb9624ae752',
    'H13': 'f69a501d1d9d05c64cc403e9f37e7bb2', 'H14': '37e2b6f6b6bb034d2b3e1b4b74528ffd',
    'H15': 'f908622a935fd8811094c8e72090f10a', 'H16': 'd0bfb8caf7c0b4b7b2c77ba93214408b',
    'H17': '40c6a1185cd6af7055a9fbd8996081ab', 'H18': '207a630ff98bad827a85701c61731856',
    'H19': '49ebeb61f9cc8cfec30d87ef4880fd6f', 'H20': 'd838ecc8a8c97b2ad0157a5ca55c0e73',
}
SUBJECTS = [f'H{i}' for i in range(3, 21)]


LICENCE = 'Apache-2.0 (SADIE II, University of York, Zenodo 12092466)'
RATES_DIR = 'rates'
_RATE_RE = re.compile(r'(?<![0-9])(44|48|96)(?:[._]?1)?\s*k(?:hz)?', re.IGNORECASE)
_RATE_OF = {'44': 44100, '48': 48000, '96': 96000}


def rate_of_filename(fname):
    """44100 / 48000 / 96000 read from a SADIE II file name such as H11_48K_24bit_256tap_FIR_SOFA.sofa, else None."""
    m = _RATE_RE.search(Path(fname).name)
    return _RATE_OF[m.group(1)] if m else None


def pick_rates(sofas):
    """{rate: path} for the .sofa files of one archive whose names give a rate (first sorted file per rate)."""
    out = {}
    for f in sorted(sofas):
        r = rate_of_filename(f)
        if r and r not in out:
            out[r] = f
    return out


def rate_path(name, rate):
    """Where the copy of set `name` measured at `rate` is kept (spatial_hrtf.head_sets.rate_file reads it)."""
    return DEST / RATES_DIR / f'{name}_{int(rate)}.sofa'


def dataset_name(subject):
    return 'sadie_' + subject.lower()


def normalize_subject(arg):
    """'h11' / 'H11' / '11' / 'sadie_h11' / 'sadie-h11' -> ('H11', 'sadie_h11'). D1/D2 are refused by name."""
    s = str(arg).strip().lower().replace('-', '_')
    s = re.sub(r'^sadie_', '', s)
    if s in ('d1', 'd2'):
        raise SystemExit(f'"{arg}": D1/D2 are the SADIE II mannequin (dummy-head) sets - intentionally not '
                         f'offered here, since a measured human head is the point. Human subjects: H3-H20')
    m = re.fullmatch(r'h?(\d+)', s)
    if not m:
        raise SystemExit(f'"{arg}": not a SADIE II subject. Humans: {", ".join(SUBJECTS)} '
                         f'(or a dataset name like sadie_h11)')
    subj = f'H{int(m.group(1))}'
    if subj not in SUBJECTS:
        raise SystemExit(f'"{arg}": SADIE II human subjects are H3-H20 (H1/H2 do not exist as human sets here)')
    return subj, dataset_name(subj)


def zip_filename(subject):
    return f'{subject}_HRIR_SOFA.zip'


def zip_url(subject):
    return f'{RECORD_URL}/files/{zip_filename(subject)}?download=1'


def read_lock():
    return json.loads(LOCK_PATH.read_text(encoding='utf-8')) if LOCK_PATH.exists() else {'sets': {}}


def write_lock(lock):
    DEST.mkdir(parents=True, exist_ok=True)
    LOCK_PATH.write_text(json.dumps(lock, indent=2, sort_keys=True), encoding='utf-8')


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def live_md5_map():
    """{Hn: md5} from the Zenodo record API, or {} when unreachable (the built-in table then applies)."""
    try:
        req = urllib.request.Request(API_URL, headers={'User-Agent': 'music-generator-hrtf-libs'})
        with urllib.request.urlopen(req, timeout=30) as r:
            if urllib.parse.urlparse(r.geturl()).scheme != 'https':
                return {}
            d = json.load(r)
    except Exception:
        return {}
    out = {}
    for f in d.get('files', []):
        m = re.fullmatch(r'(H\d+)_HRIR_SOFA\.zip', str(f.get('key', '')))
        chk = str(f.get('checksum', ''))
        if m and chk.startswith('md5:'):
            out[m.group(1)] = chk[4:]
    return out


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlparse(newurl).scheme != 'https':
            raise urllib.error.URLError(f'refused a redirect to a non-https address: {newurl}')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, dst):
    """Resumable https download to dst (via a .part file). The initial host must be zenodo.org."""
    u = urllib.parse.urlparse(url)
    if u.scheme != 'https':
        raise SystemExit(f'refused {url}: https only')
    if u.hostname != HOST:
        raise SystemExit(f'refused {url}: initial host {u.hostname} is not {HOST}')
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_suffix(dst.suffix + '.part')
    have = part.stat().st_size if part.exists() else 0
    req = urllib.request.Request(url, headers={'User-Agent': 'music-generator-hrtf-libs'})
    if have:
        req.add_header('Range', f'bytes={have}-')
    opener = urllib.request.build_opener(_HttpsOnly)
    with opener.open(req, timeout=60) as r:
        if have and r.status != 206:
            have = 0                      # server ignored Range: start again
        mode = 'ab' if have else 'wb'
        total = r.headers.get('Content-Length')
        total = int(total) + have if total else None
        done, t0, shown = have, time.time(), -1
        with open(part, mode) as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    pct = int(100 * done / total) // 10 * 10
                    if pct != shown:
                        shown = pct
                        print(f'  {dst.name}: {pct}% ({done / 1e6:.0f} of {total / 1e6:.0f} MB, {time.time() - t0:.0f}s)', flush=True)
    if total and part.stat().st_size != total:
        raise SystemExit(f'{dst.name}: got {part.stat().st_size} bytes, expected {total}. Run the same command again to resume')
    os.replace(part, dst)
    return dst


def safe_extract(zip_path, dest):
    """Unpack into dest. Refuses absolute paths, '..', symlinks, and archives over the size cap."""
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    names = []
    with zipfile.ZipFile(zip_path) as z:
        total = sum(i.file_size for i in z.infolist())
        if total > MAX_UNPACK_BYTES:
            raise SystemExit(f'{Path(zip_path).name} unpacks to {total / 1e9:.1f} GB, above the cap')
        for i in z.infolist():
            target = (dest / i.filename).resolve()
            mode = (i.external_attr >> 16) & 0o170000
            if i.filename.startswith(('/', '\\')) or '..' in Path(i.filename).parts or not str(target).startswith(str(dest)):
                raise SystemExit(f'refused {Path(zip_path).name}: member "{i.filename}" would leave the folder')
            if mode == 0o120000:
                raise SystemExit(f'refused {Path(zip_path).name}: member "{i.filename}" is a symbolic link')
        z.extractall(dest)
        names = [i.filename for i in z.infolist() if not i.is_dir()]
    return names


def validate_sofa(path):
    """Load the set with the engine's own SOFA reader. Returns (fs, directions) or raises.

    If spatial_hrtf cannot be imported at all here, returns None (the caller warns and points at
    headsets.py measure) - a download can succeed on a machine whose venv is not set up yet, but a
    set the reader rejects is a hard failure either way, because the engine would refuse it too.
    """
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        from spatial_hrtf import io
    except Exception as exc:
        print(f'  [warn] could not import spatial_hrtf to validate ({exc}); run: python scripts/headsets.py measure {Path(path).stem}')
        return None
    h = io.load_sofa_hrirs(str(path))
    return int(h.fs), int(len(np_safe_azi(h)))


def np_safe_azi(h):
    a = getattr(h, 'azi', None)
    if a is None:
        return []
    try:
        return a if len(a) else []
    except TypeError:
        return [a]


def cmd_list():
    lock = read_lock().get('sets', {})
    print(f'SADIE II human HRTFs (Zenodo {RECORD}) -> {DEST}')
    print(f'{"subject":8s} {"dataset":12s} {"installed":10s} {"size":>8s}  md5')
    for s in SUBJECTS:
        name = dataset_name(s)
        p = DEST / f'{name}.sofa'
        inst = 'yes' if p.exists() else 'no'
        size = f'{p.stat().st_size / 1e6:.1f} MB' if p.exists() else '-'
        print(f'{s:8s} {name:12s} {inst:10s} {size:>8s}  {MD5.get(s, "?")}')
    print('\nsadie_h11 is the primary set (used when a preset names none). fetch it with: python scripts/hrtf_libs.py get h11')
    return 0


def cmd_get(args):
    subjects = [normalize_subject(a) for a in args.subjects]
    live = {} if args.dry_run else live_md5_map()
    lock = read_lock()
    lock.setdefault('sets', {})
    rc = 0
    for subj, name in subjects:
        dest = DEST / f'{name}.sofa'
        url = zip_url(subj)
        want_md5 = live.get(subj) or MD5.get(subj)
        src = 'Zenodo record API' if subj in live else 'built-in catalogue'
        print(f'{subj} ({name}): {url}')
        print(f'  md5 {want_md5 or "unknown"} ({src}); to {dest}')
        if args.dry_run:
            print('  dry run: nothing downloaded')
            continue
        if dest.exists() and not args.force:
            rec = lock['sets'].get(name, {})
            if rec.get('sha256') and sha256_file(dest) == rec['sha256']:
                print(f'  already installed and checksum OK ({dest.stat().st_size / 1e6:.1f} MB) - skip (--force to redo)')
                continue
            if not rec.get('sha256'):
                print(f'  already present ({dest.stat().st_size / 1e6:.1f} MB), no lock checksum - validating and keeping')
                v = validate_sofa(dest)
                if v:
                    print(f'  loads in the engine reader: {v[1]} directions at {v[0]} Hz')
                continue
            print('  present file does not match its lock checksum - re-downloading (--force not needed)')
        DEST.mkdir(parents=True, exist_ok=True)
        arc_dir = DEST / '.downloads'
        arc = arc_dir / zip_filename(subj)
        download(url, arc)
        got_md5 = md5_file(arc)
        if want_md5 and got_md5 != want_md5:
            arc.unlink()
            raise SystemExit(f'{zip_filename(subj)}: md5 {got_md5} does not match expected {want_md5}; file deleted')
        print(f'  md5 OK ({got_md5})' if want_md5 else f'  md5 {got_md5} (no expected value known)')
        rates = {}
        with tempfile.TemporaryDirectory(prefix=f'{name}-', dir=arc_dir) as tmp:
            safe_extract(arc, tmp)
            sofas = sorted(Path(tmp).rglob('*.sofa'))
            if not sofas:
                raise SystemExit(f'{zip_filename(subj)} contains no .sofa file; archive kept at {arc} for inspection')
            by_rate = pick_rates(sofas)
            src_sofa = by_rate.get(44100) or sofas[0]
            if len(sofas) > 1:
                print(f'  archive holds {len(sofas)} .sofa files; {src_sofa.name} becomes {dest.name}')
            shutil.copy2(src_sofa, dest)
            source_file = src_sofa.name
            for rate, f in sorted(by_rate.items()):
                if f == src_sofa:
                    continue
                rdest = rate_path(name, rate)
                rdest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, rdest)
                rates[str(rate)] = {'file': f'{RATES_DIR}/{rdest.name}', 'source_file': f.name,
                                    'sha256': sha256_file(rdest)}
                print(f'  {f.name} kept as {RATES_DIR}/{rdest.name}')
        v = validate_sofa(dest)
        sha = sha256_file(dest)
        lock['sets'][name] = {
            'subject': subj, 'url': url, 'md5': got_md5, 'sha256': sha,
            'bytes': dest.stat().st_size, 'source_file': source_file,
            'fs': v[0] if v else None, 'directions': v[1] if v else None,
            'rates': rates, 'licence': LICENCE,
            'when': time.strftime('%Y-%m-%d %H:%M:%S'),
        }
        write_lock(lock)
        if not args.keep_archive:
            arc.unlink()
        if v:
            print(f'  installed {dest} ({dest.stat().st_size / 1e6:.1f} MB, {v[1]} directions, {v[0]} Hz)')
        else:
            print(f'  installed {dest} ({dest.stat().st_size / 1e6:.1f} MB)')
        print(f'  use it in a mix preset: "immersive": {{ "hrtf": {{ "dataset": "{name}" }} }}')
        print(f'  compare it first:       python scripts/headsets.py measure {name}')
    return rc


def cmd_check():
    files = sorted(DEST.glob('sadie_*.sofa')) if DEST.is_dir() else []
    if not files:
        print(f'no SADIE sets installed in {DEST}. Fetch one: python scripts/hrtf_libs.py get h11')
        return 0
    bad = 0
    for p in files:
        try:
            v = validate_sofa(p)
            print(f'{p.name}: OK' + (f' - {v[1]} directions at {v[0]} Hz' if v else ' - not validated here (see warning)'))
        except Exception as exc:
            bad += 1
            print(f'{p.name}: FAIL - {exc}')
    return 1 if bad else 0


def cmd_verify():
    lock = read_lock().get('sets', {})
    if not lock:
        print('lock.json is empty (nothing fetched yet)')
        return 0
    bad = []
    for name, rec in sorted(lock.items()):
        p = DEST / f'{name}.sofa'
        if not p.exists():
            bad.append(f'{name}: missing {p}')
        elif rec.get('sha256') and sha256_file(p) != rec['sha256']:
            bad.append(f'{name}: checksum changed')
        else:
            print(f'{name}: OK')
        for rate, r in sorted((rec.get('rates') or {}).items()):
            rp = DEST / r.get('file', '')
            if not rp.is_file():
                bad.append(f'{name} at {rate} Hz: missing {rp}')
            elif r.get('sha256') and sha256_file(rp) != r['sha256']:
                bad.append(f'{name} at {rate} Hz: checksum changed')
            else:
                print(f'{name} at {rate} Hz: OK')
    for b in bad:
        print(b)
    return 1 if bad else 0


def cmd_remove(args):
    root = DEST.resolve()
    lock = read_lock()
    for a in args.names:
        subj, name = normalize_subject(a)
        p = (DEST / f'{name}.sofa').resolve()
        if p.parent != root or not str(p).startswith(str(root)):
            raise SystemExit(f'refused: {p} is outside {root}')
        if p.exists():
            p.unlink()
            print(f'removed {p}')
        else:
            print(f'{name}: not installed')
        for rp in sorted((DEST / RATES_DIR).glob(f'{name}_*.sofa')) if (DEST / RATES_DIR).is_dir() else []:
            if rp.resolve().parent == (root / RATES_DIR) and re.fullmatch(rf'{re.escape(name)}_\d+\.sofa', rp.name):
                rp.unlink()
                print(f'removed {rp}')
        lock.get('sets', {}).pop(name, None)
    write_lock(lock)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='SADIE II human subjects and what is installed in <skill>/libs/hrtf/')
    g = sub.add_parser('get', help='download subject(s) on demand (h3, h11, sadie_h11, 11 all work)')
    g.add_argument('subjects', nargs='+')
    g.add_argument('--dry-run', action='store_true', help='print URL/md5/destination; download nothing')
    g.add_argument('--force', action='store_true', help='re-download even when present and checksum-OK')
    g.add_argument('--keep-archive', action='store_true', help='keep the downloaded zip in libs/hrtf/.downloads/')
    sub.add_parser('check', help='every installed set loads in spatial_hrtf.io.load_sofa_hrirs')
    sub.add_parser('verify', help='installed files still match lock.json sha256')
    r = sub.add_parser('remove', help='delete installed set(s) by subject or dataset name')
    r.add_argument('names', nargs='+')
    a = ap.parse_args(argv)
    if a.cmd == 'list':
        return cmd_list()
    if a.cmd == 'get':
        return cmd_get(a)
    if a.cmd == 'check':
        return cmd_check()
    if a.cmd == 'verify':
        return cmd_verify()
    if a.cmd == 'remove':
        return cmd_remove(a)
    return 2


if __name__ == '__main__':
    sys.exit(main())
