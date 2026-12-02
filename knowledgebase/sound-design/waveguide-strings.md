---
id: waveguide-strings
title: Struck and plucked strings as digital waveguides - delay-line tuning, stiffness, loss, strike position, unison courses and hard-strike pitch rise
domain: sound-design
status: partly-sourced
sources: [smith_physical_audio_signal_processing, jaffe_smith_karplus_strong_extensions_1983, van_duyne_smith_stiffness_dispersion_1994, bank_sujbert_longitudinal_piano_2005, fletcher_rossing_physics_of_musical_instruments]
used_by: [scripts/sound_model.py, scripts/instrument_engine/schema.py, references/data/presets/instruments/santoor.json, references/instruments-and-vocals/virtual-instruments.md]
updated: 2026-12-02
---

> **Partly sourced; not verified by listening.** The structure of the model (delay line, fractional-delay all-pass, dispersion all-pass,
> one-pole loss, strike-position comb) is from the literature below. The numbers the santoor preset carries (1.65-cent detune, 0.125 strike
> ratio, -0.16 stiffness, 7.5-cent droop, 0.25-0.85 ms roll, the body modes) are starting values taken from the brief of the upgrade,
> not measurements of a santoor. Measure a recording before presenting one as the instrument.

# Struck and plucked strings as digital waveguides

`sound_model.waveguide_course` renders a course of unison strings. Each string is a loop (`_waveguide_string_jit`):

| Part | What it does | Law |
|---|---|---|
| Delay line, N samples | the round trip of the wave on the string | loop delay = sr / f(t) minus what the filters add |
| First-order Thiran all-pass | the fractional part of the delay, so pitch can glide without steps | `H(z) = (c + z^-1)/(1 + c z^-1)`, `c = (1 - d)/(1 + d)`, d in [0.5, 1.5) |
| First-order dispersion all-pass | stiffness: high partials travel faster, so the overtones are slightly sharp | the same section with coefficient `a < 0`; DC delay (1-a)/(1+a) |
| One-pole loss `y = b x + (1-b) y1` | high partials die faster than low ones | `b` = brightness; a harder strike has a larger `b` |
| Loop gain | sets the T60 of the fundamental | `g = 10^(-3/(T60 f0)) / |H_loss(f0)|`, capped under 1 |

The tuning of the loop is exact at the fundamental: the code adds the *phase delay* of the loss and dispersion sections at f0 (computed, not assumed
to be 0.5 sample) and subtracts it from sr/f0. Measured in this repository: the santoor renders within 0.3 cent of the written pitch at MIDI 50, 60, 72 and 84.

## What the course adds

- **Strike position.** A hammer at the fraction beta of the string leaves modes with a node there unexcited: the exciter is combed with `x[n] - x[n - beta T]`.
  Measured: with beta = 1/8 the eighth partial is under 20 % of the seventh (`tests/test_acoustic_realism.py`).
- **Unison strings.** Strings of a course are detuned a few cents apart; the sum beats and shimmers. A mallet reaches them a fraction of a millisecond apart (roll).
- **Hard strike.** A hard strike raises the string's tension for a moment, so the note starts sharp and settles. Law used: `droop = D * ((v - v0)/(1 - v0))^2 * exp(-t/tau)`.
  Starting values D = 7.5 cents (course) or 6.5 cents (the per-note bend of a sampled part), v0 = 0.55, tau = 45 ms. The mechanism is tension modulation (Bank and Sujbert 2005).

## Limits

- A waveguide has no key-off sample and no microphone positions (AGENTS.md section 1): a modelled string is not a sampled one.
- Coupling between courses (sympathetic strings) is not modelled in the loop; the preset adds a modal ring voice and the mix may add the `sympathetic_resonance` bed.
- Without numba the same loop runs as plain Python (`scripts/jit_compat.py`): the same samples, about 50 times slower (measured here: 2.3 ms compiled against 124 ms as Python for 2 s of one string, `fastmath` aside).
