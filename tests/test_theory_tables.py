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

"""The theory tables must match the formulas, and the new teaching pages must be findable."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_theory():
    path = os.path.join(ROOT, "references", "data", "presets", "theory", "theory.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_scales_are_formula_exact():
    data = load_theory()
    assert data["scales_all_keys"]["C"]["major"] == ["C", "D", "E", "F", "G", "A", "B"]
    assert data["scales_all_keys"]["C"]["natural_minor"] == ["C", "D", "D#", "F", "G", "G#", "A#"]  # sharp spellings only
    # Every key is the C pattern transposed by its root offset.
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    c_major = data["scales_all_keys"]["C"]["major"]
    for i, key in enumerate(names):
        got = data["scales_all_keys"][key]["major"]
        want = [names[(names.index(n) + i) % 12] for n in c_major]
        assert got == want, (key, got, want)


def test_frequency_formula():
    data = load_theory()
    table = {row["midi"]: row["hz"] for row in data["midi_to_hz_a0_to_c8"]}
    assert table[60] == 261.63
    assert table[69] == 440.0
    assert table[21] == 27.5
    assert table[108] == 4186.01


def test_modes_rotate_the_major_scale():
    data = load_theory()
    by_mode = {m["mode"]: m["offsets_from_c"] for m in data["modes"]}
    assert by_mode["ionian"] == [0, 2, 4, 5, 7, 9, 11]
    assert by_mode["dorian"] == [0, 2, 3, 5, 7, 9, 10]
    assert by_mode["phrygian"] == [0, 1, 3, 5, 7, 8, 10]
    assert by_mode["locrian"] == [0, 1, 3, 5, 6, 8, 10]


def test_generator_check_passes():
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "theory_tables.py"), "--check"],
        capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stdout + result.stderr


def test_production_data_is_valid_json_with_starting_values():
    path = os.path.join(ROOT, "references", "data", "presets", "production", "production.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    assert "starting values" in data["status"]
    assert data["synthesis_recipes"]["bass_808"]["oscillators"]
    assert data["vocal_chain_by_style"]["pop_lead"]["high_pass_hz"] == 100
    assert data["pitch_and_formant_recipes"]["male_to_female"]["pitch_semitones"] == 9


def test_new_reference_pages_have_front_matter_and_are_findable():
    pages = [
        "references/theory/scales-chords-and-keys.md",
        "references/theory/rhythm-note-values-and-tempo.md",
        "references/mixing/eq-compression-saturation-by-source.md",
        "references/mixing/stereo-panning-and-width.md",
        "references/mixing/delay-reverb-time-by-bpm.md",
        "references/sound-design/synthesis-recipes.md",
        "references/scoring/groove-808-and-drums.md",
        "references/instruments-and-vocals/vocal-chain-and-pitch.md",
        "references/scoring/song-form-and-arrangement-energy.md",
        "references/instruments-and-vocals/microphones-for-recorded-parts.md",
    ]
    for rel in pages:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert text.startswith("---\n"), rel
        assert "\ntitle:" in text and "\nsummary:" in text and "\ntags:" in text and "\nload_when:" in text, rel
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "find_references.py"),
         "scales chords keys any key melody", "--top", "5"],
        capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "scales-chords-and-keys" in result.stdout, result.stdout
