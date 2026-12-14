#!/usr/bin/env python3
"""soundbank_build.py - assemble one SoundFont 2 from licensed sample sets, with the features SF2 lacks.

The shipped General MIDI banks have one sample layer per instrument (measured: soundbank_audit.py), so loud and soft
differ only in level. This builds a bank from sample files you hold the licence for (VSCO 2 CE and VCSL are CC0, the
Iowa MIS page says "no restrictions"; see docs/REALISM-ENHANCEMENT-PLAN.md (not in the repo)), and lays out the performance features the
format has no generator for:

  round robin     one extra *bank* per variant, behind the same General MIDI program. The player honours bank select
                  (measured: two banks holding 220 Hz and 880 Hz behind program 42 returned those two pitches), so a
                  repeated note can take a different recording without moving the score's program map.
  release samples a key-off set in its own bank, keyed by the note it releases.
  legato          interval transitions in their own bank, keyed base_key + semitones upward and base_key - semitones
                  downward, as a sampled library lays them out.
  microphone sets each mic is a bank; the renderer mixes the passes (scripts/bank_performance.py).

    python scripts/soundbank_build.py <spec.json> -o assets/soundfonts/cinematic_default.sf2

spec.json
    { "name": "cinematic_default",
      "normalize": {"peak_db": -1.0},                       # optional, applied to every sample file
      "dither": {"seed": 0},                                # optional: TPDF dither when quantising to 16-bit
      "banks": {"release": 8, "legato": 9},                 # optional: where the key-off and transition sets live
      "sources": [{"id": "vsco2_ce", "licence": "CC0 1.0", "url": "...", "licence_read": true}],
      "programs": [{"bank": 0, "program": 42, "name": "Cello",
                    "round_robin": 3,                       # optional: 3 variant banks, zones name "rr": 0..2
                    "mics": [{"name": "close", "bank": 0},  # optional: one bank per microphone set
                             {"name": "room", "bank": 4, "gain_db": -6.0, "delay_ms": 12.0}],
                    "zones": [{"wav": "path.wav", "source": "vsco2_ce", "root": 48, "keys": [36, 52],
                               "vel": [1, 64], "loop": [start, end] | null, "start": 0,
                               "rr": 0, "mic": "close", "loop_xfade_ms": 0.0}],
                    "release": {"zones": [{"wav": "rel.wav", "source": "vsco2_ce", "keys": [36, 52], "vel": [1, 127]}]},
                    "legato": {"base_key": 60,
                               "zones": [{"wav": "up2.wav", "source": "vsco2_ce", "root": 60,
                                          "direction": "up", "interval": 2}]}}] }

A source with no licence, or with `licence_read` false, is refused: an unlicensed sample is all rights reserved.
Samples are PCM WAV, mono, 16/24/32-bit, one rate each. A zone's `start` is a frame offset (trimmed attack) written as
`startAddrsOffset` (generator 0); `loop_xfade_ms` equal-power crossfades the loop seam in the sample data before writing.
The layout it built is written beside the bank as `<bank>.features.json`, so the renderer reads the bank's banks rather
than a number typed twice. Nothing here reads a part name; the programs come from the spec.
"""
import json
import os
import struct
import sys
import wave

import numpy as np

GEN_START_ADDRS, GEN_KEY_RANGE, GEN_VEL_RANGE, GEN_SAMPLE_MODES = 0, 43, 44, 54
GEN_SAMPLE_ID, GEN_ROOT_KEY = 53, 58
MAX_BANK = 127                          # MIDI bank select is 14-bit, but a bank grid this wide is a mistake


class BuildError(ValueError):
    pass


def _chunk(tag, data):
    return tag + struct.pack('<I', len(data)) + data + (b'\0' if len(data) & 1 else b'')


def _list(kind, *chunks):
    body = kind + b''.join(chunks)
    return b'LIST' + struct.pack('<I', len(body)) + body


def _name(s, n=20):
    return s.encode('latin1', 'replace')[:n - 1].ljust(n, b'\0')


def read_wav(path):
    """(mono float samples, rate, source bits) of a PCM WAV. 16, 24 and 32-bit integer PCM only: a float WAV is not a
    sample set, it is a mix, and quantising it here would hide that."""
    with wave.open(path, 'rb') as w:
        if w.getnchannels() != 1:
            raise BuildError(f'{path}: samples must be mono (a stereo file is two mics, declared as two mic sets)')
        sw, rate, n = w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        return np.frombuffer(raw, '<i2').astype(np.float64) / 32768.0, rate, 16
    if sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= (1 << 23), v - (1 << 24), v)
        return v / float(1 << 23), rate, 24
    if sw == 4:
        return np.frombuffer(raw, '<i4').astype(np.float64) / float(1 << 31), rate, 32
    raise BuildError(f'{path}: {sw * 8}-bit PCM is not supported (16, 24 or 32)')


