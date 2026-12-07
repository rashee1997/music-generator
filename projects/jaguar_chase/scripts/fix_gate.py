import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p): return json.load(open(p, encoding="utf-8"))
def wr(p, o): json.dump(o, open(p, "w", encoding="utf-8"), indent=2)

# 1. synth presets: only allowed keys + character sentence
ALLOWED = {"articulation","character","engine","expression","family","gm","kind","name","notes","range","registers","sources","spatial","summary","sustain","velocity","voices"}
FAM = {"jag_synth_cluster": "bowed", "jag_synth_drone": "synth", "jag_synth_breath": "bowed"}
for n, fam in FAM.items():
    p = f"{ROOT}/presets/instruments/{n}.json"; o = rd(p)
    o = {k: v for k, v in o.items() if k in ALLOWED}
    o["character"] = o.get("summary", n)
    o["family"] = fam
    wr(p, o)

# 2. direction: instrumentation.parts must name instruments from the sheet list
d = rd(f"{ROOT}/direction/direction_chase.json")
d["instrumentation"]["parts"] = [
    {"part": "strings", "family": "bowed", "role": "melody", "why": "the chase figure: tremolo, staccato, marcato, harmonics (SoundFont)"},
    {"part": "col legno cellos", "family": "bowed", "role": "chord", "why": "col legno rattle in the build (SoundFont)"},
    {"part": "flute runs", "family": "blown_reed", "role": "counter", "why": "flute runs over the chase (SoundFont)"},
    {"part": "brass", "family": "blown_brass", "role": "chord", "why": "short accents and sustains behind the strings (SoundFont)"},
    {"part": "timpani", "family": "struck_pitched", "role": "drum", "why": "timpani swells and slams (SoundFont)"},
    {"part": "bass drum", "family": "struck_membrane", "role": "drum", "why": "bass drum following the strings (SoundFont)"},
    {"part": "conga", "family": "struck_membrane", "role": "drum", "why": "syncopated conga in the climax (SoundFont)"},
    {"part": "forest ambience (thin bed)", "family": "synth", "role": "environment", "why": "thin measured night-forest bed, ~20 dB under the music"},
    {"part": "synth bowed cluster", "family": "bowed", "role": "pad", "why": "custom modelled cluster overhead: tension the samples lack"},
    {"part": "synth sine drone", "family": "synth", "role": "lift", "why": "custom modelled predator breath under the chase"},
    {"part": "synth breath texture", "family": "synth", "role": "fx", "why": "custom modelled bow-noise breath, jungle closing in"},
]
wr(f"{ROOT}/direction/direction_chase.json", d)

# 3. research note: KB id citations + a "Web research" section with URLs
with open(f"{ROOT}/reports/research_amazon_jaguar_chase.md", "a", encoding="utf-8") as f:
    f.write("""
## Web research
Knowledge-base ids used for this rebuild:
- id: cinematic-hybrid-scoring
- id: instrument-acoustics
- id: brazil-turkic-mongolian
Web sources:
- https://www.evenant.com/articles/film-scoring-introduction-to-action-cues (action-cue tension toolkit: minor seconds, tritones, clusters)
- https://spatial9.ai/blog/spatial-audio-for-film-and-game-scores-immersive-music (immersive score layout)
- https://www.theseus.fi/bitstream/handle/10024/854538/Laine_Sami.pdf (Dolby Atmos orchestral arrangement: high instruments overhead)
- https://blog.prosoundeffects.com/creating-immersive-ambiences-and-apocalyptic-disasters-for-knock-at-the-cabin (chase insect set changes)
""")
# 4. score: 'lift' is not a canonical role -> 'fx'; drop ambiguous tension word; synth inst_eq keys
s = rd(f"{ROOT}/scores/chase_score.json")
for t in s.get("tracks", []):
    if t.get("role") == "lift": t["role"] = "fx"
    if t["name"] == "jag_synth_drone": t["role"] = "fx"
s.get("intent", {}).pop("tensions", None)
wr(f"{ROOT}/scores/chase_score.json", s)
d = rd(f"{ROOT}/direction/direction_chase.json")
d.get("intent", {}).pop("tensions", None)
for p in d["instrumentation"]["parts"]:
    if p.get("role") == "lift": p["role"] = "fx"
wr(f"{ROOT}/direction/direction_chase.json", d)
m = rd(f"{ROOT}/presets/mix/black_jaguar_mix.json")
for n in ("jag_synth_cluster", "jag_synth_drone", "jag_synth_breath"):
    if n in m.get("inst_eq", {}): m["inst_eq"]["synth:" + n] = m["inst_eq"].pop(n)
    if n in m.get("seating", {}): m["seating"]["synth:" + n] = m["seating"].pop(n)
wr(f"{ROOT}/presets/mix/black_jaguar_mix.json", m)
print("fixed synth presets + instrumentation parts + research citations + roles/intent/inst_eq")
