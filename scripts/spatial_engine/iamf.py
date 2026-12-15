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

"""iamf.py - the 7.1.4 bed as one scalable IAMF stream, written and checked with the external AOMedia iamf-tools.

The stream carries four layers in one file: stereo, 3.1.2, 7.1.2 and 7.1.4. A player takes the largest layer its
speakers can use, so a phone and a 7.1.4 room play the same file. The lower layers are the encoder's own downmix
of the bed (demixing mode 1), so every layer is a fold of the one master, never a second mix.

Route: the engine renders and masters the bed itself (the `bed` target, 7.1.4 by default), writes it as a 24-bit
WAV with a textproto that names the layers, and runs `encoder_main` on the pair. This is the encoder's controlled
input path; its ADM input expects a RIFF header and refuses the BW64 file this engine writes, so the ADM file is not
used here. The encoder measures every layer (ITU-R BS.1770-4 integrated loudness and true peak) and stores the
figures in the stream. `probe_main` reads them back; when a layer's true peak is over the target's ceiling the bed is
turned down by the overshoot and encoded again, once. `decoder_main` then decodes the stream two ways: the 7.1.4
layer must give back the bed to within a few 24-bit steps (the codec is LPCM), and the stereo layer must measure
within half a loudness unit of the figure the stream declares.

No anchored loudness is written. IAMF names three anchors (unknown, dialogue, album); a musical lead is none of
them, the same reason the ADM file carries no dialogueLoudness.

Nothing is vendored. Build iamf-tools (github.com/AOMediaCodec/iamf-tools) and set IAMF_ENCODER to its
encoder_main; probe_main and decoder_main are found next to it, or through IAMF_PROBE and IAMF_DECODER.
"""
import json
import os
import shutil
import subprocess

import numpy as np

ORDER = ('FL', 'FR', 'FC', 'LFE', 'BL', 'BR', 'SL', 'SR', 'TFL', 'TFR', 'TBL', 'TBR')
LABELS = dict(FL='L_7', FR='R_7', FC='CENTRE', LFE='LFE', BL='LRS_7', BR='RRS_7', SL='LSS_7', SR='RSS_7',
              TFL='LTF_4', TFR='RTF_4', TBL='LTB_4', TBR='RTB_4')
# (name, loudspeaker layout, substreams, coupled substreams, sound system that measures it, decoder layout)
CHAIN = (('stereo', 'STEREO', 1, 1, 'A_0_2_0', '2.0'),
         ('3.1.2', '3_1_2_CH', 3, 1, '11_2_3_0', '3.1.2'),
         ('7.1.2', '7_1_2_CH', 2, 2, '10_2_7_0', '7.1.2'),
         ('7.1.4', '7_1_4_CH', 1, 1, 'J_4_7_0', '7.1.4'))
LAYERS = tuple(c[0] for c in CHAIN)
FRAME = 1024
LPCM_RATES = (16000, 32000, 44100, 48000, 96000)
# The decoder's 7.1.4 output puts the side pair before the rear pair: bed channel i comes back as channel DECODED[i].
DECODED = (0, 1, 2, 3, 6, 7, 4, 5, 8, 9, 10, 11)
MAX_LSB = 8                 # 24-bit steps the decoded 7.1.4 may differ by: the demixed channels round, nothing more
MAX_STEREO_LU = 0.5         # decoded stereo against the loudness the stream declares for its stereo layer


def _tool(env, name, encoder=None):
    exe = os.environ.get(env)
    if exe:
        return exe
    if encoder:
        near = os.path.join(os.path.dirname(os.path.abspath(encoder)), name)
        if os.path.isfile(near) and os.access(near, os.X_OK):
            return near
    return shutil.which(name)


def tools(encoder):
    """(probe, decoder) next to the encoder or from IAMF_PROBE / IAMF_DECODER; either may be None."""
    return _tool('IAMF_PROBE', 'probe_main', encoder), _tool('IAMF_DECODER', 'decoder_main', encoder)


