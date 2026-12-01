---
id: instrument-acoustics
title: How real instruments make sound - excitation, partials, damping, bodies, attack and vibrato, family by family
domain: sound-design
status: partly-sourced
sources: [fletcher_rossing_physics_of_musical_instruments, rossing_percussion_update_2004, bork_xylophone_bar_tuning_1995, soundonsound_timpani_2001, wtt_timpani_modes, hibbert_bell_tuning, euphonics_bells_and_pans, wolfe_unsw_clarinet, wolfe_unsw_brass, wolfe_unsw_flute, wolfe_unsw_bowed_string, almeida_clarinet_2013, moore_brass_acoustics_today_2018, burred_piano_acoustics, keane_piano_inharmonicity_2004, skudrzyk_membrane_modes, brass_vibrato_measured_brassbulletin, handpan_rossing_2001, sonores_handpan_2024]
used_by: [scripts/instrument_engine/schema.py, references/data/presets/instruments/violin.json, references/data/presets/instruments/marimba.json, references/data/presets/instruments/piano.json, references/instruments-and-vocals/virtual-instruments.md]
updated: 2026-12-01
---

> **Partly sourced; not verified by listening.** The numbers below were collected in a web-research pass (TinyFish, December 2026) and are cited to the
> paper, standard reference or measured page each one came from; the research report is `reports/research_instrument-physics.md`.
> Where a source gave no measurement the gap is written down instead of filled with an estimate. Nothing here was auditioned:
> a number that describes a sound is not the same as a sound that was heard.

# How real instruments make sound

A synthesised instrument is decided by five things, in this order: what sets it in motion, which partials ring, how fast each
one dies, what body colours them, and what the player does to the note while it is held. Each family below gives the five.

## 1. The excitation decides the family

| Excitation | Instruments | What it physically is |
|---|---|---|
| Impact | piano, marimba, xylophone, glockenspiel, timpani, drums, bells, cymbals | a beater or hammer in contact for a few milliseconds, then gone |
| Stick-slip friction | violin family, bass, Cristal Baschet, musical saw, singing bowl, glass harmonica | the contact alternately grips and releases **once per cycle of the string or rim** |
| Pressure-controlled reed | clarinet, saxophone, oboe, bassoon | a valve that admits air pulses when mouthpiece pressure rises; reed resonance 2-3 kHz, so it works well below its own resonance |
| Lip reed | trumpet, trombone, horn, tuba | the lips open and close, releasing pressure pulses into the bore |
| Air jet | flute, recorder, organ flue pipe | a jet of air crosses the embouchure, is deflected at the labium, and the travelling wave feeds back |
| Free reed | harmonica, accordion, concertina | a metal tongue interrupts the airflow about twice per cycle, giving a near-square-wave flow |

The distinction that matters most for modelling: **struck and plucked instruments are impulsively excited and nearly linear;
bowed, blown and rubbed instruments are driven by a strongly nonlinear, *periodic* source.** A model of the second kind needs a
periodic excitation, not a burst of noise — noise fills a high-Q mode only as slowly as the mode decays (see §7).

## 2. Partials, family by family

