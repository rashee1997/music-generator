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

"""sfz_py.py - play a track through an SFZ library with a renderer written here, in numpy.

`sfz_render.py` prefers the `sfizz_render` binary, which is pinned to 1.2.3 and prebuilt for Windows. On Linux and
macOS that binary is missing while the library is present, so this module is the engine that plays it: it reads the
`.sfz` itself and renders the regions, instead of handing the file to another sampler. No binary, no libsfizz, no
optional dependency beyond numpy, scipy and soundfile, which the skill already needs.

What it implements (the SFZ v1/v2 opcodes a multisampled library uses):

  * headers and inheritance - `<global>`, `<master>`, `<group>`, `<region>`, `<control>` (with `default_path`),
    `#include`, `#define $name value` and `$name` substitution;
  * mapping - `key`, `lokey`/`hikey` (numbers or note names), `lovel`/`hivel`, `pitch_keycenter`, `pitch_keytrack`,
    `tune`, `transpose`, `offset`, `end`, `direction=reverse`;
  * round robin - `seq_length`/`seq_position`, and random round robin `lorand`/`hirand` (one seeded draw per note-on,
    so two takes never sound together: playing both was a comb-filtered, chorused "FM radio" tone on every VSCO
    staccato, pizzicato and spiccato patch); keyswitches - `sw_last`, `sw_lokey`, `sw_hikey`, `sw_default`
    (a KS patch was silent until a keyswitch was pressed), and a track's `keyswitches` map read from each note's `art`;
  * controllers - `loccN`/`hiccN` region ranges and the crossfade set `xfin_loccN`, `xfin_hiccN`, `xfout_loccN`,
    `xfout_hiccN`, `xfin/xfout_lovel/hivel`, `xf_cccurve`, `xf_velcurve`. The track's dynamics curve is the value of its
    `cc` controller; when the patch reads that controller the crossfade carries the dynamics (a modwheel patch changes
    timbre with the arc, as in sfizz) and the relative level ride is not applied on top. Any controller can also be
    drawn directly: the block's `cc_curves` ({"1": [[seconds, 0-127], ...], "11": ...}) and a note's own `cc` (same
    shape, seconds from its onset) win over the dynamics curve and `controls`, so CC1/CC11 rides crossfade the
    recorded dynamic layers (the Rust engine, sfz_rs, reads them the same way);
  * loops from the WAV `smpl` chunk when the .sfz gives none (an absent `loop_mode` follows the file, as SFZ v1 says),
    an opt-in crossfaded `auto_loop` for libraries recorded without loops, and a fade where a sample runs out under a
    held note instead of a held last value (a DC step and a sudden silence);
  * a release floor (`play.min_release_s`), a repeated pitch releasing the voice it replaces (`play.same_key`), a
    voice-steal at `polyphony`, and four-point cubic reads with an anti-alias low-pass when a sample is pitched up;
  * release samples - `trigger=release` (with `rt_decay`), played and panned from the note-off;
  * choke groups - `group`, `off_group`, `off_time`;
  * sample playback - `loop_mode` (`no_loop`, `one_shot`, `loop_continuous`, `loop_sustain`), `loop_start`,
    `loop_end`, with linear interpolation and playback-rate pitch;
  * envelopes - `ampeg_delay/hold/attack/decay/sustain/release` (seconds or `%` of the sample), `ampeg_start`,
    `ampeg_vel2*` / `ampeg_*_onccN` (velocity `vel2 * vel/127` and CC terms, the sfzformat formula verified against
    sfizz), `ampeg_dynamic`, `*_shape` (0 linear, positive slow start, negative fast start), `fileg_*` and `pitcheg_*`
    (filter and pitch envelopes, depth in cents), `amp_veltrack` (the documented gain of `20*log10((v/127)^2)`),
    `amplitude`, `volume`;
  * filters - `fil_type` (`lpf_1p`, `lpf_2p`, `hpf_1p`, `hpf_2p`, `bpf_2p`, `brf_2p`), `cutoff`, `resonance`,
    `fil_keytrack`, as an RBJ biquad per voice;
  * output - one stereo float32 stem, each voice placed at its onset and summed.

Limits, stated rather than hidden (sfizz_render still does these):

  * a controller value is read per sample for crossfades but once, at the note-on, for locc/hicc selection;
  * sustain pedal (CC64) and per-note pitch bend (`c` cents) ARE implemented (play.pedal / play.bend_range_cents,
    play.vel_curve for velocity-layer remap); pitch-bend wheel automation and aftertouch are not;
  * ARIA-only modulations, `*_oncc` modulation targets and `amp_velcurve_N` are not applied; a region that depends on
    one plays without it.

Nothing here writes a file or opens an audio device. Output is deterministic: the same events and the same library
give the same samples, in the same order.
"""
import math
import os
import re
import zlib
from pathlib import Path

import numpy as np

VERSION = '2.0'
# The Rust voice (musicgen_dsp_rs.sfz_voice_f32): same reads, IIR filters, no GIL. When it is missing the numpy voice
# plays the same notes about four times slower; that is said once on stderr, never silently (MUSICGEN_SFZ_RUST=0 is a
# deliberate choice and says nothing).
_RS_WHY = None
try:
    import musicgen_dsp_rs as _rs_mod
    _RS = _rs_mod if hasattr(_rs_mod, 'sfz_voice_f32') else None
    if _RS is None:
        _RS_WHY = 'musicgen_dsp_rs has no sfz_voice_f32 (an older build): run python scripts/setup_skill.py'
except ImportError as _ex:
    _RS = None
    _RS_WHY = f'musicgen_dsp_rs is not installed ({_ex}): run python scripts/setup_skill.py'
if os.environ.get('MUSICGEN_SFZ_RUST', '1') == '0':
    _RS, _RS_WHY = None, None
_RS_WARNED = False


def _warn_numpy_voice():
    global _RS_WARNED
    if _RS_WHY and not _RS_WARNED:
        _RS_WARNED = True
        import sys
        sys.stderr.write(f'[sfz_py] numpy voice in use, ~4x slower than the Rust voice: {_RS_WHY}\n')

_SAMPLE_CACHE = {}
_CACHE_MAX = 8                       # loaded samples kept alive; one patch reuses a few
_PATCH_CACHE = {}                    # (path, mtime, size) -> Patch
_OPCODE_REPORTED = set()             # patch paths already reported (a render logs one line per patch, A0)


class SfzPyUnavailable(RuntimeError):
    """The patch, one of its samples or its regions cannot be played. The message says what to fix."""


def info():
    """What this engine is: always present, because it ships with the skill."""
    return {'engine': 'sfz_py', 'version': VERSION, 'path': os.path.abspath(__file__)}


def available():
    return True


def clear_cache():
    _SAMPLE_CACHE.clear()
    _PATCH_CACHE.clear()


# ------------------------------------------------------------------ parsing
_HDR = re.compile(r'<\s*([A-Za-z0-9_]+)\s*>')
_DEFINE = re.compile(r'^\s*#define\s+\$([A-Za-z0-9_]+)\s+(.+?)\s*$')
_INCLUDE = re.compile(r'^\s*#include\s+"([^"]+)"\s*$')
_TOKEN = re.compile(r'([A-Za-z_$][A-Za-z0-9_$]*)\s*=')
_NOTE = re.compile(r'^([a-gA-G])([#b]?)(-?\d+)$')


def _strip_comments(text):
    """`//` comments, but not the `//` of a URL inside a value."""
    return re.sub(r'(?<!:)//[^\n]*', '', text)


def _subst(text, macros):
    if not macros or '$' not in text:
        return text
    return re.sub(r'\$([A-Za-z0-9_]+)', lambda m: macros.get(m.group(1), m.group(0)), text)


def _read_lines(path, macros=None, seen=None, depth=0):
    """Every line of the patch with #include and #define resolved, in file order."""
    path = Path(path)
    if depth > 8 or not path.exists():
        return []
    key = path.resolve()
    seen = set() if seen is None else seen
    if key in seen:
        return []
    seen.add(key)
    macros = {} if macros is None else macros
    out = []
    for line in _strip_comments(path.read_text(encoding='utf-8', errors='replace')).splitlines():
        m = _INCLUDE.match(line)
        if m:
            inc = path.parent / _subst(m.group(1), macros).replace('\\', '/')
            out.extend(_read_lines(inc, macros, seen, depth + 1))
            continue
        d = _DEFINE.match(line)
        if d:
            macros[d.group(1)] = _subst(d.group(2), macros)
            continue
        out.append(_subst(line, macros))
    return out


def _segments(lines):
    """[(header, opcode text)] in file order."""
    segs, header, buf = [], None, []
    for line in lines:
        pos = 0
        for m in _HDR.finditer(line):
            buf.append(line[pos:m.start()])
            if header is not None:
                segs.append((header, ' '.join(buf)))
            header, buf, pos = m.group(1).lower(), [], m.end()
        buf.append(line[pos:])
    if header is not None:
        segs.append((header, ' '.join(buf)))
    return segs


def _ops(text):
    """[(opcode, value)] from one section's text. A value runs to the next `name=` token, so a sample path may hold
    spaces; surrounding quotes are removed."""
    ms = list(_TOKEN.finditer(text))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        raw = text[m.end():end].strip()
        if len(raw) >= 2 and raw[0] == raw[-1] == '"':
            raw = raw[1:-1]
        out.append((m.group(1).lower(), raw))
    return out


def _pitch(value, default):
    """A MIDI key from a number or a note name (c4 = 60, c#4 = 61, bb3 = 58)."""
    if value is None:
        return default
    m = _NOTE.match(str(value).strip())
    if m:
        base = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}[m.group(1).lower()]
        return base + {'#': 1, 'b': -1, '': 0}[m.group(2)] + (int(m.group(3)) + 1) * 12
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _num(raw, key, default=0.0):
    try:
        return float(raw[key])
    except (KeyError, TypeError, ValueError):
        return float(default)


def _time(raw, key, default=0.0):
    """An envelope time: seconds, or ('pct', fraction) when the patch writes `40%`."""
    v = str(raw.get(key, '')).strip()
    if not v:
        return default
    if v.endswith('%'):
        try:
            return ('pct', float(v[:-1]) / 100.0)
        except ValueError:
            return default
    try:
        return float(v)
    except ValueError:
        return default


def _seconds(value, sample_s):
    return max(0.0, float(value[1]) * sample_s) if isinstance(value, tuple) else max(0.0, float(value))


# Every region opcode this parser reads (or that _region/its defaults look at). A raw key outside this set
# is counted in `Patch.unread` (opcode -> number of regions carrying it): the A0 opcode report.
READ_OPCODES = frozenset((
    'lorand', 'hirand', 'sample', 'key', 'lokey', 'hikey', 'lovel', 'hivel',
    'pitch_keycenter', 'pitch_keytrack', 'tune', 'transpose', 'offset', 'end',
    'loop_mode', 'loop_start', 'loop_end', 'volume', 'amplitude', 'amp_veltrack', 'pan',
    'ampeg_delay', 'ampeg_hold', 'ampeg_attack', 'ampeg_decay', 'ampeg_sustain', 'ampeg_release',
    'ampeg_vel2attack', 'ampeg_vel2release', 'fil_type', 'cutoff', 'resonance', 'fil_keytrack',
    'group', 'off_group', 'off_time', 'seq_length', 'seq_position',
    'sw_last', 'sw_lokey', 'sw_hikey', 'sw_default', 'trigger', 'rt_decay', 'direction',
    'xfin_lovel', 'xfin_hivel', 'xfout_lovel', 'xfout_hivel', 'xf_velcurve', 'xf_cccurve',
    'note_polyphony', 'default_path', 'label_cc', 'label_key', 'sw_label',
    'locc', 'hicc', 'xfin_locc', 'xfin_hicc', 'xfout_locc', 'xfout_hicc',
    # A1 filter opcodes
    'fil_veltrack', 'fil_keycenter', 'fil_random', 'fil_gain',
    'fil2_type', 'cutoff2', 'resonance2', 'fil2_keytrack', 'fil2_keycenter', 'fil2_veltrack', 'fil2_random',
    'fil2_gain', 'cutoff_oncc', 'cutoff_cc', 'resonance_oncc', 'cutoff2_oncc', 'cutoff2_cc', 'resonance2_oncc',
    # A2 amplitude, gain, pan and volume hierarchy
    'global_volume', 'master_volume', 'group_volume', 'global_amplitude', 'master_amplitude', 'group_amplitude',
    'amp_keytrack', 'amp_keycenter', 'amp_velcurve', 'amp_random', 'pan_random', 'pan_veltrack', 'pan_keytrack',
    'pan_keycenter', 'position', 'width', 'gain_oncc', 'gain_cc', 'volume_oncc', 'amplitude_oncc', 'amplitude_cc',
    'pan_oncc', 'position_oncc', 'width_oncc',
    # A3 envelopes: amp (start, dynamic, shapes, vel2 on delay/hold/decay/sustain, per-CC stages), filter and pitch
    'ampeg_start', 'ampeg_dynamic', 'ampeg_attack_shape', 'ampeg_decay_shape', 'ampeg_release_shape',
    'ampeg_vel2delay', 'ampeg_vel2hold', 'ampeg_vel2decay', 'ampeg_vel2sustain',
    'ampeg_delay_oncc', 'ampeg_attack_oncc', 'ampeg_hold_oncc', 'ampeg_decay_oncc', 'ampeg_sustain_oncc',
    'ampeg_release_oncc', 'ampeg_start_oncc',
    'fileg_delay', 'fileg_start', 'fileg_attack', 'fileg_hold', 'fileg_decay', 'fileg_sustain', 'fileg_release',
    'fileg_depth', 'fileg_dynamic', 'fileg_attack_shape', 'fileg_decay_shape', 'fileg_release_shape',
    'fileg_vel2delay', 'fileg_vel2attack', 'fileg_vel2hold', 'fileg_vel2decay', 'fileg_vel2sustain',
    'fileg_vel2release', 'fileg_vel2depth',
    'fileg_delay_oncc', 'fileg_attack_oncc', 'fileg_hold_oncc', 'fileg_decay_oncc', 'fileg_sustain_oncc',
    'fileg_release_oncc', 'fileg_start_oncc', 'fileg_depth_oncc',
    'pitcheg_delay', 'pitcheg_start', 'pitcheg_attack', 'pitcheg_hold', 'pitcheg_decay', 'pitcheg_sustain',
    'pitcheg_release', 'pitcheg_depth', 'pitcheg_dynamic', 'pitcheg_attack_shape', 'pitcheg_decay_shape',
    'pitcheg_release_shape', 'pitcheg_vel2delay', 'pitcheg_vel2attack', 'pitcheg_vel2hold', 'pitcheg_vel2decay',
    'pitcheg_vel2sustain', 'pitcheg_vel2release', 'pitcheg_vel2depth',
    'pitcheg_delay_oncc', 'pitcheg_attack_oncc', 'pitcheg_hold_oncc', 'pitcheg_decay_oncc', 'pitcheg_sustain_oncc',
    'pitcheg_release_oncc', 'pitcheg_start_oncc', 'pitcheg_depth_oncc',
    # A4 LFOs and EQ (v1 by the *_wave default-sine rule; depths dB for amplfo, cents for the other two)
    'amplfo_delay', 'amplfo_fade', 'amplfo_freq', 'amplfo_depth', 'amplfo_wave',
    'amplfo_freqcc', 'amplfo_depthcc', 'amplfo_freq_oncc', 'amplfo_depth_oncc',
    'fillfo_delay', 'fillfo_fade', 'fillfo_freq', 'fillfo_depth', 'fillfo_wave',
    'fillfo_freqcc', 'fillfo_depthcc', 'fillfo_freq_oncc', 'fillfo_depth_oncc',
    'pitchlfo_delay', 'pitchlfo_fade', 'pitchlfo_freq', 'pitchlfo_depth', 'pitchlfo_wave',
    'pitchlfo_freqcc', 'pitchlfo_depthcc', 'pitchlfo_freq_oncc', 'pitchlfo_depth_oncc',
    'eq1_freq', 'eq1_gain', 'eq1_bw', 'eq1_type', 'eq1_vel2freq', 'eq1_vel2gain',
    'eq1_freqcc', 'eq1_freq_oncc', 'eq1_gaincc', 'eq1_gain_oncc', 'eq1_bwcc', 'eq1_bw_oncc',
    'eq2_freq', 'eq2_gain', 'eq2_bw', 'eq2_type', 'eq2_vel2freq', 'eq2_vel2gain',
    'eq2_freqcc', 'eq2_freq_oncc', 'eq2_gaincc', 'eq2_gain_oncc', 'eq2_bwcc', 'eq2_bw_oncc',
    'eq3_freq', 'eq3_gain', 'eq3_bw', 'eq3_type', 'eq3_vel2freq', 'eq3_vel2gain',
    'eq3_freqcc', 'eq3_freq_oncc', 'eq3_gaincc', 'eq3_gain_oncc', 'eq3_bwcc', 'eq3_bw_oncc',
    # A4 SFZ v2 LFO families (report names normalised to lfoN_*, see _unread_opcode)
    'lfoN_freq', 'lfoN_delay', 'lfoN_fade', 'lfoN_phase', 'lfoN_count', 'lfoN_wave', 'lfoN_offset',
    'lfoN_ratio', 'lfoN_scale', 'lfoN_wave2', 'lfoN_ratio2', 'lfoN_scale2', 'lfoN_offset2',
    'lfoN_pitch', 'lfoN_volume', 'lfoN_amplitude', 'lfoN_pan', 'lfoN_width', 'lfoN_cutoff', 'lfoN_cutoff2',
    'lfoN_resonance', 'lfoN_resonance2', 'lfoN_eq1gain', 'lfoN_eq1freq', 'lfoN_eq1bw',
    'lfoN_eq2gain', 'lfoN_eq2freq', 'lfoN_eq2bw', 'lfoN_eq3gain', 'lfoN_eq3freq', 'lfoN_eq3bw',
    'lfoN_freq_oncc', 'lfoN_delay_oncc', 'lfoN_fade_oncc', 'lfoN_phase_oncc', 'lfoN_pitch_oncc',
    'lfoN_volume_oncc', 'lfoN_amplitude_oncc', 'lfoN_pan_oncc', 'lfoN_width_oncc', 'lfoN_cutoff_oncc',
    'lfoN_cutoff2_oncc', 'lfoN_resonance_oncc', 'lfoN_resonance2_oncc', 'lfoN_eq1gain_oncc', 'lfoN_eq1freq_oncc',
    'lfoN_eq1bw_oncc', 'lfoN_eq2gain_oncc', 'lfoN_eq2freq_oncc', 'lfoN_eq2bw_oncc', 'lfoN_eq3gain_oncc',
    'lfoN_eq3freq_oncc', 'lfoN_eq3bw_oncc',
    # A5 voice management and triggers
    'off_by', 'off_mode', 'off_shape', 'delay', 'delay_random', 'offset_random', 'loop_crossfade',
    'polyphony', 'note_selfmask', 'sustain_cc', 'sustain_sw', 'sustain_lo', 'count',
    'sw_up', 'sw_down', 'sw_previous', 'sw_vel', 'sw_lolast', 'sw_hilast',
    'lobend', 'hibend', 'lochan', 'hichan', 'lobpm', 'hibpm', 'loprog', 'hiprog',
    'delay_oncc', 'offset_oncc', 'on_locc', 'on_hicc', 'lohdcc', 'hihdcc',
    # A6 curves, controller defaults, pitch opcodes, tuning hierarchy, labels, rt_dead
    'pitch_veltrack', 'pitch_random', 'bend_up', 'bend_down', 'bend_step',
    'curve', 'curvecc', 'smoothcc', 'stepcc', 'set_cc', 'set_hdcc',
    'pitch_oncc', 'tune_oncc',
    'group_tune', 'master_tune', 'global_tune', 'note_offset', 'octave_offset', 'rt_dead',
    'sw_label', 'group_label', 'master_label', 'label_cc', 'label_key',
))


# The per-controller opcodes: the SFZ xfin/xfout/locc/hicc set, the A1 cutoff/resonance CC set and the A2
# gain/amplitude/pan/width set.
_CC_OP = re.compile(r'^(xfin_locc|xfin_hicc|xfout_locc|xfout_hicc|locc|hicc|cutoff2_oncc|cutoff2_cc|resonance2_oncc|cutoff_oncc|cutoff_cc|resonance_oncc|gain_oncc|gain_cc|volume_oncc|amplitude_oncc|amplitude_cc|pan_oncc|position_oncc|width_oncc|ampeg_delay_oncc|ampeg_attack_oncc|ampeg_hold_oncc|ampeg_decay_oncc|ampeg_sustain_oncc|ampeg_release_oncc|ampeg_start_oncc|fileg_delay_oncc|fileg_attack_oncc|fileg_hold_oncc|fileg_decay_oncc|fileg_sustain_oncc|fileg_release_oncc|fileg_start_oncc|fileg_depth_oncc|pitcheg_delay_oncc|pitcheg_attack_oncc|pitcheg_hold_oncc|pitcheg_decay_oncc|pitcheg_sustain_oncc|pitcheg_release_oncc|pitcheg_start_oncc|pitcheg_depth_oncc|amplfo_freqcc|amplfo_depthcc|amplfo_freq_oncc|amplfo_depth_oncc|fillfo_freqcc|fillfo_depthcc|fillfo_freq_oncc|fillfo_depth_oncc|pitchlfo_freqcc|pitchlfo_depthcc|pitchlfo_freq_oncc|pitchlfo_depth_oncc|eq1_freqcc|eq1_freq_oncc|eq1_gaincc|eq1_gain_oncc|eq1_bwcc|eq1_bw_oncc|eq2_freqcc|eq2_freq_oncc|eq2_gaincc|eq2_gain_oncc|eq2_bwcc|eq2_bw_oncc|eq3_freqcc|eq3_freq_oncc|eq3_gaincc|eq3_gain_oncc|eq3_bwcc|eq3_bw_oncc|delay_oncc|offset_oncc|on_locc|on_hicc|lohdcc|hihdcc|curvecc|set_cc|set_hdcc|smoothcc|stepcc|pitch_oncc|tune_oncc|label_cc|label_key)(\d+)$')