def _to_int16(x, dither=False, rng=None):
    """Quantise to the 16-bit PCM a SoundFont stores. TPDF dither at one LSB is declared in the spec: it turns the
    quantisation error of a 24-bit source into noise instead of correlated sidebands."""
    y = np.clip(x, -1.0, 32767.0 / 32768.0) * 32768.0
    if dither:
        rng = rng if rng is not None else np.random.default_rng(0)
        y = y + rng.uniform(-1.0, 1.0, y.shape) + rng.uniform(-1.0, 1.0, y.shape)
    return np.clip(np.round(y), -32768, 32767).astype('<i2')


def loop_crossfade(x, loop, ms, rate):
    """Equal-power crossfade of the loop seam: the frames just before `loop[1]` are blended into the frames at
    `loop[0]`, so the wrap has no step. Returns x with the head of the loop replaced."""
    n = min(int(rate * ms / 1000.0), loop[0], loop[1] - loop[0])
    if n < 2:
        return x
    x = x.copy()
    t = np.linspace(0.0, np.pi / 2.0, n)
    head = x[loop[0]:loop[0] + n]
    tail = x[loop[1] - n:loop[1]]
    x[loop[0]:loop[0] + n] = head * np.cos(t) + tail * np.sin(t)
    return x


def _prepare(path, normalize, dither, rng):
    """(int16 samples, rate, loop-able frame count) for one sample file, normalised and quantised."""
    x, rate, bits = read_wav(path)
    if normalize and normalize.get('peak_db') is not None:
        peak = float(np.max(np.abs(x))) if len(x) else 0.0
        if peak > 0:
            x = x * (10 ** (float(normalize['peak_db']) / 20.0) / peak)
    return _to_int16(x, dither and bits > 16, rng), rate, x


def check_sources(spec):
    ids = {}
    for src in spec.get('sources', []):
        if not src.get('licence') or not src.get('licence_read'):
            raise BuildError(f'source "{src.get("id", "?")}" has no read licence: an unlicensed sample is all rights reserved')
        ids[src['id']] = src
    for prog in spec['programs']:
        groups = [('zones', prog.get('zones') or [])]
        for extra in ('release', 'legato'):
            if isinstance(prog.get(extra), dict):
                groups.append((extra, prog[extra].get('zones') or []))
        for where, zones in groups:
            for z in zones:
                if z.get('source') not in ids:
                    raise BuildError(f'program "{prog["name"]}" {where} uses source "{z.get("source")}", '
                                     f'which the spec does not declare')
    return ids


BANK_KEYS = ('release', 'legato')
PROGRAM_KEYS = ('bank', 'program', 'name', 'zones', 'round_robin', 'mics', 'release', 'legato')
ZONE_KEYS = ('wav', 'source', 'root', 'keys', 'vel', 'loop', 'start', 'rr', 'mic', 'loop_xfade_ms',
             'direction', 'interval')


