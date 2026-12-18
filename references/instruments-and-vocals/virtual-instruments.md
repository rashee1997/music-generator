---
title: Virtual instruments the bank does not have
summary: An instrument declared as data (exciters, resonator chains, velocity laws, vibrato, registers), how to write one in JSON, and how to seat it so it sounds modelled rather than retro.
tags: [instrument, synthesis, modal, preset, synth, chain, vibrato, velocity]
load_when:
  - the brief names an instrument the bank does not have
  - choosing between a GM program, an SFZ library, a clone and a modelled instrument
  - writing or editing a `synth:` preset
  - a synthesised part sounds piercing, robotic or like a toy
---

# Virtual instruments the bank does not have

A General MIDI bank has no handpan, no glass harmonica, no Cristal Baschet, no theremin and no sarangi. An SFZ library may not
carry one either, and there may be no recording to clone. What is left is the instrument as data: what sets it in motion, which
partials ring, how long each lasts, what body colours them, and what the player does while the note is held. That is modal
synthesis (Adrien 1991; van den Doel, Kry and Pai 2001), and `scripts/instrument_synth.py` renders it from a preset.

This is **not** a neural clone. DDSP and its descendants need minutes of training audio and a GPU; they reproduce a recorded
performance. A preset needs measured numbers and nothing else, and it reproduces the *family* - a violin, not one maker's
violin. Say which model played.

There is **no catalogue**. The engine names no instrument; every one is a JSON file in
`references/data/presets/instruments/` (shipped) or `<project>/presets/instruments/` (the project's own, deep-merged over the
shipped one of the same name). `instrument_synth.py laws` prints the whole declarable space.

## Custom instruments are primary

`knowledgebase/world_instruments_db.md` (generated from `world_instruments_db.json`) lists instruments from eight regions with the `instrument/2` recipe for each. For one marked
`native_instrument_2` or `waveguide_required`, scaffold the preset (`python scripts/helpers/validate_world_instruments.py --scaffold <id>`; it never overwrites a shipped preset), play it as
`synth:<id>`, and let the **mic array** (`performance.mic_array`: simulated close, stage and room microphones) place it in a space. The bank sound is the fallback or a layer under it,
because a one-layer GM sample is dry and the same note every time. `closed_loop_future` entries are played by their approximation and the report says so. Every number in a scaffolded preset
is a starting value of its mechanism, not a measurement of one instrument: measure a recording before presenting it as the instrument.

## Hybrid and invented instruments (`hybrid:<name>`)

A model has velocity, takes and a placed room but no recorded body; a SoundFont program has a body but is dry and repeats; a recorded SFZ library (VSCO 2 CE and the
like) has velocity layers and a real room but no modelled physics. A **hybrid** plays the same written part through two or more of those back-ends and sums them into
ONE stem (`scripts/rendering/hybrid.py`, with `scripts/hybrid.py` retained as a legacy import; presets in `references/data/presets/hybrids/` or `<project>/presets/hybrids/`), so the mix, the gate and the score see one instrument.
Use it for an instrument that does not exist: a bowed glass over a cello, a flute that breathes a choir, a handpan with a music-box tick. Use it just as often to
fix what one back-end lacks: a model's continuous velocity under a recorded library whose layers step, or a recorded attack under a dry body.

```json
{"character": "...", "invention": true, "sustain": true, "range": [36, 96],
 "layers": [{"name": "glass", "source": "model", "instrument": "glass_harmonica", "gain_db": -2, "pitch_range": [60, 96], "why": "..."},
            {"name": "body",  "source": "sf2",   "instrument": "cello", "gain_db": -5, "hpf_hz": 60, "why": "..."}],
 "sources": ["the physics each model layer rests on"]}
```

