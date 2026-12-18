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
"""sfz_render.py - play a track through an SFZ library (sfizz_render) and return a stereo stem.

A track plays through SFZ when its instrument is "sfz:<library>/<patch>", or its instrument preset (or the track) carries an
"sfz" block:

    "sfz": {"library": "sso", "patch": "Strings - Notation/1st Violins Legato",
            "cc": "expression",            # which controller carries the dynamics curve: expression (CC11), volume (CC7), modwheel (CC1), none
            "note_dyn": {"hold_decay_db": 1.5, "release_db": 2.5, "release_s": 0.12},   # per-note arch on a monophonic line; false to switch off
            "controls": {"21": 50},        # constant controllers sent at t=0 (e.g. the library's own vibrato knob)
            "bend_wander_cents": 0.0,      # per-note pitch-bend wander sigma (cents); 0 = off. Mono lines only (MIDI bend is per-channel)
            "bend_wander_seed": 1234,     # seed for the wander draw, so the same score renders the same wander
            "layer_span": "trim",          # place the part on the patch's velocity layers: "trim" (widen until the extremes clear the nearest seam), "span" (rewrite onto the outer edges), false
            "layer_span_margin": 2.0,     # how far inside the outer layers a stretched part stays
            "layer_span_hysteresis": 2.5, # velocities this close to a layer seam are pushed to one side, so adjacent notes cannot flip sample
            "keyswitches": {"pizz": 36},   # articulation name (a note's "art") -> key-switch note, for KS patches
            "legato_overlap_s": 0.04,      # legato patches: each note ends this long after the next starts
            "tail_s": 3.0,                 # room for the release to ring out
            "trim_db": 0.0,                # level of the stem (the library's own level differs from the GM bank)
            "fallback": null}              # "gm": play the GM SoundFont instead when the library is missing (reported, never silent)

Humanization (timing, velocity) happens before this, in render_natural, exactly as for the GM path. Dynamics become controller curves.
Nothing here is random: the same score gives the same samples (sfizz_render is reproducible, measured).
"""
import bisect
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import sfz_libs

CC_NUMBERS = {'expression': 11, 'volume': 7, 'modwheel': 1, 'none': None}
CC_STEP_S = 0.015

# The per-note dynamics arch of a monophonic line. A written dynamics arc says what the phrase does; it cannot say
# that a held note loses a little support as it sustains and lets go at its end. A sustaining player varies the
# dynamic level while the note is sounding, which is what CC crossfades model in a library (sfzformat.com,
# "Sustained note basics"). No measurement fixes these numbers yet, so they are starting values, small enough
# to stay under the note-to-note spread the humanizer already writes (vel_sigma 5 on a 127 scale).
NOTE_DYN_KEYS = ('enabled', 'hold_decay_db', 'release_db', 'release_s', 'phrase_gap_s')
NOTE_DYN = dict(enabled=True, hold_decay_db=1.5, release_db=2.5, release_s=0.12, phrase_gap_s=0.15)


def note_dyn(blk):
    """The per-note dynamics arch for a monophonic SFZ line, or None when it is switched off.

    One MIDI channel carries the whole track, so a note-level CC curve shapes every sounding note at once: on a chord
    it would be a global level move, not phrasing. It is therefore applied only to a single line. Unknown keys are an
    error, like every other preset block.
    """
    raw = (blk or {}).get('note_dyn')
    if raw is None:
        cfg = dict(NOTE_DYN)
    elif isinstance(raw, bool):
        cfg = dict(NOTE_DYN, enabled=bool(raw))
    elif isinstance(raw, dict):
        unknown = sorted(set(raw) - set(NOTE_DYN_KEYS))
        if unknown:
            raise ValueError(f'note_dyn takes only {", ".join(NOTE_DYN_KEYS)} (got {", ".join(unknown)})')
        cfg = dict(NOTE_DYN, **raw)
    else:
        raise ValueError(f'note_dyn must be true, false or an object, got {raw!r}')
    return cfg if cfg.get('enabled') else None


def _mono_line(ev, ends, tol=0.06):
    """True when no note is still sounding after the next one starts (a legato overlap of <= 60 ms is allowed): the
    case where one CC curve can describe a single line's phrasing."""
    order = sorted(range(len(ev)), key=lambda i: float(ev[i]['t']))
    for a, b in zip(order, order[1:]):
        if float(ends[a]) > float(ev[b]['t']) + tol:
            return False
    return True


def note_arch(ev, ends, cfg, times):
    """Multiplier per CC step for a monophonic line: a slow loss of support across each note and a taper at its end.

    `hold_decay_db` falls linearly (in dB) over the note, a player easing off rather than holding a fixed pressure;
    `release_db` is an extra fall over the last `release_s` before the note ends. Both are relative to the written
    dynamics, so a crescendo still happens; a short note keeps nearly all of its level. The taper is a phrase end: it
    is applied only when nothing follows the note for `phrase_gap_s`, so a continuous line is not ducked before every
    new note (a bow that keeps moving does not let go).
    """
    times = np.asarray(times, float)
    a = np.ones(len(times), float)
    if not len(times) or cfg is None:
        return a
    hold = float(cfg.get('hold_decay_db', 0.0))
    rel_db = float(cfg.get('release_db', 0.0))
    rel_s = max(0.0, float(cfg.get('release_s', 0.0)))
    gap_s = max(0.0, float(cfg.get('phrase_gap_s', 0.0)))
    order = sorted(range(len(ev)), key=lambda i: float(ev[i]['t']))
    nxt = {i: (float(ev[order[k + 1]]['t']) if k + 1 < len(order) else None) for k, i in enumerate(order)}
    for i, (e, end) in enumerate(zip(ev, ends)):
        t0 = float(e['t'])
        t1 = float(end)
        if t1 <= t0:
            continue
        sel = (times >= t0) & (times < t1)
        if not sel.any():
            continue
        age = times[sel] - t0
        dur = t1 - t0
        fall = 10.0 ** (-hold * np.clip(age / dur, 0.0, 1.0) / 20.0) if hold else np.ones(age.size)
        after = nxt.get(i)
        phrase_end = after is None or (after - t1) > gap_s
        if rel_db and rel_s > 0 and phrase_end:
            taper = np.clip((age - max(dur - rel_s, 0.0)) / rel_s, 0.0, 1.0)
            fall = fall * 10.0 ** (-rel_db * taper / 20.0)
        a[sel] *= fall
    return a


BEND_WANDER_KEYS = ('bend_wander_cents', 'bend_wander_seed')