def _unread_opcode(raw):
    """The opcode name a raw key carries, for the unread report: a numbered per-controller name is reported as its
    family (xfin_locc1 -> xfin_locc, cutoff_oncc1 -> cutoff_oncc), A0. A4 numbered LFOs (`lfo01_pitch_oncc21`)
    report as `lfoN_pitch_oncc` (see `parse.rs::lfo_name`)."""
    if raw.startswith('amp_velcurve_') and raw[len('amp_velcurve_'):].isdigit():
        return 'amp_velcurve'
    m = _CC_OP.match(raw)
    if m:
        return m.group(1)
    return _lfo_name(raw) or raw


_LFO_NUM = re.compile(r'^lfo(\d+)_(.*)$')


def _lfo_name(raw):
    """The report name of a numbered LFO opcode (`lfo<digits>_<body>`), or None (mirrors parse.rs::lfo_name)."""
    m = _LFO_NUM.match(raw)
    if not m or not m.group(2):
        return None
    body = m.group(2)
    i = body.rfind('_oncc')
    if i >= 0 and body[i + 5:].isdigit():
        return 'lfoN_' + body[:i] + '_oncc'
    return 'lfoN_' + body


class Patch:
    """One .sfz file: its regions with every inherited opcode resolved, and its `<control>` block."""

    def __init__(self, path, regions, control, base):
        self.path = Path(path)
        self.regions = regions
        self.control = control
        self.base = Path(base)
        self.unread = {}          # opcode -> number of regions carrying it (A0 opcode report)

    @property
    def name(self):
        return self.path.name

    def playable(self):
        return [r for r in self.regions if r.get('sample') is not None]


def _sample_path(value, base):
    if not value:
        return None
    p = str(value).strip().replace('\\', '/')
    if '$' in p:
        return None                    # an unexpanded macro: the region cannot be played
    path = Path(p)
    return path if path.is_absolute() else (base / path)


def _cc_ops(raw):
    """{kind: {cc number: value}} for the per-controller opcodes a region carries (locc/hicc and the xfade set)."""
    out = {}
    for k, v in raw.items():
        m = _CC_OP.match(k)
        if not m:
            continue
        try:
            out.setdefault(m.group(1), {})[int(m.group(2))] = float(v)
        except (TypeError, ValueError):
            continue
    return out


_LFO_TARGETS = ('pitch', 'volume', 'amplitude', 'pan', 'width', 'cutoff', 'cutoff2', 'resonance', 'resonance2',
                 'eq1gain', 'eq1freq', 'eq1bw', 'eq2gain', 'eq2freq', 'eq2bw', 'eq3gain', 'eq3freq', 'eq3bw')
_LFO_SPEC_KEYS = ('freq', 'delay', 'fade', 'phase', 'count', 'wave', 'offset', 'scale', 'wave2', 'ratio2',
                  'scale2', 'offset2')
_LFO_CC_KEYS = {'freq': 'freq_cc', 'delay': 'delay_cc', 'fade': 'fade_cc', 'phase': 'phase_cc'}


def _lfo_v1(raw, cc, pp):
    """One SFZ v1 LFO (`amplfo_*`, `fillfo_*`, `pitchlfo_*`): its spec dict and depth, with the `_ccN`/`_onccN`
    depth terms merged (mirrors parse.rs::v1_lfo)."""
    spec = {k: _num(raw, pp + '_' + k, 0.0) for k in ('freq', 'delay', 'fade')}
    spec.update(wave=int(_num(raw, pp + '_wave', 0.0)), phase=0.0, count=0.0, offset=0.0, scale=1.0,
                wave2=-1, ratio2=1.0, scale2=1.0, offset2=0.0)
    spec['freq_cc'] = {**cc.get(pp + '_freqcc', {}), **cc.get(pp + '_freq_oncc', {})}
    spec['phase_cc'], spec['delay_cc'], spec['fade_cc'] = {}, {}, {}
    depth_cc = {**cc.get(pp + '_depthcc', {}), **cc.get(pp + '_depth_oncc', {})}
    return spec, _num(raw, pp + '_depth', 0.0), depth_cc


def _parse_lfos(raw):
    """The SFZ v2 LFOs: `{number: spec}` and `{number: {target: {depth, oncc}}}` (mirrors parse.rs region())."""
    lfos, targets = {}, {}
    def spec(n):
        return lfos.setdefault(n, dict(freq=0.0, delay=0.0, fade=0.0, phase=0.0, count=0.0, wave=0, offset=0.0,
                                       scale=1.0, wave2=-1, ratio2=1.0, scale2=1.0, offset2=0.0, freq_cc={}, phase_cc={}, delay_cc={}, fade_cc={}))
    for k, v in raw.items():
        m = _LFO_NUM.match(k)
        if not m:
            continue
        try:
            ln, val = int(m.group(1)), float(v)
        except (TypeError, ValueError):
            continue
        body = m.group(2)
        if body in _LFO_SPEC_KEYS:
            spec(ln)[body] = int(val) if body == 'wave' or body == 'wave2' else val
            continue
        if body == 'ratio':
            continue                      # the main ratio is 1 here (it only weights sub-waves)
        oncc, base = None, body
        i = body.rfind('_oncc')
        if i >= 0 and body[i + 5:].isdigit():
            base, oncc = body[:i], int(body[i + 5:])
        if oncc is not None and base in _LFO_CC_KEYS:
            spec(ln)[_LFO_CC_KEYS[base]][oncc] = val
            continue
        if base in _LFO_TARGETS:
            tgt = targets.setdefault(ln, {}).setdefault(base, {'depth': 0.0, 'oncc': {}})
            if oncc is not None:
                tgt['oncc'][oncc] = val
            else:
                tgt['depth'] = val
    return lfos, targets


def _parse_eq(raw, cc):
    """The three EQ bands (sfizz defaults: 50/500/5000 Hz, one octave, peak; mirrors parse.rs region())."""
    out = []
    for i in (1, 2, 3):
        bb = 'eq%d' % i
        out.append(dict(freq=_num(raw, bb + '_freq', (50.0, 500.0, 5000.0)[i - 1]),
                        bw=_num(raw, bb + '_bw', 1.0),
                        gain=_num(raw, bb + '_gain', 0.0),
                        type=str(raw.get(bb + '_type', 'peak')).strip().lower() or 'peak',
                        vel2freq=_num(raw, bb + '_vel2freq', 0.0),
                        vel2gain=_num(raw, bb + '_vel2gain', 0.0),
                        freq_cc={**cc.get(bb + '_freqcc', {}), **cc.get(bb + '_freq_oncc', {})},
                        gain_cc={**cc.get(bb + '_gaincc', {}), **cc.get(bb + '_gain_oncc', {})},
                        bw_cc={**cc.get(bb + '_bwcc', {}), **cc.get(bb + '_bw_oncc', {})}))
    return out


def _region(raw, base):
    """One region's opcodes as typed values, with the format defaults applied."""
    g = raw.get
    key = _pitch(g('key'), None)
    lokey = _pitch(g('lokey'), key if key is not None else 0)
    hikey = _pitch(g('hikey'), key if key is not None else 127)
    center = _pitch(g('pitch_keycenter'), key if key is not None else 60)
    # An absent loop_mode means "what the sample says" (SFZ v1): looped when the file carries a `smpl` loop. It is
    # resolved when the sample is first read, so None is kept here.
    loop_mode = str(g('loop_mode')).strip().lower() if g('loop_mode') is not None else None
    cc = _cc_ops(raw)
    amplfo, amplfo_depth, amplfo_depth_cc = _lfo_v1(raw, cc, 'amplfo')
    fillfo, fillfo_depth, fillfo_depth_cc = _lfo_v1(raw, cc, 'fillfo')
    pitchlfo, pitchlfo_depth, pitchlfo_depth_cc = _lfo_v1(raw, cc, 'pitchlfo')
    lfos, lfo_targets = _parse_lfos(raw)
    # A5: `sw_up`/`sw_down` default to -1 (unassigned), which is kept as None
    sw_up = _pitch(g('sw_up'), None)
    sw_down = _pitch(g('sw_down'), None)
    sw_up = sw_up if sw_up is not None and sw_up >= 0 else None
    sw_down = sw_down if sw_down is not None and sw_down >= 0 else None
    return {
        'lorand': _num(raw, 'lorand', 0.0), 'hirand': _num(raw, 'hirand', 1.0),
        'locc': cc.get('locc', {}), 'hicc': cc.get('hicc', {}),
        'xfin_locc': cc.get('xfin_locc', {}), 'xfin_hicc': cc.get('xfin_hicc', {}),
        'xfout_locc': cc.get('xfout_locc', {}), 'xfout_hicc': cc.get('xfout_hicc', {}),
        'xfin_lovel': _num(raw, 'xfin_lovel', 0.0), 'xfin_hivel': _num(raw, 'xfin_hivel', 0.0),
        'xfout_lovel': _num(raw, 'xfout_lovel', 127.0), 'xfout_hivel': _num(raw, 'xfout_hivel', 127.0),
        'xf_velcurve': str(g('xf_velcurve', 'power')).strip().lower(),
        'xf_cccurve': str(g('xf_cccurve', 'power')).strip().lower(),
        'sw_default': _pitch(g('sw_default'), None),
        'release_set': 'ampeg_release' in raw,
        'sample': _sample_path(g('sample'), base),
        'lokey': min(lokey, hikey), 'hikey': max(lokey, hikey),
        'lovel': int(_num(raw, 'lovel', 0)), 'hivel': int(_num(raw, 'hivel', 127)),
        'pitch_keycenter': center,
        'pitch_keytrack': _num(raw, 'pitch_keytrack', 100.0),
        'tune': _num(raw, 'tune', 0.0),
        'transpose': _num(raw, 'transpose', 0.0),
        'pitch_veltrack': _num(raw, 'pitch_veltrack', 0.0),
        'pitch_random': _num(raw, 'pitch_random', 0.0),
        'pitch_oncc': cc.get('pitch_oncc', {}),
        'tune_oncc': cc.get('tune_oncc', {}),
        'bend_up': _num(raw, 'bend_up', 0.0),
        'bend_down': _num(raw, 'bend_down', 0.0),
        'bend_step': _num(raw, 'bend_step', 0.0),
        'group_tune': _num(raw, 'group_tune', 0.0),
        'master_tune': _num(raw, 'master_tune', 0.0),
        'global_tune': _num(raw, 'global_tune', 0.0),
        'note_offset': int(_num(raw, 'note_offset', 0)),
        'octave_offset': int(_num(raw, 'octave_offset', 0)),
        'offset': int(_num(raw, 'offset', 0)),
        'end': int(_num(raw, 'end', 0)) or None,
        'loop_mode': loop_mode,
        'loop_start': int(_num(raw, 'loop_start', 0)),
        'loop_end': int(_num(raw, 'loop_end', 0)),
        'volume': _num(raw, 'volume', 0.0),
        'amplitude': _num(raw, 'amplitude', 100.0),
        'amp_veltrack': _num(raw, 'amp_veltrack', 100.0),
        'pan': _num(raw, 'pan', 0.0),
        'delay': _time(raw, 'ampeg_delay', 0.0),
        'hold': _time(raw, 'ampeg_hold', 0.0),
        'attack': _time(raw, 'ampeg_attack', 0.0),
        'decay': _time(raw, 'ampeg_decay', 0.0),
        'sustain': _num(raw, 'ampeg_sustain', 100.0),
        'release': _time(raw, 'ampeg_release', 0.0),
        'vel2attack': _num(raw, 'ampeg_vel2attack', 0.0),
        'vel2release': _num(raw, 'ampeg_vel2release', 0.0),
        # A3 amp envelope: start (%), dynamic, shapes, vel2 on delay/hold/decay/sustain, per-CC stage maps
        'ampeg_start': _num(raw, 'ampeg_start', 0.0),
        'ampeg_dynamic': _num(raw, 'ampeg_dynamic', 0.0) != 0.0,
        'ampeg_attack_shape': _num(raw, 'ampeg_attack_shape', 0.0),
        'ampeg_decay_shape': _num(raw, 'ampeg_decay_shape', 0.0),
        'ampeg_release_shape': _num(raw, 'ampeg_release_shape', 0.0),
        'ampeg_vel2delay': _num(raw, 'ampeg_vel2delay', 0.0),
        'ampeg_vel2hold': _num(raw, 'ampeg_vel2hold', 0.0),
        'ampeg_vel2decay': _num(raw, 'ampeg_vel2decay', 0.0),
        'ampeg_vel2sustain': _num(raw, 'ampeg_vel2sustain', 0.0),
        'ampeg_delay_oncc': cc.get('ampeg_delay_oncc', {}),
        'ampeg_attack_oncc': cc.get('ampeg_attack_oncc', {}),
        'ampeg_hold_oncc': cc.get('ampeg_hold_oncc', {}),
        'ampeg_decay_oncc': cc.get('ampeg_decay_oncc', {}),
        'ampeg_sustain_oncc': cc.get('ampeg_sustain_oncc', {}),
        'ampeg_release_oncc': cc.get('ampeg_release_oncc', {}),
        'ampeg_start_oncc': cc.get('ampeg_start_oncc', {}),
        # A3 filter and pitch envelopes (same stages, depth in cents)
        'fileg_delay': _time(raw, 'fileg_delay', 0.0),
        'fileg_start': _num(raw, 'fileg_start', 0.0),
        'fileg_attack': _time(raw, 'fileg_attack', 0.0),
        'fileg_hold': _time(raw, 'fileg_hold', 0.0),
        'fileg_decay': _time(raw, 'fileg_decay', 0.0),
        'fileg_sustain': _num(raw, 'fileg_sustain', 0.0),
        'fileg_release': _time(raw, 'fileg_release', 0.0),
        'fileg_depth': _num(raw, 'fileg_depth', 0.0),
        'fileg_dynamic': _num(raw, 'fileg_dynamic', 0.0) != 0.0,
        'fileg_attack_shape': _num(raw, 'fileg_attack_shape', 0.0),
        'fileg_decay_shape': _num(raw, 'fileg_decay_shape', 0.0),
        'fileg_release_shape': _num(raw, 'fileg_release_shape', 0.0),
        'fileg_vel2delay': _num(raw, 'fileg_vel2delay', 0.0),
        'fileg_vel2attack': _num(raw, 'fileg_vel2attack', 0.0),
        'fileg_vel2hold': _num(raw, 'fileg_vel2hold', 0.0),
        'fileg_vel2decay': _num(raw, 'fileg_vel2decay', 0.0),
        'fileg_vel2sustain': _num(raw, 'fileg_vel2sustain', 0.0),
        'fileg_vel2release': _num(raw, 'fileg_vel2release', 0.0),
        'fileg_vel2depth': _num(raw, 'fileg_vel2depth', 0.0),
        'fileg_delay_oncc': cc.get('fileg_delay_oncc', {}),
        'fileg_attack_oncc': cc.get('fileg_attack_oncc', {}),
        'fileg_hold_oncc': cc.get('fileg_hold_oncc', {}),
        'fileg_decay_oncc': cc.get('fileg_decay_oncc', {}),
        'fileg_sustain_oncc': cc.get('fileg_sustain_oncc', {}),
        'fileg_release_oncc': cc.get('fileg_release_oncc', {}),
        'fileg_start_oncc': cc.get('fileg_start_oncc', {}),
        'fileg_depth_oncc': cc.get('fileg_depth_oncc', {}),
        'pitcheg_delay': _time(raw, 'pitcheg_delay', 0.0),
        'pitcheg_start': _num(raw, 'pitcheg_start', 0.0),
        'pitcheg_attack': _time(raw, 'pitcheg_attack', 0.0),
        'pitcheg_hold': _time(raw, 'pitcheg_hold', 0.0),
        'pitcheg_decay': _time(raw, 'pitcheg_decay', 0.0),
        'pitcheg_sustain': _num(raw, 'pitcheg_sustain', 0.0),
        'pitcheg_release': _time(raw, 'pitcheg_release', 0.0),
        'pitcheg_depth': _num(raw, 'pitcheg_depth', 0.0),
        'pitcheg_dynamic': _num(raw, 'pitcheg_dynamic', 0.0) != 0.0,
        'pitcheg_attack_shape': _num(raw, 'pitcheg_attack_shape', 0.0),
        'pitcheg_decay_shape': _num(raw, 'pitcheg_decay_shape', 0.0),
        'pitcheg_release_shape': _num(raw, 'pitcheg_release_shape', 0.0),
        'pitcheg_vel2delay': _num(raw, 'pitcheg_vel2delay', 0.0),
        'pitcheg_vel2attack': _num(raw, 'pitcheg_vel2attack', 0.0),
        'pitcheg_vel2hold': _num(raw, 'pitcheg_vel2hold', 0.0),
        'pitcheg_vel2decay': _num(raw, 'pitcheg_vel2decay', 0.0),
        'pitcheg_vel2sustain': _num(raw, 'pitcheg_vel2sustain', 0.0),
        'pitcheg_vel2release': _num(raw, 'pitcheg_vel2release', 0.0),
        'pitcheg_vel2depth': _num(raw, 'pitcheg_vel2depth', 0.0),
        'pitcheg_delay_oncc': cc.get('pitcheg_delay_oncc', {}),
        'pitcheg_attack_oncc': cc.get('pitcheg_attack_oncc', {}),
        'pitcheg_hold_oncc': cc.get('pitcheg_hold_oncc', {}),
        'pitcheg_decay_oncc': cc.get('pitcheg_decay_oncc', {}),
        'pitcheg_sustain_oncc': cc.get('pitcheg_sustain_oncc', {}),
        'pitcheg_release_oncc': cc.get('pitcheg_release_oncc', {}),
        'pitcheg_start_oncc': cc.get('pitcheg_start_oncc', {}),
        'pitcheg_depth_oncc': cc.get('pitcheg_depth_oncc', {}),
        # A4 LFOs and EQ (same names as sfz_core::parse::Region)
        'amplfo': amplfo, 'amplfo_depth': amplfo_depth, 'amplfo_depth_cc': amplfo_depth_cc,
        'fillfo': fillfo, 'fillfo_depth': fillfo_depth, 'fillfo_depth_cc': fillfo_depth_cc,
        'pitchlfo': pitchlfo, 'pitchlfo_depth': pitchlfo_depth, 'pitchlfo_depth_cc': pitchlfo_depth_cc,
        'lfos': lfos, 'lfo_targets': lfo_targets,
        'eq': _parse_eq(raw, cc),
        'fil_type': str(g('fil_type', 'lpf_2p')).strip().lower(),
        'cutoff': _num(raw, 'cutoff', 0.0),
        'resonance': _num(raw, 'resonance', 0.0),
        'fil_keytrack': _num(raw, 'fil_keytrack', 0.0),
        # A1 filter opcodes (same names as sfz_core::parse::Region)
        'fil_veltrack': _num(raw, 'fil_veltrack', 0.0),
        'fil_keycenter': _num(raw, 'fil_keycenter', 60.0),
        'fil_random': _num(raw, 'fil_random', 0.0),
        'fil_gain': _num(raw, 'fil_gain', 0.0),
        'cutoff_cc': {**cc.get('cutoff_oncc', {}), **cc.get('cutoff_cc', {})},
        'resonance_cc': cc.get('resonance_oncc', {}),
        'fil2_type': str(g('fil2_type', '')).strip().lower(),
        'cutoff2': _num(raw, 'cutoff2', 0.0),
        'resonance2': _num(raw, 'resonance2', 0.0),
        'fil2_keytrack': _num(raw, 'fil2_keytrack', 0.0),
        'fil2_keycenter': _num(raw, 'fil2_keycenter', 60.0),
        'fil2_veltrack': _num(raw, 'fil2_veltrack', 0.0),
        'fil2_random': _num(raw, 'fil2_random', 0.0),
        'fil2_gain': _num(raw, 'fil2_gain', 0.0),
        'cutoff2_cc': {**cc.get('cutoff2_oncc', {}), **cc.get('cutoff2_cc', {})},
        'resonance2_cc': cc.get('resonance2_oncc', {}),
        # A2 amplitude, gain, pan and volume hierarchy (same names as sfz_core::parse::Region)
        'global_volume': _num(raw, 'global_volume', 0.0),
        'master_volume': _num(raw, 'master_volume', 0.0),
        'group_volume': _num(raw, 'group_volume', 0.0),
        'global_amplitude': _num(raw, 'global_amplitude', 100.0),
        'master_amplitude': _num(raw, 'master_amplitude', 100.0),
        'group_amplitude': _num(raw, 'group_amplitude', 100.0),
        'amp_keytrack': _num(raw, 'amp_keytrack', 0.0),
        'amp_keycenter': _num(raw, 'amp_keycenter', 60.0),
        'amp_velcurve': {int(k[len('amp_velcurve_'):]): float(v) for k, v in raw.items()
                         if k.startswith('amp_velcurve_') and k[len('amp_velcurve_'):].isdigit()},
        'amp_velcurve_curve': (int(_num(raw, 'amp_velcurve', -1)) if 'amp_velcurve' in raw else None),
        'amp_random': _num(raw, 'amp_random', 0.0),
        'pan_random': _num(raw, 'pan_random', 0.0),
        'pan_veltrack': _num(raw, 'pan_veltrack', 0.0),
        'pan_keytrack': _num(raw, 'pan_keytrack', 0.0),
        'pan_keycenter': _num(raw, 'pan_keycenter', 60.0),
        'position': _num(raw, 'position', 0.0),
        'width': _num(raw, 'width', 100.0),
        'gain_cc': {**cc.get('gain_oncc', {}), **cc.get('gain_cc', {}), **cc.get('volume_oncc', {})},
        'amplitude_cc': {**cc.get('amplitude_oncc', {}), **cc.get('amplitude_cc', {})},
        'pan_cc': {**cc.get('pan_oncc', {}), **cc.get('position_oncc', {})},
        'width_cc': cc.get('width_oncc', {}),
        'group': int(_num(raw, 'group', 0)) or None,
        'off_group': int(_num(raw, 'off_group', 0)) or None,
        'off_time': _num(raw, 'off_time', 0.006),
        'seq_length': int(_num(raw, 'seq_length', 0)) or None,
        'seq_position': int(_num(raw, 'seq_position', 0)) or None,
        'sw_last': _pitch(g('sw_last'), None),
        'sw_lokey': _pitch(g('sw_lokey'), None),
        'sw_hikey': _pitch(g('sw_hikey'), None),
        'trigger': str(g('trigger', 'attack')).strip().lower(),
        'rt_dead': _num(raw, 'rt_dead', 0.0),
        'rt_decay': _num(raw, 'rt_decay', 0.0),
        'reverse': str(g('direction', '')).strip().lower() == 'reverse',
        # A5 voice management and triggers (same names as sfz_core::parse::Region)
        'off_by': (int(_num(raw, 'off_by', 0)) or None) or (int(_num(raw, 'off_group', 0)) or None),
        'off_group_alias': 'off_group' in raw and 'off_by' not in raw,
        'off_mode': str(g('off_mode', 'fast')).strip().lower(),
        'off_shape': _num(raw, 'off_shape', 0.0),
        'sw_up': sw_up, 'sw_down': sw_down,
        'sw_previous': _pitch(g('sw_previous'), None),
        'sw_vel': str(g('sw_vel', 'current')).strip().lower(),
        'sw_lolast': _pitch(g('sw_lolast'), None),
        'sw_hilast': _pitch(g('sw_hilast'), None),
        'count': int(_num(raw, 'count', 0)),
        'region_delay': _num(raw, 'delay', 0.0),
        'delay_random': _num(raw, 'delay_random', 0.0),
        'delay_cc': cc.get('delay_oncc', {}),
        'offset_random': int(_num(raw, 'offset_random', 0)),
        'offset_cc': cc.get('offset_oncc', {}),
        'loop_crossfade': _num(raw, 'loop_crossfade', 0.0),
        'smoothcc': cc.get('smoothcc', {}),
        'stepcc': cc.get('stepcc', {}),
        'curvecc': cc.get('curvecc', {}),
        'set_cc': {**cc.get('set_cc', {}), **cc.get('set_hdcc', {})},
        'label_cc': {int(k[8:]): str(v) for k, v in raw.items() if k.startswith('label_cc') and k[8:].isdigit()},
        'label_key': {int(k[9:]): str(v) for k, v in raw.items() if k.startswith('label_key') and k[9:].isdigit()},
        'sw_label': str(g('sw_label', '') or ''),
        'group_label': str(g('group_label', '') or ''),
        'master_label': str(g('master_label', '') or ''),
        'region_polyphony': int(_num(raw, 'polyphony', 0)),
        'note_polyphony': int(_num(raw, 'note_polyphony', 0)),
        'selfmask': str(g('note_selfmask', 'on')).strip().lower() != 'off',
        'sustain_cc': int(_num(raw, 'sustain_cc', 64)),
        'sustain_sw': str(g('sustain_sw', 'on')).strip().lower() != 'off',
        'sustain_lo': _num(raw, 'sustain_lo', 0.5),
        'on_locc': cc.get('on_locc', {}),
        'on_hicc': cc.get('on_hicc', {}),
        'lohdcc': cc.get('lohdcc', {}),
        'hihdcc': cc.get('hihdcc', {}),
        'lobend': _num(raw, 'lobend', -8192.0),
        'hibend': _num(raw, 'hibend', 8192.0),
        'lochan': int(_num(raw, 'lochan', 1)),
        'hichan': int(_num(raw, 'hichan', 16)),
        'lobpm': _num(raw, 'lobpm', 0.0),
        'hibpm': _num(raw, 'hibpm', 500.0),
        'loprog': int(_num(raw, 'loprog', 0)),
        'hiprog': int(_num(raw, 'hiprog', 127)),
    }


