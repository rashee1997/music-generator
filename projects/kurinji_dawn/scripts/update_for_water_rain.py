"""Update the plan, sheet and brief for the stream along the way and the closing rain on leaves and ground."""
import json

P = "projects/kurinji_dawn/"

# ---- plan.json ----
p = json.load(open(P + "direction/plan.json", encoding="utf-8"))
p["request"] = ("New western ghat ethereal ambience with beautiful blended ethereal invented instrument, high expressive, "
                "mindfulness; vocal winds with dynamic flows instead of seamless, subtle so it sounds like a real recording; "
                "native birds like peacock, cuckoo and other real birds at dawn in the Western Ghats of south Tamil Nadu; "
                "different rooms that change through the piece; a water stream that flows along the way; near the end, "
                "rain drops on leaves, trees and ground, natural and not repeated synthetic bubbles.")
pl = p["plan"]
pl["in_one_sentence"] = ("A calm, ethereal dawn piece in the Western Ghats of south Tamil Nadu: a blended invented singing "
                         "instrument and a wordless hummed voice move with real breath winds over a rich, realistic dawn bird "
                         "chorus, while a stream flows along the walk and light rain falls on leaves, trees and ground near the "
                         "end, in fully immersive stereo.")
pl["what_happens"].insert(1, {"at": "0:20", "what": "a stream is heard far off and comes closer as the walk goes on; its flow changes shape, not a loop"})
pl["what_happens"].append({"at": "2:55", "what": "light rain begins to fall on leaves, trees and the ground, soft and natural, never a repeated bubble"})
pl["avoid"] = ("no drums, no sudden loud hits, no machine-like electronic sound, no seamless loop feel, no repeated synthetic "
               "bubbles, no clashing bird calls, not flat or mono-sounding; winds, stream, rain and birds must move unevenly like "
               "real recordings")
json.dump(p, open(P + "direction/plan.json", "w", encoding="utf-8"), indent=2)

# ---- composer_brief.json ----
b = json.load(open(P + "direction/composer_brief.json", encoding="utf-8"))
b["idea"] = ("At first light in the southern Western Ghats, a single invented breath-voice calls across a misty hillside; the "
             "forest answers with real dawn birds, and the listener walks through a clearing to a stream as the air itself begins "
             "to sing; near the end, a light rain falls on leaves and ground.")
b["form"].append("last light: the stream is close, a light rain starts on leaves and ground, the lead thins to a last D")
b["orchestration"].append("stream_path: a water flow that is far at first and comes closer along the walk, with changing flow and few bubbles")
b["orchestration"].append("rain_leaves: rain drops on leaves, canopy and ground near the end, physical impacts, not a repeated bubble")
b["bold_choices"].append({
    "choice": "The stream is one continuing source along the whole walk, and the closing rain is physical drops on leaf, canopy and ground surfaces.",
    "why": "The person asked for water along the way and natural rain near the end, not a repeated synthetic bubble.",
    "evidence": "tracks stream_path and rain_leaves; presets stream_along_way and rain_leaves_end"})
b["copy_ok"] = ["breath_winds (the air bed repeats by design)",
                "hillside_dawn, clearing_dawn, stream_dawn (the place beds repeat by design)",
                "dawn_hum (the hum is a pedal by design; it answers in the lead's rests and changes only at section turns)",
                "stream_along_way, rain_leaves_end (the water and rain beds repeat by design)"]
json.dump(b, open(P + "direction/composer_brief.json", "w", encoding="utf-8"), indent=2)

# ---- direction_sheet.json ----
d = json.load(open(P + "direction/direction_sheet.json", encoding="utf-8"))
d["brief"] = d["brief"].replace("Two flybys pass the listener with a true Doppler change.",
    "A stream flows along the walk and comes closer; near the end, light rain falls on leaves, trees and ground with physical "
    "drops, not repeated synthetic bubbles. Two flybys pass the listener with a true Doppler change.")
