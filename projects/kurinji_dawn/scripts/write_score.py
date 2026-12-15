"""Write the Kurinji Dawn score: notes, plan sections, automation. Notes only; sound lives in presets."""
import json

D5, E5, Fs5, Gs5, A5, B5 = 74, 76, 78, 80, 81, 83
Cs5, D4, E4, Fs4, A4, B4 = 73, 62, 64, 66, 69, 71
D3, E3, Fs3, A3, B3, D4h = 50, 52, 54, 57, 59, 62


def n(t, d, p, v, gl=None, art="legato"):
    out = {"t": float(t), "d": float(d), "p": int(p), "v": int(v), "art": art}
    if gl:
        out["gl"] = float(gl)
    return out


lead = [
    # misty hillside: the hook, its answer, a fragment, a breath, a varied return
    n(5, 5, D5, 62, 18),
    n(10, 2, D5, 70), n(12, 1, E5, 72), n(13, 1, Fs5, 74), n(14, 1, A5, 78),
    n(15, 2, B5, 82), n(17, 1, A5, 78), n(18, 1, Fs5, 74), n(19, 1, E5, 72),
    n(20, 2, A4, 66, 22), n(22, 1, B4, 68), n(23, 1, D5, 70), n(24, 1, Fs5, 72),
    n(25, 2, E5, 70), n(27, 1, D5, 68), n(28, 1, B4, 66), n(29, 1, A4, 64),
    n(30, 1.5, Fs5, 72), n(31.5, 0.5, E5, 70), n(32, 1, D5, 68), n(33, 2, B4, 64),
    n(35, 3, A4, 60),
    n(45, 1.5, D5, 70, 20), n(46.5, 0.5, E5, 72), n(47, 1, Fs5, 74), n(48, 2, A5, 80),
    n(50, 1.5, B5, 84), n(51.5, 0.5, A5, 80), n(52, 1, Gs5, 78), n(53, 1, Fs5, 76), n(54, 1, E5, 74),
    n(55, 3, D5, 72), n(58, 1, Cs5, 68), n(59, 1, B4, 66), n(60, 5, A4, 62),
    # forest clearing: sequence up a step, inversion, fragment, the peacock, the climb
    n(65, 2, E5, 74, 18), n(67, 1, Fs5, 76), n(68, 1, Gs5, 78), n(69, 1, B5, 82),
    n(70, 2, A5, 80), n(72, 1, Gs5, 78), n(73, 1, Fs5, 76), n(74, 1, E5, 74),
    n(80, 2, A5, 80, 20), n(82, 1, Gs5, 78), n(83, 1, Fs5, 76), n(84, 1, E5, 74),
    n(85, 2, D5, 72), n(87, 1, E5, 74), n(88, 1, Fs5, 76), n(89, 1, A5, 80),
    n(90, 1, B5, 84), n(91, 1, A5, 82), n(92, 1, Gs5, 80), n(93, 1, Fs5, 78), n(94, 1, E5, 76),
    n(95, 2, Fs5, 78), n(97, 1, E5, 76), n(98, 2, D5, 74),
    n(100, 5, A5, 84, 24),
    n(105, 3, B5, 88), n(108, 2, A5, 84),
    n(110, 2, Gs5, 82), n(112, 3, Fs5, 80),
    n(115, 1, E5, 76), n(116, 1, Fs5, 78), n(117, 1, Gs5, 80), n(118, 1, A5, 82), n(119, 1, B5, 86),
    n(120, 5, B5, 90),
    n(125, 2, A5, 86), n(127, 3, B5, 90),
    n(130, 2, A5, 84), n(132, 1, Fs5, 78), n(133, 2, E5, 76),
    # stream bank: the hook high, the peak, the thinning
    n(135, 2, A5, 84, 20), n(137, 1, B5, 86), n(138, 1, B5, 84), n(139, 1, A5, 82),
    n(140, 2, Gs5, 80), n(142, 1, Fs5, 78), n(143, 1, E5, 76), n(144, 1, D5, 74),
    n(145, 1, Fs5, 78), n(146, 1, Gs5, 80), n(147, 1, A5, 82), n(148, 2, B5, 86),
    n(150, 3, B5, 92), n(153, 2, A5, 86),
    n(155, 2, A5, 82), n(157, 1, Fs5, 78), n(158, 2, E5, 74),
    n(160, 5, D5, 70),
    # last light
    n(168, 2, E5, 62, 18),
    n(170, 5, D5, 58),
    n(175, 5, D5, 48),
]

