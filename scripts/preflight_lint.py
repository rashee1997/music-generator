# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""preflight_lint.py - problems a render would find, read from the score and the presets before any audio is made.

`pattern_audit.py` judges the notes (collisions, voicing, mud). This module judges the notes against what plays them:
the patch's range, the sound's length, the section lines, the mixer's rules for a figure part, and the places in the room.
Each row is a fact about files that exist before rendering, so it costs seconds instead of a render. Every row here was
found by a render that failed; none of them replaces the audio rows, which stay in the stem gate and the quality gate.

    rows = preflight_lint.checks(score, project_dir)        # [(level, name, detail)]

More rows live beside this file: preflight_levels.py (stem_level, arc, tempo, roughness: from the score alone) and
preset_probe.py (probe.*: each one-shot effect rendered once). `checks()` runs all three. lint_coverage.py says, for every
audio row, what here catches it or why only audio can.

Rows
    preflight.range         FAIL  a note is above or below the sampled range of its SFZ patch (it plays silent or stretched)
    preflight.plan          FAIL  no direction/plan.json, or a plan the person has not approved (or that changed after
                                  they did); WARN approved with no piano sketch heard yet; PASS skipped at their word (plan_gate.py)
    preflight.composer_brief WARN no direction/composer_brief.json; FAIL an incomplete brief or a hook not played where it
                                  says; WARN a part that repeats more than max_copy_share of its bars exactly
    preflight.notes_plan    INFO no direction/notes.json; FAIL a plan error (range, schema) or a section declared tense
                                  that the score plays consonant; WARN a copied repeat, a flat velocity run, an unknown art
    preflight.sfx_length    FAIL  a one-shot's event is cut before its sound has played 75 % of its length (the cut is a click)
    preflight.fx_plan       WARN  no `fx_plan` in STATUS.md; FAIL the TODO stub setup_project.py scaffolds (the mandatory per-stem fx decision is unwritten)
    preflight.fx_project    FAIL  an fx chain names a shipped chain with no project presets/fx/<name>.json (shipped defaults are starting points, never verbatim)
    preflight.section_edge  WARN  a sparse sound starts in one section and its tail runs into another that has none of its events
    preflight.unison        WARN  two instruments hold the same pitch above middle C for three beats or more (beating, roughness)
    preflight.figure_level  WARN  a figure-family part (melody, lead, vocal) plays only the quiet sections: the mixer lifts it to full level
    preflight.placement     WARN  two parts that play together sit under 25 degrees apart in azimuth and under 15 in elevation

The limits are starting values taken from the failures above, not measured limits. A row that does not apply says so as INFO.
"""
import json
import os
import re

import numpy as np

AZ_MIN_DEG, EL_MIN_DEG = 25.0, 15.0      # the gate's own z-separation limits (quality gate row spatial.z_separation)

# ------------------------------------------------------------------ helpers
import gate_constants
import presets
import roles

# preflight.preset_fields: the kinds a project may document with presets/<kind>/_fields.json (every kind in
# presets.KINDS). preflight.preset_keys: a kind whose engine ignores an unknown top-level key
# (its read keys come from vocal_engine/config.read_keys and spatial_hrtf/room.SPACE_KEYS).
PRESET_PROJECT_FIELDS = tuple(presets.KINDS)   # every preset kind can be documented by a project


def k_SFX_MIN_FRACTION():
    return gate_constants.get("preflight.sfx_min_fraction")


def k_UNISON_MIN_BEATS():
    return gate_constants.get("preflight.unison_min_beats")


def k_UNISON_MIN_PITCH():
    return gate_constants.get("preflight.unison_min_pitch")


def k_QUIET_ENERGY():
    return gate_constants.get("preflight.quiet_energy")


def k_QUIET_SHARE():
    return gate_constants.get("preflight.quiet_share")


def k_PLACEMENT_MIN_SHARED():
    return gate_constants.get("preflight.placement_min_shared")


def k_SPARSE_MAX_BEATS():
    return gate_constants.get("preflight.sparse_max_beats")


def k_MASTER_HP_MAX_HZ():
    return gate_constants.get("preflight.master_hp_max_hz")


def k_MASTER_HP_LOST_DB():
    return gate_constants.get("preflight.master_hp_lost_db")


def k_MASTER_HP_LOST_SHARE():
    return gate_constants.get("preflight.master_hp_lost_share")


def _clock(score):
    """beats -> seconds, on the tempo map the renderer plays (a flat bpm looked at the wrong place)."""
    import gate_clock
    return gate_clock.seconds_fn(score)


def _tracks(score):
    return [t for t in score.get('tracks') or [] if t.get('notes')]


def _kind_name(track):
    inst = str(track.get('instrument') or '')
    if ':' in inst:
        kind, name = inst.split(':', 1)
        return kind, name
    return 'instrument', inst


def _preset(lookup, kind, name):
    try:
        return lookup(kind, name)
    except Exception:
        return None


def default_lookup(kind, name):
    import presets
    if kind == 'sfx':
        return presets.find_sfx(name)
    if kind == 'env':
        return presets.find_environment(name)
    return presets.find_instrument(name)


_NOTE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}


def _key_value(text):
    text = text.strip().lower()
    if re.fullmatch(r'-?\d+', text):
        return int(text)
    m = re.fullmatch(r'([a-g])([#b]?)(-?\d)', text)
    if not m:
        return None
    pc = _NOTE[m.group(1)] + (1 if m.group(2) == '#' else -1 if m.group(2) == 'b' else 0)
    return 12 * (int(m.group(3)) + 1) + pc          # C4 = 60, the SFZ default


_KEY_RE = re.compile(r'(?<![A-Za-z_])(lokey|hikey|key)\s*=\s*([0-9]+|[a-gA-G][#b]?-?[0-9])')


def sfz_range(path, depth=3):
    """(lowest, highest) key that has a sample in this SFZ file and the files it includes, or None."""
    if depth < 0 or not os.path.isfile(path):
        return None
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    lo, hi = [], []
    for kind, val in _KEY_RE.findall(text):
        k = _key_value(val)
        if k is None:
            continue
        if kind == 'lokey':
            lo.append(k)
        elif kind == 'hikey':
            hi.append(k)
        else:                         # `key=` sets both ends of a one-key region
            lo.append(k)
            hi.append(k)
    for inc in re.findall(r'#include\s+"([^"]+)"', text):
        sub = sfz_range(os.path.join(os.path.dirname(path), inc), depth - 1)
        if sub:
            lo.append(sub[0])
            hi.append(sub[1])
    return (min(lo), max(hi)) if lo and hi else None


def default_patch_range(block, project_dir=None):
    """The sounding key range of an instrument preset's `sfz` block, or None when the library is not installed."""
    try:
        import sfz_libs
        import sfz_render
        block = sfz_render.expand_block(block)        # a library `instrument` resolves to its default patch
        eff = sfz_libs.effective_block(block, project_dir)
        path = sfz_libs.find_patch(eff['library'], eff['patch'], project_dir)
    except Exception:
        return None
    return sfz_range(str(path))


