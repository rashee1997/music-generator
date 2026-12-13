# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""render.py - mix placed stems into one discrete multichannel bus, and write it.

    audio = render_stems(stems, 'itu_bs2051_system_j', specs={'cello': dict(role='melody', azimuth=-20, elevation=10)})
    write('out/master_7_1_4.wav', audio, sr)

Every number - the speaker ring, the crossover, the low-frequency send, the decorrelation, the stereo law - comes from
the layout and target presets. This module only routes signals.

A track's own stem is placed at its track-preset position (azimuth, elevation); a low-frequency role is sent to the
low-frequency channel and its mains are high-passed, so one low end has one owner. Everything else keeps its main image;
a mix preset may add a complement send, which is why `lfe_sends` is separate from `lfe_roles`.
"""
import contextlib

import numpy as np
import soundfile as sf

from . import bass
from . import config
from . import decorrelate
from . import downmix
from . import pan
from spatial_hrtf import _rust_ops


def specs_from_score(score):
    """Each track's position, from the score and its instrument presets (the same specs the stereo mix uses)."""
    import mixer
    out = {}
    for tr in score.get('tracks', []):
        spec = mixer.default_spec(tr)
        out[tr.get('name', 'track')] = spec
    for name, over in (score.get('mix', {}).get('tracks') or {}).items():
        if name in out:
            out[name].update(over)
    return out


def _mono(y):
    y = np.asarray(y, dtype=np.float64)
    return y if y.ndim == 1 else y.mean(axis=1)


def render_stems(stems, layout_name, target_name=None, score=None, specs=None, sr=44100):
    """Place every stem on the layout and return (N, channels) float64 in the layout's channel order.

    `specs` (name -> dict with role/azimuth/elevation/gain_db) defaults to the score's own track specs.
    Stems the specs do not mention are placed at the layout's first speaker and are still audible.
    """
    if specs is None:
        specs = specs_from_score(score) if score else {}
    names = config.channel_names(layout_name)
    spk = config.speakers(layout_name)
    lfe_spk = config.lfe_speakers(layout_name)
    cfg = config.lfe_cfg(layout_name, target_name)
    roles = set(cfg.get('roles') or [])
    decorated = (config.layout(layout_name).get('decorrelation') or {})
    n = max((len(_mono(v)) for v in stems.values()), default=0)
    mix = {name: np.zeros(n, dtype=np.float64) for name in names}
    sends, pans = [], []
    for name, y in stems.items():
        spec = dict(specs.get(name) or {})
        x = _mono(y)
        role = str(spec.get('role') or '')
        gain = float(10.0 ** (float(spec.get('gain_db', 0.0)) / 20.0))
        x = x * gain
        az = float(spec.get('azimuth', 0.0))
        el = float(spec.get('elevation', 0.0))
        if role in roles and cfg.get('lowpass_hz'):
            sends.append(x)
            pans.append(float(spec.get('lfe_pan', 0.0) or 0.0))
            mains = bass.highpass(x, sr, float(cfg['lowpass_hz']))
        else:
            mains = x
        layer = spec.get('lfe_send_db')
        if layer is not None and cfg.get('lowpass_hz'):      # an optional complement send for a full-range track
            sends.append(x * bass.send_gain(float(layer)))
            pans.append(float(spec.get('lfe_pan', 0.0) or 0.0))
        for sp_name, g in pan.gains(az, el, spk).items():
            if g:
                mix[sp_name][:len(mains)] += mains * g
    if cfg.get('lowpass_hz') and sends and lfe_spk:
        for sp, low in zip(lfe_spk, bass.lfe_channels(sends, pans, sr, cfg, len(lfe_spk))):
            mix[sp['name']][:len(low)] += low
    mix = decorrelate.bus(mix, decorated, sr)
    probs = config.problems(layout_name)
    if probs:                                      # data is broken: say so instead of writing a crooked file
        raise ValueError('layout "' + layout_name + '" is not usable: ' + '; '.join(probs))
    return np.stack([mix[name] for name in names], axis=1)


def write(path, audio, sr=44100, subtype='PCM_24'):
    """Write a multichannel WAV in the layout's channel order, with its peak left where the ceiling policy says."""
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    sf.write(path, np.asarray(audio, dtype=np.float32), int(sr), subtype=subtype)
    return path


def fold_to_stereo(audio, layout_name):
    return downmix.fold(audio, layout_name)


# ---------------------------------------------------------------------------------------------
# The discrete deliverable: mixer.mix_stems hands every finished track signal to a LayoutBus.
# ---------------------------------------------------------------------------------------------

