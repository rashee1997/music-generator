# SPDX-License-Identifier: AGPL-3.0-or-later
"""voice_script.py - the script or lyric sheet of a recorded voice, and placing its lines as clips on the timeline.

A person who asks for a podcast intro, an advert or a song with a recorded singer agrees to the words first, the way
they agree to the plan (plan_gate.py): the words are on a page they can read, and nothing is placed until they say
yes. The page also carries who speaks each line, which voice preset treats them, and whether that person agreed to
their voice being used (the output licence step reads it, output_license.py).

    python scripts/voice_script.py new <project> [--kind speech|lyrics|both] [--title "..."]
    python scripts/voice_script.py check <project>            # problems, the status, and (re)writes the sheet
    python scripts/voice_script.py sheet <project>            # (re)write direction/script_sheet.md
    python scripts/voice_script.py approve <project> --words "the person's own words of approval"
    python scripts/voice_script.py align <project> --voice host --file takes/host.wav
                       # where each of that voice's lines sits in a take that reads them in order (an estimate)
    python scripts/voice_script.py place <project> <score.json> --voice host [--start 0:02] [--gap 0.4]
                       # each aligned line becomes one clip on the voice's track, back to back with `gap` seconds
    python scripts/voice_script.py tighten <project> <score.json> --track host [--max-gap 0.5]
                       # silence removal: the track's clips split at the pauses and the pauses shortened

<project>/direction/script.json (templates/script.json)
    {"script_version": 1, "kind": "speech" | "lyrics" | "both", "title": "...", "target_wpm": 155,
     "voices": {"host": {"track": "host", "talent": "who reads it", "preset": "podcast_host",
                         "release": "own voice" | "signed release" | "synthetic voice: <service and its terms>" | ""}},
     "lines": [{"id": "L1", "voice": "host", "text": "the words", "section": "intro", "direction": "warm, smiling",
                "take": {"file": "takes/host.wav", "start_s": 1.2, "end_s": 4.8} | null}],
     "approved": {"by_user": true, "at": "...", "words": "...", "sha256": "..."} | null}

The digest covers the voices and the lines' words (not the takes), so changing a word after the yes shows as changed.

Alignment is an estimate, not speech recognition: the take is cut into phrases at its pauses (voice_engine.detect),
and the lines are laid over the phrases in order so each line's share of the speaking time follows its share of the
words. It is right when the take reads the lines in order with a pause between them, which is how a script is read;
the sheet shows each line's measured speaking rate, and a line far from the others is the place to listen first.
"""
import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
TEMPLATE = os.path.join(ROOT, 'templates', 'script.json')
REL = os.path.join('direction', 'script.json')
SHEET = os.path.join('direction', 'script_sheet.md')
KINDS = ('speech', 'lyrics', 'both')
RELEASES = ('own voice', 'signed release', 'synthetic voice', 'public domain recording', 'licensed recording')
DEFAULT_WPM = 155        # audiobooks, radio and podcasts run about 150-160 words a minute (virtualspeech.com, NCVS)
STATUS_WORDS = {
    'missing': 'No script yet: the words are agreed before a voice is placed',
    'draft': 'Waiting for the person\'s yes to the words',
    'changed': 'The words changed after the person approved them: waiting for their yes again',
    'approved': 'Approved by the person',
}


def path_of(project):
    return os.path.join(str(project), REL)


