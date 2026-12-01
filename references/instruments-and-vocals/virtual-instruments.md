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

## Choose the source, in this order

| The brief wants | Use | Why |
|---|---|---|
| A sound a bank already has, played normally | GM program, or SFZ if the brief says "real samples" | the sampled instrument is more lifelike than any model |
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

## Limits, stated

- A model is not the instrument: no player, no maker's voicing, no recorded room, no nonlinear coupling (a wolf note, a cymbal's
  wash, brassiness past the brightness law). `knowledgebase/sound-design/modal-synthesis-limits.md` has the full list.
- The engine publishes no listening test. Nothing here was auditioned; the numbers are the evidence.
- A smooth impact pulse reaches about 1/tau, so `tau` is set for the spectrum a part needs, not from the contact time a
  measurement reports. A sustained model speaks in about `t60/6.9`, so attack and ring are two ends of one number.
- A glissando inside a note is a pitch curve, which a note cannot ask for; write the slide as two notes or say it is not there.
- The SFZ export (`export-sfz`) is a sampled snapshot for another renderer, not a licence to call it the real thing.
- `modal/1` (the two presets shipped before `instrument/2`) is frozen and still renders: a project that already sounds a certain
  way must not change because the engine grew a format.

## Sources

- Adrien, J.-M. (1991). *The missing link: modal synthesis.* In *Representations of Musical Signals*, MIT Press.
- van den Doel, K., Kry, P. G. and Pai, D. K. (2001). *FoleyAutomatic.* SIGGRAPH 2001.
- Fletcher & Rossing (1998), *The Physics of Musical Instruments*; Rossing (2004), *Acoustics of percussion instruments*.
- Wolfe (UNSW) pages for clarinet, brass, flute and the bowed string; Moore (2018), *The Acoustics of Brass Musical Instruments*.
- Full research note: `reports/research_instrument-physics.md`. Facts: `knowledgebase/sound-design/instrument-acoustics.md`,
  `knowledgebase/sound-design/unconventional-instruments.md`, `knowledgebase/sound-design/modal-synthesis-limits.md`.
