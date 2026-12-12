"""Stage 3: the streaming binaural decode of the field (`musicgen_dsp_rs.BinauralStream`).

The invariant the stream exists for: **block size must not change the audio**. A field decoded in one
block, in 4096-sample blocks, and in ragged blocks must come out the same; a new contribution must start
from silence; and the whole-array `_FieldSink` path must agree with it (<1e-5, FFT convolution).

Everything here runs with and without the extension: without it the stream is None and the parity tests
skip, while the `_FieldSink` behaviour tests still pass on the Python path.
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)

from spatial_hrtf import _rust_ops  # noqa: E402
from spatial_engine import hoa  # noqa: E402

HAVE_STREAM = hasattr(_rust_ops, 'binaural_stream') and _rust_ops.HAVE_RUST


def _decoder(k=36, taps=32, size=16384, seed=7):
    """A small but realistic decoder: (2, bins, K) complex64 spectra of decaying wobbles."""
    rng = np.random.default_rng(seed)
    bins = size // 2 + 1
    t = np.arange(taps) / float(taps)
    dec = np.empty((2, k, taps), np.float32)
    for e in range(2):
        for h in range(k):
            dec[e, h] = np.exp(-4.0 * t) * np.sin(2 * np.pi * (1 + (h % 5)) * t + e + 0.1 * h)
    dec[:, :, 0] += rng.standard_normal((2, k)) * 0.01          # not a pure delay: real filters
    return np.fft.rfft(dec, size, axis=-1).astype(np.complex64).transpose(0, 2, 1), size, taps


def _stream(taps=None, decoder=None):
    d, size, taps = decoder if decoder is not None else _decoder()
    d = d if decoder is None else decoder[0]
    return _rust_ops.binaural_stream(taps, np.ascontiguousarray(d))


class TestStreamKernel(unittest.TestCase):
    decorator = unittest.skipUnless(HAVE_STREAM, 'the Rust BinauralStream is not built')

    def test_shape_and_dtype(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        out = s.push(np.zeros((64, 36), np.float32))
        self.assertEqual(out.shape, (64, 2))
        self.assertEqual(out.dtype, np.float32)

    def test_properties_are_reported(self):
        h, size, taps = _decoder(size=512)
        s = _rust_ops.binaural_stream(taps, h)
        if s is None:
            self.skipTest('stream unavailable')
        self.assertEqual(s.harmonics, 36)
        self.assertEqual(s.taps, 32)
        self.assertEqual(s.size, 512)
        self.assertEqual(s.max_block, 512 - 31)

    def test_block_size_does_not_change_the_audio(self):
        rng = np.random.default_rng(11)
        field = rng.standard_normal((4000, 36)).astype(np.float32) * 0.1

        whole = _stream()
        if whole is None:
            self.skipTest('stream unavailable')
        a = whole.push(field)

        split = _stream()
        parts = []
        at = 0
        for step in (1, 7, 4096, 2048, 100, 512, 23):
            if at >= len(field):
                break
            m = min(step, len(field) - at)
            parts.append(split.push(field[at:at + m]))
            at += m
        self.assertEqual(at, len(field))
        b = np.concatenate(parts)
        self.assertEqual(a.shape, b.shape)
        # The same samples: a block split only changes how much zero padding sits in each transform, so
        # the spectra differ in the last f32 bits (~1e-7 relative), never in the audio.
        scale = max(1e-9, float(np.max(np.abs(a))))
        err = float(np.max(np.abs(a - b)))
        self.assertLess(err / scale, 1e-5, f'relative max|delta|={err / scale:.3e}')

    def test_matches_the_whole_array_overlap_save(self):
        rng = np.random.default_rng(12)
        field = (rng.standard_normal((3000, 36)) * 0.1).astype(np.float32)
        d, size, taps = _decoder()
        s = _rust_ops.binaural_stream(taps, np.ascontiguousarray(d))
        if s is None:
            self.skipTest('stream unavailable')
        got = np.concatenate([s.push(field[a:a + 1024]) for a in range(0, len(field), 1024)])

        carry = taps - 1
        buf = np.zeros((len(field) + carry, 36), np.float32)
        buf[carry:] = field
        f = np.fft.rfft(buf, size, axis=0).astype(np.complex64)
        want = np.stack([np.fft.irfft(np.einsum('fk,fk->f', f, d[e]), size)[carry:carry + len(field)]
                         for e in (0, 1)], axis=1)
        err = float(np.max(np.abs(got - want)))
        scale = max(1e-9, float(np.max(np.abs(want))))
        self.assertLess(err / scale, 1e-5, f'relative max|delta|={err / scale:.3e}')

    def test_reset_starts_from_silence(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        first = np.full((500, 36), 0.5, np.float32)
        s.push(first)
        s.reset()
        again = s.push(np.zeros((500, 36), np.float32))
        self.assertLess(float(np.max(np.abs(again))), 0.0 + 1e-6)

    def test_silence_is_silent(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        out = s.push(np.zeros((1024, 36), np.float32))
        self.assertEqual(float(np.max(np.abs(out))), 0.0)

    def test_empty_block(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        out = s.push(np.zeros((0, 36), np.float32))
        self.assertEqual(out.shape, (0, 2))

    def test_oversized_block_is_refused(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        with self.assertRaises(Exception):
            s.push(np.zeros((s.max_block + 1, 36), np.float32))

    def test_wrong_harmonic_count_is_refused(self):
        s = _stream()
        if s is None:
            self.skipTest('stream unavailable')
        with self.assertRaises(Exception):
            s.push(np.zeros((16, 9), np.float32))


class TestFieldSinkStreaming(unittest.TestCase):
    """`_FieldSink` behaviour, on whichever decode path is available."""

    class _Bus:
        k = 36
        decode = 'binaural'

        def __init__(self, h, size, taps):
            self._h, self._size, self._taps = h, size, taps

        def out_channels(self):
            return 2

        def decoder_spectra(self):
            return self._h, self._size, self._taps

    def _sink(self, n=3000):
        from scipy.fft import next_fast_len
        taps = 32
        size = int(next_fast_len(int(n) + taps - 1))          # the bus sizes its spectra from the block it decodes
        h, size, taps = _decoder(taps=taps, size=size)
        return hoa._FieldSink(self._Bus(h, size, taps), n), h

    def test_field_sink_decodes_without_a_field(self):
        sink, _ = self._sink()
        rng = np.random.default_rng(3)
        at = 0
        for m in (1000, 1000, 1000):
            sink.add(at, (rng.standard_normal((m, 36)) * 0.1).astype(np.float32))
            at += m
        self.assertTrue(np.any(np.abs(sink.out) > 0))

    def test_contributions_start_from_silence(self):
        sink, _ = self._sink()
        sink.add(0, np.full((500, 36), 0.2, np.float32))
        # a second contribution starting AFTER a gap is a new stream: the first `taps-1` rows are silent
        sink.add(1500, np.zeros((300, 36), np.float32))
        self.assertLess(float(np.max(np.abs(sink.out[1500:1500 + 20]))), 1e-6)

    def test_stream_and_python_path_agree(self):
        if not HAVE_STREAM:
            self.skipTest('the Rust BinauralStream is not built')
        rng = np.random.default_rng(4)
        field = (rng.standard_normal((3000, 36)) * 0.1).astype(np.float32)

        sink_rust, _ = self._sink(len(field))
        sink_rust.add(0, field)
        stream_out = sink_rust.out[:len(field)]

        # the same field through the whole-array path
        old = os.environ.get('MUSICGEN_NO_RUST')
        sink_py, _ = self._sink(len(field))
        stream = sink_py._stream
        sink_py._stream = None
        try:
            sink_py.add(0, field)
        finally:
            sink_py._stream = stream
            if old is None:
                os.environ.pop('MUSICGEN_NO_RUST', None)
            else:
                os.environ['MUSICGEN_NO_RUST'] = old
        python_out = sink_py.out[:len(field)]
        scale = max(1e-9, float(np.max(np.abs(python_out))))
        err = float(np.max(np.abs(stream_out - python_out)))
        self.assertLess(err / scale, 1e-5, f'relative max|delta|={err / scale:.3e}')

    def test_ambix_sink_is_unaffected(self):
        class AmbixBus:
            k = 4
            decode = 'ambix'

            def out_channels(self):
                return 4

        sink = hoa._FieldSink(AmbixBus(), 100)
        sink.add(0, np.ones((100, 4), np.float32))
        self.assertEqual(sink.out.shape, (100, 4))
        self.assertIsNone(sink._stream)


if __name__ == '__main__':
    unittest.main()