def check_target(bed_target, layers=None):
    """Errors in the target pair: the bed must be the 12-channel 7.1.4 order and the layers the one chain written."""
    order = tuple(bed_target.get('channel_order') or ())
    if order != ORDER:
        raise ValueError(f'the IAMF bed must be a 7.1.4 target with channels {", ".join(ORDER)}; got '
                         f'{", ".join(order) or "none"}')
    if layers is not None and tuple(layers) != LAYERS:
        raise ValueError(f'the IAMF stream is written with the layers {", ".join(LAYERS)}; '
                         f'"{", ".join(layers)}" is not supported')


HEADPHONES = {'binaural': 'HEADPHONES_RENDERING_MODE_BINAURAL', 'stereo': 'HEADPHONES_RENDERING_MODE_STEREO'}


def textproto(n, rate, wav='bed.wav', prefix='master', headphones='binaural'):
    """The encoder's user metadata for an `n`-sample, 12-channel bed at `rate`. The encoder needs whole frames, so
    the end is padded to the next frame and the padding is marked to be trimmed. `headphones` sets how a player
    renders the channel bed on headphones: 'binaural' (the default, so the height and rear layers survive on
    headphones) or 'stereo' (a plain downmix)."""
    if headphones not in HEADPHONES:
        raise ValueError(f'IAMF headphones rendering is binaural or stereo, not {headphones!r}')
    if int(rate) not in LPCM_RATES:
        raise ValueError(f'IAMF LPCM takes {", ".join(map(str, LPCM_RATES))} Hz; the bed is {rate} Hz')
    rate = int(rate)
    trim = (-int(n)) % FRAME
    layers = ',\n'.join(f'      {{ loudspeaker_layout: LOUDSPEAKER_LAYOUT_{c[1]} substream_count: {c[2]} '
                        f'coupled_substream_count: {c[3]} }}' for c in CHAIN)
    subs = ', '.join(str(i) for i in range(sum(c[2] for c in CHAIN)))
    measure = '\n'.join(
        f'    layouts {{ loudness_layout {{ layout_type: LAYOUT_TYPE_LOUDSPEAKERS_SS_CONVENTION ss_layout {{ '
        f'sound_system: SOUND_SYSTEM_{c[4]} }} }} loudness {{ info_type_bit_masks: [LOUDNESS_INFO_TYPE_TRUE_PEAK] }} }}'
        for c in CHAIN)
    chans = ',\n'.join(f'    {{ channel_id: {i} channel_label: CHANNEL_LABEL_{LABELS[name]} }}'
                       for i, name in enumerate(ORDER))
    return f'''# proto-file: iamf/cli/proto/user_metadata.proto
# proto-message: UserMetadata
test_vector_metadata {{ file_name_prefix: "{prefix}" is_valid: true }}
ia_sequence_header_metadata {{ primary_profile: PROFILE_VERSION_SIMPLE additional_profile: PROFILE_VERSION_BASE }}
codec_config_metadata {{
  codec_config_id: 200
  codec_config {{
    codec_id: CODEC_ID_LPCM
    num_samples_per_frame: {FRAME}
    audio_roll_distance: 0
    decoder_config_lpcm {{ sample_format_flags: LPCM_LITTLE_ENDIAN sample_size: 24 sample_rate: {rate} }}
  }}
}}
audio_element_metadata {{
  audio_element_id: 300
  audio_element_type: AUDIO_ELEMENT_CHANNEL_BASED
  codec_config_id: 200
  audio_substream_ids: [{subs}]
  audio_element_params {{
    param_definition_type: PARAM_DEFINITION_TYPE_DEMIXING
    demixing_param: {{
      param_definition {{ parameter_id: 998 parameter_rate: {rate} param_definition_mode: 0 duration: {FRAME} constant_subblock_duration: {FRAME} }}
      default_demixing_info_parameter_data: {{ dmixp_mode: DMIXP_MODE_1 }}
      default_w: 0
    }}
  }}
  scalable_channel_layout_config {{
    channel_audio_layer_configs: [
{layers}
    ]
  }}
}}
mix_presentation_metadata {{
  mix_presentation_id: 42
  annotations_language: ["en-us"]
  localized_presentation_annotations: ["main"]
  sub_mixes {{
    audio_elements {{
      audio_element_id: 300
      localized_element_annotations: ["bed"]
      rendering_config {{ headphones_rendering_mode: {HEADPHONES[headphones]} }}
      element_mix_gain {{ param_definition {{ parameter_id: 997 parameter_rate: {rate} param_definition_mode: 1 }} default_mix_gain: 0 }}
    }}
    output_mix_gain {{ param_definition {{ parameter_id: 996 parameter_rate: {rate} param_definition_mode: 1 }} default_mix_gain: 0 }}
{measure}
  }}
}}
audio_frame_metadata {{
  wav_filename: "{wav}"
  samples_to_trim_at_end: {trim}
  samples_to_trim_at_start: 0
  audio_element_id: 300
  channel_metadatas: [
{chans}
  ]
}}
temporal_delimiter_metadata {{ enable_temporal_delimiters: false }}
'''


