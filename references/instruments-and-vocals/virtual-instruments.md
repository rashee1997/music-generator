---
title: Virtual instruments the bank does not have
summary: A pitched instrument declared as physics (exciter, modes, decay, body), how to add one at project level, and how to seat it so it sounds modelled rather than retro.
tags: [instrument, synthesis, modal, handpan, glass harmonica, preset, orchestral, synth]
load_when:
  - the brief names an instrument the bank does not have
  - choosing between a GM program, an SFZ library, a clone and a modelled instrument
  - a synthesised part sounds piercing, robotic or like a toy
---

# Virtual instruments the bank does not have

A General MIDI bank has no handpan, no glass harmonica, no cristal baschet, no theremin and no sarangi. An SFZ
library may not carry one either, and there may be no recording to clone. What is left is the instrument itself as
physics: what hits it, which modes ring, how long each one lasts, and what body it radiates from. That is modal
synthesis (Adrien 1991; van den Doel, Kry and Pai 2001), and `scripts/instrument_synth.py` renders it from a preset.

This is **not** a neural clone. DDSP (Engel et al. 2020) and its descendants need minutes of training audio and a
GPU; they reproduce a recorded performance. A modal preset needs measured numbers and nothing else, and it
reproduces the *family* - a handpan, not one maker's handpan. Say which one you used.

## Choose the source, in this order

| The brief wants | Use | Why |
|---|---|---|
| A sound a bank already has, played normally | GM program, or SFZ if the brief says "real samples" | the sampled instrument is more lifelike than any model |
| A specific recording's character | `clone_instrument.py` (sampler or harmonic) | the measured spectrum of that instrument |
| A sound no bank has, with measured physics published | `synth:<name>`, a shipped or project preset | the mode ratios are the instrument |
| A sound only the piece imagines | a project `synth:` preset built from a similar instrument's physics, declared as an invention | a model can be a new instrument; say it is one |

A piece may use both: a modelled handpan doubled by a real marimba, a glass harmonica under a string pad. Layering a
model with one real section is what stops it reading as a plugin.

## The preset

`references/data/presets/instruments/handpan.json` and `glass_harmonica.json` are the shipped examples.
`python scripts/instrument_synth.py check <name>` prints every number and every source; it refuses a preset whose
values are not cited.

```json
{"kind": "instrument", "name": "handpan", "engine": "modal/1",
 "range": [48, 79], "sustain": false,
 "excitation": {"kind": "impact", "tau": 0.006},
 "modes": {"ratios": [1, 2, 3, 4.78, 6.31], "t60": 2.4, "damp_exp": 0.7,
           "gain_exp": 1.1, "strike_spread": 0.22},
 "body": {"f1": 98, "ratios": [1, 1.72], "t60": 0.45},
 "noise": {"band": [1200, 9000], "level_db": -34, "tau": 0.03},
 "velocity": {"attack_shorten": 0.45, "level_exp": 1.4},
 "sources": ["Rossing 2001", "..."]}
```

| Key | What it decides | A wrong value sounds like |
|---|---|---|
| `excitation.kind` | impact (struck), friction (bowed/rubbed), burst/noise (air) | an impact on a bowed instrument clicks; friction on a drum swells |
| `modes.ratios` | the partials, as multiples of the fundamental | a harmonic series (1,2,3,4...) is a string or a sine chord, not a plate |
| `modes.t60` | how long the fundamental rings | too short is a click, too long is a pad |
| `damp_exp` | how much faster the upper modes die | `0` makes a metallic ring that never stops |
| `gain_exp` | how quiet the upper modes are | `0` is a buzzy, piercing top |
| `strike_spread` | how much one strike differs from the next | `0` is the same sample twice: the MIDI tell |
| `body` | a fixed cavity/shell resonance under every note | no body is a thin, toy sound |
| `noise` | contact and air | no noise is a pure electronic tone; too much is a snare |
| `velocity.attack_shorten` | a harder hit is a shorter, brighter contact | no change is a synth with a volume knob |

## Project level

A project overrides a shipped instrument with a file of the same name:
`<project>/presets/instruments/handpan.json`. It merges over the shipped preset, so a project can change one number
(its `t60`, its range, its `body`) without copying the rest. `presets.py scaffold instruments <name> --project <dir>`
writes a complete starting point. `presets.add_project` (called by the pipeline) puts the project first; the render
says which file supplied the preset when it prints `[preset]`.

## Seat it, or it sounds synthetic

1. **Register.** Keep the top mode under about 8 kHz. A 6.31 ratio at C6 already reaches 6.6 kHz; at C7 it is
   past 13 kHz and reads as piercing. Write the part where the model is comfortable (`range`), and transpose the
   line, not the preset.
2. **Space.** A dry model is a plugin. Give it the piece's room (`space`), a real distance, and a little early
   reflection; a handpan in a stone hall is the sound, a handpan on a dry bus is a test tone.
3. **One real partner.** Double it with a sampled marimba, a bowed string or a voice at low level. The model supplies
   the attack and the tuning; the real section supplies the room and the noise.
4. **Velocity, not volume.** Write the dynamics as velocities. The preset shortens the contact and the level together,
   which is what a harder strike does. A flat `v` on every note is the robotic tell.
5. **Do not EQ a model into shape.** If it is piercing, the top mode is too loud or too high: lower `gain_exp`, drop
   the top ratio, or move the line down. `reference_match.py` proposes, it does not apply.

## Limits, stated

- A model is not the instrument. It has no player, no reed noise, no maker's voicing, and no recorded room.
- The engine publishes no listening test. Nothing here was auditioned; the numbers are the evidence.
- A preset without a `sources` list is refused: an uncited mode ratio is a guess dressed as physics.
- The SFZ export (`export-sfz`) is a sampled snapshot for another renderer, not a licence to call it the real thing.
- A model holds one note per pitch class at a time in `render_events` (it sums, so it does not choke); a real
  handpan player has two hands. Write what two hands can play.

## Sources

- Adrien, J.-M. (1991). *The missing link: modal synthesis.* In *Representations of Musical Signals*, MIT Press.
- van den Doel, K., Kry, P. G. and Pai, D. K. (2001). *FoleyAutomatic: physically-based sound effects for
  interactive simulation and animation.* SIGGRAPH 2001.
- Rossing, T. D. (2001). *The HANG: a hand played steel drum.* ASA 142nd Meeting; and (2004) *Acoustics of
  percussion instruments: an update*, Acoustical Science and Technology 25(6).
- Smith, J. O. (1992, 2002). *Digital waveguide models* and *Physical modeling synthesis update*, CCRMA.
- Engel, J. et al. (2020). *DDSP: Differentiable Digital Signal Processing.* ICLR 2020 (the neural alternative, and
  why it needs training audio).