def parse_patch(path):
    """Parse an .sfz into a Patch (cached by path, mtime and size). Raises SfzPyUnavailable if it cannot be read."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError as ex:
        raise SfzPyUnavailable(f'{path} cannot be read: {ex}')
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    got = _PATCH_CACHE.get(key)
    if got is not None:
        return got
    lines = _read_lines(path)
    if not lines:
        raise SfzPyUnavailable(f'{path.name} is empty or unreadable')
    control, glob, master, group = {}, {}, {}, {}
    base = path.parent
    regions = []
    unread = {}
    # collect <curve> headers first (curve_index + vNNN points)
    curves = {}
    for header, text in _segments(lines):
        if header != 'curve':
            continue
        ops = _ops(text)
        if not ops:
            continue
        ci = ops.get('curve_index', ops.get('index'))
        try:
            ci = int(float(ci)) if ci is not None else None
        except (TypeError, ValueError):
            ci = None
        if ci is None:
            continue
        pts = {}
        for k, v in ops.items():
            if k.startswith('v') and k[1:].isdigit():
                try:
                    pts[int(k[1:])] = float(v)
                except (TypeError, ValueError):
                    pass
        curves[ci] = pts
    for header, text in _segments(lines):
        ops = _ops(text)
        if not ops:
            continue
        if header == 'control':
            control.update(ops)
            if control.get('default_path'):
                base = path.parent / control['default_path'].strip().replace('\\', '/')
        elif header == 'global':
            glob.update(ops)
            master, group = {}, {}
        elif header == 'master':
            master.update(ops)
            group = {}
        elif header == 'group':
            group = {}
            group.update(ops)
        elif header == 'region':
            raw = dict(glob)
            raw.update(master)
            raw.update(group)
            raw.update(ops)
            reg = _region(raw, base)
            ci = reg.get('amp_velcurve_curve')
            if ci is not None and ci in curves and not reg.get('amp_velcurve'):
                reg['amp_velcurve'] = dict(curves[ci])
            regions.append(reg)
            for k in raw:
                name = _unread_opcode(k)
                if name not in READ_OPCODES:
                    unread[name] = unread.get(name, 0) + 1
            # an unknown filter type is reported like an unplayed opcode, and the region plays unfiltered
            for t in (reg['fil_type'], reg['fil2_type']):
                if t and t not in FILTER_TYPES:
                    key_t = f'fil_type={t}'
                    unread[key_t] = unread.get(key_t, 0) + 1
        # <curve>, <effect>, <midi> and ARIA headers carry no playable region
    patch = Patch(path, regions, control, base)
    patch.unread = unread
    patch.sw_default = next((r['sw_default'] for r in regions if r.get('sw_default') is not None), None)
    patch.cc_used = set()
    for r in regions:
        for k in ('locc', 'hicc', 'xfin_locc', 'xfin_hicc', 'xfout_locc', 'xfout_hicc',
                  'ampeg_delay_oncc', 'ampeg_attack_oncc', 'ampeg_hold_oncc', 'ampeg_decay_oncc',
                  'ampeg_sustain_oncc', 'ampeg_release_oncc', 'ampeg_start_oncc',
                  'fileg_delay_oncc', 'fileg_attack_oncc', 'fileg_hold_oncc', 'fileg_decay_oncc',
                  'fileg_sustain_oncc', 'fileg_release_oncc', 'fileg_start_oncc', 'fileg_depth_oncc',
                  'pitcheg_delay_oncc', 'pitcheg_attack_oncc', 'pitcheg_hold_oncc', 'pitcheg_decay_oncc',
                  'pitcheg_sustain_oncc', 'pitcheg_release_oncc', 'pitcheg_start_oncc', 'pitcheg_depth_oncc',
                  'delay_cc', 'offset_cc', 'on_locc', 'on_hicc', 'lohdcc', 'hihdcc'):
            patch.cc_used.update(r[k])
        # A4: v1 LFO depth/freq controllers, lfoN target and shape controllers, EQ controllers
        for spec, dk in ((r['amplfo'], 'amplfo_depth_cc'), (r['fillfo'], 'fillfo_depth_cc'),
                         (r['pitchlfo'], 'pitchlfo_depth_cc')):
            patch.cc_used.update(spec['freq_cc'])
            patch.cc_used.update(r[dk])
        for spec in r['lfos'].values():
            for mk in ('freq_cc', 'phase_cc', 'delay_cc', 'fade_cc'):
                patch.cc_used.update(spec[mk])
        for tgts in r['lfo_targets'].values():
            for tgt in tgts.values():
                patch.cc_used.update(tgt['oncc'])
        for b in r['eq']:
            for mk in ('freq_cc', 'gain_cc', 'bw_cc'):
                patch.cc_used.update(b[mk])
    if len(_PATCH_CACHE) > 64:
        _PATCH_CACHE.clear()
    _PATCH_CACHE[key] = patch
    return patch


# ------------------------------------------------------------------ samples and filters
def _load_sample(path):
    """(stereo float32 array, file rate, source frame axis), cached."""
    key = str(path)
    got = _SAMPLE_CACHE.get(key)
    if got is not None:
        return got
    import soundfile as sf
    try:
        data, fs = sf.read(str(path), dtype='float32', always_2d=True)
    except Exception as ex:
        raise SfzPyUnavailable(f'sample {Path(path).name} could not be read: {ex}')
    if not len(data):
        raise SfzPyUnavailable(f'sample {Path(path).name} is empty')
    data = np.ascontiguousarray(data)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    elif data.shape[1] > 2:
        data = data[:, :2]
    if len(_SAMPLE_CACHE) >= _CACHE_MAX:
        _SAMPLE_CACHE.pop(next(iter(_SAMPLE_CACHE)))
    got = (data, float(fs), np.arange(len(data), dtype=np.float64))
    _SAMPLE_CACHE[key] = got
    return got


_LOOP_CACHE = {}
_AA_CACHE = {}
_XF_CACHE = {}


def smpl_loop(path):
    """(start, end) frames of the first loop in a WAV file's `smpl` chunk, or None. soundfile does not expose the
    chunk, so it is read here: RIFF chunks are walked, the smpl header is 36 bytes, each loop record 24 bytes with its
    start and end at bytes 8 and 12 (Microsoft RIFF `smpl` chunk layout)."""
    key = str(path)
    if key in _LOOP_CACHE:
        return _LOOP_CACHE[key]
    loop = None
    try:
        import struct
        with open(path, 'rb') as f:
            head = f.read(12)
            if head[:4] == b'RIFF' and head[8:12] == b'WAVE':
                while True:
                    ch = f.read(8)
                    if len(ch) < 8:
                        break
                    cid, n = ch[:4], struct.unpack('<I', ch[4:8])[0]
                    if cid == b'smpl':
                        body = f.read(n)
                        if len(body) >= 60 and struct.unpack('<I', body[28:32])[0] >= 1:
                            s, e = struct.unpack('<II', body[44:52])
                            if e > s:
                                loop = (int(s), int(e))
                        break
                    f.seek(n + (n & 1), 1)
    except (OSError, ValueError):
        loop = None
    _LOOP_CACHE[key] = loop
    return loop


def _antialiased(path, data, fs, step):
    """The sample low-passed below the Nyquist of its transposed playback, so a note pitched up does not fold its
    top octave back into the audible band (linear and cubic readers do not band-limit). Only when the read step is
    above 1; cached per sample and per quarter-step bucket."""
    if step <= 1.02:
        return data
    bucket = round(step * 4) / 4.0
    key = (str(path), bucket)
    got = _AA_CACHE.get(key)
    if got is not None:
        return got
    from scipy.signal import butter, sosfilt
    fc = 0.45 * fs / max(bucket, 1.0)
    sos = butter(8, fc, btype='lowpass', fs=fs, output='sos')
    got = sosfilt(sos, data, axis=0).astype(np.float32)
    if len(_AA_CACHE) > 32:
        _AA_CACHE.pop(next(iter(_AA_CACHE)))
    _AA_CACHE[key] = got
    return got


def _xfade_loop(path, data, ls, le, xf):
    """A copy of the sample whose loop end is equal-power crossfaded into the audio just before the loop start, so the
    jump from le back to ls is seamless (the standard sampler loop crossfade; soundbank_build.loop_crossfade does the
    same when a bank is built)."""
    key = (str(path), ls, le, xf)
    got = _XF_CACHE.get(key)
    if got is not None:
        return got
    xf = int(min(xf, ls, le - ls - 1))
    out = data.copy()
    if xf >= 16:
        t = np.linspace(0.0, 1.0, xf, dtype=np.float32)[:, None]
        fade_out, fade_in = np.cos(t * np.pi / 2), np.sin(t * np.pi / 2)
        out[le - xf + 1:le + 1] = data[le - xf + 1:le + 1] * fade_out + data[ls - xf + 1:ls + 1] * fade_in
    if len(_XF_CACHE) > 32:
        _XF_CACHE.pop(next(iter(_XF_CACHE)))
    _XF_CACHE[key] = out
    return out


def _cubic_read(data, pos):
    """Four-point cubic Hermite (Catmull-Rom) read of `data` at fractional positions: flatter passband and much lower
    images than linear interpolation, at four reads per output sample."""
    n = len(data)
    i = np.floor(pos).astype(np.int64)
    f = (pos - i).astype(np.float32)[:, None]
    x0 = data[np.clip(i - 1, 0, n - 1)]
    x1 = data[np.clip(i, 0, n - 1)]
    x2 = data[np.clip(i + 1, 0, n - 1)]
    x3 = data[np.clip(i + 2, 0, n - 1)]
    c1 = 0.5 * (x2 - x0)
    c2 = x0 - 2.5 * x1 + 2.0 * x2 - 0.5 * x3
    c3 = 0.5 * (x3 - x0) + 1.5 * (x1 - x2)
    return (((c3 * f + c2) * f + c1) * f + x1).astype(np.float32)


# Playback options a track's sfz block (or its library preset) can set; every one is data, read by render_track.
#   min_release_s   - the shortest release a note gets at its note-off; a patch with no ampeg_release would otherwise
#                     stop dead (SFZ default 0.001 s), cutting the room the sample was recorded in
#   auto_loop       - for a library recorded without loops (VSCO 2 CE): when a note outlasts its sample, loop the
#                     steady middle of the recording with a crossfade instead of letting it run out
#   sample_end_fade_s - when a sample runs out under a held note and no loop is possible, fade its last frames
#                     instead of holding the last value (a DC step and a silence)
#   same_key        - "release": a repeated pitch releases the voice it replaces (one string cannot sound twice);
#                     "stack": every note rings on (the old behaviour)
#   interp          - "cubic" (default) or "linear"
#   pedal           - true: CC64 sustain pedal. A note's off is held until the next pedal-up (phrase gap or track end),
#                     release rings from there. Piano/harp/organ need this; strings leave it false.
#   vel_curve       - [[v_in, v_out], ...] piecewise velocity remap, or {"gamma": g}: written velocity -> layer velocity.
#                     Orchestral libraries key layers on velocity (horn top layer v>=95): remap so the score's arc
#                     actually reaches it.
#   bend_range_cents - pitch bend range for per-note `c` cents (default 200 = +-2 semitones, MIDI standard).
#   sub_hp          - a ratio of the played note's fundamental (0.5 = one octave under it), or null: a 4-pole high-pass
#                     at that frequency on every voice. A harmonic source radiates no partial below its fundamental, so
#                     what a sample holds down there is the room it was recorded in (HVAC, traffic, the stage floor, a
#                     piano's frame and pedal thumps). Twenty parts that each carry that rumble sum to a broadband 60-300
#                     Hz band with no pitch in it, which reads as a microphone in the wind. Pitched instruments only: a
#                     drum's key is a map slot, not a fundamental. Skipped where the cut would fall under 20 Hz.
#   python_voice    - true renders each voice with numpy instead of the Rust voice (musicgen_dsp_rs.sfz_voice_f32);
#                     the two agree to the bit without a filter and to ~-130 dB with one. For A/B checks and debugging.
PLAY_DEFAULTS = dict(min_release_s=0.03, sample_end_fade_s=0.04, same_key='release', same_key_release_s=0.12,
                     interp='cubic', auto_loop=None, sub_hp=None, pedal=False, vel_curve=None, bend_range_cents=200.0,
                     python_voice=False)


def remap_velocity(v, curve):
    """Written velocity (0-127) -> layer velocity through a piecewise curve or gamma. Never crosses 1-127."""
    if not curve:
        return v
    v = float(np.clip(float(v), 0.0, 127.0))
    if isinstance(curve, dict):
        g = float(curve.get('gamma', 1.0) or 1.0)
        return int(np.clip(round(127.0 * (v / 127.0) ** g), 1, 127))
    if isinstance(curve, (list, tuple)) and len(curve) >= 2:
        xs = [float(p[0]) for p in curve]
        ys = [float(p[1]) for p in curve]
        return int(np.clip(round(float(np.interp(v, xs, ys))), 1, 127))
    return int(np.clip(round(v), 1, 127))
AUTO_LOOP_DEFAULTS = dict(start_frac=0.35, end_frac=0.8, xfade_s=0.35, min_loop_s=0.6)
STATS = {}


def _count(key, n=1):
    STATS[key] = STATS.get(key, 0) + n


def play_options(blk):
    """PLAY_DEFAULTS overlaid by the block's `play` object (a library preset's `play` is merged in by sfz_render)."""
    opts = dict(PLAY_DEFAULTS)
    raw = dict((blk or {}).get('play') or {})
    # legacy flat keys on the block itself (pedal / vel_curve) merge into play
    for k in ('pedal', 'vel_curve', 'bend_range_cents'):
        if k in (blk or {}) and k not in raw:
            raw[k] = blk[k]
    unknown = sorted(set(raw) - set(PLAY_DEFAULTS))
    if unknown:
        raise ValueError(f'sfz play takes only {", ".join(sorted(PLAY_DEFAULTS))} (got {", ".join(unknown)})')
    opts.update(raw)
    al = opts.get('auto_loop')
    if al is True:
        opts['auto_loop'] = dict(AUTO_LOOP_DEFAULTS)
    elif isinstance(al, dict):
        bad = sorted(set(al) - set(AUTO_LOOP_DEFAULTS))
        if bad:
            raise ValueError(f'auto_loop takes only {", ".join(sorted(AUTO_LOOP_DEFAULTS))} (got {", ".join(bad)})')
        opts['auto_loop'] = dict(AUTO_LOOP_DEFAULTS, **al)
    elif al not in (None, False):
        raise ValueError(f'auto_loop must be true, false or an object, got {al!r}')
    else:
        opts['auto_loop'] = None
    if opts['same_key'] not in ('release', 'stack'):
        raise ValueError('same_key must be "release" or "stack"')
    if opts['interp'] not in ('cubic', 'linear'):
        raise ValueError('interp must be "cubic" or "linear"')
    sh = opts.get('sub_hp')
    if sh is not None and (isinstance(sh, bool) or not isinstance(sh, (int, float)) or not 0.0 < float(sh) <= 1.0):
        raise ValueError(f'sub_hp must be null or a ratio of the fundamental in (0, 1], got {sh!r}')
    return opts


def sub_hp_hz(pitch, ratio):
    """The sub-fundamental high-pass frequency for a MIDI pitch (12-TET, A4 = 440 Hz), or None when off or under 20 Hz."""
    if not ratio:
        return None
    fc = float(ratio) * 440.0 * 2.0 ** ((float(pitch) - 69.0) / 12.0)
    return fc if fc >= 20.0 else None


def _xf_gain(x, lo_in, hi_in, lo_out, hi_out, curve):
    """SFZ crossfade gain for a controller or velocity value x (array or scalar): fades in over [lo_in, hi_in] and out
    over [lo_out, hi_out]; 'power' is the equal-power curve (sqrt), 'gain' linear."""
    x = np.asarray(x, dtype=np.float64)
    g = np.ones_like(x)
    if hi_in > lo_in:
        g = g * np.clip((x - lo_in) / (hi_in - lo_in), 0.0, 1.0)
    elif hi_in == lo_in and hi_in > 0:
        g = g * (x >= hi_in)
    if hi_out > lo_out:
        g = g * np.clip((hi_out - x) / (hi_out - lo_out), 0.0, 1.0)
    elif hi_out == lo_out and lo_out < 127:
        g = g * (x <= lo_out)
    return np.sqrt(g) if curve == 'power' else g


# The SFZ `fil_type` values this engine plays (mirrors sfz_core::dsp::FILTER_TYPES). Any other value is reported as
# `fil_type=<name>` in the opcode report and plays unfiltered.
FILTER_TYPES = ('lpf_1p', 'hpf_1p', 'lpf_2p', 'hpf_2p', 'bpf_2p', 'brf_2p', 'lpf_4p', 'hpf_4p', 'lpf_6p', 'hpf_6p',
                'pkf_2p', 'peq', 'lsh', 'hsh')
BUTTER6_Q = (0.5176, 0.7071, 1.9319)


def _biquad(kind, fc, q, sr, gain_db=0.0):
    """RBJ cookbook coefficients (b0, b1, b2, a1, a2), as sfz_core::dsp::biquad_gain: `gain_db` (`fil_gain`) for
    the peaking and shelving types; the `*_1p` types are the bilinear one-pole forms."""
    fc = float(np.clip(fc, 20.0, sr * 0.49))
    if kind in ('lpf_1p', 'hpf_1p'):
        k = math.tan(math.pi * fc / sr)
        a1 = (k - 1.0) / (k + 1.0)
        b = [k / (1.0 + k), k / (1.0 + k), 0.0] if kind == 'lpf_1p' else [1.0 / (1.0 + k), -1.0 / (1.0 + k), 0.0]
        return np.array(b, float), np.array([1.0, a1, 0.0], float)
    w0 = 2.0 * math.pi * fc / sr
    cw, sw = math.cos(w0), math.sin(w0)
    if kind in ('pkf_2p', 'peq'):
        a = 10.0 ** (gain_db / 40.0)
        alpha = sw / (2.0 * max(1e-3, q))
        b = [1.0 + alpha * a, -2.0 * cw, 1.0 - alpha * a]
        d = [1.0 + alpha / a, -2.0 * cw, 1.0 - alpha / a]
        return np.array(b, float) / d[0], np.array(d, float) / d[0]
    if kind in ('lsh', 'hsh'):
        a = 10.0 ** (gain_db / 40.0)
        sa = 2.0 * math.sqrt(a) * sw / 2.0 * math.sqrt(2.0)
        if kind == 'lsh':
            b = [a * ((a + 1.0) - (a - 1.0) * cw + sa), 2.0 * a * ((a - 1.0) - (a + 1.0) * cw), a * ((a + 1.0) - (a - 1.0) * cw - sa)]
            d = [(a + 1.0) + (a - 1.0) * cw + sa, -2.0 * ((a - 1.0) + (a + 1.0) * cw), (a + 1.0) + (a - 1.0) * cw - sa]
        else:
            b = [a * ((a + 1.0) + (a - 1.0) * cw + sa), -2.0 * a * ((a - 1.0) + (a + 1.0) * cw), a * ((a + 1.0) + (a - 1.0) * cw - sa)]
            d = [(a + 1.0) - (a - 1.0) * cw + sa, 2.0 * ((a - 1.0) - (a + 1.0) * cw), (a + 1.0) - (a - 1.0) * cw - sa]
        return np.array(b, float) / d[0], np.array(d, float) / d[0]
    alpha = sw / (2.0 * max(1e-3, q))
    if kind.startswith(('lpf', 'lp')):
        b = [(1.0 - cw) / 2.0, 1.0 - cw, (1.0 - cw) / 2.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('hpf', 'hp')):
        b = [(1.0 + cw) / 2.0, -(1.0 + cw), (1.0 + cw) / 2.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('bpf', 'bp')):
        b = [alpha, 0.0, -alpha]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    elif kind.startswith(('brf', 'br', 'notch')):
        b = [1.0, -2.0 * cw, 1.0]
        a = [1.0 + alpha, -2.0 * cw, 1.0 - alpha]
    else:
        return None
    a0 = a[0]
    return np.array(b, float) / a0, np.array(a, float) / a0


def _filter_sections(kind, fc, q, gain_db, sr):
    """The biquad sections of one filter type (mirrors sfz_core::dsp::filter_sections): 1 for a two-pole or
    one-pole type, 2 for a 4-pole type, 3 for a 6-pole type, [] for an unsupported type."""
    if kind == 'lpf_4p':
        return [_biquad('lpf_2p', fc, qq, sr) for qq in BUTTER4_Q]
    if kind == 'hpf_4p':
        return [_biquad('hpf_2p', fc, qq, sr) for qq in BUTTER4_Q]
    if kind == 'lpf_6p':
        return [_biquad('lpf_2p', fc, qq, sr) for qq in BUTTER6_Q]
    if kind == 'hpf_6p':
        return [_biquad('hpf_2p', fc, qq, sr) for qq in BUTTER6_Q]
    if kind in FILTER_TYPES:
        ba = _biquad(kind, fc, q, sr, gain_db)
        return [ba] if ba is not None else []
    return []


def _filter_jitter(pitch, random_c):
    """Deterministic per-pitch jitter in [-1, 1] for `fil_random` (mirrors render.rs::filter_jitter)."""
    if not random_c:
        return 0.0
    h = (int(pitch) * 1103515245 + int(random_c * 1000.0)) & 0xffff
    return (h / 65535.0) * 2.0 - 1.0


def _filter_fc(cutoff, pitch, vel, keytrack, keycenter, veltrack, random_c):
    """The A1 cutoff: cutoff * 2^(((key - keycenter)*keytrack + veltrack*vel/127 + random*jitter)/1200)."""
    return cutoff * 2.0 ** (((pitch - keycenter) * keytrack + veltrack * (vel / 127.0)
                              + random_c * _filter_jitter(pitch, random_c)) / 1200.0)


def _lfo_wave(wave, u):
    """One LFO wave value at phase `u` in [0, 1) (sfiz/ARIA numbers, mirrors sfz_core::dsp::lfo_wave): 0
    triangle, 1 sine, 2 pulse 75, 3 square, 4 pulse 25, 5 pulse 12.5, 6 ramp, 7 saw. The pulses are unipolar
    (0..1), all others bipolar (-1..1). Any other number is triangle-shaped after wrap."""
    u = float(u)
    if wave == 1:
        x = 2.0 * u - 1.0
        return -4.0 * x * (1.0 - abs(x))
    if wave == 2:
        return 1.0 if u < 0.75 else -1.0
    if wave == 3:
        return 1.0 if u < 0.5 else -1.0
    if wave == 4:
        return 1.0 if u < 0.25 else -1.0
    if wave == 5:
        return 1.0 if u < 0.125 else -1.0
    if wave == 6:
        return 2.0 * u - 1.0
    if wave == 7:
        return 1.0 - 2.0 * u
    return (4.0 * u - 1.0) if u < 0.5 else (3.0 - 4.0 * u)


def _eq_coeffs(kind, freq, bw, gain, sr):
    """One EQ band (mirrors sfz_core::dsp::eq_biquad): RBJ cookbook biquad, normalised by a0, as (b, a) arrays.
    `kind` is `peak` (default), `lshelf` or `hshelf`; `bw` in octaves (0.001..4) maps to the peaking Q
    `sqrt(2^bw)/(2^bw - 1)`, `gain` in dB. The shelf coefficients use the sign pattern `_biquad` already ships
    for `lsh`/`hsh`, where the DC gain is exactly `g` for any bandwidth."""
    f0 = min(max(float(freq), 0.5), 0.495 * float(sr))
    bw = min(max(float(bw), 0.001), 4.0)
    g = 10.0 ** (float(gain) / 40.0)
    w0 = 2.0 * math.pi * f0 / float(sr)
    cw, sw = math.cos(w0), math.sin(w0)
    # the cookbook's bandwidth alpha (the analog-digital relation `1/Q = 2 sinh((ln2/2) bw w0 / sin w0)`)
    alpha = sw * math.sinh(0.5 * math.log(2.0) * bw * w0 / max(sw, 1e-9))
    sa = 2.0 * math.sqrt(g) * alpha
    if kind == 'lshelf':
        b = [g * ((g + 1.0) - (g - 1.0) * cw + sa),
             2.0 * g * ((g - 1.0) - (g + 1.0) * cw),
             g * ((g + 1.0) - (g - 1.0) * cw - sa)]
        a = [(g + 1.0) + (g - 1.0) * cw + sa,
             -2.0 * ((g - 1.0) + (g + 1.0) * cw),
             (g + 1.0) + (g - 1.0) * cw - sa]
    elif kind == 'hshelf':
        b = [g * ((g + 1.0) + (g - 1.0) * cw + sa),
             -2.0 * g * ((g - 1.0) + (g + 1.0) * cw),
             g * ((g + 1.0) + (g - 1.0) * cw - sa)]
        a = [(g + 1.0) - (g - 1.0) * cw + sa,
             2.0 * ((g - 1.0) - (g + 1.0) * cw),
             (g + 1.0) - (g - 1.0) * cw - sa]
    else:  # peak (default for any unknown type, as sfizz's EqType default)
        b = [1.0 + alpha * g, -2.0 * cw, 1.0 - alpha * g]
        a = [1.0 + alpha / g, -2.0 * cw, 1.0 - alpha / g]
    a0 = a[0]
    return np.array(b, float) / a0, np.array(a, float) / a0


def _lfo_series(spec, depth, depth_cc, v1, n_blocks, cc_fn, on_s, sr):
    """One LFO's contribution: the sfizz/ARIA wave value over the note, per 32-sample block, times the
    (possibly modulated) depth (mirrors render.rs::lfo_series). Delay/fade extras are sampled once at the
    note-on (as in sfizz `LFO::start`), while freq, phase offset and depth follow the controllers per block.
    For SFZ v1 LFOs (`v1`) `wave` uses the v1 numbers (0 sine, 1 triangle, 2 square, 3 saw); for v2 the ARIA
    numbers directly."""
    out = np.zeros(n_blocks, dtype=np.float64)
    if depth == 0.0 and not depth_cc:
        return out
    delay = max(0.0, spec['delay'] + _cc_stage(spec.get('delay_cc', {}), cc_fn, on_s))
    fade = max(0.0, spec['fade'] + _cc_stage(spec.get('fade_cc', {}), cc_fn, on_s))
    wave = spec['wave']
    if v1:
        wave = {0: 1, 1: 0, 2: 3, 3: 7}.get(wave, wave)      # v1 numbers -> ARIA numbers
    wave2 = -1 if v1 else spec['wave2']
    sub = wave2 >= 0
    uscale, s2s = spec['scale'], spec['scale2']
    dt = 32.0 / float(sr)
    cycles = 0.0
    for b in range(n_blocks):
        i0 = b * 32
        t = on_s + i0 / float(sr)
        t_since = (i0 + 16) / float(sr)
        if t_since < delay:
            continue
        freq = max(0.0, spec['freq'] + _cc_stage(spec.get('freq_cc', {}), cc_fn, t))
        cycles += freq * dt
        if spec['count'] > 0.0 and cycles > spec['count']:
            cycles = spec['count']
        phase = (spec['phase'] + _cc_stage(spec.get('phase_cc', {}), cc_fn, t)) % 1.0
        u = (cycles + phase) % 1.0
        acc = spec['offset'] + uscale * _lfo_wave(wave, u)
        if sub:
            u2 = (cycles * spec['ratio2']) % 1.0
            acc += spec['offset2'] + s2s * _lfo_wave(wave2, u2)
        den = uscale + (s2s if sub else 0.0)
        shape = acc / den if abs(den) > 1e-9 else 0.0
        dep = depth + _cc_stage(depth_cc, cc_fn, t)
        ff = 1.0 if fade <= 0.0 else min(max((t_since - delay) / fade, 0.0), 1.0)
        out[b] = shape * dep * ff
    return out


def _eval_mods(reg, n_blocks, cc_fn, on_s, sr):
    """All of a region's LFOs as per-block series, clamped to each target's sfizz depth range
    (mirrors render.rs::eval_mods)."""
    m = dict(pitch=np.zeros(n_blocks), gain_db=np.zeros(n_blocks), amplitude_pct=np.zeros(n_blocks),
             pan=np.zeros(n_blocks), width=np.zeros(n_blocks), cut=np.zeros(n_blocks), cut2=np.zeros(n_blocks),
             res=np.zeros(n_blocks), res2=np.zeros(n_blocks), eq=np.zeros((n_blocks, 9)), any=False)
    has_v1 = (reg['pitchlfo_depth'] != 0.0 or reg['pitchlfo_depth_cc']
              or reg['amplfo_depth'] != 0.0 or reg['amplfo_depth_cc']
              or reg['fillfo_depth'] != 0.0 or reg['fillfo_depth_cc'])
    m['pitch'] += _lfo_series(reg['pitchlfo'], reg['pitchlfo_depth'], reg['pitchlfo_depth_cc'], True,
                               n_blocks, cc_fn, on_s, sr)
    m['gain_db'] += _lfo_series(reg['amplfo'], reg['amplfo_depth'], reg['amplfo_depth_cc'], True,
                                 n_blocks, cc_fn, on_s, sr)
    m['cut'] += _lfo_series(reg['fillfo'], reg['fillfo_depth'], reg['fillfo_depth_cc'], True,
                             n_blocks, cc_fn, on_s, sr)
    if has_v1:
        m['any'] = True
    for ln, spec in reg['lfos'].items():
        for name, tgt in reg['lfo_targets'].get(ln, {}).items():
            series = _lfo_series(spec, tgt['depth'], tgt['oncc'], False, n_blocks, cc_fn, on_s, sr)
            if name == 'pitch':
                m['pitch'] += series
            elif name == 'volume':
                m['gain_db'] += series
            elif name == 'amplitude':
                m['amplitude_pct'] += series
            elif name == 'pan':
                m['pan'] += series
            elif name == 'width':
                m['width'] += series
            elif name == 'cutoff':
                m['cut'] += series
            elif name == 'cutoff2':
                m['cut2'] += series
            elif name == 'resonance':
                m['res'] += series
            elif name == 'resonance2':
                m['res2'] += series
            elif name.endswith('gain') and name.startswith('eq'):
                m['eq'][:, _eq_band(name) * 3 + 2] += series
            elif name.endswith('freq') and name.startswith('eq'):
                m['eq'][:, _eq_band(name) * 3] += series
            elif name.endswith('bw') and name.startswith('eq'):
                m['eq'][:, _eq_band(name) * 3 + 1] += series
            m['any'] = True
    for k, lo, hi in (('pitch', -1200.0, 1200.0), ('gain_db', -10.0, 10.0), ('amplitude_pct', -125.0, 125.0),
                      ('pan', -100.0, 100.0), ('width', -100.0, 100.0), ('cut', -1200.0, 1200.0),
                      ('cut2', -1200.0, 1200.0), ('res', -96.0, 96.0), ('res2', -96.0, 96.0)):
        m[k] = np.clip(m[k], lo, hi)
    return m


def _eq_band(name):
    """Band index 0..2 from an `eqN<field>` target name."""
    return {2: 1, 3: 2}.get(int(name[2]), 0)


def _has_dyn_filter(reg):
    if reg.get('cutoff_cc') or reg.get('resonance_cc') or reg.get('cutoff2_cc') or reg.get('resonance2_cc'):
        return True
    if _fileg_active(reg, 100.0):
        return True
    # A4: an EQ band with any content, or a filter LFO (fillfo and the cutoff/resonance targets)
    eq = reg.get('eq')
    if eq and any(b['gain'] != 0.0 or b['vel2gain'] != 0.0 or b['vel2freq'] != 0.0 or b['freq_cc']
                  or b['gain_cc'] or b['bw_cc'] for b in eq):
        return True
    if reg.get('fillfo_depth', 0.0) != 0.0 or reg.get('fillfo_depth_cc'):
        return True
    for tgts in reg.get('lfo_targets', {}).values():
        for name in tgts:
            if name in ('cutoff', 'cutoff2', 'resonance', 'resonance2') or name.startswith('eq'):
                return True
    return False


def _fileg_active(reg, vel):
    """A3: the region carries a filter envelope (mirrors render.rs `fileg_active`)."""
    if abs(reg.get('fileg_depth', 0.0) + reg.get('fileg_vel2depth', 0.0) * (vel / 127.0)) > 1e-12:
        return True
    if reg.get('fileg_depth_oncc') or reg.get('fileg_start', 0.0) != 0.0 or reg.get('fileg_sustain', 0.0) != 0.0:
        return True
    return any(_seconds(reg[k], 1.0) > 0.0 for k in ('fileg_attack', 'fileg_decay', 'fileg_hold', 'fileg_delay')) \
        or bool(reg.get('fileg_attack_oncc') or reg.get('fileg_decay_oncc') or reg.get('fileg_delay_oncc'))


def _static_biquads(reg, pitch, vel, sr):
    """[b0, b1, b2, a1, a2] sections for the Rust voice binding: filter 1, filter 2, then the caller's sub_hp."""
    out = []
    for kind, cutoff, res, kt, kc, vt, rnd, gain, _cc, _rcc in _stage_values(reg, pitch, vel):
        fc = _filter_fc(cutoff, pitch, vel, kt, kc, vt, rnd)
        q = 0.7071 * 10.0 ** (res / 20.0)
        out.extend(_filter_sections(kind, fc, q, gain, sr))
    return out