# Every key an `sfz` block may carry (A0 schema): the set is the one place the engine's knobs are named, so the
# preset validator, the mixer guides and the agent instructions can never disagree about them. Each row is
# (type, lo, hi, default, unit, doc); lo/hi of None mean unbounded. Unknown keys are a warning for an adopted
# (old) project and an error otherwise (see `check_block_keys`), which is PREFLIGHT.md's 'these days it errors'.
BLOCK_KEYS = {
    'library': ('str', None, None, None, '', 'SFZ library name (the sfzlib preset)'),
    'patch': ('str', None, None, None, '', 'Patch inside the library (with or without .sfz)'),
    'engine': ('str', None, None, 'sfz_rs', '', 'Which engine plays it: sfz_rs (Rust, default), sfizz, sfz_py, sfz_cpu'),
    'play': ('object', None, None, None, '', 'Playback options: interp, python_voice, loop, layer (see sfz_py.play_options)'),
    'cc': ('str', None, None, 'expression', '', 'CC that carries the dynamics curve: expression (CC11), volume (CC7), modwheel (CC1), none'),
    'note_dyn': ('object', None, None, None, '', 'Per-note dynamics arch for a monophonic line (NOTE_DYN_KEYS); false switches it off'),
    'controls': ('object', None, None, None, '', 'Constant controllers sent at t=0: {"21": 50}'),
    'cc_curves': ('object', None, None, None, '', 'Track-level CC curves over time (points per controller)'),
    'bend_wander_cents': ('float', 0.0, 50.0, 0.0, 'cents', 'Per-note pitch-bend wander sigma; 0 is off'),
    'bend_wander_seed': ('int', 0, None, 1234, '', 'Seed for the wander draw (same score, same wander)'),
    'layer_span': ('str', None, None, 'trim', '', 'Place the part on the patch velocity layers: trim, span or false'),
    'layer_span_margin': ('float', 0.0, 20.0, 2.0, '', 'How far inside the outer layers a stretched part stays'),
    'layer_span_hysteresis': ('float', 0.0, 20.0, 2.5, '', 'Velocities this close to a layer seam are pushed one side'),
    'keyswitches': ('object', None, None, None, '', 'Articulation name (a note art) -> key-switch note'),
    'articulations': ('object', None, None, None, '', 'Map of articulation name -> patch (instrument preset or track)'),
    'articulation_default': ('str', None, None, None, '', 'Articulation used for notes without an art'),
    'legato_overlap_s': ('float', 0.0, 1.0, 0.04, 's', 'Legato patches: each note ends this long after the next starts'),
    'tail_s': ('float', 0.0, 60.0, 3.0, 's', 'Room for the release to ring out after the last note'),
    'trim_db': ('float', -36.0, 12.0, 0.0, 'dB', 'Level of the stem'),
    'fallback': ('str', None, None, None, '', '"gm": play the GM SoundFont when the library is missing (reported, never silent)'),
    'alternatives': ('array', None, None, None, '', 'Other libraries/patches this block may fall back to, in order'),
    'seed': ('int', 0, None, None, '', 'Round-robin / divisi draw seed'),
    'rr_seed': ('int', 0, None, None, '', 'Round-robin draw seed'),
    'divisi': ('object', None, None, None, '', 'Multiple players: players, spread_cents, spread_ms, vel_spread, seed, drift_cents, decorrelate, seat_width_m'),
    'phase_align': ('bool', None, None, False, '', 'Phase-align crossfaded layers before mixing (sfz_py path)'),
    'swell_blend': ('bool', None, None, False, '', 'Swell blend across layers (sfz_py path)'),
    'dc_hp_hz': ('float', 0.0, 500.0, None, 'Hz', 'DC-offset high-pass on the stem'),
    'slur_overlap_s': ('float', 0.0, 1.0, None, 's', 'Slur: overlap of joined notes'),
    'slur_glide_s': ('float', 0.0, 1.0, None, 's', 'Slur: glide time between joined notes'),
    'slur_glide_cents': ('float', 0.0, 2400.0, None, 'cents', 'Slur: glide distance'),
    'slur_vel_scale': ('float', 0.0, 2.0, None, '', 'Slur: velocity scale of the joined note'),
    'slur_fade_s': ('float', 0.0, 1.0, None, 's', 'Slur: crossfade time'),
    'slur_fade_off': ('bool', None, None, None, '', 'Slur: fade the old voice out'),
    'slur_fade_floor': ('float', 0.0, 1.0, None, '', 'Slur: minimum fade gain'),
    'attack_fade_s': ('float', 0.0, 1.0, 0.0, 's', 'Fade in at each note attack'),
    'instrument': ('str', None, None, None, '', 'Instrument name (when the block sits on the track)'),
    'player': ('object', None, None, None, '', 'Player movement stage: {vibrato, attack, release_dip_cents, legato} (A7); false disables it'),
    'spectral': ('object', None, None, None, '', 'Spectral dynamics: {on, tilt_db, brass_drive} (B4)'),
    'vel_xfade': ('int', 0, 20, 0, 'vel steps', 'Velocity-layer seam smoothing band (B5); 0 off'),
    'blend': ('object', None, None, None, '', 'Second library/patch blended under the main one (B6): {library, patch, mix, trim_db}'),
    'formant_fix': ('bool', None, None, False, '', 'Formant-keeping pitch correction on transposed samples (B9)'),
    'release_ring': ('bool', None, None, False, '', 'Release ring (modal) after note-off (B10)'),
    'player_noise_db': ('float', -90.0, 0.0, None, 'dB', 'Player noise bed level (B10); null off'),
}


def check_block_keys(blk, where='sfz', adopted=False):
    """Unknown keys in an `sfz` block as sentences (A0): a warning for an adopted old project, an error otherwise.
    Knows BLOCK_KEYS and nothing else; the engines keep their own checks for the values."""
    out = []
    if not isinstance(blk, dict):
        return out
    known = set(BLOCK_KEYS)
    for k in blk:
        if k not in known:
            level = 'warning (ignored, old project)' if adopted else 'error'
            out.append(f'{where}: {level}: unknown key "{k}" in sfz block')
    return out


def _register_fields():
    try:
        import preset_schema
        preset_schema.register_fields('sfz', [dict(path=k, type=v[0], range=([v[1], v[2]] if v[1] is not None or v[2] is not None else None),
                                               default=v[3], unit=v[4], doc=v[5]) for k, v in BLOCK_KEYS.items()])
    except Exception:
        pass


_register_fields()


def _bend_units(cents):
    """Cents -> pretty_midi pitch-bend units (+-200 cents = +-8192)."""
    return int(np.clip(round(float(cents) / 200.0 * 8192.0), -8192, 8191))


