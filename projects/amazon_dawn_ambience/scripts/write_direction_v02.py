#!/usr/bin/env python3
"""Write the separate v02 direction sheet for Amazon Dawn Ambience.

v1 (direction/direction_sheet.json) stays untouched: the gate reads the
first parseable direction/*.json alphabetically (cut_windows.read_sheet),
so this dated v02 sheet is documentation for the v02/v04 render until a
human promotes it. The `brief` here is a refined production brief written
from the user's raw requests and later listening corrections, never a
verbatim dump of raw chat wording.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)

sheet = {
  "title": "Amazon Dawn Ambience — v02: Place First, Instruments Beneath",
  "project": "Standalone 60-second ethereal listening piece (stereo + binaural)",
  "version": 2,
  "supersedes": "direction/direction_sheet.json (v1, ambience-only)",
  "status": "separate v2 sheet; v1 remains the gate-canonical sheet until promoted",
  "medium": "installation / deep-listening piece",
  "brief": (
    "A 60-second stream-bank dawn in the Brazilian Amazon at first light. "
    "The place leads: two running streams form a constant floor, earth and leaf-litter detail sit close, "
    "and a living cross-fade carries night animals down as dawn birds, chorus and cicadas rise. "
    "Wind appears only as soft, low-band passes between near-still air, never as continuous noise. "
    "Three sparse modelled instruments enter underneath the place and never lead it: a breathy dawn flute "
    "in long legato phrases low in its register, a solo bowed string thread that answers it from the opposite "
    "side, and single woody felt-piano strikes roughly every eleven seconds. Wordless choir colours sit "
    "above the canopy, quiet and organic. The acoustic changes by section — open, then dense, then a "
    "reflective cliff wall, then a darkened settle — and the flute and strings cross in space over the "
    "minute (right-to-left against left-to-right) so motion is heard in ordinary stereo and binaural. "
    "Deliver stereo and binaural only. Losses to avoid: chopped sustained notes, an abrupt ending, "
    "continuous wind, a forward pop lead, lyrics, or any instrument louder than the water."
  ),
  "audience": "A headphone or stereo listener seeking one minute inside an Amazon dawn; no story or score-following assumed, only place recognition",
  "purpose": "Hold the listener still at the water's edge while night loosens into dawn around them, with three quiet modelled instruments threading underneath the living place rather than in front of it",
  "point_of_view": "A stationary listener at stream level, ears open; forbids narration, a stepping-forward hero, a played beat, and any instrument event large enough to pull attention off the place",
  "job": [
    "Establish Amazon dawn within fifteen seconds: frogs and crickets loosening, a retiring owl, two streams running underneath",
    "Let the dawn chorus build beneath attention — songbirds, chorus and cicadas rising as night layers fall — never as a highlighted solo",
    "Keep wind soft, low-band and intermittent so it reads as passing air between stillness, never weather noise",
    "Introduce three modelled instruments smoothly under the ambience: flute phrases from 3 s, felt-piano strikes from 6 s, bowed strings from 17 s, all long and sparse so the place stays first",
    "Turn the room by section on the instrument stems (open 0-15 s, dense 15-35 s, cliff-echo 35-50 s, settle 50-60 s) through project-authored fx chains",
    "Cross the flute and strings in space during full dawn and let every sustained phrase release inside its own buffer, ending through an eight-second fade so the place continues past the cut"
  ],
  "story": "Stars fade over a stream bank: frogs quieten, the first birds wake the canopy, cicadas and chorus swell, three faint instruments cross in the air above the water, and morning settles without concluding.",
  "duration_s": 60.0,
  "in_point_s": 0.0,
  "out_point_s": 60.0,
  "ending": "tail_out",
  "feel": ["calm", "wonder", "hopeful", "dreamy"],
  "avoid_feel": ["synthetic", "robotic", "flat", "harsh", "tense"],
  "sections": [
    {
      "name": "first_light", "start_s": 0.0, "end_s": 15.0, "energy": 0.25,
      "action": "Still dark at the water; the night layer is loosening",
      "music": "Frogs, crickets and a retiring owl over two streams, one soft wind pass at 4-9 s; wordless voices enter quietly at 1.5 s, the dawn flute breathes its first long phrase from 3 s, and the woody felt piano strikes once at 6 s. Room: open.",
      "role": "place"
    },
    {
      "name": "chorus_rises", "start_s": 15.0, "end_s": 35.0, "energy": 0.5,
      "action": "First light reaches the canopy; birds start from several places",
      "music": "Songbirds enter and the dawn chorus ramps while frogs fall away, second wind window at 18-27 s; the dawn strings enter at 17 s from left-low-far as the room turns dense, the flute drifts toward centre-left, voices lift.",
      "role": "build"
    },
    {
      "name": "full_dawn", "start_s": 35.0, "end_s": 50.0, "energy": 0.65,
      "action": "Full dawn in the canopy, cicadas up, water constant",
      "music": "Full chorus and cicada peak, third wind window at 40-50 s, both streams running; flute and strings cross (strings right-high-near, flute settling left), piano strikes stay sparse underneath. Room: cliff-echo.",
      "role": "peak"
    },
    {
      "name": "morning_settles", "start_s": 50.0, "end_s": 60.0, "energy": 0.35,
      "action": "Nothing concludes; the morning simply continues",
      "music": "Levels ease down a few dB and no new layer enters; the last flute phrase releases inside its buffer from 52 s under an eight-second master fade. Room: settle.",
      "role": "button"
    }
  ],
  # (sections/hits are one canonical timeline, shared with the score's plan)
  "motifs": [
    {
      "name": "dawn bed (hook)", "first_at_s": 0.0,
      "shape": "the whole environment bed starts at once at low level: frogs, crickets, streams and a far owl under still air; no downbeat, no pulse",
      "returns": "cross-fades layer by layer (frogs down, birds/cicadas up) and is still running under the eight-second fade at 60 s"
    },
    {
      "name": "crossing lines (v02 instruments)", "first_at_s": 3.0,
      "shape": "dawn flute long legato phrase from the right (55 deg, high, far) drifting to the left (to -35 deg, lower, nearer) while dawn strings enter opposite from the left (-55 deg) and cross to the right (+40 deg); woody felt piano single strikes every ~11 s, never chorded",
      "returns": "the crossing is the development: each phrase returns at a new azimuth, elevation, distance and register, never copied; strings enter only from chorus_rises (17 s)"
    }
  ],
  "instruments": ["amazon_dawn", "ethereal_choir", "woody_felt_piano", "dawn_flute", "dawn_strings"],
  "avoid_sounds": [
    "continuous or high-band wind noise",
    "forward pop lead or lyrics",
    "close or loud animal calls",
    "harsh sibilance",
    "tongued or chopped sustained-note attacks (notes hard-gated at written duration)",
    "bright GM piano arpeggios or chord pads posing as ambience",
    "any instrument louder than the streams or masking the dawn chorus"
  ],
  "pulse": "none: ambience bed with sparse legato instrumental phrases; no beat, no groove. The 4/4 score bar at 60 bpm is a timeline only.",
  "tempo_bpm": [60, 60],
  "meter": {
    "plan": "4/4 at 60 bpm (score timeline only; no pulse is played)",
    "why": "The piece is an ambience bed with sparse sustained phrases; the bar never accents anything. 4/4 at a flat 60 bpm is used purely as the score clock that sections, gain curves and trajectories are timed against (59 beats plus pad = 60 s). Choosing an odd bar would change nothing audible and would fight the certified v04 timing, so the honest reason is timeline stability, not pulse.",
    "considered": [
      {"meter": "5/4 (3+2)", "rejected_because": "Suggests a leaning breath, but there is no played pulse to lean; changing the bar would only re-time sections and trajectories for no audible gain."},
      {"meter": "3/4", "rejected_because": "A rocking waltz pulse would invite a played beat the brief forbids (place first, no groove); the phrases are too long and sparse to rock."},
      {"meter": "6/8 or 12/8 sway", "rejected_because": "A sway belongs to a river-song or ritual brief; here the water is a constant bed, not a meter, and the instrument phrases cross the barline freely."}
    ]
  },
  "key": "D",
  "mode": "dorian",
  "energy": 0.45,
  "space": "amazon_dawn_ambience_room",
  "hits_at": [3.0, 6.0, 17.0, 35.0, 52.0],
  "hits": [
    {"t": 3.0, "kind": "musical", "sync": "soft", "sound": "dawn flute first long phrase enters from the right, low and breathy", "why": "first instrument event; envelope swells inside the buffer, no tongued attack"},
    {"t": 6.0, "kind": "musical", "sync": "soft", "sound": "woody felt piano first single strike, felt and woody, under the water", "why": "sparse low-mid strike; one note every ~11 s, never chords"},
    {"t": 17.0, "kind": "musical", "sync": "soft", "sound": "dawn strings enter left-low-far as the room turns dense", "why": "second crossing line enters opposite the flute; open room hands to dense at 15 s"},
    {"t": 35.0, "kind": "musical", "sync": "soft", "sound": "room turns to cliff-echo for full dawn; crossings pass near centre", "why": "section turn: dense hands to cliff (35-50 s); flute and strings have crossed sides by the settle"},
    {"t": 52.0, "kind": "musical", "sync": "soft", "sound": "last flute phrase releases smoothly into the eight-second master fade", "why": "no abrupt cut: the phrase ends inside its buffer and the fade carries the tail"}
  ],
  "mix_intent": {
    "hero": "amazon_dawn",
    "support": ["ethereal_voices", "dawn_flute_trk", "dawn_strings_trk", "woody_piano"],
    "sits_under": ["amazon_dawn"],
    "must_hear": [
      "river running from 0 s",
      "first birdsong by 15 s",
      "ethereal vocals soft, never lyrics",
      "howler roar distant before 35 s",
      "frog layer thinning by 35 s",
      "no wind louder than streams",
      "dawn flute phrase audible but under the chorus from 3 s, crossing right-to-left",
      "dawn strings thread from 17 s crossing left-to-right under the pad",
      "woody felt piano single strikes felt under the water, never a melody lead",
      "room visibly turning open, then dense, then cliff-echo, then settle across the four sections"
    ],
    "leave_free_hz": []
  },
  "loudness_lufs": -16.0,
  "true_peak_max": -1.5,
  "delivery": {
    "format": "wav", "sample_rate": 48000, "bit_depth": 24, "stage": "listening",
    "output_targets": ["stereo", "binaural"],
    "played_on": "headphones (binaural) and stereo speakers; no 7.1.4, AmbiX or Atmos deliverable"
  },
  "references": [
    "Terra firme stream-bank dawn chorus (niche partitioning: birds low band, insects high band)",
    "references/data/presets/environments/amazon_rainforest.json (shipped example, layer vocabulary only; its continuous canopy bed is what this piece deliberately does not copy)"
  ],
  "spatial_staging": {
    "amazon_dawn": {"azimuth": 0.0, "elevation": 10.0, "distance": 8.0, "space": "amazon_dawn_ambience_room"},
    "ethereal_voices": {"azimuth": 0.0, "elevation": 35.0, "distance": 9.0, "space": "amazon_dawn_ambience_room"},
    "woody_piano": {"azimuth": -18.0, "elevation": 8.0, "distance": 4.0, "space": "amazon_dawn_ambience_room"},
    "dawn_flute_trk": {"azimuth": 24.0, "elevation": 16.0, "distance": 6.0, "space": "amazon_dawn_ambience_room"},
    "dawn_strings_trk": {"azimuth": -28.0, "elevation": 20.0, "distance": 7.0, "space": "amazon_dawn_ambience_room"}
  },
  "immersive": {
    "enabled": True,
    "why": "Stereo and binaural only from the per_stem engine: heights are seated by role in the mix preset, and the three instruments carry true line trajectories that the per_stem stereo/binaural engine delivers into the rendered files.",
    "engine": "per_stem",
    "anchors": ["ethereal_voices above listener", "amazon_dawn bed"],
    "movers": [
      {"part": "dawn_flute_trk", "preset": "dawn_flute",
       "why": "first instrument voice; enters right-high-far and drifts left-lower-nearer so the dawn seems to walk past without a step",
       "path": "line: azimuth 55 to -35 deg, elevation 28 to 10 deg, distance 9.0 to 4.5 m over the ~60 s stem (~1.5 deg/s, limit 120 deg/s); doppler false"},
      {"part": "dawn_strings_trk", "preset": "dawn_strings",
       "why": "counter-line opposite the flute: the two lines cross in space during full dawn",
       "path": "line: azimuth -55 to 40 deg, elevation 12 to 30 deg, distance 8.0 to 5.0 m over the stem (~95 deg/60 s); doppler false; enters 17 s"},
      {"part": "woody_piano", "preset": "woody_felt_piano",
       "why": "sparse strikes land slightly moved, a whisper of approach under the water",
       "path": "line: azimuth -30 to 22 deg, elevation 6 to 14 deg, distance 5.0 to 3.5 m; doppler true (harmless on short strikes)"}
    ],
    "height": {"environment": 40, "pad": 30, "vocal": 30, "texture": 15},
    "room_changes": [
      {"at_section": "chorus_rises", "why": "room turns dense: shorter, closer reflections under the rising chorus (amazon_dawn_room_dense on flute/strings stems, 15-35 s)", "transition_s": 0.0},
      {"at_section": "full_dawn", "why": "room turns cliff-echo: a reflective far wall opens behind the full chorus (amazon_dawn_room_cliff, 35-50 s)", "transition_s": 0.0},
      {"at_section": "morning_settles", "why": "room settles: tail shortens and darkens as levels ease (amazon_dawn_room_settle, 50-60 s)", "transition_s": 0.0}
    ],
    "must_hear": [
      "river running throughout",
      "ethereal oo/oh vocals soft from ~16 s",
      "distant howler roar before chorus peaks",
      "earth floor felt more than heard",
      "flute crossing right-to-left under the chorus",
      "strings crossing left-to-right opposite the flute",
      "room opening, densening, cliff-echoing and settling by section"
    ],
    "deliverables": ["stereo", "binaural"],
    "notes": "Layers in presets/environments/amazon_dawn.json; choir in presets/vocals/ethereal_choir.json; instruments in presets/instruments/{woody_felt_piano,dawn_flute,dawn_strings}.json (all modelled synth: instrument/2). Dynamic rooms are project-authored timed fx chains in presets/fx/amazon_dawn_room_{open,dense,cliff,settle}.json written into the mix preset fx table for synth:dawn_flute/synth:dawn_strings (woody piano uses amazon_dawn_woody_glue). Trajectories are line-form only (per_stem). Mixer-UI note: scenes/paths preview only on the ambisonic (hoa_bus) route (mixer-ui/api/motion.py route()); this per_stem stereo+binaural mix previews static in the 3D stage although the rendered WAVs deliver the trajectories."
  },
  "focus": "environment",
  "intent": {"emotions": ["calm", "wonder"], "registers": ["natural"], "scenes": ["establish"], "tensions": [], "avoid": ["tense"]},
  "piece_type": "amazon_dawn_ambience",
  "gate_reason": "effects_only clone for the bed, with sparse modelled melody parts under it; the place carries the piece (focus: environment) so note rows stay advisory while level/layer rows judge the bed",
  "instrumentation": {
    "why": "Three modelled instruments enter smoothly under a place that must stay first — a breath (flute), a bowed thread (strings) and sparse felt strikes (piano) — plus the wordless voices and the env bed itself. Every instrument is an authored synth: preset (instrument/2 physics), never a bare GM program, so attacks can be smoothed and envelopes shaped inside the note.",
    "parts": [
      {"part": "amazon_dawn", "track": "amazon_dawn", "preset": "presets/environments/amazon_dawn.json",
       "backend": "env:amazon_dawn (effects_only bed; rendered as stems/components per layer)", "role": "environment",
       "why": "the place itself: stream-bank dawn, frogs/crickets/owl cross-fading to birds/chorus/cicadas, wind only in three soft windows. Carries the piece; everything else sits under it.",
       "articulations": ["full-length bed note (full_length)"],
       "range": "layered species calls + streams + earth floor, seated by per-layer azimuth/distance in the preset"},
      {"part": "ethereal_voices", "track": "ethereal_voices", "preset": "presets/vocals/ethereal_choir.json",
       "backend": "vocal engine (formant synthesis, layered choir; no samples)", "family": "vocal", "role": "pad",
       "why": "wordless oo/oh above the forest (az 0, el 35, 9 m); kept soft and organic (preset gain -8.5 dB, breathier, per-layer vibrato varied, cohesion lowered) so it colours the canopy without lyrics or a lead.",
       "articulations": ["legato oo/oh swells"],
       "range": "score pitches 62-76 over 8 notes (paired dyads), velocities 38-54"},
      {"part": "woody_piano", "track": "woody_piano", "preset": "presets/instruments/woody_felt_piano.json",
       "backend": "synth:woody_felt_piano (instrument/2 modelled keys; INVENTED felt voicing of shipped piano physics)", "family": "keys", "role": "melody",
       "why": "sparse single strikes melting into pad and water: one note every ~11 s (6, 18, 29, 41, 52 s), low-mid register, never chords. Tone glue lives in presets/fx/amazon_dawn_woody_glue.json, not the synth.",
       "rejected": [
         {"instrument": "warm_piano (GM piano example in this project)", "because": "bright arpeggiated GM piano in a hall at 2 m would read as a pop instrument and fight the water; the modelled felt voicing can be darkened, banded and decay-shortened per register."},
         {"instrument": "acoustic_bass (GM cello example)", "because": "a close bass foundation would pull the piece toward a groove; the brief has no pulse and the streams already are the floor."}
       ],
       "articulations": ["single felt strikes, no chords"],
       "range": "MIDI 45-57 in score (preset range 36-64); velocities 34-38"},
      {"part": "dawn_flute_trk", "track": "dawn_flute_trk", "preset": "presets/instruments/dawn_flute.json",
       "backend": "synth:dawn_flute (instrument/2 modelled blown_reed, air-jet physics)", "family": "blown_reed", "role": "melody",
       "why": "the first smooth instrument voice in: long breathy legato phrases kept low (62-69 in score, below the pad top and bird band) so it threads under the chorus instead of leading it. Per-voice gain curve swells/releases inside the buffer so sustained notes never chop at the written duration.",
       "rejected": [
         {"instrument": "lead_flute (GM flute example in this project)", "because": "a GM program at 1.4 m in a hall with breath-dynamics humanize cannot give the slow 0.35 s jet attack + envelope curve that fixed the abrupt cut-offs, and its bright band would crowd the birds."},
         {"instrument": "dawn_strings for this line", "because": "the strings already carry the counter-crossing from 17 s; doubling the opening phrase on bowed tone would thicken the texture before the chorus rises."}
       ],
       "articulations": ["legato long phrases (6 notes, 6.6-9 s each)"],
       "range": "MIDI 62-69 in score (preset range 62-79); velocities 32-42"},
      {"part": "dawn_strings_trk", "track": "dawn_strings_trk", "preset": "presets/instruments/dawn_strings.json",
       "backend": "synth:dawn_strings (instrument/2 modelled bowed violin physics)", "family": "bowed", "role": "melody",
       "why": "the counter-line: a solo high bowed thread entering at 17 s opposite the flute, crossing left-to-right while the flute crosses right-to-left. Long soft bows, one pitch per phrase, never a section.",
       "rejected": [
         {"instrument": "acoustic_bass / cello foundation", "because": "a low bowed foundation implies harmony-as-groove; the pad already holds the harmony and the strings must stay a singing thread above the flute."},
         {"instrument": "GM strings pad", "because": "a section pad would widen into a bed and mask the chorus; a solo modelled line with lowered bow noise stays one thread."}
       ],
       "articulations": ["legato very long bows (4 notes, 11-11.5 s each)"],
       "range": "MIDI 69-81 in score (preset range 67-84); velocities 32-38"}
    ],
    "vocabulary": ["legato", "tenuto", "breathy attack swell inside the note", "sparse single strikes (piano)"]
  },
  "expression": {
    "sonic_picture": "First ten seconds: a stream bank before sunrise, frogs and crickets loosening, water underneath, one breathy flute phrase and a single felt piano strike threading through. By full dawn the chorus and cicadas are up, voices float above, flute and strings have crossed in space, and the room has turned to cliff echo. The last minute of light settles without concluding.",
    "performer": "No virtuoso is present: the flute breathes long legato phrases with slow swells, the strings bow one pitch per phrase, the piano strikes single felt notes sparsely, and wordless voices swell oo to oh. Attacks are softened inside each note so nothing tongues, chops or leads. Rests between phrases are part of the playing and the room tail fills them.",
    "producer_moves": "The producer work is in the presets, not the mix bus: section-timed room chains (open, dense, cliff, settle) on the flute and strings stems, a woody glue chain on the piano, per-voice envelope curves that release inside the buffer, an eight-second master fade out, and gentle 3-8 kHz dynamic polish under the limiter. One corrective law per part and no second room on recorded layers.",
    "anti_generic": "The generic version of this brief is a pink-noise wind bed at one level under chirps and a pad chord with a GM piano arpeggio. What stops it: wind only in three soft windows, a living cross-fade of species layers, three modelled instruments with shaped attacks crossing in space, and rooms that turn by section.",
    "cues": [
      {"section": "first_light", "arousal": "low", "mode_register": "dorian, low-mid", "tempo_trend": "steady, timeline only", "dynamics": "pp", "articulation": "legato breathy phrases, sparse felt strikes", "timbre": "dark, woody, water under everything"},
      {"section": "chorus_rises", "arousal": "low-medium", "mode_register": "dorian, mid", "tempo_trend": "steady, timeline only", "dynamics": "p to mp", "articulation": "long bows enter, flute phrase crosses", "timbre": "dense room, chorus rising under the lines"},
      {"section": "full_dawn", "arousal": "medium", "mode_register": "dorian, mid-high", "tempo_trend": "steady, timeline only", "dynamics": "mp", "articulation": "crossing legato lines peak and release", "timbre": "cliff-echo room, cicadas and chorus widest"},
      {"section": "morning_settles", "arousal": "low", "mode_register": "dorian, settling", "tempo_trend": "steady into fade", "dynamics": "p easing down", "articulation": "last phrase releases inside its buffer", "timbre": "settle room, tail darkens into the fade"}
    ],
    "theme": {
      "contour": "the bed cross-fades up while two instrumental lines cross in space and settle",
      "interval_character": "mostly steps in dorian phrases; piano strikes outline the harmony sparsely",
      "rhythm_cell": "very long legato notes with rests; single strikes every ~11 s",
      "why_memorable": "the flute/strings crossing is heard before it is understood: the dawn walks past",
      "variation_plan": "each phrase returns at a new azimuth, elevation, distance and register; nothing is copied"
    }
  },
  "harmony_plan": [
    {"section": "first_light", "pedal": True, "why": "D dorian pedal held by pad dyads and piano strikes; the place, not a progression, is the subject"},
    {"section": "chorus_rises", "pedal": True, "why": "same pedal, voices and strings rise in register while the chorus enters; tension comes from density and space, not modulation"},
    {"section": "full_dawn", "pedal": True, "why": "pedal at its widest voicing; the crossing lines provide motion without a chord change"},
    {"section": "morning_settles", "pedal": True, "why": "pedal thins and fades; no cadence because the place continues past the cut"}
  ],
  "video": {
    "enabled": False, "source": None, "fps": None, "cuts": [], "cut_source": None,
    "cut_sync": {"early_ms": 45, "late_ms": 125},
    "dialogue": {"present": False, "duck_db": -9.0, "snr_min_db": 15.0},
    "master_profile": None, "deliverable": None, "preset": "default",
    "notes": "music-only piece"
  },
  "notes": (
    "v2 supersedes v1 for instrument usage, dynamic rooms, trajectories and the eight-second ending; "
    "v1 remains the gate-canonical sheet (first parseable direction/*.json) until a human promotes this file. "
    "fx_plan refresh: amazon_dawn env stem dry (already spatialised per layer); ethereal_voices theatrical chain in the mix preset plus preset reverb; "
    "woody_piano amazon_dawn_woody_glue 0-60 s; synth:dawn_flute and synth:dawn_strings amazon_dawn_room_open 0-15 / dense 15-35 / cliff 35-50 / settle 50-60; "
    "@pad amazon_dawn_pad_thin 28-56 s; @environment tilt -2.4 dB at 4 kHz; mastering.fx amazon_dawn_soft_polish 0-60 s (shallow gate denoise stand-in, honestly labelled - no true STFT denoiser exists in the engine). "
    "This brief is a refined production brief distilled from the user's raw requests and later listening corrections; it is not a verbatim copy of raw chat wording."
  )
}

out = os.path.join(PROJ, "direction", "direction_sheet_v02.json")
with open(out, "w", encoding="utf-8") as fh:
    json.dump(sheet, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
print("written", out)
