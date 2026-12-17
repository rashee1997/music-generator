"""The vocal arranger (format "vocal_arrangement/1"): several singers on one timeline, each a vocals preset singing its
own line with its own words, written as JSON an AI can write and a person can drag.

An arrangement is not a preset of the engine: it is a sketch of score parts. Each singer is one score track to be
(name, voice = a vocals preset, role, notes with `syl` and `lyric`). The arranger renders each singer through the same
path the Vocal designer hears (designer.audition, kind "vocal"), so a line sounds as the render will sing it. Its
`gain_db` and `pan` are for listening here only: "Send to score" writes the parts' notes and voices, and the mix preset
places them (no inline mix values in a score, AGENTS.md section 1).

Lyrics: `lyric` is what a person reads (notation shows it); `syl` is what the engine sings, a syllable of its own
inventory ("la", "shai", "dom": [consonant] + vowel [+ vowel] [+ coda], vocal_engine.performance.expand_syllable).
`sung_as` proposes a `syl` for a written syllable by its spelling. It is a spelling rule, not a dictionary: it is a
starting value the person corrects by ear.
"""
import json
import os
import re

from common import _load_json, write_all
from projects import pick_score, project_dir
import roles

FORMAT = 'vocal_arrangement/1'
FOLDER = os.path.join('presets', 'vocal_arrangements')
MAX_SINGERS, MAX_NOTES, MAX_BEATS = 12, 1024, 512
TOP_KEYS = {'format', 'name', 'about', 'bpm', 'key', 'singers', 'for_an_ai'}
SINGER_KEYS = {'name', 'voice', 'role', 'why', 'gain_db', 'pan', 'mute', 'notes', 'dynamics'}
NOTE_EXTRA = {'syl', 'lyric', 'breath', 'vowel', 'consonant', 'style', 'art',
              'c', 'gl', 'gs', 'vib_cents', 'vib_hz', 'vib_delay', 'attack', 'release', 'bend', 'orn'}
NOTE_NUM = {'breath', 'c', 'gl', 'gs', 'vib_cents', 'vib_hz', 'vib_delay', 'attack', 'release'}   # numbers; the rest are words
GAIN_DB, PAN = (-24.0, 12.0), (-1.0, 1.0)
NAME = re.compile(r'^[a-z][a-z0-9_]{1,47}$')
GENERIC = re.compile(r'^(singer|voice|vocal|part|track|new|my|untitled|copy)(_?\d+)?$|_(copy|mine|new)$|^my_')
SCALES = {
    'major': (0, 2, 4, 5, 7, 9, 11), 'minor': (0, 2, 3, 5, 7, 8, 10), 'harmonic_minor': (0, 2, 3, 5, 7, 8, 11),
    'dorian': (0, 2, 3, 5, 7, 9, 10), 'phrygian': (0, 1, 3, 5, 7, 8, 10), 'lydian': (0, 2, 4, 6, 7, 9, 11),
    'mixolydian': (0, 2, 4, 5, 7, 9, 10), 'pentatonic_major': (0, 2, 4, 7, 9), 'pentatonic_minor': (0, 3, 5, 7, 10),
}
TONICS = {'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'D#': 3, 'Eb': 3, 'E': 4, 'F': 5, 'F#': 6, 'Gb': 6, 'G': 7, 'G#': 8,
          'Ab': 8, 'A': 9, 'A#': 10, 'Bb': 10, 'B': 11}
# harmony moves in scale steps (a third above is 2 steps), with the octave as 12 semitones
INTERVALS = {'third_above': 2, 'third_below': -2, 'fourth_above': 3, 'fifth_above': 4, 'fifth_below': -4,
             'sixth_above': 5, 'sixth_below': -5, 'octave_above': 'o+', 'octave_below': 'o-', 'unison': 0}
