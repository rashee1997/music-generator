"""Writes this project's presets (hybrids, instruments, vocals, fx chains, performance) as JSON data.
Composition/arrangement data only: no synthesis or mixing code lives here; the engine reads the JSON."""
import json
import os
import sys

P = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..')
ROOM = 'last_carriage_room'
KB = 'knowledgebase/genre-and-feel/cinematic-hybrid-scoring.md (id cinematic-hybrid-scoring)'
RES = 'reports/research_hybrid_action_train_fight.md'
BPM = 136.0
BEAT = 60.0 / BPM


def w(kind, name, doc):
    d = os.path.join(P, 'presets', kind)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name + '.json'), 'w') as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)


def sp(az, el, dist, binaural, why, kind='spot'):
    return {"azimuth": az, "elevation": el, "distance": dist, "space": ROOM, "kind": kind,
            "binaural": binaural, "binaural_why": why}


# ------------------------------------------------------------------ section times (seconds), from the meter plan
T = {"clock": (0.0, 12.35), "fight": (12.35, 38.60), "lights": (38.60, 43.01), "horde": (43.01, 61.54),
     "cut": (61.54, 63.31), "stand": (63.31, 80.96), "out": (80.96, 90.0)}

# ------------------------------------------------------------------ fx chains (authored for this piece)
FX = {
    "lc_clock_steel": {
        "character": "The wheel clock: a short metallic slap echo timed to a sixteenth at 136 BPM (110 ms) so each tick throws the second axle hit back off the tunnel wall, brighter in the fight, dry and close in the dark.",
        "chain": [
            {"type": "delay", "time_s": round(BEAT * 0.25, 4), "feedback": 0.18, "wet_db": -14.0, "end_s": T["lights"][0], "edge_ms": 60},
            {"type": "delay", "time_s": round(BEAT * 0.25, 4), "feedback": 0.1, "wet_db": -20.0, "start_s": T["lights"][0], "end_s": T["horde"][0], "edge_ms": 60},
            {"type": "delay", "time_s": round(BEAT * 0.25, 4), "feedback": 0.22, "wet_db": -12.0, "start_s": T["horde"][0], "edge_ms": 60},
        ],
        "intent": ["the second hit of each tick answered off the tunnel wall; tighter in the dark so the room seems to close in"]},
    "lc_glass_dread": {
        "character": "The dead's glass note: unstable pitch (a slow 18-cent wow and a fast flutter, so it never sits still), a faint ring modulation at 37 Hz that gives it a sickly beating edge, and a long dark reverse swell, so the note seems to creep up behind the head and arrive before it sounds. No pitch glide: the written notes move it now, up a semitone into the D minor fifth and back down to G#, so the ending lands and the dead return.",
        "chain": [
            {"type": "reverse_swell", "decay_s": 2.4, "wet_db": -10.0},
            {"type": "tape_wobble", "wow_hz": 0.35, "wow_cents": 18.0, "flutter_hz": 7.0, "flutter_cents": 5.0},
            {"type": "ring_mod", "freq_hz": 37.0, "mix": 0.18},
        ],
        "intent": ["the dead approach from behind; at the end the note resolves into the chord and then slips back: the sequel hook"]},
    "lc_riser_suck": {
        "character": "The riser: a low-pass sweep opening through each build, into the breach and through the horde's last turn, then nothing: the cut is real silence.",
        "chain": [
            {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 400.0, "f_end_hz": 9000.0, "start_s": 8.82, "end_s": 12.35, "curve": "exp"},
            {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 300.0, "f_end_hz": 12000.0, "start_s": 55.37, "end_s": 61.54, "curve": "exp"},
        ],
        "intent": ["the endless rise in the horde, then dead air"]},
    "lc_impact_bloom": {
        "character": "The impacts: an unsharpened front (+4 dB clicked through the limiter at 38.7/63.4 s, +1.5 dB still at 12.45/87.88 s) and a long dark tail so each hit lands hard and then fills the stage for about two seconds, dying before the next phrase.",
        "chain": [
            {"type": "transient", "attack_db": 0.0, "sustain_db": -2.0},
            {"type": "reverb", "decay_s": 2.2, "predelay_ms": 12.0, "damp_hz": 3000.0, "wet_db": -12.0},
        ],
        "intent": ["the four turning points: hard front, dark bloom"]},
    "lc_braam_grit": {
        "character": "The BRAAM: real brass with no drive at all. A little more body (+1.5 dB sustain, no attack boost: the recorded marcato front is already sharp) lets the blast swell, and a low-pass that opens over each blast lets the brass bloom out of the dark room, so it sounds like brass played into a resonating room (the Inception account) but stays organic and never bright.",
        "chain": [
            {"type": "transient", "attack_db": 0.0, "sustain_db": 1.5},
            {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 700.0, "f_end_hz": 3500.0, "start_s": 12.35, "end_s": 14.0, "curve": "exp"},
            {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 700.0, "f_end_hz": 4500.0, "start_s": 63.31, "end_s": 65.5, "curve": "exp"},
        ],
        "intent": ["brass in a resonant room with electronics on top, opening as it speaks"]},
    "lc_breath_dark": {
        "character": "The breathing choir in the dark: almost dry (a short 0.9 s damped reverb at -20 dB), right at the ear, so the breath seems to be inside the black carriage, plus a slow tremolo (one cycle a bar of 5/4) so the cluster breathes in and out.",
        "chain": [
            {"type": "reverb", "decay_s": 0.9, "predelay_ms": 3.0, "damp_hz": 2400.0, "wet_db": -20.0},
            {"type": "tremolo", "rate_hz": round(1.0 / (5 * BEAT), 3), "depth": 0.35},
        ],
        "intent": ["breath inside the dark carriage"]},
    "lc_voice_cry": {
        "character": "The solo voice: a short plate-like early tail and a sixteenth-note echo low in level so the cry carries over the drums in the horde without washing, a little longer and wetter at the last stand where it soars above the choir.",
        "chain": [
            {"type": "delay", "time_s": round(BEAT * 0.75, 4), "feedback": 0.2, "wet_db": -20.0, "start_s": T["horde"][0], "end_s": T["cut"][0], "edge_ms": 80},
            {"type": "delay", "time_s": round(BEAT * 1.0, 4), "feedback": 0.25, "wet_db": -17.0, "start_s": T["stand"][0], "edge_ms": 80},
        ],
        "intent": ["the cry carries over the horde; the descant soars at the last stand"]},
    "lc_drums_punch": {
        "character": "The drum ensemble: transients sharpened and the body tucked in the fight so the 2+2+3 groups read clearly against the clock; in the last stand a slow-attack compressor lets each stroke's front through and lifts its room, so the square bar hits like a wall without any drive.",
        "chain": [
            {"type": "transient", "attack_db": 3.0, "sustain_db": -1.5, "end_s": T["stand"][0]},
            {"type": "compressor", "threshold_db": -18.0, "ratio": 3.0, "attack_ms": 25.0, "release_ms": 180.0, "makeup_db": 2.0, "start_s": T["stand"][0], "end_s": T["out"][0], "edge_ms": 50},
        ],
        "intent": ["clear groups in the fight, a wall in the last stand, no drive"]},
}
for nm, c in FX.items():
    c = dict(name=nm, **c)
    c["provenance"] = "Authored for Last Carriage (2026-12-18). Times come from the meter plan (136 BPM, sections in direction/direction_sheet.json); effect names and ranges from references/data/presets/fx/effects.json. No shipped chain placed verbatim."
    c["relative"] = True
    w('fx', nm, c)

