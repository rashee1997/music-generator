---
id: modal-synthesis-limits
title: What modal synthesis can and cannot reproduce, and the arithmetic that decides it
domain: sound-design
status: partly-sourced
sources: [adrien_modal_synthesis_1991, foley_automatic_2001, smith_physical_modelling_update_1992, fletcher_rossing_physics_of_musical_instruments, rossing_percussion_update_2004, ddsp_engel_2020]
used_by: [scripts/instrument_engine/schema.py, scripts/instrument_engine/render.py, references/instruments-and-vocals/virtual-instruments.md]
updated: 2026-12-01
---

> **Partly sourced; not verified by listening.** The technique and its equations are from the papers named at the end; the consequences are arithmetic and
> were checked against this skill's own renders (`reports/research_instrument-physics.md`). Nothing here was auditioned.

# What modal synthesis can and cannot reproduce

## 1. The method

An instrument is an exciter driven into a bank of damped resonators, then radiated through a fixed body. For an impulse in, the
output is a sum of damped sinusoids (FoleyAutomatic, eq. 1):

    y(t) = sum_n a_n exp(-d_n t) sin(2 pi f_n t)

`a_n` is the mode's gain (its shape at the point of excitation), `f_n` its frequency, `d_n` its damping. A real instrument is
nearly this when it is struck or plucked. When it is bowed, blown or rubbed, the exciter is a *nonlinear periodic source* and the
modes it drives are the body it radiates from.

## 2. What the method gets right

- **Inharmonic families.** Bar, membrane, plate and bell ratios are not harmonic, and a modal bank does not care: any list of
  ratios is one preset line. This is where sampling and additive synthesis struggle and a model does not.
- **Per-mode decay.** Higher modes dying faster is one exponent (`damp_exp`); a constant loss factor (T60 inverse to frequency) is
  one reference frequency.
- **Fixed bodies.** A body that does not transpose is a stage after the modes: A0 at 280 Hz, a bridge hill at 2.5 kHz, a quarter-wave
  tube under a bar, a mouthpiece between 200 Hz and 1.5 kHz.
- **Velocity as timbre.** A harder strike shortens the contact and lifts the upper modes; a harder blow widens the harmonic series.
  Both are one declared exponent, not a volume knob.

## 3. The arithmetic that limits it

1. **A smooth impact pulse reaches about 1/tau.** A raised-cosine contact of 3 ms gives out by roughly 330 Hz; to excite a partial
   at 2 kHz the contact has to be about 0.5 ms. A model cannot have both the measured contact time and the measured brightness
   unless the pulse shape itself is right.
2. **A resonator fills in about T60/6.9 s**, because Q = pi f T60 / 6.9. A 1 s mode speaks in about 150 ms and a bowl's 2 s mode in
   about 300 ms; a 10 s mode takes 1.5 s to arrive. Attack and ring are two ends of one number.
3. **Partial count is bounded by Nyquist.** A mode bank on the written pitch puts its top mode at `f * ratio_max`; at 44.1 kHz
   nothing may exceed about 21.8 kHz. A 16-partial string bank is legal to about 1.3 kHz (E6); above that the register keeps fewer
   partials, which is also what a real instrument does — its upper partials have left the band.
4. **Ratios are per-preset, not per-note, unless declared.** Piano inharmonicity (B about 4e-4 in the bass to 4e-3 in the treble)
   and a bell's register-dependent partials are a `registers` block, not a constant.
5. **One excitation event per note.** A struck note is one impulse; a held note is a continuous source that a score releases.

## 4. What it does not reproduce

| Missing | Why | What to do instead |
|---|---|---|
| A player | no bow pressure, embouchure, lip force, breath support | write the dynamics as velocities; the preset's laws stand in for the technique |
| The maker's voicing | a family, not one instrument | layer the model with a real section, or clone a recording instead |
| Nonlinear coupling | a wolf note, a bell's warble, a cymbal's low-to-high energy transfer, brassiness beyond the brightness law | model the audible result as a second voice or a control curve; say it is an approximation |
| Sample-accurate noise events | snare rattle, a cymbal's wash, key clicks, a breath's turbulence | a noise layer per event or a sampled bank |
| Formant motion | a vowel changing under one note, a mute, a growl, flutter tongue | the vocal engine, or a control curve on a filter; a modal bank cannot move its body within a note |
| A glissando inside a note | a note is a pitch, not a curve | write it as a pitch curve (a control), or as two notes |
| Multiphonics, prepared piano, a rattle | not one exciter into one bank | a sound-model stack, or a recording |

## 5. When a sample still wins

If a recording or an SFZ library of the exact instrument exists and the part is played normally, the recording is more lifelike
than any model. A model is for what the bank does not have, for a family the brief invents, and for a colour that has to move
with the writing (register, dynamics, articulation) in a way a two-velocity sample cannot.

## Not verified

- No listening test; the limits are arithmetic and the sources' descriptions.
- "What it does not reproduce" is a statement about this method, not a claim that no variant of it could.

## Sources

- Adrien, "The missing link: modal synthesis", in *Representations of Musical Signals*, MIT Press (1991).
- van den Doel, Kry & Pai, "FoleyAutomatic: physically-based sound effects for interactive simulation and animation", SIGGRAPH 2001
  (the modal bank and the impact force pulse used here).
- Smith, "Physical modeling synthesis update", CCRMA (1992, 2002): waveguides versus modal methods.
- Fletcher & Rossing, *The Physics of Musical Instruments* (1998): the families' modal data.
- Rossing, "Acoustics of percussion instruments: an update" (2004).
- Engel et al., "DDSP: Differentiable Digital Signal Processing", ICLR 2020: the neural alternative, and why it needs training audio.
