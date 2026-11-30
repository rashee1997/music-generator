# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""notation_export.py - hand the piece to a person: MusicXML and an expressive MIDI file.

`compose.export_midi` writes pitch, velocity, start and end, which is enough to re-play the notes and not enough to
re-play the performance: swing, microtiming, dynamics, vibrato and microtonal tuning all live in the render. This
module writes the two formats a musician actually opens:

    MusicXML     one part per pitched track, measures from `meter.bar_map`, key and time signatures, rests, dotted
                 values and ties across barlines. Opens in MuseScore, Dorico, Sibelius, Finale and Logic.
    MIDI         notes plus CC11 dynamics from the score's own curve and pitch bends for a note's `c` cents (or a
                 `gl` glide), so the file carries the tuning the render used; the score's tempo map is written as
                 tempo events.

    python scripts/notation_export.py score.json --musicxml out/score.musicxml --midi out/score.mid

Limits, stated rather than hidden: percussion and environment/SFX tracks are not written to MusicXML (unpitched
notation needs a drum map); a track is written monophonically (two simultaneous notes in one track become one line);
and the MIDI file cannot carry the render's per-note vibrato, which is a controller stream the renderer synthesises.
"""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import meter  # noqa: E402

SHARP = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')
FLAT = ('C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B')
MAJOR_FIFTHS = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 5: -1, 10: -2, 3: -3, 8: -4, 1: -5}
MODE_OFFSET = {'major': 0, 'ionian': 0, 'dorian': 2, 'phrygian': 4, 'lydian': 5, 'mixolydian': 7,
               'minor': 9, 'aeolian': 9, 'locrian': 11, 'harmonic_minor': 9, 'melodic_minor': 9}
NOTE_PC = {'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'D#': 3, 'Eb': 3, 'E': 4, 'F': 5, 'F#': 6, 'Gb': 6, 'G': 7,
           'G#': 8, 'Ab': 8, 'A': 9, 'A#': 10, 'Bb': 10, 'B': 11}
DIVISIONS = 4          # per quarter note: a 16th is 1


def key_fifths(tonic, mode='major'):
    """MusicXML `fifths` for a key: the relative major's place on the circle of fifths."""
    pc = NOTE_PC.get(str(tonic), 0)
    off = MODE_OFFSET.get(str(mode).lower(), 0)
    return MAJOR_FIFTHS[(pc - off) % 12]


def _spell(midi, fifths):
    names = FLAT if fifths < 0 else SHARP
    name = names[int(midi) % 12]
    octave = int(midi) // 12 - 1
    if name.endswith('#'):
        return name[0], 1, octave
    if name.endswith('b'):
        return name[0], -1, octave
    return name, 0, octave


def _type_and_dots(beats):
    table = ((4.0, 'whole'), (3.0, 'half'), (2.0, 'half'), (1.5, 'quarter'), (1.0, 'quarter'),
             (0.75, 'eighth'), (0.5, 'eighth'), (0.375, '16th'), (0.25, '16th'))
    for value, name in table:
        if abs(beats - value) < 1e-6:
            return name, 1 if value in (3.0, 1.5, 0.75, 0.375) else 0
    return ('whole', 0) if beats >= 4 else ('16th', 0)


def _pitched_tracks(score):
    out = []
    for tr in score.get('tracks', []):
        if tr.get('role') in ('drum', 'environment'):
            continue
        name = str(tr.get('instrument') or tr.get('name') or '')
        if name.startswith(('env:', 'sfx:')):
            continue
        notes = [n for n in tr.get('notes', []) if isinstance(n.get('p'), (int, float))]
        if notes:
            out.append((tr, sorted(notes, key=lambda n: float(n['t']))))
    return out


