#!/usr/bin/env python3
"""Generate direction/notes.json for Pirate Armada War (144 bars of 6/8 at 144 BPM = 180.0 s)."""
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def build():
    # 1 bar of 6/8 = 3.0 quarter-note beats = 1.25 s at 144 BPM. 144 bars = 180.0 s.
    sections = [
        {"name": "horizon_mist", "from_bar": 1, "to_bar": 16, "tension": 0.35, "devices": ["pedal"],
         "emotion": "mysterious", "why": "Ancient ships emerging from sea fog over a D-A pedal"},
        {"name": "armada_approach", "from_bar": 17, "to_bar": 40, "tension": 0.45, "devices": ["pedal"],
         "emotion": "determined", "why": "6/8 sea-gallop ostinato and gale_hurdy war hook"},
        {"name": "first_broadside", "from_bar": 41, "to_bar": 72, "tension": 0.80,
         "devices": ["polychord_tritone", "minor_ninth_stack"], "emotion": "tense",
         "why": "Point-blank wooden-hull broadsides with tritone and minor-ninth brass clashes"},
        {"name": "eye_of_the_maelstrom", "from_bar": 73, "to_bar": 92, "tension": 0.85,
         "devices": ["tritone_pedal", "chromatic_crawl"], "emotion": "dark_epic",
         "why": "Smoke-damped lull with D-G# tritone pedal and chromatic string crawl"},
        {"name": "boarding_clash", "from_bar": 93, "to_bar": 128, "tension": 0.78,
         "devices": ["ostinato_odd_grouping", "minor_ninth_stack"], "emotion": "angry",
         "why": "Full-orchestra boarding climax with 3+3 vs 2+2+2 hemiola and minor-ninth brass"},
        {"name": "sovereign_of_the_seas", "from_bar": 129, "to_bar": 144, "tension": 0.25, "devices": ["pedal"],
         "emotion": "hopeful", "why": "Modal D Dorian cadence and motif liquidation into clearing horizon"},
    ]

    # 1. sea_swell_organ (pad, range [60, 84])
    organ_phrases = [
        {"bar": 1, "notes": "D4+A4:6.0:42:sustain_soft", "repeat": 8, "vel_step": [0, 4, 8, 12, 16, 18, 20, 22],
         "why": "fog swell D-A fifth"},
        {"bar": 17, "notes": "D4+A4:6.0:62:sustain_soft", "repeat": 4, "transpose": [0, -2, -4, -5], "vel_step": [0, 4, 6, 8],
         "why": "Andalusian sea-swell support"},
        {"bar": 25, "notes": "D4+A4:6.0:68:sustain", "repeat": 4, "transpose": [0, -2, -4, 2], "vel_step": [0, 4, 8, 10],
         "why": "approaching fleet swell"},
        {"bar": 41, "notes": "D4+G#4:6.0:74:sustain", "repeat": 8, "transpose": [0, 3, 1, 5, 0, 3, 6, 0], "vel_step": [0, 4, 8, 12],
         "why": "tritone tension bed during broadsides"},
        {"bar": 73, "notes": "D4+G#4:6.0:52:sustain_soft", "repeat": 5, "vel_step": [0, 2, 4, 8, 12],
         "why": "maelstrom tritone fog"},
        {"bar": 93, "notes": "D4+A4:6.0:84:sustain", "repeat": 4, "transpose": [0, 3, 5, 3], "vel_step": [0, 6, 10, 14],
         "why": "boarding clash harmonic bed"},
        {"bar": 109, "notes": "F4+C5:6.0:92:sustain", "repeat": 4, "transpose": [0, -2, -3, 0], "vel_step": [0, 4, 8, 12],
         "why": "minor-third climax lift to Fm"},
        {"bar": 125, "notes": "D4+A4:6.0:78:sustain", "repeat": 1, "why": "return to D"},
        {"bar": 129, "notes": "C4+G4:6.0:64:sustain_soft D4+A4:6.0:56:sustain_soft D4+A4:12.0:42:sustain_soft",
         "why": "heroic Dorian bVII->i settling swell"},
    ]

    # 2. gale_hurdy (melody, range [55, 86]) - stepwise resolutions in consonant sections, rests 1-16 & 73-92
    hurdy_phrases = [
        {"bar": 17, "notes": "D4:1.5:86:sustain A4:0.5:92:spiccato Bb4:1.0:96:sustain A4:1.0:88:spiccato G4:0.5:84:spiccato F4:1.5:92:sustain",
         "why": "Hook statement bar 17-18 (D-A-Bb-A-G-F stepwise resolution)"},
        {"bar": 19, "notes": "E4:1.0:86:spiccato F4:0.5:88:spiccato G4:1.0:84:spiccato F4:0.5:80:spiccato E4:1.5:86:sustain D4:1.5:92:sustain",
         "why": "Hook cadence bars 19-20"},
        {"bar": 21, "notes": "D4:1.5:90:sustain A4:0.5:96:spiccato C5:1.0:100:sustain Bb4:1.0:94:spiccato A4:0.5:90:spiccato G4:1.5:92:sustain",
         "why": "Hook variation lifting to C5 with common tone D/A"},
        {"bar": 23, "notes": "F4:1.0:90:spiccato G4:0.5:94:spiccato A4:1.0:98:spiccato G4:0.5:90:spiccato F4:1.5:88:sustain E4:1.5:96:sustain",
         "why": "Half cadence into bar 25"},
        {"bar": 29, "notes": "D4:1.5:92:sustain A4:0.5:98:spiccato Bb4:1.0:102:sustain A4:1.0:94:spiccato G4:0.5:90:spiccato F4:1.5:98:sustain",
         "repeat": 3, "transpose": [0, 2, 3], "vel_step": [0, 4, 8],
         "why": "Sequential climb into first_broadside"},
        {"bar": 41, "notes": "D4:0.5:100:spiccato A4:0.5:104:spiccato Bb4:0.5:108:spiccato Ab4:0.5:102:spiccato G4:0.5:98:spiccato F#4:0.5:96:spiccato",
         "repeat": 6, "transpose": [0, 1, 3, 4, 6, 7], "vel_step": [0, 2, 4, 6, 8, 10],
         "why": "Fragmented octatonic/tritone sequences during broadsides"},
        {"bar": 57, "notes": "A4:1.5:106:sustain Eb5:0.5:110:spiccato D5:1.0:108:sustain C#5:1.0:104:spiccato D5:0.5:100:spiccato A4:1.5:106:sustain",
         "repeat": 4, "transpose": [0, 2, 3, 5], "vel_step": [0, 3, 6, 8],
         "why": "Second broadside volley climbing in minor thirds"},
        {"bar": 93, "notes": "A4:1.5:110:sustain G4:0.5:106:spiccato F4:1.0:112:sustain E4:1.0:108:spiccato D4:0.5:104:spiccato F4:1.5:114:sustain",
         "repeat": 4, "transpose": [0, 2, 3, 5], "vel_step": [0, 3, 6, 9],
         "why": "Inverted arch at boarding clash"},
        {"bar": 109, "notes": "C5:1.5:116:sustain Bb4:0.5:112:spiccato Ab4:1.0:118:sustain G4:1.0:114:spiccato F4:0.5:110:spiccato Ab4:1.5:120:sustain",
         "repeat": 4, "transpose": [0, 2, 3, 0], "vel_step": [0, 2, 4, 6],
         "why": "Climax lift in F minor"},
        {"bar": 125, "notes": "D4:1.5:108:sustain A4:0.5:112:spiccato Bb4:1.0:114:sustain A4:3.0:106:sustain",
         "why": "Bridge to resolution"},
        {"bar": 129, "notes": "D4:1.5:92:sustain A4:1.5:96:sustain G4:1.5:88:sustain F4:1.5:82:sustain",
         "why": "Liquidation statement"},
        {"bar": 137, "notes": "D4:1.5:72:sustain A4:1.5:76:sustain D4:3.0:60:sustain",
         "why": "Final fragmented fifth"},
    ]

    # 3. leviathan_horn (counter, range [45, 77]) - smooth stepwise arches, vel >= 95 in peaks
    horn_phrases = [
        {"bar": 3, "notes": "D3:3.0:58:sustain E3:1.5:60:sustain F3:1.5:62:sustain E3:3.0:60:sustain D3:3.0:58:sustain",
         "why": "Distant fog war-horn arch"},
        {"bar": 25, "notes": "A2:1.5:88:sustain B2:0.5:90:staccato C3:1.0:94:sustain D3:1.0:96:sustain C3:0.5:92:staccato B2:1.5:90:sustain",
         "repeat": 2, "transpose": [0, 2], "vel_step": [0, 6],
         "why": "Smooth rising/falling horn arch"},
        {"bar": 41, "notes": "D3:1.5:104:sustain E3:0.5:106:staccato F3:1.0:110:marcato G#3:1.5:114:marcato G3:1.5:110:sustain",
         "repeat": 4, "transpose": [0, 2, 3, 5], "vel_step": [0, 3, 5, 7],
         "why": "Broadside rising arch to tritone (vel >= 95)"},
        {"bar": 57, "notes": "F3:1.5:108:sustain G3:1.5:112:sustain A3:1.5:116:marcato G3:1.5:110:sustain",
         "repeat": 4, "transpose": [0, 1, 2, 0], "vel_step": [0, 2, 4, 6],
         "why": "Second volley horn arch"},
        {"bar": 93, "notes": "D3:1.5:114:sustain E3:1.5:116:sustain F3:1.5:118:marcato G3:1.5:120:sustain F3:3.0:116:sustain E3:3.0:112:sustain",
         "repeat": 2, "transpose": [0, 3], "vel_step": [0, 4],
         "why": "Boarding clash counter-arch"},
        {"bar": 109, "notes": "F3:1.5:118:sustain G3:1.5:120:sustain Ab3:1.5:122:marcato Bb3:1.5:124:sustain Ab3:3.0:120:sustain G3:3.0:116:sustain",
         "repeat": 2, "transpose": [0, -3], "vel_step": [0, 2],
         "why": "Fm climax horn arch"},
        {"bar": 129, "notes": "D3:3.0:96:sustain E3:1.5:90:sustain F3:1.5:86:sustain E3:3.0:80:sustain D3:6.0:70:sustain",
         "why": "Victorious settling horn arch"},
        {"bar": 141, "notes": "D3:3.0:58:sustain A3:3.0:52:sustain",
         "why": "Final distant horn fifth"},
    ]

    # 4. hollywood_strings (lead, range [55, 86]) - contrary motion to gale_hurdy in climax, stepwise resolutions
    strings_phrases = [
        {"bar": 25, "notes": "D4:0.5:76:spiccato E4:0.5:72:spiccato F4:0.5:80:spiccato G4:0.5:84:spiccato F4:0.5:78:spiccato E4:0.5:74:spiccato",
         "repeat": 8, "transpose": [0, -2, 0, 2, 0, 2, 3, 5], "vel_step": [0, 3, 6, 9],
         "why": "Stepwise spiccato sea-gallop build"},
        {"bar": 41, "notes": "D4:0.5:94:spiccato Eb4:0.5:96:spiccato F#4:0.5:98:spiccato G4:0.5:100:spiccato A4:0.5:102:spiccato Bb4:0.5:106:spiccato",
         "repeat": 8, "transpose": [0, 3, 6, 9, 0, 3, 6, 9], "vel_step": [0, 2, 4, 6],
         "why": "Octatonic climbing sequences"},
        {"bar": 57, "notes": "D5:1.5:108:sustain Eb5:1.5:112:sustain D5:1.5:106:sustain C#5:1.5:114:sustain",
         "repeat": 4, "transpose": [0, 2, 3, 5], "vel_step": [0, 3, 6, 8],
         "why": "Soaring broadside string line"},
        {"bar": 73, "notes": "E5+F5:6.0:56:tremolo", "repeat": 5, "vel_step": [0, 4, 8, 14, 22],
         "why": "Maelstrom minor-second tremolo cluster"},
        # Contrary motion against gale_hurdy's descending arch (bar 93-108)
        {"bar": 93, "notes": "D5:1.5:112:sustain E5:0.5:108:spiccato F5:1.0:114:sustain G5:1.0:110:spiccato A5:0.5:108:spiccato G5:1.5:118:sustain",
         "repeat": 4, "transpose": [0, 1, 2, 3], "vel_step": [0, 3, 6, 9],
         "why": "Ascending climax theme in contrary motion to gale_hurdy"},
        {"bar": 109, "notes": "F5:1.5:118:sustain G5:0.5:114:spiccato Ab5:1.0:120:sustain Bb5:1.0:116:spiccato C6:0.5:114:spiccato Bb5:1.5:122:sustain",
         "repeat": 4, "transpose": [0, 1, -1, 0], "vel_step": [0, 2, 4, 6],
         "why": "Peak Fm climax in contrary motion"},
        {"bar": 129, "notes": "D5:3.0:96:sustain C5:3.0:86:sustain Bb4:3.0:78:sustain A4:3.0:68:sustain",
         "why": "Descending resolution"},
    ]

    # 5. celli_ostinato (ostinato, range [36, 77]) - varied cells to avoid exact-bar loops
    celli_phrases = [
        {"bar": 9, "notes": "D2:0.5:48:spiccato A2:0.5:44:spiccato F2:0.5:46:spiccato D2:0.5:50:spiccato A2:0.5:46:spiccato G2:0.5:48:spiccato",
         "repeat": 8, "transpose": [0, 0, 2, 0, 5, 3, 0, 7], "vel_step": [0, 4, 8, 12, 16, 20, 24, 28],
         "why": "Fog ostinato entry"},
        {"bar": 17, "notes": "D2:0.5:76:spiccato A2:0.5:70:spiccato F2:0.5:74:spiccato D2:0.5:78:spiccato A2:0.5:72:spiccato G2:0.5:76:spiccato",
         "repeat": 24, "transpose": [0, 2, -2, 0, 8, 7, 5, 3], "vel_step": [0, 2, 4, 6, 8, 10, 12, 14],
         "why": "6/8 sea-gallop Andalusian ostinato"},
        {"bar": 41, "notes": "D2:0.5:94:spiccato G#2:0.5:90:spiccato D2:0.5:96:spiccato A2:0.5:92:spiccato Eb3:0.5:98:spiccato D2:0.5:94:spiccato",
         "repeat": 32, "transpose": [0, 1, 3, 4, 1, 2, 5, 6], "vel_step": [0, 2, 4, 6],
         "why": "Tritone/octatonic broadside ostinato"},
        {"bar": 73, "notes": "D2+G#2:6.0:54:tremolo", "repeat": 5, "vel_step": [0, 4, 8, 14, 22],
         "why": "Maelstrom tritone pedal"},
        {"bar": 93, "notes": "D2:0.5:108:spiccato A2:0.5:102:spiccato F2:0.5:106:spiccato Eb2:0.5:110:spiccato A2:0.5:104:spiccato G#2:0.5:112:spiccato",
         "repeat": 16, "transpose": [0, 2, 3, 5, 7, 5, 3, 1], "vel_step": [0, 2, 4, 6],
         "why": "Boarding clash furious ostinato"},
        {"bar": 109, "notes": "F2:0.5:114:spiccato C3:0.5:108:spiccato Ab2:0.5:112:spiccato Gb2:0.5:116:spiccato C3:0.5:110:spiccato B2:0.5:118:spiccato",
         "repeat": 16, "transpose": [0, 2, -3, -1, 0, 3, -3, -2], "vel_step": [0, 2, 4, 6],
         "why": "Fm climax ostinato"},
        {"bar": 129, "notes": "C3:3.0:88:sustain G2:3.0:80:sustain D2:6.0:72:sustain D2:6.0:58:sustain",
         "why": "Dorian resolution pedal"},
    ]

    # 6. contrabass_anchor (bass, range [24, 60])
    bass_phrases = [
        {"bar": 13, "notes": "D2:1.5:56:sustain A1:1.5:52:sustain", "repeat": 4, "transpose": [0, 2, 0, -2], "vel_step": [0, 4, 8, 12],
         "why": "Anchor entry in fog"},
        {"bar": 17, "notes": "D2:1.5:80:spiccato A1:1.5:74:spiccato",
         "repeat": 24, "transpose": [0, 2, -2, 0, -4, -2, -5, -4], "vel_step": [0, 2, 4, 6],
         "why": "Octave-down sea-gallop anchor"},
        {"bar": 41, "notes": "D2:1.0:96:spiccato r:0.5 G#1:1.5:100:spiccato",
         "repeat": 32, "transpose": [0, 1, 3, 4, 1, 2, 5, 6], "vel_step": [0, 2, 4, 6],
         "why": "Broadside tritone bass anchor"},
        {"bar": 73, "notes": "D2:6.0:60:sustain", "repeat": 5, "vel_step": [0, 4, 8, 12, 16],
         "why": "Maelstrom low D anchor"},
        {"bar": 93, "notes": "D2:1.0:110:spiccato D2:0.5:104:spiccato A1:1.0:108:spiccato F2:0.5:106:spiccato",
         "repeat": 16, "transpose": [0, 2, 3, 5, 7, 5, 3, 1], "vel_step": [0, 2, 4, 6],
         "why": "Boarding clash bass drive"},
        {"bar": 109, "notes": "F2:1.0:114:spiccato F2:0.5:108:spiccato C2:1.0:112:spiccato Ab2:0.5:110:spiccato",
         "repeat": 16, "transpose": [0, 2, -3, -1, 0, 3, -3, -2], "vel_step": [0, 2, 4, 6],
         "why": "Fm climax bass drive"},
        {"bar": 129, "notes": "C2:3.0:88:sustain G1:3.0:80:sustain D2:6.0:66:sustain",
         "why": "Final bass resolution"},
    ]

    # 7. vsco_trombones (chord, strictly inside [34, 65])
    trombone_phrases = [
        {"bar": 33, "notes": "D3+A3:3.0:78:sustain C3+G3:3.0:82:sustain Bb2+F3:3.0:86:sustain A2+E3:3.0:90:sustain",
         "repeat": 2, "vel_step": [0, 6], "why": "Low brass enters before broadside"},
        {"bar": 41, "notes": "D3+G#3:1.0:106:marcato r:0.5 Eb3+E4:1.5:114:marcato",
         "repeat": 8, "transpose": [0, 1, 2, 3, 0, 1, 2, -2], "vel_step": [0, 2, 4, 6],
         "why": "Broadside tritone and minor-ninth stabs (<= F4=65)"},
        {"bar": 57, "notes": "F3+B3:1.5:110:marcato r:1.5 E3+Bb3:1.5:114:marcato r:1.5",
         "repeat": 4, "transpose": [0, 2, 3, 0], "vel_step": [0, 2, 4, 6],
         "why": "Alternating broadside salvos"},
        {"bar": 93, "notes": "D3+A3:1.5:114:marcato Eb3+E4:1.5:118:marcato D3+G#3:1.5:116:marcato A2+E3:1.5:112:marcato",
         "repeat": 8, "transpose": [0, 1, -2, 0, 1, -2, 0, -3], "vel_step": [0, 2, 4, 6],
         "why": "Boarding clash brass power chords (<= F4=65)"},
        {"bar": 109, "notes": "F3+C4:1.5:118:marcato Gb3+F4:1.5:122:marcato F3+B3:1.5:120:marcato C3+G3:1.5:116:marcato",
         "repeat": 8, "transpose": [0, -3, -2, -5, 0, -3, -2, -4], "vel_step": [0, 2, 4, 6],
         "why": "Fm climax brass stabs (<= F4=65)"},
        {"bar": 129, "notes": "C3+G3:3.0:92:sustain G2+D3:3.0:84:sustain D3+A3:6.0:72:sustain",
         "why": "Dorian cadence"},
    ]

    # 8. abyssal_hull_drum (drum, range [38, 62])
    hull_phrases = [
        {"bar": 1, "notes": "D2:3.0:44:hit r:3.0", "repeat": 4, "vel_step": [0, 4, 8, 12],
         "why": "Distant wooden hull thuds in fog"},
        {"bar": 25, "notes": "D2:1.5:86:hit A2:0.5:76:hit D2:1.0:82:hit",
         "repeat": 16, "vel_step": [0, 2, 4, 6],
         "why": "Approaching ship war-drum"},
        {"bar": 41, "notes": "D2:1.0:112:hit G#2:0.5:98:hit D2:1.5:108:hit",
         "repeat": 32, "vel_step": [0, 2, 4, 6],
         "why": "Broadside hull impacts"},
        {"bar": 93, "notes": "D2:1.0:118:hit A2:1.0:112:hit D2:1.0:116:hit",
         "repeat": 36, "vel_step": [0, 2, 4, 6],
         "why": "2+2+2 hemiola war-drum against 6/8 strings"},
        {"bar": 129, "notes": "D2:3.0:92:hit r:3.0 D2:3.0:72:hit",
         "why": "Final hull resonances"},
    ]

    # 9. epic_percussion (drum, range [32, 84])
    perc_phrases = [
        {"bar": 25, "notes": "36:1.0:84:hit 38:0.5:72:hit 36:1.0:80:hit 38:0.5:74:hit",
         "repeat": 16, "vel_step": [0, 2, 4, 6],
         "why": "6/8 orchestral percussion drive"},
        {"bar": 41, "notes": "36+49:1.5:116:hit 38:0.5:96:hit 36:0.5:104:hit 38:0.5:98:hit",
         "repeat": 4, "vel_step": [0, 2, 4, 6],
         "why": "First broadside crash + snare"},
        {"bar": 45, "notes": "36:1.0:104:hit 38:0.5:92:hit 36:1.0:100:hit 38:0.5:96:hit",
         "repeat": 12, "vel_step": [0, 2, 4, 6],
         "why": "Broadside percussion"},
        {"bar": 57, "notes": "36+49:1.5:118:hit 38:0.5:100:hit 36:0.5:108:hit 38:0.5:102:hit",
         "repeat": 16, "vel_step": [0, 2, 4, 6],
         "why": "Second broadside volley"},
        {"bar": 89, "notes": "38:0.5:52:hit 38:0.5:60:hit 38:0.5:68:hit 38:0.5:78:hit 38:0.5:88:hit 38:0.5:98:hit",
         "repeat": 4, "vel_step": [0, 4, 8, 12],
         "why": "Snare build out of smoke lull into boarding clash"},
        {"bar": 93, "notes": "36+49:1.0:122:hit 38:1.0:110:hit 36:1.0:116:hit",
         "repeat": 36, "vel_step": [0, 2, 4, 6],
         "why": "Hemiola 2+2+2 boarding clash percussion"},
        {"bar": 129, "notes": "36+49:3.0:106:hit r:3.0",
         "why": "Final crash into resolution"},
    ]

    # 10. storm_rigging_bell (texture, range [60, 79])
    bell_phrases = [
        {"bar": 41, "notes": "D5:1.5:84:hit Eb5:1.5:88:hit r:3.0",
         "repeat": 8, "transpose": [0, 2, 0, -2, 0, 2, 3, 0], "vel_step": [0, 4, 8, 12],
         "why": "Elevated metallic rigging alarms in broadside"},
        {"bar": 73, "notes": "D5+Eb5:3.0:68:hit r:3.0",
         "repeat": 5, "vel_step": [0, 4, 8, 12, 16],
         "why": "Maelstrom minor-second overhead tension pings"},
        {"bar": 93, "notes": "D5:1.0:96:hit G5:1.0:100:hit Eb5:1.0:94:hit",
         "repeat": 12, "transpose": [0, 2, 3, -2, 0, 1, 2, -1], "vel_step": [0, 3, 6, 9],
         "why": "Boarding clash elevated chimes"},
    ]

    notes_doc = {
        "_what": "Pirate Armada War (Iron & Brine) - 3-minute 6/8 epic naval battle",
        "score": {
            "title": "Pirate Armada War",
            "bpm": 144,
            "ts": [6, 8],
            "key": "D",
            "mode": "minor",
            "piece_type": "pirate_naval_war",
            "focus": "melody",
            "mix_preset": "pirate_armada_war_mix",
            "space": "armada_sea_space",
            "output_targets": ["stereo", "immersive_7_1_4", "binaural"],
            "intent": {
                "emotions": ["epic", "dark_epic", "tense", "hopeful"],
                "registers": ["cinematic"],
                "scenes": ["battle"],
                "avoid": ["four_on_floor"]
            },
            "mix_intent": {
                "hero": "gale_hurdy",
                "support": ["hollywood_strings", "leviathan_horn", "vsco_trombones"],
                "sits_under": [],
                "leave_free_hz": []
            },
            "hits_at": [20.0, 50.0, 70.0, 115.0, 140.0],
            "plan": {
                "sections": [
                    {"name": s["name"], "from_bar": s["from_bar"], "to_bar": s["to_bar"]}
                    for s in sections
                ]
            }
        },
        "sections": sections,
        "parts": [
            {"name": "gale_hurdy", "role": "melody", "instrument": "hybrid:gale_hurdy", "phrases": hurdy_phrases},
            {"name": "leviathan_horn", "role": "counter", "instrument": "hybrid:leviathan_horn", "writing": "horn", "phrases": horn_phrases},
            {"name": "hollywood_strings", "role": "lead", "instrument": "hybrid:hollywood_strings", "writing": "violins", "phrases": strings_phrases},
            {"name": "celli_ostinato", "role": "ostinato", "instrument": "celli_ostinato", "writing": "celli", "phrases": celli_phrases},
            {"name": "contrabass_anchor", "role": "bass", "instrument": "contrabass_anchor", "writing": "contrabass", "phrases": bass_phrases},
            {"name": "vsco_trombones", "role": "chord", "instrument": "vsco_trombones", "writing": "trombone", "phrases": trombone_phrases},
            {"name": "abyssal_hull_drum", "role": "drum", "instrument": "hybrid:abyssal_hull_drum", "phrases": hull_phrases},
            {"name": "epic_percussion", "role": "drum", "instrument": "hybrid:epic_percussion_ensemble", "unpitched": True, "phrases": perc_phrases},
            {"name": "storm_rigging_bell", "role": "texture", "instrument": "hybrid:storm_rigging_bell", "phrases": bell_phrases},
            {"name": "sea_swell_organ", "role": "pad", "instrument": "hybrid:sea_swell_organ", "phrases": organ_phrases},
        ]
    }

    out_path = PROJECT / "direction" / "notes.json"
    out_path.write_text(json.dumps(notes_doc, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(notes_doc['parts'])} parts, 144 bars = 180.0 s)")


if __name__ == "__main__":
    build()