def _mono_fold(y):
    """One channel from a finished stereo track: the linear mid, 0.5 * (L + R).

    A loudspeaker gets one feed, so a stereo track has to become mono first. The mid is what every downmixer uses and
    it leaves the track's own spectrum alone. (An earlier energy fold, sign(L + R) * sqrt((L^2 + R^2) / 2), held a
    hard-panned track at full level, but it squared off the waveform as soon as L and R differed: measured on one 7.1
    delivery, stems that all sat at -56 dB or below relative 15-22 kHz came out of the fold at -20 dB, and those
    broadband edges are what the click and aliasing rows counted.)
    """
    y = np.asarray(y, dtype=np.float64)
    if y.ndim == 1:
        return y
    if y.shape[1] == 1:
        return y[:, 0]
    return 0.5 * (y[:, 0] + y[:, 1])


PAN_STRIDE = 16


class LayoutBus:
    """The summing target for a discrete deliverable.

    mixer.mix_stems owns every per-track decision (gain staging, EQ, dynamics, ducking, the reverb send); this object
    only places the finished signals on the layout's loudspeakers, sends the low-frequency roles to the low-frequency
    channel, spreads the shared reverb return by the layout's own data, and decorrelates the surround beds.

    The interface is the one `bus` in mix_stems expects: add(name, signal, spec), add_reverb(signal), result().
    """
    places_tracks = True               # with immersive on, the mixer hands tracks over unplaced
    unplaced = True                    # ... and without it too: a track panned for two speakers is not placed for eight

    def __init__(self, layout_name, target_name=None, sr=44100):
        problems = config.problems(layout_name)
        if problems:
            raise ValueError('layout "' + layout_name + '" is not usable: ' + '; '.join(problems))
        self.layout_name = layout_name
        self.target_name = target_name
        self.sr = int(sr)
        layout = config.layout(layout_name)
        self.names = config.channel_names(layout_name)
        self.speakers = config.speakers(layout_name)
        self.lfe_speakers = config.lfe_speakers(layout_name)
        self.lfe = config.lfe_cfg(layout_name, target_name)
        self.roles = set(self.lfe.get('roles') or [])
        self.reverb = layout.get('reverb') or {}
        self.decorrelation = layout.get('decorrelation') or {}
        self.acc = {name: None for name in self.names}      # one running float64 sum per channel (a list of every track's share held ~4 GB on a 194 s 7.1.2 cue)
        self.low_sends = []
        self.low_pans = []
        self.room = None
        self.imm, self.score = None, None      # set by the mixer when the piece is immersive

    def attach_room(self, room_bus):
        """Give the layout a room: an ambisonic bus (hoa.HoaBus, room_only) that hears every track this bus is
        handed and returns its reflections and late field on the loudspeakers. The direct sound stays VBAP."""
        self.room = room_bus

    def _add(self, channel, signal, gain=1.0):
        signal = np.asarray(signal, dtype=np.float64)
        if not signal.size:
            return
        g = float(gain)
        buf = self.acc[channel]
        if buf is None:
            self.acc[channel] = signal * g if g != 1.0 else signal.copy()
        elif len(buf) >= len(signal):
            if g == 1.0:
                buf[:len(signal)] += signal
            elif _rust_ops.layout_add_f64(buf, np.ascontiguousarray(signal), g):
                pass
            else:
                buf[:len(signal)] += signal * g
        else:
            grown = signal * g if g != 1.0 else signal.copy()
            grown[:len(buf)] += buf
            self.acc[channel] = grown

    def add(self, name, y, spec):
        """Place one finished track: mains by VBAP, low-frequency roles through the low-frequency channel."""
        mono = _mono_fold(y)
        if mono.size == 0:
            return
        spec = dict(spec or {})
        if self.room is not None:
            self.room.add(name, y, spec)
        role = str(spec.get('role') or '')
        cutoff = self.lfe.get('lowpass_hz')
        if role in self.roles and cutoff:
            self.low_sends.append(mono)
            self.low_pans.append(float(spec.get('lfe_pan', 0.0) or 0.0))
            mains = bass.highpass(mono, self.sr, float(cutoff))
        else:
            mains = mono
        extra = spec.get('lfe_send_db')            # an optional complement send for a full-range track
        if extra is not None and cutoff:
            self.low_sends.append(mono * bass.send_gain(float(extra)))
            self.low_pans.append(float(spec.get('lfe_pan', 0.0) or 0.0))
        # The mixer keeps a track's place in `spatial`; a flat azimuth/elevation is still accepted for a caller
        # that hands raw specs. Reading only the flat pair put every track at 0 deg (front centre).
        sp = spec.get('spatial') or {}
        # A track with a stereo `pan` and no place of its own sits on the front stage at that pan: full left is the
        # layout's front-left loudspeaker (`reverb.front_azimuth_max` is the front stage's half-width). It used to
        # arrive already panned for two speakers, be averaged to one channel and land in the centre loudspeaker,
        # so a piece that was never staged in 3-D came out of 7.1 as mono in the centre.
        from_pan = float(np.clip(float(spec.get('pan', 0.0) or 0.0), -1.0, 1.0)) * float(self.reverb.get('front_azimuth_max', 0.0))
        azimuth = float(sp.get('azimuth', spec.get('azimuth', from_pan)))
        elevation = float(sp.get('elevation', spec.get('elevation', 0.0)))
        path = None
        if self.imm and sp:                    # an immersive piece: the role's height, and the track's own path
            import mixer
            from . import trajectory
            azimuth, elevation, dist = mixer.place_of(spec, self.imm)
            traj = sp.get('trajectory')
            path = trajectory.path(traj, azimuth, elevation, dist, len(mains), self.sr, self.score)
            if path is not None and trajectory.is_anchor(traj, role):
                path = trajectory.anchor(path, azimuth, elevation, dist,
                                         float(self.imm.get('anchor_max_span_deg', 6.0)))
        if path is None:
            for speaker, gain in pan.gains(azimuth, elevation, self.speakers).items():
                if gain:
                    self._add(speaker, mains, gain)
            return
        # A moving source: VBAP gains every PAN_STRIDE control points (about 23 ms), linear in between, power kept.
        # shortcut: level follows distance but there is no Doppler shift on loudspeakers; the room bus has it.
        idx = np.unique(np.append(np.arange(0, len(path), PAN_STRIDE), len(path) - 1))
        table = np.zeros((len(idx), len(self.speakers)))
        col = {s['name']: j for j, s in enumerate(self.speakers)}
        for i, k in enumerate(idx):
            for speaker, gain in pan.gains(path[k, 0], path[k, 1], self.speakers).items():
                table[i, col[speaker]] = gain
        at = np.arange(len(mains)) / float(trajectory.HOP)
        g = np.stack([np.interp(at, idx, table[:, j]) for j in range(table.shape[1])], axis=1)
        g /= np.maximum(np.sqrt(np.sum(g * g, axis=1, keepdims=True)), 1e-9)
        level = max(dist, 1.0) / np.maximum(trajectory.at_samples(path, 2, 0, len(mains)), 1.0)
        for speaker, j in col.items():
            if table[:, j].any():
                self._add(speaker, mains * g[:, j] * level)

    def add_reverb(self, ret):
        """Spread the shared reverb return: the layout says how loud it sits in front, around and above."""
        if ret is None or not len(ret) or not self.reverb:
            return
        mono = _mono_fold(ret)
        front_max = float(self.reverb.get('front_azimuth_max'))
        gains = {'front': bass.send_gain(self.reverb.get('front_db')),
                 'surround': bass.send_gain(self.reverb.get('surround_db')),
                 'height': bass.send_gain(self.reverb.get('height_db'))}
        for speaker in self.speakers:
            if float(speaker.get('elevation', 0.0)) > 0.0:
                group = 'height'
            elif abs(float(speaker.get('azimuth', 0.0))) <= front_max:
                group = 'front'
            else:
                group = 'surround'
            self._add(speaker['name'], mono * gains[group])

    def result(self):
        """(N, channels) float64 in the layout's channel order, with the low-frequency send applied."""
        n = max((len(b) for b in self.acc.values() if b is not None), default=0)
        mix = {name: np.zeros(n, dtype=np.float64) for name in self.names}
        for name, buf in self.acc.items():
            if buf is not None:
                mix[name][:len(buf)] += buf
        if self.room is not None and n:
            room = self.room.result()
            for i, speaker in enumerate(self.speakers):
                m = min(n, len(room))
                mix[speaker['name']][:m] += room[:m, i]
        if self.lfe_speakers and self.low_sends:
            lows = bass.lfe_channels(self.low_sends, self.low_pans, self.sr, self.lfe, len(self.lfe_speakers))
            for sp, low in zip(self.lfe_speakers, lows):
                mix[sp['name']][:len(low)] += low
        # The low-frequency channel is never decorrelated: it is not a spatial channel, and phase-scrambling a sub
        # only smears it. (decorrelate.bus treats `names` as the channels to leave alone.)
        skip = [sp['name'] for sp in self.lfe_speakers] or None
        mix = decorrelate.bus(mix, self.decorrelation, self.sr, names=skip)
        return np.stack([mix[name] for name in self.names], axis=1)