def _run(cmd, what):
    proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if proc.returncode != 0:
        raise ValueError(f'{what} failed ({proc.returncode}): {(proc.stderr or proc.stdout).strip()[-800:]}')
    return proc


def encode(bed, rate, out_path, work, encoder):
    """Write `bed` (n x 12, float) and its textproto into `work`, run the encoder, move the stream to `out_path`."""
    import soundfile as sf
    os.makedirs(work, exist_ok=True)
    sf.write(os.path.join(work, 'bed.wav'), np.asarray(bed, np.float32), int(rate), subtype='PCM_24')
    meta = os.path.join(work, 'master.textproto')
    with open(meta, 'w', encoding='utf-8') as fh:
        fh.write(textproto(len(bed), rate))
    made = os.path.join(work, 'out')
    shutil.rmtree(made, ignore_errors=True)
    os.makedirs(made)
    _run([encoder, f'--user_metadata_filename={meta}', f'--input_wav_directory={work}',
          f'--output_iamf_directory={made}'], 'iamf-tools encoder_main')
    streams = sorted(f for f in os.listdir(made) if f.endswith('.iamf'))
    if not streams:
        raise ValueError('iamf-tools wrote no .iamf file: nothing was delivered')
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or '.', exist_ok=True)
    shutil.move(os.path.join(made, streams[0]), out_path)
    return out_path


def probe(path, exe):
    """The layers the stream declares, smallest first, each with the loudness the encoder measured on it."""
    proc = _run([exe, f'--input_filename={path}', '--format=json'], 'iamf-tools probe_main')
    info = json.loads(proc.stdout)
    element = info['audio_elements'][0]
    measured = info['mix_presentations'][0]['sub_mixes'][0]['layouts']
    names = [str(layer.get('loudspeaker_layout')).lower() for layer in element.get('scalable_layers') or []]
    if len(names) != len(LAYERS) or len(measured) != len(LAYERS):
        raise ValueError(f'the stream declares {len(names)} layers and {len(measured)} measured layouts; '
                         f'{len(LAYERS)} were written')
    out = []
    for name, m in zip(LAYERS, measured):
        loud = m.get('loudness') or {}
        out.append(dict(layout=name, integrated_lufs=float(loud['integrated_loudness']),
                        digital_peak_dbfs=float(loud['digital_peak']),
                        true_peak_dbtp=(float(loud['true_peak']) if loud.get('true_peak_present') else None)))
    return out


def over_ceiling(layers, ceiling):
    """dB by which the loudest layer passes the ceiling (true peak, or the sample peak where none was stored)."""
    peaks = [lay['true_peak_dbtp'] if lay['true_peak_dbtp'] is not None else lay['digital_peak_dbfs']
             for lay in layers]
    return max(peaks) - float(ceiling)


