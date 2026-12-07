"""Rebuild Black Jaguar (attcheck) in place: full direction sheet, emotion arc,
3 custom synth instruments (high tense), immersive deliverables. Keeps the old
score notes / soul (D minor, 134 BPM, D-Eb pulse, stare/build/chase/climax/
close/outro) and only ADDS sparse synth layers + full-immersive targets."""
import json, os, copy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SK = "D:/Vasima/.agents/skills/music-generator"
def rd(p): return json.load(open(p, encoding="utf-8"))
def wr(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), indent=2)

old_dir = rd(f"{ROOT}/direction/direction_chase.json")
score = rd(f"{ROOT}/scores/chase_score.json")
mix = rd(f"{ROOT}/presets/mix/black_jaguar_mix.json")
stage = old_dir["spatial_staging"]

SECTIONS = [
    {"name": "stare", "start_s": 0.0, "end_s": 11.0, "energy": 0.25, "action": "dark forest, jaguar staring, nothing moves", "music": "low D drone, rising violin tremolo, glassy harmonic", "role": "establish"},
    {"name": "build", "start_s": 11.0, "end_s": 22.0, "energy": 0.55, "action": "the pulse starts, quarters then eighths, col legno rattle", "music": "D-Eb minor-second pulse in cellos/basses, timpani swell, synth cluster enters", "role": "build"},
    {"name": "chase", "start_s": 22.0, "end_s": 43.0, "energy": 0.8, "action": "full pursuit through the trees", "music": "marcato eighths, horn/trombone accents, drums follow strings, flute runs, synth breath on top", "role": "peak"},
    {"name": "climax", "start_s": 43.0, "end_s": 68.0, "energy": 1.0, "action": "closest, fastest, loudest; two stop-time slams", "music": "sixteenth spiccato, syncopated conga/timpani, synth cluster + drone at full tension", "role": "peak"},
    {"name": "close", "start_s": 68.0, "end_s": 73.0, "energy": 0.9, "action": "half-step lift, D to Eb, the net tightens", "music": "same pulse a semitone up, brass sustains", "role": "build"},
    {"name": "outro", "start_s": 73.0, "end_s": 81.0, "energy": 0.35, "action": "one hard hit, chord rings and falls, forest alone", "music": "single slam, ritard, forest bed only", "role": "button"},
]

# ---- 1. custom synth instruments (instrument/2 models, tuned for high tension)
violin = rd(f"{SK}/references/data/presets/instruments/violin.json")
theremin = rd(f"{SK}/references/data/presets/instruments/theremin.json")
WEB = "Evenant, Film Scoring: Introduction To Action Cues (2024): high rhythmic activity, minor-second/tritone/cluster dissonance for tension. https://www.evenant.com/articles/film-scoring-introduction-to-action-cues"

def synth(base, name, role, spot, gain, wet, desc, tweak):
    o = copy.deepcopy(base)
    o["name"] = name; o["summary"] = desc
    o["description"] = desc; o["role"] = role
    o["spatial"] = spot; o["gain_db"] = gain; o["reverb"] = wet
    o["humanize"] = {"preset": "natural", "timing_ms": 6.0, "drift_ms": 6.0, "vel_sigma": 5.0}
    o.setdefault("sources", [])
    if WEB not in o["sources"]: o["sources"].append(WEB)
    tweak(o)
    wr(f"{ROOT}/presets/instruments/{name}.json", o)
    return name

def t_cluster(o):  # bowed cluster: denser, noisier, wider vibrato than a solo violin
    v = o["voices"][0]; v["excite"]["harmonics"] = 34; v["excite"]["noise_mix"] = 0.08
    v["excite"]["jitter"] = 0.01; v["vibrato"] = {"hz": 7.2, "cents": 32, "delay_s": 0.1, "ease_s": 0.2}
    o["voices"][1]["gain_db"] = -24.0
synth(violin, "jag_synth_cluster", "pad", {"azimuth": 0.0, "distance": 6.0, "elevation": 35.0}, -9.0, 0.3,
      "Custom modelled bowed-string cluster for high tension: a dense Helmholtz sawtooth (34 harmonics, 8% bow noise, wide fast vibrato) through a violin body. Physically modelled (instrument/2), not a SoundFont sample; it reproduces the bowed-string family, no player, no recorded room.", t_cluster)