def load(project):
    p = path_of(project)
    if not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def save(project, doc):
    p = path_of(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    write_sheet(project, doc)
    return p


def template():
    with open(TEMPLATE, encoding='utf-8') as fh:
        return json.load(fh)


def _now():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def digest(doc):
    """sha256 of what the person agrees to: the kind, the voices and every line's voice and words."""
    body = dict(kind=(doc or {}).get('kind'), voices=(doc or {}).get('voices') or {},
                lines=[dict(id=l.get('id'), voice=l.get('voice'), text=l.get('text'), section=l.get('section'))
                       for l in (doc or {}).get('lines') or [] if isinstance(l, dict)])
    text = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def status(doc):
    if doc is None:
        return 'missing'
    ap = doc.get('approved')
    if isinstance(ap, dict) and ap.get('by_user'):
        return 'approved' if ap.get('sha256') == digest(doc) else 'changed'
    return 'draft'


def words_in(text):
    return len([w for w in str(text or '').replace('\n', ' ').split() if any(c.isalnum() for c in w)])


def release_ok(rel):
    r = str(rel or '').strip().lower()
    return any(r.startswith(k) for k in RELEASES)


def problems(doc):
    """[(level, message)]"""
    out = []
    if not isinstance(doc, dict):
        return [('FAIL', 'script.json is not a JSON object')]
    try:                                   # the shape, from the schema the mixer and the CLI share
        import schema_check
        out.extend(('FAIL', f'{where}: {msg}') for where, msg in
                   schema_check.validate(doc, schema_check.load('voice_script')))
    except FileNotFoundError:
        pass
    if doc.get('kind') not in KINDS:
        out.append(('FAIL', f'kind: one of {list(KINDS)}'))
    voices = doc.get('voices')
    if not isinstance(voices, dict) or not voices:
        out.append(('FAIL', 'voices: at least one {name: {track, talent, preset, release}}'))
        voices = {}
    import presets
    for name, v in voices.items():
        if not isinstance(v, dict):
            out.append(('FAIL', f'voices.{name}: an object'))
            continue
        if not str(v.get('track') or '').strip():
            out.append(('FAIL', f'voices.{name}.track: the score track that plays this voice'))
        if v.get('preset') and presets.find_voice(v['preset']) is None:
            out.append(('FAIL', f'voices.{name}.preset: no voice preset "{v["preset"]}" (references/data/presets/voice/)'))
        if not release_ok(v.get('release')):
            out.append(('WARN', f'voices.{name}.release: say whether {v.get("talent") or name} agreed to this use of '
                                f'their voice (one of: {", ".join(RELEASES)}); the output licence step lists it'))
    lines = doc.get('lines')
    if not isinstance(lines, list) or not lines:
        out.append(('FAIL', 'lines: at least one {id, voice, text}'))
        lines = []
    seen = set()
    for i, l in enumerate(lines):
        if not isinstance(l, dict):
            out.append(('FAIL', f'lines[{i}]: an object'))
            continue
        lid = str(l.get('id') or '')
        if not lid or lid in seen:
            out.append(('FAIL', f'lines[{i}].id: a unique id'))
        seen.add(lid)
        if l.get('voice') not in voices:
            out.append(('FAIL', f'lines[{i}].voice: one of the voices ({", ".join(voices) or "none yet"})'))
        if not str(l.get('text') or '').strip():
            out.append(('FAIL', f'lines[{i}].text: the words'))
        t = l.get('take')
        if t is not None:
            try:
                if not (isinstance(t, dict) and str(t.get('file') or '') and 0 <= float(t['start_s']) < float(t['end_s'])):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                out.append(('FAIL', f'lines[{i}].take: {{file, start_s, end_s}} with start before end'))
    wpm = doc.get('target_wpm', DEFAULT_WPM)
    if not isinstance(wpm, (int, float)) or isinstance(wpm, bool) or not 60 <= wpm <= 300:
        out.append(('FAIL', 'target_wpm: words a minute, 60..300'))
    return out


def new(project, kind='speech', title=''):
    if os.path.exists(path_of(project)):
        raise ValueError(f'{REL} exists already; edit it')
    doc = template()
    doc['kind'] = kind
    doc['title'] = title
    save(project, doc)
    return doc


def approve(project, words):
    doc = load(project)
    if doc is None:
        raise FileNotFoundError(f'no {REL} in {project}')
    bad = [m for lvl, m in problems(doc) if lvl == 'FAIL']
    if bad:
        raise ValueError('the script is incomplete: ' + '; '.join(bad))
    words = str(words or '').strip()
    if not words:
        raise ValueError('the person\'s own words are needed: quote what they said, never write it for them')
    doc['approved'] = dict(by_user=True, at=_now(), words=words, sha256=digest(doc))
    save(project, doc)
    return doc


# ------------------------------------------------------------------------------------------------ alignment
def align_lines(word_counts, phrases):
    """[(start_s, end_s)] per line: `phrases` [(start_s, end_s)] of speech, in order, laid under the lines so that
    each line covers whole phrases and its share of the speaking time follows its share of the words. Dynamic
    programming over the cut points: the cost is the squared difference between a line's speaking time and its
    expected time at the take's own rate. With fewer phrases than lines, the longest phrases are split at their
    middle until there are enough."""
    phrases = [tuple(map(float, p)) for p in phrases if p[1] > p[0]]
    n = len(word_counts)
    if n == 0:
        return []
    if not phrases:
        raise ValueError('no speech found in the take')
    while len(phrases) < n:
        k = max(range(len(phrases)), key=lambda i: phrases[i][1] - phrases[i][0])
        a, b = phrases[k]
        phrases[k:k + 1] = [(a, (a + b) / 2), ((a + b) / 2, b)]
    dur = [b - a for a, b in phrases]
    total_words = max(1, sum(word_counts))
    rate = sum(dur) / total_words                     # seconds per word in this take
    m = len(phrases)
    pre = [0.0]
    for d in dur:
        pre.append(pre[-1] + d)
    INF = float('inf')
    cost = [[INF] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        want = word_counts[i - 1] * rate
        for j in range(i, m - (n - i) + 1):
            best, arg = INF, 0
            for k in range(i - 1, j):
                c = cost[i - 1][k]
                if c == INF:
                    continue
                got = pre[j] - pre[k]
                c = c + (got - want) ** 2
                if c < best:
                    best, arg = c, k
            cost[i][j], back[i][j] = best, arg
    cuts, j = [], m
    for i in range(n, 0, -1):
        k = back[i][j]
        cuts.append((k, j))
        j = k
    cuts.reverse()
    return [(round(phrases[a][0], 3), round(phrases[b - 1][1], 3)) for a, b in cuts]


def align(project, voice, take_file, min_gap_s=0.25):
    """Write each of `voice`'s lines' `take` span in `take_file` (a path relative to the project, or absolute)."""
    import numpy as np
    import soundfile as sf
    from voice_engine import detect
    doc = load(project)
    if doc is None:
        raise FileNotFoundError(f'no {REL} in {project}')
    lines = [l for l in doc.get('lines') or [] if isinstance(l, dict) and l.get('voice') == voice]
    if not lines:
        raise ValueError(f'no lines for the voice "{voice}"')
    path = take_file if os.path.isabs(take_file) else os.path.join(str(project), take_file)
    x, sr = sf.read(path, dtype='float32', always_2d=True)
    phrases = detect.segments(np.asarray(x), sr, min_gap_s=min_gap_s)
    spans = align_lines([words_in(l.get('text')) for l in lines], phrases)
    rel = os.path.relpath(path, str(project)) if not os.path.isabs(take_file) else take_file
    for l, (a, b) in zip(lines, spans):
        l['take'] = dict(file=rel.replace(os.sep, '/'), start_s=a, end_s=b)
    save(project, doc)
    return spans


# ------------------------------------------------------------------------------------------------ the timeline
def _beats_of(score):
    """seconds -> beats on the score's tempo (the inverse of gate_clock.seconds_fn)."""
    import numpy as np
    import gate_clock
    sec = gate_clock.seconds_fn(score)
    if not score.get('tempo_points'):
        bd = 60.0 / gate_clock.flat_bpm(score)
        return lambda s: float(s) / bd
    grid = np.arange(0.0, 4096.0, 1.0 / 32.0)
    secs = np.asarray(sec(grid), dtype=float)
    return lambda s: float(np.interp(float(s), secs, grid))


def _mmss(s):
    s = str(s).strip()
    if ':' in s:
        m, x = s.split(':', 1)
        return 60.0 * float(m) + float(x)
    return float(s)


def place(project, score, voice, start='0', gap_s=0.4):
    """The voice's aligned lines as clips on its track, from `start` (m:ss or seconds), `gap_s` apart. The track is
    created as `voice:<instrument preset>` when it is missing (the instrument preset named in the voice's entry, or the
    track's name). Returns the track."""
    doc = load(project)
    if doc is None:
        raise FileNotFoundError(f'no {REL} in {project}')
    if status(doc) != 'approved':
        raise ValueError('the script is not approved: show direction/script_sheet.md to the person and place the lines '
                         'after their yes (voice_script.py approve --words "...")')
    v = (doc.get('voices') or {}).get(voice)
    if not isinstance(v, dict):
        raise ValueError(f'no voice "{voice}" in the script')
    lines = [l for l in doc.get('lines') or [] if isinstance(l, dict) and l.get('voice') == voice]
    missing = [l.get('id') for l in lines if not isinstance(l.get('take'), dict)]
    if missing:
        raise ValueError(f'lines without a take: {", ".join(map(str, missing))} (voice_script.py align first)')
    tname = str(v.get('track') or voice)
    tr = next((t for t in score.setdefault('tracks', []) if t.get('name') == tname), None)
    if tr is None:
        tr = dict(name=tname, instrument=f'voice:{v.get("instrument") or tname}', role='vocal', notes=[])
        score['tracks'].append(tr)
    if v.get('preset'):
        tr['voice'] = v['preset']
    beats = _beats_of(score)
    at = _mmss(start)
    notes = []
    for l in lines:
        t = l['take']
        d = float(t['end_s']) - float(t['start_s'])
        b0, b1 = beats(at), beats(at + d)
        notes.append(dict(t=round(b0, 4), d=round(b1 - b0, 4), v=1.0,
                          kw=dict(offset_s=round(float(t['start_s']), 4), line=l.get('id'),
                                  fade_in=round(min(0.02 / max(d, 1e-6), 0.5) * (b1 - b0), 4),
                                  fade_out=round(min(0.03 / max(d, 1e-6), 0.5) * (b1 - b0), 4))))
        at += d + float(gap_s)
    tr['notes'] = notes
    return tr


def tighten(score, track, sr_file, x, max_gap_s=0.5, min_gap_s=0.25, pad_s=0.05):
    """Silence removal on one recorded track: every clip is split into its phrases (voice_engine.detect) and the
    pauses between them are shortened to at most `max_gap_s`; later clips move up by what was taken out. Clips with
    clip layers (reverse, varispeed...) are moved but not split. `x` is the track's file as audio (frames, ch) at
    `sr_file`. Returns the seconds removed."""
    import gate_clock
    from voice_engine import detect
    tr = next((t for t in score.get('tracks') or [] if t.get('name') == track), None)
    if tr is None:
        raise ValueError(f'no track "{track}"')
    sec = gate_clock.seconds_fn(score)
    beats = _beats_of(score)
    out, shift = [], 0.0
    for n in sorted(tr.get('notes') or [], key=lambda n: float(n['t'])):
        kw = dict(n.get('kw') or {})
        s0 = float(sec(float(n['t'])))
        s1 = float(sec(float(n['t']) + float(n.get('d', 1.0))))
        new0 = s0 - shift
        off = float(kw.get('offset_s', 0.0))
        phrases = []
        if not kw.get('layers'):
            seg = x[int(off * sr_file):int((off + s1 - s0) * sr_file)]
            if len(seg):
                phrases = detect.segments(seg, sr_file, min_gap_s=min_gap_s)
        if len(phrases) < 2:
            b0, b1 = beats(new0), beats(new0 + (s1 - s0))
            out.append(dict(n, t=round(b0, 4), d=round(b1 - b0, 4)))
            continue
        length = s1 - s0
        spans = [(max(0.0, a - pad_s), min(length, b + pad_s)) for a, b in phrases]
        at = new0 + spans[0][0]
        removed_here = 0.0
        base = {k: v for k, v in n.items() if k not in ('t', 'd', 'kw')}
        for i, (a0, b0) in enumerate(spans):
            d = b0 - a0
            bt0, bt1 = beats(at), beats(at + d)
            k = dict(kw, offset_s=round(off + a0, 4))
            k['fade_in'] = round(min(0.01, d / 4) / max(d, 1e-6) * (bt1 - bt0), 4)
            k['fade_out'] = round(min(0.02, d / 4) / max(d, 1e-6) * (bt1 - bt0), 4)
            out.append(dict(base, t=round(bt0, 4), d=round(bt1 - bt0, 4), kw=k))
            at += d
            if i + 1 < len(spans):
                gap = max(0.0, spans[i + 1][0] - b0)
                keep = min(gap, float(max_gap_s))
                removed_here += gap - keep
                at += keep
        shift += removed_here
    tr['notes'] = out
    return round(shift, 3)


# ------------------------------------------------------------------------------------------------ the sheet
def sheet_text(doc):
    st = status(doc)
    lines = ['# Script sheet', '', '<!-- Written by scripts/voice_script.py from direction/script.json. Edit script.json, '
             'not this file. -->', '', f'**Status:** {STATUS_WORDS[st]}.', '']
    if doc is None:
        return '\n'.join(lines)
    ap = doc.get('approved')
    if isinstance(ap, dict) and ap.get('by_user'):
        tag = 'Approved by the person' if st == 'approved' else 'Approved earlier, for older words'
        lines += [f'**{tag}** ({ap.get("at")}): "{ap.get("words")}"', '']
    if doc.get('title'):
        lines += [f'**{doc["title"]}** ({doc.get("kind")})', '']
    wpm = float(doc.get('target_wpm') or DEFAULT_WPM)
    lines += ['## Voices', '']
    for name, v in (doc.get('voices') or {}).items():
        if isinstance(v, dict):
            rel = v.get('release') or 'not recorded yet'
            lines.append(f'- **{name}**: read by {v.get("talent") or "?"}, track `{v.get("track") or "?"}`, '
                         f'treated as `{v.get("preset") or "podcast_host"}`; their agreement to this use: {rel}')
    lines += ['', '## The words', '', '| Line | Voice | Section | Words | About | In the take | Rate |', '|---|---|---|---|---|---|---|']
    total_est = total_words = 0.0
    for l in doc.get('lines') or []:
        if not isinstance(l, dict):
            continue
        w = words_in(l.get('text'))
        est = w / wpm * 60.0
        total_est += est
        total_words += w
        t = l.get('take')
        if isinstance(t, dict) and t.get('end_s') is not None:
            d = float(t['end_s']) - float(t['start_s'])
            took, rate = f'{float(t["start_s"]):.2f}-{float(t["end_s"]):.2f} s', f'{w / max(d / 60.0, 1e-6):.0f} wpm'
        else:
            took, rate = 'not aligned', ''
        text = str(l.get('text') or '').replace('|', '/').replace('\n', ' / ')
        lines.append(f'| {l.get("id")}: {text} | {l.get("voice")} | {l.get("section") or ""} | {w} | {est:.1f} s | {took} | {rate} |')
    lines += ['', f'{int(total_words)} words, about {total_est:.0f} s at {wpm:.0f} words a minute.', '']
    bad = problems(doc)
    if bad:
        lines += ['## Still to fix', ''] + [f'- **{lvl}** {m}' for lvl, m in bad] + ['']
    return '\n'.join(lines)


def write_sheet(project, doc=None):
    if doc is None:
        doc = load(project)
    p = os.path.join(str(project), SHEET)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(sheet_text(doc).rstrip('\n') + '\n')
    return p


def readable_status(project):
    """One line for the plan sheet: where the words stand."""
    try:
        doc = load(project)
    except ValueError:
        return 'direction/script.json is not valid JSON'
    st = status(doc)
    if doc is None:
        return STATUS_WORDS['missing']
    n = len([l for l in doc.get('lines') or [] if isinstance(l, dict)])
    return f'{STATUS_WORDS[st]} ({n} lines, direction/script_sheet.md)'


# ------------------------------------------------------------------------------------------------ the gate
def gate_rows(project_dir, score):
    """voice.script: the score's voice tracks against the approved script. INFO when the score has no voice track."""
    tracks = [t for t in (score or {}).get('tracks') or [] if isinstance(t, dict)
              and str(t.get('instrument', '')).lower().startswith('voice:') and t.get('mute') is not True]
    if not tracks:
        return []
    row = 'voice.script'
    if not project_dir:
        return [('INFO', row, 'no project folder: the voice is not checked against a script')]
    try:
        doc = load(project_dir)
    except ValueError as exc:
        return [('FAIL', row, f'direction/script.json is not valid JSON ({exc})')]
    st = status(doc)
    if st == 'missing':
        return [('WARN', row, f'{len(tracks)} voice track(s) and no direction/script.json: write the words down and '
                 'show them to the person (voice_script.py new, then approve with their words)')]
    if st != 'approved':
        return [('FAIL', row, STATUS_WORDS[st] + ': show direction/script_sheet.md and ask')]
    rows = []
    by_track = {str(v.get('track')): name for name, v in (doc.get('voices') or {}).items() if isinstance(v, dict)}
    for t in tracks:
        name = str(t.get('name'))
        voice = by_track.get(name)
        if voice is None:
            rows.append(('WARN', row, f'track "{name}" speaks or sings but no voice in the script plays on it'))
            continue
        ids = {str(l.get('id')) for l in doc.get('lines') or [] if isinstance(l, dict) and l.get('voice') == voice}
        placed = {str((n.get('kw') or {}).get('line')) for n in t.get('notes') or [] if (n.get('kw') or {}).get('line')}
        extra = sorted(placed - ids)
        left = sorted(ids - placed) if placed else []
        if extra:
            rows.append(('FAIL', row, f'track "{name}" plays line(s) {", ".join(extra)} that are not in the approved script'))
        elif left:
            rows.append(('WARN', row, f'track "{name}": line(s) {", ".join(left)} of the approved script are not placed'))
        else:
            rows.append(('PASS', row, f'track "{name}" reads the approved script ({len(ids)} lines)'))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('new')
    p.add_argument('project')
    p.add_argument('--kind', default='speech', choices=KINDS)
    p.add_argument('--title', default='')
    for name in ('check', 'sheet'):
        sub.add_parser(name).add_argument('project')
    p = sub.add_parser('approve')
    p.add_argument('project')
    p.add_argument('--words', required=True)
    p = sub.add_parser('align')
    p.add_argument('project')
    p.add_argument('--voice', required=True)
    p.add_argument('--file', required=True)
    p = sub.add_parser('place')
    p.add_argument('project')
    p.add_argument('score')
    p.add_argument('--voice', required=True)
    p.add_argument('--start', default='0')
    p.add_argument('--gap', type=float, default=0.4)
    p = sub.add_parser('tighten')
    p.add_argument('project')
    p.add_argument('score')
    p.add_argument('--track', required=True)
    p.add_argument('--max-gap', type=float, default=0.5)
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'new':
            new(a.project, a.kind, a.title)
            print(f'wrote {path_of(a.project)}: fill in the voices and the lines, show the sheet, ask')
            return 0
        if a.cmd == 'approve':
            approve(a.project, a.words)
            print('approved')
            return 0
        if a.cmd == 'sheet':
            print(f'wrote {write_sheet(a.project)}')
            return 0
        if a.cmd == 'align':
            for (s0, s1) in align(a.project, a.voice, a.file):
                print(f'{s0:8.2f} {s1:8.2f}')
            return 0
        if a.cmd in ('place', 'tighten'):
            with open(a.score, encoding='utf-8') as fh:
                score = json.load(fh)
            if a.cmd == 'place':
                tr = place(a.project, score, a.voice, a.start, a.gap)
                msg = f'placed {len(tr["notes"])} lines on "{tr["name"]}"'
            else:
                import audio_clip
                import presets
                presets.add_project(a.project)
                tr = next((t for t in score.get('tracks') or [] if t.get('name') == a.track), None)
                if tr is None:
                    raise ValueError(f'no track "{a.track}"')
                p = presets.find_instrument(str(tr.get('instrument', '')))
                if not p or not isinstance(p.get('audio'), dict):
                    raise ValueError(f'track "{a.track}" is not a recorded part')
                import soundfile as sf
                x, fs = sf.read(audio_clip.resolve(p), dtype='float32', always_2d=True)
                cut = tighten(score, a.track, fs, x, a.max_gap)
                msg = f'took {cut:.2f} s of pauses out of "{a.track}"'
            with open(a.score, 'w', encoding='utf-8') as fh:
                json.dump(score, fh, indent=2, ensure_ascii=False)
                fh.write('\n')
            print(msg)
            return 0
        doc = load(a.project)
        for lvl, m in problems(doc) if doc is not None else []:
            print(f'{lvl:4}  {m}')
        print(f'status: {status(doc)}')
        if doc is not None:
            print(f'sheet: {write_sheet(a.project, doc)}')
        return 1 if doc is None or any(l == 'FAIL' for l, _ in problems(doc)) or status(doc) != 'approved' else 0
    except (ValueError, FileNotFoundError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
