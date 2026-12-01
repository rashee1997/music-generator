"""cli.py - the command line of the instrument engine.

    instrument_synth.py list                       every preset this project can play
    instrument_synth.py check <name>               validate it and print the numbers and their sources
    instrument_synth.py note <name> --midi 60 ...  render one note to a wav
    instrument_synth.py export-sfz <name> --out d  render samples and an SFZ mapping for a DAW
    instrument_synth.py laws                       what a preset may say (the space, not a catalogue)
"""
import argparse
import os
import sys

from instrument_engine import preset as preset_mod, render, schema, sfz


def describe():
    """The whole declarable space, so an instrument is written from the schema rather than from an example."""
    lines = [
        'engines: %s (one bank, frozen)  |  %s (voices, chains, velocity laws, vibrato)'
        % (schema.ENGINE_LEGACY, schema.ENGINE),
        '',
        'exciter (voice.excite):',
    ]
    for kind in schema.EXCITERS_V2:
        params = ', '.join(sorted(schema.EXCITE_PARAMS[kind])) or '-'
        lines.append(f'  {kind:9s} {params}')
    lines.append('resonator stages (voice.resonator or voice.resonators, in series):')
    for kind in schema.RESONATORS_V2:
        params = ', '.join(sorted(schema.RESONATOR_PARAMS[kind])) or '-'
        lines.append(f'  {kind:9s} {params}')
    lines += [
        'mode laws: ' + ', '.join(schema.LAWS),
        '',
        '"note" anywhere a frequency is expected means the written pitch of the note being rendered.',
        'voice.velocity: brightness | tau_shorten | soft_gain_db | level_exp   (a louder note is brighter, a',
        '  harder contact is shorter, a breath layer is louder when played softly)',
        'voice.vibrato: hz | cents | delay_s | ease_s   (a periodic or friction source only, and friction',
        '  has no pitch to modulate: the engine says so rather than pretending)',
        'preset.registers: [{from, to, voices: {<voice name>: {overrides}}}]   (a piano\'s treble strings are',
        '  more inharmonic than its bass ones; a bell\'s partials are not transposed the same way all the way up)',
        '',
        'Everything above is JSON in references/data/presets/instruments/<name>.json, or the same path inside a',
        'project. No Python file names an instrument.',
    ]
    return '\n'.join(lines)


def _summary(p):
    if p.get('engine') == schema.ENGINE:
        voices = []
        for v in p.get('voices') or []:
            ex = (v.get('excite') or {}).get('kind', '?')
            stages = '+'.join(str((s or {}).get('kind')) for s in
                              (v.get('resonators') or [v.get('resonator')]))
            voices.append(f'{v.get("name", "voice")} [{ex} -> {stages}]')
        return f'{p["engine"]}, range {p["range"][0]:g}-{p["range"][1]:g}, ' \
               f'{"holds" if preset_mod.is_sustained(p) else "decays"}, voices: ' + '; '.join(voices)
    return f'{p["engine"]}, range {p["range"][0]:g}-{p["range"][1]:g}, ' \
           f'modes {p["modes"]["ratios"]}, t60 {p["modes"]["t60"]} s, excitation {p["excitation"]["kind"]}'


def main(argv=None):
    ap = argparse.ArgumentParser(description='Pitched virtual instruments from data, with no SoundFont and no recording.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='list the virtual instrument presets')
    sub.add_parser('laws', help='print what a preset may declare (the space, not a catalogue)')
    c = sub.add_parser('check', help='validate a preset and print its numbers')
    c.add_argument('name')
    n = sub.add_parser('note', help='render one note to a wav')
    n.add_argument('name')
    n.add_argument('--midi', type=float, default=60)
    n.add_argument('--dur', type=float, default=1.5)
    n.add_argument('--vel', type=float, default=100)
    n.add_argument('--out', required=True)
    e = sub.add_parser('export-sfz', help='render samples and an SFZ mapping')
    e.add_argument('name')
    e.add_argument('--out', required=True)
    e.add_argument('--step', type=int, default=3)
    a = ap.parse_args(argv)

    if a.cmd == 'laws':
        print(describe())
        return 0
    if a.cmd == 'list':
        got = preset_mod.list_presets()
        if not got:
            print('no virtual instrument presets (presets/instruments, references/data/presets/instruments)')
        for k in sorted(got):
            p = got[k]
            print(f'{k:20s} {p.get("engine", "?"):14s} range {p["range"][0]:g}-{p["range"][1]:g}  '
                  f'{len(p.get("voices") or [1])} voice(s)  '
                  f'{p["excitation"]["kind"] if p.get("excitation") else "multi"}')
        return 0
    if a.cmd == 'check':
        p = preset_mod.preset(a.name)
        problems = schema.problems(p)
        if problems:
            for x in problems:
                print('FAIL:', x)
            return 1
        print(f'{p["name"]}: {_summary(p)}')
        for s in p['sources']:
            print('  source:', s)
        return 0
    if a.cmd == 'note':
        import soundfile as sf
        y = render.render_note(a.name, a.midi, a.dur, a.vel)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        sf.write(a.out, y, schema.SR, subtype='FLOAT')
        print(f'wrote {a.out} ({len(y) / schema.SR:.2f} s)')
        return 0
    if a.cmd == 'export-sfz':
        print('wrote', sfz.export_sfz(a.name, a.out, step=a.step))
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
