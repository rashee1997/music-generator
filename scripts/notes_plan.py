#!/usr/bin/env python3
"""notes_plan.py - the notes of every instrument, written by the composer in <project>/direction/notes.json, checked and
turned into a score.

Why it exists: an agent asked for a tense cue kept writing triads, because every tool it had placed notes on the chord
(idioms are scale degrees over a chord plan; harmony_fit moved semitone clashes onto chord tones). The notes plan is
where the composer writes the actual pitches each instrument plays, section by section, with the tension device it is
using named, so a cluster or a minor ninth is a written decision the checker can hold the score to.

    python3 scripts/notes_plan.py check  <project>                 # schema, ranges, articulations, tension per section
    python3 scripts/notes_plan.py report <project>                 # measured tension, density and register per section
    python3 scripts/notes_plan.py build  <project> [--out scores/main.json] [--into scores/base.json]
    python3 scripts/notes_plan.py devices                          # the tension devices and what each instrument does with them

direction/notes.json:

    {"score": {"title": "...", "bpm": 92, "ts": [7, 8], "key": "D", "mode": "phrygian", ...every other score key...},
     "sections": [{"name": "canopy", "from_bar": 1, "to_bar": 4, "tension": 0.3, "devices": ["pedal"], "why": "..."},
                  {"name": "peril",  "from_bar": 5, "to_bar": 8, "tension": 0.85, "devices": ["polychord_tritone"]}],
     "parts": [
       {"name": "celli", "role": "bass", "instrument": "vsco_celli", "writing": "celli",
        "track": {"sfz": {"library": "vsco2_ce", "instrument": "celli"}, "humanize": {"preset": "natural"}},
        "phrases": [
          {"bar": 1, "notes": "D2:3.5:56:tremolo D2:3.5:62:tremolo", "why": "the pedal"},
          {"bar": 5, "notes": "D2:0.5:96:spiccato F2:0.5:84 Eb2:0.5:90 D2:0.5:80 A1:0.5:92 r:1.0",
           "repeat": 3, "transpose": [0, 3, 6], "vel_step": [0, 4, 8], "why": "odd-grouping ostinato climbing in minor thirds"},
          {"bar": 7, "device": "semitone_cluster", "root": "A4", "beats": 7, "v": 64, "art": "tremolo", "stagger": 0.5}]}]}

A note token is PITCH:BEATS[:VELOCITY][:ART]. PITCH is a note name (C4 = 60, Bb3, F#2), a MIDI number, a chord joined by
"+" (D2+A2+Eb3), or "r" for a rest. BEATS is a number or a fraction (3/2). A phrase's `v` and `art` are its defaults;
`cresc: [from, to]` ramps velocity across it. `repeat` with `transpose`/`vel_step` (cycled per repeat) develops a cell
instead of copying it. A `device` phrase realises a tension device from arranging.json on `root` (a cluster stagger
enters one voice every `stagger` beats). Bars are 1-based; `beat` (0-based, in quarter beats) offsets inside the bar.
Bars follow the score's `meter_plan` when it has one (a 5/4 bar is five beats, a 7/8 bar three and a half).

A plan can add parts to a score written another way (arrange.py, a hand-written score): `"into": "scores/base.json"`
names that score. `build` then keeps its other tracks, and `check` hears the plan's parts together with them, so a
clarinet a tritone above the base's organ pedal counts as the tension it is.

Every number the checker uses is data: references/data/presets/arranging/arranging.json `notes_plan`.
"""
import argparse
import copy
import json
import os
import re
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engine_data  # noqa: E402

PHRASE_KEYS = {'bar', 'beat', 'notes', 'device', 'root', 'beats', 'v', 'art', 'stagger', 'repeat', 'transpose',
               'vel_step', 'cresc', 'why', 'every_beats'}
PART_KEYS = {'name', 'role', 'instrument', 'writing', 'track', 'phrases', 'unpitched', 'why', 'v', 'art'}
SECTION_KEYS = {'name', 'from_bar', 'to_bar', 'tension', 'devices', 'why', 'emotion'}
TOP_KEYS = {'score', 'sections', 'parts', 'into', '_what', 'why', 'rejected'}
_NOTE = re.compile(r'^([A-Ga-g])([#b]?)(-?\d+)$')
UNPITCHED_ROLES = ('percussion', 'drums', 'environment', 'sfx', 'impact', 'riser')