class MonoBus:
    """The summing target of the one-channel deliverable.

    A mono file made by adding the two channels of a stereo or headphone master inherits everything that master did
    to place its sources: a hard-panned part comes out 3 dB down, widened parts lose what was added out of phase, and
    a head-filtered source is notched where its two ears disagree. So mono is rendered instead: mixer.mix_stems makes
    every per-track decision as usual, hands each track over without pan, width or head filter (`unplaced`), and this
    bus adds them at the level the mix gave them.

    A track that is stereo in itself (a sampled piano, a decorrelated bed) and the shared reverb return still have
    two channels. Their mid is taken, and the level lost by averaging two channels that are not identical is given
    back with one gain, bounded by the target's `mono.compensate_max_db`: two unrelated channels average 3 dB down,
    and nothing is ever boosted beyond that bound to rescue a part whose channels cancel.
    """
    unplaced = True

    def __init__(self, sr=44100, cfg=None):
        self.sr = int(sr)
        self.cfg = dict(cfg or {})
        self.acc = None                      # one running float64 sum (a list of every track held its whole length each)
        self.compensation = {}

    def _one(self, name, y):
        y = np.asarray(y, dtype=np.float64)
        if y.ndim == 1 or y.shape[1] == 1:
            return y.reshape(-1)
        mid = 0.5 * (y[:, 0] + y[:, 1])
        limit = float(self.cfg.get('compensate_max_db', 0.0))
        if limit <= 0.0:
            return mid
        want = float(np.mean(y[:, 0] ** 2 + y[:, 1] ** 2)) / 2.0
        have = float(np.mean(mid ** 2))
        if have <= 0.0 or want <= 0.0:
            return mid
        gain_db = float(np.clip(10.0 * np.log10(want / have), 0.0, limit))
        self.compensation[name] = gain_db
        return mid * 10.0 ** (gain_db / 20.0)

    def _sum(self, x):
        if not x.size:
            return
        if self.acc is None:
            self.acc = np.array(x, dtype=np.float64, copy=True)
        elif len(self.acc) >= len(x):
            self.acc[:len(x)] += x
        else:
            grown = np.array(x, dtype=np.float64, copy=True)
            grown[:len(self.acc)] += self.acc
            self.acc = grown

    def add(self, name, y, spec):
        self._sum(self._one(name, y))

    def add_reverb(self, ret):
        if ret is not None and len(ret):
            self._sum(self._one('reverb_return', ret))

    def result(self):
        out = self.acc if self.acc is not None else np.zeros(0, dtype=np.float64)
        return out.astype(np.float32)[:, None]


