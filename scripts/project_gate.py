# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""project_gate.py - Stage 0 of the pipeline: is this a real project, before anything renders?

Checks (every problem is listed at once, nothing is guessed):
  1. scaffold folders exist (direction/ presets/ scores/ reports/)
  2. a research note reports/research_*.md cites a knowledge-base id and lists web sources (a URL)
  3. a direction sheet direction/*.json has the required fields
  4. every preset JSON in the project parses
  5. every non-built-in instrument / vocal track names a preset that exists exactly (no substring guessing)
  6. ambience and room come only from presets of this project: environments (character, a bed, known primitives and keys,
     no ambience built in scripts) and the score's space (presets/spaces/)
  7. an ambience of the project's own cites the biome measurement knowledge base: the direction sheet's "biome" block
     (biome_kb.py)

    python3 scripts/project_gate.py <project> [score.json]      # exit 1 when anything is missing
"""
import json
import os
import re
import sys
from pathlib import Path

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import environment as envmod
import presets
import soundbank as sb
import vocals
import world

SKILL = Path(HERE).parent
SCAFFOLD = ('direction', 'presets', 'scores', 'reports')   # out/, midi/, stems/ are created by the run
# each group is satisfied by any one of its keys (older sheets use other names)
DIRECTION_NEEDS = [('title', 'purpose', 'concept'), ('duration_s', 'duration_seconds'), ('tempo_bpm', 'bpm'),
                   ('key', 'mode'), ('feel',), ('avoid_feel',), ('spatial_staging', 'staging'),
                   ('loudness_lufs',), ('true_peak_max',), ('piece_type',)]
WEB_MARK = re.compile(r'^#+\s*web research', re.I | re.M)
HIT_KINDS = ('cut', 'motion', 'musical')
HIT_SYNC = ('hard', 'soft')
ENDINGS = ('hard_out', 'tail_out', 'combination')

# The director's research blocks: idiom, instrumentation, acoustics and predicted_gate_conflicts. They are how the
# research reaches the gate instead of stopping in the report - the idiom says which conventions this piece follows and
# which it must avoid, the instrumentation says what plays and why that part can exist, the acoustics say where the sound
# happens and what it is measured against, and the predictions say which rows are expected to disagree with the piece.
# Checked only when a sheet carries them, so a piece written before the blocks existed stays valid; a piece that carries
# one must fill it, because a half-written block is a promise nobody can keep.
IDIOM_KEYS = ('tradition', 'why', 'conventions', 'avoid_conventions', 'sources', 'cues')
INSTRUMENTATION_KEYS = ('parts', 'why', 'vocabulary')
PART_KEYS = ('part', 'preset', 'family', 'bank', 'role', 'why', 'articulations', 'range', 'backend', 'rejected')
ACOUSTICS_KEYS = ('why', 'space', 'room', 'sources', 'measurements')
CONFLICT_KEYS = ('row', 'why', 'expected', 'score_sha256')
SHA256 = re.compile(r'^[0-9a-f]{64}$')


_norm = presets._norm          # one implementation, in presets.py


def kb_document_ids():
    """`id` values from the frontmatter of every markdown file under knowledgebase/."""
    ids = set()
    for p in (SKILL / 'knowledgebase').rglob('*.md'):
        text = p.read_text(encoding='utf-8', errors='replace')
        head = text.split('---', 2)[1] if text.startswith('---') else ''
        ids.update(re.findall(r'^id:\s*["\']?([A-Za-z0-9_\-.]+)', head, re.M))
    return ids


KB_CITE = re.compile(r'\bid:\s*`?([A-Za-z0-9_.\-]+)`?')
KB_PATH = re.compile(r'knowledgebase/[A-Za-z0-9_./-]+\.md')


def cites_kb(text, ids):
    """True when a note names a knowledge-base id (research_kb.py writes `- id: x`) or links its file."""
    cited = set(KB_CITE.findall(text))
    cited.update(os.path.splitext(os.path.basename(t))[0] for t in KB_PATH.findall(text))
    return bool(cited & ids)


def is_builtin(tr):
    """True when the track needs no preset: a native GM / drum-kit name, env:, clone:, or a built-in formant voice.
    World names that merely stand in for a GM sound (oud -> nylon_guitar) are custom: they need a preset."""
    raw = tr.get('instrument', 'piano')
    if isinstance(raw, int):
        return True
    raw = str(raw)
    if raw.startswith(('env:', 'clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'sfx:')) or tr.get('role') == 'environment':
        return True
    k = _norm(raw)
    if world.INSTRUMENTS.get(k, k) != k:       # oud, kora, ney ...: a named stand-in for a GM sound, so it needs its own preset
        return False
    return k in sb.GM or k in sb.DRUM_KITS or k in sb.DRUM_ALIASES or k in vocals.INSTRUMENTS


def research_problems(project):
    notes = sorted((project / 'reports').glob('research_*.md')) if (project / 'reports').is_dir() else []
    if not notes:
        return ['no reports/research_<topic>.md (run: research_kb.py <project> --topic ... --tags ...)']
    ids = kb_document_ids()
    best = None                                   # the note closest to done, for a useful message
    for n in notes:
        t = n.read_text(encoding='utf-8', errors='replace')
        cites = cites_kb(t, ids)
        m = WEB_MARK.search(t)
        web = bool(m and re.search(r'https?://', t[m.end():]))
        if cites and web:
            return []
        if best is None or (cites, web) > best[1]:
            best = (n, (cites, web))
    n, (kb, web) = best
    lack = [x for x, ok in (('a knowledge-base id citation (run research_kb.py)', kb),
                            ('at least one URL under "Web research"', web)) if not ok]
    return [f'{n.name} lacks ' + ' and '.join(lack)]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def sheet_shape_problems(sheet):
    """Checks on the director's blocks, run only for the blocks a sheet actually carries.

    The sheet is a promise: sections in seconds that do not overlap, hits with a reason, a picture block that names
    its file. A sheet that contradicts itself is worse than a short one, because every later stage trusts it.
    """
    bad = []
    dur = sheet.get('duration_s', sheet.get('duration_seconds'))
    dur = float(dur) if _num(dur) else None
    hits_at = sheet.get('hits_at') or []
    if not isinstance(hits_at, list) or any(not _num(t) for t in hits_at):
        bad.append('hits_at as a list of seconds')

    secs = sheet.get('sections')
    if secs is not None:
        if not isinstance(secs, list):
            bad.append('sections as a list of {name, start_s, end_s, energy, role}')
        else:
            prev = None
            for i, s in enumerate(secs):
                name = (s or {}).get('name', f'sections[{i}]')
                if not isinstance(s, dict) or not _num(s.get('start_s')) or not _num(s.get('end_s')):
                    bad.append(f'{name}: needs start_s and end_s in seconds')
                    break
                if s['end_s'] <= s['start_s']:
                    bad.append(f'{name}: ends at {s["end_s"]} s, before it starts')
                    break
                if prev is not None and s['start_s'] < prev - 0.05:
                    bad.append(f'{name}: starts at {s["start_s"]} s, inside the section above it')
                    break
                if dur and s['end_s'] > dur + 0.5:
                    bad.append(f'{name}: ends at {s["end_s"]} s, past duration_s {dur:g}')
                    break
                prev = s['end_s']

    motifs = sheet.get('motifs')
    if motifs is not None and (not isinstance(motifs, list) or any(not isinstance(m, dict) or not m.get('name')
                                                                 for m in motifs)):
        bad.append('motifs as a list of {name, first_at_s, shape, returns}')

    ending = sheet.get('ending')
    if ending is not None and ending not in ENDINGS:
        bad.append(f'ending "{ending}" is not one of: {", ".join(ENDINGS)}')

    hits = sheet.get('hits')
    if hits is not None:
        if not isinstance(hits, list):
            bad.append('hits as a list of {t, kind, sync, sound, why}')
        else:
            for i, h in enumerate(hits):
                if not isinstance(h, dict) or not _num(h.get('t')):
                    bad.append(f'hits[{i}] needs t in seconds')
                    break
                if h.get('kind') not in HIT_KINDS:
                    bad.append(f'hits[{i}] kind "{h.get("kind")}" is not one of: {", ".join(HIT_KINDS)}')
                    break
                if h.get('sync') is not None and h['sync'] not in HIT_SYNC:
                    bad.append(f'hits[{i}] sync "{h["sync"]}" is hard or soft')
                    break
                if dur and h['t'] > dur + 0.05:
                    bad.append(f'hits[{i}] at {h["t"]} s is past duration_s {dur:g}')
                    break
            else:
                detailed = sorted(round(float(h['t']), 3) for h in hits)
                listed = sorted(round(float(t), 3) for t in hits_at if _num(t))
                if detailed != listed:
                    bad.append(f'hits and hits_at list different moments ({len(detailed)} vs {len(listed)}); '
                               f'hits_at is the summary listen.py checks')

    video = sheet.get('video')
    if video is not None:
        if not isinstance(video, dict):
            bad.append('video as an object (leave enabled false for a music-only piece)')
        elif video.get('enabled'):
            for k in ('source', 'master_profile'):
                if not video.get(k):
                    bad.append(f'video.{k} is empty while video.enabled is true')
            if not _num(video.get('fps')) or float(video.get('fps') or 0) <= 0:
                bad.append('video.fps is the picture rate (a number above 0)')
            if not isinstance(video.get('cuts'), list):
                bad.append('video.cuts is the cut list the hits came from')
            sync = video.get('cut_sync') or {}
            if not (_num(sync.get('early_ms')) and _num(sync.get('late_ms'))):
                bad.append('video.cut_sync needs early_ms and late_ms')

    delivery = sheet.get('delivery')
    if delivery is not None:
        if not isinstance(delivery, dict):
            bad.append('delivery as an object {format, sample_rate, bit_depth, stage}')
        elif not all(_num(delivery.get(k)) and delivery[k] > 0 for k in ('sample_rate', 'bit_depth') if k in delivery):
            bad.append('delivery.sample_rate and bit_depth are numbers above 0')
    meter = sheet.get('meter')
    if meter is not None:
        if not isinstance(meter, dict):
            bad.append('meter as an object {plan, why}')
        elif not _text(meter.get('why')):
            bad.append('meter.why: why these bars (4/4 when the pulse is the subject; 3/4, 6/8, 5/4, 7/8 or a '
                       'mixed plan otherwise)')
        elif not _text(meter.get('plan')):
            bad.append('meter.plan: the bars, in words or as a list of [bar, signature]')
    bad += research_block_problems(sheet)
    return bad


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _sentences(v):
    return isinstance(v, list) and bool(v) and all(_text(x) for x in v)


def _unknown_keys(block, allowed, where, bad):
    for k in block:
        if k not in allowed + ('_source',):
            bad.append(f'{where} has unknown key "{k}" (known: {", ".join(allowed)})')


def research_block_problems(sheet):
    """Problems in the four research blocks; [] when they are usable or absent (project_gate.sheet_shape_problems)."""
    bad = []
    idiom = sheet.get('idiom')
    if idiom is not None:
        if not isinstance(idiom, dict):
            bad.append('idiom as an object {tradition, why, conventions, avoid_conventions, sources}')
        else:
            _unknown_keys(idiom, IDIOM_KEYS, 'idiom', bad)
            for k in ('tradition', 'why'):
                if not _text(idiom.get(k)):
                    bad.append(f'idiom.{k} in words: which tradition this piece writes in, and why that one')
            for k in ('conventions', 'avoid_conventions', 'sources'):
                if k in idiom and not _sentences(idiom[k]):
                    bad.append(f'idiom.{k} as a list of sentences')
            if not (_sentences(idiom.get('conventions')) or _sentences(idiom.get('avoid_conventions'))):
                bad.append('idiom states no convention and no anti-pattern: a tradition with nothing to follow and nothing '
                           'to avoid is a word, not a direction')
            cues = idiom.get('cues')
            if cues is not None and not isinstance(cues, dict):
                bad.append('idiom.cues as an object {mode, tempo, articulation, density, ornamentation}')

    instrumentation = sheet.get('instrumentation')
    if instrumentation is not None:
        if not isinstance(instrumentation, dict):
            bad.append('instrumentation as an object {parts: [{part, why, ...}], why}')
        else:
            import families as famlib
            _unknown_keys(instrumentation, INSTRUMENTATION_KEYS, 'instrumentation', bad)
            if not _text(instrumentation.get('why')):
                bad.append('instrumentation.why: what this set of parts is for, in one sentence')
            parts = instrumentation.get('parts')
            if not isinstance(parts, list) or not parts:
                bad.append('instrumentation.parts as a non-empty list of {part, why}')
            else:
                listed = {_norm(x) for x in (sheet.get('instruments') or []) if _text(x)}
                seen = set()
                for i, part in enumerate(parts):
                    if not isinstance(part, dict):
                        bad.append(f'instrumentation.parts[{i}] must be an object {{part, why}}')
                        break
                    where = f'instrumentation.parts[{i}]'
                    _unknown_keys(part, PART_KEYS, where, bad)
                    name = part.get('part')
                    if not _text(name):
                        bad.append(f'{where}.part names the track or instrument it is about')
                        continue
                    key = _norm(name)
                    if key in seen:
                        bad.append(f'{where}: "{name}" is declared twice')
                    seen.add(key)
                    if listed and key not in listed and not key.startswith(('env:', 'sfx:')):
                        bad.append(f'{where}: "{name}" is not in the sheet\'s instruments list ({len(listed)} named); '
                                   f'the parts and the instruments must agree, or the score adds a part the sheet never decided')
                    if not _text(part.get('why')):
                        bad.append(f'{where}.why: why this part carries what it carries (a bank limit, a register, a texture)')
                    if part.get('family') is not None and part['family'] not in famlib.names():
                        bad.append(f'{where}.family "{part["family"]}" is not a family '
                                   f'(known: {", ".join(famlib.names())})')
                    rej = part.get('rejected')
                    if rej is not None and not (isinstance(rej, list) and rej and all(
                            isinstance(r, dict) and _text(r.get('instrument')) and _text(r.get('because')) and set(r) <= {'instrument', 'because'}
                            for r in rej)):
                        bad.append(f'{where}.rejected as a list of {{instrument, because}}: the instruments weighed for this part and why each lost')
                    if part.get('backend') is not None and not _text(part['backend']):
                        bad.append(f'{where}.backend in words: which engine plays it (synth:<id>, hybrid:<name>, a General MIDI program, sfz:<library>)')
                    if part.get('articulations') is not None and not _sentences(part['articulations']):
                        bad.append(f'{where}.articulations as a list of the articulations actually written')
            vocab = instrumentation.get('vocabulary')
            if vocab is not None and not _sentences(vocab):
                bad.append('instrumentation.vocabulary as a list of the playing terms the score uses')

    acoustics = sheet.get('acoustics')
    if acoustics is not None:
        if not isinstance(acoustics, dict):
            bad.append('acoustics as an object {why, space, room, sources}')
        else:
            _unknown_keys(acoustics, ACOUSTICS_KEYS, 'acoustics', bad)
            if not _text(acoustics.get('why')):
                bad.append('acoustics.why: what the space does for the piece, in one sentence')
            if not _sentences(acoustics.get('sources')):
                bad.append('acoustics.sources: at least one knowledge-base id, measurement or research note the room rests on '
                           '(a reverb time is cited or measured, never guessed)')
            room = acoustics.get('room')
            if room is not None and not isinstance(room, dict):
                bad.append('acoustics.room as an object (geometry, rt60_s, materials - the numbers live in the preset)')
            space = acoustics.get('space')
            sheet_space = sheet.get('space')
            if _text(space) and _text(sheet_space) and _norm(space) != _norm(sheet_space):
                bad.append(f'acoustics.space "{space}" is not the sheet\'s space "{sheet_space}": the description and the '
                           f'preset must name the same room')

    conflicts = sheet.get('predicted_gate_conflicts')
    if conflicts is not None:
        import gate_profiles as gp
        if not isinstance(conflicts, list):
            bad.append('predicted_gate_conflicts as a list of {row, why, expected, score_sha256} ([] when none is expected)')
        elif conflicts:
            seen = set()
            for i, c in enumerate(conflicts):
                if not isinstance(c, dict):
                    bad.append(f'predicted_gate_conflicts[{i}] must be an object {{row, why, expected, score_sha256}}')
                    break
                where = f'predicted_gate_conflicts[{i}]'
                _unknown_keys(c, CONFLICT_KEYS, where, bad)
                rid = gp.canonical(str(c.get('row') or ''))
                if rid not in gp.ROWS:
                    bad.append(f'{where}: "{c.get("row")}" is not a gate row (gate_profiles.py rows lists them)')
                    continue
                if rid in seen:
                    bad.append(f'{where}: {rid} is predicted twice')
                seen.add(rid)
                if len(str(c.get('why') or '').split()) < 6:
                    bad.append(f'{where}.why: what in this piece makes the row likely to fail, in a sentence')
                if not _text(c.get('expected')):
                    bad.append(f'{where}.expected: what the measurement is expected to say (the number, not "it fails")')
                if not SHA256.match(str(c.get('score_sha256') or '')):
                    bad.append(f'{where}.score_sha256: the sha256 of the score as written, so the prediction cannot be edited '
                               f'after the render (`sha256sum <score>`); rca.py turns the row into `mismatch` only when it matches')
                if gp.relax_authority(rid) == gp.RELAX_NEVER:
                    bad.append(f'{where}: {rid} is a tier-1 invariant, so no prediction makes it a `mismatch`; a fault is '
                               f'fixed in the notes, the presets or the placement')
    return bad


NOT_SHEETS = ('composer_brief.json', 'notes.json')   # direction/ files with their own checkers (composer_brief.py, notes_plan.py)


def direction_problems(project):
    sheets = sorted(s for s in (project / 'direction').glob('*.json') if s.name not in NOT_SHEETS) \
        if (project / 'direction').is_dir() else []
    if not sheets:
        return ['no direction/*.json (copy templates/direction_sheet.json and fill it)']
    last = []
    for s in sheets:
        try:
            d = json.loads(s.read_text(encoding='utf-8'))
        except Exception as e:
            last = [f'{s.name}: not valid JSON ({e})']
            continue
        if 'TODO' in s.read_text(encoding='utf-8'):
            last = [f'{s.name}: still has TODO placeholders; fill them in']
            continue
        miss = [' | '.join(g) for g in DIRECTION_NEEDS if not any(d.get(k) not in (None, '', [], {}) for k in g)]
        if 'hits_at' not in d:
            miss.append('hits_at (use [] if there are none)')
        stg = d.get('spatial_staging') or d.get('staging')
        if stg is not None and not isinstance(stg, dict):
            miss.append('spatial_staging as an object {name: {azimuth, distance}}')
        reason = str(d.get('gate_reason') or '').strip()
        if not reason:
            miss.append('gate_reason (one line: why this gate profile fits this piece)')
        shape = [] if miss else sheet_shape_problems(d)
        if not miss and not shape:
            return []
        parts = ([f'missing {", ".join(miss)}'] if miss else []) + shape
        last = [f'{s.name}: ' + '; '.join(parts)]
    return last


def preset_file_problems(project):
    out = []
    for p in sorted((project / 'presets').rglob('*.json')) if (project / 'presets').is_dir() else []:
        try:
            json.loads(p.read_text(encoding='utf-8'))
        except Exception as e:
            out.append(f'presets/{p.parent.name}/{p.name}: not valid JSON ({e})')
    return out


def closest_builtin(name):
    try:
        bank, prog, drum = sb.resolve(name)
    except KeyError:
        return None
    k = _norm(name)
    return next((g for g in sb.GM if g in k or k in g), None)


def track_problems(score, project):
    presets.add_project(str(project))
    out = []
    import sfx
    for i, tr in enumerate(score.get('tracks', [])):
        raw = str(tr.get('instrument', ''))
        if raw.startswith('sfx:'):
            eff = _norm(raw[4:])
            cfg = presets.find_sfx(eff)
            label = f'track "{tr.get("name", i)}"'
            if eff in sfx.AMBIENCE and not (cfg and cfg.get('generator') not in sfx.AMBIENCE):
                out.append(f'{label}: "{eff}" is ambience, not a one-hit effect; make it an environments preset and use env:<name> '
                           f'(presets.py scaffold environments <name> --project <dir>)')
            elif cfg is None and eff not in sfx.GENERATORS:
                out.append(f'{label}: unknown effect "{raw[4:]}"; known: {", ".join(sorted(sfx.GENERATORS))}, '
                           f'or write presets/sfx/{eff}.json (presets.py scaffold sfx {eff} --project <dir>)')
            elif cfg is not None:
                out += [f'sfx/{eff}.json: {p}' for p in sfx.preset_problems(cfg)]
                if _owned(cfg) and _placeholder(cfg.get('character')):
                    out.append(f'sfx/{eff}.json: "character" is empty or still the placeholder; write one sentence on the sound')
        if tr.get('fx'):
            out.append(f'track "{tr.get("name", i)}": an effects chain ("fx") is sound design and lives in the instrument preset '
                       f'(presets/instruments/{_norm(raw) or "<name>"}.json), not in the score')
        if raw.startswith('env:') and presets.find_environment(raw[4:]) is None:
            out.append(f'track "{tr.get("name", i)}": environment "{raw[4:]}" has no preset (it would render as silence); '
                       f'create: presets.py scaffold environments {_norm(raw[4:])} --project <dir>')
        if isinstance(tr.get('vocal'), dict):         # a track's own vocal block: same checks as a vocal preset
            from vocal_engine import config as vcfg
            out += [f'track "{tr.get("name", i)}" vocal: {w}' for w in vcfg.validate(tr['vocal'])]
        vp = presets.exact('vocals', tr.get('instrument', '')) if isinstance(tr.get('instrument'), str) else None
        if vp is not None:
            from vocal_engine import config as vcfg
            out += [f'vocals/{_norm(tr["instrument"])}.json: {w}' for w in vcfg.validate(vp)]
            if _owned(vp) and _placeholder(vp.get('character')):
                out.append(f'vocals/{_norm(tr["instrument"])}.json: "character" is empty or still the placeholder; write one sentence on who sings and how')
        if str(tr.get('instrument', '')).startswith('hybrid:'):
            import hybrid
            slug = str(tr['instrument']).split(':', 1)[1]
            try:
                hp = hybrid.preset(tr['instrument'])
            except ValueError as ex:
                out.append(f'track "{tr.get("name", i)}": {ex}')
                continue
            out += [f'presets/hybrids/{slug}.json: {x}' for x in hybrid.problems(hp)]
            if _owned(hp) and _placeholder(hp.get('character')):
                out.append(f'presets/hybrids/{slug}.json: "character" is empty or still the placeholder; write one sentence on the instrument')
            continue
        if is_builtin(tr):
            continue
        inst = tr.get('instrument', '')
        if str(inst).startswith('synth:'):
            # A modelled instrument is a preset too, but its name is `synth:<preset>`: the file is
            # presets/instruments/<preset>.json and the engine validates the physics, not a GM program.
            import instrument_synth
            try:
                vp = instrument_synth.preset(inst)
            except ValueError as ex:
                out.append(f'track "{tr.get("name", i)}": {ex}')
                continue
            slug = _norm(str(inst).split(':', 1)[1])
            out += [f'presets/instruments/{slug}.json: {x}' for x in instrument_synth.validate(vp)]
            if _owned(vp) and _placeholder(vp.get('character')):
                out.append(f'presets/instruments/{slug}.json: "character" is empty or still the placeholder; '
                           f'write one sentence on the instrument')
            continue
        if presets.exact('instruments', inst) is None and presets.exact('vocals', inst) is None:
            near = closest_builtin(inst)
            hint = f'; or use the built-in "{near}"' if near else ''
            out.append(f'track "{tr.get("name", i)}": instrument "{inst}" is not built in and has no exact preset '
                       f'presets/instruments/{_norm(inst)}.json or presets/vocals/{_norm(inst)}.json '
                       f'(create: presets.py scaffold instruments|vocals {_norm(inst)} --project <dir>{hint})')
    return out


def _placeholder(text):
    t = str(text or '').strip()
    return not t or t.startswith('ONE SENTENCE') or 'TODO' in t


def _owned(cfg):
    """True when the preset file lives in a project, not in the skill's shipped (fallback) presets."""
    src = cfg.get('_source') if cfg else None
    return bool(src) and not os.path.abspath(src).startswith(presets.SKILL_PRESETS)


def ambience_problems(score, project):
    """Ambience is made from presets of THIS project, written during research. Nothing is taken from the skill as it ships."""
    presets.add_project(str(project))
    out, env_tracks, has_bed = [], 0, False
    for i, tr in enumerate(score.get('tracks', [])):
        raw = tr.get('instrument', '')
        label = f'track "{tr.get("name", i)}"'
        if isinstance(raw, dict) or 'layers' in tr:
            out.append(f'{label}: the environment is written inline in the score; make it a preset in presets/environments/ and use env:<name>')
            continue
        if not str(raw).startswith('env:'):
            continue
        name = str(raw)[4:]
        cfg = presets.exact('environments', name)
        if cfg is None:
            continue                                   # track_problems already reports a missing preset
        if not _owned(cfg):
            out.append(f'{label}: environment "{name}" is a shipped example of the skill; copy it into the project and tune it: '
                       f'presets.py scaffold environments {_norm(name)} --from {_norm(name)} --project <dir>')
            continue
        if _placeholder(cfg.get('character')):
            out.append(f'environments/{_norm(name)}.json: "character" is empty or still the placeholder; write one sentence on the place and why these layers')
        env_tracks += 1
        # a bed is a layer with kind 'bed', several scenes mixed as one bed, or a scene that keeps sounding;
        # the rule lives in environment.preset_is_bed so a physical scene is judged by what it is
        has_bed = has_bed or envmod.preset_is_bed(cfg)
        for prob in envmod.preset_problems(cfg):
            out.append(f'environments/{_norm(name)}.json: {prob}')
    if env_tracks and not has_bed:
        out.append('no environment preset in the score has a bed (a steady, wide layer with nothing recognisable in it: a layer '
                   'with kind "bed", "scene_layers", or a scene with a continuous mechanism such as flow, foliage, granular, '
                   'rolling, gait or repeated_impact); a place needs one')
    scripts = Path(project) / 'scripts'
    for py in sorted(scripts.glob('*.py')) if scripts.is_dir() else []:
        text = py.read_text(encoding='utf-8', errors='replace')
        if re.search(r'^\s*(import environment|from environment import|.*synth_(noise_bed|resonant_gust|fm_chirp|impulse|stridulation|water|formant|doppler|rain|cricket|bird|voice_bouts|syllable))', text, re.M):
            out.append(f'scripts/{py.name}: builds ambience in code; put it in a preset in presets/environments/ and use env:<name> in the score')
    return out


def biome_problems(score, project):
    """An ambience of the project's own rests on cited biome measurements: the direction sheet's `biome` block names the
    biome(s) and the knowledge-base entries (knowledgebase/data/biome_measurements.json) the presets were written from."""
    import biome_kb
    return biome_kb.project_problems(score, project, _owned)


SOURCE_HEAD = re.compile(r'^#+\s*real-world references:\s*(.+?)\s*$', re.I | re.M)


RANGE_LINE = re.compile(r'^\W*range:\s*([A-Za-z0-9_.]+)\s+(-?\d+(?:\.\d+)?)\s*(?:-|\.\.|to)\s*(-?\d+(?:\.\d+)?)', re.I | re.M)


def reference_sections(project):
    """{slug: dict(urls, estimate, licence, todo, ranges)} from the 'Real-world references: <slug>' sections of reports/research_*.md.

    `ranges` holds the optional `Range: <preset key> <lo>-<hi>` lines: the measured span a preset value should sit in."""
    found = {}
    reports = Path(project) / 'reports'
    for n in sorted(reports.glob('research_*.md')) if reports.is_dir() else []:
        text = n.read_text(encoding='utf-8', errors='replace')
        heads = list(SOURCE_HEAD.finditer(text))
        for j, m in enumerate(heads):
            body = text[m.end(): heads[j + 1].start() if j + 1 < len(heads) else len(text)]
            body = re.split(r'^#{1,2}\s', body, maxsplit=1, flags=re.M)[0]
            est = re.search(r'no measurement found:\s*estimate\s*[:\-]?\s*(\S.*)', body, re.I)
            lic = bool(re.search(r'^\W*licen[cs]e:\s*(?!.*todo)\S', body, re.I | re.M))
            found[_norm(m.group(1))] = dict(
                urls=sorted(set(re.findall(r'https?://[^\s)>\]]+', body))),
                estimate=est.group(1).strip() if est else None, licence=lic,
                todo=bool(re.search(r'_TODO', body)),
                ranges=[(k, min(float(lo), float(hi)), max(float(lo), float(hi))) for k, lo, hi in RANGE_LINE.findall(body)])
    return found


def _values_for(cfg, key):
    """Every number a preset gives for `key`, at any depth. A contour [[t, v], ...] contributes its values, not its times."""
    out = []

    def nums(v):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            out.append(float(v))
        elif isinstance(v, list):
            if v and all(isinstance(x, list) and len(x) == 2 for x in v):
                for x in v:
                    nums(x[1])
            else:
                for x in v:
                    nums(x)

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == key:
                    nums(v)
                elif not k.startswith('_'):
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(cfg)
    return out


def _played_calls(cfg):
    """The project's own `calls` presets an environment preset plays (layers with "primitive": "animal_call")."""
    out = []
    for lyr in cfg.get('layers') or []:
        if isinstance(lyr, dict) and lyr.get('primitive') == 'animal_call' and lyr.get('call'):
            c = presets.exact('calls', str(lyr['call']))
            if c is not None and _owned(c):
                out.append((f'calls/{_norm(lyr["call"])}.json', c))
    return out


def range_problems(where, cfg, slug, ranges):
    """A preset value outside a measured `Range:` line fails unless the preset says why in one line:
    "deviations": {"<key>": "<reason>"}. Only the reason is checked, never the value: a piece may leave the
    measurement on purpose, but it has to say so."""
    out = []
    why = cfg.get('deviations') or {}
    for key, lo, hi in ranges:
        vals = _values_for(cfg, key)
        bad = [v for v in vals if v < lo or v > hi]
        if bad and not str(why.get(key, '')).strip():
            out.append(f'{where}: {key} {sorted(set(bad))[:4]} is outside the measured {lo:g}-{hi:g} for "{slug}"; '
                       f'move it inside, or give one line of reason in "deviations": {{"{key}": "..."}}')
    return out


# the score prefixes whose project-made presets must rest on research: ambience, effects, modelled and layered instruments
REFERENCE_KINDS = {'env': 'environments', 'sfx': 'sfx', 'synth': 'instruments', 'hybrid': 'hybrids'}


def reference_problems(score, project):
    """Every sound this project made itself (env:, sfx:, synth: and hybrid: presets in presets/) must say what real sound it rests on:
    "sources": [slug, ...] in the preset, and a '## Real-world references: <slug>' section with two URLs and a Licence line.
    'No measurement found: ESTIMATE <reason>' replaces the second URL only: it still cites one source and states the
    estimated range in numbers. A section that still carries research_kb.py's _TODO_ text is not research.
    Optional `Range: <key> <lo>-<hi>` lines are checked against the preset and the call presets it plays
    (see range_problems). Shipped defaults are neutral and need none. Project mode only."""
    presets.add_project(str(project))
    refs, out, seen = reference_sections(project), [], set()
    for i, tr in enumerate(score.get('tracks', [])):
        raw = str(tr.get('instrument', ''))
        kind = REFERENCE_KINDS.get(raw.split(':', 1)[0]) if ':' in raw else None
        if kind is None:
            continue
        name = _norm(raw.split(':', 1)[1])
        cfg = presets.exact(kind, name)
        if cfg is None or not _owned(cfg) or (kind, name) in seen:
            continue
        seen.add((kind, name))
        where = f'{kind}/{name}.json'
        if kind in ('instruments', 'hybrids'):
            # a modelled or layered instrument's `sources` is free text (a book, a page); only the entries that are research
            # slugs (one word, no spaces) point at a section. An invented sound has no real one to rest on and says so.
            if cfg.get('invention') is True:
                continue
            slugs = [_norm(x) for x in cfg.get('sources') or [] if isinstance(x, str) and x.strip() and ' ' not in x.strip()]
        else:
            slugs = [_norm(x) for x in cfg.get('sources') or []]
        if not slugs:
            what = 'no research slug in "sources"' if kind in ('instruments', 'hybrids') else 'no "sources"'
            out.append(f'{where}: {what}. Research the real sound, add a "## Real-world references: <slug>" section to '
                       f'reports/research_<topic>.md (research_kb.py --sounds), and list the slug in "sources"'
                       + (' (or mark an invented instrument "invention": true)' if kind in ('instruments', 'hybrids') else ''))
        played = _played_calls(cfg) if kind == 'environments' else []
        for slug in slugs:
            sec = refs.get(slug)
            if sec is None:
                out.append(f'{where}: source "{slug}" has no "## Real-world references: {slug}" section in reports/research_*.md')
                continue
            urls, est = sec['urls'], sec['estimate']
            if sec['todo']:
                out.append(f'{where}: source "{slug}" still has the template\'s _TODO_ text; replace it with the sources and values you found')
            if est and (not urls or not re.search(r'\d', est)):
                out.append(f'{where}: source "{slug}" is an ESTIMATE with no cited range: name at least one source (URL) it '
                           f'rests on and the estimated values in numbers')
            elif len(urls) < 2 and not est:
                out.append(f'{where}: source "{slug}" has {len(urls)} URL(s); give at least two, or one plus '
                           f'"No measurement found: ESTIMATE <the range, in numbers>"')
            elif not sec['licence']:
                out.append(f'{where}: source "{slug}" has no "Licence:" line (say whether the recording may be kept, or that it was only analysed)')
            if sec['ranges']:
                out += range_problems(where, cfg, slug, sec['ranges'])
                for cwhere, ccfg in played:
                    if slug in [_norm(x) for x in ccfg.get('sources') or []]:
                        out += range_problems(cwhere, ccfg, slug, sec['ranges'])
    return list(dict.fromkeys(out))


def mix_preset_problems(score, project):
    """The piece's mix must be a mix preset of THIS project (kind "mix"), written for the piece, not the shipped default.

    Only the requirement that the preset is the project's own and described is enforced. What it contains is its own business: a key
    it leaves out is the shipped default (references/data/mix_defaults.json), and nothing is forced to be restated. A score that names
    no `mix_preset` is judged as `default`, which is the shipped one unless the project has its own file of that name."""
    presets.add_project(str(project))
    name = score.get('mix_preset') or 'default'
    cfg = presets.exact('mix', name)
    if cfg is None:
        return [f'score mix_preset "{name}" has no preset; create it: presets.py scaffold mix {_norm(name)} --project <dir>']
    if not _owned(cfg):
        return [f'score mix_preset "{name}" is the shipped default mix, not this project\'s: a piece has its own mix preset. '
                f'Create it: presets.py scaffold mix <name> --project <dir> (it lists only what the piece changes), and name it in the score\'s "mix_preset"']
    if _placeholder(cfg.get('character')):
        return [f'mix/{_norm(name)}.json: "character" is empty or still the placeholder; write one sentence on what the mix is for']
    return []


def space_problems(score, project):
    """The piece's room must be a space preset of this project (kind "spaces"), written from the research."""
    presets.add_project(str(project))
    name = score.get('space') or score.get('room')
    if not name:
        return ['score has no "space": name a preset in presets/spaces/ (scaffold: presets.py scaffold spaces <name> --project <dir>)']
    if name == 'none':
        return []
    cfg = presets.exact('spaces', name)
    if cfg is None:
        return [f'score space "{name}" has no preset; create it: presets.py scaffold spaces {_norm(name)} --project <dir>']
    if not _owned(cfg):
        return [f'score space "{name}" is a shipped fallback of the skill; copy it into the project and tune it: '
                f'presets.py scaffold spaces {_norm(name)} --from {_norm(name)} --project <dir>']
    if _placeholder(cfg.get('character')):
        return [f'spaces/{_norm(name)}.json: "character" is empty or still the placeholder; write one sentence on the place']
    return []


def _mix_immersive(score):
    name = score.get('mix_preset')
    if not name:
        return None
    try:
        imm = (presets.exact('mix', name) or {}).get('immersive') or {}
    except Exception:
        return None
    return imm if imm.get('enabled') else None


mix_immersive = _mix_immersive          # the one reader of a score's enabled immersive block (quality_gate uses it too)


def staging_report(score, project):
    """One line per track: where it sits and by which route the mixer will spatialise it (information, never blocks)."""
    presets.add_project(str(project))
    space = presets.exact('spaces', score.get('space') or score.get('room') or '') or {}
    imm = _mix_immersive(score)
    out = []
    for i, tr in enumerate(score.get('tracks', [])):
        inst = tr.get('instrument', '')
        if isinstance(inst, int):
            cfg = {}
        elif str(inst).startswith('sfx:'):
            cfg = presets.exact('sfx', str(inst)[4:]) or {}
        elif str(inst).startswith('env:'):
            cfg = presets.exact('environments', str(inst)[4:]) or {}
        else:
            # find_instrument resolves `synth:<preset>` to the modelled instrument's own file; exact() does not.
            cfg = presets.find_instrument(inst) or presets.exact('vocals', inst) or {}
        sp = dict(cfg.get('spatial') or {}, **(tr.get('spatial') or {}))
        if not sp:
            out.append(f'staging {tr.get("name", i)}: no spatial block (plain pan)')
            continue
        role = tr.get('role') or cfg.get('role') or 'chord'
        kind = sp.get('kind', 'bed' if tr.get('role') == 'environment' or role == 'environment' else None)
        route = 'binaural' if sp.get('binaural') or sp.get('trajectory') else 'stereo'
        if imm and role != 'environment' and sp.get('binaural') is not False:
            route = 'binaural'
        if kind == 'bed':
            route = 'stereo (bed)'
        elif kind == 'spot' and 'binaural' not in sp and (space.get('binaural') or {}).get('spot') and not (imm and role != 'environment'):
            route = 'binaural (spot)'
        out.append(f'staging {tr.get("name", i)}: azimuth {sp.get("azimuth", 0)}, distance {sp.get("distance", 1.5)} m, {route}')
    return out


def staging_of(project):
    for s in sorted((project / 'direction').glob('*.json')) if (project / 'direction').is_dir() else []:
        try:
            d = json.loads(s.read_text(encoding='utf-8'))
        except Exception:
            continue
        if isinstance(d.get('spatial_staging') or d.get('staging'), dict):
            return d.get('spatial_staging') or d.get('staging')
    return {}


def stage_problems(score, project):
    """Every custom preset in use needs its own spot on the stage (azimuth + distance); a shared spot is flat."""
    presets.add_project(str(project))
    out, spots, staging = [], {}, staging_of(Path(project))
    for i, tr in enumerate(score.get('tracks', [])):
        if is_builtin(tr):
            continue
        inst = tr.get('instrument', '')
        cfg = presets.exact('instruments', inst) or presets.exact('vocals', inst)
        if cfg is None:
            continue                                  # already reported by track_problems
        sp = cfg.get('spatial') or {}
        if 'azimuth' not in sp or 'distance' not in sp:
            out.append(f'preset "{_norm(inst)}" has no spatial.azimuth and spatial.distance '
                       '(place it from the direction sheet\'s staging; template: presets.py scaffold)')
            continue
        spots.setdefault((float(sp['azimuth']), float(sp['distance'])), []).append(_norm(inst))
        want = {_norm(k): v for k, v in staging.items() if isinstance(v, dict)}.get(_norm(inst))
        try:
            if want and (abs(float(want['azimuth']) - float(sp['azimuth'])) > 10 or abs(float(want['distance']) - float(sp['distance'])) > 0.75):
                out.append(f'preset "{_norm(inst)}" sits at azimuth {sp["azimuth"]}, distance {sp["distance"]} but the direction '
                           f'sheet stages it at azimuth {want["azimuth"]}, distance {want["distance"]}; make them agree')
        except (KeyError, TypeError, ValueError):
            pass                                       # unfilled placeholders are caught by the TODO check
    for (az, d), names in spots.items():
        if len(set(names)) > 1:
            out.append(f'flat stage: {", ".join(sorted(set(names)))} all sit at azimuth {az}, distance {d}; '
                       'give each its own azimuth/distance')
    return out


def requested_place(tr, pc, cfg):
    """(role, elevation, spatial, instrument) of one track as the score asks for it: track spatial, else the instrument
    preset `pc`, else the mix preset's height_by_role (when `cfg`, its immersive block, is on). The elevation stays the
    REQUESTED one: bass and drums are anchors at 0 deg and the mixer floors them (mixer.py), so a caller that reports the
    placement the mixer applies floors them itself (quality_gate._place_of); the gate rows use this value to tell the
    writer that the height will be ignored."""
    inst = tr.get('instrument', '')
    tr_sp = tr.get('spatial') or {}
    sp = dict((pc or {}).get('spatial') or {})
    sp.update(tr_sp)
    role = tr.get('role') or (pc or {}).get('role') or 'chord'
    imm = cfg if (cfg or {}).get('enabled') else None
    if imm and 'elevation' not in tr_sp and float(sp.get('elevation', 0.0)) == 0.0:
        el = float((imm.get('height_by_role') or {}).get(role, 0.0))
    elif 'elevation' in sp:
        el = sp['elevation']
    else:
        el = (cfg.get('height_by_role') or {}).get(role, 0.0) if cfg else 0.0
    return role, float(el), sp, inst


def effective_elevations(score, cfg, project):
    """{track name: (role, elevation, spatial, instrument)}, see requested_place."""
    presets.add_project(str(project))
    out = {}
    for i, tr in enumerate(score.get('tracks', [])):
        inst = tr.get('instrument', '')
        pc = presets.exact('instruments', inst) or presets.exact('vocals', inst) or {}
        out[tr.get('name', f'track{i}')] = requested_place(tr, pc, cfg)
    return out


def immersive_problems(score, project):
    """When the piece's mix preset switches "immersive" on: the block must be real, the head data present, heights legal
    (within max_elevation, none on bass or drums), agreeing with the direction sheet, and at least min_height_tracks lifted."""
    presets.add_project(str(project))
    name = score.get('mix_preset')
    mp = presets.exact('mix', name) if name else None
    cfg = (mp or {}).get('immersive')
    if not cfg or not cfg.get('enabled'):
        return []
    out = []
    if not isinstance(cfg.get('height_by_role'), dict) or 'max_elevation' not in cfg:
        out.append(f'mix preset "{name}": immersive needs height_by_role {{role: degrees}} and max_elevation (scaffold: presets.py scaffold mix)')
    if _placeholder(mp.get('character', '')):
        out.append(f'mix preset "{name}": "character" is empty or still the placeholder; immersive pieces need the mix described')
    out += head_set_problems(cfg, name)
    staging = {_norm(k): v for k, v in staging_of(Path(project)).items() if isinstance(v, dict)}
    mx, lifted = float(cfg.get('max_elevation', 60.0)), 0
    for tname, (role, el, sp, inst) in effective_elevations(score, cfg, project).items():
        if role in ('bass', 'drum') and el != 0:
            out.append(f'track "{tname}": a {role} at elevation {el:g} cannot be placed by ear (no pinna cue at low frequency); set it to 0')
            el = 0.0                                                    # the mixer floors it, so it is not a lifted track
        if abs(el) > mx:
            out.append(f'track "{tname}": elevation {el:g} is beyond max_elevation {mx:g}')
        want = staging.get(_norm(tname)) or staging.get(_norm(inst))
        if want and 'elevation' in want and 'elevation' in sp and abs(float(want['elevation']) - el) > 10:
            out.append(f'track "{tname}": elevation {el:g} but the direction sheet stages it at {want["elevation"]}; make them agree')
        lifted += el >= 3.0
    if lifted < int(cfg.get('min_height_tracks', 1)):
        out.append(f'immersive is on but only {lifted} track(s) are lifted (min_height_tracks {cfg.get("min_height_tracks", 1)}): '
                   'raise pads/environments in height_by_role or the staging, or turn immersive off')
    return out


def head_set_problems(cfg, name=None):
    """The head set this piece renders with must be on disk: the set `immersive.hrtf.dataset` names, or for an empty
    name the primary SADIE II H11 set, or FABIAN when the primary set is not installed (head_sets.resolve). A named set
    that is missing is a problem, because the render would quietly use another head."""
    from spatial_hrtf import head_sets
    want = str(((cfg or {}).get('hrtf') or {}).get('dataset') or '')
    where = f'mix preset "{name}": ' if name else ''
    try:
        path, used = head_sets.resolve(want)
    except FileNotFoundError as e:
        return [f'{where}immersive.hrtf.dataset "{want}": {e}']
    if path:
        return [] if os.path.exists(path) else [f'{where}head set {used} is missing at {path}']
    try:
        from spatial_hrtf import data
        if data.ready():
            return []
    except Exception as e:
        return [f'immersive: spatial_hrtf could not be loaded ({e})']
    return [f'immersive needs measured head data: run `{head_sets.FETCH_PRIMARY}` for the primary SADIE II '
            f'{head_sets.PRIMARY_SUBJECT} set, or `python -m spatial_hrtf.data` from scripts/ for the FABIAN fallback '
            '(setup_project.py does both)']


def head_set_warnings(score, project):
    """One line when an immersive piece that names no head set will render with FABIAN because the primary SADIE II
    H11 set is not on this machine. Returns lines, never blocks."""
    presets.add_project(str(project))
    name = (score or {}).get('mix_preset')
    mp = presets.exact('mix', name) if name else None
    cfg = (mp or {}).get('immersive') or {}
    if not cfg.get('enabled'):
        return []
    from spatial_hrtf import head_sets
    try:
        _path, _used, note = head_sets.explain(str((cfg.get('hrtf') or {}).get('dataset') or ''))
    except FileNotFoundError:
        return []                      # immersive_problems reports a named set that is missing
    return [f'mix preset "{name}": {note}'] if note else []


def space_acoustics_warnings(score, project):
    """A space that declares one room and simulates another. Returns lines, never blocks.

    A space preset holds a decay (`room.rt60`) and, when it carries a geometry, a second description of the same room
    (box, materials, absorbers) that Eyring turns into a decay of its own. They are allowed to disagree only by the
    width of the model. The example hall did: 2.1 s declared against 9.6 s from its own box, because a 1400-seat hall
    is mostly audience and the materials had none (references/spatial/room-physics-audit.md R2).
    """
    presets.add_project(str(project))
    name = (score or {}).get('space') or (score or {}).get('room')
    if not name or str(name) == 'none':
        return []
    try:
        cfg = presets.exact('spaces', str(name))
    except Exception:
        return []
    if not isinstance(cfg, dict):
        return []
    from spatial_hrtf import room as room_mod
    out = []
    declared = float((cfg.get('room') or {}).get('rt60') or 0.0)
    refl = cfg.get('reflections') or {}
    geom = refl.get('geometry')
    if geom and declared > 0:
        bands, t60 = room_mod.eyring_rt60(geom)
        t_mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0] or t60))
        if declared > 0 and abs(t_mid / declared - 1.0) > 0.30:
            out.append(f'spaces/{name}: room.rt60 declares {declared:g} s, but Eyring on its own geometry and materials '
                       f'gives {t_mid:.2f} s. The two describe one room: give the box its absorbers (an audience, a '
                       f'carpet) or set room.rt60 from the geometry (references/spatial/room-physics-audit.md R2)')
    late = refl.get('late') or {}
    got = late.get('rt60_s')
    if isinstance(got, (int, float)) and declared > 0 and abs(float(got) / declared - 1.0) > 0.20:
        out.append(f'spaces/{name}: the late field decays in {float(got):g} s while the shared return uses room.rt60 '
                   f'{declared:g} s, so the stereo and the binaural master sit in two different rooms; write "auto" '
                   f'or the same number')
    if 'reverb_decay_s' in refl:
        out.append(f'spaces/{name}: reflections.reverb_decay_s is read by nothing (the tail\'s decay is room.rt60 or '
                   f'reflections.late.rt60_s); remove it so the preset says only what it does')
    return out


def warnings(project, score=None):
    """Settings that are stored but not applied, or applied twice. Returns lines, never blocks."""
    out = (double_distance_warnings(score, project) + staging_report(score, project)) if score else []
    presets.add_project(str(project))
    if score:
        out += space_acoustics_warnings(score, project)
        out += head_set_warnings(score, project)
    if score is not None:
        import sfz_libs
        out += sfz_libs.sfz_warnings(score, project)
        refs = {t for t, _, _ in sfz_libs.score_refs(score)}
        import part_profile
        for t in score.get('tracks', []):          # the libraries' authors: "reverb is essential"
            if t.get('name') not in refs:
                continue
            inst_cfg = presets.find_instrument(str(t.get('instrument', ''))) or {}
            if part_profile.is_wet(part_profile.for_track(t, inst_cfg)):
                continue      # the room is on the sample: adding reverb is the fault, not the fix (VSCO audit F1)
            if float(t.get('reverb', inst_cfg.get('reverb', 0.0))) <= 0.0:
                out.append(f'track "{t.get("name")}" plays an SFZ library with no reverb: the libraries are dry and recorded in different rooms; set reverb on the instrument preset')
    if score is not None and not score.get('piece_type'):
        import gate_profiles
        gp = gate_profiles.resolve(score)
        out.append(f'no "piece_type" in the score: the gate inferred "{gp.label}" ({gp.how}{": " + gp.why if gp.why else ""}). '
                   f'Declare it ("piece_type": "..."; gate_profiles.py list) so the gate does not depend on keywords')
    for name, cfg in presets.load('environments').items():
        if _owned(cfg):
            out += [f'environments/{name}.json: {w}' for w in envmod.legacy_alias_warnings(cfg)]
    imm = _mix_immersive(score) if score is not None else None
    names = []
    for p in sorted((project / 'presets').rglob('*.json')) if (project / 'presets').is_dir() else []:
        try:
            sp = json.loads(p.read_text(encoding='utf-8')).get('spatial') or {}
        except Exception:
            continue
        if ('elevation' in sp or 'space' in sp) and not sp.get('binaural'):
            if imm:
                continue
            names.append(p.stem)
    if not names:
        return out
    return out + [f'{len(names)} preset(s) set spatial.elevation/space ({", ".join(names[:3])}{", ..." if len(names) > 3 else ""}); '
            'the mixer stores but does not apply them unless spatial.binaural is true (azimuth, distance, width, reverb are applied)']


def double_distance_warnings(score, project):
    """An env track whose preset layers already set a distance, plus a track-level distance, is filtered twice."""
    presets.add_project(str(project))
    out = []
    for tr in score.get('tracks', []):
        inst = str(tr.get('instrument', ''))
        if not inst.startswith('env:') and tr.get('role') != 'environment':
            continue
        cfg = presets.find_environment(inst.split(':', 1)[-1]) or {}
        track_d = float((tr.get('spatial') or {}).get('distance', 0) or 0)
        # A physical scene propagated itself (propagate.py). The mixer skips its own distance law for that stem, so the
        # track distance only pans; saying so beats silently ignoring it.
        scene_d = ((cfg.get('scene') or {}).get('propagation') or {}).get('distance_m')
        if scene_d is None:
            ds = [float((l.get('propagation') or {}).get('distance_m')) for l in cfg.get('scene_layers') or []
                  if (l.get('propagation') or {}).get('distance_m') is not None]
            scene_d = max(ds) if ds else None
        if scene_d is not None and track_d > 1.5:
            out.append(f'track "{tr.get("name", inst)}": the scene already propagated this sound from {float(scene_d):g} m '
                       '(1/r, air loss, ground reflection); the track\'s spatial.distance now only sets pan and width — '
                       'set the distance in the scene propagation, not twice')
            continue
        layered = any(float((l.get('spatial') or {}).get('distance', 0)) > 2.0 for l in cfg.get('layers', []))
        if layered and track_d > 1.5:
            out.append(f'track "{tr.get("name", inst)}": distance is set in the environment preset layers and again on the '
                       'track, so the highs are filtered twice; keep one (layer distances for a scene, track distance for one bed)')
    return out


def gate_problems(score, project):
    """Gate profiles (project presets/gate/) must be valid, the score's piece_type must name one, and its "gate" overrides must pass."""
    import gate_profiles
    import sfz_libs
    out = gate_profiles.problems([str(project)]) + sfz_libs.problems([str(project)])
    out += gate_profiles.project_profile_problems(score, project)
    if score is not None:
        out += gate_profiles.resolve(score).errors + sfz_libs.sfz_problems(score, project)
    return out


def output_problems(score):
    """The score's `output_targets` must name formats the engine can build; nothing renders for a target it cannot."""
    import render_targets
    return render_targets.problems(score)


def problems(score, project):
    project = Path(project).resolve()
    out = [f'missing folder {d}/ (run: setup_project.py --new-project <dir>)' for d in SCAFFOLD if not (project / d).is_dir()]
    out += research_problems(project) + direction_problems(project) + preset_file_problems(project)
    if score is not None:
        out += track_problems(score, project) + stage_problems(score, project) + ambience_problems(score, project) + biome_problems(score, project) + reference_problems(score, project) + space_problems(score, project) + mix_preset_problems(score, project) + immersive_problems(score, project)
        out += gate_problems(score, project) + output_problems(score)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    project = Path(sys.argv[1])
    if not project.is_dir() or (len(sys.argv) > 2 and not Path(sys.argv[2]).is_file()):
        sys.exit(f'project folder or score file not found: {sys.argv[1:3]}')
    score = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')) if len(sys.argv) > 2 else None
    probs = problems(score, project)
    for w in warnings(project, score):
        print('WARN ', w)
    for p in probs:
        print('FAIL ', p)
    print('project gate:', 'BLOCKED' if probs else 'ok')
    sys.exit(1 if probs else 0)


if __name__ == '__main__':
    main()