def _bend_wander(n, sigma_cents, seed):
    """Deterministic per-note bend wander (cents), unit-variance shaped, clipped at 3 sigma.

    A recorded library's vibrato is baked into every take, so two written notes at the
    same pitch are byte-identical. This is the honest stand-in the engine can offer
    without a second take: a small intonation wander per onset (the humanizer's own
    ``tune_drift_cents`` already does this at phrase level; this adds note level).
    It is a *detune* wander, not a vibrato LFO -- said, not faked.
    """
    n = int(n)
    if n <= 0 or not sigma_cents:
        return np.zeros(n)
    rng = np.random.default_rng(int(seed) if seed is not None else 1234)
    w = rng.standard_normal(n) * float(sigma_cents)
    return np.clip(w, -3.0 * float(sigma_cents), 3.0 * float(sigma_cents))


class SfzUnavailable(RuntimeError):
    """The library, patch or engine is missing. The message says the command that fixes it."""


def block_of(raw_inst, tr, inst_cfg):
    """The sfz block for a track, or None. `sfz:<library>/<patch>` is shorthand for {library, patch}."""
    if raw_inst.startswith('sfz:'):
        lib, _, patch = raw_inst[4:].partition('/')
        return dict(tr.get('sfz') or {}, library=lib, patch=patch)
    blk = tr.get('sfz') or ((inst_cfg or {}).get('sfz'))
    return dict(blk) if blk else None


def resolve(blk, project=None):
    """(engine path, sfz path) or SfzUnavailable."""
    try:
        sfz = sfz_libs.find_patch(blk['library'], blk['patch'], project)
    except (LookupError, SystemExit) as ex:
        raise SfzUnavailable(str(ex))
    exe = sfz_libs.find_engine(project)
    if not exe:
        raise SfzUnavailable('the sfizz engine is not installed. Run: sfz_libs.py engine --project <project>')
    return exe, sfz


LEAD_S = 0.05          # controllers go out first: a note that starts on the same tick as its controller can sound before it applies
TRACK_HEADROOM_S = 120.0   # a fixed allowance on top of the length-proportional budget below (library load, disk cache cold)
RENDER_SLOWDOWN = 6.0      # q=10 measures ~0.3x realtime; 6x is the point where a stuck engine is reported, not waited on


_LAYER_CACHE = {}


def patch_layers(patch_path):
    """[(lovel, hivel), ...] of a patch, cached by path+mtime (None when unreadable)."""
    if not patch_path:
        return None
    try:
        key = (str(patch_path), os.path.getmtime(patch_path))
    except OSError:
        return None
    if key in _LAYER_CACHE:
        return _LAYER_CACHE[key]
    try:
        import sfz_layers
        layers, _rr = sfz_layers.parse_layers(patch_path)
    except Exception:
        layers = None
    if len(_LAYER_CACHE) > 256:
        _LAYER_CACHE.clear()
    _LAYER_CACHE[key] = layers
    return layers


def _has_own_legato(patch_path):
    """A5: the patch carries its own `trigger=first`/`legato` regions (SSO Legato), so it chooses its joins."""
    if not patch_path:
        return False
    try:
        import sfz_py
        patch = sfz_py.parse_patch(patch_path)
    except Exception:
        return False
    return any(r.get('sample') is not None and r.get('trigger') in ('first', 'legato') for r in patch.regions)