A layer is a `model` (any `instrument/2` or `modal/1` preset, played as `synth:<name>`, through the mic array), an `sf2` (a General MIDI name) or an `sfz`
(a recorded library: `library` names an `sfzlib` preset and `instrument` one of its instruments, so the library's `articulations` map picks the patch per note `art`, or a
`patch` names one patch directly). Per layer: `gain_db`, `transpose`, `delay_ms`, `hpf_hz`, `lpf_hz`, `velocity_scale`, `pitch_range`, and a `why`. A hybrid must have at
least two layers of DIFFERENT kinds, a `sources` list and a reason per layer, or `presets.py validate` and the project gate refuse it; an sfz layer must name a library
and instrument the registry knows. Every layer plays the same humanized performance (the same seed), so they move like one player. A hybrid carrying an sfz layer resolves
`recorded_wet` in `part_profile`: the recorded room is part of the stem, and the mixer scales its send the same way it does for a plain VSCO part. Seven ship: `glass_cello`,
`breath_choir`, `steel_music_box`, `ember_santoor`, `bowl_pad`, `glass_celesta`, `rail_marimba`, built on two invented models, `rail_harp` and `glass_santoor`. Four put a world-instrument model on a VSCO 2 CE recording: `breath_flute`
(shakuhachi breath on the flute), `gamelan_glock` (a bonang under the glockenspiel), `buzz_marimba` (a balafon's buzz) and `ney_clarinet`; they need the
library's `woodwinds` or `percussion` part (`sfz_libs.py get vsco2_ce --part woodwinds,percussion`). An invented
model is declared an invention in its summary and notes; its decay times and stiffness are starting values for the sound, never measurements of an object. A hybrid is a
stem, not a recording of a real instrument, and the report says which layers played and which backend each used.

## Choose the source, in this order

| The brief wants | Use | Why |
|---|---|---|
| An instrument in the world-instruments database | `synth:<id>` (scaffolded), through the mic array | modelled velocity, takes and a placed room; a sampled one is dry and repeats |
| A sound a bank already has, played normally, that the database does not cover | GM program, or SFZ if the brief says "real samples" | the sampled instrument is more lifelike than a model of a mechanism nobody researched |
| A recorded line whose velocity layers step, or that needs a smooth sustain / glide over it | `hybrid:` with an `sfz` layer under (or a `model` under) a recorded part | the model fills the gaps the library's layers leave; the library keeps the attack and the room |
| A specific recording's character | `clone_instrument.py` (sampler or harmonic) | the measured spectrum of that instrument |
| A sound no bank has, with measured physics published | `synth:<name>`, a shipped or project preset | the mode ratios are the instrument |
| A sound only the piece imagines | a project preset built from a similar instrument's declared as an invention | a model can be a new instrument; say it is one |

A piece may use both: a modelled handpan doubled by a real marimba, a glass harmonica under a string pad. Layering a model with
one real section is what stops it reading as a plugin.

## The engine, in one paragraph

Each note is rendered as one or more **voices**. A voice is `exciter -> resonator stage 1 -> stage 2 -> ... -> level`, where the
level is its `gain_db`, the velocity laws and an optional control shape. Voices are summed. Then the note is level-shaped by the
instrument's own velocity law, gated at its release (a held instrument) and ramped at both edges. Nothing in that chain is
instrument-specific.

The modules live in `scripts/instrument_engine/`: `schema.py` (what may be declared and every refusal), `preset.py` (lookup,
registers, sustain), `excite.py`, `resonate.py`, `render.py`, `legacy.py` (the frozen `modal/1`), `sfz.py`, `cli.py`.
`scripts/instrument_synth.py` is the facade and re-exports them.

## The preset

```json
{"kind": "instrument", "name": "violin", "engine": "instrument/2",
 "range": [55, 100], "sustain": true, "velocity": {"level_exp": 1.15},
 "voices": [
   {"name": "string",
    "excite": {"kind": "periodic", "f0": "note", "harmonics": 26, "noise_mix": 0.02, "attack": 0.02, "jitter": 0.004},
    "resonators": [{"kind": "modal", "law": "string", "f1": "note", "n": 16, "t60": 0.2,
                    "damp_exp": 0.2, "gain_exp": 0.0, "strike_spread": 0.03},
                   {"kind": "formant", "formants": [[290, 300, 1.0], [900, 2500, 0.55], [3000, 2200, 0.95]]}],
    "events": {"kind": "continuous"},
    "vibrato": {"hz": 5.6, "cents": 18, "delay_s": 0.22, "ease_s": 0.3},
    "velocity": {"brightness": 0.3}},
   {"name": "bow", "gain_db": -30.0,
    "excite": {"kind": "noise", "color": "pink", "band": [1800, 9000], "attack": 0.02},
    "resonators": [{"kind": "bandpass", "band": [1500, 9000], "order": 2}],
    "events": {"kind": "continuous"}, "velocity": {"soft_gain_db": 8.0}}],
 "sources": ["Wolfe (UNSW), 'The bowed string'", "Fletcher & Rossing (1998)"]}
```

| Key | What it decides | A wrong value sounds like |
|---|---|---|
| `excite.kind` | `impact` (struck), `friction` (rubbed), `periodic` (bowed, blown, electronic), `noise` (air), `burst` (a knock) | an impact on a bowed instrument clicks; a periodic source on a drum is a siren |
| `resonators[]` | the partials and the body, in signal order | one stage where a body was needed is a bare plate; a body before the string is a filter on nothing |
| `modal.law` / `ratios` | `string` (all harmonics), `tube_closed` (odd only), `bar`, `membrane`, `power`, `free` with your own list | a harmonic series on a bell is a sine chord, not metal |
| `modal.t60` / `t60_at_hz` | how long the fundamental rings; `t60_at_hz` makes the decay follow the note (a struck bar's T60 is inverse to frequency) | too short is a click; a constant T60 across the register is a synth, not a bar |
| `modal.damp_exp` | how much faster the upper modes die | `0` rings metallically forever |
| `modal.gain_exp` | how quiet the upper modes are — with an impact the bank *is* the spectrum; with a periodic source set it near 0 and let the source's harmonic count shape the tone | a double roll-off sounds thin and dull |
| `modal.strike_spread` | how much one strike differs from the next | `0` is the same sample twice: the MIDI tell |
| `formant.formants` | a fixed body: `[[hz, bandwidth, gain], ...]`; it does not transpose | no body is a thin, toy sound; too narrow a body is a set of pipes |
| `events.kind` | `continuous` (held until released) or `single` (its own decay) | a struck note cut at its written length; a held note that never stops |
| `velocity.brightness` | a louder note is brighter (upper modes lifted / more harmonics) | a loud note that is only louder is a volume knob |
| `velocity.soft_gain_db` | a layer louder when played softly (bow hair, breath) | a breath layer that swells at forte, which no player does |
| `velocity.tau_shorten` | a harder strike has a shorter contact | every hit the same colour |
| `vibrato` | `hz`, `cents`, `delay_s`, `ease_s`: a player's vibrato arrives after the attack | vibrato from the first millisecond reads as a synth pad |
| `registers` | per-register overrides of any voice key (`from`, `to`, `voices: {name: {...}}`, `why`) | a 16-partial bank that aliases above E6; one inharmonicity for a whole piano |
| `sustain` | whether the note holds until released | a pad that decays, a bell that stops |
| `sources` | where the numbers come from; `check` refuses a preset with none | an uncited ratio is a guess dressed as physics |

`"note"` is allowed anywhere a frequency is expected (`f1`, `f0`, `am_hz`, `slip_hz`) and means the written pitch of the note
being rendered. A numeric `f0` on a periodic source is a reference frequency: the engine scales it to the note.

## The playable layer: zones, envelopes, filter, LFOs, mod matrix, macros

The physics makes the sound; `instrument_engine/shaping.py` is what a player of a commercial instrument shapes it with afterwards,
in a sampler's order (pitch → filter → amp → pan). Every block is optional per voice, and a voice that declares none of them renders
sample for sample as before. The Instrument designer draws each one as a control (knobs, a draggable envelope, the filter's curve,
the LFO's shape, a key × velocity mapping) from `shaping.ui_spec()`, which holds every range, unit and default.

```json
{"name": "string", "excite": {...}, "resonators": [...], "events": {"kind": "continuous"},
 "keys": [48, 84], "key_fade": 6, "vels": [30, 127], "vel_fade": 20, "tune_cents": -4, "pan": -0.2,
 "amp": {"attack": 0.04, "decay": 0.5, "sustain": 0.7, "release": 0.6, "curve": 0.5},
 "filter": {"type": "lp", "slope": 24, "cutoff_hz": 900, "resonance": 0.3, "key_track": 0.5, "vel_track": 2,
            "env_amount": 3, "env": {"attack": 0.01, "decay": 0.4, "sustain": 0.2, "release": 0.4}},
 "lfos": [{"shape": "triangle", "hz": 5.2, "delay_s": 0.3, "fade_s": 0.4}],
 "mods": [{"source": "lfo1", "target": "cutoff", "amount": 0.4}, {"source": "velocity", "target": "gain", "amount": 6}]}
```

| Key | What it decides |
|---|---|
| `keys` / `vels` + `key_fade` / `vel_fade` | the voice's zone (Kontakt zones, Falcon keygroups): outside it the voice is silent, or fades out with an equal-power curve over the fade width, so two voices can hand a note to each other |
| `tune_cents`, `pan` | a fixed detune of the voice (the source is built on the detuned pitch) and its place in the pair |
| `amp` | a DAHDSR envelope (`delay`, `attack`, `hold`, `decay`, `sustain`, `release`, `curve` 0 linear .. 1 exponential); the release rings past key-up and the note's tail is extended by it |
| `filter` | a state-variable filter (Simper/Zavalishin TPT, stable under per-sample modulation; Rust `svf_mod_f64`, numpy fallback): `lp` / `hp` / `bp` / `notch`, 12 or 24 dB, `cutoff_hz` at C4 and velocity 0, `key_track` (1 = follows the note), `vel_track` and `env_amount` in octaves, its own `env` |
| `lfos` | up to two: `sine`, `triangle`, `saw`, `square`, `sh`; `hz`, `delay_s`, `fade_s`, `phase` (absent = a different phase every note) |
| `mods` | up to eight `{source, target, amount}`: sources `lfo1`, `lfo2`, `amp_env`, `filter_env`, `velocity`, `key`, `random` (per note); targets `pitch` (cents), `cutoff` (octaves), `resonance`, `gain` (dB), `pan` |

On the preset (models and hybrids), `macros` are up to eight named 0..1 knobs, each setting up to eight parameters between their own
two values: `{"name": "Brightness", "value": 0.6, "targets": [{"path": "voices.string.filter.cutoff_hz", "min": 400, "max": 6000}]}`.
A path names a voice or layer by index or by name. Macros are applied before the preset is checked or rendered, so the knob's
position is what plays. A model preset may also carry an insert chain, `fx` (the same `fx_engine` chain a hybrid or a mix preset
carries), which the mixer runs on the part's stem and the designer's audition plays. A hybrid layer has `pan` (constant power) and
`mute` (kept in the preset, plays nothing).

## Project level

A project model is a file at `<project>/presets/instruments/<name>.json` with `engine: instrument/2` and its own `voices`;
writing one is copying a shipped preset and editing it (there is no scaffold command for a model, because a starting point would
be an uncited instrument). A project file of the same name merges over the shipped one key by key, so a piece can change one
number without copying the physics, and the render's `[preset]` line says which file supplied it. `presets.py scaffold
instruments` writes a different file - the General MIDI facing preset (which program plays, where it sits) - and the engine
refuses a file with no `voices` when a track says `synth:<name>`, rather than rendering silence.

## Seat it, or it sounds synthetic

1. **Register.** Keep the top mode under about 8 kHz. Write the part where the model is comfortable (`range`) and transpose the
   line, not the preset.
2. **Space.** A dry model is a plugin. Give it the piece's room, a real distance and a little early reflection.
3. **One real partner.** Double it with a sampled instrument or a voice at low level: the model supplies the attack and the
   tuning, the real section supplies the room and the noise.
4. **Velocity, not volume.** Write dynamics as velocities: the preset's velocity laws are what a harder strike or blow does.
5. **Do not EQ a model into shape.** If it is piercing, the top mode is too loud or too high: lower `gain_exp`, drop the top
   ratio, or move the line down.

## A string course: `kind: "waveguide"`

A modal bank rings like a bar or a bell. A struck wire string is better modelled as a loop: `resonators: [{"kind": "waveguide", ...}]` renders a
**course** of unison strings (`sound_model.waveguide_course`) with an exact-pitch delay line, string stiffness (`stiffness`, -0.25..0), a
velocity-dependent loss (a harder strike is brighter), the strike position (`strike_ratio`, a comb on the exciter), symmetric unison detune
(`strings` 1..4, `detune_cents`) and a mallet roll of 0.25-0.85 ms between strings, and a hard strike's pitch rise (`pitch_droop_cents`, velocity-scaled).
`f1: "note"` puts it on the written pitch; `t60` / `t60_at_hz` / `decay_scale` set the decay. Every number is a preset key with a range
(`instrument_synth.py laws`); the shipped `santoor.json` is the worked example, and its body modes and detune are **starting values, not measurements**.
The loop is compiled with numba when it is installed and runs as plain Python when it is not (`scripts/mixing/jit_compat.py`; `MUSICGEN_NO_JIT=1` forces the fallback).
Facts, laws and limits: `knowledgebase/sound-design/waveguide-strings.md`. A waveguide has no key-off sample and no microphone positions (AGENTS.md section 1).

## Limits, stated

- A model is not the instrument: no player, no maker's voicing, no recorded room, no nonlinear coupling (a wolf note, a cymbal's
  wash, brassiness past the brightness law). `knowledgebase/sound-design/modal-synthesis-limits.md` has the full list.
- The engine publishes no listening test. Nothing here was auditioned; the numbers are the evidence.
- A smooth impact pulse reaches about 1/tau, so `tau` is set for the spectrum a part needs, not from the contact time a
  measurement reports. A sustained model speaks in about `t60/6.9`, so attack and ring are two ends of one number.
- A note's slide (`gl` cents, `gs` seconds: a meend, a bent string, a heel pressed on a head) is a variable-rate read of the rendered note (`instrument_engine.render.glide`, the sampled path's law `cents * (1 - t/gs)^2`): every partial and the body move together, the attack stays put. It cannot move one body formant on its own. A struck or plucked note marked with an articulation of `performance.damping` (`damped`, `staccato`, `palm`, `muted`) is stopped by hand: its ring dies with `release_t60_s` from its end. The humanizer carries `gl`, `gs` and `art` to the model; a bare `damp: true` is not carried.
- The SFZ export (`export-sfz`) is a sampled snapshot for another renderer, not a licence to call it the real thing.
- `modal/1` (the two presets shipped before `instrument/2`) is frozen and still renders: a project that already sounds a certain
  way must not change because the engine grew a format.

## Sources

- Adrien, J.-M. (1991). *The missing link: modal synthesis.* In *Representations of Musical Signals*, MIT Press.
- van den Doel, K., Kry, P. G. and Pai, D. K. (2001). *FoleyAutomatic.* SIGGRAPH 2001.
- Fletcher & Rossing (1998), *The Physics of Musical Instruments*; Rossing (2004), *Acoustics of percussion instruments*.
- Smith (CCRMA), *Physical Audio Signal Processing*; Jaffe and Smith (1983), *Extensions of the Karplus-Strong plucked-string algorithm*; Van Duyne and Smith (1994), stiffness dispersion by an all-pass.
- Wolfe (UNSW) pages for clarinet, brass, flute and the bowed string; Moore (2018), *The Acoustics of Brass Musical Instruments*.
- Full research note: `reports/research_instrument-physics.md`. Facts: `knowledgebase/sound-design/instrument-acoustics.md`,
  `knowledgebase/sound-design/unconventional-instruments.md`, `knowledgebase/sound-design/modal-synthesis-limits.md`.

## Modular DSP Grid (`grid/1`)

Arbitrary node-and-cable DSP graphs (`osc_sin`, `osc_saw`, `svf_lp`, `add`, `mul`, `mix`, `tanh`, `z1_read`/`z1_write`) validate against `references/schemas/grid.schema.json`, compile via `scripts/mixing/grid_engine.py` (legacy import `scripts/grid_engine.py`), execute in Rust (`grid_eval_f64`), and are checked by `grid.stability`.
