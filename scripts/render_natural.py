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
"""render_natural.py - render a "natural score" with REAL sampled instruments, one stem per track.

    python3 render_natural.py score.json --out song.wav            # full pipeline: humanize -> stems -> mix -> master
    python3 render_natural.py score.json --stems-only --stems-dir stems/

What it does for each track (see references/instruments-and-vocals/natural-instruments.md):
  1. humanize the notes (timing drift, melody lead, velocity shaping, strum, legato) - humanize.py
  2. play them through a SoundFont with tinysoundfont, using
       * a separate MIDI channel per sustained note, so each note gets its own
         - vibrato (pitch-bend LFO with delayed onset, random rate/depth per note)
         - expression curve (bow swell / breath attack) instead of a flat organ-like level
         - tiny random detune (no two notes are identical -> round-robin feel)
       * sustain-pedal (CC64) for piano / harp / guitar-like instruments
       * a global/track "dynamics" curve (CC11) so crescendos and diminuendos actually happen
  3. normalise each stem to a common loudness (so gain_db means the same thing everywhere)
  4. hand the stems to mixer.py (EQ, compression, sidechain, reverb, stereo, master)

Score format (JSON). Times are BEATS. Pitches are MIDI numbers (drums may use names: "kick","snare","hat_closed").
{
  "title": "Rain on the window", "bpm": 66, "ts": [4,4], "key": "D minor",
  "seed": 7, "humanize": "natural",          # tight | natural | loose | rubato | punchy | bouncy | {custom dict, see humanize.PRESETS}
  "swing": 0.5,                              # 0.5 = straight, 0.58 light, 0.66 triplet; "auto" follows the tempo
  "rubato": 0.03, "ritard": 0.35, "ritard_beats": 6, "ritard_q": 3,
  "wander": 0.006, "phrase_beats": 16,       # slow tempo wander; rubato period when the figure has no phrase spans
  "mood": "tender",                          # optional: tender | bright | solemn | urgent
  "elastic": {"amount": 0.04, "corr_beats": 12},   # optional long-range tempo breathing
  "tempo_points": [[0,66],[48,60]],           # optional tempo map (linear ramps)
  "dynamics": [[0,0.5],[32,0.9],[64,0.4]],    # optional global loudness arc 0..1 (beats) - the emotional shape
  "room": "hall", "master": {"lufs": -14, "true_peak": -1.5},
  "tracks": [
    {"name":"piano","instrument":"piano","role":"chord","gain_db":-4,"pan":-0.1,"reverb":0.2,
     "pedal":"auto", "notes":[{"t":0,"d":4,"p":62,"v":0.55}, ...]},
    {"name":"cello","instrument":"cello","role":"melody","vibrato":{"depth_cents":22,"rate_hz":5.4,"delay_ms":260},
     "expression":"bow","notes":[...]},
    {"name":"drums","instrument":"brush","role":"drum","notes":[{"t":0,"d":0.25,"p":"kick","v":0.7}]}
  ]
}
"""
import argparse
import hashlib
import json
import os
import sys
import threading

import roles as rolelib
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cut_windows
import bank_performance
import dsp
import humanize as hz
import soundbank as sb
import stem_cache
import vocals
import presets
import mix_schema
import mechanics
import cli_util
import family_dsp
import families
import strike_response
import hybrid

SR = 44100

# instrument groups: default expression + vibrato + whether each note should get its own channel
SUSTAINED = {'violin', 'viola', 'cello', 'double_bass', 'contrabass', 'strings', 'string_ensemble', 'slow_strings',
             'fast_strings', 'synth_strings', 'tremolo_strings', 'choir', 'choir_aahs', 'oohs', 'voice_oohs',
             'synth_voice', 'flute', 'piccolo', 'recorder', 'pan_flute', 'oboe', 'english_horn', 'clarinet',
             'bassoon', 'sax', 'alto_sax', 'tenor_sax', 'soprano_sax', 'baritone_sax', 'trumpet', 'trombone',
             'horn', 'french_horn', 'tuba', 'brass', 'brass_section', 'muted_trumpet', 'shakuhachi', 'ocarina',
             'whistle', 'harmonica', 'accordion', 'organ', 'reed_organ', 'harmonium', 'pipe_organ', 'church_organ',
             'warm_pad', 'pad', 'halo_pad', 'sweep_pad', 'choir_pad', 'bowed_pad', 'polysynth', 'atmosphere',
             'soundtrack', 'shehnai', 'bagpipes', 'fiddle', 'square_lead', 'saw_lead', 'solo_vox', 'bottle'}
PEDAL = {'piano', 'grand_piano', 'bright_piano', 'epiano', 'rhodes', 'electric_piano', 'harp', 'celesta',
         'glockenspiel', 'vibraphone', 'vibes', 'marimba', 'music_box', 'kalimba', 'koto', 'dulcimer'}
BOWED = {'violin', 'viola', 'cello', 'double_bass', 'contrabass', 'strings', 'string_ensemble', 'slow_strings',
         'fast_strings', 'synth_strings', 'tremolo_strings', 'fiddle', 'bowed_pad', 'choir', 'choir_aahs', 'oohs',
         'voice_oohs', 'warm_pad', 'pad', 'halo_pad', 'sweep_pad', 'choir_pad', 'polysynth', 'atmosphere',
         'soundtrack', 'organ', 'pipe_organ', 'church_organ', 'reed_organ', 'harmonium', 'accordion', 'synth_voice'}
VIBRATO_DEFAULT = {
    'violin': (24, 5.8, 0.22), 'viola': (22, 5.5, 0.25), 'cello': (22, 5.2, 0.28), 'double_bass': (12, 4.8, 0.3),
    'strings': (7, 5.5, 0.3), 'string_ensemble': (7, 5.5, 0.3), 'slow_strings': (7, 5.2, 0.35),
    'fiddle': (20, 6.0, 0.2), 'flute': (4.5, 5.0, 0.3), 'piccolo': (6, 5.2, 0.3), 'oboe': (10, 5.4, 0.3),
    'english_horn': (10, 5.2, 0.3), 'sax': (16, 5.4, 0.35), 'alto_sax': (16, 5.4, 0.35), 'tenor_sax': (18, 5.0, 0.35),
    'soprano_sax': (14, 5.6, 0.3), 'baritone_sax': (14, 4.8, 0.4), 'trumpet': (7, 5.4, 0.4), 'horn': (6, 5.0, 0.4),
    'french_horn': (6, 5.0, 0.4), 'trombone': (8, 5.0, 0.4), 'clarinet': (0, 5, 0), 'bassoon': (6, 5.0, 0.4),
    'choir': (6, 5.4, 0.3), 'oohs': (8, 5.4, 0.3), 'shakuhachi': (14, 5.0, 0.3), 'ocarina': (8, 5.0, 0.3),
    'synth_voice': (10, 5.5, 0.3), 'harmonica': (10, 5.0, 0.3), 'solo_vox': (22, 5.6, 0.3),
}
import world as _world
SUSTAINED |= _world.SUSTAINED
BOWED |= _world.BOWED
VIBRATO_DEFAULT.update(_world.VIBRATO)
GLIDE_S = 0.14          # a note with 'gl' (cents) starts that far off pitch and slides in over this long
HAND_PERC_WORDS = ('tabla', 'darbuka', 'djembe', 'bongo', 'conga', 'doumbek', 'riq', 'kanjira', 'tombak', 'dhol')
# repeated strokes alternate to the family's next sample: {pitch: (alt, probability of a swap)}
ALT_KEY = {60: (62, 0.35), 62: (60, 0.35),          # bongo_high <-> conga_mute (hand percussion)
           38: (40, 0.30), 40: (38, 0.30),          # snare <-> electric snare
           36: (35, 0.25), 35: (36, 0.25),          # kick <-> acoustic bass drum
           42: (44, 0.20), 44: (42, 0.20)}          # closed hat <-> pedal hat
# one-sample percussion: a sample swap would be obvious, so vary level and timing instead
SINGLE_HIT = {39, 54, 82}
PLUCK = {'acoustic_guitar', 'nylon_guitar', 'steel_guitar', 'harp', 'oud', 'kora', 'guzheng'}
PLUCK_TAIL_S = 0.22                                 # minimum body ring after note-off, so a guitar is not cut dead
LEVEL_BY_ROLE = {'melody': -3, 'counter': -6, 'chord': -8, 'pad': -11, 'bass': -6, 'arp': -9, 'drum': -7, 'fx': -10}
DYN_RANGE_DB = 18.0
REPORT = {}


def _name(inst):
    return str(inst).lower().strip().replace(' ', '_').replace('-', '_')


def _inst_cfg_for(tr):
    """The instrument preset for a track, or None (never raises; a missing preset is the score's problem)."""
    raw = str((tr or {}).get('instrument', 'piano'))
    try:
        return presets.find_instrument(raw) or presets.find_instrument(_name(raw))
    except Exception:
        return None


def _meter_for_track(tr, ts):
    """(ts, meter_plan) for one track.

    A track may declare its own `meter` ([num, den]) and then plays its cycle against no plan: that is polymeter
    (a 6/8 ostinato under a 9/8 bar) and it is a decision the track's own notes carry out. Every other track reads
    the piece's `meter_plan`, so its metric accents and bar lines are the bars it was written in. When no part
    declares a meter and the score has no plan, this is the old single-`ts` behaviour exactly.
    """
    m = (tr or {}).get('meter')
    if m:
        try:
            return (int(m[0]), int(m[1])), None
        except (TypeError, ValueError, IndexError):
            raise ValueError(f"track {tr.get('name')!r}: meter must be [numerator, denominator]")
    plan = None
    score = _PIECE.get('score') or {}
    if score.get('meter_plan'):
        import meter as meterlib
        plan = meterlib.plan_for(score)
    return ts, plan


def _humanize_cfg_for(tr, inst_cfg, score_cfg):
    """(cfg, source) for one track: track > instrument preset > score (humanize_engine.config.resolve_track).

    Before this, every call site read ``tr.get('humanize', cfg)`` and an instrument
    preset's own ``humanize`` block was never consulted.
    """
    return hz.resolve_track((tr or {}).get('humanize'), (inst_cfg or {}).get('humanize'), score_cfg)


def _humanize_and_record(tr, inst_cfg, notes, tm, cfg, role, seed, ts, swing, **kw):
    """Humanize one track with its resolved config and record the stats under the same config."""
    hcfg, hsrc = _humanize_cfg_for(tr, inst_cfg, cfg)
    ts, meter_plan = _meter_for_track(tr, ts)
    ev = hz.humanize_track(notes, tm, hcfg, role=role, seed=seed, ts=tuple(ts), swing=swing,
                           meter_plan=meter_plan, **kw)
    _record(tr.get('name', kw.get('part', 'track')), **hz.event_stats(ev, tm, hcfg), humanize_source=hsrc)
    return ev


def lvl2cc(level):
    """linear 0..1 loudness (1 = 0 dB) -> CC11 value. TinySoundFont maps expression ~quadratically."""
    level = float(np.clip(level, 0.0, 1.0))
    amp = 10 ** (-(1 - level) * DYN_RANGE_DB / 20.0)
    return int(np.clip(round(127 * np.sqrt(amp)), 0, 127))


def curve_arrays(points):
    """A curve's points as two arrays, built once: (xs, ys), or None for no curve."""
    if not points:
        return None
    return (np.array([p[0] for p in points], dtype=float), np.array([p[1] for p in points], dtype=float))


def curve_at(points, beat):
    """The curve at one beat or an array of beats. `points` may be the raw points or `curve_arrays(points)`."""
    if points is None or not len(points):
        return 1.0
    if isinstance(points, tuple) and len(points) == 2 and isinstance(points[0], np.ndarray):
        xs, ys = points
    else:
        xs, ys = curve_arrays(points)
    out = np.interp(beat, xs, ys)
    return float(out) if np.ndim(out) == 0 else out


# Pitch-bend range per microtone channel, set with RPN 0 at the channel's first note. The old default (+-2 semitones)
# clipped every glide wider than 200 cents, which the KB's talking-drum and gamaka glides exceed.
BEND_SEMIS = 12
STATS = {'clipped': 0, 'collisions': 0}      # filled by a render; quality_gate.py reads them
_STATS_LOCK = threading.RLock()               # re-entrant: a helper may be called inside a guarded block
                                              # SFZ tracks render in parallel threads; every REPORT/STATS write goes through the helpers below


def _record(name, **fields):
    """Merge one track's report fields. One lock for every writer, so no branch can forget it."""
    with _STATS_LOCK:
        REPORT.setdefault(name, {}).update(fields)


def _count(key, n=1):
    with _STATS_LOCK:
        STATS[key] = STATS.get(key, 0) + n


def _report_entry(name):
    """A copy of one track's report (read side of the same lock)."""
    with _STATS_LOCK:
        return dict(REPORT.get(name) or {})


def _reset_stats():
    with _STATS_LOCK:
        STATS.update(clipped=0, collisions=0)


_SYNTH_CACHE = {}                              # (sr, sfpath) -> [[Synth, sfid, Lock], ...]: the 32 MB bank is parsed once
_SLOT_STATE = threading.local()                # the slot this thread borrowed: what a failed track hands back


def _stem_workers(n_jobs=None):
    """How many stems render at once: `resources.stem_workers` (cores, capped by free memory), env override included."""
    try:
        import resources
        return max(1, int(resources.stem_workers(n_jobs=n_jobs)))
    except Exception:            # no resources module (a single-file copy): one stem at a time, as before
        return 1


class _Slot:
    """One borrow of a sampler slot, returned exactly once.

    A track holds its slot from the first sample until its render ends, and three different paths can be the one that
    gives it back: the render's own `finally`, `render_track`'s when the track raised before or during it, and
    `__del__` when neither ran. Whoever gets there first wins; a second release would hand one busy slot to two tracks.
    """
    __slots__ = ('synth', 'sfid', 'lock', 'taken')

    def __init__(self, ent):
        self.synth, self.sfid, self.lock, self.taken = ent[0], ent[1], ent[2], True

    def give_back(self):
        if not self.taken:
            return
        self.taken = False
        try:
            if hasattr(self.synth, 'notes_off'):
                self.synth.notes_off()
        except Exception:
            pass
        self.lock.release()


def _return_slot():
    """Give back this thread's borrowed sampler slot (idempotent), whatever became of the Voice that borrowed it.

    A failed track's future keeps its traceback, and through it the Voice, alive, so `__del__` may not run for a long
    time; every track still queued would then block in `_borrow_synth` and the stage would hang instead of reporting
    the rendering error. This runs in `render_track`'s `finally`, before that error leaves the track.
    """
    slot, _SLOT_STATE.slot = getattr(_SLOT_STATE, 'slot', None), None
    if slot is not None:
        slot.give_back()


def _borrow_synth(sfpath, sample_rate, max_instances=1):
    """A loaded SoundFont slot for one track at a time, up to one per concurrent render.

    Re-parsing GeneralUser GS costs a disk read and a decode per track; a Synth with its channels reset is
    byte-identical to a fresh one for the next track, so slots are reused. A Synth is 16 channels of one player,
    so two tracks can never share one: a track holds its slot until its render ends, and a track that finds every
    slot busy (more tracks than workers) waits for one instead of fighting it for a channel.
    """
    import tinysoundfont
    key = (int(sample_rate), os.path.abspath(str(sfpath)))
    ent = None
    with _STATS_LOCK:
        slots = _SYNTH_CACHE.setdefault(key, [])
        for cand in slots:
            if cand[2].acquire(blocking=False):        # a free slot: this track owns it until render ends
                ent = cand
                break
        if ent is None and len(slots) < max(1, int(max_instances)):
            s = tinysoundfont.Synth(samplerate=int(sample_rate), gain=0)
            ent = [s, s.sfload(sfpath), threading.Lock()]
            ent[2].acquire()
            slots.append(ent)
    if ent is None:                                    # every slot busy and none may be added: wait for the first
        with _STATS_LOCK:
            ent = slots[0]
        ent[2].acquire()
    s = ent[0]
    try:                                   # a previous track's pedals, bends and expression must not leak
        if hasattr(s, 'notes_off'):
            s.notes_off()
        for ch in range(16):
            s.pitchbend(ch, 8192)
            s.control_change(ch, 11, 127)
            s.control_change(ch, 7, 127)
    except Exception:
        pass
    slot = _Slot(ent)
    _SLOT_STATE.slot = slot                # so render_track can hand it back even if the track fails from here on
    return slot


