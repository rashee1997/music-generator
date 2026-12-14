# SPDX-License-Identifier: AGPL-3.0-or-later
"""mpe.py - MIDI Polyphonic Expression (MPE) read/write.

Each note gets its own channel, so one note bends while another stays flat.
Master channel 0 carries setup (bend range 48 semitones by default, the MPE
spec default). Note channels are 1-15, reused after note-off.

Score note data (optional, old scores without it still load):
  note['mpe'] = {'bend': [[beat_offset, cents], ...],
                 'pressure': [[beat_offset, 0-1], ...],
                 'timbre': [[beat_offset, 0-1], ...]}
Beat offsets are relative to the note start. Times use the score beat grid:
one beat is 960 ticks.

pretty_midi cannot do this (one bend per instrument). mido writes the real
layout. SFZ/SF2 tracks cannot play per-note bends: `problems()` says so.
"""
import mido

TICKS = 960
MASTER = 0
BEND_RANGE_SEMIS = 48  # MPE spec default bend sensitivity

def _bend_value(cents):
    # mido pitchwheel is signed -8192..8191; +/-BEND_RANGE semitones maps to that
    semis = max(-BEND_RANGE_SEMIS, min(BEND_RANGE_SEMIS, cents / 100.0))
    return int(round(semis / BEND_RANGE_SEMIS * 8191))

def _cents_from_bend(value):
    return value / 8191.0 * BEND_RANGE_SEMIS * 100.0

def problems(score):
    """Notes with MPE curves on a track the SFZ path plays: unsupported, said not faked."""
    out = []
    for tr in score.get('tracks', []):
        inst = str(tr.get('instrument') or '')
        if inst.startswith('sfz:'):
            for n in tr.get('notes', []):
                if isinstance(n, dict) and n.get('mpe'):
                    out.append(f"track {tr.get('name')!r}: per-note MPE bends are not supported on sfz: tracks")
                    break
    return out

def write_mpe(score, path):
    bpm = float(score.get('bpm', 90.0))
    mid = mido.MidiFile(ticks_per_beat=TICKS)
    timing = mido.MidiTrack()
    mid.tracks.append(timing)
    timing.append(mido.MetaMessage('set_tempo', tempo=int(round(60e6 / bpm)), time=0))
    timing.append(mido.MetaMessage('track_name', name='mpe', time=0))
    for tr in score.get('tracks', []):
        if tr.get('role') == 'environment' or str(tr.get('instrument', '')).startswith(('env:', 'sfx:')):
            continue
        notes = [n for n in tr.get('notes', []) if isinstance(n.get('p'), (int, float))]
        if not notes:
            continue
        track = mido.MidiTrack()
        mid.tracks.append(track)
        track.append(mido.MetaMessage('track_name', name=str(tr.get('name') or 'track'), time=0))
        # master setup: program + bend range (RPN 0,0 then data entry 48,0)
        track.append(mido.Message('program_change', channel=MASTER, program=0, time=0))
        track.append(mido.Message('control_change', channel=MASTER, control=101, value=0, time=0))
        track.append(mido.Message('control_change', channel=MASTER, control=100, value=0, time=0))
        track.append(mido.Message('control_change', channel=MASTER, control=6, value=BEND_RANGE_SEMIS, time=0))
        track.append(mido.Message('control_change', channel=MASTER, control=38, value=0, time=0))
        events = []  # (tick, channel, msg)
        free = list(range(1, 16))
        active = {}  # channel -> note end tick
        def alloc(tick):
            for ch in list(free):
                if ch not in active or active[ch] <= tick:
                    free.remove(ch); active[ch] = 0
                    return ch
            return 1
        for n in sorted(notes, key=lambda x: float(x['t'])):
            t0 = int(round(float(n['t']) * TICKS))
            dur = max(0.02, float(n.get('d', 0.1)))
            t1 = int(round((float(n['t']) + dur) * TICKS))
            ch = alloc(t0)
            active[ch] = t1
            vel = int(max(1, min(127, float(n.get('v', 0.7)) * (127 if float(n.get('v', 0.7)) <= 1 else 1))))
            events.append((t0, ch, mido.Message('note_on', channel=ch, note=int(n['p']), velocity=vel, time=0)))
            mpe = n.get('mpe') or {}
            for off, cents in mpe.get('bend') or []:
                tt = t0 + int(round(float(off) * TICKS))
                events.append((tt, ch, mido.Message('pitchwheel', channel=ch, pitch=_bend_value(float(cents)), time=0)))
            for off, val in mpe.get('pressure') or []:
                tt = t0 + int(round(float(off) * TICKS))
                events.append((tt, ch, mido.Message('aftertouch', channel=ch, value=int(max(0, min(127, float(val) * 127))), time=0)))
            for off, val in mpe.get('timbre') or []:
                tt = t0 + int(round(float(off) * TICKS))
                events.append((tt, ch, mido.Message('control_change', channel=ch, control=74, value=int(max(0, min(127, float(val) * 127))), time=0)))
            events.append((t1, ch, mido.Message('pitchwheel', channel=ch, pitch=0, time=0)))
            events.append((t1, ch, mido.Message('note_off', channel=ch, note=int(n['p']), velocity=0, time=0)))
        events.sort(key=lambda e: e[0])
        last = 0
        for tick, _ch, msg in events:
            track.append(msg.copy(time=max(0, tick - last)))
            last = max(last, tick)
        track.append(mido.MetaMessage('end_of_track', time=0))
    mid.save(path)
    return len(mid.tracks) - 1

def read_mpe(path):
    """Read an MPE file: [{name, notes:[{p, t (beats), d (beats), v, mpe:{bend,pressure,timbre}}]}]"""
    mid = mido.MidiFile(path)
    tpb = mid.ticks_per_beat or TICKS
    out = []
    for track in mid.tracks:
        name, notes, open_notes, now = 'track', [], {}, 0
        for msg in track:
            now += int(msg.time)
            if msg.type == 'track_name':
                name = msg.name
            elif msg.type == 'note_on' and msg.velocity > 0:
                open_notes.setdefault(msg.channel, []).append(
                    {'p': msg.note, 't': now / tpb, 'v': msg.velocity / 127.0, 'ch': msg.channel,
                     'bend': [], 'pressure': [], 'timbre': []})
            elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                lst = open_notes.get(msg.channel) or []
                for i, o in enumerate(lst):
                    if o['p'] == msg.note:
                        o['d'] = max(0.02, (now / tpb) - o['t'])
                        for k in ('bend', 'pressure', 'timbre'):
                            if o[k]:
                                o['mpe'] = {kk: o[kk] for kk in ('bend', 'pressure', 'timbre') if o[kk]}
                        notes.append({k: o[k] for k in ('p', 't', 'd', 'v') if k in o} | ({'mpe': o['mpe']} if 'mpe' in o else {}))
                        lst.pop(i)
                        break
            elif open_notes.get(getattr(msg, 'channel', -1)):
                o = open_notes[msg.channel][-1]
                off = (now / tpb) - o['t']
                if msg.type == 'pitchwheel' and abs(_cents_from_bend(msg.pitch)) > 1.0:
                    o['bend'].append([round(off, 4), round(_cents_from_bend(msg.pitch), 1)])
                elif msg.type == 'aftertouch':
                    o['pressure'].append([round(off, 4), round(msg.value / 127.0, 4)])                # channel pressure (mido's `value`)
                elif msg.type == 'control_change' and msg.control == 74:
                    o['timbre'].append([round(off, 4), round(msg.value / 127.0, 4)])
        if notes:
            out.append({'name': name, 'notes': sorted(notes, key=lambda x: x['t'])})
    return out