def mono_mix(score, stems, target, sr=44100, ctx=None):
    """The one-channel deliverable: the same mix, summed by a MonoBus, through the same master chain."""
    import mixer
    from . import master
    ctx = mixer._context_for(score, ctx)
    bus = MonoBus(sr, (target or {}).get('mono'))
    mix = mixer.trim_tail(mixer.mix_stems(score, stems, sr, ctx, bus=bus), sr)
    master_cfg = dict(score.get('master') or {})
    # The master chain is a two-channel chain; a one-channel programme goes through it as two identical channels
    # (which is how a mono file is played on a stereo system, and the loudness the target is set on).
    out = mixer.master_chain(np.repeat(mix, 2, axis=1), master_cfg, sr, ctx)
    out = mixer.fades(out, sr, fout=master.resolved(score)['fade_out'])
    REPORT['mono'] = dict(compensation_db=dict(bus.compensation))
    return out[:, :1]


REPORT = {}


def spatial_mix(score, stems, target_name, sr=44100, ctx=None):
    """Mix a piece into one discrete target: the whole mixer, a different summing bus."""
    import mixer
    target = config.target(target_name) or {}
    layout_name = target.get('layout')
    if not layout_name:
        raise ValueError(f'deliverable "{target_name}" has no layout: it is not a spatial format')
    bus = LayoutBus(layout_name, target_name, sr)
    mixer.mix_stems(score, stems, sr, ctx, bus=bus)
    return bus.result()


@contextlib.contextmanager
def _immersive(score, ctx=None):
    """The piece's mix context with the immersive block switched on, current for the length of the block. The
    switch belongs to the deliverable, not to the score's stereo mix preset."""
    import mix_context
    import mix_schema
    import mixer
    ctx = mixer._context_for(score, ctx)
    previous = mix_context.current()
    bctx = mix_context.clone(ctx)
    immersive = dict(mix_schema.DEFAULTS.get('immersive') or {})
    immersive.update(ctx.mix.get('immersive') or {})
    immersive['enabled'] = True
    bctx.mix['immersive'] = immersive
    mix_context.make_current(bctx)
    try:
        yield bctx
    finally:
        mix_context.make_current(previous)