def release_synths(sfpath=None):
    """Free the cached Synths of one SoundFont (or all): a bank is parsed into RAM whole, so a score that plays several banks
    must let one go before it loads the next, and before the mixer and the gate run. Nothing may be rendering."""
    import gc
    target = None if sfpath is None else os.path.abspath(str(sfpath))
    with _STATS_LOCK:
        for key in [k for k in _SYNTH_CACHE if target is None or k[1] == target]:
            slots = _SYNTH_CACHE.pop(key)
            for ent in slots:
                ent[0] = None
                ent[1] = None
            slots.clear()
    gc.collect()
    try:                                  # hand the freed pages back to the system where the C library can (glibc); a no-op elsewhere
        import ctypes
        ctypes.CDLL('libc.so.6').malloc_trim(0)
    except (OSError, AttributeError):
        pass


def bend_value(cents):
    if abs(cents) > BEND_SEMIS * 100:
        _count('clipped')
    return int(np.clip(round(8192 + cents * 8192.0 / (BEND_SEMIS * 100.0)), 0, 16383))


def _expr_curve(kind, n_steps, dur, rng):
    """Relative loudness (0..1] over the life of one note."""
    x = np.linspace(0, 1, n_steps)
    t = x * dur
    if isinstance(kind, dict):
        atk = float(kind.get('attack_s', 0.05))
        dec = float(kind.get('decay_s', 0.1))
        sus = float(kind.get('sustain_level', 0.7))
        rel = float(kind.get('release_s', 0.1))
        a_s, d_s, r_s = max(atk, 1e-4), max(dec, 1e-4), max(rel, 1e-4)
        g = np.select([t < atk, t < atk + dec, t < dur - rel],
                      [t / a_s, 1.0 - (1.0 - sus) * ((t - atk) / d_s), sus],
                      default=sus * np.maximum(0.0, (dur - t) / r_s))
        return np.clip(g, 0.05, 1.0)
    if kind == 'bow':
        g = 0.55 + 0.45 * (0.5 - 0.5 * np.cos(np.pi * np.clip(t / 0.14, 0, 1)))      # raised-cosine attack, no hump swell
        g *= 1 - 0.18 * np.clip((x - 0.82) / 0.18, 0, 1) ** 1.5 if dur > 0.5 else 1
    elif kind == 'breath':
        g = 0.7 + 0.3 * (0.5 - 0.5 * np.cos(np.pi * np.clip(t / 0.08, 0, 1)))        # raised-cosine attack; no sine tremolo (it reads as flutter)
        g *= 1 - 0.10 * np.clip((x - 0.55) / 0.45, 0, 1)
    elif kind == 'pluck':                 # sitar, kora, guitar: an instant strike, then the string rings down
        g = np.exp(-3.0 * t / max(dur, 0.2))
    elif kind == 'mallet':                # balafon, marimba, kalimba: a bright strike, a softer ring
        g = np.exp(-1.6 * t / max(dur, 0.2))
    else:
        g = np.ones(n_steps)
    return np.clip(g / max(g.max(), 1e-6), 0.05, 1.0)


def _oversample():
    """How many times the render rate to run the sampler at (mix preset `render.oversample`).

    tinysoundfont resamples a sample with linear interpolation; transposing a note up leaves images above the note's
    own band, and measured on GeneralUser GS the share of energy above 15 kHz rose 11 dB from C4 to C7 on the flute and
    19 dB on the violin. Rendering at a multiple of the rate and decimating with a proper filter moves those images
    above the delivered Nyquist instead of folding them into the audible band. 1 = the old behaviour.
    """
    try:
        cfg = mix_schema.with_defaults(presets.mix())
        return max(1, min(8, int((cfg.get('render') or {}).get('oversample', 1))))
    except Exception:
        return 1


def _onset_ramps(inst_cfg, tr):
    """(by_pitch, default_ms, skip_sounding) for a drum track.

    The same preset plays kick, snare and cymbals, and those are different samples: a ramp long enough to smooth a
    kick's step can cut the ring of the closed hat 134 ms behind it, and a ramp short enough for the hats leaves the
    kick's step standing. `onset_fade_by_pitch` maps a MIDI drum key to its own ramp (`{"36": 1.5, "42": 0.3}`);
    `onset_fade_ms` is the ramp for every key the map does not name. Both are read from the track first, so a score
    can try a value without editing the preset.
    """
    cfg = inst_cfg or {}
    raw = tr.get('onset_fade_by_pitch')
    if raw is None:
        raw = cfg.get('onset_fade_by_pitch')
    by_pitch = {str(k): float(v) for k, v in (raw or {}).items()}
    ms = float(tr.get('onset_fade_ms') or cfg.get('onset_fade_ms') or 0.0)
    force = tr.get('onset_fade_all')
    if force is None:
        force = cfg.get('onset_fade_all')
    return by_pitch, ms, not bool(force)


def _onset_ramp(inst_cfg, tr):
    """(ms, skip_sounding) for this track's onset ramp.

    `onset_fade_ms` ramps the first samples of each onset; by default an onset that lands on a still-ringing hit is
    left alone (a sustained instrument's legato must not be cut). A percussion preset sets `onset_fade_all: true`
    because every drum hit is a fresh sample: in a dense pattern none of them starts from silence, so the guard
    would skip the very hits whose full-level sample start reads as a click.
    """
    cfg = inst_cfg or {}
    ms = float(tr.get('onset_fade_ms') or cfg.get('onset_fade_ms') or 0.0)
    force = tr.get('onset_fade_all')
    if force is None:
        force = cfg.get('onset_fade_all')
    return ms, not bool(force)


class Voice:
    """One Synth instance playing one track; collects events then renders."""

    def __init__(self, sfpath, sample_rate=SR, oversample=1):
        import tinysoundfont
        self.ts = tinysoundfont
        self.os = max(1, int(oversample))
        self._slot = _borrow_synth(sfpath, sample_rate * self.os, _stem_workers())
        self.synth, self.sfid = self._slot.synth, self._slot.sfid
        self.sr = sample_rate
        self.events = []        # (sample, order, kind, ch, a, b) at the render rate (sr * os)
        self.prog = {}

    def _release(self):
        """Give the borrowed slot back (idempotent). Called by render's `finally`, by render_track's, and by __del__."""
        slot, self._slot = getattr(self, '_slot', None), None
        if slot is not None:
            slot.give_back()

    def __del__(self):
        try:
            self._release()
        except Exception:
            pass

    def program(self, ch, bank, preset, drums=False):
        self.synth.program_select(ch, self.sfid, bank, preset)
        self.prog[ch] = (bank, preset)

    def add(self, t, kind, ch, a=0, b=0):
        """Queue one MIDI event. `prog` is a program change (a=bank, b=preset): it is ordered before everything else at
        the same sample, because round robin, a key-off sample and a legato transition each need the right bank selected
        before their note-on. It has to be an event and not a `program()` call: a bank selected while the events are still
        being built would be the bank every note of the pass plays."""
        order = {'prog': -1, 'cc': 0, 'bend': 1, 'off': 2, 'on': 3}[kind]
        self.events.append((int(round(t * self.sr * self.os)), order, kind, ch, a, b))

    def render(self, tail=2.5):
        """Render the collected events. The slot comes back from `finally`: a sampler that raises must not strand it."""
        try:
            return self._render(tail)
        finally:
            self._release()

    def _render(self, tail=2.5):
        """Generate the whole stem into ONE pre-allocated (samples, 2) float32 buffer.

        The old path appended a `.copy()` of every inter-event block and joined them with `np.concatenate`: two extra
        passes over the whole stem and a list of one array per event. The buffer is sized from the last event plus the
        tail, each block is written straight into its slice, and the result is the same samples (tests/test_voice_render.py).
        """
        ev = sorted(self.events, key=lambda e: (e[0], e[1]))
        s = self.synth
        tail_smp = int(tail * self.sr * self.os)
        last = ev[-1][0] if ev else 0
        total_samples = last + tail_smp + 1
        out = np.zeros((total_samples, 2), dtype=np.float32)
        pos = 0
        for smp, _, kind, ch, a, b in ev:
            if smp > pos:
                n_gen = smp - pos
                out[pos:smp] = np.frombuffer(bytes(s.generate(n_gen)), dtype=np.float32).reshape(-1, 2)
                pos = smp
            if kind == 'on':
                s.noteon(ch, a, b)
            elif kind == 'prog':
                s.program_select(ch, self.sfid, a, b)
            elif kind == 'off':
                s.noteoff(ch, a)
            elif kind == 'cc':
                s.control_change(ch, a, b)
            elif kind == 'bend':
                s.pitchbend(ch, a)
        if tail_smp:
            out[pos:pos + tail_smp] = np.frombuffer(bytes(s.generate(tail_smp)), dtype=np.float32).reshape(-1, 2)
        s.notes_off() if hasattr(s, 'notes_off') else None
        if self.os > 1 and len(out):                 # decimate with a real filter: the images stay above Nyquist
            from scipy.signal import resample_poly
            out = resample_poly(out, 1, self.os, axis=0).astype(np.float32)
        return out


def _drum_key(p):
    if isinstance(p, str):
        return sb.DRUM_KEYS[p]
    return int(p)


def _mean_vel(ev):
    """The stem's mean MIDI velocity: dsp.enhance_sf2_dynamics uses it to make a soft part darker."""
    return float(np.mean([e['v'] for e in ev])) if ev else None


TILT_KEYS = ('low_hz', 'span_hz', 'floor', 'curve')
VIBRATO_MODELS = ('lfo', 'ou')


def _ou(rng, n, dt, tau_s, sigma):
    """A seeded Ornstein-Uhlenbeck track: mean 0, standard deviation `sigma`, correlation time `tau_s`. It starts
    at 0, so a note's vibrato begins regular and wanders as it goes on, the way a player's does."""
    from scipy.signal import lfilter
    a = float(np.exp(-dt / max(float(tau_s), 1e-3)))
    return lfilter([float(sigma) * np.sqrt(1.0 - a * a)], [1.0, -a], rng.standard_normal(n))


def _tilt_block(tr, inst_cfg, name):
    """The `dynamic_tilt` block of a track or its instrument preset (None = off). Unknown keys are an error."""
    blk = tr.get('dynamic_tilt') or (inst_cfg or {}).get('dynamic_tilt')
    if not blk:
        return None
    if not isinstance(blk, dict) or any(k not in TILT_KEYS for k in blk):
        raise ValueError(f'track "{name}": dynamic_tilt takes only {", ".join(TILT_KEYS)} (got {blk!r})')
    return blk


ENSEMBLE_KEYS = ('players', 'spread_cents', 'spread_ms', 'vel_spread')
TIMBRE_KEYS = ('drive', 'tilt_db', 'tilt_hz', 'band_hz', 'amount', 'smooth_s',
               'quiet_pct', 'loud_pct', 'oversample')
REGISTER_KEYS = ('split_pitch', 'ref_pitch', 'pivot_hz', 'db_per_oct', 'max_db')
VARIETY_KEYS = ('gain_db', 'tilt_db', 'width_ms')


def _ensemble_block(tr, name, inst_cfg=None):
    """A track's `ensemble` block (None = one player), resolved by section_feel.block: the track's own block (false
    turns it off), else the instrument preset's, else the section default for a section part on a one-player sample.
    Unknown keys and a one-player section are errors. A vocal preset's `ensemble` is the vocal engine's (voices,
    layers, cohesion, ...): it belongs to the choir, not to this section expander, so a block that carries vocal
    keys and no player keys is not this block at all and is ignored here."""
    import section_feel
    blk, _why = section_feel.block(tr, inst_cfg)
    if not blk:
        return None
    if not isinstance(blk, dict):
        raise ValueError(f'track "{name}": ensemble must be an object with '
                         f'{", ".join(ENSEMBLE_KEYS)}; got {type(blk).__name__}')
    if not (set(blk) & {'players', 'spread_cents', 'spread_ms', 'vel_spread'}) \
            and ((inst_cfg or {}).get('synthesis') == 'formant'
                 or (inst_cfg or {}).get('vowel') is not None or (inst_cfg or {}).get('hum')
                 or (inst_cfg or {}).get('kind') == 'vocal_engine'
                 or str(tr.get('role', '')).lower() in ('vocal', 'voice', 'choir')):
        return None
    unknown = sorted(set(blk) - set(ENSEMBLE_KEYS))
    if unknown:
        raise ValueError(f'track "{name}": ensemble takes only {", ".join(ENSEMBLE_KEYS)} '
                         f'(got {blk!r})')
    if int(blk.get('players', 0) or 0) < 2:
        raise ValueError(f'track "{name}": ensemble.players must be at least 2 (a solo is one player)')
    if int(blk['players']) > 8:
        raise ValueError(f'track "{name}": ensemble.players above 8 is a library, not a section; '
                         f'use a multisampled section instead')
    return blk


def _expand_ensemble(tr, notes, tm, role, seed, inst_cfg=None):
    """Expand a section track into its players before humanisation (see humanize.ensemble_expand)."""
    name = tr.get('name', tr.get('instrument', 'track'))
    blk = _ensemble_block(tr, name, inst_cfg)
    if not blk:
        return notes
    if role in ('drum', 'environment', 'fx'):
        if not tr.get('ensemble'):          # a preset's or a default block never fails a drum part: it just stays one
            return notes
        raise ValueError(f'track "{name}": ensemble is for pitched section parts; a {role} part has no section')
    bpm = float(np.atleast_1d(getattr(tm, 'base_bpm', 96.0)).ravel()[0])
    out = hz.ensemble_expand(notes, players=int(blk['players']),
                             spread_cents=float(blk.get('spread_cents', 5.0)),
                             spread_ms=float(blk.get('spread_ms', 10.0)),
                             vel_spread=float(blk.get('vel_spread', 3.0)), bpm=bpm, seed=seed)
    _record(name, ensemble=f"{int(blk['players'])} players")
    return out