def t_drone(o):  # near-sine predator drone, slow wide vibrato
    v = o["voices"][0]; v["excite"]["harmonics"] = 3; v["excite"]["attack"] = 0.4
    v["vibrato"] = {"hz": 4.2, "cents": 40, "delay_s": 0.8, "ease_s": 1.2}
synth(theremin, "jag_synth_drone", "lift", {"azimuth": -10.0, "distance": 5.0, "elevation": 25.0}, -10.0, 0.35,
      "Custom modelled heterodyne drone for the predator's breath under the chase: an almost pure sine with a slow, wide, late vibrato. Physically modelled (instrument/2), not a SoundFont sample.", t_drone)

def t_breath(o):  # bow-noise-forward breath/texture
    v = o["voices"][0]; v["excite"]["harmonics"] = 12; v["excite"]["noise_mix"] = 0.25; v["excite"]["attack"] = 0.08
    v["vibrato"] = {"hz": 6.0, "cents": 22, "delay_s": 0.2, "ease_s": 0.3}
    o["voices"][1]["gain_db"] = -16.0
synth(violin, "jag_synth_breath", "fx", {"azimuth": 65.0, "distance": 7.0, "elevation": 20.0}, -11.0, 0.3,
      "Custom modelled breath texture: a bowed string pushed toward bow-hair noise (25% noise mix, strong bow-noise voice) for the jungle closing in overhead. Physically modelled (instrument/2), not a SoundFont sample.", t_breath)

# ---- 2. score: keep every old note, add sparse synth tracks + immersive targets + focus/intent/plan
def N(t, d, p, v): return {"t": t, "d": d, "p": p, "v": v}
score["output_targets"] = ["stereo", "immersive_7_1_4"]
score["focus"] = "groove"
score["intent"] = {"emotions": ["tense", "scary"], "registers": ["cinematic"], "scenes": ["pursuit"], "tensions": ["dread"], "avoid": ["calm", "cheerful", "triumphant"]}
score["plan"] = {"sections": [s["name"] for s in SECTIONS]}
score["tracks"] = [t for t in score["tracks"] if not t["name"].startswith("jag_synth_")]
score["tracks"] += [
    {"name": "jag_synth_cluster", "instrument": "synth:jag_synth_cluster", "role": "pad", "notes": [
        N(2.0, 18.0, 74, 40), N(24.0, 20.0, 75, 55), N(48.0, 20.0, 77, 70), N(96.0, 52.0, 75, 78), N(152.0, 8.0, 76, 70)]},
    {"name": "jag_synth_drone", "instrument": "synth:jag_synth_drone", "role": "lift", "notes": [
        N(0.0, 22.0, 38, 36), N(22.0, 46.0, 38, 48), N(68.0, 10.0, 39, 55), N(78.0, 3.0, 38, 30)]},
    {"name": "jag_synth_breath", "instrument": "synth:jag_synth_breath", "role": "fx", "notes": [
        N(50.0, 2.0, 93, 34), N(58.0, 2.0, 94, 38), N(98.0, 3.0, 96, 46), N(124.0, 3.0, 98, 50), N(140.0, 3.0, 96, 44)]},
]
wr(f"{ROOT}/scores/chase_score.json", score)

