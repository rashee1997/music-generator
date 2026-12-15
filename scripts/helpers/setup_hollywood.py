#!/usr/bin/env python3
"""setup_hollywood.py - Check and scaffold Hollywood-stage presets (SFZ, hybrid, spaudiopy stereo_stage) for a project.

Usage:
  python scripts/helpers/setup_hollywood.py --check
  python scripts/helpers/setup_hollywood.py --project projects/<name> [--apply-seating] [--stage decca_tree_scoring]
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


def check_environment(project=None):
    import mix_schema
    import sfz_libs
    reg = sfz_libs.registry()
    installed = []
    root = sfz_libs.libs_root(project or ROOT)
    for name, e in sorted(reg.items()):
        if e.get('type') != 'library' or not e.get('entry'):
            continue
        p = sfz_libs.entry_dir(root, name, e)
        if p and os.path.isdir(p):
            installed.append(name)
    spa_ok = True
    try:
        from spatial_hrtf import process, room, sph  # noqa: F401
    except Exception:
        spa_ok = False
    print(f'[hollywood] spaudiopy (spatial_hrtf) available: {spa_ok}')
    sfizz = sfz_libs.find_engine(project or ROOT)
    print(f'[hollywood] sfizz_render (default SFZ engine): {sfizz or "MISSING — install via: python scripts/sfz_libs.py engine --project <dir>"}')
    print(f'[hollywood] SFZ registry: {len(reg)} libraries; installed locally: {installed or "none (run scripts/sfz_libs.py get <name> --project <dir>)"}')
    print(f'[hollywood] mix_defaults stereo_stage: {mix_schema.DEFAULTS.get("stereo_stage")}')
    return dict(spaudiopy=spa_ok, sfz_installed=installed, sfz_total=len(reg))


def apply_to_project(pdir, apply_seating=False, stage=None):
    import mix_schema
    pdir = os.path.abspath(pdir)
    if not os.path.isdir(pdir):
        raise FileNotFoundError(f'project not found: {pdir}')
    src_mix = os.path.join(ROOT, 'references', 'data', 'presets', 'mix', 'hollywood_stage.json')
    dst_mix = os.path.join(pdir, 'presets', 'mix', 'hollywood_stage.json')
    os.makedirs(os.path.dirname(dst_mix), exist_ok=True)
    if not os.path.exists(dst_mix):
        shutil.copy2(src_mix, dst_mix)
        print(f'[hollywood] copied {dst_mix}')
    with open(dst_mix, encoding='utf-8') as fh:
        mx = json.load(fh)
    probs = mix_schema.validate(mx)
    if probs:
        raise ValueError('hollywood_stage validation failed: ' + '; '.join(probs))

    if stage:
        put_on_stage(pdir, stage)
    if apply_seating:
        seats = (mix_schema.DEFAULTS.get('hollywood_seating') or {}).get('seats') or {}
        scores_dir = os.path.join(pdir, 'scores')
        for fn in sorted(os.listdir(scores_dir) if os.path.isdir(scores_dir) else []):
            if not fn.endswith('.json'):
                continue
            sp = os.path.join(scores_dir, fn)
            with open(sp, encoding='utf-8') as fh:
                sc = json.load(fh)
            sc['mix_preset'] = 'hollywood_stage'
            changed = 0
            for tr in sc.get('tracks') or []:
                inst = str(tr.get('instrument') or '').lower()
                for key, seat in seats.items():
                    if key in inst:
                        tr.setdefault('spatial', {}).update(seat)
                        changed += 1
                        break
            with open(sp, 'w', encoding='utf-8') as fh:
                json.dump(sc, fh, indent=2, ensure_ascii=False)
                fh.write('\n')
            print(f'[hollywood] updated {fn}: mix_preset=hollywood_stage, seated {changed} track(s)')


def put_on_stage(pdir, rig_name):
    """Copy the scoring_stage space into the project and point every score at it with the named mic rig. The rig's
    `why` is left empty on purpose: the preflight asks for one line on why this rig suits the piece."""
    import presets
    if presets.exact('mic_rigs', rig_name) is None:
        raise KeyError(f'no mic_rigs preset "{rig_name}"')
    src = os.path.join(ROOT, 'references', 'data', 'presets', 'spaces', 'scoring_stage.json')
    dst = os.path.join(pdir, 'presets', 'spaces', 'scoring_stage.json')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print(f'[hollywood] copied {dst}')
    scores_dir = os.path.join(pdir, 'scores')
    for fn in sorted(os.listdir(scores_dir) if os.path.isdir(scores_dir) else []):
        if not fn.endswith('.json'):
            continue
        sp = os.path.join(scores_dir, fn)
        with open(sp, encoding='utf-8') as fh:
            sc = json.load(fh)
        old = sc.get('mics') if isinstance(sc.get('mics'), dict) else {}
        sc['space'] = 'scoring_stage'
        sc['mics'] = {'rig': rig_name, 'why': old.get('why', '') if old.get('rig') == rig_name else ''}
        with open(sp, 'w', encoding='utf-8') as fh:
            json.dump(sc, fh, indent=2, ensure_ascii=False)
            fh.write('\n')
        print(f'[hollywood] {fn}: space=scoring_stage, mics.rig={rig_name} (write mics.why)')


def main(argv=None):
    ap = argparse.ArgumentParser(description='Check or scaffold Hollywood-stage presets and seating')
    ap.add_argument('--check', action='store_true', help='verify spaudiopy and SFZ libraries')
    ap.add_argument('--project', default=None, help='project directory to scaffold presets into')
    ap.add_argument('--apply-seating', action='store_true', help='apply hollywood_seating and mix_preset=hollywood_stage to project scores')
    ap.add_argument('--stage', default=None, metavar='RIG',
                    help='put the scores on the scoring stage with this mic_rigs preset (e.g. decca_tree_scoring)')
    args = ap.parse_args(argv)
    if args.check or not args.project:
        check_environment(args.project)
    if args.project:
        apply_to_project(args.project, apply_seating=args.apply_seating, stage=args.stage)
    return 0


if __name__ == '__main__':
    sys.exit(main())