# spelling -> engine vowels: the common English spellings, longest first (a spelling rule, not a dictionary)
SPELLING = (('ï', ('a', 'i')), ('ee', ('i',)), ('ea', ('i',)), ('ie', ('i',)), ('ei', ('e', 'i')), ('ey', ('e', 'i')),
            ('ai', ('e', 'i')), ('ay', ('e', 'i')), ('oo', ('u',)), ('ou', ('a', 'u')), ('ow', ('o', 'u')),
            ('oa', ('o',)), ('oi', ('o', 'i')), ('oy', ('o', 'i')), ('au', ('o',)), ('aw', ('o',)), ('ue', ('u',)),
            ('ew', ('u',)), ('a', ('a',)), ('e', ('e',)), ('i', ('i',)), ('o', ('o',)), ('u', ('u',)), ('y', ('i',)))
VOWEL_LETTERS = 'aeiouyï'      # ï: the 'igh' / final 'y' of light, my (written as a+i)
HELP = {
    'singers': f'1 to {MAX_SINGERS} singers: {{name (a real part name: lead_soprano, low_drone_bass), voice (a vocals '
               'preset), role, why, gain_db -24..12 and pan -1..1 (heard here only), mute, notes, dynamics}',
    'notes': '[[beat, beats, midi, velocity 0..1, {syl, lyric, breath, vowel, consonant, style, art, c, gl, gs, vib_cents, '
             'vib_hz, vib_delay, attack, release}], ...]: syl is what the engine sings, lyric what a reader sees. midi may be '
             'fractional (64.3 is E4 30 cents sharp) or keep a whole midi with c (cents off it) for a shruti or a neutral third; '
             'gl starts the note that many cents off and slides in over gs seconds (default 0.24), a scoop or a meend; '
             'vib_cents 0 holds a note plain; bend is [[ms, cents], ...] added to the note (negative ms counts from its end), '
             'orn names an ornament (kampita, jaru_up, nokku, meend, kan, murki, sob_droop, qafla, sean_nos_cut, kobushi, ...) '
             'or {name, cents, ms} to set its reach and speed',
    'key': '{tonic: C..B with # or b, scale: ' + ', '.join(SCALES) + '}: what harmonize moves along',
}


def _cfg():
    from vocal_engine import config as vcfg
    return vcfg.resolve()[0]


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def syl_problem(syl, cfg=None):
    """None when the engine can sing `syl`, else its own message."""
    from vocal_engine import performance as pf
    try:
        pf.expand_syllable({'syl': syl}, cfg or _cfg())
        return None
    except ValueError as exc:
        return str(exc)


def _letters(word):
    """The spelling with English letter pairs written as the sounds the inventory names (ph -> f, ck -> k, soft c -> s)."""
    w = re.sub(r'[^a-z]', '', str(word).lower())
    w = w.replace('igh', 'ï')
    w = re.sub(r'(?<=[^aeiou])y$', 'ï', w) if re.search(r'[aeiou]', w) is None else w   # my, sky, fly
    w = 'ï' if w == 'eye' else w
    for a, b in (('ph', 'f'), ('wh', 'w'), ('ck', 'k'), ('gh', ''), ('qu', 'kw'), ('x', 'ks'), ('q', 'k')):
        w = w.replace(a, b)
    w = re.sub(r'^kn', 'n', re.sub(r'^wr', 'r', w))
    w = re.sub(r'c(?=[eiy])', 's', w)
    return re.sub(r'c(?!h)', 'k', w)


def _vowels_of(cluster):
    out, i = [], 0
    while i < len(cluster):
        for sp, vs in SPELLING:
            if cluster.startswith(sp, i):
                out += list(vs)
                i += len(sp)
                break
        else:
            i += 1
    return out[:2] or ['a']


def _consonant(cluster, inv, last=False):
    """The one consonant of a cluster the engine sings: the longest inventory sound at its start (onset) or end (coda)."""
    if not cluster:
        return ''
    cands = [c for c in inv if (cluster.endswith(c) if last else cluster.startswith(c))]
    if not cands:
        cands = [c for c in inv if c in cluster]
    return max(cands, key=len, default='')