# ---- 3. mix preset: seat + EQ the synth tracks, keep immersive on
mix.setdefault("inst_eq", {})["jag_synth_cluster"] = [{"type": "hp", "f": 120}, {"type": "peak", "f": 2800, "gain": -2.0, "q": 1.0}]
mix["inst_eq"]["jag_synth_drone"] = [{"type": "hp", "f": 40}, {"type": "peak", "f": 220, "gain": -2.0, "q": 1.0}]
mix["inst_eq"]["jag_synth_breath"] = [{"type": "hp", "f": 800}, {"type": "peak", "f": 6000, "gain": -3.0, "q": 1.0}]
mix.setdefault("seating", {}).update({"jag_synth_cluster": 0.0, "jag_synth_drone": -0.1, "jag_synth_breath": 0.3})
mix["immersive"] = {"enabled": True, "height_by_role": {"melody": 8, "pad": 20, "lift": 30, "environment": 38, "chord": 5, "counter": 0, "bass": 0, "drum": 0, "fx": 25}, "max_elevation": 60, "min_height_tracks": 2, "gate": {"max_late_iacc": 0.4}}
mix["character"] += " Three custom modelled synth layers (bowed cluster, sine drone, breath noise) carry the high tension overhead in the immersive field; the original SoundFont orchestra and its soul are unchanged."
wr(f"{ROOT}/presets/mix/black_jaguar_mix.json", mix)