def midi_for(ev, offs, blk, dyn_level, patch_name, lead=0.0, patch_path=None):
    """pretty_midi object for the humanized events. ev: dicts with t (s), p, v (1-127), art. offs: note-off times (s).
    `lead` shifts every note and curve later by that many seconds (the caller trims it from the audio).
    `patch_path` is the .sfz being played, so a part can be placed on the patch's velocity layers."""
    import pretty_midi
    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    pm._layer_span = None
    inst = pretty_midi.Instrument(0)
    ev = [dict(e, t=e['t'] + lead) for e in ev]
    offs = [float(o) + lead for o in offs]
    ccn = CC_NUMBERS.get(str(blk.get('cc', 'expression')), 11)
    for num, val in (blk.get('controls') or {}).items():
        inst.control_changes.append(pretty_midi.ControlChange(int(num), int(val), 0.0))
    ks = blk.get('keyswitches') or {}
    overlap = float(blk.get('legato_overlap_s', 0.04))
    pname = patch_name.lower()
    patch_legato = 'legato' in pname and overlap > 0
    per_note = any('art' in e for e in ev)
    # Slurred legato (CHECKLIST.md section 3b): consecutive notes with art "legato" are one bow stroke. Only on bowed/blown sustaining patches.
    # A5: a patch with its own `trigger=first`/`legato` regions (SSO Legato) picks its transitions itself: the slur
    # join stays out and the patch's legato overlap (`patch_legato` below) hands it the held previous note.
    own_legato = _has_own_legato(patch_path)
    _player = blk.get('player')
    _modelled_legato = (_player == 'modelled'
                        or (isinstance(_player, dict) and _player.get('legato') == 'modelled'))
    slur_ok = per_note and not own_legato and not any(w in pname for w in ('staccato', 'marcato', 'pizz', 'tremolo', 'spiccato', 'col legno', 'harmonics'))
    slur_ov = float(blk.get('slur_overlap_s', 0.025))                    # 20-30 ms into the next note's attack
    slur_ov_map = {}
    glide_c = float(blk.get('slur_glide_cents', -20.0))                  # tiny pitch glide into a slurred note
    glide_s = float(blk.get('slur_glide_s', 0.04))
    soft_v = float(blk.get('slur_vel_scale', 0.88))                      # the rosin bite of a slurred note is softer
    starts = sorted(set(round(e['t'], 4) for e in ev))
    # Onsets per pitch, so no note-off can reach a later note of the same pitch. sfizz hands an off that lands at or
    # after the next same-pitch note-on to the note that just started, and the retrigger comes back silent: measured
    # -84 dBFS on a p69 -> p69 repeat 100 ms inside the first note, against -51 dBFS with a clear gap and -54 dBFS for
    # p69 -> p70 at the same spacing. Velocity makes no difference, the pitch repeat alone decides.
    onsets_by_pitch = {}
    for _e in ev:
        onsets_by_pitch.setdefault(int(_e['p']), []).append(float(_e['t']))
    pitch_sorted = {p: all(a <= b for a, b in zip(v, v[1:])) for p, v in onsets_by_pitch.items()}
    last_art = None
    slurred_in = [False] * len(ev)                                       # note j continues a slur begun earlier
    slur_next = {}                                                       # note i -> the note it slurs into
    if slur_ok:
        order = sorted(range(len(ev)), key=lambda i: ev[i]['t'])
        for a_i, b_i in zip(order, order[1:]):
            if ev[a_i].get('art') == 'legato' and ev[b_i].get('art') == 'legato' and ev[b_i]['t'] > ev[a_i]['t'] + 0.01                     and ev[b_i]['t'] - float(offs[a_i]) < 0.15:
                slurred_in[b_i] = True
                slur_next[a_i] = b_i
                if _modelled_legato:
                    interval = abs(int(ev[b_i]['p']) - int(ev[a_i]['p']))
                    # joint time: 40 ms (step) up to 120 ms (octave+), shortened by tempo (assume 120 bpm baseline)
                    joint_ms = 40.0 + (120.0 - 40.0) * min(1.0, interval / 12.0)
                    slur_ov_map[a_i] = joint_ms / 1000.0
    pm._slur_onsets = []

    # Per-note bend wander (mono lines only: pitch bend is a channel, not a voice, so a
    # chord would bend its ringing notes too). Deterministic in ev order.
    _bw_sigma = float(blk.get('bend_wander_cents', 0.0) or 0.0)
    _bw = _bend_wander(len(ev), _bw_sigma, blk.get('bend_wander_seed', 1234)) if _bw_sigma > 0 and _is_mono(ev) else np.zeros(len(ev))
    # Velocity layers (sfz block or preset): the written and humanized dynamic range is
    # stretched across the patch's layers and kept clear of their seams, so a two-layer
    # string patch actually changes timbre instead of playing one layer at every dynamic.
    base_vel = [float(e['v']) for e in ev]
    span_info = None
    _mode = blk.get('layer_span')
    if _mode:
        _layers = patch_layers(patch_path or blk.get('patch'))
        if _layers and len(_layers) > 1:
            import sfz_layers
            _mode = str(_mode) if not isinstance(_mode, bool) else str(blk.get('layer_span_mode') or 'trim')
            if _mode not in ('trim', 'span'):
                _mode = 'trim'
            _proj, _k, _pushed = sfz_layers.project_velocities(
                base_vel, _layers, margin=float(blk.get('layer_span_margin', 2.0)),
                hysteresis=float(blk.get('layer_span_hysteresis', 2.5)), mode=_mode)
            base_vel = _proj
            span_info = dict(mode=_mode, layers=len(_layers), k=round(float(_k), 3),
                             pushed=int(_pushed), vmin=round(min(_proj), 1), vmax=round(max(_proj), 1))
            pm._layer_span = span_info
    ends = []                                                            # the off actually sent per note (after legato/trims)
    for j, e in enumerate(ev):
        off = float(offs[j])
        if slur_ok:
            if j in slur_next:
                _ov = slur_ov_map.get(j, slur_ov)
                off = ev[slur_next[j]]['t'] + _ov
        elif patch_legato:                                 # old behaviour: the patch name decides (scores with no per-note "art")
            k = bisect.bisect_right(starts, e['t'] + 0.01)      # `starts` is sorted: the first onset after this note
            if k < len(starts) and starts[k] - off < 0.15:
                off = starts[k] + overlap
        same = onsets_by_pitch.get(int(e['p']), ())
        k = bisect.bisect_right(same, e['t'] + 0.01) if pitch_sorted[int(e['p'])] else None
        if k is None:                                      # onsets not in time order: the first listed one, as before
            later_same = [s for s in same if s > e['t'] + 0.01]
            nxt_same = later_same[0] if later_same else None
        else:
            nxt_same = same[k] if k < len(same) else None
        if nxt_same is not None and off > nxt_same - 0.01:
            off = nxt_same - 0.01
        art = e.get('art')
        if art in ks and art != last_art:
            inst.notes.append(pretty_midi.Note(velocity=100, pitch=int(ks[art]), start=max(0.0, e['t'] - 0.05), end=e['t'] - 0.01 if e['t'] > 0.06 else 0.01))
            last_art = art
        vel = base_vel[j] * (soft_v if slurred_in[j] else 1.0)
        kw_note = e.get('kw') if isinstance(e.get('kw'), dict) else {}
        # Total static bend: the humanizer's intonation ('c' cents, phrase drift + just
        # intonation + high-sharp) reaches sfizz here; sfz_py already read 'c' itself,
        # the binary path dropped it. Plus any explicit kw bend and the note wander.
        _bc_total = float(e.get('c', 0.0) or 0.0) + float(kw_note.get('bend_cents', 0.0) or 0.0) + float(_bw[j])
        if _bc_total:
            inst.pitch_bends.append(pretty_midi.PitchBend(_bend_units(_bc_total), float(e['t'])))
        _gl = float(e.get('gl', 0.0) or 0.0)
        if _gl:
            _gs = float(np.clip(float(e.get('gs', 0.14) or 0.14), 0.02, 0.5))
            for _k in range(5):
                inst.pitch_bends.append(pretty_midi.PitchBend(_bend_units(_bc_total - _gl * (1.0 - _k / 4.0)), float(e['t']) + _k * _gs / 4.0))
        if kw_note.get('cc11') is not None:
            inst.control_changes.append(pretty_midi.ControlChange(11, int(np.clip(round(float(kw_note['cc11'])), 1, 127)), float(e['t'])))
        if slurred_in[j]:
            pm._slur_onsets.append(float(e['t']))
            if glide_c and glide_s > 0:                    # -20 cents falling to 0 over 40 ms; a bend of +-200 cents is 8192 units
                for k in range(5):
                    inst.pitch_bends.append(pretty_midi.PitchBend(int(round(glide_c / 200.0 * 8192.0 * (1 - k / 4.0))), float(e['t']) + k * glide_s / 4.0))
        end_j = max(off, float(e['t']) + 0.02)
        ends.append(end_j)
        inst.notes.append(pretty_midi.Note(velocity=int(np.clip(round(vel), 1, 127)), pitch=int(e['p']), start=float(e['t']), end=end_j))
    t_end = max((n.end for n in inst.notes), default=0.0)
    if ccn is not None:
        nd = note_dyn(blk)
        grid = np.arange(0.0, t_end + 0.01, CC_STEP_S)
        arch = note_arch(ev, ends, nd, grid) if nd is not None and _mono_line(ev, ends) else None
        last = None
        also_cc1 = bool(blk.get('cc1_crossfade')) and ccn != 1
        for k, t in enumerate(grid):
            level = float(dyn_level(max(0.0, t - lead)))
            if arch is not None:
                level *= float(arch[k])
            v = int(np.clip(round(level * 127.0), 1, 127))
            if v != last:
                inst.control_changes.append(pretty_midi.ControlChange(ccn, v, float(t)))
                if also_cc1:
                    inst.control_changes.append(pretty_midi.ControlChange(1, v, float(t)))
                last = v
    inst.control_changes.append(pretty_midi.ControlChange(64, 0, t_end + float(blk.get('tail_s', 3.0))))   # sustain-off marker: keeps the render open for the release
    pm.instruments.append(inst)
    return pm


def _is_mono(ev, tol=0.03):
    """True when no two notes start together (a single line), so a gain ramp at a note start cannot touch another voice."""
    ts = sorted(round(e['t'], 3) for e in ev)
    return all(b - a > tol for a, b in zip(ts, ts[1:]))


