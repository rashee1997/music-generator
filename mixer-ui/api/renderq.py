"""renderq.py - the render window and its queue: what to write (the mix, each part, each role), over which stretch
of time, under which file names, in which WAV format and at which loudness. Requests wait in one queue and run one at
a time in the background; each finished request is a folder under out/renders/ with its files and a render.json that
says where every file came from and what it measures.

A request may first run the engine (scripts/pipeline.py, the same command as the Render button); then it packages
what is on disk: the newest mix in out/ (or the parts summed when there is none) and the parts' stems in stems/.
Loudness is measured with ITU-R BS.1770 gating (K-weighting applied to each block's spectrum, so no scipy is needed)
and the true peak with the 4x interpolator BS.1770 describes. Normalising is a plain gain: when the target would push the true peak over
the ceiling the gain stops at the ceiling and the file says how far short it is. Nothing here limits or compresses.
"""
import json
import os
import re
import struct
import subprocess
import threading
import time
import uuid

import numpy as np

from common import ROOT, _show
from projects import project_dir

ITEMS = {}                       # id -> request item (queued, running and recent ones; finished ones are also on disk)
ORDER = []                       # ids in the order they were added
_LOCK = threading.Lock()
_WAKE = threading.Condition(_LOCK)
_WORKER = None

KINDS = ('mix', 'tracks', 'roles')
BITS = (16, 24, 32)
DEFAULT_PATTERN = '{project}_{stem}_{version}'
TOKENS = ('project', 'title', 'stem', 'kind', 'version', 'date', 'range')
_SAFE = re.compile(r'[^A-Za-z0-9._-]+')