# ---- 4. full direction sheet (old content kept, missing blocks filled)
d = {
    "title": "Black Jaguar", "project": "attcheck / amazon-jaguar-sf2", "version": 2, "medium": "film",
    "brief": "update the attcheck from scratch and rectify it for full immersive; keep the soul of the music as it is but add some custom instruments, high tense",
    "audience": "cinema / headphones immersive playback",
    "purpose": old_dir["purpose"], "point_of_view": "inside the forest with the pursued animal: the orchestra is the jungle, no animal voice, no SFX",
    "job": ["hold one unbroken chase from stare to outro", "keep the D-Eb pulse as the heartbeat", "deliver full immersive: stereo master plus 7.1.4", "end on a clear release into the forest"],
    "story": "A stare in the dark, then the pulse, the chase, the climax with two stop-time slams, a half-step lift, one last hit and the forest alone.",
    "duration_s": 82, "in_point_s": 0.0, "out_point_s": 81.0, "ending": "tail_out",
    "feel": old_dir["feel"], "avoid_feel": old_dir["avoid_feel"], "sections": SECTIONS,
    "motifs": [{"name": "jaguar pulse", "first_at_s": 11.0, "shape": "D-Eb minor-second ostinato, quarters into eighths into sixteenths", "returns": "a semitone up at close (68s), alone under the outro hit"}],
    "instruments": old_dir["instruments"] + ["synth bowed cluster", "synth sine drone", "synth breath texture"],
    "avoid_sounds": ["animal voice", "sound effects", "synth pad clich\u00e9", "major cadence"],
    "pulse": "steady", "piece_type": "cinematic", "tempo_bpm": [134, 134], "meter": {"plan": "4/4", "why": "the pulse is the subject: a locked 134 BPM heartbeat"},
    "key": "D", "mode": "minor", "energy": 0.85, "space": "amazon_night_forest",
    "hits_at": [], "hits": [], "mix_intent": {"hero": "jag_violins_stac", "support": ["jag_celli_marc", "jag_basses_stac", "jag_horns_marc"], "sits_under": [], "must_hear": ["the D-Eb pulse from 11s", "the stop-time slams", "the synth cluster overhead at climax"], "leave_free_hz": []},
    "loudness_lufs": -16, "true_peak_max": -1.0,
    "delivery": {"format": "wav", "sample_rate": 48000, "bit_depth": 24, "stage": "broadcast", "output_targets": ["stereo", "immersive_7_1_4"], "played_on": "cinema 7.1.4, headphones, stereo systems"},
    "references": ["in words: a minor-second heartbeat under staccato strings and short brass, col legno rattle, timpani; high tension from clusters and a sine drone overhead"],
    "idiom": {"tradition": "western cinematic chase scoring", "why": "the reference research (Evenant action cues) names high rhythmic activity plus minor-second/tritone/cluster dissonance as the tension toolkit; this cue's pulse is that toolkit on a locked beat",
      "conventions": ["ostinato pulse that only speeds up/densifies", "dissonance that does not resolve until the outro", "hits land on the beat, silences are intentional"],
      "avoid_conventions": ["heroic major cadences", "four-on-the-floor", "trailer riser clich\u00e9", "animal-voice or SFX storytelling (the brief forbids it)"],
      "cues": {"mode": "D minor, D-Eb semitone as the engine", "tempo": "134 BPM locked, ritard only in outro", "articulation": "staccato, marcato, col legno, tremolo", "density": "sparse stare to full climax", "ornamentation": "flute runs only"},
      "sources": ["reports/research_amazon_jaguar_chase.md", "https://www.evenant.com/articles/film-scoring-introduction-to-action-cues"]},
    "instrumentation": {"why": "SoundFont orchestra carries the soul; three modelled synths add high tension the bank cannot make (cluster, sine drone, breath noise)",
      "parts": [{"part": p, "family": f, "role": r, "why": w} for p, f, r, w in [
        ("strings (SoundFont)", "bowed", "melody", "the chase figure: tremolo, staccato, marcato, harmonics"),
        ("brass (SoundFont)", "blown_brass", "chord", "short accents and sustains behind the strings"),
        ("percussion (SoundFont)", "struck_membrane", "drum", "timpani, bass drum, conga following the strings"),
        ("synth bowed cluster", "bowed", "pad", "custom modelled cluster overhead: tension the samples lack"),
        ("synth sine drone", "synth", "lift", "custom modelled predator breath under the chase"),
        ("synth breath texture", "synth", "fx", "custom modelled bow-noise breath, jungle closing in"),
        ("forest ambience", "synth", "environment", "thin measured night-forest bed, ~20 dB under the music")]],
      "vocabulary": ["tremolo", "spiccato", "col legno", "marcato", "staccato"]},
    "acoustics": {"why": "dense Amazon forest at night: short dull reflections, low leafy ceiling, short damp tail; everything close and enclosed",
      "space": "amazon_night_forest", "room": {"geometry": "forest clearing, trunks and foliage around", "rt60_s": [1.4, 1.4], "materials": "damp foliage: highs die fast"},
      "sources": ["reports/research_amazon_jaguar_chase.md"], "measurements": ["insect wall measured from XC564865 (3.7/5.5 kHz peaks); frogs/drips estimated, marked ESTIMATE in the research note"]},
    "predicted_gate_conflicts": [],
    "spatial_staging": stage,
    "immersive": {"enabled": True, "why": "the listener is inside the forest: the field carries the geography (strings front, brass behind-right, synth tension overhead, forest all around)", "engine": "hoa_bus",
      "anchors": ["jag_celli_marc", "jag_bassdrum", "forest_night"],
      "movers": [{"part": "jag_synth_breath", "why": "the jungle closes in over the chase", "path": "enters right and high, crosses overhead at climax, falls away in the outro"},
                 {"part": "jag_synth_cluster", "why": "tension rises with the pulse", "path": "quiet overhead in the stare, full overhead height at climax"}],
      "height": {"jag_synth_cluster": 35, "jag_synth_drone": 25, "jag_synth_breath": 20, "jag_violins_harm": 30, "forest_night": 38},
      "room_changes": [{"at_section": "climax", "why": "the clearing opens at the biggest moment: the tail lifts a little", "transition_s": 4.0}],
      "must_hear": ["synth cluster overhead at climax", "forest bed all around in the outro"],
      "deliverables": ["stereo", "immersive_7_1_4"],
      "notes": "numbers live in presets; section names match the score plan.sections"},
    "expression": {"sonic_picture": "first 10s: a low D drone and a rising tremolo in a close dark room; middle: the D-Eb heartbeat with brass and drums; last note: one slam ringing into forest silence",
      "performer": "a chase orchestra: strings lean on the beat, drums follow the strings and sit back, the synth cluster swells like a held breath",
      "producer_moves": "forest dips under big hits; synth layers ride overhead only where the pulse peaks",
      "anti_generic": "the generic version is a trailer riser into a heroic hit; this stops that with a minor-second heartbeat that never resolves until the forest takes over",
      "cues": [{"section": s["name"], "arousal": "high", "mode_register": "D minor, low plus sparse high", "tempo_trend": "steady 134, ritard in outro", "dynamics": "pp to ff to silence", "articulation": "staccato/marcato/col legno", "timbre": "dark, close, enclosed"} for s in SECTIONS],
      "theme": {"contour": "pulse cell, not a melody: D-Eb repeated and densified", "interval_character": "minor second, the whole piece", "rhythm_cell": "quarters, eighths, sixteenths", "why_memorable": "the cell is the heartbeat and is never moved", "variation_plan": "semitone up at close, alone under the outro"}},
    "focus": "groove",
    "intent": {"emotions": ["tense", "scary"], "registers": ["cinematic"], "scenes": ["pursuit"], "tensions": ["dread"], "avoid": ["calm", "cheerful", "triumphant"]},
    "piece_type": "cinematic",
    "gate_reason": "cinematic chase: the piece's own gate profile (presets/gate/cinematic_chase.json) extends tense and targets low roughness with a clear outro release",
    "video": {"enabled": False, "source": None, "in_s": 0.0, "out_s": None, "fps": None, "duration_s": None, "cuts": [], "cut_source": None, "motion_hits": 0, "cut_sync": {"early_ms": 45, "late_ms": 125}, "dialogue": {"present": False, "duck_db": -9.0, "snr_min_db": 15.0}, "master_profile": None, "deliverable": None, "preset": "default", "notes": "music-only sheet"},
    "notes": "Rebuilt in place from the original Black Jaguar chase. Soul kept: D minor, 134 BPM, D-Eb pulse, stare/build/chase/climax/close/outro, SoundFont orchestra, night-forest bed. Added: 3 custom modelled synth instruments for high tension + full immersive deliverables (stereo + 7.1.4).",
    "harmony_plan": [{"section": s["name"], "root": "D pedal" if s["name"] != "close" else "Eb pedal", "why": "the pedal is the decision: the minor-second pulse rubs against it all the way; close lifts root and pulse together", "pedal": True} for s in SECTIONS],
}
wr(f"{ROOT}/direction/direction_chase.json", d)