# A score's articulation word -> the names a library's `articulations` map may use for it, best first. The last
# resort for any word is the instrument's default patch.
ART_ALIASES = {
    'sustain': ('sustain', 'sus', 'arco', 'legato', 'long'),
    'legato': ('legato', 'sustain', 'sus', 'arco', 'long'),
    'long': ('sustain', 'legato', 'long'),
    'staccato': ('staccato', 'spiccato', 'stac', 'short'),
    'spiccato': ('spiccato', 'staccato', 'short'),
    'short': ('staccato', 'spiccato', 'short'),
    'marcato': ('marcato', 'staccato', 'spiccato', 'accent'),
    'accent': ('marcato', 'staccato', 'accent'),
    'pizz': ('pizz', 'pizzicato'),
    'pizzicato': ('pizz', 'pizzicato'),
    'tremolo': ('tremolo', 'trem', 'roll'),
    'trem': ('tremolo', 'trem', 'roll'),
    'roll': ('roll', 'tremolo'),
    'muted': ('muted', 'mute', 'con_sordino', 'stopped'),
    'stopped': ('stopped', 'muted', 'mute'),
    'soft': ('sustain_soft', 'sustain'),
    'sustain_soft': ('sustain_soft', 'sustain'),
    'damped': ('staccato', 'spiccato', 'pizz'),
}


def patch_for_art(arts, art, default):
    """The patch a note's `art` plays from an instrument's `articulations` map, or the default patch."""
    if not art:
        return arts.get(default) or next(iter(arts.values()))
    a = str(art).strip().lower()
    for name in (a,) + ART_ALIASES.get(a, ()):
        if name in arts:
            return arts[name]
    return arts.get(default) or next(iter(arts.values()))


def expand_block(blk):
    """A track's sfz block with its library's data folded in: `instrument` resolves to a default patch and an
    `articulations` map, and the library's (then the instrument's) `play` defaults sit under the block's own `play`.
    A block with neither is returned unchanged, so every existing score plays exactly as before."""
    blk = dict(blk)
    entry = sfz_libs.registry().get(str(blk.get('library', '')).lower()) or {}
    inst = None
    if blk.get('instrument'):
        inst = (entry.get('instruments') or {}).get(blk['instrument'])
        if inst is None:
            raise SfzUnavailable(f'library {blk.get("library")} has no instrument "{blk["instrument"]}". '
                                 f'Known: {sorted(entry.get("instruments") or {})}')
        arts = dict(inst['articulations'])
        arts.update(blk.get('articulations') or {})
        blk['articulations'] = arts
        default = inst.get('default', next(iter(inst['articulations'])))
        blk.setdefault('patch', arts.get(default))
        blk.setdefault('articulation_default', default)
        if 'trim_db' in inst:
            blk.setdefault('trim_db', inst['trim_db'])
    play = dict(entry.get('play') or {})
    play.update((inst or {}).get('play') or {})
    play.update(blk.get('play') or {})
    if play:
        blk['play'] = play
    return blk


def _base_bpm(tm):
    if tm is None:
        return 120.0
    bp = getattr(tm, 'base_bpm', None)
    if bp is None:
        return 120.0
    try:
        arr = np.asarray(bp)
        if arr.ndim > 0:
            return float(arr.reshape(-1)[0])
        return float(arr)
    except Exception:
        return 120.0


def _allpass_decorrelate(x, seed=0, stages=4):
    """Short all-pass chain (4 stages, random coefficients, seeded) to decorrelate a reused sample."""
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        return np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = x.reshape(-1, 1)
    x = x.copy()
    rng = np.random.default_rng(int(seed))
    try:
        from scipy.signal import lfilter
        have_lf = True
    except Exception:
        have_lf = False
    for _ in range(int(stages)):
        a = float(rng.uniform(-0.7, 0.7))
        for c in range(x.shape[1]):
            if have_lf:
                x[:, c] = lfilter([a, 1.0], [1.0, a], x[:, c])
            else:
                y = np.zeros_like(x[:, c])
                px = 0.0
                py = 0.0
                for n in range(len(x)):
                    xn = float(x[n, c])
                    yn = a * xn + px - a * py
                    y[n] = yn
                    px = xn
                    py = yn
                x[:, c] = y
    return x.astype(np.float32)


def _pitch_shift_stem(x, cents, sr):
    """Tiny pitch shift (cents) via resampling, to decorrelate players reusing one sample."""
    x = np.asarray(x, dtype=np.float32)
    if x.size == 0 or not cents:
        return x
    factor = 2.0 ** (float(cents) / 1200.0)
    n = len(x)
    out = np.zeros_like(x)
    idx = np.arange(n, dtype=np.float64) / factor
    i0 = np.floor(idx).astype(np.int64)
    i1 = np.clip(i0 + 1, 0, n - 1)
    i0 = np.clip(i0, 0, n - 1)
    frac = (idx - np.floor(idx)).astype(np.float64)
    for c in range(x.shape[1]):
        a = x[i0, c].astype(np.float64)
        b = x[i1, c].astype(np.float64)
        out[:, c] = ((1.0 - frac) * a + frac * b).astype(np.float32)
    return out


def _apply_pan(x, pan):
    x = np.asarray(x, dtype=np.float32).copy()
    if x.size == 0:
        return x
    if x.ndim == 1:
        x = x.reshape(-1, 1)
    pan = float(np.clip(pan, -1.0, 1.0))
    angle = (pan + 1.0) * np.pi / 4.0
    gL = float(np.cos(angle))
    gR = float(np.sin(angle))
    if x.shape[1] >= 2:
        x[:, 0] = x[:, 0] * gL
        x[:, 1] = x[:, 1] * gR
    elif x.shape[1] == 1:
        x[:, 0] = x[:, 0] * 0.5 * (gL + gR)
    return x


_LAST_DIVISI_STEMS = []