# ------------------------------------------------------------------ hybrids (project versions)
SRC_MODEL = "references/data/presets/instruments/<model>.json (the shipped physical model, its own cited sources)"
hybrids = {
    "lc_rail_clock": {
        "character": "INVENTED: the train's wheel clock. A recorded marimba gives each tick a hard click at written pitch, a steel-rail model an octave below rings under it like a wheel striking a rail joint, and a recorded brake drum and anvil (one per tick) add struck steel.",
        "invention": True, "sustain": False, "range": [60, 90], "family": "struck_pitched", "role": "arp",
        "layers": [
            {"name": "click", "source": "sfz", "library": "vsco2_ce", "instrument": "marimba", "gain_db": -3.0, "why": "a recorded hard-mallet attack: the tick"},
            {"name": "rail", "source": "model", "instrument": "rail_harp", "transpose": -12, "gain_db": -6.0, "hpf_hz": 180.0, "why": "free-free steel bars an octave down: the wheel on the rail joint"},
            {"name": "metal", "source": "sfz", "library": "vsco2_ce", "instrument": "orch_perc", "transpose": -13, "gain_db": -15.0, "hpf_hz": 1200.0, "why": "A5 lands on the brake drum (key 68) and G#5 on the anvil (key 67): real struck steel, a different metal on each tick"}],
        "spatial": sp(0.0, -20.0, 2.0, True, "the clock is under our feet: head-filtered so it sits below on headphones"),
        "fx": "lc_clock_steel"},
    "lc_heart_drum": {
        "character": "INVENTED: the survivors' heartbeat. A modelled timpani tuned to the home D gives the pitched thump, a recorded orchestral bass drum (played on its drum-map key) gives the chest.",
        "invention": True, "sustain": False, "range": [38, 50], "family": "struck_membrane", "role": "ostinato",
        "layers": [
            {"name": "membrane", "source": "model", "instrument": "timpani", "gain_db": -3.0, "lpf_hz": 900.0, "why": "a pitched membrane on D2"},
            {"name": "chest", "source": "sfz", "library": "vsco2_ce", "instrument": "orch_perc", "transpose": -2, "gain_db": -6.0, "why": "drum-map key 36, the bass drum"}],
        "spatial": sp(0.0, 0.0, 0.8, False, "a heartbeat is inside us, not placed around us: kept out of the head filter so it stays centred and heavy")},
    "lc_door_impact": {
        "character": "INVENTED: the turning-point impact. A struck timpani model on the low D, a recorded bass drum and a crash at drum-map keys, all in one hit.",
        "invention": True, "sustain": False, "range": [38, 50], "family": "struck_membrane", "role": "fx",
        "layers": [
            {"name": "body", "source": "model", "instrument": "timpani", "gain_db": -5.0, "why": "membrane body on the home D"},
            {"name": "kick", "source": "sfz", "library": "vsco2_ce", "instrument": "orch_perc", "transpose": -2, "gain_db": -7.0, "why": "orchestral bass drum (key 36)"},
            {"name": "crash", "source": "sfz", "library": "vsco2_ce", "instrument": "orch_perc", "transpose": 11, "gain_db": -19.0, "hpf_hz": 400.0, "why": "crash (key 49) for the top of the hit; -19 dB, not -13: at -13 it put 10 dB more ear-weighted level at 2.5-5 kHz than the mids and clicked on the master"}],
        "spatial": sp(0.0, 0.0, 6.0, False, "a hit keeps its punch outside the head filter (Atmos practice for centred impacts)", kind="bed"),
        "fx": "lc_impact_bloom"},
    "lc_glass_dead": {
        "character": "INVENTED: the dead. A rubbed-glass model sings the one note above a sampled cello body: a tone, not a tune, a tritone over the home D.",
        "invention": True, "sustain": True, "range": [60, 84], "family": "bowed", "role": "texture",
        "layers": [
            {"name": "glass", "source": "model", "instrument": "glass_harmonica", "gain_db": 1.0, "pitch_range": [60, 96], "why": "rubbed glass at G#4"},
            {"name": "body", "source": "sfz", "library": "vsco2_ce", "instrument": "celli", "transpose": -12, "gain_db": -5.0, "why": "a cello an octave down gives the glass a body"}],
        "spatial": sp(180.0, 0.0, 1.8, True, "the dead are right behind us: only the head filter can put a sound behind the listener"),
        "fx": "lc_glass_dread"},
    "lc_breath_dark": {
        "character": "INVENTED: breathing in the dark. A modelled flute's air jet carries the creeping cluster, over a recorded flute played without vibrato, so the breath has a real wooden-room body (both organic, no GM).",
        "invention": True, "sustain": True, "range": [60, 84], "family": "blown_reed", "role": "texture",
        "layers": [
            {"name": "jet", "source": "model", "instrument": "flute", "gain_db": 0.5, "why": "air jet and breath noise"},
            {"name": "body", "source": "sfz", "library": "vsco2_ce", "instrument": "flute", "gain_db": -4.5, "delay_ms": 25.0, "why": "a recorded flute (sustain_nv per note) under the model's breath"}],
        "spatial": sp(-30.0, 10.0, 0.9, True, "breath right at the ear in the black carriage"),
        "fx": "lc_breath_dark"},
    "lc_drums": {
        "character": "INVENTED: the drum ensemble. Recorded orchestral percussion on its drum-map keys (bass drum 36, snare 38, taps 37, rolls 39, brake drum 68, crash 49, gong 46, rubbed bass drum 34, suspended-cymbal swell 50), with a timpani model tuned to the home D sounding only under the bass drum, so every kick is pitched to the key.",
        "invention": True, "sustain": False, "range": [32, 104], "family": "struck_membrane", "role": "drum",
        "layers": [
            {"name": "kit", "source": "sfz", "library": "vsco2_ce", "instrument": "orch_perc", "gain_db": -10.0, "why": "the recorded kit; -10 dB because the raw stem peaked +7.4 dBFS"},
            {"name": "tuned_kick", "source": "model", "instrument": "timpani", "pitch_range": [35, 36], "transpose": 2, "gain_db": -16.0, "lpf_hz": 300.0, "vel_xfade": [70, 127], "why": "a membrane on D2 (MIDI 38, inside the model's range, lesson E25) under the loud bass-drum strokes only"}],
        "spatial": sp(0.0, 0.0, 6.5, False, "drums keep their punch outside the head filter", kind="bed"),
        "fx": "lc_drums_punch"},
    "lc_piano_low": {
        "character": "INVENTED: the low piano in the dark. A recorded piano strikes the D octaves and a modelled grand's strings ring under it, so the low strokes have a body that keeps sounding after the hammer.",
        "invention": True, "sustain": False, "range": [24, 60], "family": "keys", "role": "bass",
        "layers": [
            {"name": "piano", "source": "sfz", "library": "vsco2_ce", "instrument": "piano", "gain_db": -13.0, "why": "the recorded piano; -13 dB because the raw stem peaked +9.8 dBFS"},
            {"name": "strings", "source": "model", "instrument": "piano_grand", "gain_db": -18.0, "lpf_hz": 1200.0, "why": "the modelled grand's string body under the low strokes"}],
        "spatial": sp(-15.0, 0.0, 4.0, True, "one close instrument in the dark, head-filtered")},
    "lc_braam": {
        "character": "INVENTED: the BRAAM, built from real brass only. A recorded trombone section and tuba blast the low D in marcato, with a trumpet model's lip-reed flare an octave up giving the swell its rasp; no synth layer, no drive.",
        "invention": True, "sustain": True, "range": [38, 55], "family": "blown_brass", "role": "fx",
        "layers": [
            {"name": "bones", "source": "sfz", "library": "vsco2_ce", "instrument": "trombone", "gain_db": -2.0, "why": "recorded trombones, the core of the blast"},
            {"name": "tuba", "source": "sfz", "library": "vsco2_ce", "instrument": "tuba", "transpose": -12, "gain_db": -6.0, "hpf_hz": 35.0, "why": "a recorded tuba an octave below: the floor"},
            {"name": "flare", "source": "model", "instrument": "trumpet", "transpose": 12, "gain_db": -10.0, "hpf_hz": 300.0, "pitch_range": [33, 70], "env_mode": "attack", "attack_ms": 180.0, "why": "lip-reed flare an octave up (model range starts at 45, so +12 from 38 lands at 50)"}],
        "spatial": sp(0.0, 0.0, 8.0, True, "the brass row of the stage; head-filtered with the orchestra"),
        "fx": "lc_braam_grit"},
    "lc_riser": {
        "character": "INVENTED: the riser, all strings. Recorded violins in tremolo climb with a bowed-violin model layered on top whose friction swells into each hit; the filter opening is in the fx chain.",
        "invention": True, "sustain": True, "range": [55, 86], "family": "bowed", "role": "fx",
        "layers": [
            {"name": "trem", "source": "sfz", "library": "vsco2_ce", "instrument": "violins", "gain_db": -2.0, "why": "a recorded violin section in tremolo (art per note)"},
            {"name": "bow", "source": "model", "instrument": "violin", "gain_db": -9.0, "hpf_hz": 500.0, "vel_xfade": [60, 120], "why": "the bow's friction grows with the dynamic"}],
        "spatial": sp(-50.0, 20.0, 6.0, True, "the riser lifts above and to the side, head-filtered so it climbs"),
        "fx": "lc_riser_suck"},
}
for nm, h in hybrids.items():
    h = dict(name=nm, **h)
    h["sources"] = [SRC_MODEL, "VSCO 2 CE (CC0) for the sampled layers: references/data/presets/sfzlib/vsco2_ce.json", RES, KB]
    w('hybrids', nm, h)