# ------------------------------------------------------------------ rows
def range_rows(score, lookup, patch_range, project_dir):
    out = []
    for t in _tracks(score):
        kind, name = _kind_name(t)
        if kind != 'instrument':
            continue
        preset = _preset(lookup, kind, name)
        block = (preset or {}).get('sfz')
        if not block:
            continue
        rng = patch_range(block, project_dir)
        if not rng:
            out.append(('INFO', 'preflight.range', f'"{t["name"]}": the range of patch "{block.get("patch")}" could not be read (library not installed?); not checked'))
            continue
        lo, hi = rng
        bad = sorted({int(n['p']) for n in t['notes'] if 'p' in n and not lo <= int(n['p']) <= hi})
        if bad:
            out.append(('FAIL', 'preflight.range', f'"{t["name"]}" plays notes {bad[:8]} outside the sampled range {lo}-{hi} of patch '
                        f'"{block.get("patch")}": they play silent or stretched. Move them inside the range or use another patch'))
        else:
            out.append(('PASS', 'preflight.range', f'"{t["name"]}": every note is inside the patch range {lo}-{hi}'))
    return out


def fx_rows(score, lookup):
    """An `fx` chain (on the track or in its preset) with an unknown effect, a key it does not have or a number out of range, found
    before the render that would otherwise raise it at the mix, after every stem was drawn; and a plugin whose corrective law
    the part already has (treatment.law_conflicts: one brightness law, one saturator, one attack law per part)."""
    import fx_engine
    out = []
    for t in score.get('tracks') or []:
        kind, name = _kind_name(t)
        preset = _preset(lookup, kind, name) or {}
        chain = t.get('fx') or preset.get('fx')
        if not chain:
            continue
        found = fx_engine.problems(chain)
        label = t.get('name', name)
        if not found:
            import treatment
            found = treatment.law_conflicts(preset, t)  # one corrective law per part, a plugin's included
        if found:
            out.append(('FAIL', 'preflight.fx', f'"{label}": ' + ' | '.join(found)))
        else:
            out.append(('PASS', 'preflight.fx', f'"{label}": the fx chain is valid ({len(fx_engine.resolve(chain))} effect(s))'))
    return out


def fx_plan_rows(score, project_dir):
    """`preflight.fx_plan`: the mandatory fx decision (CHECKLIST 4.9g, AGENTS.md section 1). No project, no row; a project with
    no fx_plan is a WARN (pieces written before the rule still render and are told), and the TODO stub setup_project.py
    scaffolds is a FAIL until every stem x section line is written."""
    if not project_dir:
        return []
    path = os.path.join(str(project_dir), 'STATUS.md')
    if not os.path.exists(path):
        return [('WARN', 'preflight.fx_plan', 'no STATUS.md: write the fx_plan (one line per stem x section, treatment or deliberate dry with a why) before the presets (CHECKLIST 4.9g)')]
    try:
        text = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return [('WARN', 'preflight.fx_plan', 'STATUS.md could not be read: write the fx_plan there (CHECKLIST 4.9g)')]
    if 'fx_plan' not in text:
        return [('WARN', 'preflight.fx_plan', 'no fx_plan in STATUS.md: decide fx for every stem and section (treatment or deliberate dry with a why), project-authored in presets/fx/ (CHECKLIST 4.9g)')]
    section = text.split('fx_plan', 1)[1]
    if 'TODO' in section:
        return [('FAIL', 'preflight.fx_plan', 'fx_plan in STATUS.md still carries the TODO stub setup_project.py scaffolds: write one line per stem x section (treatment or deliberate dry with a why) before the presets (CHECKLIST 4.9g)')]
    return [('PASS', 'preflight.fx_plan', 'fx_plan in STATUS.md covers the piece (no TODO stub)')]


def fx_project_rows(score, project_dir, lookup):
    """`preflight.fx_project`: every named fx chain is a project-authored presets/fx/<name>.json, never a shipped chain placed
    verbatim (references/data/presets/fx/). An inline chain (a list of effect dicts in the instrument preset) is project-authored
    by definition and passes; a string, or a string entry in a list, must resolve to a file in the project. No project, no row."""
    if not project_dir:
        return []
    fx_dir = os.path.join(str(project_dir), 'presets', 'fx')
    out = []
    for t in score.get('tracks') or []:
        kind, name = _kind_name(t)
        preset = _preset(lookup, kind, name) or {}
        chain = t.get('fx') or preset.get('fx')
        if not chain:
            continue
        names = [chain] if isinstance(chain, str) else [c for c in (chain or []) if isinstance(c, str)]
        for n in names:
            if os.path.isfile(os.path.join(fx_dir, n + '.json')):
                out.append(('PASS', 'preflight.fx_project', f'"{t.get("name", name)}": fx chain "{n}" is a project file (presets/fx/{n}.json)'))
            else:
                out.append(('FAIL', 'preflight.fx_project', f'"{t.get("name", name)}": fx chain "{n}" has no project file presets/fx/{n}.json: '
                            f'copy a shipped starting point into the project, rename it, retime it from this piece\'s sections and restate its parameters (CHECKLIST 4.9g)'))
    return out


