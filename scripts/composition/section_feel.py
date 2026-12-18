# SPDX-License-Identifier: AGPL-3.0-or-later
"""section_feel.py - which players a section part is heard as, so an orchestra sounds like people and not one sample.

A part named for a section (violins, celli, horns, trombones) played on a one-player sample is one very steady player
multiplied. `humanize.ensemble_expand` already splits a line into players with their own tuning, timing, note length
and level, but it ran only when the score's track carried an `ensemble` block. Measured December 2026 on projects/:
34 instrument presets set one and the renderer never read it (it read the track only), and none of the 168 orchestral
section tracks set one, so no section ever rendered as more than one player.

`block(track, inst_cfg)` resolves the block, first match wins:

    1. the track's own `ensemble` (`false` or `{}` turns the split off for that part)
    2. the instrument preset's `ensemble`
    3. the shipped default for the part's family (references/data/presets/sections/sections.json), only when the part
       is a section by its name or a `section` flag AND its instrument is a one-player sample (a section library
       already holds several players, references/data/presets/orchestra/ranges.json marks those `section: true`)

    python scripts/section_feel.py <score.json>        # which parts are split, into how many players, and why
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SKIP_ROLES = {'drum', 'environment', 'fx', 'vocal'}
FAMILY_OF_KEY = {'violin': 'strings', 'viola': 'strings', 'cello': 'strings', 'double_bass': 'bass',
                 'horn': 'brass', 'trumpet': 'brass', 'trombone': 'brass', 'tuba': 'brass',
                 'piccolo': 'winds', 'flute': 'winds', 'oboe': 'winds', 'english_horn': 'winds', 'clarinet': 'winds',
                 'bassoon': 'winds'}


def defaults():
    import engine_data
    return engine_data.load('sections')


def _orch():
    import orch_rows
    return orch_rows, orch_rows.table()


def block(track, inst_cfg=None, cfg=None, orch=None):
    """(ensemble block or None, where it came from). A vocal preset's `ensemble` (voices, layers, cohesion: the
    vocal engine's choir) is not this section block; a vocal part on piano (the sketch) must not inherit it either,
    so a block with no player keys that belongs to a vocal preset is skipped here."""
    track = track or {}
    if 'ensemble' in track:
        blk = track.get('ensemble')
        return (blk or None), ('the track' if blk else 'the track turns it off')
    if (inst_cfg or {}).get('ensemble'):
        blk = inst_cfg['ensemble']
        if isinstance(blk, dict) and not (set(blk) & {'players', 'spread_cents', 'spread_ms', 'vel_spread'}) \
                and ((inst_cfg.get('synthesis') == 'formant') or inst_cfg.get('vowel') is not None
                     or inst_cfg.get('hum') or inst_cfg.get('kind') == 'vocal_engine'):
            return None, 'the vocal engine\'s choir block, not a section block'
        return blk, 'the instrument preset'
    try:
        import roles
        role = roles.canonical(track.get('role') or '', default='')
    except Exception:
        role = str(track.get('role') or '')
    if role in SKIP_ROLES or str(track.get('instrument') or '').startswith(('env:', 'sfx:')):
        return None, 'not a section part'
    orch_rows, tab = orch or _orch()
    key = orch_rows.identify(track, tab)
    if not key:
        return None, 'not an orchestral instrument the range table knows'
    entry = tab['instruments'][key]
    if entry.get('section'):
        return None, 'the sample is already a section'
    if not orch_rows._is_section(track, entry, tab):
        return None, 'a solo part'
    fam = FAMILY_OF_KEY.get(key, 'other')
    table = (cfg or defaults()).get('families') or {}
    if fam not in table:
        return None, f'no default for the {fam} family'
    return dict(table[fam]), f'the {fam} default for a section on a one-player sample'


def report(score):
    """[(track name, block or None, why)] for every track of a score."""
    cfg, orch = defaults(), _orch()
    out = []
    for i, tr in enumerate(score.get('tracks') or []):
        if not isinstance(tr, dict):
            continue
        try:
            import presets
            raw = str(tr.get('instrument') or '')
            inst = presets.find_instrument(raw) if raw else None
        except Exception:
            inst = None
        blk, why = block(tr, inst, cfg, orch)
        out.append((str(tr.get('name') or f'track_{i}'), blk, why))
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    with open(argv[0], encoding='utf-8') as fh:
        score = json.load(fh)
    for name, blk, why in report(score):
        players = f"{int(blk['players'])} players" if blk else 'one player'
        print(f'  {name:28s} {players:11s} ({why})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