def sung_as(written, cfg=None):
    """A `syl` the engine sings for one written syllable ("grace" -> "gres"... "gre" + "s"), checked by the engine."""
    cfg = cfg or _cfg()
    inv = [k for k in ((cfg.get('consonants') or {}).get('inventory') or {}) if not k.startswith('_')]
    w = _letters(written)
    if not w:
        return 'a'
    long = False
    m = re.fullmatch(r'(.*[aeiouyï].*?[^aeiouyï])e([sd]?)', w)
    if m and len(w) > 2:
        w = m.group(1) + m.group(2)                     # a silent final e: "grace", "shine", "comes" (the vowel before it is long)
        long = True
    if w.startswith('y') and len(w) > 1 and w[1] in VOWEL_LETTERS:
        head, rest = 'y', w[1:]
    else:
        m = re.match(r'[^aeiouyï]*', w)
        head, rest = m.group(0), w[len(m.group(0)):]
    m = re.match(r'[aeiouyï]*', rest)
    vcl, tail = m.group(0), rest[len(m.group(0)):]
    if vcl and tail.startswith('w') and (len(tail) == 1 or tail[1] not in VOWEL_LETTERS):
        vcl, tail = vcl + 'w', tail[1:]                 # how, saw, new: the w belongs to the vowel
    if long and len(vcl) == 1 and vcl in 'aioue':
        vcl = {'a': 'ai', 'i': 'ï', 'o': 'o', 'u': 'u', 'e': 'ee'}[vcl]
    onset, coda = _consonant(head, inv), _consonant(tail, inv, last=False)
    vs = _vowels_of(vcl)
    for cand in (onset + ''.join(vs) + coda, onset + ''.join(vs), onset + vs[0] + coda, onset + vs[0], vs[0], 'a'):
        if cand and syl_problem(cand, cfg) is None:
            return cand
    return 'a'


def split_lyrics(text):
    """Written syllables in order, one per note. "a-maz-ing grace" -> a, maz, ing, grace; "_" holds the vowel before
    (a melisma); a word of several vowel groups with no hyphen is split before its consonant(s)."""
    return [w for w, _ in _split(text)]


def _split(text):
    """[(written, spelling to sing)]: a final "y" after another syllable of the word is sung "ee" (hap-py)."""
    out = []
    for word in re.findall(r"[\w'-]+|_", str(text or '')):
        if word == '_':
            out.append(('_', '_'))
            continue
        parts = [p for p in word.split('-') if p]
        pieces = _auto_split(parts[0]) if len(parts) == 1 else parts
        for k, p in enumerate(pieces):
            out.append((p, p[:-1] + 'ee' if k and re.fullmatch(r'[^aeiouy]+y', p.lower()) else p))
    return out


def _auto_split(word):
    w = word.lower()
    groups = [m.start() for m in re.finditer(r'[aeiouy]+', w)]
    if len(groups) < 2 or (len(groups) == 2 and re.search(r'[^aeiouy]e[sd]?$', w)):
        return [word]
    cuts = []
    for g in groups[1:]:
        k = g
        while k > 0 and w[k - 1] not in VOWEL_LETTERS:
            k -= 1
        run = g - k                                      # consonants between two vowel groups
        cuts.append(g - 1 if run >= 1 else g)            # one consonant goes with the next syllable
        if run >= 2:
            cuts[-1] = k + 1                             # two or more: split after the first
    pieces, a = [], 0
    for c in cuts:
        if c > a:
            pieces.append(word[a:c])
            a = c
    pieces.append(word[a:])
    return [p for p in pieces if p]