def data():
    return engine_data.load('arranging')


# ------------------------------------------------------------------ parsing
def pitch(tok):
    """MIDI number from a note name (C4 = 60) or a number."""
    s = str(tok).strip()
    m = _NOTE.match(s)
    if m:
        base = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}[m.group(1).lower()]
        return base + {'#': 1, 'b': -1, '': 0}[m.group(2)] + (int(m.group(3)) + 1) * 12
    try:
        v = int(s)
    except ValueError:
        raise ValueError(f'"{tok}" is not a pitch (C4, Bb3, F#2 or a MIDI number)')
    if not 0 <= v <= 127:
        raise ValueError(f'pitch {v} is outside MIDI 0-127')
    return v


def beats(tok):
    try:
        v = float(Fraction(str(tok).strip()))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f'"{tok}" is not a length in beats (2, 0.5, 3/2)')
    if v <= 0:
        raise ValueError(f'a length must be positive, got {tok}')
    return v


def tokens(text, v_default, art_default):
    """[(pitches or None for a rest, beats, velocity, art)] from a phrase's note string."""
    out = []
    for tok in str(text).split():
        parts = tok.split(':')
        if len(parts) < 2:
            raise ValueError(f'"{tok}": a note is PITCH:BEATS[:VELOCITY][:ART]')
        head, d = parts[0], beats(parts[1])
        v = int(parts[2]) if len(parts) > 2 and parts[2] not in ('', '-') else v_default
        art = parts[3] if len(parts) > 3 and parts[3] else art_default
        if not 1 <= int(v) <= 127:
            raise ValueError(f'"{tok}": velocity must be 1-127')
        if head.lower() == 'r':
            out.append((None, d, v, art))
        else:
            out.append(([pitch(p) for p in head.split('+')], d, int(v), art))
    return out


def bar_beats(score):
    import meter
    ts = score.get('ts') or [4, 4]
    if isinstance(ts, (int, float)):
        return float(ts)
    return meter.beats_per_bar(int(ts[0]), int(ts[1]) if len(ts) > 1 else 4)


def bar_start(score, bar):
    """Beat where 1-based `bar` starts. Follows the score's `meter_plan` (a 4/4 bar, then 5/4, then 7/8 ...) when it
    has one; otherwise every bar is `ts` long. A bar past the plan's last change keeps the last bar length."""
    bar = int(bar)
    if not score.get('meter_plan'):
        return (bar - 1) * bar_beats(score)
    import meter
    plan = meter.plan_for(score)
    last = plan[-1]
    bars = meter.bar_map(score, total_beats=last['at_beat'] + last['beats_per_bar'] * (bar + 1))
    if bar - 1 < len(bars):
        return float(bars[bar - 1]['start_beat'])
    return float(bars[-1]['end_beat']) + (bar - 1 - len(bars)) * float(last['beats_per_bar'])


def device_notes(ph, d):
    """Notes of a `device` phrase: the device's intervals stacked on `root`, each voice entering `stagger` beats after
    the previous one and all ending together."""
    dev = d['tension_devices'].get(ph['device'])
    if dev is None:
        raise ValueError(f'unknown device "{ph["device"]}". Known: {sorted(d["tension_devices"])}')
    root = pitch(ph['root'])
    length = beats(ph.get('beats', 4))
    stagger = float(ph.get('stagger', 0.0))
    v = int(ph.get('v', 70))
    art = ph.get('art')
    out = []
    for k, iv in enumerate(dev['intervals']):
        t = min(k * stagger, length * 0.75)
        n = {'t': t, 'd': length - t, 'p': root + int(iv), 'v': v}
        if art:
            n['art'] = art
        out.append(n)
    return out