| Family | Partial ratios | Notes |
|---|---|---|
| Ideal string | 1 : 2 : 3 : 4 ... | stiffness stretches the upper partials slightly; a bowed string is locked to near-exact harmonics |
| Open pipe (flute, brass played up the series) | 1 : 2 : 3 : 4 ... | a brass bell's flare completes the series; the pedal note is detuned |
| Closed pipe (clarinet) | 1 : 3 : 5 : 7 ... | even partials are suppressed by the closed end: the hollow tone |
| Conical bore (oboe, bassoon, saxophone) | all harmonics | the cone restores the even partials |
| Free-free bar, untuned | 1 : 2.76 : 5.40 : 8.90 | glockenspiel, untuned bar |
| Xylophone bar (tuned) | 1 : 3.00 : 6.16 : 10.29 : 14.01 ... | second mode tuned to 3x |
| Marimba bar (tuned) | 1 : 3.92 : 9.24 : 16.27 : 24.22 ... | second mode tuned to about 4x, third to about 10x; bar-to-bar tuning varies by about 1-4.5 % |
| Circular membrane, ideal | 1 : 1.59 : 2.14 : 2.30 : 2.65 : 2.92 | Bessel zeros |
| Timpani, with air loading | 1 : 1.50 : 1.98 : 2.44 : 2.90 | the air load pulls the non-axisymmetric modes into an approximate 2:3:4:5:6, with no perceived missing fundamental |
| Snare drum (35 cm) | (0,1) 183 Hz, (1,1) 275/344 Hz, (2,1) 405 Hz | the (1,1) pair is split by coupling |
| Church bell, relative to the prime | hum 0.5, prime 1.0, tierce 1.19, quint 1.5, nominal 2.0 | the prime is one octave below the nominal, the hum two; the strike note is heard near the nominal less an octave |
| Handpan note field | 1 : 2 : 3 plus untuned modes near 4.8 and 6.3 | the first three are tuned; the untuned ones are what make it steel |
| Singing bowl (21 cm) | 1 : 2.96 : 5.41 : 8.74 : 12.56 | measured with a wooden mallet; the (2,0) fundamental is split into two close peaks by asymmetry |

## 3. Damping and decay

- **A struck bar's loss factor is roughly constant**, which makes its decay time inverse to frequency: T60 = 2.2 / (eta * f).
  Rosewood marimba bars measured eta = 0.0045 +/- 0.0009, so a C4 bar's fundamental rings about 1.86 s, its 4x mode about 0.47 s
  and its 10x mode about 0.19 s.
- **Higher modes die first.** A glockenspiel's upper transverse modes are gone almost at once and the fundamental rings; a bell's
  hum, tierce and prime last many seconds while its high partials are short.
- **Axisymmetric drum modes damp quickly** and add little to the sustained timbre; the diametric modes decay more slowly and carry
  the pitch.
- **A struck string has two decay rates**: a prompt sound with a fast initial decay over an aftersound that lasts longer, from the
  coupling between string and soundboard.
- **A piano soundboard's modal loss factor is about 2.3 %** (range 1-3 %) up to about 1.2 kHz; above 1.2-1.5 kHz the damping rises
  steeply, which is where acoustical coincidence radiation takes over.

## 4. Bodies and fixed resonances

A body does not transpose with the part: it is a fixed filter that gives the family its identity.

| Instrument | Fixed resonances |
|---|---|
| Violin | A0 (Helmholtz air) about 280 Hz with Q about 10; A1 about 470-490 Hz; body modes 380-570 Hz with Q about 50; a "bridge hill" around 2.5-3 kHz |
| Trumpet | the mouthpiece raises input impedance broadly between 200 Hz and 1.5 kHz; above the bell cutoff most energy radiates instead of reflecting |
| Clarinet | odd-harmonic impedance peaks; the reed's own resonance sits in the 2-3 kHz region; the tone-hole lattice acts as a high-pass |
| Piano | soundboard modes: about 0.05 modes/Hz below 1.1 kHz, dropping to 0.01 above, with a coincidence frequency near 1.5 kHz |
| Marimba | a quarter-wave tube under each bar, tuned to that bar's fundamental |
| Singing bowl | the bowl's own shell; asymmetry splits the fundamental by a fraction of a percent, which is the beat |
| Bowed string spectra | about 6 dB/octave before the body: a uniform decline, spiced by the body's peaks and dips |

## 5. Attack

| Instrument | 10-90 % rise |
|---|---|
| Trumpet, trombone, tuba, horn | 20-40 ms (horn low range to 80 ms) |
| Clarinet, oboe, flute | 20-60 ms (flute and oboe low register to 120-180 ms) |
| Grand piano | 20-60 ms |
| Timpani | 10-18 ms |
| Snare drum | 5-8 ms |
| Kick drum | 8-12 ms |
| Cymbal | 2-4 ms |

A modelled resonator reaches its steady state in about T60/6.9 seconds, so a bank that rings for 1 s cannot speak in 30 ms. That
is why a sustained model's mode decay is chosen from the attack it must have, not only from how long the note should ring.

## 6. Loudness is also brightness