# ------------------------------------------------------------------ the stage strings and horns: the shipped Hollywood hybrids, seated for this piece
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')
for src, nm, ch, spat in [
        ("hollywood_strings", "lc_strings",
         "The violins of the stage (recorded VSCO 2 CE violins with a bowed-violin model sharpening forte attacks): the chords high and held, tremolo in the horde, the choir's line in unison at the last stand.",
         sp(-25.0, 5.0, 6.0, True, "the first violins seat, front left of the stage; head-filtered with the orchestra")),
        ("hollywood_brass", "lc_brass",
         "The horns (recorded VSCO 2 CE horns with a trumpet-model flare on loud notes): the survivors' call in the fight, the G#m polychord and the low harmony at the last stand.",
         sp(22.0, 3.0, 8.0, True, "the horn row, right of centre behind the strings; head-filtered with the orchestra"))]:
    with open(os.path.join(ROOT, 'references', 'data', 'presets', 'hybrids', src + '.json')) as fh:
        h = json.load(fh)
    h.update(name=nm, character=ch, spatial=spat)
    if nm == "lc_brass":                      # the raw horn stem peaked +7.7 dBFS: 10 dB off every layer
        for ly in h["layers"]:
            ly["gain_db"] = round(float(ly.get("gain_db", 0.0)) - 10.0, 1)
    h["sources"] = list(h.get("sources") or []) + [f"copied from the shipped hybrid {src} (layers unchanged), seated for Last Carriage", "vsco_stage_section", KB]
    w('hybrids', nm, h)