def lyrics(body):
    """{text, notes} -> notes with `lyric` and `syl` set in order; a "_" note keeps the vowel before it."""
    cfg = _cfg()
    pairs = _split(body.get('text'))
    sylls = [w for w, _ in pairs]
    notes = body.get('notes') or []
    if not isinstance(notes, list):
        raise ValueError('notes: a list')
    out, prev_v = [], 'a'
    for i, n in enumerate(sorted(notes, key=lambda n: n[0])):
        n = list(n[:4]) + [dict(n[4]) if len(n) > 4 and isinstance(n[4], dict) else {}]
        x = n[4]
        x.pop('syl', None)
        x.pop('lyric', None)
        if i < len(sylls):
            w = sylls[i]
            if w == '_':
                x['syl'] = prev_v
                x['lyric'] = '_'
            else:
                x['lyric'] = w
                x['syl'] = sung_as(pairs[i][1], cfg)
                prev_v = _vowel_tail(x['syl'], cfg)
        if not x:
            n = n[:4]
        out.append(n)
    return dict(notes=out, syllables=sylls, unused=max(0, len(sylls) - len(notes)),
                silent_notes=max(0, len(notes) - len(sylls)))


def _vowel_tail(syl, cfg):
    from vocal_engine import performance as pf
    v = pf.expand_syllable({'syl': syl}, cfg).get('vowel', 'a')
    return (v[-1] if isinstance(v, list) and v[-1] else v[0] if isinstance(v, list) else v) or 'a'


def _scale(key):
    key = key or {}
    tonic = TONICS.get(str(key.get('tonic') or 'C'))
    scale = SCALES.get(str(key.get('scale') or 'major'))
    if tonic is None or scale is None:
        raise ValueError(f'key: tonic one of {", ".join(TONICS)}, scale one of {", ".join(SCALES)}')
    return tonic, scale


def _shift(p, steps, tonic, scale):
    """p moved `steps` scale degrees; a chromatic note keeps its offset from the degree under it."""
    rel = (p - tonic) % 12
    deg = max(i for i, s in enumerate(scale) if s <= rel)
    off = rel - scale[deg]
    base = p - rel
    n = len(scale)
    d = deg + steps
    octs, d = divmod(d, n)
    return base + 12 * octs + scale[d] + off


def harmonize(body):
    """{notes, interval, key, range?: [lo, hi] midi} -> notes moved along the key's scale, words kept. A note outside the
    range moves by octaves into it."""
    iv = body.get('interval')
    if iv not in INTERVALS:
        raise ValueError(f'interval: one of {", ".join(INTERVALS)}')
    tonic, scale = _scale(body.get('key'))
    lo, hi = (body.get('range') or [0, 127])[:2]
    out = []
    for n in body.get('notes') or []:
        p = int(n[2])
        step = INTERVALS[iv]
        q = p + 12 if step == 'o+' else p - 12 if step == 'o-' else _shift(p, step, tonic, scale)
        while q < lo and q + 12 <= hi:
            q += 12
        while q > hi and q - 12 >= lo:
            q -= 12
        out.append([n[0], n[1], max(0, min(127, q)), *n[3:]])
    return dict(notes=out)


def _voices(pid):
    """The vocals presets a singer can name: the project's, the person's library and the shipped set."""
    import designer
    import presets
    return designer._with_project(project_dir(pid), lambda: {n: p for n, p in presets.load('vocals').items() if isinstance(p, dict)})


def shape_problem(k, v):
    """What is wrong with a note's bend ([[ms, cents], ...]) or orn (a name, or {name, cents?, ms?}), or None."""
    if k == 'bend':
        if not (isinstance(v, list) and 1 <= len(v) <= 32 and all(isinstance(q, list) and len(q) == 2 and _num(q[0])
                                                                  and _num(q[1]) and abs(q[1]) <= 1200 for q in v)):
            return '[[ms, cents], ...]: 1 to 32 points, cents within ±1200, a negative ms counts from the note end'
        return None
    from vocal_engine import data as vdata
    names = vdata.ornaments()
    spec = v if isinstance(v, dict) else {'name': v}
    if spec.get('name') not in names:
        return f'one of {", ".join(sorted(names))}, or {{name, cents, ms}}'
    if set(spec) - {'name', 'cents', 'ms'} or not all(_num(spec[q]) for q in ('cents', 'ms') if q in spec):
        return '{name, cents (its reach), ms (a time scale, 1 = as written)}'
    return None