def _render_core(ev, offs, tm, blk, dyn_level, sr, project=None, quality=10, polyphony=256, stems=False):
    """Stereo float32 stem for one track (no blend handling). Raises SfzUnavailable when the library or engine is missing."""
    global _LAST_DIVISI_STEMS
    blk = expand_block(blk)
    div = blk.get('divisi')
    if isinstance(div, dict) and int(div.get('players', 1)) >= 2:
        new_keys = ('drift_cents', 'decorrelate', 'seat_width_m')
        old_keys_only = not any(k in div for k in new_keys)
        if old_keys_only:
            players = min(6, int(div.get('players', 1)))
            sp_cents = float(div.get('spread_cents', 6.0))
            sp_ms = float(div.get('spread_ms', 14.0))
            sp_vel = float(div.get('vel_spread', 6.0))
            rng = np.random.default_rng(int(div.get('seed', 17)))
            base_blk = {k: v for k, v in blk.items() if k not in ('divisi', 'blend')}
            passes = []
            for pi in range(players):
                ev_p = []
                offs_p = []
                for idx_e, e in enumerate(ev):
                    dt = float(rng.normal(0.0, sp_ms / 1000.0))
                    t_new = max(0.0, float(e['t']) + dt)
                    dv = float(rng.normal(0.0, sp_vel))
                    dc = float(rng.normal(0.0, sp_cents))
                    kw_p = dict(e.get('kw') or {}) if isinstance(e.get('kw'), dict) else {}
                    kw_p['bend_cents'] = float(kw_p.get('bend_cents', 0.0)) + dc
                    ev_p.append(dict(e, t=t_new, v=float(np.clip(float(e['v']) + dv, 1.0, 127.0)), kw=kw_p))
                    offs_p.append(max(t_new + 0.02, float(offs[idx_e]) + dt))
                passes.append(_render_core(ev_p, offs_p, tm, base_blk, dyn_level, sr, project, quality, polyphony, False))
            n = max((len(p) for p in passes), default=0)
            y = np.zeros((n, 2), np.float32)
            gain = np.float32(1.0 / np.sqrt(players))
            for p in passes:
                y[:len(p)] += p * gain
            _LAST_DIVISI_STEMS = [np.array(p, copy=True) for p in passes]
            if stems:
                return y, _LAST_DIVISI_STEMS
            return y
        players = min(16, max(2, int(div.get('players', 2))))
        sp_cents = float(div.get('spread_cents', 6.0))
        sp_ms = float(div.get('spread_ms', 14.0))
        sp_vel = float(div.get('vel_spread', 6.0))
        drift_cents = float(div.get('drift_cents', 4.0) or 0.0)
        decorrelate = bool(div.get('decorrelate', True))
        seat_width_m = float(div.get('seat_width_m', 0.0) or 0.0)
        seed = int(div.get('seed', 17) or 17)
        rng = np.random.default_rng(seed)
        tempo = _base_bpm(tm)
        tempo_scale = 120.0 / max(tempo, 1.0)
        sd_ms = sp_ms * tempo_scale
        base_blk = {k: v for k, v in blk.items() if k not in ('divisi', 'blend')}
        note_times = np.array([float(e['t']) for e in ev], dtype=float)
        passes = []
        for pi in range(players):
            if len(ev) > 0 and drift_cents > 0:
                phase = float(rng.uniform(0.0, 2.0 * np.pi))
                freq = float(rng.uniform(0.1, 0.4))
                drift_series = drift_cents * np.sin(2.0 * np.pi * freq * note_times + phase)
            else:
                drift_series = np.zeros(len(ev))
            ev_p = []
            offs_p = []
            for idx_e, e in enumerate(ev):
                dt = float(rng.normal(0.0, sd_ms / 1000.0))
                t_new = max(0.0, float(e['t']) + dt)
                dv = float(rng.normal(0.0, sp_vel))
                dc = float(rng.normal(0.0, sp_cents))
                kw_p = dict(e.get('kw') or {}) if isinstance(e.get('kw'), dict) else {}
                total_drift = dc + float(drift_series[idx_e]) if len(drift_series) > idx_e else dc
                kw_p['bend_cents'] = float(kw_p.get('bend_cents', 0.0)) + total_drift
                ev_p.append(dict(e, t=t_new, v=float(np.clip(float(e['v']) + dv, 1.0, 127.0)), kw=kw_p))
                offs_p.append(max(t_new + 0.02, float(offs[idx_e]) + dt))
            stem = _render_core(ev_p, offs_p, tm, base_blk, dyn_level, sr, project, quality, polyphony, False)
            stem = np.asarray(stem, dtype=np.float32).copy()
            if decorrelate:
                stem = _allpass_decorrelate(stem, seed=seed * 997 + pi * 31 + 1, stages=4)
                pcents = float(rng.uniform(-10.0, 10.0))
                stem = _pitch_shift_stem(stem, pcents, sr)
            if seat_width_m != 0.0 and players > 1:
                pan = (pi / (players - 1) - 0.5) * 2.0
                stem = _apply_pan(stem, pan)
            passes.append(np.asarray(stem, dtype=np.float32))
        n = max((len(p) for p in passes), default=0)
        y = np.zeros((n, 2), np.float32)
        gain = np.float32(1.0 / np.sqrt(players))
        for p in passes:
            y[:len(p)] += p * gain
        _LAST_DIVISI_STEMS = [np.array(p, copy=True) for p in passes]
        if stems:
            return y, _LAST_DIVISI_STEMS
        return y
    arts = blk.get('articulations')
    if arts:
        default = blk.get('articulation_default') or next(iter(arts))
        groups = {}
        for i, e in enumerate(ev):
            groups.setdefault(patch_for_art(arts, e.get('art'), default), []).append(i)
        base = {k: v for k, v in blk.items() if k not in ('articulations', 'articulation_default', 'instrument', 'blend')}
        outs = []
        for patch, idx in groups.items():
            sub = _render_one([ev[i] for i in idx], [offs[i] for i in idx], tm, dict(base, patch=patch), dyn_level,
                              sr, project, quality, polyphony)
            outs.append(sub)
            print(f'  [sfz] {blk.get("library")}/{blk.get("instrument") or ""} {patch}: {len(idx)} notes', flush=True)
        n = max((len(o) for o in outs), default=0)
        y = np.zeros((n, 2), np.float32)
        for o in outs:
            y[:len(o)] += o
        return y
    return _render_one(ev, offs, tm, blk, dyn_level, sr, project, quality, polyphony)


def _onset_index(x, threshold=0.01):
    """Index of the first sample whose magnitude exceeds `threshold` (onset). 0 if none."""
    x = np.asarray(x)
    if x.size == 0:
        return 0
    env = np.max(np.abs(x), axis=1) if x.ndim == 2 else np.abs(x)
    idx = np.argmax(env > threshold)
    if not (env[idx] > threshold):
        return 0
    return int(idx)