hum = [
    n(20, 10, D3, 48, 12), n(30, 10, A3, 52, 12),
    n(45, 5, Fs3, 50), n(50, 5, E3, 48), n(55, 10, D3, 46),
    n(65, 10, A3, 54, 12),
    n(80, 5, Fs3, 52), n(85, 5, E3, 50), n(90, 10, D3, 48),
    n(100, 5, B3, 56), n(105, 5, A3, 54), n(110, 5, Fs3, 52),
    n(115, 5, E3, 50), n(120, 5, Fs3, 52), n(125, 5, A3, 56), n(130, 5, D3, 48),
    n(135, 10, A3, 56, 12),
    n(145, 5, B3, 58), n(150, 5, D4h, 60),
    n(155, 10, A3, 54),
    n(170, 10, D3, 44),
]

score = {
    "title": "Kurinji Dawn",
    "bpm": 60.0,
    "ts": [5, 4],
    "key": "D",
    "mode": "lydian",
    "space": "kurinji_dawn_room",
    "mix_preset": "kurinji_dawn_mix",
    "piece_type": "kurinji_dawn",
    "focus": "melody",
    "intent": {"emotions": ["calm", "wonder", "hopeful"], "registers": ["natural"], "scenes": ["establish"],
               "tensions": ["pedal"], "avoid": []},
    "output_targets": ["stereo"],
    "dynamics": [[0, 0.35], [65, 0.5], [100, 0.6], [135, 0.7], [150, 0.8], [165, 0.5], [180, 0.3]],
    "master": {"lufs": -16.0, "true_peak": -1.5, "tone": "forest"},
    "plan": {
        "sections": [
            {"name": "misty hillside", "start_bar": 1, "end_bar": 14, "start_s": 0.0, "end_s": 65.0, "energy": 0.28, "role": "place"},
            {"name": "forest clearing", "start_bar": 14, "end_bar": 28, "start_s": 65.0, "end_s": 135.0, "energy": 0.52, "role": "build"},
            {"name": "stream bank", "start_bar": 28, "end_bar": 34, "start_s": 135.0, "end_s": 165.0, "energy": 0.68, "role": "peak"},
            {"name": "last light", "start_bar": 34, "end_bar": 37, "start_s": 165.0, "end_s": 180.0, "energy": 0.3, "role": "button"},
        ]
    },
    "tracks": [
        {"name": "dawn_lead", "instrument": "hybrid:kurinji_breath", "role": "melody", "notes": lead,
         "spatial": {"azimuth": 0.0, "elevation": 6.0, "distance": 1.6, "space": "kurinji_dawn_room", "binaural": True, "kind": "spot"}},
        {"name": "dawn_hum", "instrument": "dawn_hum", "role": "vocal", "notes": hum,
         "spatial": {"azimuth": 12.0, "elevation": 4.0, "distance": 3.2, "space": "kurinji_dawn_room", "binaural": True, "kind": "spot"}},
        {"name": "breath_winds", "instrument": "env:breath_winds", "role": "environment",
         "notes": [{"t": 0, "d": 180, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 10.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}},
        {"name": "hillside_dawn", "instrument": "env:ghats_hillside", "role": "environment",
         "notes": [{"t": 0, "d": 65, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 0.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}},
        {"name": "clearing_dawn", "instrument": "env:ghats_clearing", "role": "environment",
         "notes": [{"t": 61, "d": 78, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 0.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}},
        {"name": "stream_dawn", "instrument": "env:ghats_stream", "role": "environment",
         "notes": [{"t": 131, "d": 49, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 0.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}},
        {"name": "parakeet_flyby", "instrument": "env:flyby_parakeets", "role": "environment",
         "notes": [{"t": 70, "d": 14, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 15.0, "distance": 10.0, "space": "kurinji_dawn_room", "kind": "spot"}},
        {"name": "peacock_glide", "instrument": "env:flyby_peacock", "role": "environment",
         "notes": [{"t": 100, "d": 14, "p": 60, "v": 64}],
         "spatial": {"azimuth": 0.0, "elevation": 8.0, "distance": 12.0, "space": "kurinji_dawn_room", "kind": "spot"}},
    ],
    "automation": {
        "hillside_dawn": {"gain_db": [{"bar": 1, "v": 0}, {"bar": 13, "beat": 1, "v": 0}, {"bar": 13, "beat": 5, "v": -60, "shape": "log"}]},
        "clearing_dawn": {"gain_db": [{"bar": 1, "v": -60}, {"bar": 13, "beat": 1, "v": -60}, {"bar": 13, "beat": 5, "v": 0, "shape": "exp"},
                                      {"bar": 27, "beat": 1, "v": 0}, {"bar": 27, "beat": 5, "v": -60, "shape": "log"}]},
        "stream_dawn": {"gain_db": [{"bar": 1, "v": -60}, {"bar": 27, "beat": 1, "v": -60}, {"bar": 27, "beat": 5, "v": 0, "shape": "exp"},
                                    {"bar": 36, "beat": 5, "v": 0}]},
        "breath_winds": {"gain_db": [{"bar": 1, "v": -4}, {"bar": 7, "v": 0}, {"bar": 14, "v": -2}, {"bar": 21, "v": 0},
                                     {"bar": 28, "v": 1}, {"bar": 33, "v": 0}, {"bar": 36, "beat": 5, "v": -6, "shape": "log"}]},
        "dawn_lead": {"send": [{"bar": 1, "v": 0.8}, {"bar": 14, "v": 1.2}, {"bar": 21, "v": 1.4}, {"bar": 28, "v": 1.6},
                               {"bar": 34, "v": 1.2}, {"bar": 36, "beat": 5, "v": 1.0}]},
        "dawn_hum": {"gain_db": [{"bar": 1, "v": -6}, {"bar": 5, "v": 0}, {"bar": 14, "v": -2}, {"bar": 21, "v": 0},
                                 {"bar": 28, "v": 1}, {"bar": 34, "v": -4}, {"bar": 36, "beat": 5, "v": -12, "shape": "log"}]},
    },
}

def breathe(notes, long_sub, short_sub, min_d=0.25):
    """Leave a small breath at the end of each note so the model's release ends inside the written note."""
    out = []
    for x in notes:
        y = dict(x)
        y["d"] = round(max(min_d, x["d"] - (long_sub if x["d"] >= 2 else short_sub)), 3)
        out.append(y)
    return out


for _n in lead:
    _n.pop('gl', None)
lead = breathe(lead, -0.3, -0.3)
# the hum breathes: a 10-beat note is longer than one breath, so split it into two 5-beat phrases
hum2 = []
for _n in hum:
    if _n['d'] >= 9:
        half = _n['d'] / 2.0
        hum2.append(dict(_n, d=half))
        hum2.append(dict(_n, t=_n['t'] + half, d=half))
    else:
        hum2.append(_n)
hum = breathe(hum2, 0.2, 0.2, 0.4)
for _n in hum:
    _n["d"] = round(_n["d"] + 0.2, 3) if _n.get("gl") else _n["d"]
score['tracks'][0]['notes'] = lead
score['tracks'][1]['notes'] = hum

# stream along the walk and the closing rain on leaves and ground
score["tracks"].insert(3, {"name": "stream_path", "instrument": "env:stream_along_way", "role": "environment",
    "notes": [{"t": 15, "d": 165, "p": 60, "v": 64}],
    "spatial": {"azimuth": 20.0, "elevation": 2.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}})
score["tracks"].append({"name": "rain_leaves", "instrument": "env:rain_leaves_end", "role": "environment",
    "notes": [{"t": 152, "d": 28, "p": 60, "v": 64}],
    "spatial": {"azimuth": 0.0, "elevation": 25.0, "distance": 2.0, "space": "kurinji_dawn_room", "kind": "bed"}})
score["automation"]["stream_path"] = {"gain_db": [{"bar": 1, "v": -14}, {"bar": 4, "v": -8}, {"bar": 14, "v": -3},
    {"bar": 28, "v": 2}, {"bar": 33, "v": 0}, {"bar": 36, "beat": 5, "v": -8, "shape": "log"}]}
score["automation"]["rain_leaves"] = {"gain_db": [{"bar": 31, "beat": 1, "v": 0}, {"bar": 35, "v": 0},
    {"bar": 36, "beat": 5, "v": -10, "shape": "log"}]}

with open("projects/kurinji_dawn/scores/kurinji_dawn_score.json", "w", encoding="utf-8") as f:
    json.dump(score, f, indent=2)
print("wrote", len(lead), "lead notes,", len(hum), "hum notes")
