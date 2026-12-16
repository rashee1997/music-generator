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

"""biome_kb.py - the biome measurement knowledge base (knowledgebase/data/biome_measurements.json) and the gate on it.

Published field numbers about natural soundscapes, by biome: natural ambient levels, dawn chorus times, call bands, insect
loudness, rain spectra. Numbers with their source, never audio. An ambience project must rest on them: the direction sheet
carries a `biome` block,

    "biome": {"biomes": ["tropical_rainforest"],
              "measurements": ["gibbon.bornean_male_solo", "tropical.cricket_band"],
              "deviations": {"<biome>": "<one line: why no entry of this biome is cited>"}}

and project_gate blocks a score with an `env:` track of the project's own when the block is missing, names a biome or an
entry the knowledge base does not have, or leaves a declared biome with no cited entry of that biome and no reason.
Entries marked biome "any" (rain on a hard shell, the NDSI split) may be cited but cover no biome on their own. A city,
a room, a vehicle or another world declares the biome "built" and says why in deviations; it still lists what it cites.

    python3 scripts/biome_kb.py list [biome]     # the biomes, or one biome's entries and gaps
    python3 scripts/biome_kb.py --write-md        # regenerate knowledgebase/sound-design/biome-measurements.md
"""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
DATA = SKILL / 'knowledgebase' / 'data' / 'biome_measurements.json'
MD = SKILL / 'knowledgebase' / 'sound-design' / 'biome-measurements.md'
BLOCK_KEYS = ('biomes', 'measurements', 'deviations', 'why')
BUILT = 'built'     # a city, a room, a vehicle or another world: no natural biome, so it always says why in deviations
_KB = None


def load():
    global _KB
    if _KB is None:
        _KB = json.loads(DATA.read_text(encoding='utf-8'))
    return _KB


def entries():
    return {e['id']: e for e in load()['entries']}


def gaps():
    return {g['id']: g for g in load()['gaps']}


def for_biome(biome):
    """(entries, gaps) whose biomes list names `biome`."""
    kb = load()
    return ([e for e in kb['entries'] if biome in e['biomes']], [g for g in kb['gaps'] if biome in g['biomes']])


def block_problems(block, where='biome'):
    """Problems of a direction sheet's `biome` block; [] when every declared biome rests on a cited entry or a reason."""
    kb = load()
    known_b, ents, gp = kb['biomes'], entries(), gaps()
    if not isinstance(block, dict):
        return [f'{where} as an object {{biomes, measurements, deviations}}']
    bad = [f'{where} has unknown key "{k}" (known: {", ".join(BLOCK_KEYS)})' for k in block if k not in BLOCK_KEYS + ('_source',)]
    biomes = block.get('biomes')
    cites = block.get('measurements')
    why = block.get('deviations') or {}
    if not isinstance(why, dict):
        bad.append(f'{where}.deviations as an object {{"<biome>": "<reason>"}}')
        why = {}
    if not isinstance(biomes, list) or not biomes or not all(isinstance(b, str) and b.strip() for b in biomes):
        return bad + [f'{where}.biomes: name the place\'s biome(s) from the knowledge base ({", ".join(known_b)}), '
                      f'or "{BUILT}" for a city, a room, a vehicle or another world']
    if not isinstance(cites, list) or not all(isinstance(c, str) for c in cites):
        return bad + [f'{where}.measurements as a list of knowledge-base entry ids (python3 scripts/biome_kb.py list <biome>)']
    for b in biomes:
        if b == BUILT:
            if not str(why.get(BUILT, '')).strip():
                bad.append(f'{where}: "{BUILT}" (no natural biome) needs one line of reason in "deviations": {{"{BUILT}": "..."}}')
        elif b not in known_b:
            bad.append(f'{where}.biomes: "{b}" is not a biome of the knowledge base ({", ".join(known_b)}); a city, a room, '
                       f'a vehicle or another world is "{BUILT}" with a reason in deviations')
    for c in cites:
        if c in gp:
            bad.append(f'{where}.measurements: "{c}" is a gap, not a measurement ({gp[c]["what"]})')
        elif c not in ents:
            bad.append(f'{where}.measurements: "{c}" is not an entry of knowledgebase/data/biome_measurements.json')
    covered = {b for c in cites if c in ents for b in ents[c]['biomes']}
    for b in biomes:
        if b in known_b and b not in covered and not str(why.get(b, '')).strip():
            have = [e['id'] for e in for_biome(b)[0]]
            hint = f'entries: {", ".join(have[:6])}{", ..." if len(have) > 6 else ""}' if have else 'the knowledge base has no entry yet'
            bad.append(f'{where}: biome "{b}" has no cited measurement ({hint}); cite one, or give one line of reason in '
                       f'"deviations": {{"{b}": "..."}}')
    return bad


def owned_env_tracks(score, project, owned):
    """Names of the score's env: tracks whose preset is the project's own (shipped examples are judged elsewhere)."""
    import presets
    presets.add_project(str(project))
    out = []
    for tr in (score or {}).get('tracks', []):
        if not isinstance(tr, dict):
            continue
        raw = str(tr.get('instrument', ''))
        if raw.startswith('env:'):
            cfg = presets.exact('environments', raw[4:])
            if cfg is not None and owned(cfg):
                out.append(tr.get('name') or raw)
    return out