def check_layout(spec):
    """Everything the binary writer would otherwise turn into a silent defect: an unknown key, a bank out of range,
    a round-robin index that names no variant, a mic that is not declared, a start offset past the loop."""
    unknown = sorted(set(spec) - {'name', 'sources', 'programs', 'normalize', 'dither', 'banks'})
    if unknown:
        raise BuildError(f'spec: unknown key(s) {", ".join(unknown)}')
    reserved = {}
    for k in BANK_KEYS:
        b = (spec.get('banks') or {}).get(k)
        if b is not None:
            if not isinstance(b, int) or not 0 <= b <= MAX_BANK:
                raise BuildError(f'banks.{k} must be an integer 0..{MAX_BANK}')
            reserved[k] = b
    if len(set(reserved.values())) != len(reserved):
        raise BuildError('banks.release and banks.legato must be different banks')
    for prog in spec['programs']:
        bad = sorted(set(prog) - set(PROGRAM_KEYS))
        if bad:
            raise BuildError(f'program "{prog.get("name", "?")}": unknown key(s) {", ".join(bad)}')
        for need in ('bank', 'program', 'name', 'zones'):
            if need not in prog:
                raise BuildError(f'program "{prog.get("name", "?")}" has no "{need}"')
        nrr = int(prog.get('round_robin') or 1)
        if nrr < 1:
            raise BuildError(f'program "{prog["name"]}": round_robin must be 1 or more')
        mics = prog.get('mics') or []
        names = [str(m.get('name')) for m in mics]
        if len(set(names)) != len(names):
            raise BuildError(f'program "{prog["name"]}": two mic sets share a name')
        groups = [('zones', prog['zones'])] + [(k, (prog.get(k) or {}).get('zones') or []) for k in ('release', 'legato')]
        for where, zones in groups:
            for z in zones:
                zb = sorted(set(z) - set(ZONE_KEYS))
                if zb:
                    raise BuildError(f'program "{prog["name"]}" {where}: zone has unknown key(s) {", ".join(zb)}')
                needs = ['wav', 'vel'] + ([] if where == 'legato' else ['keys'])
                for need in needs:
                    if need not in z:
                        raise BuildError(f'program "{prog["name"]}" {where}: zone has no "{need}" '
                                         f'(every zone declares its own wav and velocity range)')
        for z in prog['zones']:
            if nrr > 1:
                if 'rr' not in z:
                    raise BuildError(f'program "{prog["name"]}": round_robin {nrr} needs an "rr" index on every zone')
                if not 0 <= int(z['rr']) < nrr:
                    raise BuildError(f'program "{prog["name"]}": zone rr {z["rr"]} outside 0..{nrr - 1}')
            if mics:
                if z.get('mic') not in names:
                    raise BuildError(f'program "{prog["name"]}": every zone of a bank with mic sets must name one '
                                     f'({", ".join(names)})')
            if z.get('start') and z.get('loop') and int(z['start']) >= int(z['loop'][0]):
                raise BuildError(f'program "{prog["name"]}": start offset {z["start"]} is past the loop start '
                                 f'{z["loop"][0]}: the loop would never be reached')
        for mic in mics:
            b = mic.get('bank')
            if not isinstance(b, int) or not 0 <= b <= MAX_BANK:
                raise BuildError(f'program "{prog["name"]}": mic "{mic.get("name")}" needs a bank 0..{MAX_BANK}')
        for k in ('release', 'legato'):
            if prog.get(k) is not None and k not in reserved:
                raise BuildError(f'program "{prog["name"]}" declares {k} samples but the spec names no banks.{k}')
        if prog.get('legato') is not None and not isinstance(prog['legato'], dict):
            raise BuildError(f'program "{prog["name"]}": legato must be an object with base_key and zones')
        for z in (prog.get('legato') or {}).get('zones') or []:
            if z.get('direction') not in ('up', 'down'):
                raise BuildError(f'program "{prog["name"]}": a legato zone needs direction "up" or "down"')
            if not isinstance(z.get('interval'), int) or not 1 <= z['interval'] <= 24:
                raise BuildError(f'program "{prog["name"]}": a legato zone needs an integer interval 1..24')
    return reserved


def _bank_grid(prog, reserved):
    """{bank number: [zones]} for one program: a grid of microphone sets by round-robin variant. The first mic of the
    first variant sits on the program's own bank, so a program with neither feature writes exactly the bank it did."""
    mics = prog.get('mics') or []
    nrr = int(prog.get('round_robin') or 1)
    nmic = max(len(mics), 1)
    base = int(prog['bank'])
    mnames = [str(m['name']) for m in mics]
    grid = {}
    for z in prog['zones']:
        mi = mnames.index(z['mic']) if mics else 0
        ri = int(z.get('rr', 0)) if nrr > 1 else 0
        bank = base + ri * nmic + mi
        grid.setdefault(bank, []).append(z)
    used = set(grid) | set(reserved.values())
    if max(used) > MAX_BANK:
        raise BuildError(f'program "{prog["name"]}": the bank grid reaches {max(used)}, above {MAX_BANK}')
    if set(grid) & set(reserved.values()):
        raise BuildError(f'program "{prog["name"]}": a sample bank collides with banks.release/legato '
                         f'({", ".join(str(b) for b in sorted(set(reserved.values()) & set(grid)))})')
    return grid


def _zone_gens(z, sample_index, base_dir):
    """[(generator, low value, high value or None)] for one zone. A range generator is (op, lo, hi); every other
    one is (op, amount, None), so the writer has one shape to pack."""
    gens = [(GEN_KEY_RANGE, int(z['keys'][0]), int(z['keys'][1])),
            (GEN_VEL_RANGE, int(z['vel'][0]), int(z['vel'][1]))]
    if z.get('loop'):
        gens.append((GEN_SAMPLE_MODES, 1, None))
    gens.append((GEN_ROOT_KEY, int(z.get('root', 60)), None))
    if int(z.get('start') or 0):
        gens.append((GEN_START_ADDRS, int(z['start']), None))
    gens.append((GEN_SAMPLE_ID, sample_index[os.path.join(base_dir, z['wav'])], None))
    return gens