def _blend_stems(main, blend, mix, sr):
    """Align `blend` to `main` by onset, check polarity, mix equal-power by `mix` (0=main, 1=blend)."""
    main = np.asarray(main, dtype=np.float32).copy()
    blend = np.asarray(blend, dtype=np.float32).copy()
    if main.ndim == 1:
        main = main.reshape(-1, 1)
    if blend.ndim == 1:
        blend = blend.reshape(-1, 1)
    if blend.shape[1] == 1 and main.shape[1] == 2:
        blend = np.repeat(blend, 2, axis=1)
    if main.shape[1] == 1 and blend.shape[1] == 2:
        main = np.repeat(main, 2, axis=1)
    n = max(len(main), len(blend))
    if len(main) < n:
        main = np.pad(main, ((0, n - len(main)), (0, 0)))
    if len(blend) < n:
        blend = np.pad(blend, ((0, n - len(blend)), (0, 0)))
    o_main = _onset_index(main)
    o_blend = _onset_index(blend)
    max_shift = max(1, int(round(0.005 * sr)))
    lag = int(np.clip(o_blend - o_main, -max_shift, max_shift))
    aligned = np.zeros_like(blend)
    if lag >= 0:
        if lag < n:
            aligned[:n - lag] = blend[lag:]
    else:
        sh = -lag
        if sh < n:
            aligned[sh:] = blend[:n - sh]
    # polarity check over the first 50 ms from the main onset
    win = min(int(round(0.05 * sr)), n - o_main)
    if win > 0:
        a = main[o_main:o_main + win].ravel().astype(np.float64)
        b = aligned[o_main:o_main + win].ravel().astype(np.float64)
        if float(np.dot(a, b)) < 0:
            aligned = -aligned
    mix = float(np.clip(mix, 0.0, 1.0))
    g_main = float(np.sqrt(max(0.0, 1.0 - mix)))
    g_blend = float(np.sqrt(mix))
    out = (main * g_main + aligned * g_blend).astype(np.float32)
    # restore original channel count shape if needed
    return out


def render(ev, offs, tm, blk, dyn_level, sr, project=None, quality=10, polyphony=256, stems=False):
    """Stereo float32 stem for one track. Handles `blend` (B6) on top of `_render_core`."""
    global _LAST_DIVISI_STEMS
    blk = dict(blk or {})
    blend_cfg = blk.pop('blend', None)
    y_main = _render_core(ev, offs, tm, blk, dyn_level, sr, project, quality, polyphony, False)
    if not isinstance(blend_cfg, dict):
        if stems:
            return y_main, list(_LAST_DIVISI_STEMS) if _LAST_DIVISI_STEMS else [np.array(y_main, copy=True)]
        return y_main
    bblk = dict(blk)
    if blend_cfg.get('library') is not None:
        bblk['library'] = blend_cfg['library']
    if blend_cfg.get('patch') is not None:
        bblk['patch'] = blend_cfg['patch']
    if 'trim_db' in blend_cfg:
        bblk['trim_db'] = blend_cfg['trim_db']
    bblk.pop('blend', None)
    try:
        y_blend = _render_core(ev, offs, tm, bblk, dyn_level, sr, project, quality, polyphony)
    except Exception:
        return y_main
    mix = float(blend_cfg.get('mix', 0.4))
    y_main = _blend_stems(y_main, y_blend, mix, sr)
    if stems:
        return y_main, list(_LAST_DIVISI_STEMS) if _LAST_DIVISI_STEMS else [np.array(y_main, copy=True)]
    return y_main


def _modelled_legato_noise(x, ev, blk, sr):
    """Add a band-passed noise burst (2-4 kHz, -30 dB) at slurred joints where bow == 'change', for modelled legato."""
    x = np.asarray(x)
    if x.size == 0:
        return x
    if x.ndim == 1:
        x = x.reshape(-1, 1)
    x = x.astype(np.float64).copy()
    order = sorted(range(len(ev)), key=lambda i: float(ev[i]['t']))
    slurs = []
    for a_i, b_i in zip(order, order[1:]):
        if ev[a_i].get('art') == 'legato' and ev[b_i].get('art') == 'legato' and float(ev[b_i]['t']) > float(ev[a_i]['t']) + 0.01:
            bow = ev[b_i].get('bow') or ev[a_i].get('bow')
            slurs.append((b_i, bow))
    if not slurs:
        return x.astype(np.float32)
    for b_i, bow in slurs:
        if bow != 'change':
            continue
        t_joint = float(ev[b_i]['t'])
        i0 = int(round(t_joint * sr))
        dur = 0.03
        nburst = int(round(dur * sr))
        if i0 < 0 or i0 + nburst > len(x):
            continue
        rng = np.random.default_rng(1234 + int(ev[b_i].get('p', 0)))
        noise = rng.standard_normal(nburst)
        try:
            from scipy.signal import butter, sosfilt
            sos = butter(2, [2000.0, 4000.0], btype='bandpass', fs=sr, output='sos')
            noise = sosfilt(sos, noise)
        except Exception:
            pass
        seg = x[i0:i0 + nburst, 0]
        rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12))
        noise = noise * (rms * 10.0 ** (-30.0 / 20.0))
        x[i0:i0 + nburst, 0] += noise
        if x.shape[1] > 1:
            x[i0:i0 + nburst, 1] += noise * 0.8
    # restore shape if originally 1D (not possible here; x was 2D)
    return x.astype(np.float32)