def binaural_mix(score, stems, sr=44100, ctx=None, target=None):
    """The headphone deliverable: the same mix with the head-related route switched on for the whole piece.

    Three stages the loudspeaker path already had and this one did not:

      * `bass_head.apply` - the bottom octave is carried by both ears as one band, out of the head filter
        (a head has no shadow at 60 Hz; a renderer that keeps a crossover there cannot smear the bass). The
        block is `immersive.bass_head`, and a target preset may override it (`bass_head` on the outputs preset).
      * `master.binaural` - the stereo chain without its mid/side width, with the shared `theatrical` block in
        front of it, so the two masters of a piece are the same programme.
      * one head set for the whole piece: `spatial_hrtf.binaural.dataset_name()` is recorded in the report.
    """
    import mixer
    from . import bass_head, master
    with _immersive(score, ctx) as bctx:
        mix = mixer.mix_stems(score, stems, sr, bctx)
        mix = mixer.trim_tail(mix, sr)
        imm = bctx.mix.get('immersive') or {}
        # the target preset holds the format's default and the piece's own block wins over it
        mix = bass_head.apply(mix, sr, (target or {}).get('bass_head'), imm.get('bass_head'))
        out = master.binaural(mix, score, target, sr, bctx.mix, bctx)
    # one head set, named: the report is what a later reader has instead of the render's ears
    from spatial_hrtf import binaural as _hrtf
    from mix_engine import placement as _place
    route = _place._binaural_route('hrtf', imm)
    head_set = _hrtf.dataset_name() if route == 'hrtf' else None
    master.REPORT.update(route=route, head_set=head_set)
    print('  [spatial] binaural: '
          + (f'head set {head_set}' if head_set else 'no measured head data: every part through spatial.py')
          + f'; bass shared below {bass_head.config((target or {}).get("bass_head"), imm.get("bass_head"))["crossover_hz"]:g} Hz')
    return out


def _level(audio, ref, score, target, sr):
    """One gain for a programme that has no loudspeaker layout to measure: `ref`, a two-channel fold of it,
    is brought to the loudness target, then the gain is cut until every channel's true peak is under the
    ceiling. A single gain, because separate ones would move the sound field.

    The fold is this engine's internal levelling reference, not a standard-required loudness: an ADM
    object file has no loudness until a renderer folds it, and the method is recorded in the delivery
    report (AdmBus.report) and in spatial_gate's adm.loudness row."""
    import mixer
    from . import master
    rs = master.resolved(score)
    gain_db = rs['lufs'] - float(mixer.lufs(ref, sr))
    if not np.isfinite(gain_db):
        gain_db = 0.0
    ceiling = float(target.get('true_peak_dbtp', -1.5))
    gain_db = min(gain_db, ceiling - 0.05 - max(master.channel_peaks(audio, sr)))
    return mixer.fades(audio * np.float32(10.0 ** (gain_db / 20.0)), sr, fout=rs['fade_out'])


def hoa_mix(score, stems, target, sr=44100, ctx=None):
    """The mix as a sound field: AmbiX (ACN order, SN3D), (order + 1)^2 channels. Any ambisonic decoder can then
    put it on any loudspeakers or headphones, and it can still be rotated (head tracking, 360 video)."""
    import mixer
    from . import hoa
    with _immersive(score, ctx) as bctx:
        imm = bctx.mix['immersive']
        # `order` in a target preset is its place in the listing, not an ambisonic order: reading it here wrote
        # a 49-channel file for a target that promises 36. The field's order is `ambisonic_order`.
        bus = hoa.HoaBus(sr, int(target.get('ambisonic_order') or imm.get('order', 5)), 'ambix', imm, bctx.space, score)
        field = mixer.trim_tail(mixer.mix_stems(score, stems, sr, bctx, bus=bus), sr)
        from . import rotate
        rot = rotate.cfg(imm.get('rotation'), (target or {}).get('rotation'))
        if rot.get('enabled'):
            field = rotate.rotate(field, float(rot['yaw_deg']), float(rot['pitch_deg']), float(rot['roll_deg']))
            print(f"  [spatial] ambix: field rotated yaw {float(rot['yaw_deg']):g} pitch {float(rot['pitch_deg']):g} "
                  f"roll {float(rot['roll_deg']):g} deg (immersive.rotation); a player can rotate it further")
        return _level(field, np.repeat(field[:, :1], 2, axis=1), score, target, sr)   # W is the plain pressure