# ------------------------------------------------------------------------------------------------------------ WAV io
def read_wav(path):
    """(float32 array frames x channels, rate) from a PCM 16/24/32, float 32/64 or extensible WAV."""
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < 12 or data[:4] not in (b'RIFF', b'RF64') or data[8:12] != b'WAVE':
        raise ValueError(f'{os.path.basename(path)}: not a WAV file')
    pos, fmt, body = 12, None, None
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack('<I', data[pos + 4:pos + 8])[0]
        start = pos + 8
        if cid == b'fmt ':
            fmt = data[start:start + size]
        elif cid == b'data':
            if size == 0xFFFFFFFF or start + size > len(data):
                size = len(data) - start
            body = data[start:start + size]
            break
        pos = start + size + (size & 1)
    if fmt is None or body is None:
        raise ValueError(f'{os.path.basename(path)}: WAV without fmt or data')
    tag, ch, rate = struct.unpack('<HHI', fmt[:8])
    bits = struct.unpack('<H', fmt[14:16])[0]
    if tag == 0xFFFE and len(fmt) >= 26:
        tag = struct.unpack('<H', fmt[24:26])[0]
    width = bits // 8
    n = len(body) // (width * ch)
    body = body[:n * width * ch]
    if tag == 3 and bits == 32:
        x = np.frombuffer(body, '<f4').astype(np.float32)
    elif tag == 3 and bits == 64:
        x = np.frombuffer(body, '<f8').astype(np.float32)
    elif tag == 1 and bits == 16:
        x = np.frombuffer(body, '<i2').astype(np.float32) / 32768.0
    elif tag == 1 and bits == 24:
        b = np.frombuffer(body, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / float(1 << 23)
    elif tag == 1 and bits == 32:
        x = (np.frombuffer(body, '<i4').astype(np.float64) / 2147483648.0).astype(np.float32)
    elif tag == 1 and bits == 8:
        x = (np.frombuffer(body, np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f'{os.path.basename(path)}: WAV format {tag}/{bits}-bit is not read here')
    return x.reshape(-1, ch), int(rate)


def write_wav(path, x, rate, bits=24, seed=0):
    """Write frames x channels as PCM 16 (TPDF dither) / 24, or 32-bit float. Returns how many samples clipped."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    ch = x.shape[1]
    clipped = 0
    if bits == 32:
        payload, tag = x.astype('<f4').tobytes(), 3
    else:
        full = float(1 << (bits - 1))
        y = x * full
        if bits == 16:
            rng = np.random.default_rng(seed)
            y = y + rng.random(y.shape) - rng.random(y.shape)      # TPDF, one LSB peak to peak each side
        y = np.round(y)
        clipped = int(np.count_nonzero((y > full - 1) | (y < -full)))
        y = np.clip(y, -full, full - 1).astype(np.int32)
        if bits == 16:
            payload = y.astype('<i2').tobytes()
        else:
            u = (y.reshape(-1) & 0xFFFFFF).astype(np.uint32)
            b = np.empty((u.size, 3), np.uint8)
            b[:, 0], b[:, 1], b[:, 2] = u & 0xFF, (u >> 8) & 0xFF, (u >> 16) & 0xFF
            payload = b.tobytes()
        tag = 1
    width = bits // 8
    fmt = struct.pack('<HHIIHH', tag, ch, rate, rate * ch * width, ch * width, bits)
    head = b'RIFF' + struct.pack('<I', 4 + 8 + len(fmt) + 8 + len(payload)) + b'WAVE'
    head += b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(payload))
    tmp = path + '.part'
    with open(tmp, 'wb') as f:
        f.write(head)
        f.write(payload)
        if len(payload) & 1:
            f.write(b'\0')
    os.replace(tmp, path)
    return clipped


# ------------------------------------------------------------------------------------------------------- measuring
def _biquad_power(b, a, w):
    z = np.exp(-1j * w)
    num = b[0] + b[1] * z + b[2] * z * z
    den = a[0] + a[1] * z + a[2] * z * z
    return np.abs(num / den) ** 2


def _kweight_power(n, rate):
    """|H(f)|^2 of the BS.1770 K-weighting (the shelf and the high-pass, as pyloudnorm designs them) on rfft bins."""
    w = 2 * np.pi * np.fft.rfftfreq(n, 1.0 / rate) / rate
    A, w0 = 10 ** (4.0 / 40), 2 * np.pi * 1500.0 / rate
    al, c, sa = np.sin(w0) / (2 * (1 / np.sqrt(2))), np.cos(w0), np.sqrt(A)
    shelf = _biquad_power((A * ((A + 1) + (A - 1) * c + 2 * sa * al), -2 * A * ((A - 1) + (A + 1) * c),
                           A * ((A + 1) + (A - 1) * c - 2 * sa * al)),
                          ((A + 1) - (A - 1) * c + 2 * sa * al, 2 * ((A - 1) - (A + 1) * c),
                           (A + 1) - (A - 1) * c - 2 * sa * al), w)
    w1 = 2 * np.pi * 38.0 / rate
    al1, c1 = np.sin(w1) / (2 * 0.5), np.cos(w1)
    hp = _biquad_power(((1 + c1) / 2, -(1 + c1), (1 + c1) / 2), (1 + al1, -2 * c1, 1 - al1), w)
    return shelf * hp


def integrated_lufs(x, rate):
    """BS.1770 integrated loudness (400 ms blocks every 100 ms, -70 LUFS and -10 LU gates); -70.0 for silence."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    blk, hop = int(round(0.4 * rate)), int(round(0.1 * rate))
    if len(x) < blk:
        x = np.pad(x, ((0, blk - len(x)), (0, 0)))
    weights = {5: [1.0, 1.0, 1.0, 1.41, 1.41], 6: [1.0, 1.0, 1.0, 0.0, 1.41, 1.41]}.get(x.shape[1], [1.0] * x.shape[1])
    weights = np.array(weights)                       # 5.1: the LFE is not counted, the surrounds weigh 1.41
    kw = _kweight_power(blk, rate)
    starts = range(0, len(x) - blk + 1, hop)
    z = np.empty(len(starts))
    for i, s in enumerate(starts):
        spec = np.abs(np.fft.rfft(x[s:s + blk], axis=0)) ** 2 * kw[:, None]
        # Parseval for a real signal through rfft: the DC and Nyquist bins count once, the rest twice
        tot = 2 * spec.sum(axis=0) - spec[0] - (spec[-1] if blk % 2 == 0 else 0)
        z[i] = float(np.dot(weights, tot / (blk * blk)))
    loud = -0.691 + 10 * np.log10(np.maximum(z, 1e-20))
    keep = z[loud > -70.0]
    if not keep.size:
        return -70.0
    rel = -0.691 + 10 * np.log10(keep.mean()) - 10.0
    keep = z[(loud > -70.0) & (loud > rel)]
    return float(-0.691 + 10 * np.log10(keep.mean())) if keep.size else -70.0


def _tp_phases(over=4, taps=48):
    """The polyphase interpolator of ITU-R BS.1770 Annex 2: a 48-tap windowed-sinc low-pass split into 4 phases."""
    n = np.arange(taps) - (taps - 1) / 2.0
    h = np.sinc(n / over) * np.kaiser(taps, 8.0)
    h *= over / h.sum()
    return [h[p::over] for p in range(over)]


def true_peak_db(x, over=4):
    """The highest sample after 4x oversampling with the BS.1770 interpolator, in dBTP."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    if not len(x):
        return -120.0
    peak = float(np.max(np.abs(x)))
    for ph in _tp_phases(over):
        for c in range(x.shape[1]):
            peak = max(peak, float(np.max(np.abs(np.convolve(x[:, c], ph, mode='same')))))
    return float(20 * np.log10(max(peak, 1e-6)))


# ------------------------------------------------------------------------------------------------------- requests
def _num(v, lo, hi, default=None):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(hi, max(lo, v)) if np.isfinite(v) else default


def clean_request(body):
    """The request as the queue keeps it: everything checked, defaults filled in, unknown keys dropped."""
    body = body if isinstance(body, dict) else {}
    rng = body.get('range') or {}
    a, b = _num(rng.get('a'), 0, 86400), _num(rng.get('b'), 0, 86400)
    if a is not None and b is not None and b - a < 0.05:
        raise ValueError('the range must be longer than 50 ms')
    what = body.get('outputs') or {}
    out = dict(mix=bool(what.get('mix', True)), tracks=what.get('tracks') or [], roles=what.get('roles') or [])
    for k in ('tracks', 'roles'):
        v = out[k]
        if v == 'all':
            continue
        if not isinstance(v, list) or not all(isinstance(t, str) for t in v):
            raise ValueError(f'outputs.{k} is "all" or a list of names')
        out[k] = [t for t in v if t]
    if not out['mix'] and not out['tracks'] and not out['roles']:
        raise ValueError('choose at least one thing to write: the mix, parts or roles')
    parts = body.get('parts') or []
    if not isinstance(parts, list):
        raise ValueError('parts is a list of {name, role}')
    parts = [dict(name=str(p.get('name')), role=str(p.get('role') or 'other'), mute=bool(p.get('mute')))
             for p in parts if isinstance(p, dict) and p.get('name')]
    pattern = str(body.get('pattern') or DEFAULT_PATTERN).strip() or DEFAULT_PATTERN
    bad = [t for t in re.findall(r'{([^}]*)}', pattern) if t not in TOKENS]
    if bad:
        raise ValueError('unknown name part ' + ', '.join('{' + t + '}' for t in bad) + '; use ' + ', '.join('{' + t + '}' for t in TOKENS))
    bits = int(_num(body.get('bits'), 16, 32, 24))
    if bits not in BITS:
        raise ValueError('bits is 16, 24 or 32 (float)')
    loud = body.get('loudness') or {}
    target = _num(loud.get('target_lufs'), -40, 0)
    ceiling = _num(loud.get('ceiling_dbtp'), -12, 0, -1.0)
    return dict(range=dict(a=a, b=b, label=str(rng.get('label') or ('whole' if a is None and b is None else 'range'))[:24]),
                outputs=out, parts=parts, pattern=pattern, bits=bits,
                loudness=dict(target_lufs=target, ceiling_dbtp=ceiling, stems_follow=bool(loud.get('stems_follow', True))),
                render=bool(body.get('render')), draft=bool(body.get('draft', True)), score=body.get('score'),
                title=str(body.get('title') or '')[:80])


def _safe(s):
    return _SAFE.sub('_', str(s)).strip('._') or 'x'


def _next_version(pdir):
    rd = os.path.join(pdir, 'out', 'renders')
    n = len([d for d in os.listdir(rd) if os.path.isdir(os.path.join(rd, d))]) if os.path.isdir(rd) else 0
    with _LOCK:
        n += sum(1 for i in ITEMS.values() if i['path'] == pdir and i['state'] in ('queued', 'running'))
    return n + 1


def _range_tag(req):
    r = req['range']
    if r['a'] is None and r['b'] is None:
        return 'whole'
    fmt = lambda v: f'{v:.1f}'.rstrip('0').rstrip('.') + 's' if v is not None else 'end'
    return f"{fmt(r['a'] or 0)}-{fmt(r['b'])}"


def name_for(req, pdir, stem, kind, version):
    vals = dict(project=os.path.basename(pdir), title=req.get('title') or os.path.basename(pdir), stem=stem, kind=kind,
                version=f'v{version:02d}', date=time.strftime('%Y%m%d'), range=_range_tag(req))
    return _safe(re.sub(r'{(\w+)}', lambda m: str(vals.get(m.group(1), '')), req['pattern'])) + '.wav'


def plan(req, pdir, version=None):
    """[(kind, stem, file name)] the request will write, in order, with clashing names numbered."""
    version = version or _next_version(pdir)
    rows = []
    if req['outputs']['mix']:
        rows.append(('mix', 'mix'))
    parts = req['parts']
    tr = req['outputs']['tracks']
    for p in parts if tr == 'all' else [p for p in parts if p['name'] in tr]:
        rows.append(('track', p['name']))
    if tr != 'all':
        known = {p['name'] for p in parts}
        rows += [('track', t) for t in tr if t not in known]
    ro = req['outputs']['roles']
    roles = sorted({p['role'] for p in parts}) if ro == 'all' else list(ro)
    rows += [('role', r) for r in roles]
    seen, out = {}, []
    for kind, stem in rows:
        name = name_for(req, pdir, stem, kind, version)
        if name in seen:
            seen[name] += 1
            name = name[:-4] + f'-{seen[name]}.wav'
        else:
            seen[name] = 1
        out.append((kind, stem, name))
    return out


def preview(pid, body):
    req = clean_request(body)
    pdir = project_dir(pid)
    rows = plan(req, pdir)
    return dict(ok=True, files=[dict(kind=k, stem=s, name=n) for k, s, n in rows], version=_next_version(pdir),
                tokens=list(TOKENS), pattern=req['pattern'])


# --------------------------------------------------------------------------------------------------------- sources
def _stem_path(pdir, name):
    if not name or os.sep in name or '/' in name or name.startswith('.'):
        return None
    for sub in ('stems', os.path.join('stems', 'custom')):
        p = os.path.join(pdir, sub, name + '.wav')
        if os.path.isfile(p):
            return p
    return None


def _mix_path(pdir):
    """The newest WAV at the top of out/ (a certified master or the last draft), or None."""
    od = os.path.join(pdir, 'out')
    if not os.path.isdir(od):
        return None
    wavs = [os.path.join(od, f) for f in os.listdir(od) if f.lower().endswith('.wav')]
    wavs = [w for w in wavs if os.path.isfile(w)]
    return max(wavs, key=os.path.getmtime) if wavs else None


def _fit(x, n):
    if len(x) >= n:
        return x[:n]
    return np.pad(x, ((0, n - len(x)), (0, 0)))


def _stereo(x):
    return np.repeat(x, 2, axis=1) if x.shape[1] == 1 else x


def _cut(x, rate, rng):
    a = int(round((rng['a'] or 0) * rate))
    b = len(x) if rng['b'] is None else int(round(rng['b'] * rate))
    return x[min(a, len(x)):max(min(b, len(x)), min(a, len(x)))]


# ---------------------------------------------------------------------------------------------------------- queue
def _public(item):
    return {k: v for k, v in item.items() if k not in ('proc', 'path', 'cancel')}


def submit(pid, body):
    req = clean_request(body)
    pdir = project_dir(pid)
    item = dict(id=uuid.uuid4().hex[:10], pid=pid, project=os.path.basename(pdir), path=pdir, request=req,
                state='queued', created=time.time(), started=None, finished=None, files=[], log=[], error=None,
                version=_next_version(pdir), progress=0.0, cancel=False, proc=None, folder=None)
    item['planned'] = [dict(kind=k, stem=s, name=n) for k, s, n in plan(req, pdir, item['version'])]
    with _WAKE:
        ITEMS[item['id']] = item
        ORDER.append(item['id'])
        _start_worker()
        _WAKE.notify_all()
    return _public(item)


def cancel(pid, body):
    iid = str((body or {}).get('id') or '')
    with _LOCK:
        item = ITEMS.get(iid)
        if not item or item['pid'] != pid:
            raise KeyError('no such render in the queue')
        if item['state'] == 'queued':
            item['state'], item['finished'] = 'cancelled', time.time()
        elif item['state'] == 'running':
            item['cancel'] = True
            p = item.get('proc')
            if p and p.poll() is None:
                p.terminate()
        return _public(item)


def listing(pid):
    """This project's queue (newest last) and its finished renders on disk (newest first)."""
    pdir = project_dir(pid)
    with _LOCK:
        queue = [_public(ITEMS[i]) for i in ORDER if ITEMS[i]['pid'] == pid]
    done = []
    rd = os.path.join(pdir, 'out', 'renders')
    if os.path.isdir(rd):
        for d in sorted(os.listdir(rd), reverse=True):
            meta = os.path.join(rd, d, 'render.json')
            if os.path.isfile(meta):
                try:
                    with open(meta) as f:
                        m = json.load(f)
                    done.append(dict(folder=d, version=m.get('version'), finished=m.get('finished'),
                                     files=m.get('files', []), source=m.get('source'), range=m.get('range')))
                except (OSError, ValueError):
                    continue
    return dict(queue=queue, renders=done[:50], busy=any(q['state'] == 'running' for q in queue))


def file_path(pid, folder, name):
    rd = os.path.abspath(os.path.join(project_dir(pid), 'out', 'renders'))
    p = os.path.abspath(os.path.join(rd, os.path.basename(folder or ''), os.path.basename(name or '')))
    if not p.startswith(rd + os.sep) or not p.lower().endswith('.wav') or not os.path.isfile(p):
        raise KeyError('no such rendered file')
    return p


def _start_worker():
    global _WORKER
    if _WORKER is None or not _WORKER.is_alive():
        _WORKER = threading.Thread(target=_work, daemon=True, name='render-queue')
        _WORKER.start()


def _work():
    while True:
        with _WAKE:
            nxt = next((ITEMS[i] for i in ORDER if ITEMS[i]['state'] == 'queued'), None)
            if nxt is None:
                _WAKE.wait(timeout=30)
                continue
            nxt['state'], nxt['started'] = 'running', time.time()
        try:
            run(nxt)
            nxt['state'] = 'cancelled' if nxt['cancel'] else 'done'
        except Exception as exc:          # a failed request is reported on its row; the queue goes on
            nxt['state'], nxt['error'] = ('cancelled' if nxt['cancel'] else 'failed'), str(exc)
            nxt['log'].append(f'[render] failed: {exc}')
        nxt['finished'], nxt['proc'] = time.time(), None
        with _LOCK:                       # keep the queue short: the 30 newest finished rows stay listed
            fin = [i for i in ORDER if ITEMS[i]['state'] in ('done', 'failed', 'cancelled')]
            for i in fin[:-30]:
                ORDER.remove(i)
                ITEMS.pop(i, None)


def _engine(item):
    import jobs
    req = item['request']
    cmd, _pdir, _tr = jobs.render_cmd(item['pid'], dict(draft=req['draft'], score=req['score']))
    item['log'].append('[render] running the engine ...')
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    item['proc'] = p
    for line in p.stdout:
        item['log'].append(line.rstrip('\n'))
        if len(item['log']) > 2000:
            del item['log'][:500]
    if p.wait() != 0:
        raise RuntimeError('cancelled' if item['cancel'] else f'the engine stopped (exit {p.returncode}); see the log')


def run(item):
    """Run one request: the engine if asked, then each file of the plan."""
    req, pdir = item['request'], item['path']
    if req['render']:
        _engine(item)
    if item['cancel']:
        raise RuntimeError('cancelled')
    cache, rate = {}, None

    def part(name):
        nonlocal rate
        if name not in cache:
            p = _stem_path(pdir, name)
            if not p:
                cache[name] = None
            else:
                x, r = read_wav(p)
                if rate is None:
                    rate = r
                if r != rate:
                    raise ValueError(f'{name}: {r} Hz, the other parts are {rate} Hz')
                cache[name] = _stereo(x)
        return cache[name]

    def summed(names):
        xs = [x for x in (part(n) for n in names) if x is not None]
        if not xs:
            return None
        n = max(len(x) for x in xs)
        return sum(_fit(x, n) for x in xs)

    parts = req['parts']
    audible = [p['name'] for p in parts if not p['mute']] or [p['name'] for p in parts]
    source = None
    mix = None
    mp = _mix_path(pdir)
    if mp:
        mix, rate_m = read_wav(mp)
        mix = _stereo(mix)
        rate = rate or rate_m
        source = dict(mix=_show(mp, pdir), kind='file')
    else:
        mix = summed(audible)
        source = dict(mix=None, kind='parts summed', parts=audible)
    if mix is None and (req['outputs']['mix'] or req['loudness']['target_lufs'] is not None):
        raise ValueError('nothing to write: no mix in out/ and no rendered parts in stems/ (render first)')
    rate = rate or 48000
    gain_db, note = 0.0, None
    loud = req['loudness']
    mix_cut = _cut(mix, rate, req['range']) if mix is not None else None
    if loud['target_lufs'] is not None and mix_cut is not None and len(mix_cut):
        now = integrated_lufs(mix_cut, rate)
        if now <= -69.9:
            note = 'the mix is silent over this range: no gain applied'
        else:
            gain_db = loud['target_lufs'] - now
            tp = true_peak_db(mix_cut) + gain_db
            if tp > loud['ceiling_dbtp']:
                short = tp - loud['ceiling_dbtp']
                gain_db -= short
                note = f'held at the {loud["ceiling_dbtp"]:g} dBTP ceiling, {short:.1f} dB short of the target'
        item['log'].append(f'[render] mix gain {gain_db:+.2f} dB' + (f' ({note})' if note else ''))
    folder = time.strftime('%Y%m%d-%H%M%S') + f"_v{item['version']:02d}"
    od = os.path.join(pdir, 'out', 'renders', folder)
    os.makedirs(od, exist_ok=True)
    item['folder'] = folder
    files, rows = [], item['planned']
    for n, row in enumerate(rows):
        if item['cancel']:
            raise RuntimeError('cancelled')
        kind, stem, name = row['kind'], row['stem'], row['name']
        if kind == 'mix':
            x, g = mix_cut, gain_db
        elif kind == 'track':
            x = part(stem)
            x = _cut(x, rate, req['range']) if x is not None else None
            g = gain_db if loud['stems_follow'] else 0.0
        else:
            x = summed([p['name'] for p in parts if p['role'] == stem])
            x = _cut(x, rate, req['range']) if x is not None else None
            g = gain_db if loud['stems_follow'] else 0.0
        if x is None or not len(x):
            files.append(dict(kind=kind, stem=stem, name=name, skipped='no audio for it on disk (render it first)'))
            item['log'].append(f'[render] {name}: skipped, no audio')
            continue
        y = x * (10 ** (g / 20))
        clipped = write_wav(os.path.join(od, name), y, rate, req['bits'], seed=n)
        f = dict(kind=kind, stem=stem, name=name, seconds=round(len(y) / rate, 3), rate=rate, bits=req['bits'],
                 gain_db=round(g, 2), lufs=round(integrated_lufs(y, rate), 1), true_peak_dbtp=round(true_peak_db(y), 1))
        if clipped:
            f['clipped_samples'] = clipped
        files.append(f)
        item['files'] = list(files)
        item['progress'] = (n + 1) / len(rows)
        item['log'].append(f"[render] wrote {name} ({f['lufs']} LUFS, {f['true_peak_dbtp']} dBTP)")
    meta = dict(version=item['version'], finished=time.time(), request=req, files=files, source=source,
                range=_range_tag(req), loudness_note=note, gain_db=round(gain_db, 2))
    with open(os.path.join(od, 'render.json'), 'w') as fh:
        json.dump(meta, fh, indent=2)
    item['files'], item['note'] = files, note
