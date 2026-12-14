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

"""bwf.py - Broadcast Wave Format (EBU Tech 3285) 48 kHz / 24-bit WAV writer and timecode helper.

Writes standard PCM_24 (or PCM_16 / FLOAT) WAV files via soundfile and appends/inserts a valid
`bext` chunk carrying Originator, OriginationDate, OriginationTime, Description, and 64-bit
TimeReference (samples since midnight at `sr`).
"""
import datetime
import os
import struct

import numpy as np
import soundfile as sf

BEXT_FIXED_SIZE = 602  # 256 + 32 + 32 + 10 + 8 + 4 + 4 + 2 + 64 + 10 + 180


def timecode_to_samples(tc_str, fps=25.0, sr=48000):
    """Convert SMPTE timecode 'HH:MM:SS:FF' (or 'HH:MM:SS;FF') to a sample count at `sr`."""
    if not tc_str:
        return 0
    s = str(tc_str).strip().replace(';', ':')
    parts = s.split(':')
    if len(parts) != 4:
        raise ValueError(f'Invalid timecode {tc_str!r}: expected HH:MM:SS:FF')
    hh, mm, ss, ff = (int(p) for p in parts)
    nom_fps = max(1, int(round(float(fps))))
    total_frames = ((hh * 3600) + (mm * 60) + ss) * nom_fps + ff
    return int(round(total_frames * float(sr) / float(fps)))


def _ascii_field(text, size):
    raw = str(text or '').encode('ascii', 'replace')[:size]
    return raw.ljust(size, b'\x00')


def build_bext_chunk(time_reference=0, description='', originator='music-generator',
                     originator_ref='', date_str=None, time_str=None, coding_history=''):
    """Build a complete RIFF `bext` chunk (8-byte header + padded payload)."""
    now = datetime.datetime.now(datetime.timezone.utc)
    d = date_str or now.strftime('%Y-%m-%d')
    t = time_str or now.strftime('%H:%M:%S')
    tr = max(0, int(time_reference))
    lo = tr & 0xFFFFFFFF
    hi = (tr >> 32) & 0xFFFFFFFF
    fixed = struct.pack(
        '<256s32s32s10s8sIIH64s5h180s',
        _ascii_field(description, 256),
        _ascii_field(originator, 32),
        _ascii_field(originator_ref, 32),
        _ascii_field(d, 10),
        _ascii_field(t, 8),
        lo,
        hi,
        1,              # Version 1
        b'\x00' * 64,   # UMID
        0, 0, 0, 0, 0,  # Loudness fields (left 0 unless measured)
        b'\x00' * 180,  # Reserved
    )
    assert len(fixed) == BEXT_FIXED_SIZE
    hist = str(coding_history or '').encode('ascii', 'replace')
    if hist and not hist.endswith(b'\r\n'):
        hist += b'\r\n'
    payload = fixed + hist
    if len(payload) % 2 == 1:
        payload += b'\x00'
    return b'bext' + struct.pack('<I', len(payload)) + payload


def inject_bext(wav_path, **bext_kwargs):
    """Append a `bext` chunk to an existing RIFF/WAVE file and update the RIFF size."""
    chunk = build_bext_chunk(**bext_kwargs)
    with open(wav_path, 'rb') as fh:
        data = fh.read()
    if len(data) < 12 or data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError(f'{wav_path}: not a valid RIFF/WAVE file')
    out = bytearray()
    out.extend(data[:12])
    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        csize = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        next_pos = pos + 8 + csize + (csize & 1)
        if cid != b'bext':
            out.extend(data[pos:next_pos])
        pos = next_pos
    out.extend(chunk)
    riff_size = len(out) - 8
    struct.pack_into('<I', out, 4, riff_size)
    with open(wav_path, 'wb') as fh:
        fh.write(out)


def read_bext(wav_path):
    """Read the `bext` chunk from a WAV file, or return None if absent."""
    with open(wav_path, 'rb') as fh:
        data = fh.read()
    if len(data) < 12 or data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        return None
    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        csize = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        if cid == b'bext' and csize >= BEXT_FIXED_SIZE:
            payload = data[pos + 8:pos + 8 + csize]
            desc, orig, orig_ref, d, t, lo, hi, ver = struct.unpack(
                '<256s32s32s10s8sIIH', payload[:348]
            )
            return {
                'description': desc.rstrip(b'\x00').decode('ascii', 'replace'),
                'originator': orig.rstrip(b'\x00').decode('ascii', 'replace'),
                'originator_ref': orig_ref.rstrip(b'\x00').decode('ascii', 'replace'),
                'origination_date': d.rstrip(b'\x00').decode('ascii', 'replace'),
                'origination_time': t.rstrip(b'\x00').decode('ascii', 'replace'),
                'time_reference': lo | (hi << 32),
                'version': ver,
                'coding_history': payload[BEXT_FIXED_SIZE:].rstrip(b'\x00\r\n').decode('ascii', 'replace'),
            }
        pos += 8 + csize + (csize & 1)
    return None


def write_bwf(path, audio, sr=48000, bit_depth=24, time_reference=0,
              description='', originator='music-generator', originator_ref=''):
    """Write a WAV file at `sr` and `bit_depth` (24 -> PCM_24) with an embedded BWF `bext` chunk."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    subtype = {16: 'PCM_16', 24: 'PCM_24', 32: 'FLOAT'}.get(int(bit_depth), 'PCM_24')
    arr = np.asarray(audio, dtype=np.float32)
    if subtype in ('PCM_16', 'PCM_24'):
        arr = np.clip(arr, -1.0, 1.0 - 1e-7)
    sf.write(path, arr, int(sr), subtype=subtype)
    ch = arr.shape[1] if arr.ndim == 2 else 1
    coding = f'A=PCM,F={int(sr)},W={int(bit_depth)},M={"stereo" if ch == 2 else "mono"},T=music-generator'
    inject_bext(
        path,
        time_reference=time_reference,
        description=description,
        originator=originator,
        originator_ref=originator_ref,
        coding_history=coding,
    )
    return path
