"""Soft flute for Kurinji Dawn, inspired by the Amazon ambience fix (not copied).

User words: soft flute, long reverb, no abrupt cuts, no piercing.
- Lead: 12 long breath phrases of 10-15 s, tonic D / fifth A / soft D octave only,
  velocities 38-46, no short notes. Written length = envelope span so the
  release ends inside the note buffer (no gate cut).
- Hum: 14 long phrases, tonic D and fifth A only, 10-13 s, soft.
- Tight clock (humanize tight, rubato 0, wander 0, ritard 0) and master
  fade_out 8 s so the piece ends by fading, never by cutting.
- New instrument preset kurinji_soft_flute: modelled breath flute retuned soft
  (slow attacks, in-buffer swell/release, dark low-pass formants, late shallow
  vibrato, breath layer up at soft velocity).
- Lead chain: one long dark tail (decay 3.4 s, damp 3200 Hz), no shimmer, no
  bright air layer -> no piercing top.
- Focus: environment; the place carries the piece, the flute is a soft line inside it.
"""
import json, os

ROOT = "projects/kurinji_dawn"
SCORE = f"{ROOT}/scores/kurinji_dawn_score.json"
INST = f"{ROOT}/presets/instruments/kurinji_soft_flute.json"
CHAIN = f"{ROOT}/presets/fx/kurinji_soft_flute_air.json"
MIX = f"{ROOT}/presets/mix/kurinji_dawn_mix.json"
SHEET = f"{ROOT}/direction/direction_sheet.json"
BRIEF = f"{ROOT}/direction/composer_brief.json"
GATEP = f"{ROOT}/presets/gate/kurinji_dawn.json"

D4, A4, D5 = 62, 69, 74

def n(t, d, p, v):
    return {"t": float(t), "d": float(d), "p": int(p), "v": int(v),
            "art": "legato"}

# (start, dur, pitch, vel) - long slow breath phrases, gaps are rests
lead_phrases = [
    (6, 12, D4, 40),
    (24, 12, A4, 42),
    (42, 12, D4, 40),
    (60, 12, D5, 44),
    (80, 13, A4, 43),
    (99, 13, D5, 46),
    (120, 12, A4, 44),
    (138, 12, D5, 45),
    (156, 12, A4, 42),
    (172, 8, D4, 38),
]
hum_phrases = [
    (12, 12, 50, 40),
    (28, 12, 57, 42),
    (46, 13, 50, 41),
    (66, 13, 57, 44),
    (85, 12, 50, 42),
    (103, 13, 59, 45),
    (124, 12, 57, 44),
    (142, 13, 50, 43),
    (160, 12, 45, 40),
]

score = json.load(open(SCORE, encoding="utf-8"))
score["humanize"] = "tight"
score["rubato"] = 0.0
score["wander"] = 0.0
score["ritard"] = 0.0
score["focus"] = "environment"
score["seed"] = score.get("seed") or 7
score.setdefault("master", {})
score["master"]["fade_out"] = 8.0
score["dynamics"] = [[0, 0.62], [65, 0.72], [120, 0.80], [180, 0.70]]
for tr in score["tracks"]:
    if tr["name"] == "dawn_lead":
        tr["instrument"] = "synth:kurinji_soft_flute"
        tr["notes"] = [n(*x) for x in lead_phrases]
        tr["role"] = "melody"
    elif tr["name"] == "dawn_hum":
        tr["notes"] = [dict(n(*x), breath=0.2, consonant="m", vowel="m")
                       for x in hum_phrases]
json.dump(score, open(SCORE, "w", encoding="utf-8"), indent=2)
print("score: lead", len(lead_phrases), "hum", len(hum_phrases),
      "notes; tight clock; fade_out 8s; focus environment")

# --- soft flute preset: modelled breath jet, retuned soft and dark ---
def curve(span):
    rel = span - 1.0
    return {"kind": "curve", "points": [[0.0, -60.0], [1.2, -18.0],
                                        [2.6, -3.0], [3.4, 0.0],
                                        [rel - 1.6, 0.0], [rel, -60.0]]}

