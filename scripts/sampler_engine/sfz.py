# SPDX-License-Identifier: AGPL-3.0-or-later
"""sfz.py - read an SFZ instrument into a flat list of regions.

Headers inherit in SFZ order (<control> < <global> < <master> < <group> < <region>); `default_path` from <control>
prefixes every `sample`; `#define $X value` and `#include "file"` are honoured. Values may contain spaces (sample paths
often do), so an opcode's value runs until the next `name=` or header. Keys may be numbers or note names (c4 = 60).

Only the opcodes this engine plays are typed into the region (OPCODES). Any other opcode is kept under
`region['_ignored']` and listed by `ignored_opcodes(path)`, so a library feature the engine does not deliver is visible,
never silently assumed.
"""
import os
import re

NOTE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}

# name -> (type, default). Defaults are the SFZ 1/2 specification's own.
OPCODES = {
    'sample': (str, None), 'lokey': ('key', 0), 'hikey': ('key', 127), 'pitch_keycenter': ('key', 60),
    'lovel': (int, 1), 'hivel': (int, 127), 'volume': (float, 0.0), 'tune': (float, 0.0), 'transpose': (int, 0),
    'ampeg_attack': (float, 0.0), 'ampeg_release': (float, 0.0), 'ampeg_dynamic': (int, 0),
    'seq_length': (int, 1), 'seq_position': (int, 1), 'lorand': (float, 0.0), 'hirand': (float, 1.0),
    'sw_lokey': ('key', None), 'sw_hikey': ('key', None), 'sw_last': ('key', None), 'sw_default': ('key', None),
    'sw_label': (str, None), 'group_label': (str, None), 'offset': (int, 0), 'pan': (float, 0.0),
    'amp_veltrack': (float, 100.0), 'loop_mode': (str, None), 'loop_start': (int, None), 'loop_end': (int, None),
    'loopstart': (int, None), 'loopend': (int, None), 'default_path': (str, ''),
}
HEADERS = ('control', 'global', 'master', 'group', 'region', 'curve', 'effect', 'midi', 'sample')
_TOKEN = re.compile(r'<(\w+)>|([A-Za-z_][A-Za-z0-9_$]*)=')


def note_number(v):
    """60, '60', 'c4', 'C#4', 'db3' -> MIDI number (SFZ: c4 = 60)."""
    s = str(v).strip().lower()
    if re.fullmatch(r'-?\d+', s):
        return int(s)
    m = re.fullmatch(r'([a-g])([#b]?)(-?\d+)', s)
    if not m:
        raise ValueError(f'not a key: {v!r}')
    n = NOTE[m.group(1)] + (1 if m.group(2) == '#' else -1 if m.group(2) == 'b' else 0)
    return n + (int(m.group(3)) + 1) * 12


def _strip_comments(text):
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    return re.sub(r'//[^\n]*', ' ', text)


def _expand(path, defines, depth=0):
    if depth > 8:
        raise ValueError(f'{path}: #include nested too deep')
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
        text = _strip_comments(fh.read().replace('\r', '\n'))
    out = []
    for line in text.split('\n'):
        s = line.strip()
        m = re.match(r'#define\s+(\$\w+)\s+(.+)', s)
        if m:
            defines[m.group(1)] = m.group(2).strip()
            continue
        m = re.match(r'#include\s+"([^"]+)"', s)
        if m:
            inc = os.path.join(os.path.dirname(path), m.group(1).replace('\\', '/'))
            out.append(_expand(inc, defines, depth + 1))
            continue
        for k in sorted(defines, key=len, reverse=True):
            line = line.replace(k, defines[k])
        out.append(line)
    return '\n'.join(out)


def _tokens(text):
    """[(header, None)] and [(opcode, value)] in file order."""
    out = []
    ms = list(_TOKEN.finditer(text))
    for i, m in enumerate(ms):
        if m.group(1):
            out.append((m.group(1).lower(), None))
            continue
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        out.append((m.group(2), text[m.end():end].strip()))
    return out


def _resolve_sample(base, default_path, sample):
    rel = (default_path + sample).replace('\\', '/')
    p = os.path.normpath(os.path.join(base, rel))
    if os.path.exists(p):
        return p
    cur = base                                       # a library written on Windows: match each part case-insensitively
    for part in [x for x in rel.split('/') if x]:
        nxt = os.path.join(cur, part)
        if not os.path.exists(nxt) and os.path.isdir(cur):
            low = {n.lower(): n for n in os.listdir(cur)}
            nxt = os.path.join(cur, low.get(part.lower(), part))
        cur = nxt
    return os.path.normpath(cur)


def _typed(name, raw):
    kind = OPCODES[name][0]
    if kind == 'key':
        return note_number(raw)
    if kind is int:
        return int(float(raw))
    if kind is float:
        return float(raw)
    return raw


def parse(path):
    """Every <region> of the file as a dict of typed opcodes, inherited values filled, `sample` an absolute path."""
    path = os.path.abspath(path)
    return _flatten(_tokens(_expand(path, {})), os.path.dirname(path))


def _flatten(tokens, base):
    order = ('control', 'global', 'master', 'group')
    levels = {k: {} for k in order}
    regions, body, current = [], None, None

    def close():
        if current == 'region' and body is not None:
            merged = {}
            for lv in order:
                merged.update(levels[lv])
            merged.update(body)
            regions.append(merged)

    for name, value in tokens:
        if value is None:
            close()
            current = name
            body = None
            if name in levels:
                for lv in order[order.index(name):]:
                    levels[lv] = {}
            elif name == 'region':
                body = {}
            continue
        if current in levels:
            levels[current][name] = value
        elif current == 'region':
            body[name] = value
    close()
    out = []
    for raw in regions:
        r, ignored = {}, {}
        for k, v in raw.items():
            if k == 'key':
                n = note_number(v)
                r['lokey'] = r['hikey'] = r['pitch_keycenter'] = n
            elif k in OPCODES:
                r[k] = _typed(k, v)
            else:
                ignored[k] = v
        for k, (_t, d) in OPCODES.items():
            r.setdefault(k, d)
        if 'key' in raw:                                   # an explicit lokey/hikey/pitch_keycenter still wins over key=
            for k in ('lokey', 'hikey', 'pitch_keycenter'):
                if k in raw:
                    r[k] = note_number(raw[k])
        if not r.get('sample'):
            continue
        r['sample'] = _resolve_sample(base, r.get('default_path') or '', r['sample'])
        r['_ignored'] = ignored
        out.append(r)
    return out


def ignored_opcodes(path):
    """Sorted names of every opcode in the file this engine does not play."""
    names = set()
    for r in parse(path):
        names.update(r['_ignored'])
    return sorted(names)