# ---- 5. emotion arc (mandatory)
arc = {"name": "emotion_arc", "character": "High, unresolved tension: a predator's stare that becomes a chase and only releases into forest silence at the end.",
    "provenance": "User brief (quoted) + direction sheet sections + research notes. Valence/arousal read from references/data/presets/intent/valence_arousal.json by the loader, never typed here.",
    "brief": "keep the soul of the music as it is but add some custom instruments, high tense ... rectify it for full immersive",
    "research": ["reports/research_amazon_jaguar_chase.md"],
    "sections": [
        {"section": "stare", "emotions": ["tense", "mysterious"], "why": "the stare: pressure with no release, a question held open (research: dissonance as tension toolkit)"},
        {"section": "build", "emotions": ["tense", "determined"], "why": "the pulse starts and only moves forward; one idea repeated forward"},
        {"section": "chase", "emotions": ["tense", "scary"], "why": "full pursuit: high rhythmic activity, minor-second dissonance, synth cluster overhead"},
        {"section": "climax", "emotions": ["scary", "tense"], "why": "closest and loudest; stop-time slams are silences inside the pressure, not a release"},
        {"section": "close", "emotions": ["tense", "scary"], "why": "half-step lift: the same pressure, a semitone higher, still unresolved"},
        {"section": "outro", "emotions": ["mysterious", "tense"], "why": "one hit then the forest alone: the release is the place, not a cadence"}]}
wr(f"{ROOT}/presets/gate/chem/emotion_arc.json", arc)