def _stage_values(reg, pitch, vel):
    """The raw per-stage values for `_static_biquads` and `_apply_filter` (a tuple per active filter stage)."""
    out = []
    specs = [('fil_type', 'cutoff', 'resonance', 'fil_keytrack', 'fil_keycenter', 'fil_veltrack', 'fil_random',
              'fil_gain', 'cutoff_cc', 'resonance_cc')]
    if reg.get('fil2_type'):
        specs.append(('fil2_type', 'cutoff2', 'resonance2', 'fil2_keytrack', 'fil2_keycenter', 'fil2_veltrack',
                      'fil2_random', 'fil2_gain', 'cutoff2_cc', 'resonance2_cc'))
    for tk, ck, rk, ktk, kck, vtk, rnk, gk, cck, rcck in specs:
        if reg[ck] and reg[ck] > 0 and reg[tk] in FILTER_TYPES:
            out.append((reg[tk], reg[ck], reg[rk], reg[ktk], reg[kck], reg[vtk], reg[rnk], reg[gk], reg[cck], reg[rcck]))
    return out


def _filter_fft(y, b, a, sr):
    """Apply one biquad to each channel in the frequency domain: the same spectral shape as the difference
    equation, with no scipy and no per-sample loop. Padded so the ringing of a note does not wrap to its start."""
    if len(y) < 8:
        return y
    n = 1 << int(np.ceil(np.log2(len(y) + 1024)))
    w = np.fft.rfftfreq(n, 1.0 / sr)
    z = np.exp(-2j * np.pi * w / sr)
    h = (b[0] + b[1] * z + b[2] * z * z) / (1.0 + a[1] * z + a[2] * z * z)
    for c in range(y.shape[1]):
        y[:, c] = np.fft.irfft(np.fft.rfft(y[:, c], n) * h, n)[:len(y)]
    return y


def _apply_filter(y, reg, pitch, vel, sr):
    """The static filter chain (filter 1, filter 2), each section in the frequency domain (A1)."""
    for kind, cutoff, res, kt, kc, vt, rnd, gain, _cc, _rcc in _stage_values(reg, pitch, vel):
        fc = _filter_fc(cutoff, pitch, vel, kt, kc, vt, rnd)
        q = 0.7071 * 10.0 ** (res / 20.0)       # resonance in dB: 0 is a Butterworth response
        for b, a in _filter_sections(kind, fc, q, gain, sr):
            y = _filter_fft(y, b, a, sr)
    return y


def _vel_gain(reg, vel):
    """A2: the static velocity gain. `amp_velcurve_N` points (linear, implicit (0,0) and (127,1) unless overridden)
    replace the `amp_veltrack` curve when present (mirrors render.rs::vel_gain)."""
    pts_map = reg.get('amp_velcurve') or {}
    if pts_map:
        pts = dict(pts_map)
        pts.setdefault(0, 0.0)
        pts.setdefault(127, 1.0)
        xs = sorted(pts)
        return float(min(max(np.interp(float(vel), xs, [pts[x] for x in xs]), 0.0), 4.0))
    return (max(0.0, float(vel)) / 127.0) ** (2.0 * max(0.0, reg['amp_veltrack']) / 100.0)