def preset_rows(score, project_dir, lookup):
    """`preflight.preset_fields`: a project's presets/<kind>/_fields.json names a key the engine does not read (a typo
    or a wish: the extension documents the engine, it cannot make a key render). `preflight.preset_keys`: a track's
    preset carries a top-level key its kind ignores (spaces, vocals, voice), so a typo in a preset is visible once.
    No project, no rows."""
    if not project_dir:
        return []
    import preset_schema
    out = []
    extensions = {}
    for kind in PRESET_PROJECT_FIELDS:
        p = os.path.join(str(project_dir), 'presets', kind, preset_schema.EXTENSION_FILE)
        if not os.path.isfile(p):
            continue
        declared = {r.get('path') for r in preset_schema.declared(kind)}
        try:
            with open(p, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:         # a broken file is reported, never a crash of the whole preflight
            out.append(('WARN', 'preflight.preset_fields',
                        f'presets/{kind}/{preset_schema.EXTENSION_FILE}: could not be read ({exc}); its fields are ignored'))
            continue
        rows = data.get('fields') if isinstance(data, dict) else data
        if not isinstance(rows, list):
            out.append(('WARN', 'preflight.preset_fields',
                        f'presets/{kind}/{preset_schema.EXTENSION_FILE}: needs a list of fields (or {{"fields": [...]}}); its fields are ignored'))
            continue
        for r in rows:
            path = r.get('path') if isinstance(r, dict) else None
            if path and path not in declared:
                extensions.setdefault(kind, []).append(path)
    for kind, paths in extensions.items():
        out.append(('WARN', 'preflight.preset_fields',
                    f'presets/{kind}/{preset_schema.EXTENSION_FILE}: {", ".join(sorted(paths))} not declared by the engine; '
                    f'the extension documents what the engine reads, it cannot make a key render'))
    for t in _tracks(score):
        kind, name = _kind_name(t)
        if kind == 'instrument' and roles.canonical(t.get('role') or '') == 'vocal':
            kind = 'vocals'                          # a vocal part names its preset as it is (no prefix)
        if kind not in PRESET_PROJECT_FIELDS:
            continue
        preset = _preset(lookup, kind, name)
        known = _read_keys(kind)
        if known is None:
            continue
        extra = sorted(k for k in (preset or {}) if not str(k).startswith('_') and k not in known)
        if extra:
            out.append(('WARN', 'preflight.preset_keys',
                        f'{kind}/{name}: {", ".join(extra)} ignored by the {kind} engine (known: {", ".join(sorted(known))})'))
    return out


def _read_keys(kind):
    """The top-level keys a lazy kind's engine reads (None for a kind that refuses unknown keys)."""
    try:
        if kind == 'vocals':
            from vocal_engine import config as vcfg
            return vcfg.read_keys()
        if kind == 'spaces':
            from spatial_hrtf import room
            return set(room.SPACE_KEYS)
    except Exception:
        return None
    return None


def sfx_length_rows(score, lookup):
    sec = _clock(score)
    out = []
    for t in _tracks(score):
        kind, name = _kind_name(t)
        if kind != 'sfx':
            continue
        preset = _preset(lookup, 'sfx', name)
        length = float((preset or {}).get('seconds') or 0.0)
        if length <= 0:
            continue
        notes = sorted(t['notes'], key=lambda n: float(n['t']))
        short = []
        for i, n in enumerate(notes):
            a = sec(float(n['t']))
            end = sec(float(n['t']) + float(n.get('d') or 0.0))
            if i + 1 < len(notes):
                end = min(end, sec(float(notes[i + 1]['t'])))
            if end - a < k_SFX_MIN_FRACTION() * length:
                short.append((round(a, 1), round(end - a, 2)))
        if short:
            out.append(('FAIL', 'preflight.sfx_length', f'"{t["name"]}" ({name}, {length:g} s): {len(short)} event(s) get under '
                        f'{int(k_SFX_MIN_FRACTION() * 100)} % of the sound before the next onset or the event end (at {short[0][0]} s, {short[0][1]} s): '
                        'a one-shot cut mid-ring is a click. Lengthen `d` in beats or space the events'))
        else:
            out.append(('PASS', 'preflight.sfx_length', f'"{t["name"]}": every event plays at least {int(k_SFX_MIN_FRACTION() * 100)} % of its {length:g} s sound'))
    return out


def _sections(score):
    sec = _clock(score)
    bpb = float((score.get('ts') or [4, 4])[0]) * 4.0 / float((score.get('ts') or [4, 4])[1])
    out = []
    for s in (score.get('plan') or {}).get('sections') or []:
        if 'start_bar' in s and 'end_bar' in s:
            a, b = (float(s['start_bar']) - 1) * bpb, float(s['end_bar']) * bpb
            out.append(dict(name=str(s.get('name', '?')), a=a, b=b, sa=sec(a), sb=sec(b), energy=s.get('energy')))
    return out


def section_edge_rows(score):
    secs = _sections(score)
    if len(secs) < 2:
        return [('INFO', 'preflight.section_edge', 'fewer than two sections: not checked')]
    out, bad = [], []
    for t in _tracks(score):
        if str(t.get('role')) not in ('fx', 'environment'):
            continue
        for n in t['notes']:
            a, b = float(n['t']), float(n['t']) + float(n.get('d') or 0.0)
            if b - a > k_SPARSE_MAX_BEATS():       # a bed that runs through the piece is meant to cross the lines
                continue
            home = [s for s in secs if s['a'] <= a < s['b']]
            if not home:
                continue
            over = [s for s in secs if s is not home[0] and s['a'] < b and s['b'] > a and a < s['a']]
            for s in over:
                has = any(s['a'] <= float(m['t']) < s['b'] for m in t['notes'])
                if not has:
                    bad.append((t['name'], home[0]['name'], s['name'], round(a, 1)))
    if bad:
        first = bad[0]
        out.append(('WARN', 'preflight.section_edge', f'{len(bad)} sparse sound(s) end in a section that has none of their events, e.g. "{first[0]}" '
                    f'from {first[1]} into {first[2]} (beat {first[3]}): the stem gate reads it as a part that drops out there. Shorten `d` or end the event before the line'))
    else:
        out.append(('PASS', 'preflight.section_edge', 'every sparse sound ends in a section where it also has an event'))
    return out


def unison_rows(score):
    pads = []
    for t in _tracks(score):
        if str(t.get('role')) in ('drum', 'percussion', 'fx', 'environment', 'texture') or str(t.get('instrument', '')).startswith(('env:', 'sfx:')):
            continue
        pads.append(t)
    found = []
    for i, a in enumerate(pads):
        for b in pads[i + 1:]:
            if str(a['name']).split('_')[0] == str(b['name']).split('_')[0]:
                continue                  # two parts of one family (violins_tremolo and violins_sustain) double each other on purpose
            for na in a['notes']:
                da = float(na.get('d') or 0.0)
                if da < k_UNISON_MIN_BEATS() or int(na['p']) < k_UNISON_MIN_PITCH():
                    continue
                for nb in b['notes']:
                    if int(nb['p']) != int(na['p']) or float(nb.get('d') or 0.0) < k_UNISON_MIN_BEATS():
                        continue
                    ov = min(float(na['t']) + da, float(nb['t']) + float(nb['d'])) - max(float(na['t']), float(nb['t']))
                    if ov >= k_UNISON_MIN_BEATS():
                        found.append((ov, a['name'], b['name'], int(na['p']), float(max(na['t'], nb['t']))))
    if not found:
        return [('PASS', 'preflight.unison', 'no two instruments hold the same pitch above middle C for three beats or more')]
    found.sort(reverse=True)
    ov, a, b, p, t = found[0]
    return [('WARN', 'preflight.unison', f'{len(found)} sustained unison(s) between different instruments, longest "{a}" and "{b}" on {p} for {ov:g} beats '
             f'(from beat {t:g}): two samples tuned a few cents apart beat against each other and read as roughness. Move one part an octave or a third')]


def figure_level_rows(score):
    from roles import canonical, is_lead
    secs = _sections(score)
    energies = [float(s['energy']) for s in secs if s.get('energy') is not None]
    if len(secs) < 2 or not energies:
        return [('INFO', 'preflight.figure_level', 'no section energies: not checked')]
    top = max(energies)
    quiet = [s for s in secs if s.get('energy') is not None and float(s['energy']) < k_QUIET_ENERGY() * top]
    out = []
    for t in _tracks(score):
        try:
            lead = is_lead(t.get('role', ''))
        except Exception:
            lead = False
        if not lead:
            continue
        total = quiet_t = 0.0
        for n in t['notes']:
            d = float(n.get('d') or 0.0)
            total += d
            mid = float(n['t']) + d / 2.0
            if any(s['a'] <= mid < s['b'] for s in quiet):
                quiet_t += d
        share = quiet_t / total if total > 0 else 0.0
        if share >= k_QUIET_SHARE() and total > 0:
            out.append(('WARN', 'preflight.figure_level', f'"{t["name"]}" has role "{t.get("role")}" but {100 * share:.0f} % of its note time is in sections under '
                        f'{int(k_QUIET_ENERGY() * 100)} % of the peak energy: the mixer lifts every figure-family part to full level, so it will play as loud as the '
                        'loudest part. Give it the role "counter" (or set its target level in the mix preset) to keep it quiet'))
    if not out:
        out.append(('PASS', 'preflight.figure_level', 'no figure-family part plays only the quiet sections'))
    return out


def _spatial(track, lookup):
    sp = track.get('spatial')
    if not sp:
        kind, name = _kind_name(track)
        sp = (_preset(lookup, kind, name) or {}).get('spatial')
    if not sp or sp.get('azimuth') is None:
        return None
    return float(sp.get('azimuth', 0.0)), float(sp.get('elevation', 0.0) or 0.0)


def placement_rows(score, lookup):
    sec = _clock(score)
    items = []
    for t in _tracks(score):
        inst = str(t.get('instrument', ''))
        if inst.startswith('env:') or str(t.get('role')) == 'environment':
            continue
        pos = _spatial(t, lookup)
        if pos is None:
            continue
        spans = sorted((sec(float(n['t'])), sec(float(n['t']) + float(n.get('d') or 0.0))) for n in t['notes'])
        items.append((t['name'], pos, spans, str(t.get('role')) == 'fx'))
    bad = []
    for i, (na, (aza, ela), sa, fa) in enumerate(items):
        for nb, (azb, elb), sb, fb in items[i + 1:]:
            if fa == fb:
                continue                  # the orchestra's own seats are set by the instrument presets; the risk is a sound placed on top of a part
            daz = abs((aza - azb + 180.0) % 360.0 - 180.0)
            if daz >= AZ_MIN_DEG or abs(ela - elb) >= EL_MIN_DEG:
                continue
            shared = _shared_seconds(sa, sb)
            shorter = min(sum(b - a for a, b in sa), sum(b - a for a, b in sb))
            if shorter > 0 and shared / shorter >= k_PLACEMENT_MIN_SHARED():
                bad.append((daz, abs(ela - elb), na, nb))
    if not bad:
        return [('PASS', 'preflight.placement', 'no two parts that play together sit closer than the z-separation limit')]
    bad.sort()
    daz, de, a, b = bad[0]
    return [('WARN', 'preflight.placement', f'{len(bad)} pair(s) of parts that play together sit under {AZ_MIN_DEG:g} deg apart in azimuth and under {EL_MIN_DEG:g} in elevation (a sound against a part), '
             f'e.g. "{a}" and "{b}" ({daz:.0f} deg, {de:.0f} deg): the gate row spatial.z_separation fails the same pair once their mid bands overlap. '
             'Move one 25 deg or more in azimuth or 15 deg in height')]


def object_rows(score, lookup):
    """FAIL for a track (or its preset) whose `spatial.object` block the ADM export would refuse: an unknown key,
    a value out of range or the wrong type (`scripts/spatial_engine/objects.py`). No row when no part declares one."""
    from spatial_engine import objects
    seen, bad = 0, []
    for t in score.get('tracks') or []:
        sp = t.get('spatial')
        if not sp:
            kind, name = _kind_name(t)
            sp = (_preset(lookup, kind, name) or {}).get('spatial')
        if not isinstance(sp, dict) or sp.get('object') is None:
            continue
        seen += 1
        bad += [f'"{t.get("name", "?")}": {p}' for p in objects.problems(sp['object'])]
    if not seen:
        return []
    if bad:
        return [('FAIL', 'preflight.object', f'{len(bad)} problem(s) in spatial.object, e.g. {bad[0]}. '
                 'The ADM export stops on these; fix the value or remove the key')]
    return [('PASS', 'preflight.object', f'{seen} part(s) declare a valid spatial.object block')]


def _shared_seconds(sa, sb):
    total, j = 0.0, 0
    for a0, a1 in sa:
        while j < len(sb) and sb[j][1] <= a0:
            j += 1
        k = j
        while k < len(sb) and sb[k][0] < a1:
            total += max(0.0, min(a1, sb[k][1]) - max(a0, sb[k][0]))
            k += 1
    return total


def inst_eq_rows(score):
    """`preflight.inst_eq`: an entry of the mix preset's `inst_eq` that names no instrument of the score is never applied. It is silent
    (a table lookup that misses), and it cost two renders on a project that keyed a trim by track name instead of by instrument."""
    try:
        import presets
        from mix_engine import chains
        mix = presets.load('mix').get(str(score.get('mix_preset') or ''))
        table = (mix or {}).get('inst_eq') or {}
        if not table:
            return []
        insts = [str(t.get('instrument', '')) for t in _tracks(score)]
        names = {n for inst in insts for n in chains.base_names(inst)}
        dead = sorted(k for k in table if k not in names)
    except Exception:
        return []
    if not dead:
        return [('PASS', 'preflight.inst_eq', f'every inst_eq entry ({len(table)}) names an instrument of the score')]
    return [('WARN', 'preflight.inst_eq', f'{len(dead)} inst_eq entr{"y" if len(dead) == 1 else "ies"} of the mix preset name no instrument of the score and '
             f'will never be applied: {", ".join(dead[:5])}. Key it by the instrument (e.g. the preset name), not by the track name')]


def master_highpass_rows(score):
    """`preflight.master_highpass`: the mix preset's master high-pass against the notes the score writes.

    A Butterworth-style cascade of `order` first-order high-passes at `highpass_hz` takes a note of fundamental f down by
    10*log10(1 + (fc/f)**(2*order)) dB. A bass or drone part whose fundamentals the master removes (>= master_hp_lost_db) is not
    shaped, it is gone: that was a 105 Hz, fourth-order master on a chase cue whose bass lives at 30-80 Hz (the sub stems carried it,
    the master kept 31 dB less of it). FAIL when a bass or drone part loses >= master_hp_lost_share of its notes; WARN when the cutoff
    is above master_hp_max_hz at all, since a master high-pass does not belong in the band the score's bass is written in.
    """
    try:
        import presets
        import mix_schema
        mix = presets.load('mix').get(str(score.get('mix_preset') or '')) or {}
        mm = dict(mix_schema.DEFAULTS['mastering'], **(mix.get('mastering') or {}))
        fc = float(mm.get('highpass_hz') or 0.0)
        order = max(1, int(mm.get('highpass_order') or 1))
    except Exception:
        return []
    if fc <= 0:
        return [('PASS', 'preflight.master_highpass', 'the master has no high-pass')]
    lost_db, share_max, hp_max = k_MASTER_HP_LOST_DB(), k_MASTER_HP_LOST_SHARE(), k_MASTER_HP_MAX_HZ()
    rows = []
    for t in _tracks(score):
        if str(t.get('role') or '') not in ('bass', 'drone'):         # pitched parts; a drum's key says little about its sound, realism.sub_weight measures that
            continue
        hz = [440.0 * 2.0 ** ((float(n['p']) - 69.0) / 12.0) for n in t.get('notes', []) if isinstance(n.get('p'), (int, float))]
        if len(hz) < 4:
            continue
        att = [10.0 * np.log10(1.0 + (fc / f) ** (2 * order)) for f in hz]
        lost = float(np.mean([a >= lost_db for a in att]))
        if lost >= share_max:
            rows.append(('FAIL', 'preflight.master_highpass',
                         f'"{t["name"]}": {100 * lost:.0f} % of its notes have a fundamental the master high-pass takes down by {lost_db:g} dB or more '
                         f'(highpass_hz {fc:g}, order {order}); the lowest is {min(hz):.0f} Hz. The sub the stems carry would not reach the master '
                         f'(realism.sub_weight). Lower mastering.highpass_hz in the mix preset (the shipped default is 24 Hz, order 1); do not move the part up an octave'))
    if rows:
        return rows
    if fc > hp_max:
        return [('WARN', 'preflight.master_highpass', f'the master high-pass is {fc:g} Hz (order {order}), above {hp_max:g} Hz: the sub band belongs to the kick and the bass '
                 f'(references/mixing/mixing-and-mastering.md); keep it near the default 24 Hz unless a measured row asks for more')]
    return [('PASS', 'preflight.master_highpass', f'the master high-pass ({fc:g} Hz, order {order}) leaves the written bass and drums alone')]


def choir_layer_rows(score, lookup=None):
    """`preflight.choir_layers`: a choir that is one block of identical singers sings the same choir at every dynamic, which a listener
    hears as "always the same choir". A synthesised vocal part of three or more voices needs `ensemble.layers` (sections that enter with
    the dynamics) or a second voice part; a sampled choir (family voice) needs at least two parts."""
    try:
        import families
        import presets
        lookup = lookup or default_lookup
        vocal, sampled = [], []
        for t in _tracks(score):
            inst = str(t.get('instrument', ''))
            cfg = presets.find_vocal(inst) or lookup('inst', inst) or {}
            ens = dict(cfg.get('ensemble') or {})
            ens.update((t.get('vocal') or {}).get('ensemble') or {})
            if t.get('role') == 'environment':
                continue
            if cfg.get('synthesis') == 'formant' or presets.find_vocal(inst) or t.get('vocal'):
                vocal.append((t.get('name'), int(ens.get('voices', t.get('voices', 5))), bool(ens.get('layers'))))
            elif families.family_of(cfg, t) == 'voice':
                sampled.append(t.get('name'))
    except Exception:
        return []
    rows = []
    flat = [n for n, v, layered in vocal if v >= 3 and not layered]
    if flat and len(vocal) + len(sampled) < 2:
        rows.append(('WARN', 'preflight.choir_layers', f'{", ".join(flat)}: a block of identical singers with no `ensemble.layers` and no other voice part. '
                     'Give the preset sections (high air, women, men, tutti) with `vel` bands so the choir changes make-up as it swells '
                     '(references/data/presets/vocals/vocal_choir_cinematic.json)'))
    if len(sampled) == 1 and not vocal:
        rows.append(('WARN', 'preflight.choir_layers', f'{sampled[0]}: one sampled choir part. Write two or more voice parts (different programs or '
                     'registers, different velocity bands) so the choir is not one block'))
    if not rows and (vocal or sampled):
        rows.append(('PASS', 'preflight.choir_layers', f'{len(vocal) + len(sampled)} voice part(s), layered or more than one'))
    return rows


def clock_rows(score):
    """The plan's section times against the tempo map the renderer will play. A plan (and every preset curve and trigger that was
    written from it) built on another clock is wrong by seconds, and the audio rows find it only after a render: one project's plan
    was ten seconds off because its map was sized for the default 64 beats, not for its notes."""
    secs = (score.get('plan') or {}).get('sections') or []
    if not secs or not score.get('tempo_points'):
        return []
    sec = _clock(score)
    ts = score.get('ts') or [4, 4]
    bpb = float(ts[0]) * 4.0 / float(ts[1])
    worst, where = 0.0, None
    for s in secs:
        if 'start_bar' in s and 'start_s' in s:
            d = abs(float(sec((float(s['start_bar']) - 1) * bpb)) - float(s['start_s']))
            if d > worst:
                worst, where = d, s.get('name')
    if worst > 0.25:
        return [('FAIL', 'preflight.clock', f'section "{where}" starts {worst:.2f} s away from where the renderer\'s tempo map puts its bar: the plan, '
                 f'the direction sheet and every time written from it use another clock. Build the plan from hz.tempo_map_for(score) on the full score')]
    return [('PASS', 'preflight.clock', f'every section starts within {worst:.2f} s of the renderer\'s tempo map')]


def automation_rows(score, lookup):
    """`preflight.automation`: the score's lanes (automation.py) checked before a render reads them. A lane on a missing part,
    a value out of range, a shape the engine does not know, an fx lane on an effect that cannot move: each would stop the mix
    after every stem was drawn. A pan lane on a placed part is a WARN: the render places that part by its spatial block and
    does not play the lane (a placed part moves through spatial.trajectory)."""
    if not score.get('automation'):
        return []
    import automation
    tracks = {str(t.get('name') or t.get('instrument')): t for t in score.get('tracks') or [] if isinstance(t, dict)}

    def fx_of(tname):
        if str(tname) == 'master' or str(tname).startswith('bus:'):
            return None                     # a bus's chain is in the score (automation.problems reads it); the master's in the mix preset
        t = tracks.get(str(tname)) or {}
        kind, name = _kind_name(t)
        over = ((score.get('mix') or {}).get('tracks') or {}).get(str(tname)) or {}
        return over.get('fx') or t.get('fx') or (_preset(lookup, kind, name) or {}).get('fx') or []

    bad = automation.problems(score, fx_of)
    if bad:
        return [('FAIL', 'preflight.automation', ' | '.join(bad))]
    out = []
    lanes = automation.lanes(score)
    for tname, params in lanes.items():
        t = tracks.get(tname) or {}
        over = ((score.get('mix') or {}).get('tracks') or {}).get(tname) or {}
        placed = over.get('spatial') or t.get('spatial') or (_preset(lookup, *_kind_name(t)) or {}).get('spatial')
        if params.get('pan') and placed:
            out.append(('WARN', 'preflight.automation', f'"{tname}": a pan lane on a part placed by its spatial block is not played; '
                        f'move a placed part with spatial.trajectory keyframes (ambisonic bus), or take its spatial block off'))
        hot = max((v for _b, v, _s in params.get('gain_db') or []), default=0.0)
        if hot > 6.0:
            out.append(('WARN', 'preflight.automation', f'"{tname}": the gain lane lifts the part {hot:g} dB above its mix; '
                        f'more than +6 dB usually means the part is set too low in the mix, not that it needs a ride'))
    n = sum(len(p) for p in lanes.values())
    out.append(('PASS', 'preflight.automation', f'{n} lane(s) on {len(lanes)} part(s) are valid'))
    return out


def budget_rows(score):
    """`preflight.budget`: what the score asks of the CPU beyond the page's first rows (render_budget.py). Never a FAIL:
    more buses, modifiers, patterns or layers are allowed, they only cost render time."""
    import render_budget
    return render_budget.rows(score)


def modifier_rows(score):
    """`preflight.modifiers`: the score's `modifiers` and `macros` (modifiers.py), checked before the mix adds them to
    the lanes. A follower whose source is the part itself on a gain target is a WARN: it turns the part down when it is
    loud, which is a compressor, and a compressor in the chain does that better."""
    if not (score.get('modifiers') or score.get('macros')):
        return []
    import modifiers
    bad = modifiers.problems(score)
    if bad:
        return [('FAIL', 'preflight.modifiers', ' | '.join(bad))]
    out = []
    for tname, mods in (score.get('modifiers') or {}).items():
        for m in mods or []:
            if m.get('type') == 'follower' and str(m.get('source') or tname) == str(tname) and any(
                    x.get('param') == 'gain_db' for x in m.get('targets') or []):
                out.append(('WARN', 'preflight.modifiers', f'"{tname}": a follower of the part itself on its own level is a '
                            f'compressor; a comp in the part\'s chain sounds better'))
    n = sum(len(v or []) for v in (score.get('modifiers') or {}).values())
    out.append(('PASS', 'preflight.modifiers', f'{n} modifier(s) and {len(score.get("macros") or [])} macro(s) are valid'))
    return out


def routing_rows(score):
    """`preflight.routing`: the score's `buses` and `routing` (render_plan.py), compiled as the mix will compile them. An
    aux bus that nothing sends to, or a submix nothing goes into, is a WARN: it costs nothing, but it was likely meant to
    carry something."""
    if not (score.get('buses') or score.get('routing')):
        return []
    import render_plan
    bad = render_plan.problems(score)
    if bad:
        return [('FAIL', 'preflight.routing', ' | '.join(bad))]
    names = [str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or []]
    plan = render_plan.compile_plan(score, names)
    out = []
    for line in plan.describe():
        if line.endswith(': nothing routed'):
            out.append(('WARN', 'preflight.routing', f'{line}: the bus is empty'))
    out.append(('PASS', 'preflight.routing', f'{len(plan.buses)} bus(es) and {len(score.get("routing") or {})} routed part(s) '
                'are valid'))
    return out


def pattern_rows(score):
    """`preflight.patterns`: the score's chord lane and pattern clips (patterns.py). A pattern whose part holds none of
    its notes any more is a WARN: the clip is kept but plays nothing until it is made again."""
    if score.get('chords') is None and score.get('patterns') is None:
        return []
    import patterns
    bad = patterns.problems(score)
    if bad:
        return [('FAIL', 'preflight.patterns', ' | '.join(bad))]
    out = []
    by = {str(t.get('name') or t.get('instrument')): t for t in score.get('tracks') or []}
    count = 0
    for tname, pats in (score.get('patterns') or {}).items():
        ids = {str((n.get('kw') or {}).get('pattern')) for n in by[tname].get('notes') or [] if isinstance(n, dict)}
        for pat in pats:
            count += 1
            if str(pat.get('id')) not in ids:
                out.append(('WARN', 'preflight.patterns', f'{tname}: pattern "{pat.get("id")}" has no notes in the part'))
    out.append(('PASS', 'preflight.patterns', f'{len(score.get("chords") or [])} chord(s) on the lane and {count} '
                'pattern(s) are valid'))
    return out


def clip_rows(score, root=None):
    """`preflight.clips`: recorded clips' layers (clip_layers.py) and the frozen parts (freeze.py). A frozen part plays
    the stem it was frozen with, so it is listed: an edit to its notes is heard only after it is unfrozen."""
    import clip_layers
    import freeze
    out, layered = [], 0
    import warp
    for t in score.get('tracks') or []:
        for i, n in enumerate(t.get('notes') or []):
            kw_ = (n.get('kw') or {}) if isinstance(n, dict) else {}
            if kw_.get('warp') is not None:
                layered += 1
                for msg in warp.problems(kw_['warp'], n.get('d'), f'{t.get("name")} clip {i + 1}: warp'):
                    out.append(('FAIL', 'preflight.clips', msg))
                if any(ly.get('type') == 'varispeed' for ly in kw_.get('layers') or [] if isinstance(ly, dict)):
                    out.append(('FAIL', 'preflight.clips', f'{t.get("name")} clip {i + 1}: warp markers and a varispeed '
                                'layer both set the speed; keep one'))
            layers = kw_.get('layers')
            if layers is None:
                continue
            layered += 1
            for msg in clip_layers.problems(layers, f'{t.get("name")} clip {i + 1}: layers'):
                out.append(('FAIL', 'preflight.clips', msg))
    for msg in freeze.problems(score, root):
        out.append(('FAIL', 'preflight.clips', msg))
    fz = sorted((score.get('frozen') or {}) if isinstance(score.get('frozen'), dict) else {})
    if fz:
        out.append(('INFO', 'preflight.clips', f'frozen, played from their kept stems: {", ".join(fz)}'))
    if (layered or fz) and not any(r[0] == 'FAIL' for r in out):
        out.append(('PASS', 'preflight.clips', f'{layered} clip(s) with layers and {len(fz)} frozen part(s) are valid'))
    return out


def editing_rows(score):
    """`preflight.editing`: articulation maps (articulation_map.py) and take lanes with their comp (comping.py). A note
    whose articulation the part's map does not know, or a comp region pointing at a take that is not there, would play
    the wrong thing, so each fails here with what to write instead."""
    import articulation_map
    import comping
    out, maps, comps = [], 0, 0
    for t in score.get('tracks') or []:
        if not isinstance(t, dict):
            continue
        name = str(t.get('name') or t.get('instrument'))
        if t.get('articulation_map'):
            maps += 1
            bad = articulation_map.problems(t['articulation_map'], f'{name}.articulation_map')
            out += [('FAIL', 'preflight.editing', m) for m in bad]
            if not bad:
                out += [('FAIL', 'preflight.editing', m) for m in articulation_map.note_problems(t)]
        if t.get('takes') is not None or t.get('comp_regions') is not None:
            comps += 1
            out += [('FAIL', 'preflight.editing', m) for m in comping.problems(t, name)]
    if (maps or comps) and not out:
        out.append(('PASS', 'preflight.editing', f'{maps} articulation map(s) and {comps} part(s) with takes are valid'))
    return out


def marker_rows(score):
    """`preflight.markers`: the score's own `markers` and `loop` (score_ops.py) placed where the piece is. A marker by a bar
    that is not there, a loop that ends before it starts: each would put a cue or a render range in the wrong place."""
    if score.get('markers') is None and score.get('loop') is None:
        return []
    import score_ops
    bad = score_ops.problems(score)
    if bad:
        return [('FAIL', 'preflight.markers', ' | '.join(bad))]
    import meter
    end = meter._score_end(score)
    past = [m['name'] for m in score_ops.markers(score) if m['beat'] > end + 1e-6]
    lp = score_ops.loop(score)
    out = []
    if past:
        out.append(('WARN', 'preflight.markers', f'marker(s) after the last note: {", ".join(past)}'))
    if lp and lp[0] >= end:
        out.append(('WARN', 'preflight.markers', f'the loop starts at beat {lp[0]:g}, after the last note ({end:g})'))
    out.append(('PASS', 'preflight.markers', f'{len(score.get("markers") or [])} marker(s){" and the loop" if lp else ""} placed'))
    return out


def full_checks(score, project_dir=None, **kw):
    """The rows the pipeline's stage 2 runs, in one call: the acoustic and cognitive laws, the score-against-presets rows, the focus and
    the intent rows. The pipeline and the command line both use it, so a score cannot pass here and fail the same rows at render time."""
    import pattern_audit
    import quality_gate as qg
    rows = list(pattern_audit.acoustic_checks(score))
    rows += [r for r in checks(score, project_dir, **kw) if r[0] in ('FAIL', 'WARN')]
    extra = []
    qg.focus_rows(score, extra)
    qg.intent_rows(score, extra)
    rows += [r for r in extra if r[0] in ('FAIL', 'WARN')]
    return rows


def _sung(track, preset, name):
    """True when the renderer plays this track with the formant vocal engine, not a SoundFont bank: the same test
    render_natural makes (`synthesis: formant` on the track or its preset, or a vocal preset of that name)."""
    if track.get('synthesis') == 'formant' or (preset or {}).get('synthesis') == 'formant':
        return True
    try:
        import presets
        return bool(presets.find_vocal(name))
    except Exception:
        return False


def performance_rows(score, lookup):
    """`preflight.performance_features`: the performance features a piece declares against what the part can deliver.

    A declaration is a promise: `round_robin` on a bank with one variant plays the same recording twice, `release` on a
    bank with no key-off set plays nothing after the note-off, `legato` with no transitions re-attacks every slur, and
    a modelled instrument asked for a recorded key-off can only ignore it. None of that is audible as a fault, so it
    would survive every audio row and the whole render. Each track is compared with the same functions the renderer
    calls (`bank_performance.wanted` / `for_track` for a bank, `for_model` for a model), so the gate and the render
    cannot disagree about what a track gets.
    """
    import bank_performance as bp
    import soundbank as sb
    out = []
    for t in _tracks(score):
        kind, name = _kind_name(t)
        raw = str(t.get('instrument', ''))
        if kind not in ('instrument', 'synth'):
            continue
        label = t.get('name', name)
        if raw.startswith('synth:'):                    # a modelled instrument: no samples, and said so
            try:
                import instrument_synth as isyn
                synth = isyn.preset(raw)
                want = bp.wanted(t, synth)
                perf = bp.for_model(t, synth)
            except (ValueError, KeyError) as exc:
                out.append(('INFO', 'preflight.performance_features', f'"{label}": {exc}; not checked'))
                continue
            asked = [f for f, v in want.items() if v]
            if not asked:
                continue
            granted = [f for f in ('round_robin', 'legato') if perf.get(f)]
            lost = [f for f in perf.get('unsupported') or [] if f not in granted]
            if lost:
                why = []
                for f in lost:
                    if f in ('release', 'mics'):
                        why.append(f'{f} (a model has no recordings: no key-off sample, no microphone positions)')
                    else:
                        why.append(f'{f} (the older "modal/1" engine has one strike and one attack: play this part on an '
                                   f'instrument/2 preset)')
                out.append(('WARN', 'preflight.performance_features',
                            f'"{label}": declared but not delivered - ' + '; '.join(why)))
            if granted:
                out.append(('PASS', 'preflight.performance_features',
                            f'"{label}": ' + ', '.join(f'{f}' for f in granted) + f' on a model ("{raw}")'))
            continue
        preset = _preset(lookup, kind, name) or {}
        if preset.get('sfz') or t.get('sfz'):
            continue                                    # the SFZ path has real layers and its own articulation gate
        if _sung(t, preset, name):
            continue                                    # the vocal engine plays it (render_natural's vocal_cfg): no bank
        try:
            want = bp.wanted(t, preset)
        except ValueError as exc:
            out.append(('FAIL', 'preflight.performance_features', f'"{label}": {exc}'))
            continue
        if not any(want.values()):
            continue
        try:
            path = sb.bank_path(sb.bank_key(t, preset))
            program = sb.resolve_track(t, preset)[1]
            got = bp.for_track(t, preset, path, program)
        except (ValueError, sb.SoundFontMissing) as exc:
            out.append(('INFO', 'preflight.performance_features', f'"{label}": the bank could not be read ({exc}); not checked'))
            continue
        holds = bp.layout_report(path, program)
        missing = [f for f in ('round_robin', 'release', 'legato', 'mics') if want[f] and not got.get(f)]
        if missing:
            detail = {'round_robin': f'{holds["round_robin"]} variant(s) for program {program}',
                      'release': 'no key-off bank', 'legato': 'no legato bank', 'mics': 'one microphone set'}
            out.append(('FAIL', 'preflight.performance_features',
                        f'"{label}": ' + ', '.join(missing) + ' declared, but the bank it plays holds '
                        + '; '.join(detail[f] for f in missing)
                        + '. The part would play as if unasked; build the bank with the feature or turn the declaration off'))
            continue
        mc = bp.doc().get('mics') or {}
        if want['mics'] and holds['mics'] > int(mc.get('max_passes', 4)):
            out.append(('WARN', 'preflight.performance_features',
                        f'"{label}": {holds["mics"]} microphone sets, max_passes is {int(mc.get("max_passes", 4))}: '
                        f'the rest are dropped. Raise `mics.max_passes` or build fewer sets'))
            continue
        granted = [f'{f}={holds[f]}' for f in ('round_robin', 'release', 'legato', 'mics') if want[f]]
        out.append(('PASS', 'preflight.performance_features', f'"{label}": ' + ', '.join(granted) + f' from {os.path.basename(path)}'))
    return out


def brief_rows(score, project_dir):
    """`preflight.composer_brief`: the one page the piece is composed from (AGENTS.md section 1b), and whether the score
    realises it. No project, no row; a project with no brief is a WARN, so a piece written before the brief existed still
    renders and is told what it is missing."""
    if not project_dir:
        return []
    import composer_brief
    path = os.path.join(str(project_dir), 'direction', 'composer_brief.json')
    if not os.path.exists(path):
        return [('WARN', 'preflight.composer_brief', 'no direction/composer_brief.json: write the idea, the hook, the form, the '
                 'orchestration and three bold choices before the notes (scripts/composer_brief.py)')]
    try:
        with open(path, encoding='utf-8') as fh:
            brief = json.load(fh)
    except ValueError as exc:
        return [('FAIL', 'preflight.composer_brief', f'composer_brief.json is not valid JSON: {exc}')]
    out = [('FAIL', 'preflight.composer_brief', p) for p in composer_brief.problems(brief)]
    if out:
        return out
    rep = composer_brief.realised(brief, score)
    h = brief['hook']
    if not rep['hook_found']:
        out.append(('FAIL', 'preflight.composer_brief', f'the hook is declared on "{h["track"]}" at bar {h["at_bar"]}, but that '
                    f'track plays nothing in that bar: move the hook or correct the brief'))
    else:
        out.append(('PASS', 'preflight.composer_brief', f'brief complete; the hook plays on "{h["track"]}" at bar {h["at_bar"]}'))
    for name in rep['copy_heavy']:
        out.append(('WARN', 'preflight.composer_brief', f'"{name}": {rep["copy_share"][name]:.0%} of its bars repeat an earlier '
                    f'bar exactly (limit {rep["max_copy_share"]:.0%}); vary it (scripts/idioms.py, scripts/candidates.py) or '
                    f'list it in the brief\'s copy_ok'))
    return out


def checks(score, project_dir=None, lookup=None, patch_range=None, probe=True, render=None):
    """Every preflight row for this score. `lookup(kind, name)`, `patch_range(block, project)` and `render(name, seconds, sr, seed)`
    are injectable for tests; `probe=False` skips the one-shot renders of preset_probe."""
    lookup = lookup or default_lookup
    patch_range = patch_range or default_patch_range
    rows = []
    rows += range_rows(score, lookup, patch_range, project_dir)
    rows += sfx_length_rows(score, lookup)
    rows += fx_rows(score, lookup)
    rows += fx_plan_rows(score, project_dir)
    rows += fx_project_rows(score, project_dir, lookup)
    rows += preset_rows(score, project_dir, lookup)
    rows += section_edge_rows(score)
    rows += unison_rows(score)
    rows += figure_level_rows(score)
    rows += placement_rows(score, lookup)
    rows += object_rows(score, lookup)
    rows += clock_rows(score)
    rows += automation_rows(score, lookup)
    rows += modifier_rows(score)
    rows += budget_rows(score)
    rows += routing_rows(score)
    rows += pattern_rows(score)
    rows += clip_rows(score, project_dir)
    rows += editing_rows(score)
    rows += marker_rows(score)
    rows += inst_eq_rows(score)
    rows += master_highpass_rows(score)
    rows += choir_layer_rows(score, lookup)
    import mics_gate
    rows += mics_gate.rows(score)
    import spatial_choice_gate
    rows += spatial_choice_gate.rows(score)
    from media import film_sections
    rows += film_sections.rows(score)
    rows += performance_rows(score, lookup)
    import plan_gate
    rows += plan_gate.preflight_rows(project_dir)
    rows += brief_rows(score, project_dir)
    import notes_plan
    rows += notes_plan.preflight_rows(score, project_dir)
    from quality import preflight_levels
    rows += preflight_levels.checks(score)
    import roughness_forecast
    rows += roughness_forecast.forecast_rows(score, lambda name_kind, name=None: lookup(*(name_kind if isinstance(name_kind, tuple) else ('instrument', name_kind))) if name is None else lookup(name_kind, name))
    if probe:
        import preset_probe
        rows += preset_probe.probe_rows(score, lambda name: lookup('sfx', name), render)
    return rows


if __name__ == '__main__':
    import json
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    path = sys.argv[1]
    proj = sys.argv[2] if len(sys.argv) > 2 else None
    if proj:
        import presets
        presets.add_project(proj)
    for lvl, name, detail in full_checks(json.load(open(path, encoding='utf-8')), proj):
        if lvl != 'PASS':
            print(f'[{lvl}] {name}: {detail}')
