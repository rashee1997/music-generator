import json, math, os, copy

P = "projects/last_carriage"

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def save(p, d, indent=1):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=indent, ensure_ascii=False)
        f.write("\n")

def save2(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write("\n")

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def beat_pts(pairs):
    out = []
    for it in pairs:
        if len(it) == 2:
            out.append([float(it[0]), float(it[1])])
        else:
            out.append([float(it[0]), float(it[1]), it[2]])
    return out

def sort_track_notes(d, name):
    for t in d["tracks"]:
        if t["name"] == name:
            t["notes"] = sorted(t["notes"], key=lambda n: (n["t"], n.get("p", 0)))
            return t
    return None

def get_track(d, name):
    for t in d["tracks"]:
        if t["name"] == name:
            return t
    raise KeyError(name)

score_path = os.path.join(P, "scores", "last_carriage_score.json")
d = load(score_path)

def bp(items):
    out = []
    for it in items:
        if len(it) == 2:
            out.append({"bar": int(it[0]), "beat": float(it[1]), "v": float(it[2]), "shape": it[3] if len(it) > 3 else "linear"})
        elif len(it) == 3:
            out.append({"bar": int(it[0]), "beat": float(it[1]), "v": float(it[2])})
    return out

rail = get_track(d, "rail_clock")
for i, n in enumerate(rail["notes"]):
    off = 0.015 * math.sin(i * 2.1 + 0.3)
    n["t"] = round(float(n["t"]) + off, 4)
    f = 1.0 + 0.07 * math.sin(i * 1.3 + 0.7)
    if i % 2 == 1:
        f *= 0.94
    n["v"] = clamp(int(round(int(n["v"]) * f)), 38, 122)

drums = get_track(d, "drums")
for i, n in enumerate(drums["notes"]):
    n["t"] = round(float(n["t"]) + 0.008 * math.sin(i * 3.7 + 1.1), 4)
    n["v"] = clamp(int(n["v"]) + int(round(5 * math.sin(i * 2.9))), 40, 127)

horns = get_track(d, "tune_horns")
for i, n in enumerate(horns["notes"]):
    n["v"] = clamp(int(n["v"]) + int(round(5 * math.sin(i * 2.3 + 0.4))), 45, 127)

voice = get_track(d, "tune_voice")
phrase_starts = {101.0, 110.0, 118.5, 125.5, 129.0, 132.5, 136.0}
for i, n in enumerate(voice["notes"]):
    boost = 0
    if 124.0 <= float(n["t"]) <= 136.0:
        boost = int(round(6 * (float(n["t"]) - 124.0) / 12.0))
    n["v"] = clamp(int(n["v"]) + int(round(4 * math.sin(i * 2.7 + 1.0))) + boost, 50, 127)
    n["breath"] = round(0.03 + 0.02 * (1 + math.sin(i * 1.9)) + (0.02 if 124.0 <= float(n["t"]) <= 133.0 else 0.0), 4)
    if float(n["t"]) in phrase_starts:
        n["syl"] = "la"

desc = get_track(d, "voice_descant")
for i, n in enumerate(desc["notes"]):
    n["v"] = clamp(int(n["v"]) + int(round(4 * math.sin(i * 2.5 + 0.9))), 45, 127)
    n["breath"] = round(0.04 + 0.02 * (1 + math.sin(i * 2.1)), 4)
    if i in (0, 4, 7, 9):
        n["syl"] = "la"

choir = get_track(d, "choir")
for i, n in enumerate(choir["notes"]):
    n["v"] = clamp(int(n["v"]) + int(round(3 * math.sin(i * 3.1))), 55, 127)
    if "breath" not in n:
        n["breath"] = round(0.02 + 0.015 * (1 + math.sin(i * 1.7)), 4)

hs = get_track(d, "high_strings")
for n in hs["notes"]:
    if float(n["t"]) in (28.0, 143.5, 145.5, 147.5):
        n["art"] = "tremolo"
for i, n in enumerate(hs["notes"]):
    if float(n["t"]) >= 190.0:
        n["v"] = clamp(int(n["v"]) + int(round(2 * math.sin(i * 2.2))), 50, 127)

sub = get_track(d, "sub_bass")
for n in sub["notes"]:
    if float(n["t"]) in (0.0, 28.0, 143.5, 199.0):
        n["v"] = clamp(int(n["v"]) + 6, 60, 127)
sub["notes"].append({"t": 87.5, "d": 9.5, "p": 26, "v": 55, "art": "sustain"})
sort_track_notes(d, "sub_bass")

breath_tr = get_track(d, "breath")
breath_tr["notes"].append({"t": 100.0, "d": 0.75, "p": 62.0, "v": 18, "art": "sustain_nv"})
sort_track_notes(d, "breath")

aut = d["automation"]

def ensure_ld(owner):
    return aut.setdefault(owner, {})

def set_gain(owner, pts):
    ensure_ld(owner)["gain_db"] = beat_pts(pts)

set_gain("tune_horns", [(0,0),(35,-2.5,"exp"),(37,0,"s"),(38.5,-2.0,"exp"),(40.5,0,"s"),(42,-2.5,"exp"),(44,0,"s"),(49,-2.0,"exp"),(51,0,"s")])
set_gain("tune_voice", [(0,0),(101,-2.0,"exp"),(103,0,"s"),(104.5,-1.5,"exp"),(106.5,0,"s"),(125,-3.0,"exp"),(129,0,"s"),(132.5,-2.0,"exp"),(136,0,"s")])
set_gain("glass_cello", [(0,0),(4,-2.0,"exp"),(10,0,"s"),(87.5,-2.0,"exp"),(93,0,"s")])
set_gain("braam", [(0,0),(195.5,-2.5,"exp"),(199,1.5,"log"),(202,0)])
set_gain("impacts", [(0,0),(182.5,-2.0,"exp"),(183.5,1.0,"log"),(185,0),(195.5,-2.0,"exp"),(199,1.5,"log"),(202,0)])
set_gain("sub_bass", [(0,0),(2,1.5,"s"),(28,0,"s"),(29,1.5,"s"),(87.5,0,"s"),(88.5,1.5,"s"),(97.5,0,"s"),(143.5,1.5,"s"),(155,0,"s"),(199,1.5,"log"),(202,0)])

def append_gain(owner, pts):
    cur = ensure_ld(owner).get("gain_db", [])
    cur.extend(beat_pts(pts))
    ensure_ld(owner)["gain_db"] = cur

append_gain("trombones", [(27,-2.5,"exp"),(28,0,"s"),(195.5,-2.0,"exp"),(199,1.5,"log"),(202,0)])
append_gain("choir", [(195.5,-2.0,"exp"),(199,1.5,"log"),(202,0)])
append_gain("high_strings", [(195.5,-2.5,"exp"),(199,1.5,"log"),(202,0)])
append_gain("voice_descant", [(0,0),(143.5,-2.0,"exp"),(145.5,0,"s"),(147.5,-1.5,"exp"),(151.5,0,"s")])

d["master"]["fade_out"] = 0.6
save(score_path, d)

def fx_doc(name, character, chain, intent):
    return {"name": name, "character": character, "chain": chain, "intent": intent,
            "provenance": "Authored for Last Carriage (2026-12-18). Times come from the meter plan (136 BPM, sections in direction/direction_sheet.json); effect names and ranges from references/data/presets/fx/effects.json. No shipped chain placed verbatim.",
            "relative": True}

def update_fx(filename, name, character, chain, intent):
    p = os.path.join(P, "presets", "fx", filename)
    doc = load(p)
    doc["name"] = name
    doc["character"] = character
    doc["chain"] = chain
    doc["intent"] = intent
    doc["provenance"] = "Authored for Last Carriage (2026-12-18). Times come from the meter plan (136 BPM, sections in direction/direction_sheet.json); effect names and ranges from references/data/presets/fx/effects.json. No shipped chain placed verbatim."
    doc["relative"] = True
    save2(p, doc)

def new_fx(filename, name, character, chain, intent):
    p = os.path.join(P, "presets", "fx", filename)
    save2(p, fx_doc(name, character, chain, intent))

update_fx("lc_clock_steel.json", "lc_clock_steel", "The wheel clock: a short metallic slap echo timed to a sixteenth at 136 BPM (110 ms) so each tick throws the second axle hit back off the tunnel wall, brighter in the fight, dry and close in the dark. A faint ring modulation and a slow tape drift keep each tick from repeating the same sample, so the clock sounds like iron on a joint and not a woodblock.", [
    {"type": "delay", "time_s": 0.1103, "feedback": 0.18, "wet_db": -14.0, "end_s": 38.6, "edge_ms": 60},
    {"type": "delay", "time_s": 0.1103, "feedback": 0.1, "wet_db": -20.0, "start_s": 38.6, "end_s": 43.01, "edge_ms": 60},
    {"type": "delay", "time_s": 0.1103, "feedback": 0.22, "wet_db": -12.0, "start_s": 43.01, "edge_ms": 60},
    {"type": "ring_mod", "freq_hz": 1240.0},
    {"type": "tape_wobble", "wow_hz": 0.4, "wow_cents": 6.0, "flutter_hz": 7.0, "flutter_cents": 2.0}], ["the second hit of each tick answered off the tunnel wall; tighter in the dark so the room seems to close in; no two ticks ring the same"])

update_fx("lc_glass_dread.json", "lc_glass_dread", "The dead's glass note: a rubbed glass over a scrape, not a clean pad. Unstable pitch (a slow 18-cent wow and a fast flutter), a ring modulation at 37 Hz for a sickly beating edge, a faint air exciter for bow and finger noise, and a long dark reverse swell so the note creeps up behind the head before it sounds. No pitch glide: the written notes move it, up a semitone into the fifth and back to G#.", [
    {"type": "reverse_swell", "decay_s": 2.4, "wet_db": -10.0},
    {"type": "tape_wobble", "wow_hz": 0.35, "wow_cents": 22.0, "flutter_hz": 7.0, "flutter_cents": 8.0},
    {"type": "ring_mod", "freq_hz": 37.0},
    {"type": "air", "corner_hz": 4500.0, "drive": 2.5, "amount_db": -26.0}], ["the dead approach from behind; at the end the note resolves into the chord and then slips back: the sequel hook; scrape and instability, never a smooth halo pad"])

update_fx("lc_breath_dark.json", "lc_breath_dark", "The breathing choir in the dark: almost dry (a short 0.9 s damped reverb at -20 dB), right at the ear, plus a slow tremolo (one cycle a bar of 5/4) so the cluster breathes, and a faint ring modulation so the friction reads as string and air, not a synth pad.", [
    {"type": "reverb", "decay_s": 0.9, "predelay_ms": 3.0, "damp_hz": 2400.0, "wet_db": -20.0},
    {"type": "tremolo", "rate_hz": 0.453, "depth": 0.35},
    {"type": "ring_mod", "freq_hz": 213.0},
    {"type": "tape_wobble", "wow_hz": 0.3, "wow_cents": 12.0, "flutter_hz": 6.0, "flutter_cents": 4.0}], ["breath inside the dark carriage; raw friction, not uniform tremolo pad"])

update_fx("lc_braam_grit.json", "lc_braam_grit", "The BRAAM and the low brass: real brass with no drive. A little more body (+1.5 dB sustain) and a firmer front (+1.5 dB attack) let the blast attack and swell, a low-pass that opens over each blast (to 5.5 kHz at the breach, 6 kHz at the last stand, 5 kHz at the final hit) lets the brass bloom out of the dark, and a faint air exciter gives it rasp. No drive, never bright for its own sake.", [
    {"type": "transient", "attack_db": 1.5, "sustain_db": 1.5},
    {"type": "air", "corner_hz": 5000.0, "drive": 3.0, "amount_db": -24.0},
    {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 700.0, "f_end_hz": 5500.0, "start_s": 12.35, "end_s": 14.0, "curve": "exp"},
    {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 700.0, "f_end_hz": 6000.0, "start_s": 63.31, "end_s": 65.5, "curve": "exp"},
    {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 800.0, "f_end_hz": 5000.0, "start_s": 87.79, "end_s": 89.2, "curve": "exp"}], ["brass in a resonant room, attacking then opening as it speaks; rasp without drive"])

update_fx("lc_drums_punch.json", "lc_drums_punch", "The drum ensemble: transients sharpened and the body tucked in the fight so the 2+2+3 groups read clearly against the clock; in the last stand a slow-attack compressor lets each stroke's front through and lifts its room; a faint air exciter gives the sticks and metal their dry attack in the out section so the single hits do not read as a grid. No drive.", [
    {"type": "transient", "attack_db": 3.0, "sustain_db": -1.5, "end_s": 63.31},
    {"type": "compressor", "threshold_db": -18.0, "ratio": 3.0, "attack_ms": 25.0, "release_ms": 180.0, "makeup_db": 2.0, "start_s": 63.31, "end_s": 80.96, "edge_ms": 50},
    {"type": "air", "corner_hz": 6000.0, "drive": 2.5, "amount_db": -28.0, "start_s": 80.96, "edge_ms": 50}], ["clear groups in the fight, a wall in the last stand, dry attack in the out section, no drive"])

update_fx("lc_impact_bloom.json", "lc_impact_bloom", "The impacts: an unsharpened front and a long dark tail so each hit lands hard and then fills the stage for about two seconds. At the tunnel exit (80.96 s) a low, pitched shimmer wash rings across the seam so the huge last stand and the dry out section join as one cut, and a faint air exciter keeps the metal in the tail. The 61.54 s silence gets no wash: it is still dead silent.", [
    {"type": "transient", "attack_db": 0.0, "sustain_db": -2.0},
    {"type": "reverb", "decay_s": 2.2, "predelay_ms": 12.0, "damp_hz": 3000.0, "wet_db": -12.0},
    {"type": "air", "corner_hz": 5500.0, "drive": 2.5, "amount_db": -26.0},
    {"type": "shimmer", "room_size": 0.9, "damping": 0.6, "shift_semitones": -12.0, "feedback": 0.3, "iterations": 2, "wet_db": -14.0, "start_s": 80.96, "end_s": 83.0, "edge_ms": 60}], ["the four turning points: hard front, dark bloom; one low wash across the 1:20.8-1:21.5 seam only"])

update_fx("lc_voice_cry.json", "lc_voice_cry", "The solo voice: a short echo low in level so the cry carries over the drums in the horde without washing, a little longer and wetter at the last stand, plus a faint air exciter for vocal breath and a gentle tilt for throat presence, so the voice reads as a body and not a ROMpler patch.", [
    {"type": "delay", "time_s": 0.3309, "feedback": 0.2, "wet_db": -20.0, "start_s": 43.01, "end_s": 61.54, "edge_ms": 80},
    {"type": "delay", "time_s": 0.4412, "feedback": 0.25, "wet_db": -17.0, "start_s": 63.31, "edge_ms": 80},
    {"type": "air", "corner_hz": 5000.0, "drive": 2.0, "amount_db": -28.0},
    {"type": "tilt_eq", "tilt_db": 1.5, "pivot_hz": 1800.0}], ["the cry carries over the horde; the descant soars at the last stand; breath and throat, not a clean preset"])

new_fx("lc_sub_weight.json", "lc_sub_weight", "The sub: one clean low end. A gentle tilt (-3 dB highs against lows, pivot 200 Hz) puts the contrabass weight under 80 Hz in the chest without muddying the 200-350 Hz the mix cleaned up. No second room, no drive, no air.", [
    {"type": "tilt_eq", "tilt_db": -3.0, "pivot_hz": 200.0}], ["deep clean weight under the heartbeat, the 0:28 turn and the 1:03 entrance"])

new_fx("lc_brass_bite.json", "lc_brass_bite", "The horn call and low brass: a firmer front and a faint air exciter so each note attacks like blown air and not a key press, plus a gentle chorus thickening so the section does not snap as one block. No drive.", [
    {"type": "transient", "attack_db": 2.0, "sustain_db": 0.5},
    {"type": "air", "corner_hz": 5000.0, "drive": 2.5, "amount_db": -26.0},
    {"type": "chorus", "rate_hz": 0.9, "depth_ms": 2.5, "base_ms": 18.0, "wet_db": -16.0}], ["blown attack and rasp for the 0:15 call and the 0:28 low brass"])

new_fx("lc_strings_bite.json", "lc_strings_bite", "The high strings: a firmer front and a faint air exciter so chords have bow bite and rosin air instead of a flat pad, plus a gentle chorus so the section breathes. No drive.", [
    {"type": "transient", "attack_db": 1.5, "sustain_db": 0.5},
    {"type": "air", "corner_hz": 6000.0, "drive": 2.0, "amount_db": -28.0},
    {"type": "chorus", "rate_hz": 0.7, "depth_ms": 2.0, "base_ms": 16.0, "wet_db": -18.0}], ["bow bite and air for the held chords and the 1:14 line"])

new_fx("lc_choir_air.json", "lc_choir_air", "The choir: a faint air exciter for vocal air and a gentle chorus so the 16 voices stagger and breathe instead of snapping in as one block. No drive.", [
    {"type": "air", "corner_hz": 4500.0, "drive": 2.0, "amount_db": -28.0},
    {"type": "chorus", "rate_hz": 0.6, "depth_ms": 3.5, "base_ms": 20.0, "wet_db": -14.0}], ["staggered entrances and vocal air at the last stand"])

def edit_preset(path, fn):
    doc = load(path)
    fn(doc)
    save2(path, doc)

def set_spatial(doc, az, el, dist, why):
    doc["spatial"]["azimuth"] = float(az)
    doc["spatial"]["elevation"] = float(el)
    doc["spatial"]["distance"] = float(dist)
    doc["spatial"]["binaural_why"] = why

def sub_fn(doc):
    doc["fx"] = "lc_sub_weight"
    doc["character"] = "The one owner of everything under 80 Hz, played by real players: a recorded contrabass section holding the D pedal in the calm and the horde, with a gentle tilt for clean weight. No synth, no drive."
edit_preset(os.path.join(P, "presets", "instruments", "lc_sub.json"), sub_fn)

def brass_fn(doc):
    doc["fx"] = "lc_brass_bite"
edit_preset(os.path.join(P, "presets", "hybrids", "lc_brass.json"), brass_fn)

def strings_fn(doc):
    doc["fx"] = "lc_strings_bite"
    set_spatial(doc, -55, 10, 7.0, "the first violins seat, far left of the stage and wide; head-filtered with the orchestra")
edit_preset(os.path.join(P, "presets", "hybrids", "lc_strings.json"), strings_fn)

def breath_fn(doc):
    set_spatial(doc, -60, 10, 1.2, "the creeping cluster far left in the dark, close to the ear; head-filtered")
    for layer in doc.get("layers", []):
        if layer.get("name") == "jet":
            layer["instrument"] = "violin"
            layer["gain_db"] = -2.0
            layer["why"] = "bow friction on the cluster: raw string scrape under the flute breath"
    doc["character"] = "INVENTED: breathing in the dark. A modelled violin bow carries the creeping cluster's friction over a recorded flute played without vibrato, so the breath has string scrape and a real wooden-room body (both organic, no GM)."
edit_preset(os.path.join(P, "presets", "hybrids", "lc_breath_dark.json"), breath_fn)

def glass_fn(doc):
    doc["layers"].insert(1, {"name": "scrape", "source": "model", "instrument": "violin", "gain_db": -12.0, "hpf_hz": 2600.0, "env_mode": "attack", "attack_ms": 120.0, "vel_xfade": [20, 90], "why": "near-bridge bow scrape above the glass: the metallic friction the pad lacked (sul ponticello colour, not a second note)"})
    doc["character"] = "INVENTED: the dead. Rubbed glass over a bowed scrape: a glass harmonica sings the one note above a near-bridge violin scrape layer (sul ponticello colour, high harmonics only) and a sampled cello body: a tone, not a tune, a tritone over the home D. Never a smooth pad."
edit_preset(os.path.join(P, "presets", "hybrids", "lc_glass_dead.json"), glass_fn)

def trom_fn(doc):
    doc["fx"] = "lc_brass_bite"
edit_preset(os.path.join(P, "presets", "instruments", "lc_trombones.json"), trom_fn)

def tuba_fn(doc):
    doc["fx"] = "lc_brass_bite"
edit_preset(os.path.join(P, "presets", "instruments", "lc_tuba.json"), tuba_fn)

def solo_fn(doc):
    set_spatial(doc, 0, 6, 1.8, "the cry is close and in front in the centre, inside the carriage; head-filtered")
    doc["character"] = "One open-throat voice (bulgarian_chant style, cinematic expression) crying the survivors' call in the horde: forward, bright, cutting over drums, with a real inhale before the first note, per-note breath, and a glide between the falling notes. The Rahman voice-led hook in a western Balkan colour."
    doc["performance"] = {"portamento_ms": 200.0, "portamento_interval_ms": 32.0, "connect_gap_s": 0.2, "overshoot_cents": 52.0, "drift_cents": 14.0, "jitter_cents": 11.0}
    doc["vibrato"] = {"rate_var": 0.28, "rate_cycle_var": 0.05, "depth_var": 0.6, "phase_walk": 0.12, "amplitude_db": 3.2, "formant_pct": 0.07, "delay_s": 0.45}
edit_preset(os.path.join(P, "presets", "vocals", "lc_solo_voice.json"), solo_fn)

def choir_fn(doc):
    set_spatial(doc, 0, 22, 12.0, "the choir is above and behind the orchestra in a huge hall at the last stand; head-filtered")
    doc["fx"] = "lc_choir_air"
    doc["ensemble"]["timing_spread_ms"] = 70
    doc["ensemble"]["onset_spread_ms"] = 80
    doc["ensemble"]["cohesion"] = 0.32
    for layer in doc["ensemble"]["layers"]:
        layer["pan_width"] = 0.95
edit_preset(os.path.join(P, "presets", "vocals", "lc_choir.json"), choir_fn)

def desc_fn(doc):
    set_spatial(doc, 25, 25, 2.2, "the descant soars above the choir, closer and in front at the 1:14 peak; head-filtered")
    doc["performance"] = {"portamento_ms": 170.0, "portamento_interval_ms": 30.0, "connect_gap_s": 0.2, "overshoot_cents": 50.0, "drift_cents": 13.0, "jitter_cents": 10.0}
    doc["vibrato"] = {"rate_var": 0.26, "rate_cycle_var": 0.05, "depth_var": 0.6, "phase_walk": 0.12, "amplitude_db": 3.4, "formant_pct": 0.07, "delay_s": 0.4}
edit_preset(os.path.join(P, "presets", "vocals", "lc_solo_descant.json"), desc_fn)

sheet_path = os.path.join(P, "direction", "direction_sheet.json")
sheet = load(sheet_path)
st = sheet["spatial_staging"]
def set_st(name, az, el, dist, space="last_carriage_room"):
    st[name] = {"azimuth": float(az), "elevation": float(el), "distance": float(dist), "space": space}
set_st("high_strings", -55, 10, 7.0)
set_st("tune_voice", 0, 6, 1.8)
set_st("choir", 0, 22, 12.0)
set_st("voice_descant", 25, 25, 2.2)
set_st("breath", -60, 10, 1.2)
set_st("glass_cello", 180, 0, 1.8)
save(sheet_path, sheet)

print("applied")