On almost every blown and bowed instrument a louder note is a *brighter* note, and this is a change of spectrum, not a volume knob:

- **Clarinet:** as the player blows harder the fundamental weakens while more high partials appear.
- **Brass:** nonlinear steepening in the bore adds high harmonics far faster than the fundamental, which is what "brassy" means;
  conical instruments (cornet, flugelhorn) brighten more slowly than cylindrical ones (trumpet, trombone).
- **Struck bars:** a harder mallet and a faster strike excite more upper partials; an off-centre strike does too.
- **Piano:** the nonlinear hammer (force exponent about 1.5-3) excites more upper partials at higher velocity.

## 7. Vibrato and other movement

| Instrument | Measured movement |
|---|---|
| Trumpet, trombone | 4.7 Hz frequency modulation, 15.4 cents extent; 4.9 Hz intensity modulation, 1.5 dB; the two are synchronous but out of phase |
| Classical singing | 4.5-6.5 Hz, about 50-120 cents peak-to-peak; below 20 cents reads as a straight tone, above 150 as excessive |
| Violin | performers' vibrato 5-7.5 Hz; a note starts in tune and the vibrato arrives after the attack |
| Vibraphone | motor-driven rotating vanes modulate the resonator: a tremolo, not a pitch vibrato |
| Flute, clarinet | vibrato exists but is not systematically measured in the sources used here |
| Free reed | no systematic measurement in the sources used here |

## 8. Two facts that decide what a physical model can do

1. **A smooth impact pulse has a narrow spectrum.** For a contact of duration tau shaped as a raised cosine, the spectrum's reach is
   roughly 1/tau and it falls off very fast beyond it. A physically plausible 3 ms mallet contact barely excites a partial at 2 kHz,
   so a model that keeps the *measured* contact time produces a dull thud, and a model that wants the measured brightness must
   shorten tau. Either the pulse shape or the contact time has to be stated.
2. **A high-Q resonator fills at its own decay rate.** Q = pi * f * T60 / 6.9, so a singing bowl's Q of about 260 at 186 Hz fills
   over about a second. That is why a rubbed bowl sings up instead of speaking, and why a noise-driven resonator cannot be used to
   imitate a bow: the bow's stick-slip is periodic, so the mode is driven at its own frequency.

## Not verified

- No listening test was run on anything derived from these numbers.
- The measured values are per instrument and per maker; a family is not a specific instrument.
- Free-reed, flute and clarinet vibrato have no systematic measurement here.
- The air-loading figures for timpani are approximate ratios reported in the cited sources, not a single measured drum.

## Sources

- Fletcher & Rossing, *The Physics of Musical Instruments*, 2nd ed., Springer (1998). String, bar, membrane, pipe and bell
  acoustics; the inharmonicity formula f_n = n f0 sqrt(1 + B n^2).
- Rossing, "Acoustics of percussion instruments: an update", *Acoustical Science and Technology* 25(6) (2004).
- Bork, "Practical tuning of xylophone bars and resonators", *Applied Acoustics* 46 (1995).
- Reid, "Synth Secrets: practical percussion synthesis - timpani", *Sound on Sound* (2001).
- The Well-Tempered Timpani, "Significant studies" - kettle drum mode ratios.
- Hibbert, "Basic principles of bell tuning", *The Sound of Bells*; euphonics.org, "Shells, bells, saws and steel pans".
- Wolfe, UNSW Music Acoustics: "clarinet acoustics - E3", "Brass instrument (lip reed) acoustics", "Flute acoustics",
  "The bowed string".
- Almeida et al., "The clarinet: how blowing pressure, lip force, lip position and reed hardness affect pitch, sound level, and
  spectrum", *JASA* (2013).
- Moore, "The Acoustics of Brass Musical Instruments", *Acoustics Today* (2018).
- Burred, *Acoustics of the piano* (IRCAM); Keane, "The physics of the piano", NZ Acoustics (2004).
- Measured brass vibrato, *Brass Bulletin* (frequency 4.7 Hz, extent 15.4 cents).
- Rossing, "The HANG: a hand played steel drum", ASA 142nd Meeting (2001); Sonores Acoustics, "Sound of the handpan" (2024).