d["story"] = ("Mist and one far call; a breath-voice enters and states its arch; the hum answers; a stream is heard far off and "
              "comes closer; the clearing opens and the birds crowd in; a peacock glides past; the stream arrives with the widest "
              "breath of the piece; the air settles, light rain begins on leaves and ground, and a last cuckoo closes it.")
for s in d["sections"]:
    if s["name"] == "misty hillside":
        s["action"] += "; a stream is heard far off"
        s["music"] += "; a far stream enters under the winds"
    if s["name"] == "forest clearing":
        s["action"] += "; the stream comes closer through the trees"
    if s["name"] == "stream bank":
        s["music"] = "the stream is close and changes shape; the hook returns high; the hum joins in octaves; the lead reaches its peak at 2:30"
    if s["name"] == "last light":
        s["action"] += "; a light rain begins on leaves, trees and ground"
        s["music"] += "; the rain drops on leaf and ground, the stream recedes"
d["instruments"] = ["dawn_lead", "dawn_hum", "breath_winds", "stream_path", "hillside_dawn", "clearing_dawn",
                    "stream_dawn", "rain_leaves", "parakeet_flyby", "peacock_glide"]
d["avoid_sounds"].append("repeated synthetic bubbles")
d["spatial_staging"]["stream_path"] = {"azimuth": 20.0, "elevation": 2.0, "distance": 14.0, "space": "kurinji_dawn_room"}
d["spatial_staging"]["rain_leaves"] = {"azimuth": 0.0, "elevation": 25.0, "distance": 8.0, "space": "kurinji_dawn_room"}
d["mix_intent"]["must_hear"] = ["the invented lead by 0:10", "the hum by 0:25", "the stream coming closer",
                                "the peacock pass at 1:40", "the stream by 2:20", "the first rain on leaves near the end"]
d["instrumentation"]["why"] = "two played instruments, as the person asked, and a place that does the rest, with the stream along the way and rain on leaves at the end"
d["instrumentation"]["parts"].append({
    "part": "stream_path", "preset": "stream_along_way", "family": "synth", "role": "environment",
    "why": "the water the person asked to flow along the way: far at first, closer at the stream bank, with changing flow and few bubbles",
    "backend": "environment engine (water_flow with flow_variation and low bubble level)",
    "rejected": [{"instrument": "a repeated bubble loop", "because": "the person asked for natural flow, not synthetic bubbles"},
                 {"instrument": "a recorded stream", "because": "none was licensed"}],
    "articulations": [], "range": "no pitch"})
d["instrumentation"]["parts"].append({
    "part": "rain_leaves", "preset": "rain_leaves_end", "family": "synth", "role": "environment",
    "why": "the closing rain the person asked for: physical drops on leaf, canopy and ground, with separate drips, not bubbles",
    "backend": "environment engine (rain_physical on leaf and solid surfaces, impulse_cluster drips, air bed)",
    "rejected": [{"instrument": "a bubble-based rain bed", "because": "it sounds like a repeated synthetic gurgle, which the person rejected"},
                 {"instrument": "a recorded rain", "because": "none was licensed"}],
    "articulations": [], "range": "no pitch"})
d["acoustics"]["sources"].append("reports/research_dawn_birds.md (rain on leaves and ground)")
json.dump(d, open(P + "direction/direction_sheet.json", "w", encoding="utf-8"), indent=2)

# ---- variation.json ----
v = json.load(open(P + "direction/variation.json", encoding="utf-8"))
v["spatial_staging"]["stream_path"] = {"azimuth": 20.0, "distance": 14.0}
v["spatial_staging"]["rain_leaves"] = {"azimuth": 0.0, "distance": 8.0}
v["keep_exact"] += ["stream_along_way", "rain_leaves_end"]
v["concept"] = "A dawn call heard across three places, with a stream flowing along the walk and a light rain on leaves and ground near the end."
json.dump(v, open(P + "direction/variation.json", "w", encoding="utf-8"), indent=2)
print("updated plan, brief, sheet and variation")