def project_problems(score, project, owned):
    """project_gate's row: a score with an ambience of the project's own needs a `biome` block in a direction sheet."""
    tracks = owned_env_tracks(score, project, owned)
    if not tracks:
        return []
    blocks = []
    d = Path(project) / 'direction'
    for s in sorted(d.glob('*.json')) if d.is_dir() else []:
        try:
            sheet = json.loads(s.read_text(encoding='utf-8'))
        except Exception:
            continue
        if isinstance(sheet, dict) and 'biome' in sheet:
            blocks.append((s.name, sheet['biome']))
    if not blocks:
        return [f'ambience ({", ".join(tracks[:3])}{", ..." if len(tracks) > 3 else ""}) rests on no biome measurement: add a '
                f'"biome" block to the direction sheet {{"biomes": [...], "measurements": [entry ids]}} '
                f'(python3 scripts/biome_kb.py list; knowledgebase/sound-design/biome-measurements.md)']
    last = []
    for name, blk in blocks:
        p = block_problems(blk, f'{name}: biome')
        if not p:
            return []
        last = p
    return last


def _val(v, unit):
    if v is None:
        return 'no number'
    if isinstance(v, dict):
        return '; '.join(f'{k} {_val(x, None)}' for k, x in v.items()) + (f' ({unit})' if unit and unit != 'see keys' else '')
    if isinstance(v, list):
        return '-'.join(str(x) for x in v)
    return f'{v}{" " + unit if unit else ""}'


def markdown():
    kb = load()
    S = kb['sources']
    urls = sorted({s['url'] for s in S.values() if s['url']})
    out = ['---', 'id: biome-measurements',
           'title: Biome measurements - natural ambient levels, dawn timing, call bands and insect loudness, with sources',
           'domain: sound-design', 'status: sourced', f'sources: [{", ".join(urls)}]',
           'used_by: [scripts/biome_kb.py, scripts/project_gate.py, scripts/research_kb.py]', f'updated: {kb["checked"]}', '---', '',
           '> Generated from `knowledgebase/data/biome_measurements.json` by `scripts/biome_kb.py --write-md`; edit the JSON.',
           '> Every number is **read in source** (the page or report named in its row, read on ' + kb['checked'] + ').',
           '> Sources without a link are named reports; find them by title. No audio is kept.', '',
           '# Biome measurements', '', kb['about'], '',
           'An ambience project cites these entries by id in the direction sheet\'s `biome` block; the project gate blocks an',
           '`env:` score without it (`scripts/biome_kb.py`, `references/workflow/research-step.md`). A city, a room, a vehicle',
           'or another world declares the biome `built` and gives its reason in `deviations`.', '']
    for b, title in kb['biomes'].items():
        es, gs = [e for e in kb['entries'] if b in e['biomes']], [g for g in kb['gaps'] if b in g['biomes']]
        out += [f'## {title} (`{b}`)', '', '| Entry | What | Value | Where | Source | Licence |', '|---|---|---|---|---|---|']
        for e in es:
            s = S[e['source']]
            src = f'[{s["cite"]}]({s["url"]})' if s['url'] else s['cite']
            note = f' {e["note"]}.' if e.get('note') else ''
            out.append(f'| `{e["id"]}` | {e["quantity"]}.{note} | {_val(e["value"], e["unit"])} | {e["where"]} | {src} | {s["licence"]} |')
        if not es:
            out.append('| - | no entry yet | | | | |')
        out += [''] + [f'- **Gap** `{g["id"]}`: {g["what"]}' + (f' ({g["note"]})' if g.get('note') else '') + '.' for g in gs] + ['']
    out += ['## Any biome (`any`)', '', 'Cited for the sound they describe; they cover no biome on their own.', '',
            '| Entry | What | Value | Source | Licence |', '|---|---|---|---|---|']
    for e in kb['entries']:
        if 'any' in e['biomes']:
            s = S[e['source']]
            src = f'[{s["cite"]}]({s["url"]})' if s['url'] else s['cite']
            out.append(f'| `{e["id"]}` | {e["quantity"]}{"; " + e["note"] if e.get("note") else ""} | {_val(e["value"], e["unit"])} | {src} | {s["licence"]} |')
    out += [''] + [f'- **Gap** `{g["id"]}`: {g["what"]}.' for g in kb['gaps'] if 'any' in g['biomes']] + ['']
    out += ['## Reading the levels', '',
            '- Dry open land is very quiet, about 15-26 dBA; forests sit around 26-36 dBA; the coast 38-48 dBA; ground near running',
            '  water 43-50 dBA (summary of the NPS rows above).',
            '- Night is often 5-10 dB quieter in dry grassland and forest, but louder at the coast and in sagebrush, where wind or',
            '  insects pick up (same rows).', '']
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if a[:1] == ['--write-md']:
        MD.write_text(markdown(), encoding='utf-8')
        print(f'wrote {MD.relative_to(SKILL)}')
    elif a[:1] == ['list'] and len(a) > 1:
        es, gs = for_biome(a[1])
        for e in es:
            print(f'{e["id"]:34} {e["quantity"]}: {_val(e["value"], e["unit"])}')
        for g in gs:
            print(f'{g["id"]:34} GAP: {g["what"]}')
        if not es and not gs:
            sys.exit(f'unknown biome "{a[1]}"; known: {", ".join(load()["biomes"])}')
    elif a[:1] == ['list']:
        for b, t in load()['biomes'].items():
            print(f'{b:22} {len(for_biome(b)[0]):3} entries  {t}')
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