def problems(arr, pid=None):
    """Every problem of an arrangement, each naming the field; [] when the engine can sing it."""
    out = []
    if not isinstance(arr, dict):
        return ['an arrangement is a JSON object']
    for k in arr:
        if k not in TOP_KEYS:
            out.append(f'unknown key "{k}" (keys: {", ".join(sorted(TOP_KEYS))})')
    if arr.get('format', FORMAT) != FORMAT:
        out.append(f'format: "{FORMAT}"')
    name = arr.get('name') or ''
    if name and (not NAME.match(name) or GENERIC.search(name)):
        out.append(f'name "{name}": lowercase words that say what it is (dawn_chant_trio, not my_choir)')
    bpm = arr.get('bpm', 96)
    if not _num(bpm) or not 30 <= bpm <= 260:
        out.append('bpm: 30..260')
    if arr.get('key') is not None:
        try:
            _scale(arr['key'])
        except ValueError as exc:
            out.append(str(exc))
    singers = arr.get('singers')
    if not isinstance(singers, list) or not 1 <= len(singers) <= MAX_SINGERS:
        return out + [f'singers: 1 to {MAX_SINGERS}']
    voices = _voices(pid) if pid else None
    cfg, seen = _cfg(), set()
    for i, s in enumerate(singers):
        w = f'singers[{i}]'
        if not isinstance(s, dict):
            out.append(f'{w}: an object')
            continue
        for k in s:
            if k not in SINGER_KEYS:
                out.append(f'{w}: unknown key "{k}" (keys: {", ".join(sorted(SINGER_KEYS))})')
        sn = s.get('name') or ''
        if not NAME.match(sn) or GENERIC.search(sn):
            out.append(f'{w}.name "{sn}": a real part name that says who sings what (alto_answer, low_drone_bass), not singer2')
        elif sn in seen:
            out.append(f'{w}.name "{sn}" is used twice')
        seen.add(sn)
        if not isinstance(s.get('voice'), str) or not s['voice']:
            out.append(f'{w}.voice: a vocals preset name')
        elif voices is not None and s['voice'] not in voices:
            out.append(f'{w}.voice "{s["voice"]}" is not a vocals preset of this project or the shipped set')
        if s.get('role') is not None:
            try:
                roles.canonical(s['role'])
            except Exception as exc:
                out.append(f'{w}.role: {exc}')
        for k, (lo, hi) in (('gain_db', GAIN_DB), ('pan', PAN)):
            if k in s and (not _num(s[k]) or not lo <= s[k] <= hi):
                out.append(f'{w}.{k}: {lo:g}..{hi:g}')
        notes = s.get('notes')
        if not isinstance(notes, list) or len(notes) > MAX_NOTES:
            out.append(f'{w}.notes: a list of at most {MAX_NOTES} notes')
            continue
        for j, n in enumerate(notes):
            nw = f'{w}.notes[{j}]'
            if not isinstance(n, list) or len(n) < 4 or not all(_num(x) for x in n[:4]):
                out.append(f'{nw}: [beat, beats, midi, velocity, {{syl, lyric}}?]')
                continue
            t, d, p, v = n[:4]
            if not (0 <= t <= MAX_BEATS and 0 < d <= 64 and 0 <= p <= 127 and 0 < v <= 1):
                out.append(f'{nw}: beat 0..{MAX_BEATS}, beats > 0, midi 0..127, velocity 0..1')
            x = n[4] if len(n) > 4 else {}
            if not isinstance(x, dict):
                out.append(f'{nw}: the 5th element is {{syl, lyric, ...}}')
                continue
            for k in x:
                if k not in NOTE_EXTRA:
                    out.append(f'{nw}: unknown key "{k}" (keys: {", ".join(sorted(NOTE_EXTRA))})')
                elif k in NOTE_NUM and not _num(x[k]):
                    out.append(f'{nw}.{k}: a number')
            for k in ('bend', 'orn'):
                if k in x:
                    bad = shape_problem(k, x[k])
                    if bad:
                        out.append(f'{nw}.{k}: {bad}')
            for k, lo, hi in (('c', -100, 100), ('gl', -1200, 1200), ('gs', 0.01, 4), ('vib_cents', 0, 300), ('vib_hz', 0, 12)):
                if _num(x.get(k)) and not lo <= x[k] <= hi:
                    out.append(f'{nw}.{k}: {lo:g}..{hi:g}')
            if x.get('syl'):
                bad = syl_problem(x['syl'], cfg)
                if bad:
                    out.append(f'{nw}.syl: {bad}')
        dyn = s.get('dynamics')
        if dyn is not None and not (isinstance(dyn, list) and all(isinstance(q, list) and len(q) == 2 and _num(q[0]) and _num(q[1]) and 0 <= q[1] <= 1.5 for q in dyn)):
            out.append(f'{w}.dynamics: [[beat, 0..1.5], ...]')
    return out