def _timbre_block(tr):
    """A track's or instrument preset's `timbre_dynamics` block (None = off). Unknown keys are an error."""
    raw = str(tr.get('instrument', ''))
    inst_cfg = presets.find_instrument(raw) or presets.find_instrument(_name(raw))
    blk = tr.get('timbre_dynamics') or (inst_cfg or {}).get('timbre_dynamics')
    if not blk:
        return None
    if raw.startswith(('sfx:', 'env:', 'clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'synth:', 'hybrid:')):
        raise ValueError(f'track "{tr.get("name", raw)}": timbre_dynamics is for a played instrument, not {raw}')
    if not isinstance(blk, dict):
        raise ValueError(f'track "{tr.get("name", raw)}": timbre_dynamics must be an object')
    unknown = sorted(set(blk) - set(TIMBRE_KEYS))
    if unknown:
        raise ValueError(f'track "{tr.get("name", raw)}": timbre_dynamics takes only {", ".join(TIMBRE_KEYS)} '
                         f'(got {blk!r})')
    return blk


def _apply_timbre(tr, x):
    """Loudness-dependent timbre for a stem that asked for it (dsp.level_timbre)."""
    blk = _timbre_block(tr)
    if not blk or x is None or tr.get('_register_split'):
        return x
    return dsp.level_timbre(x, sr=SR, **blk)


def _register_block(tr):
    """A track's `register` block (None = off). Unknown keys and impossible pitches are errors."""
    blk = tr.get('register')
    if not blk:
        return None
    if not isinstance(blk, dict):
        raise ValueError(f'track "{tr.get("name")}": register must be an object with {", ".join(REGISTER_KEYS)}')
    unknown = sorted(set(blk) - set(REGISTER_KEYS))
    if unknown:
        raise ValueError(f'track "{tr.get("name")}": register takes only {", ".join(REGISTER_KEYS)} '
                         f'(got {blk!r})')
    split = int(blk.get('split_pitch', 72))
    ref = int(blk.get('ref_pitch', split))
    if not (0 <= split <= 127 and 0 <= ref <= 127):
        raise ValueError(f'track "{tr.get("name")}": register.split_pitch/ref_pitch must be MIDI notes 0..127')
    return blk


def _variety_block(tr):
    """A track's `transient_variety` block (None = off). Unknown keys are an error."""
    blk = tr.get('transient_variety')
    if not blk:
        return None
    if not isinstance(blk, dict):
        raise ValueError(f'track "{tr.get("name")}": transient_variety must be an object with '
                         f'{", ".join(VARIETY_KEYS)}')
    unknown = sorted(set(blk) - set(VARIETY_KEYS))
    if unknown:
        raise ValueError(f'track "{tr.get("name")}": transient_variety takes only {", ".join(VARIETY_KEYS)} '
                         f'(got {blk!r})')
    return blk


def _apply_variety(tr, x, tm, seed):
    """Per-onset attack variation for repeated plucks and percussion (dsp.transient_variety)."""
    blk = _variety_block(tr)
    if not blk or x is None:
        return x
    if tr.get('_register_split'):
        return x
    if str(tr.get('instrument', '')).startswith('env:'):
        raise ValueError(f'track "{tr.get("name")}": transient_variety is for repeated attacks, not an environment')
    times = [float(tm.sec(float(n['t']))) for n in tr.get('notes', [])]
    return dsp.transient_variety(x, sr=SR, times=times, seed=seed, **blk)


def _register_split(tr):
    """Notes below and at/above the register split, or None when the track must not be split."""
    blk = _register_block(tr)
    if not blk or tr.get('_register_split'):
        return None
    raw = str(tr.get('instrument', 'piano'))
    if raw.startswith(('sfx:', 'env:', 'clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'synth:', 'hybrid:')) or tr.get('role') in ('drum', 'environment'):
        return None
    split = int(blk.get('split_pitch', 72))
    notes = [n for n in tr.get('notes', []) if isinstance(n.get('p'), (int, float))]
    lo = [n for n in notes if int(n['p']) < split]
    hi = [n for n in notes if int(n['p']) >= split]
    if not hi:
        return None
    return blk, lo, hi


def _is_sfz_track(tr):
    """True when render_track would take the SFZ path for this track (mirrors its dispatch order)."""
    raw_inst = str(tr.get('instrument', 'piano'))
    if raw_inst.startswith(('clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'sfx:', 'env:', 'synth:', 'hybrid:')):
        return False
    if raw_inst.startswith('sfz:'):
        return True
    inst_cfg = presets.find_instrument(raw_inst) or presets.find_instrument(_name(raw_inst))
    return bool(tr.get('sfz') or (inst_cfg and inst_cfg.get('sfz')))


def _is_wet_track(tr, inst_cfg=None):
    """True when this part plays a recording that already carries its room (see part_profile.py).

    Every existing part is a dry single-layer bank, so this is False for the whole SF2/GM path and nothing it
    gates changes there.
    """
    import part_profile
    return part_profile.is_wet(part_profile.for_track(tr, inst_cfg))


def _bank_laws(stem, tr, inst_cfg, role, ev, seed):
    """The corrective timbre stages this part gets, resolved in one place (`scripts/treatment.py`).

    A one-layer bank needs stand-ins for the velocity layers it does not have; a recorded library already holds
    them and takes none. `treatment.plan` decides which stages run and writes one line saying so, so a render can
    report what it did instead of leaving two stacked laws to be inferred from the audio.

    Before treatment.py this function applied `enhance_sf2_dynamics` (a stem-wide tilt and saturator) *and then*
    `family_dsp.apply` (a per-note brightness law and saturator, an attack law, a noise layer, snap and flare) to
    the same stem. Each stage was level-compensated, so no gate row could see the accumulation: the part was
    darkened twice and saturated twice and every measured number stayed green.
    """
    if _is_wet_track(tr, inst_cfg):
        return stem
    import treatment
    return treatment.apply(stem, role=role, inst_cfg=inst_cfg, tr=tr, events=ev, sr=SR, seed=seed,
                           velocity=_mean_vel(ev), layers='one',
                           preset_attack_ms=float(tr.get('onset_fade_ms')
                                                  or (inst_cfg or {}).get('onset_fade_ms') or 0.0),
                           name=tr.get('name'))


def _sfz_track(tr, tm, cfg, seed, ts, swing, global_dyn, raw_inst, inst_cfg, quality=10, polyphony=256):
    """Stem for a track played by an SFZ library. Returns None only when the block says fallback "gm" and the library is missing
    (a warning is printed and recorded in REPORT); any other failure raises with the command that fixes it."""
    import sfz_render
    blk = sfz_render.block_of(raw_inst, tr, inst_cfg)
    name = tr.get('name', raw_inst)
    role = tr.get('role', (inst_cfg or {}).get('role', 'melody'))
    notes = [dict(n, p=cli_util.midi_int(n['p'], f"track {name}: ")) for n in tr.get('notes', [])]
    notes = _expand_ensemble(tr, notes, tm, role, seed, inst_cfg)
    # The preset's articulation is passed here exactly as the GM path passes it: without it every held note took
    # the role's default gate (0.90 for bass, 0.95 for chord), so an SFZ string note was cut 5-10% short and the
    # piece's last note died 0.5-1.7 s before its written end (stem.edge, stem.dropout on all four string parts).
    _hcfg, _hsrc = _humanize_cfg_for(tr, inst_cfg, cfg)
    ts, _mplan = _meter_for_track(tr, ts)
    ev = hz.humanize_track(notes, tm, _hcfg, role=role, seed=seed, ts=tuple(ts), swing=swing,
                           swing_unit=_swing_unit(tr, notes, swing), strum_dir=tr.get('strum', 'alt'),
                           articulation=(tr.get('articulation') or (inst_cfg or {}).get('articulation')),
                           part=name, meter_plan=_mplan)
    _record(name, **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc)
    track_dyn = tr.get('dynamics')

    _g_pts, _t_pts = curve_arrays(global_dyn), curve_arrays(track_dyn)      # built once, not per call

    def dyn_level(t_sec):
        b = tm.beat(t_sec)                                   # a time or an array of times
        b = float(b) if np.ndim(b) == 0 else b
        return curve_at(_g_pts, b) * (curve_at(_t_pts, b) if _t_pts is not None else 1.0)
    offs = np.array([e['t'] + e['dur'] for e in ev], dtype=float)
    try:
        x = sfz_render.render(ev, offs, tm, blk, dyn_level, SR, quality=quality, polyphony=polyphony)
    except sfz_render.SfzUnavailable as ex:
        if blk.get('fallback') == 'gm':
            msg = f'track "{name}": SFZ library unavailable, played by the GM SoundFont instead ({ex})'
            sys.stderr.write('[sfz] ' + msg + '\n')
            _record(name, sfz_fallback=str(ex))
            _count('sfz_fallback')
            return None
        raise RuntimeError(f'track "{name}": {ex}')
    _record(name, sfz=f"{blk['library']}/{blk.get('instrument') or blk.get('patch')}")
    tilt = _tilt_block(tr, inst_cfg, name)
    if tilt and _is_wet_track(tr, inst_cfg):
        try:
            import part_profile
            prof = part_profile.for_track(tr, inst_cfg)
            if float(prof.get('input_dryness') or 0.0) <= 0.5:
                tilt = None   # SSO-like wet library: tilt law is for one-layer banks
        except Exception:
            tilt = None
    if tilt:                                   # a library with one velocity layer is as flat as a SoundFont
        x = dsp.dynamic_tilt(x, sr=SR, velocity=_mean_vel(ev), **tilt)
    return x


_PIECE = {}                                            # the score being rendered, for biomes whose ecology reads it


def _env_bed_and_parts(env_key, seconds, seed, t0):
    """(parts, the bed) of an environment track: the parts are the sounds it is made of, the bed is their sum.

    The sum is what the mixer used to get from one render; it is the same samples, because the layers' own shaping is
    applied to each part (`environment.render_environment_parts`), so the bed heard and the parts exported agree.
    """
    import environment
    parts = environment.render_environment_parts(env_key, duration_s=seconds, sr=SR, seed=seed,
                                                 context=dict(score=_PIECE.get('score'), t0_s=t0))
    if not parts:
        return {}, np.zeros((int(seconds * SR), 2), np.float32)
    bed = np.sum(np.stack([np.asarray(p['audio'], np.float32) for p in parts.values()], axis=0), axis=0)
    return parts, bed.astype(np.float32)


def _register_env_parts(tr, parts, t0, span):
    """Hand the parts to the export registry, so stage 4 writes them beside the mix."""
    if not parts:
        return
    import env_parts
    env_parts.register(tr.get('name', 'environment'), parts, sr=SR, t0_s=t0, span_s=span,
                       env=str(tr.get('environment') or tr.get('instrument') or ''))


def _register_biome(tr, env_key, seed, t0, span):
    """A biome environment track tells the spatial module what rendered it, so a bus that places sources can render its emitters."""
    cfg = presets.find_environment(env_key)
    if isinstance(cfg, dict) and cfg.get('schema') == 'biome/1':
        from biome import spatial as biome_spatial
        biome_spatial.register(tr.get('name', 'environment'), cfg, seed, SR, t0, span, _PIECE.get('score'))


class _RoundRobin:
    """Which bank a repeated note takes.

    A SoundFont has no round-robin generator, so a bank that holds several recordings of one key lays them out as
    several *banks* behind one program (soundbank_build.py). This keeps, per pitch, the next variant in turn: a repeated
    note never takes the same recording twice in a row, and a re-strike closer together than `round_robin.min_gap_s`
    keeps the variant that is still sounding instead of changing it mid-ring.
    """

    def __init__(self, block):
        self.banks = [int(b) for b in block['banks']]
        self.min_gap = float(block.get('min_gap_s', 0.0))
        self.cycle = bool(block.get('avoid_immediate_repeat', True))
        self.turn, self.last_t, self.last = {}, {}, {}

    def pick(self, pitch, t):
        last = self.last.get(pitch)
        if last is not None and self.min_gap and t - self.last_t.get(pitch, -1e9) < self.min_gap:
            return last
        i = self.turn.get(pitch, 0)
        b = self.banks[i % len(self.banks)]
        self.turn[pitch] = (i + 1) % len(self.banks) if self.cycle else i
        self.last[pitch], self.last_t[pitch] = b, t
        return b


# A hybrid (model + SFZ, the layering the orchestral presets use) renders each layer as its
# own track. This switch renders every stem fresh instead of trusting the disk cache, for
# chasing a cache hit that hides a change.
_no_cache = bool(os.environ.get('MUSICGEN_NO_TRACK_CACHE'))


def _mic_treat(x, layer):
    """One microphone pass: its level, the time it sits later on the timeline, and its own band edges.

    A microphone set is a bank, so the pass is the same performance through that set's samples. What differs here is
    only what a mic position changes after the sample: its gain, its distance (samples of delay) and the band edges the
    preset declares (a close mic with its proximity, a room mic with its top end).
    """
    if x is None:
        return x
    x = np.asarray(x, dtype=np.float32)
    gain = float(layer.get('gain_db', 0.0))
    if gain:
        x = x * float(10.0 ** (gain / 20.0))
    delay = int(round(float(layer.get('delay_ms', 0.0)) * SR / 1000.0))
    if delay > 0:
        x = np.pad(x, ((delay, 0), (0, 0)))
    for key, kind in (('hpf_hz', 'hp'), ('lpf_hz', 'lp')):
        if layer.get(key):
            x = dsp.slope_filter(x, sr=SR, f=float(layer[key]), kind=kind)
    return x.astype(np.float32)


def _expr_layer_gain(ly, n, tm, global_dyn, track_dyn):
    """A hybrid layer's expression crossfade over its n-sample stem: the piece's and the part's expression
    (the same curves a model part reads) as 0-127, through the layer's `expr_range` / `expr_fade`."""
    g_pts, t_pts = curve_arrays(global_dyn), curve_arrays(track_dyn)
    t_grid = np.arange(0.0, n / SR + 0.01, 0.01)
    b = np.asarray(tm.beat(t_grid), dtype=float) * np.ones_like(t_grid)
    lvl = np.asarray(curve_at(g_pts, b) * (curve_at(t_pts, b) if t_pts is not None else 1.0), dtype=float) * np.ones_like(t_grid)
    x = np.interp(np.arange(n) / SR, t_grid, np.clip(lvl, 0.0, 1.0) * 127.0)
    return hybrid.expr_gain(ly, x).astype(np.float32)


def _hybrid_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead):
    """One stem for `hybrid:<name>`: the same part through each layer (a model, a SoundFont program), treated and summed.

    Every layer is an ordinary track (`hybrid.layer_track`), so it takes the whole normal path: its humanizer (same seed, so the layers move
    like one player), its bank or its model with the mic array. A layer that fails is an error, never a quiet drop."""
    p = hybrid.preset(tr.get('instrument'))
    bad = hybrid.problems(p)
    if bad:
        raise ValueError(f'hybrid "{hybrid.name_of(tr.get("instrument"))}": ' + '; '.join(bad))
    parts = []
    for ly in p['layers']:
        sub = hybrid.layer_track(tr, ly)
        if not sub['notes']:
            continue
        if key_lead is None and not _no_cache:
            y = _render_cached(sub, sub.get('name', ly['name']), tm, sfpath, global_dyn, cfg, seed, ts, swing)
        else:
            y = render_track(sub, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
        y = hybrid.treat(y, ly, SR)
        if ly.get('expr_range'):                     # an expression layer: fades in and out with the expression curve
            y = y * _expr_layer_gain(ly, len(y), tm, global_dyn, tr.get('dynamics'))[:, None]
        parts.append(y)
    _record(tr.get('name', 'hybrid'), hybrid=[ly['name'] for ly in p['layers']])
    return (hybrid.mix(parts, polarity_align=p.get('polarity_align') is not False, phase_align=bool(p.get('phase_align')), sr=SR)
            if parts else np.zeros((SR // 10, 2), np.float32))


def _prepare_editing(tr, tm):
    """The part as its engine plays it: its comp of its takes (comping.py), then its articulation map's names turned
    into what the engine plays (articulation_map.py). A part with neither is returned as it is, so it renders exactly
    as before. Key-switch notes stay only on an SFZ part, the one kind of engine that reads them."""
    if tr.get('_editing_prepared') or not (tr.get('articulation_map') or (tr.get('takes') and tr.get('comp_regions'))):
        return tr
    import articulation_map
    import comping
    if comping.plays_comp(tr):
        tr = dict(tr, notes=comping.compile_track(tr, tm))
    if tr.get('articulation_map'):
        tr = articulation_map.resolve(tr)
        if not _is_sfz_track(tr):
            tr['notes'] = articulation_map.drop_keyswitch_notes(tr['notes'])
    return dict(tr, _editing_prepared=True)


def render_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead=None):
    """Return stereo float32 stem for one track (list of notes -> audio).

    The sampler slot a sampled track borrows is returned here, in a `finally`, not only when its `Voice` happens to be
    collected: a track that raises after taking one keeps the Voice alive in its error path, so `__del__` may never
    run and a parallel stage would wait on that slot forever instead of reporting the failure.
    """
    try:
        tr = _prepare_editing(tr, tm)
        if hybrid.is_hybrid(tr.get('instrument')):
            return _apply_variety(tr, _apply_timbre(tr, _hybrid_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)), tm, seed)
        split = _register_split(tr)
        if split:
            blk, lo, hi = split
            base = {k: v for k, v in tr.items() if k not in ('register', 'timbre_dynamics', 'transient_variety')}
            hi_tr = dict(base, notes=hi, _register_split=True)
            y_hi = render_track(hi_tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
            mean_p = float(np.mean([float(n['p']) for n in hi]))
            y_hi = dsp.register_tone(y_hi, sr=SR, semitones=mean_p - float(blk.get('ref_pitch', blk.get('split_pitch', 72))),
                                     pivot_hz=float(blk.get('pivot_hz', 1500.0)),
                                     db_per_oct=float(blk.get('db_per_oct', 1.5)),
                                     max_db=float(blk.get('max_db', 6.0)))
            if lo:
                y_lo = render_track(dict(base, notes=lo, _register_split=True), tm, sfpath, global_dyn, cfg,
                                    seed, ts, swing, key_lead)
                n = max(len(y_hi), len(y_lo))
                out = np.zeros((n, y_hi.shape[1]), np.float32)
                out[:len(y_lo)] += y_lo
                out[:len(y_hi)] += y_hi
                x = out
            else:
                x = y_hi
            _record(tr.get('name', tr.get('instrument', 'track')), register=dict(above=int(len(hi)), below=int(len(lo))))
        else:
            vt = _velocity_timbre(tr)
            if vt:
                x = _render_velocity_layers(tr, vt, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
            else:
                x = _render_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
        x = _apply_timbre(tr, x)
        return _apply_variety(tr, x, tm, seed)
    finally:
        _return_slot()


VELOCITY_TIMBRE_KEYS = ('points', 'bands', 'order', 'zones', 'attack_ms')


def _velocity_timbre(tr):
    """The `velocity_timbre` block of a track or its instrument preset (None = off). Unknown keys are an error, and so
    is asking for it on a track that is not a plain SoundFont track: an SFZ library has its own velocity layers and a
    clone, effect, environment or voice has no velocity layer to emulate."""
    raw_inst = str(tr.get('instrument', 'piano'))
    inst_cfg = presets.find_instrument(raw_inst) or presets.find_instrument(_name(raw_inst))
    blk = tr.get('velocity_timbre') or (inst_cfg or {}).get('velocity_timbre')
    if not blk:
        return None
    name = tr.get('name', raw_inst)
    if raw_inst.startswith(('clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'sfx:', 'env:', 'sfz:', 'synth:', 'hybrid:')) or tr.get('sfz') or (inst_cfg or {}).get('sfz'):
        raise ValueError(f'track "{name}": velocity_timbre emulates a SoundFont\'s missing velocity layers; '
                         f'this track is not a plain SoundFont track')
    if not isinstance(blk, dict) or any(k not in VELOCITY_TIMBRE_KEYS for k in blk):
        raise ValueError(f'track "{name}": velocity_timbre takes only {", ".join(VELOCITY_TIMBRE_KEYS)} (got {blk!r})')
    pts = blk.get('points')
    if (not isinstance(pts, list) or len(pts) < 2 or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in pts)
            or any(not (0 <= float(p[0]) <= 127 and float(p[1]) > 0) for p in pts)
            or [float(p[0]) for p in pts] != sorted(float(p[0]) for p in pts)):
        raise ValueError(f'track "{name}": velocity_timbre.points is a list of [velocity 0-127, low-pass Hz] pairs, '
                         f'two or more, in rising velocity order (got {pts!r})')
    if int(blk.get('bands', 4)) < 2:
        raise ValueError(f'track "{name}": velocity_timbre.bands must be 2 or more')
    if 'zones' in blk and not (2 <= int(blk['zones']) <= 16):
        raise ValueError(f'track "{name}": velocity_timbre.zones is the number of fixed velocity zones, 2 to 16 (got {blk["zones"]!r})')
    att = blk.get('attack_ms')
    if att is not None and (not isinstance(att, list) or len(att) < 2 or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in att)
                            or any(not (0 <= float(p[0]) <= 127 and 0.0 <= float(p[1]) <= 120.0) for p in att)
                            or [float(p[0]) for p in att] != sorted(float(p[0]) for p in att)):
        raise ValueError(f'track "{name}": velocity_timbre.attack_ms is a list of [velocity 0-127, onset ramp 0-120 ms] pairs, two or more, '
                         f'in rising velocity order (got {att!r})')
    return blk


def _render_velocity_layers(tr, vt, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead):
    """A SoundFont has one sample per key, so velocity moves level and nothing else: the SF2 default velocity-to-cutoff
    modulator (a soft note is darker) is not applied by TinySoundFont. This plays the track's notes in `bands` groups
    by written velocity, one render per group, and low-passes each group at the cutoff the preset's `points` give for
    that group's mean velocity (log-frequency interpolation between points), then sums them: a soft note is warmer and a
    hard one open, per note, from numbers in the preset. A note's neighbours in another band are invisible to the
    humanizer, so overlap-based articulation (a slur across two bands) is not shared between layers."""
    notes = list(tr.get('notes') or [])
    if not notes:
        return _render_track({k: v for k, v in tr.items() if k != 'velocity_timbre'}, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
    vels = np.array([float(n.get('v', 80)) for n in notes])
    unit = 127.0 if vels.max() <= 1.0 else 1.0           # a score writes velocity 0-1 or 1-127; the preset's points are 0-127 (a 0-1 part was read as velocity 1: always the darkest cutoff)
    if vt.get('zones'):
        # fixed velocity zones, as an SFZ library lays out its layers (lovel/hivel): a note's layer depends on its own velocity only,
        # never on how the rest of the part is written, and a dense set of zones steps the cutoff by about a semitone or two, so no
        # crossfade is needed (the Renoise forum remark that dense layers are similar enough not to be abrupt; see the research note)
        nz = int(vt['zones'])
        v127 = np.clip(vels * unit, 1.0, 127.0)
        idx = np.minimum(((v127 - 1.0) / 127.0 * nz).astype(int), nz - 1)
    else:
        nb = int(vt.get('bands', 4))
        edges = np.quantile(vels, np.linspace(0.0, 1.0, nb + 1)[1:-1]) if len(set(vels)) > 1 else []
        idx = np.searchsorted(np.asarray(edges), vels, side='right') if len(edges) else np.zeros(len(vels), int)
    pts = vt['points']
    xs, fs = np.array([float(p[0]) for p in pts]), np.log([float(p[1]) for p in pts])
    layers, info = [], []
    for b in sorted(set(idx.tolist())):
        sub = [n for n, i in zip(notes, idx) if i == b]
        mv = float(np.mean([float(n.get('v', 80)) for n in sub])) * unit
        lp = float(np.exp(np.interp(mv, xs, fs)))
        t2 = {k: v for k, v in tr.items() if k != 'velocity_timbre'}
        t2['notes'] = sub
        att_ms = None
        if vt.get('attack_ms'):
            # a soft note begins more slowly (SFZ `ampeg_vel2attack`: attack time = attack + vel2attack * velocity / 127, a rise over the
            # velocity range); the ramp is the onset fade the renderer already has, forced on for a sustained part
            ap = vt['attack_ms']
            att_ms = float(np.interp(mv, [float(p[0]) for p in ap], [float(p[1]) for p in ap]))
            t2['onset_fade_ms'] = att_ms
            t2['onset_fade_all'] = True
        x = _render_track(t2, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead)
        x = dsp.slope_filter(x, sr=SR, f=lp, kind='lp', order=int(vt.get('order', 2)))
        layers.append(x)
        info.append(dict(band=b, notes=len(sub), mean_vel=round(mv, 1), lowpass_hz=round(lp),
                         **({} if att_ms is None else dict(attack_ms=round(att_ms, 1)))))
    _record(tr.get('name', 'track'), velocity_layers=info)
    n = max(len(x) for x in layers)
    out = np.zeros((n, layers[0].shape[1] if layers[0].ndim > 1 else 1), np.float32)
    for x in layers:
        x2 = x if x.ndim > 1 else x[:, None]
        out[:len(x2)] += x2
    return out


def _swing_unit(tr, notes, swing):
    """The subdivision swing applies to: a track's own `swing_unit`, else 16ths when the score is swung and the line
    plays off-16th onsets, else 8ths. One function, so the humanizer call in every render path and in the coupling
    pre-pass swings on the same grid."""
    return tr.get('swing_unit', 0.25 if tr.get('swing_16th') or (
        swing > 0.5 and any(abs(n['t'] * 4 - round(n['t'] * 4)) < 1e-4 and abs(n['t'] * 2 - round(n['t'] * 2)) > 1e-4
                            for n in notes)) else 0.5)


def _render_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead=None, mic=None, perf=None):
    raw_inst = str(tr.get('instrument', 'piano'))
    ts, _mplan = _meter_for_track(tr, ts)
    if raw_inst.startswith('synth:'):                      # physically modelled instrument (instrument_synth.py)
        import instrument_synth as isyn
        p = isyn.preset(raw_inst)
        name = tr.get('name', p['name'])
        role = tr.get('role', 'melody')
        snotes = [dict(n) for n in tr.get('notes', [])]
        if tr.get('note_fx'):
            import note_fx
            snotes = note_fx.apply(snotes, tr['note_fx'], seed=seed)
        _hcfg, _hsrc = _humanize_cfg_for(tr, p, cfg)
        ev = hz.humanize_track(snotes, tm, _hcfg, role=role,
                               seed=seed, ts=tuple(ts), swing=swing, swing_unit=_swing_unit(tr, snotes, swing),
                               strum_dir=tr.get('strum', 'alt'), part=name, meter_plan=_mplan,
                               articulation=(tr.get('articulation') or p.get('articulation')))
        _record(name, **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc)
        # the same declaration the bank path reads, resolved for a model: takes of the strike and joined notes, and
        # what this model cannot do at all (a recorded key-off, microphone positions) said rather than faked
        perf = bank_performance.for_model(tr, p)
        _g_pts, _t_pts = curve_arrays(global_dyn), curve_arrays(tr.get('dynamics'))

        def _synth_dyn(t_sec):
            b = tm.beat(t_sec)
            b = float(b) if np.ndim(b) == 0 else b
            return curve_at(_g_pts, b) * (curve_at(_t_pts, b) if _t_pts is not None else 1.0)

        if tr.get('_inst_lanes'):                    # instrument settings moving over the piece: each note reads them at its start
            import automation as _auto
            for e in ev:
                b = float(tm.beat(float(e['t'])))
                e['inst'] = {k[len('inst.'):]: float(_auto.curve(v, np.asarray([b]))[0]) for k, v in tr['_inst_lanes'].items()}
        return isyn.render_events(p, ev, sr=SR, pan=float(tr.get('pan', 0.0)), performance=perf, dyn_level=_synth_dyn)
    if raw_inst.startswith(('vst3:', 'clap:')):            # a VST3 (DawDreamer) or CLAP (Rust clack-host) instrument
        import vst3_host, clap_host
        host_mod = vst3_host if raw_inst.startswith('vst3:') else clap_host
        pnotes = [dict(n) for n in tr.get('notes', [])]
        _hcfg, _hsrc = _humanize_cfg_for(tr, None, cfg)
        ev = hz.humanize_track(pnotes, tm, _hcfg, role=tr.get('role', 'melody'),
                               seed=seed, ts=tuple(ts), swing=swing, swing_unit=_swing_unit(tr, pnotes, swing),
                               strum_dir=tr.get('strum', 'alt'), part=tr.get('name', raw_inst), meter_plan=_mplan)
        import plugin_fetch
        _record(tr.get('name', raw_inst), **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc,
                plugin=plugin_fetch.describe(raw_inst.split(':', 1)[1]))
        return host_mod.render_events(tr, ev, SR)
    if raw_inst.startswith('clone:'):                      # user-cloned instrument (clone_instrument.py)
        import clone_instrument as ci
        path = raw_inst.split(':', 1)[1]
        if not os.path.isabs(path) and not os.path.exists(path):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', path)
        inst_obj = ci.load_instrument(path)
        role = tr.get('role', 'melody')
        cnotes = [dict(n) for n in tr.get('notes', [])]
        _hcfg, _hsrc = _humanize_cfg_for(tr, None, cfg)
        ev = hz.humanize_track(cnotes, tm, _hcfg, role=role,
                               seed=seed, ts=tuple(ts), swing=swing, swing_unit=_swing_unit(tr, cnotes, swing),
                               strum_dir=tr.get('strum', 'alt'), part=tr.get('name', 'clone'), meter_plan=_mplan)
        _record(tr.get('name', 'clone'), **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc)
        return ci.render_events(inst_obj, ev)
    if raw_inst.startswith('voice:'):                      # a recorded voice: its clips, its voice preset's chain and level
        from voice_engine import render as voice_render
        return voice_render.render(tr, tm, SR)
    if raw_inst.startswith('audio:'):                      # a recorded file the user brought (audio_clip.py); each note = one clip
        import audio_clip
        return audio_clip.render(tr, tm, SR)
    if raw_inst.startswith('sfx:'):                        # procedural effect from sfx.py; each note = one hit
        import sfx
        name = raw_inst.split(':', 1)[1]
        out = np.zeros((int(tm.sec(tm.total_beats) * SR) + SR, 2), np.float32)
        hits = []                                          # each hit is also a stem of its own (env_parts: stems/components/)
        for i, n in enumerate(tr.get('notes', [])):
            t0, t1 = tm.sec(n['t']), tm.sec(n['t'] + n.get('d', 1.0))
            x, _, _ = sfx.make(name, max(0.1, t1 - t0), SR, seed + i, **n.get('kw', {}))
            amp = float(n.get('v', 0.8))
            x = (x * (amp / 127.0 if amp > 1.0 else amp)).astype(np.float32)     # v: 0..1 gain, or a MIDI velocity
            i0 = int(t0 * SR)
            seg = x[:max(0, len(out) - i0)]
            out[i0:i0 + len(seg)] += seg[:, None]
            hits.append(dict(name=f'hit{i + 1:02d}', audio=seg, offset_s=i0 / float(SR), placed=False, kind='sfx_hit',
                             note_index=i, sfx=name, label=str(n.get('label') or '')))
        if hits:
            import env_parts
            env_parts.register(tr.get('name', name), hits, sr=SR, env=f'sfx:{name}')
        _record(tr.get('name', name), sfx=name, hits=len(tr.get('notes', [])))
        return out
    sfz_tried = False
    if raw_inst.startswith('sfz:'):                        # a track played by an SFZ library (sfz_render.py)
        out = _sfz_track(tr, tm, cfg, seed, ts, swing, global_dyn, raw_inst, None)
        if out is not None:
            return out
        sfz_tried = True
        raw_inst = 'piano'                                 # fallback "gm" was set and the library is missing: reported by _sfz_track
    inst = _name(raw_inst)
    inst_cfg = presets.find_instrument(raw_inst) or presets.find_instrument(inst)
    vocal_cfg = presets.find_vocal(raw_inst) or presets.find_vocal(inst)
    if not sfz_tried and (tr.get('sfz') or (inst_cfg and inst_cfg.get('sfz'))):
        out = _sfz_track(tr, tm, cfg, seed, ts, swing, global_dyn, raw_inst, inst_cfg)
        if out is not None:
            return out
        base_gm = (inst_cfg or {}).get('gm') or (inst_cfg or {}).get('instrument')
        inst_cfg = dict(inst_cfg or {}, gm=base_gm or ('violin' if tr.get('role') in ('melody', 'counter') else 'piano'))
        inst_cfg.pop('sfz', None)

    env_name = tr.get('environment') or (inst_cfg and inst_cfg.get('environment'))
    if raw_inst.startswith('env:') or tr.get('role') == 'environment' or env_name:
        import environment
        env_key = env_name or (raw_inst.split(':', 1)[1] if raw_inst.startswith('env:') else inst)
        dur_s = float(tm.sec(tm.total_beats))
        notes = tr.get('notes') or []
        if notes and not tr.get('full_length'):
            # the notes say when the place is audible: render only that span, fade it in and out, leave the rest silent
            t0 = float(tm.sec(min(n['t'] for n in notes)))
            t1 = min(dur_s, float(tm.sec(max(n['t'] + n.get('d', 1.0) for n in notes))))
            span = max(1.0, t1 - t0)
            # +0.1 s of ambience past the end: the notes say when the place is audible, and a bed that stops on the last
            # written sample leaves its final ~70-100 ms below the stem's own -60 dB line, which reads as a truncated stem
            # (stem.edge). The tail is trimmed by the timeline slice below when it runs past the piece.
            parts, seg = _env_bed_and_parts(env_key, span + 0.1, seed, t0)
            # 20 ms, not 2 s: the stem gate measures a stem's audible span against its written notes, and any fade long
            # enough to shape the entrance put the last ~90-190 ms of every bed 60 dB under the stem's own peak, which
            # reads as a truncated stem. A 20 ms ramp is still click-free, and the bed's own preset shapes the sound.
            fade = int(min(0.02, span / 4.0) * SR)
            if fade > 1:
                ramp = np.sin(np.linspace(0.0, np.pi / 2.0, fade)) ** 2
                seg[:fade] *= ramp[:, None]
                seg[-fade:] *= ramp[::-1][:, None]
                for _p in parts.values():                  # the parts keep the bed's own entrance and exit
                    y = _p['audio']
                    if len(y) >= fade:
                        y[:fade] *= ramp[:, None]
                        y[-fade:] *= ramp[::-1][:, None]
            out = np.zeros((int(dur_s * SR), 2), np.float32)
            i0 = int(t0 * SR)
            out[i0:i0 + len(seg)] = seg[:max(0, len(out) - i0)]
            _register_env_parts(tr, parts, t0, span)
            _record(tr.get('name', 'environment'), dur_s=round(span, 2), start_s=round(t0, 2), env=str(env_key))
            _register_biome(tr, env_key, seed, t0, span + 0.1)
            return out
        parts, bed = _env_bed_and_parts(env_key, dur_s, seed, 0.0)
        _register_env_parts(tr, parts, 0.0, dur_s)
        _record(tr.get('name', 'environment'), dur_s=round(dur_s, 2), env=str(env_key))
        _register_biome(tr, env_key, seed, 0.0, dur_s)
        return bed

    if tr.get('synthesis') == 'formant' or (inst_cfg and inst_cfg.get('synthesis') == 'formant') or vocal_cfg or inst in vocals.INSTRUMENTS:
        vnotes = [dict(n, p=cli_util.midi_int(n['p'], f"track {tr.get('name')}: ")) for n in tr.get('notes', [])]
        _hcfg, _hsrc = _humanize_cfg_for(tr, inst_cfg, cfg)
        ev = hz.humanize_track(vnotes, tm, _hcfg,
                               role=tr.get('role', 'melody'), seed=seed, ts=tuple(ts), swing=swing,
                               swing_unit=_swing_unit(tr, vnotes, swing), strum_dir=tr.get('strum', 'alt'),
                               part=tr.get('name', inst), meter_plan=_mplan)
        _record(tr.get('name', inst), **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc)
        merged_vocal = {}
        if vocal_cfg:
            merged_vocal.update(vocal_cfg)
        if inst_cfg and 'vocal' in inst_cfg:
            merged_vocal.update(inst_cfg['vocal'])
        for k in ('voices', 'vowel', 'formants', 'bandwidths', 'attack', 'release', 'breath', 'vib_cents', 'vib_hz', 'vib_delay',
                  'style', 'spread_cents', 'pan_width', 'formant_scale', 'expression', 'expression_intensity', 'hum'):
            if k in tr:
                merged_vocal[k] = tr[k]
        if isinstance(tr.get('vocal'), dict):          # a track's own `vocal` block: any key or section of the vocal config
            merged_vocal.update(tr['vocal'])
        if isinstance(tr.get('spatial'), dict):         # the mixer places this stem in 3D: its own head cues would
            own = (tr.get('vocal') or {}).get('ensemble') if isinstance(tr.get('vocal'), dict) else None
            ens = dict(merged_vocal.get('ensemble') or {})   # be heard twice, so the singers keep only their pan
            for k in ('itd_ms', 'head_shadow_db'):
                if not (isinstance(own, dict) and k in own):
                    ens[k] = 0.0
            merged_vocal['ensemble'] = ens
        ph = dict(merged_vocal.get('phrasing') or {})   # copy: never mutate a preset that is shared between tracks
        if not ph.get('tempo_bpm'):                     # the score's tempo is the grid the singer phrases against
            bpm = np.atleast_1d(getattr(tm, 'base_bpm', 0.0)).ravel()
            ph['tempo_bpm'] = float(bpm[0]) if len(bpm) else 0.0
        if not ph.get('beats_per_bar'):
            ph['beats_per_bar'] = int(ts[0] if ts else 4)
        ph.setdefault('role', str(tr.get('role', 'melody')))
        merged_vocal['phrasing'] = ph
        stem, _vinfo = vocals.render_choir(ev, sr=SR, voices=int(merged_vocal.get('voices', tr.get('voices', 5))),
                                           vowel=merged_vocal.get('vowel', tr.get('vowel', 'a')), seed=seed,
                                           formant_scale=float(merged_vocal.get('formant_scale', tr.get('formant_scale', 1.0))),
                                           hum=(inst == 'hum_formant' or merged_vocal.get('hum', False)), config=merged_vocal,
                                           return_stems=True)
        _record(tr.get('name', inst), vocal=dict(_vinfo['report']))   # the gate's vocal.* rows read this
        return stem

    # the GM sound a preset is built on, then where this bank keeps it (its `program_map`); one call, shared with the
    # preflight, so the gate asks a bank's layout about the programme the render will use
    bank, preset, is_drum = sb.resolve_track(tr, inst_cfg)
    # what the bank offers beyond one sample per key: its round-robin variants, its key-off set, its legato transitions
    # and its microphone sets. Every number is a preset (references/data/presets/performance/performance.json, overridden per
    # project); what the bank actually holds is read from the .features.json written beside it.
    if perf is None:
        perf = bank_performance.for_track(tr, inst_cfg, sfpath, preset)
    if mic is None and perf.get('mics'):
        # one pass per microphone set, summed: the samples of each mic are its own bank, so a pass is a bank select.
        # The humanisation is seeded from the track alone, so every pass plays the identical performance.
        parts = [_mic_treat(_render_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing, key_lead,
                                          mic=layer, perf=perf), layer)
                 for layer in perf['mics']['layers']]
        n = max(len(p) for p in parts)
        out = np.zeros((n, parts[0].shape[1] if parts[0].ndim > 1 else 1), np.float32)
        for part in parts:
            part = part if part.ndim > 1 else part[:, None]
            out[:len(part)] += part
        _record(tr.get('name', inst), mics=[layer['name'] for layer in perf['mics']['layers']])
        return out
    if mic is not None and mic.get('bank') is not None:
        bank = int(mic['bank'])
    role = tr.get('role', 'drum' if is_drum else 'chord')
    rng = np.random.default_rng(seed)
    notes = []
    for n in tr.get('notes', []):
        n = dict(n)
        n['p'] = _drum_key(n['p']) if is_drum else cli_util.midi_int(n['p'], f"track {tr.get('name')}: ")
        notes.append(n)
    notes = _expand_ensemble(tr, notes, tm, role, seed, inst_cfg)
    swing_u = _swing_unit(tr, notes, swing)
    _hcfg, _hsrc = _humanize_cfg_for(tr, inst_cfg, cfg)
    ev = hz.humanize_track(notes, tm, _hcfg, role=role, seed=seed, ts=tuple(ts), swing=swing, swing_unit=swing_u,
                           detune_cents=tr.get('detune_cents', 0.0), strum_dir=tr.get('strum', 'alt'), instrument=inst,
                           articulation=(tr.get('articulation') or (inst_cfg or {}).get('articulation')),
                           bpm=float(np.atleast_1d(getattr(tm, 'base_bpm', 96.0)).ravel()[0]),
                           part=tr.get('name', inst), meter_plan=_mplan)
    _record(tr.get('name', inst), **hz.event_stats(ev, tm, _hcfg), humanize_source=_hsrc)
    vox = Voice(sfpath, SR, _oversample())
    track_dyn = tr.get('dynamics')
    detune = float(tr.get('detune_cents', 0.0))

    _g_pts, _t_pts = curve_arrays(global_dyn), curve_arrays(track_dyn)      # built once, not per call

    def dyn_level(t_sec):
        b = tm.beat(t_sec)                                   # a time or an array of times
        b = float(b) if np.ndim(b) == 0 else b
        return curve_at(_g_pts, b) * (curve_at(_t_pts, b) if _t_pts is not None else 1.0)

    if is_drum:
        vox.program(9, bank, preset, drums=True)
        # no drum ever repeats one identical PCM sample: accents move, rapid strokes alternate sample or level,
        # and layered handclaps get a second (softer) pair of hands
        hand = any(k in str(tr.get('name', '')).lower() for k in HAND_PERC_WORDS)
        jrng = np.random.default_rng(seed + 7)
        last_t = {}
        # A drum note is released 120 ms in. When the next hit of the same pitch lands sooner than that - a humanized
        # 16th at 112 bpm can close by 20 ms - the release cut the *new* hit instead of the old one, and that hit went
        # silent, which the stem gate read as a dropout hole at a hit that had no audio. The melodic path already clamps
        # its note-offs to just before the next onset of the same pitch; the drum path now does the same, so a release
        # never outlives the note it belongs to.
        rel, _nxt = [], {}
        for e in reversed(ev):
            t = e['t'] + 0.12
            if e['p'] in _nxt:
                t = max(e['t'] + 0.005, min(t, _nxt[e['p']] - 0.004))
            rel.append(t)
            _nxt[e['p']] = e['t']
        rel.reverse()
        calls, rels = {}, {}
        for i, e in enumerate(ev):
            lvl = dyn_level(e['t'])
            v = e['v'] * (0.72 + 0.28 * lvl)
            p = e['p']
            dt = e['t'] - last_t.get(p, -9.0)
            rapid = dt < (0.4 if p in SINGLE_HIT else 0.35)
            if rapid:
                v *= 1 + jrng.normal(0, 0.05)                      # same sample, never the same level
            if hand:
                v *= 1 + jrng.normal(0, 0.07)                      # accent variation (vel_sigma ~9)
            alt = ALT_KEY.get(p)
            if alt and rapid and jrng.random() < alt[1]:
                p = alt[0]                                         # the family's next sample (round robin)
            if p == 39 and e['v'] > 90 and jrng.random() < 0.35:    # a clap is several pairs of hands, not one sample
                off = jrng.uniform(-0.008, 0.008)
                t_on, t_off = max(0.0, e['t'] + off), max(0.0, e['t'] + off) + 0.1
                calls.setdefault(37, []).append((t_on, 'on', 37, int(np.clip(v * 0.28, 1, 127))))
                calls.setdefault(37, []).append((t_off, 'off', 37, 0))
                rels.setdefault(37, []).append(t_off)
            last_t[e['p']] = e['t']
            if hand and jrng.random() < 0.25 and e['v'] / 127.0 > 0.5 and e['t'] > 0.04:   # 32nd-note flam: soft hit 25 ms before
                calls.setdefault(p, []).append((e['t'] - 0.025, 'on', p, int(np.clip(v * 0.3, 1, 127))))
                calls.setdefault(p, []).append((e['t'] - 0.013, 'off', p, 0))
                rels.setdefault(p, []).append(e['t'] - 0.013)
            calls.setdefault(p, []).append((e['t'], 'on', p, int(np.clip(round(v), 1, 127))))
            # The synth is told to release the hit at `rel` as well as the stem being faded there: without a note-off every hit keeps its voice,
            # and a part of a few hundred hits (a kick in a long cue) runs out of voices and goes silent from some point on, with no error.
            calls.setdefault(p, []).append((rel[i], 'off', p, 0))
            rels.setdefault(p, []).append(rel[i])
        # One buffer per pitch, each ramped and released on its own, then summed. A drum sample starts at full level,
        # so its first sample is a step; the ramp removes it. On a shared buffer that ramp cannot work: it multiplies
        # every pitch's ring at that instant, which either cuts the other parts (a ramp from zero) or leaves the step
        # standing (a ramp from the ring's level). Measured on this kit: both shared-buffer ramps read worse on the
        # master's click row than no ramp at all (23 and 3 events), because three hits land within 1.5 ms there.
        # Per pitch, the ring at an onset is the same pitch's own, and the release below ends it 4 ms earlier.
        by_pitch, default_ms, skip_sounding = _onset_ramps(inst_cfg, tr)
        vox._release()          # the shared buffer is not used from here: give its synth slot back before borrowing more
        hit = None
        for p, evs in calls.items():
            pv = Voice(sfpath, SR, _oversample())
            pv.program(9, bank, preset, drums=True)
            for t, kind, pp, vv in evs:
                pv.add(t, kind, 9, pp, vv)
            part = pv.render(tail=2.5)
            ms = float(by_pitch.get(str(p), by_pitch.get(p, default_ms)) or 0.0)
            if ms > 0:
                part = dsp.soften_onsets(part, sr=SR, times=[t for t, kind, _pp, _vv in evs if kind == 'on'],
                                         ms=ms, skip_sounding=skip_sounding)
            # every drum note is released while the sample is still ringing: a hard cut there is a click. The release
            # is 120 ms in, or just before the next hit of the same pitch when that lands sooner (`rel`).
            part = dsp.fade_out_at(part, sr=SR, times=rels.get(p, ()), ms=4.0)
            if hit is None:
                hit = part
            else:
                n = max(len(hit), len(part))
                if len(hit) < n:
                    hit = np.pad(hit, ((0, n - len(hit)), (0, 0)))
                elif len(part) < n:
                    part = np.pad(part, ((0, n - len(part)), (0, 0)))
                hit = hit + part
        import treatment
        return treatment.apply(hit, role=role, inst_cfg=inst_cfg, tr=tr, events=ev, sr=SR, seed=seed,
                               velocity=_mean_vel(ev), layers='one', name=tr.get('name'))

    # note-off times: let a plucked body ring past the written note-off, but never into a re-strike of the same pitch
    # (a note-off on a shared channel cuts every sounding instance of that pitch, including the new one).
    offs = np.array([e['t'] + e['dur'] for e in ev], dtype=float)
    nxt = {}
    for i in range(len(ev) - 1, -1, -1):
        e = ev[i]
        off = e['t'] + e['dur']
        if inst in PLUCK and e.get('art') != 'staccato':
            off = max(off, e['t'] + PLUCK_TAIL_S)
        if e['p'] in nxt:
            off = min(off, max(e['t'] + 0.02, nxt[e['p']] - 0.005))
        offs[i] = off
        nxt[e['p']] = e['t']

    # Where a note is joined onto the one before it on a transition sample, and the two MIDI corridors that carry the
    # key-off and legato passes. Declared in the performance preset; nothing happens without the bank's own samples.
    leg = perf.get('legato')
    rel = perf.get('release')
    joints = {}
    if leg and leg.get('channels'):
        for j in range(1, len(ev)):
            if ev[j].get('art') not in leg['articulations'] or ev[j]['t'] - offs[j - 1] > leg['window_s']:
                continue
            iv = int(ev[j]['p']) - int(ev[j - 1]['p'])
            if iv and abs(iv) <= leg['max_interval']:
                joints[j] = iv
    rr = _RoundRobin(perf['round_robin']) if perf.get('round_robin') else None
    sent_bank = {}
    leg_turn, rel_turn = [0], [0]

    per_note = tr.get('per_note_channels')
    if per_note is None and inst_cfg:
        per_note = inst_cfg.get('sustained') or inst_cfg.get('per_note_channels')
    if per_note is None:
        per_note = inst in SUSTAINED or any('c' in e or 'gl' in e for e in ev)
        # a pad on one channel per note gets a different random detune on every note: that beats like a chorus gone wrong.
        # A chord keeps per_note: it is the only way its notes get an attack envelope instead of a flat body.
        if per_note and tr.get('role') == 'pad' and not any('c' in e or 'gl' in e for e in ev):
            per_note = False

    vib = tr.get('vibrato')
    if vib is None and inst_cfg and 'vibrato' in inst_cfg:
        vib = inst_cfg['vibrato']
    if vib is None:
        d = VIBRATO_DEFAULT.get(inst)
        vib = dict(depth_cents=d[0], rate_hz=d[1], delay_ms=d[2] * 1000) if d else dict(depth_cents=0)

    vib_model = str(vib.get('model', 'lfo'))
    if vib_model not in VIBRATO_MODELS:
        raise ValueError(f'track "{tr.get("name", inst)}": vibrato.model "{vib_model}" is not one of '
                         f'{", ".join(VIBRATO_MODELS)}')

    expr_kind = tr.get('expression')
    if expr_kind is None and inst_cfg and 'expression' in inst_cfg:
        expr_kind = inst_cfg['expression']
    if expr_kind is None:
        expr_kind = 'bow' if inst in BOWED else ('flat' if inst in _world.PLUCKED else ('breath' if per_note else 'flat'))
    step = 0.006
    _bloom = (families.effective(inst_cfg, tr) or {}).get('bloom') or {}
    bloom_ramp_s = float(_bloom.get('ramp_s', 0.35))        # no declared family or bloom: the ramp it always had
    bloom_start = float(_bloom.get('start_depth', 0.0))

    if per_note:
        strike = strike_response.resolve(tr, inst_cfg, role, expr_kind, tr.get('name', inst))
        vox_list = [vox]
        pool = [(0, c) for c in range(16) if c != 9]
        free_at = {sc: -1.0 for sc in pool}
        busy_until = {sc: -1.0 for sc in pool}
        open_p = {}                              # the pitch each (voice, channel) is currently sounding
        sent_bank_v = {}
        for j, e in enumerate(ev):
            sc = min(pool, key=lambda k: (free_at[k] > e['t'] - 0.5, free_at[k]))
            if busy_until[sc] > e['t'] and len(vox_list) < 4:
                nv_idx = len(vox_list)
                nv = Voice(sfpath, SR, _oversample())
                vox_list.append(nv)
                new_chs = [(nv_idx, c) for c in range(16) if c != 9]
                pool.extend(new_chs)
                for nsc in new_chs:
                    free_at[nsc] = -1.0
                    busy_until[nsc] = -1.0
                sc = new_chs[0]
            v_idx, ch = sc
            tvox = vox_list[v_idx]
            if busy_until[sc] > e['t']:
                _count('collisions')
                if open_p.get(sc):
                    tvox.add(max(0.0, e['t'] - 0.002), 'off', ch, open_p[sc])
                    open_p[sc] = None
            if ch not in tvox.prog:
                tvox.program(ch, bank, preset)
                for num, val in ((101, 0), (100, 0), (6, BEND_SEMIS), (38, 0)):      # RPN 0: pitch-bend range
                    tvox.add(0.0, 'cc', ch, num, val)
            use_bank = rr.pick(e['p'], e['t']) if rr else bank
            if sent_bank_v.get(sc, bank) != use_bank:      # a variant is a bank select, ordered before the note-on
                tvox.add(max(0.0, e['t'] - 0.002), 'prog', ch, use_bank, preset)
                sent_bank_v[sc] = use_bank
            joint = joints.get(j)
            t_on = e['t']
            if joint:
                # the transition sample carries the attack, so the sustain joins under it: a section that slurs does
                # not re-attack every note
                t_on = e['t'] + leg['sustain_delay_ms'] / 1000.0
                lc = leg['channels'][leg_turn[0] % len(leg['channels'])]
                leg_turn[0] += 1
                key = leg['base_key'] + joint
                vox.add(max(0.0, e['t'] - 0.002), 'prog', lc, leg['bank'], preset)
                vox.add(e['t'], 'on', lc, key, e['v'])
                vox.add(e['t'] + leg['hold_ms'] / 1000.0, 'off', lc, key)
            dur = max(0.02, float(offs[j] - t_on))
            busy_until[sc] = offs[j]
            free_at[sc] = offs[j] + 0.8
            n_steps = max(2, int(dur / step) + 1)
            ts_ = t_on + np.arange(n_steps) * step
            g = _expr_curve(expr_kind, n_steps, dur, rng)
            if inst in BOWED:                      # a bow change is audible: alternate strokes and dip the first 50 ms
                if j % 2:
                    fade = np.clip(1.0 - np.arange(n_steps) * step / 0.05, 0.0, 1.0)
                    g = g * (1.0 - 0.06 * fade)
            lv = np.asarray(dyn_level(ts_), dtype=float) * g
            if joint:
                xf = max(1e-3, leg['crossfade_ms'] / 1000.0)
                start = leg['start_cc'] / 127.0
                lv = lv * (start + (1.0 - start) * np.clip((ts_ - t_on) / xf, 0.0, 1.0))
            # initial state BEFORE the note-on, so it starts at the right level and pitch
            micro_spread = 0.8 if role in ('chord', 'pad') else 3.0     # a chord's notes must not beat against each other
            micro = rng.normal(0, micro_spread) + detune + e.get('c', 0.0)
            glide = e.get('gl', 0.0)
            gs = e.get('gs', GLIDE_S)                # meend glide length (per note), default GLIDE_S
            if inst in BOWED:                        # bowed strings: glides stay within 2 semitones, 0.08-0.15 s (no siren)
                glide = float(np.clip(glide, -200, 200))
                gs = float(np.clip(gs, 0.08, 0.15))
            depth = vib.get('depth_cents', 0) * (0.8 + 0.4 * rng.random())
            if role in ('chord', 'pad'):
                depth = 0.0     # each note would get its own LFO phase: that is the chorus beating, not the detune
            rate = vib.get('rate_hz', 5.5) * (1 + rng.normal(0, 0.04))
            delay = e.get('vd', vib.get('delay_ms', 250) / 1000.0)     # nyasa notes: vibrato waits longer
            phase = rng.random() * 6.283
            vph = vdep = None
            if vib_model == 'ou' and depth > 0:    # rate and depth wander around their mean; the phase stays continuous
                tau = float(vib.get('tau_s', 0.35))
                r_t = rate * (1.0 + _ou(rng, n_steps, step, tau, float(vib.get('rate_sigma', 0.06))))
                vph = phase + 2 * np.pi * np.cumsum(r_t) * step
                vdep = 1.0 + _ou(rng, n_steps, step, tau, float(vib.get('depth_sigma', 0.15)))
            # human perturbation, not a clean LFO: healthy sustained phonation sits near 0.5 % jitter and 3-5 %
            # shimmer (acoustic-voice literature), and a perfectly periodic vibrato is the synth tell
            jitter_cents = float(vib.get('jitter_cents', 0.0))
            shimmer = float(vib.get('shimmer', 0.0))
            t0 = max(0.0, t_on - 0.001)
            # a hard strike: a brief pitch rise (string tension) and an open brightness controller (CC74)
            droop_amp = strike_response.droop_amplitude(strike, e['v']) if strike['droop'] else 0.0
            droop_tau = float(strike['droop']['tau_s']) if strike['droop'] else 1.0
            last_cc, last_b = lvl2cc(lv[0]), bend_value(micro + glide + droop_amp)
            tvox.add(t0, 'cc', ch, 11, last_cc)
            tvox.add(t0, 'bend', ch, last_b)
            cc74_on = strike['cc74'] is not None
            if cc74_on:
                cc74_0 = strike_response.cc74_start(strike, e['v'])
                k_peak = int(np.argmax(lv))
                last_74 = cc74_0
                tvox.add(t0, 'cc', ch, int(strike['cc74']['cc']), last_74)
            tvox.add(t_on, 'on', ch, e['p'], e['v'])
            open_p[sc] = e['p']
            for k in range(1, n_steps):
                t = ts_[k]
                if t >= offs[j]:
                    break
                cc = lvl2cc(lv[k] * (1.0 + shimmer * np.sin(2 * np.pi * 0.7 * (t - e['t']) + phase * 1.3))
                            if shimmer else lv[k])
                if cc != last_cc:                 # only changes are sent: a fine step costs nothing on a steady note
                    tvox.add(t, 'cc', ch, 11, cc)
                    last_cc = cc
                if cc74_on:
                    c74 = cc74_0 if k <= k_peak else strike_response.cc74_value(strike, cc74_0, lv[k], lv[k_peak])
                    if c74 != last_74:
                        tvox.add(t, 'cc', ch, int(strike['cc74']['cc']), c74)
                        last_74 = c74
                age = t - e['t']
                droop = droop_amp * float(np.exp(-(t - t_on) / droop_tau)) if droop_amp else 0.0
                slide = glide * (1 - min(age / gs, 1.0)) ** 2 if glide else 0.0
                if depth > 0 and dur > 0.30 and age > delay * 0.5:
                    ramp = np.clip((age - delay * 0.5) / bloom_ramp_s, 0, 1)
                    if bloom_start:                     # a family bloom: pure at the start, the vibrato warms up to full depth
                        ramp = bloom_start + (1.0 - bloom_start) * ramp
                    osc = np.sin(2 * np.pi * rate * age + phase) if vph is None else vdep[k] * np.sin(vph[k])
                    cents = (micro + slide + droop + depth * ramp * osc
                             + jitter_cents * np.sin(2 * np.pi * 0.9 * age + phase * 1.7))
                    b = bend_value(cents)
                    if b != last_b:
                        tvox.add(t, 'bend', ch, b)
                        last_b = b
                elif (glide and age < gs + step) or droop >= 0.05:
                    b = bend_value(micro + slide + droop)
                    if b != last_b:
                        tvox.add(t, 'bend', ch, b)
                        last_b = b
            tvox.add(offs[j], 'off', ch, e['p'])
            if rel and rel.get('channels') and (offs[j] - e['t']) >= rel['min_note_s']:
                # the key-off sample: its own corridor, so it can never cut the note it follows
                rc = rel['channels'][rel_turn[0] % len(rel['channels'])]
                rel_turn[0] += 1
                t_rel = offs[j] + rel['delay_ms'] / 1000.0
                rv = int(np.clip(round(e['v'] * 10 ** (rel['gain_db'] / 20.0)), 1, 127))
                vox.add(max(0.0, t_rel - 0.002), 'prog', rc, rel['bank'], preset + rel['program_offset'])
                vox.add(t_rel, 'on', rc, e['p'], rv)
                vox.add(t_rel + rel['hold_ms'] / 1000.0, 'off', rc, e['p'])
            if open_p.get(sc) == e['p']:
                open_p[sc] = None
        wet = _is_wet_track(tr, inst_cfg)
        parts_v = [vv.render(tail=3.0) for vv in vox_list]
        if len(parts_v) == 1:
            raw_stem = parts_v[0]
        else:
            n_max = max(len(pv) for pv in parts_v)
            raw_stem = np.zeros((n_max, 2), dtype=np.float32)
            for pv in parts_v:
                raw_stem[:len(pv)] += pv
        stem = raw_stem if wet else mechanics.add(raw_stem, tr, ev, sr=SR, seed=seed)
        fade_ms, skip_sounding = _onset_ramp(inst_cfg, tr)
        if fade_ms > 0:   # the preset's own 2-3 ms ramp, for sampled patches that start on a step
            stem = dsp.soften_onsets(stem, sr=SR, times=[e['t'] for e in ev], ms=fade_ms,
                                     skip_sounding=skip_sounding)
        return _bank_laws(stem, tr, inst_cfg, role, ev, seed)

    # shared channel (piano, guitar, plucked, mallets)
    vox.program(0, bank, preset)
    pedal = tr.get('pedal', 'auto' if inst in PEDAL else None)
    if pedal:
        if pedal == 'auto':
            changes = tr.get('pedal_beats') or list(np.arange(0, tm.total_beats, 4.0))
        else:
            changes = pedal if isinstance(pedal, list) else pedal.get('changes', [])
        for t, val in hz.auto_pedal(ev, tm, changes):
            vox.add(t, 'cc', 0, 64, val)
    if detune:
        vox.add(0, 'bend', 0, bend_value(detune))
    last_cc = None
    for t in np.arange(0, (ev[-1]['t'] if ev else 0) + 1, 0.015):         # dynamics curve
        cc = lvl2cc(dyn_level(t))
        if cc != last_cc:
            vox.add(t, 'cc', 0, 11, cc)
            last_cc = cc
    for j, e in enumerate(ev):
        use_bank = rr.pick(e['p'], e['t']) if rr else bank
        if sent_bank.get(0, bank) != use_bank:
            vox.add(max(0.0, e['t'] - 0.002), 'prog', 0, use_bank, preset)
            sent_bank[0] = use_bank
        vox.add(e['t'], 'on', 0, e['p'], e['v'])
        vox.add(offs[j], 'off', 0, e['p'])
        if rel and rel.get('channels') and (offs[j] - e['t']) >= rel['min_note_s']:
            rc = rel['channels'][rel_turn[0] % len(rel['channels'])]
            rel_turn[0] += 1
            t_rel = offs[j] + rel['delay_ms'] / 1000.0
            rv = int(np.clip(round(e['v'] * 10 ** (rel['gain_db'] / 20.0)), 1, 127))
            vox.add(max(0.0, t_rel - 0.002), 'prog', rc, rel['bank'], preset + rel['program_offset'])
            vox.add(t_rel, 'on', rc, e['p'], rv)
            vox.add(t_rel + rel['hold_ms'] / 1000.0, 'off', rc, e['p'])
    wet = _is_wet_track(tr, inst_cfg)
    stem = vox.render(tail=3.5) if wet else mechanics.add(vox.render(tail=3.5), tr, ev, sr=SR, seed=seed)
    fade_ms = float(tr.get('onset_fade_ms') or (inst_cfg or {}).get('onset_fade_ms') or 0.0)
    if fade_ms > 0:   # the preset's own 2-3 ms ramp, for sampled patches that start on a step
        stem = dsp.soften_onsets(stem, sr=SR, times=[e['t'] for e in ev], ms=fade_ms)
    return _bank_laws(stem, tr, inst_cfg, role, ev, seed)


def _track_cache_dir():
    """Where every rendered stem is cached by content hash, so a killed/re-run pipeline, or a re-render after
    tweaking an unrelated track, skips what is already done. Keyed under the project (or the skill's user cache
    when there is none), never inside stems_dir (that is a deliverable, and may be trimmed/renamed)."""
    if presets.PROJECT_ROOTS:
        proj = os.path.dirname(presets.PROJECT_ROOTS[-1])
        d = os.path.join(proj, '.cache', 'stems')
    else:
        d = os.path.join(os.path.expanduser('~'), '.cache', 'music-generator', 'stems')
    os.makedirs(d, exist_ok=True)
    return d


_RENDERER_VERSION = 'natural-18'   # bump when the renderer changes what a stem sounds like or reports (18: recorded-library playback removed, parts play their GM program or their own model; 12: realism defaults)
_CODE_HASH = None


# Every module whose code can change a stem's bytes. The five files this used to hash left the vocal engine,
# the physical-scene core, the sound model, the spatial engine and the presets loader out: editing any of them
# returned a stale stem from the cache, which is the one thing a cache keyed on code must never do.
_RENDER_CODE = ('render_natural.py', 'dsp.py', 'sfz_render.py', 'sfz_py.py', 'environment.py', 'humanize.py', 'vocals.py',
                'sound_model.py', 'clone_instrument.py', 'audio_clip.py', 'spatial.py', 'airabs.py', 'mechanics.py', 'world.py',
                'soundbank.py', 'bank_performance.py', 'presets.py', 'mix_schema.py', 'cli_util.py', 'sfz_libs.py',
                'family_dsp.py', 'families.py', 'strike_response.py', 'jit_compat.py', 'hybrid.py', 'spectral_model.py',
                'spatial_hrtf/process.py',      # hybrid.py joins a modelled layer's notes with its lagrange delay
                'engine_data.py', '../references/data/presets/spectral/spectral.json',
                '../references/data/presets/strike/strike_response.json', '../references/data/presets/families/families.json', '../references/data/mix_defaults.json',
                '../references/data/presets/performance/performance.json',
                '../references/data/vocal-engine-data/defaults.json')   # a family's behaviour is code and data of the stem
# `spatial_engine` and `spatial_hrtf` are not here, for the same reason: nothing the stem renderer imports reaches them. A dry stem is
# made in the track's own space (`spatial.py`, `airabs.py`), while the head route, the room IR and the speaker/object/ambisonic
# deliverables are all stage 5. `spatial_hrtf` used to be listed as a whole package, so editing the binaural OLA or the room maths
# threw away every cached stem of every project and re-rendered all 23 of them to produce byte-identical audio. The one file a stem
# really does reach (`spatial_hrtf/process.py`, through hybrid.py) is in the file list above.
_RENDER_PACKAGES = ('vocal_engine', 'phys_core', 'env_engine', 'sfx_engine',
                    'humanize_engine', 'instrument_engine')


def _code_hash():
    """Identity of the code that makes the bytes: a cache must never return a stem from another renderer version.
    One implementation, `stem_cache.code_hash`, shared with the mixer and the stem gate."""
    global _CODE_HASH
    if _CODE_HASH is None:
        _CODE_HASH = stem_cache.code_hash(os.path.dirname(os.path.abspath(__file__)), _RENDER_CODE, _RENDER_PACKAGES)
    return _CODE_HASH


def _sfz_patch_id(tr):
    """For a track played from an SFZ library: the resolved patch file, its size and mtime. Installing, replacing or
    removing a library changes the stem without touching the score or the code, so it belongs in the key. None for any
    other track. Resolves the way sfz_render.render does (the first installed of the block and its alternatives).
    A block expanded from a library preset carries the library's articulation map and `play` options: they change the
    bytes as much as the patch does, so the expanded block is part of the identity too."""
    try:
        import sfz_libs
        import sfz_render
        raw_inst = str(tr.get('instrument', 'piano'))
        if raw_inst.lower().startswith('hybrid:'):
            # a hybrid's sfz layers play libraries too: installing one must invalidate this stem
            try:
                p = hybrid.preset(raw_inst)
            except ValueError:
                return None
            blocks = hybrid.sfz_blocks(p)
            if not blocks:
                return None
            return {'layers': [_block_patch_id(b) for b in blocks]}
        if raw_inst.startswith(('clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'sfx:', 'env:', 'synth:')):
            return None
        inst_cfg = presets.find_instrument(raw_inst) or presets.find_instrument(_name(raw_inst))
        blk = sfz_render.block_of(raw_inst, tr, inst_cfg)
        if not blk:
            return None
        return _block_patch_id(blk)
    except Exception:
        return 'unresolved'


def _block_patch_id(blk):
    """The cache identity of one sfz block: the expanded block itself plus every patch file it can play (path,
    size, mtime). Raises on an unresolvable block; the caller renders that as 'unresolved'."""
    import sfz_libs
    import sfz_render
    blk = sfz_render.expand_block(blk)
    expanded = json.loads(json.dumps(blk, sort_keys=True, default=str))
    if blk.get('articulations'):                       # every patch the part can play is in the key
        found = []
        for patch in sorted(set(blk['articulations'].values())):
            try:
                path = sfz_libs.find_patch(blk['library'], patch)
            except (LookupError, SystemExit):
                continue
            st = os.stat(path)
            found.append([str(path), st.st_size, int(st.st_mtime)])
        return {'patches': found or 'unresolved', 'block': expanded}
    for lib, patch in sfz_libs.block_choices(blk):
        if not lib or not patch:
            continue
        try:
            path = sfz_libs.find_patch(lib, patch)
        except (LookupError, SystemExit):
            continue
        st = os.stat(path)
        return {'patches': [str(path), st.st_size, int(st.st_mtime)], 'block': expanded}
    return 'unresolved'


def _preset_fingerprint(tr):
    """The resolved presets a track plays through. A preset edit must invalidate that track's cached stem."""
    raw = str(tr.get('instrument', ''))
    bare = raw.split(':', 1)[1] if ':' in raw else raw
    out = {}
    for kind in ('instrument', 'vocal', 'environment', 'sfx'):
        fn = getattr(presets, 'find_' + kind, None)
        if fn is None:
            continue
        for cand in (raw, bare, _name(bare)):
            try:
                cfg = fn(cand)
            except Exception:
                cfg = None
            if cfg:
                out[kind] = cfg
                break
    # a hybrid is a preset of layers, and each model layer plays through a preset of its own (a project's
    # `instruments/<name>.json`): editing that model must invalidate the stem too, or a re-render replays the old sound
    layer_models = {}
    for layer in ((out.get('instrument') or {}).get('layers') or []):
        if isinstance(layer, dict) and layer.get('source') == 'model' and layer.get('instrument'):
            try:
                layer_models[str(layer['instrument'])] = presets.find_instrument(layer['instrument'])
            except Exception:
                layer_models[str(layer['instrument'])] = None
    if layer_models:
        out['layer_models'] = layer_models
    # a recorded file (audio:) is the sound itself: replacing it under the same name must invalidate the stem
    a = (out.get('instrument') or {}).get('audio')
    if raw.startswith(('audio:', 'voice:')) and isinstance(a, dict):
        try:
            import audio_clip
            st = os.stat(audio_clip.resolve(out['instrument']))
            out['audio_file'] = [st.st_size, int(st.st_mtime)]
        except (OSError, KeyError, TypeError):
            out['audio_file'] = 'missing'
    if raw.startswith('voice:'):                           # the voice preset's chain, target and ducking shape the stem
        try:
            from voice_engine import preset as voice_preset
            out['voice_preset'] = voice_preset.for_track(tr, out.get('instrument'))
        except Exception as exc:
            out['voice_preset'] = f'unresolved: {exc}'
    # round robin, key-off and legato samples, and the microphone sets a bank is mixed from, are presets too: editing
    # one must not leave a cached stem that was rendered with the old numbers
    try:
        out['banks'] = bank_performance.doc()
    except (KeyError, ValueError):
        out['banks'] = None
    return out


def _track_seed(name, tr, tm, cfg):
    """The RNG seed for one track: a hash of that track alone (its name, notes, role, humanization profile and the
    tempo map). Editing a note on `timp` must not re-roll `flute`'s humanization, and an index-based seed did exactly
    that: adding or removing any earlier track shifted every later track's seed."""
    sig = json.dumps(dict(name=name, notes=tr.get('notes') or [], role=tr.get('role'),
                          profile=_humanize_cfg_for(tr, _inst_cfg_for(tr), cfg)[0],
                          tempo=[round(float(s), 5) for s in (tm.secs if len(tm.secs) < 4096 else tm.secs[::4])]),
                     sort_keys=True, default=str)
    return int(hashlib.sha256(sig.encode('utf-8')).hexdigest()[:8], 16) % (2 ** 31 - 1)


def _phase_sig(tm, name):
    """The phase-coupling correction curve of one part, in the cache key: a coupling pre-pass that moves one
    part's onsets must not leave another render's stem looking current. None when the score asked for none."""
    curve = (getattr(tm, 'phase_curves', None) or {}).get(str(name))
    if not curve:
        return None
    return [[round(float(b), 4), round(float(v), 6)] for b, v in curve]


def _track_cache_key(tr, seed, ts, swing, tm, global_dyn, sr, sfpath=None):
    """A hash of everything that changes the rendered bytes: the track, the tempo map, the renderer code, the
    resolved presets and the SoundFont itself. Same score + same project + same code -> same key, any process.
    Stage-5 values (spatial staging, EQ, gain, reverb, pan) are stripped first: re-staging or re-EQing the piece must
    reuse the dry stems, not re-render them."""
    raw_inst = str(tr.get('instrument', 'piano')).strip().lower()
    uses_sf2 = not (_is_sfz_track(tr) or raw_inst.startswith(('synth:', 'env:', 'sfx:', 'audio:', 'voice:', 'clone:', 'vst3:', 'clap:')))
    sf_id = None
    if sfpath and uses_sf2:
        try:
            st = os.stat(sfpath)
            sf_id = [os.path.abspath(str(sfpath)), st.st_size, int(st.st_mtime)]
        except OSError:
            sf_id = str(sfpath)
    # the map's harmonic and expression inputs that do not move a single onset: mood, tonic and the sounding roots
    # shape velocity, gate and length, so with rubato 0 they leave `tm.secs` unchanged and only these keep a cached
    # stem from surviving a change that the listener would hear.
    roots = getattr(tm, 'chord_roots', None)
    roots_sig = None if roots is None else [[round(float(b), 4) for b in roots[0]], [int(r) for r in roots[1]]]
    # the bar a track is performed in: the meter plan moves its metric accents and bar lines, so a cached stem
    # rendered under another plan is not the same performance even when its notes and tempo are unchanged.
    _mb_ts, _mb_plan = _meter_for_track(tr, ts)
    meter_sig = dict(ts=[int(_mb_ts[0]), int(_mb_ts[1])],
                     plan=[[round(float(p['at_beat']), 4), int(p['num']), int(p['den'])] for p in (_mb_plan or [])])
    sig = json.dumps(dict(tr=stem_cache.dry_track(tr), seed=seed, ts=list(ts), swing=swing, global_dyn=global_dyn,
                          meter=meter_sig,
                          mood=getattr(tm, 'mood', None), key=getattr(tm, 'key', None), roots=roots_sig,
                          asynchrony=getattr(tm, 'asynchrony_sig', None),
                          phase=_phase_sig(tm, tr.get('name')),
                          sr=sr, renderer=_RENDERER_VERSION, code=_code_hash(), sf=sf_id, oversample=_oversample(),
                          sfz_patch=_sfz_patch_id(tr),
                          presets=stem_cache.dry_presets(_preset_fingerprint(tr))),
                     sort_keys=True, default=str)
    h = hashlib.sha1(sig.encode('utf-8'))
    h.update(np.asarray(tm.secs).tobytes())
    return h.hexdigest()


def _render_cached(tr, name, tm, sfpath, global_dyn, cfg, seed, ts, swing):
    """render_track, through a disk cache keyed on everything that changes the bytes (score, presets, tempo, seed).
    Covers every track kind (SFZ, GM, env, sfx, vocal) so a re-run only re-renders what actually changed."""
    import soundfile as sf
    cache_path = os.path.join(_track_cache_dir(), _track_cache_key(tr, seed, ts, swing, tm, global_dyn, SR, sfpath) + '.wav')
    meta_path = os.path.splitext(cache_path)[0] + '.report.json'   # the REPORT entry for those bytes (vocal/sfz/env/...)
    if os.path.isfile(cache_path):
        x, file_sr = sf.read(cache_path, dtype='float32', always_2d=True)
        if file_sr == SR and x.size > 0 and np.all(np.isfinite(x)):
            for _p in (cache_path, meta_path):          # stem_cache.prune deletes oldest-first: a reused stem is the newest
                try:
                    os.utime(_p, None)
                except OSError:
                    pass
            entry = {}
            try:
                with open(meta_path, encoding='utf-8') as fh:
                    entry = json.load(fh)
            except (OSError, ValueError):
                pass                      # no sidecar (old cache): the bytes are still valid, the report is not
            entry.pop('cached', None)      # a sidecar written by a cached read carries it; passing it twice raises
            _record(name, **entry, cached=True)
            return x
    x = render_track(tr, tm, sfpath, global_dyn, cfg, seed, ts, swing)
    if x is not None:
        try:
            tmp = cache_path + f'.tmp{os.getpid()}'
            # 32-bit float: the default WAV subtype is PCM_16, which quantized every cached stem (-90 dBFS of noise)
            # and hard-clipped any stem peaking above 1.0 on the way to disk. Cached audio must be the rendered audio.
            sf.write(tmp, np.asarray(x, dtype=np.float32), SR, format='WAV', subtype='FLOAT')
            os.replace(tmp, cache_path)      # atomic: a killed render never leaves a half-written cache file
            # written after the stem, so a half-written entry is never restored; `cached` describes the read, not the bytes
            entry = {k: v for k, v in _report_entry(name).items() if k != 'cached'}
            if entry:
                mt = meta_path + f'.tmp{os.getpid()}'
                with open(mt, 'w', encoding='utf-8') as fh:
                    json.dump(entry, fh, default=str)
                os.replace(mt, meta_path)
        except OSError:
            pass                              # caching is an optimization; a write failure must not break the render
    return x


def _mark_accompanied(tr, tracks):
    """For a melody or counter track, flag each note 'acc' = 1 when another pitched track is sounding at its onset.
    humanize.py leads the melody early only on those notes; a solo line stays on the beat."""
    if tr.get('role') not in ('melody', 'counter'):
        return tr
    iv = [(n['t'], n['t'] + n.get('d', 0)) for o in tracks if o is not tr and o.get('role') != 'drum'
          for n in o.get('notes', [])]
    # a <= t < b for some interval: sort by onset, keep the running maximum end of every interval that started at or
    # before t, and ask whether it lies beyond t (one searchsorted per melody note instead of a scan of every note)
    iv.sort(key=lambda ab: ab[0])
    starts = np.array([a for a, _ in iv], dtype=float)
    ends = np.maximum.accumulate(np.array([b for _, b in iv], dtype=float)) if iv else np.zeros(0)
    notes = []
    for n in tr.get('notes', []):
        k = int(np.searchsorted(starts, n['t'], side='right'))        # intervals with a <= t
        sounding = k > 0 and ends[k - 1] > n['t']
        notes.append(dict(n, acc=1.0 if sounding else 0.0))
    return dict(tr, notes=notes)


def _coupling_key(score, tm, marked, cfg, seed, ts, swing):
    """Identity of a coupling pre-pass: the score, the seed, the renderer and the presets that move an onset."""
    sig = dict(score=score, seed=seed, ts=list(ts), swing=swing, renderer=_RENDERER_VERSION, code=_code_hash(),
               asynchrony=getattr(tm, 'asynchrony_sig', None),
               presets=[[name, stem_cache.dry_track(tr), _preset_fingerprint(tr)] for _i, name, tr in marked])
    return stem_cache.digest(sig)


def _coupling_prepass(score, tm, marked, cfg, seed, ts, swing):
    """Cross-track phase correction, computed once per piece before the parallel render.

    Every participating part is humanized without audio, the asynchrony against the anchor is measured at the
    onsets they share, and each part gets a bounded, smoothed correction curve on `tm.phase_curves` that
    `humanize_track` adds to its onsets. The humanize call takes the same arguments the render path takes (swing
    unit, strum direction, instrument, articulation), so the curve is estimated from the performance that plays.

    Ensemble expansion is not applied here: the curve is per written onset, and a section's per-player offsets are
    symmetric jitter around that onset; the render applies the same curve to every player. The result is cached by
    score, seed, renderer and resolved presets, so a rebuild whose stems are all cache hits does not re-humanize
    every track to rediscover the same curves.
    """
    block = hz.coupling.resolve_block(score)
    tm.phase_curves = {}
    tm.phase_stats = None
    if block['mode'] not in hz.coupling.ACTIVE:
        return
    cache = os.path.join(os.path.dirname(_track_cache_dir()), 'coupling',
                         _coupling_key(score, tm, marked, cfg, seed, ts, swing) + '.json')
    hit = stem_cache.load_json(cache)
    if hit and isinstance(hit.get('curves'), dict):
        tm.phase_curves = {str(k): [(float(b), float(v)) for b, v in curve] for k, curve in hit['curves'].items()}
        tm.phase_stats = hit.get('stats')
        for name, ms in (hit.get('records') or {}).items():
            _record(name, coupling_correction_ms=ms)
        return
    events, roles = {}, {}
    for i, name, tr in marked:
        raw = str(tr.get('instrument', ''))
        if raw.startswith(('env:', 'sfx:')):
            continue
        inst_cfg = presets.find_instrument(raw) or presets.find_instrument(_name(raw))
        role = tr.get('role') or ('drum' if (inst_cfg or {}).get('percussion') else 'chord')
        try:
            role_key = rolelib.canonical(role)
        except rolelib.UnknownRole:
            role_key = ''
        is_drum = role_key == 'drum' or bool((inst_cfg or {}).get('percussion'))
        notes = []
        try:
            for n in tr.get('notes', []):
                n = dict(n)
                n['p'] = _drum_key(n['p']) if is_drum else cli_util.midi_int(n['p'], f'track {name}: ')
                notes.append(n)
        except (KeyError, TypeError, ValueError):
            continue                      # a malformed note is reported by the render, not guessed at here
        if not notes:
            continue
        try:
            _ts_t, _plan_t = _meter_for_track(tr, ts)
            events[name] = hz.humanize_track(notes, tm, _humanize_cfg_for(tr, inst_cfg, cfg)[0], role=role,
                                             seed=_track_seed(name, tr, tm, cfg), ts=tuple(_ts_t), swing=swing,
                                             swing_unit=_swing_unit(tr, notes, swing),
                                             strum_dir=tr.get('strum', 'alt'),
                                             articulation=(tr.get('articulation') or (inst_cfg or {}).get('articulation')),
                                             instrument=_name(raw), part=name, meter_plan=_plan_t)
        except (ValueError, KeyError, TypeError) as exc:
            print(f'  coupling: skipped {name} ({exc})', flush=True)
            continue
        roles[name] = role
    tm.phase_curves, tm.phase_stats = hz.coupling.phase_correction(events, tm, block, roles=roles)
    records = {}
    for name, curve in tm.phase_curves.items():
        if curve:
            ms = round(max(abs(v) for _, v in curve) * 1000.0, 2)
            records[name] = ms
            _record(name, coupling_correction_ms=ms)
    stem_cache.save_json(cache, dict(version=stem_cache.CACHE_VERSION,
                                     curves={k: [[float(b), float(v)] for b, v in c]
                                             for k, c in tm.phase_curves.items()},
                                     stats=tm.phase_stats, records=records))


def _dc_block(x, sr=44100, cutoff_hz=5.0, order=2):
    """Remove DC and subsonic drift from a rendered stem.

    Some SoundFont samples carry a DC offset; multiplied by a per-note envelope it becomes a slowly
    varying DC that `stem.dc` correctly fails (a 1 s block mean moving by more than 0.001 FS). It is
    inaudible but not a musical choice, so it is removed at the source: a 2nd-order high-pass at 5 Hz,
    two octaves under the lowest note any preset plays.
    """
    from scipy import signal as _signal
    sos = _signal.butter(int(max(1, order)), cutoff_hz, 'high', fs=sr, output='sos')
    return _signal.sosfiltfilt(sos, x, axis=0).astype(np.float32)


def _align_onset(name, stem, tr, tm, bpm=None, limit_ms=25.0, max_ms=200.0):
    """Move a stem onto its first written note when the instrument holds near-silence before every attack.

    A sampled instrument can keep the start of its note at about -120 dBFS for tens of milliseconds (the GM kalimba
    sample holds 75 ms), so the note sounds late although nothing is wrong with the performance. The silence belongs to
    the sample, so it travels with the note: writing the part earlier moves the measured lead too (tried at 84 ms, the
    lead stayed at 74 ms), and the stem gate reads a correctly played part as a render fault. Only a lead beyond the
    gate's tolerance and within a plausible sample pre-roll is corrected, by the lead itself, so a deliberate entrance
    (a pad swelling in, a one-shot effect) is never pulled forward.
    """
    notes = (tr or {}).get('notes') or []
    if not notes or str((tr or {}).get('role') or '').lower() in ('fx', 'sfx', 'environment'):
        return stem
    try:
        import gate_audio as ga
        import gate_checks as gc
        db, times = gc.frame_db(ga.Signal(np.asarray(stem, np.float32), SR), 20.0, 5.0)
        if db.size == 0 or not np.isfinite(db).any():
            return stem
        peak = float(np.max(db[np.isfinite(db)]))
        audible = np.isfinite(db) & (db >= peak - 60.0)
        if not audible.any():
            return stem
        first = float(times[int(np.argmax(audible))])
        import stem_gate as sg
        # the gate reads a written time as straight bpm arithmetic, not through the tempo map (beat 148 is 88.800 s,
        # while the map's rubato puts it at 88.896 s): measuring the lead against the other clock reported -26 ms and
        # left a real 75 ms pre-roll in place
        # the gate now measures on the renderer's own tempo map (stem_gate._clock builds the same
        # humanized map), so the lead is measured against that map, not the flat bpm: the two
        # clocks could differ by the rubato drift (measured 86 ms at beat 15 on a 60 BPM piece)
        start = min(a for a, _ in sg._note_intervals(tr, tm))
    except Exception as e:      # recorded, not swallowed: a changed gate API must not look like "the lead was fine"
        _record(name, onset_align_error=f'{type(e).__name__}: {e}')
        return stem
    lead_ms = (first - start) * 1000.0
    if not (limit_ms < lead_ms <= max_ms):
        return stem
    shift = int(round(lead_ms / 1000.0 * SR))
    if shift <= 0 or shift >= len(stem):
        return stem
    out = np.zeros_like(stem)
    out[:len(stem) - shift] = stem[shift:]
    _record(name, onset_align_ms=round(lead_ms, 1))     # shows up in the render report, so a shift is never silent
    return out


def _is_sustained(tr):
    """A voice that holds a note until told to stop: a bowed, blown or sung instrument or a pad. A struck, plucked or
    one-shot sound has its own decay and is not cut (its release is the sound)."""
    raw = str((tr or {}).get('instrument', ''))
    if hybrid.is_hybrid(raw):                          # the hybrid declares whether it holds a note
        try:
            return bool(hybrid.preset(raw).get('sustain'))
        except ValueError:
            return False
    if raw.startswith('synth:'):                       # the preset knows: friction/air holds, an impact decays
        try:
            import instrument_synth as isyn
            return isyn.is_sustained(raw)
        except Exception:
            return False
    if raw.startswith(('sfx:', 'env:', 'clone:', 'vst3:', 'clap:', 'audio:', 'voice:')) or (tr or {}).get('role') in ('environment', 'fx', 'drum'):
        return False
    try:
        if rolelib.canonical((tr or {}).get('role'), default='') in ('pad', 'drone', 'texture'):
            return True
    except rolelib.UnknownRole:
        pass
    cfg = (presets.find_instrument(raw) if raw else None) or {}
    names = {_name(raw)} | {_name(cfg[k]) for k in ('gm', 'instrument') if isinstance(cfg.get(k), str)}
    return bool(names & (SUSTAINED | BOWED))


def _apply_hard_cuts(name, stem, tr, tm, cuts):
    """The stem with a 15 ms micro-ramp and then silence at every hard cut, for a sustained voice only. The ramp is the
    only edit: nothing before it moves, and the voice comes back at its next written note (less a 30 ms guard for the
    humanizer's early starts). Recorded in the render report, so a cut is never silent."""
    if not cuts or not _is_sustained(tr):
        return stem
    onsets = [float(tm.sec(n['t'])) - 0.03 for n in (tr or {}).get('notes') or [] if 't' in n]
    out = dsp.hard_cut(stem, SR, cuts=cuts, resume=onsets, ramp_ms=cut_windows.RAMP_MS)
    _record(name, hard_cuts=[round(float(c), 3) for c in cuts if 0 < c * SR < len(stem)], hard_cut_ramp_ms=cut_windows.RAMP_MS)
    return out


def resolve_sample_rate(score, project_dir=None):
    """Return the render sample rate (48000 for film/video cues or when delivery asks for it, else 44100)."""
    if isinstance(score, dict):
        deliv = score.get('delivery') or {}
        if isinstance(deliv, dict) and deliv.get('sample_rate'):
            return int(deliv['sample_rate'])
        if score.get('sample_rate'):
            return int(score['sample_rate'])
        if isinstance(score.get('video'), dict) and score['video'].get('enabled'):
            return 48000
    if project_dir:
        film_json = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(project_dir))), 'film.json')
        for cand in (os.path.join(os.path.abspath(project_dir), 'film.json'), film_json):
            if os.path.isfile(cand):
                try:
                    fj = json.loads(open(cand, encoding='utf-8').read())
                    sr = ((fj.get('delivery') or {}).get('sample_rate')) or 48000
                    return int(sr)
                except Exception:
                    return 48000
    return 44100


def build_stems(score, sfpath=None, seed=None, verbose=True, tracks=None, sr=None):
    """Humanize + render every track. Returns (stems dict name->(N,2) float32, tempo map)."""
    global SR
    prev_sr = SR
    target_sr = int(sr or resolve_sample_rate(score))
    SR = target_sr
    try:
        return _build_stems_impl(score, sfpath=sfpath, seed=seed, verbose=verbose, tracks=tracks)
    finally:
        SR = prev_sr


def _build_stems_impl(score, sfpath=None, seed=None, verbose=True, tracks=None):
    """Internal implementation of build_stems at active SR."""
    _PIECE['score'] = score                            # an environment track's ecology reads the piece it sits in
    from biome import spatial as _biome_spatial
    _biome_spatial.clear()
    import env_parts
    env_parts.clear()                                  # an earlier score's ambience parts and sfx hits must not be exported with this one
    # The caller registers the project (pipeline.py in project mode, run_gate from the score path). This function
    # must not guess one from the working directory: run from the skill folder it would adopt the skill's own
    # presets as a project and demand a per-piece mix preset from a scratch test cue.
    # A score played entirely by modelled, cloned, effect or environment tracks needs no bank at all: demanding a
    # SoundFont for it would fail a piece that never asked one to sing. Any GM or SFZ track still needs the bank.
    want = set(tracks) if tracks is not None else None
    # a frozen part plays the stem it was frozen with (freeze.py); a missing file is said and the part is rendered
    import freeze as _freeze
    frozen = {}
    for _fname, _fe in ((score.get('frozen') or {}) if isinstance(score.get('frozen'), dict) else {}).items():
        if want is not None and _fname not in want:
            continue
        try:
            frozen[_fname] = _freeze.load(_fe, SR)
        except Exception as exc:
            if verbose:
                print(f'  frozen {_fname}: {exc}; rendering it instead', flush=True)
    needs_bank = any(not str(t.get('instrument', '')).startswith(('synth:', 'clone:', 'vst3:', 'clap:', 'audio:', 'voice:', 'sfx:', 'env:'))
                     for t in (score.get('tracks') or []) if t.get('notes') and (want is None or t.get('name') in want)
                     and t.get('name') not in frozen)
    sfpath = sfpath or (sb.ensure_soundfont() if needs_bank else None)
    seed = score.get('seed', 7) if seed is None else seed
    ts = score.get('ts', [4, 4])
    tm = hz.tempo_map_for(score, seed=seed)      # the pipeline's reported duration is built the same way
    cfg = score.get('humanize', 'natural')
    _reset_stats()
    with _STATS_LOCK:
        REPORT.clear()                 # per-track entries of an earlier score must not leak into this one
    stems = {}
    marked = [(i, tr.get('name', f'track{i}'), _mark_accompanied(tr, score['tracks'])) for i, tr in enumerate(score['tracks'])]
    if score.get('automation'):                   # inst.* lanes (params.py) ride on the part, read per note by its synth
        import params as _params
        marked = [(i, name, _params.with_inst_lanes(tr, score, name)) for i, name, tr in marked]
    _coupling_prepass(score, tm, marked, cfg, seed, ts, score.get('swing', 0.5))
    sfz_jobs = [(i, name, tr) for i, name, tr in marked if _is_sfz_track(tr) and (want is None or name in want) and name not in frozen]
    other_jobs = [(i, name, tr) for i, name, tr in marked if not _is_sfz_track(tr) and (want is None or name in want)
                  and name not in frozen]
    for _fname, _fx in frozen.items():
        stems[_fname] = _fx
        _record(_fname, frozen=True, cached=True)
        if verbose:
            print(f'  [FROZEN] {_fname}: its frozen stem, not rendered', flush=True)

    hp_by_name = {tr.get('name'): float(tr.get('dc_hp_hz') or 0.0) for tr in score.get('tracks', [])}
    tr_by_name = {tr.get('name'): tr for tr in score.get('tracks', [])}
    hard_cuts = cut_windows.cuts_of(score)        # the direction sheet's hard cuts, attached by the pipeline; none = no change

    def _finish_one(name, stem):
        tr = tr_by_name.get(name) or {}
        # The onset alignment measures the same bytes the gate will measure: a core that leaves a faint
        # noise floor at sample 0 (a sampled patch whose loop tail is rendered from t=0) otherwise reads as
        # "audio at 0.0 s" here and is never aligned, while the gate - after the DC block and the digital-lead
        # trim - correctly hears the first note late. Process first, then align.
        clean = dsp.trim_digital_lead(dsp.repair_clicks(
            _dc_block(stem, cutoff_hz=(hp_by_name.get(name) or 5.0),
                      order=(4 if hp_by_name.get(name) else 2))))
        out = _align_onset(name, clean, tr, tm, score.get('bpm'))
        return _apply_hard_cuts(name, out, tr, tm, hard_cuts)

    def _other(job, path=None):
        i, name, tr = job
        stem = _render_cached(tr, name, tm, path or sfpath, score.get('dynamics'), cfg,
                              _track_seed(name, tr, tm, cfg), ts, score.get('swing', 0.5))
        return name, _finish_one(name, stem)

    def _keep(result):
        name, stem = result
        if verbose:
            if _report_entry(name).get('cached'):
                print(f'  [CACHED] skipped rendering {name} (hash match)', flush=True)
            elif workers > 1:
                print(f'  rendered  {name}', flush=True)
        stems[name] = stem

    # One SoundFont is parsed into RAM whole, so tracks are rendered bank by bank: every bank a score names is found first
    # (a missing one is reported before anything renders), the tracks of one bank are rendered together, and the bank is
    # released before the next is loaded and before the mixer and the gate run. A score that plays only the default bank
    # keeps it cached, exactly as before.
    keys = {name: sb.bank_key(tr, presets.find_instrument(str(tr.get('instrument', 'piano')))
                              or presets.find_instrument(_name(str(tr.get('instrument', 'piano')))))
            for i, name, tr in other_jobs}
    if verbose and keys:                       # which bank each part plays, so "it is a one-layer GM bank" is never hidden
        import families as _fam
        by_bank = {}
        for i, name, tr in other_jobs:
            inst = presets.find_instrument(str(tr.get('instrument', 'piano'))) or presets.find_instrument(_name(str(tr.get('instrument', 'piano'))))
            by_bank.setdefault(keys[name], []).append(f"{name}({_fam.family_of(inst, tr) or '-'})")
        for bank_name, parts in by_bank.items():
            print(f'  [bank] {bank_name}: {", ".join(parts)}', flush=True)
    extra = sb.bank_paths([k for k in keys.values() if k != sb.DEFAULT_BANK])
    paths = dict(extra, **{sb.DEFAULT_BANK: sfpath})
    order = list(dict.fromkeys([sb.DEFAULT_BANK] + [keys[name] for i, name, tr in other_jobs]))
    multi = bool(extra)
    for bank in order:
        jobs = [job for job in other_jobs if keys[job[1]] == bank]
        path = paths[bank]
        if not jobs:
            continue
        if verbose and multi:
            print(f'  SoundFont {bank}: {len(jobs)} track(s)', flush=True)
        # Stems are independent: their own seed, their own sampler slot. One at a time was the single biggest cost of
        # this stage (the sampler is one Synth, and the loop waited on it); the count is bounded by cores and by memory
        # (`resources.stem_workers`), never by the piece.
        workers = _stem_workers(len(jobs)) if jobs else 1
        if workers > 1 and len(jobs) > 1:
            if verbose:
                print(f'  rendering {len(jobs)} track(s) across {workers} parallel worker(s) ...', flush=True)
            ex = ThreadPoolExecutor(max_workers=min(workers, len(jobs)))
            futs = []
            try:
                futs = [ex.submit(_other, job, path) for job in jobs]
                # as_completed, not map: one slow track (a formant vocal line takes tens of seconds) must not hide the
                # stems that already finished behind it in the log.
                for fut in as_completed(futs):
                    _keep(fut.result())
            except BaseException:
                # A track failed: the queued ones are cancelled and the running ones finish, so the error comes back now
                # instead of after the rest of the piece has been rendered.
                for f in futs:
                    f.cancel()
                ex.shutdown(wait=True)
                raise
            else:
                ex.shutdown(wait=True)
        else:
            for job in jobs:
                if verbose:
                    print(f'  rendering {job[1]:12s} ({job[2].get("instrument")}) ...', flush=True)
                _keep(_other(job, path))
        if multi:
            release_synths(path)
    if sfz_jobs:
        # Free any temporary buffers/synths from other_jobs before launching sfizz_render subprocesses.
        import resources
        resources.release_memory()
        # sfizz_render is one independent, CPU-bound subprocess per track with no internal thread flag (confirmed via
        # --help): the only real speedup is running several of these subprocesses at once. Each worker keeps its own
        # tempfile and process, so this is safe; _track_cache_dir() makes a killed/re-run pipeline resume for free.
        workers = resources.sfz_workers(n_jobs=len(sfz_jobs))          # every core while memory allows; MUSICGEN_SFZ_WORKERS overrides
        if verbose:
            print(f'  rendering {len(sfz_jobs)} SFZ track(s) across {workers} parallel worker(s) ...', flush=True)

        def _run(job):
            i, name, tr = job
            stem = _render_cached(tr, name, tm, sfpath, score.get('dynamics'), cfg,
                                  _track_seed(name, tr, tm, cfg), ts, score.get('swing', 0.5))
            return name, _finish_one(name, stem)

        ex = ThreadPoolExecutor(max_workers=workers)
        futs = [ex.submit(_run, job) for job in sfz_jobs]
        try:
            # as_completed, not map: map yields in submission order, so one slow first track hides every stem that
            # finished behind it and the log looks stalled.
            for fut in as_completed(futs):
                name, stem = fut.result()
                if verbose:
                    if _report_entry(name).get('cached'):
                        print(f'  [CACHED] skipped rendering {name} (hash match)', flush=True)
                    else:
                        print(f'  rendered  {name}', flush=True)
                stems[name] = stem
        except BaseException:
            # a track failed: cancel the queued ones so the error comes back now, not after minutes of sfizz
            for f in futs:
                f.cancel()
            ex.shutdown(wait=True)
            raise
        else:
            ex.shutdown(wait=True)
    return stems, tm


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('score')
    ap.add_argument('--out', default='natural.wav')
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--stems-dir', default=None, help='also save each stem here')
    ap.add_argument('--stems-only', action='store_true')
    ap.add_argument('--soundfont', default=None)
    ap.add_argument('--no-master', action='store_true')
    a = ap.parse_args()
    import cli_util
    cli_util.require_file(a.score, 'score')
    score_path = os.path.abspath(a.score)
    p_dir = os.path.dirname(score_path)
    if os.path.basename(p_dir) in ('scores', 'score'):
        p_dir = os.path.dirname(p_dir)
    if os.path.isdir(os.path.join(p_dir, 'presets')):
        presets.add_project(p_dir)
    with open(a.score, encoding='utf-8') as _fh:
        score = json.load(_fh)
    stems, tm = build_stems(score, a.soundfont, a.seed)
    print('humanize report (ms offset from the nominal grid, velocity spread):')
    for k, v in REPORT.items():
        print(f'  {k:12s} {v}')
    if a.stems_dir:
        os.makedirs(a.stems_dir, exist_ok=True)
        for k, v in stems.items():
            sf.write(os.path.join(a.stems_dir, k + '.wav'), v, SR, subtype='FLOAT')
    if a.stems_only:
        return
    import mixer
    mixer.mix_and_master(score, stems, a.out, master=not a.no_master)


if __name__ == '__main__':
    main()