def phrase_notes(ph, part, d):
    """Notes of one phrase relative to its own start (beats), with repeats developed."""
    if 'device' in ph:
        cell = device_notes(ph, d)
        cell_len = beats(ph.get('beats', 4))
    else:
        toks = tokens(ph['notes'], int(ph.get('v', part.get('v', 80))), ph.get('art', part.get('art')))
        cell, t = [], 0.0
        total = sum(tk[1] for tk in toks)
        lo, hi = (ph.get('cresc') or [None, None])[:2] if ph.get('cresc') else (None, None)
        for ps, dur, v, art in toks:
            if ps is not None:
                if lo is not None:
                    v = int(round(lo + (hi - lo) * (t / total if total else 0.0)))
                for p in ps:
                    n = {'t': t, 'd': dur, 'p': p, 'v': int(max(1, min(127, v)))}
                    if art:
                        n['art'] = art
                    cell.append(n)
            t += dur
        cell_len = total
    reps = int(ph.get('repeat', 1))
    tr = ph.get('transpose') or [0]
    vs = ph.get('vel_step') or [0]
    every = float(ph.get('every_beats', cell_len))
    out = []
    for r in range(reps):
        for n in cell:
            m = dict(n)
            m['t'] = n['t'] + r * every
            m['p'] = n['p'] + int(tr[r % len(tr)])
            m['v'] = int(max(1, min(127, n['v'] + int(vs[r % len(vs)]))))
            out.append(m)
    return out


def part_notes(part, score, d):
    """Absolute notes (beats from the start) of one part."""
    out = []
    for ph in part.get('phrases', []):
        start = bar_start(score, ph['bar']) + float(ph.get('beat', 0.0))
        for n in phrase_notes(ph, part, d):
            n['t'] = round(start + n['t'], 4)
            n['d'] = round(n['d'], 4)
            out.append(n)
    return sorted(out, key=lambda n: (n['t'], n['p']))


# ------------------------------------------------------------------ build
def build(plan, d=None, base=None):
    """A score dict from a notes plan. `base` (a score) keeps its tracks that the plan does not name."""
    d = d or data()
    score = copy.deepcopy(base) if base else {}
    score.update(copy.deepcopy(plan.get('score') or {}))
    if 'sections' in plan:
        score['notes_plan_sections'] = copy.deepcopy(plan['sections'])
    tracks = {t['name']: t for t in score.get('tracks', [])}
    order = [t['name'] for t in score.get('tracks', [])]
    for part in plan.get('parts', []):
        tr = dict(copy.deepcopy(part.get('track') or {}))
        tr['name'] = part['name']
        tr['role'] = part.get('role', tr.get('role', 'melody'))
        if part.get('instrument'):
            tr['instrument'] = part['instrument']
        tr['notes'] = part_notes(part, score, d)
        if part['name'] not in tracks:
            order.append(part['name'])
        tracks[part['name']] = tr
    score['tracks'] = [tracks[n] for n in order]
    return score


# ------------------------------------------------------------------ check
def _range_for(part, d):
    """[lo, hi] a part may play: its library instrument's sampled range, else the writing entry's range, else None."""
    blk = ((part.get('track') or {}).get('sfz')) or {}
    if blk.get('instrument'):
        try:
            import sfz_libs
            inst = (sfz_libs.registry().get(str(blk.get('library', '')).lower()) or {}).get('instruments', {}).get(blk['instrument'])
            if inst and inst.get('range'):
                return list(inst['range']), f'{blk["library"]}/{blk["instrument"]} sampled range'
        except Exception:
            pass
    w = d['instrument_writing'].get(part.get('writing') or '')
    if w:
        rg = w.get('range_sampled') or w.get('range_written')
        if rg:
            return list(rg), f'arranging.json instrument_writing.{part["writing"]}'
    return None, None


def _arts_for(part):
    blk = ((part.get('track') or {}).get('sfz')) or {}
    if not blk.get('instrument'):
        return None
    try:
        import sfz_render
        return sfz_render.expand_block(dict(blk))['articulations']
    except Exception:
        return None


