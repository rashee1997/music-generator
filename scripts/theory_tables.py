#!/usr/bin/env python3
"""Build and check the theory tables from formulas, not from hand-typed lists.

Usage:
    python scripts/theory_tables.py            write references/data/presets/theory/theory.json
    python scripts/theory_tables.py --check    fail when the file differs from the formulas

Facts in the file are computed here. Hand-typed range and tempo tables carry
status "starting value" in the file. They are not citations.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "references" / "data" / "presets" / "theory" / "theory.json"

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Semitone offsets from the root. A formula builds every key from these.
SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "natural_minor": [0, 2, 3, 5, 7, 8, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "melodic_minor_ascending": [0, 2, 3, 5, 7, 9, 11],
    "major_pentatonic": [0, 2, 4, 7, 9],
    "minor_pentatonic": [0, 3, 5, 7, 10],
    "blues": [0, 3, 5, 6, 7, 10],
    "whole_tone": [0, 2, 4, 6, 8, 10],
    "chromatic": list(range(12)),
}
MODES = [
    ("lydian", 3, "dreamy, floating"),
    ("ionian", 0, "bright, settled"),
    ("mixolydian", 4, "major with a blues edge"),
    ("dorian", 1, "minor with a lift"),
    ("aeolian", 5, "sad, serious"),
    ("phrygian", 2, "dark, menacing"),
    ("locrian", 6, "unstable, dissonant"),
]
CHORDS = {
    "major": [0, 4, 7], "minor": [0, 3, 7], "diminished": [0, 3, 6],
    "augmented": [0, 4, 8], "sus2": [0, 2, 7], "sus4": [0, 5, 7],
    "dominant7": [0, 4, 7, 10], "major7": [0, 4, 7, 11],
    "minor7": [0, 3, 7, 10], "minor_major7": [0, 3, 7, 11],
    "half_diminished7": [0, 3, 6, 10], "diminished7": [0, 3, 6, 9],
    "major6": [0, 4, 7, 9], "minor6": [0, 3, 7, 9],
    "add9": [0, 4, 7, 14], "dominant9": [0, 4, 7, 10, 14],
}
# Hand-typed tables. Each one is a starting value until a cited source replaces it.
TEMPO_MARKS = [
    ("larghissimo", "extremely slow", 0, 24), ("grave", "very slow, solemn", 24, 40),
    ("lento", "slow", 40, 60), ("largo", "slow and broad", 40, 66),
    ("larghetto", "rather broad", 44, 66), ("adagio", "slow, expressive", 44, 76),
    ("andante", "walking pace", 56, 108), ("andantino", "faster than andante", 80, 108),
    ("moderato", "moderate", 108, 120), ("allegretto", "moderately fast", 112, 120),
    ("allegro", "fast, bright", 120, 156), ("vivace", "lively and fast", 156, 176),
    ("presto", "very fast", 168, 200), ("prestissimo", "as fast as possible", 200, 999),
]
# One program's playback numbers (MuseScore). Other programs differ. Starting value only.
DYNAMICS_VELOCITY = [("ppp", 16), ("pp", 33), ("p", 49), ("mp", 64),
                     ("mf", 80), ("f", 96), ("ff", 112), ("fff", 126)]
# Sounding MIDI ranges, C4 = 60. Starting values from common textbook ranges.
INSTRUMENT_RANGES = {
    "flute": [60, 96], "oboe": [58, 91], "clarinet": [50, 89],
    "saxophone_alto": [51, 84], "saxophone_tenor": [45, 84],
    "trumpet": [54, 86], "french_horn": [41, 77], "trombone": [40, 79],
    "classical_guitar": [40, 76], "electric_bass": [28, 67],
    "violin": [55, 96], "viola": [48, 88], "cello": [36, 84],
    "double_bass": [24, 69], "harp": [29, 91], "piano": [21, 108],
    "voice_bass": [41, 67], "voice_baritone": [45, 72], "voice_tenor": [48, 77],
    "voice_alto": [53, 79], "voice_mezzo": [53, 81], "voice_soprano": [60, 84],
}


def names(root: int, offsets: list[int]) -> list[str]:
    return [NOTE_NAMES[(root + o) % 12] for o in offsets]


def build() -> dict:
    scales = {}
    for key in range(12):
        scales[NOTE_NAMES[key]] = {name: names(key, offs) for name, offs in SCALES.items()}
    modes = []
    for mode_name, start, mood in MODES:
        offs = [(SCALES["major"][(i + start) % 7] - SCALES["major"][start]) % 12 for i in range(7)]
        modes.append({"mode": mode_name, "offsets_from_c": offs, "mood": mood})
    chords = {}
    for key in range(12):
        chords[NOTE_NAMES[key]] = {name: names(key, offs) for name, offs in CHORDS.items()}
    midi_freq = []
    for midi in range(21, 109):
        midi_freq.append({"midi": midi, "note": NOTE_NAMES[midi % 12] + str(midi // 12 - 1),
                          "hz": round(440.0 * (2.0 ** ((midi - 69) / 12.0)), 2)})
    note_values = []
    beats = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5,
             "16th": 0.25, "32nd": 0.125, "64th": 0.0625}
    for name, beat_count in beats.items():
        note_values.append({"name": name, "beats": beat_count,
                            "ms_at_120bpm": round(beat_count * 60000.0 / 120.0, 1)})
    return {
        "name": "theory",
        "status": "computed tables are exact; hand-typed tables are starting values",
        "formula": {"frequency_hz": "440 * 2^((midi - 69) / 12)", "ms_per_beat": "60000 / bpm",
                    "dotted": "value * 1.5", "triplet": "value * 2/3"},
        "scales_all_keys": scales,
        "modes": modes,
        "chords_all_keys": chords,
        "midi_to_hz_a0_to_c8": midi_freq,
        "note_values": note_values,
        "tempo_marks_bpm": [{"mark": m, "meaning": meaning, "low": lo, "high": hi}
                            for m, meaning, lo, hi in TEMPO_MARKS],
        "dynamics_to_velocity": [{"mark": m, "velocity": v} for m, v in DYNAMICS_VELOCITY],
        "instrument_ranges_sounding_midi": dict(INSTRUMENT_RANGES),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    data = build()
    text = json.dumps(data, indent=1) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"FAIL: {OUT} differs from the formulas. Run: python scripts/theory_tables.py")
            return 1
        print("PASS: theory tables match the formulas")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