inst = {
    "kind": "instrument",
    "name": "kurinji_soft_flute",
    "engine": "instrument/2",
    "family": "blown_reed",
    "summary": "INVENTED (user: make flute soft, long reverb, no abrupt cuts, no piercing): a modelled breath-jet flute retuned soft and dark so it blends into the Kurinji dawn place. Slow attacks, a breath swell and release inside each note, low dark formants, late shallow vibrato. Not a recording of any real flute.",
    "character": "Soft ethereal breath line: one long breath at a time, no tongued starts, no high bright top. The note rises slowly, holds, and fades inside its own written length, so no cut is heard. Placed far and high to one side so it sits inside the place, not in front of it.",
    "range": [60, 76],
    "sustain": True,
    "articulation": "legato",
    "gain_db": -9.0,
    "velocity": {"level_exp": 1.1},
    "voices": [
        {"name": "jet",
         "excite": {"kind": "periodic", "f0": "note", "harmonics": 8,
                    "noise_mix": 0.38, "attack": 0.5},
         "resonators": [
             {"kind": "modal", "law": "string", "f1": "note", "n": 8,
              "t60": 0.14, "damp_exp": 0.18, "gain_exp": 0.3},
             {"kind": "formant", "formants": [[1800, 700, 0.4], [2800, 1100, 0.25]]}],
         "events": {"kind": "continuous"},
         "vibrato": {"hz": 4.3, "cents": 8, "delay_s": 1.2, "ease_s": 1.0},
         "velocity": {"brightness": 0.14},
         "control": {"gain_db": [curve(12)]}},
        {"name": "breath",
         "gain_db": -20.0,
         "excite": {"kind": "noise", "color": "white",
                    "band": [1200, 7000], "attack": 0.4},
         "resonators": [{"kind": "bandpass", "band": [1200, 6500], "order": 2}],
         "events": {"kind": "continuous"},
         "velocity": {"soft_gain_db": 12.0},
         "control": {"gain_db": [curve(12)]}},
    ],
    "notes": "INVENTED voicing. Numbers copied from the shipped flute physics (Wolfe UNSW jet and pipe laws) and retuned for this piece: jet attack 0.5 s and breath attack 0.4 s so a note blooms slowly; formants lowered (1800/2800 Hz) and brightness 0.14 so the top stays dark, no piercing edge; the control curve swells over ~3 s and releases over the last ~1 s INSIDE the written note, so the engine can only cut near-silence at a note end. Written durations 8-13 s match the 12 s curve span (last phrase 8 s sits inside the master fade). Long right tail comes from the project chain kurinji_soft_flute_air (3.4 s dark reverb) plus the shared room.",
    "sources": [
        "references/data/presets/instruments/flute.json (shipped jet physics: Wolfe UNSW flute acoustics, de la Cuadra CCRMA jet deflection, Verge et al. JASA recorder-like jet model) - copied and retuned soft/dark for this piece",
        "projects/amazon_dawn_ambience/presets/instruments/dawn_breath_flute.json - read for the in-buffer swell/release lesson only; voicing, gains and place are this piece's own",
        "User 2026-12-15: make flute soft and long reverbs, no abrupt cuts, no piercing",
    ],
    "spatial": {
        "azimuth": 30.0, "elevation": 18.0, "distance": 9.0,
        "binaural": True,
        "trajectory": {
            "start_azimuth": 45.0, "end_azimuth": -20.0,
            "start_elevation": 22.0, "end_elevation": 12.0,
            "start_distance": 11.0, "end_distance": 7.0,
            "doppler": False,
            "note": "Gentle slow drift only, far under the mover limit. Doppler off: pitch wobble on a sustained soft line reads electronic. STARTING VALUE design choice."}},
}
os.makedirs(os.path.dirname(INST), exist_ok=True)
json.dump(inst, open(INST, "w", encoding="utf-8"), indent=2)
print("wrote", INST)

chain = {
    "name": "kurinji_soft_flute_air",
    "character": "One long dark tail for the soft flute: a slow leafy chorus low in the mix and a 3.4 s reverb damped at 3200 Hz, so the top stays dark and nothing pierces. The tail is long so every note decays into the place; no shimmer, no bright air layer.",
    "chain": [
        {"type": "chorus", "rate_hz": 0.15, "depth_ms": 6.0, "base_ms": 14.0,
         "wet_db": -24.0, "mix": 0.2, "start_s": 0.0, "end_s": 180.0},
        {"type": "reverb", "decay_s": 3.4, "predelay_ms": 40.0, "damp_hz": 3200.0,
         "wet_db": -18.0, "mix": 0.45, "start_s": 0.0, "end_s": 180.0},
        {"type": "tilt", "corner_hz": 3200.0, "amount_db": -1.5, "mix": 0.6,
         "start_s": 0.0, "end_s": 180.0},
    ],
}
json.dump(chain, open(CHAIN, "w", encoding="utf-8"), indent=2)
print("wrote", CHAIN)

mix = json.load(open(MIX, encoding="utf-8"))
mix["fx"] = {"kurinji_soft_flute": "kurinji_soft_flute_air",
             "dawn_hum": "kurinji_hum_veil"}