def tension_profile(score, sections, d=None):
    """{section name: {tense_frac, density, lo, hi, voices}} measured from the score's pitched notes on a grid.

    tense_frac is the share of grid points where two sounding notes (of any parts) form one of the tense interval
    classes (1: minor second, major seventh, minor ninth; 6: tritone)."""
    d = d or data()
    cfg = d['notes_plan']
    grid = float(cfg['grid_beats'])
    tense = set(int(x) for x in cfg['tense_interval_classes'])
    notes = []
    for t in score.get('tracks', []):
        role = str(t.get('role', ''))
        if t.get('unpitched') or role in UNPITCHED_ROLES or str(t.get('instrument', '')).startswith(('env:', 'sfx:')):
            continue
        for n in t.get('notes', []):
            if 'p' in n:
                notes.append((float(n['t']), float(n['t']) + float(n.get('d', 1.0)), int(round(n['p']))))
    out = {}
    for s in sections:
        a, b = bar_start(score, s['from_bar']), bar_start(score, int(s['to_bar']) + 1)
        k, hits, pts, voices = a, 0, 0, 0
        while k < b - 1e-9:
            sounding = sorted({p for t0, t1, p in notes if t0 <= k < t1})
            if len(sounding) >= 2:
                pts += 1
                ics = {min((q - p) % 12, (p - q) % 12) for i, p in enumerate(sounding) for q in sounding[i + 1:]}
                if ics & tense:
                    hits += 1
            elif sounding:
                pts += 1
            voices = max(voices, len(sounding))
            k += grid
        inside = [n for n in notes if a <= n[0] < b]
        out[s['name']] = dict(tense_frac=(hits / pts) if pts else 0.0, density=len(inside) / max(b - a, 1e-9),
                              lo=min((n[2] for n in inside), default=None), hi=max((n[2] for n in inside), default=None),
                              voices=voices, tension=float(s.get('tension', 0.0)))
    return out