def _static_gain(reg, pitch, vel):
    """A2: velocity gain, volume/amplitude hierarchy (dB added, percent multiplied), amp_keytrack and amp_random."""
    amp = ((reg['amplitude'] / 100.0) * (reg['global_amplitude'] / 100.0)
           * (reg['master_amplitude'] / 100.0) * (reg['group_amplitude'] / 100.0))
    db = (reg['volume'] + reg['global_volume'] + reg['master_volume'] + reg['group_volume']
          + (pitch - reg['amp_keycenter']) * reg['amp_keytrack'])
    if reg['amp_random']:
        db += reg['amp_random'] * _filter_jitter(pitch, reg['amp_random'])
    return _vel_gain(reg, vel) * amp * 10.0 ** (db / 20.0)


def _static_pan(reg, pitch, vel):
    """A2: pan + position + pan_veltrack + pan_keytrack + pan_random, clamped -100..100."""
    p = (reg['pan'] + reg['position'] + reg['pan_veltrack'] * (vel / 127.0)
         + (pitch - reg['pan_keycenter']) * reg['pan_keytrack'])
    if reg['pan_random']:
        p += reg['pan_random'] * _filter_jitter(pitch, reg['pan_random'])
    return float(min(max(p, -100.0), 100.0))


def _amp_pan_active(reg):
    lfo_pw = False
    for tgts in reg.get('lfo_targets', {}).values():
        if 'pan' in tgts or 'width' in tgts:
            lfo_pw = True
    return bool(reg.get('gain_cc') or reg.get('amplitude_cc') or reg.get('pan_cc') or reg.get('width_cc')
                or lfo_pw or abs(reg.get('width', 100.0) - 100.0) > 1e-9)


def _apply_amp_pan(y, reg, pitch, vel, sr, cc_fn, on_s):
    """A2: the post-voice gain/amplitude/pan/width stage (mirrors render.rs::apply_amp_pan). A4 adds the
    `lfoN_pan`/`lfoN_width` per-block terms, folded in before the same smoothing."""
    m = len(y)
    if m == 0 or not _amp_pan_active(reg):
        return y
    w0 = min(max(reg.get('width', 100.0), -100.0), 100.0)
    has_cc = bool(reg.get('gain_cc') or reg.get('amplitude_cc') or reg.get('pan_cc') or reg.get('width_cc'))
    lfo_pw = False
    for tgts in reg.get('lfo_targets', {}).values():
        if 'pan' in tgts or 'width' in tgts:
            lfo_pw = True
    has_cc = has_cc or lfo_pw
    if not has_cc:
        if abs(w0 - 100.0) > 1e-9:
            wf = w0 / 100.0
            mid = 0.5 * (y[:, 0] + y[:, 1])
            side = 0.5 * (y[:, 0] - y[:, 1])
            y[:, 0] = mid + wf * side
            y[:, 1] = mid - wf * side
        return y
    if cc_fn is None:
        cc_fn = lambda n, t: 0.0
    HOP = 32
    ks = 1.0 - math.exp(-HOP / (sr * 0.005))
    base_pan = _static_pan(reg, pitch, vel)
    gl0, gr0 = _pan_gains(base_pan)
    gl0, gr0 = float(gl0), float(gr0)
    g_sm, p_sm, w_sm = 1.0, 0.0, w0
    nblocks = (m + HOP - 1) // HOP
    if lfo_pw:
        mods_ap = _eval_mods(reg, nblocks, cc_fn, on_s, sr)
        pan_lfo = mods_ap['pan'] if np.any(mods_ap['pan'] != 0.0) else None
        width_lfo = mods_ap['width'] if np.any(mods_ap['width'] != 0.0) else None
    else:
        pan_lfo = width_lfo = None
    for b in range(nblocks):
        i0, i1 = b * HOP, min(m, (b + 1) * HOP)
        t = on_s + i0 / float(sr)
        db = sum(v * float(cc_fn(n, t)) / 127.0 for n, v in reg['gain_cc'].items())
        ampx = sum(v * float(cc_fn(n, t)) / 127.0 for n, v in reg['amplitude_cc'].items())
        pdelta = sum(v * float(cc_fn(n, t)) / 127.0 for n, v in reg['pan_cc'].items())
        wx = sum(v * float(cc_fn(n, t)) / 127.0 for n, v in reg['width_cc'].items())
        if pan_lfo is not None:
            pdelta += float(pan_lfo[b])
        if width_lfo is not None:
            wx += float(width_lfo[b])
        g_target = 10.0 ** (db / 20.0) * max(0.0, 1.0 + ampx / 100.0)
        w_target = min(max(w0 + wx, -100.0), 100.0)
        if b == 0:
            g_sm, p_sm, w_sm = g_target, pdelta, w_target
        else:
            g_sm += (g_target - g_sm) * ks
            p_sm += (pdelta - p_sm) * ks
            w_sm += (w_target - w_sm) * ks
        p_new = min(max(base_pan + p_sm, -100.0), 100.0)
        gl1, gr1 = _pan_gains(p_new)
        fl = float(gl1) / max(gl0, 1e-4)
        fr = float(gr1) / max(gr0, 1e-4)
        wf = w_sm / 100.0
        seg = y[i0:i1].astype(np.float64)
        mid = 0.5 * (seg[:, 0] + seg[:, 1])
        side = 0.5 * (seg[:, 0] - seg[:, 1])
        y[i0:i1, 0] = ((mid + wf * side) * fl * g_sm).astype(np.float32)
        y[i0:i1, 1] = ((mid - wf * side) * fr * g_sm).astype(np.float32)
    return y


def _apply_filter_dyn(y, reg, pitch, vel, sr, cc_fn, on_s, sample_s=None, n_hold=None):
    """A1: a controller-driven filter. The coefficients are rebuilt every 32 samples from the cutoff smoothed with a
    5 ms one-pole and run with a stateful biquad (scipy.signal.lfilter), the same arithmetic as
    `render.rs::apply_dyn_filter`. `cc_fn(num, t)` is the controller value at time t for this note.
    A3: the `fileg` envelope adds `level * depth` cents to every stage's cutoff, per block (same as Rust)."""
    m = len(y)
    if m < 8 or not _has_dyn_filter(reg):
        return y
    import scipy.signal as sig
    HOP = 32
    ks = 1.0 - math.exp(-HOP / (sr * 0.005))
    stages = []
    for kind, cutoff, res, kt, kc, vt, rnd, gain, cc, rcc in _stage_values(reg, pitch, vel):
        stages.append(dict(kind=kind, base_fc=_filter_fc(cutoff, pitch, vel, kt, kc, vt, rnd), res_db=res,
                           gain_db=gain, cents_cc=cc, res_cc=rcc))
    # A4: the EQ bands (static or lfoN_eq...-driven), the velocity terms resolved, any content only
    mods_n = (m + HOP - 1) // HOP
    mods = _eval_mods(reg, mods_n, cc_fn, on_s, sr)
    eq_bands = []
    for i, b in enumerate(reg.get('eq') or []):
        has = (b['gain'] != 0.0 or b['vel2gain'] != 0.0 or b['vel2freq'] != 0.0 or b['freq_cc']
               or b['gain_cc'] or b['bw_cc'] or np.any(mods['eq'][:, i * 3:i * 3 + 3] != 0.0))
        if not has:
            continue
        eq_bands.append(dict(kind=b['type'],
                             base_freq=max(0.0, b['freq'] + b['vel2freq'] * (vel / 127.0)),
                             base_bw=b['bw'], base_gain=b['gain'] + b['vel2gain'] * (vel / 127.0),
                             freq_cc=b['freq_cc'], gain_cc=b['gain_cc'], bw_cc=b['bw_cc'],
                             lfo=mods['eq'][:, i * 3:i * 3 + 3]))
    if not stages and not eq_bands:
        return y
    if sample_s is None:
        sample_s = 0.0
    fbase = _eg9(reg, _FILEG_KEYS, sample_s, vel, None, on_s)
    fbase[8] = reg.get('fileg_release_shape', 0.0)
    fdepth = reg.get('fileg_depth', 0.0) + reg.get('fileg_vel2depth', 0.0) * (vel / 127.0)
    frel = max(0.0, _seconds(reg['fileg_release'], sample_s) + reg.get('fileg_vel2release', 0.0) * (vel / 127.0)
                 + _cc_stage(reg.get('fileg_release_oncc', {}), cc_fn, on_s))
    fhas = _fileg_active(reg, vel)
    fnh = n_hold if n_hold is not None else m
    nsec = sum(2 if s['kind'] in ('lpf_4p', 'hpf_4p') else 3 if s['kind'] in ('lpf_6p', 'hpf_6p') else 1
               for s in stages) + len(eq_bands)
    zi = [np.zeros((2, y.shape[1]), dtype=np.float64) for _ in range(nsec)]
    sm = [0.0] * len(stages)
    sm_eq = [np.zeros(3, dtype=np.float64) for _ in eq_bands]
    cut = mods['cut'] if mods['any'] else None
    cut2 = mods['cut2'] if mods['any'] else None
    resl = mods['res'] if mods['any'] else None
    res2l = mods['res2'] if mods['any'] else None
    nblocks = (m + HOP - 1) // HOP
    for b in range(nblocks):
        i0, i1 = b * HOP, min(m, (b + 1) * HOP)
        t = on_s + i0 / float(sr)
        fc_cents = 0.0
        if fhas:
            t_use = t if reg.get('fileg_dynamic') else on_s
            e = list(fbase)
            e[0] = max(0.0, e[0] + _cc_stage(reg.get('fileg_delay_oncc', {}), cc_fn, t_use))
            e[1] = max(0.0, e[1] + _cc_stage(reg.get('fileg_hold_oncc', {}), cc_fn, t_use))
            e[2] = max(0.0, e[2] + _cc_stage(reg.get('fileg_attack_oncc', {}), cc_fn, t_use))
            e[3] = max(0.0, e[3] + _cc_stage(reg.get('fileg_decay_oncc', {}), cc_fn, t_use))
            e[4] = float(min(max(e[4] + _cc_stage(reg.get('fileg_sustain_oncc', {}), cc_fn, t_use), 0.0), 100.0))
            e[5] = float(min(max(e[5] + _cc_stage(reg.get('fileg_start_oncc', {}), cc_fn, t_use), 0.0), 100.0))
            t_since = i0 / float(sr)
            if i0 < fnh:
                val = float(_eg_value(np.array([t_since]), e)[0])
            else:
                t_off = fnh / float(sr)
                g0 = float(_eg_value(np.array([t_off]), e)[0])
                u = float(min(max((t_since - t_off) / frel, 0.0), 1.0)) if frel > 0.0 else 1.0
                val = g0 * (1.0 - (u if e[8] == 0.0 else max(0.0, min(1.0, u)) ** (2.0 ** (e[8] / 4.0))))
            fc_cents = val * (fdepth + _cc_stage(reg.get('fileg_depth_oncc', {}), cc_fn, t_use))
        secs = []
        for si, s in enumerate(stages):
            cents = fc_cents + sum(c * float(cc_fn(n, t)) / 127.0 for n, c in s['cents_cc'].items())
            if cut is not None and si == 0:
                cents += float(cut[b])
            if cut2 is not None and (si == 1 or (si == 0 and len(stages) == 1)):
                cents += float(cut2[b])
            target = min(max(s['base_fc'] * 2.0 ** (cents / 1200.0), 20.0), sr * 0.45)
            if b == 0:
                sm[si] = target
                fc = target
            else:
                sm[si] += (target - sm[si]) * ks
                fc = sm[si]
            res = s['res_db'] + sum(c * float(cc_fn(n, t)) / 127.0 for n, c in s['res_cc'].items())
            if resl is not None and si == 0:
                res += float(resl[b])
            if res2l is not None and (si == 1 or (si == 0 and len(stages) == 1)):
                res += float(res2l[b])
            q = 0.7071 * 10.0 ** (res / 20.0)
            secs.extend(_filter_sections(s['kind'], fc, q, s['gain_db'], sr))
        # A4 EQ: per-band coefficients rebuilt every block (static bands too, as state), pushed through the
        # same stateful chain, so a waved band does not zipper (the params are 5 ms smoothed like the cutoff)
        for ei, e in enumerate(eq_bands):
            lfo_v = e['lfo'][b] if b < len(e['lfo']) else np.zeros(3)
            target = np.array([min(max(e['base_freq'] + _cc_stage(e['freq_cc'], cc_fn, t) + float(lfo_v[0]),
                                       0.5), 0.495 * float(sr)),
                               e['base_bw'] + _cc_stage(e['bw_cc'], cc_fn, t) + float(lfo_v[1]),
                               e['base_gain'] + _cc_stage(e['gain_cc'], cc_fn, t) + float(lfo_v[2])],
                              dtype=np.float64)
            if b == 0:
                sm_eq[ei] = target
                p = target
            else:
                sm_eq[ei] += (target - sm_eq[ei]) * ks
                p = sm_eq[ei]
            secs.append(_eq_coeffs(e['kind'], p[0], p[1], p[2], sr))
        for k, (bb, aa) in enumerate(secs):
            seg, zi[k] = sig.lfilter(bb, aa, y[i0:i1].astype(np.float64), axis=0, zi=zi[k])
            y[i0:i1] = seg.astype(np.float32)
    return y


# the two section Qs of a 4th-order Butterworth (1 / (2 cos(pi/8)), 1 / (2 cos(3 pi/8))): maximally flat above the cut,
# so a note an octave over it loses 0.02 dB, where two Q 0.707 sections lose 0.5 dB
BUTTER4_Q = (0.5412, 1.3066)


def _highpass(y, hz, sr, qs=(0.7071, 0.7071)):
    """A 4-pole high-pass: two Q 0.707 sections for a track's optional `dc_hp_hz`, or `BUTTER4_Q` for a true
    Butterworth response."""
    for q in qs:
        ba = _biquad('hpf_2p', hz, q, sr)
        y = _filter_fft(y, ba[0], ba[1], sr)
    return y


def _pan_gains(pan):
    """Equal-power pan: -100 hard left, 0 centre, 100 hard right."""
    th = (float(np.clip(pan, -100.0, 100.0)) + 100.0) / 200.0 * (math.pi / 2.0)
    return math.cos(th) * math.sqrt(2.0), math.sin(th) * math.sqrt(2.0)


def _cc_stage(cc_map, cc_fn, t):
    """One stage's `_onccN` terms at time t: the opcode value (seconds or percent at CC 127) times CC/127, added.
    `cc_fn is None` (no track controller path) contributes 0. Mirrors render.rs::cc_sum."""
    if not cc_map or cc_fn is None:
        return 0.0
    return float(sum(v * float(cc_fn(n, t)) / 127.0 for n, v in cc_map.items()))


def _eg_value(times, env):
    """One traditional envelope's level (0..1) at `times` (seconds from the note-on) for the 9 params:
    [delay, hold, attack, decay (seconds), sustain (%), start (%), attack_shape, decay_shape, release_shape].
    The delay holds `start`; attack rises start->1; hold holds 1; decay falls 1->sustain. Vectorised segment math;
    `sfz_core::voice::env_value` is the same formula per sample."""
    times = np.asarray(times, dtype=np.float64)
    d, h, a = max(0.0, env[0]), max(0.0, env[1]), max(1e-6, env[2])
    dec = max(0.0, env[3])
    sus = float(min(max(env[4], 0.0), 100.0)) / 100.0
    st = float(min(max(env[5], 0.0), 100.0)) / 100.0
    def bend(u, shape):
        return u if shape == 0.0 else np.power(np.clip(u, 0.0, 1.0), 2.0 ** (shape / 4.0))
    out = np.full(times.shape, sus, dtype=np.float64)
    out[times < d] = st
    m = (times >= d) & (times < d + a)
    if np.any(m):
        out[m] = st + (1.0 - st) * bend((times[m] - d) / a, env[6])
    m = (times >= d + a) & (times < d + a + h)
    if np.any(m):
        out[m] = 1.0
    if dec > 0.0:
        m = (times >= d + a + h) & (times < d + a + h + dec)
        if np.any(m):
            out[m] = 1.0 + (sus - 1.0) * bend((times[m] - d - a - h) / dec, env[7])
    return out


def _eg9(reg, keys, sample_s, vel, cc_fn, t):
    """One traditional envelope resolved for a note at one controller moment (the VoicePlan.env layout; mirrors
    render.rs::eg9). `keys` are the region dict names (delay/attack/... for ampeg, fileg_*/pitcheg_* for the others).
    Time keys hold _time values; the rest hold floats or {cc: value} maps."""
    delay_k, attack_k, hold_k, decay_k, sustain_k, start_k = keys[:6]
    vd, va, vh, vdec, vs = keys[6:11]
    d_cc, a_cc, h_cc, dec_cc, sus_cc, start_cc = keys[11:17]
    ashape, dshape = keys[17:19]
    vt = float(vel) / 127.0
    return [max(0.0, _seconds(reg[delay_k], sample_s) + reg[vd] * vt + _cc_stage(reg[d_cc], cc_fn, t)),
            max(0.0, _seconds(reg[hold_k], sample_s) + reg[vh] * vt + _cc_stage(reg[h_cc], cc_fn, t)),
            max(0.0, _seconds(reg[attack_k], sample_s) + reg[va] * vt + _cc_stage(reg[a_cc], cc_fn, t)),
            max(0.0, _seconds(reg[decay_k], sample_s) + reg[vdec] * vt + _cc_stage(reg[dec_cc], cc_fn, t)),
            float(min(max(reg[sustain_k] + reg[vs] * vt + _cc_stage(reg[sus_cc], cc_fn, t), 0.0), 100.0)),
            float(min(max(reg[start_k] + _cc_stage(reg[start_cc], cc_fn, t), 0.0), 100.0)),
            reg[ashape], reg[dshape], 0.0]


_AMP_KEYS = ('delay', 'attack', 'hold', 'decay', 'sustain', 'ampeg_start',
             'ampeg_vel2delay', 'vel2attack', 'ampeg_vel2hold', 'ampeg_vel2decay', 'ampeg_vel2sustain',
             'ampeg_delay_oncc', 'ampeg_attack_oncc', 'ampeg_hold_oncc', 'ampeg_decay_oncc', 'ampeg_sustain_oncc',
             'ampeg_start_oncc', 'ampeg_attack_shape', 'ampeg_decay_shape')
_FILEG_KEYS = ('fileg_delay', 'fileg_attack', 'fileg_hold', 'fileg_decay', 'fileg_sustain', 'fileg_start',
               'fileg_vel2delay', 'fileg_vel2attack', 'fileg_vel2hold', 'fileg_vel2decay', 'fileg_vel2sustain',
               'fileg_delay_oncc', 'fileg_attack_oncc', 'fileg_hold_oncc', 'fileg_decay_oncc', 'fileg_sustain_oncc',
               'fileg_start_oncc', 'fileg_attack_shape', 'fileg_decay_shape')
_PIT_KEYS = ('pitcheg_delay', 'pitcheg_attack', 'pitcheg_hold', 'pitcheg_decay', 'pitcheg_sustain', 'pitcheg_start',
             'pitcheg_vel2delay', 'pitcheg_vel2attack', 'pitcheg_vel2hold', 'pitcheg_vel2decay', 'pitcheg_vel2sustain',
             'pitcheg_delay_oncc', 'pitcheg_attack_oncc', 'pitcheg_hold_oncc', 'pitcheg_decay_oncc', 'pitcheg_sustain_oncc',
             'pitcheg_start_oncc', 'pitcheg_attack_shape', 'pitcheg_decay_shape')


# ------------------------------------------------------------------ one voice
def _player_vibrato_cents(n_blocks, sr, delay_ms, depth_cents, rate_hz, seed):
    """Mirror of sfz_core::player::delayed_vibrato_cents (A7)."""
    import math
    out = [0.0] * n_blocks
    if n_blocks <= 0 or abs(depth_cents) < 1e-9:
        return out
    wander = ((seed * 2654435761) % (2 ** 64)) / (2 ** 64)  # rough; redo below
    # deterministic per-note rate wander matching Rust: seed.wrapping_mul(2654435761) as f64 / u64::MAX - 0.5, *0.4
    s = (seed * 2654435761) & ((1 << 64) - 1)
    wander = (s / (2 ** 64 - 1) if (2 ** 64 - 1) else 0.0) - 0.5
    wander = wander * 0.4
    rate = max(0.5, rate_hz + wander)
    delay_s = max(0.0, delay_ms) / 1000.0
    fade_s = 0.45
    block_s = 32.0 / sr
    phase0 = ((seed * 1103515245) & ((1 << 64) - 1)) / (2 ** 64 - 1) * 2.0 * math.pi if (2 ** 64 - 1) else 0.0
    for b in range(n_blocks):
        t = (b + 0.5) * block_s
        if t < delay_s:
            out[b] = 0.0
            continue
        fade = (t - delay_s) / fade_s
        fade = max(0.0, min(1.0, fade))
        fade = fade * fade * (3.0 - 2.0 * fade)
        phase = 2.0 * math.pi * rate * (t - delay_s) + phase0
        out[b] = depth_cents * fade * math.sin(phase)
    return out


