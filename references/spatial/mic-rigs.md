# Microphone rigs: one orchestra, one stage, real microphones

A film orchestra sounds like one orchestra because every player sits in one room and the same microphones hear all of
them. The scoring stage does that in the engine: each part gets a seat in metres, and a microphone rig hears every
seat with real distances, arrival times, polar patterns and air loss (`scripts/mix_engine/mic_rig.py`).

The orchestra always plays on the stage. Where the story takes place (a sea battle, a forest) goes into the environment
and sound-design parts, not into the orchestra's room.

## Choosing, per piece

Every score says how it is miked. The preflight row `preflight.mics` (`scripts/mics_gate.py`) stops the render until it
does:

```json
"space": "scoring_stage",
"mics": {"rig": "decca_tree_scoring",
         "why": "full orchestra; tree at 3.2 m over the podium, outriggers 6 m apart, spots 1.5 m from each section"}
```

- `rig`: a `mic_rigs` preset (shipped: `decca_tree_scoring`, `spaced_pair_chamber`; or the project's own).
- `why`: one line on why this rig, these distances and these heights suit the piece. Required.
- Optional overrides on the score: `mics` (the whole microphone list), `spots`, `seating`, `stage`.

No stage at all, on purpose (a synth piece, a sound-design cue):

```json
"mics": false, "mics_reason": "an electronic pulse piece; nothing in it is played in a room"
```

One part off the stage inside an orchestral cue: put `"mics": false, "mics_reason": "..."` on that track. It is
panned dry.

A score with no `mics` at all is an older project: it warns and keeps the old stereo placement.

## What the gate checks

It checks that the choice is written down and physically possible, never whether it is to anyone's taste:

- a rig is named (not `CHOOSE`) and `why` is filled in;
- every microphone has x, y, z and a known `mic_models` preset;
- heights 0.3-8 m; a Decca tree's left-right spacing 0.5-3 m; outriggers wider than the tree;
- 1-40 microphones; gains -40 to +12 dB; pans -1 to 1;
- spots 0.2-5 m from the player and 0.3-6 m high;
- every microphone and every `stage_xy` on the stage;
- `mics: false` (score or track) always has a reason.

A part with no seat warns: give it `"spatial": {"stage_xy": [x, y]}`.

## Coordinates

Metres. Origin on the floor at the conductor's podium; x to the right as seen from the podium, y towards the back of the
orchestra, z up. A microphone's `aim_deg` is the horizontal direction it faces (0 = at the orchestra), `tilt_deg` how far
it is tipped down.

## The shipped rigs

| Rig | Main pickup | Spots |
|---|---|---|
| `decca_tree_scoring` | Three M 50-type omnis at 3.2 m (L/R 2 m apart, centre 1.5 m forward), two MK 2S outriggers 6 m apart | Cardioid 1.5 m from each section, 2.2 m high, -12 dB, time-aligned to the tree |
| `spaced_pair_chamber` | Two MK 2S omnis 1.6 m apart at 2.8 m | Cardioid 1.2 m, -14 dB |

Spots by kind of instrument, in every shipped rig:

- `hybrid:` instruments get a cardioid closer in (1.2 m, 1.8 m high, -9 dB).
- Invented instruments (`"invention": true`) get an omni at 1 m, because they have no known front.
- Electronic parts get no spot.

The same defaults exist for modelled instruments' own arrays as `mics` presets `hybrid_body` and `invented_object`
(`mic_array.setup`).

## Microphone models

`mic_models` presets give each microphone's pattern as an omni share A per band (below 1 kHz, 1-4 kHz, above 4 kHz),
with sensitivity = A + (1 - A) cos(angle), plus an on-axis lift:

- `neumann_m50`: pressure capsule in a 40 mm sphere, omni in the lows and gradually directional above about 2.7 kHz.
- `schoeps_mk2s`: omni with a slight frontal lift.
- `cardioid_sdc` and `omni_pressure`: the ideal patterns.

The published facts and the starting values are marked in each file.

## Sources

`references/data/acoustics/sources.json` lists every source with its licence: the Neumann and Schoeps specification
pages, the Decca tree article, the AIR Lyndhurst paper, and two freely licensed measured halls (Detmold, CC BY 4.0;
OpenAIR Jack Lyons Concert Hall, CC BY 4.0).

The measured responses are not shipped. To use one, download it on your own computer and follow
`measured-rooms.md` section 1, keeping its `source` and `licence`.

## Setting up a project

```powershell
python scripts/helpers/setup_hollywood.py --project projects/<name> --stage decca_tree_scoring
```

This copies `scoring_stage` into the project and sets `space` and `mics.rig` in every score. `mics.why` is left empty for
you to write.

New projects from `setup_project.py` start with `"mics": {"rig": "CHOOSE", "why": ""}`.
