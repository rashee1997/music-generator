---
id: unconventional-instruments
title: How unconventional instruments make sound - electronic, friction, water and metal - and what is measured
domain: sound-design
status: partly-sourced
sources: [terwagne_bush_singing_bowls, singing_bowl_modes_measured, waterphone_acoustics_2019, musical_saw_localised_mode_2016, glass_harmonica_modes_2018, cristal_baschet_isma_2010, cristal_baschet_modal_analysis, ondes_martenot_diffuseur_2019, nist_air_raid_siren_1941, theremin_world, tamagawa_free_reed]
used_by: [references/data/presets/instruments/theremin.json, references/data/presets/instruments/cristal_baschet.json, references/data/presets/instruments/singing_bowl.json, references/instruments-and-vocals/virtual-instruments.md]
updated: 2026-12-01
---

> **Partly sourced; not verified by listening.** Collected in a web-research pass (TinyFish, December 2026); each number carries the source it came from.
> The full report is `reports/research_instrument-physics.md`. Several of these instruments have **no published spectral
> measurement at all** - those gaps are named below rather than filled. Nothing was auditioned.

# Unconventional instruments

An instrument the bank does not have is not automatically unmodellable. What decides it is whether the mechanism is one of the
six in `instrument-acoustics.md` and whether its partials have been measured.

## What is measured, and what is not

| Instrument | Mechanism | Measured parameters | Gaps |
|---|---|---|---|
| Theremin | electronic oscillator, hand near an antenna sets pitch | near-pure tone; timbre depends on the circuit (sine to sawtooth) | no acoustic modal data (it has no resonator); vibrato rate and depth uncontrolled and unmeasured |
| Ondes Martenot | heterodyne oscillator, ribbon or keyboard, drawer filters | intensity key gives about 50 dB per note, log(force) linear in dB; the electromagnetic diffuseur is nonlinear, adding a 2-omega term with odd harmonics more prominent than even | no modal data; the diffuseur's resonance is a speaker parameter, not a musical one |
| Cristal Baschet | wet finger on glass rods, coupled to steel bars and fibre cones | friction law fitted as hyperbolic: static coefficient 2, dynamic 0.3, V0 0.02 m/s; resonator has 9 modes between 20 and 500 Hz; transient reaches a periodic regime after about 0.12 s; soft friction is nearly a pure tone, strong friction is rich; whiskers emphasise the 2nd and 4th harmonics and add sustain | no per-partial ratio table for the whole instrument |
| Musical saw | bow at the inflection curve of an S-bent blade | a localised flexural mode at the bend; nearly pure tone lasting seconds; S-shape gives a several-times-higher Q than a J-shaped blade; ranges by saw size (D3-D7, D4-G7, G4-C7) | no partial ratios, no attack time, no measured vibrato |
| Glass harmonica | wet finger on a rotating glass bowl, stick-slip | rubbing excites the (2,0) mode and its harmonics; the rotating bowl carries the mode pattern past the finger, giving 4-8 pulsations per second | no T60 or Q values published |
| Singing bowl | struck or rubbed rim, (2,0) bending mode | measured 1 : 2.96 : 5.41 : 8.74 : 12.56 with relative levels -0, -18.2, -15.6, -16.3, -13.0 dB; the (2,0) mode splits into two close peaks (asymmetry); fundamentals of four antique bowls 187-428 Hz; Q of the fundamental about 260 | no measured T60, no measured attack |
| Waterphone | bowed or struck steel rods around a basin, water inside | rod fundamentals scale as 1/L^2 (fitted coefficient 0.128, R^2 0.984 over 14 rods; 3-inch 363 Hz, 4-inch steel 245 Hz, 4-inch brass 189 Hz); brass sits about 77 % of steel for the same length; water mutes peaks and adds a flanging/chorusing effect without changing the frequencies present | overtones "generated in a currently unpredictable manner" - no ratios |
| Blaster Beam | struck, rubbed or plucked tensioned wires with magnetic and piezo pickups | an 18-foot instrument described as subsonic | **no measured spectrum, ratios, T60 or range** |
| Air-raid siren | motor-driven rotor chopping air in a slotted stator | triangular-ish waveform, both odd and even harmonics, first few strongest; measured fundamentals about 550 Hz, a two-tone at 530 and 636 Hz (ratio 1.20), one oscillator sweeping 435 to 660 Hz; the useful band is roughly 200-700 Hz | no partial amplitudes, no rise time |

## The four things these instruments have in common

1. **The mechanism is one of the six.** Friction (Cristal, saw, glass harmonica, bowl), impact (waterphone, blaster beam),
   a chopped air stream (siren) or an oscillator (theremin, ondes Martenot). If an instrument's mechanism is known, its model
   begins from the same block as the conventional family it shares.
2. **The fixed body is the instrument.** The Cristal's steel bars and fibre cone, the bowl's shell, the waterphone's basin and
   its water, the ondes Martenot's diffuseur: these are fixed resonances that do not transpose with the part.
3. **Water changes colour, not pitch set.** In a waterphone and in a bowl with water, the frequencies present stay and the
   relative levels change: a chorusing/flanging colour and some peaks muted. The waterphone's overtones are explicitly not
   predictable from length.
4. **Some of them cannot hold a discrete note.** The theremin, ondes Martenot, musical saw, Cristal and glass harmonica are played
   with continuous pitch - a glissando is a gesture, not a note. A score that writes them as discrete pitches has to say so.

## Where a score meets the limit

- **A continuous pitch gesture needs a pitch curve, not a note.** If a part must slide, the slide is a control curve over the
  note (or two notes joined), and the direction sheet should say which.
- **A very high Q means a slow speak.** A bowl's Q of about 260 fills over about a second; a model of it sings up, it does not
  start. Writing it as a staccato hit asks for something the physics does not do.
- **No measurement is not a licence to invent.** The blaster beam has no published spectrum: a piece that wants one is inventing
  an instrument, and it says so.

## Not verified

- No auditioning; the figures are measurements of instruments, not of any render.
- The singing bowl's relative levels came from one bowl on one mallet; treat the ratios as the family, not the instrument.
- The blaster beam and the siren's upper partials are gaps, not approximations.

## Sources

- Terwagne & Bush, "Tibetan singing bowls", *Nonlinearity* / MIT (arXiv:1106.6348); measured bowl mode table from a 21 cm bowl.
- Freléchox et al., "The Cristal Baschet: a friction instrument", ISMA 2010 (paper p28); modal analysis of a 277.2 Hz resonator.
- "The acoustics of the waterphone" (2019), rod fundamental measurements over 14 rods.
- "Localised modes and the musical saw" (2016): the S-shaped blade's flexural gap state.
- "Vibrational modes of the glass harmonica" (2018): the (2,0) mode and the 4-8 pulsations per second.
- "The ondes Martenot's electromagnetic diffuseur" (2019): nonlinear force terms and measured harmonic distortion.
- NIST/NBS wartime siren measurements (LC685) as reported in the acoustic literature: 550 Hz single tone, 530/636 Hz two-tone.
- Theremin World, "What's a theremin?"; Tamagawa, free-reed acoustics (blown-closed and blown-open reeds).