def _instrument(zones, sample_index, base_dir, gen_base):
    """(ibag, igen) entries for one instrument: a bag per zone, its generators, then the terminal bag.

    `gen_base` is where this instrument's generators start in the file's `igen` list. A bag's `instGenNdx` is absolute,
    so a local index here made every preset after the first point at the first instrument's generators: it rendered
    silence, and three programs crashed the player."""
    ibag, igen = [], []
    for z in zones:
        ibag.append(struct.pack('<HH', gen_base + len(igen), 0))
        for op, amt, hi in _zone_gens(z, sample_index, base_dir):
            igen.append(struct.pack('<Hh', op, amt) if hi is None else struct.pack('<Hbb', op, amt, hi))
    return ibag, igen


def build_bank(spec, base_dir='.'):
    """(SoundFont bytes, layout sidecar) for a spec."""
    check_sources(spec)
    reserved = check_layout(spec)
    normalize = spec.get('normalize') or {}
    dither = spec.get('dither') or {}
    rng = np.random.default_rng(int(dither.get('seed', 0)))

    smpl, shdr, sample_index = bytearray(), [], {}
    # ---- samples: read once per file, normalise, crossfade a declared loop seam, quantise ------------------------
    for prog in spec['programs']:
        every = list(prog.get('zones') or [])
        for k in ('release', 'legato'):
            every += list((prog.get(k) or {}).get('zones') or [])
        for z in every:
            wav = os.path.join(base_dir, z['wav'])
            if wav in sample_index:
                continue
            lp = z.get('loop')
            if lp and z.get('loop_xfade_ms'):
                xf, rate, bits = read_wav(wav)                       # crossfade in float, before quantising
                xf = loop_crossfade(np.clip(xf, -1.0, 1.0), [int(lp[0]), int(lp[1])], float(z['loop_xfade_ms']), rate)
                if normalize and normalize.get('peak_db') is not None:
                    peak = float(np.max(np.abs(xf))) if len(xf) else 0.0
                    if peak > 0:
                        xf = xf * (10 ** (float(normalize['peak_db']) / 20.0) / peak)
                data = _to_int16(xf, bool(dither) and bits > 16, rng)
            else:
                data, rate, _bits = _prepare(wav, normalize, bool(dither), rng)
            start = len(smpl) // 2
            smpl += data.tobytes() + bytes(2 * 46)             # 46 zero points after every sample (SF2 2.04 rule)
            loop = [int(v) for v in (lp or [0, 0])]
            shdr.append(struct.pack('<20sIIIIIBbHH', _name(os.path.splitext(os.path.basename(wav))[0]),
                                    start, start + len(data), start + loop[0], start + loop[1], rate,
                                    int(z.get('root', 60)), 0, 0, 1))
            sample_index[wav] = len(shdr) - 1
    shdr.append(struct.pack('<20sIIIIIBbHH', _name('EOS'), 0, 0, 0, 0, 0, 0, 0, 0, 0))

    phdr, pbag, pgen, inst, ibag, igen = [], [], [], [], [], []
    layout_programs, layout_mics = {}, None

    def add_preset(name, program, bank, zones):
        ib, ig = _instrument(zones, sample_index, base_dir, len(igen))
        ibag.extend(ib)
        igen.extend(ig)
        inst.append(struct.pack('<20sH', _name(name), len(ibag) - len(ib)))
        phdr.append(struct.pack('<20sHHHIII', _name(name), int(program), int(bank), len(pbag), 0, 0, 0))
        pbag.append(struct.pack('<HH', len(pgen), 0))
        pgen.append(struct.pack('<HH', 41, len(inst) - 1))      # 41: the preset plays this instrument

    for prog in spec['programs']:
        grid = _bank_grid(prog, reserved)
        mics = prog.get('mics') or []
        mnames = [str(m['name']) for m in mics]
        nrr = int(prog.get('round_robin') or 1)
        rr_banks = sorted({b for b, zs in grid.items()})
        for bank, zones in sorted(grid.items()):
            add_preset(prog['name'], prog['program'], bank, zones)
        entry = {'bank': int(prog['bank']), 'rr_banks': sorted({int(prog['bank']) + r * max(len(mics), 1)
                                                              for r in range(nrr)})}
        if mics:
            entry['mics'] = [dict(name=str(m['name']), bank=int(prog['bank']) + i,
                                  gain_db=float(m.get('gain_db', 0.0)), delay_ms=float(m.get('delay_ms', 0.0)),
                                  hpf_hz=m.get('hpf_hz'), lpf_hz=m.get('lpf_hz')) for i, m in enumerate(mics)]
            if layout_mics is None:
                layout_mics = entry['mics']
        layout_programs[str(int(prog['program']))] = entry
        rel = (prog.get('release') or {}).get('zones') or []
        if rel:
            add_preset(f"{prog['name']} rel", prog['program'], reserved['release'], rel)
        leg = (prog.get('legato') or {})
        legz = leg.get('zones') or []
        if legz:
            base = int(leg.get('base_key', 60))
            keys = []
            for z in legz:
                step = int(z['interval']) * (1 if z['direction'] == 'up' else -1)
                key = base + step
                if not 0 <= key <= 127:
                    raise BuildError(f'program "{prog["name"]}": legato {z["direction"]} {z["interval"]} from base key '
                                     f'{base} is key {key}, outside 0..127')
                keys.append(dict(z, keys=[key, key]))
            add_preset(f"{prog['name']} legato", prog['program'], reserved['legato'], keys)

    phdr.append(struct.pack('<20sHHHIII', _name('EOP'), 0, 0, len(pbag), 0, 0, 0))
    pbag.append(struct.pack('<HH', len(pgen), 0))
    pgen.append(struct.pack('<HH', 0, 0))
    inst.append(struct.pack('<20sH', _name('EOI'), len(ibag)))
    ibag.append(struct.pack('<HH', len(igen), 0))
    igen.append(struct.pack('<HH', 0, 0))

    pmod = struct.pack('<HHhHH', 0, 0, 0, 0, 0)
    imod = struct.pack('<HHhHH', 0, 0, 0, 0, 0)
    info = _list(b'INFO', _chunk(b'ifil', struct.pack('<HH', 2, 4)), _chunk(b'isng', b'EMU8000\0'),
                 _chunk(b'INAM', spec.get('name', 'built').encode('latin1', 'replace') + b'\0'),
                 _chunk(b'ICOP', ('; '.join(f"{s['id']} {s['licence']}" for s in spec.get('sources', []))
                                  ).encode('latin1', 'replace') + b'\0'))
    sdta = _list(b'sdta', _chunk(b'smpl', bytes(smpl)))
    pdta = _list(b'pdta', _chunk(b'phdr', b''.join(phdr)), _chunk(b'pbag', b''.join(pbag)), _chunk(b'pmod', pmod),
                 _chunk(b'pgen', b''.join(pgen)), _chunk(b'inst', b''.join(inst)), _chunk(b'ibag', b''.join(ibag)),
                 _chunk(b'imod', imod), _chunk(b'igen', b''.join(igen)), _chunk(b'shdr', b''.join(shdr)))
    body = b'sfbk' + info + sdta + pdta
    data = b'RIFF' + struct.pack('<I', len(body)) + body

    layout = {'bank': spec.get('name', 'built'), 'ifil': '2.04', 'programs': layout_programs}
    if 'release' in reserved:
        layout['release'] = {'bank': reserved['release'], 'program_offset': 0}
    if 'legato' in reserved:
        base = int((spec['programs'][0].get('legato') or {}).get('base_key', 60))
        layout['legato'] = {'bank': reserved['legato'], 'base_key': base}
    if layout_mics:
        layout['mics'] = layout_mics
    return data, layout


def build(spec, base_dir='.'):
    """The bytes of the SoundFont for a spec (the layout is `build_bank`)."""
    return build_bank(spec, base_dir)[0]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('spec')
    ap.add_argument('-o', '--out', required=True)
    a = ap.parse_args(argv)
    with open(a.spec, encoding='utf-8') as fh:
        spec = json.load(fh)
    data, layout = build_bank(spec, os.path.dirname(os.path.abspath(a.spec)))
    with open(a.out, 'wb') as fh:
        fh.write(data)
    side = os.path.splitext(a.out)[0] + '.features.json'
    with open(side, 'w', encoding='utf-8') as fh:
        json.dump(layout, fh, indent=2)
        fh.write('\n')
    feats = [k for k in ('release', 'legato', 'mics') if k in layout]
    rr = sum(1 for e in layout['programs'].values() if len(e.get('rr_banks') or []) > 1)
    print(f'wrote {a.out} ({len(data) / 1e6:.1f} MB, {len(spec["programs"])} programs, '
          f'{rr} with round robin{", " + ", ".join(feats) if feats else ""})')
    print(f'wrote {side} (the layout the renderer reads)')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except BuildError as exc:
        sys.stderr.write(f'soundbank_build: {exc}\n')
        sys.exit(2)