def _render_one(ev, offs, tm, blk, dyn_level, sr, project=None, quality=10, polyphony=256):
    """Stereo float32 stem for one track. Raises SfzUnavailable when the library or engine is missing.

    The engine is the Rust sampler (`sfz_rs.py`) when musicgen_dsp_rs is built; otherwise `sfizz_render` when the
    binary is installed, and the built-in Python renderer in `sfz_py.py` when it is not (then pysfizz, if installed,
    as a second try). The block's `engine` ("sfz_rs", "sfizz", "sfz_py", "sfz_cpu") picks one by name.
    """
    import soundfile as sf
    try:
        blk = sfz_libs.effective_block(blk, project)          # the library it asks for, or the first of its `alternatives` that is installed
    except LookupError as ex:
        raise SfzUnavailable(str(ex))
    engine = str(blk.get('engine') or '').lower()
    if engine in ('sfz_cpu', 'libsfizz'):
        import sfz_cpu
        try:
            return sfz_cpu.render_track(ev, offs, blk, dyn_level, sr, project=project, quality=quality,
                                        polyphony=polyphony)
        except Exception as ex:
            raise SfzUnavailable(f'libsfizz (sfz_cpu) could not play it: {ex}')
    # The Rust sampler (sfz_rs.py, crate sfz_core) is the default whenever it is built: the same notes as sfz_py, on
    # every core, and the engine the browser preview runs. "engine" picks another: "sfizz" (sfizz_render), "sfz_py",
    # "sfz_cpu". MUSICGEN_SFZ_ENGINE sets the default for every track.
    if not engine:
        engine = os.environ.get('MUSICGEN_SFZ_ENGINE', '').lower()
    if engine in ('', 'sfz_rs', 'rust'):
        import sfz_rs
        if sfz_rs.available_for(blk):
            try:
                return sfz_rs.render_track(ev, offs, blk, dyn_level, sr, project=project, quality=quality,
                                           polyphony=polyphony)
            except sfz_rs.SfzRsUnavailable as ex:
                raise SfzUnavailable(str(ex))
        if engine:                                      # asked for by name: say why it cannot play
            raise SfzUnavailable('the Rust SFZ engine is not built (run python scripts/setup_skill.py) or this block '
                                 'asks for an sfz_py-only option (play.interp "linear" / play.python_voice)')
    use_py = (engine == 'sfz_py'
              or (engine not in ('sfizz', 'sfizz_render')
                  and (bool(blk.get('phase_align')) or bool(blk.get('swell_blend')))))
    if use_py or not sfz_libs.find_engine(project):
        allow_py = (use_py or os.environ.get('SFZ_ALLOW_PYTHON_FALLBACK') == '1')
        if not allow_py:
            raise SfzUnavailable(
                'No SFZ engine is available: the Rust engine is not built and sfizz_render is not installed. '
                'Build it with: python scripts/setup_skill.py, or install sfizz_render with: '
                'python scripts/sfz_libs.py engine --project <project> '
                '(or set "engine": "sfz_py" in the sfz block / SFZ_ALLOW_PYTHON_FALLBACK=1 to use the Python renderer).'
            )
        import sfz_py
        try:
            return sfz_py.render_track(ev, offs, blk, dyn_level, sr, project=project, quality=quality,
                                       polyphony=polyphony)
        except sfz_py.SfzPyUnavailable as py_ex:
            try:
                import sfz_cpu
                return sfz_cpu.render_track(ev, offs, blk, dyn_level, sr, project=project, quality=quality,
                                            polyphony=polyphony)
            except Exception as ex2:
                raise SfzUnavailable(f'{py_ex}; libsfizz did not play it either ({ex2}). Install the binary: '
                                     f'python scripts/sfz_libs.py engine --project <project>')
    exe, sfz = resolve(blk, project)
    pm = midi_for(ev, offs, blk, dyn_level, sfz.name, lead=LEAD_S, patch_path=sfz)
    _span = getattr(pm, '_layer_span', None)
    if _span:
        print(f'  [sfz] layer span {sfz.name}: {_span["mode"]} k={_span["k"]} '
              f'v={_span["vmin"]}-{_span["vmax"]} seam-pushed={_span["pushed"]}/{len(ev)}', flush=True)
    with tempfile.TemporaryDirectory() as td:
        mid, wav = os.path.join(td, 'in.mid'), os.path.join(td, 'out.wav')
        pm.write(mid)
        # --use-eot is required, not tuning: without it sfizz_render keeps rendering past the end of the MIDI (measured:
        # 66 s of celli notes produced a 1353 s WAV and still had not stopped after 400 s), so the render never returns
        # and the pipeline stalls forever. With it, rendering ends at the MIDI's End-of-Track, which midi_for() places at
        # t_end + tail_s, so the release still rings out. The timeout is a backstop; q=10 measures ~0.3x realtime.
        timeout_s = TRACK_HEADROOM_S + pm.get_end_time() * RENDER_SLOWDOWN
        try:
            r = subprocess.run([str(exe), '--sfz', str(sfz), '--midi', mid, '--wav', wav, '-s', str(sr), '-q', str(quality),
                                '-p', str(polyphony), '--use-eot'],
                               capture_output=True, text=True, cwd=str(sfz.parent), timeout=timeout_s)
        except subprocess.TimeoutExpired:
            raise SfzUnavailable(f'sfizz_render did not finish {sfz.name} within {timeout_s:.0f}s for '
                                 f'{pm.get_end_time():.1f}s of MIDI; the engine is stuck, not slow')
        if r.returncode or not os.path.exists(wav):
            raise SfzUnavailable(f'sfizz_render failed on {sfz.name}: {(r.stdout + r.stderr).strip()[-300:]}')
        x, file_sr = sf.read(wav, dtype='float32', always_2d=True)
    if file_sr != sr:
        raise SfzUnavailable(f'sfizz_render wrote {file_sr} Hz, expected {sr}')
    x = x[:, :2] if x.shape[1] >= 2 else np.repeat(x, 2, axis=1)
    x = x[int(round(LEAD_S * sr)):]                        # the lead-in
    onsets = getattr(pm, '_slur_onsets', [])
    if onsets and not blk.get('slur_fade_off') and _is_mono(ev):
        fade_n = max(2, int(round(float(blk.get('slur_fade_s', 0.025)) * sr)))
        floor = float(blk.get('slur_fade_floor', 0.85))      # a partial ramp (not from silence), so a line never flutters at note rate
        t = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        ramp = floor + (1.0 - floor) * 0.5 * (1.0 - np.cos(np.pi * t))
        for t0 in onsets:
            i0 = int(round((t0 - LEAD_S) * sr))
            if 0 <= i0 < len(x) - fade_n:
                x[i0:i0 + fade_n] *= ramp[:, None]
    # Opt-in: `dc_hp_hz` in a track's sfz block removes a patch's own DC offset and very slow drift,
    # which the stem trim would otherwise multiply (measured on one project: mean -0.0014 FS on a
    # trumpet stem at +33 dB trim, which the stem gate rejects above 0.001 FS). Off unless asked, so
    # nothing changes for a project that has not measured the problem.
    hp_hz = float(blk.get('dc_hp_hz', 0.0) or 0.0)
    if hp_hz > 0:
        try:
            from scipy.signal import butter, sosfilt
            x = sosfilt(butter(2, hp_hz, btype='highpass', fs=sr, output='sos'), x, axis=0).astype(np.float32)
        except Exception:
            x = (x - x.mean(axis=0, keepdims=True)).astype(np.float32)
    # Opt-in: `attack_fade_s` ramps each note onset, for a library whose samples begin on a hard
    # step (one project measured a clustered impulse at every onset with no single-sample jump).
    # Default 0 keeps every existing render bit-identical.
    n_fade = int(round(float(blk.get('attack_fade_s', 0.0) or 0.0) * sr))
    if n_fade >= 2:
        ramp = (0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, n_fade))).astype(np.float32)[:, None]
        peak_x = float(np.max(np.abs(x))) if x.size else 0.0
        for e in ev:
            i0 = int(round(float(e['t']) * sr))
            if not (0 < i0 < len(x) - n_fade):
                continue
            # only where the note really starts from silence: at a legato join the previous note is
            # still ringing, and ramping it down from that level is itself a click.
            if float(np.max(np.abs(x[max(0, i0 - 1):i0]))) > 0.02 * peak_x:
                continue
            x[i0:i0 + n_fade] *= ramp
    # B8 modelled legato: add a bow-change noise burst in each slurred joint (only when `player.legato` is "modelled").
    _player = blk.get('player')
    _modelled = (_player == 'modelled' or (isinstance(_player, dict) and _player.get('legato') == 'modelled'))
    if _modelled:
        x = _modelled_legato_noise(x, ev, blk, sr)
    entry = sfz_libs.registry().get(blk['library'], {})
    trim = float(blk.get('trim_db', entry.get('trim_db', 0.0)))
    return (x * 10 ** (trim / 20.0)).astype(np.float32)