def adm_mix(score, stems, target, sr=44100, ctx=None):
    """(audio, axml, chna rows) of the object-based deliverable: see adm.py."""
    import mixer
    from . import adm
    with _immersive(score, ctx) as bctx:
        bus = adm.AdmBus(sr, bctx.mix['immersive'], score, max_objects=target.get('max_objects'))
        audio = mixer.trim_tail(mixer.mix_stems(score, stems, sr, bctx, bus=bus), sr)
        audio = _level(audio, bus.stereo_fold(audio), score, target, sr)
    return audio, bus


def to_rate(audio, sr, rate, ceiling=None):
    """The programme at another sample rate (polyphase resampling). The new samples fall between the old ones, so
    the true peak is measured again and the whole programme is turned down if it now passes the ceiling."""
    from math import gcd
    from scipy.signal import resample_poly
    from . import master
    rate = int(rate)
    if rate == int(sr):
        return np.asarray(audio, np.float32)
    g = gcd(rate, int(sr))
    out = resample_poly(np.asarray(audio, np.float64), rate // g, int(sr) // g, axis=0).astype(np.float32)
    if ceiling is not None:
        over = max(master.channel_peaks(out, rate)) - float(ceiling)
        if over > 0.0:
            out = out * np.float32(10.0 ** (-(over + 0.05) / 20.0))
    return out


def conform_length(audio, n):
    """`audio` made exactly `n` samples long. Every format trims its own silent tail from its own mix, and the field,
    object and loudspeaker mixes have different tails, so the files of one piece ended up tens of milliseconds apart
    (a 36-channel AmbiX 27 ms shorter than its stereo master). Shorter: padded with silence. Longer: cut, with a 10 ms
    fade so the cut is not a step."""
    n = int(n)
    if len(audio) == n:
        return audio
    if len(audio) < n:
        pad = np.zeros((n - len(audio),) + audio.shape[1:], audio.dtype)
        return np.concatenate([audio, pad], axis=0)
    out = np.array(audio[:n])
    k = min(n, int(0.010 * 44100))
    if k > 1:
        out[-k:] *= np.linspace(1.0, 0.0, k, dtype=out.dtype).reshape((k,) + (1,) * (out.ndim - 1))
    return out


def _scene_loudness(bus, audio, sr, score):
    """What an object render measures on itself, all on the bus's stereo fold (adm.AdmBus.stereo_fold): integrated
    loudness and loudness range of the programme, the sample peak of every channel, and the lead figure's own
    loudness. The anchor is the objects in this type of music's focus roles (gate_profiles focus_roles); the gap
    between the programme and the anchor is EBU R 128 s4's loudness-to-dialogue ratio with the lead as the
    reference. None when the piece has no anchor object or it is silent under the gates."""
    import gate_profiles
    import loudness
    from mix_engine import dsp_utils as _du
    from . import master as _master
    fold = bus.stereo_fold(audio)
    out = dict(integrated_lufs=float(_du.lufs(fold, sr)),
               loudness_range_lu=float(loudness.Blocks(np.asarray(fold, np.float64), sr).lra()),
               max_true_peak_dbtp=float(max(_master.channel_peaks(audio, sr))),
               anchor_roles=[], anchor_lufs=None, anchor_ratio_lu=None)
    focus = [r for r in gate_profiles.resolve(score).focus_roles() if r in bus.roles()]
    if focus:
        anchor = float(_du.lufs(bus.stereo_fold(audio, roles=set(focus)), sr))
        out['anchor_roles'] = focus
        if np.isfinite(anchor) and anchor > loudness.ABS_GATE:
            out['anchor_lufs'] = anchor
            out['anchor_ratio_lu'] = out['integrated_lufs'] - anchor
    return out


def iamf_encoder():
    """The AOMedia iamf-tools encoder this run can call, or None.

    The tool is a separate C++ build (github.com/AOMediaCodec/iamf-tools); this engine does not vendor it. Point
    `IAMF_ENCODER` at its `encoder_main` binary, or have one of the known names on PATH.
    """
    import os
    import shutil
    return (os.environ.get('IAMF_ENCODER') or shutil.which('iamf-tools-encoder')
            or shutil.which('encoder_main'))


def iamf_validator():
    """A decoder this run may check the encoded IAMF file with, from `IAMF_VALIDATOR`, or None.

    The engine writes the ADM BW64 file and calls AOMedia iamf-tools; neither of them can tell you whether the
    resulting .iamf stream decodes. libiamf is the AOMedia reference decoder and there is no single binary name
    for it across builds, so the command is the user's: set IAMF_VALIDATOR to something that takes the .iamf path
    as its only argument and exits non-zero on a bad stream (an `iamf_decode` build, or a two-line wrapper
    around libiamf). Without it the report says the container was checked structurally and nothing decoded it -
    which is what it always said, only now there is a way to change it.
    """
    import os
    return (os.environ.get('IAMF_VALIDATOR') or '').strip() or None


def _iamf_validate(path, exe=None):
    """(ok, note) from running the validator over `path`. No validator is not a failure: it is recorded as absent."""
    exe = exe or iamf_validator()
    if not exe:
        return None, 'no decoder ran: set IAMF_VALIDATOR to a libiamf-based decoder to check the stream'
    import shlex
    import subprocess
    try:
        proc = subprocess.run(shlex.split(exe) + [str(path)], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f'the validator could not be run ({exc})'
    tail = (proc.stderr or proc.stdout or '').strip()[-400:]
    return proc.returncode == 0, (f'{exe} exited {proc.returncode}' + (f': {tail}' if tail else ''))


def _iamf_encode(adm_path, out_path, work):
    """Encode one ADM BW64 file to IAMF with the external encoder. Missing tool is an error naming the fix."""
    import glob
    import os
    import shutil
    import subprocess
    exe = iamf_encoder()
    if not exe:
        raise ValueError('the "iamf" deliverable needs AOMedia iamf-tools (github.com/AOMediaCodec/iamf-tools): '
                         'build its encoder_main and set IAMF_ENCODER to that path. No IAMF encoder was found, so '
                         'no file was written')
    proc = subprocess.run([exe, f'--adm_filename={adm_path}', f'--output_iamf_directory={work}'],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise ValueError(f'iamf-tools failed ({proc.returncode}): {(proc.stderr or proc.stdout).strip()[-800:]}')
    made = sorted(glob.glob(os.path.join(work, '*.iamf')))
    if not made:
        raise ValueError('iamf-tools wrote no .iamf file: nothing was delivered')
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or '.', exist_ok=True)
    shutil.move(made[0], out_path)
    return out_path


def render_deliverable(score, stems, target_name, path, sr=44100, ctx=None, length_s=None):
    """Build one requested deliverable and write it. The target preset's `renderer` names the route.

    `length_s` is the length of the certified master: every format that is built on its own is conformed to it, so
    the files of one piece start and end together."""
    target = config.target(target_name) or {}
    renderer = target.get('renderer')
    rate = int(target.get('rate_hz') or sr)
    ceiling = target.get('true_peak_dbtp')
    subtype = str(target.get('subtype') or 'PCM_24')
    if renderer == 'spatial':
        from . import master
        audio = master.master(spatial_mix(score, stems, target_name, sr, ctx), score, target, sr,
                              mix=(ctx.mix if ctx is not None else None))
    elif renderer == 'binaural':
        audio = binaural_mix(score, stems, sr, ctx, target)
    elif renderer == 'mono':
        audio = mono_mix(score, stems, target, sr, ctx)
    elif renderer == 'hoa':
        audio = hoa_mix(score, stems, target, sr, ctx)
    elif renderer == 'adm':
        import json
        import os as _os
        from . import adm
        audio, bus = adm_mix(score, stems, target, sr, ctx)
        if length_s is not None:
            audio = conform_length(audio, round(float(length_s) * sr))
        audio = to_rate(audio, sr, rate, ceiling)   # rescales at the target rate, re-alarms its true peak
        measured = _scene_loudness(bus, audio, rate, score)
        out_path = adm.write(path, audio, rate, bus.xml(len(audio), rate, measured), bus.chna())
        report = bus.report(len(audio), rate)
        report.update({'format': 'BW64', 'file': str(out_path), 'true_peak_ceiling_dbtp': ceiling,
                       **measured,
                       'loudness_renderer': 'urn:rashee1997:music-generator:adm-stereo-fold',
                       'conform_ms': (None if length_s is None
                                      else float((len(audio) / float(rate) - float(length_s)) * 1000.0)),
                       'validation': 'scripts/spatial_engine/adm.py validate_file (structural; gate rows in '
                                     'scripts/spatial_gate.py). No third-party validator ran.'})
        with open(str(out_path) + '.adm_report.json', 'w', encoding='utf-8') as fh:
            json.dump(report, fh, indent=2)
        return out_path
    elif renderer == 'adm_speakers':
        import json
        from . import adm, master as _master
        layout_name = target.get('layout')
        audio = _master.master(spatial_mix(score, stems, target_name, sr, ctx), score, target, sr,
                               mix=(ctx.mix if ctx is not None else None))
        if length_s is not None:
            audio = conform_length(audio, round(float(length_s) * sr))
        audio = to_rate(audio, sr, rate, ceiling)
        bed = adm.SpeakerBed(layout_name, rate, score)
        measured = dict(integrated_lufs=float(_master.programme_lufs(audio, layout_name, rate, target)[0]),
                        max_true_peak_dbtp=float(max(_master.channel_peaks(audio, rate))))
        out_path = adm.write(path, audio, rate, bed.xml(len(audio), rate, measured), bed.chna())
        report = bed.report(len(audio), rate)
        report.update({'format': 'BW64', 'file': str(out_path), 'true_peak_ceiling_dbtp': ceiling,
                       'integrated_lufs': measured['integrated_lufs'], 'max_true_peak_dbtp': measured['max_true_peak_dbtp'],
                       'conform_ms': (None if length_s is None
                                      else float((len(audio) / float(rate) - float(length_s)) * 1000.0)),
                       'validation': 'scripts/spatial_engine/adm.py validate_file (structural). No third-party validator ran.'})
        with open(str(out_path) + '.adm_report.json', 'w', encoding='utf-8') as fh:
            json.dump(report, fh, indent=2)
        return out_path
    elif renderer == 'iamf':
        import json
        import os as _os
        import shutil
        import tempfile
        from . import adm
        audio, bus = adm_mix(score, stems, target, sr, ctx)
        if length_s is not None:
            audio = conform_length(audio, round(float(length_s) * sr))
        audio = to_rate(audio, sr, rate, ceiling)
        measured = _scene_loudness(bus, audio, rate, score)
        work = tempfile.mkdtemp(prefix='iamf_')
        adm_path = _os.path.join(work, 'master_adm.wav')
        adm.write(adm_path, audio, rate, bus.xml(len(audio), rate, measured), bus.chna())
        out_path = _iamf_encode(adm_path, path, work)
        report = bus.report(len(audio), rate)
        ok, note = _iamf_validate(out_path)
        report.update({'iamf_validated': ok, 'iamf_validation': note})
        report.update({'format': 'IAMF', 'file': str(out_path), 'encoder': iamf_encoder(),
                       **measured,
                       'conform_ms': (None if length_s is None
                                      else float((len(audio) / float(rate) - float(length_s)) * 1000.0)),
                       'validation': ('encoded by AOMedia iamf-tools from this engine\'s ADM BW64; the container was '
                                      'checked structurally here' + (f'; {note}' if ok is not None else f'; {note}'))})
        with open(str(out_path) + '.iamf_report.json', 'w', encoding='utf-8') as fh:
            json.dump(report, fh, indent=2)
        shutil.rmtree(work, ignore_errors=True)
        return out_path
    elif renderer == 'mix_master':
        import mixer
        mixer.mix_and_master(score, stems, path, sr=sr, ctx=ctx)
        if rate != sr:                         # the certified master, resampled: nothing else about it changes
            import soundfile as sf
            info = sf.info(path)
            write(path, to_rate(sf.read(path, always_2d=True, dtype='float32')[0], sr, rate, ceiling), rate,
                  subtype=info.subtype)
        if target.get('dynamics'):             # one device: the master with that device's loudness range
            import soundfile as sf
            from mix_engine import device_dynamics
            from . import master as _master
            audio, file_rate = sf.read(path, always_2d=True, dtype='float32')
            info = sf.info(path)
            y, rep = device_dynamics.render(audio, file_rate, target['dynamics'])
            over = max(_master.channel_peaks(y, file_rate)) - float(ceiling if ceiling is not None else -1.5)
            if over > 0.0:
                y = y * np.float32(10.0 ** (-(over + 0.05) / 20.0))
            print(f"  [render] {target_name}: loudness range {rep['lra_in']} -> {rep['lra_out']} LU "
                  f"(limit {rep['lra_target']}, ratio {rep['ratio']})"
                  + (': still over, max_boost_db / max_cut_db / max_ratio stopped the curve'
                     if rep['lra_out'] > rep['lra_target'] else ''))
            write(path, y, file_rate, subtype=info.subtype)
        if target.get('xtc'):                  # one known speaker pair: the master with its crosstalk cancelled
            import soundfile as sf
            from mix_engine import stereo_cues
            from . import master as _master
            audio, file_rate = sf.read(path, always_2d=True, dtype='float32')
            info = sf.info(path)
            y = stereo_cues.xtc(audio, file_rate, target['xtc'])
            over = max(_master.channel_peaks(y, file_rate)) - float(ceiling if ceiling is not None else -1.5)
            if over > 0.0:
                y = y * np.float32(10.0 ** (-(over + 0.05) / 20.0))
            write(path, y, file_rate, subtype=info.subtype)
        return path
    else:
        raise ValueError(f'deliverable "{target_name}" names renderer {renderer!r}, which the engine does not have')
    if length_s is not None:
        audio = conform_length(audio, round(float(length_s) * sr))
    write(path, to_rate(audio, sr, rate, ceiling), rate, subtype=subtype)
    return path