def base_score(plan, project):
    """The score a plan is built into: its `into` path (relative to the project), or None. A plan that adds parts to an
    arranged score is measured with that score's other parts sounding, which is how a listener hears it."""
    rel = plan.get('into')
    if not rel or project is None:
        return None
    path = rel if os.path.isabs(rel) else os.path.join(str(project), rel)
    if not os.path.exists(path):
        raise ValueError(f'notes.json "into": {rel} does not exist (write it first, e.g. arrange.py ... -o {rel})')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def problems(plan, d=None, base=None):
    """[(level, message)]: FAIL for what makes the plan wrong, WARN for what makes it weak. `base` is the score the
    plan is built into (base_score): the tension check then hears the plan's parts with the base's parts."""
    d = d or data()
    cfg = d['notes_plan']
    out = []
    for k in plan:
        if k not in TOP_KEYS:
            out.append(('FAIL', f'unknown top-level key "{k}" (known: {sorted(TOP_KEYS)})'))
    score = plan.get('score') or {}
    for k in ('bpm', 'key'):
        if k not in score:
            out.append(('FAIL', f'score.{k} is missing'))
    sections = plan.get('sections') or []
    if not sections:
        out.append(('FAIL', 'no sections: say where the piece is calm and where it is tense (from_bar, to_bar, tension 0-1)'))
    names = set()
    for s in sections:
        for k in s:
            if k not in SECTION_KEYS:
                out.append(('FAIL', f'section "{s.get("name")}": unknown key "{k}"'))
        for k in ('name', 'from_bar', 'to_bar', 'tension'):
            if k not in s:
                out.append(('FAIL', f'section {s.get("name", "?")}: missing "{k}"'))
        if s.get('name') in names:
            out.append(('FAIL', f'section name "{s.get("name")}" is used twice'))
        names.add(s.get('name'))
        for dv in s.get('devices', []):
            if dv not in d['tension_devices']:
                out.append(('FAIL', f'section "{s.get("name")}": unknown device "{dv}" (known: {sorted(d["tension_devices"])})'))
        if float(s.get('tension', 0)) >= float(cfg['tense_threshold']) and not s.get('devices'):
            out.append(('WARN', f'section "{s.get("name")}" is declared tense but names no device: say which one makes it tense'))
    parts = plan.get('parts') or []
    if not parts or (base is None and len(parts) < int(cfg['min_parts'])):     # a plan built into a score may add one part
        out.append(('FAIL', f'{len(parts)} part(s): a plan needs at least {cfg["min_parts"] if base is None else 1}'))
    seen = set()
    for part in parts:
        nm = part.get('name', '?')
        if nm in seen:
            out.append(('FAIL', f'part "{nm}" is named twice'))
        seen.add(nm)
        for k in part:
            if k not in PART_KEYS:
                out.append(('FAIL', f'part "{nm}": unknown key "{k}"'))
        if part.get('writing') and part['writing'] not in d['instrument_writing']:
            out.append(('WARN', f'part "{nm}": writing "{part["writing"]}" is not in arranging.json instrument_writing'))
        try:
            notes = part_notes(part, score, d)
        except (ValueError, KeyError, TypeError) as ex:
            out.append(('FAIL', f'part "{nm}": {ex}'))
            continue
        for ph in part.get('phrases', []):
            for k in ph:
                if k not in PHRASE_KEYS:
                    out.append(('FAIL', f'part "{nm}" bar {ph.get("bar")}: unknown phrase key "{k}"'))
            if ('notes' in ph) == ('device' in ph):
                out.append(('FAIL', f'part "{nm}" bar {ph.get("bar")}: a phrase has either "notes" or a "device"'))
            if int(ph.get('repeat', 1)) > 1 and not any(int(x) for x in (ph.get('transpose') or [0])) \
                    and not any(int(x) for x in (ph.get('vel_step') or [0])) and not part.get('unpitched'):
                out.append(('WARN', f'part "{nm}" bar {ph.get("bar")}: repeated {ph["repeat"]}x with no transpose or vel_step '
                                    f'- a copy, not a development (AGENTS.md "a repeat is not a return")'))
        rg, src = _range_for(part, d)
        if rg and not part.get('unpitched'):
            bad = sorted({n['p'] for n in notes if not rg[0] <= n['p'] <= rg[1]})
            if bad:
                out.append(('FAIL', f'part "{nm}": pitches {bad[:8]} are outside {rg[0]}-{rg[1]} ({src}): they play '
                                    f'silent or stretched'))
        arts = _arts_for(part)
        if arts:
            import sfz_render
            unknown = sorted({str(n['art']) for n in notes if n.get('art')
                              and not any(a in arts for a in (str(n['art']).lower(),) + sfz_render.ART_ALIASES.get(str(n['art']).lower(), ()))})
            if unknown:
                out.append(('WARN', f'part "{nm}": articulations {unknown} are not in the instrument\'s map '
                                    f'{sorted(arts)}: they play its default patch'))
        run, last, worst = 0, None, 0
        for n in notes:
            run = run + 1 if n['v'] == last else 1
            last = n['v']
            worst = max(worst, run)
        if worst > int(cfg['max_flat_velocity_run']) and not part.get('unpitched'):
            out.append(('WARN', f'part "{nm}": {worst} notes in a row at one velocity - a machine, not a player '
                                f'(write a shape: cresc, vel_step or per-note velocities)'))
    if not any(lvl == 'FAIL' for lvl, _ in out) and sections:
        prof = tension_profile(build(plan, d, base), sections, d)
        for s in sections:
            p = prof[s['name']]
            if p['tension'] >= float(cfg['tense_threshold']) and p['tense_frac'] < float(cfg['min_tense_frac']):
                out.append(('FAIL', f'section "{s["name"]}" is declared tension {p["tension"]:.2f} but only '
                                    f'{p["tense_frac"]:.0%} of it holds a minor second, tritone or major seventh '
                                    f'(need {float(cfg["min_tense_frac"]):.0%}): it is written consonant. Use one of its '
                                    f'devices ({", ".join(s.get("devices") or []) or "see notes_plan.py devices"})'))
    return out


def load(project):
    path = os.path.join(str(project), 'direction', 'notes.json')
    with open(path, encoding='utf-8') as fh:
        return json.load(fh), path