def check(pid, body):
    return dict(problems=problems(body.get('arrangement'), pid))


def singer(pid, body):
    """{singer, bpm} -> WAV of one singer's line, sung by the engine dry (designer.audition, kind vocal)."""
    import designer
    s, bpm = body.get('singer') or {}, float(body.get('bpm') or 96)
    bad = problems({'bpm': bpm, 'singers': [s]}, pid)
    if bad:
        raise ValueError('; '.join(bad[:6]))
    if not s.get('notes'):
        raise ValueError(f'{s.get("name")}: no notes to sing')
    preset = designer.start(pid, {'kind': 'vocal', 'from': s['voice']})['preset']
    notes = [list(n[:4]) + ([n[4]] if len(n) > 4 and n[4] else []) for n in s['notes']]
    t0 = min(n[0] for n in notes)
    notes = [[n[0] - t0, *n[1:]] for n in notes]          # rendered from its first note; the browser places it at t0
    req = {'kind': 'vocal', 'preset': preset, 'notes': notes, 'bpm': bpm, 'role': s.get('role') or preset.get('role') or 'melody'}
    if s.get('dynamics'):
        req['expression'] = [[max(0.0, b - t0), min(1.0, v)] for b, v in s['dynamics']]
    return designer.audition(pid, req)


def _dir(pid):
    return os.path.join(project_dir(pid), FOLDER)


def list_(pid):
    d = _dir(pid)
    names = sorted(f[:-5] for f in os.listdir(d) if f.endswith('.json')) if os.path.isdir(d) else []
    return dict(arrangements=names)


def load(pid, body):
    name = str(body.get('name') or '')
    if not NAME.match(name):
        raise ValueError('name: an arrangement name')
    arr = _load_json(os.path.join(_dir(pid), name + '.json'), None)
    if not arr:
        raise KeyError(f'no arrangement "{name}"')
    return dict(arrangement=arr)


