import json

P = 'projects/amazon_dawn_ambience/presets/instruments/woody_felt_piano.json'
cfg = {
  "kind": "instrument",
  "name": "woody_felt_piano",
  "engine": "instrument/2",
  "family": "keys",
  "summary": "INVENTED felt voicing of the shipped piano physics for v02: longer softer hammer contact, hammer noise banded low (300-2800 Hz) and quiet, fewer darker partials, shortened woody decay, quiet aftersound - single sparse notes melt into pad and water. Character: woody, close, cinematic-ethereal glue comes from presets/fx/amazon_dawn_woody_glue.json, not the synth.",
  "character": "Woody felt piano, slow poison pace: one note every ~11 s, low-mid register, never chords. Tone shaping that the instrument schema cannot hold (static EQ, gain, reverb) lives in the mix fx glue chain and role levels, per preset separation.",
  "range": [36, 64],
  "sustain": False,
  "velocity": {"level_exp": 1.55},
  "spatial": {"azimuth": -18.0, "elevation": 8.0, "distance": 4.0, "binaural": True},
  "registers": [
    {
      "from": 36, "to": 47,
      "why": "Played A2 (45) and below: felt contact, 6 partials, woody 3.2 s decay so it does not ring over water.",
      "voices": {"strings": {"resonators": [
        {"kind": "modal", "f1": "note", "n": 6,
         "ratios": [1.0, 2.001, 3.003, 4.005, 5.008, 6.012],
         "t60": 3.2, "damp_exp": 0.85, "gain_exp": 0.8, "strike_spread": 0.08}
      ]}}
    },
    {
      "from": 48, "to": 64,
      "why": "Played D3/F#3/A3 (50/54/57): 5 partials, 2.4 s decay, no bright treble stack.",
      "voices": {"strings": {"resonators": [
        {"kind": "modal", "f1": "note", "n": 5,
         "ratios": [1.0, 2.002, 3.005, 4.01, 5.018],
         "t60": 2.4, "damp_exp": 0.9, "gain_exp": 0.75, "strike_spread": 0.08}
      ]}}
    }
  ],
  "voices": [
    {
      "name": "strings",
      "excite": {"kind": "impact", "tau": 0.004},
      "resonators": [
        {"kind": "modal", "f1": "note", "n": 6,
         "ratios": [1.0, 2.002, 3.005, 4.01, 5.018, 6.03],
         "t60": 2.8, "damp_exp": 0.9, "gain_exp": 0.8, "strike_spread": 0.08}
      ],
      "events": {"kind": "single"},
      "velocity": {"brightness": 0.18, "tau_shorten": 0.45}
    },
    {
      "name": "aftersound",
      "gain_db": -22.0,
      "excite": {"kind": "impact", "tau": 0.008},
      "resonators": [
        {"kind": "modal", "law": "string", "f1": "note", "n": 4,
         "t60": 5.0, "damp_exp": 0.7, "gain_exp": 1.1}
      ],
      "events": {"kind": "single"}
    },
    {
      "name": "hammer",
      "gain_db": -42.0,
      "excite": {"kind": "burst", "tau": 0.006, "color": "pink"},
      "resonators": [
        {"kind": "bandpass", "band": [300, 2800], "order": 2}
      ],
      "events": {"kind": "single"},
      "velocity": {"level_exp": 1.0}
    }
  ],
  "notes": "Felt = longer softer contact (strings tau 0.004, hammer burst tau 0.006 vs shipped 0.0015/0.002), hammer noise lowered to 300-2800 Hz at -42 dB (woody knock, not chiff), partials trimmed, t60 shortened, aftersound -22 dB (shipped -14). Score velocities 32-36 keep brightness low. Range capped 36-64: the part only plays 45-57, and full-range top partials would exceed Nyquist; write higher notes only with fewer partials. Static EQ/gain/reverb are NOT in this schema - see mix fx glue chain (tilt + dark delay/tail) and role levels.",
  "sources": [
    "references/data/presets/instruments/piano.json (shipped piano: Fletcher & Rossing 1998 inharmonicity B 4e-4 bass to 4e-3 treble; hammer contact pulse; soundboard double decay) - copied and retuned, felt numbers are starting values",
    "User 2026-12-12: woody slow piano glued cinematic-ethereal; v02 A/B against certified v01",
    "Lesson X02: continuous beds mask 1-4 kHz - piano voice kept low/short so it does not sit over birds 1.4-6.8 kHz"
  ]
}
with open(P, 'w', encoding='utf-8') as f:
    json.dump(cfg, f, indent=2, ensure_ascii=False)
print('rewrote', P)

# Strengthen glue with a static lowpass shelf-equivalent: filter_sweep flat lowpass 4500 Hz + tilt (existing) - keep chain valid types only
G = 'projects/amazon_dawn_ambience/presets/fx/amazon_dawn_woody_glue.json'
with open(G, encoding='utf-8') as f:
    g = json.load(f)
g['character'] = ("Project-authored glue for the v02 woody felt piano ONLY (not shipped verbatim): "
  "flat lowpass at 4500 Hz (filter_sweep start=end) so hammer chiff above the bird band is gone; "
  "dark soft feedback delay (0.42 s, feedback 0.38, damp 2800 Hz, -16 dB wet) so repeats melt into water/pad; "
  "short dark generated tail (decay 1.6 s, predelay 28 ms, damp 3200 Hz, -15 dB wet) seating the piano IN the forest room; "
  "tilt -1.5 dB about 3500 Hz. Keyed to woody_felt_piano in mix fx so certified v01 is untouched. "
  "Rejected: bright hall defaults (second room over declared forest space), chorus/flanger (electronic wobble vs organic dawn), distortion (grit on single notes).")
chain = g['chain']
if not any(e.get('type') == 'filter_sweep' for e in chain):
    chain.insert(0, {"type": "filter_sweep", "kind": "lowpass", "f_start_hz": 4500.0, "f_end_hz": 4500.0})
g['chain'] = chain
with open(G, 'w', encoding='utf-8') as f:
    json.dump(g, f, indent=2, ensure_ascii=False)
print('glue chain:', [e.get('type') for e in chain])
