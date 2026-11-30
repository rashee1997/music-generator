#!/usr/bin/env python3
"""Write the Arctic cue's research note, presets, direction sheet, emotion arc and score.

This is the project's own composition script: it holds this piece's decisions (keys, bars, notes), not engine logic.
Run from the repository root: python projects/arctic_aurora/scripts/write_project.py
"""
import json
import os

P = 'projects/arctic_aurora'


def w(path, data):
    with open(os.path.join(P, path), 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')


# ---------------- research note ----------------
rp = os.path.join(P, 'reports', 'research_arctic_aurora_orchestral_cue.md')
s = open(rp, encoding='utf-8').read().rstrip()
s += """

## Web research

- **NOAA SWPC, Aurora Tutorial** (https://www.swpc.noaa.gov/content/aurora-tutorial): the aurora is light from
  solar-wind electrons colliding with upper-atmosphere atoms and molecules along the magnetic field. Brighter, faster
  aurora follows a faster solar wind and a southward interplanetary field.
- **NASA Science, Auroras** (https://science.nasa.gov/sun/auroras): colour is the gas and the altitude - oxygen green
  roughly 100-200 km, oxygen red above 200 km, nitrogen blue and pink at 100-200 km.
- **Astronomy, "Do the northern lights make a sound?"** (https://www.astronomy.com/science/do-northern-lights-make-sound):
  auroral sound is disputed; Laine and colleagues triangulated crackles at about 70 m above ground and attribute them
  to corona discharge, simultaneous with the lights rather than radiated by them. A literal "aurora sound" is therefore
  not available to copy; a shimmer is an interpretation, not a recording.
- **Capelli et al. 2016, Cold Regions Science and Technology** (https://www.sciencedirect.com/science/article/pii/S0165232X16000215):
  acoustic attenuation in snow measured at 0.3-1.6 dB/cm over 10-35 kHz, rising with frequency; wave speed 300-950 m/s
  depending on density. Snow eats the top end over distance, which is why a snowfield reads as muffled, not bright.

## Decisions taken from this research

1. **No literal aurora sound.** The shimmer is a modelled glass instrument (`synth:ice_glass`), panned wide and high;
   the piece does not claim the lights made it. The direction sheet says so.
2. **Distance is darker, not quieter only.** The room's `hf_decay` and the distance air-damping are raised so far
   sources lose their top end, the snowfield's measured absorption rather than a volume fade.
3. **Colour is altitude.** The high glass line sits above the strings, and the cello is the ground, so the register
   split follows the physics the note cites.
4. **A disputed sound is not a sound effect.** No crackle SFX was added: the brief asked for music, and a corona
   discharge would be a claim the research does not support as audible at the listener.
5. **Meter follows the subject.** Still air is 6/8 (breath), the aurora is 5/4 (a limp that will not settle), the
   return is 4/4 (square again). 4/4 is a decision at the end, not the default.
"""
open(rp, 'w', encoding='utf-8').write(s + '\n')

# ---------------- instrument presets (new, project level) ----------------
w('presets/instruments/ice_glass.json', {
    "kind": "instrument", "name": "ice_glass", "engine": "modal/1",
    "description": "A modelled glass shimmer: friction on free-plate modes, wide and far, with the top mode kept quiet.",
    "character": "light on ice rather than a bell: a rubbed glass edge that blooms slowly and leaves a long, dark tail.",
    "range": [72, 96], "sustain": True,
    "excitation": {"kind": "friction", "beta": 1.3, "speed": 1.0, "amp_exp": 1.0, "slip_hz": 0.0, "slip_depth": 0.0},
    "modes": {"ratios": [1.0, 2.71, 5.15, 8.34], "t60": 3.6, "damp_exp": 0.6, "gain_exp": 1.8, "strike_spread": 0.08},
    "body": {"f1": 220.0, "ratios": [1.0, 1.94], "t60": 0.6, "damp_exp": 0.6},
    "noise": {"color": "pink", "band": [3000.0, 14000.0], "level_db": -32.0, "tau": 0.08},
    "velocity": {"attack_shorten": 0.2, "level_exp": 1.1},
    "sources": [
        "Adrien 1991, modal synthesis of plates and shells.",
        "Chladni free circular plate ratios 1 : 2.71 : 5.15 : 8.34.",
        "Capelli et al. 2016: snow attenuates 10-35 kHz by 0.3-1.6 dB/cm, so the top is kept quiet by gain_exp 1.8."
    ],
    "articulation": {"gate": 1.05, "attack_ms": 90, "release_ms": 50},
    "spatial": {"azimuth": -38.0, "elevation": 14.0, "distance": 3.4, "space": "aurora_over_white_room"},
    "reverb": 0.52, "gain_db": -8.0
})
w('presets/instruments/snow_handpan.json', {
    "kind": "instrument", "name": "snow_handpan", "engine": "modal/1",
    "description": "A modelled handpan with a longer, softer strike: the pulse under the aurora, doubled by the cello.",
    "character": "a cold steel tongue drum hit with a gloved hand: round, slightly muffled, ringing longer than it should.",
    "range": [50, 76], "sustain": False,
    "excitation": {"kind": "impact", "tau": 0.007},
    "modes": {"ratios": [1.0, 2.0, 3.0, 4.78, 6.31], "t60": 3.0, "damp_exp": 0.72, "gain_exp": 1.25, "strike_spread": 0.3},
    "body": {"f1": 98.0, "ratios": [1.0, 1.72], "t60": 0.5, "damp_exp": 0.8},
    "noise": {"color": "pink", "band": [900.0, 7000.0], "level_db": -36.0, "tau": 0.035},
    "velocity": {"attack_shorten": 0.45, "level_exp": 1.4},
    "sources": [
        "Rossing 2001/2004: handpan note-fields tuned 1:2:3 over a Helmholtz body.",
        "Sonores Acoustics 2024: measured partials near 1:2:3 and the Gu cavity coupling."
    ],
    "spatial": {"azimuth": 26.0, "elevation": 2.0, "distance": 2.2, "space": "aurora_over_white_room"},
    "reverb": 0.4, "gain_db": -9.0
})

# ---------------- space / mix / gate character ----------------
sp = json.load(open(os.path.join(P, 'presets/spaces/aurora_over_white_room.json')))
sp['character'] = ("A wide, cold airfield under open sky: a long dark tail (3.2 s) with the high end dying faster than "
                   "the low, because snow absorbs 10-35 kHz by 0.3-1.6 dB/cm (Capelli et al. 2016); far sources lose "
                   "their top before they lose their level.")
sp['room'].update({"rt60": 3.2, "pre_delay_ms": 38.0, "hf_decay": 0.72, "early_level": 0.34})
w('presets/spaces/aurora_over_white_room.json', sp)

mx = json.load(open(os.path.join(P, 'presets/mix/aurora_over_white_mix.json')))
mx['character'] = ("A 30-second orchestral landscape at 60 bpm: one high glass shimmer, a handpan pulse, low strings and "
                   "a humming choir. The mix keeps the sub for the cello, leaves 2-6 kHz to the glass, and lets the "
                   "room do the distance instead of brightening the far parts.")
mx['note'] = "only what differs from references/data/mix_defaults.json"
w('presets/mix/aurora_over_white_mix.json', mx)

g = json.load(open(os.path.join(P, 'presets/gate/aurora_over_white.json')))
g['character'] = ("An orchestral, cinematic landscape with long tails, a slow pulse and no drums: judged as `orchestral`, "
                  "with the loop, groove and dance rows not the subject of this piece.")
w('presets/gate/aurora_over_white.json', g)

# ---------------- direction sheet ----------------
d = json.load(open(os.path.join(P, 'direction/direction_sheet.json')))
d.update({
    "project": "Freebuff demo cue",
    "medium": "album / standalone cue",
    "brief": ("\"a 30 sec music real snowy arctic norther light orchestra with new instruments, and creative direction\" "
              "- the user's words, verbatim"),
    "audience": "a listener on headphones with no picture: the cue has to place them in the snow in ten seconds",
    "purpose": "make the cold audible: thin air, a light that moves, and a ground that absorbs the top end",
    "point_of_view": "standing alone on a snowfield, looking up; no narrator, no hero, no percussion of travel",
    "job": ["place the listener in open snow before the first bar ends",
            "let the aurora arrive as a change of register and meter, not as a louder chord",
            "end on the same cell, quieter, so the piece is a circle rather than a build"],
    "story": ("Still air and a low drone; a glass shimmer opens above it in 6/8; at twelve seconds the meter limps into "
              "5/4 and the aurora is overhead; at twenty-two the pulse squares to 4/4 and the first cell returns, "
              "augmented, thinning to one note."),
    "duration_s": 30.0, "in_point_s": 0.0, "out_point_s": 30.0,
    "feel": ["cold", "luminous", "slow-breathing", "wide", "unsentimental"],
    "sections": [
        {"name": "Still Air", "start_s": 0.0, "end_s": 12.0, "energy": 0.22, "role": "place",
         "action": "nothing moves; the snow holds the light",
         "music": "low cello and contrabass drone, a hummed choir, one glass note at a time in 6/8"},
        {"name": "Aurora", "start_s": 12.0, "end_s": 22.0, "energy": 0.72, "role": "peak",
         "action": "the light arrives overhead and will not settle",
         "music": "meter limps into 5/4; handpan pulse, rising violin line, glass answers; choir opens"},
        {"name": "White Return", "start_s": 22.0, "end_s": 30.0, "energy": 0.34, "role": "resolve",
         "action": "the light withdraws; the snow is the same as at the start",
         "music": "4/4 returns; the first cell augmented and inverted, strings thin to a single D, one glass note left"}
    ],
    "motifs": [{"name": "aurora cell", "first_at_s": 2.0,
                "shape": "D5 F#5 A5 G#5 - tonic, third, fifth, raised fourth: a major arpeggio with one lydian splinter",
                "returns": "transposed up a fourth and sequenced in the 5/4, then inverted and augmented in the return"}],
    "instruments": ["ice", "pan", "low", "strings", "lead", "choir", "harp", "timpani"],
    "avoid_sounds": ["trailer braams", "four-on-the-floor kick", "a piercing sine lead", "birdsong", "wind sfx"],
    "pulse": "a slow 6/8 breath, a 5/4 limp under the aurora, then square 4/4 for the return",
    "tempo_bpm": [60, 60],
    "key": "D", "mode": "lydian", "energy": 0.5,
    "hits_at": [12.0, 22.0],
    "hits": [
        {"t": 12.0, "kind": "musical", "sync": "soft",
         "sound": "the meter changes and the low strings move from D to G; the first glass note of the aurora",
         "why": "the light arriving is a change of bar, not a crash: the hit is the floor moving"},
        {"t": 22.0, "kind": "musical", "sync": "soft",
         "sound": "the 5/4 squares to 4/4 and the cell returns on D, augmented",
         "why": "the return has to be felt as relief in the body before it is heard as a theme"}
    ],
    "mix_intent": {"hero": "lead", "support": ["low", "strings", "pan", "choir", "harp", "ice", "timpani"],
                   "sits_under": [], "must_hear": ["the glass shimmer by 2 s", "the meter change at 12 s",
                                                    "the single D at the end"],
                   "leave_free_hz": [[2000, 6000]]},
    "delivery": {"format": "wav", "sample_rate": 48000, "bit_depth": 24, "stage": "web",
                 "output_targets": ["stereo"]},
    "references": ["northern-lights photography: green low, red high, no horizon line",
                   "a snowfield's acoustic: muffled top end, long dark tail",
                   "Scandinavian orchestral writing at slow tempo, without a film-trailer build"],
    "focus": "melody",
    "intent": {"emotions": ["wonder", "calm"], "registers": ["cinematic", "orchestral"],
               "scenes": ["establish", "reveal"], "tensions": [], "avoid": ["tense"]},
    "gate_reason": ("`aurora_over_white` is this project's own profile, cloned from `orchestral`: the piece is judged on "
                    "an orchestral landscape's rows, and its slow pulse and long tails are the subject, not a fault."),
    "notes": ("The glass is an interpretation of the light, not a recording of it: auroral sound is disputed (Laine's "
              "crackles at ~70 m are corona discharge). No wind SFX was added; the brief asked for music."),
    "meter": {"plan": "6/8 Still Air (bars 1-4), 5/4 Aurora (bars 5-6), 4/4 White Return (bars 7-8)",
              "why": ("6/8 is breath; the aurora is a 5/4 limp that will not settle; the return is square 4/4 because the "
                      "snow is still, not because 4/4 is the default")},
    "harmony_plan": [
        {"section": "Still Air", "root": "D", "key": "D lydian", "move": "Dmaj7#11 held; no cadence, the #4 (G#) is the light"},
        {"section": "Aurora", "root": "G", "key": "D lydian", "move": "Gmaj7#11 -> Bm9: a step up and a relative minor, no dominant"},
        {"section": "White Return", "root": "D", "key": "D lydian", "move": "Dmaj9, open; ends on D with the third, no cadence"}
    ],
    "spatial_staging": {
        "ice": {"azimuth": -38.0, "elevation": 14.0, "distance": 3.4, "space": "aurora_over_white_room"},
        "pan": {"azimuth": 26.0, "elevation": 2.0, "distance": 2.2, "space": "aurora_over_white_room"},
        "low": {"azimuth": 0.0, "elevation": -6.0, "distance": 1.6, "space": "aurora_over_white_room"},
        "strings": {"azimuth": -12.0, "elevation": 4.0, "distance": 2.6, "space": "aurora_over_white_room"},
        "lead": {"azimuth": 8.0, "elevation": 8.0, "distance": 2.0, "space": "aurora_over_white_room"},
        "choir": {"azimuth": 34.0, "elevation": 10.0, "distance": 3.2, "space": "aurora_over_white_room"},
        "harp": {"azimuth": -24.0, "elevation": 6.0, "distance": 2.8, "space": "aurora_over_white_room"},
        "timpani": {"azimuth": 0.0, "elevation": -8.0, "distance": 2.2, "space": "aurora_over_white_room"}
    },
    "immersive": {"enabled": False, "why": "a two-channel cue; the space is a still field, not a moving camera",
                  "engine": "hoa_bus", "anchors": [], "movers": [], "height": {}, "room_changes": [],
                  "must_hear": [], "deliverables": ["stereo"],
                  "notes": "stereo only: the brief asked for a cue, not an immersive delivery"},
})
d['expression'] = {
    "sonic_picture": ("The first ten seconds are a low D under a hummed choir with one glass note above it; the middle "
                      "is the same field with a handpan pulse and a violin climbing, the glass answering higher each "
                      "time; the last note is a single D in the cello with one glass harmonic left hanging in the room."),
    "performer": ("The cellist bows long and evenly, changing bow only at the section turns. The violinist plays the "
                  "rising line without vibrato until the top note, then lets it bloom. The handpan player strikes with "
                  "a gloved hand, softer on the off-beats. The choir hums with closed mouths and breathes together."),
    "producer_moves": ["keep the glass wide and far, never centred",
                       "let the 5/4 arrive as a floor change, not a riser",
                       "ride the room's high end down as the light leaves"],
    "anti_generic": "No trailer braam, no four-on-the-floor, no wind SFX, no Shepard riser: the drama is a meter change.",
    "cues": [
        {"section": "Still Air", "arousal": "low", "mode_register": "D lydian, low strings and high glass",
         "tempo_trend": "steady 60", "dynamics": "pp to p", "articulation": "arco, sustained, rubbed glass",
         "timbre": "dark low end, thin high shimmer"},
        {"section": "Aurora", "arousal": "mid-high", "mode_register": "D lydian, mid strings and violin",
         "tempo_trend": "same pulse, 5/4", "dynamics": "mp to mf", "articulation": "legato, struck handpan",
         "timbre": "wide, bright but not piercing"},
        {"section": "White Return", "arousal": "low", "mode_register": "D lydian, low cello",
         "tempo_trend": "steady, 4/4", "dynamics": "p to pp", "articulation": "arco, one glass note",
         "timbre": "dark, close, snow-muffled"}
    ],
    "theme": {"contour": "D-F#-A-G#: up a third, up a third, then a half-step down from the fifth to the raised fourth",
              "interval_character": "two rising thirds and one semitone; the semitone is the only tension in the cell",
              "rhythm_cell": "three even notes then a longer one, always starting off the beat",
              "variation_plan": "statement in 6/8; sequence up a fourth in 5/4 with the semitone delayed; inversion and augmentation in 4/4, ending on D",
              "why_memorable": "the cell is a major arpeggio with one lydian note; the splinter is what stays, and the return inverts it"}
}
d['idiom'] = {
    "tradition": "northern European orchestral landscape writing",
    "why": "the brief is a place, not a culture: the piece borrows the slow, static orchestral bed of Nordic film music without quoting a folk tune",
    "conventions": ["sustained string bed with slow harmonic motion", "high harmonics as light, not melody",
                    "no percussion except a single timpani at a turn"],
    "avoid_conventions": ["a Sámi joik melody (not this piece's to use)", "Hollywood braams and risers",
                          "a four-on-the-floor pulse under the aurora"],
    "sources": ["reports/research_arctic_aurora_orchestral_cue.md", "orchestral-writing"],
    "cues": {"mode": "lydian", "tempo": "60", "articulation": "arco and rubbed glass", "density": "sparse",
             "ornamentation": "none; the glass is the only colour"}
}
d['instrumentation'] = {
    "why": "a low string floor, one high modelled glass for the light, a modelled handpan for the pulse, and a choir for air",
    "parts": [
        {"part": "low", "preset": "cello", "family": "bowed", "role": "bass", "why": "the ground; D2 and A2 under everything"},
        {"part": "strings", "preset": "string_ensemble", "family": "bowed", "role": "pad", "why": "the still air; no melody, just the field"},
        {"part": "lead", "preset": "violin", "family": "bowed", "role": "melody", "why": "the only human line; it carries the cell in the aurora"},
        {"part": "choir", "preset": "vocal_hum", "family": "voice", "role": "pad", "why": "breath in the cold; a hum, not words"},
        {"part": "ice", "preset": "synth:ice_glass", "family": "synth", "role": "texture", "why": "the light: no bank has a glass harmonica, and a recording would claim a sound the aurora may not make"},
        {"part": "pan", "preset": "synth:snow_handpan", "family": "synth", "role": "arp", "why": "the pulse in 5/4: a handpan has no GM program, and its 1:2:3 tuning is measured"},
        {"part": "harp", "preset": "harp", "family": "plucked", "role": "arp", "why": "two or three notes of ice at the return"},
        {"part": "timpani", "preset": "timpani", "family": "struck_membrane", "role": "drum", "why": "one low hit at each meter change, nothing else"}
    ],
    "vocabulary": ["arco", "sul tasto", "harmonics", "hum", "struck", "rubbed"]
}
d['acoustics'] = {
    "why": "a wide open field with a long, dark tail: distance must remove the top end, as snow does",
    "space": "aurora_over_white_room",
    "room": {"geometry": "open snowfield, no walls", "rt60_s": 3.2, "materials": ["snow", "ice", "cold air"]},
    "sources": ["Capelli et al. 2016 (snow attenuation 0.3-1.6 dB/cm, 10-35 kHz)",
                "reports/research_arctic_aurora_orchestral_cue.md"],
    "measurements": []
}
d['predicted_gate_conflicts'] = []
w('direction/direction_sheet.json', d)

# ---------------- emotion arc ----------------
arc = json.load(open(os.path.join(P, 'presets/gate/chem/emotion_arc.json')))
arc['character'] = ("Still Air is calm and mysterious, the aurora is wonder and dreamy, the return is hopeful and tender: "
                    "the arc is a widening and a settling, not a build and a drop.")
arc['brief'] = "a 30 sec music real snowy arctic norther light orchestra with new instruments, and creative direction"
arc['research'] = ["reports/research_arctic_aurora_orchestral_cue.md"]
arc['sections'] = [
    {"section": "Still Air", "emotions": ["calm", "mysterious"],
     "why": "the brief's 'snowy arctic' before anything happens: the field is still and the light has not arrived"},
    {"section": "Aurora", "emotions": ["wonder", "dreamy"],
     "why": "the 'northern light' is overhead; wonder is the brief's own subject, dreamy keeps it from becoming epic"},
    {"section": "White Return", "emotions": ["hopeful", "tender"],
     "why": "the return is the same snow, and the brief asks for a real place rather than a threat"}
]
w('presets/gate/chem/emotion_arc.json', arc)

# ---------------- score ----------------
score = {
    "title": "Aurora Over White", "bpm": 60.0, "ts": [6, 8],
    "meter_plan": [{"at_beat": 0, "num": 6, "den": 8},
                   {"at_beat": 12, "num": 5, "den": 4},
                   {"at_beat": 22, "num": 4, "den": 4}],
    "key": "D", "mode": "lydian",
    "space": "aurora_over_white_room", "mix_preset": "aurora_over_white_mix",
    "piece_type": "aurora_over_white", "focus": "melody", "foreground": ["lead"],
    "intent": {"emotions": ["wonder", "calm"], "registers": ["cinematic", "orchestral"],
               "scenes": ["establish", "reveal"], "tensions": [], "avoid": ["tense"]},
    "dynamics": [[0.0, 0.32], [8.0, 0.42], [12.0, 0.66], [18.0, 0.8], [22.0, 0.5], [26.0, 0.36], [30.0, 0.26]],
    "plan": {"sections": [
        {"name": "Still Air", "start_bar": 1, "end_bar": 4, "start_s": 0.0, "end_s": 12.0, "energy": 0.22, "dyn": 0.32},
        {"name": "Aurora", "start_bar": 5, "end_bar": 6, "start_s": 12.0, "end_s": 22.0, "energy": 0.72, "dyn": 0.8},
        {"name": "White Return", "start_bar": 7, "end_bar": 8, "start_s": 22.0, "end_s": 30.0, "energy": 0.34, "dyn": 0.38}
    ]},
    "master": {"lufs": -16.0, "true_peak": -1.5, "tone": "warm"},
    "tracks": [
        {"name": "ice", "instrument": "synth:ice_glass", "role": "texture", "gain_db": -8.0,
         "notes": [{"t": 0, "d": 3.5, "p": 86, "v": 46}, {"t": 3, "d": 3.2, "p": 81, "v": 42},
                   {"t": 6, "d": 3.5, "p": 90, "v": 48}, {"t": 9, "d": 3.2, "p": 92, "v": 40},
                   {"t": 12, "d": 5.0, "p": 86, "v": 56}, {"t": 16, "d": 4.0, "p": 93, "v": 50},
                   {"t": 18, "d": 5.0, "p": 90, "v": 55}, {"t": 22, "d": 5.0, "p": 86, "v": 50},
                   {"t": 26, "d": 5.0, "p": 81, "v": 44}, {"t": 28, "d": 2, "p": 86, "v": 36}]},
        {"name": "pan", "instrument": "synth:snow_handpan", "role": "arp", "gain_db": -9.0,
         "notes": [{"t": 12, "d": 1.2, "p": 62, "v": 72}, {"t": 13.5, "d": 1.0, "p": 69, "v": 56},
                   {"t": 15, "d": 1.4, "p": 74, "v": 64}, {"t": 17, "d": 1.2, "p": 66, "v": 70},
                   {"t": 18.5, "d": 1.0, "p": 69, "v": 54}, {"t": 20, "d": 1.4, "p": 74, "v": 62},
                   {"t": 22, "d": 1.2, "p": 62, "v": 56}]},
        {"name": "low", "instrument": "cello", "role": "bass", "gain_db": -5.0,
         "notes": [{"t": 0, "d": 6.7, "p": 38, "v": 58}, {"t": 6, "d": 6.7, "p": 45, "v": 54},
                   {"t": 12, "d": 5.7, "p": 43, "v": 68}, {"t": 17, "d": 5.7, "p": 47, "v": 62},
                   {"t": 22, "d": 8.2, "p": 38, "v": 56}, {"t": 28, "d": 2, "p": 50, "v": 42}]},
        {"name": "strings", "instrument": "string_ensemble", "role": "pad", "gain_db": -10.0,
         "notes": [{"t": 0, "d": 12, "p": 50, "v": 40}, {"t": 0, "d": 12, "p": 57, "v": 38},
                   {"t": 0, "d": 12, "p": 62, "v": 35}, {"t": 12, "d": 5, "p": 55, "v": 56},
                   {"t": 12, "d": 5, "p": 59, "v": 50}, {"t": 12, "d": 5, "p": 66, "v": 48},
                   {"t": 17, "d": 5, "p": 59, "v": 58}, {"t": 17, "d": 5, "p": 62, "v": 54},
                   {"t": 17, "d": 5, "p": 69, "v": 50}, {"t": 22, "d": 6, "p": 50, "v": 48},
                   {"t": 22, "d": 6, "p": 57, "v": 46}, {"t": 22, "d": 6, "p": 62, "v": 44},
                   {"t": 22, "d": 6, "p": 66, "v": 40}, {"t": 28, "d": 2, "p": 50, "v": 38},
                   {"t": 28, "d": 2, "p": 57, "v": 36}]},
        {"name": "lead", "instrument": "violin", "role": "melody", "gain_db": -3.0,
         "notes": [{"t": 2, "d": 1, "p": 74, "v": 62}, {"t": 3, "d": 1, "p": 78, "v": 64},
                   {"t": 4, "d": 1.5, "p": 81, "v": 68}, {"t": 5.5, "d": 1.5, "p": 80, "v": 60},
                   {"t": 12, "d": 2, "p": 79, "v": 72}, {"t": 14, "d": 2, "p": 83, "v": 76},
                   {"t": 16, "d": 2, "p": 86, "v": 82}, {"t": 18, "d": 2, "p": 85, "v": 78},
                   {"t": 20, "d": 2, "p": 81, "v": 70}, {"t": 22, "d": 2, "p": 74, "v": 58},
                   {"t": 24, "d": 2, "p": 71, "v": 54}, {"t": 26, "d": 2, "p": 69, "v": 50},
                   {"t": 28, "d": 2, "p": 74, "v": 46}]},
        {"name": "choir", "instrument": "vocal_hum", "role": "pad", "gain_db": -12.0,
         "notes": [{"t": 0, "d": 12, "p": 62, "v": 40}, {"t": 0, "d": 12, "p": 69, "v": 40},
                   {"t": 12, "d": 5, "p": 66, "v": 92}, {"t": 12, "d": 5, "p": 71, "v": 74},
                   {"t": 17, "d": 5, "p": 71, "v": 60}, {"t": 17, "d": 5, "p": 74, "v": 54},
                   {"t": 22, "d": 8, "p": 62, "v": 48}, {"t": 22, "d": 8, "p": 69, "v": 48}]},
        {"name": "harp", "instrument": "harp", "role": "arp", "gain_db": -12.0,
         "notes": [{"t": 23, "d": 1, "p": 86, "v": 40}, {"t": 25, "d": 1, "p": 90, "v": 36},
                   {"t": 27, "d": 1, "p": 93, "v": 32}]},
        {"name": "timpani", "instrument": "timpani", "role": "drum", "gain_db": -6.0,
         "notes": [{"t": 12, "d": 2, "p": 38, "v": 68}, {"t": 22, "d": 2, "p": 38, "v": 58}]}
    ]
}
w('scores/main_score.json', score)

# ---------------- STATUS ----------------
st = open(os.path.join(P, 'STATUS.md'), encoding='utf-8').read()
for a, b in (('- [ ] 2. Research', '- [x] 2. Research'), ('- [ ] 3. Direction sheet', '- [x] 3. Direction sheet'),
             ('- [ ] 4. Presets', '- [x] 4. Presets'), ('- [ ] 5. Score', '- [x] 5. Score')):
    st = st.replace(a, b)
st += """
## Decisions
- 30 s, 60 bpm, D lydian. Meter: 6/8 (0-12 s, bars 1-4) -> 5/4 (12-22 s, bars 5-6) -> 4/4 (22-30 s, bars 7-8).
  The 4/4 is a return, not a default; the 5/4 is the aurora's limp.
- Palette: modelled `synth:ice_glass` (the light) and `synth:snow_handpan` (the pulse), both project presets derived
  from measured plate and handpan physics; real strings, cello, harp, timpani and a hummed choir around them.
- Motif: D-F#-A-G# ("aurora cell"), stated in 6/8, sequenced up a fourth in 5/4, inverted and augmented in 4/4.
- Research: reports/research_arctic_aurora_orchestral_cue.md (NOAA/NASA, auroral sound dispute, snow attenuation).
"""
open(os.path.join(P, 'STATUS.md'), 'w', encoding='utf-8').write(st)
print('project written')