# ------------------------------------------------------------------ instrument presets
def inst(name, character, family, role, spatial, extra, sources):
    d = {"name": name, "character": character, "description": character, "family": family, "role": role, "spatial": spatial}
    d.update(extra)
    d["sources"] = sources
    w('instruments', name, d)

VS = "VSCO 2 Community Edition (CC0 1.0, Versilian Studios): references/data/presets/sfzlib/vsco2_ce.json, ranges from the patch regions."
inst("lc_celli_engine", "Celli playing the engine: spiccato on 2+2+3 in the fight, 3+3+2 accents in the last stand, sixteenths in the horde.",
     "bowed", "ostinato", sp(50.0, 0.0, 5.0, True, "the celli seat, front right of the stage (opposite the violins); head-filtered with the orchestra"),
     {"sfz": {"library": "vsco2_ce", "instrument": "celli", "tail_s": 1.2, "articulation_default": "spiccato"},
      "humanize": {"preset": "natural", "timing_ms": 4.0, "vel_sigma": 4.0}}, [VS, RES, KB])
inst("lc_sub", "The one owner of everything under 80 Hz, played by real players: a recorded contrabass section holding the roots, the D pedal in the calm and the horde (no synth).",
     "bowed", "bass", sp(0.0, 0.0, 1.8, True, "head-filtered like the rest; the master's bass_head crossover (LR4 at 120 Hz) already keeps its bottom octave out of the head filter and centred"),
     {"sfz": {"library": "vsco2_ce", "instrument": "contrabass", "tail_s": 1.5, "articulation_default": "sustain"}},
     [VS, RES, KB])