def preflight_rows(score, project_dir):
    """`preflight.notes_plan` rows: the plan's own problems, and whether the score still plays the plan's tension where
    it was declared (a score edited after it was built can lose a cluster). No plan, no row beyond an INFO."""
    if not project_dir:
        return []
    path = os.path.join(str(project_dir), 'direction', 'notes.json')
    if not os.path.exists(path):
        return [('INFO', 'preflight.notes_plan', 'no direction/notes.json: the notes were not planned per instrument '
                 '(scripts/notes_plan.py)')]
    try:
        plan, _ = load(project_dir)
    except ValueError as ex:
        return [('FAIL', 'preflight.notes_plan', f'notes.json is not valid JSON: {ex}')]
    d = data()
    out = [(lvl, 'preflight.notes_plan', msg) for lvl, msg in problems(plan, d, score)]   # heard with the score's other parts
    sections = plan.get('sections') or []
    cfg = d['notes_plan']
    if sections and not any(r[0] == 'FAIL' for r in out):
        prof = tension_profile(score, sections, d)
        for s in sections:
            p = prof[s['name']]
            if p['tension'] >= float(cfg['tense_threshold']) and p['tense_frac'] < float(cfg['min_tense_frac']):
                out.append(('FAIL', 'preflight.notes_plan', f'the score\'s section "{s["name"]}" (bars {s["from_bar"]}-'
                            f'{s["to_bar"]}) is declared tense in notes.json but sounds consonant ({p["tense_frac"]:.0%} '
                            f'tense, need {float(cfg["min_tense_frac"]):.0%}): rebuild with notes_plan.py build'))
        if not any(r[0] == 'FAIL' for r in out):
            out.append(('PASS', 'preflight.notes_plan', 'notes plan valid; every tense section sounds tense: ' + ', '.join(
                f'{k} {v["tense_frac"]:.0%}' for k, v in prof.items())))
    return out


# ------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    for c in ('check', 'report', 'build'):
        p = sub.add_parser(c)
        p.add_argument('project')
        if c == 'build':
            p.add_argument('--out', help='score path to write (default <project>/scores/main_score.json)')
            p.add_argument('--into', help='an existing score whose other tracks are kept (default: the plan\'s "into")')
    sub.add_parser('devices')
    a = ap.parse_args(argv)
    d = data()
    if a.cmd == 'devices':
        for k, v in d['tension_devices'].items():
            print(f'{k:24s} tension {v["tension"]:.2f}  intervals {v["intervals"]}  - {v["what"]}')
        print()
        for k, v in d['instrument_writing'].items():
            print(f'{k:14s} ' + ' | '.join(v.get('tension', [])))
        return 0
    import presets
    presets.add_project(a.project)
    plan, path = load(a.project)
    try:
        into = base_score(plan, a.project)
    except ValueError as ex:
        print(f'[FAIL] {ex}')
        return 1
    if a.cmd == 'check':
        rows = problems(plan, d, into)
        for lvl, msg in rows:
            print(f'[{lvl}] {msg}')
        n_fail = sum(1 for lvl, _ in rows if lvl == 'FAIL')
        print(f'{os.path.basename(path)}: {n_fail} FAIL, {len(rows) - n_fail} WARN')
        return 1 if n_fail else 0
    score = build(plan, d, into)
    if a.cmd == 'report':
        prof = tension_profile(score, plan.get('sections') or [], d)
        print(f'{"section":14s} {"declared":>8s} {"tense%":>7s} {"notes/beat":>10s} {"voices":>6s} register')
        for k, v in prof.items():
            print(f'{k:14s} {v["tension"]:8.2f} {v["tense_frac"]:7.0%} {v["density"]:10.2f} {v["voices"]:6d} {v["lo"]}-{v["hi"]}')
        return 0
    base = into
    if a.into:
        with open(a.into, encoding='utf-8') as fh:
            base = json.load(fh)
    score = build(plan, d, base)
    out = a.out or os.path.join(a.project, 'scores', 'main_score.json')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(score, fh, indent=1)
    n = sum(len(t.get('notes', [])) for t in score['tracks'])
    print(f'wrote {out}: {len(score["tracks"])} tracks, {n} notes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
