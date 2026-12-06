#!/usr/bin/env python3
"""make_sfz.py - writes plain-text .sfz patch files over the VSCO 2 CE WAV folders (CC0, libs/sfz/vsco2_ce).

The library ships recordings but no patches. This reads the file names (note, velocity layer, round robin) and writes the
region map: key ranges split halfway between recorded pitches, velocity ranges split by layer, round robins as `seq_*`.
Nothing here makes sound; it only describes where each recording goes (the SFZ format is a text map).
Patches are written to libs/sfz/vsco2_ce/_patches/<name>.sfz and played by scripts/sfz_render.py.
"""
import re
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / 'libs' / 'sfz' / 'vsco2_ce'
OUT = LIB / '_patches'
NOTES = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def midi(tok):
    m = re.fullmatch(r'([A-G])(#|b)?(-?\d)', tok)
    if not m:
        return None
    n = NOTES[m.group(1)] + (1 if m.group(2) == '#' else -1 if m.group(2) == 'b' else 0)
    return 12 * (int(m.group(3)) + 2) + n          # VSCO names C3 = 60


def parse(path):
    name = path.name
    note = next((midi(t) for t in re.split(r'[_\-. ]', name) if midi(t) is not None), None)
    v = re.search(r'_v(\d+)', name)
    rr = re.search(r'_rr(\d+)', name, re.I)
    dyn = re.search(r'_(p|mf|f)\.wav$', name)
    tail = re.search(r'_(\d+)\.wav$', name)
    return note, (int(v.group(1)) if v else None), (dyn.group(1) if dyn else None), (int(rr.group(1)) if rr else (int(tail.group(1)) if tail and v and not rr else 1))


def vel_ranges(keys):
    keys = sorted(set(keys))
    n = len(keys)
    edges = [round(127 * i / n) for i in range(n + 1)]
    return {k: (edges[i] + (1 if i else 0), edges[i + 1]) for i, k in enumerate(keys)}


def pitched(name, folder, release=0.35, offset_db=0.0, ampeg_attack=0.0):
    files = sorted(Path(LIB, folder).glob('*.wav'))
    items = []
    for f in files:
        note, v, dyn, rr = parse(f)
        if note is None:
            continue
        items.append((note, v if v is not None else {'p': 1, 'mf': 2, 'f': 3}.get(dyn, 1), rr, f))
    roots = sorted({i[0] for i in items})
    lo = {r: (0 if k == 0 else (roots[k - 1] + r) // 2 + 1) for k, r in enumerate(roots)}
    hi = {r: (127 if k == len(roots) - 1 else (r + roots[k + 1]) // 2) for k, r in enumerate(roots)}
    vr_by_note = {r: vel_ranges([i[1] for i in items if i[0] == r]) for r in roots}      # per pitch: a pitch with fewer layers has no gap
    rrs = {}
    for note, v, rr, f in items:
        rrs.setdefault((note, v), []).append((rr, f))
    lines = [f'// {name}: VSCO 2 CE, CC0 1.0, Versilian Studios LLC; map written by make_sfz.py from the file names',
             f'<global> ampeg_attack={ampeg_attack} ampeg_release={release} volume={offset_db}']
    for (note, v), lst in sorted(rrs.items()):
        lst.sort()
        for k, (rr, f) in enumerate(lst):
            rel = f.relative_to(LIB).as_posix()
            seq = f' seq_length={len(lst)} seq_position={k + 1}' if len(lst) > 1 else ''
            lines.append(f'<region> sample=../{rel} pitch_keycenter={note} lokey={lo[note]} hikey={hi[note]} '
                         f'lovel={vr_by_note[note][v][0]} hivel={vr_by_note[note][v][1]}{seq}')
    return lines, len(items)


def drum(name, prefix_to_key, folder='Percussion', release=0.6, offset_db=0.0):
    lines = [f'// {name}: VSCO 2 CE, CC0 1.0, Versilian Studios LLC; map written by make_sfz.py from the file names',
             f'<global> ampeg_release={release} volume={offset_db} loop_mode=one_shot']
    count = 0
    for prefix, key in prefix_to_key.items():
        files = sorted(Path(LIB, folder).glob(prefix + '_v*_Sum.wav'))
        by = {}
        for f in files:
            v = int(re.search(r'_v(\d+)', f.name).group(1))
            by.setdefault(v, []).append(f)
        vr = vel_ranges(by.keys())
        for v, lst in sorted(by.items()):
            for k, f in enumerate(sorted(lst)):
                seq = f' seq_length={len(lst)} seq_position={k + 1}' if len(lst) > 1 else ''
                lines.append(f'<region> sample=../{f.relative_to(LIB).as_posix()} key={key} lovel={vr[v][0]} hivel={vr[v][1]}{seq}')
                count += 1
    return lines, count


PITCHED = {
    'tuba_sus': 'Brass/Tuba/sus', 'tuba_stac': 'Brass/Tuba/stac',
    'horn_sus': 'Brass/F Horn/sus', 'horn_stac': 'Brass/F Horn/stac',
    'trombone_sus': 'Brass/Tenor Trombone/sus', 'trombone_stac': 'Brass/Tenor Trombone/stac',
    'violins_spic': 'Strings/Violin Section/Spic', 'violins_trem': 'Strings/Violin Section/Trem', 'violins_sus': 'Strings/Violin Section/susVib',
    'cellos_spic': 'Strings/Cello Section/spic', 'cellos_trem': 'Strings/Cello Section/trem', 'cellos_sus': 'Strings/Cello Section/susvib',
    'basses_spic': 'Strings/Solo Contrabass/Spic', 'basses_sus': 'Strings/Solo Contrabass/SusVib',
    'violin_solo_spic': 'Strings/Solo Violin/spic', 'violin_solo_trem': 'Strings/Solo Violin/Trem',
}
DRUMS = {
    # key 60 hit, 62 hit (other stick order), 64 taps, 65 roll
    'snare': {'Snare2-HitNS': 60, 'Snare2-HitSN': 62, 'Snare2-taps': 64, 'Snare2-rollNS': 65},
    'bass_drum': {'BDrumNewhit': 36},
    'log_drums': {'LogDrumLo_MedM': 48, 'LogDrumHi_MedM': 60},
    'hand_drums': {'Tumba-HitN': 48, 'Conga-HitN': 55, 'Quinto-HitN': 62},
}

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for name, folder in PITCHED.items():
        lines, n = pitched(name, folder, release=0.25 if 'stac' in name or 'spic' in name else 0.5)
        (OUT / f'{name}.sfz').write_text('\n'.join(lines) + '\n')
        print(f'{name:18s} {n:3d} samples')
    for name, mp in DRUMS.items():
        lines, n = drum(name, mp)
        (OUT / f'{name}.sfz').write_text('\n'.join(lines) + '\n')
        print(f'{name:18s} {n:3d} samples')
