#!/usr/bin/env python3
"""Advisory low-end check for a stereo master. It reports, it never fails a render.

Usage:
    python scripts/low_end_check.py out/master.wav

It measures two things in the band below 120 Hz:
  1. mono_ratio: how much of the low band sits in the centre (mid).
     A ratio near 1 means the low end is mono. That is the starting
     expectation for kick and bass.
  2. side_db: level of the side signal in the low band, in dB below the mid.
     A very negative number means the low end is mono.

The numbers are starting values. Treat them as a prompt to check the mix
preset, not as a gate row.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def read_wav(path: Path):
    import wave
    with wave.open(str(path), "rb") as w:
        channels = w.getnchannels()
        width = w.getsampwidth()
        frames = w.getnframes()
        raw = w.readframes(frames)
        rate = w.getframerate()
    if width != 2:
        raise SystemExit(f"need 16-bit PCM wav, got sample width {width}")
    import struct
    count = frames * channels
    samples = struct.unpack(f"<{count}h", raw[: count * 2])
    if channels == 1:
        left = [s / 32768.0 for s in samples]
        right = list(left)
    else:
        left = [samples[i] / 32768.0 for i in range(0, count, 2)]
        right = [samples[i] / 32768.0 for i in range(1, count, 2)]
    return rate, left, right


def band_power(signal: list[float], rate: int, low: float = 20.0, high: float = 120.0) -> float:
    # One-pole low-pass until the high edge, then read the power. It is a
    # rough band meter, not a filter design. That is enough for an advisory check.
    import math
    coeff = 1.0 - math.exp(-2.0 * math.pi * high / rate)
    y = 0.0
    total = 0.0
    n = 0
    for x in signal:
        y += coeff * (x - y)
        total += y * y
        n += 1
    return total / max(n, 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    args = ap.parse_args()
    path = Path(args.wav)
    if not path.exists():
        print(f"FAIL: no such file: {path}")
        return 1
    rate, left, right = read_wav(path)
    mid = [(a + b) / 2.0 for a, b in zip(left, right)]
    side = [(a - b) / 2.0 for a, b in zip(left, right)]
    mid_power = band_power(mid, rate)
    side_power = band_power(side, rate)
    total = mid_power + side_power
    mono_ratio = mid_power / total if total > 0 else 1.0
    import math
    side_db = 10.0 * math.log10(side_power / mid_power) if mid_power > 0 and side_power > 0 else -99.0
    print(json.dumps({
        "file": str(path), "sample_rate": rate,
        "low_band_hz": "20-120", "mono_ratio": round(mono_ratio, 3),
        "side_db_below_mid": round(side_db, 1),
        "reading": "mono low end" if mono_ratio > 0.9 else "wide low end: check kick and bass placement",
        "status": "advisory starting values, not a gate row",
    }, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