def _note_xml(beats, pitch, fifths, tie=None):
    el = ET.Element('note')
    if pitch is None:
        ET.SubElement(el, 'rest')
    else:
        p = ET.SubElement(el, 'pitch')
        step, alter, octave = _spell(pitch, fifths)
        ET.SubElement(p, 'step').text = step
        if alter:
            ET.SubElement(p, 'alter').text = str(alter)
        ET.SubElement(p, 'octave').text = str(octave)
    ET.SubElement(el, 'duration').text = str(max(1, int(round(beats * DIVISIONS))))
    if tie:
        ET.SubElement(el, 'tie', type=tie)
    name, dots = _type_and_dots(beats)
    ET.SubElement(el, 'type').text = name
    for _ in range(dots):
        ET.SubElement(el, 'dot')
    if pitch is not None and tie:
        notations = ET.SubElement(el, 'notations')
        ET.SubElement(notations, 'tied', type=tie)
    return el


def write_musicxml(score, path, title=None):
    """Write a partwise MusicXML 4.0 file. Returns the number of parts written."""
    bpb = meter.beats_per_bar(*(score.get('ts') or [4, 4]))
    bars = meter.bar_map(score)
    if not bars:
        raise ValueError('the score has no bars to notate')
    fifths = key_fifths(score.get('key', 'C'), score.get('mode', 'major'))
    tracks = _pitched_tracks(score)
    if not tracks:
        raise ValueError('no pitched tracks to notate')
    root = ET.Element('score-partwise', version='4.0')
    work = ET.SubElement(root, 'work')
    ET.SubElement(work, 'work-title').text = str(title or score.get('title') or 'Untitled')
    part_list = ET.SubElement(root, 'part-list')
    for i, (tr, _) in enumerate(tracks, start=1):
        sp = ET.SubElement(part_list, 'score-part', id=f'P{i}')
        ET.SubElement(sp, 'part-name').text = str(tr.get('name') or tr.get('instrument') or f'Part {i}')
    for i, (tr, notes) in enumerate(tracks, start=1):
        part = ET.SubElement(root, 'part', id=f'P{i}')
        for bi, bar in enumerate(bars):
            m = ET.SubElement(part, 'measure', number=str(bar['index'] + 1))
            if bi == 0:
                attrs = ET.SubElement(m, 'attributes')
                ET.SubElement(attrs, 'divisions').text = str(DIVISIONS)
                key = ET.SubElement(attrs, 'key')
                ET.SubElement(key, 'fifths').text = str(fifths)
                time = ET.SubElement(attrs, 'time')
                ET.SubElement(time, 'beats').text = str(bar['num'])
                ET.SubElement(time, 'beat-type').text = str(bar['den'])
                clef = ET.SubElement(attrs, 'clef')
                avg = float(np.mean([int(n['p']) for n in notes])) if notes else 60.0
                ET.SubElement(clef, 'sign').text = 'F' if avg < 58 else 'G'
                ET.SubElement(clef, 'line').text = '4' if avg < 58 else '2'
            if bi == 0 and bi == 0:
                direction = ET.SubElement(m, 'direction', placement='above')
                dt = ET.SubElement(direction, 'direction-type')
                met = ET.SubElement(dt, 'metronome')
                ET.SubElement(met, 'beat-unit').text = 'quarter'
                ET.SubElement(met, 'per-minute').text = str(int(round(float(score.get('bpm', 90)))))
                ET.SubElement(direction, 'sound', tempo=str(round(float(score.get('bpm', 90)), 3)))
            start, end = bar['start_beat'], bar['end_beat']
            cursor = start
            for n in notes:
                t = float(n['t'])
                d = max(1e-3, float(n.get('d', 0.0)))
                if t + d <= start + 1e-9 or t >= end - 1e-9:
                    continue
                begin = max(t, start)
                stop = min(t + d, end)
                if begin > cursor + 1e-9:
                    m.append(_note_xml(begin - cursor, None, fifths))
                if begin < cursor - 1e-9:
                    begin = cursor
                remaining = stop - begin
                while remaining > 1e-6:
                    span = min(remaining, end - begin)
                    tie = None
                    if t + d > end + 1e-9 and span >= remaining - 1e-9:
                        tie = 'start'
                    elif t < start - 1e-9 and span >= remaining - 1e-9:
                        tie = 'stop'
                    m.append(_note_xml(span, int(n['p']), fifths, tie=tie))
                    begin += span
                    remaining -= span
                cursor = max(cursor, min(stop, end))
            if cursor < end - 1e-9:
                m.append(_note_xml(end - cursor, None, fifths))
    tree = ET.ElementTree(root)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    tree.write(path, encoding='utf-8', xml_declaration=True)
    return len(tracks)