inst("lc_trombones", "Trombones: stabs at the turning points and long roots under the last stand.",
     "blown_brass", "bass", sp(-38.0, 0.0, 8.0, True, "brass row of the stage, left of centre, away from the choir"),
     {"sfz": {"library": "vsco2_ce", "instrument": "trombone", "tail_s": 1.5, "articulation_default": "marcato"}}, [VS, RES, KB])
inst("lc_tuba", "Tuba: the floor of the last stand and the four hits, never under 80 Hz for long (the sub owns it).",
     "blown_brass", "bass", sp(-46.0, 0.0, 8.5, True, "brass row, beside the trombones"),
     {"sfz": {"library": "vsco2_ce", "instrument": "tuba", "tail_s": 1.5, "articulation_default": "sustain"}}, [VS, RES, KB])
inst("lc_timpani", "Modelled timpani: rolls into the hits and D/G# strokes marking the fight's two-bar phrases.",
     "struck_membrane", "drum", sp(-10.0, 0.0, 9.0, False, "timpani keep their punch outside the head filter", kind="bed"),
     {"instrument": "synth:timpani"}, [SRC_MODEL.replace('<model>', 'timpani'), RES, KB])
# ------------------------------------------------------------------ voices (vocal engine)
VSRC = ["references/data/vocal-engine-data/styles.json", "references/instruments-and-vocals/vocals-and-choirs.md", RES,
        "lessons E07, E20, E26 (choir layers, wide velocity steps, ragged entries)"]