def _render_voice(reg, pitch, vel, on_s, off_s, sr, dyn_level, opts=None, level_curve=True, glide_cents=0.0, glide_s=0.0, bend_cents=0.0, cc_fn=None, offset_add=0):
    """(audio [n,2] float32, onset seconds) for one region playing one note.

    `opts` are the playback options (`play_options`); `level_curve` False skips the relative dynamics curve, for a patch
    whose own controller crossfade already carries the track's dynamics. `glide_cents`/`glide_s`: this note is slurred
    in from the one before it (render_track's join), so it starts `glide_cents` off pitch and slides to its written
    pitch over `glide_s` seconds, instead of a fresh attack at a fixed pitch — the one difference between a joined
    note and an ordinary one at this level (the softer velocity is applied by the caller, before region selection).
    `bend_cents`: a static pitch bend for this note (the score's per-note `c` cents, microtonal / expressive).
    """
    data, fs, axis = _load_sample(reg['sample'])
    n_src = len(data)
    start = int(np.clip(reg['offset'] + int(offset_add or 0), 0, n_src - 1))
    stop = int(np.clip(reg['end'] or n_src, start + 1, n_src))
    sample_s = (stop - start) / fs

    cents = ((pitch - reg['pitch_keycenter']) * reg['pitch_keytrack'] + reg['tune'] + 100.0 * reg['transpose']
              + float(bend_cents or 0.0) + reg.get('pitch_veltrack', 0.0) * (vel / 127.0))
    # pitch_onccN / tune_onccN: cents at CC 127, added
    if cc_fn is not None:
        for n, v in (reg.get('pitch_oncc') or {}).items():
            cents += v * float(cc_fn(n, on_s)) / 127.0
        for n, v in (reg.get('tune_oncc') or {}).items():
            cents += v * float(cc_fn(n, on_s)) / 127.0
    # pitch_random
    if reg.get('pitch_random', 0.0):
        salt = int(on_s * 100000.0) & 0x7fffffff
        cents += reg['pitch_random'] * _filter_jitter(pitch + salt, reg['pitch_random'])
    # pitch_veltrack (already applied above)
    step = (fs / float(sr)) * (2.0 ** (cents / 1200.0))

    # one_shot (and every release sample) plays the whole sample and ignores note-off; the rest hold until the
    # note ends, then take their release
    opts = PLAY_DEFAULTS if opts is None else opts
    file_loop = smpl_loop(reg['sample'])
    mode = reg['loop_mode']
    if mode is None:                                  # SFZ: no loop_mode means the sample's own loop, if it has one
        mode = 'loop_continuous' if file_loop else 'no_loop'
    one_shot = mode == 'one_shot' or reg['trigger'].startswith('release')
    if one_shot:
        n_hold = max(1, int(round((stop - start) / step)))
        n_rel = 0
    else:
        dur = max(0.02, float(off_s) - float(on_s))
        n_hold = max(1, int(round(dur * sr)))
        # A3: the sfzformat velocity term (`vel2 * vel / 127`, verified against sfizz) plus the CC term
        rel_s = _seconds(reg['release'], sample_s) + reg['vel2release'] * ((vel / 127.0))
        rel_s = rel_s + _cc_stage(reg.get('ampeg_release_oncc', {}), cc_fn, float(on_s))
        rel_s = max(0.0, rel_s)
        rel_s = max(rel_s, float(opts.get('min_release_s') or 0.0))
        n_rel = int(round(rel_s * sr)) if rel_s * sr > 8 else 0

    looping = mode in ('loop_continuous', 'loop_sustain')
    if reg['loop_end'] > 0:
        ls, le = max(0, reg['loop_start']), reg['loop_end']
    elif file_loop:
        ls, le = file_loop
    else:
        ls, le = max(0, reg['loop_start']), stop - 1
    le = int(min(max(le, ls), n_src - 1))
    looping = looping and le > ls
    # A note held past the end of a sample recorded without a loop: loop the steady middle with a crossfade (opt-in
    # per library), so a long note keeps sounding instead of running out into silence.
    al = opts.get('auto_loop')
    # only the HELD part decides: a short note whose release outlasts its recording just lets the recording's own
    # decay finish (a spiccato's 4 s release over a 1 s sample is not a reason to loop it)
    needed = (start + step * n_hold) > (stop - 1)
    if not looping and not one_shot and not reg['reverse'] and al and needed:
        a0 = start + int(float(al['start_frac']) * (stop - start))
        a1 = start + int(float(al['end_frac']) * (stop - start))
        if (a1 - a0) / fs >= float(al['min_loop_s']):
            ls, le, looping = a0, a1, True
            data = _xfade_loop(reg['sample'], data, ls, le, int(float(al['xfade_s']) * fs))
            _count('auto_looped')
    elif needed and not looping and not one_shot:
        _count('sample_ran_out')
    # A5 `loop_crossfade` (seconds): the loop seam equal-power crossfaded once (the same xfade the auto-loop uses)
    if looping and reg.get('loop_crossfade', 0.0) > 0 and le > ls:
        data = _xfade_loop(reg['sample'], data, ls, le, int(reg['loop_crossfade'] * fs))
    span = float(le - ls + 1)

    n_glide = int(round(glide_s * sr)) if (glide_cents and glide_s > 0 and not reg['reverse'] and not one_shot) else 0
    n_glide = min(n_glide, max(0, n_hold - 1))
    if _RS is None:
        _warn_numpy_voice()
    dyn = _has_dyn_filter(reg)
    # A3 ampeg: the note-on envelope (CC terms frozen at note-on), or one per 32-sample block when
    # `ampeg_dynamic=1` re-reads them as the note plays
    env9 = _eg9(reg, _AMP_KEYS, sample_s, vel, cc_fn, float(on_s))
    env9[8] = reg.get('ampeg_release_shape', 0.0)
    amp_live = bool(reg.get('ampeg_dynamic')) and any(reg.get(k) for k in (
        'ampeg_delay_oncc', 'ampeg_attack_oncc', 'ampeg_hold_oncc', 'ampeg_decay_oncc',
        'ampeg_sustain_oncc', 'ampeg_start_oncc', 'ampeg_release_oncc'))
    n_blocks = (n_hold + n_rel + 31) // 32
    dyn_env = None
    if amp_live:
        dyn_env = []
        for b in range(n_blocks):
            e = _eg9(reg, _AMP_KEYS, sample_s, vel, cc_fn, float(on_s) + (b * 32) / float(sr))
            e[8] = reg.get('ampeg_release_shape', 0.0)
            dyn_env.append(e)
    # A3 pitcheg: one read-rate multiplier per 32-sample block (release from the level at the note-off)
    pit_live = bool(reg.get('pitcheg_dynamic')) or any(reg.get(k) for k in (
        'pitcheg_delay_oncc', 'pitcheg_attack_oncc', 'pitcheg_hold_oncc', 'pitcheg_decay_oncc',
        'pitcheg_sustain_oncc', 'pitcheg_start_oncc', 'pitcheg_depth_oncc'))
    pit_mults = None
    if abs(reg.get('pitcheg_depth', 0.0) + reg.get('pitcheg_vel2depth', 0.0) * (vel / 127.0)) > 1e-12 \
            or reg.get('pitcheg_depth_oncc'):
        pit_mults = []
        pit_rel = max(0.0, _seconds(reg['pitcheg_release'], sample_s)
                      + reg.get('pitcheg_vel2release', 0.0) * (vel / 127.0)
                      + _cc_stage(reg.get('pitcheg_release_oncc', {}), cc_fn, float(on_s)))
        t_off = n_hold / float(sr)
        for b in range(n_blocks):
            i0 = b * 32
            t_since = i0 / float(sr)
            e = _eg9(reg, _PIT_KEYS, sample_s, vel, cc_fn, float(on_s) + t_since if pit_live else float(on_s))
            e[8] = reg.get('pitcheg_release_shape', 0.0)
            if i0 < n_hold:
                val = float(_eg_value(np.array([t_since]), e)[0])
            else:
                e0 = _eg9(reg, _PIT_KEYS, sample_s, vel, cc_fn, float(on_s) + t_off if pit_live else float(on_s))
                e0[8] = reg.get('pitcheg_release_shape', 0.0)
                g0 = float(_eg_value(np.array([t_off]), e0)[0])
                u = float(min(max((t_since - t_off) / pit_rel, 0.0), 1.0)) if pit_rel > 0.0 else 1.0
                val = g0 * (1.0 - (u if e[8] == 0.0 else max(0.0, min(1.0, u)) ** (2.0 ** (e[8] / 4.0))))
            depth = reg.get('pitcheg_depth', 0.0) + reg.get('pitcheg_vel2depth', 0.0) * (vel / 127.0) \
                + _cc_stage(reg.get('pitcheg_depth_oncc', {}), cc_fn, float(on_s) + t_since if pit_live else float(on_s))
            pit_mults.append(2.0 ** (val * depth / 1200.0))
    # A4: every LFO the region carries, per 32-sample block (the pitch cents fold into the same per-block
    # read-rate multipliers as the pitcheg; volume dB + amplitude percent into the note's gain multipliers)
    mods = _eval_mods(reg, n_blocks, cc_fn if cc_fn is not None else (lambda n, t: 0.0), float(on_s), sr)
    if mods['any'] and np.any(mods['pitch'] != 0.0):
        if pit_mults is None:
            pit_mults = [1.0] * n_blocks
        pit_mults = [pm * 2.0 ** (float(c) / 1200.0) for pm, c in zip(pit_mults, mods['pitch'])]
    # A7 player stage: delayed vibrato (per-block pitch cents), off when depth is 0
    _pl = opts.get('player') if isinstance(opts, dict) else None
    _vib = (_pl.get('vibrato') if isinstance(_pl, dict) else None)
    if isinstance(_vib, dict):
        _delay = float(_vib.get('delay_ms', 200.0))
        _depth = float(_vib.get('depth_cents', 0.0))
        _rate = float(_vib.get('rate_hz', 5.0))
        if abs(_depth) > 1e-9:
            _base = int((_pl.get('seed') if isinstance(_pl, dict) else 0) or 0)
            _seed = (_base + int(pitch) * 1103515245 + int(float(on_s) * 1e6)) & ((1 << 64) - 1)
            _cents = _player_vibrato_cents(n_blocks, float(sr), _delay, _depth, _rate, _seed)
            if pit_mults is None:
                pit_mults = [1.0] * n_blocks
            pit_mults = [pm * 2.0 ** (float(c) / 1200.0) for pm, c in zip(pit_mults, _cents)]
    _pl = opts.get('player') if isinstance(opts, dict) else None
    _player_factors = [1.0] * n_blocks
    if isinstance(_pl, dict):
        _ba = float(_pl.get('bow_attack_ms', 0.0) or 0.0)
        _rd = float(_pl.get('release_dip_db', 0.0) or 0.0)
        if _ba > 0.0:
            k = max(1, int(np.ceil((_ba / 1000.0 * float(sr)) / 32.0)))
            k = min(k, n_blocks)
            for b in range(k):
                _player_factors[b] *= (b + 1) / float(k)
        if abs(_rd) > 1e-9:
            dip = 10.0 ** (_rd / 20.0)
            for b in range(max(0, n_blocks - 2), n_blocks):
                _player_factors[b] *= dip
    def _apply_block_gain(y):
        if mods['any'] and (np.any(mods['gain_db'] != 0.0) or np.any(mods['amplitude_pct'] != 0.0)):
            m = len(y)
            for b in range((m + 31) // 32):
                i0, i1 = b * 32, min(m, (b + 1) * 32)
                g = 10.0 ** (float(mods['gain_db'][b]) / 20.0) * max(0.0, 1.0 + float(mods['amplitude_pct'][b]) / 100.0)
                g *= float(_player_factors[b]) if b < len(_player_factors) else 1.0
                if g != 1.0:
                    y[i0:i1] *= np.float32(g)
        elif any(f != 1.0 for f in _player_factors):
            m = len(y)
            for b in range((m + 31) // 32):
                i0, i1 = b * 32, min(m, (b + 1) * 32)
                g = float(_player_factors[b]) if b < len(_player_factors) else 1.0
                if g != 1.0:
                    y[i0:i1] *= np.float32(g)
        return y
    if _RS is not None and opts.get('interp', 'cubic') == 'cubic' and not opts.get('python_voice') and not dyn:
        # the volume/amplitude LFOs' per-block multipliers ride the Rust voice's gain, exactly as
        # VoicePlan.block_gain does in the whole-track renderer (the amp envelope's own per-block gain)
        bg = None
        if mods['any'] and (np.any(mods['gain_db'] != 0.0) or np.any(mods['amplitude_pct'] != 0.0)):
            bg = [10.0 ** (float(d) / 20.0) * max(0.0, 1.0 + float(v) / 100.0) * float(_player_factors[b])
                  for b, (d, v) in enumerate(zip(mods['gain_db'], mods['amplitude_pct']))]
        elif any(f != 1.0 for f in _player_factors):
            bg = [float(f) for f in _player_factors]
        y = _render_voice_rs(reg, pitch, vel, data, fs, start, stop, step, n_hold, n_rel, looping, ls, le, n_glide,
                             glide_cents, sample_s, sr, opts, env9=env9, dyn_env=dyn_env, pitcheg=pit_mults,
                             block_gain=bg)
        if _amp_pan_active(reg):
            y = _apply_amp_pan(y, reg, pitch, vel, sr, cc_fn, on_s)
        y, on_s = _voice_tail(y, reg, on_s, sr, dyn_level, level_curve)
        return y, on_s
    pit_frame = None
    if pit_mults is not None:
        pit_frame = np.array(pit_mults, dtype=np.float64)[(np.arange(n_hold + n_rel) // 32).clip(0, len(pit_mults) - 1)]
    if n_glide > 0:
        # a per-sample playback rate, ramped from `glide_cents` off pitch to on pitch over the glide window, then the
        # ordinary constant rate: idx is the rate's running sum, so the glide is heard as a pitch slide, not a step.
        ramp = glide_cents * (1.0 - np.arange(n_glide, dtype=np.float64) / n_glide)
        step_arr = np.full(n_hold, step, dtype=np.float64)
        step_arr[:n_glide] = step * 2.0 ** (ramp / 1200.0)
        if pit_frame is not None:
            step_arr = step_arr * pit_frame[:n_hold]
        advanced = np.concatenate(([0.0], np.cumsum(step_arr)[:-1]))
        idx = start + advanced
    elif pit_frame is not None:
        step_arr = step * pit_frame[:n_hold]
        advanced = np.concatenate(([0.0], np.cumsum(step_arr)[:-1]))
        idx = start + advanced
    else:
        idx = start + step * np.arange(n_hold, dtype=np.float64)
    if reg['reverse']:
        idx = (stop - 1) - (idx - start)
    ran_out_at = None
    if looping:
        over = idx > le
        idx[over] = ls + np.mod(idx[over] - ls, span)
    else:
        past = np.nonzero(idx > stop - 1)[0]
        if len(past) and not reg['reverse']:
            ran_out_at = int(past[0])
        np.minimum(idx, stop - 1, out=idx)

    if n_rel:
        # the release read advances step * (k+1) * pitcheg (the voice's own pitcheg multipliers, as Rust does)
        adv = step * np.arange(1, n_rel + 1, dtype=np.float64)
        if pit_frame is not None:
            adv = adv * pit_frame[n_hold:n_hold + n_rel]
        if looping:                                   # the loop keeps turning while the release fades it
            rel_pos = ls + np.mod((idx[-1] - ls) + adv, span)
        elif reg['reverse']:
            rel_pos = np.maximum(idx[-1] - adv, start)
        else:
            rel_pos = idx[-1] + adv
            if ran_out_at is None:
                p2 = np.nonzero(rel_pos > stop - 1)[0]
                if len(p2):
                    ran_out_at = n_hold + int(p2[0])
            rel_pos = np.minimum(rel_pos, stop - 1)
        pos = np.concatenate([idx, rel_pos])
    else:
        pos = idx

    if dyn_env is not None:
        gain_pre = np.zeros(n_hold, dtype=np.float64)
        for b in range(n_blocks):
            i0, i1 = b * 32, min(n_hold, (b + 1) * 32)
            if i0 >= i1:
                continue
            gain_pre[i0:i1] = _eg_value(np.arange(i0, i1, dtype=np.float64) / sr, dyn_env[b])
    else:
        gain_pre = _eg_value(np.arange(n_hold, dtype=np.float64) / sr, env9)
    if n_rel:
        rshape = float(env9[8])
        if rshape == 0.0:
            gain = np.concatenate([gain_pre, np.linspace(gain_pre[-1], 0.0, n_rel)])
        else:
            u = np.arange(n_rel, dtype=np.float64) / (n_rel - 1) if n_rel > 1 else np.ones(n_rel)
            gain = np.concatenate([gain_pre, gain_pre[-1] * (1.0 - (u if rshape == 0.0 else np.power(np.clip(u, 0.0, 1.0), 2.0 ** (rshape / 4.0))))])
    else:
        gain = gain_pre

    if ran_out_at is not None:
        # the recording has ended under the note: fade its last frames to zero instead of holding the final value
        # (which is a DC step, then a dead silence, then a thump when the release fades that step out)
        k = max(2, int(float(opts.get('sample_end_fade_s') or 0.0) * sr))
        a = max(0, ran_out_at - k)
        gain = gain.copy()
        gain[a:ran_out_at] *= np.linspace(1.0, 0.0, ran_out_at - a)
        gain[ran_out_at:] = 0.0

    src = _antialiased((reg['sample'], ls, le) if looping else reg['sample'], data, fs, step) if opts.get('interp', 'cubic') == 'cubic' else data
    if opts.get('interp', 'cubic') == 'cubic':
        y = _cubic_read(src, pos)
    else:
        y = np.empty((len(pos), 2), np.float32)
        for c in range(2):
            y[:, c] = np.interp(pos, axis, src[:, c])
    y *= gain[:, None].astype(np.float32)

    y *= np.float32(_static_gain(reg, pitch, vel))
    # A4 block gains (the volume/amplitude LFOs), before the filters and pan stage
    y = _apply_block_gain(y)
    if dyn:
        y = _apply_filter_dyn(y, reg, pitch, vel, sr, cc_fn, on_s, sample_s=sample_s, n_hold=n_hold)
    elif reg['cutoff'] or reg.get('fil2_type'):
        y = _apply_filter(y, reg, pitch, vel, sr)
    hp = sub_hp_hz(pitch, opts.get('sub_hp'))
    if hp is not None:
        y = _highpass(y, hp, sr, BUTTER4_Q)
        _count('sub_hp')

    gl, gr = _pan_gains(_static_pan(reg, pitch, vel))
    y[:, 0] *= np.float32(gl)
    y[:, 1] *= np.float32(gr)
    if _amp_pan_active(reg):
        y = _apply_amp_pan(y, reg, pitch, vel, sr, cc_fn, on_s)
    y, on_s = _voice_tail(y, reg, on_s, sr, dyn_level, level_curve)
    return y, on_s


def _render_voice_rs(reg, pitch, vel, data, fs, start, stop, step, n_hold, n_rel, looping, ls, le, n_glide,
                     glide_cents, sample_s, sr, opts, env9=None, dyn_env=None, pitcheg=None, block_gain=None):
    """The audio half of `_render_voice` in Rust: read positions, envelope, cubic read, gain, filters, pan.

    Bit-identical to the numpy path up to the filters; the filters run the biquad's difference equation instead of its
    response in a padded FFT (the same filter without the circular wrap). `MUSICGEN_SFZ_RUST=0` or the play option
    `python_voice` keeps the numpy voice. The A3 envelope (`env9`) is rebuilt here from the region, with the same
    velocity/CC resolution `_render_voice` uses; `dyn_env`/`pitcheg` arrive precomputed from there."""
    env = list(env9) if env9 is not None else _eg9(reg, _AMP_KEYS, sample_s, vel, None, 0.0)
    if env9 is None:
        env[8] = reg.get('ampeg_release_shape', 0.0)
    src = _antialiased((reg['sample'], ls, le) if looping else reg['sample'], data, fs, step)
    gain = _static_gain(reg, pitch, vel)
    bqs = _static_biquads(reg, pitch, vel, sr)
    hp = sub_hp_hz(pitch, opts.get('sub_hp'))
    if hp is not None:
        for q in BUTTER4_Q:
            ba = _biquad('hpf_2p', hp, q, sr)
            if ba is not None:
                bqs.append(ba)
        _count('sub_hp')
    biquads = [[float(b[0]), float(b[1]), float(b[2]), float(a[1]), float(a[2])] for b, a in bqs]
    gl, gr = _pan_gains(_static_pan(reg, pitch, vel))
    end_fade = int(float(opts.get('sample_end_fade_s') or 0.0) * sr)
    _y = _RS.sfz_voice_f32(np.ascontiguousarray(src, dtype=np.float32), int(start), int(stop), float(step),
                             int(n_hold), int(n_rel), bool(looping), int(ls), int(le), bool(reg['reverse']),
                             int(n_glide), float(glide_cents), [float(v) for v in env], float(sr), end_fade,
                             np.float32(gain), biquads, [np.float32(gl), np.float32(gr)],
                             dyn_env, pitcheg, block_gain)
    return _y


def _spectral_cfg(opts):
    s = opts.get('spectral') if isinstance(opts, dict) else None
    if s is None or s is False:
        return None
    if s is True:
        s = {}
    if not isinstance(s, dict):
        return None
    on = s.get('on', True)
    if on is False or on in (0, 'false', '0', 'off', 'no'):
        return None
    return s


def _spectral_apply(y, vel, sr, opts):
    cfg = _spectral_cfg(opts)
    if cfg is None:
        return y
    tilt_db = float(cfg.get('tilt_db', 6.0))
    brass_drive = float(cfg.get('brass_drive', 0.0))
    dynv = max(0.0, min(1.0, float(vel) / 127.0))
    tilt = tilt_db * (dynv - 0.5)
    alpha = float(np.exp(tilt / 20.0) - 1.0)
    y = np.asarray(y, dtype=np.float32).copy()
    if y.ndim == 1:
        y = y[:, None]
    # one-pole high-shelf (float32 to match Rust)
    for ch in range(y.shape[1]):
        prev = np.float32(0.0)
        hp = np.float32(0.0)
        coef = np.float32(0.5)
        a = np.float32(alpha)
        for i in range(y.shape[0]):
            x = np.float32(y[i, ch])
            new_hp = coef * (hp + x - prev)
            y[i, ch] = np.float32(x + a * new_hp)
            prev = x
            hp = new_hp
    # brass drive
    if brass_drive > 0.0 and dynv > 0.63:
        a = float(np.clip(brass_drive * (dynv - 0.63), 0.0, 0.3))
        m = y.shape[0]
        rms_before = float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) if m else 0.0
        y = y + (a * (y.astype(np.float64) ** 3)).astype(np.float32)
        rms_after = float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) if m else 0.0
        if rms_after > 1e-9:
            y = (y * (rms_before / rms_after)).astype(np.float32)
    if y.shape[1] == 1:
        y = y[:, 0]
    return y


def _voice_tail(y, reg, on_s, sr, dyn_level, level_curve):
    """The relative dynamics curve over a rendered voice, shared by the numpy and the Rust voice."""
    # dynamics: a relative level curve over the note, unless the patch's own controller crossfade carries them
    if not level_curve:
        return y, float(on_s)
    lv0 = _level(dyn_level, on_s)
    t_axis = float(on_s) + np.arange(len(y), dtype=np.float64) / sr
    try:
        curve = np.asarray(dyn_level(t_axis), dtype=np.float64)
        if curve.shape != t_axis.shape:
            curve = np.full(len(t_axis), float(np.mean(curve)))
        rel = np.clip(curve / lv0, 0.05, 4.0)
        if np.ptp(rel) > 1e-6 or abs(rel[0] - 1.0) > 1e-6:   # a flat curve leaves the samples untouched
            y *= rel[:, None].astype(np.float32)
    except Exception:
        pass
    return y, float(on_s)


def _level(fn, t):
    try:
        return float(np.clip(fn(float(t)), 1e-3, 8.0))
    except Exception:
        return 1.0


def _arch_gain(y, sr, cfg):
    """The phrase-end taper the CC path sends, applied to the end of the voice when the preset asks for it."""
    if not cfg or not cfg.get('enabled', True):
        return y
    db = float(cfg.get('release_db', 0.0) or 0.0)
    s = float(cfg.get('release_s', 0.0) or 0.0)
    k = min(len(y), int(s * sr))
    if db > 0 and k > 1:
        ramp = np.linspace(0.0, 1.0, k, dtype=np.float32)
        y[-k:] *= (10.0 ** (-db * ramp / 20.0))[:, None]
    return y


# ------------------------------------------------------------------ region selection
def _sw_range(patch):
    """The patch's keyswitch range: A5 `sw_lolast`/`sw_hilast` widen it where a region names them."""
    los, his = [], []
    for r in patch.regions:
        if r['sw_last'] is not None:
            lo = r.get('sw_lolast') if r.get('sw_lolast') is not None else r['sw_lokey']
            hi = r.get('sw_hilast') if r.get('sw_hilast') is not None else r['sw_hikey']
            if lo is not None:
                los.append(lo)
            if hi is not None:
                his.append(hi)
    if not his:
        return None
    return (min(los) if los else 0, max(his))


CC_INITIAL = {7: 100.0, 10: 64.0, 11: 127.0}      # MIDI's power-on controller values; every other controller starts at 0


def _has_xf(r):
    """The region crossfades on velocity or on a controller (xfin/xfout_lovel/hivel, xfin/xfout_locc/hiccN)."""
    return (r['xfin_hivel'] > 0 or r['xfout_lovel'] < 127
            or bool(r['xfin_locc'] or r['xfin_hicc'] or r['xfout_locc'] or r['xfout_hicc']))


def _cc_points(obj):
    """{controller: (xs, ys)} from {"1": [[seconds, value 0-127], ...]} (a track's `cc_curves`, a note's `cc`),
    sorted by time; np.interp holds the first and last value past both ends. Bad entries are skipped."""
    out = {}
    for k, pts in (obj or {}).items() if isinstance(obj, dict) else ():
        try:
            pp = sorted((float(a), float(b)) for a, b in pts)
            num = int(k)
        except (TypeError, ValueError):
            continue
        if pp:
            out[num] = (np.array([a for a, _ in pp]), np.array([b for _, b in pp]))
    return out


def _cc_ok(r, cc_now):
    """locc/hicc: the region plays only while each named controller is inside its range."""
    for n, lo in r['locc'].items():
        if cc_now(n) < lo:
            return False
    for n, hi in r['hicc'].items():
        if cc_now(n) > hi:
            return False
    return True


def _candidates(patch, pitch, vel, last_sw, rand=None, cc_now=None):
    """Regions a note-on triggers. `rand` is the note's one random number in [0, 1) (SFZ draws one per note-on and
    every lorand/hirand range is tested against it, so two takes of a round robin never sound together); None keeps
    the old behaviour (no random filter). `cc_now(n)` is the value of controller n at the note-on."""
    out = []
    for r in patch.regions:
        if r['trigger'] != 'attack' or r['sample'] is None:
            continue
        if not (r['lokey'] <= pitch <= r['hikey'] and r['lovel'] <= vel <= r['hivel']):
            continue
        if r['sw_last'] is not None and last_sw != r['sw_last']:
            continue
        if rand is not None and not (r.get('lorand', 0.0) <= rand < r.get('hirand', 1.0)
                                     or (rand >= 1.0 and r.get('hirand', 1.0) >= 1.0)):
            continue
        if cc_now is not None and not _cc_ok(r, cc_now):
            continue
        out.append(r)
    return out


def _release_candidates(patch, pitch, vel, rand=None):
    return [r for r in patch.regions
            if r['trigger'] in ('release', 'release_key') and r['sample'] is not None
            and r['lokey'] <= pitch <= r['hikey'] and r['lovel'] <= vel <= r['hivel']
            and (rand is None or r.get('lorand', 0.0) <= rand < r.get('hirand', 1.0))]


def _xfade_curve(r, vel, cc_curve):
    """The region's crossfade gain for this note: a scalar for velocity crossfades, times a per-sample curve for each
    controller crossfade (`cc_curve(n)` is that controller's value over the voice). 1.0 when the region has none."""
    g = 1.0
    if r['xfin_hivel'] > 0 or r['xfout_lovel'] < 127:
        g = float(_xf_gain(vel, r['xfin_lovel'], r['xfin_hivel'], r['xfout_lovel'], r['xfout_hivel'], r['xf_velcurve']))
    nums = set(r['xfin_locc']) | set(r['xfout_locc']) | set(r['xfin_hicc']) | set(r['xfout_hicc'])
    for n in nums:
        x = cc_curve(n)
        g = g * _xf_gain(x, r['xfin_locc'].get(n, 0.0), r['xfin_hicc'].get(n, 0.0),
                         r['xfout_locc'].get(n, 127.0), r['xfout_hicc'].get(n, 127.0), r['xf_cccurve'])
    return g


# ------------------------------------------------------------------ track
def render_track(ev, offs, blk, dyn_level, sr, project=None, tail_s=None, quality=10, polyphony=256):
    """Stereo float32 stem for one track, rendered by this module.

    `ev` are the humanised events (t, p, v 1-127, optional art), `offs` their note-off times, `blk` the resolved
    `sfz` block. Raises SfzPyUnavailable when the library, the patch or a sample is missing, so the caller reports it
    the same way it reports a missing sfizz_render.
    """
    import sfz_libs

    try:
        patch_path = sfz_libs.find_patch(blk['library'], blk['patch'], project)
    except (LookupError, SystemExit) as ex:
        raise SfzPyUnavailable(str(ex))
    patch = parse_patch(patch_path)
    if patch.unread and str(patch_path) not in _OPCODE_REPORTED:
        parts = ', '.join(f'{k} x{v}' for k, v in sorted(patch.unread.items(), key=lambda kv: -kv[1]))
        print(f'  [sfz] {Path(patch_path).name}: {sum(patch.unread.values())} opcode(s) not played ({parts})', flush=True)
        _count('unread_opcode_regions', sum(patch.unread.values()))
        _OPCODE_REPORTED.add(str(patch_path))
    if not patch.playable():
        raise SfzPyUnavailable(f'{Path(patch_path).name} has no playable region: every region lacks a sample=, '
                               f'or names a file this engine could not resolve')
    if not len(ev):
        return np.zeros((0, 2), np.float32)

    sr = int(sr)
    tail = float(blk.get('tail_s', 3.0) if tail_s is None else tail_s)
    t0 = 0.0                                        # the stem starts at the timeline's zero, as the sfizz path's does
    t_end = max(float(o) for o in offs) + tail
    n = max(1, int(np.ceil(max(0.0, t_end - t0) * sr)) + 1)
    out = np.zeros((n, 2), np.float32)
    arch = blk.get('note_dyn')
    if arch is None:
        arch = {'release_db': 2.5, 'release_s': 0.12}

    opts = play_options(blk)
    opts['player'] = (blk or {}).get('player')
    opts['spectral'] = (blk or {}).get('spectral')
    opts['vel_xfade'] = (blk or {}).get('vel_xfade', 0)
    patch_has_vel_xf = any((r.get('xfin_hivel', 0) or 0) > 0 or (r.get('xfout_lovel', 127) or 127) < 127 for r in patch.regions)
    try:
        _vx = int(opts['vel_xfade'])
    except (TypeError, ValueError):
        _vx = 0
    vel_xfade_band = 0 if patch_has_vel_xf else max(0, _vx)
    poly = max(1, int(polyphony or 256))
    ccn = {'expression': 11, 'volume': 7, 'modwheel': 1}.get(str(blk.get('cc', 'expression')), None)
    controls = {int(k): float(v) for k, v in (blk.get('controls') or {}).items()}
    # the track's dynamics curve drives its controller only when the patch reads that controller (a crossfade or a
    # locc/hicc range): then the patch, not a level ride, carries the dynamics, exactly as sfizz plays it
    cc_driven = ccn is not None and ccn in getattr(patch, 'cc_used', set())

    track_cc = _cc_points(blk.get('cc_curves'))

    def cc_value(num, t, e=None, set_cc=None):
        """Controller `num` at time(s) t during note `e`: the note's own curve for it (`cc`, seconds from its onset),
        else the track's (`cc_curves`), else the track's dynamics curve on its own controller, else a constant."""
        note_cc = _cc_points(e.get('cc')) if isinstance(e, dict) else {}
        if num in note_cc:
            xs, ys = note_cc[num]
            return np.clip(np.interp(np.asarray(t, dtype=np.float64) - float(e['t']), xs, ys), 0.0, 127.0)
        if num in track_cc:
            xs, ys = track_cc[num]
            return np.clip(np.interp(np.asarray(t, dtype=np.float64), xs, ys), 0.0, 127.0)
        if cc_driven and num == ccn:
            try:
                v = np.asarray(dyn_level(t), dtype=np.float64) * 127.0
            except Exception:
                v = np.asarray(127.0)
            return np.clip(v, 0.0, 127.0)
        if num in controls:
            val = controls[num]
        elif set_cc is not None and num in (set_cc or {}):
            val = (set_cc or {})[num]
        else:
            val = CC_INITIAL.get(num, 0.0)
        return np.full(np.shape(t), val, dtype=np.float64) \
            if np.ndim(t) else val
    seed = zlib.crc32(f'{Path(patch_path).name}|{blk.get("seed", 0)}|{blk.get("rr_seed", 0)}'.encode())
    rng = np.random.default_rng(seed)
    uses_rand = any(r.get('lorand', 0.0) > 0.0 or r.get('hirand', 1.0) < 1.0 for r in patch.regions)
    # A5: one extra draw per note for `delay_random` and one for `offset_random` (render.rs draws this order)
    uses_delay_rand = any(r.get('sample') is not None and r.get('delay_random', 0.0) > 0.0 for r in patch.regions)
    uses_offset_rand = any(r.get('sample') is not None and r.get('offset_random', 0) > 0 for r in patch.regions)
    # A5: the legacy `off_group` alias plays as `off_by` and is reported once in the render stats
    n_alias = sum(1 for r in patch.regions if r.get('off_group_alias'))
    if n_alias:
        _count('off_group_alias', n_alias)
    # A5: this engine plays channel 1, program 0 and a nominal 120 bpm; such region ranges are reported once
    for key, cond in (('voice_range_channel', lambda r: r['lochan'] > 1 or r['hichan'] < 1),
                      ('voice_range_program', lambda r: r['loprog'] > 0 or r['hiprog'] < 0),
                      ('voice_range_bpm', lambda r: not (r['lobpm'] <= 120.0 <= r['hibpm']))):
        m = sum(1 for r in patch.regions if r.get('sample') is not None and cond(r))
        if m:
            _count(key, m)
    ks = {str(k): int(_pitch(v, v)) for k, v in (blk.get('keyswitches') or {}).items()}

    order = sorted(range(len(ev)), key=lambda i: float(ev[i]['t']))
    last_sw, counters, active = getattr(patch, 'sw_default', None), {}, []
    sw = _sw_range(patch)

    # Slurred legato, matched to sfz_render.py's sfizz path (CHECKLIST.md section 3b): consecutive notes marked
    # art "legato" are one bow stroke, not two fresh attacks, on a bowed/blown sustaining patch. A new attack is
    # never silenced for this (a model has no key-off or recorded transition sample to join on): the previous
    # note's tail is made to ring into the new one, the new note's bite is softened, and it starts a little off
    # pitch and glides in, so two overlapping full-velocity attacks at a fixed pitch do not read as a hard cut.
    pname = str(blk.get('patch', '')).lower()
    # A5: a patch with its own `trigger=first`/`legato` regions decides its joins (SSO Legato); the slur stays out
    own_legato = any(r.get('sample') is not None and r['trigger'] in ('first', 'legato') for r in patch.regions)
    slur_ok = not own_legato and not any(w in pname for w in ('staccato', 'marcato', 'pizz', 'tremolo', 'spiccato',
                                                              'col_legno', 'col legno', 'harmonics'))
    slur_ov = float(blk.get('slur_overlap_s', 0.025))
    glide_cents = float(blk.get('slur_glide_cents', -20.0))
    glide_s = float(blk.get('slur_glide_s', 0.04))
    soft_v = float(blk.get('slur_vel_scale', 0.88))
    written = [float(o) for o in offs]
    offs = list(written)
    # Sustain pedal (CC64): hold each note until the next pedal-up. Pedal-up is the next phrase gap
    # (> pedal_gap_s) or the track end, so a piano chord rings through the next notes like a real damper.
    # A5: `pedal_up` is chosen per region by `sustain_sw`/`sustain_cc`/`sustain_lo`; `offs` keeps the written offs.
    pedal_up = list(written)
    if opts.get('pedal'):
        gap = float(blk.get('pedal_gap_s', 0.25))
        starts_sorted = [float(ev[k]['t']) for k in order]
        for idx, k in enumerate(order):
            up = None
            for m in starts_sorted[idx + 1:]:
                if m > float(ev[k]['t']) + gap:
                    up = m
                    break
            if up is not None:
                pedal_up[k] = max(pedal_up[k], up - 0.02)
    slurred_in = set()
    if slur_ok:
        for a_i, b_i in zip(order, order[1:]):
            if ev[a_i].get('art') == 'legato' and ev[b_i].get('art') == 'legato' \
                    and ev[b_i]['t'] > ev[a_i]['t'] + 0.01 and ev[b_i]['t'] - float(offs[a_i]) < 0.15:
                slurred_in.add(b_i)
                offs[a_i] = ev[b_i]['t'] + slur_ov
    # A5: a patch with its own first/legato trigger regions whose name names Legato overlaps its notes by
    # `legato_overlap_s` (the rule `sfz_render.midi_for` applies), so the patch's legato region follows each
    # note; a repeated same key is trimmed to just before it.
    legato_ov = float(blk.get('legato_overlap_s', 0.04))
    if own_legato and 'legato' in pname and legato_ov > 0:
        starts_all = sorted(float(ev[k]['t']) for k in order)
        for k in order:
            t = float(ev[k]['t'])
            nxt = next((s for s in starts_all if s > t + 0.01), None)
            if nxt is not None and nxt - float(offs[k]) < 0.15:
                offs[k] = nxt + legato_ov
        for k in order:
            t = float(ev[k]['t'])
            pi = int(ev[k]['p'])
            nxt = min((float(ev[j]['t']) for j in order if int(ev[j]['p']) == pi and float(ev[j]['t']) > t + 0.01),
                      default=None)
            if nxt is not None and float(offs[k]) > nxt - 0.01:
                offs[k] = nxt - 0.01

    def place(voice):
        i0 = int(round((voice['at'] - t0) * sr))
        y = voice['y']
        if i0 < 0:
            y, i0 = y[-i0:], 0
        seg = y[:max(0, n - i0)]
        if len(seg):
            out[i0:i0 + len(seg)] += seg

    def flush(upto):
        keep = []
        for v in active:
            if v['end'] <= upto:
                place(v)
            else:
                keep.append(v)
        active[:] = keep

    def choke(v, at, fade_s, shape=0.0):
        """End a sounding voice at `at` with a fade of `fade_s` (it stays in the mix up to there). A5: `shape`
        bends the fade as `1 - u^k`, k = 2^(shape/4) (0 = linear, the same curve `render.rs` uses)."""
        cut = int(max(0, (at - v['at']) * sr))
        if cut >= len(v['y']):
            return False
        k = min(len(v['y']) - cut, max(2, int(fade_s * sr)))
        v['y'] = v['y'][:cut + k].copy()
        if shape == 0.0:
            g = np.linspace(1.0, 0.0, k, dtype=np.float32)
        else:
            u = np.clip(np.linspace(0.0, 1.0, k), 0.0, 1.0)
            g = (1.0 - np.power(u, 2.0 ** (shape / 4.0))).astype(np.float32)
        v['y'][cut:] *= g[:, None]
        v['end'] = min(v['end'], at + fade_s)
        return True

    def pedal_down(r, it, on_t):
        """A5: is the pedal down for a region at this note-on? A controller value in the track's controls or
        cc_curves for the region's `sustain_cc` decides against `sustain_lo`; without one play.pedal holds it down."""
        n = int(min(max(r.get('sustain_cc', 64), 0), 127))
        if n in track_cc or n in controls:
            return float(cc_value(n, on_t, ev[it] if it is not None else None, r.get('set_cc'))) >= float(r.get('sustain_lo', 0.5))
        return True

    def mm_sample_s(r, off_add):
        """A5: the sample's length in seconds under a region (for a `%` release time in `off_mode=normal`)."""
        data, fs, _axis = _load_sample(r['sample'])
        n_src = len(data)
        start = int(np.clip(r['offset'] + int(off_add or 0), 0, n_src - 1))
        stop = int(np.clip(r['end'] or n_src, start + 1, n_src))
        return (stop - start) / float(fs)

    def voice_off_fade(r, vel_v, at, e, sample_s):
        """A5: the fade a voice takes when another voice chokes it: fast = 6 ms, time = `off_time`,
        normal = the region's own release (its release time, vel2release and CC term, at least min_release_s)."""
        mode = r.get('off_mode', 'fast')
        if mode == 'normal':
            cc_fn = (lambda num, t: cc_value(num, t, e, r.get('set_cc'))) if e is not None else (lambda num, t: cc_value(num, t, None))
            rel = _seconds(r['release'], sample_s) + r.get('vel2release', 0.0) * (vel_v / 127.0) \
                + _cc_stage(r.get('ampeg_release_oncc', {}), cc_fn, at)
            return max(0.0, rel, float(opts.get('min_release_s') or 0.0))
        if mode == 'time':
            return max(0.0, float(r.get('off_time', 0.006)))
        return 0.006

    def choke_by(group, at):
        """A5: every sounding voice whose region has `off_by` equal to `group` (the new voice's group) ends from
        `at` with its own fade (`off_mode`, `off_time`, `off_shape`), the same rule as `render.rs::choke_by`."""
        for v in active:
            if v['reg'].get('off_by') == group and v['end'] > at:
                if choke(v, at, v['off_fade'], v['off_shape']):
                    _count('choked')

    pressed = []                                    # A5: notes still held (written offs, pedal ignored)
    last_key, prev_vel = None, None                 # A5: the previous note-on's pitch and velocity (`sw_previous`)
    played = {}                                     # A5: `count` per region (by index in patch.regions)

    def region_voice(ri, r, it, e, on, vel, bend_c, pvel, delay_u, offset_u, slurred):
        """A5: the voice arguments of one region for this note: its velocity (`sw_vel=previous`), its start
        delay (`delay`, `delay_random`, `delay_onccN`), its sample offset (`offset_random`, `offset_onccN`) and
        its note-off (the written off, the pedal hold or the slur join)."""
        d = max(0.0, float(r.get('region_delay', 0.0)) + float(r.get('delay_random', 0.0)) * (delay_u or 0.0)
                + _cc_stage(r.get('delay_cc', {}), lambda n, t: cc_value(n, t, e, r.get('set_cc')), on))
        off_add = int(round(float(r.get('offset_random', 0)) * (offset_u or 0.0)
                            + _cc_stage(r.get('offset_cc', {}), lambda n, t: cc_value(n, t, e, r.get('set_cc')), on)))
        vv = (pvel if pvel is not None else vel) if r['sw_vel'] == 'previous' else vel
        ped = bool(opts.get('pedal')) and r.get('sustain_sw', True) and pedal_down(r, it, on)
        off_r = offs[it] if slurred else (pedal_up[it] if ped else written[it])
        at = on + d
        return dict(vel=vv, on=at, off=max(off_r, at + 0.02), off_add=off_add)

    for i in order:
        e = ev[i]
        p, on = int(e['p']), float(e['t'])
        slurred = i in slurred_in
        raw_v = float(e['v']) * (soft_v if slurred else 1.0)
        vel = int(np.clip(round(raw_v), 1, 127))
        vel = remap_velocity(vel, opts.get('vel_curve'))
        brc = float(opts.get('bend_range_cents', 200.0))
        bend_c = float(np.clip(float(e.get('c', 0.0) or 0.0), -brc, brc))
        bend_units = bend_c / brc * 8192.0 if brc > 0 else 0.0
        flush(on)
        # A5: what is held at this note-on (written offs, pedal ignored), then this note becomes held
        pressed = [pp for pp in pressed if pp[1] > on + 1e-9]
        any_held = bool(pressed)
        prev_key, pvel = last_key, prev_vel
        last_key, prev_vel = p, vel
        pressed.append((p, written[i]))
        if sw and sw[0] <= p <= sw[1]:
            last_sw = p
            continue                                   # a keyswitch note selects; it does not sound
        art = e.get('art')
        if art is not None and str(art) in ks:
            last_sw = ks[str(art)]
        rand = float(rng.random()) if uses_rand else None
        delay_u = float(rng.random()) if uses_delay_rand else None
        offset_u = float(rng.random()) if uses_offset_rand else None
        cc_now = lambda num: float(cc_value(num, on, e, r.get('set_cc')))
        cands = []
        for ri, r in enumerate(patch.regions):
            if r['sample'] is None:
                continue
            trig = r['trigger']
            trig_ok = trig == 'attack' or (trig == 'first' and not any_held) or (trig == 'legato' and any_held)
            if not trig_ok or r['on_locc'] or r['on_hicc']:
                continue
            if r['count'] > 0 and played.get(ri, 0) >= r['count']:
                continue
            if r['lochan'] > 1 or r['hichan'] < 1 or r['loprog'] > 0 or r['hiprog'] < 0 \
                    or not (r['lobpm'] <= 120.0 <= r['hibpm']):
                continue                               # A5: channel 1, program 0, nominal 120 bpm (reported above)
            if bend_units < r['lobend'] or bend_units > r['hibend'] \
                    or any(cc_now(n) / 127.0 < lo for n, lo in r['lohdcc'].items()) \
                    or any(cc_now(n) / 127.0 > hi for n, hi in r['hihdcc'].items()):
                continue
            vv = (pvel if pvel is not None else vel) if r['sw_vel'] == 'previous' else vel
            if not (r['lokey'] <= p <= r['hikey'] and r['lovel'] <= vv <= r['hivel']):
                continue
            if r['sw_last'] is not None and last_sw != r['sw_last']:
                continue
            if r['sw_previous'] is not None and prev_key != r['sw_previous']:
                continue
            if r['sw_down'] is not None and not any(pp == r['sw_down'] and o > on + 1e-9 for pp, o in pressed):
                continue
            if r['sw_up'] is not None and any(pp == r['sw_up'] and o > on + 1e-9 for pp, o in pressed):
                continue
            if rand is not None and not (r.get('lorand', 0.0) <= rand < r.get('hirand', 1.0)
                                         or (rand >= 1.0 and r.get('hirand', 1.0) >= 1.0)):
                continue
            if not _cc_ok(r, cc_now):
                continue
            cands.append((ri, r))
        if uses_rand and cands:
            _count('rand_selected')
        by_seq = {}
        for ri, r in cands:
            by_seq.setdefault(r['seq_length'], []).append((ri, r))
        chosen = []
        for seq_len, rs in by_seq.items():
            if seq_len:
                c = counters.get(seq_len, 0)
                hit = [rr for rr in rs if rr[1]['seq_position'] == (c % seq_len) + 1]
                counters[seq_len] = c + 1
                chosen += hit or rs[:1]
            else:
                chosen += rs
        # B5: smooth velocity-layer seams
        if vel_xfade_band > 0:
            ri_set = {rr[0] for rr in chosen}
            added = []
            for ia in range(len(patch.regions)):
                for ja in range(len(patch.regions)):
                    if ia == ja:
                        continue
                    r_a = patch.regions[ia]; r_b = patch.regions[ja]
                    if r_a.get('sample') is None or r_b.get('sample') is None:
                        continue
                    if not (r_a['lokey'] <= p <= r_a['hikey']):
                        continue
                    if not (r_b['lokey'] <= p <= r_b['hikey']):
                        continue
                    if (r_a['hivel'] or 0) + 1 != (r_b['lovel'] or 0):
                        continue
                    seam_h = r_a['hivel']
                    low = seam_h - vel_xfade_band + 1
                    high = seam_h + vel_xfade_band
                    if vel < low or vel > high:
                        continue
                    if ia not in ri_set:
                        added.append(ia)
                    if ja not in ri_set:
                        added.append(ja)
            for ri in added:
                if ri not in ri_set:
                    r = patch.regions[ri]
                    chosen.append((ri, r))
                    ri_set.add(ri)
        if chosen and opts['same_key'] == 'release':
            for v in active:
                if v.get('p') == p and v['reg']['trigger'] == 'attack' and v['at'] < on:
                    if choke(v, on, float(opts['same_key_release_s'])):
                        _count('same_key_released')
        for ri, _r in chosen:
            played[ri] = played.get(ri, 0) + 1
        started = []                                 # A5: (region index, velocity) of the voices started here
        phase_align_on = (
            bool(blk.get('phase_align', True))
            and len(chosen) > 1
            and (cc_driven or any(_has_xf(r) for _ri, r in chosen) or (vel_xfade_band > 0 and not patch_has_vel_xf))
            and _RS is not None and hasattr(_RS, 'phase_align_blend_f32')
        )
        if phase_align_on:
            rendered = []
            for ri, r in chosen:
                va = region_voice(ri, r, i, e, on, vel, bend_c, pvel, delay_u, offset_u, slurred)
                y, at = _render_voice(r, p, va['vel'], va['on'], va['off'], sr, dyn_level, opts=opts,
                                      level_curve=not cc_driven,
                                      glide_cents=glide_cents if slurred else 0.0, glide_s=glide_s if slurred else 0.0,
                                      bend_cents=(lambda _r: float(np.clip(float(e.get('c', 0.0) or 0.0), -(_r.get('bend_down', 0.0) or brc), (_r.get('bend_up', 0.0) or brc))))(r), cc_fn=lambda num, t, r=r: cc_value(num, t, e, r.get('set_cc')),
                                      offset_add=va['off_add'])
                t_axis = va['on'] + np.arange(len(y), dtype=np.float64) / sr
                g = _xfade_curve(r, va['vel'], lambda num: cc_value(num, t_axis, e, r.get('set_cc')))
                g_arr = np.asarray(g, dtype=np.float64) if np.ndim(g) else np.full(len(y), float(g), dtype=np.float64)
                if np.any(g_arr > 0):
                    rendered.append((ri, r, y, g_arr, at, va))
            if len(rendered) > 1:
                max_len = max(len(item[2]) for item in rendered)
                layer_bufs = []
                weight_rows = []
                for _ri, _r, ry, rg, _at, _va in rendered:
                    if len(ry) < max_len:
                        ry = np.pad(ry, ((0, max_len - len(ry)), (0, 0)))
                        rg = np.pad(rg, (0, max_len - len(rg)))
                    # B5 seam weight
                    seam_w = 1.0
                    if vel_xfade_band > 0 and not patch_has_vel_xf:
                        r = _r
                        for j, r2 in enumerate(patch.regions):
                            if r2.get('sample') is None:
                                continue
                            if (r.get('hivel') or 0) + 1 == (r2.get('lovel') or 0):
                                seam_h = r.get('hivel') or 0
                                low = seam_h - vel_xfade_band + 1
                                high = seam_h + vel_xfade_band
                                if low <= vel <= high:
                                    t = (vel - low) / max(1, high - low)
                                    seam_w = float(np.cos(t * np.pi / 2.0))
                                    break
                            if (r2.get('hivel') or 0) + 1 == (r.get('lovel') or 0):
                                seam_h = r2.get('hivel') or 0
                                low = seam_h - vel_xfade_band + 1
                                high = seam_h + vel_xfade_band
                                if low <= vel <= high:
                                    t = (vel - low) / max(1, high - low)
                                    seam_w = float(np.sin(t * np.pi / 2.0))
                                    break
                    rg = np.asarray(rg, dtype=np.float64) * seam_w
                    layer_bufs.append(np.ascontiguousarray(ry, dtype=np.float32))
                    weight_rows.append(rg[:max_len])
                w_mat = np.ascontiguousarray(np.vstack(weight_rows), dtype=np.float64)
                f0_hz = 440.0 * (2.0 ** ((float(p) + bend_c / 100.0 - 69.0) / 12.0))
                blended = _RS.phase_align_blend_f32(layer_bufs, w_mat, f0_hz, float(sr), True, True)
                _ri0, r0, _y0, _g0, at0, va0 = rendered[0]
                blended = _arch_gain(blended, sr, arch)
                blended = _spectral_apply(blended, va0['vel'], sr, opts)
                if r0['group']:
                    choke_by(r0['group'], at0)
                ssecs = mm_sample_s(r0, va0['off_add']) if r0.get('off_mode') == 'normal' else 0.0
                ofade = voice_off_fade(r0, va0['vel'], at0, e, ssecs)
                active.append({'y': blended, 'at': at0, 'reg': r0, 'end': va0['off'] + tail, 'p': p,
                               'vel': va0['vel'], 'group': r0['group'], 'off_fade': ofade,
                               'off_shape': r0.get('off_shape', 0.0)})
                started.append((_ri0, va0['vel']))
                chosen = []
            elif len(rendered) == 1:
                ri0, r0, y0, g0, at0, va0 = rendered[0]
                y0 = y0 * g0.astype(np.float32)[:, None]
                y0 = _arch_gain(y0, sr, arch)
                y0 = _spectral_apply(y0, va0['vel'], sr, opts)
                if r0['group']:
                    choke_by(r0['group'], at0)
                ssecs = mm_sample_s(r0, va0['off_add']) if r0.get('off_mode') == 'normal' else 0.0
                ofade = voice_off_fade(r0, va0['vel'], at0, e, ssecs)
                active.append({'y': y0, 'at': at0, 'reg': r0, 'end': va0['off'] + tail, 'p': p,
                               'vel': va0['vel'], 'group': r0['group'], 'off_fade': ofade,
                               'off_shape': r0.get('off_shape', 0.0)})
                started.append((ri0, va0['vel']))
                chosen = []
            else:
                chosen = []
        for ri, r in chosen:
            va = region_voice(ri, r, i, e, on, vel, bend_c, pvel, delay_u, offset_u, slurred)
            y, at = _render_voice(r, p, va['vel'], va['on'], va['off'], sr, dyn_level, opts=opts,
                                  level_curve=not cc_driven,
                                  glide_cents=glide_cents if slurred else 0.0, glide_s=glide_s if slurred else 0.0,
                                  bend_cents=(lambda _r: float(np.clip(float(e.get('c', 0.0) or 0.0), -(_r.get('bend_down', 0.0) or brc), (_r.get('bend_up', 0.0) or brc))))(r), cc_fn=lambda num, t, r=r: cc_value(num, t, e, r.get('set_cc')),
                                  offset_add=va['off_add'])
            if cc_driven or _has_xf(r):
                t_axis = va['on'] + np.arange(len(y), dtype=np.float64) / sr
                g = _xfade_curve(r, va['vel'], lambda num: cc_value(num, t_axis, e, r.get('set_cc')))
                if np.ndim(g):
                    y *= np.asarray(g, dtype=np.float32)[:, None]
                elif g != 1.0:
                    y *= np.float32(g)
                if not np.any(y):
                    continue
            y = _arch_gain(y, sr, arch)
            y = _spectral_apply(y, va['vel'], sr, opts)
            if r['group']:
                choke_by(r['group'], at)
            ssecs = mm_sample_s(r, va['off_add']) if r.get('off_mode') == 'normal' else 0.0
            ofade = voice_off_fade(r, va['vel'], at, e, ssecs)
            active.append({'y': y, 'at': at, 'reg': r, 'end': va['off'] + tail, 'p': p,
                           'vel': va['vel'], 'group': r['group'], 'off_fade': ofade,
                           'off_shape': r.get('off_shape', 0.0)})
            started.append((ri, va['vel']))
        # A5 `polyphony` (voices of a polyphony group, None = 0) and `note_polyphony` (same key in the group,
        # `note_selfmask` on: only voices of velocity <= the new one are stolen): oldest stolen, 6 ms fade
        for ri, vnew in started:
            r = patch.regions[ri]
            grp = r['group'] or 0
            if r.get('region_polyphony', 0) > 0:
                limit = max(1, int(r['region_polyphony']))
                while True:
                    same = [v for v in active if (v['group'] or 0) == grp and v['at'] + len(v['y']) / sr > on
                            and not v.get('stolen')]
                    if len(same) <= limit:
                        break
                    old = [v for v in same if v['at'] < on - 1e-9]     # a voice started by this note is never stolen
                    if not old:
                        break
                    v = min(old, key=lambda v: v['at'])
                    v['stolen'] = True
                    if not choke(v, on, 0.006):
                        active.remove(v)
                        break
                    _count('voices_stolen')
            if r.get('note_polyphony', 0) > 0:
                limit = max(1, int(r['note_polyphony']))
                while True:
                    same = [v for v in active if (v['group'] or 0) == grp and v.get('p') == p
                            and v['at'] + len(v['y']) / sr > on and not v.get('stolen')]
                    if len(same) <= limit:
                        break
                    hit = [v for v in same if v['at'] < on - 1e-9
                           and (not r.get('selfmask', True) or v.get('vel', 0) <= vnew)]
                    if not hit:
                        break
                    v = min(hit, key=lambda v: v['at'])
                    v['stolen'] = True
                    if not choke(v, on, 0.006):
                        active.remove(v)
                        break
                    _count('voices_stolen')
        # polyphony: past the limit the oldest sounding voice is stolen with a short fade (a sampler's voice steal)
        sounding = [v for v in active if v['at'] + len(v['y']) / sr > on and v['at'] <= on + 1e-9]
        if len(sounding) > poly:
            for v in sorted(sounding, key=lambda v: v['at'])[:len(sounding) - poly]:
                if choke(v, on, 0.01):
                    _count('voices_stolen')
        # release-trigger regions play from the note-off (the pedal-up when the pedal holds the key), with the
        # note-on's velocity
        for r in patch.regions:
            if r['trigger'] not in ('release', 'release_key') or r['sample'] is None:
                continue
            vv = (pvel if pvel is not None else vel) if r['sw_vel'] == 'previous' else vel
            if not (r['lokey'] <= p <= r['hikey'] and r['lovel'] <= vv <= r['hivel']):
                continue
            if r['sw_last'] is not None and last_sw != r['sw_last']:
                continue
            if rand is not None and not (r.get('lorand', 0.0) <= rand < r.get('hirand', 1.0)):
                continue
            ped = bool(opts.get('pedal')) and r.get('sustain_sw', True) and pedal_down(r, i, on)
            off_r = offs[i] if slurred else (pedal_up[i] if ped else written[i])
            off_r = max(off_r, on + 0.02)
            ring = _release_ring(r)
            y, at = _render_voice(r, p, vv, off_r, off_r + ring, sr, lambda t: 1.0, opts=opts,
                                  cc_fn=lambda num, t, r=r: cc_value(num, t, e, r.get('set_cc')))
            y = _spectral_apply(y, vv, sr, opts)
            if r['rt_decay']:
                y *= np.float32(10.0 ** (-r['rt_decay'] * (off_r - on) / 20.0))
            ofade = voice_off_fade(r, vv, off_r, e, 0.0)
            active.append({'y': y, 'at': at, 'reg': r, 'end': off_r + ring + 1.0, 'p': None, 'vel': vv,
                           'group': r['group'], 'off_fade': ofade, 'off_shape': r.get('off_shape', 0.0)})
    # A5: CC-triggered regions (`on_loccN`/`on_hiccN`): the region plays when its controller curve enters the
    # range (a curve point inside the range that follows one outside) and ends when the curve leaves it again
    # (or at the last note-off). No key is involved: pitch_keycenter (C4 when key=-1), velocity 127, track curves.
    cc_regions = [ri for ri, r in enumerate(patch.regions)
                  if r['sample'] is not None and (r['on_locc'] or r['on_hicc'])
                  and r['lochan'] <= 1 <= r['hichan'] and r['loprog'] <= 0 <= r['hiprog']
                  and r['lobpm'] <= 120.0 <= r['hibpm']]
    if cc_regions:
        times = sorted({float(t) for ri in cc_regions for n in list(patch.regions[ri]['on_locc']) + list(patch.regions[ri]['on_hicc'])
                        for t, _v in (track_cc.get(n) and zip(track_cc[n][0], track_cc[n][1]) or [])})

        def cc_val(n, t):
            xs, ys = track_cc[n]
            return float(np.clip(np.interp(t, xs, ys), 0.0, 127.0))

        def inside(r, t):
            return all((cc_val(n, t) if n in track_cc else controls.get(n, CC_INITIAL.get(n, 0.0))) >= lo
                       for n, lo in r['on_locc'].items()) \
                and all((cc_val(n, t) if n in track_cc else controls.get(n, CC_INITIAL.get(n, 0.0))) <= hi
                        for n, hi in r['on_hicc'].items())

        hold_end = max(written) if written else 0.0
        for ri in cc_regions:
            r = patch.regions[ri]
            starts, ends, prev_in = [], [], False
            for t in times:
                now = inside(r, t)
                if now and not prev_in:
                    starts.append(t)
                elif not now and prev_in:
                    ends.append(t)
                prev_in = now
            for st in starts:
                en = next((x for x in ends if x > st), max(hold_end, st + 0.05))
                pitch = 60 if (r['lokey'] == -1 and r['hikey'] == -1) else r['pitch_keycenter']
                cc_fn = lambda num, t: cc_value(num, t, None)
                y, at = _render_voice(r, pitch, 127, st, en, sr, lambda t: 1.0, opts=opts, level_curve=False,
                                      cc_fn=cc_fn)
                y = _spectral_apply(y, 127, sr, opts)
                ofade = voice_off_fade(r, 127, st, None, 0.0)
                active.append({'y': y, 'at': at, 'reg': r, 'end': en, 'p': None, 'vel': 127,
                               'group': r['group'], 'off_fade': ofade, 'off_shape': r.get('off_shape', 0.0)})
                _count('cc_triggered')
    flush(1e18)

    hp = float(blk.get('dc_hp_hz', 0.0) or 0.0)
    if hp > 0:
        out = _highpass(out, hp, sr).astype(np.float32)
    entry = sfz_libs.registry().get(blk['library'], {})
    trim = float(blk.get('trim_db', entry.get('trim_db', 0.0)))
    return (out * 10 ** (trim / 20.0)).astype(np.float32)


def _release_ring(reg):
    """Seconds a release region rings for, from its own envelope."""
    rel = reg['release']
    return (rel[1] * 0.5 if isinstance(rel, tuple) else max(0.25, float(rel))) + 0.05


def selftest(sfz_path, sr=44100):
    """(ok, detail): parse a patch and render one note. Used by the tests and by `sfz_render --probe`."""
    try:
        patch = parse_patch(sfz_path)
        playable = patch.playable()
        if not playable:
            return False, 'no playable region'
        r = playable[0]
        y, _ = _render_voice(r, r['pitch_keycenter'], 100, 0.0, 0.2, sr, lambda t: 1.0)
    except SfzPyUnavailable as ex:
        return False, str(ex)
    peak = float(np.abs(y).max()) if y.size else 0.0
    return (peak > 1e-6), f'peak {peak:.4f} over {len(y)} samples, {len(patch.regions)} regions'


if __name__ == '__main__':
    import sys
    print(info())
    print(selftest(sys.argv[1]) if len(sys.argv) > 1 else 'usage: sfz_py.py <patch.sfz>')