def decode(path, layout, out_wav, exe):
    import soundfile as sf
    _run([exe, f'--input_filename={path}', f'--output_filename={out_wav}', f'--output_layout={layout}',
          '--output_sample_type=sle32'], 'iamf-tools decoder_main')
    return sf.read(out_wav, always_2d=True, dtype='float64')


def verify(path, bed, rate, layers, work, exe):
    """(ok, note, figures): the stream decoded back. The 7.1.4 layer against the bed, sample by sample, and the
    stereo layer's loudness against the figure the stream declares for it."""
    from mix_engine import dsp_utils as _du
    top, top_rate = decode(path, '7.1.4', os.path.join(work, 'dec_7.1.4.wav'), exe)
    bed = np.asarray(bed, np.float64)
    if top_rate != int(rate) or top.shape != bed.shape:
        return False, (f'the 7.1.4 decode is {top.shape[0]} x {top.shape[1]} at {top_rate} Hz; the bed is '
                       f'{bed.shape[0]} x {bed.shape[1]} at {rate} Hz'), {}
    lsb = float(np.max(np.abs(top[:, list(DECODED)] - bed))) * 2.0 ** 23
    two, _ = decode(path, '2.0', os.path.join(work, 'dec_2.0.wav'), exe)
    stereo_lufs = float(_du.lufs(two.astype(np.float32), int(rate)))
    gap = abs(stereo_lufs - layers[0]['integrated_lufs'])
    figures = dict(top_layer_max_error_lsb=lsb, stereo_decoded_lufs=stereo_lufs, stereo_declared_gap_lu=gap)
    bad = []
    if lsb > MAX_LSB:
        bad.append(f'the 7.1.4 decode differs from the bed by {lsb:.1f} steps of 24 bits (limit {MAX_LSB})')
    if gap > MAX_STEREO_LU:
        bad.append(f'the stereo decode measures {stereo_lufs:.2f} LUFS against {layers[0]["integrated_lufs"]:.2f} '
                   f'declared ({gap:.2f} LU apart, limit {MAX_STEREO_LU})')
    if bad:
        return False, '; '.join(bad), figures
    return True, (f'decoded with {os.path.basename(exe)}: 7.1.4 within {lsb:.1f} steps of 24 bits of the bed, '
                  f'stereo {gap:.2f} LU from the declared loudness'), figures


def deliver(bed, rate, out_path, work, encoder, ceiling):
    """Encode the bed, read back the per-layer loudness, turn the bed down once if any layer passes the ceiling,
    then decode and check. Returns (path, bed as encoded, report fields)."""
    probe_exe, decoder_exe = tools(encoder)
    encode(bed, rate, out_path, work, encoder)
    fields = dict(layers=None, layer_trim_db=0.0, iamf_validated=None,
                  iamf_validation='no probe_main found: the per-layer loudness was not read back')
    if not probe_exe:
        return out_path, bed, fields
    layers = probe(out_path, probe_exe)
    over = over_ceiling(layers, ceiling) if ceiling is not None else 0.0
    if over > 0.0:
        trim = over + 0.05
        bed = np.asarray(bed, np.float32) * np.float32(10.0 ** (-trim / 20.0))
        encode(bed, rate, out_path, work, encoder)
        layers = probe(out_path, probe_exe)
        fields['layer_trim_db'] = float(trim)
    fields['layers'] = layers
    if ceiling is not None and over_ceiling(layers, ceiling) > 1e-6:
        raise ValueError(f'a layer of the IAMF stream is still {over_ceiling(layers, ceiling):.2f} dB over the '
                         f'{float(ceiling):+.1f} dBTP ceiling after one trim: nothing was delivered')
    if not decoder_exe:
        fields['iamf_validation'] = 'no decoder_main found: the stream was not decoded'
        return out_path, bed, fields
    ok, note, figures = verify(out_path, bed, rate, layers, work, decoder_exe)
    fields.update(iamf_validated=ok, iamf_validation=note, **figures)
    return out_path, bed, fields