def save(pid, body):
    """{arrangement, overwrite?} -> presets/vocal_arrangements/<name>.json."""
    arr = dict(body.get('arrangement') or {})
    arr.pop('for_an_ai', None)
    arr['format'] = FORMAT
    if not arr.get('name'):
        return dict(ok=False, problems=['name: give the arrangement a name that says what it is'])
    bad = problems(arr, pid)
    if bad:
        return dict(ok=False, problems=bad)
    path = os.path.join(_dir(pid), arr['name'] + '.json')
    if os.path.exists(path) and not body.get('overwrite'):
        return dict(ok=False, exists=True, problems=[f'{FOLDER}/{arr["name"]}.json exists in this project'])
    pdir = project_dir(pid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bdir = write_all(pdir, {path: arr})
    return dict(ok=True, written=[os.path.relpath(path, pdir)], backup=bdir)


def to_score(pid, body):
    """{arrangement, replace?: bool, score?} -> each unmuted singer written as a score track (name, voice as the
    instrument, role, notes with syl/lyric, dynamics). gain_db and pan are not written: the mix preset places parts."""
    arr = body.get('arrangement') or {}
    bad = problems(arr, pid)
    if bad:
        return dict(ok=False, problems=bad)
    pdir = project_dir(pid)
    score_path, _ = pick_score(pdir, body.get('score'))
    if not score_path:
        return dict(ok=False, problems=['the project has no score'])
    with open(score_path, encoding='utf-8') as fh:
        score = json.load(fh)
    tracks = score.setdefault('tracks', [])
    have = {t.get('name'): i for i, t in enumerate(tracks)}
    sing = [s for s in arr['singers'] if not s.get('mute')]
    clash = [s['name'] for s in sing if s['name'] in have]
    if clash and not body.get('replace'):
        return dict(ok=False, exists=True, problems=[f'the score already has {", ".join(clash)}: replace them?'])
    written = []
    for s in sing:
        notes = []
        for n in s['notes']:
            d = dict(t=float(n[0]), d=float(n[1]), p=int(round(float(n[2]))), v=round(float(n[3]), 3))
            if len(n) > 4 and isinstance(n[4], dict):
                d.update({k: v for k, v in n[4].items() if k in NOTE_EXTRA and not (k == 'lyric' and v == '_')})
            frac = round((float(n[2]) - d['p']) * 100.0, 2)     # a fractional midi is a microtone: kept as cents
            if frac:
                d['c'] = round(float(d.get('c', 0.0)) + frac, 2)
            notes.append(d)
        tr = dict(name=s['name'], instrument=s['voice'], role=roles.canonical(s.get('role') or 'melody'), notes=notes)
        if s.get('why'):
            tr['why'] = s['why']
        if s.get('dynamics'):
            tr['dynamics'] = sorted(s['dynamics'])
        if s['name'] in have:
            tracks[have[s['name']]] = tr
        else:
            tracks.append(tr)
        written.append(s['name'])
    bdir = write_all(pdir, {score_path: score})
    note = 'balance and placement are the mix preset\'s: gain_db and pan were heard here only'
    sb, ab = score.get('bpm'), arr.get('bpm', 96)
    if _num(sb) and _num(ab) and abs(float(sb) - float(ab)) > 0.5:   # notes are in beats: the score's tempo is the one heard
        note += f'. The score plays at {float(sb):g} BPM, the arranger at {float(ab):g}: the same beats, at the score\'s tempo'
    return dict(ok=True, written=written, score=os.path.relpath(score_path, pdir), backup=bdir, note=note)


def _lists():
    """The names an outside AI may use in an arrangement, read from the running app: voices, roles, styles, ornaments,
    vowels and consonants. A list that cannot be read is empty."""
    import guides

    def read(f):
        try:
            return f()
        except Exception:
            return []
    from vocal_engine import data as vdata
    d = read(vdata.defaults) or {}
    return dict(voices=read(lambda: guides._names('vocals')), roles=list(roles.CANONICAL_ROLES),
                styles=sorted(read(vdata.styles)), ornaments=sorted(read(vdata.ornaments)),
                vowels=sorted((d.get('tract') or {}).get('vowels') or {}),
                consonants=sorted(k for k in ((d.get('consonants') or {}).get('inventory') or {}) if not str(k).startswith('_')))


def guide():
    """The for_an_ai lines of an arrangement: complete for an AI that has no copy of the app."""
    import guides
    n = _lists()
    names = guides.names_line
    return guides.STANDALONE + [
        f'GOAL: an arrangement of singers ({FORMAT}): each singer one score part, a voice singing its own line and words.',
        'RESEARCH FIRST: use what is really known about the singing style, language and voicing (books, recordings, teachers you '
        'can name). Cite only what you know or read; never invent a source.',
        'CHOOSE: a voice per singer from VOICES below: who sings, in which register, and why this combination fits the brief. '
        'Never the same choir "aah" on every part by default.',
        'NAMING: every singer gets a real part name that says who sings what (lead_soprano, alto_answer, low_drone_bass, call_tenor), '
        'never singer1/voice2/my_*; the arrangement name says what it is (dawn_chant_trio).',
        f'WRITE: top level {{"format": "{FORMAT}", "name", "about" (one line), "bpm" (a number), "key", "singers"}}.',
        f'WRITE: {HELP["singers"]}. role is one of ROLES; dynamics is [[beat, 0..1.5], ...] (a loudness curve over the part).',
        f'WRITE: {HELP["notes"]}. Note options are all optional; numbers stay numbers.',
        'WRITE: syl is [consonant] + vowel [+ vowel] [+ coda] built from VOWELS and CONSONANTS below (la, shai, dom); lyric is the '
        'written word piece; "vowel" alone sings a vowel or "m" (a hum) with no consonant.',
        'LIVELY: a sung line is not a keyboard line. Write the style\'s own pitch life per note: c for its tuning (a shruti, a '
        'neutral third), gl + gs for a scoop or slide into the note, orn for the style\'s named ornaments (or bend for your '
        'own shape), vib_cents 0 where the style holds notes plain, and keep vibrato where the style has it. A note\'s style '
        'names a singing habit from STYLES that sets the slides, vibrato and ornaments; tuning stays per note in c. Tamil and '
        'Malayalam words: syl is case-sensitive, T D N L are the retroflex sounds, Zh the zha, U the short final u (ta, mi, '
        'ZhU; maa, La, kaN, NU), one syllable per note.',
        f'WRITE: {HELP["key"]}. Harmony lines move along it (intervals: {", ".join(INTERVALS)}).',
        names('VOICES (a singer\'s "voice")', n['voices']),
        names('ROLES', n['roles']),
        names('STYLES (a note\'s "style")', n['styles']),
        names('ORNAMENTS (a note\'s "orn")', n['ornaments']),
        names('VOWELS', n['vowels']),
        names('CONSONANTS', n['consonants']),
        'RULES: gain_db and pan are for listening in the arranger only; Send to score writes notes, voices, roles and dynamics, and '
        'the mix places the parts. Lines may cross and answer each other; keep one lead in front. An unknown key, voice, role or '
        'ornament is a problem the app lists.',
    ]


def example(pid=None):
    """A small arrangement the checks accept: a lead, a harmony a third below, a hummed drone."""
    voices = sorted(_voices(pid)) if pid else []
    pick = (lambda *want: next((v for w in want for v in voices if w in v), voices[0] if voices else 'vocal_choir_cinematic'))
    lead = lyrics({'text': 'morn-ing comes a-gain', 'notes': [[0, 1, 69, 0.7], [1, 1, 71, 0.65], [2, 2, 72, 0.75],
                                                              [4, 1, 71, 0.6], [5, 3, 69, 0.7]]})['notes']
    under = harmonize({'notes': lead, 'interval': 'third_below', 'key': {'tonic': 'A', 'scale': 'minor'}})['notes']
    return dict(format=FORMAT, name='morning_call_trio', about='a lead answered by a third below over a hummed drone', bpm=84,
                key={'tonic': 'A', 'scale': 'minor'}, for_an_ai=guide(),
                singers=[dict(name='lead_soprano', voice=pick('soprano', 'lead', 'solo', 'choir'), role='lead', why='carries the words', notes=lead),
                         dict(name='alto_third_below', voice=pick('alto', 'chant', 'choir'), role='counter', gain_db=-4, pan=-0.3,
                              why='a third below follows the lead', notes=under),
                         dict(name='low_drone_bass', voice=pick('hum', 'drone', 'bass'), role='drone', gain_db=-8, pan=0.3,
                              why='holds the tonic under both', notes=[[0, 8, 45, 0.55, {'vowel': 'm'}]])])