# ---- 6. research update (web sources + decisions), STATUS, metadata
with open(f"{ROOT}/reports/research_amazon_jaguar_chase.md", "a", encoding="utf-8") as f:
    f.write("""
## Rebuild research (2026-12-07, full-immersive rectify)

### Web sources
- Evenant, "Film Scoring: Introduction To Action Cues" (2024) — action cues: high rhythmic activity, odd/fragmented figures, minor seconds, tritones and clusters for tension; modulations build pressure. https://www.evenant.com/articles/film-scoring-introduction-to-action-cues
- Spatial Audio for Film & Game Scores (Spatial9, 2026) — immersive score layout: theme front-centre, strings front-left, brass front-right, low drums centre, choir/pads raised at the sides, risers sweeping behind the listener to build tension. https://spatial9.ai/blog/spatial-audio-for-film-and-game-scores-immersive-music
- Dolby Atmos orchestral arrangement research (Laine 2024, Theseus) — high-frequency instruments (flutes, piccolos, trumpets, triangles, high mallets) benefit most from overhead placement; freeing LCR for strings/brass/synths/percussion. https://www.theseus.fi/bitstream/handle/10024/854538/Laine_Sami.pdf
- Knock at the Cabin immersive ambience (Pro Sound Effects, 2023) — a chase changes the insect set (new cicadas/katydids in the evening), twig snaps make listeners ask "is this a threat?". https://blog.prosoundeffects.com/creating-immersive-ambiences-and-apocalyptic-disasters-for-knock-at-the-cabin

### Decisions taken from this research
- Kept the soul untouched: D minor, 134 BPM locked, D-Eb pulse, stare/build/chase/climax/close/outro, SoundFont orchestra, night-forest bed, no animal voice, no SFX.
- Added 3 custom modelled (instrument/2, NOT SoundFont) instruments for high tension the GM bank cannot make: jag_synth_cluster (bowed cluster, 34 harmonics, 8% bow noise, wide fast vibrato, overhead 35deg), jag_synth_drone (near-sine heterodyne drone, slow wide vibrato, 25deg), jag_synth_breath (bow-noise-forward breath texture, 20deg). Each carries cited sources in its preset; each is a physical model (a family, not one player's instrument, no recorded room).
- Synth notes are sparse and only where the pulse peaks (stare/build/climax/close), so the original figure is never buried.
- Full immersive: deliverables stereo + immersive_7_1_4 (score output_targets, direction delivery + immersive block); heights per the overhead-high-instruments finding; forest bed stays the all-around anchor in the outro.
- Emotion arc (presets/gate/chem/emotion_arc.json): tense/mysterious in the stare, tense/determined build, tense/scary chase+climax, tense/scary close, mysterious/tense outro.
""")
with open(f"{ROOT}/STATUS.md", "w", encoding="utf-8") as f:
    f.write("""# Black Jaguar (attcheck) — STATUS

Rebuilt in place 2026-12-07 for full immersive. Soul kept: D minor, 134 BPM, D-Eb pulse, stare/build/chase/climax/close/outro, SoundFont orchestra, night-forest bed, no animal voice/SFX.

## Craft pass (director-craft s1)
- Hook: the D-Eb heartbeat entering at 11s under a rising tremolo.
- Arc: stare (pp, still) -> build (pulse densifies) -> chase -> climax (ff, two stop-time slams) -> close (semitone up) -> outro (one hit, forest alone).
- Density map: 3 voices in stare, full orchestra + 3 synth layers at climax, forest only at the end.
- Lanes: strings carry the figure (front-left), brass behind-right, drums centre, synth tension overhead, forest all around.
- Contrast: intentional silences (stop-time slams) inside maximum pressure; the outro is the only release.
- Ending: one slam, ritard, forest bed — a release into the place, not a cadence.

## Development plan
Statement (stare: drone+tremolo) -> sequence (build: pulse at quarters, then eighths) -> fragmentation (chase: accents, flute runs) -> liquidation (climax: sixteenths, everything at once) -> return (close: same cell a semitone up; outro: cell alone under the hit). The motif returns developed (denser, then transposed), never copied.

## What's new
- Custom modelled instruments: jag_synth_cluster, jag_synth_drone, jag_synth_breath (instrument/2 physical models, cited sources in each preset).
- Full immersive deliverables: stereo + immersive_7_1_4.
- Direction sheet filled to the current template (idiom, instrumentation, acoustics, immersive, expression, harmony_plan, focus, intent); emotion arc in presets/gate/chem/emotion_arc.json; research updated with web sources.
- Gate profile: presets/gate/cinematic_chase.json (extends tense).

## Not checked
Taste, real-instrument realism of the synth models (measured, not auditioned), fit in final video, real-time playback.
""")
if not os.path.exists(f"{ROOT}/metadata.json"):
    wr(f"{ROOT}/metadata.json", {"artist": "attcheck", "album": "Black Jaguar", "year": 2026})
print("rebuild done: direction, emotion arc, 3 synth presets, score tracks, mix, research, STATUS")