w('vocals', 'lc_choir', {
    "name": "lc_choir", "category": "choir_layered", "synthesis": "formant",
    "character": "A western symphonic choir (Rahman's 'angelic western choir' idea, no Indian style) singing the survivors' call at half speed at the last stand: women on the line, men an octave below, an open 'ah' with the singer's ring at full voice.",
    "style": "classical_choir", "expression": "powerful", "vowel": "a", "voices": 16, "formant_scale": 1.0,
    "register_range": ["D3", "G5"], "role": "melody",
    "phrasing": {"role": "melody"},
    "ensemble": {"voices": 16, "cohesion": 0.4, "timing_spread_ms": 45, "onset_spread_ms": 50, "layers": [
        {"name": "women", "voices": 8, "select": "highest", "vowel": "a", "vel": [1, 127], "level_db": 0.0, "pan_width": 0.7, "distance_m": 9.0,
         "overrides": {"source": {"register": "modal"}, "tract": {"formant_scale": 1.05}, "vibrato": {"depth_cents": 20.0, "delay_s": 0.4}}},
        {"name": "men", "voices": 8, "select": "highest", "shift": -12, "vowel": "a", "vel": [60, 127], "level_db": -2.0, "pan_width": 0.75, "distance_m": 9.5,
         "overrides": {"source": {"register": "chest"}, "tract": {"formant_scale": 0.92}, "vibrato": {"depth_cents": 16.0}}}]},
    "spatial": sp(0.0, 18.0, 10.0, True, "the choir is above and behind the orchestra at the last stand"),
    "sources": VSRC})
solo = {"category": "solo", "synthesis": "formant", "style": "bulgarian_chant", "expression": "cinematic", "vowel": "a",
        "voices": 1, "formant_scale": 1.08, "sources": VSRC,
        # a human vibrato is not an LFO: wider rate and depth spread, a period that walks, stronger amplitude and formant coupling
        # (2.8 dB / 5 %: the listener still heard an even vibrato and vocal.vibrato read AM-f0 correlation 0.29)
        "vibrato": {"rate_var": 0.18, "rate_cycle_var": 0.03, "depth_var": 0.4, "phase_walk": 0.08, "amplitude_db": 2.8, "formant_pct": 0.05, "delay_s": 0.5},
        # falls glide in proportion to the interval instead of stepping; a little more pitch drift and jitter
        "performance": {"portamento_ms": 110.0, "portamento_interval_ms": 32.0, "drift_cents": 9.0, "jitter_cents": 8.0}}
w('vocals', 'lc_solo_voice', dict(solo, name="lc_solo_voice", role="melody", phrasing={"role": "melody"}, register_range=["D4", "Eb5"],
      character="One open-throat voice (bulgarian_chant style, cinematic expression) crying the survivors' call in the horde: forward, bright, cutting over drums; the Rahman voice-led hook in a western Balkan colour.",
      spatial=sp(-12.0, 8.0, 2.5, True, "the cry is close and in front, a little left, inside the carriage")))
w('vocals', 'lc_solo_descant', dict(solo, name="lc_solo_descant", role="counter", phrasing={"role": "counter"}, register_range=["D5", "C6"],
      character="The same singer soaring above the choir at the last stand, peaking once on C6.",
      spatial=sp(35.0, 28.0, 3.4, True, "high and to the right of the choir, so the descant has its own place above the stage")))

# ------------------------------------------------------------------ performance: nothing asked of a bank that it cannot deliver
w('performance', 'performance', {
    "name": "performance",
    "character": "This piece plays recorded VSCO patches, physical models and the vocal engine; the only parts outside VSCO are physical models and formant voices, which hold no variants, so round robin, key-off, legato banks and mic sets are declared off rather than asked of a bank that holds none.",
    "note": "only the keys this piece changes",
    "round_robin": {"enabled": False}, "release": {"enabled": False}, "legato": {"enabled": False}, "mics": {"enabled": False}})
print('presets written')