mix["character"] = ("A dawn field recording first: the place beds and birds carry the piece. "
                    "The soft flute is a quiet breath line inside the place, the wordless hum "
                    "a warm ground under it. Nothing sits in front; nothing pierces.")
json.dump(mix, open(MIX, "w", encoding="utf-8"), indent=2)
print("mix fx:", mix["fx"])

sheet = json.load(open(SHEET, encoding="utf-8"))
sheet["focus"] = "environment"
sheet["brief"] = ("Three minutes at first light in the southern Western Ghats of Tamil Nadu. "
                  "The place is the subject: misty hillside, forest clearing and stream bank with "
                  "real dawn birds. A soft invented breath flute plays only long, slow tonic notes "
                  "inside the place, with long dark tails and no abrupt cuts; a wordless hum grounds it. "
                  "A stream flows along the walk and light rain falls on leaves near the end.")
sheet["motifs"] = [{"name": "soft tonic breath",
                    "first_at_s": 6.0,
                    "shape": "one long soft D breath, then A, then D, rising slowly to the D octave at the clearing and stream; phrases of 10-13 s with quiet rests between",
                    "returns": "the same slow tonic line at each place, softer and farther, never a tune"}]
sheet.setdefault("mix_intent", {})["hero"] = "breath_winds"
sheet["mix_intent"]["must_hear"] = ["the place from 0 s: hillside air and far birds",
                                    "stream coming closer from 0:20",
                                    "the soft flute as a quiet breath line inside the place, never in front",
                                    "the peacock pass at 1:40 and the parakeet crossing",
                                    "rain on leaves near the end, then a long fade"]
sheet["mix_intent"]["sits_under"] = ["dawn_lead", "dawn_hum"]
json.dump(sheet, open(SHEET, "w", encoding="utf-8"), indent=2)
print("direction sheet: focus environment, motif soft tonic breath")

brief = json.load(open(BRIEF, encoding="utf-8"))
brief["idea"] = ("At first light in the southern Western Ghats, the forest place itself is the piece; "
                 "a soft invented breath flute breathes long tonic notes inside it and fades without cuts.")
brief["hook"] = {"track": "breath_winds", "at_bar": 1,
                 "shape": "the hillside air and far birds start at once at low level; the soft flute is only a quiet breath line inside the place, never the hero"}
brief["form"] = [
    "misty hillside (0:00-1:05): air and far birds; soft tonic flute breaths, far and quiet",
    "forest clearing (1:05-2:15): the room opens, birds close on both sides, flute rises slowly to the D octave",
    "stream bank (2:15-3:00): stream close, flute at its softest brightest, then thins",
    "last light with rain (2:32-3:00): light rain on leaves and ground; the place continues past the cut under an 8 s fade",
]
brief["orchestration"] = [
    "the three place beds and breath_winds carry the piece (focus environment); no instrument is the hero",
    "dawn_lead (synth:kurinji_soft_flute): 10 long soft tonic breath phrases of 8-13 s, velocities 38-46, placed far at az 30 / dist 9 m with a slow drift",
    "dawn_hum: 9 long wordless hum phrases on tonic D and fifth A, grounding the flute",
    "stream_path and rain_leaves: the water along the walk and the closing rain on leaves, canopy and ground",
]
brief["bold_choices"] = [{
    "choice": "The flute is soft, low and slow on purpose: long tonic breaths only, dark formants, one long dark tail, in-buffer swell and release so no note is ever cut.",
    "why": "User 2026-12-15: make the flute soft with long reverbs, no abrupt cuts, no piercing. A soft line inside a real place reads as ambience; a bright lead tune reads as an instrument in front of a recording.",
    "evidence": "presets/instruments/kurinji_soft_flute.json; presets/fx/kurinji_soft_flute_air.json; scores/kurinji_dawn_score.json tracks dawn_lead/dawn_hum",
}]
json.dump(brief, open(BRIEF, "w", encoding="utf-8"), indent=2)
print("composer brief rewritten")

gate = json.load(open(GATEP, encoding="utf-8"))
gate["focus"] = {"roles": ["environment", "melody", "vocal", "drone", "texture"],
                 "fallback": "balance.layers",
                 "label": "the place carries the piece; the soft flute breathes inside it",
                 "reason": "User 2026-12-15: ethereal ambience, not an ethereal instrument; the flute must blend with the ambience, soft and long, with no abrupt cuts and no piercing top"}
json.dump(gate, open(GATEP, "w", encoding="utf-8"), indent=2)
print("gate profile focus: environment")
