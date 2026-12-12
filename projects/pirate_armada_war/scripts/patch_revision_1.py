#!/usr/bin/env python3
"""One-shot patch: reviewer round 1 (section glue, Act-3 escalation, player variation).

Run from the project root:  python scripts/patch_revision_1.py
It edits scripts/build_notes_plan.py in place, then re-run build_notes_plan.py.

The five asks and where they land (bar = 1.25 s at 144 bpm in 6/8):
  1. boundary glue       bars 7-9 (timpani roll), 72 (crash + sub-boom across the cut),
                         91-93 (snare swell, rising strings, brass crescendo)
  2. escalation          bars 41 and 93+ (horns in unison with the melody), 101-120 (trombone
                         syncopated stabs), 117 (whole-tone lift over the last eight bars),
                         108-124 (flute runs)
  3. not a grid          velocity swells in the hunt phrases, flams every 4th bar, varied
                         accents bars 60-71
  4. percussion palette  war drums under the snare, anvil/chain accents, snare seat moved
                         off-centre (preset), deep drums left centred
  5. quiet break         bars 79-87: cello tremolo, sub rumble, distant horn calls, high
                         sustained violins
"""
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
BUILD = PROJECT / "scripts" / "build_notes_plan.py"


def patch_build():
    src = BUILD.read_text(encoding="utf-8")

    # ---- 3a. expression curves: push into the 2-bar peak, ease on the held note -------------
    old17 = ('"notes": "D4:1.5:86:sustain A4:0.5:92:spiccato Bb4:1.0:96:sustain A4:1.0:88:spiccato '
             'G4:0.5:84:spiccato F4:1.5:92:sustain",')
    new17 = ('"notes": "D4:1.5:80:sustain A4:0.5:88:spiccato Bb4:1.0:98:sustain A4:1.0:92:spiccato '
             'G4:0.5:84:spiccato F4:1.5:84:sustain",   # swell into bar 19, ease off the held F\n'
             '         "cresc": [80, 98],')
    assert old17 in src, "hurdy bar-17 phrase not found"
    src = src.replace(old17, new17, 1)

    old21 = ('"notes": "D4:1.5:90:sustain A4:0.5:96:spiccato C5:1.0:100:sustain Bb4:1.0:94:spiccato '
             'A4:0.5:90:spiccato G4:1.5:92:sustain",')
    new21 = ('"notes": "D4:1.5:84:sustain A4:0.5:92:spiccato C5:1.0:104:sustain Bb4:1.0:96:spiccato '
             'A4:0.5:88:spiccato G4:1.5:86:sustain",   # second 2-bar swell, peak on C5\n'
             '         "cresc": [84, 104],')
    assert old21 in src, "hurdy bar-21 phrase not found"
    src = src.replace(old21, new21, 1)

    # ---- the revision block, appended to each part's phrase list ----------------------------
    block = '''
    # =====================================================================================
    # Reviewer round 1 (2026-12-12). Four asks that are pure arranging, added as extra
    # phrases so the existing line stays the source of truth. Every phrase carries its bars
    # and its reason; nothing here raises a level the mix already sets.
    # =====================================================================================

    # 1a. Intro -> ostinato (bars 7-9): a two-bar timpani roll crescendo under the end of the
    # brass motif, so the bar-9 gallop is pushed in instead of starting cold.
    perc_phrases.append({
        "bar": 7, "notes": " ".join(["41:0.5"] * 12), "v": 46, "art": "hit", "cresc": [46, 104],
        "why": "two-bar timpani roll crescendo under the brass: the bar-9 ostinato is pushed in, not cold"})

    # 1b. Battle -> calm (bar 71-72, cut at bar 73): one crash plus a cannon sub-boom with a long
    # body, ringing across the barline into the lull instead of a dry stop.
    perc_phrases.append({
        "bar": 72, "notes": "49:6.0:120:hit 41:6.0:112:hit",
        "why": "broadside crash ringing across the barline: the drums stop, the room does not"})
    hull_phrases.append({
        "bar": 72, "notes": "D2:6.0:120:hit",
        "why": "cannon sub-boom decaying into the maelstrom (deep centre stays centred)"})

    # 1c. Snare return -> reprise (bars 91-93): snare swell, rising string run and a brass
    # crescendo so bar 93 explodes rather than simply starting.
    perc_phrases.append({
        "bar": 91, "notes": " ".join(["38:0.5"] * 12), "v": 58, "art": "hit", "cresc": [58, 126],
        "why": "two-bar snare swell into the boarding clash"})
    strings_phrases.append({
        "bar": 91, "notes": "D5:0.5:96:spiccato E5:0.5:98:spiccato F5:0.5:100:spiccato "
                            "G5:0.5:102:spiccato A5:0.5:104:spiccato Bb5:0.5:106:spiccato",
        "repeat": 2, "vel_step": [0, 10],
        "why": "rising string run over the last two bars before the reprise"})
    trombone_phrases.append({
        "bar": 91, "notes": "D3+A3:3.0 D3+A3:3.0", "cresc": [92, 118], "art": "marcato",
        "why": "brass crescendo under the snare swell into bar 93"})

    # 2a. Horns in unison with the melody at 0:50 and from 1:55: the high line has the melodic
    # weight, and this is the low-mid chest punch underneath it (A10: write the loud layer loud).
    horn_phrases.append({
        "bar": 41, "notes": "D3:0.5:104:marcato A3:0.5:108:marcato Bb3:0.5:112:marcato "
                            "Ab3:0.5:106:marcato G3:0.5:102:marcato F#3:0.5:100:marcato",
        "repeat": 6, "transpose": [0, 1, 3, 4, 6, 7], "vel_step": [0, 2, 4, 6, 8, 10],
        "why": "horns double the hurdy's fragmented call an octave down (broadside chest weight)"})
    horn_phrases.append({
        "bar": 93, "notes": "A3:1.5:112:sustain G3:0.5:108:staccato F3:1.0:114:sustain "
                            "E3:1.0:110:staccato D3:0.5:106:staccato F3:1.5:116:sustain",
        "repeat": 4, "transpose": [0, 2, 3, 5], "vel_step": [0, 3, 6, 9],
        "why": "four horns in unison with the inverted-arch theme at the boarding clash"})

    # 2b. Trombone syncopated stabs 2:05-2:30 (bars 101-120): the rhythm section the climax was
    # missing between the power chords.
    trombone_phrases.append({
        "bar": 101, "notes": "D3+A3:0.5:110:marcato r:0.5 F3+C4:0.5:114:marcato r:0.5 "
                             "D3+A3:0.5:112:marcato r:1.0",
        "repeat": 10, "every_beats": 6.0, "transpose": [0, 1, 0, 2, -2, 0, 1, 3, 0, -1],
        "vel_step": [0, 2, 4, 6, 2, 4, 6, 8, 4, 6],
        "why": "syncopated trombone punches under the climax melody (bars 101-120)"})

    # 2c. Whole-tone lift for the last eight bars (bar 117): the climax has already risen a minor
    # third into F minor at bar 109; this is the second step that makes the last 16 s outgrow it.
    hurdy_phrases.append({
        "bar": 117, "notes": "C5:1.5:118:sustain Bb4:0.5:114:spiccato Ab4:1.0:120:sustain "
                             "G4:1.0:116:spiccato F4:0.5:112:spiccato Ab4:1.5:122:sustain",
        "repeat": 4, "transpose": [2, 2, 2, 2], "vel_step": [0, 2, 4, 6],
        "why": "whole-tone lift to G minor for the last eight bars of the climax"})
    strings_phrases.append({
        "bar": 117, "notes": "F5:1.5:120:sustain G5:0.5:116:spiccato Ab5:1.0:122:sustain "
                             "Bb5:1.0:118:spiccato C6:0.5:116:spiccato Bb5:1.5:124:sustain",
        "repeat": 4, "transpose": [2, 2, 2, 2], "vel_step": [0, 2, 4, 6],
        "why": "violins carry the whole-tone lift, contrary motion kept"})
    celli_phrases.append({
        "bar": 117, "notes": "G2:0.5:116:spiccato D3:0.5:110:spiccato Bb2:0.5:114:spiccato "
                             "Ab2:0.5:118:spiccato D3:0.5:112:spiccato C#3:0.5:120:spiccato",
        "repeat": 8, "transpose": [0, 2, -3, -1, 0, 3, -3, -2], "vel_step": [0, 2, 4, 6],
        "why": "ostinato follows the whole-tone lift (Gm)"})
    bass_phrases.append({
        "bar": 117, "notes": "G2:1.0:116:spiccato G2:0.5:110:spiccato D2:1.0:114:spiccato "
                             "Bb2:0.5:112:spiccato",
        "repeat": 8, "transpose": [0, 2, -3, -1, 0, 3, -3, -2], "vel_step": [0, 2, 4, 6],
        "why": "bass drive under the lift"})
    trombone_phrases.append({
        "bar": 117, "notes": "G3+D4:1.5:120:marcato Ab3+Eb4:1.5:124:marcato G3+C#4:1.5:122:marcato "
                             "D3+A3:1.5:118:marcato",
        "repeat": 4, "transpose": [0, -3, -2, -5], "vel_step": [0, 2, 4, 6],
        "why": "brass follows the lift (<= F4=65)"})
    organ_phrases.append({
        "bar": 117, "notes": "G4+D5:6.0:70:sustain_soft", "repeat": 4, "transpose": [0, -2, -3, 0],
        "vel_step": [0, 2, 5, 8], "why": "pad follows the whole-tone lift"})

    # 2d. Flute runs 2:15-2:35: the ceiling lift the climax was missing.
    fife_phrases.append({
        "bar": 108, "notes": "D5:0.5:100:staccato E5:0.5:102:staccato F5:0.5:104:staccato "
                             "G5:0.5:106:staccato A5:0.5:108:staccato Bb5:0.5:110:staccato",
        "repeat": 6, "transpose": [0, 2, 3, 5, 2, 0], "vel_step": [0, 3, 6, 9, 4, 6],
        "why": "ascending flute runs above the climax (the ceiling, not another doubling)"})
    fife_phrases.append({
        "bar": 114, "notes": "A5:0.5:106:staccato Bb5:0.5:108:staccato C6:0.5:110:staccato "
                             "D6:0.5:112:staccato Eb6:0.5:114:staccato F6:0.5:116:staccato",
        "repeat": 2, "transpose": [0, 2], "vel_step": [0, 6],
        "why": "runs climb into the lift"})
    fife_phrases.append({
        "bar": 119, "notes": "G5:0.5:112:staccato A5:0.5:114:staccato Bb5:0.5:116:staccato "
                             "C6:0.5:118:staccato D6:0.5:120:staccato Eb6:0.5:122:staccato",
        "repeat": 4, "transpose": [0, 2, 3, 0], "vel_step": [0, 3, 6, 9],
        "why": "top of the run shape over the lifted bars"})
    fife_phrases.append({
        "bar": 123, "notes": "D6:6.0:118:sustain",
        "why": "the run lands and hangs, then drops out for the resolution"})

    # 3a. Player variation: a flam pickup at the end of every fourth bar (bars 47-71).
    perc_phrases.append({
        "bar": 47, "beat": 4.5, "notes": "38:0.25 38:0.25", "v": 88, "art": "hit",
        "every_beats": 24.0, "repeat": 7, "vel_step": [0, 2, 4, 6, 2, 4, 8],
        "why": "flam pickup at the end of every fourth bar: the section breathes like players"})

    # 3b. Accent variation 1:15-1:29 (bars 61-71): crash and tom accents move around the bar.
    perc_phrases.append({
        "bar": 61, "notes": "41:0.5:104:hit r:0.5 38:0.5:96:hit 41:0.5:100:hit 49:2.0:98:hit r:1.5",
        "every_beats": 12.0, "repeat": 4, "vel_step": [0, 2, 4, 6],
        "why": "accent pattern shifts every two bars instead of the same bar eight times"})

    # 4a. Percussion palette: war drums under the snare (bars 25-40 and 57-72), so the military
    # snare is not carrying the whole rhythm alone.
    hull_phrases.append({
        "bar": 27, "notes": "D2:0.5:94:hit A2:0.5:84:hit", "every_beats": 12.0, "repeat": 4,
        "vel_step": [0, 3, 6, 9],
        "why": "deep war-drum accents under the snare (centred, huge)"})
    hull_phrases.append({
        "bar": 59, "notes": "D2:1.0:110:hit A2:0.5:96:hit", "every_beats": 12.0, "repeat": 4,
        "vel_step": [0, 2, 4, 8],
        "why": "taiko-weight accents in the second broadside"})

    # 4b. Metallic clanks: anvil/chain colour on the rigging bell, sparse (bars 29-37).
    bell_phrases.append({
        "bar": 29, "beat": 3.0, "notes": "D5:0.5:66:hit", "every_beats": 12.0, "repeat": 4,
        "vel_step": [0, 3, 6, 9],
        "why": "sparse anvil/chain clanks, two per four bars, not a pulse"})

    # 5. The quiet break (bars 79-87): it went almost empty at 1:43-1:48. A tremolo cello rumble,
    # a sub pedal, distant horn calls and high sustained strings keep it tense, not vacant.
    strings_phrases.append({
        "bar": 79, "notes": "E5+F5:6.0:56:sustain", "repeat": 4, "vel_step": [0, 3, 6, 9],
        "why": "high sustained cluster carries the lull rather than silence"})
    strings_phrases.append({
        "bar": 83, "notes": "E5+F5:6.0:64:sustain", "repeat": 4, "vel_step": [0, 4, 8, 12],
        "why": "the cluster swells as the snare return approaches"})
    celli_phrases.append({
        "bar": 79, "notes": "D2:6.0:46:tremolo", "repeat": 4, "vel_step": [0, 3, 6, 9],
        "why": "quiet tremolo cello rumble under the sustained violins"})
    celli_phrases.append({
        "bar": 83, "notes": "C#2:6.0:54:tremolo", "repeat": 4, "vel_step": [0, 4, 8, 12],
        "why": "chromatic crawl to C# keeps the lull foreboding before the reprise"})
    bass_phrases.append({
        "bar": 79, "notes": "D1:6.0:50:sustain", "repeat": 8, "vel_step": [0, 2, 4, 8],
        "why": "sub pedal under the lull"})
    horn_phrases.append({
        "bar": 81, "notes": "r:1.5 D3:1.5:52:sustain r:1.5 A3:1.5:48:sustain", "repeat": 4,
        "transpose": [0, 2, -2, 0],
        "why": "distant muted horn calls in the quiet break"})

'''
    anchor = "    notes_doc = {"
    assert anchor in src
    src = src.replace(anchor, block + "\n" + anchor, 1)

    # ---- the new part: a woodwind ceiling for the climax -----------------------------------
    old_part = ('            {"name": "sea_swell_organ", "role": "pad", "instrument": '
                '"hybrid:sea_swell_organ", "phrases": organ_phrases},')
    new_part = (old_part + "\n"
                '            {"name": "fife_frenzy", "role": "counter", "instrument": "fife_frenzy", '
                '"writing": "flute", "phrases": fife_phrases},')
    assert old_part in src, "organ part line not found"
    src = src.replace(old_part, new_part, 1)

    # the list itself must exist before the extension block appends to it
    src = src.replace("    # 10. storm_rigging_bell",
                      "    # 11. fife_frenzy (counter, vsco2_ce flute, range [60, 96]) - climax ceiling\n"
                      "    fife_phrases = []\n\n    # 10. storm_rigging_bell", 1)

    BUILD.write_text(src, encoding="utf-8")
    print(f"patched {BUILD}")


def write_preset():
    """The flute preset the new part needs. A recorded library, not a model: vsco2_ce flute."""
    preset = {
        "name": "fife_frenzy",
        "character": ("VSCO 2 CE recorded flute playing fast ascending runs above the brass climax: "
                      "the ceiling lift a third doubling could not give."),
        "family": "blown_wood",
        "sfz": {"library": "vsco2_ce", "instrument": "flute"},
        "range": [60, 96],
        "spatial": {"azimuth": -26.0, "elevation": 12.0, "distance": 3.4, "space": "armada_sea_space"},
        "sources": ["VSCO 2 CE (CC0) flute: sustain, sustain_nv, expressive, staccato "
                    "(references/instruments-and-vocals/scoring-with-vsco.md, instrument menu)."],
    }
    path = PROJECT / "presets" / "instruments" / "fife_frenzy.json"
    path.write_text(json.dumps(preset, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    patch_build()
    write_preset()