def _beat_to_sec(points, bpm):
    pts = sorted((float(b), float(v)) for b, v in (points or []))
    if not pts:
        return lambda beat: float(beat) * 60.0 / float(bpm)

    def sec(beat):
        s = 0.0
        prev_b, prev_v = 0.0, float(bpm)
        for b, v in pts:
            if beat <= b:
                break
            s += (b - prev_b) * 60.0 / prev_v
            prev_b, prev_v = b, v
        return s + (float(beat) - prev_b) * 60.0 / prev_v
    return sec


def write_midi(score, path, expressive=True):
    """Notes, tempo map and (when expressive) CC11 dynamics and microtonal pitch bends."""
    import pretty_midi
    bpm = float(score.get('bpm', 90.0))
    sec = _beat_to_sec(score.get('tempo_points'), bpm)
    pm = pretty_midi.PrettyMIDI(initial_tempo=bpm, resolution=960)
    if score.get('tempo_points'):
        pm.tempo_changes = []
        for b, v in sorted((float(a), float(c)) for a, c in score['tempo_points']):
            pm.tempo_changes.append(pretty_midi.TempoChange(float(v), sec(b)))
    curve = sorted((float(b), float(v)) for b, v in (score.get('dynamics') or []))

    def dyn_at(beat):
        val = 0.5
        for b, v in curve:
            if b <= beat:
                val = v
        return val

    for tr in score.get('tracks', []):
        if tr.get('role') == 'environment' or str(tr.get('instrument', '')).startswith(('env:', 'sfx:')):
            continue
        drum = tr.get('role') == 'drum'
        inst = pretty_midi.Instrument(program=0, is_drum=drum, name=str(tr.get('name') or ''))
        for n in sorted(tr.get('notes', []), key=lambda x: float(x['t'])):
            if 'p' not in n:
                continue
            if isinstance(n['p'], str):
                continue
            v = float(n.get('v', 0.7))
            vel = int(np.clip(v * 127 if v <= 1 else v, 1, 127))
            t0, t1 = sec(float(n['t'])), sec(float(n['t']) + max(0.02, float(n.get('d', 0.1))))
            pitch = int(n['p'])
            inst.notes.append(pretty_midi.Note(velocity=vel, pitch=pitch, start=t0, end=t1))
            if not expressive:
                continue
            cents = float(n.get('c', 0.0) or 0.0)
            if abs(cents) > 0.5:
                inst.pitch_bends.append(pretty_midi.PitchBend(int(np.clip(round(cents * 8192 / 200), -8192, 8191)), t0))
                inst.pitch_bends.append(pretty_midi.PitchBend(0, t1))
            glide = float(n.get('gl', 0.0) or 0.0)
            if abs(glide) > 0.5:
                inst.pitch_bends.append(pretty_midi.PitchBend(int(np.clip(round(-glide * 8192 / 200), -8192, 8191)), t0))
                inst.pitch_bends.append(pretty_midi.PitchBend(0, t0 + 0.14))
            if not drum:
                inst.control_changes.append(pretty_midi.ControlChange(number=11, value=int(np.clip(dyn_at(float(n['t'])) * 127, 0, 127)), time=t0))
        if inst.notes:
            pm.instruments.append(inst)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    pm.write(path)
    return len(pm.instruments)


def main(argv=None):
    ap = argparse.ArgumentParser(description='MusicXML and expressive MIDI export')
    ap.add_argument('score')
    ap.add_argument('--musicxml', default=None)
    ap.add_argument('--midi', default=None)
    ap.add_argument('--plain-midi', action='store_true', help='notes only, no CC11 or pitch bends')
    a = ap.parse_args(argv)
    score = json.load(open(a.score, encoding='utf-8'))
    if not (a.musicxml or a.midi):
        ap.print_help()
        return 0
    if a.musicxml:
        print(f'{write_musicxml(score, a.musicxml)} part(s) -> {a.musicxml}')
    if a.midi:
        print(f'{write_midi(score, a.midi, expressive=not a.plain_midi)} instrument(s) -> {a.midi}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
